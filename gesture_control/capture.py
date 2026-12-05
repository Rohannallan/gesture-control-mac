"""Camera capture: open the built-in camera and always hand out the newest frame."""

import threading
import time

import cv2

from gesture_control.config import CAMERA_HEIGHT, CAMERA_INDEX, CAMERA_WIDTH


def light(frame):
    """(brightness, contrast) of a BGR frame, 0 to 1, from every 8th pixel each way: 0.09 ms."""
    grey = cv2.cvtColor(frame[::8, ::8], cv2.COLOR_BGR2GRAY)
    mean, deviation = cv2.meanStdDev(grey)
    return round(float(mean[0][0]) / 255, 4), round(float(deviation[0][0]) / 255, 4)


class CameraUnavailable(RuntimeError):
    """The camera could not be opened, usually because Camera permission is missing."""


def open_camera():
    """Open the configured camera at the configured size."""
    cap = cv2.VideoCapture(CAMERA_INDEX, cv2.CAP_AVFOUNDATION)
    cap.set(cv2.CAP_PROP_FRAME_WIDTH, CAMERA_WIDTH)
    cap.set(cv2.CAP_PROP_FRAME_HEIGHT, CAMERA_HEIGHT)
    if not cap.isOpened():
        raise CameraUnavailable("Could not open the camera. Grant Camera permission to your terminal app\n"
                                "in System Settings > Privacy & Security > Camera, then retry.")
    return cap


def describe(cap):
    """(name, nominal frames per second or None) of an opened camera, for the record."""
    return f"camera:{CAMERA_INDEX}", cap.get(cv2.CAP_PROP_FPS) or None


class LatestFrame:
    """Background reader that keeps only the newest camera frame.

    Frames the processing loop is too slow for are overwritten, never queued, so the
    cursor always reflects the most recent image.
    """

    def __init__(self, cap):
        self.cap = cap
        self.cond = threading.Condition()
        self.frame, self.stamp, self.seq = None, 0.0, 0
        self.running = True
        threading.Thread(target=self._loop, daemon=True).start()

    def _loop(self):
        while self.running:
            ok, frame = self.cap.read()
            if not ok:
                time.sleep(0.005)
                continue
            with self.cond:
                self.frame, self.stamp = frame, time.perf_counter()
                self.seq += 1
                self.cond.notify()

    def next(self, last_seq, timeout=1.0):
        """Block until a frame newer than last_seq exists."""
        with self.cond:
            if not self.cond.wait_for(lambda: self.seq != last_seq, timeout):
                return None, 0.0, last_seq
            return self.frame, self.stamp, self.seq
