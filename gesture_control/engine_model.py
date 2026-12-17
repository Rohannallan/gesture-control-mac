"""The workshop's first model: a four-cylinder engine in separate parts, made from simple solids.

Sizes are in cm, with x along the crankshaft, y up and z towards the viewer. A part is a closed
surface; a shell (block, covers) is drawn see-through so the moving parts show inside it.
"""

import numpy as np

from gesture_control import engine_motion as motion
from gesture_control.engine_motion import CAM_BASE, CAM_LIFT, CAM_Y, CAM_Z, ROD, STROKE, THROWS
from gesture_control.solids import ROUND, Part, box, gear, join, lathe, pipe, prism, rod, turned

CYLINDERS = (-7.5, -2.5, 2.5, 7.5)  # where each stands along the crankshaft
BORE = 2.0  # piston radius
CENTRE = np.array((0.35, 5.7, 0.0))  # the engine's middle, from the crankshaft's


def _cam(angle, centre):
    at = np.arange(ROUND) * 2 * np.pi / ROUND
    reach = CAM_BASE + CAM_LIFT * np.maximum(np.cos(at - angle), 0) ** 3
    v, t = turned(prism(np.column_stack((np.cos(at), np.sin(at))) * reach[:, None], 0.9), "x")
    return v + centre, t


def engine():
    """The engine's parts, its middle at the origin."""
    steel, cast, pale, iron = (0.56, 0.57, 0.59), (0.70, 0.71, 0.72), (0.80, 0.74, 0.62), (0.50, 0.31, 0.22)
    parts, pistons = [], tuple(f"piston {number}" for number in (1, 2, 3, 4))

    def part(name, colour, *solids, out, about, shell=False, off=None, runs=None, cranks=0.0,
             after=(), on=None, now=None):
        vertices, triangles = join(*solids)
        parts.append(Part(name, vertices - CENTRE, triangles, colour, shell, out, off, runs, cranks, about,
                          after, on, tuple(-CENTRE), now))

    crank = [rod(0.8, 1.2, "x", (x, 0, 0)) for x in (-10, -5, 0, 5, 10)]
    for x, way in zip(CYLINDERS, THROWS):
        crank.append(rod(0.7, 2.2, "x", (x, way * STROKE, 0)))
        crank += [box((0.7, 4.6, 2.2), (x + side * 1.4, -way * 0.3, 0)) for side in (-1, 1)]
    part("crankshaft", steel, *crank, out=(0, -8, 0), off=(0, -5, 0), runs=motion.turning(),
         after=("oil pan", "flywheel", "crank pulley", *pistons),
         about="Turns the pistons' up and down into turning. Everything else is driven from it.")
    for number, (x, way) in enumerate(zip(CYLINDERS, THROWS), 1):
        pin, top = way * STROKE, way * STROKE + ROD
        ring = [(BORE, top + y) for y in (-1.6, 0.5)] + [(BORE - 0.15, top + 0.55), (BORE - 0.15, top + 0.75),
                (BORE, top + 0.8), (BORE, top + 1.0), (BORE - 0.15, top + 1.05), (BORE - 0.15, top + 1.25),
                (BORE, top + 1.3), (BORE, top + 1.8), (0.01, top + 1.8), (0.01, top + 1.2), (1.6, top + 1.2),
                (1.6, top - 1.6)]
        part(f"piston {number}", pale, lathe(ring, (x, 0, 0)), out=(0, 1, 13), off=(0, 6.7, 0),
             runs=motion.piston(number), after=("cylinder head", "oil pan"), now=motion.firing(number),
             about=f"Burning gas pushes it down its cylinder. It travels {2 * STROKE:.1f} centimetres, "
                   "and pushes once in every two turns of the crank.")
        part(f"connecting rod {number}", steel, rod(1.15, 0.9, "x", (x, pin, 0)),
             box((0.5, ROD - 1.2, 1.0), (x, pin + ROD / 2, 0)), rod(0.7, 0.9, "x", (x, top, 0)),
             out=(0, -4, 13), off=(0, -3, 0), runs=motion.rod(number),
             after=(f"piston {number}",), on=f"piston {number}",
             about="Joins a piston to the crankshaft. The top goes up and down, the bottom goes round.")
    part("flywheel", cast, gear(4.6, 48, 1.0, (12.2, 0, 0)), rod(1.5, 1.8, "x", (12.2, 0, 0)), out=(6, -8, 0),
         off=(2, 0, 0), runs=motion.turning(), cranks=1.0,
         about="A heavy wheel that keeps the crank turning smoothly between one push and the next.")
    part("crank pulley", cast,
         *[rod(r, 0.4, "x", (-11.4 - i * 0.4, 0, 0)) for i, r in enumerate((2.4, 2.0, 2.4))], out=(-5, -8, 0),
         off=(-2, 0, 0), runs=motion.turning(), cranks=1.0,
         about="Turns with the crank, and drives the alternator and the pumps with a belt.")
    top = CAM_Y - CAM_BASE  # of the valves, where the round of the cams rests on them
    stems = [(0.01, top), (0.7, top), (0.7, 13.2), (0.16, 13.2), (0.16, 10.6), (0.8, 10.2), (0.8, 10.0), (0.01, 10.0)]
    for which, z, does in (("intake", CAM_Z, "let fuel and air into"), ("exhaust", -CAM_Z, "let burnt gas out of")):
        half = motion.turning((CAM_Y, z), 0.5)
        lobes = [_cam(motion.lobe(number, which), (x + side, CAM_Y, z))
                 for number, x in enumerate(CYLINDERS, 1) for side in (-0.9, 0.9)]
        part(f"{which} camshaft", steel, rod(0.4, 21.5, "x", (0, CAM_Y, z)), *lobes, out=(0, 11, z),
             off=(0, 2, 0), runs=half, after=("head cover", f"{which} cam gear"),
             about=f"Its lobes push the {which} valves open. It turns once for every two turns of the crank.")
        part(f"{which} cam gear", cast, gear(1.5, 24, 0.7, (-11.2, CAM_Y, z)), out=(-4, 11, z), off=(-1.5, 0, 0),
             runs=half, cranks=2.0,
             about=f"Turns the {which} camshaft at half the speed of the crank. A chain or belt joins the two.")
        for number, x in enumerate(CYLINDERS, 1):
            part(f"{which} valves {number}", pale,
                 *[lathe(stems, (x + side, 0, z * 0.6), 20) for side in (-0.9, 0.9)], out=(0, 9, 0),
                 off=(0, -4, 0), runs=motion.valves(number, which), after=("cylinder head",), on="cylinder head",
                 about=f"Two valves that {does} cylinder {number}. The camshaft opens them and springs close them.")
    bends = np.linspace(0, np.pi / 2, 8)
    for name, way, colour, does in (("exhaust manifold", -1, iron, "Gathers the burnt gas from the four cylinders."),
                                    ("intake manifold", 1, cast, "Shares the air out among the four cylinders.")):
        runners = []
        for x in CYLINDERS:
            bend = [(x, 11.4 + way * 2.6 * (1 - np.cos(b)), way * (3.4 + 2.6 * np.sin(b)))
                    for b in bends]
            runners.append(pipe([(x, 11.4, way * 2.6), *bend], 0.75))
        end = runners[0][0][-1]
        part(name, colour, *runners, rod(1.15, 19, "x", (0, end[1], end[2])), out=(0, 4, way * 8),
             off=(0, 0, way * 1.5), about=does)
    part("engine block", cast, box((20.6, 8.2, 5.6), (0, 5.4, 0)), shell=True, out=(0, 0, 0),
         after=("crankshaft", "cylinder liners"),
         about="The body of the engine. It holds the cylinders and the crankshaft.")
    part("cylinder liners", steel, *[lathe([(2.05, 2.6), (2.2, 2.6), (2.2, 9.6), (2.05, 9.6)], (x, 0, 0))
                                     for x in CYLINDERS], shell=True, out=(0, 0, 6), off=(0, 7, 0),
         after=("cylinder head", *pistons),
         about="Hard, smooth sleeves that the pistons slide in.")
    part("cylinder head", cast, box((20.6, 3.4, 5.6), (0, 11.4, 0)), shell=True, out=(0, 5, 0), off=(0, 2, 0),
         after=("intake camshaft", "exhaust camshaft", "intake manifold", "exhaust manifold"),
         about="Closes the top of the cylinders, and holds the valves.")
    part("head cover", iron, box((20.6, 2.8, 5.0), (0, 14.6, 0)), shell=True, out=(0, 14, 0), off=(0, 2, 0),
         about="Keeps the oil in over the camshafts.")
    part("oil pan", cast, prism(((-10.3, 1.1), (10.3, 1.1), (10.3, -2.6), (4, -3.6), (-10.3, -3.6)), 5.6), shell=True,
         out=(0, -12, 0), off=(0, -2, 0), about="Holds the oil that is pumped round the engine.")
    return tuple(parts)
