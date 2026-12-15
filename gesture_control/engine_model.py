"""The workshop's first model: a four-cylinder engine in separate parts, made from simple solids.

Sizes are in cm, with x along the crankshaft, y up and z towards the viewer. A part is a closed
surface; a shell (block, covers) is drawn see-through so the moving parts show inside it.
"""

from dataclasses import dataclass

import numpy as np

CYLINDERS = (-7.5, -2.5, 2.5, 7.5)  # where each stands along the crankshaft
THROWS = (1, -1, -1, 1)  # which way each crank pin points: 1 and 4 up as 2 and 3 are down
STROKE, ROD, BORE = 1.7, 6.2, 2.0  # crank radius, rod length, piston radius
_ROUND = 40


@dataclass(frozen=True)
class Part:
    name: str
    vertices: np.ndarray  # n x 3
    triangles: np.ndarray  # m x 3
    colour: tuple  # red, green, blue, 0 to 1
    shell: bool = False


def _join(*solids):
    vertices, triangles, count = [], [], 0
    for v, t in solids:
        vertices.append(v)
        triangles.append(t + count)
        count += len(v)
    return np.concatenate(vertices), np.concatenate(triangles)


def _prism(outline, depth, centre=(0, 0, 0)):
    """A flat outline (n x 2, star-shaped about its middle) in x and y, made `depth` thick along z."""
    outline = np.asarray(outline, float)
    n, middle = len(outline), outline.mean(axis=0)
    ring = np.vstack((outline, middle))
    vertices = np.vstack([np.column_stack((ring, np.full(n + 1, z))) for z in (-depth / 2, depth / 2)]) + centre
    i, j = np.arange(n), np.roll(np.arange(n), -1)
    far = n + 1
    return vertices, np.vstack((np.column_stack((np.full(n, n), j, i)),
                                np.column_stack((np.full(n, far + n), far + i, far + j)),
                                np.column_stack((i, j, far + j)), np.column_stack((i, far + j, far + i))))


def _box(size, centre):
    w, h, d = size
    return _prism(np.array(((-w, -h), (w, -h), (w, h), (-w, h))) / 2, d, centre)


def _circle(radius, n=_ROUND):
    at = np.arange(n) * 2 * np.pi / n
    return np.column_stack((np.cos(at), np.sin(at))) * radius


def _turned(solid, to):
    """A solid made along z, laid along another axis."""
    v, t = solid
    return (v[:, [2, 0, 1]] if to == "x" else v[:, [1, 2, 0]]), t


def _rod_shape(radius, length, axis, centre, n=_ROUND):
    v, t = _turned(_prism(_circle(radius, n), length), axis)
    return v + centre, t


def _lathe(profile, centre, n=_ROUND):
    """A closed profile of (radius, along y) turned about the vertical."""
    profile = np.asarray(profile, float)
    m, at = len(profile), np.arange(n) * 2 * np.pi / n
    r, y = profile[:, 0], profile[:, 1]
    vertices = np.column_stack((np.outer(np.sin(at), r).ravel(), np.tile(y, n), np.outer(np.cos(at), r).ravel()))
    i, j = np.divmod(np.arange(n * m), m)
    a, b = i * m + j, i * m + (j + 1) % m
    c, d = ((i + 1) % n) * m + j, ((i + 1) % n) * m + (j + 1) % m
    return vertices + centre, np.vstack((np.column_stack((a, c, d)), np.column_stack((a, d, b))))


def _pipe(path, radius, n=16):
    """A round pipe along a path of points in one plane of constant x."""
    path = np.asarray(path, float)
    along = np.gradient(path, axis=0)
    along /= np.linalg.norm(along, axis=1, keepdims=True)
    side = np.array((1.0, 0, 0))
    up = np.cross(along, side)
    at = np.arange(n) * 2 * np.pi / n
    rings = path[:, None] + radius * (np.cos(at)[None, :, None] * side + np.sin(at)[None, :, None] * up[:, None])
    vertices = np.vstack((rings.reshape(-1, 3), path[:1], path[-1:]))
    i, j = np.divmod(np.arange((len(path) - 1) * n), n)
    a, b = i * n + j, i * n + (j + 1) % n
    c, d = a + n, b + n
    first, last, k = len(vertices) - 2, len(vertices) - 1, np.arange(n)
    end = (len(path) - 1) * n
    return vertices, np.vstack((np.column_stack((a, c, d)), np.column_stack((a, d, b)),
                                np.column_stack((np.full(n, first), k, (k + 1) % n)),
                                np.column_stack((np.full(n, last), end + (k + 1) % n, end + k))))


def _gear(radius, teeth, depth, centre):
    at = np.arange(teeth * 4) * 2 * np.pi / (teeth * 4)
    reach = radius * np.tile((1.0, 1.0, 0.94, 0.94), teeth)
    v, t = _turned(_prism(np.column_stack((np.cos(at), np.sin(at))) * reach[:, None], depth), "x")
    return v + centre, t


def _cam(angle, centre):
    at = np.arange(_ROUND) * 2 * np.pi / _ROUND
    reach = 0.62 + 0.38 * np.maximum(np.cos(at - angle), 0) ** 3
    v, t = _turned(_prism(np.column_stack((np.cos(at), np.sin(at))) * reach[:, None], 0.9), "x")
    return v + centre, t


def engine():
    """The engine's parts, its middle at the origin."""
    steel, blue, amber, hot = (0.55, 0.85, 1.0), (0.10, 0.50, 0.95), (1.0, 0.66, 0.22), (1.0, 0.40, 0.20)
    parts = []

    def part(name, colour, *solids, shell=False):
        vertices, triangles = _join(*solids)
        parts.append(Part(name, vertices - (0.35, 5.7, 0), triangles, colour, shell))

    crank = [_rod_shape(0.8, 1.2, "x", (x, 0, 0)) for x in (-10, -5, 0, 5, 10)]
    for x, way in zip(CYLINDERS, THROWS):
        crank.append(_rod_shape(0.7, 2.2, "x", (x, way * STROKE, 0)))
        crank += [_box((0.7, 4.6, 2.2), (x + side * 1.4, -way * 0.3, 0)) for side in (-1, 1)]
    part("crankshaft", steel, *crank)
    for number, (x, way) in enumerate(zip(CYLINDERS, THROWS), 1):
        pin, top = way * STROKE, way * STROKE + ROD
        ring = [(BORE, top + y) for y in (-1.6, 0.5)] + [(BORE - 0.15, top + 0.55), (BORE - 0.15, top + 0.75),
                (BORE, top + 0.8), (BORE, top + 1.0), (BORE - 0.15, top + 1.05), (BORE - 0.15, top + 1.25),
                (BORE, top + 1.3), (BORE, top + 1.8), (0.01, top + 1.8), (0.01, top + 1.2), (1.6, top + 1.2),
                (1.6, top - 1.6)]
        part(f"piston {number}", amber, _lathe(ring, (x, 0, 0)))
        part(f"connecting rod {number}", steel, _rod_shape(1.15, 0.9, "x", (x, pin, 0)),
             _box((0.5, ROD - 1.2, 1.0), (x, pin + ROD / 2, 0)), _rod_shape(0.7, 0.9, "x", (x, top, 0)))
    part("flywheel", blue, _gear(4.6, 48, 1.0, (12.2, 0, 0)), _rod_shape(1.5, 1.8, "x", (12.2, 0, 0)))
    part("crank pulley", blue, *[_rod_shape(r, 0.4, "x", (-11.4 - i * 0.4, 0, 0)) for i, r in enumerate((2.4, 2.0, 2.4))])
    for name, z in (("intake camshaft", 1.6), ("exhaust camshaft", -1.6)):
        lobes = [_cam(a + (z < 0) * 1.6, (x + side, 14.4, z))
                 for x, a in zip(CYLINDERS, (0.0, 1.57, 4.71, 3.14)) for side in (-0.9, 0.9)]
        part(name, steel, _rod_shape(0.4, 21.5, "x", (0, 14.4, z)), *lobes)
        part(name.replace("shaft", " gear"), blue, _gear(1.5, 24, 0.7, (-11.2, 14.4, z)))
        stems = [(0.01, 13.4), (0.35, 13.4), (0.35, 13.2), (0.16, 13.2), (0.16, 10.6), (0.8, 10.2), (0.8, 10.0), (0.01, 10.0)]
        part(name.replace("camshaft", "valves"), amber,
             *[_lathe(stems, (x + side, 0, z * 0.6), 20) for x in CYLINDERS for side in (-0.9, 0.9)])
    bends = np.linspace(0, np.pi / 2, 8)
    for name, way, colour in (("exhaust manifold", -1, hot), ("intake manifold", 1, blue)):
        runners = []
        for x in CYLINDERS:
            bend = [(x, 11.4 + way * 2.6 * (1 - np.cos(b)), way * (3.4 + 2.6 * np.sin(b)))
                    for b in bends]
            runners.append(_pipe([(x, 11.4, way * 2.6), *bend], 0.75))
        end = runners[0][0][-1]
        part(name, colour, *runners, _rod_shape(1.15, 19, "x", (0, end[1], end[2])))
    part("engine block", blue, _box((20.6, 8.2, 5.6), (0, 5.4, 0)), shell=True)
    part("cylinder liners", steel, *[_lathe([(2.05, 2.6), (2.2, 2.6), (2.2, 9.6), (2.05, 9.6)], (x, 0, 0))
                                     for x in CYLINDERS], shell=True)
    part("cylinder head", blue, _box((20.6, 3.4, 5.6), (0, 11.4, 0)), shell=True)
    part("head cover", hot, _box((20.6, 2.8, 5.0), (0, 14.6, 0)), shell=True)
    part("oil pan", blue, _prism(((-10.3, 1.1), (10.3, 1.1), (10.3, -2.6), (4, -3.6), (-10.3, -3.6)), 5.6), shell=True)
    return tuple(parts)


def feature_edges(vertices, triangles, sharper_than_deg=28.0):
    """The edges worth drawing: where two faces meet at an angle, as n x 2 vertex numbers."""
    a, b, c = (vertices[triangles[:, i]] for i in range(3))
    normal = np.cross(b - a, c - a)
    size = np.linalg.norm(normal, axis=1)
    normal = normal / np.maximum(size, 1e-12)[:, None]
    faces = {}
    for face, corners in enumerate(triangles):
        if size[face] < 1e-9:
            continue
        for i in range(3):
            edge = tuple(sorted((int(corners[i]), int(corners[(i + 1) % 3]))))
            faces.setdefault(edge, []).append(face)
    limit = np.cos(np.radians(sharper_than_deg))
    return np.array([edge for edge, sides in faces.items()
                     if len(sides) != 2 or abs(normal[sides[0]] @ normal[sides[1]]) < limit], np.int32).reshape(-1, 2)
