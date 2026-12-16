"""How the engine's parts move as its crank turns: a four-stroke engine firing 1, 3, 4, 2.

Angles are in degrees of crank, 0 to 720, as four strokes take two turns. At 0 piston 1 is at the top and its
mixture is lit. Sizes are in cm, seen from the crankshaft's middle, as engine_model.py builds them.
"""

import numpy as np

from gesture_control.solids import Motion

THROWS = (1, -1, -1, 1)  # which way each crank pin points: 1 and 4 up as 2 and 3 are down
STROKE, ROD = 1.7, 6.2  # crank radius, rod length
CAM_Y, CAM_Z, CAM_BASE, CAM_LIFT = 14.4, 1.6, 0.62, 0.38  # the camshafts, and how far their lobes reach
_FIRES = (0, 540, 180, 360)  # when each cylinder's mixture is lit
_PEAK = {"intake": 470, "exhaust": 250}  # how long after that its valves are furthest open
STROKES = ("power", "exhaust", "intake", "compression")


def _pin(number, angle):
    """Where a crank pin is, in y and z."""
    at = np.radians(angle)
    return THROWS[number - 1] * STROKE * np.array((np.cos(at), np.sin(at)))


def _height(number, angle):
    """How high a piston's pin is: a rod's length from the crank pin, straight above the crank."""
    y, z = _pin(number, angle)
    return y + np.sqrt(ROD ** 2 - z ** 2)


def lobe(number, which):
    """The way a cam's lobe points at angle 0, in radians from up towards the viewer."""
    return np.radians(180 - (_FIRES[number - 1] + _PEAK[which]) / 2)


def lift(number, which, angle):
    """How far a cylinder's "intake" or "exhaust" valves are open."""
    off_peak = np.radians((angle - _FIRES[number - 1] - _PEAK[which]) / 2)
    return CAM_LIFT * max(float(np.cos(off_peak)), 0.0) ** 3


def stroke(number, angle):
    """(which of STROKES a cylinder is in, how far through it from 0 to 1)."""
    which, share = divmod(((angle - _FIRES[number - 1]) % 720) / 180, 1)
    return STROKES[int(which)], share


def turning(axis=(0.0, 0.0), ratio=1.0):
    return lambda angle: Motion(angle * ratio, (0.0, *axis))


def piston(number):
    return lambda angle: Motion(shift=(0.0, _height(number, angle) - _height(number, 0), 0.0))


def rod(number):
    """One end goes round with the crank pin, the other up and down with the piston."""
    start = _pin(number, 0)

    def at(angle):
        pin = _pin(number, angle)
        return Motion(-np.degrees(np.arcsin(pin[1] / ROD)), (0.0, *start), (0.0, *(pin - start)))
    return at


def valves(number, which):
    return lambda angle: Motion(shift=(0.0, -lift(number, which, angle), 0.0))


def firing(number):
    """What a cylinder is doing, and how hot it is: hottest as its mixture is lit."""
    def at(angle):
        name, share = stroke(number, angle)
        return name, 1 - share if name == "power" else 0.0
    return at
