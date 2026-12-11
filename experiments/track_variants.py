"""Tracker settings tried one at a time on the saved MOT17 frames, each scored (fix plan part 1).

    PYTHONPATH=. .venv/bin/python experiments/track_variants.py

Each variant sets tracker settings (the names in emergency/tracker.py) for one replay of
track_cache's saved frames; nothing in the product changes until a variant wins on all three
fixed-camera sequences.
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))

import emergency.tracker as tracker_module  # noqa: E402
from mot_score import score_frames  # noqa: E402

TAKES = Path("datasets/public/takes/mot17")
TRAIN = Path("datasets/public/mot/MOT17/train")
SEQUENCES = ("MOT17-02-FRCNN", "MOT17-04-FRCNN", "MOT17-09-FRCNN")
HELD_OUT = ("MOT17-05-FRCNN", "MOT17-10-FRCNN", "MOT17-11-FRCNN", "MOT17-13-FRCNN")
ALL = ("MOT17-02-FRCNN", "MOT17-04-FRCNN", "MOT17-05-FRCNN", "MOT17-09-FRCNN", "MOT17-10-FRCNN", "MOT17-11-FRCNN",
       "MOT17-13-FRCNN")


def replay_every(take, cache, every, start=0):
    """The finder read on every `every`th frame only, from frame `start`; between, each track seen on the
    last read frame is reported where its motion puts it. [(frame, [{track, box}])]."""
    import pickle

    from emergency.people import Detection

    rows = pickle.loads((take / cache).read_bytes())
    saved = {}
    tracker = tracker_module.Tracker(lambda frame, box: saved.get((frame, tuple(box))))
    out, last = [], {}
    for index, stamp, people in rows:
        now = stamp / 1e9
        if index % every == start % every:
            detections = []
            for box, score, points, point_scores, vector in people:
                saved[(index, tuple(box))] = vector
                detections.append(Detection(box, score, points, point_scores))
            found = tracker.step(detections, now, index)
            last = {number: track for track in tracker.tracks for number in [track.number] if number in found}
            out.append((index, [{"track": n, "box": d.box} for n, d in found.items()]))
        else:
            out.append((index, [{"track": n, "box": tuple(track.where(now))} for n, track in last.items()]))
    return out


def run(settings, sequences=SEQUENCES):
    settings = dict(settings)
    kalman = settings.pop("kalman", False)
    cache = settings.pop("cache", "cache.pkl")
    every = settings.pop("every", 1)
    start = settings.pop("start", 0)
    saved = {name: getattr(tracker_module, name) for name in settings}
    for name, value in settings.items():
        setattr(tracker_module, name, value)
    if kalman:
        import kalman_motion
        kalman_motion.install()
    try:
        rows = []
        for sequence in sequences:
            frames = [{"frame": index, "people": people}
                      for index, people in replay_every(TAKES / sequence, cache, every, start)]
            rows.append(score_frames(TRAIN / sequence, frames))
        return rows
    finally:
        if kalman:
            kalman_motion.remove()
        for name, value in saved.items():
            setattr(tracker_module, name, value)


def show(name, rows):
    """IDF1 counts misses too; `kept` is IDF1 over the detection F1 (recall and precision alone): how much
    of what is found keeps its number, 100% when no number ever changes."""
    cells = "  ".join(f"{r['idf1']:5.1%} {r['num_switches']:4.0f}sw {r['numbers_per_person']:4.2f}n "
                      f"R{r['recall']:4.0%} P{r['precision']:4.0%}" for r in rows)
    mean = sum(r["idf1"] for r in rows) / len(rows)
    kept = sum(r["idf1"] / (2 * r["recall"] * r["precision"] / (r["recall"] + r["precision"])) for r in rows) / len(rows)
    print(f"{name:34s} {cells}   mean IDF1 {mean:5.1%}  kept {kept:5.1%}", flush=True)


def steady(settings, sequences=ALL):
    """Mean IDF1 over `sequences`, read every `every`th frame from each of the `every` possible first frames,
    averaged: one replay moves by about 1.5 points from tiny box changes alone (11 December 2026), the
    average of the starts much less. (mean, [mean per start])."""
    every = settings.get("every", 1)
    means = []
    for start in range(every):
        rows = run({**settings, "start": start}, sequences)
        means.append(sum(r["idf1"] for r in rows) / len(rows))
    return sum(means) / len(means), means


VARIANTS = {
    "baseline": {},
    "crowd 896 (best so far)": {"cache": "cache-crowd.pkl", "TRACK_SURE_SCORE": 0.6, "TRACK_REFIND_LOOK": 0.6, "kalman": True},
    "crowd 608": {"cache": "cache-crowd-608.pkl", "TRACK_SURE_SCORE": 0.6, "TRACK_REFIND_LOOK": 0.6, "kalman": True},
    "crowd 512": {"cache": "cache-crowd-512.pkl", "TRACK_SURE_SCORE": 0.6, "TRACK_REFIND_LOOK": 0.6, "kalman": True},
    "crowd 896, every 2nd frame": {"cache": "cache-crowd.pkl", "every": 2, "TRACK_SURE_SCORE": 0.6, "TRACK_REFIND_LOOK": 0.6, "kalman": True},
    "crowd 608, every 2nd frame": {"cache": "cache-crowd-608.pkl", "every": 2, "TRACK_SURE_SCORE": 0.6, "TRACK_REFIND_LOOK": 0.6, "kalman": True},
    "crowd 512, every 2nd frame": {"cache": "cache-crowd-512.pkl", "every": 2, "TRACK_SURE_SCORE": 0.6, "TRACK_REFIND_LOOK": 0.6, "kalman": True},
    "crowd 608, every 3rd frame": {"cache": "cache-crowd-608.pkl", "every": 3, "TRACK_SURE_SCORE": 0.6, "TRACK_REFIND_LOOK": 0.6, "kalman": True},
}

if __name__ == "__main__":
    import argparse
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--held-out", action="store_true", help="MOT17 05, 10, 11, 13 (moving cameras, not tuned on)")
    parser.add_argument("--only", nargs="*", help="variant names to run")
    parser.add_argument("--sequences", nargs="*", help="MOT17 sequence numbers, such as 02 11")
    args = parser.parse_args()
    chosen = HELD_OUT if args.held_out else SEQUENCES
    if args.sequences:
        chosen = tuple(f"MOT17-{n}-FRCNN" for n in args.sequences)
    print(f"{'variant':34s} " + "  ".join(f"{s[6:8]:>18s}" for s in chosen))
    for name, settings in VARIANTS.items():
        if not args.only or name in args.only:
            show(name, run(settings, chosen))
