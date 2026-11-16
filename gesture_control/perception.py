"""Hand perception: camera frame in, the hands MediaPipe found out.

This is the only module that talks to MediaPipe. Everything downstream sees HandDetections,
which identity.py turns into HandObservations.
"""

from dataclasses import dataclass
from typing import Optional

import cv2
import mediapipe as mp
from mediapipe.tasks import python as mp_python
from mediapipe.tasks.python import vision

from gesture_control.config import MAX_HANDS, MIN_DETECTION_CONFIDENCE, MIN_TRACKING_CONFIDENCE
from gesture_control.signals import Landmark


# Indices into MediaPipe's 21 hand landmarks.
WRIST, THUMB_TIP, INDEX_MCP, INDEX_TIP, MIDDLE_MCP, MIDDLE_TIP = 0, 4, 5, 8, 9, 12
HAND_CONNECTIONS = [
    (0, 1), (1, 2), (2, 3), (3, 4), (0, 5), (5, 6), (6, 7), (7, 8),
    (5, 9), (9, 10), (10, 11), (11, 12), (9, 13), (13, 14), (14, 15),
    (15, 16), (13, 17), (17, 18), (18, 19), (19, 20), (0, 17),
]


@dataclass(frozen=True)
class HandDetection:
    """One hand as MediaPipe reports it in one frame. It has no identity yet."""

    image_landmarks: tuple[Landmark, ...]  # 21 points, normalized to the frame that was passed in
    world_landmarks: Optional[tuple[Landmark, ...]]
    # MediaPipe names the hand as seen in a mirrored image, which is what it is given here,
    # so "Right" is the user's right hand.
    handedness_label: Optional[str]
    handedness_confidence: Optional[float]


class HandLandmarker:
    """MediaPipe Hand Landmarker in video mode, otherwise configured as V0 validated it."""

    def __init__(self, model_path):
        self._landmarker = vision.HandLandmarker.create_from_options(vision.HandLandmarkerOptions(
            base_options=mp_python.BaseOptions(model_asset_path=str(model_path)),
            running_mode=vision.RunningMode.VIDEO,
            num_hands=MAX_HANDS,
            min_hand_detection_confidence=MIN_DETECTION_CONFIDENCE,
            min_tracking_confidence=MIN_TRACKING_CONFIDENCE,
        ))
        self._last_ms = 0

    def detect(self, frame_bgr, stamp):
        """The hands in a BGR frame captured at `stamp` seconds, in MediaPipe's order."""
        # Video mode rejects a timestamp that does not increase.
        self._last_ms = max(int(stamp * 1000), self._last_ms + 1)
        rgb = cv2.cvtColor(frame_bgr, cv2.COLOR_BGR2RGB)
        result = self._landmarker.detect_for_video(mp.Image(image_format=mp.ImageFormat.SRGB, data=rgb), self._last_ms)
        return tuple(
            HandDetection(_landmarks(image), _landmarks(world), handed[0].category_name, handed[0].score)
            for image, world, handed in zip(result.hand_landmarks, result.hand_world_landmarks, result.handedness))

    def close(self):
        self._landmarker.close()


def _landmarks(points):
    return tuple(Landmark(p.x, p.y, p.z) for p in points)
