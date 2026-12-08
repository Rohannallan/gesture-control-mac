"""A drawn body with known sizes, for the body scan's tests (test_body_scan.py): 4 pixels a
centimetre, 180 cm tall, in a 540x960 picture (the Kreo on its side). The outline is found in the
drawing as the pose model's mask is (perception._outline), so the measuring reads real pixel edges.
FRONT_SIZES and SIDE_SIZES are what was drawn."""
import functools
import math
from types import SimpleNamespace

import cv2
import numpy as np

from gesture_control.signals import BodyJoint, BodyObservation, HeadObservation, Landmark

WIDTH, HEIGHT, PX, TOP = 540, 960, 4, 100
TALL = 180.0
# In centimetres; the drawing is placed by x from the middle and y down from the top of the head.
FRONT_SIZES = {"head_width": 15.0, "neck_width": 12.0, "chest_width": 32.0, "waist_width": 28.0, "hip_width": 36.0,
               "thigh_width": 15.6, "calf_width": 12.0, "shoulder_width": 34.0, "hip_joint_width": 18.0}
SIDE_SIZES = {"head_depth": 19.0, "neck_depth": 12.0, "chest_depth": 24.0, "waist_depth": 20.0, "hip_depth": 22.0,
              "thigh_depth": 17.0, "calf_depth": 12.0, "foot": 26.0}


def _p(x, y, cx=WIDTH / 2):
    return int(round(cx + x * PX)), int(round(TOP + y * PX))


def _poly(mask, points, cx=WIDTH / 2):
    cv2.fillPoly(mask, [np.array([_p(x, y, cx) for x, y in points], np.int32)], 255)


def _outline(mask):
    contours, _ = cv2.findContours(mask, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
    shape = max(contours, key=cv2.contourArea)[:, 0, :]
    return tuple((x / WIDTH, y / HEIGHT) for x, y in shape)


def _legs(mask, side, cx=WIDTH / 2):
    rows = ((95, 8.0, 9.0), (130, 5.5, 10.0), (142, 6.0, 10.3), (170, 3.5, 11.0), (180, 3.5, 11.0))
    _poly(mask, [(side * c - w, y) for y, w, c in rows] + [(side * c + w, y) for y, w, c in reversed(rows)], cx)


def front_mask(arms_deg=30.0, feet=1.0):
    mask = np.zeros((HEIGHT, WIDTH), np.uint8)
    cv2.ellipse(mask, _p(0, 11), (int(7.5 * PX), 11 * PX), 0, 0, 360, 255, -1)
    _poly(mask, [(-6, 18), (6, 18), (6, 32), (-6, 32)])
    _poly(mask, [(-20, 30), (20, 30), (16, 40), (16, 48), (14, 62), (18, 86), (18, 95), (-18, 95), (-18, 86),
                 (-14, 62), (-16, 48), (-16, 40)])
    for side in (-1, 1):
        joints = _arm(side, arms_deg)
        cv2.line(mask, _p(*joints[0]), _p(*joints[1]), 255, 9 * PX)
        cv2.line(mask, _p(*joints[1]), _p(*joints[2]), 255, 7 * PX)
        cv2.circle(mask, _p(*joints[3]), 3 * PX, 255, -1)
    if feet:
        for side in (-1, 1):
            _legs(mask, side)
    else:  # together: one column for both legs
        _poly(mask, [(-18, 95), (18, 95), (8, 180), (-8, 180)])
    return mask


def _arm(side, deg):
    s, c = math.sin(math.radians(deg)), math.cos(math.radians(deg))
    shoulder = (side * 17, 32)
    elbow = (shoulder[0] + side * 30 * s, shoulder[1] + 30 * c)
    wrist = (elbow[0] + side * 26 * s, elbow[1] + 26 * c)
    index = (wrist[0] + side * 6 * s, wrist[1] + 6 * c)
    return shoulder, elbow, wrist, index


def side_mask():
    mask = np.zeros((HEIGHT, WIDTH), np.uint8)
    cv2.ellipse(mask, _p(0, 11), (int(9.5 * PX), 11 * PX), 0, 0, 360, 255, -1)
    _poly(mask, [(-6, 18), (6, 18), (6, 32), (-6, 32)])
    rows = ((30, 11), (40, 12), (48, 12), (62, 10), (86, 11), (95, 11), (98, 8.5), (130, 6), (142, 6), (170, 4),
            (176, 4))
    _poly(mask, [(-h, y) for y, h in rows] + [(h, y) for y, h in reversed(rows)])
    _poly(mask, [(-5, 172), (21, 176), (21, 180), (-5, 180)])
    return mask


def _joints(points, seen=0.99):
    return tuple(BodyJoint(name, Landmark((WIDTH / 2 + x * PX) / WIDTH, (TOP + y * PX) / HEIGHT, 0.0, seen, seen))
                 for name, (x, y) in points.items())


def front_points(arms_deg=30.0, feet=1.0):
    points = {"nose": (0, 12), "left_ear": (7, 11), "right_ear": (-7, 11)}
    for name, side in (("left", 1), ("right", -1)):
        shoulder, elbow, wrist, index = _arm(side, arms_deg)
        points.update({f"{name}_shoulder": shoulder, f"{name}_elbow": elbow, f"{name}_wrist": wrist,
                       f"{name}_index": index, f"{name}_hip": (side * 9, 88), f"{name}_knee": (side * 10 * feet, 130),
                       f"{name}_ankle": (side * 11 * feet, 170), f"{name}_heel": (side * 11 * feet, 178),
                       f"{name}_foot_index": (side * 11 * feet, 179)})
    return points


def side_points(shoulder_y=32):
    points = {"nose": (8, 12), "left_ear": (0, 11), "left_shoulder": (0, shoulder_y), "right_shoulder": (1, shoulder_y),
              "left_elbow": (0, 60), "left_wrist": (1, 84), "left_hip": (0, 88), "right_hip": (1, 88),
              "left_knee": (0, 130), "left_ankle": (0, 170), "left_heel": (-5, 178), "left_foot_index": (21, 179)}
    return points


def picture(stamp, mask, points, face=True):
    return _picture(stamp, _outline(mask), points, face)


@functools.lru_cache
def _front_outline(arms_deg, feet):
    return _outline(front_mask(arms_deg, feet))


@functools.lru_cache
def _side_outline():
    return _outline(side_mask())


def _picture(stamp, outline, points, face):
    nose = Landmark((WIDTH / 2 + points["nose"][0] * PX) / WIDTH, (TOP + points["nose"][1] * PX) / HEIGHT, 0.0)
    head = HeadObservation(0, (nose,) * 5, None, True) if face else HeadObservation(0, None, None, False)
    return SimpleNamespace(body=BodyObservation(stamp, _joints(points), True, None, outline), head=head,
                           camera=SimpleNamespace(width=WIDTH, height=HEIGHT))


def front(stamp=0, face=True, arms_deg=30.0, feet=1.0):
    return _picture(stamp, _front_outline(arms_deg, feet), front_points(arms_deg, feet), face)


def side(stamp=0, face=False, **pose):
    return _picture(stamp, _side_outline(), side_points(**pose), face)
