"""Each frame's people and looks, saved once, so tracker variants replay in seconds (fix plan part 1).

    PYTHONPATH=. .venv/bin/python experiments/track_cache.py datasets/public/takes/mot17/MOT17-02-FRCNN ...

Writes cache.pkl in each take: [(frame, timestamp_ns, [(box, score, points, point_scores, look)])].
Replay builds Detections from it and gives the tracker a look reader that returns the saved look.
"""

import pickle
import sys
from pathlib import Path

import cv2

from emergency.people import Detection, PeopleFinder
from emergency.reid import Looks


def build(take, finder, looks):
    import json

    times = [json.loads(line)["timestamp_ns"] for line in (take / "video-frames.jsonl").open()]
    video, rows = cv2.VideoCapture(str(take / "video.mp4")), []
    for index, stamp in enumerate(times):
        ok, frame = video.read()
        if not ok:
            break
        found = finder.find(frame)
        seen = looks.many(frame, [d.box for d in found]) if hasattr(looks, "many") else [looks(frame, d.box) for d in found]
        rows.append((index, stamp, [(d.box, d.score, d.points, d.point_scores, look) for d, look in zip(found, seen)]))
    video.release()
    (take / "cache.pkl").write_bytes(pickle.dumps(rows))
    print(take.name, len(rows), "frames", flush=True)


def replay(take, tracker_class, cache="cache.pkl", **settings):
    """[(frame, timestamp_ns, {number: Detection})] from the cache, through `tracker_class(looks, **settings)`."""
    rows = pickle.loads((take / cache).read_bytes())
    saved = {}

    def look(frame, box):
        return saved.get((frame, tuple(box)))

    tracker, out = tracker_class(look, **settings), []
    for index, stamp, people in rows:
        detections = []
        for box, score, points, point_scores, vector in people:
            saved[(index, tuple(box))] = vector
            detections.append(Detection(box, score, points, point_scores))
        out.append((index, stamp, tracker.step(detections, stamp / 1e9, index)))
    return out


if __name__ == "__main__":
    finder, looks = PeopleFinder(), Looks()
    for path in sys.argv[1:]:
        build(Path(path), finder, looks)
