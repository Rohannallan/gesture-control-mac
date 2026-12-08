"""The body's sizes from one picture, each size on its own (docs/identity/SCAN_SOP.md, §4-§5).

A picture is first looked at (`look`): a body, upright, its joints and outline in pixels. A
picture on its side, or a body not seen, is refused whole: nothing in it can be measured.

The scale (`scale_of`): a picture showing the person from the top of the head to the soles, each
at least SCAN_MARGIN of the picture inside its edge, gives centimetres per pixel from the height
they told Ruby: height / (soles - top of the outline). A picture with the head or the feet too near
the edge may use the scale of a full picture taken just before (`holds`): within SCAN_HOLD_S, while
the torso's length in pixels is within SCAN_HOLD of that picture's, so he has not moved nearer or
further.

Each size then has its own conditions, the parts of the body it needs and nothing else (§5): a
head cut off does not stop the waist, legs together do not stop the shoulders. `front` and `side`
return ({size: centimetres}, {size: why not}); a size is in one or the other, or in neither when
the picture has nothing to say about it.

Front, in the A-pose (arms about 30 degrees out, feet apart):
  - lengths between joints: shoulders, hip joints, torso, and each side's upper arm, forearm,
    thigh and shin (a bent elbow or knee refuses them), and the hand;
  - widths on the outline at lines found on the body: the head's widest, the neck's narrowest, the
    chest just below the armpits, the waist's narrowest, the hips' widest above the crotch, the
    thigh just below the crotch, the calf's widest; each line's height above the soles
    (`<place>_h`), so the side picture reads its depth at the same height;
  - the shoulder and hip joints' heights above the soles.

Side: the shoulders' height above the soles (`side_shoulder_h`, to compare with the front), the head's and neck's
depths, the foot from heel to toe on the outline, and the depth at each line the front found.

A missing size is absent, never a made-up number. A reason is a short key the scan turns into
words (body_scan.advice).
"""

import math
from dataclasses import dataclass

import numpy as np

from gesture_control.config import (SCAN_ARMS_DEG, SCAN_BENT_DEG, SCAN_CHEST_BELOW_CM, SCAN_CLEAR, SCAN_FEET_APART,
                                    SCAN_HOLD, SCAN_HOLD_S, SCAN_MARGIN, SCAN_THIGH_BELOW_CM, SCAN_UPRIGHT_DEG,
                                    SCAN_VISIBLE)

_TURNED = 0.45  # side on, the shoulders' span in the picture is at most this many torso lengths
SIDES = ("left", "right")
PLACES = ("chest", "waist", "hip", "thigh", "calf")  # the lines found on the front, read again side on
_FOOT_CM = (0.5, 2.0)  # the foot is read this far above the soles, side on: heel to toe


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


def _bend(a, b, c):
    """How far the limb a-b-c is bent at b, in degrees: 0 when straight."""
    first, second = (a[0] - b[0], a[1] - b[1]), (c[0] - b[0], c[1] - b[1])
    norms = math.hypot(*first) * math.hypot(*second)
    if norms == 0:
        return 180.0
    cosine = max(-1.0, min(1.0, (first[0] * second[0] + first[1] * second[1]) / norms))
    return 180.0 - math.degrees(math.acos(cosine))


@dataclass(frozen=True)
class Look:
    """One usable picture: its joints and outline in pixels."""

    seen: dict  # {joint: (x, y)}
    shape: Outline
    height: int  # the picture's rows
    cue: float  # the torso's length in pixels: shoulders' middle to hips' middle

    @property
    def margin(self):
        return SCAN_MARGIN * self.height

    def head_in(self):
        return self.shape.top >= self.margin and "nose" in self.seen

    def feet_in(self):
        return self.shape.bottom <= self.height - self.margin and any(f"{s}_ankle" in self.seen for s in SIDES)

    def has(self, *names):
        return all(name in self.seen for name in names)

    def middle(self, joint):
        """The middle of the left and right `joint` seen, or None."""
        found = [self.seen[f"{s}_{joint}"] for s in SIDES if f"{s}_{joint}" in self.seen]
        return _mean(found) if found else None


def look(raw):
    """(Look, None), or (None, why the picture cannot be used: "absent" or "sideways")."""
    body = raw.body
    if body is None or not body.valid or body.outline is None:
        return None, "absent"
    seen = _pixels(raw)
    shoulders = [seen[f"{s}_shoulder"] for s in SIDES if f"{s}_shoulder" in seen]
    hips = [seen[f"{s}_hip"] for s in SIDES if f"{s}_hip" in seen]
    if not shoulders or not hips:
        return None, "absent"
    shoulder, hip = _mean(shoulders), _mean(hips)
    down = hip[1] - shoulder[1]
    if down <= 0 or math.degrees(math.atan2(abs(hip[0] - shoulder[0]), down)) > SCAN_UPRIGHT_DEG:
        return None, "sideways"  # the camera on its side, its picture not yet turned upright
    shape = Outline([(x * raw.camera.width, y * raw.camera.height) for x, y in body.outline])
    return Look(seen, shape, raw.camera.height, math.dist(shoulder, hip)), None


def turned(view):
    """Whether the person stands side on to the camera."""
    shoulders = [view.seen[f"{s}_shoulder"] for s in SIDES if f"{s}_shoulder" in view.seen]
    if len(shoulders) < 2:
        return True
    return abs(shoulders[0][0] - shoulders[1][0]) <= _TURNED * view.cue


@dataclass(frozen=True)
class Scale:
    """Centimetres per pixel at the person's distance, and where the top and soles were."""

    per: float
    top: float
    soles: float
    cue: float
    at: float  # seconds


def scale_of(view, height_cm, now):
    """(Scale, None) from a picture holding the whole body inside the margin, or (None, "head cut" or
    "feet cut")."""
    if not view.head_in():
        return None, "head cut"
    if not view.feet_in():
        return None, "feet cut"
    top, soles = view.shape.top, view.shape.bottom
    return Scale(height_cm / (soles - top), top, soles, view.cue, now), None


def holds(scale, view, now):
    """Whether an earlier picture's scale still holds for this one: taken just before, and he has not
    moved nearer or further."""
    return scale is not None and now - scale.at <= SCAN_HOLD_S and abs(view.cue - scale.cue) <= SCAN_HOLD * scale.cue


def _arms_out(view):
    """Whether both arms are out in the A-pose; None when an arm is not seen."""
    if not view.has(*(f"{s}_{j}" for s in SIDES for j in ("shoulder", "wrist"))):
        return None
    for s in SIDES:
        (sx, sy), (wx, wy) = view.seen[f"{s}_shoulder"], view.seen[f"{s}_wrist"]
        if not SCAN_ARMS_DEG[0] <= math.degrees(math.atan2(abs(wx - sx), wy - sy)) <= SCAN_ARMS_DEG[1]:
            return False
    return True


def front(view, scale):
    """({size: cm}, {size: why not}) from a picture facing the camera."""
    seen, shape, per = view.seen, view.shape, scale.per
    sizes, refused = {}, {}

    def height(y):
        return (scale.soles - y) * per

    shoulder, hip = view.middle("shoulder"), view.middle("hip")
    shoulders, hips = view.has("left_shoulder", "right_shoulder"), view.has("left_hip", "right_hip")
    arms = _arms_out(view)
    if not shoulders:
        refused["shoulder_width"] = "not seen"
    elif arms is False:
        refused["shoulder_width"] = "pose"
    else:
        sizes["shoulder_width"] = math.dist(seen["left_shoulder"], seen["right_shoulder"]) * per
    if hips:
        sizes["hip_joint_width"] = math.dist(seen["left_hip"], seen["right_hip"]) * per
    else:
        refused["hip_joint_width"] = "not seen"
    sizes["torso"] = (hip[1] - shoulder[1]) * per
    sizes["shoulder_joint_h"], sizes["hip_joint_h"] = height(shoulder[1]), height(hip[1])

    for s in SIDES:
        for (upper, lower), (a, b, c) in ((("upper_arm", "forearm"), ("shoulder", "elbow", "wrist")),
                                          (("thigh", "shin"), ("hip", "knee", "ankle"))):
            names = (f"{s}_{upper}", f"{s}_{lower}")
            if not view.has(f"{s}_{a}", f"{s}_{b}", f"{s}_{c}"):
                refused.update(dict.fromkeys(names, "not seen"))
            elif _bend(seen[f"{s}_{a}"], seen[f"{s}_{b}"], seen[f"{s}_{c}"]) > SCAN_BENT_DEG:
                refused.update(dict.fromkeys(names, "bent"))
            else:
                sizes[names[0]] = math.dist(seen[f"{s}_{a}"], seen[f"{s}_{b}"]) * per
                sizes[names[1]] = math.dist(seen[f"{s}_{b}"], seen[f"{s}_{c}"]) * per
    hands = [math.dist(seen[f"{s}_wrist"], seen[f"{s}_index"]) for s in SIDES if view.has(f"{s}_wrist", f"{s}_index")]
    if hands:
        sizes["hand"] = sum(hands) / len(hands) * per
    else:
        refused["hand"] = "not seen"

    _head_and_neck(view, shoulder, per, sizes, refused)
    _torso_lines(view, shoulder, hip, arms, per, height, sizes, refused)
    _leg_lines(view, shoulder, hip, per, height, sizes, refused)
    return sizes, refused


def _head_and_neck(view, shoulder, per, sizes, refused):
    seen, shape = view.seen, view.shape
    if "nose" not in seen:
        refused["head_width"] = refused["neck_width"] = "not seen"
        return
    if any(f"{s}_wrist" in seen and seen[f"{s}_wrist"][1] < shoulder[1] for s in SIDES):
        refused["head_width"] = refused["neck_width"] = "pose"  # a hand up near the head
        return
    ears = [seen[f"{s}_ear"] for s in SIDES if f"{s}_ear" in seen]
    ear_y = _mean(ears)[1] if ears else seen["nose"][1]
    if not view.head_in():
        refused["head_width"] = "head cut"
    else:
        top = shape.top
        head = [run_around(shape.runs_at(y), seen["nose"][0]) for y in _rows(top + 0.25 * (ear_y - top), ear_y)]
        head = [right - left for left, right in (run for run in head if run is not None)]
        if head:
            sizes["head_width"] = max(head) * per
        else:
            refused["head_width"] = "not seen"
    neck = [run_around(shape.runs_at(y), _along(seen["nose"], shoulder, y))
            for y in _rows(ear_y + 0.35 * (shoulder[1] - ear_y), shoulder[1])]
    neck = [right - left for left, right in (run for run in neck if run is not None)]
    if neck:
        sizes["neck_width"] = min(neck) * per
    else:
        refused["neck_width"] = "not seen"


def _torso_lines(view, shoulder, hip, arms, per, height, sizes, refused):
    """The chest, waist and hip widths, where the torso's outline is clear of the arms."""
    seen, shape = view.seen, view.shape
    lines = ("chest_width", "waist_width", "hip_width")
    if not view.has(*(f"{s}_{j}" for s in SIDES for j in ("shoulder", "elbow", "wrist", "hip"))):
        refused.update(dict.fromkeys(lines, "not seen"))
        return
    if arms is False:
        refused.update(dict.fromkeys(lines, "pose"))
        return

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

    armpit = next((y for y in _rows(shoulder[1] + 0.05 * (hip[1] - shoulder[1]), hip[1]) if torso(y) is not None), None)
    chest_y = None if armpit is None else armpit + SCAN_CHEST_BELOW_CM / per
    chest = None if chest_y is None else torso(chest_y)
    if chest is None:
        refused.update(dict.fromkeys(lines, "arms touching"))  # the arms touch the body below the armpits
        return
    sizes["chest_width"], sizes["chest_h"] = (chest[1] - chest[0]) * per, height(chest_y)

    rows = _rows(chest_y, hip[1])
    waist = [(run[1] - run[0], y) for y in rows if (run := torso(y)) is not None]
    if len(waist) < SCAN_CLEAR * len(rows):
        refused["waist_width"] = "arms touching"
    else:
        width, y = min(waist)
        sizes["waist_width"], sizes["waist_h"] = width * per, height(y)

    crotch = _crotch(view, hip)
    if crotch is None:
        refused["hip_width"] = "feet together"
        return
    rows = _rows(hip[1] - 0.1 * (hip[1] - shoulder[1]), crotch - 1)
    hips = [(run[1] - run[0], -y) for y in rows if (run := torso(y)) is not None]
    if not hips or len(hips) < SCAN_CLEAR * len(rows):
        refused["hip_width"] = "arms touching"
    else:
        width, y = max(hips)
        sizes["hip_width"], sizes["hip_h"] = width * per, height(-y)


def _crotch(view, hip):
    """The first row below the hip joints where the outline parts between the legs, or None."""
    knee = view.middle("knee")
    if knee is None:
        return None
    return next((y for y in _rows(hip[1], knee[1]) if run_around(view.shape.runs_at(y), hip[0]) is None), None)


def _leg_lines(view, shoulder, hip, per, height, sizes, refused):
    """The thigh's width just below the crotch and the calf's widest, each leg its own stretch."""
    seen, shape = view.seen, view.shape
    legs = view.has(*(f"{s}_{j}" for s in SIDES for j in ("hip", "knee", "ankle")))
    if not legs:
        refused["thigh_width"] = refused["calf_width"] = "feet cut" if not view.feet_in() else "not seen"
        return

    def leg(s, y, upper):
        a, b = (seen[f"{s}_hip"], seen[f"{s}_knee"]) if upper else (seen[f"{s}_knee"], seen[f"{s}_ankle"])
        return run_around(shape.runs_at(y), _along(a, b, y))

    apart = math.dist(seen["left_ankle"], seen["right_ankle"]) >= SCAN_FEET_APART * \
        math.dist(seen["left_hip"], seen["right_hip"])
    crotch = _crotch(view, hip)
    if not apart or crotch is None:
        refused["thigh_width"] = "feet together"
    else:
        thigh_y = crotch + SCAN_THIGH_BELOW_CM / per
        thighs = [leg(s, thigh_y, True) for s in SIDES]
        if None in thighs or thighs[0] == thighs[1]:
            refused["thigh_width"] = "feet together"  # one stretch holds both legs
        else:
            sizes["thigh_width"] = sum(right - left for left, right in thighs) / 2 * per
            sizes["thigh_h"] = height(thigh_y)
    calves = []
    for s in SIDES:
        k, a = seen[f"{s}_knee"][1], seen[f"{s}_ankle"][1]
        widths = [(run[1] - run[0], y) for y in _rows(k + 0.15 * (a - k), a - 0.35 * (a - k))
                  if (run := leg(s, y, False)) is not None]
        if widths:
            calves.append(max(widths))
    if len(calves) == 2 and apart:
        sizes["calf_width"] = sum(width for width, _ in calves) / 2 * per
        sizes["calf_h"] = height(sum(y for _, y in calves) / 2)
    else:
        refused["calf_width"] = "feet together"


def side(view, scale, lines=None):
    """({size: cm}, {size: why not}) from a picture side on. `lines`: {place: height above the soles in cm}
    found on the front, whose depths are read here as `<place>_depth`."""
    seen, shape, per, soles = view.seen, view.shape, scale.per, scale.soles
    sizes, refused = {}, {}
    shoulder = view.middle("shoulder")
    sizes["side_shoulder_h"] = (soles - shoulder[1]) * per
    ears = [seen[f"{s}_ear"] for s in SIDES if f"{s}_ear" in seen]
    head = _mean(ears) if ears else seen.get("nose", shoulder)
    foot = view.middle("ankle") or view.middle("hip")

    def depth(y):
        runs = shape.runs_at(y)
        run = run_around(runs, _along(foot, head, y)) or max(runs, key=lambda r: r[1] - r[0], default=None)
        return None if run is None else run[1] - run[0]

    if not view.head_in():
        refused["head_depth"] = "head cut"
    else:
        found = [d for y in _rows(shape.top + 0.25 * (head[1] - shape.top), head[1]) if (d := depth(y)) is not None]
        sizes["head_depth"] = max(found) * per if found else None
    found = [d for y in _rows(head[1] + 0.35 * (shoulder[1] - head[1]), shoulder[1]) if (d := depth(y)) is not None]
    sizes["neck_depth"] = min(found) * per if found else None
    if not view.feet_in():
        refused["foot"] = "feet cut"
    else:
        rows = _rows(soles - _FOOT_CM[1] / per, soles - _FOOT_CM[0] / per)
        found = [max(run[1] - run[0] for run in runs) for y in rows if (runs := shape.runs_at(y))]
        sizes["foot"] = max(found) * per if found else None
    for place, at in (lines or {}).items():
        y = soles - at / per
        if y <= shape.top or y >= shape.bottom:
            refused[f"{place}_depth"] = "head cut" if y <= shape.top else "feet cut"
        else:
            found = depth(y)
            sizes[f"{place}_depth"] = None if found is None else found * per
    for size in [size for size, value in sizes.items() if value is None]:
        del sizes[size]
        refused[size] = "not seen"
    return sizes, refused


def ellipse(width, depth):
    """The circumference around a width and a depth (Ramanujan's approximation of an ellipse)."""
    a, b = width / 2, depth / 2
    return math.pi * (3 * (a + b) - math.sqrt((3 * a + b) * (a + 3 * b)))
