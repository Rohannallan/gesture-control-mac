"""The whole body's sizes, a part at a time, for the guided scan (owner, 8 December 2026).

He has two cameras, and neither sees him from head to feet at once: the scan starts at the head
and he moves the cameras down. So no size here needs the whole body in one picture. Each is in a
unit seen in the same picture, and the units are linked through the pictures that hold two of them:

  - shoulder spans (the span between the shoulder joints): the head, neck, chest, waist and hips
    widths, the head's height above the shoulders, the arm span, and, with the hips in the same
    picture, the torso's height and the span between the hip joints;
  - hip spans: the thigh and calf widths and the height from the hip joints to the soles, for the
    pictures of the legs, which need not show the shoulders;
  - torso lengths, side on: the depths of the head, neck, chest, waist and hips;
  - thigh lengths, side on: the thigh's depth.

So his height in shoulder spans is the head's height above the shoulders, plus the torso's height,
plus the legs' height in hip spans times the hips' span. The scale (scale.py, or his told height)
turns all of it into centimetres. Where a line falls is set in config.py (SCAN_CHEST_AT and the
rest). Heights are read upright, so a camera moved down should stay level, not tilted.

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
HIP_SPANS = {"thigh_w", "calf_w", "leg_v"}  # front sizes in hip spans; the rest of front() is in shoulder spans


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


def _both(seen, joint):
    return f"left_{joint}" in seen and f"right_{joint}" in seen


def front(raw):
    """{size: value} from a picture facing the camera: in shoulder spans, or hip spans for HIP_SPANS.
    Empty without an outline."""
    if raw.body is None or not raw.body.valid or raw.body.outline is None:
        return {}
    seen = _pixels(raw)
    shape = _shape(raw)
    xs, ys = [x for x, _ in shape], [y for _, y in shape]
    found = {}
    if _both(seen, "shoulder"):
        span = math.dist(seen["left_shoulder"], seen["right_shoulder"])
        cx, sy = _mean((seen["left_shoulder"], seen["right_shoulder"]))
        by_span = {}
        if _both(seen, "ear"):
            ey = _mean((seen["left_ear"], seen["right_ear"]))[1]
            by_span["head_w"] = width_at(shape, ey, cx)
            by_span["neck_w"] = width_at(shape, (ey + sy) / 2, cx)
        if min(ys) > _EDGE_PX:
            by_span["head_top"] = sy - min(ys)
        if _both(seen, "hip"):
            hx, hy = _mean((seen["left_hip"], seen["right_hip"]))
            torso = hy - sy
            by_span["torso_v"] = torso
            by_span["hips_span"] = math.dist(seen["left_hip"], seen["right_hip"])
            by_span["chest_w"] = width_at(shape, sy + SCAN_CHEST_AT * torso, cx)
            by_span["waist_w"] = width_at(shape, sy + SCAN_WAIST_AT * torso, cx + SCAN_WAIST_AT * (hx - cx))
            by_span["hips_w"] = width_at(shape, sy + SCAN_HIPS_AT * torso, hx)
        if min(xs) > _EDGE_PX and max(xs) < raw.camera.width - _EDGE_PX and _both(seen, "wrist"):
            by_span["span"] = max(xs) - min(xs)
        if span > 1e-6:
            found.update({size: value / span for size, value in by_span.items() if value is not None})
    if _both(seen, "hip"):
        hip_span = math.dist(seen["left_hip"], seen["right_hip"])
        hy = _mean((seen["left_hip"], seen["right_hip"]))[1]
        by_hips = {}
        for size, top, bottom, at in (("thigh_w", "hip", "knee", SCAN_THIGH_AT),
                                      ("calf_w", "knee", "ankle", SCAN_CALF_AT)):
            legs = [_leg_width(shape, seen[f"{side}_{top}"], seen[f"{side}_{bottom}"], at)
                    for side in ("left", "right") if f"{side}_{top}" in seen and f"{side}_{bottom}" in seen]
            legs = [leg for leg in legs if leg is not None]
            if legs:
                by_hips[size] = sum(legs) / len(legs)
        if max(ys) < raw.camera.height - _EDGE_PX and ("left_ankle" in seen or "right_ankle" in seen):
            by_hips["leg_v"] = max(ys) - hy  # the hip joints to the soles
        if hip_span > 1e-6:
            found.update({size: value / hip_span for size, value in by_hips.items()})
    return found


def side(raw):
    """{size: value} from a picture side on: the depths in torso lengths, and the thigh's in thigh lengths.
    Empty without an outline."""
    if raw.body is None or not raw.body.valid or raw.body.outline is None:
        return {}
    seen = _pixels(raw)
    shape = _shape(raw)
    shoulders = [seen[name] for name in ("left_shoulder", "right_shoulder") if name in seen]
    hips = [seen[name] for name in ("left_hip", "right_hip") if name in seen]
    found = {}
    if shoulders and hips:
        (sx, sy), (hx, hy) = _mean(shoulders), _mean(hips)
        torso = math.dist((sx, sy), (hx, hy))
        depths = {}
        ears = [seen[name] for name in ("left_ear", "right_ear") if name in seen]
        if ears:
            ex, ey = _mean(ears)
            depths["head_d"] = width_at(shape, ey, ex)
            depths["neck_d"] = width_at(shape, (ey + sy) / 2, (ex + sx) / 2)
        for size, at in (("chest_d", SCAN_CHEST_AT), ("waist_d", SCAN_WAIST_AT), ("hips_d", SCAN_HIPS_AT)):
            depths[size] = width_at(shape, sy + at * (hy - sy), sx + at * (hx - sx))  # on the torso's line
        if torso > 1e-6:
            found.update({size: value / torso for size, value in depths.items() if value is not None})
    thighs = [(seen[f"{s}_hip"], seen[f"{s}_knee"]) for s in ("left", "right") if f"{s}_hip" in seen
              and f"{s}_knee" in seen]
    depths = [(_leg_width(shape, hip, knee, SCAN_THIGH_AT), math.dist(hip, knee)) for hip, knee in thighs]
    depths = [depth / length for depth, length in depths if depth is not None and length > 1e-6]
    if depths:
        found["thigh_d"] = max(depths)  # side on, the legs overlap: the nearer leg's outline holds both
    return found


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
