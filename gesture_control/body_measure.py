"""The body's sizes from one picture of the whole body (docs/identity/MEASURE_PLAN.md, S1-S2).

Each picture shows the person from the top of the head to the soles, so the height they told Ruby
sets the scale inside that picture: centimetres per pixel = height / (soles - top of the outline).
Nothing is added up across pictures, and no unit is carried from one picture to another.

Front (`front`), in the A-pose (arms about 30 degrees out, feet apart):
  - lengths between joints: shoulders, hip joints, upper arm, forearm, hand, thigh, shin, torso;
  - widths on the outline at lines found on the body, not at fixed fractions: the head's widest,
    the neck's narrowest, the chest just below the armpits (where the arms part from the body),
    the waist's narrowest, the hips' widest above the crotch, the thigh just below the crotch, the
    calf's widest;
  - each line's height above the soles, so the side picture reads its depth at the same height.

Side (`side`): the depth of the body at every centimetre of height (`profile`), the head's and
neck's own depths, and the foot from heel to toe.

Both give the shoulder and hip joints' heights above the soles (`shoulder_joint_h`, `hip_joint_h`),
the lengths two cameras share: if they disagree, a camera is tilted or not level (body_scan.py).

A missing size is absent, never a made-up number. `problem` says why a picture cannot be used,
as a short key the scan turns into what Ruby says.
"""

import math

import numpy as np

from gesture_control.config import (SCAN_ARMS_DEG, SCAN_CHEST_BELOW_CM, SCAN_FEET_APART, SCAN_THIGH_BELOW_CM,
                                    SCAN_TILT, SCAN_VISIBLE)

_EDGE_PX = 2.0  # an outline this close to the frame's edge may be cut off there
_TURNED = 0.45  # side on, the shoulders' span in the picture is at most this many torso lengths
SIDES = ("left", "right")


def _pixels(raw):
    """{joint: (x, y)} in pixels, of the joints seen clearly enough."""
    width, height = raw.camera.width, raw.camera.height
    return {joint.name: (joint.landmark.x * width, joint.landmark.y * height) for joint in raw.body.joints
            if joint.landmark is not None and (joint.landmark.visibility or 0.0) >= SCAN_VISIBLE}


def _mean(points):
    return (sum(p[0] for p in points) / len(points), sum(p[1] for p in points) / len(points))


class Outline:
    """The body's outline in pixels, read along level lines. Each line's stretches are found once."""

    def __init__(self, points):
        start = np.asarray(points, float)
        end = np.roll(start, -1, axis=0)
        sloped = start[:, 1] != end[:, 1]  # a level edge crosses no level line
        start, end = start[sloped], end[sloped]
        self._x, self._y = start[:, 0], start[:, 1]
        self._low, self._high = np.minimum(start[:, 1], end[:, 1]), np.maximum(start[:, 1], end[:, 1])
        self._slope = (end[:, 0] - start[:, 0]) / (end[:, 1] - start[:, 1])
        self._runs = {}
        self.top, self.bottom = float(min(p[1] for p in points)), float(max(p[1] for p in points))

    def runs_at(self, y):
        """The stretches inside the outline along the level line at `y`: [(left, right)], left to right."""
        if y not in self._runs:
            hit = (self._low <= y) & (y < self._high)
            crossings = np.sort(self._x[hit] + (y - self._y[hit]) * self._slope[hit]).tolist()
            self._runs[y] = list(zip(crossings[::2], crossings[1::2]))
        return self._runs[y]


def run_around(runs, x):
    """The stretch that holds `x`, or None."""
    return next(((left, right) for left, right in runs if left <= x <= right), None)


def _along(a, b, y):
    """The x of the line from a to b at height y (extended past them)."""
    return a[0] if b[1] == a[1] else a[0] + (y - a[1]) * (b[0] - a[0]) / (b[1] - a[1])


def _rows(top, bottom):
    """Every pixel row from `top` down to `bottom`."""
    return range(math.ceil(min(top, bottom)), math.floor(max(top, bottom)) + 1)


def _body(raw):
    """(joints, outline in pixels, top, soles) or a problem key."""
    if raw.body is None or not raw.body.valid or raw.body.outline is None:
        return "absent"
    seen = _pixels(raw)
    if not all(any(f"{side}_{joint}" in seen for side in SIDES) for joint in ("shoulder", "hip")):
        return "absent"
    shape = Outline([(x * raw.camera.width, y * raw.camera.height) for x, y in raw.body.outline])
    top, soles = shape.top, shape.bottom
    if top <= _EDGE_PX or "nose" not in seen:
        return "head cut"
    if soles >= raw.camera.height - _EDGE_PX or not any(f"{side}_ankle" in seen for side in SIDES):
        return "feet cut"
    return seen, shape, top, soles


def framing(raw):
    """Why this picture does not hold the whole body ("absent", "head cut", "feet cut"), or None."""
    found = _body(raw)
    return found if isinstance(found, str) else None


def turned(raw):
    """Whether the person stands side on to this camera, or None when it cannot be told."""
    if raw.body is None or not raw.body.valid:
        return None
    seen = _pixels(raw)
    shoulders = [seen[f"{side}_shoulder"] for side in SIDES if f"{side}_shoulder" in seen]
    hips = [seen[f"{side}_hip"] for side in SIDES if f"{side}_hip" in seen]
    if not shoulders or not hips:
        return None
    if len(shoulders) < 2:
        return True
    torso = abs(_mean(hips)[1] - _mean(shoulders)[1])
    return torso > 0 and abs(shoulders[0][0] - shoulders[1][0]) / torso <= _TURNED


def front(raw, height_cm):
    """({size: centimetres}, None) from a picture facing the camera in the A-pose, or ({}, problem)."""
    found = _body(raw)
    if isinstance(found, str):
        return {}, found
    seen, shape, top, soles = found
    if turned(raw):
        return {}, "square"
    if not all(f"{side}_{joint}" in seen for side in SIDES for joint in ("shoulder", "hip", "knee", "ankle")):
        return {}, "feet cut" if not all(f"{side}_ankle" in seen for side in SIDES) else "absent"
    per = height_cm / (soles - top)  # centimetres per pixel, in this picture
    shoulder, hip = _mean([seen[f"{s}_shoulder"] for s in SIDES]), _mean([seen[f"{s}_hip"] for s in SIDES])
    ankle = _mean([seen[f"{s}_ankle"] for s in SIDES])
    if abs(shoulder[0] - ankle[0]) > SCAN_TILT * (ankle[1] - shoulder[1]):
        return {}, "tilted"
    if not all(f"{s}_{j}" in seen for s in SIDES for j in ("elbow", "wrist")):
        return {}, "pose"
    for s in SIDES:
        (sx, sy), (wx, wy) = seen[f"{s}_shoulder"], seen[f"{s}_wrist"]
        if not SCAN_ARMS_DEG[0] <= math.degrees(math.atan2(abs(wx - sx), wy - sy)) <= SCAN_ARMS_DEG[1]:
            return {}, "pose"
    hip_span = math.dist(seen["left_hip"], seen["right_hip"])
    if math.dist(seen["left_ankle"], seen["right_ankle"]) < SCAN_FEET_APART * hip_span:
        return {}, "feet together"

    def centre(y):
        return _along(shoulder, hip, y)

    def arm_x(s, y):
        joints = (seen[f"{s}_shoulder"], seen[f"{s}_elbow"], seen[f"{s}_wrist"])
        a, b = joints[:2] if y <= joints[1][1] else joints[1:]
        return _along(a, b, y)

    def torso(y):
        """The stretch around the body's middle at row y, or None while an arm is part of it."""
        run = run_around(shape.runs_at(y), centre(y))
        if run is None or any(run[0] <= arm_x(s, y) <= run[1] for s in SIDES):
            return None
        return run

    def height(y):
        return (soles - y) * per

    sizes = {
        "shoulder_width": math.dist(seen["left_shoulder"], seen["right_shoulder"]) * per,
        "hip_joint_width": hip_span * per,
        "torso": (hip[1] - shoulder[1]) * per,
        "shoulder_joint_h": height(shoulder[1]), "hip_joint_h": height(hip[1]),
    }
    for size, a, b in (("upper_arm", "shoulder", "elbow"), ("forearm", "elbow", "wrist"), ("hand", "wrist", "index"),
                       ("thigh", "hip", "knee"), ("shin", "knee", "ankle")):
        lengths = [math.dist(seen[f"{s}_{a}"], seen[f"{s}_{b}"]) for s in SIDES if f"{s}_{a}" in seen
                   and f"{s}_{b}" in seen]
        if lengths:
            sizes[size] = sum(lengths) / len(lengths) * per

    ears = [seen[f"{s}_ear"] for s in SIDES if f"{s}_ear" in seen]
    ear_y = _mean(ears)[1] if ears else seen["nose"][1]
    head = [run_around(shape.runs_at(y), seen["nose"][0]) for y in _rows(top + 0.25 * (ear_y - top), ear_y)]
    head = [run[1] - run[0] for run in head if run is not None]
    if head:
        sizes["head_width"] = max(head) * per
    neck = [run_around(shape.runs_at(y), centre(y)) for y in _rows(ear_y + 0.35 * (shoulder[1] - ear_y), shoulder[1])]
    neck = [right - left for left, right in (run for run in neck if run is not None)]
    if neck:
        sizes["neck_width"] = min(neck) * per

    armpit = next((y for y in _rows(shoulder[1] + 0.05 * (hip[1] - shoulder[1]), hip[1]) if torso(y) is not None), None)
    if armpit is None:
        return {}, "pose"  # the arms touch the body all the way down
    chest_y = armpit + SCAN_CHEST_BELOW_CM / per
    chest = torso(chest_y)
    if chest is None:
        return {}, "pose"
    sizes["chest_width"], sizes["chest_h"] = (chest[1] - chest[0]) * per, height(chest_y)
    waist = [(right - left, y) for y in _rows(chest_y, hip[1]) if (run := torso(y)) is not None
             for left, right in (run,)]
    if waist:
        width, y = min(waist)
        sizes["waist_width"], sizes["waist_h"] = width * per, height(y)

    knee_y = _mean([seen[f"{s}_knee"] for s in SIDES])[1]
    crotch = next((y for y in _rows(hip[1], knee_y) if run_around(shape.runs_at(y), hip[0]) is None), None)
    if crotch is None:
        return {}, "feet together"
    hips = [(right - left, -y) for y in _rows(hip[1] - 0.1 * (hip[1] - shoulder[1]), crotch - 1)
            if (run := torso(y)) is not None for left, right in (run,)]
    if hips:
        width, y = max(hips)
        sizes["hip_width"], sizes["hip_h"] = width * per, height(-y)

    def leg(s, y, upper):
        a, b = (seen[f"{s}_hip"], seen[f"{s}_knee"]) if upper else (seen[f"{s}_knee"], seen[f"{s}_ankle"])
        return run_around(shape.runs_at(y), _along(a, b, y))

    thigh_y = crotch + SCAN_THIGH_BELOW_CM / per
    thighs = [leg(s, thigh_y, True) for s in SIDES]
    if None in thighs or thighs[0] == thighs[1]:
        return {}, "feet together"  # one stretch holds both legs
    sizes["thigh_width"] = sum(right - left for left, right in thighs) / 2 * per
    sizes["thigh_h"] = height(thigh_y)
    calves = []
    for s in SIDES:
        k, a = seen[f"{s}_knee"][1], seen[f"{s}_ankle"][1]
        widths = [(right - left, y) for y in _rows(k + 0.15 * (a - k), a - 0.35 * (a - k))
                  if (run := leg(s, y, False)) is not None for left, right in (run,)]
        if widths:
            calves.append(max(widths))
    if calves:
        sizes["calf_width"] = sum(width for width, _ in calves) / len(calves) * per
        sizes["calf_h"] = height(sum(y for _, y in calves) / len(calves))
    return sizes, None


def side(raw, height_cm):
    """({size: centimetres, "profile": [depth or None at each centimetre above the soles]}, None) from a
    picture side on, or ({}, problem)."""
    if turned(raw) is False:
        return {}, "turn"
    found = _body(raw)
    if isinstance(found, str):
        return {}, found
    seen, shape, top, soles = found
    per = height_cm / (soles - top)
    shoulder = _mean([seen[f"{s}_shoulder"] for s in SIDES if f"{s}_shoulder" in seen])
    hip = _mean([seen[f"{s}_hip"] for s in SIDES if f"{s}_hip" in seen])
    ankle = _mean([seen[f"{s}_ankle"] for s in SIDES if f"{s}_ankle" in seen])
    ears = [seen[f"{s}_ear"] for s in SIDES if f"{s}_ear" in seen]
    ear = _mean(ears) if ears else seen["nose"]

    def axis(y):
        """The body's upright line, side on: from the ankles to the ears."""
        return _along(ankle, ear, y)

    def depth(y):
        runs = shape.runs_at(y)
        run = run_around(runs, axis(y)) or max(runs, key=lambda r: r[1] - r[0], default=None)
        return None if run is None else run[1] - run[0]

    sizes = {"shoulder_joint_h": (soles - shoulder[1]) * per, "hip_joint_h": (soles - hip[1]) * per}
    profile = []
    for centimetre in range(int(height_cm) + 1):
        found_depth = depth(soles - centimetre / per)
        profile.append(None if found_depth is None else found_depth * per)
    sizes["profile"] = profile
    head = [d for y in _rows(top + 0.25 * (ear[1] - top), ear[1]) if (d := depth(y)) is not None]
    if head:
        sizes["head_depth"] = max(head) * per
    neck = [d for y in _rows(ear[1] + 0.35 * (shoulder[1] - ear[1]), shoulder[1]) if (d := depth(y)) is not None]
    if neck:
        sizes["neck_depth"] = min(neck) * per
    feet = [math.dist(seen[f"{s}_heel"], seen[f"{s}_foot_index"]) for s in SIDES
            if f"{s}_heel" in seen and f"{s}_foot_index" in seen]
    if feet:
        sizes["foot"] = max(feet) * per  # side on, the nearer foot is seen whole
    for fraction in (50, 60, 72):  # depths at fixed heights, for the scan to tell when readings are steady
        at = profile[round(height_cm * fraction / 100)]
        if at is not None:
            sizes[f"d{fraction}"] = at
    return sizes, None


def depth_at(profile, height_cm):
    """The depth at `height_cm` above the soles from a side profile, or None."""
    index = round(height_cm)
    return profile[index] if 0 <= index < len(profile) else None


def ellipse(width, depth):
    """The circumference around a width and a depth (Ramanujan's approximation of an ellipse)."""
    a, b = width / 2, depth / 2
    return math.pi * (3 * (a + b) - math.sqrt((3 * a + b) * (a + 3 * b)))
