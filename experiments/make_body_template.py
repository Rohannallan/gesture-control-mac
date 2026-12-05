"""Make models/body_template.npz, the HUD's 3D body, from MakeHuman's CC0 base mesh.

    curl -LO https://raw.githubusercontent.com/makehumancommunity/makehuman/master/makehuman/data/3dobjs/base.obj
    curl -LO https://raw.githubusercontent.com/makehumancommunity/makehuman/master/makehuman/data/rigs/default.mhskel
    curl -LO https://raw.githubusercontent.com/makehumancommunity/makehuman/master/makehuman/data/rigs/default_weights.mhw
    for r in african asian caucasian; do for g in male female; do curl -LO \
      https://raw.githubusercontent.com/makehumancommunity/makehuman/master/makehuman/data/targets/macrodetails/$r-$g-young.target
    done; done
    .venv/bin/python -m experiments.make_body_template base.obj default.mhskel default_weights.mhw *-young.target

MakeHuman released the base mesh, the skeleton, the weights and the targets as CC0 1.0 in
September 2020 (the files' headers; LICENSE.md, part C, in the MakeHuman repository).

The base mesh is shaped by the six young-adult targets in equal parts, MakeHuman's own default
human: no sex and no ancestry is chosen for the person the template stands in for.

The template keeps the body's surface and nothing of MakeHuman's helpers. Its 163 bones are
gathered into the segments the pose model can move (gesture_control/body_template.py), and the
left hand's into the hand model's 21 points. Coordinates are turned to the HUD's: metres, x to
the right of the mirrored picture, y down, z away from the camera, the figure facing the camera.
"""

import json
import sys
from pathlib import Path

import numpy as np

from gesture_control.body_template import BODY_SEGMENTS, HAND_SEGMENTS

# MakeHuman bone -> body segment. Bones not named here belong to the head.
_BODY = {
    "root": "torso", "pelvis": "torso", "spine": "torso", "breast": "torso", "clavicle": "torso", "neck01": "torso",
    "shoulder01": "upper_arm", "upperarm": "upper_arm", "lowerarm": "forearm", "wrist": "hand", "metacarpal": "hand",
    "finger": "hand", "upperleg": "thigh", "lowerleg": "shin", "foot": "foot", "toe": "foot",
}
# MakeHuman's fingers: 1 the thumb to 5 the little finger; metacarpal1 to 4 for index to little.
_HAND = {f"finger{f}-{j}": f"finger{f}_{j}" for f in range(1, 6) for j in range(1, 4)}
_HAND.update({"wrist": "palm", **{f"metacarpal{m}": "palm" for m in range(1, 5)}})


def _ours(points):
    """MakeHuman (decimetres, y up, the figure's left at +x, facing +z) to the HUD's frame."""
    return np.asarray(points, float) * -0.1


def _body_segment(bone):
    side = bone[-1] if bone.endswith((".L", ".R")) else ""
    stem = bone.removesuffix(".L").removesuffix(".R")
    for prefix, segment in _BODY.items():
        if stem.startswith(prefix):
            return f"{segment}_{side.lower()}" if side else segment
    return "head"


def _mesh(path):
    vertices, quads, group = [], [], None
    for line in Path(path).read_text().splitlines():
        if line.startswith("v "):
            vertices.append([float(v) for v in line.split()[1:4]])
        elif line.startswith("g "):
            group = line[2:].strip()
        elif line.startswith("f ") and group == "body":
            quads.append([int(item.split("/")[0]) - 1 for item in line.split()[1:]])
    return np.array(vertices), quads


def _weights(path, bone_of, names, count):
    """Per vertex, the share of each segment, from MakeHuman's bone weights."""
    table = np.zeros((count, len(names)))
    for bone, pairs in json.loads(Path(path).read_text())["weights"].items():
        segment = bone_of(bone)
        if segment in names:
            for vertex, weight in pairs:
                if vertex < count:
                    table[vertex, names.index(segment)] += weight
    return table


def _top4(table):
    order = np.argsort(-table, axis=1)[:, :4]
    weights = np.take_along_axis(table, order, axis=1)
    weights /= np.maximum(weights.sum(axis=1, keepdims=True), 1e-9)
    return order.astype(np.uint8), weights.astype(np.float32)


def _edges(quads):
    """The quads' sides, each once: the wireframe, without the diagonals that triangles add."""
    sides = {tuple(sorted((face[i], face[(i + 1) % len(face)]))) for face in quads for i in range(len(face))}
    return np.array(sorted(sides), np.int32)


def _triangles(quads):
    return np.array([(face[0], face[i], face[i + 1]) for face in quads for i in range(1, len(face) - 1)], np.int32)


def _keep(vertices, quads, used):
    """Only the vertices in `used`, renumbered, and the faces made of them."""
    index = -np.ones(len(vertices), int)
    index[used] = np.arange(len(used))
    kept = [[index[v] for v in face] for face in quads if all(index[v] >= 0 for v in face)]
    return vertices[used], kept, index


def _shaped(vertices, targets):
    """The base mesh with each target added in equal part."""
    shaped = vertices.copy()
    for path in targets:
        for line in Path(path).read_text().splitlines():
            if line and not line.startswith("#"):
                index, dx, dy, dz = line.split()
                shaped[int(index)] += np.array((float(dx), float(dy), float(dz))) / len(targets)
    return shaped


def main(obj, skeleton, weights, *targets):
    vertices, quads = _mesh(obj)
    vertices = _shaped(vertices, targets)
    joints_of = json.loads(Path(skeleton).read_text())["joints"]
    bones = json.loads(Path(skeleton).read_text())["bones"]

    def joint(bone, end):
        return _ours(vertices[joints_of[bones[bone][end]]].mean(axis=0))

    body = sorted({v for face in quads for v in face})
    body_vertices, body_quads, index = _keep(vertices, quads, np.array(body))
    body_weights = _weights(weights, _body_segment, list(BODY_SEGMENTS), len(vertices))[body]
    rest = {
        "left_shoulder": joint("upperarm01.L", "head"), "right_shoulder": joint("upperarm01.R", "head"),
        "left_elbow": joint("lowerarm01.L", "head"), "right_elbow": joint("lowerarm01.R", "head"),
        "left_wrist": joint("wrist.L", "head"), "right_wrist": joint("wrist.R", "head"),
        "left_index": joint("finger2-3.L", "tail"), "right_index": joint("finger2-3.R", "tail"),
        "left_pinky": joint("finger5-3.L", "tail"), "right_pinky": joint("finger5-3.R", "tail"),
        "left_hip": joint("upperleg01.L", "head"), "right_hip": joint("upperleg01.R", "head"),
        "left_knee": joint("lowerleg01.L", "head"), "right_knee": joint("lowerleg01.R", "head"),
        "left_ankle": joint("foot.L", "head"), "right_ankle": joint("foot.R", "head"),
        "left_foot_index": joint("toe2-1.L", "head"), "right_foot_index": joint("toe2-1.R", "head"),
        "left_eye": joint("eye.L", "head"), "right_eye": joint("eye.R", "head"), "head_base": joint("head", "head"),
    }

    hand_table = _weights(weights, lambda bone: _HAND.get(bone.removesuffix(".L")) if bone.endswith(".L") else None,
                          list(HAND_SEGMENTS), len(vertices))
    hand = [v for v in body if hand_table[v].sum() > 0.5]
    hand_vertices, hand_quads, _ = _keep(vertices, quads, np.array(hand))
    # The hand model's 21 points on the template's left hand, in its numbering.
    tips = {1: "finger1-1", 2: "finger1-2", 3: "finger1-3", 5: "finger2-1", 6: "finger2-2", 7: "finger2-3",
            9: "finger3-1", 10: "finger3-2", 11: "finger3-3", 13: "finger4-1", 14: "finger4-2", 15: "finger4-3",
            17: "finger5-1", 18: "finger5-2", 19: "finger5-3"}
    hand_rest = np.zeros((21, 3))
    hand_rest[0] = joint("wrist.L", "head")
    for point, bone in tips.items():
        hand_rest[point] = joint(f"{bone}.L", "head")
        if point % 4 == 3:
            hand_rest[point + 1] = joint(f"{bone}.L", "tail")

    body_bones, body_share = _top4(body_weights)
    hand_bones, hand_share = _top4(hand_table[hand])
    np.savez_compressed(
        "models/body_template.npz",
        body_vertices=_ours(body_vertices).astype(np.float32), body_edges=_edges(body_quads),
        body_triangles=_triangles(body_quads), body_bones=body_bones, body_weights=body_share,
        rest_names=np.array(list(rest)), rest_points=np.array(list(rest.values()), np.float32),
        hand_vertices=_ours(hand_vertices).astype(np.float32), hand_edges=_edges(hand_quads),
        hand_triangles=_triangles(hand_quads), hand_bones=hand_bones, hand_weights=hand_share,
        hand_rest=hand_rest.astype(np.float32),
        licence=np.array("MakeHuman base mesh hm08, default skeleton, weights and targets: CC0 1.0 (September 2020)"),
    )
    print(f"body {len(body_vertices)} vertices, hand {len(hand_vertices)}; models/body_template.npz written")


if __name__ == "__main__":
    main(*sys.argv[1:])
