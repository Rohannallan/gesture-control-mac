"""Replay a recording through the live pipeline, without a camera or the real mouse.

    .venv/bin/python -m gesture_control.replay recordings/my_take.jsonl
    .venv/bin/python -m gesture_control.replay recordings/my_take.jsonl --events
"""

import argparse
from dataclasses import dataclass
from typing import Optional

from gesture_control.gestures import GestureFacts
from gesture_control.interaction import Drag, Press, Release, Scroll
from gesture_control.mapping import Display
from gesture_control.pipeline import Pipeline
from gesture_control.recording import Toggle, load

# Replays use a fixed display so the same recording gives the same positions on any Mac.
REPLAY_DISPLAY = Display(0.0, 0.0, 1000.0, 800.0)


@dataclass(frozen=True)
class Step:
    t: float
    facts: Optional[GestureFacts]  # None for a toggle and for the final shutdown
    commands: tuple
    hand_seen: bool = False


def replay(recording, display=REPLAY_DISPLAY):
    """Every step the pipeline takes for this recording, with the commands it produced."""
    pipeline, steps, t = Pipeline(display), [], 0.0
    for event in recording.events:
        t = event.t
        if isinstance(event, Toggle):
            steps.append(Step(t, None, tuple(pipeline.toggle(event.name))))
        else:
            facts, commands = pipeline.step(event.hand, recording.width, recording.height, t)
            steps.append(Step(t, facts, tuple(commands), event.hand is not None))
    steps.append(Step(t, None, tuple(pipeline.shutdown())))
    return steps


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
    parser.add_argument("recording", help="path to a .jsonl recording")
    parser.add_argument("--events", action="store_true", help="also list every press, release and scroll")
    args = parser.parse_args(argv)
    steps = replay(load(args.recording))
    for label, value in summarise(steps).items():
        print(f"{label:22s} {value}")
    if args.events:
        for step in steps:
            for command in step.commands:
                if isinstance(command, (Press, Release, Scroll)):
                    print(f"{step.t:8.2f}s  {command}")


if __name__ == "__main__":
    main()
