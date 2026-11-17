"""Experiment F: drags that let go and pick up again.

    .venv/bin/python experiments/loose_drag.py recordings/NAME [more recordings ...]

Lists every press that was held under a quarter of a second or was followed by another
press within 0.4 s, with the index reading on the frames around its release ("--" is a
frame with no hand).
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from gesture_control import recording, replay  # noqa: E402
from gesture_control.interaction import Press, Release  # noqa: E402


def main(paths):
    for path in paths:
        frames = [s for s in replay.replay(recording.load(path)) if s.facts is not None]
        presses = [(s.t, i) for i, s in enumerate(frames) for c in s.commands if isinstance(c, Press)]
        releases = [(s.t, i) for i, s in enumerate(frames) for c in s.commands if isinstance(c, Release)]
        print(f"\n{path}: {len(presses)} presses")
        for n, ((pressed, _), (released, at)) in enumerate(zip(presses, releases)):
            until_next = presses[n + 1][0] - released if n + 1 < len(presses) else None
            if released - pressed < 0.25 or (until_next is not None and until_next < 0.4):
                trace = " ".join(f"{f.facts.index_ratio:.2f}" if f.hand_seen else "--" for f in frames[max(at - 4, 0):at + 6])
                again = "no later press" if until_next is None else f"next press {until_next:.2f}s later"
                print(f"   pressed {pressed:7.2f}s, held {released - pressed:5.2f}s, {again};  index around release: {trace}")


if __name__ == "__main__":
    main(sys.argv[1:])
