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
from track_cache import replay  # noqa: E402

TAKES = Path("datasets/public/takes/mot17")
TRAIN = Path("datasets/public/mot/MOT17/train")
SEQUENCES = ("MOT17-02-FRCNN", "MOT17-04-FRCNN", "MOT17-09-FRCNN")


def run(settings):
    settings = dict(settings)
    kalman = settings.pop("kalman", False)
    saved = {name: getattr(tracker_module, name) for name in settings}
    for name, value in settings.items():
        setattr(tracker_module, name, value)
    if kalman:
        import kalman_motion
        kalman_motion.install()
    try:
        rows = []
        for sequence in SEQUENCES:
            frames = [{"frame": index, "people": [{"track": n, "box": d.box} for n, d in people.items()]}
                      for index, _, people in replay(TAKES / sequence, tracker_module.Tracker)]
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
    cells = "  ".join(f"{r['idf1']:5.1%} {r['num_switches']:4.0f}sw {r['numbers_per_person']:4.2f}n" for r in rows)
    mean = sum(r["idf1"] for r in rows) / len(rows)
    kept = sum(r["idf1"] / (2 * r["recall"] * r["precision"] / (r["recall"] + r["precision"])) for r in rows) / len(rows)
    print(f"{name:34s} {cells}   mean IDF1 {mean:5.1%}  kept {kept:5.1%}", flush=True)


VARIANTS = {
    "baseline": {},
    "sure 0.6": {"TRACK_SURE_SCORE": 0.6},
    "kalman": {"kalman": True},
    "kalman, sure 0.6": {"kalman": True, "TRACK_SURE_SCORE": 0.6},
    "kalman, sure 0.6, keep 6 s": {"kalman": True, "TRACK_SURE_SCORE": 0.6, "TRACK_KEEP_S": 6.0},
    "kalman, sure 0.6, refind look 0.6": {"kalman": True, "TRACK_SURE_SCORE": 0.6, "TRACK_REFIND_LOOK": 0.6},
    "kalman, sure 0.6, match IoU 0.2": {"kalman": True, "TRACK_SURE_SCORE": 0.6, "TRACK_MATCH_IOU": 0.2},
}

if __name__ == "__main__":
    print(f"{'variant':34s} " + "  ".join(f"{s[6:8]:>18s}" for s in SEQUENCES))
    for name, settings in VARIANTS.items():
        show(name, run(settings))
