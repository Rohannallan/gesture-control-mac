"""What is drawn over the electronics bench: the names of the holes, the one a leg would go into, the current, light
and smoke.

Display only. The dots go the way the current is said to go, from plus to minus, and the quicker the more there is.
"""

import math

import cv2
import numpy as np

from gesture_control.circuit import LED_SEEN_A
from gesture_control.circuit_panel import Panel
from gesture_control.circuit_parts import BATTERY_AT, BY_NAME, COLUMNS, HOLES, PITCH, ROWS, TRAY, legs, strip

_DIM, _PALE, _WHITE, _AMBER, _FLOW = (150, 140, 130), (200, 190, 178), (245, 240, 235), (70, 180, 255), (120, 235, 255)
_GLOWS = {"red led": (60, 60, 255), "green led": (90, 255, 110)}
_DOT_EVERY = 1.6  # cm
_LAMPS = {"red led": (1.0, 0.10, 0.07), "green led": (0.10, 1.0, 0.25)}  # RGB of the light they give
_SHOWN_S = 2.6  # how long the see-through hand takes to show a move
_BESIDE = {"470 ohm resistor": "470 ohm", "100 ohm resistor": "100 ohm", "10k resistor": "10k ohm",
           "red led": "red LED", "green led": "green LED", "switch": "switch"}
# A right hand that pinches: its 21 points in cm, from between thumb and finger. It is the one that shows a move.
_PINCH = np.array((
    (5.5, -10.0, 4.0), (2.8, -8.2, 4.4), (0.9, -5.4, 3.8), (-0.1, -2.7, 2.2), (0.0, -0.4, 0.5), (3.0, -2.2, 1.6),
    (2.2, 1.5, 0.9), (0.9, 1.9, -0.6), (0.0, 0.5, -0.5), (4.8, -1.9, 1.2), (4.6, 2.2, 0.0), (3.8, 2.9, -2.0),
    (3.2, 1.6, -3.0), (6.5, -2.5, 1.5), (6.6, 1.2, 0.2), (6.0, 1.8, -1.8), (5.4, 0.6, -2.8), (8.0, -3.6, 2.1),
    (8.4, -0.6, 1.0), (8.0, 0.1, -0.7), (7.5, -0.8, -1.8)))
_panel = Panel()


def lamps(shop):
    """(where in the scene, RGB) of what shines on the bench."""
    return [(shop.in_scene((*shop.middle(name), 4.5)), np.array(colour) * 1.5 * light)
            for name, colour in _LAMPS.items() if (light := shop.light(name)) > 0]


def showing(shop, now):
    """The hand that shows the move to make, as WorkshopView.draw has hands; empty when there is none to show."""
    target = None if shop.lesson is None or shop.held_parts() else shop.lesson.target()
    if target is None:
        return []
    share = now % _SHOWN_S / _SHOWN_S
    along = min(max((share - 0.2) / 0.55, 0.0), 1.0)
    along = along * along * (3 - 2 * along)
    start, end = _move(shop, target[0])
    at = start + (end - start) * along + np.array((0, 0, 3.0)) * 4 * along * (1 - along) + (0, 0, 1.2)
    clearly = 0.6 * min(share / 0.12, 1.0, (1 - share) / 0.15)
    return [(shop.in_scene(at) + _PINCH * 0.6, 0.12 < share < 0.8, clearly)]


def _move(shop, holes):
    """Where what is to be moved is now and where it goes, by its first leg."""
    (name, end), hole = next(iter(holes.items()))
    return np.array(shop.end_at(name, end)), np.array((*HOLES[hole], 0.0))


def over(picture, view, shop, hands, now):
    """Draws on the picture."""
    turn, size, middle = shop.pose.turn, shop.pose.scale, shop.pose.position

    def see(points):
        """The places in the picture of points on the board, and how many pixels a cm is there."""
        spots = [view.place(point, shop.eye) for point in middle + size * turn.apply(np.atleast_2d(points))]
        return [None if spot is None else (round(spot[0]), round(spot[1]), spot[2] * size) for spot in spots]

    def words(text, at, colour, scale):
        if at is not None:
            cv2.putText(
                picture,
                text,
                (at[0] - round(9 * scale * len(text)), at[1] + 5),
                cv2.FONT_HERSHEY_SIMPLEX,
                scale,
                colour,
                1,
                cv2.LINE_AA,
            )

    edge = HOLES[1, "a"][1] - PITCH, HOLES[1, "j"][1] + PITCH
    for column in (1, *range(5, COLUMNS + 1, 5)):
        words(str(column), see((HOLES[column, "a"][0], edge[0], 0))[0], _DIM, 0.45)
    for row in ROWS:
        words(row, see((HOLES[1, row][0] - 1.1, HOLES[1, row][1], 0))[0], _DIM, 0.45)

    if shop.inside and shop.state.on:  # what a meter would read on each strip, beside its outer end
        for node, volts in shop.levels().items():
            x, y = HOLES[strip(node)[0 if node[1] == "a" else -1]]
            words(f"{volts:.1f}", see((x, y + (-0.95 if node[1] == "a" else 0.95), 0.1))[0], _WHITE, 0.45)
    if shop.lesson is not None and not shop.lesson.step.alone:
        for name, text in _BESIDE.items():
            if not shop.placed(name) and name not in shop.held_parts():
                x, y = TRAY[name, None]
                at = (x + 7.0, y + 0.4) if "resistor" in name else (x + (1.2 if name == "switch" else 0.6), y - 2.2)
                words(text, see((*at, 0))[0], _PALE, 0.5)

    x, y = BATTERY_AT
    words("9 V", see((x, y + 4.0, 0.1))[0], _WHITE, 0.9)
    words("ON" if shop.state.on else "OFF", see((x, y - 4.4, 0.1))[0], _AMBER if shop.state.on else _DIM, 0.6)

    aims = shop.aims()
    for hole in aims.values():
        for x, y, cm in filter(None, see([(*HOLES[other], 0.05) for other in strip(hole)])):
            cv2.circle(picture, (x, y), max(round(0.36 * cm), 3), _AMBER, 1, cv2.LINE_AA)
    for x, y, cm in filter(None, see([(*HOLES[hole], 0.05) for hole in aims.values()]) if aims else ()):
        cv2.circle(picture, (x, y), max(round(0.5 * cm), 4), _AMBER, 2, cv2.LINE_AA)

    target = None if shop.lesson is None or aims else shop.lesson.target()
    if target is not None:
        beat = 0.5 + 0.5 * math.sin(now * 4.5)
        for spot in filter(None, see([(*HOLES[hole], 0.05) for hole in target[0].values()])):
            _halo(picture, spot, _AMBER, 1.5 + 0.5 * beat, 0.45 + 0.3 * beat)
            cv2.circle(picture, spot[:2], max(round((0.5 + 0.12 * beat) * spot[2]), 4), _AMBER, 2, cv2.LINE_AA)
        start, end = _move(shop, target[0])
        share = np.linspace(0, 1, 22)[:, None]
        for spot in filter(None, see(start + (end - start) * share + (0, 0, 3.0) * (4 * share * (1 - share)))):
            cv2.circle(picture, spot[:2], 1, _AMBER, -1, cv2.LINE_AA)

    for path, amps in _ways(shop):
        if abs(amps) < LED_SEEN_A / 3:
            continue
        steps = np.r_[0, np.cumsum(np.linalg.norm(np.diff(path, axis=0), axis=1))]
        speed = min(1.5 + 2.2 * math.log10(max(abs(amps), 1e-4) * 1e4), 14.0) * math.copysign(1, amps)
        along = np.arange((now * speed) % _DOT_EVERY, steps[-1], _DOT_EVERY)
        if len(along):
            dots = np.column_stack([np.interp(along, steps, path[:, axis]) for axis in range(3)]) + (0, 0, 0.3)
            for x, y, cm in filter(None, see(dots)):
                cv2.circle(picture, (x, y), max(round(0.16 * cm), 2), _FLOW, -1, cv2.LINE_AA)

    for name, colour in _GLOWS.items():
        if (light := shop.light(name)) > 0:
            _halo(picture, see((*shop.middle(name), 3.0))[0], colour, 3.0 + 6.0 * light, 0.25 + 0.6 * light)
    for name, thick in shop.smoke(now).items():
        for i in range(7):
            age = (now * 0.45 + i / 7) % 1.0
            x, y = shop.middle(name)
            at = see((x + 0.8 * math.sin(6 * age + i), y + 1.0 + 7.0 * age, 3.0 + 3.0 * age))[0]
            _halo(picture, at, (170, 170, 170), 0.8 + 2.4 * age, 0.5 * thick * (1 - age))

    pointed = {shop.button_at(hand.point) for hand in hands.values()} - {None}
    _panel.over(picture, shop, pointed)


def _ways(shop):
    """(the points along it from its first end, the amps that way) of every thing that current can run in."""
    cables = shop.cables()
    out = shop.readings["battery"].amps
    yield cables["battery/plus"][1], out
    yield cables["battery/minus"][1][::-1], out
    for name, device in BY_NAME.items():
        amps = shop.readings[name].amps
        if device.kind == "wire":
            yield cables[name][1], amps
        elif device.kind != "battery" and shop.placed(name):
            ends = list(legs(name))
            if device.kind == "switch":
                thrown = shop.state.thrown.get(name, ends[0])
                ends = [ends[0], ends[1]] if thrown == ends[0] else [ends[1], ends[-1]]
            yield np.array([shop.end_at(name, end) for end in (ends[0], ends[-1])]) + (0, 0, 0.8), amps


def _halo(picture, at, colour, reach, strength):
    """Light added round a place, fading out."""
    if at is None or strength <= 0:
        return
    x, y, cm = at
    radius = round(reach * cm)
    high, wide = picture.shape[:2]
    left, top, right, low = max(x - radius, 0), max(y - radius, 0), min(x + radius, wide), min(y + radius, high)
    if radius < 1 or left >= right or top >= low:
        return
    across, down = np.arange(left, right) - x, np.arange(top, low) - y
    away = np.sqrt(across[None, :] ** 2 + down[:, None] ** 2) / radius
    light = (np.clip(1 - away, 0, 1) ** 2 * strength)[:, :, None].astype(np.float32) * np.array(colour, np.float32)
    piece = picture[top:low, left:right]
    cv2.add(piece, light.astype(np.uint8), dst=piece)
