"""Level 2: signals derived from the raw frame alone.

Nothing here reads the control path's state, so replaying the same raw frames gives the
same derived frames. Positions are in active-region coordinates (0..1 across the screen),
the same units the pointer uses.
"""

import math

from gesture_control.config import HEAD_PITCH_AWAY_DEG, HEAD_YAW_AWAY_DEG, POINTER_BASE
from gesture_control.gestures import hand_size, pinch_ratio
from gesture_control.mapping import to_region
from gesture_control.perception import CHIN, FACE_LEFT, FACE_RIGHT, FOREHEAD, INDEX_TIP, MIDDLE_TIP
from gesture_control.signals import SCHEMA_VERSION, DerivedSignalFrame, HandDerivedSignals, HeadDerivedSignals


class SignalDeriver:
    def __init__(self):
        self._head = None  # the HeadDerivedSignals of the newest head observation
        self._head_seen_ns = None  # the camera time of the newest head observation, face or no face

    def update(self, raw):
        """The derived frame for one raw frame."""
        width, height = raw.camera.width, raw.camera.height
        hands = tuple(self._hand(hand, width, height, raw.processed_timestamp_ns) for hand in raw.hands)
        if raw.head is not None and raw.head.source_timestamp_ns != self._head_seen_ns:
            self._head_seen_ns = raw.head.source_timestamp_ns
            self._head = head_signals(raw.head, self._head, width, height, raw.processed_timestamp_ns)
        age_ms = None if raw.head is None else (raw.camera.source_timestamp_ns - raw.head.source_timestamp_ns) / 1e6
        return DerivedSignalFrame(SCHEMA_VERSION, raw.processed_timestamp_ns, hands, None, self._head, age_ms)

    def no_frame(self, timestamp_ns):
        """The derived frame for a moment the camera delivered nothing."""
        age_ms = None if self._head_seen_ns is None else (timestamp_ns - self._head_seen_ns) / 1e6
        return DerivedSignalFrame(SCHEMA_VERSION, timestamp_ns, (), None, self._head, age_ms)

    def _hand(self, hand, width, height, timestamp_ns):
        landmarks = hand.image_landmarks
        # The index knuckle: the part of the hand the pointer is anchored to, and one a pinch barely moves.
        knuckle = landmarks[POINTER_BASE]
        point = to_region(knuckle.x, knuckle.y)
        return HandDerivedSignals(
            hand.track_id, timestamp_ns,
            control_point_x=float(point[0]), control_point_y=float(point[1]),
            index_pinch_ratio=pinch_ratio(landmarks, width, height, INDEX_TIP),
            middle_pinch_ratio=pinch_ratio(landmarks, width, height, MIDDLE_TIP),
            hand_scale=hand_size(landmarks, width, height) / height,
        )


def head_pose(transform_4x4):
    """(yaw, pitch, roll) in degrees from MediaPipe's facial transformation matrix.

    The matrix places the face in a camera space with x to the right of the image, y up and
    z toward the viewer. All three are 0 facing the camera squarely.
    yaw: positive when the face turns toward the right of the (mirrored) preview.
    pitch: positive when the face tips up.
    roll: positive when the head tilts toward the left of the preview (anticlockwise).
    """
    m = transform_4x4

    def column(i):  # one axis of the face, with the matrix's scale taken out
        v = (m[i], m[4 + i], m[8 + i])
        length = math.sqrt(sum(c * c for c in v))
        return tuple(c / length for c in v)

    right, up, forward = column(0), column(1), column(2)  # the face's own axes; forward is the way it looks
    yaw = math.degrees(math.atan2(forward[0], forward[2]))
    pitch = math.degrees(math.asin(max(-1.0, min(1.0, forward[1]))))
    # How far the face's side-to-side axis has left the horizontal. Read this way it is the
    # tilt alone: turning or tipping the head does not leak into it.
    roll = math.degrees(math.atan2(right[1], up[1]))
    return yaw, pitch, roll


def facing_screen(yaw_deg, pitch_deg):
    """1 facing the camera squarely, falling in a straight line to 0 at the turned-away angles."""
    return max(0.0, 1.0 - max(abs(yaw_deg) / HEAD_YAW_AWAY_DEG, abs(pitch_deg) / HEAD_PITCH_AWAY_DEG))


def head_signals(head, previous, width, height, derived_timestamp_ns):
    """The derived signals of one head observation, or None when it found no face.

    previous: the signals of the head observation before it, for the rates of change.
    """
    if not head.valid:
        return None
    yaw, pitch, roll = head_pose(head.transform_4x4)
    points = head.face_landmarks
    sides = [points[i] for i in (FOREHEAD, CHIN, FACE_LEFT, FACE_RIGHT)]
    tall = math.hypot((points[FOREHEAD].x - points[CHIN].x) * width, (points[FOREHEAD].y - points[CHIN].y) * height)
    wide = math.hypot((points[FACE_LEFT].x - points[FACE_RIGHT].x) * width, (points[FACE_LEFT].y - points[FACE_RIGHT].y) * height)
    # The larger span: turning the head shrinks one of them, moving away shrinks both.
    distance = height / max(tall, wide, 1e-6)  # frame heights per face: larger is farther; not centimetres
    rates = dict(angular_velocity_yaw=None, angular_velocity_pitch=None, distance_velocity=None)
    if previous is not None and head.source_timestamp_ns > previous.source_timestamp_ns:
        dt = (head.source_timestamp_ns - previous.source_timestamp_ns) / 1e9
        rates = dict(angular_velocity_yaw=_turn(yaw - previous.yaw_deg) / dt,
                     angular_velocity_pitch=_turn(pitch - previous.pitch_deg) / dt,
                     distance_velocity=(distance - previous.relative_distance) / dt)
    return HeadDerivedSignals(
        head.source_timestamp_ns, derived_timestamp_ns,
        yaw_deg=yaw, pitch_deg=pitch, roll_deg=roll,
        center_x=sum(p.x for p in sides) / 4, center_y=sum(p.y for p in sides) / 4,
        relative_distance=distance, facing_screen_confidence=facing_screen(yaw, pitch), **rates)


def _turn(degrees):
    """A change of angle taken the short way round, so +179 to -179 is 2 degrees, not 358."""
    return (degrees + 180.0) % 360.0 - 180.0
