"""Record video for the dataset, only after everyone in view has agreed (owner, 9 December 2026).

    .venv/bin/python -m emergency.dataset_recorder --take corner-group-01 --place home \\
        --camera mac=desk --camera kreo=corner_high --people "Rohan, Asha, Kiran" --light normal \\
        --note "three people, one lies on the floor near the bed"

Each person named is asked, one by one, and must type yes. Then: is anyone else in view, or likely
to walk in, who has not agreed? Any no stops before a camera opens.

While recording, a preview shows every camera. Keys:
  o  onset: the moment the acted emergency begins
  e  end: the emergency is over (the person is up, or helped)
  m  mark: anything worth finding later
  q  stop and save

A take is one folder in datasets/ (git-ignored, never uploaded): per camera an H.264 video and a
line per frame with its monotonic timestamp, then annotations.jsonl and manifest.json (place,
camera positions, sizes, light, people count, consent). The video is for the dataset only: live
monitoring keeps body points and events (docs/realworld/SCOPE.md §10).
"""

import argparse
import json
import re
import shutil
import threading
import time
from datetime import datetime
from pathlib import Path

import cv2
import numpy as np

DATASETS = Path(__file__).resolve().parent.parent / "datasets"
PLACES = ("home", "care_home", "hospital_ward", "gym", "classroom", "office", "street", "lab")
POSITIONS = ("desk", "eye_level", "corner_high", "ceiling", "floor_level", "side")
LIGHTS = ("bright", "normal", "dim", "dark_ir", "backlit")
# Asked of each camera in turn: 60 frames a second where it can (a fall takes well under a second;
# saving two cameras at once took 12.5 ms a frame on this Mac, under 60's 16.7 ms), else 30, else
# the camera's own mode.
SIZES = ((1280, 720, 60), (1280, 720, 30))
KEYS = {ord("o"): "onset", ord("e"): "end", ord("m"): "mark"}
CONSENT_WORDS = ("I agree to be filmed for the emergency-monitoring dataset. The video stays on this "
                 "Mac, is used only to build and test the system, and is deleted if I ask.")


def consent(names, ask=input):
    """True only when every named person, and the question about anyone else, says yes."""
    if not names:
        print("Name everyone who will be in view (--people).")
        return False
    print(CONSENT_WORDS)
    for name in names:
        if ask(f"{name}, do you agree? Type yes: ").strip().lower() != "yes":
            print(f"{name} did not agree. Nothing is recorded.")
            return False
    if ask("Is anyone else in view, or likely to walk in, who has not agreed? Type no: ").strip().lower() != "no":
        print("Someone in view has not agreed. Nothing is recorded.")
        return False
    return True


def take_folder(take, now=None, root=DATASETS):
    if not re.fullmatch(r"[a-z0-9][a-z0-9-]{0,60}", take):
        raise ValueError("take: lower-case letters, digits and hyphens")
    folder = root / f"{(now or datetime.now()).strftime('%Y-%m-%d')}-{take}"
    if folder.exists():
        raise FileExistsError(f"{folder} exists; choose another take name")
    return folder


class CameraTake:
    """One camera's video and frame times. `camera` has read(timeout) -> (ok, frame) and release()."""

    def __init__(self, label, position, camera, folder, fps):
        self.label, self.position, self.camera = label, position, camera
        self.video_path = folder / f"{label}.mp4"
        self.times_path = folder / f"{label}-frames.jsonl"
        self.fps, self.frames, self.size, self.latest = fps, 0, None, None
        self._first_ns = self._last_ns = 0
        self._writer, self._times = None, open(self.times_path, "w", encoding="utf-8")
        self._stop = threading.Event()
        self.thread = threading.Thread(target=self._run, name=f"record-{label}", daemon=True)

    def _run(self):
        while not self._stop.is_set():
            ok, frame = self.camera.read(timeout=1.0)
            if not ok:
                continue
            stamp = time.monotonic_ns()
            self._first_ns = self._first_ns or stamp
            self._last_ns = stamp
            if self._writer is None:
                height, width = frame.shape[:2]
                self.size = (width, height)
                self._writer = cv2.VideoWriter(str(self.video_path), cv2.VideoWriter_fourcc(*"avc1"), self.fps,
                                               self.size)
            self._writer.write(frame)
            self._times.write(json.dumps({"frame": self.frames, "timestamp_ns": stamp}) + "\n")
            self.frames += 1
            self.latest = frame

    def start(self):
        self.thread.start()

    def fps_kept(self):
        """Frames saved per second, from the first frame's time to the last; None under two frames."""
        if self.frames < 2:
            return None
        return round((self.frames - 1) / ((self._last_ns - self._first_ns) / 1e9), 1)

    def stop(self):
        self._stop.set()
        if self.thread.is_alive():
            self.thread.join(timeout=3.0)
        if self._writer is not None:
            self._writer.release()
        self._times.close()
        self.camera.release()


def preview(takes, width=480):
    """The cameras side by side, each scaled to `width`, labelled."""
    tiles = []
    for take in takes:
        frame = take.latest
        if frame is None:
            tiles.append(np.zeros((270, width, 3), np.uint8))
            continue
        tile = cv2.resize(frame, (width, int(frame.shape[0] * width / frame.shape[1])))
        cv2.putText(tile, f"{take.label} ({take.position}) {take.frames}", (8, 24), cv2.FONT_HERSHEY_SIMPLEX, 0.6,
                    (0, 0, 255), 2)
        tiles.append(tile)
    height = max(tile.shape[0] for tile in tiles)
    return np.hstack([np.pad(tile, ((0, height - tile.shape[0]), (0, 0), (0, 0))) for tile in tiles])


def manifest(args, names, takes, started, ended):
    return {
        "take": args.take, "place": args.place, "light": args.light, "note": args.note,
        "people_count": len(names),
        "consent": {"names": names, "words": CONSENT_WORDS, "given_at": started},
        "started_at": started, "ended_at": ended,
        "cameras": [{"label": take.label, "position": take.position, "name": getattr(take.camera, "name", None),
                     "size": take.size, "fps_asked": take.fps, "frames": take.frames,
                     "fps_kept": take.fps_kept(),
                     "video": take.video_path.name, "frame_times": take.times_path.name} for take in takes],
    }


def record(args, names, open_camera, *, root=DATASETS, show=True, until=None):
    """Open the cameras, record until q (or `until()` is true), and write the take. Returns its folder."""
    folder = take_folder(args.take, root=root)
    folder.mkdir(parents=True)
    takes = []
    try:
        for label, position in args.camera:
            camera = open_camera(label)
            takes.append(CameraTake(label, position, camera, folder, getattr(camera, "fps", 30)))
    except BaseException:  # a camera that cannot open leaves no half-made take behind
        for take in takes:
            take.stop()
        shutil.rmtree(folder, ignore_errors=True)
        raise
    started = datetime.now().astimezone().isoformat(timespec="seconds")
    annotations = open(folder / "annotations.jsonl", "w", encoding="utf-8")
    for take in takes:
        take.start()
    print("Recording. o onset, e end, m mark, q stop.")
    try:
        while True:
            if until is not None and until():
                break
            if show:
                cv2.imshow("Dataset recording", preview(takes))
                key = cv2.waitKey(30) & 0xFF
            else:
                key, _ = 255, time.sleep(0.03)
            if key == ord("q"):
                break
            if key in KEYS:
                annotations.write(json.dumps({"timestamp_ns": time.monotonic_ns(), "label": KEYS[key]}) + "\n")
                annotations.flush()
                print(f"  {KEYS[key]}")
    finally:
        for take in takes:
            take.stop()
        annotations.close()
        if show:
            cv2.destroyAllWindows()
        ended = datetime.now().astimezone().isoformat(timespec="seconds")
        (folder / "manifest.json").write_text(json.dumps(manifest(args, names, takes, started, ended), indent=2,
                                                         ensure_ascii=False), encoding="utf-8")
    print(f"Saved {folder}: " + ", ".join(f"{take.label} {take.frames} frames at {take.fps_kept()} a second "
                                          f"(asked {take.fps})" for take in takes))
    return folder


def camera_spec(text):
    label, _, position = text.partition("=")
    if position not in POSITIONS:
        raise argparse.ArgumentTypeError(f"position must be one of {', '.join(POSITIONS)}")
    return label, position


def parser():
    command = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    command.add_argument("--take", required=True, help="a short name: corner-group-01")
    command.add_argument("--place", required=True, choices=PLACES)
    command.add_argument("--camera", required=True, action="append", type=camera_spec,
                         help=f"CAMERA=POSITION, e.g. mac=desk; positions: {', '.join(POSITIONS)}")
    command.add_argument("--people", required=True, help="everyone who will be in view, comma-separated")
    command.add_argument("--light", required=True, choices=LIGHTS)
    command.add_argument("--note", default="")
    return command


def main(argv=None, ask=input):
    args = parser().parse_args(argv)
    names = [name.strip() for name in args.people.split(",") if name.strip()]
    if not consent(names, ask):
        return 1
    from gesture_control.capture import CameraUnavailable, open_camera

    def opened(label):
        for size in SIZES:
            try:
                return open_camera(label, size=size)
            except CameraUnavailable as error:
                if "cannot give" not in str(error):
                    raise
        print(f"{label} cannot give 1280x720; using its own size.")
        return open_camera(label)

    try:
        record(args, names, opened)
    except CameraUnavailable as error:
        print(f"Nothing was recorded: {error}")
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
