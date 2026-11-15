"""The MediaPipe boundary: how the hand model is configured and what comes out of it."""

import dataclasses
import types
import unittest
from pathlib import Path
from unittest import mock

import numpy as np
from mediapipe.tasks.python import vision

from v0_harness import ROOT, config

from gesture_control import perception


def landmarks(offset=0.0):
    return [types.SimpleNamespace(x=0.01 * i + offset, y=0.02 * i, z=-0.001 * i) for i in range(21)]


class FakeMediaPipe:
    def __init__(self, hand=True):
        self.hand, self.calls, self.closed = hand, [], False

    def detect_for_video(self, image, timestamp_ms):
        self.calls.append((image.numpy_view().copy(), timestamp_ms))
        if not self.hand:
            return types.SimpleNamespace(hand_landmarks=[], hand_world_landmarks=[])
        return types.SimpleNamespace(hand_landmarks=[landmarks()], hand_world_landmarks=[landmarks(0.5)])

    def close(self):
        self.closed = True


class Perception(unittest.TestCase):
    def make(self, hand=True):
        self.fake = FakeMediaPipe(hand)
        with mock.patch.object(vision.HandLandmarker, "create_from_options", return_value=self.fake) as create:
            landmarker = perception.HandLandmarker(Path("/models/hand.task"))
        self.options = create.call_args.args[0]
        return landmarker

    def frame(self):
        frame = np.zeros((48, 64, 3), np.uint8)
        frame[:, 0] = (255, 0, 0)  # blue in BGR, on the left
        return frame

    def test_model_is_configured_for_one_hand_in_video_mode(self):
        self.make()
        self.assertEqual(self.options.num_hands, 1)
        self.assertEqual(self.options.running_mode, vision.RunningMode.VIDEO)
        self.assertEqual(self.options.min_hand_detection_confidence, config.MIN_DETECTION_CONFIDENCE)
        self.assertEqual(self.options.min_tracking_confidence, config.MIN_TRACKING_CONFIDENCE)
        self.assertEqual(self.options.base_options.model_asset_path, "/models/hand.task")

    def test_frame_is_converted_to_rgb_and_not_flipped(self):
        self.make().detect(self.frame(), 1.0)
        seen = self.fake.calls[0][0]
        self.assertEqual(tuple(seen[0, 0]), (0, 0, 255))  # same place, channels reordered

    def test_timestamps_are_milliseconds(self):
        self.make().detect(self.frame(), 12.345)
        self.assertEqual(self.fake.calls[0][1], 12345)

    def test_timestamps_always_increase_even_if_the_clock_does_not(self):
        landmarker = self.make()
        for stamp in (5.0, 5.0, 4.0, 5.0005):
            landmarker.detect(self.frame(), stamp)
        self.assertEqual([ms for _, ms in self.fake.calls], [5000, 5001, 5002, 5003])

    def test_no_hand_gives_none(self):
        self.assertIsNone(self.make(hand=False).detect(self.frame(), 1.0))

    def test_a_hand_comes_back_as_21_image_points(self):
        hand = self.make().detect(self.frame(), 1.0)
        self.assertEqual(len(hand.image), 21)
        self.assertEqual(hand.image[8], perception.Point(0.08, 0.16, -0.008))
        self.assertEqual((hand.image[8].x, hand.image[8].y), (0.08, 0.16))

    def test_depth_estimated_world_landmarks_are_not_exposed(self):
        hand = self.make().detect(self.frame(), 1.0)
        self.assertEqual([f.name for f in dataclasses.fields(hand)], ["image"])

    def test_the_result_cannot_be_modified(self):
        hand = self.make().detect(self.frame(), 1.0)
        with self.assertRaises(dataclasses.FrozenInstanceError):
            hand.image = ()
        with self.assertRaises(AttributeError):
            hand.image[0].x = 1.0

    def test_close_closes_the_model(self):
        self.make().close()
        self.assertTrue(self.fake.closed)


class Boundary(unittest.TestCase):
    def test_only_the_perception_module_mentions_mediapipe(self):
        sources = [Path(ROOT) / "gesture_v0.py", *sorted((Path(ROOT) / "gesture_control").glob("*.py"))]
        users = [path.name for path in sources if "mediapipe" in path.read_text()]
        self.assertEqual(users, ["perception.py"])

    def test_only_the_capture_module_opens_a_camera(self):
        sources = [Path(ROOT) / "gesture_v0.py", *sorted((Path(ROOT) / "gesture_control").glob("*.py"))]
        users = [path.name for path in sources if "VideoCapture" in path.read_text()]
        self.assertEqual(users, ["capture.py"])


if __name__ == "__main__":
    unittest.main()
