"""The electronics bench's parts and their shapes: the breadboard, the parts box, and everything in the library.

Real sizes, drawn 4.7 times as large: holes 2.54 mm apart are PITCH cm apart. x goes along the columns, y across
them and z up from the board's face, which is at 0. A part is drawn from its first leg. What is not on the board lies on
the mat that the board stands on.
"""

import math
import re
from dataclasses import replace
from functools import lru_cache

import cv2
import numpy as np

from gesture_control.circuit_library import DRAWERS, MODULES, base_of, kind_of
from gesture_control.solids import Part, box, circle, join, lathe, prism, rod, slab

PITCH = 1.2
COLUMNS, ROWS = 30, "abcdefghij"
MM = PITCH / 2.54
BOARD = "breadboard"
WIDE, HIGH = 82.0 * MM, 55.0 * MM  # of the board
MAT = -8.5 * MM  # how far below the board's face the mat is
_ROPE, _ROUND = 25, 10  # rings along a wire, and points round each
# The long lines along the edges: (what it is called, pitches from the middle). Only every sixth hole is missing there.
RAILS = {"T+": ("plus rail", 8.5), "T-": ("minus rail", 7.5), "B+": ("lower plus rail", -7.5),
         "B-": ("lower minus rail", -8.5)}
_ROW_Y = {row: (i - 4.5 + (1 if i > 4 else -1)) * PITCH for i, row in enumerate(ROWS)}  # a chip sits over the gap
_ROW_Y.update({row: away * PITCH for row, (_, away) in RAILS.items()})


def hole_at(column, row):
    """Where a hole is on the board, (x, y)."""
    return (column - (COLUMNS + 1) / 2) * PITCH, _ROW_Y[row]


_RAILED = [column for column in range(1, COLUMNS + 1) if column % 6]
HOLES = {(column, row): hole_at(column, row) for column in range(1, COLUMNS + 1) for row in ROWS}
HOLES.update({(column, row): hole_at(column, row) for row in RAILS for column in _RAILED})


_RAIL_NAMES = {name: row for row, (name, _) in RAILS.items()}


def rail(name):
    """The holes of "plus rail" and the like, by their first one, or None."""
    return (1, _RAIL_NAMES[name]) if name in _RAIL_NAMES else None


def strip(hole):
    """The holes that are joined to this one, itself with them: five, or all of a rail."""
    column, row = hole
    if row in RAILS:
        return tuple((other, row) for other in _RAILED)
    return tuple((column, other) for other in (ROWS[:5] if row in ROWS[:5] else ROWS[5:]))


BODIES = {"battery", "supply", "motor", "meter", "servo",
          "distance sensor"}  # on the mat, with wires of their own to the board
_IN_LINE = {"led": (0, 1), "resistor": (0, 4), "switch": (0, 1, 2), "button": (0, 2), "dial": (0, 2, 4),
            "buzzer": (0, 3), "electrolytic": (0, 1), "capacitor": (0, 2), "light sensor": (0, 2),
            "temperature sensor": (0, 1),
            "diode": (0, 3), "inductor": (0, 3), "npn": (0, 1, 2), "pnp": (0, 1, 2), "nmos": (0, 1, 2),
            "regulator": (0, 1, 2), "connector": (0,)}
_IN_HOLES = {"relay": ((0, 0), (0, 3), (2, 0), (4, 0), (4, 3))}


@lru_cache(maxsize=None)
def _legs(base):
    device = kind_of(base).device
    if device.kind in _IN_LINE:
        at = [(x, 0) for x in _IN_LINE[device.kind]]
    elif device.kind == "module":
        at = [(x, 0) for x in range(len(device.ends))]
    elif device.kind in _IN_HOLES:
        at = _IN_HOLES[device.kind]
    else:  # two rows, numbered round from the lower left: a chip
        half, across = len(device.ends) // 2, 6 if device.kind in ("display", "arduino") else 3
        at = [(x, 0) for x in range(half)] + [(x, across) for x in reversed(range(half))]
    return {end: (x * PITCH, y * PITCH) for end, (x, y) in zip(device.ends, at)}


def legs(name):
    """{end: (x, y) from the first leg} of a part that goes in as one piece."""
    return _legs(base_of(name))


def loose(name):
    """Whether each end of it goes its own way: a wire, or what stays on the mat."""
    return kind_of(name).device.kind in BODIES | {"wire"}


_METAL, _INK, _BLACK = (0.80, 0.80, 0.78), (0.05, 0.05, 0.05), (0.10, 0.10, 0.11)
_DIGITS = ((0.03, 0.03, 0.04), (0.40, 0.18, 0.06), (0.78, 0.08, 0.06), (0.92, 0.40, 0.05), (0.95, 0.80, 0.1),
           (0.10, 0.45, 0.16), (0.10, 0.22, 0.70), (0.50, 0.2, 0.75), (0.45, 0.45, 0.45), (0.92, 0.92, 0.9))
STRIPES = "black", "brown", "red", "orange", "yellow", "green", "blue", "violet", "grey", "white"
_GOLD = (0.72, 0.54, 0.18)
PAINT = {
    "red": (0.86, 0.10, 0.08), "green": (0.12, 0.62, 0.22), "yellow": (0.93, 0.74, 0.08), "blue": (0.10, 0.30, 0.72),
    "white": (0.88, 0.88, 0.86), "orange": (0.90, 0.38, 0.06), "black": (0.07, 0.07, 0.08),
}
_LEADS = {"plus": PAINT["red"], "minus": PAINT["black"], "red probe": PAINT["red"], "black probe": PAINT["black"],
          "one end": PAINT["red"], "other end": PAINT["black"], "ground": (0.36, 0.20, 0.10), "signal": PAINT["orange"],
          "vcc": PAINT["red"], "trig": PAINT["yellow"], "echo": PAINT["green"]}


def stripes(ohms):
    """The numbers of a resistor's first three bands: two digits, and how many noughts."""
    power = len(str(int(round(ohms)))) - 2
    digits = round(ohms / 10**power)
    return digits // 10, digits % 10, power


BATTERY_AT = -27.6, 1.0  # the middle of its body, beside the board
BATTERY_TOP = MAT + 17.5 * MM
BATTERY_HALF = 13.3 * MM, 24.3 * MM
_PLACES = (-13.5, -20.5), (0.0, -20.5), (13.5, -20.5), (-27.0, -19.5), (-5.0, 20.5), (8.5, 20.5)  # on the mat
_OWN_PLACES = {"aa pack": ((-34.0, 27.5),), "usb power": ((28.0, 19.0),),
               "distance sensor": ((9.5, -20.5), (-14.0, -20.5), (2.0, 20.5))}
BODY_HALF = {"battery": BATTERY_HALF, "motor": (5.6, 3.6), "meter": (5.6, 3.6), "servo": (5.6, 3.6),
             "distance sensor": (22.5 * MM, 3.6), "aa pack": (15.5 * MM, 29.5 * MM), "usb power": (5.6, 3.6)}
BODY_TOP = {"battery": BATTERY_TOP, "motor": MAT + 4.0, "meter": MAT + 3.0, "servo": MAT + 22.0 * MM,
            "distance sensor": MAT + 12.0 * MM, "aa pack": MAT + 14.5 * MM, "usb power": MAT + 3.0}


def place_for(base, bodies):
    """Where on the mat there is room for another thing that stays there, the middle of its body, or None. `bodies`:
    {name: where the others are}."""
    others = [(at, BODY_HALF[base_of(name)]) for name, at in bodies.items()]
    half = BODY_HALF[base]
    return next((at for at in _OWN_PLACES.get(base, _PLACES)
                 if all(any(abs(at[i] - other[i]) >= half[i] + wide[i] for i in (0, 1)) for other, wide in others)),
                None)


def clips(base, at):
    """Where the wires of a thing on the mat come out of it, in the order of its ends."""
    (x, y), (wide, high), ends = at, BODY_HALF[base], len(kind_of(base).device.ends)
    if base == "battery":
        return (x + 3.0, y + 12.0, MAT + 8.5 * MM), (x - 3.0, y + 12.0, MAT + 8.5 * MM)
    if kind_of(base).device.kind == "supply":
        side = x + math.copysign(wide, -x)
        return tuple((side, y - high + away, MAT + 2.0) for away in (4.2, 2.4))
    return tuple((x + 2.5 * (2 * i / (ends - 1) - 1), y + math.copysign(high, -y), MAT + 2.0) for i in range(ends))


def rests(base, at):
    """Where on the mat the ends of its wires lie until they are plugged in."""
    starts = clips(base, at)
    if kind_of(base).device.kind == "supply":
        return tuple((x + math.copysign(3.6, -x), y, 0) for x, y, _ in starts)
    return tuple((starts[0][0] + 5.0 * i, y + math.copysign(2.2, -y), 0) for i, (_, y, _) in enumerate(starts))


def cable(start, end, high=None, flat=False):
    """The points of a wire's skin from one (x, y, z) to another, in an arch, or bent a little where it lies `flat`.
    Always as many, so it can be redrawn."""
    start, end = np.asarray(start, float), np.asarray(end, float)
    along = np.linspace(0, 1, _ROPE)[:, None]
    high = 1.0 + 0.16 * float(np.linalg.norm(end - start)) if high is None else high
    arch = np.array((0, 0.7, 0) if flat else (0, 0, high))
    path = start + (end - start) * along + arch * (4 * along * (1 - along)) ** (1.0 if flat else 0.6)
    way = np.gradient(path, axis=0)
    way /= np.maximum(np.linalg.norm(way, axis=1, keepdims=True), 1e-9)
    flat = (end - start)[:2]
    side = np.array((-flat[1], flat[0], 0.0)) / max(float(np.linalg.norm(flat)), 1e-9) if flat.any() else np.eye(3)[0]
    up = np.cross(way, side)
    round_ = np.arange(_ROUND) * 2 * np.pi / _ROUND
    rings = path[:, None] + 0.22 * (np.cos(round_)[None, :, None] * side + np.sin(round_)[None, :, None] * up[:, None])
    return np.vstack((rings.reshape(-1, 3), path[:1], path[-1:])), path


def _cable_triangles():
    i, j = np.divmod(np.arange((_ROPE - 1) * _ROUND), _ROUND)
    a, b = i * _ROUND + j, i * _ROUND + (j + 1) % _ROUND
    c, d, k = a + _ROUND, b + _ROUND, np.arange(_ROUND)
    first, last, end = _ROPE * _ROUND, _ROPE * _ROUND + 1, (_ROPE - 1) * _ROUND
    return np.vstack(
        (
            np.column_stack((a, c, d)),
            np.column_stack((a, d, b)),
            np.column_stack((np.full(_ROUND, first), k, (k + 1) % _ROUND)),
            np.column_stack((np.full(_ROUND, last), end + (k + 1) % _ROUND, end + k)),
        )
    )


def _write(picture, text, at, size, colour, weight=500):
    """Words printed with their middle at a place, in pixels."""
    font = cv2.FontFace("sans")
    wide = cv2.getTextSize((9999, 999), text, (0, 500), font, size, weight)[2]
    cv2.putText(picture, text, (round(at[0] - wide / 2), round(at[1] + size * 0.36)), colour, font, size, weight)


def _bench():
    """The table, and the cutting mat on it. Its squares are a real centimetre."""
    wide, high, fine = 230.0, 160.0, 13  # cm as drawn, and pixels for each
    w, h = round(wide * fine), round(high * fine)
    grain = np.random.default_rng(3)
    long = cv2.resize(grain.normal(0, 1, (h // 3, 14)).astype("f4"), (w, h), interpolation=cv2.INTER_CUBIC)
    short = cv2.resize(grain.normal(0, 1, (h, w // 60)).astype("f4"), (w, h), interpolation=cv2.INTER_LINEAR)
    picture = np.array((181, 146, 106), "f4") * (1 + 0.045 * long + 0.025 * short)[:, :, None]
    picture = np.clip(picture, 0, 255).astype(np.uint8)
    square = 10 * MM * fine
    half = round(8.6 * square), round(6.2 * square)
    x, y = round(w / 2 + 1.5 * fine), round(h / 2 + 3.0 * fine)
    left, top, right, low = x - half[0], y - half[1], x + half[0], y + half[1]
    cv2.rectangle(picture, (left, top), (right, low), (46, 78, 74), -1)
    speck = grain.normal(0, 2.2, (low - top, right - left, 1))
    picture[top:low, left:right] = np.clip(picture[top:low, left:right] + speck, 0, 255)
    inner = round(0.25 * square)
    for i in range(-8, 9):
        at = round(x + i * square)
        cv2.line(picture, (at, top + inner), (at, low - inner), (66, 99, 94), 1, cv2.LINE_AA)
    for i in range(-5, 6):
        at = round(y + i * square)
        cv2.line(picture, (left + inner, at), (right - inner, at), (66, 99, 94), 1, cv2.LINE_AA)
    cv2.rectangle(picture, (left + inner, top + inner), (right - inner, low - inner), (112, 142, 136), 2, cv2.LINE_AA)
    return Part("bench", *box((wide, high, 0.4), (0, 0, MAT - 0.2)), (0.7, 0.57, 0.42), metal=0.0, printed=picture)


def _board():
    thick, fine = 8.5 * MM, 36  # pixels for each cm as drawn
    face = np.full((round(HIGH * fine), round(WIDE * fine), 3), 236, np.uint8)
    face[:, :, 2] = 228
    grey = 120, 120, 116

    def on_face(x, y):
        return round((x + WIDE / 2) * fine), round((HIGH / 2 - y) * fine)

    for x, y in HOLES.values():  # each hole is a little funnel
        px, py = on_face(x, y)
        cv2.rectangle(face, (px - 12, py - 12), (px + 12, py + 12), (206, 205, 199), -1, cv2.LINE_AA)
    cv2.rectangle(face, on_face(-WIDE / 2, 0.7), on_face(WIDE / 2, -0.7), (204, 203, 197), -1)
    cv2.line(face, on_face(-WIDE / 2, 0.7), on_face(WIDE / 2, 0.7), (164, 163, 158), 3)
    ends = HOLES[1, "a"][0], HOLES[COLUMNS, "a"][0]
    for row in ROWS:
        for x in (ends[0] - 0.95, ends[1] + 0.95):
            _write(face, row, on_face(x, _ROW_Y[row]), 24, grey)
    for column in (1, *range(5, COLUMNS + 1, 5)):
        for side, row in ((-1, "a"), (1, "j")):
            _write(face, str(column), on_face(HOLES[column, row][0], _ROW_Y[row] + side * 0.95), 22, grey)
    for row in RAILS:
        paint, side = ((196, 40, 34) if "+" in row else (36, 60, 160)), (1 if "+" in row else -1)
        y = _ROW_Y[row] + side * 0.75
        cv2.line(face, on_face(ends[0], y), on_face(ends[1], y), paint, 4, cv2.LINE_AA)
        for x in (ends[0] - 0.95, ends[1] + 0.95):
            _write(face, "+" if "+" in row else "\u2212", on_face(x, _ROW_Y[row]), 34, paint)
    holes = join(*(box((0.42, 0.42, 0.05), (x, y, 0.0)) for x, y in HOLES.values()))
    return (
        Part(BOARD, *slab((WIDE, HIGH, thick), (0, 0, -thick / 2 - 0.05), 0.35), (0.92, 0.92, 0.89), about=ABOUT[BOARD],
             metal=0.0, printed=face),
        Part(f"{BOARD}/holes", *holes, _INK, metal=0.0),
    )


ABOUT = {
    BOARD: "Holes to build in without soldering. The five holes of a half column are joined inside, so two legs in the "
    "same five are connected. The long red and blue lines are each joined from end to end, to take the supply "
    "along. The "
    "gap down the middle joins nothing: chips sit across it.",
    "box": "Every part there is. Pinch one and take it out. What you drop in it goes back. Its drawers are opened by "
    "their names.",
}


def _strips():
    """The metal in the board, one for all the holes that are joined. Seen when the board is looked into."""
    for row in "af":
        for column in range(1, COLUMNS + 1):
            (x, low), (_, high) = HOLES[column, row], HOLES[strip((column, row))[-1]]
            yield Part(strip_name((column, row)), *box((0.62, high - low + 0.8, 0.06), (x, (low + high) / 2, -0.03)),
                       (0.72, 0.60, 0.36), metal=0.6)
    for row in RAILS:
        (left, y), (right, _) = HOLES[_RAILED[0], row], HOLES[_RAILED[-1], row]
        yield Part(strip_name((_RAILED[0], row)), *box((right - left + 0.8, 0.62, 0.06), (0, y, -0.03)),
                   (0.72, 0.60, 0.36), metal=0.6)


def strip_name(hole):
    """What is drawn for the holes that this is the first of."""
    return f"{BOARD}/strip {hole[0]}{hole[1]}"


# The shapes of what is in the library. Each is (a solid, its colour, how much it shines like metal) and so on.


def _made(name, *pieces, **more):
    """One part of several solids that each have a colour of their own."""
    tints = np.vstack([np.tile((*colour, metal), (len(solid[0]), 1)) for solid, colour, metal in pieces])
    return Part(name, *join(*(solid for solid, _, _ in pieces)), pieces[0][1], tints=tints, **more)


def _pins(*at, up=0.6, down=-1.2):
    return join(*(rod(0.11, up - down, "z", (x, y, (up + down) / 2), 8) for x, y in at)), _METAL, 0.9


def _standing(profile, middle, n=24):
    """A closed profile of (radius, height) turned about a line that stands up."""
    v, t = lathe(profile, (0, 0, 0), n)
    return v[:, [2, 0, 1]] + (*middle, 0), t


def _can(radius, low, high, middle, n=24):
    return _standing([(0, low), (radius, low), (radius, high), (0, high)], middle, n)


def _battery(name, kind):
    wide, high, deep = 26.5 * MM, 48.5 * MM, 17.5 * MM
    fine = 30
    face = np.full((round(high * fine), round(wide * fine), 3), 30, np.uint8)
    h, w = face.shape[:2]
    pale = 214, 210, 204
    face[: round(0.27 * h)] = (190, 112, 58)
    _write(face, "9 V", (w / 2, 0.145 * h), 92, (250, 246, 240), 700)
    _write(face, "+", (0.74 * w, 0.335 * h), 60, pale)
    _write(face, "\u2212", (0.26 * w, 0.335 * h), 60, pale)
    _write(face, "OFF", (0.16 * w, h / 2 + 2.0 * fine), 34, pale)
    _write(face, "ON", (0.85 * w, h / 2 + 2.0 * fine), 34, pale)
    return (
        Part(name, *slab((wide, high, deep), (0, 0, MAT + deep / 2), 0.9), (0.12, 0.12, 0.12), metal=0.1, printed=face),
        _made(f"{name}/clips", *((rod(0.75, 0.9, "y", (x, y - 0.5, z), 16), _METAL, 0.9)
                                 for x, y, z in clips("battery", (0, 0))),
              (box((4.4, 2.0, 0.1), (0, -2.0, BATTERY_TOP + 0.02)), _INK, 0.0)),
        Part(f"{name}/slider", *box((1.9, 1.6, 0.8), (0, -2.0, BATTERY_TOP + 0.45)), (0.74, 0.74, 0.72), metal=0.0),
    )


def _led(name, kind):
    """Its first leg, the long one, is at 0. The rim is flat on the side of the short leg, as on a real one."""
    middle = PITCH / 2
    wide, rim = 2.5 * MM, 2.9 * MM
    angles = np.linspace(0, np.pi / 2, 8)
    dome = [(0, 1.0), (wide, 1.0), (wide, 1.0 + 6.1 * MM),
            *((wide * np.cos(a), 1.0 + 6.1 * MM + wide * np.sin(a)) for a in angles[1:-1]), (0, 1.0 + 8.6 * MM)]
    base, u = _standing([(0, 0.75), (rim, 0.75), (rim, 1.2), (0, 1.2)], (0, 0))
    base[:, 0] = np.minimum(base[:, 0], wide) + middle
    paint = PAINT[name.split()[0]]
    pins = join(
        rod(0.11, 5.0, "z", (0, 0, -1.2), 10),  # the long one
        rod(0.11, 3.8, "z", (PITCH, 0, -0.6), 10),
        box((0.55, 0.3, 0.9), (0.28, 0, 2.2)),
        box((0.2, 0.3, 1.2), (PITCH - 0.3, 0, 2.0)),
    )
    return (
        Part(name, *_standing(dome, (middle, 0)), paint, shell=True),
        _made(f"{name}/rim", ((base, u), tuple(0.5 * c for c in paint), 0.1), (pins, _METAL, 0.9)),
    )


def _axial(name, far, half, thick, body, bands, metal=0.0, bone=False):
    """A body on a wire that is bent down at both ends. `bands`: (where along it, colour)."""
    high, low, middle = max(0.75, thick + 0.1), -1.2, far / 2
    pieces = [(rod(thick, 2 * half, "x", (middle, 0, high), 20), body, metal)]
    if bone:
        pieces += [(rod(thick * 1.14, 0.7, "x", (middle + side * (half - 0.35), 0, high), 20), body, metal)
                   for side in (-1, 1)]
    pieces += [(rod(thick * 1.2, 0.26, "x", (middle + x, 0, high), 20), colour, 0.1) for x, colour in bands]
    pieces.append((join(*(rod(0.11, high - low, "z", (x, 0, (high + low) / 2), 8) for x in (0, far)),
                        rod(0.11, far + 0.2, "x", (middle, 0, high), 8)), _METAL, 0.9))
    return (_made(name, *pieces),)


def _resistor(name, kind):
    one, two, noughts = stripes(kind.device.value)
    colours = (_DIGITS[one], _DIGITS[two], _DIGITS[noughts] if noughts >= 0 else _GOLD, _GOLD)
    return _axial(name, 4 * PITCH, 3.15 * MM, 1.15 * MM, (0.78, 0.66, 0.48), list(zip((-1.1, -0.5, 0.0, 1.1), colours)),
                  bone=True)


def _diode(name, kind):
    if "power" in name:
        return _axial(name, 3 * PITCH, 2.6 * MM, 1.35 * MM, _BLACK, [(0.85, (0.75, 0.75, 0.75))])
    return _axial(name, 3 * PITCH, 2.0 * MM, 0.95 * MM, (0.75, 0.36, 0.16), [(0.6, _BLACK)], 0.3)


def _coil(name, kind):
    return _axial(name, 3 * PITCH, 3.3 * MM, 1.6 * MM, (0.20, 0.42, 0.24),
                  [(-0.8, _DIGITS[1]), (-0.2, _DIGITS[0]), (0.4, _DIGITS[3])])


def _button(name, kind):
    x = PITCH
    return (
        _made(name, (slab((6 * MM, 6 * MM, 1.5), (x, 0, 0.95), 0.2), (0.12, 0.12, 0.13), 0.1),
              (box((5.4 * MM, 5.4 * MM, 0.12), (x, 0, 1.74)), _METAL, 0.8), _pins((0, 0), (2 * PITCH, 0))),
        Part(f"{name}/cap", *_can(1.7 * MM, 1.7, 2.6, (x, 0)), (0.72, 0.12, 0.10), metal=0.0),
    )


def _switch(name, kind):
    return (
        _made(name, (box((8.6 * MM, 4.4 * MM, 4.3 * MM), (PITCH, 0, 0.5 + 2.15 * MM)), (0.14, 0.14, 0.15), 0.1),
              _pins(*((i * PITCH, 0) for i in range(3)))),
        Part(f"{name}/slider", *box((0.8, 0.9, 1.2), (PITCH, 0, 0.5 + 4.3 * MM + 0.5)), (0.80, 0.80, 0.78), metal=0.0),
    )


def _dial(name, kind):
    x = 2 * PITCH
    grip = circle(2.0, 48) * np.where(np.arange(48) % 4 < 2, 1.0, 0.94)[:, None]
    return (
        _made(name, (slab((11 * MM, 9 * MM, 1.5), (x, 0.6, 1.0), 0.3), (0.16, 0.32, 0.50), 0.1),
              _pins((0, 0), (x, 0), (2 * x, 0))),
        _made(f"{name}/knob", (prism(grip, 2.6, (0, 0, 3.1)), (0.13, 0.13, 0.14), 0.1),
              (box((0.24, 1.7, 0.1), (0, 1.0, 4.42)), (0.95, 0.95, 0.92), 0.0)),
    )


DIAL_AT = 2 * PITCH, 0.6, 0.0  # the middle of its knob, from its first leg


def _buzzer(name, kind):
    middle = 1.5 * PITCH, 0.0
    return (_made(name, (_can(6 * MM, 0.5, 0.5 + 9 * MM, middle, 32), _BLACK, 0.1),
                  (_can(1.1 * MM, 0.5 + 9 * MM, 0.56 + 9 * MM, middle), (0.01, 0.01, 0.01), 0.0),
                  (box((0.9, 0.22, 0.05), (0.2, 0, 0.53 + 9 * MM)), (0.8, 0.8, 0.78), 0.0),
                  (box((0.22, 0.9, 0.05), (0.2, 0, 0.53 + 9 * MM)), (0.8, 0.8, 0.78), 0.0),
                  _pins((0, 0), (3 * PITCH, 0))),)


def _motor(name, kind):
    z, r = MAT + 4.7 * MM * 1.5, 7.5 * MM
    vanes = join(*(turned_vane(angle, r) for angle in np.arange(3) * 2 * np.pi / 3))
    return (
        _made(name, (rod(r, 18 * MM, "x", (-0.8, 0, z), 32), (0.72, 0.73, 0.74), 0.8),
              (rod(r * 0.97, 2.0 * MM, "x", (-0.8 - 10 * MM, 0, z), 32), (0.90, 0.90, 0.86), 0.0),
              (rod(0.22, 2.6, "x", (4.6, 0, z), 12), _METAL, 0.9)),
        _made(f"{name}/fan", (rod(0.75, 1.0, "x", (0, 0, 0), 20), (0.90, 0.46, 0.08), 0.0),
              (vanes, (0.90, 0.46, 0.08), 0.0)),
    )


MOTOR_SHAFT = 5.0, 0.0, MAT + 4.7 * MM * 1.5  # where its fan turns about x, from the middle of its body


def turned_vane(angle, reach):
    """One blade of a fan that turns about x."""
    v, t = box((0.16, reach * 1.05, 1.5), (0, reach * 0.62, 0))
    pitch = np.radians(28)
    v = np.column_stack((v[:, 0] * np.cos(pitch) + v[:, 2] * np.sin(pitch), v[:, 1],
                         v[:, 2] * np.cos(pitch) - v[:, 0] * np.sin(pitch)))
    c, s = np.cos(angle), np.sin(angle)
    return np.column_stack((v[:, 0], v[:, 1] * c - v[:, 2] * s, v[:, 1] * s + v[:, 2] * c)), t


SERVO_SHAFT = 2.6, 0.0, MAT + 27.0 * MM  # where its arm turns about z


def _servo(name, kind):
    """As the small blue ones are: two ears to screw it down by, and an arm on its shaft."""
    blue, pale, (x, y, top) = (0.08, 0.24, 0.62), (0.90, 0.90, 0.88), SERVO_SHAFT
    arm = join(slab((2.2, 7.6, 0.6), (0, 2.8, 0.5), 1.0), rod(1.35, 1.2, "z", (0, 0, 0.2), 24))
    return (
        _made(name, (slab((22.5 * MM, 12.2 * MM, 22.0 * MM), (0, 0, MAT + 11.0 * MM), 0.2), blue, 0.1),
              (slab((11.0, 12.2 * MM, 1.1), (0, 0, MAT + 16.5 * MM), 0.2), blue, 0.1),
              (_can(5.6 * MM, MAT + 22.0 * MM, MAT + 25.5 * MM, (x, y), 28), blue, 0.1),
              (_can(2.4 * MM, MAT + 25.5 * MM, top, (x, y), 18), pale, 0.0)),
        _made(f"{name}/horn", (arm, pale, 0.0), (rod(0.4, 0.1, "z", (0, 0, 0.86), 12), _METAL, 0.9),
              (rod(0.22, 0.05, "z", (0, 5.6, 0.82), 10), _INK, 0.0)),
    )


def _aa_pack(name, kind):
    """Two cells and two under them, in their holder."""
    wide, high = (2 * half for half in BODY_HALF["aa pack"])
    cells = []
    for way in (1, -1):
        x, z = way * 7.4 * MM, MAT + 9.0 * MM
        cells += [(rod(7.0 * MM, 34.0 * MM, "y", (x, -7.5 * MM * way, z), 28), (0.10, 0.10, 0.11), 0.4),
                  (rod(7.0 * MM, 15.0 * MM, "y", (x, 17.0 * MM * way, z), 28), (0.78, 0.50, 0.22), 0.7),
                  (rod(2.6 * MM, 1.6 * MM, "y", (x, 25.3 * MM * way, z), 16), _METAL, 0.9)]
    walls = [box((0.5, high, 11.0 * MM), (side * (wide / 2 - 0.25), 0, MAT + 5.5 * MM)) for side in (-1, 1)]
    walls += [box((wide, 0.8, 13.0 * MM), (0, side * (high / 2 - 0.4), MAT + 6.5 * MM)) for side in (-1, 1)]
    return (_made(name, (join(box((wide, high, 1.0), (0, 0, MAT + 0.5)), *walls), _BLACK, 0.0), *cells),)


def _usb_power(name, kind):
    """A plug of a phone's charger, with two leads out of it."""
    return (_made(name, (slab((8.4, 6.6, 3.0), (1.2, 0, MAT + 1.5), 0.6), (0.90, 0.90, 0.88), 0.0),
                  (slab((2.8, 5.4, 2.0), (-4.0, 0, MAT + 1.5), 0.2), _METAL, 0.9),
                  (box((2.4, 2.0, 0.06), (1.6, 0, MAT + 3.02)), (0.16, 0.42, 0.76), 0.0)),)


def _supply(name, kind):
    return (_aa_pack if base_of(name) == "aa pack" else _usb_power)(name, kind)


def _distance_sensor(name, kind):
    """A small blue board that stands on the mat, its two round eyes to him: one calls and one listens."""
    up, back = MAT + 11.0 * MM, 2.8
    eyes = [side * 13.0 * MM for side in (-1, 1)]
    return (_made(name, (box((45.0 * MM, 1.6 * MM, 20.0 * MM), (0, back, up)), (0.06, 0.28, 0.60), 0.1),
                  (join(*(rod(8.0 * MM, 12.0 * MM, "y", (x, back - 6.8 * MM, up), 32) for x in eyes)), _METAL, 0.9),
                  (join(*(rod(6.6 * MM, 0.1, "y", (x, back - 12.85 * MM, up), 28) for x in eyes)),
                   (0.16, 0.16, 0.17), 0.3),
                  (box((10.0 * MM, 3.4 * MM, 3.6 * MM), (0, back - 2.4 * MM, up + 6.0 * MM)), _METAL, 0.8),
                  (box((4 * PITCH, 1.0, 1.2), (0, back + 0.6, MAT + 2.0)), _BLACK, 0.1)),)


def _meter(name, kind):
    wide, high = BODY_HALF["meter"]
    return (_made(name, (slab((2 * wide, 2 * high, 3.0), (0, 0, MAT + 1.5), 0.5), (0.86, 0.66, 0.10), 0.0),
                  (slab((2 * wide - 1.4, 3.6, 0.1), (0, 0.9, MAT + 3.0), 0.2), (0.66, 0.72, 0.62), 0.0)),)


METER_FACE = 0.0, 0.9, MAT + 3.06  # the middle of its window, from the middle of its body


def _electrolytic(name, kind):
    share = np.clip(np.log10(kind.device.value / 1e-6) / 3, 0, 1)  # the more it holds the larger it is
    radius, high = (2.5 + 2.5 * share) * MM, (9 + 7 * share) * MM
    x, stripe = PITCH / 2, _can(radius * 1.01, 0.7, 0.6 + high * 0.97, (PITCH / 2, 0), 32)
    keep = (stripe[0][stripe[1]][:, :, 0] > x + radius * 0.72).all(1)  # down the side of its minus
    return (_made(name, (_can(radius, 0.6, 0.6 + high, (x, 0), 32), (0.10, 0.13, 0.24), 0.1),
                  ((stripe[0], stripe[1][keep]), (0.78, 0.80, 0.82), 0.1),
                  (_can(radius * 0.8, 0.6 + high, 0.64 + high, (x, 0), 24), _METAL, 0.7),
                  (join(rod(0.11, 4.0, "z", (0, 0, -1.2), 8), rod(0.11, 3.2, "z", (PITCH, 0, -0.8), 8)), _METAL, 0.9)),)


def _disc(middle, radius, thick, z):
    """A flat round thing that stands on its edge, facing y."""
    return rod(radius, thick, "y", (middle, 0, z), 24)


def _capacitor(name, kind):
    return (_made(name, (_disc(PITCH, 2.5 * MM, 0.7, 1.7), (0.80, 0.44, 0.14), 0.0),
                  _pins((0, 0), (2 * PITCH, 0), up=0.9, down=-2.0),
                  (rod(0.11, 2 * PITCH + 0.2, "x", (PITCH, 0, 0.9), 8), _METAL, 0.9)),)


def _light_sensor(name, kind):
    x, r, top = PITCH, 2.5 * MM, 1.9
    track = [(box((2 * np.sqrt(max(r * r - y * y, 0.1)) * 0.72, 0.12, 0.05), (x, y, top)), (0.72, 0.18, 0.10), 0.0)
             for y in np.linspace(-0.75, 0.75, 5)]
    return (_made(name, (_can(r, 1.0, top, (x, 0)), (0.86, 0.80, 0.66), 0.1), *track,
                  _pins((0, 0), (2 * PITCH, 0), up=1.0, down=-2.4)),)


def _temperature_sensor(name, kind):
    ball = [(0.75 * np.sin(a), 1.9 - 0.85 * np.cos(a)) for a in np.linspace(0, np.pi, 9)]
    return (_made(name, (_standing([(max(r, 0.0), z) for r, z in ball], (PITCH / 2, 0)), (0.08, 0.08, 0.09), 0.1),
                  _pins((0.15, 0), (PITCH - 0.15, 0), up=1.5, down=-2.4)),)


def _transistor(name, kind):
    """Flat on the side that has its name, towards the viewer when it stands."""
    r, at = 2.4 * MM, np.linspace(-0.25 * np.pi, 1.25 * np.pi, 18)
    outline = np.column_stack((np.cos(at), np.sin(at))) * r
    return (_made(name, (prism(outline, 4.6 * MM, (PITCH, 0, 0.8 + 2.3 * MM)), _BLACK, 0.1),
                  _pins(*((i * PITCH, 0) for i in range(3)), up=0.9, down=-2.6)),)


def _tabbed(name, kind):
    """A power part, with the metal tab that takes its heat away."""
    x = PITCH
    return (_made(name, (box((10 * MM, 4.4 * MM, 9 * MM), (x, 0, 1.2 + 4.5 * MM)), _BLACK, 0.1),
                  (box((10 * MM, 1.3 * MM, 6.4 * MM), (x, 1.5 * MM, 1.2 + 12.2 * MM)), _METAL, 0.9),
                  (rod(1.8 * MM, 1.36 * MM, "y", (x, 1.5 * MM, 1.2 + 12.4 * MM), 20), (0.3, 0.3, 0.3), 0.3),
                  _pins(*((i * PITCH, 0) for i in range(3)), up=1.3, down=-2.4)),)


def _relay(name, kind):
    return (_made(name, (slab((6 * PITCH, 4.3 * PITCH, 4.6), (2 * PITCH, 1.5 * PITCH, 2.8), 0.2),
                         (0.12, 0.30, 0.60), 0.1),
                  (box((4.4, 0.2, 0.05), (2 * PITCH, 1.5 * PITCH, 5.12)), (0.8, 0.8, 0.8), 0.0),
                  _pins(*((x, y) for x, y in _legs(name).values()))),)


def _chip(name, kind):
    half = len(kind.device.ends) // 2
    wide, high = (half * 2.54 - 0.4) * MM, 6.4 * MM
    middle = (half - 1) / 2 * PITCH, 1.5 * PITCH
    fine = 44
    face = np.full((round(high * fine), round(wide * fine), 3), 34, np.uint8)
    h, w = face.shape[:2]
    cv2.circle(face, (0, h // 2), round(0.4 * fine), (12, 12, 12), -1, cv2.LINE_AA)
    cv2.circle(face, (round(0.5 * fine), h - round(0.5 * fine)), round(0.16 * fine), (90, 90, 88), -1, cv2.LINE_AA)
    _write(face, kind.real, (w / 2 + 6, h * 0.36), 38, (206, 206, 200))
    _write(face, name.removesuffix(" chip"), (w / 2 + 6, h * 0.70), 30, (160, 160, 156))
    arms = [box((0.5, 0.9, 0.14), (x, y + (0.35 if y == 0 else -0.35), 0.75)) for x, y in _legs(name).values()]
    return (
        Part(name, *slab((wide, high, 3.3 * MM), (*middle, 0.45 + 1.65 * MM), 0.1), _BLACK, metal=0.1, printed=face),
        _made(f"{name}/legs", (join(*arms), _METAL, 0.8), _pins(*_legs(name).values(), up=0.8, down=-0.8)),
    )


_BARS = {"a": (0, 1, 0), "b": (1, 0.5, 1), "c": (1, -0.5, 1), "d": (0, -1, 0), "e": (-1, -0.5, 1), "f": (-1, 0.5, 1),
         "g": (0, 0, 0)}


def _display(name, kind):
    x, y, top = 2 * PITCH, 3 * PITCH, 0.4 + 8 * MM
    wide, high = 12.6 * MM, 19 * MM
    bars = [Part(f"{name}/{bar}", *slab((0.55, 2.5, 0.06) if up else (2.5, 0.55, 0.06),
                                        (x + 1.55 * side, y + 2.9 * rise, top + 0.02), 0.2),
                                   (0.32, 0.29, 0.28), metal=0.0)
            for bar, (side, rise, up) in _BARS.items()]
    return (
        _made(name, (box((wide, high, 8 * MM), (x, y, 0.4 + 4 * MM)), (0.10, 0.10, 0.11), 0.1),
              (rod(0.3, 0.06, "z", (x + 2.3, y - 3.1, top + 0.02), 14), (0.32, 0.29, 0.28), 0.0),
              _pins(*_legs(name).values(), up=0.5, down=-0.8)),
        *bars,
    )


def _connector(name, kind):
    return (_made(name, (box((2.3 * MM, 2.3 * MM, 2.5 * MM), (0, 0, 0.35 + 1.25 * MM)), _BLACK, 0.1),
                  _pins((0, 0), up=0.35 + 8 * MM)),)


def _arduino(name, kind):
    """Its socket is at the end with D13, its small lights by the other."""
    wide, high, fine = 43.2 * MM, 17.8 * MM, 44
    middle_, top = (7 * PITCH, 3 * PITCH), 1.5
    face = np.empty((round(high * fine), round(wide * fine), 3), np.uint8)
    face[:] = 16, 84, 122

    def on_face(x, y):
        return round((x - middle_[0] + wide / 2) * fine), round((middle_[1] + high / 2 - y) * fine)

    short = {"ground": "GND", "ground 2": "GND", "reset": "RST", "reset 2": "RST", "aref": "REF"}
    for pin, (x, y) in _legs(name).items():
        cv2.circle(face, on_face(x, y), round(0.34 * fine), (206, 170, 92), -1, cv2.LINE_AA)
        _write(face, short.get(pin, pin.upper()), on_face(x, y + (0.72 if y == 0 else -0.72)), 22, (240, 244, 246), 600)
    _write(face, "ARDUINO NANO", on_face(3.1 * PITCH, 3 * PITCH), 25, (240, 244, 246), 600)
    _write(face, "L", on_face(11.6 * PITCH, 3.75 * PITCH), 20, (240, 244, 246), 600)
    return (
        Part(name, *slab((wide, high, 0.75), (*middle_, top - 0.375), 0.1), (0.06, 0.33, 0.48), metal=0.1,
             printed=face),
        _made(f"{name}/pins", _pins(*_legs(name).values(), up=top + 0.1, down=-1.2),
              (box((7 * MM, 7 * MM, 1.0 * MM), (7.2 * PITCH, 3 * PITCH, top + 0.5 * MM)), _BLACK, 0.1),
              (slab((9.2 * MM, 7.7 * MM, 3.9 * MM), (13.9 * PITCH, 3 * PITCH, top + 1.95 * MM), 0.1), _METAL, 0.9),
              (slab((3.4 * MM, 3.4 * MM, 1.6 * MM), (9.9 * PITCH, 3 * PITCH, top + 0.8 * MM), 0.1), _METAL, 0.8),
              (_can(0.8 * MM, top, top + 2.2 * MM, (9.9 * PITCH, 3 * PITCH)), (0.9, 0.9, 0.88), 0.0)),
        Part(f"{name}/light", *box((0.62, 0.4, 0.3), (11.6 * PITCH, 3.1 * PITCH, top + 0.15)), (0.80, 0.72, 0.55),
             metal=0.0),
    )


_DEEP, _CARD_Z = 6.0, 1.5  # of a module's board: holes from front to back, and how high it stands
_CARD, _COPPER, _SILK = (0.05, 0.26, 0.17), (44, 112, 70), (226, 236, 228)


def module_size(name):
    """Where the board of a module is, from its first pin: left, low, right, high."""
    pins = len(kind_of(name).device.ends)
    wide, middle_ = max(pins, 9) * PITCH, (pins - 1) / 2 * PITCH
    return middle_ - wide / 2, (0.5 - _DEEP) * PITCH, middle_ + wide / 2, 0.5 * PITCH


def lamp_name(name):
    """What is drawn of a light: "red led", or for one inside a module "blinker/lamp red led"."""
    inner, _, owner = name.rpartition(" in ")
    return f"{owner}/lamp {inner}" if inner else name


def _module(name, kind):
    """A small green board with its pins at the back edge, and what is in it as it was laid out, only smaller."""
    left, low, right, high = module_size(name)
    fine, module, pins = 40, kind.inside, kind.device.ends
    face = np.empty((round((high - low) * fine), round((right - left) * fine), 3), np.uint8)
    face[:] = [round(255 * c) for c in _CARD]

    def on_face(x, y):
        return round((x - left) * fine), round((high - y) * fine)

    devices, _ = module.parts()
    at = {key: spot for key, spot in module.layout["spots"].items() if any(key[0] == d.name for d in devices)}
    ends = np.array([HOLES[hole] for (device, _), hole in module.layout["holes"].items()
                     if any(device == d.name for d in devices if d.kind != "wire")])
    for device in devices:
        if device.kind == "module":  # its board stands out beside its pins
            x, y, quarter = at[device.name, None]
            box_, way = module_size(device.name), 1 if quarter % 4 == 0 else -1
            ends = np.vstack((ends, (x + way * box_[0], y + way * box_[1]), (x + way * box_[2], y + way * box_[3])))
    first, last = ends.min(0) - 1.2, ends.max(0) + 1.2
    space = np.array((right - left - 0.8, high - low - 3.9))
    size = min(*(space / (last - first)), 0.8)
    centre, onto = (first + last) / 2, np.array(((left + right) / 2, (low + high) / 2 - 0.25))
    pieces, lamps = [], []
    for device in devices:
        if device.kind == "wire":
            if all((device.name, end) in at for end in device.ends):
                way = [on_face(*(np.clip((np.array(at[device.name, end][:2]) - centre) * size, -space / 2, space / 2)
                                 + onto)) for end in device.ends]
                cv2.line(face, *way, _COPPER, 6, cv2.LINE_AA)
            continue
        x, y, quarter = at[device.name, None]
        angle = np.radians(90 * quarter)
        turn = np.array(((np.cos(angle), -np.sin(angle), 0), (np.sin(angle), np.cos(angle), 0), (0, 0, 1)))
        base = base_of(device.name)
        for part in _shape(base):
            own = part.vertices + _OWN_PLACE.get(part.name[len(base):], (0, 0, 0))
            points = own @ turn.T * size
            points[:, 2] = np.maximum(points[:, 2], 0.0) + _CARD_Z + 0.1
            points[:, :2] += (np.array((x, y)) - centre) * size + onto
            sub = part.name[len(base):]
            if part.shell or sub[1:] in _BARS and device.kind == "display" or "/lamp " in sub:
                inner, _, bar = sub.removeprefix("/lamp ").partition("/") if "/lamp " in sub else ("", "", sub[1:])
                lit = f"{inner} in {device.name}" if inner else device.name
                lamps.append(replace(part, name=f"{name}/lamp {lit}" + (f"/{bar}" if bar else ""), vertices=points))
            else:
                tints = part.tints if part.tints is not None else np.tile((*part.colour, part.metal), (len(points), 1))
                pieces.append((points, part.triangles, tints))
    for i, pin in enumerate(pins):
        _write(face, pin if len(pin) < 8 else str(i + 1), on_face(i * PITCH, -0.75), 19 if len(pin) < 5 else 14,
               _SILK, 600)
        cv2.circle(face, on_face(i * PITCH, 0), round(0.3 * fine), (196, 160, 84), -1, cv2.LINE_AA)
    _write(face, name, on_face((left + right) / 2, low + 0.65), 38, _SILK, 600)
    middle_ = (left + right) / 2, (low + high) / 2, _CARD_Z
    return (
        Part(name, *slab((right - left, high - low, 0.25), middle_, 0.25), _CARD, metal=0.1, printed=face),
        _made(f"{name}/pins", _pins(*((i * PITCH, 0) for i in range(len(pins))), up=_CARD_Z + 0.25)),
        *((Part(f"{name}/parts", *join(*((points, triangles) for points, triangles, _ in pieces)), _CARD,
                tints=np.vstack([tints for *_, tints in pieces])),) if pieces else ()),
        *lamps,
    )


_SHAPES = {"battery": _battery, "led": _led, "resistor": _resistor, "diode": _diode, "inductor": _coil,
           "button": _button, "switch": _switch, "dial": _dial, "buzzer": _buzzer, "motor": _motor, "meter": _meter,
           "electrolytic": _electrolytic, "capacitor": _capacitor, "light sensor": _light_sensor,
           "temperature sensor": _temperature_sensor, "npn": _transistor, "pnp": _transistor, "nmos": _tabbed,
           "regulator": _tabbed, "relay": _relay, "display": _display, "arduino": _arduino,
           "connector": _connector, "module": _module, "servo": _servo, "supply": _supply,
           "distance sensor": _distance_sensor}
_ON_ITS_SIDE = {"led", "resistor", "diode", "inductor", "electrolytic", "capacitor", "light sensor",
                "temperature sensor", "npn", "pnp", "nmos", "regulator"}


@lru_cache(maxsize=None)
def _shape(base):
    """The parts that a thing is drawn of, by its kind's name."""
    kind = kind_of(base)
    if kind.device.kind != "wire":
        return _SHAPES.get(kind.device.kind, _chip)(base, kind)
    return ()


_ROD = rod(0.11, 1.1, "z", (0, 0, 0.45), 10)
_CABLE = _cable_triangles()


@lru_cache(maxsize=512)
def shape(name):
    """What is drawn of a device, "red led 2", "red led 2/rim". Those of one kind share their points; a wire has its
    own, for it is redrawn as it moves."""
    base, device = base_of(name), kind_of(name).device
    made = [replace(part, name=name + part.name[len(base):]) for part in _shape(base)]
    if device.kind == "wire":
        cables = [(name, PAINT[name.split()[0]], ("start", "finish"))]
    elif device.kind in BODIES:
        cables = [(f"{name}/{end}", _LEADS[end], ("finish",)) for end in device.ends]
    else:
        return tuple(made)
    for cabled, paint, tips in cables:
        made.append(Part(cabled, cable((0, 0, 0), (5, 0, 0))[0], _CABLE, paint, metal=0.0))
        made += [Part(f"{cabled}/{tip}", *_ROD, _METAL, metal=0.9) for tip in tips]  # the bare metal
    return tuple(made)


@lru_cache(maxsize=None)
def lies(base):
    """How a thing lies on the mat: (whether on its side, how high its first leg is, how far its body is from that)."""
    kind = kind_of(base).device.kind
    if kind in BODIES | {"wire"}:
        return False, MAT + 0.25, 0.0
    if kind == "module":
        return False, MAT + 1.2, 0.0
    points = np.vstack([part.vertices for part in _shape(base)])
    if kind not in _ON_ITS_SIDE:
        return False, MAT - points[:, 2].min(), 0.0
    return True, MAT + points[:, 1].max(), float(points[points[:, 2] > 0.3, 2].mean())


def middle(name):
    """The middle of a thing as it stands, (x, y) from its first leg."""
    at = np.array(list(legs(name).values()))
    return (at.min(0) + at.max(0)) / 2


# The parts box, at the right of the board.
BOX_AT, BOX_WIDE, BOX_HIGH = (31.5, -4.5), 19.0, 35.0
_LABELS = {"light sensor": "light", "temperature sensor": "warmth", "npn transistor": "NPN", "pnp transistor": "PNP",
           "timer chip": "555 timer", "number display": "display", "flip flop chip": "flip flop", "mosfet": "MOSFET",
           "yellow wire": "wire", "distance sensor": "distance", "aa pack": "4 x AA", "usb power": "5 V USB"}
_CELLS, _TABS, _TAB_HIGH = (3, 4), 3, 2.0  # compartments across and down; rows of the drawers' names


def label(name):
    """A short name, to print beside a thing."""
    base = _LABELS.get(base_of(name), base_of(name))
    base = re.sub(r"(\d)m resistor", r"\1M", base)
    for long, short in ((" resistor", ""), (" capacitor", ""), (" chip", ""), (" uf", " \u00b5F"), (" nf", " nF"),
                        (" led", " LED"), ("ohm", "\u03a9")):
        base = base.replace(long, short)
    return base + name[len(base_of(name)):]


def tab_at(i):
    """Where the name of a drawer is on the box: left, low, right, high."""
    wide = (BOX_WIDE - 1.0) / 3
    left, high = BOX_AT[0] - BOX_WIDE / 2 + 0.5 + (i % 3) * wide, BOX_AT[1] + BOX_HIGH / 2 - 0.4 - (i // 3) * _TAB_HIGH
    return left, high - _TAB_HIGH, left + wide, high


def cell_at(i):
    """Where a compartment is: left, low, right, high."""
    across, down = _CELLS
    wide, high = (BOX_WIDE - 1.0) / across, (BOX_HIGH - 1.0 - _TABS * _TAB_HIGH) / down
    left, top = BOX_AT[0] - BOX_WIDE / 2 + 0.5 + (i % across) * wide, BOX_AT[1] + BOX_HIGH / 2 - 0.6 - _TABS * _TAB_HIGH
    return left, top - (i // across + 1) * high, left + wide, top - i // across * high


def in_box(x, y):
    return abs(x - BOX_AT[0]) < BOX_WIDE / 2 and abs(y - BOX_AT[1]) < BOX_HIGH / 2


def drawers(page=0):
    """DRAWERS, and the storage: what he has built, so many to a page."""
    each = _CELLS[0] * _CELLS[1]
    return *DRAWERS, ("Storage", tuple(MODULES)[page * each:(page + 1) * each])


def forget():
    """What is in storage has changed: the shapes are made anew."""
    for kept in (_legs, _shape, shape, lies, box_parts, sample_places):
        kept.cache_clear()


def sample_name(drawer, kind):
    """What is drawn of a kind in its compartment."""
    return f"box {drawer}:{kind}"


@lru_cache(maxsize=None)
def box_parts(page=0):
    """The box with each of its drawers open, and what lies in them."""
    fine, made = 30, []
    for drawer, (_, kinds) in enumerate(drawers(page)):
        face = np.full((round(BOX_HIGH * fine), round(BOX_WIDE * fine), 3), 0, np.uint8)
        face[:] = 208, 207, 202

        def on_face(x, y):
            return round((x - BOX_AT[0] + BOX_WIDE / 2) * fine), round((BOX_AT[1] + BOX_HIGH / 2 - y) * fine)

        for i, (name, _) in enumerate(drawers(page)):
            left, low, right, high = tab_at(i)
            here = i == drawer
            cv2.rectangle(face, on_face(left + 0.1, high - 0.1), on_face(right - 0.1, low + 0.1),
                          (250, 249, 246) if here else (176, 176, 172), -1)
            _write(face, name, on_face((left + right) / 2, (low + high) / 2), 24,
                   (20, 84, 150) if here else (60, 60, 58), 600)
        for i, kind in enumerate(kinds):
            left, low, right, high = cell_at(i)
            cv2.rectangle(face, on_face(left + 0.12, high - 0.12), on_face(right - 0.12, low + 0.12),
                          (236, 235, 231), -1)
            words = label(kind)
            _write(face, words, on_face((left + right) / 2, low + 0.95), 27 if len(words) < 12 else 320 // len(words),
                   (44, 44, 42), 500)
        made.append(Part(f"box {drawer}", *box((BOX_WIDE, BOX_HIGH, 0.5), (*BOX_AT, MAT + 0.25)), (0.8, 0.8, 0.78),
                         metal=0.0, printed=face))
        for kind in kinds:
            made += [replace(part, name=sample_name(drawer, kind) + part.name[len(base_of(kind)):])
                     for part in (_shape(kind) if not kind.endswith("wire") else _loop(kind))]
    walls = [box((BOX_WIDE + 0.6, 0.3, 2.2), (BOX_AT[0], BOX_AT[1] + side * (BOX_HIGH / 2 + 0.15), MAT + 1.1))
             for side in (-1, 1)]
    walls += [box((0.3, BOX_HIGH, 2.2), (BOX_AT[0] + side * (BOX_WIDE / 2 + 0.15), BOX_AT[1], MAT + 1.1))
              for side in (-1, 1)]
    for i in range(1, _CELLS[1]):
        y = cell_at(3 * i)[3]
        walls.append(box((BOX_WIDE, 0.16, 1.3), (BOX_AT[0], y, MAT + 0.9)))
    made.append(Part("box/walls", *join(*walls), (0.62, 0.64, 0.66), metal=0.1))
    return tuple(made)


@lru_cache(maxsize=None)
def sample_places(page=0):
    """{what is drawn of a kind in its compartment: its place on the mat, 4x4}. What is larger than that is drawn
    smaller."""
    found = {}
    for drawer, (_, kinds) in enumerate(drawers(page)):
        for i, kind in enumerate(kinds):
            left, low, right, high = cell_at(i)
            whole = {part.name[len(base_of(kind)):]: part for part in (_shape(kind) or _loop(kind))}
            turn = np.array(((1, 0, 0), (0, 0, 1), (0, -1, 0)), float) if lies(base_of(kind))[0] else np.eye(3)
            own = {sub: np.array(_OWN_PLACE.get(sub, (0, 0, 0)), float) for sub in whole}
            points = np.vstack([(part.vertices + own[sub]) @ turn.T for sub, part in whole.items()])
            lowest, highest = points.min(0), points.max(0)
            size = min(1.0, (right - left - 1.0) / (highest - lowest)[0], (high - low - 2.4) / (highest - lowest)[1],
                       3.2 / (highest - lowest)[2])
            middle_ = (lowest + highest) / 2
            for sub in whole:
                at = np.eye(4)
                at[:3, :3] = turn * size
                at[:3, 3] = (np.array(((left + right) / 2, (low + high) / 2 + 0.75, MAT + 0.52))
                             + turn @ own[sub] * size
                             - np.array((middle_[0], middle_[1], lowest[2])) * size)
                found[sample_name(drawer, kind) + sub] = at
    return found


def _loop(kind):
    """A wire as it lies in its compartment."""
    paint = PAINT[kind.split()[0]]
    skin, _ = cable((0, 0, 0), (3.4, 0, 0), flat=True)
    return (Part(kind, skin, _CABLE, paint, metal=0.0),)


_OWN_PLACE = {"/knob": DIAL_AT, "/fan": MOTOR_SHAFT, "/horn": SERVO_SHAFT}  # what turns is drawn about its own middle


@lru_cache(maxsize=None)
def board_parts():
    """The table and the board, which are always there."""
    return (_bench(), *_board(), *_strips())


# Where what the first lesson needs lies before it is used: (x, y) of its first leg, or of a loose end.
KIT = {
    "470 ohm resistor": (25.0, 9.6),
    "100 ohm resistor": (25.0, 5.6),
    "10k resistor": (25.0, 1.6),
    "red led": (25.6, -7.0),
    "green led": (31.4, -7.0),
    "switch": (27.6, -16.0),
    "yellow wire": ((-12.0, -18.6), (-6.0, -18.6)),
    "blue wire": ((-2.6, -18.6), (3.4, -18.6)),
    "white wire": ((6.8, -18.6), (12.8, -18.6)),
    "orange wire": ((-12.0, -21.2), (-6.0, -21.2)),
}
BATTERY_ENDS = (-15.0, 16.0), (-21.0, 15.0)  # of its plus and its minus
_WIRE_SLOTS = tuple((x, -17.8 - 1.3 * row) for row in range(3) for x in (-26.0, -19.0, -12.0, -5.0, 2.0, 9.0, 16.0))
_KIT_LEFT, _KIT_TOP, _KIT_LOW = 23.0, 14.0, -24.0  # the mat beside the board, where the parts box is otherwise


@lru_cache(maxsize=None)
def kit_places(names):
    """Where what a lesson needs lies before it is used, as KIT: the first lesson's where they lie in it, a wire on
    the mat in front of the board, the rest in columns beside it. A thing that stays on the mat has None: it goes
    where there is room for it."""
    places, wires, x, y, wide = {}, iter(_WIRE_SLOTS), _KIT_LEFT, _KIT_TOP, 0.0
    in_front = not any(kind_of(name).device.kind in BODIES for name in names)  # or there, under what lies there
    for name in names:
        kind = kind_of(name).device.kind
        if kind in BODIES:
            places[name] = None
        elif set(names) <= set(KIT):
            places[name] = KIT[name]
        elif kind == "wire" and in_front:
            at = next(wires)
            places[name] = at, (at[0] + 5.0, at[1])
        elif kind == "wire":
            if y - 1.6 < _KIT_LOW:
                x, y, wide = x + wide + 5.0, _KIT_TOP, 0.0
            places[name] = (x, y - 1.6), (x + 5.0, y - 1.6)
            y, wide = y - 2.6, max(wide, 5.0)
        else:
            spread = np.array(list(legs(name).values()))
            on_side, _, away = lies(base_of(name))
            if on_side:  # its body behind its legs, and its legs out in front
                up, gap, right = max(spread[:, 1].max(), away) + 1.4, 1.6 + away, spread[:, 0].max() + 1.6
            else:  # standing: as far as its body reaches each way, and what is tall is seen further back
                body = np.vstack([part.vertices for part in _shape(base_of(name))])
                up, gap = body[:, 1].max() + 0.6 + 0.8 * body[:, 2].max(), 1.6 - body[:, 1].min()
                right = body[:, 0].max() + 0.6
            if y - up - gap < _KIT_LOW:
                x, y, wide = x + wide + 5.0, _KIT_TOP, 0.0  # room for the names beside them
            places[name] = (x, y - up)
            y, wide = y - up - gap, max(wide, right)
    return places

