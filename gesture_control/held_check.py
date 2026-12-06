"""The held-things check: teach Ruby your things, then see how well she knows them, per camera.

    .venv/bin/python -m gesture_control.held_check

Close GestureLayer first: the check opens the cameras itself (the Kreo at 1920x1080, the Mac's
camera at its usual size). First it learns your empty hand and each thing you name (about 6 s
each, held up and turned slowly). Then it asks for each again, and for one thing you did not
teach, and counts how often each camera's close-up was named right, wrongly, or not at all at
THING_MATCH and THING_MARGIN, with the similarities that set them. At the end you choose whether
Ruby keeps what was taught. Nothing is recorded; the report is saved to
recordings/held-check-report.md.
"""

import collections
import statistics
import tempfile
import time
from pathlib import Path

import cv2

from gesture_control.capture import CameraUnavailable, LatestFrame, open_camera, present
from gesture_control.config import HELD_INTERVAL_S, THING_LOOKS, THING_MARGIN, THING_MATCH, WATCH_MODE, WATCH_MODEL_SIZE
from gesture_control.held import HeldLook
from gesture_control.perception import HandLandmarker, ThingEmbedder
from gesture_control.things import EMPTY, Things

ROOT = Path(__file__).resolve().parent.parent
REPORT = ROOT / "recordings" / "held-check-report.md"
TEACH_S, TEST_S = 6.0, 8.0
UNTAUGHT = "something you did not teach"
NAMES = {"kreo": "the Kreo (1080p)", "mac": "the Mac's camera"}


def tally(rows):
    """{(held, camera): Counter of outcomes} and per camera the similarities: to the right thing, and the
    highest to a wrong one. `rows`: (held, camera, named or None, {taught name: similarity})."""
    outcomes = collections.defaultdict(collections.Counter)
    right, wrong = collections.defaultdict(list), collections.defaultdict(float)
    for held, camera, named, similar in rows:
        truth = held if held not in (UNTAUGHT,) else None
        outcomes[(held, camera)]["right" if named == (None if truth == EMPTY else truth) else
                                 "none" if named is None else "wrong"] += 1
        for name, value in similar.items():
            if name == truth and name != EMPTY:
                right[camera].append(value)
            elif name != EMPTY:
                wrong[camera] = max(wrong[camera], value)
    return outcomes, right, wrong


def report(rows, cameras, taught):
    outcomes, right, wrong = tally(rows)
    lines = ["# Held-things check", "", f"Taught: {', '.join(taught)}. A close-up is a thing at {THING_MATCH} "
             f"similarity and {THING_MARGIN} above the empty hand.", "",
             "| holding | camera | looks | right | wrong | none |", "|---|---|---|---|---|---|"]
    for held in [EMPTY, *taught, UNTAUGHT]:
        for camera in cameras:
            seen = outcomes.get((held, camera), collections.Counter())
            lines.append(f"| {held} | {NAMES[camera]} | {sum(seen.values())} | {seen['right']} | {seen['wrong']} | "
                         f"{seen['none']} |")
    lines.append("")
    lines.append('For the empty hand and the untaught thing, "right" means none was named.')
    for camera in cameras:
        if right[camera]:
            lines.append(f"Through {NAMES[camera]}: similarity to the right thing, middle "
                         f"{statistics.median(right[camera]):.2f}, lowest {min(right[camera]):.2f}; highest to a "
                         f"wrong thing {wrong[camera]:.2f}.")
    return "\n".join(lines) + "\n"


def main():
    cameras = {}
    try:
        for choice in sorted(present()):
            cap = open_camera(choice, WATCH_MODE if choice == "kreo" else None)
            cameras[choice] = (cap, LatestFrame(cap), HandLandmarker(ROOT / "models" / "hand_landmarker.task"))
    except CameraUnavailable as error:
        print(error)
        return 1
    folder = tempfile.TemporaryDirectory()
    trial = Things(Path(folder.name) / "things.json")
    looker = HeldLook(ThingEmbedder(ROOT / "models" / "mobilenet_v3_large_embedder.tflite"), trial)
    seqs = dict.fromkeys(cameras, 0)

    def looks(seconds):
        """Every close-up of every camera for `seconds`, as (camera, HeldThing)."""
        found, end, last = [], time.perf_counter() + seconds, 0.0
        while time.perf_counter() < end:
            if time.perf_counter() - last < HELD_INTERVAL_S:
                time.sleep(0.02)
                continue
            last = time.perf_counter()
            for choice, (_, frames, hands) in cameras.items():
                frame, stamp, seqs[choice] = frames.next(seqs[choice], 0.5)
                if frame is None:
                    continue
                frame = cv2.flip(frame, 1)
                small = cv2.resize(frame, WATCH_MODEL_SIZE) if frame.shape[1] > WATCH_MODEL_SIZE[0] else frame
                seen = hands.detect(small, stamp)
                found += [(choice, thing) for thing in
                          looker.detect(frame, stamp, tuple(hand.image_landmarks for hand in seen), choice).things]
        return found

    print("Cameras: " + ", ".join(NAMES[choice] for choice in cameras) + ". Face them, hand in view.")
    taught, rows = [], []
    try:
        print("\nPart 1: teaching.")
        names = [EMPTY]
        while True:
            name = input("Name a thing to teach (for example: remote, mouse, phone, mug), or Enter to finish: ")
            if not name.strip():
                break
            names.append(name.strip().lower())
        for name in names:
            input(f"\nHold {'your empty hand, open' if name == EMPTY else 'your ' + name} up, turning it slowly. "
                  f"Enter to start...")
            found = looks(TEACH_S)
            per_camera = collections.defaultdict(list)
            for camera, thing in found:
                per_camera[camera].append((camera, thing.vector))
            for camera, pairs in per_camera.items():
                trial.teach(name, pairs[::max(1, len(pairs) // THING_LOOKS)][:THING_LOOKS])
            print("  Learnt through " + (", ".join(NAMES[camera] for camera in per_camera) or "no camera: no hand seen"))
            if name != EMPTY and per_camera:
                taught.append(name)
        print("\nPart 2: testing.")
        for held in [EMPTY, *taught, UNTAUGHT]:
            input(f"\nHold {'your empty hand' if held == EMPTY else held if held == UNTAUGHT else 'your ' + held} up. "
                  f"Enter to start...")
            for camera, thing in looks(TEST_S):
                similar = {name: trial.match_one(name, camera, thing.vector) for name in [EMPTY, *taught]}
                rows.append((held, camera, thing.name, {name: value for name, value in similar.items()
                                                         if value is not None}))
    finally:
        for cap, frames, hands in cameras.values():
            frames.running = False
            cap.release()
            hands.close()
        looker.close()
    text = report(rows, list(cameras), taught)
    REPORT.write_text(text, encoding="utf-8")
    print("\n" + text + f"\nSaved {REPORT}")
    if taught and input("\nKeep these things for Ruby? (y/n): ").strip().lower().startswith("y"):
        keep = Things()
        for name in [EMPTY, *taught]:
            keep.forget(name)
            keep.teach(name, trial.looks_of(name))
        print("Kept. Ruby knows: " + ", ".join(keep.names()))
    folder.cleanup()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
