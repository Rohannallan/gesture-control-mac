"""Does the closer look at the hands find what is held? A live check, on this Mac's camera.

    .venv/bin/python -m gesture_control.object_check              # 60 s
    .venv/bin/python -m gesture_control.object_check --seconds 90

Hold things up one after another, about 10 s each, in your hand in view: a mouse, a remote, a
phone, a cup, a bottle, a book. Twice a second the detector looks at the frame alone, and at the
frame with a closer look at each hand (OBJECT_HAND_ZOOM); the check counts, for each thing, how
often each way saw it in a hand. Nothing is recorded or kept but the counts, which are printed.
"""

import argparse
import collections
import time
from pathlib import Path

import cv2

from gesture_control.capture import open_camera
from gesture_control.config import OBJECT_MIN_SCORE, OBJECTS_INTERVAL_S
from gesture_control.perception import HandLandmarker, ObjectDetector, hand_box

ROOT = Path(__file__).resolve().parent.parent


def in_hand(sightings, hands):
    """{name: best score} of the sightings with a hand point inside their box."""
    held = {}
    for sighting in sightings:
        if sighting.name == "person":
            continue
        if any(sighting.x <= point.x <= sighting.x + sighting.width and sighting.y <= point.y <= sighting.y + sighting.height
               for hand in hands for point in hand.image_landmarks):
            held[sighting.name] = max(held.get(sighting.name, 0.0), sighting.score)
    return held


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--seconds", type=float, default=60.0)
    args = parser.parse_args(argv)
    hands_model = HandLandmarker(ROOT / "models" / "hand_landmarker.task")
    frame_only, closer = ObjectDetector(ROOT / "models" / "efficientdet_lite2.tflite"), \
        ObjectDetector(ROOT / "models" / "efficientdet_lite2.tflite")
    camera = open_camera()
    counts = {"frame alone": collections.Counter(), "with the closer look": collections.Counter()}
    best = {way: collections.defaultdict(float) for way in counts}
    looks, with_hands, start, last = 0, 0, time.perf_counter(), 0.0
    print(f"Hold things in your hand in view, about 10 s each. {args.seconds:.0f} s...", flush=True)
    try:
        while time.perf_counter() - start < args.seconds:
            ok, frame = camera.read()
            now = time.perf_counter()
            if not ok or now - last < OBJECTS_INTERVAL_S:
                continue
            last = now
            frame = cv2.flip(frame, 1)  # as the app sees it
            hands = hands_model.detect(frame, now)
            looks += 1
            if not hands:
                continue
            with_hands += 1
            boxes = tuple(hand_box(hand.image_landmarks) for hand in hands)
            for way, seen in (("frame alone", frame_only.detect(frame, now).objects),
                              ("with the closer look", closer.detect(frame, now, boxes).objects)):
                for name, score in in_hand(seen, hands).items():
                    counts[way][name] += 1
                    best[way][name] = max(best[way][name], score)
    finally:
        camera.release()
        for model in (hands_model, frame_only, closer):
            model.close()
    print(f"\n{looks} looks, {with_hands} with a hand in view. In a hand, at a score of {OBJECT_MIN_SCORE} or more:\n")
    names = sorted(set(counts["frame alone"]) | set(counts["with the closer look"]),
                   key=lambda name: -counts["with the closer look"][name])
    print(f"{'thing':15s} {'frame alone':>20s} {'with the closer look':>24s}")
    for name in names:
        alone, close = counts["frame alone"][name], counts["with the closer look"][name]
        print(f"{name:15s} {alone:5d} looks, best {best['frame alone'][name]:.2f} "
              f"{close:8d} looks, best {best['with the closer look'][name]:.2f}")
    if not names:
        print("Nothing was seen in a hand either way.")


if __name__ == "__main__":
    main()
