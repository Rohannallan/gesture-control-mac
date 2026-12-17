"""What the workshop's models are made of: parts, and the simple closed solids their surfaces are built from.

Sizes are in cm, x right, y up and z towards the viewer. A solid is (vertices, triangles).
"""

from dataclasses import dataclass
from typing import Callable, Optional

import numpy as np
from scipy.sparse import csr_matrix

ROUND = 40


@dataclass(frozen=True)
class Motion:
    """A turn about a line through a point, and then a shift."""

    degrees: float = 0.0
    through: tuple = (0.0, 0.0, 0.0)
    shift: tuple = (0.0, 0.0, 0.0)
    about: tuple = (1.0, 0.0, 0.0)


@dataclass(frozen=True)
class Part:
    name: str
    vertices: np.ndarray  # n x 3
    triangles: np.ndarray  # m x 3
    colour: tuple  # red, green, blue, 0 to 1
    shell: bool = False
    out: tuple = (0.0, 0.0, 0.0)  # which way and how far it goes when the model is pulled apart
    off: Optional[tuple] = None  # the way it slides off the whole model, and how far until it is clear; None: any way
    runs: Optional[Callable] = None  # how far round the machine is, in degrees -> the part's Motion; None: it stays
    cranks: float = 0.0  # degrees of the machine for each degree this is turned by hand about x; 0: it cannot be
    about: str = ""  # what it is for, in a sentence or two
    after: tuple = ()  # the parts that must be off a real one before this can come off
    on: Optional[str] = None  # the part it is fixed to and goes along with, until it is taken off that
    origin: tuple = (0.0, 0.0, 0.0)  # where `runs` counts its places from
    now: Optional[Callable] = None  # degrees round -> (what it is doing, in a word, how hot it is from 0 to 1)
    metal: float = 0.4  # how much it shines like metal, 0 to 1
    tints: Optional[np.ndarray] = None  # n x 4: the colour and the metal of each point, where it has several
    printed: Optional[np.ndarray] = None  # RGB, height x width x 3: what is printed over its whole front


def join(*solids):
    vertices, triangles, count = [], [], 0
    for v, t in solids:
        vertices.append(v)
        triangles.append(t + count)
        count += len(v)
    return np.concatenate(vertices), np.concatenate(triangles)


def prism(outline, depth, centre=(0, 0, 0)):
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


def box(size, centre):
    w, h, d = size
    return prism(np.array(((-w, -h), (w, -h), (w, h), (-w, h))) / 2, d, centre)


def slab(size, centre, corner):
    """A box whose four upright edges are rounded."""
    w, h, d = size
    at = np.linspace(0, np.pi / 2, 5)
    arc = np.column_stack((np.cos(at), np.sin(at))) * corner
    quarters = [arc @ np.array(((np.cos(a), np.sin(a)), (-np.sin(a), np.cos(a)))) for a in np.arange(4) * np.pi / 2]
    middles = np.array(((1, 1), (-1, 1), (-1, -1), (1, -1))) * (w / 2 - corner, h / 2 - corner)
    return prism(np.vstack([q + m for q, m in zip(quarters, middles)]), d, centre)


def circle(radius, n=ROUND):
    at = np.arange(n) * 2 * np.pi / n
    return np.column_stack((np.cos(at), np.sin(at))) * radius


def turned(solid, to):
    """A solid made along z, laid along another axis."""
    v, t = solid
    return v[:, {"x": [2, 0, 1], "y": [1, 2, 0], "z": [0, 1, 2]}[to]], t


def rod(radius, length, axis, centre, n=ROUND):
    v, t = turned(prism(circle(radius, n), length), axis)
    return v + centre, t


def lathe(profile, centre, n=ROUND, axis="y"):
    """A closed profile of (radius, along the axis) turned about y, or about x."""
    profile = np.asarray(profile, float)
    m, at = len(profile), np.arange(n) * 2 * np.pi / n
    r, y = profile[:, 0], profile[:, 1]
    vertices = np.column_stack((np.outer(np.sin(at), r).ravel(), np.tile(y, n), np.outer(np.cos(at), r).ravel()))
    i, j = np.divmod(np.arange(n * m), m)
    a, b = i * m + j, i * m + (j + 1) % m
    c, d = ((i + 1) % n) * m + j, ((i + 1) % n) * m + (j + 1) % m
    if axis == "x":
        vertices = vertices[:, [1, 2, 0]]
    return vertices + centre, np.vstack((np.column_stack((a, c, d)), np.column_stack((a, d, b))))


def pipe(path, radius, n=16):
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


def gear(radius, teeth, depth, centre):
    at = np.arange(teeth * 4) * 2 * np.pi / (teeth * 4)
    reach = radius * np.tile((1.0, 1.0, 0.94, 0.94), teeth)
    v, t = turned(prism(np.column_stack((np.cos(at), np.sin(at))) * reach[:, None], depth), "x")
    return v + centre, t


def blades(count, inner, outer, chord, pitch, at, thick=0.12):
    """A ring of flat blades about x, at x = `at`, each turned `pitch` degrees from lying along x."""
    c, s = np.cos(np.radians(pitch)), np.sin(np.radians(pitch))
    solids = []
    for angle in np.arange(count) * 2 * np.pi / count:
        v, t = box((chord, outer - inner, thick), (0, (inner + outer) / 2, 0))
        v = np.column_stack((v[:, 0] * c - v[:, 2] * s, v[:, 1], v[:, 0] * s + v[:, 2] * c))
        ca, sa = np.cos(angle), np.sin(angle)
        solids.append((np.column_stack((v[:, 0] + at, v[:, 1] * ca - v[:, 2] * sa, v[:, 1] * sa + v[:, 2] * ca)), t))
    return join(*solids)


def feature_edges(vertices, triangles, sharper_than_deg=28.0):
    """The edges worth drawing: where two faces meet at an angle, as n x 2 vertex numbers."""
    a, b, c = (vertices[triangles[:, i]] for i in range(3))
    normal = np.cross(b - a, c - a)
    size = np.linalg.norm(normal, axis=1)
    real = size > 1e-9
    normal, faces = normal[real] / size[real, None], triangles[real]
    edges = np.sort(np.concatenate([faces[:, pair] for pair in ((0, 1), (1, 2), (2, 0))]), axis=1)
    face = np.tile(np.arange(len(faces)), 3)
    order = np.lexsort(edges.T)
    edges, face = edges[order], face[order]
    first = np.flatnonzero(np.r_[True, (edges[1:] != edges[:-1]).any(axis=1)]) if len(edges) else np.zeros(0, int)
    sides = np.diff(np.r_[first, len(edges)])
    flat = np.zeros(len(first), bool)
    two = first[sides == 2]
    flat[sides == 2] = np.abs((normal[face[two]] * normal[face[two + 1]]).sum(1)) >= np.cos(np.radians(sharper_than_deg))
    return edges[first[~flat]].astype(np.int32).reshape(-1, 2)


class Corners:
    """A surface as the three corners of each triangle, each with a normal that is smooth where the surface is, and not
    over an edge. `at` gives both again when its points have moved."""

    def __init__(self, vertices, triangles, sharper_than_deg=40.0):
        self._triangles = triangles
        _, spot = np.unique(np.round(vertices, 4), axis=0, return_inverse=True)
        spot = spot.ravel()[triangles].ravel()  # each corner's place
        face, order = np.repeat(np.arange(len(triangles)), 3), np.argsort(spot, kind="stable")
        counts = np.bincount(spot)
        first = np.r_[0, np.cumsum(counts)[:-1]]
        many = np.where(counts > 64, 0, counts)[spot]  # the hub of a wheel is flat
        corner = np.repeat(np.arange(len(spot)), many)
        beside = order[np.repeat(first[spot], many) + np.arange(len(corner)) - np.repeat(np.cumsum(many) - many, many)]
        across = self._across(vertices)
        flat = across / np.maximum(np.linalg.norm(across, axis=1, keepdims=True), 1e-12)
        same = (flat[face[corner]] * flat[face[beside]]).sum(1) > np.cos(np.radians(sharper_than_deg))
        rows = np.r_[corner[same], np.flatnonzero(many == 0)]
        faces = np.r_[face[beside[same]], face[many == 0]]
        self._share = csr_matrix((np.ones(len(rows)), (rows, faces)), (len(spot), len(triangles)))

    def _across(self, vertices):
        a, b, c = (vertices[self._triangles[:, i]] for i in range(3))
        return np.cross(b - a, c - a)

    def at(self, vertices):
        """n x 6: each corner's place and its normal."""
        normal = self._share @ self._across(vertices)
        normal /= np.maximum(np.linalg.norm(normal, axis=1, keepdims=True), 1e-12)
        return np.hstack((vertices[self._triangles].reshape(-1, 3), normal)).astype("f4")
