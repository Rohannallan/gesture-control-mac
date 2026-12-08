"""Replay a recording through the live pipeline, without a camera or the real mouse.

    .venv/bin/python -m gesture_control.replay recordings/my_take
    .venv/bin/python -m gesture_control.replay recordings/my_take --events
    .venv/bin/python -m gesture_control.replay recordings/my_take --verify

A replay starts from the raw frames (Level 1) and recomputes everything else, on the
recorded timestamps. Nothing is ever sent to macOS. V1 .jsonl recordings replay too.

    .venv/bin/python -m gesture_control.replay recordings/my_take --intent

starts instead from the recorded derived signals and control states (Level 2) and
recomputes only the intent frames: the quick way to try a change to the intent rules.
"""

import argparse
from dataclasses import dataclass
from typing import Optional

from gesture_control.dual_pinch import ClipTransform
from gesture_control.interaction import DictationShortcut, Drag, Press, Release, Scroll
from gesture_control.mapping import Display
from gesture_control.pipeline import Pipeline, StepResult
from gesture_control.intent import Interpreter
from gesture_control.recording import Frame, Heard, Placed, Seen, Toggle, decode_control, encode_result, load
from gesture_control.signals import DerivedSignalFrame, IntentFrame, decode, encode, to_seconds

# A recording that does not say what display it was made on (V1) replays on this one, so
# the same recording gives the same positions on any Mac.
REPLAY_DISPLAY = Display(0.0, 0.0, 1000.0, 800.0)


@dataclass(frozen=True)
class Step:
    t: float  # seconds on the recording's clock
    result: Optional[StepResult]  # None for a toggle and for the final shutdown
    commands: tuple
    hand_seen: bool = False
    recorded: Optional[dict] = None  # what the live program wrote for this step, if it was recorded

    @property
    def facts(self):
        """The gesture facts of the hand that drives the cursor."""
        return None if self.result is None else self.result.primary.facts


def pipeline_for(recording, display=None):
    """A pipeline set up as the live program was when it made this recording."""
    profile = (recording.manifest or {}).get("control_profile", {})
    return Pipeline(display or recording.display or REPLAY_DISPLAY,
                    wispr_flow=profile.get("wispr_flow", False), control_on=profile.get("control_on", False),
                    legacy_wispr_flow="dictation_gesture" not in profile, lab_mode=profile.get("lab_mode"),
                    desktop_transform=profile.get("desktop_transform", False), two_hand=profile.get("two_hand", True),
                    steady_pointer=profile.get("steady_pointer", False))


def replay(recording, display=None):
    """Every step the pipeline takes for this recording, with the commands it produced."""
    pipeline = pipeline_for(recording, display)
    steps, t = [], 0.0
    for event in recording.events:
        if isinstance(event, (Heard, Placed, Seen)):  # for the medical lab runner; the pipeline reads none
            continue
        if isinstance(event, Toggle):
            t = to_seconds(event.timestamp_ns)
            steps.append(Step(t, None, tuple(pipeline.toggle(event.name))))
            continue
        if isinstance(event, Frame):
            ready = (event.recorded or {}).get("transform_ready", False)
            result = pipeline.step(event.raw, transform_ready=ready)
        else:
            result = pipeline.stall(event.timestamp_ns)
        t = to_seconds(result.timestamp_ns)
        steps.append(Step(t, result, result.commands, isinstance(event, Frame) and bool(event.raw.hands), event.recorded))
    steps.append(Step(t, None, tuple(pipeline.shutdown())))
    return steps


def reinterpret(recording):
    """Level 2 replay: the intent frames recomputed from the recorded derived signals and control states.

    Returns (recomputed IntentFrame, recorded IntentFrame) for every recorded frame and stall.
    """
    interpreter, pairs = Interpreter(), []
    for event in recording.events:
        row = getattr(event, "recorded", None)
        if row is None:
            continue
        derived = decode(DerivedSignalFrame, row["derived"])
        recorded = decode(IntentFrame, row["intent"])
        made = interpreter.interpret(derived.timestamp_ns, recorded.pointer_owner_track_id, decode_control(row["control"]),
                                     derived, recorded.active_scroll_source_track_id)
        pairs.append((made, recorded))
    return pairs


def differences(steps):
    """Where a replay departs from what the live program recorded: (time, part, replayed, recorded).

    Empty for a recording replayed by the code and tuning that made it.
    """
    found = []
    for step in steps:
        if step.recorded is not None:
            replayed = encode_result(step.result)
            # A recording made before a field was added to the intent frame is not wrong for lacking it.
            replayed["intent"] = {name: value for name, value in replayed["intent"].items() if name in step.recorded["intent"]}
            found += [(step.t, part, replayed[part], step.recorded[part])
                      for part in replayed if replayed[part] != step.recorded[part]]
    return found


def summarise(steps):
    """Counts that describe a replay at a glance."""
    frames = [s for s in steps if s.facts is not None]
    commands = [c for s in steps for c in s.commands]
    presses = [c for c in commands if isinstance(c, Press)]

    def episodes(active):
        flags = [active(s.facts) for s in frames]
        return sum(1 for i, on in enumerate(flags) if on and (i == 0 or not flags[i - 1]))

    return {
        "frames": len(frames),
        "frames without a hand": sum(1 for s in frames if not s.hand_seen),
        "seconds": round(frames[-1].t - frames[0].t, 2) if frames else 0.0,
        "presses": len(presses),
        "double-click presses": sum(1 for c in presses if c.clicks == 2),
        "releases": sum(1 for c in commands if isinstance(c, Release)),
        "drag moves": sum(1 for c in commands if isinstance(c, Drag)),
        "click pinches": episodes(lambda f: f.pinched),
        "scrolls": episodes(lambda f: f.scrolling),
        "scroll pixels": sum(c.pixels for c in commands if isinstance(c, Scroll)),
    }


def main(argv=None):
    parser = argparse.ArgumentParser(description="Replay a recording through the live gesture pipeline.")
    parser.add_argument("recording", help="path to a session folder, or to a V1 .jsonl recording")
    parser.add_argument("--events", action="store_true", help="also list clicks, scrolls, dictation and lab events")
    parser.add_argument("--verify", action="store_true",
                        help="check that the replay reproduces what the live program recorded")
    parser.add_argument("--intent", action="store_true",
                        help="recompute only the intent frames, from the recorded derived signals")
    args = parser.parse_args(argv)
    recording = load(args.recording)
    if args.intent:
        if recording.manifest is None:
            raise SystemExit("A V1 recording holds no derived signals to start from.")
        pairs = reinterpret(recording)
        changed = [(made, was) for made, was in pairs if made != was]
        print(f"{len(pairs)} intent frames recomputed from derived signals, {len(changed)} differ from the recording")
        for made, was in changed[:10]:
            fields = {name: (value, encode(made)[name]) for name, value in encode(was).items() if encode(made)[name] != value}
            print(f"{to_seconds(made.timestamp_ns):8.2f}s  " + "  ".join(f"{k}: {a} -> {b}" for k, (a, b) in fields.items()))
        return
    steps = replay(recording)
    for label, value in summarise(steps).items():
        print(f"{label:22s} {value}")
    if recording.truncated:
        print("The signals file was cut short: the program was killed before it could close it.")
    if args.events:
        for step in steps:
            for command in step.commands:
                if isinstance(command, (Press, Release, Scroll, DictationShortcut, ClipTransform)):
                    print(f"{step.t:8.2f}s  {command}")
            if step.result and step.result.lab:
                for event in step.result.lab.events:
                    tracks = ", ".join(event.tracks)
                    lag = f" · {event.lag_ms:.0f} ms apart" if event.lag_ms is not None else ""
                    print(f"{step.t:8.2f}s  Lab {event.name.replace('_', ' ')} ({tracks}){lag}")
    if args.verify:
        if recording.manifest is None:
            raise SystemExit("A V1 recording holds only raw frames, so there is nothing to verify against.")
        found = differences(steps)
        dropped = recording.manifest.get("dropped_records")
        print(f"verify: {len(found)} differences from the live run"
              + (f" ({dropped} records were dropped while recording, so some are expected)" if dropped else ""))
        for t, part, replayed, recorded in found[:10]:
            print(f"{t:8.2f}s  {part}\n    replayed {replayed}\n    recorded {recorded}")
        if found:
            raise SystemExit(1)


if __name__ == "__main__":
    main()
