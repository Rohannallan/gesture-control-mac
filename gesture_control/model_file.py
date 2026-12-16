"""A 3D file of his own as a workshop model: STL, OBJ or GLB, read on this Mac.

What the file keeps apart stays apart: the groups of an OBJ, the meshes of a GLB. One solid lump is divided where
its surface is not joined. A file says nothing of how a thing comes to pieces or runs, so its parts come off any way.
"""

import json
import struct
from pathlib import Path

import numpy as np
from scipy.sparse import coo_matrix
from scipy.sparse.csgraph import connected_components

from gesture_control.config import MODEL_MOST_PARTS, MODEL_MOST_TRIANGLES, MODEL_SIZE_CM
from gesture_control.solids import Part

KINDS = (".stl", ".obj", ".glb")
_COLOURS = ((0.55, 0.85, 1.0), (0.10, 0.50, 0.95), (1.0, 0.66, 0.22), (1.0, 0.40, 0.20), (0.45, 0.9, 0.7))
_NUMBERS = {5120: "i1", 5121: "u1", 5122: "<i2", 5123: "<u2", 5125: "<u4", 5126: "<f4"}
_WIDTHS = {"SCALAR": 1, "VEC2": 2, "VEC3": 3, "VEC4": 4, "MAT4": 16}


def load(path):
    """The file's parts. Raises ValueError, in words for him, when it cannot be used."""
    path = Path(path)
    read = {".stl": _stl, ".obj": _obj, ".glb": _glb}.get(path.suffix.lower())
    if read is None:
        raise ValueError(f"I can open {', '.join(KINDS)} files, not {path.suffix or 'this'}")
    try:
        pieces = read(path.read_bytes())
    except (struct.error, KeyError, IndexError, UnicodeDecodeError, json.JSONDecodeError) as error:
        raise ValueError(f"{path.name} is damaged, or not the kind it says") from error
    pieces = [(name, v, t) for name, v, t in pieces if len(t)]
    if not pieces or not all(np.isfinite(v).all() for _, v, _ in pieces):
        raise ValueError(f"{path.name} has no surface in it")
    if sum(len(t) for _, _, t in pieces) > MODEL_MOST_TRIANGLES:
        raise ValueError(f"{path.name} is too fine: over {MODEL_MOST_TRIANGLES:,} triangles")
    if len(pieces) == 1:
        pieces = _divided(*pieces[0])
    pieces.sort(key=lambda piece: -len(piece[2]))
    if len(pieces) > MODEL_MOST_PARTS:  # the smallest go together
        rest = pieces[MODEL_MOST_PARTS - 1:]
        starts = np.cumsum([0, *(len(v) for _, v, _ in rest)])
        pieces = pieces[:MODEL_MOST_PARTS - 1] + [("small parts", np.vstack([v for _, v, _ in rest]), np.vstack(
            [t + start for (_, _, t), start in zip(rest, starts)]))]
    return _parts(pieces, path.name)


def _parts(pieces, file):
    everything = np.vstack([v[np.unique(t)] for _, v, t in pieces])
    low, high = everything.min(axis=0), everything.max(axis=0)
    size = float((high - low).max())
    if size <= 0:
        raise ValueError(f"{file} has no size")
    parts, used = [], set()
    for number, (name, v, t) in enumerate(pieces, 1):
        used_points, t = np.unique(t, return_inverse=True)
        v, t = (v[used_points] - (low + high) / 2) * MODEL_SIZE_CM / size, t.reshape(-1, 3)
        a, b, c = (v[t[:, i]] for i in range(3))
        if (a * np.cross(b, c)).sum() < 0:  # inside out: the cut goes by which side of a face is outside
            t = t[:, ::-1]
        name = " ".join("".join(c if c.isalnum() else " " for c in (name or "").lower()).split()) or f"part {number}"
        if name in used:
            name = next(f"{name} {i}" for i in range(2, len(pieces) + 2) if f"{name} {i}" not in used)
        used.add(name)
        out = (v.min(axis=0) + v.max(axis=0)) / 2
        parts.append(Part(name, v, t, _COLOURS[(number - 1) % len(_COLOURS)], out=tuple(out * 0.9),
                          about=f"A part of {file}. The file does not say what it is for."))
    return tuple(parts)


def _divided(name, vertices, triangles):
    """One surface as the pieces that are not joined to one another. Points in the same place are one."""
    fine = np.ptp(vertices, axis=0).max() * 1e-6 or 1.0
    _, same = np.unique(np.round(vertices / fine).astype(np.int64), axis=0, return_inverse=True)
    corners = same.reshape(-1)[triangles]
    a, b = corners[:, [0, 1]].ravel(), corners[:, [1, 2]].ravel()
    count = int(corners.max()) + 1
    _, label = connected_components(coo_matrix((np.ones(len(a)), (a, b)), (count, count)), directed=False)
    whose = label[corners[:, 0]]
    order = np.argsort(whose, kind="stable")
    groups = np.split(triangles[order], np.flatnonzero(np.diff(whose[order])) + 1)
    return [(name if len(groups) == 1 else "", vertices, group) for group in groups]


def _stl(data):
    count = struct.unpack_from("<I", data, 80)[0] if len(data) >= 84 else -1
    if len(data) == 84 + 50 * count:
        rows = np.frombuffer(data, np.dtype([("normal", "<f4", 3), ("at", "<f4", (3, 3)), ("extra", "<u2")]), count, 84)
        vertices = rows["at"].reshape(-1, 3).astype(float)
    else:
        lines = [line.split() for line in data.decode("utf-8").splitlines()]
        vertices = _floats([line[1:4] for line in lines if line[:1] == ["vertex"]])
    if len(vertices) % 3:
        raise ValueError("This STL file ends in the middle of a triangle")
    return [("", vertices, np.arange(len(vertices)).reshape(-1, 3))]


def _floats(rows):
    try:
        return np.array(rows, float).reshape(-1, 3)
    except ValueError as error:
        raise ValueError("A point in this file is not three numbers") from error


def _obj(data):
    points, groups, name = [], {}, ""
    for line in data.decode("utf-8", "replace").splitlines():
        word, *rest = line.split() or [""]
        if word == "v":
            points.append(rest[:3])
        elif word in ("o", "g") and rest:
            name = " ".join(rest)
        elif word == "f":
            at = [int(corner.split("/")[0]) for corner in rest]
            at = [i - 1 if i > 0 else len(points) + i for i in at]
            groups.setdefault(name, []).extend((at[0], b, c) for b, c in zip(at[1:], at[2:]))
    vertices = _floats(points)
    faces = {name: np.array(rows, int) for name, rows in groups.items() if rows}
    if any(rows.min() < 0 or rows.max() >= len(vertices) for rows in faces.values()):
        raise ValueError("A face in this OBJ file has a corner that is not there")
    return [(name, vertices, rows) for name, rows in faces.items()]


def _glb(data):
    magic, version, _ = struct.unpack_from("<4sII", data)
    if magic != b"glTF" or version != 2:
        raise ValueError("This is not a GLB file of version 2")
    at, chunks = 12, {}
    while at + 8 <= len(data):
        length, kind = struct.unpack_from("<I4s", data, at)
        chunks.setdefault(kind, data[at + 8:at + 8 + length])
        at += 8 + length
    tree, binary = json.loads(chunks[b"JSON"]), chunks.get(b"BIN\0", b"")
    if tree.get("extensionsRequired"):
        raise ValueError(f"This GLB file needs {', '.join(tree['extensionsRequired'])}, which I cannot read")

    def read(number):
        accessor = tree["accessors"][number]
        view = tree["bufferViews"][accessor["bufferView"]]
        kind, width = np.dtype(_NUMBERS[accessor["componentType"]]), _WIDTHS[accessor["type"]]
        start = view.get("byteOffset", 0) + accessor.get("byteOffset", 0)
        step = view.get("byteStride", kind.itemsize * width)
        count = accessor["count"]
        if start + step * (count - 1) + kind.itemsize * width > len(binary):
            raise ValueError("This GLB file ends before its points do")
        return np.lib.stride_tricks.as_strided(
            np.frombuffer(binary, np.uint8)[start:], (count, kind.itemsize * width), (step, 1)
        ).copy().view(kind).reshape(count, width)

    pieces = []

    def visit(number, outer, above):
        node = tree["nodes"][number]
        if number in above:
            raise ValueError("A part in this GLB file is inside itself")
        placed = outer @ _node_matrix(node)
        if "mesh" in node:
            mesh = tree["meshes"][node["mesh"]]
            for piece in mesh["primitives"]:
                if piece.get("mode", 4) != 4:
                    continue  # lines and points are no surface
                points = read(piece["attributes"]["POSITION"]).astype(float)
                corners = read(piece["indices"]).ravel().astype(int) if "indices" in piece else np.arange(len(points))
                if len(corners) % 3 or len(corners) and corners.max() >= len(points):
                    raise ValueError("A face in this GLB file has a corner that is not there")
                pieces.append((node.get("name") or mesh.get("name") or "", points @ placed[:3, :3].T + placed[:3, 3],
                               corners.reshape(-1, 3)))
        for child in node.get("children", ()):
            visit(child, placed, above | {number})

    for number in tree["scenes"][tree.get("scene", 0)]["nodes"]:
        visit(number, np.eye(4), frozenset())
    return pieces


def _node_matrix(node):
    if "matrix" in node:
        return np.array(node["matrix"], float).reshape(4, 4).T
    x, y, z, w = node.get("rotation", (0, 0, 0, 1))
    turn = np.array(((1 - 2 * (y * y + z * z), 2 * (x * y - z * w), 2 * (x * z + y * w)),
                     (2 * (x * y + z * w), 1 - 2 * (x * x + z * z), 2 * (y * z - x * w)),
                     (2 * (x * z - y * w), 2 * (y * z + x * w), 1 - 2 * (x * x + y * y))))
    placed = np.eye(4)
    placed[:3, :3] = turn * np.array(node.get("scale", (1, 1, 1)), float)
    placed[:3, 3] = node.get("translation", (0, 0, 0))
    return placed
