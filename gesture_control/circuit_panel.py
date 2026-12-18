"""The card at the top of the electronics bench: the lesson, or for one who knows his way the instruments.

Display only; what can be pinched on it is CircuitShop.buttons. Sizes are for a screen 980 high.
"""

import cv2
import numpy as np

from gesture_control.circuit import FAR_CM, LED_MOST_A, RESISTOR_MOST_W, SONAR_CM
from gesture_control.circuit_courses import COURSES
from gesture_control.circuit_parts import label
from gesture_control.circuit_sense import turns
from gesture_control.circuit_shop import BUTTONS

_PLACE = -0.98, 0.43, 0.98, 0.96  # left, low, right, high, in halves of the screen's height from its middle
_CARD, _EDGE, _FAINT = (244, 248, 249), (186, 190, 192), (216, 220, 222)  # BGR
_INK, _SOFT, _DO, _RED = (34, 32, 30), (84, 80, 76), (150, 84, 20), (40, 40, 200)
_NAMES = {"next": "Next", "expert": "Expert mode", "lesson": "Learner mode", "lessons": "Lessons",
          "slow": "Slow motion",
          "projects": "Projects",
          "rewind": "Rewind 5 s", "code": "Program", "floor": "Let it drive"}
_ROWS, _COLUMNS = 5, 3
_LINES, _LINE = 26, 17  # of a program, and how high each is


class Panel:
    """Keeps what it has drawn until something on it changes: words take long to draw."""

    def __init__(self):
        self._font, self._made, self._card = cv2.FontFace("sans"), None, None
        self._unit = 1.0  # pixels for each of a screen 980 high

    def over(self, picture, shop, pointed):
        """Draws it on the picture. `pointed`: the buttons a hand is on."""
        h, w = picture.shape[:2]
        left, top, right, low = _box(_PLACE, w, h)
        taught = shop.lesson is not None
        shelf = tuple(shop.shelf or ())
        choosing = tuple(sorted(shop.learnt)) if shop.choosing else None
        code = None if shop.program is None or shelf or taught else _code(shop)
        what = h, w, tuple(sorted(pointed)), taught, shelf, choosing, code, (_lesson if taught else _instruments)(shop)
        if choosing is not None:
            low = _box(BUTTONS[f"course {len(COURSES)}"], w, h)[3] + round(18 * h / 980)
        elif shelf:
            low = _box(BUTTONS[f"shelf {len(shelf)}"], w, h)[3] + round(18 * h / 980)
        elif code:
            low = top + round((98 + _LINE * max(len(code[1]), 8)) * h / 980)
        elif not taught:  # no taller than what is on it
            low = top + round((104 + 28 * min(max(len(what[-1][1]), 1), _ROWS)) * h / 980)
        if what != self._made:
            self._made, self._unit = what, h / 980
            self._card = np.zeros((low - top, right - left, 3), np.uint8)
            self._card[:] = _CARD
            if choosing is not None:
                self._words(f"The lessons, {len(choosing)} of {len(COURSES)} done. Pinch one to begin it", 24, 34, 15,
                            _DO, 500)
            elif shelf:
                self._words("Your projects. Pinch one to open it", 24, 34, 15, _DO, 500)
            elif code:
                self._draw_code(*code)
            else:
                (self._draw_lesson if taught else self._draw_instruments)(*what[-1])
            for name in shop.buttons():
                x, y, x2, y2 = _box(BUTTONS[name], w, h)
                if name.startswith("course"):
                    self._course(int(name[7:]), choosing, (x - left, y - top, x2 - left, y2 - top), name in pointed)
                    continue
                if name.startswith("shelf"):
                    self._project(*shelf[int(name[6:]) - 1], (x - left, y - top, x2 - left, y2 - top), name in pointed)
                    continue
                answer = name.startswith("answer")
                words = f"{name[-1]}   {shop.lesson.step.asks[int(name[-1]) - 1]}" if answer else (
                    "Instruments" if name == "projects" and shelf or name == "code" and code else "Normal speed"
                    if name == "slow"
                    and shop.pace != 1.0 else "Back to the table" if name == "floor" and shop.on_floor
                    else _NAMES[name])
                self._button(words, (x - left, y - top, x2 - left, y2 - top), name in pointed,
                             strong=answer or name == "next")
            cv2.rectangle(self._card, (0, 0), (right - left - 1, low - top - 1), _EDGE, 1, cv2.LINE_AA)
        piece = picture[top:low, left:right]
        piece[:] = self._card

    def _draw_lesson(self, course, at, title, do, why, trouble):
        steps = len(course.steps)
        self._words(f"Lesson {COURSES.index(course) + 1}: {course.title}   {at + 1} of {steps}", 24, 34, 15, _DO, 500)
        across, gap = 700 / steps, 4
        for i in range(steps):
            x, colour = 24 + i * across, _DO if i <= at else _FAINT
            cv2.line(self._card, self._at(x, 48), self._at(x + across - gap, 48), colour,
                     max(round(2 * self._unit), 1))
        self._words(title, 24, 88, 29, _INK, 600)
        y = self._several(do, 24, 120, 19, _DO, 500, 900)
        if trouble:
            self._several(trouble, 24, y + 6, 16, _RED, 500, 740)
        else:
            self._several(why, 24, y + 6, 15.5, _SOFT, 400, 740)

    def _draw_instruments(self, power, rows, head, _):
        self._words(head, 24, 34, 15, _DO, 500)
        self._words(power, 24, 72, 27, _INK, 600)
        if not rows:
            self._words("Take a part out of the box with a pinch, or ask for it. "
                        "What is in the board shows its numbers here.", 24, 112, 16, _SOFT)
        for i, (name, volts, amps, watts, share) in enumerate(rows):
            x, y = 24 + 306 * (i // _ROWS), 108 + 28 * (i % _ROWS)
            colour = _RED if share is not None and share > 1 else _SOFT
            self._words(name, x, y, 14.5, colour, 500)
            self._words(f"{volts}   {amps}   {watts}", x + 106, y, 14.5, colour)
            if share is not None:  # how much of what it can take
                cv2.line(self._card, self._at(x, y + 7), self._at(x + 270, y + 7), _FAINT, 1)
                cv2.line(self._card, self._at(x, y + 7), self._at(x + 270 * min(share, 1), y + 7),
                         _RED if share > 1 else _DO, max(round(2 * self._unit), 1))

    def _draw_code(self, board, lines, serial):
        """A program, and beside it what it has written."""
        self._words(f"The program on the {board}", 24, 34, 15, _DO, 500)
        self._words("Serial monitor", 640, 92, 14, _DO, 500)
        for i, line in enumerate(lines):
            note = line.lstrip().startswith("//")
            self._words(line.lstrip(), 24 + 9 * (len(line) - len(line.lstrip())), 84 + _LINE * i, 13.5,
                        _SOFT if note else _INK)
        for i, line in enumerate(serial):
            self._words(line, 640, 114 + _LINE * i, 13.5, _INK)

    def _at(self, x, y):
        return round(x * self._unit), round(y * self._unit)

    def _words(self, text, x, y, size, colour, weight=400):
        cv2.putText(self._card, text, self._at(x, y), colour, self._font, round(size * self._unit), weight)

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

    def _project(self, name, has, box, pointed):
        """One of his projects to open, with the space it is in and the modules it has."""
        left, top, right, low = box
        cv2.rectangle(self._card, (left, top), (right, low), (232, 240, 244) if pointed else (236, 240, 241), -1)
        cv2.rectangle(self._card, (left, top), (right, low), _DO if pointed else _EDGE, 1)
        x, y = left / self._unit + 14, top / self._unit
        space, _, last = name.rpartition("/")
        self._words(last, x, y + (23 if has or space else 33), 18, _INK, 600)
        if words := "    ".join(filter(None, (f"in {space}" if space else "", has))):
            while self._wide(words, 13.5, 400) > (right - left) / self._unit - 28:
                words = words.rstrip(".")[:-2] + "..."
            self._words(words, x, y + 43, 13.5, _SOFT)

    def _course(self, number, learnt, box, pointed):
        """A lesson to begin, with whether he has done it."""
        left, top, right, low = box
        course = COURSES[number - 1]
        cv2.rectangle(self._card, (left, top), (right, low), (232, 240, 244) if pointed else (236, 240, 241), -1)
        cv2.rectangle(self._card, (left, top), (right, low), _DO if pointed else _EDGE, 1)
        x, y = left / self._unit + 12, (top + low) / 2 / self._unit + 5.5
        self._words(f"{number}", x, y, 15, _DO, 600)
        title, room = course.title, (right - left) / self._unit - 92
        while self._wide(title, 15, 500) > room:
            title = title.rstrip(".")[:-2] + "..."
        self._words(title, x + 26, y, 15, _INK, 500)
        if course.title in learnt:
            self._words("done", right / self._unit - 48, y, 13.5, _DO, 600)

    def _button(self, words, box, pointed, strong):
        left, top, right, low = box
        fill = (120, 62, 10) if pointed else _DO if strong else _CARD
        cv2.rectangle(self._card, (left, top), (right, low), fill, -1)
        cv2.rectangle(self._card, (left, top), (right, low), _DO if pointed or strong else _EDGE, 1)
        size, weight = (16, 600) if strong else (14, 500)
        x = (left + right) / 2 / self._unit - self._wide(words, size, weight) / 2
        self._words(words, x, (top + low) / 2 / self._unit + size * 0.36, size,
                    _CARD if strong or pointed else _SOFT, weight)


def _box(place, w, h):
    left, low, right, high = place
    return (round(w / 2 + left * h / 2), round(h / 2 - high * h / 2), round(w / 2 + right * h / 2),
            round(h / 2 - low * h / 2))


def _lesson(shop):
    lesson, step = shop.lesson, shop.lesson.step
    return lesson.course, lesson.at, step.title, lesson.words(step.do), lesson.words(step.why), lesson.trouble()


def _code(shop):
    """(the Arduino, the lines of its program that there is room for, the last ones that it wrote)."""
    source = shop.programs()[shop.program].rstrip().split("\n")
    lines = source if len(source) <= _LINES else [*source[:_LINES - 1], f"// and {len(source) - _LINES + 1} more lines"]
    room = max(len(lines), 8) - 3
    wrote = [line for line in shop.boards.serial.get(shop.program, ()) if line][-room:]
    return shop.program, tuple(line[:88] for line in lines), tuple(line[:34] for line in wrote)


def _instruments(shop):
    rows, main = [], shop.fed_by()
    for name, device in shop.devices.items():
        if name == main or device.kind in ("wire", "meter", "connector") or not shop.placed(name):
            continue
        reading = shop.reading(name)
        share = (reading.amps / LED_MOST_A if device.kind == "led" else reading.watts / RESISTOR_MOST_W
                 if device.kind == "resistor" else None)
        read = (f"{abs(reading.volts):.2f} V", f"{abs(reading.amps) * 1000:.1f} mA",
                f"{abs(reading.watts) * 1000:.0f} mW")
        if device.kind == "motor":
            read = *read[:2], f"{turns(shop, name):.0f} rpm"
        elif device.kind == "servo":
            read = *read[:2], f"at {shop.state.memory.get(name, {}).get('angle', 90.0):.0f}\u00b0"
        elif device.kind == "distance sensor":
            far = shop.state.far.get(name, FAR_CM)
            read = f"{far:.0f} cm" if far <= SONAR_CM[1] else "nothing near", "", ""
        elif device.kind == "display":
            read = f"{sum(bar.startswith(name) for bar in shop.bars())} bars lit", "", ""
        if shop.burnt_in(name):
            read = "burnt out", "", ""
        rows.append((label(name), *read, share and round(max(share, 0.0), 2)))
    out, most = shop.readings[main], _ROWS * _COLUMNS
    if len(rows) > most:
        rows = [*rows[:most - 1], (f"and {len(rows) - most + 1} more", "", "", "", None)]
    power = f"{out.volts:.2f} V    {out.amps * 1000:.1f} mA    {out.watts:.2f} W" if shop.state.on else "Power off"
    pace = {1.0: "", 0.0: "   time stands still"}.get(shop.pace, f"   slow motion, {1 / (shop.pace or 1):.0f} times")
    name = f"The {shop.editing}, opened up: say store it when it is done" if shop.editing else (
        (shop.project or "Instruments").replace("/", "  /  "))
    return power, tuple(rows), f"{name}{pace}", shop.pace
