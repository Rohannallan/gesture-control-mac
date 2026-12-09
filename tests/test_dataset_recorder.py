"""The dataset recorder: nothing is recorded without everyone's yes; each camera's video and frame times are kept."""

import argparse
import json
import tempfile
import threading
import unittest
from pathlib import Path

import cv2
import numpy as np

from emergency.dataset_recorder import consent, parser, record, take_folder


class FakeCamera:
    name, fps = "Fake Cam", 30

    def __init__(self, frames=12):
        self.left, self.released = frames, False

    def read(self, timeout=1.0):
        if self.left <= 0:
            threading.Event().wait(0.01)
            return False, None
        self.left -= 1
        return True, np.full((240, 320, 3), self.left * 10, np.uint8)

    def release(self):
        self.released = True


def answers(*replies):
    replies = iter(replies)
    return lambda prompt: next(replies)


class Consent(unittest.TestCase):
    def test_everyone_must_say_yes(self):
        self.assertTrue(consent(["A", "B"], answers("yes", "Yes", "no")))
        self.assertFalse(consent(["A", "B"], answers("yes", "maybe")))
        self.assertFalse(consent(["A"], answers("yes", "yes")))  # someone else in view has not agreed
        self.assertFalse(consent([], answers()))


class Recording(unittest.TestCase):
    def args(self, *extra):
        return parser().parse_args(["--take", "two-cams", "--place", "gym", "--camera", "mac=desk",
                                    "--camera", "kreo=corner_high", "--people", "A, B", "--light", "dim", *extra])

    def test_each_camera_is_kept_with_its_frame_times(self):
        cameras = {"mac": FakeCamera(12), "kreo": FakeCamera(8)}
        with tempfile.TemporaryDirectory() as root:
            done = lambda: all(camera.left == 0 for camera in cameras.values())
            folder = record(self.args(), ["A", "B"], cameras.__getitem__, root=Path(root), show=False, until=done)
            data = json.loads((folder / "manifest.json").read_text())
            self.assertEqual(data["place"], "gym")
            self.assertEqual(data["consent"]["names"], ["A", "B"])
            self.assertEqual([(c["label"], c["position"], c["frames"]) for c in data["cameras"]],
                             [("mac", "desk", 12), ("kreo", "corner_high", 8)])
            times = [json.loads(line)["timestamp_ns"] for line in (folder / "mac-frames.jsonl").read_text().splitlines()]
            self.assertEqual(len(times), 12)
            self.assertEqual(times, sorted(times))
            self.assertGreater(data["cameras"][0]["fps_kept"], 0)
            self.assertEqual(int(cv2.VideoCapture(str(folder / "kreo.mp4")).get(cv2.CAP_PROP_FRAME_COUNT)), 8)
        self.assertTrue(all(camera.released for camera in cameras.values()))

    def test_a_camera_that_will_not_open_leaves_nothing_behind(self):
        def opening(label):
            if label == "kreo":
                raise RuntimeError("the Kreo webcam is not connected")
            return FakeCamera(3)

        with tempfile.TemporaryDirectory() as root:
            with self.assertRaises(RuntimeError):
                record(self.args(), ["A", "B"], opening, root=Path(root), show=False, until=lambda: True)
            self.assertEqual(list(Path(root).iterdir()), [])

    def test_a_take_is_never_overwritten(self):
        with tempfile.TemporaryDirectory() as root:
            (take_folder("x", root=Path(root))).mkdir()
            with self.assertRaises(FileExistsError):
                take_folder("x", root=Path(root))
            with self.assertRaises(ValueError):
                take_folder("../escape", root=Path(root))

    def test_a_camera_position_must_be_one_we_know(self):
        with self.assertRaises(SystemExit):
            parser().parse_args(["--take", "a", "--place", "home", "--camera", "mac=roof", "--people", "A",
                                 "--light", "normal"])


if __name__ == "__main__":
    unittest.main()
