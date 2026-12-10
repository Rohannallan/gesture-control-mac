"""Why the best tracker variant still fails on MOT17: misses by visibility and size, switches by cause.

    PYTHONPATH=. .venv/bin/python experiments/track_failures.py MOT17-02-FRCNN MOT17-13-FRCNN
"""

import sys
from collections import Counter, defaultdict
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))

import motmetrics  # noqa: E402
import numpy as np  # noqa: E402

import emergency.tracker as tracker_module  # noqa: E402
import kalman_motion  # noqa: E402
from mot_score import _iou, marked  # noqa: E402
from track_cache import replay  # noqa: E402

TAKES, TRAIN = Path("datasets/public/takes/mot17"), Path("datasets/public/mot/MOT17/train")


def visibility(sequence):
    seen = {}
    for line in (sequence / "gt" / "gt.txt").read_text().splitlines():
        f, n, *_ = line.split(",")
        seen[(int(f), int(n))] = float(line.split(",")[8])
    return seen


def main(names):
    tracker_module.TRACK_SURE_SCORE, tracker_module.TRACK_REFIND_LOOK = 0.6, 0.6
    kalman_motion.install()
    for name in names:
        sequence = TRAIN / name
        people, ignored = marked(sequence)
        seen = visibility(sequence)
        out = replay(TAKES / name, tracker_module.Tracker, "cache-crowd.pkl")
        raw = {index + 1: [b for b, s, *_ in boxes] for index, _, boxes in
               __import__("pickle").loads((TAKES / name / "cache-crowd.pkl").read_bytes())}
        raw_sure = {index + 1: [b for b, s, *_ in boxes if s >= 0.6] for index, _, boxes in
                    __import__("pickle").loads((TAKES / name / "cache-crowd.pkl").read_bytes())}
        ours = {index + 1: [(n, d.box) for n, d in found.items()] for index, _, found in out}
        acc = motmetrics.MOTAccumulator(auto_id=False)
        for frame in sorted(set(people) | set(ours)):
            truth = people.get(frame, [])
            found = [(n, b) for n, b in ours.get(frame, [])
                     if not any(_iou(b, x) >= 0.5 for x in ignored.get(frame, []))]
            d = np.full((len(truth), len(found)), np.nan)
            for r, (_, tb) in enumerate(truth):
                for c, (_, fb) in enumerate(found):
                    v = _iou(tb, fb)
                    if v >= 0.5:
                        d[r, c] = 1 - v
            acc.update([n for n, _ in truth], [n for n, _ in found], d, frameid=frame)
        events = acc.mot_events.reset_index()

        print(f"\n== {name}")
        misses = events[events.Type == "MISS"]
        why = Counter()
        for _, e in misses.iterrows():
            f, o = int(e.FrameId), int(e.OId)
            box = next(b for n, b in people[f] if n == o)
            if any(_iou(box, b) >= 0.5 for b in raw_sure.get(f, [])):
                why["finder had a sure box; tracker had not confirmed or lost it"] += 1
            elif any(_iou(box, b) >= 0.5 for b in raw.get(f, [])):
                why["finder had only an unsure box (score < 0.6)"] += 1
            elif any(_iou(box, b) >= 0.3 for b in raw.get(f, [])):
                why["finder's box near but drawn differently (IoU 0.3-0.5)"] += 1
            else:
                why["finder found nothing there"] += 1
        total = sum(people_count := [len(v) for v in people.values()])
        print(f"missed {len(misses)} of {total} marked person-frames ({len(misses) / total:.0%})")
        for k, v in why.most_common():
            print(f"   {v / len(misses):5.0%}  {k}")
        bands = defaultdict(lambda: [0, 0])
        heights = defaultdict(lambda: [0, 0])
        missed = {(int(e.FrameId), int(e.OId)) for _, e in misses.iterrows()}
        for f, plist in people.items():
            for n, b in plist:
                v = seen[(f, n)]
                band = "<25%" if v < .25 else "25-50%" if v < .5 else "50-75%" if v < .75 else ">75%"
                h = b[3] - b[1]
                hb = "<60px" if h < 60 else "60-120px" if h < 120 else "120-250px" if h < 250 else ">250px"
                for table, key in ((bands, band), (heights, hb)):
                    table[key][1] += 1
                    table[key][0] += (f, n) in missed
        print("   missed by visibility: " + "  ".join(f"{k} {a / t:.0%} of {t}" for k, (a, t) in sorted(bands.items())))
        print("   missed by height:     " + "  ".join(f"{k} {a / t:.0%} of {t}" for k, (a, t) in sorted(heights.items())))

        switches = events[events.Type.isin(["SWITCH", "TRANSFER", "ASCEND", "MIGRATE"])]
        last_match = {}
        causes = Counter()
        used_before = set()
        for _, e in events.iterrows():
            f, o, h = int(e.FrameId), e.OId, e.HId
            if e.Type in ("MATCH",):
                last_match[o] = f
                used_before.add(h)
            elif e.Type == "SWITCH":
                gap = f - last_match.get(o, f)
                v = seen.get((f, int(o)), 1)
                kind = "to another person's number (swap)" if h in used_before else "to a new number (split)"
                when = "after being lost > 1 s" if gap > 30 else "after a short gap" if gap > 1 else "while in view"
                box = next(b for n, b in people[f] if n == int(o))
                crowded = max((_iou(box, b) for n, b in people[f] if n != int(o)), default=0)
                causes[f"{kind}, {when}, {'overlapping another person' if crowded >= 0.2 else 'clear of others'}"] += 1
                last_match[o] = f
                used_before.add(h)
        print(f"switches {int((events.Type == 'SWITCH').sum())}:")
        for k, v in causes.most_common():
            print(f"   {v:4d}  {k}")


if __name__ == "__main__":
    main(sys.argv[1:])
