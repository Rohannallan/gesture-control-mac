"""The whole body's sizes from one frame, for the guided scan (owner, 8 December 2026).

From the front, widths come from the silhouette's outline, along level lines at the head, neck,
chest, waist, hips, thighs and calves, with the height (top of the outline to the bottom) and the
arm span (arms out, fingertip to fingertip). Each is in the frame's span between the shoulder
joints: a proportion of the person, the same at any distance. From the side, depths come along the
same lines, in the frame's torso length (shoulders to hips), which a side view shows as well as a
front one. The scale (scale.py) turns both into centimetres. Where a line falls is set in
config.py (SCAN_CHEST_AT and the rest).

The 3D skeleton gives the hand (wrist to the index knuckle) and the foot (heel to toe), in the
pose model's metres. A circumference is an ellipse around a width and a depth at the same line:
an estimate, and clothes add to it.

A missing size is absent, never a made-up number: a line the outline does not cross, a part out
of the picture, or an outline that touches the frame's edge where it is measured.
"""

import math

from gesture_control.config import (SCAN_CALF_AT, SCAN_CHEST_AT, SCAN_HIPS_AT, SCAN_THIGH_AT, SCAN_VISIBLE,
                                    SCAN_WAIST_AT)
from gesture_control.derive import width_at

_EDGE_PX = 1.0  # an outline this close to the frame's edge may be cut off there


def _pixels(raw):
    """{joint: (x, y)} in pixels, of the joints seen clearly enough."""
    width, height = raw.camera.width, raw.camera.height
    return {joint.name: (joint.landmark.x * width, joint.landmark.y * height) for joint in raw.body.joints
            if joint.landmark is not None and (joint.landmark.visibility or 0.0) >= SCAN_VISIBLE}


def _mean(points):
    return (sum(p[0] for p in points) / len(points), sum(p[1] for p in points) / len(points))


def _shape(raw):
    width, height = raw.camera.width, raw.camera.height
    return [(x * width, y * height) for x, y in raw.body.outline]


def _leg_width(shape, top, bottom, at):
    """The width of one leg, `at` of the way from `top` joint to `bottom` joint, around the leg."""
    y = top[1] + at * (bottom[1] - top[1])
    return width_at(shape, y, top[0] + at * (bottom[0] - top[0]))


def front(raw):
    """{size: value in shoulder spans} from a frame facing the camera; empty without the shoulders or an outline."""
    if raw.body is None or not raw.body.valid or raw.body.outline is None:
        return {}
    seen = _pixels(raw)
    if "left_shoulder" not in seen or "right_shoulder" not in seen:
        return {}
    span = math.dist(seen["left_shoulder"], seen["right_shoulder"])
    if span < 1e-6:
        return {}
    shape = _shape(raw)
    cx, sy = _mean((seen["left_shoulder"], seen["right_shoulder"]))
    xs, ys = [x for x, _ in shape], [y for _, y in shape]
    found = {}
    if "left_ear" in seen and "right_ear" in seen:
        ey = _mean((seen["left_ear"], seen["right_ear"]))[1]
        found["head_w"] = width_at(shape, ey, cx)
        found["neck_w"] = width_at(shape, (ey + sy) / 2, cx)
    if min(ys) > _EDGE_PX:
        found["head_top"] = sy - min(ys)
    if "left_hip" in seen and "right_hip" in seen:
        hx, hy = _mean((seen["left_hip"], seen["right_hip"]))
        torso = hy - sy
        found["chest_w"] = width_at(shape, sy + SCAN_CHEST_AT * torso, cx)
        found["waist_w"] = width_at(shape, sy + SCAN_WAIST_AT * torso, cx + SCAN_WAIST_AT * (hx - cx))
        found["hips_w"] = width_at(shape, sy + SCAN_HIPS_AT * torso, hx)
    for size, top, bottom, at in (("thigh_w", "hip", "knee", SCAN_THIGH_AT), ("calf_w", "knee", "ankle", SCAN_CALF_AT)):
        legs = [_leg_width(shape, seen[f"{side}_{top}"], seen[f"{side}_{bottom}"], at) for side in ("left", "right")
                if f"{side}_{top}" in seen and f"{side}_{bottom}" in seen]
        legs = [leg for leg in legs if leg is not None]
        if legs:
            found[size] = sum(legs) / len(legs)
    if min(ys) > _EDGE_PX and max(ys) < raw.camera.height - _EDGE_PX and \
            ("left_ankle" in seen or "right_ankle" in seen):
        found["height"] = max(ys) - min(ys)
    if min(xs) > _EDGE_PX and max(xs) < raw.camera.width - _EDGE_PX and \
            "left_wrist" in seen and "right_wrist" in seen:
        found["span"] = max(xs) - min(xs)
    return {size: value / span for size, value in found.items() if value is not None}


def side(raw):
    """{size: value in torso lengths} from a frame of the person side on; empty without a shoulder, a hip
    and an outline."""
    if raw.body is None or not raw.body.valid or raw.body.outline is None:
        return {}
    seen = _pixels(raw)
    shoulders = [seen[name] for name in ("left_shoulder", "right_shoulder") if name in seen]
    hips = [seen[name] for name in ("left_hip", "right_hip") if name in seen]
    if not shoulders or not hips:
        return {}
    (sx, sy), (hx, hy) = _mean(shoulders), _mean(hips)
    torso = math.dist((sx, sy), (hx, hy))
    if torso < 1e-6:
        return {}
    shape = _shape(raw)
    found = {}
    ears = [seen[name] for name in ("left_ear", "right_ear") if name in seen]
    if ears:
        ex, ey = _mean(ears)
        found["head_d"] = width_at(shape, ey, ex)
        found["neck_d"] = width_at(shape, (ey + sy) / 2, (ex + sx) / 2)
    for size, at in (("chest_d", SCAN_CHEST_AT), ("waist_d", SCAN_WAIST_AT), ("hips_d", SCAN_HIPS_AT)):
        found[size] = width_at(shape, sy + at * (hy - sy), sx + at * (hx - sx))  # on the torso's line
    legs = [_leg_width(shape, seen[f"{s}_hip"], seen[f"{s}_knee"], SCAN_THIGH_AT) for s in ("left", "right")
            if f"{s}_hip" in seen and f"{s}_knee" in seen]
    legs = [leg for leg in legs if leg is not None]
    if legs:
        found["thigh_d"] = max(legs)  # side on, the legs overlap: the nearer leg's outline holds both
    return {size: value / torso for size, value in found.items() if value is not None}


def skeleton(raw):
    """{size: metres} of the hand and the foot from the 3D skeleton, left and right together."""
    world = raw.body.world_joints if raw.body is not None else None
    if not world:
        return {}
    at = {joint.name: joint.landmark for joint in world if joint.landmark is not None
          and (joint.landmark.visibility or 0.0) >= SCAN_VISIBLE}
    found = {}
    for size, a, b in (("hand_m", "wrist", "index"), ("foot_m", "heel", "foot_index")):
        lengths = [math.dist(at[f"{s}_{a}"][:3], at[f"{s}_{b}"][:3]) for s in ("left", "right")
                   if f"{s}_{a}" in at and f"{s}_{b}" in at]
        if lengths:
            found[size] = sum(lengths) / len(lengths)
    return found


def ellipse(width, depth):
    """The circumference around a width and a depth (Ramanujan's approximation of an ellipse)."""
    a, b = width / 2, depth / 2
    return math.pi * (3 * (a + b) - math.sqrt((3 * a + b) * (a + 3 * b)))
