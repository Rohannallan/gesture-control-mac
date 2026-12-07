"""Level 2: signals derived from the raw frames alone.

This is the analysis path. It reads raw landmarks, never the smoothed pointer or any other
control state, so the hand's small movements reach it untouched and replaying the same raw
frames gives the same derived frames. It decides nothing and moves nothing.

Units. A hand's control point, and everything about its movement, is in active-region
coordinates: 0..1 across the screen, the units the pointer uses, so a stability radius can
be compared directly with cursor movement. Rates are per second. Distances between hands
and apparent sizes are in frame heights, which are the same in both directions.

Micro-motion is what is left of the control point's path over the last MICRO_WINDOW_S once
a straight-line movement has been taken out. These are movement measurements for
interaction, not medical ones: a 30 FPS camera cannot show anything above 15 Hz, and one
second of it tells frequencies apart only to the nearest 1 Hz.
"""

import dataclasses
import math
from collections import deque

import numpy as np

from gesture_control.config import (
    APPROACH_RATE,
    HAND_BODY_WIDTHS,
    HEAD_PITCH_AWAY_DEG,
    HEAD_YAW_AWAY_DEG,
    MICRO_WINDOW_S,
    MOTION_WINDOW_S,
    PINCH_ENTER,
    POINTER_BASE,
    SCROLL_ENTER,
    TRACK_FRESH_S,
    WINDOW_FILL,
)
from gesture_control.gestures import distance, hand_size, pinch_ratio
from gesture_control.mapping import to_region
from gesture_control.perception import CHIN, FACE_LEFT, FACE_RIGHT, FOREHEAD, INDEX_TIP, MIDDLE_TIP, WRIST
from gesture_control.signals import (
    SCHEMA_VERSION,
    BodyDerivedSignals,
    DerivedSignalFrame,
    HandDerivedSignals,
    HeadDerivedSignals,
    TwoHandDerivedSignals,
    to_seconds,
)

# (fingertip, middle joint) of the index, middle, ring and little fingers.
FINGERS = ((8, 6), (12, 10), (16, 14), (20, 18))
MIN_SAMPLES = 8  # fewer points than this in a window say nothing about its shape


class _History:
    """One hand's recent control points, for as long as it has been followed without a break."""

    def __init__(self):
        self.samples = deque()  # (seconds, x, y, log of hand scale, x in frame heights, y in frame heights)
        self.velocity = None

    def add(self, sample):
        if self.samples and sample[0] - self.samples[-1][0] > TRACK_FRESH_S:
            self.samples.clear()  # the hand was out of sight: nothing before the gap describes this movement
            self.velocity = None
        self.samples.append(sample)
        while sample[0] - self.samples[0][0] > max(MICRO_WINDOW_S, MOTION_WINDOW_S):
            self.samples.popleft()

    def window(self, seconds):
        """The samples of the last `seconds` as an array, or None if that window is not full enough."""
        now = self.samples[-1][0]
        rows = [s for s in self.samples if now - s[0] <= seconds]
        if len(rows) < MIN_SAMPLES or now - rows[0][0] < WINDOW_FILL * seconds:
            return None
        return np.array(rows)


class SignalDeriver:
    def __init__(self):
        self._hands = {}  # track id -> _History
        self._apart = None  # (seconds, track ids, distance between the hands) on the last two-hand frame
        self._head = None  # the HeadDerivedSignals of the newest head observation
        self._head_seen_ns = None  # the camera time of the newest head observation, face or no face
        self._body = None
        self._body_seen_ns = None
        self._body_joints = None  # the newest seen body's picture points, by name, for whose hand is whose

    def update(self, raw):
        """The derived frame for one raw frame."""
        width, height = raw.camera.width, raw.camera.height
        hands = tuple(self._hand(hand, width, height, raw.processed_timestamp_ns) for hand in raw.hands)
        two = self._two_hands(hands, raw.processed_timestamp_ns) if len(hands) == 2 else None
        if raw.head is not None and raw.head.source_timestamp_ns != self._head_seen_ns:
            self._head_seen_ns = raw.head.source_timestamp_ns
            self._head = head_signals(raw.head, self._head, width, height, raw.processed_timestamp_ns)
        age_ms = None if raw.head is None else (raw.camera.source_timestamp_ns - raw.head.source_timestamp_ns) / 1e6
        self._remember_body(raw.body, raw.processed_timestamp_ns, width, height)
        if self._body_joints is not None:
            hands = tuple(dataclasses.replace(derived, body_side=hand_side(hand, self._body_joints, width, height))
                          for hand, derived in zip(raw.hands, hands))
        return DerivedSignalFrame(SCHEMA_VERSION, raw.processed_timestamp_ns, hands, two, self._head, age_ms, self._body)

    def no_frame(self, timestamp_ns):
        """The derived frame for a moment the camera delivered nothing."""
        age_ms = None if self._head_seen_ns is None else (timestamp_ns - self._head_seen_ns) / 1e6
        return DerivedSignalFrame(SCHEMA_VERSION, timestamp_ns, (), None, self._head, age_ms, self._body)

    def _remember_body(self, body, timestamp_ns, width, height):
        if body is None:
            return
        if not body.valid:
            self._body = self._body_joints = None
            self._body_seen_ns = body.source_timestamp_ns
            return
        if body.source_timestamp_ns == self._body_seen_ns:
            return
        self._body_seen_ns = body.source_timestamp_ns
        self._body = body_signals(body, self._body, timestamp_ns, width, height)
        self._body_joints = {joint.name: joint.landmark for joint in body.joints}

    def _hand(self, hand, width, height, timestamp_ns):
        landmarks, now = hand.image_landmarks, to_seconds(timestamp_ns)
        # The index knuckle: the part of the hand the pointer is anchored to, and one a pinch barely moves.
        knuckle = landmarks[POINTER_BASE]
        point = to_region(knuckle.x, knuckle.y)
        x, y = float(point[0]), float(point[1])
        scale = hand_size(landmarks, width, height) / height
        history = self._hands.setdefault(hand.track_id, _History())
        previous, last_velocity = (history.samples[-1] if history.samples else None), history.velocity
        history.add((now, x, y, math.log(max(scale, 1e-9)), knuckle.x * width / height, knuckle.y))

        signals = {}
        if previous is not None and history.samples[0] is not history.samples[-1] and now > previous[0]:
            dt = now - previous[0]
            vx, vy = (x - previous[1]) / dt, (y - previous[2]) / dt
            speed = math.hypot(vx, vy)
            history.velocity = (vx, vy)
            signals.update(velocity_x=vx, velocity_y=vy, speed=speed)
            if speed > 0.0:
                signals.update(direction_x=vx / speed, direction_y=vy / speed)
            if last_velocity is not None:
                signals.update(acceleration_x=(vx - last_velocity[0]) / dt, acceleration_y=(vy - last_velocity[1]) / dt)
        motion = history.window(MOTION_WINDOW_S)
        if motion is not None:
            signals["directional_persistence"] = _persistence(motion)
            rate = _slope(motion[:, 0], motion[:, 3])  # growth of apparent size, as a fraction per second
            signals.update(approach_velocity=rate, approaching=rate > APPROACH_RATE, receding=rate < -APPROACH_RATE)
        micro = history.window(MICRO_WINDOW_S)
        if micro is not None:
            signals.update(_micro_motion(micro))

        def extended(tip, joint):  # the fingertip is farther from the wrist than the finger's middle joint
            return distance(landmarks, WRIST, tip, width, height) > distance(landmarks, WRIST, joint, width, height)

        return HandDerivedSignals(
            hand.track_id, timestamp_ns,
            control_point_x=x, control_point_y=y,
            index_pinch_ratio=pinch_ratio(landmarks, width, height, INDEX_TIP),
            middle_pinch_ratio=pinch_ratio(landmarks, width, height, MIDDLE_TIP),
            index_extended=extended(*FINGERS[0]), middle_extended=extended(*FINGERS[1]),
            ring_extended=extended(*FINGERS[2]), little_extended=extended(*FINGERS[3]),
            hand_scale=scale, relative_distance=1.0 / max(scale, 1e-9),  # frame heights per hand: larger is farther
            **signals,
        )

    def _two_hands(self, hands, timestamp_ns):
        a, b = hands
        now, ids = to_seconds(timestamp_ns), (a.track_id, b.track_id)
        last_a, last_b = self._hands[a.track_id].samples[-1], self._hands[b.track_id].samples[-1]
        apart = math.hypot(last_a[4] - last_b[4], last_a[5] - last_b[5])
        signals = {}
        if self._apart is not None and self._apart[1] == ids and 0 < now - self._apart[0] <= TRACK_FRESH_S:
            signals["inter_hand_distance_velocity"] = (apart - self._apart[2]) / (now - self._apart[0])
        self._apart = (now, ids, apart)
        windows = [self._hands[track_id].window(MOTION_WINDOW_S) for track_id in ids]
        if windows[0] is not None and windows[1] is not None:
            moved_a, moved_b = (w[-1, 1:3] - w[0, 1:3] for w in windows)  # each hand's net movement over the window
            size_a, size_b = float(np.linalg.norm(moved_a)), float(np.linalg.norm(moved_b))
            if size_a > 0.0 and size_b > 0.0:
                # 1 when both moved the same way, -1 when opposite ways.
                signals["motion_synchrony"] = float(np.dot(moved_a, moved_b) / (size_a * size_b))
            if size_a + size_b > 0.0:
                # 1 when both made the same movement, 0 when they made opposite ones or only one moved.
                signals["moving_together_score"] = 1.0 - float(np.linalg.norm(moved_a - moved_b)) / (size_a + size_b)
        return TwoHandDerivedSignals(
            timestamp_ns, a.track_id, b.track_id, inter_hand_distance=apart,
            simultaneous_index_pinch=a.index_pinch_ratio < PINCH_ENTER and b.index_pinch_ratio < PINCH_ENTER,
            simultaneous_middle_pinch=a.middle_pinch_ratio < SCROLL_ENTER and b.middle_pinch_ratio < SCROLL_ENTER,
            **signals,
        )


def _slope(t, values):
    """Least-squares rate of change of `values` over times `t`."""
    centred = t - t.mean()
    return float((centred * (values - values.mean())).sum() / (centred * centred).sum())


def _persistence(window):
    """Net distance moved over path length: 1 for travel in a straight line, near 0 for motion about one spot."""
    path = float(np.hypot(*np.diff(window[:, 1:3], axis=0).T).sum())
    if path == 0.0:
        return None
    return float(np.hypot(*(window[-1, 1:3] - window[0, 1:3]))) / path


def _micro_motion(window):
    """What is left of a window of control points once straight-line travel is taken out."""
    t, x, y = window[:, 0], window[:, 1], window[:, 2]
    centred = t - t.mean()
    residual_x = x - x.mean() - _slope(t, x) * centred
    residual_y = y - y.mean() - _slope(t, y) * centred
    size = np.hypot(residual_x, residual_y)
    signals = dict(
        micro_motion_rms=float(np.sqrt((size ** 2).mean())),
        micro_motion_x_rms=float(np.sqrt((residual_x ** 2).mean())),
        micro_motion_y_rms=float(np.sqrt((residual_y ** 2).mean())),
        micro_motion_peak_to_peak=float(max(np.ptp(residual_x), np.ptp(residual_y))),  # the wider of the two axes
        # The distance 90% of the window stayed within: a size for the hand's wobble that one stray frame cannot set.
        stability_radius=float(np.percentile(size, 90)),
    )
    # The frames are not evenly spaced, so the residual is put on an even grid before its spectrum is taken.
    grid = np.linspace(t[0], t[-1], len(t))
    power = sum(np.abs(np.fft.rfft(np.interp(grid, t, r))) ** 2 for r in (residual_x, residual_y))[1:]
    if power.sum() > 0.0:
        frequencies = np.fft.rfftfreq(len(t), d=(t[-1] - t[0]) / (len(t) - 1))[1:]
        signals["dominant_micro_motion_hz"] = float(frequencies[int(np.argmax(power))])
    return signals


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


# An elbow this far above its shoulder, in fractions of the frame, counts as raised.
ARM_RAISED_MARGIN = 0.02


def body_signals(body, previous, derived_timestamp_ns, width, height):
    """The derived signals of one body observation. A joint that was not seen stays missing.

    `width` and `height` are the camera frame's, in pixels: shoulder-widths need true proportions.
    """
    points = {joint.name: joint.landmark for joint in body.joints}

    def pair(left, right):
        return points.get(left), points.get(right)

    def both(left, right):
        seen = pair(left, right)
        return seen[0] is not None and seen[1] is not None

    left_shoulder, right_shoulder = pair("left_shoulder", "right_shoulder")
    tilt = mid_x = mid_y = None
    if both("left_shoulder", "right_shoulder") and abs(left_shoulder.x - right_shoulder.x) > 1e-4:
        tilt = math.degrees(math.atan2(-(left_shoulder.y - right_shoulder.y), left_shoulder.x - right_shoulder.x))
        mid_x = (left_shoulder.x + right_shoulder.x) / 2
        mid_y = (left_shoulder.y + right_shoulder.y) / 2
    speed = None
    if previous is not None and mid_x is not None and previous.shoulder_mid_x is not None:
        dt = (body.source_timestamp_ns - previous.source_timestamp_ns) / 1e9
        if dt > 0:
            speed = math.hypot(mid_x - previous.shoulder_mid_x, mid_y - previous.shoulder_mid_y) / dt
    raised = None
    if both("left_elbow", "left_shoulder") and both("right_elbow", "right_shoulder"):
        left_elbow, right_elbow = points["left_elbow"], points["right_elbow"]
        raised = (left_elbow.y < left_shoulder.y - ARM_RAISED_MARGIN
                  and right_elbow.y < right_shoulder.y - ARM_RAISED_MARGIN)
    picture = picture_measurements(points, width, height)
    picture.update(back_measurements(points, width, height))
    picture.update(_rates(picture, previous, body.source_timestamp_ns))
    return BodyDerivedSignals(
        body.source_timestamp_ns, derived_timestamp_ns,
        shoulder_tilt_deg=tilt, shoulder_mid_x=mid_x, shoulder_mid_y=mid_y, shoulder_speed=speed,
        arms_raised=raised,
        shoulders_visible=both("left_shoulder", "right_shoulder"),
        elbows_visible=both("left_elbow", "right_elbow"),
        hips_visible=both("left_hip", "right_hip"),
        knees_visible=both("left_knee", "right_knee"),
        ankles_visible=both("left_ankle", "right_ankle"),
        **picture,
        **skeleton_measurements(body.world_joints),
        **outline_measurements(body.outline, points, width, height),
        **skeleton_lengths(body.world_joints),
    )


def outline_measurements(outline, points, width, height):
    """The silhouette's shape in shoulder-widths (medical B6). Empty without an outline or shoulders."""
    left, right = points.get("left_shoulder"), points.get("right_shoulder")
    if outline is None or left is None or right is None:
        return {}
    span = math.hypot((left.x - right.x) * width, (left.y - right.y) * height)
    if span < 1e-6:
        return {}
    shape = [(x * width, y * height) for x, y in outline]
    shoulders_y = (left.y + right.y) / 2 * height
    centre = (left.x + right.x) / 2 * width
    lines = {"chest_width_widths": shoulders_y + span / 2}
    ear_left, ear_right = points.get("left_ear"), points.get("right_ear")
    if ear_left is not None and ear_right is not None:
        ears_y = (ear_left.y + ear_right.y) / 2 * height
        lines["head_width_widths"] = ears_y
        lines["neck_width_widths"] = (ears_y + shoulders_y) / 2
    values = {}
    for name, y in lines.items():
        across = _width_at(shape, y, centre)
        if across is not None:
            values[name] = across / span
    top = min(y for _, y in shape)
    if top > 1.0:  # the frame's top row cuts no head off
        values["head_top_widths"] = (shoulders_y - top) / span
    return values


def _width_at(shape, y, centre):
    """How wide the outline is along the level line at `y`, around `centre` (the body's middle).

    The nearest edge on each side of the centre: a hand or arm held apart from the body, beside
    the head, is a separate stretch and is not counted. None if the line misses that stretch.
    """
    crossings = []
    for (x1, y1), (x2, y2) in zip(shape, shape[1:] + shape[:1]):
        if (y1 <= y < y2) or (y2 <= y < y1):
            crossings.append(x1 + (y - y1) * (x2 - x1) / (y2 - y1))
    left = [x for x in crossings if x <= centre]
    right = [x for x in crossings if x > centre]
    return min(right) - max(left) if left and right else None


_BONES = {
    "shoulder_width_m": ("left_shoulder", "right_shoulder"), "hip_width_m": ("left_hip", "right_hip"),
    "ear_width_m": ("left_ear", "right_ear"),
    "left_upper_arm_m": ("left_shoulder", "left_elbow"), "right_upper_arm_m": ("right_shoulder", "right_elbow"),
    "left_forearm_m": ("left_elbow", "left_wrist"), "right_forearm_m": ("right_elbow", "right_wrist"),
    "left_thigh_m": ("left_hip", "left_knee"), "right_thigh_m": ("right_hip", "right_knee"),
    "left_shin_m": ("left_knee", "left_ankle"), "right_shin_m": ("right_knee", "right_ankle"),
}


def skeleton_lengths(world_joints):
    """Lengths between joints of the 3D skeleton, in metres (medical B6). Each needs both ends seen."""
    if world_joints is None:
        return {}
    at = {joint.name: joint.landmark for joint in world_joints if joint.landmark is not None}
    values = {name: math.dist(at[a][:3], at[b][:3]) for name, (a, b) in _BONES.items() if a in at and b in at}
    ends = [at.get(name) for name in ("left_shoulder", "right_shoulder", "left_hip", "right_hip")]
    if all(end is not None for end in ends):
        top = [(ends[0][i] + ends[1][i]) / 2 for i in range(3)]
        bottom = [(ends[2][i] + ends[3][i]) / 2 for i in range(3)]
        values["torso_m"] = math.dist(top, bottom)
    return values


def picture_measurements(points, width, height):
    """The head against the shoulders, in shoulder-widths, from picture points (medical B2)."""
    left, right = points.get("left_shoulder"), points.get("right_shoulder")
    if left is None or right is None:
        return {}
    span = math.hypot((left.x - right.x) * width, (left.y - right.y) * height)
    if span < 1e-6:
        return {}
    values = {"shoulder_span": span / height}
    ear_left, ear_right = points.get("left_ear"), points.get("right_ear")
    if ear_left is not None and ear_right is not None:
        ears_x, ears_y = (ear_left.x + ear_right.x) / 2, (ear_left.y + ear_right.y) / 2
        shoulders_x, shoulders_y = (left.x + right.x) / 2, (left.y + right.y) / 2
        values["head_rise_widths"] = (shoulders_y - ears_y) * height / span
        values["head_offset_widths"] = (ears_x - shoulders_x) * width / span
    return values


def back_measurements(points, width, height):
    """The shoulder-to-hip line in the picture, for a camera at the side.

    `back_tilt_deg` is 0 when the hips sit straight below the shoulders and positive when they sit
    to the right. `head_hip_widths` is how far the ears sit above the hips, in shoulder-widths.
    Either is left out when a point it needs was not seen.
    """
    left, right = points.get("left_shoulder"), points.get("right_shoulder")
    hip_left, hip_right = points.get("left_hip"), points.get("right_hip")
    if left is None or right is None or hip_left is None or hip_right is None:
        return {}
    span = math.hypot((left.x - right.x) * width, (left.y - right.y) * height)
    shoulders = ((left.x + right.x) / 2, (left.y + right.y) / 2)
    hips = ((hip_left.x + hip_right.x) / 2, (hip_left.y + hip_right.y) / 2)
    across, down = (hips[0] - shoulders[0]) * width, (hips[1] - shoulders[1]) * height
    if math.hypot(across, down) < 1e-6 or span < 1e-6:
        return {}
    values = {"back_tilt_deg": math.degrees(math.atan2(across, down))}
    ear_left, ear_right = points.get("left_ear"), points.get("right_ear")
    if ear_left is not None and ear_right is not None:
        ears_y = (ear_left.y + ear_right.y) / 2
        values["head_hip_widths"] = (hips[1] - ears_y) * height / span
    return values


def _rates(picture, previous, stamp):
    """How fast the side measurements are changing. None without a previous reading of each."""
    rates = {}
    if previous is None or stamp <= previous.source_timestamp_ns:
        return rates
    dt = (stamp - previous.source_timestamp_ns) / 1e9
    for name, rate in (("back_tilt_deg", "back_tilt_rate"), ("head_hip_widths", "head_hip_rate")):
        before = getattr(previous, name, None)
        if picture.get(name) is not None and before is not None and dt > 0:
            rates[rate] = (picture[name] - before) / dt
    return rates


def side_line(body):
    """One lab line for the side measurements. A missing one is unavailable, never zero."""
    if body is None or body.back_tilt_deg is None:
        tilt = "back tilt unavailable"
    else:
        tilt = f"back tilt {body.back_tilt_deg:+.0f} deg"
    if body is None or body.head_hip_widths is None:
        head = "head above hips unavailable"
    else:
        head = f"head above hips {body.head_hip_widths:.2f} widths"
    return f"From the side: {tilt}; {head}"


def skeleton_measurements(world_joints):
    """Angles and distances from the 3D skeleton (medical B2). Empty for a recording without one.

    Axes, checked on the owner's Mac: x toward the person's left as the mirrored picture shows it,
    y down, z away from the camera; metres, centred between the hips. A value needs every point it
    uses; otherwise it is left out, and so None.
    """
    if world_joints is None:
        return {}
    at = {joint.name: joint.landmark for joint in world_joints}

    def middle(left, right):
        a, b = at.get(left), at.get(right)
        return None if a is None or b is None else ((a.x + b.x) / 2, (a.y + b.y) / 2, (a.z + b.z) / 2)

    def point(name):
        seen = at.get(name)
        return None if seen is None else (seen.x, seen.y, seen.z)

    shoulders, ears, hips, nose = middle("left_shoulder", "right_shoulder"), middle("left_ear", "right_ear"), \
        middle("left_hip", "right_hip"), point("nose")
    values = {}
    if shoulders and ears:
        rise = shoulders[1] - ears[1]  # y is down: positive when the ears are above
        values["neck_forward_deg"] = math.degrees(math.atan2(shoulders[2] - ears[2], rise))
        values["neck_side_deg"] = math.degrees(math.atan2(ears[0] - shoulders[0], rise))
        values["ear_above_shoulder_m"] = rise
    if shoulders and hips:
        rise = hips[1] - shoulders[1]
        values["trunk_forward_deg"] = math.degrees(math.atan2(hips[2] - shoulders[2], rise))
        values["trunk_side_deg"] = math.degrees(math.atan2(shoulders[0] - hips[0], rise))
    for side in ("left", "right"):
        elbow = _angle(point(f"{side}_shoulder"), point(f"{side}_elbow"), point(f"{side}_wrist"))
        knee = _angle(point(f"{side}_hip"), point(f"{side}_knee"), point(f"{side}_ankle"))
        wrist = point(f"{side}_wrist")
        if elbow is not None:
            values[f"{side}_elbow_deg"] = elbow
        if knee is not None:
            values[f"{side}_knee_deg"] = knee
        if wrist and nose:
            values[f"{side}_wrist_to_nose_m"] = math.dist(wrist, nose)
        if wrist and shoulders:
            values[f"{side}_wrist_to_chest_m"] = math.dist(wrist, shoulders)
    return values


def _angle(a, b, c):
    """The angle at b, in degrees, between b->a and b->c; None when a point is missing."""
    if a is None or b is None or c is None:
        return None
    u, v = np.subtract(a, b), np.subtract(c, b)
    lengths = np.linalg.norm(u) * np.linalg.norm(v)
    if lengths < 1e-9:
        return None
    return math.degrees(math.acos(float(np.clip(np.dot(u, v) / lengths, -1.0, 1.0))))


def hand_side(hand, joints, width, height):
    """Which of the body's wrists this hand is (HandDerivedSignals.body_side), from picture points."""
    left, right = joints.get("left_shoulder"), joints.get("right_shoulder")
    wrists = {side: joints.get(f"{side}_wrist") for side in ("left", "right")}
    wrists = {side: point for side, point in wrists.items() if point is not None}
    if left is None or right is None or not wrists:
        return None
    span = math.hypot((left.x - right.x) * width, (left.y - right.y) * height)
    if span < 1e-6:
        return None
    own = hand.image_landmarks[WRIST]
    side, gap = min(((side, math.hypot((own.x - point.x) * width, (own.y - point.y) * height) / span)
                     for side, point in wrists.items()), key=lambda pair: pair[1])
    return side if gap <= HAND_BODY_WIDTHS else "other"


def _turn(degrees):
    """A change of angle taken the short way round, so +179 to -179 is 2 degrees, not 358."""
    return (degrees + 180.0) % 360.0 - 180.0
