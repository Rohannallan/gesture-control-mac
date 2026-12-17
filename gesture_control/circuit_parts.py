"""The electronics bench's parts and their shapes: a small breadboard, a battery, LEDs, resistors, a switch and wires.

Real sizes, drawn 4.7 times as large: holes 2.54 mm apart are PITCH cm apart. x goes along the columns, y across
them and z up from the board's face, which is at 0. A part is drawn from its first leg. What is not on the board lies on
the mat that the board stands on.
"""

import cv2
import numpy as np

from gesture_control.circuit import Device
from gesture_control.solids import Part, box, join, lathe, rod, slab

PITCH = 1.2
COLUMNS, ROWS = 17, "abcdefghij"
MM = PITCH / 2.54
_ROW_Y = {row: (i - 5.5 + (1 if i > 4 else 0)) * PITCH for i, row in enumerate(ROWS)}  # the gap is three holes wide
_ROPE, _ROUND = 25, 10  # rings along a wire, and points round each
BOARD = "breadboard"
MAT = -8.5 * MM  # how far below the board's face the mat is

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


_METAL, _INK = (0.80, 0.80, 0.78), (0.05, 0.05, 0.05)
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
    "red led": (0.86, 0.10, 0.08),
    "green led": (0.12, 0.62, 0.22),
    "yellow wire": (0.93, 0.74, 0.08),
    "blue wire": (0.10, 0.30, 0.72),
    "white wire": (0.88, 0.88, 0.86),
    "orange wire": (0.90, 0.38, 0.06),
    "battery/plus": (0.78, 0.07, 0.06),
    "battery/minus": (0.07, 0.07, 0.08),
}
BATTERY_AT = -20.0, -4.0  # the middle of its body, beside the board
BATTERY_TOP = MAT + 17.5 * MM
CLIPS = {end: (BATTERY_AT[0] + x, BATTERY_AT[1] + 12.0, MAT + 8.5 * MM) for end, x in (("plus", 3.0), ("minus", -3.0))}
# How a part lies on the mat: whether on its side, how high its first leg is, and how far its body is from its legs.
LIES = {"led": (True, MAT + 2.9 * MM, 3.0), "resistor": (True, MAT + 1.4 * MM, 0.75), "switch": (False, MAT + 0.9, 0.0),
        "wire": (False, MAT + 0.25, 0.0), "battery": (False, MAT + 0.25, 0.0)}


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
    wide, high, fine = 170.0, 120.0, 16  # cm as drawn, and pixels for each
    w, h = round(wide * fine), round(high * fine)
    grain = np.random.default_rng(3)
    long = cv2.resize(grain.normal(0, 1, (h // 3, 14)).astype("f4"), (w, h), interpolation=cv2.INTER_CUBIC)
    short = cv2.resize(grain.normal(0, 1, (h, w // 60)).astype("f4"), (w, h), interpolation=cv2.INTER_LINEAR)
    picture = np.array((181, 146, 106), "f4") * (1 + 0.045 * long + 0.025 * short)[:, :, None]
    picture = np.clip(picture, 0, 255).astype(np.uint8)
    square = 10 * MM * fine
    half = round(5.5 * square), round(3.6 * square)
    x, y = round(w / 2 - 2.0 * fine), round(h / 2)
    left, top, right, low = x - half[0], y - half[1], x + half[0], y + half[1]
    cv2.rectangle(picture, (left, top), (right, low), (46, 78, 74), -1)
    speck = grain.normal(0, 2.2, (low - top, right - left, 1))
    picture[top:low, left:right] = np.clip(picture[top:low, left:right] + speck, 0, 255)
    inner = round(0.25 * square)
    for i in range(-5, 6):
        at = round(x + i * square)
        cv2.line(picture, (at, top + inner), (at, low - inner), (74, 108, 103), 1, cv2.LINE_AA)
    for i in range(-3, 4):
        at = round(y + i * square)
        cv2.line(picture, (left + inner, at), (right - inner, at), (74, 108, 103), 1, cv2.LINE_AA)
    cv2.rectangle(picture, (left + inner, top + inner), (right - inner, low - inner), (112, 142, 136), 2, cv2.LINE_AA)
    return Part("bench", *box((wide, high, 0.4), (0, 0, MAT - 0.2)), (0.7, 0.57, 0.42), metal=0.0, printed=picture)


def _board():
    wide, high, thick = 47 * MM, 35 * MM, 8.5 * MM
    fine = 40  # pixels for each cm as drawn
    face = np.full((round(high * fine), round(wide * fine), 3), 236, np.uint8)
    face[:, :, 2] = 228

    def on_face(x, y):
        return round((x + wide / 2) * fine), round((high / 2 - y) * fine)

    for (x, y) in HOLES.values():  # each hole is a little funnel
        px, py = on_face(x, y)
        cv2.rectangle(face, (px - 13, py - 13), (px + 13, py + 13), (206, 205, 199), -1, cv2.LINE_AA)
    cv2.rectangle(face, on_face(-wide / 2, 0.42), on_face(wide / 2, -0.42), (204, 203, 197), -1)
    cv2.line(face, on_face(-wide / 2, 0.42), on_face(wide / 2, 0.42), (164, 163, 158), 3)
    for row in ROWS:
        for side in (-1, 1):
            _write(face, row, on_face(side * (HOLES[COLUMNS, row][0] + 0.95), _ROW_Y[row]), 24, (120, 120, 116))
    for column in (1, *range(5, COLUMNS + 1, 5)):
        for side, row in ((-1, "a"), (1, "j")):
            _write(face, str(column), on_face(HOLES[column, row][0], _ROW_Y[row] + side * 0.95), 24, (120, 120, 116))
    holes = join(*(box((0.42, 0.42, 0.05), (x, y, 0.0)) for x, y in HOLES.values()))
    return (
        Part(BOARD, *slab((wide, high, thick), (0, 0, -thick / 2 - 0.05), 0.35), (0.92, 0.92, 0.89), about=ABOUT[BOARD],
             metal=0.0, printed=face),
        Part(f"{BOARD}/holes", *holes, _INK, metal=0.0),
    )


def _strips():
    """The metal in the board, one for each five holes that are joined. Seen when the board is looked into."""
    for row in "af":
        for column in range(1, COLUMNS + 1):
            (x, low), (_, high) = HOLES[column, row], HOLES[strip((column, row))[-1]]
            yield Part(strip_name((column, row)), *box((0.62, high - low + 0.8, 0.06), (x, (low + high) / 2, -0.03)),
                       (0.72, 0.60, 0.36), metal=0.6)


def strip_name(hole):
    """What is drawn for the five holes that this is the first of."""
    return f"{BOARD}/strip {hole[0]}{hole[1]}"


def _battery():
    x, y = BATTERY_AT
    wide, high, deep = 26.5 * MM, 48.5 * MM, 17.5 * MM
    fine = 30
    face = np.full((round(high * fine), round(wide * fine), 3), 30, np.uint8)
    h, w = face.shape[:2]
    face[: round(0.27 * h)] = (190, 112, 58)
    _write(face, "9 V", (w / 2, 0.145 * h), 92, (250, 246, 240), 700)
    _write(face, "+", (0.74 * w, 0.335 * h), 60, (214, 210, 204))
    _write(face, "\u2212", (0.26 * w, 0.335 * h), 60, (214, 210, 204))
    switch = h / 2 + 2.0 * fine
    _write(face, "OFF", (0.16 * w, switch), 34, (214, 210, 204))
    _write(face, "ON", (0.85 * w, switch), 34, (214, 210, 204))
    clips = join(*(rod(0.75, 0.9, "y", (cx, cy - 0.5, cz), 16) for cx, cy, cz in CLIPS.values()))
    return (
        Part("battery", *slab((wide, high, deep), (x, y, MAT + deep / 2), 0.9), (0.12, 0.12, 0.12),
             about=ABOUT["battery"], metal=0.1, printed=face),
        Part("battery/clips", *clips, _METAL, metal=0.9),
        Part("battery/slot", *box((4.4, 2.0, 0.1), (x, y - 2.0, BATTERY_TOP + 0.02)), _INK, metal=0.0),
        Part("battery/slider", *box((1.9, 1.6, 0.8), (x, y - 2.0, BATTERY_TOP + 0.45)), (0.74, 0.74, 0.72), metal=0.0),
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
        rod(0.11, 5.0, "z", (0, 0, -1.2), 10),  # the long one
        rod(0.11, 3.8, "z", (PITCH, 0, -0.6), 10),
        box((0.55, 0.3, 0.9), (0.28, 0, 2.2)),
        box((0.2, 0.3, 1.2), (PITCH - 0.3, 0, 2.0)),
    )
    return (
        Part(name, v, t, _PAINT[name], shell=True, about=ABOUT["led"]),
        Part(f"{name}/rim", base, u, tuple(0.5 * c for c in _PAINT[name]), metal=0.1),
        Part(f"{name}/legs", *pins, _METAL, metal=0.9),
    )


def _resistor(name):
    far, high, low = 4 * PITCH, 0.75, -1.2
    half, thick = 3.15 * MM, 1.15 * MM
    body = join(
        rod(thick, 2 * half, "x", (far / 2, 0, high), 20),
        *(rod(thick * 1.14, 0.7, "x", (far / 2 + side * (half - 0.35), 0, high), 20) for side in (-1, 1)),
    )
    wires = join(
        *(rod(0.11, high - low, "z", (x, 0, (high + low) / 2), 10) for x in (0, far)),
        rod(0.11, far + 0.2, "x", (far / 2, 0, high), 10),
    )
    bands = [
        Part(f"{name}/band {i + 1}", *rod(thick * 1.2, 0.26, "x", (far / 2 + x, 0, high), 20), _BANDS[colour])
        for i, (colour, x) in enumerate(zip(_CODES[name], (-1.1, -0.5, 0.0, 1.1)))
    ]
    return (
        Part(name, *body, (0.78, 0.66, 0.48), about=ABOUT["resistor"], metal=0.0),
        Part(f"{name}/legs", *wires, _METAL, metal=0.9),
        *bands,
    )


def _switch():
    pins = join(*(box((0.25, 0.25, 1.1), (i * PITCH, 0, 0.2)) for i in range(3)))
    return (
        Part(
            "switch",
            *box((8.6 * MM, 4.4 * MM, 4.3 * MM), (PITCH, 0, 0.7 + 2.15 * MM)),
            (0.14, 0.14, 0.15),
            about=ABOUT["switch"],
            metal=0.1,
        ),
        Part("switch/legs", *pins, _METAL, metal=0.9),
        Part("switch/slider", *box((0.8, 0.9, 1.2), (PITCH, 0, 0.7 + 4.3 * MM + 0.5)), (0.80, 0.80, 0.78), metal=0.0),
    )


def parts():
    """Everything that is drawn. "red led/legs" goes along with "red led"."""
    made = [_bench(), *_board(), *_strips(), *_battery()]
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
        for end in ("start", "finish") if name in BY_NAME else ("finish",):
            made.append(Part(f"{name}/{end}", *rod(0.11, 1.1, "z", (0, 0, 0.45), 10), _METAL, metal=0.9))
    return tuple(made)


# Where everything lies before it is used: (x, y) of its first leg, or of a loose end.
TRAY = {
    ("battery", "plus"): (-5.0, 11.9),
    ("battery", "minus"): (-12.6, 10.9),
    ("470 ohm resistor", None): (14.8, 8.2),
    ("100 ohm resistor", None): (14.8, 5.0),
    ("10k resistor", None): (14.8, 1.8),
    ("red led", None): (15.4, -5.6),
    ("green led", None): (20.4, -5.6),
    ("switch", None): (16.4, -13.0),
    ("yellow wire", "one end"): (-10.0, -12.0),
    ("yellow wire", "other end"): (-5.0, -12.0),
    ("blue wire", "one end"): (-2.2, -12.0),
    ("blue wire", "other end"): (2.8, -12.0),
    ("white wire", "one end"): (5.6, -12.0),
    ("white wire", "other end"): (10.6, -12.0),
    ("orange wire", "one end"): (-10.0, -14.2),
    ("orange wire", "other end"): (-5.0, -14.2),
}
