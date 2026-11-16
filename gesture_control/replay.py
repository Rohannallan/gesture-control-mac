"""Replay a recording through the live pipeline, without a camera or the real mouse.

    .venv/bin/python -m gesture_control.replay recordings/my_take
    .venv/bin/python -m gesture_control.replay recordings/my_take --events
    .venv/bin/python -m gesture_control.replay recordings/my_take --verify

A replay starts from the raw frames (Level 1) and recomputes everything else, on the
recorded timestamps. Nothing is ever sent to macOS. V1 .jsonl recordings replay too.
"""

import argparse
from dataclasses import dataclass
from typing import Optional

from gesture_control.interaction import Drag, Press, Release, Scroll
from gesture_control.mapping import Display
from gesture_control.pipeline import Pipeline, StepResult
from gesture_control.recording import Frame, Toggle, encode_result, load
from gesture_control.signals import to_seconds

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


def replay(recording, display=None):
    """Every step the pipeline takes for this recording, with the commands it produced."""
    pipeline, steps, t = Pipeline(display or recording.display or REPLAY_DISPLAY), [], 0.0
    for event in recording.events:
        if isinstance(event, Toggle):
            t = to_seconds(event.timestamp_ns)
            steps.append(Step(t, None, tuple(pipeline.toggle(event.name))))
            continue
        result = pipeline.step(event.raw) if isinstance(event, Frame) else pipeline.stall(event.timestamp_ns)
        t = to_seconds(result.timestamp_ns)
        steps.append(Step(t, result, result.commands, isinstance(event, Frame) and bool(event.raw.hands), event.recorded))
    steps.append(Step(t, None, tuple(pipeline.shutdown())))
    return steps


def differences(steps):
    """Where a replay departs from what the live program recorded: (time, part, replayed, recorded).

    Empty for a recording replayed by the code and tuning that made it.
    """
    found = []
    for step in steps:
        if step.recorded is not None:
            replayed = encode_result(step.result)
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
    parser.add_argument("--events", action="store_true", help="also list every press, release and scroll")
    parser.add_argument("--verify", action="store_true",
                        help="check that the replay reproduces what the live program recorded")
    args = parser.parse_args(argv)
    recording = load(args.recording)
    steps = replay(recording)
    for label, value in summarise(steps).items():
        print(f"{label:22s} {value}")
    if recording.truncated:
        print("The signals file was cut short: the program was killed before it could close it.")
    if args.events:
        for step in steps:
            for command in step.commands:
                if isinstance(command, (Press, Release, Scroll)):
                    print(f"{step.t:8.2f}s  {command}")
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
