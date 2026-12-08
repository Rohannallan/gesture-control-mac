"""The second camera in combined mode: it watches while the other one has gesture control.

Its own thread takes its newest frame, mirrors it as the control picture is mirrored, and finds
the hands and the head in it with models of its own; the body and the surroundings are offered to
the slower models beside the loop (body.py). The processing thread takes the newest reading and
never waits for one. Nothing here moves the cursor or posts input, and the two pictures are never
combined: each reading keeps this camera as its source, with its own timestamps.

For a body scan it may stand on its side, for a taller picture (docs/identity/MEASURE_PLAN.md):
the processing loop sets `turn` and each frame is turned upright before anything reads it.
"""

import threading
import time
from dataclasses import dataclass

import cv2
import numpy as np

from gesture_control.capture import LatestFrame, light, open_camera
from gesture_control.config import WATCH_MODE, WATCH_MODEL_SIZE


@dataclass(frozen=True)
class WatchReading:
    """One watching-camera frame and what its own models found in it.

    frame: the full mirrored picture, for the face check and the surroundings. small: the same
    picture at WATCH_MODEL_SIZE, which the hands, the head and the body were found in.
    """

    seq: int
    stamp: float  # when the frame arrived, in time.perf_counter() seconds
    frame: np.ndarray
    small: np.ndarray
    hands: tuple
    head: object  # a HeadObservation, or None without a face model
    hand_ms: float
    head_ms: float | None
    brightness: float
    contrast: float


class WatchingCamera:
    """`hands` and `head` are landmarkers of its own (closed with it); `body` and `objects` are
    shared LatestModels, offered frames and not owned. Raises CameraUnavailable from open_camera."""

    def __init__(self, choice, hands, head=None, body=None, objects=None):
        self.choice = choice
        self.cap = open_camera(choice, WATCH_MODE)
        self.error = None
        self.looking = False  # set by the processing loop: the surroundings are wanted now
        self.turn = None  # set by the processing loop: a cv2.ROTATE_90_* that stands the picture upright
        self._hands, self._head, self._body, self._objects = hands, head, body, objects
        self._frames = LatestFrame(self.cap)
        self._lock = threading.Lock()
        self._reading = None
        self._running = True
        self._thread = threading.Thread(target=self._loop, name="watch-camera", daemon=True)
        self._thread.start()

    def latest(self):
        """The newest reading, or None before the first."""
        with self._lock:
            return self._reading

    def close(self):
        self._running = False
        self._frames.running = False
        self._thread.join(2.0)
        self.cap.release()
        self._hands.close()
        if self._head is not None:
            self._head.close()

    def _loop(self):
        seq = 0
        while self._running:
            frame, stamp, seq = self._frames.next(seq, 0.5)
            if frame is None:
                continue
            try:
                reading = self._read(seq, stamp, frame)
            except Exception as error:  # a model failure ends watching, which the session reports; not the cursor
                self.error = error
                return
            with self._lock:
                self._reading = reading

    def _read(self, seq, stamp, frame):
        frame = cv2.flip(frame, 1)
        turn, size = self.turn, WATCH_MODEL_SIZE
        if turn is not None:
            frame, size = cv2.rotate(frame, turn), size[::-1]
        small = cv2.resize(frame, size, interpolation=cv2.INTER_AREA)
        started = time.perf_counter()
        hands = self._hands.detect(small, stamp)
        hand_ms = (time.perf_counter() - started) * 1000
        head, head_ms = None, None
        if self._head is not None:
            started = time.perf_counter()
            head = self._head.detect(small, stamp)
            head_ms = (time.perf_counter() - started) * 1000
        if self._body is not None:
            self._body.offer(small, stamp)
        if self._objects is not None and self.looking:
            self._objects.offer(frame, stamp)
        brightness, contrast = light(small)
        return WatchReading(seq, stamp, frame, small, hands, head, hand_ms, head_ms, brightness, contrast)
