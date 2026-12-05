"""The HUD's 3D body and hand: MakeHuman's CC0 template mesh, posed by the models' joints.

The template is a standard human surface (models/body_template.npz, made by
experiments/make_body_template.py). It is not a scan of the person. Each frame it is posed by
the pose model's 3D joints, or by the hand model's 21 points, and scaled to the person: its
widths by the shoulders (or the knuckles), each segment's length by the joints that end it. A
segment whose joints the model was not sure of follows its parent and is marked unseen.

Coordinates are the HUD's: metres, x to the right of the mirrored picture, y down, z away from
the camera. A transform is a 4 x 4 matrix taking a template point to its place.
"""

from functools import cache
from pathlib import Path

import numpy as np

TEMPLATE = Path(__file__).resolve().parent.parent / "models" / "body_template.npz"

BODY_SEGMENTS = ("torso", "head", "upper_arm_l", "upper_arm_r", "forearm_l", "forearm_r", "hand_l", "hand_r",
                 "thigh_l", "thigh_r", "shin_l", "shin_r", "foot_l", "foot_r")
HAND_SEGMENTS = ("palm", *(f"finger{f}_{j}" for f in range(1, 6) for j in range(1, 4)))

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
# The hand model's points: (segment, parent, start, end), the palm first.
_FINGERS = tuple((f"finger{f}_{j}", "palm" if j == 1 else f"finger{f}_{j - 1}", base + j - 1, base + j)
                 for f, base in ((1, 1), (2, 5), (3, 9), (4, 13), (5, 17)) for j in (1, 2, 3))


class Template:
    """The template's surfaces and its joints at rest."""

    def __init__(self, path=TEMPLATE):
        with np.load(path) as data:
            self.body = tuple(data[f"body_{key}"] for key in ("vertices", "edges", "triangles", "bones", "weights"))
            self.hand = tuple(data[f"hand_{key}"] for key in ("vertices", "edges", "triangles", "bones", "weights"))
            self.rest = {str(name): point.astype(float)
                         for name, point in zip(data["rest_names"], data["rest_points"])}
            self.hand_rest = data["hand_rest"].astype(float)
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
    """(14 transforms, 14 seen flags) for BODY_SEGMENTS, or None.

    `joints` is {name: (x, y, z)} of the 3D joints the pose model was sure of, in the HUD's frame.
    Both shoulders are needed: they set the size and the turn of the body. `rest` is the template's
    joints at rest (Template.rest).
    """
    rest = rest if rest is not None else template().rest
    live = {name: np.asarray(point, float) for name, point in joints.items()}
    for side in ("left", "right"):
        if f"{side}_index" in live and f"{side}_pinky" in live:
            live[f"{side}_hand_end"] = (live[f"{side}_index"] + live[f"{side}_pinky"]) / 2
    if "left_shoulder" not in live or "right_shoulder" not in live:
        return None
    across_rest = rest["left_shoulder"] - rest["right_shoulder"]
    across = live["left_shoulder"] - live["right_shoulder"]
    scale = np.linalg.norm(across) / np.linalg.norm(across_rest)
    neck_rest = (rest["left_shoulder"] + rest["right_shoulder"]) / 2
    neck = (live["left_shoulder"] + live["right_shoulder"]) / 2
    pelvis_rest = (rest["left_hip"] + rest["right_hip"]) / 2
    up_rest = neck_rest - pelvis_rest
    hips = "left_hip" in live and "right_hip" in live
    up = neck - (live["left_hip"] + live["right_hip"]) / 2 if hips else up_rest  # no hips seen: upright
    rotation = _frame(across, up) @ _frame(across_rest, up_rest).T
    transforms = {"torso": _place(rotation, scale, _stretch(up, up_rest, scale) if hips else 1.0, up_rest,
                                  neck_rest, neck)}
    seen = {"torso": 1.0}
    rotations = {"torso": rotation}

    for segment, parent, start, end in _LIMBS:
        begin = live[start] if start in live else _apply(transforms[parent], rest[start])
        bone_rest = rest[end] - rest[start]
        turned = rotations[parent]
        if end in live:
            rotation = _swing(turned @ bone_rest, live[end] - begin) @ turned
            stretch, seen[segment] = _stretch(live[end] - begin, bone_rest, scale), 1.0
        else:
            rotation, stretch, seen[segment] = turned, 1.0, 0.0
        rotations[segment] = rotation
        transforms[segment] = _place(rotation, scale, stretch, bone_rest, rest[start], begin)

    # The head stays on the neck where the torso puts it, and only turns with the face. Placed by the
    # face's own points instead, it parted from the neck whenever their depth disagreed with the
    # shoulders' (close to the camera, leaning in).
    torso = rotations["torso"]
    rotation, seen["head"] = torso, 0.0
    if "left_eye" in live and "right_eye" in live and "nose" in live:
        facing = (live["left_eye"] + live["right_eye"]) / 2 - live["nose"]  # into the head, from the nose
        face = _head_frame(live["left_eye"] - live["right_eye"], facing)
        face_rest = _head_frame(rest["left_eye"] - rest["right_eye"], np.array((0.0, 0.0, 1.0)))
        rotation, seen["head"] = _at_most(face @ face_rest.T @ torso.T, _HEAD_TURN) @ torso, 1.0
    transforms["head"] = _place(rotation, scale, 1.0, up_rest, rest["head_base"],
                                _apply(transforms["torso"], rest["head_base"]))
    return np.array([transforms[s] for s in BODY_SEGMENTS]), np.array([seen[s] for s in BODY_SEGMENTS])


_HEAD_TURN = np.radians(60)  # the most a head turns from its shoulders, any way


def _at_most(rotation, limit):
    """The rotation, or as far as `limit` along it."""
    angle = np.arccos(np.clip((np.trace(rotation) - 1) / 2, -1.0, 1.0))
    if angle <= limit:
        return rotation
    axis = _unit(np.array((rotation[2, 1] - rotation[1, 2], rotation[0, 2] - rotation[2, 0],
                           rotation[1, 0] - rotation[0, 1])))
    k = np.array(((0, -axis[2], axis[1]), (axis[2], 0, -axis[0]), (-axis[1], axis[0], 0)))
    return np.eye(3) + np.sin(limit) * k + (1 - np.cos(limit)) * k @ k


def _head_frame(across, back):
    x = _unit(across)
    z = np.asarray(back, float)
    z = _unit(z - x * (x @ z))
    return np.column_stack((x, np.cross(z, x), z))


def pose_hand(points, rest):
    """16 transforms for HAND_SEGMENTS: the template hand (`rest`, its 21 points) on the hand model's 21 points."""
    live = np.asarray(points, float)
    scale = np.linalg.norm(live[5] - live[17]) / np.linalg.norm(rest[5] - rest[17])
    palm = _frame(live[5] - live[17], live[9] - live[0]) @ _frame(rest[5] - rest[17], rest[9] - rest[0]).T
    transforms = {"palm": _place(palm, scale, 1.0, rest[9] - rest[0], rest[0], live[0])}
    rotations = {"palm": palm}
    for segment, parent, start, end in _FINGERS:
        bone_rest = rest[end] - rest[start]
        turned = rotations[parent]
        rotation = _swing(turned @ bone_rest, live[end] - live[start]) @ turned
        rotations[segment] = rotation
        transforms[segment] = _place(rotation, scale, _stretch(live[end] - live[start], bone_rest, scale), bone_rest,
                                     rest[start], live[start])
    return np.array([transforms[s] for s in HAND_SEGMENTS])


def mirror_sign(image_a, image_b, world_a, world_b):
    """+1 when a model's 3D x runs the same way as the mirrored picture's x, -1 when it runs the other way."""
    return -1.0 if (image_a[0] - image_b[0]) * (world_a[0] - world_b[0]) < 0 else 1.0


def mirrored(rest):
    """A left hand's points as a right hand's."""
    return rest * (-1.0, 1.0, 1.0)


def skin(vertices, bones, weights, transforms):
    """The template's vertices moved by their segments' transforms, blended by their weights."""
    blended = np.einsum("vk,vkij->vij", weights, transforms[:, :3, :][bones])  # each vertex's own four
    return np.einsum("vij,vj->vi", blended[:, :, :3], vertices) + blended[:, :, 3]
