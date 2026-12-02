"""Perception: camera frame in, the hands and the head MediaPipe found out.

This is the only module that talks to MediaPipe. Everything downstream sees HandDetections,
which identity.py turns into HandObservations, and HeadObservations.
"""

from dataclasses import dataclass
from typing import Optional

import cv2
import mediapipe as mp
from mediapipe.tasks import python as mp_python
from mediapipe.tasks.python import vision

from gesture_control.config import MAX_HANDS, MIN_DETECTION_CONFIDENCE, MIN_TRACKING_CONFIDENCE
from gesture_control.signals import BodyJoint, BodyObservation, HeadObservation, Landmark, to_ns


# Indices into MediaPipe's 21 hand landmarks.
WRIST, THUMB_TIP, INDEX_MCP, INDEX_TIP, MIDDLE_MCP, MIDDLE_TIP = 0, 4, 5, 8, 9, 12
HAND_CONNECTIONS = [
    (0, 1), (1, 2), (2, 3), (3, 4), (0, 5), (5, 6), (6, 7), (7, 8),
    (5, 9), (9, 10), (10, 11), (11, 12), (9, 13), (13, 14), (14, 15),
    (15, 16), (13, 17), (17, 18), (18, 19), (19, 20), (0, 17),
]


# The five of MediaPipe's 478 face landmarks that are kept, in this order: nose tip, top of
# the forehead, chin, and the two sides of the face (image left, image right). They are
# enough for where the head is and how large it appears; its pose comes from the matrix.
FACE_KEY_POINTS = (1, 10, 152, 234, 454)
NOSE, FOREHEAD, CHIN, FACE_LEFT, FACE_RIGHT = range(5)

# MediaPipe pose indices kept for the lab. The eyes are not among them.
# Left and right are the person's, on the same mirrored picture the hands use.
POSE_JOINTS = (
    (11, "left_shoulder"), (12, "right_shoulder"),
    (13, "left_elbow"), (14, "right_elbow"),
    (15, "left_wrist"), (16, "right_wrist"),
    (23, "left_hip"), (24, "right_hip"),
    (25, "left_knee"), (26, "right_knee"),
    (27, "left_ankle"), (28, "right_ankle"),
)
POSE_MIN_VISIBILITY = 0.5
POSE_CONNECTIONS = (
    ("left_shoulder", "right_shoulder"),
    ("left_shoulder", "left_elbow"), ("left_elbow", "left_wrist"),
    ("right_shoulder", "right_elbow"), ("right_elbow", "right_wrist"),
    ("left_shoulder", "left_hip"), ("right_shoulder", "right_hip"),
    ("left_hip", "right_hip"),
    ("left_hip", "left_knee"), ("left_knee", "left_ankle"),
    ("right_hip", "right_knee"), ("right_knee", "right_ankle"),
)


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


class FaceLandmarker:
    """MediaPipe Face Landmarker for one face: where the head is and how it is turned.

    Expression output (blendshapes) is switched off. Nothing here reads the eyes.
    """

    def __init__(self, model_path):
        self._landmarker = vision.FaceLandmarker.create_from_options(vision.FaceLandmarkerOptions(
            base_options=mp_python.BaseOptions(model_asset_path=str(model_path)),
            running_mode=vision.RunningMode.VIDEO,
            num_faces=1,
            output_face_blendshapes=False,
            output_facial_transformation_matrixes=True,
        ))
        self._last_ms = 0

    def detect(self, frame_bgr, stamp):
        """The head in a BGR frame captured at `stamp` seconds. `valid` is False when no face was found."""
        self._last_ms = max(int(stamp * 1000), self._last_ms + 1)
        rgb = cv2.cvtColor(frame_bgr, cv2.COLOR_BGR2RGB)
        result = self._landmarker.detect_for_video(mp.Image(image_format=mp.ImageFormat.SRGB, data=rgb), self._last_ms)
        if not result.face_landmarks or not len(result.facial_transformation_matrixes):
            return HeadObservation(to_ns(stamp), None, None, False)
        face = result.face_landmarks[0]
        matrix = result.facial_transformation_matrixes[0]
        return HeadObservation(to_ns(stamp), _landmarks(face[i] for i in FACE_KEY_POINTS),
                               tuple(float(v) for row in matrix for v in row), True)

    def close(self):
        self._landmarker.close()


def _landmarks(points):
    return tuple(Landmark(p.x, p.y, p.z) for p in points)


class PoseLandmarker:
    """MediaPipe Pose Landmarker for one person: shoulders, arms, hips and legs.

    It does not read the eyes. A joint below POSE_MIN_VISIBILITY is missing, not guessed.
    """

    def __init__(self, model_path):
        self._landmarker = vision.PoseLandmarker.create_from_options(vision.PoseLandmarkerOptions(
            base_options=mp_python.BaseOptions(model_asset_path=str(model_path)),
            running_mode=vision.RunningMode.VIDEO,
            num_poses=1,
            min_pose_detection_confidence=POSE_MIN_VISIBILITY,
            min_pose_presence_confidence=POSE_MIN_VISIBILITY,
            min_tracking_confidence=POSE_MIN_VISIBILITY,
        ))
        self._last_ms = 0

    def detect(self, frame_bgr, stamp):
        """The body in a BGR frame captured at `stamp` seconds. `valid` is False when no joint was seen."""
        self._last_ms = max(int(stamp * 1000), self._last_ms + 1)
        rgb = cv2.cvtColor(frame_bgr, cv2.COLOR_BGR2RGB)
        result = self._landmarker.detect_for_video(mp.Image(image_format=mp.ImageFormat.SRGB, data=rgb), self._last_ms)
        if not result.pose_landmarks:
            return BodyObservation(to_ns(stamp), tuple(BodyJoint(name, None) for _, name in POSE_JOINTS), False)
        pose = result.pose_landmarks[0]
        joints = tuple(BodyJoint(name, _visible(pose[index])) for index, name in POSE_JOINTS)
        return BodyObservation(to_ns(stamp), joints, any(joint.landmark is not None for joint in joints))

    def close(self):
        self._landmarker.close()


def _visible(point):
    visibility = getattr(point, "visibility", None)
    if visibility is not None and visibility < POSE_MIN_VISIBILITY:
        return None
    return Landmark(point.x, point.y, point.z, None if visibility is None else float(visibility),
                    None if getattr(point, "presence", None) is None else float(point.presence))
