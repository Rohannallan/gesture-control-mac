"""Phase 8 measurement: which parts of the screen the pointer reaches, and where the hand is lost.

    .venv/bin/python experiments/screen_reach.py recordings/NAME [more recordings ...]

Replays each recording and prints the range the pointer covered, the time spent in each
ninth of the screen with the tracking losses there, and how often it came within 3% of each
edge and corner. Nothing here changes the program.
"""

import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from gesture_control import recording, replay  # noqa: E402

CORNERS = {"top-left": (0, 0), "top-right": (1, 0), "bottom-left": (0, 1), "bottom-right": (1, 1)}


def main(paths):
    for path in paths:
        steps = [s for s in replay.replay(recording.load(path)) if s.result]
        points, lost_at, last = [], [], None
        for step in steps:
            state = step.result.primary
            if state.seen and state.pointer_filtered:
                last = state.pointer_filtered
                points.append(last)
            elif last is not None:
                lost_at.append(last)
                last = None
        if not points:
            print(f"\n{path}: no pointing frames")
            continue
        reached = np.array(points)
        on_screen = np.clip(reached, 0, 1)
        rate = len(points) / max(steps[-1].t - steps[0].t, 1e-9)
        print(f"\n{path}: {len(points)} pointing frames in {steps[-1].t - steps[0].t:.0f} s, hand lost {len(lost_at)} times")
        print(f"  pointer range  x {reached[:, 0].min():.2f}..{reached[:, 0].max():.2f}   "
              f"y {reached[:, 1].min():.2f}..{reached[:, 1].max():.2f}   (0..1 is the screen; beyond it is clamped)")
        time_in, losses = np.zeros((3, 3)), np.zeros((3, 3), int)
        for x, y in on_screen:
            time_in[min(int(y * 3), 2), min(int(x * 3), 2)] += 1 / rate
        for x, y in np.clip(np.array(lost_at), 0, 1) if lost_at else []:
            losses[min(int(y * 3), 2), min(int(x * 3), 2)] += 1
        print("  seconds in each ninth of the screen, top row first | losses there")
        for row in range(3):
            print("   ", "  ".join(f"{v:5.1f}" for v in time_in[row]), "  |  ", "  ".join(f"{v:3d}" for v in losses[row]))
        edges = {"left": on_screen[:, 0] < 0.03, "right": on_screen[:, 0] > 0.97,
                 "top": on_screen[:, 1] < 0.03, "bottom": on_screen[:, 1] > 0.97}
        print("  frames within 3% of each edge:  ", {name: int(hit.sum()) for name, hit in edges.items()})
        print("  frames within 3% of each corner:", {
            name: int(((abs(on_screen[:, 0] - cx) < 0.03) & (abs(on_screen[:, 1] - cy) < 0.03)).sum())
            for name, (cx, cy) in CORNERS.items()})


if __name__ == "__main__":
    main(sys.argv[1:])
