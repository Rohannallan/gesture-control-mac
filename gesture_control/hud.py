"""The HUD: the camera preview drawn as a hacker's heads-up display. The h key switches to the debug view.

This module only draws. Every number on the HUD is one the pipeline measured. A missing value
is drawn as "--", never as a made-up number, and the person card says only what face_id.py
decided. It runs on the preview (main) thread, so it never delays the cursor. The glitches are
decoration, and they stop while an urgent card is on screen, so it stays readable.
"""

import math
import random
import time
from collections import deque
from dataclasses import dataclass
from pathlib import Path
from typing import Optional

import cv2
import numpy as np

from gesture_control.config import MIDDLE_CLEAR, PINCH_ENTER, SCROLL_ENTER
from gesture_control.perception import (
    CHIN, FACE_LEFT, FACE_RIGHT, FOREHEAD, HAND_CONNECTIONS, INDEX_TIP, MIDDLE_TIP, NOSE, POSE_CONNECTIONS,
    THUMB_TIP, WRIST,
)

HEIGHT = 720  # the camera picture is scaled to this height, so the panels have room around the person
_MONO = Path("/System/Library/Fonts/SFNSMono.ttf")
FONT = cv2.FontFace(str(_MONO) if _MONO.exists() else "sans")

# Colours, BGR.
WHITE = (255, 255, 255)
BLACK = (0, 0, 0)
GREY = (150, 150, 150)
DIM = (70, 70, 70)
MAGENTA = (214, 43, 255)
CYAN = (255, 236, 0)
YELLOW = (59, 255, 245)
RED = (77, 46, 255)
GREEN = (140, 255, 60)

_BOOT_S = 1.4  # the "establishing link" intro when the window opens
_GLITCH_S = 0.12
_GLITCH_GAP_S = (4.0, 9.0)
_HISTORY = 90  # frames kept for the sparklines
_PERSON_COLOUR = {"named": GREEN, "checking": CYAN, "unknown": YELLOW, "uncertain": YELLOW, "body_only": YELLOW}


@dataclass(frozen=True)
class HudFacts:
    """What the HUD shows besides the hands. Each value is measured, or None when it was not."""

    vertical: str
    camera_fps: float
    processed_fps: float
    infer_ms: Optional[float]
    latency_ms: Optional[float]
    tracks: int
    clicks: int
    double_clicks: int
    mode: str
    index_ratio: Optional[float]
    middle_ratio: Optional[float]
    control: bool
    clicking: bool
    drag: bool
    intent: tuple  # (name, score) pairs, scores from intent.py's rules
    yaw: Optional[float] = None
    pitch: Optional[float] = None
    roll: Optional[float] = None
    distance: Optional[float] = None
    face: Optional[tuple] = None  # the five face points (perception.NOSE ...) as (x, y) fractions
    person: Optional[str] = None  # who is in view, in face_id's words
    person_state: Optional[str] = None
    person_score: Optional[float] = None
    posture: Optional[str] = None
    recording: Optional[tuple] = None  # (name, frames, dropped)
    context: tuple = ()  # the lines below the debug lines: Ruby, the lab, the medical layer, cards


def finite(value):
    """The value, or None when it is missing or not a number."""
    return value if value is not None and math.isfinite(value) else None


class Hud:
    """Draws one frame at a time. Its state (sparklines, glitch timing, the clock) is the preview's own."""

    def __init__(self, clock=time.monotonic, rng=None):
        self._clock = clock
        self._start = clock()
        self._rng = rng or random.Random()
        self._next_glitch = self._start + self._rng.uniform(*_GLITCH_GAP_S)
        self._glitch_until = 0.0
        self._last_control = None
        self._infer = deque(maxlen=_HISTORY)
        self._latency = deque(maxlen=_HISTORY)
        self._grade_mask = None

    def render(self, frame, hands, banner, facts, body=None):
        """Return the HUD picture for one camera frame.

        hands: (landmarks, HandState, owns_cursor) per hand, as diagnostics.draw_overlay takes them.
        banner: diagnostics.control_banner's (text, colour), or None when the controls are hidden.
        body: the pose observation to draw, or None.
        """
        now = self._clock()
        scale = HEIGHT / frame.shape[0]
        canvas = cv2.resize(frame, (round(frame.shape[1] * scale), HEIGHT), interpolation=cv2.INTER_LINEAR)
        self._grade(canvas)
        if facts.infer_ms is not None:
            self._infer.append(facts.infer_ms)
        self._latency.append(facts.latency_ms)
        if self._last_control is not None and facts.control != self._last_control:
            self._glitch_until = now + 2 * _GLITCH_S  # a flicker says the mode changed
        self._last_control = facts.control
        urgent = any(line.startswith("URGENT") for line in facts.context)

        if body is not None:
            _body(canvas, body)
        _face(canvas, facts, now)
        for landmarks, state, owns in hands:
            _hand(canvas, landmarks, state, owns, now)
        self._title(canvas, facts, now)
        _status(canvas, banner, facts, now)
        self._telemetry(canvas, facts)
        _gesture(canvas, facts)
        _feed(canvas, facts)
        _keys(canvas)
        if urgent:
            _urgent(canvas, facts.context)
        else:
            self._glitch(canvas, now)
        if now - self._start < _BOOT_S:
            _boot(canvas, (now - self._start) / _BOOT_S)
        return canvas

    # --- the picture ---------------------------------------------------------------------
    def _grade(self, canvas):
        """Mute the colours and add scanlines and a vignette, so the neon reads on top."""
        h, w = canvas.shape[:2]
        if self._grade_mask is None or self._grade_mask.shape[:2] != (h, w):
            ys, xs = np.mgrid[0:h, 0:w].astype(np.float32)
            r = np.hypot((xs - w / 2) / (w / 2), (ys - h / 2) / (h / 2))
            vignette = np.clip(1.15 - 0.45 * r * r, 0.35, 1.0)
            scan = np.where(ys.astype(int) % 3 == 0, 0.78, 1.0)
            self._grade_mask = cv2.merge([(255 * vignette * scan).astype(np.uint8)] * 3)
        grey = cv2.cvtColor(cv2.cvtColor(canvas, cv2.COLOR_BGR2GRAY), cv2.COLOR_GRAY2BGR)
        cv2.addWeighted(canvas, 0.55, grey, 0.45, -8, dst=canvas)
        cv2.multiply(canvas, self._grade_mask, dst=canvas, scale=1 / 255)

    def _glitch(self, canvas, now):
        if now >= self._next_glitch:
            self._glitch_until = now + _GLITCH_S
            self._next_glitch = now + self._rng.uniform(*_GLITCH_GAP_S)
        if now >= self._glitch_until:
            return
        h, w = canvas.shape[:2]
        for _ in range(self._rng.randint(2, 5)):
            top = self._rng.randrange(0, h - 8)
            band = canvas[top:top + self._rng.randint(3, 28)]
            band[:] = np.roll(band, self._rng.randint(-40, 40), axis=1)
            band[:, :, self._rng.randrange(3)] = 255 - band[:, :, self._rng.randrange(3)] // 2
        for _ in range(self._rng.randint(3, 8)):
            x, y = self._rng.randrange(w - 30), self._rng.randrange(h - 12)
            cv2.rectangle(canvas, (x, y), (x + self._rng.randint(6, 30), y + self._rng.randint(3, 12)),
                          self._rng.choice((MAGENTA, CYAN, WHITE)), -1)

    # --- the panels ----------------------------------------------------------------------
    def _title(self, canvas, facts, now):
        jitter = self._rng.randint(-3, 3) if now < self._glitch_until else 0
        _slab(canvas, 14, 12, 300, 62)
        glitch_text(canvas, "GESTURELAYER", (26 + jitter, 44), 26, 800)
        elapsed = int(now - self._start)
        clock = f"{elapsed // 3600:02d}:{elapsed % 3600 // 60:02d}:{elapsed % 60:02d}"
        text(canvas, f"// {facts.vertical.upper()} LINK  ::  UP {clock}", (26, 64), GREY, 12, 600)
        _pixels(canvas, 270, 22, now)

    def _telemetry(self, canvas, facts):
        x, y, w = 14, 92, 250
        rows = (
            ("CAM", _number(facts.camera_fps, "{:.1f}", "FPS")),
            ("PROC", _number(facts.processed_fps, "{:.1f}", "FPS")),
            ("INFER", _number(facts.infer_ms, "{:.1f}", "MS")),
            ("LATENCY", _number(facts.latency_ms, "{:.0f}", "MS")),
            ("TRACKS", str(facts.tracks)),
            ("CLICKS", f"{facts.clicks}  (x2 {facts.double_clicks})"),
        )
        height = 34 + 20 * len(rows) + 46
        panel(canvas, x, y, w, height, "SYS::TELEMETRY", CYAN)
        for i, (name, value) in enumerate(rows):
            text(canvas, name, (x + 12, y + 46 + 20 * i), GREY, 13, 600)
            text(canvas, value, (x + w - 12, y + 46 + 20 * i), WHITE, 13, 700, cv2.PUT_TEXT_ALIGN_RIGHT)
        top = y + 46 + 20 * len(rows) - 6
        text(canvas, "INFER", (x + 12, top + 18), DIM, 10, 600)
        sparkline(canvas, list(self._infer), (x + 52, top + 4, w - 64, 32), CYAN)


def _status(canvas, banner, facts, now):
    """Top right: is this program moving the mouse? The one thing to read at a glance."""
    right = canvas.shape[1] - 14
    y = 14
    if banner is not None:
        words, _ = banner
        if words == "MOUSE CONTROL ON":
            fill, ink = GREEN, BLACK
        elif words == "MOUSE CONTROL OFF":
            fill, ink = None, GREY
        else:
            fill, ink = (RED if int(now * 3) % 2 else (40, 20, 140)), WHITE
        (tw, _), _ = _size(words, 15, 800)
        left = right - tw - 34
        if fill is None:
            cv2.rectangle(canvas, (left, y), (right, y + 34), GREY, 1)
        else:
            cv2.rectangle(canvas, (left, y), (right, y + 34), fill, -1)
        cv2.rectangle(canvas, (left + 8, y + 13), (left + 15, y + 20), ink, -1)
        text(canvas, words, (left + 24, y + 23), ink, 15, 800)
        y += 42
        chips = (("CLICK", facts.clicking), ("DRAG", facts.drag))
        x = right
        for name, on in reversed(chips):
            (tw, _), _ = _size(name, 11, 700)
            x -= tw + 16
            cv2.rectangle(canvas, (x, y), (x + tw + 12, y + 20), MAGENTA if on else DIM, -1 if on else 1)
            text(canvas, name, (x + 6, y + 15), BLACK if on else GREY, 11, 700)
            x -= 6
        y += 28
    if facts.recording:
        name, frames, dropped = facts.recording
        if int(now * 2) % 2:
            cv2.circle(canvas, (right - 8, y + 9), 6, RED, -1)
        words = f"REC {name}  {frames}F" + (f"  DROPPED {dropped}" if dropped else "")
        text(canvas, words, (right - 22, y + 14), RED, 12, 700, cv2.PUT_TEXT_ALIGN_RIGHT)


def _gesture(canvas, facts):
    w = 250
    x, y = canvas.shape[1] - 14 - w, 128
    panel(canvas, x, y, w, 300, "GESTURE::LINK", MAGENTA)
    mode = facts.mode.upper()
    colour = MAGENTA if mode.startswith(("PINCH", "HOLD", "DRAG")) else CYAN if mode.startswith("SCROLL") else WHITE
    glitch_text(canvas, mode.split(" (")[0], (x + 12, y + 58), 24, 800, colour)
    if " (" in mode:
        text(canvas, "(" + mode.split(" (", 1)[1], (x + 12, y + 76), GREY, 11, 600)
    top = y + 96
    _meter(canvas, x + 12, top, w - 24, "INDEX", facts.index_ratio, ((PINCH_ENTER, MAGENTA), (MIDDLE_CLEAR, DIM)))
    _meter(canvas, x + 12, top + 40, w - 24, "MIDDLE", facts.middle_ratio, ((SCROLL_ENTER, CYAN), (MIDDLE_CLEAR, DIM)))
    text(canvas, "INTENT", (x + 12, top + 88), GREY, 11, 700)
    for i, (name, score) in enumerate(facts.intent):
        row = top + 104 + 17 * i
        text(canvas, name.upper(), (x + 12, row + 9), GREY, 10, 600)
        segments(canvas, x + 76, row, w - 128, finite(score), MAGENTA if name == "click" else CYAN)
        text(canvas, _number(score, "{:.2f}"), (x + w - 12, row + 9), WHITE, 10, 700, cv2.PUT_TEXT_ALIGN_RIGHT)


def _meter(canvas, x, y, w, name, ratio, marks):
    """A finger's distance from the thumb, in hand sizes, with the thresholds marked."""
    ratio = finite(ratio)
    text(canvas, name, (x, y + 10), GREY, 11, 700)
    text(canvas, _number(ratio, "{:.2f}"), (x + w, y + 10), WHITE, 11, 700, cv2.PUT_TEXT_ALIGN_RIGHT)
    segments(canvas, x, y + 16, w, None if ratio is None else min(ratio, 1.0), WHITE)  # 1 hand size fills it
    for value, colour in marks:
        mx = x + round(w * value)
        cv2.line(canvas, (mx, y + 13), (mx, y + 30), colour, 2)


def _feed(canvas, facts):
    """Bottom left: what Ruby, the lab and the medical layer say, and who is in view."""
    lines = [line for line in facts.context if not line.startswith(("URGENT", "  "))][-6:]
    if facts.person is not None and facts.face is None:
        lines.insert(0, f"Person: {facts.person}")
    if not lines:
        return
    w, h = 470, 36 + 18 * len(lines)
    x, y = 14, canvas.shape[0] - 40 - h
    panel(canvas, x, y, w, h, "FEED", YELLOW)
    for i, line in enumerate(lines):
        text(canvas, "> " + _fit(line, w - 24, 12), (x + 12, y + 46 + 18 * i), WHITE, 12, 600)


def _keys(canvas):
    h, w = canvas.shape[:2]
    strip = canvas[h - 26:h]
    strip[:] = strip // 4
    cv2.line(canvas, (0, h - 26), (w, h - 26), DIM, 1)
    keys = "[M] MOUSE   [C] CLICK   [D] DRAG   [X] DETAIL   [H] DEBUG VIEW   [R] RESET   [Q] QUIT"
    text(canvas, keys, (14, h - 9), GREY, 11, 600)


def _urgent(canvas, context):
    """An urgent card, large and steady in the middle. Nothing glitches while it shows."""
    start = next(i for i, line in enumerate(context) if line.startswith("URGENT"))
    card = [context[start]] + [line for line in context[start + 1:] if line.startswith("  ")]
    h, w = canvas.shape[:2]
    width = min(w - 120, 720)
    wrapped = []
    for line in card:
        wrapped.extend(wrap(line.strip(), width - 40, 15))
    height = 60 + 24 * len(wrapped)
    x, y = (w - width) // 2, max(90, (h - height) // 2)
    region = canvas[y:y + height, x:x + width]
    region[:] = region // 6
    cv2.rectangle(canvas, (x, y), (x + width, y + height), RED, 2)
    cv2.rectangle(canvas, (x, y), (x + width, y + 34), RED, -1)
    text(canvas, wrapped[0], (x + 20, y + 24), WHITE, 17, 800)
    for i, line in enumerate(wrapped[1:]):
        text(canvas, line, (x + 20, y + 64 + 24 * i), WHITE, 15, 600)


def _boot(canvas, progress):
    h, w = canvas.shape[:2]
    canvas[:] = (canvas.astype(np.float32) * (0.25 + 0.75 * progress)).astype(np.uint8)
    glitch_text(canvas, "ESTABLISHING LINK", (w // 2, h // 2 - 10), 30, 800, align=cv2.PUT_TEXT_ALIGN_CENTER)
    segments(canvas, w // 2 - 160, h // 2 + 12, 320, progress, MAGENTA)


# --- the person ------------------------------------------------------------------------
def _hand(canvas, landmarks, state, owns, now):
    if len(landmarks) < 21:
        return
    h, w = canvas.shape[:2]
    pts = [(int(p.x * w), int(p.y * h)) for p in landmarks]
    bone = CYAN if owns else GREY
    for a, b in HAND_CONNECTIONS:
        cv2.line(canvas, pts[a], pts[b], bone, 3, cv2.LINE_AA)
        cv2.line(canvas, pts[a], pts[b], WHITE if owns else DIM, 1, cv2.LINE_AA)
    for i, (px, py) in enumerate(pts):
        side = 4 if i in (THUMB_TIP, INDEX_TIP, MIDDLE_TIP, 16, 20) else 2
        cv2.rectangle(canvas, (px - side, py - side), (px + side, py + side), WHITE if owns else GREY, -1)
    facts = state.facts
    if facts.pinched:
        cv2.line(canvas, pts[THUMB_TIP], pts[INDEX_TIP], MAGENTA, 4, cv2.LINE_AA)
    if facts.scrolling:
        cv2.line(canvas, pts[THUMB_TIP], pts[MIDDLE_TIP], CYAN, 4, cv2.LINE_AA)
    xs, ys = [p[0] for p in pts], [p[1] for p in pts]
    box = (min(xs) - 18, min(ys) - 18, max(xs) + 18, max(ys) + 18)
    brackets(canvas, box, MAGENTA if owns else GREY, 14, 2)
    tag = f"{state.track_id.upper()} :: {'CURSOR' if owns else 'AUX'}"
    _tag(canvas, tag, (box[0], box[1] - 6), MAGENTA if owns else DIM)
    if owns:
        reticle(canvas, pts[INDEX_TIP if not facts.pinched else THUMB_TIP], now, MAGENTA if facts.pinched else YELLOW)
    text(canvas, "WRIST", (pts[WRIST][0] + 8, pts[WRIST][1] + 16), bone, 10, 700)


def _face(canvas, facts, now):
    """The person card. Without a face in view it is not drawn (the feed says who is there)."""
    if facts.face is None:
        return
    h, w = canvas.shape[:2]
    pts = [(int(x * w), int(y * h)) for x, y in facts.face]
    xs = [pts[i][0] for i in (FACE_LEFT, FACE_RIGHT, NOSE)]
    ys = [pts[i][1] for i in (FOREHEAD, CHIN, NOSE)]
    pad = max(12, (max(xs) - min(xs)) // 5)
    box = (min(xs) - pad, min(ys) - 2 * pad, max(xs) + pad, max(ys) + pad)
    colour = _PERSON_COLOUR.get(facts.person_state, WHITE)
    brackets(canvas, box, colour, 18, 2)
    for i in (NOSE, FOREHEAD, CHIN, FACE_LEFT, FACE_RIGHT):
        cv2.rectangle(canvas, (pts[i][0] - 2, pts[i][1] - 2), (pts[i][0] + 2, pts[i][1] + 2), colour, -1)
    if facts.person_state == "checking":  # a scan line sweeps the face while it is being checked
        sy = box[1] + int((now * 1.5 % 1.0) * (box[3] - box[1]))
        cv2.line(canvas, (box[0], sy), (box[2], sy), CYAN, 1)

    card_w = 230
    rows = [
        ("POSTURE", facts.posture or "--"),
        ("YAW/PIT", f"{_number(facts.yaw, '{:+.0f}')} / {_number(facts.pitch, '{:+.0f}')}"),
        ("ROLL", _number(facts.roll, "{:+.0f}", "DEG")),
        ("DIST", _number(facts.distance, "{:.2f}", "FH")),
    ]
    if facts.person_score is not None:
        rows.insert(0, ("MATCH", f"{facts.person_score:.2f}"))
    card_h = 58 + 17 * len(rows)
    # Beside the face, on whichever side has room; below the side panels where it would cover them.
    cx = box[2] + 30 if box[2] + 30 + card_w <= w - 14 else box[0] - 30 - card_w
    cx = int(min(max(cx, 14), w - 14 - card_w))
    cy = max(box[1] - 10, 96)
    if cx < 270:
        cy = max(cy, 300)
    if cx + card_w > w - 270:
        cy = max(cy, 440)
    cy = int(min(cy, h - 60 - card_h))
    anchor = (box[2], box[1]) if cx > box[2] else (box[0], box[1])
    cv2.line(canvas, anchor, (cx if cx > box[2] else cx + card_w, cy + 10), colour, 1, cv2.LINE_AA)
    region = canvas[cy:cy + card_h, cx:cx + card_w]
    region[:] = region // 5
    cv2.rectangle(canvas, (cx, cy), (cx + card_w, cy + 34), colour, -1)
    name = (facts.person or "--").upper()
    text(canvas, _fit(name, card_w - 20, 15), (cx + 10, cy + 23), BLACK, 15, 800)
    text(canvas, "PROFILE // LOCAL ONLY", (cx + 10, cy + 50), GREY, 10, 600)
    for i, (label, value) in enumerate(rows):
        row = cy + 70 + 17 * i
        text(canvas, label, (cx + 10, row), GREY, 11, 600)
        text(canvas, _fit(str(value).upper(), card_w - 100, 11), (cx + card_w - 10, row), WHITE, 11, 700,
             cv2.PUT_TEXT_ALIGN_RIGHT)


def _body(canvas, body):
    h, w = canvas.shape[:2]
    placed = {j.name: (int(j.landmark.x * w), int(j.landmark.y * h)) for j in body.joints if j.landmark is not None}
    for a, b in POSE_CONNECTIONS:
        if a in placed and b in placed:
            cv2.line(canvas, placed[a], placed[b], WHITE, 1, cv2.LINE_AA)
    for name, (px, py) in placed.items():
        cv2.rectangle(canvas, (px - 3, py - 3), (px + 3, py + 3), MAGENTA, -1)
        if name.endswith(("shoulder", "hip")):
            text(canvas, name.replace("_", " ").upper(), (px + 8, py - 6), WHITE, 9, 700)


# --- drawing pieces --------------------------------------------------------------------
def text(canvas, words, org, colour, size=13, weight=600, align=cv2.PUT_TEXT_ALIGN_LEFT):
    cv2.putText(canvas, words, (int(org[0]), int(org[1])), colour, FONT, size, weight, align)


def glitch_text(canvas, words, org, size, weight, colour=WHITE, align=cv2.PUT_TEXT_ALIGN_LEFT):
    """Text with a cyan and a magenta ghost either side: the split-channel look."""
    x, y = org
    text(canvas, words, (x - 2, y), CYAN, size, weight, align)
    text(canvas, words, (x + 2, y + 1), MAGENTA, size, weight, align)
    text(canvas, words, (x, y), colour, size, weight, align)


def _size(words, size, weight):
    box = cv2.getTextSize((0, 0), words, (0, 0), FONT, size, weight)
    return (box[2], box[3]), 0


def _fit(words, width, size):
    """Shorten to fit `width` pixels, with an ellipsis."""
    if _size(words, size, 600)[0][0] <= width:
        return words
    while words and _size(words + "…", size, 600)[0][0] > width:
        words = words[:-1]
    return words + "…"


def wrap(words, width, size):
    lines, line = [], ""
    for word in words.split():
        trial = f"{line} {word}".strip()
        if line and _size(trial, size, 600)[0][0] > width:
            lines.append(line)
            line = word
        else:
            line = trial
    return lines + [line] if line else lines


def _slab(canvas, x, y, w, h):
    region = canvas[y:y + h, x:x + w]
    region[:] = region // 4


def panel(canvas, x, y, w, h, title, accent):
    """A dark see-through box with corner brackets and a solid title tab."""
    _slab(canvas, x, y, w, h)
    brackets(canvas, (x, y, x + w, y + h), accent, 12, 2)
    (tw, _), _ = _size(title, 11, 800)
    cv2.rectangle(canvas, (x, y), (x + tw + 16, y + 20), accent, -1)
    text(canvas, title, (x + 8, y + 15), BLACK, 11, 800)
    for i in range(4):  # a row of pixels after the title, a signature of the style
        px = x + tw + 24 + 9 * i
        cv2.rectangle(canvas, (px, y + 8), (px + 5, y + 13), accent if i % 2 == 0 else DIM, -1)


def brackets(canvas, box, colour, length, thickness):
    x0, y0, x1, y1 = (int(v) for v in box)
    for cx, cy, dx, dy in ((x0, y0, 1, 1), (x1, y0, -1, 1), (x0, y1, 1, -1), (x1, y1, -1, -1)):
        cv2.line(canvas, (cx, cy), (cx + dx * length, cy), colour, thickness)
        cv2.line(canvas, (cx, cy), (cx, cy + dy * length), colour, thickness)


def _tag(canvas, words, org, colour):
    (tw, th), _ = _size(words, 11, 800)
    x, y = int(org[0]), int(org[1])
    cv2.rectangle(canvas, (x, y - 16), (x + tw + 12, y + 2), colour, -1)
    text(canvas, words, (x + 6, y - 2), BLACK, 11, 800)


def _pixels(canvas, x, y, now):
    """A small block of flickering pixels, the logo corner."""
    beat = int(now * 6)
    for row in range(4):
        for col in range(4):
            on = (row * 4 + col + beat) % 5 in (0, 2)
            cv2.rectangle(canvas, (x + 7 * col, y + 7 * row), (x + 7 * col + 5, y + 7 * row + 5),
                          MAGENTA if on else DIM, -1)


def segments(canvas, x, y, w, value, colour):
    """A bar made of blocks. `value` from 0 to 1; None draws an empty bar."""
    count = max(1, w // 8)
    lit = 0 if value is None else round(max(0.0, min(1.0, value)) * count)
    for i in range(count):
        cv2.rectangle(canvas, (x + 8 * i, y), (x + 8 * i + 5, y + 10), colour if i < lit else DIM, -1)


def sparkline(canvas, values, area, colour):
    x, y, w, h = area
    values = [v for v in values if v is not None]
    if len(values) < 2:
        return
    top = max(max(values), 1e-6)
    step = w / (len(values) - 1)
    points = np.array([(x + i * step, y + h - h * v / top) for i, v in enumerate(values)], np.int32)
    cv2.polylines(canvas, [points], False, colour, 1, cv2.LINE_AA)
    text(canvas, f"{top:.0f}", (x + w, y + 8), DIM, 9, 600, cv2.PUT_TEXT_ALIGN_RIGHT)


def reticle(canvas, point, now, colour):
    """Turning arcs around the point that drives the cursor."""
    angle = (now * 120) % 360
    for start in (0, 120, 240):
        cv2.ellipse(canvas, point, (15, 15), angle, start, start + 70, colour, 2, cv2.LINE_AA)
    x, y = point
    for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1)):
        cv2.line(canvas, (x + 20 * dx, y + 20 * dy), (x + 26 * dx, y + 26 * dy), colour, 2)


def _number(value, pattern, unit=""):
    value = finite(value)
    if value is None:
        return "--"
    return pattern.format(value) + (f" {unit}" if unit else "")
