"""The workshop's first model: a four-cylinder engine in separate parts, made from simple solids.

Sizes are in cm, with x along the crankshaft, y up and z towards the viewer. A part is a closed
surface; a shell (block, covers) is drawn see-through so the moving parts show inside it.
"""

from dataclasses import dataclass
from typing import Callable, Optional

import numpy as np

from gesture_control import engine_motion as motion
from gesture_control.engine_motion import CAM_BASE, CAM_LIFT, CAM_Y, CAM_Z, ROD, STROKE, THROWS

CYLINDERS = (-7.5, -2.5, 2.5, 7.5)  # where each stands along the crankshaft
BORE = 2.0  # piston radius
CENTRE = np.array((0.35, 5.7, 0.0))  # the engine's middle, from the crankshaft's
_ROUND = 40


@dataclass(frozen=True)
class Part:
    name: str
    vertices: np.ndarray  # n x 3
    triangles: np.ndarray  # m x 3
    colour: tuple  # red, green, blue, 0 to 1
    shell: bool = False
    out: tuple = (0.0, 0.0, 0.0)  # which way and how far it goes when the model is pulled apart
    off: Optional[tuple] = None  # the way it slides off the whole model, and how far until it is clear; None: any way
    runs: Optional[Callable] = None  # crank angle -> its Motion, about the crankshaft's middle; None: it stays
    cranks: float = 0.0  # degrees of crank for each degree this is turned by hand; 0: it cannot be
    about: str = ""  # what it is for, in a sentence or two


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
    reach = CAM_BASE + CAM_LIFT * np.maximum(np.cos(at - angle), 0) ** 3
    v, t = _turned(_prism(np.column_stack((np.cos(at), np.sin(at))) * reach[:, None], 0.9), "x")
    return v + centre, t


def engine():
    """The engine's parts, its middle at the origin."""
    steel, blue, amber, hot = (0.55, 0.85, 1.0), (0.10, 0.50, 0.95), (1.0, 0.66, 0.22), (1.0, 0.40, 0.20)
    parts = []

    def part(name, colour, *solids, out, about, shell=False, off=None, runs=None, cranks=0.0):
        vertices, triangles = _join(*solids)
        parts.append(Part(name, vertices - CENTRE, triangles, colour, shell, out, off, runs, cranks, about))

    crank = [_rod_shape(0.8, 1.2, "x", (x, 0, 0)) for x in (-10, -5, 0, 5, 10)]
    for x, way in zip(CYLINDERS, THROWS):
        crank.append(_rod_shape(0.7, 2.2, "x", (x, way * STROKE, 0)))
        crank += [_box((0.7, 4.6, 2.2), (x + side * 1.4, -way * 0.3, 0)) for side in (-1, 1)]
    part("crankshaft", steel, *crank, out=(0, -8, 0), off=(0, -5, 0), runs=motion.turning(),
         about="Turns the pistons' up and down into turning. Everything else is driven from it.")
    for number, (x, way) in enumerate(zip(CYLINDERS, THROWS), 1):
        pin, top = way * STROKE, way * STROKE + ROD
        ring = [(BORE, top + y) for y in (-1.6, 0.5)] + [(BORE - 0.15, top + 0.55), (BORE - 0.15, top + 0.75),
                (BORE, top + 0.8), (BORE, top + 1.0), (BORE - 0.15, top + 1.05), (BORE - 0.15, top + 1.25),
                (BORE, top + 1.3), (BORE, top + 1.8), (0.01, top + 1.8), (0.01, top + 1.2), (1.6, top + 1.2),
                (1.6, top - 1.6)]
        part(f"piston {number}", amber, _lathe(ring, (x, 0, 0)), out=(0, 1, 13), off=(0, 6.7, 0),
             runs=motion.piston(number),
             about=f"Burning gas pushes it down its cylinder. It travels {2 * STROKE:.1f} centimetres, "
                   "and pushes once in every two turns of the crank.")
        part(f"connecting rod {number}", steel, _rod_shape(1.15, 0.9, "x", (x, pin, 0)),
             _box((0.5, ROD - 1.2, 1.0), (x, pin + ROD / 2, 0)), _rod_shape(0.7, 0.9, "x", (x, top, 0)),
             out=(0, -4, 13), off=(0, 8.8, 0), runs=motion.rod(number),
             about="Joins a piston to the crankshaft. The top goes up and down, the bottom goes round.")
    part("flywheel", blue, _gear(4.6, 48, 1.0, (12.2, 0, 0)), _rod_shape(1.5, 1.8, "x", (12.2, 0, 0)), out=(6, -8, 0),
         off=(2, 0, 0), runs=motion.turning(), cranks=1.0,
         about="A heavy wheel that keeps the crank turning smoothly between one push and the next.")
    part("crank pulley", blue,
         *[_rod_shape(r, 0.4, "x", (-11.4 - i * 0.4, 0, 0)) for i, r in enumerate((2.4, 2.0, 2.4))], out=(-5, -8, 0),
         off=(-2, 0, 0), runs=motion.turning(), cranks=1.0,
         about="Turns with the crank, and drives the alternator and the pumps with a belt.")
    top = CAM_Y - CAM_BASE  # of the valves, where the round of the cams rests on them
    stems = [(0.01, top), (0.7, top), (0.7, 13.2), (0.16, 13.2), (0.16, 10.6), (0.8, 10.2), (0.8, 10.0), (0.01, 10.0)]
    for which, z, does in (("intake", CAM_Z, "let fuel and air into"), ("exhaust", -CAM_Z, "let burnt gas out of")):
        half = motion.turning((CAM_Y, z), 0.5)
        lobes = [_cam(motion.lobe(number, which), (x + side, CAM_Y, z))
                 for number, x in enumerate(CYLINDERS, 1) for side in (-0.9, 0.9)]
        part(f"{which} camshaft", steel, _rod_shape(0.4, 21.5, "x", (0, CAM_Y, z)), *lobes, out=(0, 11, z),
             off=(0, 2, 0), runs=half,
             about=f"Its lobes push the {which} valves open. It turns once for every two turns of the crank.")
        part(f"{which} cam gear", blue, _gear(1.5, 24, 0.7, (-11.2, CAM_Y, z)), out=(-4, 11, z), off=(-1.5, 0, 0),
             runs=half, cranks=2.0,
             about=f"Turns the {which} camshaft at half the speed of the crank. A chain or belt joins the two.")
        for number, x in enumerate(CYLINDERS, 1):
            part(f"{which} valves {number}", amber,
                 *[_lathe(stems, (x + side, 0, z * 0.6), 20) for side in (-0.9, 0.9)], out=(0, 9, 0),
                 off=(0, -4, 0), runs=motion.valves(number, which),
                 about=f"Two valves that {does} cylinder {number}. The camshaft opens them and springs close them.")
    bends = np.linspace(0, np.pi / 2, 8)
    for name, way, colour, does in (("exhaust manifold", -1, hot, "Gathers the burnt gas from the four cylinders."),
                                    ("intake manifold", 1, blue, "Shares the air out among the four cylinders.")):
        runners = []
        for x in CYLINDERS:
            bend = [(x, 11.4 + way * 2.6 * (1 - np.cos(b)), way * (3.4 + 2.6 * np.sin(b)))
                    for b in bends]
            runners.append(_pipe([(x, 11.4, way * 2.6), *bend], 0.75))
        end = runners[0][0][-1]
        part(name, colour, *runners, _rod_shape(1.15, 19, "x", (0, end[1], end[2])), out=(0, 4, way * 8),
             off=(0, 0, way * 1.5), about=does)
    part("engine block", blue, _box((20.6, 8.2, 5.6), (0, 5.4, 0)), shell=True, out=(0, 0, 0),
         about="The body of the engine. It holds the cylinders and the crankshaft.")
    part("cylinder liners", steel, *[_lathe([(2.05, 2.6), (2.2, 2.6), (2.2, 9.6), (2.05, 9.6)], (x, 0, 0))
                                     for x in CYLINDERS], shell=True, out=(0, 0, 6), off=(0, 7, 0),
         about="Hard, smooth sleeves that the pistons slide in.")
    part("cylinder head", blue, _box((20.6, 3.4, 5.6), (0, 11.4, 0)), shell=True, out=(0, 5, 0), off=(0, 2, 0),
         about="Closes the top of the cylinders, and holds the valves.")
    part("head cover", hot, _box((20.6, 2.8, 5.0), (0, 14.6, 0)), shell=True, out=(0, 14, 0), off=(0, 2, 0),
         about="Keeps the oil in over the camshafts.")
    part("oil pan", blue, _prism(((-10.3, 1.1), (10.3, 1.1), (10.3, -2.6), (4, -3.6), (-10.3, -3.6)), 5.6), shell=True,
         out=(0, -12, 0), off=(0, -2, 0), about="Holds the oil that is pumped round the engine.")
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
