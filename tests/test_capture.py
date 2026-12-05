"""Opening the camera and newest-frame capture."""

import threading
import time
import unittest
from unittest import mock

import Quartz

from v0_harness import config, g

from gesture_control import capture


class _Size:
    def __init__(self, width, height):
        self.width, self.height = width, height


class _Rate:
    def __init__(self, low, high):
        self.low, self.high = low, high

    def minFrameRate(self):
        return self.low

    def maxFrameRate(self):
        return self.high

    def minFrameDuration(self):
        return ("duration", self.high)


class _Format:
    def __init__(self, width, height, *rates):
        self.size, self.rates = _Size(width, height), [_Rate(*rate) for rate in rates]

    def formatDescription(self):
        return self.size

    def videoSupportedFrameRateRanges(self):
        return self.rates


class _Device:
    def __init__(self, name, kind, *formats):
        self.name, self.kind, self.list = name, kind, list(formats)

    def localizedName(self):
        return self.name

    def deviceType(self):
        return self.kind

    def formats(self):
        return self.list


MAC = _Device("MacBook Air Camera", capture.AV.AVCaptureDeviceTypeBuiltInWideAngleCamera,
              _Format(1920, 1080, (30, 30)), _Format(640, 480, (1, 30)))
KREO = _Device("Kreo Owl Camera", capture.AV.AVCaptureDeviceTypeExternal,
               _Format(640, 480, (30, 30)), _Format(640, 480, (60, 60), (30, 30)), _Format(1920, 1080, (60, 60)))


class ChooseByName(unittest.TestCase):
    """Cameras are chosen by name. OpenCV's numbers put the Kreo first once it was plugged in."""

    def test_mac_is_the_built_in_camera_and_kreo_is_found_by_its_name_in_any_order(self):
        for devices in ([MAC, KREO], [KREO, MAC]):
            self.assertIs(capture.find("mac", devices), MAC)
            self.assertIs(capture.find("kreo", devices), KREO)
        self.assertEqual(capture.which([KREO, MAC]), {"mac": "MacBook Air Camera", "kreo": "Kreo Owl Camera"})

    def test_a_missing_camera_is_none_never_another_camera(self):
        self.assertIsNone(capture.find("kreo", [MAC]))
        self.assertIsNone(capture.find("mac", [KREO]))

    def test_the_default_is_the_macs_own_camera_at_the_tuned_size(self):
        self.assertEqual(config.DEFAULT_CAMERA, "mac")
        self.assertEqual(config.CAMERAS["mac"][2], (640, 480, 30))
        self.assertEqual(config.CAMERAS["kreo"][2][:2], (640, 480))  # 4:3, as ACTIVE_REGION was tuned

    def test_opening_a_camera_that_is_not_connected_names_the_cameras_there_are(self):
        with mock.patch.object(capture, "_permitted", return_value=True), \
                mock.patch.object(capture, "connected", return_value=[MAC]), \
                mock.patch.object(capture, "Camera") as camera:
            with self.assertRaises(capture.CameraUnavailable) as error:
                capture.open_camera("kreo")
        camera.assert_not_called()
        self.assertEqual(str(error.exception), "The Kreo webcam is not connected. Cameras now: MacBook Air Camera.")

    def test_each_choice_opens_its_own_camera_at_its_own_size_and_rate(self):
        with mock.patch.object(capture, "_permitted", return_value=True), \
                mock.patch.object(capture, "connected", return_value=[KREO, MAC]), \
                mock.patch.object(capture, "Camera") as camera:
            capture.open_camera("mac")
            capture.open_camera("kreo")
        self.assertEqual([call.args for call in camera.call_args_list],
                         [("mac", MAC, 640, 480, 30), ("kreo", KREO, 640, 480, 60)])

    def test_no_permission_is_reported_with_the_permission_hint(self):
        with mock.patch.object(capture, "_permitted", return_value=False):
            with self.assertRaises(capture.CameraUnavailable) as error:
                capture.open_camera()
        self.assertIn("Camera permission", str(error.exception))

    def test_v0_turns_that_into_a_clean_exit_message(self):
        with mock.patch.object(g, "open_camera", side_effect=capture.CameraUnavailable("no camera")), \
                mock.patch.object(g, "MODEL_PATH", g.Path(__file__)), \
                mock.patch.object(Quartz, "CGPreflightPostEventAccess", lambda: True):
            with self.assertRaises(SystemExit) as exit_:
                g.main([])
        self.assertEqual(str(exit_.exception), "no camera")

    def test_the_camera_flag_reaches_open_camera(self):
        with mock.patch.object(g, "open_camera", side_effect=capture.CameraUnavailable("no camera")) as opened, \
                mock.patch.object(g, "MODEL_PATH", g.Path(__file__)), \
                mock.patch.object(Quartz, "CGPreflightPostEventAccess", lambda: True):
            with self.assertRaises(SystemExit):
                g.main(["--camera", "kreo"])
        opened.assert_called_once_with("kreo")


class Modes(unittest.TestCase):
    def setUp(self):  # the fake formats carry their size directly
        patcher = mock.patch.object(capture.CM, "CMVideoFormatDescriptionGetDimensions", lambda size: size)
        patcher.start()
        self.addCleanup(patcher.stop)

    def test_the_exact_size_at_the_rate_asked_for(self):
        chosen, duration = capture.mode(KREO, 640, 480, 60)
        self.assertIs(chosen, KREO.list[1])  # the 30-only format at that size is passed over
        self.assertEqual(duration, ("duration", 60))

    def test_a_range_gives_a_duration_of_one_over_the_rate(self):
        chosen, duration = capture.mode(MAC, 640, 480, 30)
        self.assertIs(chosen, MAC.list[1])
        self.assertEqual((duration.value, duration.timescale), (1, 30))

    def test_no_such_size_or_rate_is_none(self):
        self.assertIsNone(capture.mode(MAC, 640, 480, 60))
        self.assertIsNone(capture.mode(MAC, 1280, 720, 30))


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


class RubyLooksThroughTheChosenCamera(unittest.TestCase):
    def _wake_look(self, **look):
        with mock.patch.object(g, "FACE_DETECTOR_PATH", g.Path(__file__)), \
                mock.patch.object(g, "FACE_RECOGNIZER_PATH", g.Path(__file__)), \
                mock.patch.object(g, "KeychainFaces"), \
                mock.patch.object(g, "look", **look) as looked:
            return g.wake_look("kreo"), looked

    def test_the_wake_look_uses_the_chosen_camera(self):
        (person, warning), looked = self._wake_look(return_value=g.Person("p", "no_face"))
        self.assertEqual(looked.call_args.kwargs["camera"], "kreo")
        self.assertEqual((person.state, warning), ("no_face", None))

    def test_a_camera_that_is_not_there_is_said_aloud_and_nothing_is_guessed(self):
        missing = capture.CameraUnavailable("The Kreo webcam is not connected. Cameras now: MacBook Air Camera.")
        (person, warning), _ = self._wake_look(side_effect=missing)
        self.assertIsNone(person)
        self.assertEqual(warning, "I couldn't look through the Kreo webcam, sir. "
                                  "The Kreo webcam is not connected. Cameras now: MacBook Air Camera.")

    def test_rubys_sessions_keep_the_chosen_camera(self):
        self.assertEqual(g.session_arguments("take", record=False, vertical=g.Vertical.CONTROL, camera="kreo"),
                         ["--unified", "--analyze", "take", "--camera=kreo"])
        self.assertEqual(g.session_arguments("take", record=False, vertical=g.Vertical.CONTROL),
                         ["--unified", "--analyze", "take"])
