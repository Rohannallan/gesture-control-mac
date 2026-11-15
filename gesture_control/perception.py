"""Hand perception: camera frame in, one hand's landmarks out.

This is the only module that talks to MediaPipe. Everything downstream sees a HandFrame.
"""

from dataclasses import dataclass
from typing import NamedTuple

import cv2
import mediapipe as mp
from mediapipe.tasks import python as mp_python
from mediapipe.tasks.python import vision

from gesture_control.config import MIN_DETECTION_CONFIDENCE, MIN_TRACKING_CONFIDENCE


# Indices into MediaPipe's 21 hand landmarks.
WRIST, THUMB_TIP, INDEX_MCP, INDEX_TIP, MIDDLE_MCP, MIDDLE_TIP = 0, 4, 5, 8, 9, 12
HAND_CONNECTIONS = [
    (0, 1), (1, 2), (2, 3), (3, 4), (0, 5), (5, 6), (6, 7), (7, 8),
    (5, 9), (9, 10), (10, 11), (11, 12), (9, 13), (13, 14), (14, 15),
    (15, 16), (13, 17), (17, 18), (18, 19), (19, 20), (0, 17),
]


class Point(NamedTuple):
    x: float
    y: float
    z: float


@dataclass(frozen=True)
class HandFrame:
    """The 21 landmarks of one hand in one camera frame."""

    image: tuple  # of Point, normalized to the frame that was passed in; gestures use x and y only
    world: tuple  # of Point, in metres around the hand's centre; kept for the recorder, never for gestures


class HandLandmarker:
    """MediaPipe Hand Landmarker configured as V0 validated it: one hand, video mode."""

    def __init__(self, model_path):
        self._landmarker = vision.HandLandmarker.create_from_options(vision.HandLandmarkerOptions(
            base_options=mp_python.BaseOptions(model_asset_path=str(model_path)),
            running_mode=vision.RunningMode.VIDEO,
            num_hands=1,
            min_hand_detection_confidence=MIN_DETECTION_CONFIDENCE,
            min_tracking_confidence=MIN_TRACKING_CONFIDENCE,
        ))
        self._last_ms = 0

    def detect(self, frame_bgr, stamp):
        """Landmarks for the hand in a BGR frame captured at `stamp` seconds, or None."""
        # Video mode rejects a timestamp that does not increase.
        self._last_ms = max(int(stamp * 1000), self._last_ms + 1)
        rgb = cv2.cvtColor(frame_bgr, cv2.COLOR_BGR2RGB)
        result = self._landmarker.detect_for_video(mp.Image(image_format=mp.ImageFormat.SRGB, data=rgb), self._last_ms)
        if not result.hand_landmarks:
            return None
        return HandFrame(
            image=tuple(Point(p.x, p.y, p.z) for p in result.hand_landmarks[0]),
            world=tuple(Point(p.x, p.y, p.z) for p in result.hand_world_landmarks[0]),
        )

    def close(self):
        self._landmarker.close()
