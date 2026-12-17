"""The electronics bench's parts and their shapes: a small breadboard, a battery, LEDs, resistors, a switch and wires.

Real sizes, drawn 4.7 times as large: holes 2.54 mm apart are PITCH cm apart. x goes along the columns, y across
them and z up from the board's face, which is at 0. A part that lies on its legs is drawn from its first leg.
"""

import numpy as np

from gesture_control.circuit import Device
from gesture_control.solids import Part, box, join, lathe, rod

PITCH = 1.2
COLUMNS, ROWS = 17, "abcdefghij"
MM = PITCH / 2.54
_ROW_Y = {row: (i - 5.5 + (1 if i > 4 else 0)) * PITCH for i, row in enumerate(ROWS)}  # the gap is three holes wide
_ROPE, _ROUND = 25, 10  # rings along a wire, and points round each
BOARD = "breadboard"

DEVICES = (
    Device("battery", "battery", ("plus", "minus")),
    Device("red led", "led", ("long leg", "short leg"), diode="IS=1e-18 N=1.8 RS=3"),  # 1.8 V at 15 mA
    Device("green led", "led", ("long leg", "short leg"), diode="IS=1e-20 N=1.9 RS=3"),  # 2.1 V
    Device("470 ohm resistor", "resistor", ("left leg", "right leg"), 470),
    Device("100 ohm resistor", "resistor", ("left leg", "right leg"), 100),
    Device("10k resistor", "resistor", ("left leg", "right leg"), 10_000),
    Device("switch", "switch", ("left pin", "middle pin", "right pin")),
    *(Device(f"{colour} wire", "wire", ("one end", "other end")) for colour in ("yellow", "blue", "white", "orange")),
)
BY_NAME = {device.name: device for device in DEVICES}
ABOUT = {
    BOARD: "Holes to build in without soldering. The five holes of a half column are joined inside, so two legs in the "
    "same five are connected. The gap down the middle joins nothing.",
    "battery": "A 9 volt block. It pushes current out of its plus, the red lead, round to its minus, the black one.",
    "led": "A light that lets current through one way only, in at its long leg. It wants about 15 milliamps and does "
    "not limit them itself, so something else has to.",
    "resistor": "It holds the current back: the more ohms, the less flows. The coloured bands say how many.",
    "switch": "Its middle pin is joined to the left pin or to the right one, whichever side the slider is on.",
    "wire": "It joins the two places its ends are in.",
}


def about(name):
    return ABOUT.get(name) or ABOUT[BY_NAME[name].kind]


def hole_at(column, row):
    """Where a hole is on the board, (x, y)."""
    return (column - (COLUMNS + 1) / 2) * PITCH, _ROW_Y[row]


HOLES = {(column, row): hole_at(column, row) for column in range(1, COLUMNS + 1) for row in ROWS}


def strip(hole):
    """The five holes that are joined to this one, itself with them."""
    column, row = hole
    return tuple((column, other) for other in (ROWS[:5] if row in ROWS[:5] else ROWS[5:]))


_LEGS = {"led": (0, 1), "resistor": (0, 4), "switch": (0, 1, 2)}  # how many holes along from its first leg each one is


def legs(name):
    """{end: (x, y) from the first leg} of a part that goes in as one piece."""
    device = BY_NAME[name]
    return {end: (at * PITCH, 0.0) for end, at in zip(device.ends, _LEGS[device.kind])}


_METAL, _INK = (0.75, 0.8, 0.85), (0.02, 0.025, 0.035)
_BANDS = {
    "black": (0.03, 0.03, 0.04),
    "brown": (0.40, 0.18, 0.06),
    "yellow": (1.0, 0.85, 0.1),
    "violet": (0.55, 0.2, 0.85),
    "orange": (1.0, 0.45, 0.05),
    "gold": (0.8, 0.62, 0.2),
}
_CODES = {
    "470 ohm resistor": ("yellow", "violet", "brown", "gold"),
    "100 ohm resistor": ("brown", "black", "brown", "gold"),
    "10k resistor": ("brown", "black", "orange", "gold"),
}
_PAINT = {
    "red led": (1.0, 0.12, 0.1),
    "green led": (0.15, 1.0, 0.3),
    "yellow wire": (1.0, 0.85, 0.1),
    "blue wire": (0.15, 0.45, 1.0),
    "white wire": (0.85, 0.9, 0.95),
    "orange wire": (1.0, 0.45, 0.1),
    "battery/plus": (1.0, 0.1, 0.1),
    "battery/minus": (0.35, 0.38, 0.45),
}
BATTERY_AT = -20.5, -2.0  # the middle of its body, beside the board
CLIPS = {"plus": (BATTERY_AT[0] + 3.0, BATTERY_AT[1] + 12.0), "minus": (BATTERY_AT[0] - 3.0, BATTERY_AT[1] + 12.0)}


def cable(start, end, high=None):
    """The points of a wire's skin from one (x, y, z) to another, in an arch. Always as many, so it can be redrawn."""
    start, end = np.asarray(start, float), np.asarray(end, float)
    along = np.linspace(0, 1, _ROPE)[:, None]
    high = 1.0 + 0.16 * float(np.linalg.norm(end - start)) if high is None else high
    path = start + (end - start) * along + np.array((0, 0, high)) * (4 * along * (1 - along)) ** 0.6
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


def _board():
    wide, high, thick = 47 * MM, 35 * MM, 8.5 * MM
    holes = join(*(box((0.42, 0.42, 0.05), (x, y, 0.0)) for x, y in HOLES.values()))
    return (
        Part(BOARD, *box((wide, high, thick), (0, 0, -thick / 2 - 0.03)), (0.21, 0.25, 0.31), about=ABOUT[BOARD],
             metal=0.05),
        Part(f"{BOARD}/holes", *holes, _INK, metal=0.0),
    )


def _strips():
    """The metal in the board, one for each five holes that are joined. Seen when the board is looked into."""
    for row in "af":
        for column in range(1, COLUMNS + 1):
            (x, low), (_, high) = HOLES[column, row], HOLES[strip((column, row))[-1]]
            yield Part(strip_name((column, row)), *box((0.62, high - low + 0.8, 0.08), (x, (low + high) / 2, 0.0)),
                       (0.36, 0.50, 0.60), metal=0.6)


def strip_name(hole):
    """What is drawn for the five holes that this is the first of."""
    return f"{BOARD}/strip {hole[0]}{hole[1]}"


def _battery():
    x, y = BATTERY_AT
    wide, high, deep = 26.5 * MM, 48.5 * MM, 17.5 * MM
    case = box((wide, high * 0.74, deep), (x, y - high * 0.13, -deep / 2))
    cap = box((wide, high * 0.26, deep), (x, y + high * 0.37, -deep / 2))
    clips = join(*(rod(0.75, 0.9, "y", (cx, cy - 0.5, -deep / 2), 16) for cx, cy in CLIPS.values()))
    slot = box((4.4, 2.0, 0.1), (x, y - 2.0, 0.05))
    return (
        Part("battery", *case, (0.10, 0.12, 0.16), about=ABOUT["battery"], metal=0.1),
        Part("battery/cap", *cap, (0.80, 0.42, 0.16), metal=0.7),
        Part("battery/clips", *clips, _METAL, metal=1.0),
        Part("battery/slot", *slot, _INK),
        Part("battery/slider", *box((1.9, 1.6, 0.8), (x, y - 2.0, 0.5)), (0.62, 0.65, 0.72)),
    )


def _led(name):
    """Its first leg, the long one, is at 0. The rim is flat on the side of the short leg, as on a real one."""
    middle = PITCH / 2
    wide, rim = 2.5 * MM, 2.9 * MM
    angles = np.linspace(0, np.pi / 2, 8)
    dome = [
        (0, 1.0),
        (wide, 1.0),
        (wide, 1.0 + 6.1 * MM),
        *((wide * np.cos(a), 1.0 + 6.1 * MM + wide * np.sin(a)) for a in angles[1:-1]),
        (0, 1.0 + 8.6 * MM),
    ]
    v, t = lathe(dome, (0, 0, 0), 24)
    v = v[:, [2, 0, 1]] + (middle, 0, 0)  # made about y, stood up along z
    base, u = lathe([(0, 0.75), (rim, 0.75), (rim, 1.2), (0, 1.2)], (0, 0, 0), 24)
    base = base[:, [2, 0, 1]]
    base[:, 0] = np.minimum(base[:, 0], wide) + middle
    pins = join(
        box((0.2, 0.2, 1.6), (0, 0, 0.5)),
        box((0.2, 0.2, 1.6), (PITCH, 0, 0.5)),
        box((0.55, 0.3, 0.9), (0.28, 0, 2.2)),
        box((0.2, 0.3, 1.2), (PITCH - 0.3, 0, 2.0)),
    )
    return (
        Part(name, v, t, _PAINT[name], shell=True, about=ABOUT["led"]),
        Part(f"{name}/rim", base, u, tuple(0.5 * c for c in _PAINT[name]), metal=0.1),
        Part(f"{name}/legs", *pins, _METAL, metal=0.9),
    )


def _resistor(name):
    far, high = 4 * PITCH, 0.75
    half, thick = 3.15 * MM, 1.15 * MM
    body = join(
        rod(thick, 2 * half, "x", (far / 2, 0, high), 20),
        *(rod(thick * 1.14, 0.7, "x", (far / 2 + side * (half - 0.35), 0, high), 20) for side in (-1, 1)),
    )
    wires = join(
        *(box((0.2, 0.2, high + 0.3), (x, 0, high / 2 - 0.15)) for x in (0, far)),
        box((far, 0.2, 0.2), (far / 2, 0, high)),
    )
    bands = [
        Part(f"{name}/band {i + 1}", *rod(thick * 1.2, 0.26, "x", (far / 2 + x, 0, high), 20), _BANDS[colour])
        for i, (colour, x) in enumerate(zip(_CODES[name], (-1.1, -0.5, 0.0, 1.1)))
    ]
    return (
        Part(name, *body, (0.80, 0.66, 0.46), about=ABOUT["resistor"], metal=0.0),
        Part(f"{name}/legs", *wires, _METAL, metal=0.9),
        *bands,
    )


def _switch():
    pins = join(*(box((0.25, 0.25, 1.1), (i * PITCH, 0, 0.2)) for i in range(3)))
    return (
        Part(
            "switch",
            *box((8.6 * MM, 4.4 * MM, 4.3 * MM), (PITCH, 0, 0.7 + 2.15 * MM)),
            (0.30, 0.34, 0.40),
            about=ABOUT["switch"],
        ),
        Part("switch/legs", *pins, _METAL, metal=0.9),
        Part("switch/slider", *box((0.8, 0.9, 1.2), (PITCH, 0, 0.7 + 4.3 * MM + 0.5)), (0.65, 0.68, 0.74)),
    )


def parts():
    """Everything that is drawn. "red led/legs" goes along with "red led"."""
    made = [*_board(), *_strips(), *_battery()]
    for device in DEVICES:
        if device.kind == "led":
            made += _led(device.name)
        elif device.kind == "resistor":
            made += _resistor(device.name)
        elif device.kind == "switch":
            made += _switch()
    skin, triangles = cable((0, 0, 0), (5, 0, 0))[0], _cable_triangles()
    for name in [f"battery/{end}" for end in ("plus", "minus")] + [d.name for d in DEVICES if d.kind == "wire"]:
        made.append(Part(name, skin, triangles, _PAINT[name], about=ABOUT["wire"], metal=0.0))
    return tuple(made)


# Where everything lies before it is used: (x, y) of its first leg, or of a loose end.
TRAY = {
    ("battery", "plus"): (-13.0, 5.5),
    ("battery", "minus"): (-13.0, 2.0),
    ("470 ohm resistor", None): (14.0, 8.4),
    ("100 ohm resistor", None): (14.0, 5.8),
    ("10k resistor", None): (14.0, 3.2),
    ("red led", None): (14.6, -1.4),
    ("green led", None): (19.6, -1.4),
    ("switch", None): (14.8, -6.0),
    ("yellow wire", "one end"): (-10.0, -11.0),
    ("yellow wire", "other end"): (-4.5, -11.0),
    ("blue wire", "one end"): (-2.0, -11.0),
    ("blue wire", "other end"): (3.5, -11.0),
    ("white wire", "one end"): (6.0, -11.0),
    ("white wire", "other end"): (11.5, -11.0),
    ("orange wire", "one end"): (14.0, -11.0),
    ("orange wire", "other end"): (19.5, -11.0),
}
