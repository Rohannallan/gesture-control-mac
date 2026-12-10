"""Our tracker on MOT17's marked sequences, scored against their marked identities (fix plan part 0).

    PYTHONPATH=. .venv/bin/python experiments/mot_score.py datasets/public/mot/MOT17/train --static

Each sequence's pictures become a take (import_video, at the sequence's own frame rate and size),
emergency.track_take runs on it unchanged, and motmetrics scores its boxes against the marked
pedestrians (class 1, marked as counted) at IoU 0.5. Boxes over people the benchmark leaves out
(distractors, reflections, people on vehicles, static persons) are not counted against us.
MOT17 (CC BY-NC-SA 3.0): measured on this Mac only.

Scores: IDF1 (how well each person keeps one number), MOTA, ID switches, recall, precision, and
numbers per marked person. --static keeps the three fixed-camera sequences (02, 04, 09).
"""

import argparse
import configparser
import json
from collections import defaultdict
from pathlib import Path

import motmetrics
import numpy as np

from emergency.import_video import import_video
from emergency.track_take import read_tracks

STATIC = ("MOT17-02-FRCNN", "MOT17-04-FRCNN", "MOT17-09-FRCNN")
_IGNORED = {2, 7, 8, 12}  # person on vehicle, static person, distractor, reflection


def marked(sequence):
    """{frame: [(id, (x1, y1, x2, y2))]} people to find, and {frame: [box]} people to ignore."""
    people, ignored = defaultdict(list), defaultdict(list)
    for line in (sequence / "gt" / "gt.txt").read_text().splitlines():
        frame, number, x, y, w, h, counted, kind, _ = line.split(",")[:9]
        box = (float(x), float(y), float(x) + float(w), float(y) + float(h))
        if int(kind) == 1 and int(counted) == 1:
            people[int(frame)].append((int(number), box))
        elif int(kind) in _IGNORED:
            ignored[int(frame)].append(box)
    return people, ignored


def _iou(a, b):
    x = max(0.0, min(a[2], b[2]) - max(a[0], b[0]))
    y = max(0.0, min(a[3], b[3]) - max(a[1], b[1]))
    union = (a[2] - a[0]) * (a[3] - a[1]) + (b[2] - b[0]) * (b[3] - b[1]) - x * y
    return x * y / union if union > 0 else 0.0


def score(sequence, take):
    _, frames = read_tracks(take / "tracks-video.jsonl")
    return score_frames(sequence, frames)


def score_frames(sequence, frames):
    """Scores [{frame, people: [{track, box}]}] (frames counted from 0) against the sequence's marks."""
    people, ignored = marked(sequence)
    ours = {frame["frame"] + 1: frame["people"] for frame in frames}  # MOT counts frames from 1
    accumulator = motmetrics.MOTAccumulator(auto_id=True)
    for frame in sorted(set(people) | set(ours)):
        truth = people.get(frame, [])
        found = [p for p in ours.get(frame, [])
                 if not any(_iou(p["box"], box) >= 0.5 for box in ignored.get(frame, []))]
        distances = np.full((len(truth), len(found)), np.nan)  # motmetrics' own needs numpy < 2
        for row, (_, box) in enumerate(truth):
            for column, person in enumerate(found):
                shared = _iou(box, person["box"])
                if shared >= 0.5:
                    distances[row, column] = 1 - shared
        accumulator.update([n for n, _ in truth], [p["track"] for p in found], distances)
    metrics = motmetrics.metrics.create().compute(
        accumulator, metrics=["idf1", "mota", "num_switches", "recall", "precision", "num_unique_objects"],
        name=sequence.name)
    numbers = len({p["track"] for frame in frames for p in frame["people"]})
    row = {key: float(metrics[key].iloc[0]) for key in metrics.columns}
    row["numbers_per_person"] = numbers / row["num_unique_objects"]
    return row


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("train", type=Path)
    parser.add_argument("--static", action="store_true")
    parser.add_argument("--takes", type=Path, default=Path("datasets/public/takes/mot17"))
    parser.add_argument("--score-only", action="store_true", help="score tracks already made, track nothing")
    args = parser.parse_args(argv)
    from emergency.track_take import main as track

    results = {}
    for sequence in sorted(args.train.glob("MOT17-*-FRCNN")):
        if args.static and sequence.name not in STATIC:
            continue
        take = args.takes / sequence.name
        if not args.score_only and not (take / "tracks-video.jsonl").exists():
            info = configparser.ConfigParser()
            info.read(sequence / "seqinfo.ini")
            fps, width = int(info["Sequence"]["frameRate"]), int(info["Sequence"]["imWidth"])
            import_video(sequence, args.takes, place="street", name=sequence.name, fps=fps, width=width,
                         frames_from=sequence / "img1" / "%06d.jpg")
            track([str(take), "--no-review"])
        results[sequence.name] = score(sequence, take)
        row = results[sequence.name]
        print(f"{sequence.name}: IDF1 {row['idf1']:.1%}  MOTA {row['mota']:.1%}  switches {row['num_switches']:.0f}  "
              f"recall {row['recall']:.1%}  precision {row['precision']:.1%}  "
              f"numbers per person {row['numbers_per_person']:.2f}", flush=True)
    (args.takes / "scores.json").write_text(json.dumps(results, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
