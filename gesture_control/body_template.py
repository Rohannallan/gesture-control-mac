"""The HUD's measured body: MakeHuman's CC0 template mesh, set to a person's measured sizes.

The template is a standard human surface (models/body_template.npz, made by
experiments/make_body_template.py). It is not a scan of the person. It is posed by its own
joints moved to the person's measured sizes: its widths scaled by the shoulders, each segment
stretched to the joints that end it.

Coordinates are the HUD's: metres, x to the right of the mirrored picture, y down, z away from
the camera. A transform is a 4 x 4 matrix taking a template point to its place.
"""

from functools import cache
from pathlib import Path

import numpy as np

TEMPLATE = Path(__file__).resolve().parent.parent / "models" / "body_template.npz"

BODY_SEGMENTS = ("torso", "head", "upper_arm_l", "upper_arm_r", "forearm_l", "forearm_r", "hand_l", "hand_r",
                 "thigh_l", "thigh_r", "shin_l", "shin_r", "foot_l", "foot_r")

# (segment, parent, start joint, end joint) in the order they are posed.
_LIMBS = tuple(
    (f"{segment}_{s[0]}", f"{parent}_{s[0]}" if parent != "torso" else "torso", f"{s}_{start}", f"{s}_{end}")
    for s in ("left", "right")
    for segment, parent, start, end in (("upper_arm", "torso", "shoulder", "elbow"),
                                        ("forearm", "upper_arm", "elbow", "wrist"),
                                        ("hand", "forearm", "wrist", "hand_end"),
                                        ("thigh", "torso", "hip", "knee"), ("shin", "thigh", "knee", "ankle"),
                                        ("foot", "shin", "ankle", "foot_index"))
)


class Template:
    """The template's surfaces and its joints at rest."""

    def __init__(self, path=TEMPLATE):
        with np.load(path) as data:
            self.body = tuple(data[f"body_{key}"] for key in ("vertices", "edges", "triangles", "bones", "weights"))
            self.rest = {str(name): point.astype(float)
                         for name, point in zip(data["rest_names"], data["rest_points"])}
        for side in ("left", "right"):
            self.rest[f"{side}_hand_end"] = (self.rest[f"{side}_index"] + self.rest[f"{side}_pinky"]) / 2


@cache
def template():
    return Template()


def _unit(v):
    return v / max(np.linalg.norm(v), 1e-12)


def _frame(across, up):
    """Axes as columns: x along `across`, y down (against `up`), z away from the camera."""
    x = _unit(across)
    y = -np.asarray(up, float)
    y = _unit(y - x * (x @ y))
    return np.column_stack((x, y, np.cross(x, y)))


def _swing(a, b):
    """The smallest rotation taking direction a to direction b."""
    a, b = _unit(a), _unit(b)
    axis, c = np.cross(a, b), a @ b
    if c < -0.9999:
        other = np.array((1.0, 0.0, 0.0)) if abs(a[0]) < 0.9 else np.array((0.0, 1.0, 0.0))
        axis = _unit(np.cross(a, other))
        return 2 * np.outer(axis, axis) - np.eye(3)
    k = np.array(((0, -axis[2], axis[1]), (axis[2], 0, -axis[0]), (-axis[1], axis[0], 0)))
    return np.eye(3) + k + k @ k / (1 + c)


def _place(rotation, scale, stretch, direction, rest_start, start):
    """rest point -> start + rotation (scale, `stretch` times along `direction`) (point - rest_start)."""
    d = _unit(direction)
    linear = rotation @ (scale * (np.eye(3) + (stretch - 1) * np.outer(d, d)))
    matrix = np.eye(4)
    matrix[:3, :3] = linear
    matrix[:3, 3] = start - linear @ rest_start
    return matrix


def _apply(matrix, point):
    return matrix[:3, :3] @ point + matrix[:3, 3]


def _stretch(live, rest, scale):
    return float(np.clip(np.linalg.norm(live) / max(scale * np.linalg.norm(rest), 1e-9), 0.6, 1.6))


def pose_body(joints, rest=None):
    """The 14 transforms of BODY_SEGMENTS taking the template's joints at rest (`rest`, Template.rest)
    to `joints`, {name: (x, y, z)} with every joint the template has, in the HUD's frame."""
    rest = rest if rest is not None else template().rest
    live = {name: np.asarray(point, float) for name, point in joints.items()}
    for side in ("left", "right"):
        live[f"{side}_hand_end"] = (live[f"{side}_index"] + live[f"{side}_pinky"]) / 2
    across_rest = rest["left_shoulder"] - rest["right_shoulder"]
    across = live["left_shoulder"] - live["right_shoulder"]
    scale = np.linalg.norm(across) / np.linalg.norm(across_rest)
    neck_rest = (rest["left_shoulder"] + rest["right_shoulder"]) / 2
    up_rest = neck_rest - (rest["left_hip"] + rest["right_hip"]) / 2
    neck = (live["left_shoulder"] + live["right_shoulder"]) / 2
    up = neck - (live["left_hip"] + live["right_hip"]) / 2
    torso = _frame(across, up) @ _frame(across_rest, up_rest).T
    transforms = {"torso": _place(torso, scale, _stretch(up, up_rest, scale), up_rest, neck_rest, neck)}
    rotations = {"torso": torso}
    for segment, parent, start, end in _LIMBS:
        bone_rest = rest[end] - rest[start]
        rotation = _swing(rotations[parent] @ bone_rest, live[end] - live[start]) @ rotations[parent]
        rotations[segment] = rotation
        transforms[segment] = _place(rotation, scale, _stretch(live[end] - live[start], bone_rest, scale), bone_rest,
                                     rest[start], live[start])
    # The head stays on the neck where the torso puts it.
    transforms["head"] = _place(torso, scale, 1.0, up_rest, rest["head_base"],
                                _apply(transforms["torso"], rest["head_base"]))
    return np.array([transforms[s] for s in BODY_SEGMENTS])


def skin(vertices, bones, weights, transforms):
    """The template's vertices moved by their segments' transforms, blended by their weights."""
    blended = np.einsum("vk,vkij->vij", weights, transforms[:, :3, :][bones])  # each vertex's own four
    return np.einsum("vij,vj->vi", blended[:, :, :3], vertices) + blended[:, :, 3]
