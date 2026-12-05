"""Opening the camera and newest-frame capture."""

import threading
import time
import unittest
from unittest import mock

import cv2
import Quartz

from v0_harness import config, g

from gesture_control import capture


class OpenCamera(unittest.TestCase):
    class Device:
        def __init__(self, opened):
            self.opened, self.settings = opened, {}

        def set(self, prop, value):
            self.settings[prop] = value

        def isOpened(self):
            return self.opened

    def open(self, opened=True):
        device = self.Device(opened)
        with mock.patch.object(cv2, "VideoCapture", return_value=device) as video_capture:
            try:
                return capture.open_camera(), device, video_capture
            except capture.CameraUnavailable as error:
                return error, device, video_capture

    def test_opens_the_configured_camera_through_avfoundation(self):
        cap, device, video_capture = self.open()
        self.assertIs(cap, device)
        video_capture.assert_called_once_with(config.CAMERA_INDEX, cv2.CAP_AVFOUNDATION)

    def test_asks_for_640_by_480(self):
        _, device, _ = self.open()
        self.assertEqual(device.settings, {cv2.CAP_PROP_FRAME_WIDTH: 640, cv2.CAP_PROP_FRAME_HEIGHT: 480})

    def test_a_camera_that_will_not_open_is_reported_with_the_permission_hint(self):
        error, _, _ = self.open(opened=False)
        self.assertIsInstance(error, capture.CameraUnavailable)
        self.assertIn("Camera permission", str(error))

    def test_v0_turns_that_into_a_clean_exit_message(self):
        with mock.patch.object(g, "open_camera", side_effect=capture.CameraUnavailable("no camera")), \
                mock.patch.object(g, "MODEL_PATH", g.Path(__file__)), \
                mock.patch.object(Quartz, "CGPreflightPostEventAccess", lambda: True):
            with self.assertRaises(SystemExit) as exit_:
                g.main([])
        self.assertEqual(str(exit_.exception), "no camera")


class NewestFrameWins(unittest.TestCase):
    class Camera:
        def __init__(self, ok=True):
            self.ok, self.n = ok, 0

        def read(self):
            time.sleep(0.001)
            self.n += 1
            return self.ok, self.n

    def test_v0_uses_this_reader(self):
        self.assertIs(g.LatestFrame, capture.LatestFrame)

    def test_a_slow_consumer_skips_to_the_latest_frame(self):
        cam = self.Camera()
        reader = capture.LatestFrame(cam)
        try:
            _, _, first = reader.next(0)
            time.sleep(0.05)
            frame, stamp, seq = reader.next(first)
        finally:
            reader.running = False
        self.assertGreater(seq - first, 5)  # frames in between were dropped, not queued
        self.assertEqual(frame, seq)  # and the one returned is the newest read
        self.assertGreater(stamp, 0)

    def test_no_frames_gives_none_after_the_timeout(self):
        reader = capture.LatestFrame(self.Camera(ok=False))
        try:
            self.assertEqual(reader.next(0, timeout=0.05), (None, 0.0, 0))
        finally:
            reader.running = False

    def test_only_one_reader_thread_is_started(self):
        before = set(threading.enumerate())  # readers from earlier tests may still be winding down
        reader = capture.LatestFrame(self.Camera())
        try:
            self.assertEqual(len(set(threading.enumerate()) - before), 1)
        finally:
            reader.running = False


if __name__ == "__main__":
    unittest.main()


class Light(unittest.TestCase):  # medical F2
    def test_a_dark_frame_a_bright_frame_and_a_half_and_half_frame(self):
        import numpy as np
        from gesture_control.capture import light
        self.assertEqual(light(np.zeros((480, 640, 3), np.uint8)), (0.0, 0.0))
        self.assertEqual(light(np.full((480, 640, 3), 255, np.uint8)), (1.0, 0.0))
        half = np.zeros((480, 640, 3), np.uint8)
        half[:, 320:] = 255
        brightness, contrast = light(half)
        self.assertAlmostEqual(brightness, 0.5, places=2)
        self.assertAlmostEqual(contrast, 0.5, places=2)
