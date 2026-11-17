"""Experiment E: clicks that come straight after a scroll.

    .venv/bin/python experiments/after_scroll_clicks.py recordings/NAME [more recordings ...]

For every press within 1.5 s of a scroll ending, prints how long after, how low the index
reading was during the scroll, how far the index finger opened in between, and how long
the pinch was held. A press whose index finger never opened in between is the fault: the
finger was already on the thumb while scrolling.
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from gesture_control import recording, replay  # noqa: E402
from gesture_control.interaction import Press  # noqa: E402


def main(paths):
    for path in paths:
        frames = [s for s in replay.replay(recording.load(path)) if s.facts is not None]
        ended, scrolling, scrolls, presses, found = None, False, 0, 0, []
        for i, step in enumerate(frames):
            if scrolling and not step.facts.scrolling:
                ended = i
            scrolls += step.facts.scrolling and not scrolling
            scrolling = step.facts.scrolling
            for command in step.commands:
                if not isinstance(command, Press):
                    continue
                presses += 1
                if ended is not None and step.t - frames[ended].t < 1.5:
                    during = [f.facts.index_ratio for f in frames[max(ended - 10, 0):ended] if f.hand_seen]
                    between = [f.facts.index_ratio for f in frames[ended:i] if f.hand_seen]
                    released = next((f.t for f in frames[i:] if not f.facts.pinched), step.t)
                    found.append((step.t, step.t - frames[ended].t, min(during, default=float("nan")),
                                  max(between, default=float("nan")), released - step.t))
        print(f"\n{path}: {scrolls} scrolls, {presses} presses, {len(found)} within 1.5 s of a scroll ending")
        for t, gap, lowest, opened, held in found:
            print(f"   {t:7.2f}s  {gap:4.2f}s after the scroll   index lowest during scroll {lowest:.2f},"
                  f" opened to {opened:.2f} in between   held {held:.2f}s")


if __name__ == "__main__":
    main(sys.argv[1:])
