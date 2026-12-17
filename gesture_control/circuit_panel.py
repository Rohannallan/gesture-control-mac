"""The glass at the top of the electronics bench: the lesson, or for one who knows his way the instruments.

Display only; what can be pinched on it is CircuitShop.buttons. Sizes are for a screen 980 high.
"""

import cv2
import numpy as np

from gesture_control.circuit import LED_MOST_A, RESISTOR_MOST_W
from gesture_control.circuit_lesson import STEPS, TITLE
from gesture_control.circuit_parts import BY_NAME
from gesture_control.circuit_shop import BUTTONS

_PLACE = -0.98, 0.43, 0.98, 0.96  # left, low, right, high, in halves of the screen's height from its middle
_GLASS, _EDGE = (26, 19, 13), (120, 92, 62)  # BGR
_WHITE, _SOFT, _DIM, _BLUE = (246, 242, 238), (214, 204, 192), (158, 144, 128), (236, 190, 120)
_AMBER, _RED = (90, 188, 255), (96, 104, 255)
_NAMES = {"next": "Next", "expert": "Expert mode", "lesson": "Learner mode"}


class Panel:
    """Keeps what it has drawn until something on it changes: words take long to draw."""

    def __init__(self):
        self._font, self._made, self._glass = cv2.FontFace("sans"), None, None
        self._unit = 1.0  # pixels for each of a screen 980 high

    def over(self, picture, shop, pointed):
        """Draws it on the picture. `pointed`: the buttons a hand is on."""
        h, w = picture.shape[:2]
        left, top, right, low = _box(_PLACE, w, h)
        taught = shop.lesson is not None
        what = h, w, tuple(sorted(pointed)), taught, (_lesson if taught else _instruments)(shop)
        if what != self._made:
            self._made, self._unit = what, h / 980
            self._glass = np.zeros((low - top, right - left, 3), np.uint8)
            self._glass[:] = _GLASS
            (self._draw_lesson if taught else self._draw_instruments)(*what[-1])
            for name in shop.buttons():
                x, y, x2, y2 = _box(BUTTONS[name], w, h)
                answer = name.startswith("answer")
                words = f"{name[-1]}   {shop.lesson.step.asks[int(name[-1]) - 1]}" if answer else _NAMES[name]
                self._button(words, (x - left, y - top, x2 - left, y2 - top), name in pointed,
                             strong=answer or name == "next")
            cv2.rectangle(self._glass, (0, 0), (right - left - 1, low - top - 1), _EDGE, 1, cv2.LINE_AA)
        piece = picture[top:low, left:right]
        cv2.addWeighted(piece, 0.18, self._glass, 0.94, 0, dst=piece)

    def _draw_lesson(self, at, title, do, why, trouble):
        self._words(f"{TITLE}   {at + 1} of {len(STEPS)}", 24, 34, 15, _BLUE, 500)
        across, gap = 700 / len(STEPS), 4
        for i in range(len(STEPS)):
            x, colour = 24 + i * across, _BLUE if i < at else _WHITE if i == at else (70, 56, 42)
            cv2.line(self._glass, self._at(x, 48), self._at(x + across - gap, 48), colour,
                     max(round(2 * self._unit), 1))
        self._words(title, 24, 88, 29, _WHITE, 600)
        y = self._several(do, 24, 120, 19, _AMBER, 500, 900)
        if trouble:
            self._several(trouble, 24, y + 6, 16, _RED, 500, 740)
        else:
            self._several(why, 24, y + 6, 15.5, _SOFT, 400, 740)

    def _draw_instruments(self, power, rows):
        self._words("Instruments", 24, 34, 15, _BLUE, 500)
        self._words(power, 24, 72, 27, _WHITE, 600)
        if not rows:
            self._words("Nothing is on the board yet. What you put in shows its volts, current and heat here.",
                        24, 112, 16, _SOFT)
        for i, (name, volts, amps, watts, share) in enumerate(rows):
            x, y = 24 + 306 * (i // 5), 108 + 28 * (i % 5)
            colour = _RED if share is not None and share > 1 else _SOFT
            self._words(name, x, y, 14.5, colour, 500)
            self._words(f"{volts}   {amps}   {watts}", x + 136, y, 14.5, colour)
            if share is not None:  # how much of what it can take
                cv2.line(self._glass, self._at(x, y + 7), self._at(x + 270, y + 7), (60, 48, 36), 1)
                cv2.line(self._glass, self._at(x, y + 7), self._at(x + 270 * min(share, 1), y + 7),
                         _RED if share > 1 else _BLUE, max(round(2 * self._unit), 1))

    def _at(self, x, y):
        return round(x * self._unit), round(y * self._unit)

    def _words(self, text, x, y, size, colour, weight=400):
        cv2.putText(self._glass, text, self._at(x, y), colour, self._font, round(size * self._unit), weight)

    def _wide(self, text, size, weight):
        return cv2.getTextSize((9999, 99), text, (0, 50), self._font, round(size * self._unit), weight)[2] / self._unit

    def _several(self, text, x, y, size, colour, weight, wide):
        """Words on as many lines as they need. Where the next line would be."""
        line = ""
        for word in text.split():
            if line and self._wide(f"{line} {word}", size, weight) > wide:
                self._words(line, x, y, size, colour, weight)
                line, y = "", y + size * 1.4
            line = f"{line} {word}".strip()
        self._words(line, x, y, size, colour, weight)
        return y + size * 1.4

    def _button(self, words, box, pointed, strong):
        left, top, right, low = box
        fill = (112, 78, 40) if pointed else (62, 46, 30) if strong else (38, 29, 20)
        cv2.rectangle(self._glass, (left, top), (right, low), fill, -1)
        cv2.rectangle(self._glass, (left, top), (right, low), _WHITE if pointed else _BLUE if strong else _EDGE, 1)
        size, weight = (16, 600) if strong else (14, 500)
        x = (left + right) / 2 / self._unit - self._wide(words, size, weight) / 2
        self._words(words, x, (top + low) / 2 / self._unit + size * 0.36, size, _WHITE if strong else _SOFT, weight)


def _box(place, w, h):
    left, low, right, high = place
    return (round(w / 2 + left * h / 2), round(h / 2 - high * h / 2), round(w / 2 + right * h / 2),
            round(h / 2 - low * h / 2))


def _lesson(shop):
    lesson, step = shop.lesson, shop.lesson.step
    return lesson.at, step.title, lesson.words(step.do), lesson.words(step.why), lesson.trouble()


def _instruments(shop):
    rows = []
    for name, device in BY_NAME.items():
        if device.kind == "battery" or not shop.placed(name):
            continue
        reading = shop.readings[name]
        share = (reading.amps / LED_MOST_A if device.kind == "led" else reading.watts / RESISTOR_MOST_W
                 if device.kind == "resistor" else None)
        read = f"{reading.volts:.2f} V", f"{reading.amps * 1000:.1f} mA", f"{reading.watts * 1000:.0f} mW"
        if name in shop.state.burnt:
            read = "burnt out", "", ""
        rows.append((name.replace(" resistor", "").replace("led", "LED"), *read,
                     share and round(max(share, 0.0), 2)))
    out = shop.readings["battery"]
    power = f"{out.volts:.2f} V    {out.amps * 1000:.1f} mA    {out.watts:.2f} W" if shop.state.on else "Power off"
    return power, tuple(rows)
