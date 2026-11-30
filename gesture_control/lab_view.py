"""Draw the two-hand lab beside the camera preview on the UI thread."""

import math

import cv2
import numpy as np

from gesture_control.config import LAB_OBJECT_SIDE

_TEXT = (229, 237, 244)
_SECONDARY = (171, 184, 197)
_HANDS = {"hand_0": (246, 192, 87), "hand_1": (107, 199, 249)}


def _text(panel, text, position, scale=0.44, color=_SECONDARY):
    cv2.putText(panel, text, position, cv2.FONT_HERSHEY_SIMPLEX, scale, color, 1, cv2.LINE_AA)


def render_lab(frame, lab):
    height = frame.shape[0]
    width = max(height, 400)
    panel = np.full((height, width, 3), (30, 26, 22), dtype=np.uint8)
    side = min(width - 36, height - 100)
    left, top = (width - side) // 2, 45

    def pixel(point):
        return tuple(origin + round(min(1, max(0, value)) * side) for origin, value in zip((left, top), point))

    _text(panel, f"Two-hand lab / {lab.mode}", (left, 29), 0.64, _TEXT)
    cv2.rectangle(panel, (left, top), (left + side, top + side), (43, 37, 31), -1)
    for tick in (0.25, 0.5, 0.75):
        cv2.line(panel, pixel((tick, 0)), pixel((tick, 1)), (57, 50, 42))
        cv2.line(panel, pixel((0, tick)), pixel((1, tick)), (57, 50, 42))

    if lab.mode in ("transform", "adjust", "frame"):
        pose = lab.object_pose
        edge = side * LAB_OBJECT_SIDE * pose.scale
        box = cv2.boxPoints((pixel(pose.center), (edge, edge), math.degrees(pose.angle))).astype(np.int32)
        inner = panel[top:top + side + 1, left:left + side + 1]
        local_box = box - np.array((left, top), dtype=np.int32)
        inside = lab.selected and lab.selected[0] <= pose.center[0] <= lab.selected[2] and (
            lab.selected[1] <= pose.center[1] <= lab.selected[3])
        cv2.fillConvexPoly(inner, local_box, (123, 95, 78) if not inside else (133, 112, 61), cv2.LINE_AA)
        cv2.polylines(inner, [local_box], True, (225, 182, 145) if not inside else (191, 224, 109), 2, cv2.LINE_AA)
        cv2.circle(inner, tuple(np.mean(local_box, axis=0).astype(int)), 3, _TEXT, -1, cv2.LINE_AA)
    if lab.selected:
        cv2.rectangle(panel, pixel(lab.selected[:2]), pixel(lab.selected[2:]), (151, 220, 118), 2, cv2.LINE_AA)
    if lab.region:
        cv2.rectangle(panel, pixel(lab.region[:2]), pixel(lab.region[2:]), (246, 192, 87), 2, cv2.LINE_AA)

    for hand in lab.hands:
        color = _HANDS[hand.track]
        cv2.circle(panel, pixel(hand.point), 9 if hand.pinched else 6, color, -1 if hand.pinched else 2, cv2.LINE_AA)
    baseline = top + side
    _text(panel, lab.status, (left, baseline + 21), 0.43, _TEXT)
    if lab.mode in ("transform", "adjust"):
        _text(panel, f"Scale {lab.object_pose.scale:.2f}x  /  Rotation {math.degrees(lab.object_pose.angle):.0f} deg",
              (left, baseline + 42))
    elif lab.last_pair is not None:
        leader, follower = lab.last_pair.tracks
        timing = "Same camera frame" if lab.last_pair.lag_ms == 0 else (
            f"{leader.replace('_', ' ')} led {follower.replace('_', ' ')} by {lab.last_pair.lag_ms:.0f} ms")
        _text(panel, timing, (left, baseline + 42))
    return cv2.hconcat((frame, panel))
