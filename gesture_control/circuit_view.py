"""What is drawn over the electronics bench: the names of the parts, the hole a leg would go into, the current, light
and smoke.

Display only. The dots go the way the current is said to go, from plus to minus, and the quicker the more there is.
"""

import math

import cv2
import numpy as np

from gesture_control.circuit import LED_SEEN_A
from gesture_control.circuit_panel import Panel
from gesture_control.circuit_parts import BY_NAME, HOLES, MAT, TRAY, legs, strip

_PALE, _MARK, _FLOW = (226, 228, 226), (0, 108, 240), (20, 150, 245)  # BGR
_GLOWS = {"red led": (40, 40, 230), "green led": (60, 210, 80)}
_DOT_EVERY = 1.6  # cm
_LAMPS = {"red led": (1.0, 0.10, 0.07), "green led": (0.10, 1.0, 0.25)}  # RGB of the light they give
_BESIDE = {"470 ohm resistor": "470 ohm", "100 ohm resistor": "100 ohm", "10k resistor": "10k ohm",
           "red led": "red LED", "green led": "green LED", "switch": "switch"}
_panel = Panel()


def lamps(shop):
    """(where in the scene, RGB) of what shines on the bench."""
    return [(shop.in_scene((*shop.middle(name), 4.5)), np.array(colour) * 0.8 * light)
            for name, colour in _LAMPS.items() if (light := shop.light(name)) > 0]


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

    if shop.inside and shop.state.on:  # what a meter would read on each strip, beside its outer end
        for node, volts in shop.levels().items():
            x, y = HOLES[strip(node)[0 if node[1] == "a" else -1]]
            words(f"{volts:.1f}", see((x, y + (-1.75 if node[1] == "a" else 1.75), 0.1))[0], (40, 40, 40), 0.45)
    if shop.lesson is not None and not shop.lesson.step.alone:
        for name, text in _BESIDE.items():
            if (name, None) in shop.lying():
                x, y = TRAY[name, None]
                across, up = (7.6, 0.75) if "resistor" in name else (1.2, -2.4) if name == "switch" else (0.6, -4.7)
                words(text, see((x + across, y + up, MAT))[0], _PALE, 0.5)

    aims = shop.aims()
    for hole in aims.values():
        for x, y, cm in filter(None, see([(*HOLES[other], 0.05) for other in strip(hole)])):
            cv2.circle(picture, (x, y), max(round(0.36 * cm), 3), _MARK, 1, cv2.LINE_AA)
    for x, y, cm in filter(None, see([(*HOLES[hole], 0.05) for hole in aims.values()]) if aims else ()):
        cv2.circle(picture, (x, y), max(round(0.5 * cm), 4), _MARK, 2, cv2.LINE_AA)

    target = None if shop.lesson is None or aims else shop.lesson.target()
    if target is not None:
        beat = 0.5 + 0.5 * math.sin(now * 4.5)
        for spot in filter(None, see([(*HOLES[hole], 0.05) for hole in target[0].values()])):
            cv2.circle(picture, spot[:2], max(round((0.5 + 0.12 * beat) * spot[2]), 4), _MARK, 2, cv2.LINE_AA)
        start, end = _move(shop, target[0])
        share = np.linspace(0, 1, 22)[:, None]
        for spot in filter(None, see(start + (end - start) * share + (0, 0, 3.0) * (4 * share * (1 - share)))):
            cv2.circle(picture, spot[:2], 1, _MARK, -1, cv2.LINE_AA)

    for path, amps in _ways(shop) if shop.lesson is not None or shop.inside else ():
        if abs(amps) < LED_SEEN_A / 3:
            continue
        steps = np.r_[0, np.cumsum(np.linalg.norm(np.diff(path, axis=0), axis=1))]
        speed = min(1.5 + 2.2 * math.log10(max(abs(amps), 1e-4) * 1e4), 14.0) * math.copysign(1, amps)
        along = np.arange((now * speed) % _DOT_EVERY, steps[-1], _DOT_EVERY)
        if len(along):
            dots = np.column_stack([np.interp(along, steps, path[:, axis]) for axis in range(3)]) + (0, 0, 0.3)
            dots = dots[~shop.behind_battery(dots)]
            for x, y, cm in filter(None, see(dots) if len(dots) else ()):
                cv2.circle(picture, (x, y), max(round(0.13 * cm), 2), _FLOW, -1, cv2.LINE_AA)

    for name, colour in _GLOWS.items():
        if (light := shop.light(name)) > 0:
            _halo(picture, see((*shop.middle(name), 3.0))[0], colour, 2.0 + 2.5 * light, 0.2 + 0.4 * light)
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
