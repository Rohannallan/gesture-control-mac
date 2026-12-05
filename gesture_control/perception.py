"""Perception: camera frame in, the hands and the head MediaPipe found out.

This is the only module that talks to MediaPipe. Everything downstream sees HandDetections,
which identity.py turns into HandObservations, and HeadObservations.
"""

from dataclasses import dataclass
from typing import Optional

import cv2
import mediapipe as mp
import numpy as np
from mediapipe.tasks import python as mp_python
from mediapipe.tasks.python import vision

from gesture_control.config import (
    MAX_HANDS, MIN_DETECTION_CONFIDENCE, MIN_TRACKING_CONFIDENCE, OBJECT_CROP_MIN_PX, OBJECT_HAND_ZOOM, OBJECT_MIN_SCORE,
)
from gesture_control.signals import (
    BodyJoint, BodyObservation, HeadObservation, Landmark, ObjectSighting, ObjectsObservation, to_ns,
)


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

# The face in detail (medical F1), for the medical layer only: the outlines of the face, lips,
# eyes, brows and irises (about 150 of the model's 478 points), in FACE_MESH_POINTS order. The
# cursor and control never read them (tests/test_head.py).
_FACE_GROUPS = tuple(getattr(vision.FaceLandmarksConnections, name) for name in (
    "FACE_LANDMARKS_FACE_OVAL", "FACE_LANDMARKS_LIPS", "FACE_LANDMARKS_LEFT_EYE", "FACE_LANDMARKS_RIGHT_EYE",
    "FACE_LANDMARKS_LEFT_EYEBROW", "FACE_LANDMARKS_RIGHT_EYEBROW", "FACE_LANDMARKS_LEFT_IRIS",
    "FACE_LANDMARKS_RIGHT_IRIS"))
FACE_MESH_POINTS = tuple(sorted({end for group in _FACE_GROUPS for c in group for end in (c.start, c.end)}))
_AT = {index: position for position, index in enumerate(FACE_MESH_POINTS)}
FACE_OUTLINES = tuple((_AT[c.start], _AT[c.end]) for group in _FACE_GROUPS for c in group)


# Positions in face_mesh of the points the face measurements use, by MediaPipe's mesh numbers.
# MediaPipe's "left" is the person's own left.
MESH = {name: _AT[index] for name, index in {
    "left_eye_outer": 263, "left_eye_inner": 362, "left_eye_top": 386, "left_eye_bottom": 374,
    "right_eye_outer": 33, "right_eye_inner": 133, "right_eye_top": 159, "right_eye_bottom": 145,
    "mouth_left": 291, "mouth_right": 61, "lip_top": 13, "lip_bottom": 14,
}.items()}
# The face model's 52 expression scores, in this order in HeadObservation.blendshapes.
BLENDSHAPES = (
    "_neutral", "browDownLeft", "browDownRight", "browInnerUp", "browOuterUpLeft", "browOuterUpRight",
    "cheekPuff", "cheekSquintLeft", "cheekSquintRight", "eyeBlinkLeft", "eyeBlinkRight", "eyeLookDownLeft",
    "eyeLookDownRight", "eyeLookInLeft", "eyeLookInRight", "eyeLookOutLeft", "eyeLookOutRight",
    "eyeLookUpLeft", "eyeLookUpRight", "eyeSquintLeft", "eyeSquintRight", "eyeWideLeft", "eyeWideRight",
    "jawForward", "jawLeft", "jawOpen", "jawRight", "mouthClose", "mouthDimpleLeft", "mouthDimpleRight",
    "mouthFrownLeft", "mouthFrownRight", "mouthFunnel", "mouthLeft", "mouthLowerDownLeft",
    "mouthLowerDownRight", "mouthPressLeft", "mouthPressRight", "mouthPucker", "mouthRight",
    "mouthRollLower", "mouthRollUpper", "mouthShrugLower", "mouthShrugUpper", "mouthSmileLeft",
    "mouthSmileRight", "mouthStretchLeft", "mouthStretchRight", "mouthUpperUpLeft", "mouthUpperUpRight",
    "noseSneerLeft", "noseSneerRight",
)

# MediaPipe pose indices kept for the lab. The eyes are not among them.
# Left and right are the person's, on the same mirrored picture the hands use.
# All 33 points of the pose model, by its index (medical B1, owner 5 December 2026).
POSE_JOINTS = tuple(enumerate((
    "nose", "left_eye_inner", "left_eye", "left_eye_outer", "right_eye_inner", "right_eye", "right_eye_outer",
    "left_ear", "right_ear", "mouth_left", "mouth_right",
    "left_shoulder", "right_shoulder", "left_elbow", "right_elbow", "left_wrist", "right_wrist",
    "left_pinky", "right_pinky", "left_index", "right_index", "left_thumb", "right_thumb",
    "left_hip", "right_hip", "left_knee", "right_knee", "left_ankle", "right_ankle",
    "left_heel", "right_heel", "left_foot_index", "right_foot_index",
)))
POSE_MIN_VISIBILITY = 0.5
# The body mask: a pixel is the person at MASK_PERSON or more. The outline is simplified to
# within OUTLINE_PIXELS of the mask's edge (about 30 to 60 points for a person at a desk).
MASK_PERSON = 0.5
OUTLINE_PIXELS = 2.0
POSE_CONNECTIONS = (
    ("left_shoulder", "right_shoulder"),
    ("left_shoulder", "left_elbow"), ("left_elbow", "left_wrist"),
    ("right_shoulder", "right_elbow"), ("right_elbow", "right_wrist"),
    ("left_shoulder", "left_hip"), ("right_shoulder", "right_hip"),
    ("left_hip", "right_hip"),
    ("left_hip", "left_knee"), ("left_knee", "left_ankle"),
    ("right_hip", "right_knee"), ("right_knee", "right_ankle"),
    # The head, the hands and the feet as the pose model sees them.
    ("left_eye_outer", "left_eye"), ("left_eye", "left_eye_inner"), ("left_eye_inner", "nose"),
    ("nose", "right_eye_inner"), ("right_eye_inner", "right_eye"), ("right_eye", "right_eye_outer"),
    ("left_eye_outer", "left_ear"), ("right_eye_outer", "right_ear"), ("mouth_left", "mouth_right"),
    ("left_wrist", "left_pinky"), ("left_wrist", "left_index"), ("left_pinky", "left_index"),
    ("left_wrist", "left_thumb"),
    ("right_wrist", "right_pinky"), ("right_wrist", "right_index"), ("right_pinky", "right_index"),
    ("right_wrist", "right_thumb"),
    ("left_ankle", "left_heel"), ("left_heel", "left_foot_index"), ("left_ankle", "left_foot_index"),
    ("right_ankle", "right_heel"), ("right_heel", "right_foot_index"), ("right_ankle", "right_foot_index"),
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

    Also, for the medical layer only (scope, 4 December 2026), the face's outlines and its 52
    expression scores. The cursor and control read neither.
    """

    def __init__(self, model_path):
        self._landmarker = vision.FaceLandmarker.create_from_options(vision.FaceLandmarkerOptions(
            base_options=mp_python.BaseOptions(model_asset_path=str(model_path)),
            running_mode=vision.RunningMode.VIDEO,
            num_faces=1,
            output_face_blendshapes=True,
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
        scores = None
        if result.face_blendshapes:
            named = {category.category_name: float(category.score) for category in result.face_blendshapes[0]}
            scores = tuple(round(named[name], 4) if name in named else None for name in BLENDSHAPES)
        mesh = tuple(Landmark(round(face[i].x, 4), round(face[i].y, 4), round(face[i].z, 4)) for i in FACE_MESH_POINTS) \
            if len(face) > FACE_MESH_POINTS[-1] else None
        return HeadObservation(to_ns(stamp), _landmarks(face[i] for i in FACE_KEY_POINTS),
                               tuple(float(v) for row in matrix for v in row), True, mesh, scores)

    def close(self):
        self._landmarker.close()


def _landmarks(points):
    return tuple(Landmark(p.x, p.y, p.z) for p in points)


class PoseLandmarker:
    """MediaPipe Pose Landmarker for one person: all 33 points, in the picture and in 3D.

    A joint below POSE_MIN_VISIBILITY is missing, not guessed. Eye points are positions only.
    """

    def __init__(self, model_path):
        self._landmarker = vision.PoseLandmarker.create_from_options(vision.PoseLandmarkerOptions(
            base_options=mp_python.BaseOptions(model_asset_path=str(model_path)),
            running_mode=vision.RunningMode.VIDEO,
            num_poses=1,
            output_segmentation_masks=True,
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
        world = None
        if result.pose_world_landmarks:
            metres = result.pose_world_landmarks[0]
            world = tuple(BodyJoint(name, _in_metres(metres[index], joint.landmark))
                          for (index, name), joint in zip(POSE_JOINTS, joints))
        outline = _outline(result.segmentation_masks[0].numpy_view()) if result.segmentation_masks else None
        return BodyObservation(to_ns(stamp), joints, any(joint.landmark is not None for joint in joints), world,
                               outline)

    def close(self):
        self._landmarker.close()


class ObjectDetector:
    """MediaPipe Object Detector: people and everyday things in view (medical F3)."""

    def __init__(self, model_path):
        self._detector = vision.ObjectDetector.create_from_options(vision.ObjectDetectorOptions(
            base_options=mp_python.BaseOptions(model_asset_path=str(model_path)),
            running_mode=vision.RunningMode.VIDEO,
            score_threshold=OBJECT_MIN_SCORE,
        ))
        self._last_ms = 0

    def detect(self, frame_bgr, stamp, hands=()):
        """What is in a BGR frame captured at `stamp` seconds; an empty tuple when nothing is.

        `hands`: (left, top, right, bottom) boxes, normalized, of the hands in the frame. Each is
        also looked at closely (hand_crop), and what is found there is given in frame terms."""
        height, width = frame_bgr.shape[:2]
        seen = list(self._look(frame_bgr, stamp, 0, 0, width, height, width, height))
        for box in hands:
            left, top, right, bottom = hand_crop(box, width, height)
            seen += self._look(frame_bgr[top:bottom, left:right], stamp, left, top, right - left, bottom - top,
                               width, height)
        return ObjectsObservation(to_ns(stamp), tuple(seen))

    def _look(self, picture, stamp, left, top, across, down, width, height):
        # Video mode rejects a timestamp that does not increase: each look of one frame is a millisecond on.
        self._last_ms = max(int(stamp * 1000), self._last_ms + 1)
        rgb = cv2.cvtColor(np.ascontiguousarray(picture), cv2.COLOR_BGR2RGB)
        result = self._detector.detect_for_video(mp.Image(image_format=mp.ImageFormat.SRGB, data=rgb), self._last_ms)
        scale_x, scale_y = across / picture.shape[1], down / picture.shape[0]
        for detection in result.detections:
            best, box = detection.categories[0], detection.bounding_box
            yield ObjectSighting(best.category_name, round(float(best.score), 3),
                                 round((left + box.origin_x * scale_x) / width, 4),
                                 round((top + box.origin_y * scale_y) / height, 4),
                                 round(box.width * scale_x / width, 4), round(box.height * scale_y / height, 4))

    def close(self):
        self._detector.close()


def hand_box(landmarks):
    """(left, top, right, bottom), normalized, around a hand's points."""
    xs, ys = [point.x for point in landmarks], [point.y for point in landmarks]
    return min(xs), min(ys), max(xs), max(ys)


def hand_crop(box, width, height):
    """The square in pixels, inside the frame, around a hand box: OBJECT_HAND_ZOOM times its size."""
    left, top, right, bottom = box
    side = max((right - left) * width, (bottom - top) * height) * OBJECT_HAND_ZOOM
    side = int(min(max(side, OBJECT_CROP_MIN_PX), width, height))
    cx, cy = (left + right) / 2 * width, (top + bottom) / 2 * height
    x0 = int(min(max(cx - side / 2, 0), width - side))
    y0 = int(min(max(cy - side / 2, 0), height - side))
    return x0, y0, x0 + side, y0 + side


def _outline(mask):
    """The edge of the largest region of the body mask, normalized to the frame; None when empty."""
    person = (mask.reshape(mask.shape[0], mask.shape[1]) >= MASK_PERSON).astype(np.uint8)
    contours, _ = cv2.findContours(person, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
    if not contours:
        return None
    edge = cv2.approxPolyDP(max(contours, key=cv2.contourArea), OUTLINE_PIXELS, True)
    if len(edge) < 3:
        return None
    height, width = person.shape
    return tuple((round(float(x) / width, 4), round(float(y) / height, 4)) for x, y in edge.reshape(-1, 2))


def _in_metres(point, seen):
    """A 3D point, kept exactly when its point in the picture was seen, with the same visibility."""
    if seen is None:
        return None
    return Landmark(point.x, point.y, point.z, seen.visibility, seen.presence)


def _visible(point):
    visibility = getattr(point, "visibility", None)
    if visibility is not None and visibility < POSE_MIN_VISIBILITY:
        return None
    return Landmark(point.x, point.y, point.z, None if visibility is None else float(visibility),
                    None if getattr(point, "presence", None) is None else float(point.presence))
