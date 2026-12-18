"""What is drawn over the electronics bench: the names of the parts, the hole a leg would go into, the current, light
and smoke.

Display only. The dots go the way the current is said to go, from plus to minus, and the quicker the more there is.
"""

import math

import cv2
import numpy as np

from gesture_control.circuit import LED_SEEN_A
from gesture_control.circuit_panel import Panel
from gesture_control.circuit_parts import HOLES, MAT, METER_FACE, legs, strip
from gesture_control.circuit_sense import levels

_PALE, _MARK, _FLOW = (226, 228, 226), (0, 108, 240), (20, 150, 245)  # BGR
_TRAIL = (150, 120, 60)
_DOT_EVERY = 1.6  # cm
_LIGHTS = {"red": (1.0, 0.10, 0.07), "green": (0.10, 1.0, 0.25), "yellow": (1.0, 0.75, 0.10), "blue": (0.12, 0.30, 1.0),
           "white": (0.95, 0.97, 1.0)}  # RGB of the light they give
_KIND_WORDS = {"470 ohm resistor": "470 ohm", "100 ohm resistor": "100 ohm", "10k resistor": "10k ohm",
               "red led": "red LED", "green led": "green LED", "switch": "switch"}
_TRACE_S, _TRACE_HIGH = 4.0, 3.6  # how much of time a meter's graph shows, and how high it is, in cm
_panel = Panel()
_font = cv2.FontFace("sans")
_panel = Panel()


def _leds(shop):
    """(name, RGB, how bright) of the LEDs that shine, the brightest first."""
    found = [(name, _LIGHTS[name.split()[0]], shop.light(name)) for name, device in shop.things()
             if device.kind == "led" and shop.light(name) > 0]
    return sorted(found, key=lambda one: -one[2])


def lamps(shop):
    """(where in the scene, RGB) of what shines on the bench."""
    return [(shop.in_scene((*shop.middle(name), 4.5)), np.array(colour) * 0.8 * light)
            for name, colour, light in _leds(shop)]


def _move(shop, holes):
    """Where what is to be moved is now and where it goes, by its first leg."""
    (name, end), hole = next(iter(holes.items()))
    return np.array(shop.end_at(name, end)), np.array((*HOLES[hole], 0.0))


def over(picture, view, shop, hands, now):
    """Draws on the picture."""
    pose = shop.board()
    turn, size, middle = pose.turn, pose.scale, pose.position
    if shop.on_floor:
        _room(picture, view, shop)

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
        for node, volts in levels(shop).items():
            x, y = HOLES[strip(node)[2 if len(strip(node)) == 5 else 0]]
            words(f"{volts:.1f}", see((x, y, 0.1))[0], (20, 20, 20), 0.42)
    if shop.lesson is not None and not shop.lesson.step.alone:
        lying = shop.lying()
        for name, text in _KIND_WORDS.items():
            if (name, None) in lying:
                x, y = shop.kit()[name]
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

    for path, amps in _ways(shop) if not shop.on_floor and (shop.lesson is not None or shop.inside) else ():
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

    for name, colour, light in _leds(shop):
        _halo(picture, see((*shop.middle(name), 3.0))[0], [255 * c for c in colour[::-1]], 2.0 + 2.5 * light,
              0.2 + 0.4 * light)
    for name, device in shop.devices.items():
        if device.kind == "meter" and not shop.on_floor:
            _meter(picture, shop, name, see)
    for name, thick in shop.smoke(now).items():
        for i in range(7):
            age = (now * 0.45 + i / 7) % 1.0
            x, y = shop.middle(name)
            at = see((x + 0.8 * math.sin(6 * age + i), y + 1.0 + 7.0 * age, 3.0 + 3.0 * age))[0]
            _halo(picture, at, (170, 170, 170), 0.8 + 2.4 * age, 0.5 * thick * (1 - age))

    pointed = {shop.button_at(hand.point) for hand in hands.values()} - {None}
    _panel.over(picture, shop, pointed)


def _room(picture, view, shop):
    """The way the robot has come, and what its distance sensors look at."""
    floor, (robot, _) = shop.floor, shop.floor.body.place()
    trail = [at for at in floor.trail if math.hypot(*(at - robot[:2])) > 0.16]
    for i, at in enumerate(trail):
        if (spot := view.place(floor.in_scene((*at, 0.001)), shop.eye)) is not None:
            at, size = (round(spot[0]), round(spot[1])), 2 if i > len(trail) // 2 else 1
            cv2.circle(picture, at, size, _TRAIL, -1, cv2.LINE_AA)
    for start, hit, cm in floor.beams():
        if hit is None:
            continue
        here, there = (view.place(floor.in_scene(at), shop.eye) for at in (start, hit))
        if here is None or there is None:
            continue
        ends = [(round(x), round(y)) for x, y, _ in (here, there)]
        cv2.line(picture, *ends, _FLOW, 1, cv2.LINE_AA)
        cv2.circle(picture, ends[1], 4, _FLOW, -1, cv2.LINE_AA)
        cv2.putText(picture, f"{cm:.0f} cm", (ends[1][0] + 9, ends[1][1] - 7), (30, 30, 30), _font, 17, 600)


def _ways(shop):
    """(the points along it from its first end, the amps that way) of every thing that current can run in."""
    cables = shop.cables()
    for name, device in shop.devices.items():
        amps = shop.reading(name).amps
        if name in shop.bodies:  # out of the battery's plus; into a motor's first end
            way = 1 if device.kind == "battery" else -1
            yield cables[f"{name}/{device.ends[0]}"][1][::way], amps
            yield cables[f"{name}/{device.ends[1]}"][1][::-way], amps
        elif device.kind == "wire":
            yield cables[name][1], amps
        elif shop.placed(name) and 1 < len(device.ends) < 4 and device.kind != "module":
            ends = list(legs(name))
            if device.kind == "switch":
                thrown = shop.state.thrown.get(name, ends[0])
                ends = [ends[0], ends[1]] if thrown == ends[0] else [ends[1], ends[-1]]
            yield np.array([shop.end_at(name, end) for end in (ends[0], ends[-1])]) + (0, 0, 0.8), amps


def _meter(picture, shop, name, see):
    """What a meter says, in its window, and over it how that went on in the last seconds."""
    x, y = shop.bodies[name]
    at = see((x + METER_FACE[0], y + METER_FACE[1], METER_FACE[2]))[0]
    if at is None:
        return
    cm, how, read = at[2], shop.state.turned.get(name, "volts"), shop.meter(name)
    text = "fuse" if name in shop.state.burnt else "----" if read is None else _scaled(*read)
    size = round(1.9 * cm)
    wide = cv2.getTextSize((9999, 99), text, (0, 50), _font, size, 600)[2]
    cv2.putText(picture, text, (at[0] - wide // 2, at[1] + round(0.45 * cm)), (30, 34, 30), _font, size, 600)
    under = see((x, y - 2.4, METER_FACE[2]))[0]
    wide = cv2.getTextSize((9999, 99), how, (0, 50), _font, round(1.2 * cm), 500)[2]
    cv2.putText(picture, how, (under[0] - wide // 2, under[1] + round(0.3 * cm)), (30, 34, 30), _font,
                round(1.2 * cm), 500)
    trace = shop.trace.get(name, ())
    if len(trace) < 2 or how == "ohms":
        return
    seconds, values = np.array(trace).T
    seen = seconds > seconds[-1] - _TRACE_S
    seconds, values = seconds[seen], values[seen]
    low, high = min(values.min(), 0.0), max(values.max(), 0.0)
    if high - low < 1e-4:
        return
    left, right, down = at[0] - round(5.2 * cm), at[0] + round(5.2 * cm), at[1] - round(4.6 * cm)
    up = down - round(_TRACE_HIGH * cm)
    if up < 0 or left < 0 or right >= picture.shape[1]:
        return
    piece = picture[up:down, left:right]
    piece[:] = (38, 34, 30)
    across = (1 + (seconds - seconds[-1]) / _TRACE_S) * (right - left - 9) + 4
    heights = (down - up - 8 - round(1.2 * cm)) * (1 - (values - low) / (high - low)) + 4 + round(1.2 * cm)
    cv2.polylines(piece, [np.column_stack((across, heights)).round().astype(np.int32)], False, (120, 220, 130), 1,
                  cv2.LINE_AA)
    unit = read[1] if read else ""
    cv2.putText(piece, _scaled(high, unit), (6, round(1.1 * cm)), (200, 200, 196), _font, round(0.9 * cm), 400)


def _scaled(value, unit):
    """A reading as a meter shows it."""
    if unit == "ohm":
        return "open" if value > 2e7 else f"{value / 1e6:.2f} M" if value >= 1e6 else (
            f"{value / 1e3:.2f} k" if value >= 1e3 else f"{value:.0f} \u03a9")
    if unit == "A":
        return f"{value:.2f} A" if abs(value) >= 0.5 else f"{value * 1000:.2f} mA"
    return f"{value:.2f} {unit}"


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
