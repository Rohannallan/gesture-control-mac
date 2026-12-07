"""The signal frames that pass between the layers, and their JSON form.

Level 1 (raw): what the camera and the models measured, untouched.
Level 2 (derived): values computed from Level 1 alone, so a replay reproduces them.
Level 3 (intent): what the deterministic rules make of Levels 1 and 2.

Every frame is immutable. A value that could not be measured or computed is None, never a
stand-in number. Timestamps are nanoseconds on the monotonic clock.
"""

import dataclasses
import functools
import types
import typing
from dataclasses import dataclass
from typing import NamedTuple, Optional

SCHEMA_VERSION = 1


def to_ns(seconds):
    return int(round(seconds * 1e9))


def to_seconds(ns):
    return ns / 1e9


# --- Level 1: raw -----------------------------------------------------------------------
class Landmark(NamedTuple):
    """One landmark. A tuple, not a dataclass: hundreds are made per frame."""

    x: float
    y: float
    z: Optional[float]
    visibility: Optional[float] = None
    presence: Optional[float] = None


@dataclass(frozen=True)
class CameraFrameMeta:
    frame_id: int
    source_timestamp_ns: int  # when the camera frame arrived
    width: int
    height: int
    nominal_fps: Optional[float]
    source_name: str
    mirrored_for_display: bool
    # How light the picture is (medical F2), from every 8th pixel each way: the mean and the
    # standard deviation of its grey level, 0 to 1. None in recordings made before it.
    brightness: Optional[float] = None
    contrast: Optional[float] = None


@dataclass(frozen=True)
class HandObservation:
    """One hand in one camera frame, with the identity it was given."""

    track_id: str
    source_timestamp_ns: int
    handedness_label: Optional[str]
    handedness_confidence: Optional[float]
    identity_confidence: float
    image_landmarks: tuple[Landmark, ...]  # 21 points, normalized to the mirrored frame; gestures use x and y only
    world_landmarks: Optional[tuple[Landmark, ...]]  # metres about the hand's centre; analysis only, never control
    detection_valid: bool


@dataclass(frozen=True)
class HeadObservation:
    source_timestamp_ns: int
    face_landmarks: Optional[tuple[Landmark, ...]]
    transform_4x4: Optional[tuple[float, ...]]  # row by row
    valid: bool
    # Medical layer only (F1): the face's outlines in perception.FACE_MESH_POINTS order, rounded
    # to 1/10000 of the frame, and the 52 expression scores in perception.BLENDSHAPES order.
    # None in recordings made before them.
    face_mesh: Optional[tuple[Landmark, ...]] = None
    blendshapes: Optional[tuple[Optional[float], ...]] = None


@dataclass(frozen=True)
class BodyJoint:
    """One body joint. `landmark` is None when the model did not see it."""

    name: str
    landmark: Optional[Landmark]


@dataclass(frozen=True)
class BodyObservation:
    """The 33 points of the pose model: head, arms and hands, torso, legs and feet.

    `joints` are normalized to the frame. `world_joints` are the same points in metres, a 3D
    skeleton centred between the hips: depth the flat picture cannot show (leaning toward the
    camera). Pose eye points are positions only: no gaze and no blink are read from them.
    Recordings made before the 33 points and the 3D skeleton have 12 joints and no world joints.

    `outline` is the edge of the person's silhouette, (x, y) normalized to the frame, from the pose
    model's body mask: the outline only, never the mask or the picture. None when there was no
    mask, and in recordings made before it.
    """

    source_timestamp_ns: int
    joints: tuple[BodyJoint, ...]
    valid: bool
    world_joints: Optional[tuple[BodyJoint, ...]] = None
    outline: Optional[tuple[tuple[float, float], ...]] = None


@dataclass(frozen=True)
class ObjectSighting:
    """One thing the object detector saw: its name (one of the model's 80 everyday kinds), its
    score, 0 to 1, and its box, normalized to the frame."""

    name: str
    score: float
    x: float
    y: float
    width: float
    height: float


@dataclass(frozen=True)
class ObjectsObservation:
    source_timestamp_ns: int
    objects: tuple[ObjectSighting, ...]


@dataclass(frozen=True)
class RawSignalFrame:
    schema_version: int
    camera: CameraFrameMeta
    processed_timestamp_ns: int  # when the hand model returned; the time all gesture logic runs on
    hands: tuple[HandObservation, ...]
    head: Optional[HeadObservation]
    hand_inference_ms: Optional[float]
    head_inference_ms: Optional[float]
    # Absent from recordings made before the body model ran beside the hands.
    body: Optional[BodyObservation] = None
    # Absent from recordings made before the object detector (medical F3).
    objects: Optional["ObjectsObservation"] = None


# --- Level 2: derived -------------------------------------------------------------------
@dataclass(frozen=True)
class HandDerivedSignals:
    track_id: str
    timestamp_ns: int

    control_point_x: Optional[float] = None
    control_point_y: Optional[float] = None

    velocity_x: Optional[float] = None
    velocity_y: Optional[float] = None
    speed: Optional[float] = None

    acceleration_x: Optional[float] = None
    acceleration_y: Optional[float] = None

    direction_x: Optional[float] = None
    direction_y: Optional[float] = None
    directional_persistence: Optional[float] = None

    index_pinch_ratio: Optional[float] = None
    middle_pinch_ratio: Optional[float] = None

    index_extended: Optional[bool] = None
    middle_extended: Optional[bool] = None
    ring_extended: Optional[bool] = None
    little_extended: Optional[bool] = None

    hand_scale: Optional[float] = None
    relative_distance: Optional[float] = None
    approach_velocity: Optional[float] = None
    approaching: Optional[bool] = None
    receding: Optional[bool] = None

    micro_motion_rms: Optional[float] = None
    micro_motion_peak_to_peak: Optional[float] = None
    dominant_micro_motion_hz: Optional[float] = None
    micro_motion_x_rms: Optional[float] = None
    micro_motion_y_rms: Optional[float] = None
    stability_radius: Optional[float] = None

    # Whose hand this is (medical B2): "left" or "right" when its wrist is the body's left or
    # right wrist, "other" when a body is seen but this hand is at neither of its wrists (someone
    # else's, or the body model lagging), None when no body wrist is seen to compare.
    body_side: Optional[str] = None


@dataclass(frozen=True)
class TwoHandDerivedSignals:
    timestamp_ns: int
    hand_a_track_id: str
    hand_b_track_id: str
    inter_hand_distance: Optional[float] = None
    inter_hand_distance_velocity: Optional[float] = None
    moving_together_score: Optional[float] = None
    motion_synchrony: Optional[float] = None
    simultaneous_index_pinch: Optional[bool] = None
    simultaneous_middle_pinch: Optional[bool] = None


@dataclass(frozen=True)
class HeadDerivedSignals:
    source_timestamp_ns: int
    derived_timestamp_ns: int

    yaw_deg: Optional[float] = None
    pitch_deg: Optional[float] = None
    roll_deg: Optional[float] = None

    center_x: Optional[float] = None
    center_y: Optional[float] = None

    angular_velocity_yaw: Optional[float] = None
    angular_velocity_pitch: Optional[float] = None

    relative_distance: Optional[float] = None
    distance_velocity: Optional[float] = None

    facing_screen_confidence: Optional[float] = None


@dataclass(frozen=True)
class BodyDerivedSignals:
    """Movement of the body joints. These are measurements, not a reading of a condition."""

    source_timestamp_ns: int
    derived_timestamp_ns: int

    shoulder_tilt_deg: Optional[float] = None  # 0 when the shoulders are level; positive when the person's left is higher
    shoulder_mid_x: Optional[float] = None
    shoulder_mid_y: Optional[float] = None
    shoulder_speed: Optional[float] = None  # fraction of the frame per second

    arms_raised: Optional[bool] = None  # both elbows above their shoulders; None when an arm is not visible
    shoulders_visible: Optional[bool] = None
    elbows_visible: Optional[bool] = None
    hips_visible: Optional[bool] = None
    knees_visible: Optional[bool] = None
    ankles_visible: Optional[bool] = None

    # Medical B2, from the picture, in the person's own shoulder-widths (so the same near or far).
    head_rise_widths: Optional[float] = None  # ears above the shoulders; falls as the head drops
    head_offset_widths: Optional[float] = None  # ears toward the person's left of the shoulders
    shoulder_span: Optional[float] = None  # shoulder width in frame heights: larger when nearer the camera

    # From the side (owner, 6 December 2026). The front rules read shoulder tilt, which from the
    # side is a turn, not a fall. These read the shoulder-to-hip line in the picture instead.
    # Measurements only: no threshold, until side recordings set one.
    back_tilt_deg: Optional[float] = None  # 0 when the hips sit straight below the shoulders; + hips to the right
    head_hip_widths: Optional[float] = None  # ears above the hips, in shoulder-widths
    back_tilt_rate: Optional[float] = None  # degrees a second; None on the first reading
    head_hip_rate: Optional[float] = None  # shoulder-widths a second; None on the first reading

    # Medical B2, from the 3D skeleton (metres, hip-centred). Angles in degrees; each is None when
    # a point it needs was not seen. Measurements only: no posture is named here. With the hips
    # out of view (at a desk) the model's depth for the head is an estimate: on the owner's Mac the
    # neck angles read far larger than the picture suggests. B5 decides which of these are used.
    neck_forward_deg: Optional[float] = None  # ears ahead of the shoulders, toward the camera; 0 upright
    neck_side_deg: Optional[float] = None  # head tilted toward the person's left, positive
    ear_above_shoulder_m: Optional[float] = None  # how far the ears sit above the shoulders
    trunk_forward_deg: Optional[float] = None  # shoulders ahead of the hips; needs the hips
    trunk_side_deg: Optional[float] = None  # shoulders toward the person's left of the hips
    left_elbow_deg: Optional[float] = None  # 180 straight
    right_elbow_deg: Optional[float] = None
    left_knee_deg: Optional[float] = None
    right_knee_deg: Optional[float] = None
    left_wrist_to_nose_m: Optional[float] = None
    right_wrist_to_nose_m: Optional[float] = None
    left_wrist_to_chest_m: Optional[float] = None  # to the middle between the shoulders
    right_wrist_to_chest_m: Optional[float] = None

    # Body shape (medical B6), from the outline, in shoulder-widths: the silhouette's width at
    # the ears, halfway between the ears and the shoulders, and half a shoulder-width below the
    # shoulders (arms held against the body count, as the camera sees them); and how far the
    # top of the head is above the shoulders. None when a line misses the outline, or the head's
    # top is cut off by the frame.
    head_width_widths: Optional[float] = None
    neck_width_widths: Optional[float] = None
    chest_width_widths: Optional[float] = None
    head_top_widths: Optional[float] = None

    # Body size (medical B6), from the 3D skeleton, in metres between joint centres. The model's
    # estimate of size; the proportions between them are more the person's own than the metres.
    shoulder_width_m: Optional[float] = None
    hip_width_m: Optional[float] = None
    ear_width_m: Optional[float] = None
    torso_m: Optional[float] = None  # middle of the shoulders to middle of the hips
    left_upper_arm_m: Optional[float] = None
    right_upper_arm_m: Optional[float] = None
    left_forearm_m: Optional[float] = None
    right_forearm_m: Optional[float] = None
    left_thigh_m: Optional[float] = None
    right_thigh_m: Optional[float] = None
    left_shin_m: Optional[float] = None
    right_shin_m: Optional[float] = None


@dataclass(frozen=True)
class DerivedSignalFrame:
    schema_version: int
    timestamp_ns: int
    hands: tuple[HandDerivedSignals, ...]
    two_hand: Optional[TwoHandDerivedSignals]
    head: Optional[HeadDerivedSignals]
    head_age_ms: Optional[float]
    body: Optional[BodyDerivedSignals] = None


# --- Level 3: intent --------------------------------------------------------------------
@dataclass(frozen=True)
class IntentFrame:
    """Confidences are scores from named rules in intent.py, not probabilities."""

    timestamp_ns: int

    pointer_owner_track_id: Optional[str]

    engaged: bool
    engagement_confidence: float

    pointing_track_id: Optional[str]

    click_intent_track_id: Optional[str]
    click_confidence: float

    scroll_intent_track_id: Optional[str]
    scroll_confidence: float

    drag_intent_track_id: Optional[str]
    drag_confidence: float

    target_selection_confidence: float

    suppress_incidental_action: bool

    # The one hand whose scroll is being sent to macOS, owner or not. Absent from recordings
    # made before the second hand could scroll.
    active_scroll_source_track_id: Optional[str] = None


# --- JSON form --------------------------------------------------------------------------
def encode(value):
    """A frame, or any part of one, as plain JSON data."""
    if isinstance(value, Landmark):
        # The two optional fields are dropped when unset: they are absent for every hand landmark.
        return list(value[:3]) if value.visibility is None and value.presence is None else list(value)
    if dataclasses.is_dataclass(value):
        return {f.name: encode(getattr(value, f.name)) for f in dataclasses.fields(value)}
    if isinstance(value, tuple):
        return [encode(item) for item in value]
    return value


def decode(kind, data):
    """The reverse of encode: `data` read back as a `kind`."""
    if typing.get_origin(kind) in (typing.Union, types.UnionType):  # Optional[...]
        if data is None:
            return None
        kind = next(arg for arg in typing.get_args(kind) if arg is not type(None))
    if kind is Landmark:
        return Landmark(*data)
    if typing.get_origin(kind) is tuple:
        item = typing.get_args(kind)[0]
        return tuple(decode(item, entry) for entry in data)
    if dataclasses.is_dataclass(kind):
        hints = _hints(kind)
        return kind(**{name: decode(hints[name], entry) for name, entry in data.items()})
    return data


@functools.lru_cache(maxsize=None)
def _hints(kind):
    return typing.get_type_hints(kind)
