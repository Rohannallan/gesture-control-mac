"""The workshop's other built-in models: a jet engine and a drone. Simple shapes, true in how they are put together
and how they run, not copies of any one machine. Sizes in cm, as solids.py has them."""

import numpy as np

from gesture_control.solids import Motion, Part, blades, box, join, lathe, rod

_STEEL, _CAST, _PALE, _IRON = (0.56, 0.57, 0.59), (0.70, 0.71, 0.72), (0.80, 0.74, 0.62), (0.50, 0.31, 0.22)


def _tube(inner, outer, start, end, n=40):
    return lathe(((inner, start), (outer, start), (outer, end), (inner, end)), (0, 0, 0), n, "x")


def _bell(rows, thick, n=40):
    """A shell about x along (x, radius) rows."""
    out = [(radius, x) for x, radius in rows]
    return lathe(out + [(radius - thick, x) for radius, x in reversed(out)], (0, 0, 0), n, "x")


def _spool(ratio):
    return lambda angle: Motion(angle * ratio)


def jet_engine():
    """A two-shaft turbofan, front to the left. The inner shaft turns the fan; the outer one three times as fast."""
    low, high = _spool(1.0), _spool(3.0)
    booster = [_tube(0.5, 2.9, x, x + 0.5) for x in (-8.6, -7.5, -6.4)]
    booster += [blades(26, 2.8, 3.7, 0.7, 35, x + 0.25) for x in (-8.6, -7.5, -6.4)]
    squeeze, rims = [], np.linspace(2.2, 2.75, 7)
    for i, rim in enumerate(rims):
        x = -5.2 + i * 0.75
        squeeze += [_tube(0.75, rim, x, x + 0.4), blades(30, rim - 0.1, 3.4, 0.45, 30, x + 0.2, 0.08)]
    nozzles = [rod(0.14, 1.2, "x", (0.6, 2.3 * np.cos(a), 2.3 * np.sin(a)), 10) for a in np.arange(16) * np.pi / 8]
    hot = [_tube(0.75, 2.5, x, x + 0.5) for x in (4.3, 5.2)]
    hot += [blades(34, 2.4, 3.4, 0.6, -40, x + 0.25) for x in (4.3, 5.2)]
    last = []
    for i, tip in enumerate((3.6, 3.9, 4.2)):
        x = 6.5 + i * 0.95
        last += [_tube(0.5, 2.3, x, x + 0.4), blades(36, 2.2, tip, 0.55, -35, x + 0.2)]

    def burning(angle):
        return "burning", 0.35

    return tuple(Part(name, *join(*solids), colour, shell, out, off, runs, cranks, about, after, on, now=now)
                 for name, colour, solids, shell, out, off, runs, cranks, about, after, on, now in (
        ("spinner", _STEEL, [lathe(((0.01, -13.0), (0.7, -12.5), (1.3, -11.6), (1.55, -10.7), (0.01, -10.7)),
                                   (0, 0, 0), 40, "x")], False, (-13, 0, 0), (-2.5, 0, 0), low, 0.0,
         "The nose cone. It turns with the fan and parts the air.", (), None, None),
        ("fan", _CAST, [_tube(0.5, 1.6, -10.6, -9.4), blades(20, 1.5, 6.4, 1.9, 48, -10.0, 0.14)], False, (-9, 0, 0),
         (-3, 0, 0), low, 1.0, "Pushes most of the air round the outside of the engine. On an airliner that air gives "
         "most of the thrust.", ("spinner",), None, None),
        ("fan case", _CAST, [_bell(((-13.2, 6.9), (-12.2, 6.75), (-9, 6.7), (-6, 6.7)), 0.25)], True, (-6, 0, 0),
         (-7, 0, 0), None, 0.0, "Goes round the fan. It has to hold a blade that breaks off.", ("fan",), None, None),
        ("outlet vanes", _STEEL, [blades(24, 3.9, 6.4, 1.1, -12, -7.2), _tube(3.8, 3.95, -7.9, -6.4)], False,
         (-4.5, 0, 0), (-3, 0, 0), None, 0.0, "Do not turn. They straighten the air the fan has set spinning.",
         ("fan", "fan case"), None, None),
        ("booster", _PALE, booster, False, (-3.5, 0, 0), (-4, 0, 0), low, 0.0,
         "Three small stages behind the fan that begin to squeeze the air for the core.", ("fan",), None, None),
        ("high pressure compressor", _STEEL, squeeze, False, (-1, 0, 0), (-5, 0, 0), high, 0.0,
         "Seven stages here. Each squeezes the air a little more, which also heats it.", ("booster", "core case"),
         None, None),
        ("combustor", _IRON, [_tube(1.6, 1.75, 0.3, 3.8), _tube(3.0, 3.15, 0.3, 3.8), _tube(1.6, 3.1, 0.1, 0.3),
                             *nozzles], False, (1.5, 0, 0), (4, 0, 0), None, 0.0,
         "A ring where fuel is sprayed into the squeezed air and burns without a pause.",
         ("high pressure turbine", "core case"), None, burning),
        ("high pressure turbine", _IRON, hot, False, (4, 0, 0), (2.5, 0, 0), high, 0.0,
         "Hot gas turns it, and it turns the high pressure compressor. Its blades work in gas hotter than their metal "
         "would melt at, so air is blown through them.", ("low pressure turbine",), None, None),
        ("low pressure turbine", _PALE, last, False, (7, 0, 0), (3, 0, 0), low, 0.0,
         "Takes most of what is left in the gas to turn the fan, through the shaft down the middle.",
         ("exhaust cone", "core nozzle"), None, None),
        ("inner shaft", _STEEL, [_tube(0.01, 0.45, -11.5, 10.0)], False, (0, -9, 0), (-5, 0, 0), low, 0.0,
         "Joins the turbine at the back to the fan at the front, inside the outer shaft.",
         ("fan", "booster", "low pressure turbine"), None, None),
        ("outer shaft", _CAST, [_tube(0.52, 0.72, -5.4, 5.8)], False, (0, -6.5, 0), (5, 0, 0), high, 0.0,
         "Joins the high pressure turbine to its compressor. It turns faster than the shaft inside it.",
         ("high pressure turbine",), None, None),
        ("exhaust cone", _STEEL, [lathe(((0.01, 9.6), (2.2, 9.6), (1.7, 10.8), (0.8, 12.2), (0.01, 12.8)), (0, 0, 0),
                                        40, "x")], False, (12.5, 0, 0), (3, 0, 0), None, 0.0,
         "Closes the gap behind the turbine so that the hot gas leaves smoothly.", ("core nozzle",), None, None),
        ("core nozzle", _IRON, [_bell(((9.4, 4.5), (10.6, 4.1), (12.0, 3.3)), 0.2)], True, (10.5, 0, 0), (3, 0, 0),
         None, 0.0, "Narrows, which speeds up the hot gas as it leaves.", (), None, None),
        ("core case", _CAST, [_bell(((-6.2, 3.9), (-2, 3.75), (0.5, 3.5), (4, 3.6), (9.3, 4.5)), 0.2)], True,
         (1, 8, 0), None, None, 0.0, "Holds the pressure round the compressor, the burner and the turbines.",
         ("outlet vanes", "low pressure turbine"), None, None),
    ))


def drone():
    """A quadcopter. Props across from each other turn the same way, and neighbours opposite ways."""
    parts = []

    def part(name, colour, *solids, out, about, off=None, runs=None, after=(), on=None, shell=False):
        parts.append(Part(name, *join(*solids), colour, shell, out, off, runs, 0.0, about, after, on))

    def spinning(x, z, way):
        return lambda angle: Motion(angle * 4 * way, (x, 0.0, z), about=(0.0, 1.0, 0.0))

    corners = {"front left": (-7.2, 7.2, 1), "front right": (7.2, 7.2, -1), "back right": (7.2, -7.2, 1),
               "back left": (-7.2, -7.2, -1)}
    part("bottom plate", _CAST, box((6, 0.3, 8), (0, -0.5, 0)), out=(0, -2, 0), off=(0, -2, 0),
         after=("camera", "left leg", "right leg", "flight controller"),
         about="The base. The arms are clamped between it and the top plate.")
    part("top plate", _CAST, box((6, 0.25, 8), (0, 1.0, 0)), out=(0, 5, 0), off=(0, 2, 0), after=("battery",),
         shell=True, about="Closes the frame and carries the battery.")
    part("battery", _PALE, box((3.2, 1.8, 6), (0, 2.1, 0)), box((3.3, 1.9, 0.5), (0, 2.1, 1.5)),
         box((3.3, 1.9, 0.5), (0, 2.1, -1.5)), out=(0, 9, 0), off=(0, 2, 0),
         about="The heaviest part, and what decides how long it can fly. It sits in the middle for balance.")
    part("flight controller", _STEEL, box((2.6, 0.25, 2.6), (0, 0.1, 0)), box((0.9, 0.2, 0.9), (0, 0.3, 0)),
         box((0.5, 0.2, 0.4), (0.9, 0.3, 0.8)), out=(0, 1.5, 0), off=(0, 1.2, 0), after=("top plate",),
         about="The brain. Many times a second it measures the tilt and changes the speed of each motor to stay level.")
    part("camera", _IRON, box((1.8, 1.3, 1.4), (0, -1.6, 4.2)), rod(0.45, 0.8, "y", (0, -0.9, 4.2)),
         rod(0.5, 0.5, "z", (0, -1.6, 5.1), 24), out=(0, -4, 6), off=(0, -1.5, 0),
         about="Hangs from the frame at the front, and is kept steady while the drone tilts.")
    for side, x in (("left", -2.6), ("right", 2.6)):
        part(f"{side} leg", _STEEL, rod(0.2, 7.5, "z", (x * 1.4, -3.6, 0)),
             *[box((0.3, 3.0, 0.3), (x * 1.2, -2.1, z)) for z in (-2, 2)], out=(x, -6, 0), off=(0, -1.5, 0),
             about="Keeps the camera and the props clear of the ground.")
    for corner, (x, z, way) in corners.items():
        along = np.array((x, z)) / np.hypot(x, z)
        v, t = box((8.0, 0.7, 0.9), (0, 0, 0))
        middle = along * 6.0
        arm = np.column_stack((v[:, 0] * along[0] - v[:, 2] * along[1] + middle[0], v[:, 1] + 0.25,
                               v[:, 0] * along[1] + v[:, 2] * along[0] + middle[1])), t
        spread = np.sign((x, z)) * 2.5
        part(f"{corner} arm", _CAST, arm, out=(spread[0], 0, spread[1]), off=(along[0] * 4, 0, along[1] * 4),
             after=("top plate",), about="Holds a motor well away from the others, so the props do not touch.")
        part(f"{corner} motor", _STEEL, rod(0.95, 1.1, "y", (x, 1.15, z)), rod(0.16, 1.0, "y", (x, 2.1, z), 12),
             out=(spread[0], 3, spread[1]), off=(0, 1.5, 0), after=(f"{corner} prop",), on=f"{corner} arm",
             about="Turns its prop. Speeding up two motors and slowing two is how a drone tilts, and turns.")
        wings = [box((4.4, 0.1, 0.8), (x + side * 2.3, 2.45, z)) for side in (-1, 1)]
        part(f"{corner} prop", _PALE, *wings, rod(0.4, 0.35, "y", (x, 2.45, z), 20),
             out=(spread[0], 7, spread[1]), off=(0, 1.2, 0), runs=spinning(x, z, way), on=f"{corner} motor",
             about="Pushes air down. Two turn one way and two the other, or the drone itself would spin.")
    return tuple(parts)
