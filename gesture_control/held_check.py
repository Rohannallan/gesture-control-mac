"""The held-things check: does Ruby name what is in your hand, through each camera?

    .venv/bin/python -m gesture_control.held_check

Close GestureLayer first: the check opens the cameras itself (the Kreo at 1920x1080, the Mac's
camera at its usual size). It asks for one thing at a time, about 8 s each; hold it in your hand,
facing the cameras, turning it a little. Because it knows what you hold, it counts itself how often
each camera's close-up (held.py) named it right, and the highest score any wrong name reached,
which is where HELD_SURE_SCORE belongs. Nothing is recorded; the report is saved to
recordings/held-check-report.md.
"""

import collections
import statistics
import time
from pathlib import Path

import cv2

from gesture_control.capture import CameraUnavailable, LatestFrame, open_camera, present
from gesture_control.config import HELD_INTERVAL_S, HELD_MAYBE_SCORE, HELD_SURE_SCORE, WATCH_MODE, WATCH_MODEL_SIZE
from gesture_control.held import HeldLook
from gesture_control.perception import HandLandmarker, ThingClassifier

ROOT = Path(__file__).resolve().parent.parent
REPORT = ROOT / "recordings" / "held-check-report.md"
PHASE_S = 8.0
# What to hold, and the classifier's names that count as right for it.
THINGS = (
    ("nothing: an empty open hand", ()),
    ("a computer mouse", ("mouse",)),
    ("a TV remote", ("remote control",)),
    ("your phone", ("cellular telephone", "iPod", "hand-held computer")),
    ("a mug or cup", ("coffee mug", "cup", "measuring cup")),
    ("a bottle", ("water bottle", "pop bottle", "wine bottle", "beer bottle", "pill bottle", "water jug")),
    ("a book", ("book jacket", "comic book", "binder")),
)


def tally(rows):
    """{(thing, camera): (looks, right, middle score of right ones)} and the highest wrong score per camera."""
    table, wrong = {}, collections.defaultdict(float)
    for thing, camera, name, score in rows:
        right_names = dict(THINGS)[thing]
        looks, right, scores = table.get((thing, camera), (0, 0, []))
        if name in right_names:
            table[(thing, camera)] = (looks + 1, right + 1, scores + [score])
        else:
            table[(thing, camera)] = (looks + 1, right, scores)
            wrong[camera] = max(wrong[camera], score)
    return {key: (looks, right, statistics.median(scores) if scores else None)
            for key, (looks, right, scores) in table.items()}, dict(wrong)


def report(rows, names):
    table, wrong = tally(rows)
    lines = ["# Held-things check", "",
             f"Each look: the image classifier on a close-up of a hand (held.py). Now sure at {HELD_SURE_SCORE}, "
             f"'might be' from {HELD_MAYBE_SCORE}.", "",
             "| holding | camera | looks | named right | middle score when right |", "|---|---|---|---|---|"]
    for thing, _ in THINGS:
        for camera in names:
            looks, right, middle = table.get((thing, camera), (0, 0, None))
            lines.append(f"| {thing} | {names[camera]} | {looks} | {right} | {'' if middle is None else f'{middle:.2f}'} |")
    lines.append("")
    for camera, score in wrong.items():
        lines.append(f"Highest score of a wrong name through {names[camera]}: {score:.2f}.")
    lines += ["", "Most common names, per thing held:", ""]
    for thing, _ in THINGS:
        said = collections.Counter(name for held, _, name, _ in rows if held == thing).most_common(4)
        lines.append(f"- {thing}: " + (", ".join(f"{name} x{count}" for name, count in said) or "no hand seen"))
    return "\n".join(lines) + "\n"


def main():
    names = {"kreo": "the Kreo (1080p)", "mac": "the Mac's camera"}
    cameras = {}
    try:
        for choice in sorted(present()):
            cap = open_camera(choice, WATCH_MODE if choice == "kreo" else None)
            cameras[choice] = (cap, LatestFrame(cap), HandLandmarker(ROOT / "models" / "hand_landmarker.task"),
                               HeldLook(ThingClassifier(ROOT / "models" / "efficientnet_lite2.tflite")))
    except CameraUnavailable as error:
        print(error)
        return 1
    print("Cameras: " + ", ".join(names[choice] for choice in cameras) + ". Face them, hand in view.")
    rows, seqs = [], dict.fromkeys(cameras, 0)
    try:
        for thing, _ in THINGS:
            input(f"\nNext: hold {thing}. Press Enter when ready...")
            end, last = time.perf_counter() + PHASE_S, 0.0
            while time.perf_counter() < end:
                if time.perf_counter() - last < HELD_INTERVAL_S:
                    time.sleep(0.02)
                    continue
                last = time.perf_counter()
                for choice, (_, frames, hands, look) in cameras.items():
                    frame, stamp, seqs[choice] = frames.next(seqs[choice], 0.5)
                    if frame is None:
                        continue
                    frame = cv2.flip(frame, 1)
                    small = cv2.resize(frame, WATCH_MODEL_SIZE) if frame.shape[1] > WATCH_MODEL_SIZE[0] else frame
                    seen = hands.detect(small, stamp)
                    for held in look.detect(frame, stamp, tuple(hand.image_landmarks for hand in seen), choice).things:
                        rows.append((thing, choice, held.name, held.score))
            print(f"  {sum(1 for row in rows if row[0] == thing)} close-ups.")
    finally:
        for cap, frames, hands, look in cameras.values():
            frames.running = False
            cap.release()
            hands.close()
            look.close()
    text = report(rows, {choice: names[choice] for choice in cameras})
    REPORT.write_text(text, encoding="utf-8")
    print("\n" + text + f"\nSaved {REPORT}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
