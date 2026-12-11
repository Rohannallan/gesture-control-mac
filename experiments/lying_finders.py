"""Do the product's finder and the crowd finder find people lying on the floor? URFD's fall clips.

    PYTHONPATH=. .venv/bin/python experiments/lying_finders.py datasets/public/urfd

For every frame the authors label 1 (lying on the ground) or 0 (falling), and a sample of -1 frames
(not lying): does each finder report a box of score >= 0.5 (can start a track) and >= 0.3? URFD
clips have one person, so any box counts. URFD (CC BY-NC-SA) measured on this Mac only.

Each URFD video is the depth picture (left half) beside the colour picture (right half); the finders
read the colour half, enlarged to 640x480, as the product's public_falls does. Before 11 December 2026
they read both halves, and today's finder often boxed the person in the depth picture: every result in
the experiment logs before then is void. The finder trained here (finder_train) saw URFD frames that
came in with the public fall collection: its URFD results do not count.
"""

import sys
from collections import defaultdict
from pathlib import Path

import cv2

sys.path.insert(0, str(Path(__file__).parent))

from crowd_finder import CrowdFinder  # noqa: E402
from emergency.people import PeopleFinder  # noqa: E402
from emergency.public_falls import colour_half, labels  # noqa: E402
from emergency.people import _iou as _overlap  # noqa: E402


def ground(crowd_boxes, small_boxes, apart=0.3):
    """The crowd finder's boxes, kept as they are; a small-finder box overlapping one (IoU `apart`) only
    raises its score, and one overlapping none is added (plan step 2, 11 December 2026)."""
    kept = [list(item) for item in crowd_boxes]
    for box, score in small_boxes:
        same = [row for row in kept if _overlap(box, row[0]) >= apart]
        if same:
            best = max(same, key=lambda row: _overlap(box, row[0]))
            best[1] = max(best[1], score)
        else:
            kept.append([box, score])
    return [tuple(row) for row in kept]


def tracked(folder, crowd, small, every=3, often=(0, 1, 3), alive_s=0.5):
    """As live on a crowd camera: every `every`th frame read, the small finder on every `often`th read
    (0: never), the crowd tracker with looks. Share of read lying and not-lying frames where a tracked
    number is reported."""
    from emergency.people import Detection
    from emergency.reid import Looks
    from emergency.tracker import Tracker

    looks = Looks()
    tally = defaultdict(lambda: [0, 0, 0])
    for clip, frames in sorted(labels(folder).items()):
        trackers = {k: Tracker(looks, crowd=True) for k in often}
        video = cv2.VideoCapture(str(folder / f"{clip}-cam0.mp4"))
        index = read = 0
        while True:
            ok, frame = video.read()
            if not ok:
                break
            frame = colour_half(frame)
            index += 1
            if index % every:
                continue
            read += 1
            crowd_boxes = crowd.boxes(frame)
            small_boxes = small.boxes(frame) if any(k and read % k == 0 for k in often) else []
            label = frames.get(index)
            for k, tracker in trackers.items():
                boxes = ground(crowd_boxes, small_boxes) if k and read % k == 0 else crowd_boxes
                seen = tracker.step([Detection(box, score) for box, score in boxes], index / 30, frame)
                if label in (1, -1):
                    row = tally[(k, label)]
                    row[0] += bool(seen)
                    row[1] += 1
                    row[2] += any(track.confirmed and index / 30 - track.last_seen <= alive_s
                                  for track in tracker.tracks)
        video.release()
    for label, words in ((1, "lying on the ground"), (-1, "not lying")):
        for k in often:
            got, total, alive = tally[(k, label)]
            name = "crowd only" if not k else f"+ small every {k}"
            print(f"tracked {words:20s} {name:16s} seen this frame {got / total:5.0%}   "
                  f"numbered and seen in the last {alive_s} s {alive / total:5.0%}   ({total} frames)")


def main(folder, trained=None, mode=None):
    folder = Path(folder)
    product, crowd = PeopleFinder(), CrowdFinder(size=(608, 1088))
    if trained and mode == "tracked":
        return tracked(folder, crowd, CrowdFinder(size=(608, 1088), model=trained))
    if trained and mode == "ground":
        small = CrowdFinder(size=(608, 1088), model=trained)
        return tally_all(folder, {"crowd 608x1088": crowd.boxes, "small": small.boxes,
                                  "crowd + small": lambda frame: ground(crowd.boxes(frame), small.boxes(frame))})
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
            frame = colour_half(frame)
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
    main(*sys.argv[1:4])
