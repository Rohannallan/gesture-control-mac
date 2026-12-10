"""Do the product's finder and the crowd finder find people lying on the floor? URFD's fall clips.

    PYTHONPATH=. .venv/bin/python experiments/lying_finders.py datasets/public/urfd

For every frame the authors label 1 (lying on the ground) or 0 (falling), and a sample of -1 frames
(not lying): does each finder report a box of score >= 0.5 (can start a track) and >= 0.3? URFD
clips have one person, so any box counts. URFD (CC BY-NC-SA) measured on this Mac only.
"""

import sys
from collections import defaultdict
from pathlib import Path

import cv2

sys.path.insert(0, str(Path(__file__).parent))

from crowd_finder import CrowdFinder  # noqa: E402
from emergency.people import PeopleFinder  # noqa: E402
from emergency.public_falls import labels  # noqa: E402
from emergency.people import _iou as _overlap  # noqa: E402


def main(folder, trained=None):
    folder = Path(folder)
    product, crowd = PeopleFinder(), CrowdFinder(size=(608, 1088))
    if trained:
        mine = CrowdFinder(size=(608, 1088), model=trained)
        finders = {"product today": product.boxes, f"trained {Path(trained).stem}": mine.boxes}
        return tally_all(folder, finders)

    def whole(frame):
        return [(tuple(found[:4]), float(found[4])) for found in product._look(frame)]

    def union(*lists):
        """Boxes of several finders; boxes overlapping at IoU 0.5 are one person, at their best score."""
        kept = []
        for box, score in sorted((item for found in lists for item in found), key=lambda item: -item[1]):
            if not any(_overlap(box, other) >= 0.5 for other, _ in kept):
                kept.append((box, score))
        return kept

    finders = {"product today": product.boxes, "crowd 608x1088": crowd.boxes,
               "crowd + product whole": lambda frame: union(crowd.boxes(frame), whole(frame)),
               "crowd + product today": lambda frame: union(crowd.boxes(frame), product.boxes(frame))}
    return tally_all(folder, finders)


def tally_all(folder, finders):
    tally = defaultdict(lambda: [0, 0, 0])  # (finder, label): sure, any, frames
    for clip, frames in sorted(labels(folder).items()):
        video = cv2.VideoCapture(str(folder / f"{clip}-cam0.mp4"))
        index = 0
        while True:
            ok, frame = video.read()
            if not ok:
                break
            index += 1
            label = frames.get(index)
            if label is None or label == 0 or (label == -1 and index % 10):
                continue
            for name, boxes in finders.items():
                found = boxes(frame)
                row = tally[(name, label)]
                row[0] += any(score >= 0.5 for _, score in found)
                row[1] += any(score >= 0.3 for _, score in found)
                row[2] += 1
        video.release()
    for label, words in ((1, "lying on the ground"), (-1, "not lying")):
        for name in finders:
            sure, any_, total = tally[(name, label)]
            print(f"{words:20s} {name:16s} box >= 0.5: {sure / total:5.0%}   box >= 0.3: {any_ / total:5.0%}   ({total} frames)")


if __name__ == "__main__":
    main(*sys.argv[1:3])
