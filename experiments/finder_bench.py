"""Person finders against a judge, on sample frames of imported takes (real-world plan P7, part 1).

    PYTHONPATH=. .venv/bin/python experiments/finder_bench.py datasets/public/takes/* --every 2 --out bench.json

The judge is the largest finder (YOLOX-x at 640, its fixed size) run on the whole frame and on four overlapping
quarters, boxes merged: slow, and the best this Mac has. A judge box counts at score 0.5 or more.
Each candidate is scored on the same frames:
- found: judge people with a candidate box (score >= PEOPLE_MIN_SCORE) overlapping at IoU 0.5,
  split by the person's height in the 1280-wide frame: small < 60 px, medium 60-150, large > 150;
- extra: candidate boxes that overlap no judge box (score >= 0.3) at IoU 0.3;
- ms: the candidate's time per frame on the CPU.
The judge is checked by eye on drawn frames (--draw), never trusted blind.
"""

import argparse
import json
import time
from pathlib import Path

import cv2
import numpy as np
from rtmlib import YOLOX

from gesture_control.config import PEOPLE_MIN_SCORE

MODELS = Path(__file__).resolve().parent.parent / "models"
TINY = "yolox_tiny_8xb8-300e_humanart-6f3252f9.onnx"
MEDIUM = "yolox_m_8xb8-300e_humanart-c2c7a14a.onnx"
LARGE = "yolox_x_8xb8-300e_humanart-a39d44ed.onnx"
JUDGE_SCORE = 0.5
SIZES = (("small", 0, 60), ("medium", 60, 150), ("large", 150, 1e9))


def finder(name, size):
    return YOLOX(str(MODELS / name), model_input_size=(size, size), backend="onnxruntime", device="cpu")


def boxes(model, frame, offset=(0, 0)):
    image, ratio = model.preprocess(frame)
    found = model.inference(image)[0][0]
    return [(x1 / ratio + offset[0], y1 / ratio + offset[1], x2 / ratio + offset[0], y2 / ratio + offset[1], s)
            for x1, y1, x2, y2, s in found if s > 0]


def tiled(model, frame):
    """Whole frame plus four overlapping quarters (a third overlap), merged by keeping the higher score."""
    h, w = frame.shape[:2]
    found = boxes(model, frame)
    th, tw = int(h * 0.6), int(w * 0.6)
    for y in (0, h - th):
        for x in (0, w - tw):
            found += boxes(model, frame[y:y + th, x:x + tw], (x, y))
    return merge(found)


def iou(a, b):
    x = max(0.0, min(a[2], b[2]) - max(a[0], b[0]))
    y = max(0.0, min(a[3], b[3]) - max(a[1], b[1]))
    union = (a[2] - a[0]) * (a[3] - a[1]) + (b[2] - b[0]) * (b[3] - b[1]) - x * y
    return x * y / union if union > 0 else 0.0


def inside(a, b):
    """How much of box a lies inside box b."""
    x = max(0.0, min(a[2], b[2]) - max(a[0], b[0]))
    y = max(0.0, min(a[3], b[3]) - max(a[1], b[1]))
    area = (a[2] - a[0]) * (a[3] - a[1])
    return x * y / area if area > 0 else 0.0


def merge(found):
    """Highest score first; a box mostly overlapping a kept one (IoU 0.5, or 80% inside: a person cut
    by a quarter's edge) is the same person."""
    kept = []
    for box in sorted(found, key=lambda item: -item[4]):
        if not any(iou(box, other) >= 0.5 or inside(box, other) >= 0.8 for other in kept):
            kept.append(box)
    return kept


def score(judge, found):
    people = [box for box in judge if box[4] >= JUDGE_SCORE]
    candidate = [box for box in found if box[4] >= PEOPLE_MIN_SCORE]
    result = {name: [0, 0] for name, _, _ in SIZES}
    used = set()
    for person in people:
        tall = person[3] - person[1]
        name = next(name for name, low, high in SIZES if low <= tall < high)
        result[name][1] += 1
        best = max(((iou(person, box), i) for i, box in enumerate(candidate) if i not in used), default=(0, None))
        if best[0] >= 0.5:
            used.add(best[1])
            result[name][0] += 1
    loose = [box for box in judge if box[4] >= 0.3]
    extra = sum(1 for box in candidate if not any(iou(box, other) >= 0.3 for other in loose))
    return result, extra


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("takes", nargs="+", type=Path)
    parser.add_argument("--every", type=float, default=2.0, help="seconds between sample frames")
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--draw", type=Path, help="folder for frames with the judge's boxes drawn")
    parser.add_argument("--only", nargs="+", help="candidates to run, by name")
    args = parser.parse_args(argv)
    judge = finder(LARGE, 640)
    from emergency.people import PeopleFinder

    product = PeopleFinder()
    candidates = {"tiny 416 (before)": (finder(TINY, 416), False), "tiny 416 tiled": (finder(TINY, 416), True),
                  "medium 640": (finder(MEDIUM, 640), False), "medium 640 tiled": (finder(MEDIUM, 640), True),
                  "product (people.py)": (product, None)}
    if args.only:
        candidates = {name: value for name, value in candidates.items() if name in args.only}
    results = {}
    for take in args.takes:
        video = cv2.VideoCapture(str(take / "video.mp4"))
        fps, frames = video.get(cv2.CAP_PROP_FPS), int(video.get(cv2.CAP_PROP_FRAME_COUNT))
        rows = []
        for index in range(0, frames, max(1, int(fps * args.every))):
            video.set(cv2.CAP_PROP_POS_FRAMES, index)
            ok, frame = video.read()
            if not ok:
                break
            truth = tiled(judge, frame)
            row = {"frame": index, "people": int(sum(box[4] >= JUDGE_SCORE for box in truth))}
            for name, (model, tiles) in candidates.items():
                start = time.perf_counter()
                if tiles is None:
                    found = [(*box, score) for box, score in model.boxes(frame)]
                else:
                    found = tiled(model, frame) if tiles else boxes(model, frame)
                ms = (time.perf_counter() - start) * 1000
                found_by_size, extra = score(truth, found)
                row[name] = {"found": found_by_size, "extra": int(extra), "ms": round(ms, 1)}
            rows.append(row)
            if args.draw:
                args.draw.mkdir(parents=True, exist_ok=True)
                tiny = [(*box, score) for box, score in product.boxes(frame)]
                for box in truth:
                    if box[4] >= JUDGE_SCORE:
                        cv2.rectangle(frame, (int(box[0]), int(box[1])), (int(box[2]), int(box[3])), (0, 255, 0), 2)
                for box in tiny:
                    if box[4] >= PEOPLE_MIN_SCORE:
                        cv2.rectangle(frame, (int(box[0]) + 2, int(box[1]) + 2), (int(box[2]) - 2, int(box[3]) - 2),
                                      (0, 0, 255), 1)
                cv2.imwrite(str(args.draw / f"{take.name}-{index:05d}.jpg"), frame)
        video.release()
        results[take.name] = rows
        print(take.name, len(rows), "frames", flush=True)
    args.out.write_text(json.dumps(results))
    report(results)
    return 0


def report(results):
    names = [key for key in next(iter(results.values()))[0] if key not in ("frame", "people")]
    print(f"{'take':28s} {'people/frame':>12s}  " + "  ".join(f"{name:>26s}" for name in names))
    totals = {name: {size: [0, 0] for size, _, _ in SIZES} | {"extra": 0, "ms": []} for name in names}
    for take, rows in results.items():
        cells = []
        for name in names:
            got = sum(row[name]["found"][size][0] for row in rows for size, _, _ in SIZES)
            of = sum(row[name]["found"][size][1] for row in rows for size, _, _ in SIZES)
            for row in rows:
                for size, _, _ in SIZES:
                    totals[name][size][0] += row[name]["found"][size][0]
                    totals[name][size][1] += row[name]["found"][size][1]
                totals[name]["extra"] += row[name]["extra"]
                totals[name]["ms"].append(row[name]["ms"])
            cells.append(f"{got / of if of else 1:6.0%} found {sum(r[name]['extra'] for r in rows):4d} extra")
        people = sum(row["people"] for row in rows) / len(rows)
        print(f"{take:28s} {people:12.1f}  " + "  ".join(f"{cell:>26s}" for cell in cells))
    print("\nAll takes, found by size (small <60 px, medium 60-150, large >150 tall), extra boxes, ms per frame:")
    for name in names:
        t = totals[name]
        parts = "  ".join(f"{size} {t[size][0]}/{t[size][1]} ({t[size][0] / max(t[size][1], 1):.0%})"
                          for size, _, _ in SIZES)
        print(f"  {name:18s} {parts}  extra {t['extra']}  {np.median(t['ms']):.0f} ms")


if __name__ == "__main__":
    raise SystemExit(main())
