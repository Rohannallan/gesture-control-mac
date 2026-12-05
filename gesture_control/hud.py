"""The HUD: the camera picture with what Ruby sees laid over it in layers, after Watch Dogs 1.

Thin lines, wide-spaced capitals, labels on leader lines, a profile card beside the face
(owner, 5 December 2026; references in the `UI ` folder). Each layer is switched on and off on
command: l opens the layer menu, Tab cycles the presets, and Ruby (layers.py). The title, Ruby's
strip, whether the mouse is controlled and an urgent card are not layers: they always show.

This module only draws. What it shows is what the pipeline measured and what face_id decided;
a missing value is not drawn, never made up. It runs on the preview (main) thread, so it never
delays the cursor.
"""

import time
from dataclasses import dataclass
from pathlib import Path
from typing import Optional

import cv2
import numpy as np

from gesture_control import body_template, gpu3d
from gesture_control.diagnostics import mode as hand_mode
from gesture_control.layers import LAYERS, title
from gesture_control.perception import (
    FACE_RIGHT, FACE_TRIANGLES, FOREHEAD, HAND_CONNECTIONS, INDEX_MCP, INDEX_TIP, MIDDLE_MCP, MIDDLE_TIP, NOSE,
    PINKY_MCP, POSE_CONNECTIONS, THUMB_TIP, WRIST,
)

HEIGHT = 720  # the camera picture is scaled to this height, so thin lines and small type stay sharp


def _font(name, fallback):
    path = Path("/System/Library/Fonts") / name
    return cv2.FontFace(str(path) if path.exists() else fallback)


SANS = _font("SFNS.ttf", "sans")
MONO = _font("SFNSMono.ttf", "sans")

# Colours, BGR. The owner will retune them: they are all here.
WHITE = (255, 255, 255)
SOFT = (205, 205, 205)
DIM = (140, 140, 140)
INK = (18, 18, 18)
CYAN = (232, 214, 80)  # gesture control
ORANGE = (40, 110, 255)  # the medical layer and the lab
RED = (60, 50, 235)
_MEDICAL = ("medical", "lab")

MENU_KEYS = {"h": "hands", "f": "face", "p": "profile", "b": "body", "n": "network", "t": "telemetry",
             "c": "chrome", "s": "surveillance", "d": "particles", "a": "ascii", "3": "skeleton3d",
             "4": "face3d", "5": "hands3d", "6": "mannequin"}  # inside the layer menu
MENU_S = 5.0  # the layer menu closes itself after this long without a key
TAB = 9


# --- what is shown ---------------------------------------------------------------------
@dataclass(frozen=True)
class HudFacts:
    """What the HUD shows besides the hands. None where it was not measured."""

    vertical: str
    fps: float
    ruby: str  # "listening", "off" or "unavailable"
    handedness: tuple = ()  # (track_id, "Left" or "Right") for each hand in view
    face: Optional[tuple] = None  # the five face key points (perception.NOSE ...) as (x, y) fractions
    face_mesh: Optional[tuple] = None  # the face's outlines, (x, y) fractions
    person: Optional[object] = None  # face_id.Person, or None when face recognition is off
    posture: Optional[str] = None
    yaw: Optional[float] = None
    pitch: Optional[float] = None
    recording: Optional[tuple] = None  # (name, frames, dropped)
    context: tuple = ()  # the lines below the debug lines: Ruby, the lab, the medical layer, cards
    body: Optional[tuple] = None  # (name, x, y, sure) for each body point the pose model saw
    telemetry: tuple = ()  # (label, reading) rows; see reading()
    systems: tuple = ()  # (name, running) for the models and services, for the network layer
    outline: Optional[tuple] = None  # the edge of the person's silhouette, (x, y) fractions, from the pose model
    skeleton3d: Optional[tuple] = None  # (name, x, y, z, sure): the pose model's 3D skeleton, metres about the hips
    face3d: Optional[tuple] = None  # the face model's 478 points (x, y, z): x, y fractions of the picture, z in widths
    hands3d: tuple = ()  # (track_id, ((x, y, z), ...)): each hand's 21 points in metres about its centre
    mannequin: Optional[tuple] = None  # (field, value) of the named person's measured body profile
    depth3d: Optional[object] = None  # depth.Depth: the picture's relative nearness, for the 3D scan


def reading(value, pattern):
    """A measured value for the telemetry layer, or "--" when there is none."""
    return "--" if value is None or value != value else pattern.format(value)


class Hud:
    """Draws one frame at a time. Its own state (the menu, the grade) belongs to the preview."""

    def __init__(self, layers, clock=time.monotonic):
        self.layers = layers
        self._clock = clock
        self._menu_until = 0.0
        self._grade_mask = None
        self._grain = None
        self._frames = 0
        self._specks = None
        self._glyphs = None
        self._eased = {}  # the 3D views' last drawn points, by what they are
        self._measured = (None, None, None)  # (sizes, joints, mesh) of the measured figure

    def key(self, key):
        """Handle a key press. True when the HUD used it (the layer menu, Tab). q always reaches the app."""
        now = self._clock()
        if key == ord("q"):
            return False
        if key == TAB:
            self.layers.cycle()
            return True
        if now < self._menu_until:
            if key in (27, ord("l")):
                self._menu_until = 0.0
            elif chr(key) in MENU_KEYS:
                self.layers.toggle(MENU_KEYS[chr(key)])
                self._menu_until = now + MENU_S
            return True
        if key == ord("l"):
            self._menu_until = now + MENU_S
            return True
        return False

    def render(self, frame, hands, banner, facts):
        """The HUD picture for one camera frame. The frame itself is left alone.

        hands: (landmarks, HandState, owns_cursor) per hand, as diagnostics.draw_overlay takes them.
        banner: diagnostics.control_banner's (text, colour), or None when the controls are hidden.
        """
        now = self._clock()
        shown = self.layers.shown()
        surveillance = "surveillance" in shown
        accent = ORANGE if facts.vertical in _MEDICAL or surveillance else CYAN
        ink = ORANGE if surveillance else WHITE  # the colour of what is tracked but not driving the cursor
        scale = HEIGHT / frame.shape[0]
        canvas = cv2.resize(frame, (round(frame.shape[1] * scale), HEIGHT), interpolation=cv2.INTER_LINEAR)
        if surveillance:
            self._surveil(canvas)
        else:
            self._grade(canvas)
        face_crop = _crop_face(canvas, facts.face) if "profile" in shown else None
        if "ascii" in shown or "particles" in shown:
            self._body_as_data(canvas, facts, shown, ink, now)

        if "chrome" in shown:
            _chrome(canvas, facts, accent)
        if "network" in shown:
            _network(canvas, facts, hands)
        if "body" in shown:
            _body(canvas, facts, ink)
        if "face" in shown:
            _face(canvas, facts, ink)
        if "hands" in shown:
            sides = dict(facts.handedness)
            for landmarks, state, owns in hands:
                _hand(canvas, landmarks, state, owns, sides.get(state.track_id), accent, ink)
        if "profile" in shown:
            _profile(canvas, facts, face_crop, accent)
        if "telemetry" in shown:
            _telemetry(canvas, facts.telemetry)
        self._views(canvas, facts, shown, {state.track_id: (landmarks, owns) for landmarks, state, owns in hands},
                    accent, ink, now, frame.shape[1::-1])

        _frame_text(canvas, banner, facts, accent, now)
        _feed(canvas, facts.context)
        _layer_line(canvas, shown, self.layers.preset_name)
        if now < self._menu_until:
            _menu(canvas, shown, self.layers.preset_name, accent)
        if any(words.startswith("URGENT") for words in facts.context):
            _urgent(canvas, facts.context)
        return canvas

    def _grade(self, canvas):
        """A little darker and less saturated, with a soft vignette, so thin white lines read."""
        h, w = canvas.shape[:2]
        if self._grade_mask is None or self._grade_mask.shape[:2] != (h, w):
            ys, xs = np.mgrid[0:h, 0:w].astype(np.float32)
            r2 = ((xs - w / 2) / (w / 2)) ** 2 + ((ys - h / 2) / (h / 2)) ** 2
            self._grade_mask = cv2.merge([(255 * np.clip(0.86 - 0.22 * r2, 0.5, 1.0)).astype(np.uint8)] * 3)
        grey = cv2.cvtColor(cv2.cvtColor(canvas, cv2.COLOR_BGR2GRAY), cv2.COLOR_GRAY2BGR)
        cv2.addWeighted(canvas, 0.75, grey, 0.25, 0, dst=canvas)
        cv2.multiply(canvas, self._grade_mask, dst=canvas, scale=1 / 255)

    def _body_as_data(self, canvas, facts, shown, ink, now):
        """The particle and ASCII layers: the person redrawn as points or characters on a dark picture.

        Both fill the silhouette the pose model traced; ASCII fills the whole picture when there is none.
        The characters follow the camera's light and shade; the points and their streaks are decoration.
        """
        h, w = canvas.shape[:2]
        mask = None
        if facts.outline:
            mask = np.zeros((h // 4, w // 4), np.uint8)
            edge = np.array([(x * w / 4, y * h / 4) for x, y in facts.outline], np.int32)
            cv2.fillPoly(mask, [edge], 255)
        light = cv2.cvtColor(canvas, cv2.COLOR_BGR2GRAY)
        canvas //= 5
        if "ascii" in shown:
            self._ascii(canvas, light, mask, ink)
        if "particles" in shown and mask is not None:
            self._particles(canvas, light, mask, ink, now)

    def _ascii(self, canvas, light, mask, ink):
        h, w = canvas.shape[:2]
        if self._glyphs is None:
            self._glyphs = np.stack([_glyph(char) for char in _RAMP])
        cell_h, cell_w = self._glyphs.shape[1:]
        rows, cols = h // cell_h, w // cell_w
        shade = cv2.resize(light[:rows * cell_h, :cols * cell_w], (cols, rows), interpolation=cv2.INTER_AREA)
        inside = (cv2.resize(mask, (cols, rows), interpolation=cv2.INTER_NEAREST) > 0 if mask is not None
                  else np.ones((rows, cols), bool))
        # Spread the person's own darkest to lightest over the whole ramp, so a dim room still reads.
        low, high = np.percentile(shade[inside], (5, 95)) if inside.any() else (0, 255)
        stretched = np.clip((shade.astype(np.float32) - low) / max(high - low, 1.0), 0.0, 1.0)
        index = (1 + stretched * (len(_RAMP) - 2)).round().astype(np.intp)  # a lit cell is never blank
        index[~inside] = 0
        ink_mask = self._glyphs[index].transpose(0, 2, 1, 3).reshape(rows * cell_h, cols * cell_w)
        region = canvas[:rows * cell_h, :cols * cell_w]
        region[ink_mask > 0] = ink

    def _particles(self, canvas, light, mask, ink, now):
        h, w = canvas.shape[:2]
        if self._specks is None or self._specks[0].max() >= w or self._specks[1].max() >= h:
            rng = np.random.default_rng(11)
            self._specks = (rng.integers(1, w - 2, 14000), rng.integers(1, h - 2, 14000), rng.random(14000))
        xs, ys, chance = self._specks
        beat = int(now * 6)  # a slow shimmer: a different tenth of the points rests each sixth of a second
        keep = (mask[ys // 4, xs // 4] > 0) & (((chance * 10).astype(int) + beat) % 10 != 0)
        xs, ys = xs[keep], ys[keep]
        big = light[ys, xs] > 110  # lit parts of the body get the larger points
        canvas[ys, xs] = ink
        for dx, dy in ((1, 0), (0, 1), (1, 1)):
            canvas[ys[big] + dy, xs[big] + dx] = ink
        # Data streaks trailing off the silhouette's edges, as in the references.
        rng = np.random.default_rng(int(now * 4))
        rows = np.flatnonzero(mask.any(axis=1))
        for row in rng.choice(rows, size=min(len(rows), 22), replace=False) if len(rows) else ():
            filled = np.flatnonzero(mask[row])
            y = int(row * 4 + rng.integers(0, 4))
            side = rng.choice((-1, 1))
            start = int((filled[0] if side < 0 else filled[-1]) * 4)
            length = int(rng.integers(20, 140))
            for x in range(start, start + side * length, side * 7):
                if 0 <= x < w - 4:
                    canvas[y, x:x + 4] = DIM if abs(x - start) > length // 2 else ink

    def _views(self, canvas, facts, shown, hands, accent, ink, now, size):
        """The 3D views that are on, as side panels, turning slowly to show their depth."""
        on = [view for view in _VIEWS if view[0] in shown]
        h, w = canvas.shape[:2]
        turn = _SWING * np.sin(now * 0.45)
        for column in (0, 1):
            mine = [view for view in on if view[3] == column]
            top, room = 96, h - 70 - 96
            tall = min(room, 430) if len(mine) == 1 else (room - 8 * (len(mine) - 1)) // max(len(mine), 1)
            x = 20 if column == 0 else w - 20 - _PANEL_W
            for _, label, footnote, _, draw in mine:
                region = canvas[top:top + tall, x:x + _PANEL_W]
                panel = region.copy()
                cv2.addWeighted(panel, 0.3, np.full_like(panel, INK), 0.7, 0, dst=panel)
                draw(self, panel, facts, turn, accent, ink, hands, (canvas.shape[1], canvas.shape[0]))
                region[:] = panel
                _brackets(canvas, (x, top, _PANEL_W, tall), WHITE)
                text(canvas, label, (x + 12, top + 20), WHITE, 11, 600, tracking=2)
                text(canvas, footnote, (x + 12, top + tall - 10), DIM, 8, 600, tracking=1.2)
                top += tall + 8
        if len(self._eased) > 16:  # people come and go: forget what is no longer drawn
            self._eased.clear()

    def _ease(self, what, points):
        """The points to draw: eased toward the new reading so the view does not shiver. Display only;
        the readings themselves are untouched. `points` is an array, or a {name: point} dict."""
        named = isinstance(points, dict)
        names = sorted(points) if named else None
        now = np.array([points[name] for name in names], float) if named else np.asarray(points, float)
        before = self._eased.get(what)
        if before is not None and before[0] == names and before[1].shape == now.shape:
            now = before[1] + 0.5 * (now - before[1])
        self._eased[what] = (names, now)
        return dict(zip(names, now)) if named else now

    def _surveil(self, canvas):
        """The surveillance layer: a grey, grainy picture. The grain is drawn noise, not the camera's."""
        h, w = canvas.shape[:2]
        if self._grain is None or self._grain[0].shape != (h, w):
            rng = np.random.default_rng(7)
            self._grain = [rng.integers(0, 56, (h, w), dtype=np.uint8) for _ in range(4)]
        self._frames += 1
        grey = cv2.cvtColor(canvas, cv2.COLOR_BGR2GRAY)
        grey = cv2.subtract(cv2.add(cv2.convertScaleAbs(grey, alpha=0.85), self._grain[self._frames % 4]), 34)
        cv2.cvtColor(grey, cv2.COLOR_GRAY2BGR, dst=canvas)


# --- layers ----------------------------------------------------------------------------
_ROLE = {"point": "POINTER", "PINCH": "CLICK", "HOLD": "HOLD", "DRAG": "DRAG", "SCROLL": "SCROLL"}


def _hand(canvas, landmarks, state, owns, side, accent, ink):
    if len(landmarks) < 21:
        return
    h, w = canvas.shape[:2]
    pts = [(int(p.x * w), int(p.y * h)) for p in landmarks]
    colour = accent if owns else ink
    _mesh(canvas, pts, tuple(c // 2 for c in colour))
    for a, b in HAND_CONNECTIONS:
        line(canvas, pts[a], pts[b], colour)
    for point in pts:
        cv2.circle(canvas, point, 2, colour, -1, cv2.LINE_AA)
    facts = state.facts
    if owns:
        _diamond(canvas, pts[THUMB_TIP if facts.pinched else INDEX_TIP], 9, accent, filled=facts.pinched)
    elif facts.scrolling:
        line(canvas, pts[THUMB_TIP], pts[MIDDLE_TIP], accent)
    words = hand_mode(facts, state.seen, state.holding, state.dragging).split(" (")[0]
    role = _ROLE.get(words, "STANDBY") if owns or facts.scrolling else "STANDBY"
    which = (side or "hand").upper()
    outward = 1 if pts[WRIST][0] > w / 2 else -1
    callout(canvas, pts[MIDDLE_MCP], (f"{which} /", role), colour, outward)


def _mesh(canvas, pts, colour):
    """The hand's points joined into triangles: the wireframe look, from the 21 points alone."""
    h, w = canvas.shape[:2]
    subdiv = cv2.Subdiv2D((0, 0, w, h))
    for x, y in pts:
        subdiv.insert((float(min(max(x, 0), w - 1)), float(min(max(y, 0), h - 1))))
    for x1, y1, x2, y2, x3, y3 in subdiv.getTriangleList():
        corners = np.array(((x1, y1), (x2, y2), (x3, y3)), np.int32)
        cv2.polylines(canvas, [corners], True, colour, 1, cv2.LINE_AA)


def _face(canvas, facts, ink):
    h, w = canvas.shape[:2]
    points = facts.face_mesh or facts.face
    if not points:
        return
    for x, y in points:
        point = (int(x * w), int(y * h))
        cv2.circle(canvas, point, 2, INK, -1, cv2.LINE_AA)
        cv2.circle(canvas, point, 1, ink, -1, cv2.LINE_AA)
    if facts.face:
        right, top = facts.face[FACE_RIGHT], facts.face[FOREHEAD]
        anchor = (int(right[0] * w), int((right[1] + top[1]) / 2 * h))
        callout(canvas, anchor, ("HEAD /", "TRACKED"), ink, 1)


def _body(canvas, facts, ink):
    """The pose model's points and bones. A point it was not sure of is dim; one it did not see, absent."""
    if not facts.body:
        return
    h, w = canvas.shape[:2]
    # The face and the fingers have their own, finer layers: here only the frame of the body.
    kept = [point for point in facts.body if not point[0].endswith(_DETAIL)]
    placed = {name: (int(x * w), int(y * h)) for name, x, y, _ in kept}
    sure = {name: certain for name, _, _, certain in kept}
    for a, b in POSE_CONNECTIONS:
        if a in placed and b in placed:
            line(canvas, placed[a], placed[b], ink if sure[a] and sure[b] else DIM)
    for name, (x, y) in placed.items():
        colour = ink if sure[name] else DIM
        cv2.rectangle(canvas, (x - 3, y - 3), (x + 3, y + 3), INK, 3)
        cv2.rectangle(canvas, (x - 3, y - 3), (x + 3, y + 3), colour, 1)
    chest = _between(placed, "left_shoulder", "right_shoulder")
    if chest is not None:
        callout(canvas, chest, ("BODY /", (facts.posture or "tracked").upper()), ink, -1)


_DETAIL = ("eye", "eye_inner", "eye_outer", "ear", "nose", "mouth_left", "mouth_right", "pinky", "index", "thumb")


def _between(placed, a, b):
    if a not in placed or b not in placed:
        return None
    return ((placed[a][0] + placed[b][0]) // 2, (placed[a][1] + placed[b][1]) // 2)


# Where each system's node sits, as fractions of the picture: clear of the panels.
_NODES = {"FACE ID": (0.30, 0.13), "FACE MODEL": (0.70, 0.13), "MEDICAL": (0.93, 0.36),
          "HAND MODEL": (0.93, 0.64), "RUBY": (0.66, 0.86), "POSE MODEL": (0.06, 0.70)}


def _network(canvas, facts, hands):
    """Watch Dogs 1's network: each model and service a node, joined to what it is tracking."""
    h, w = canvas.shape[:2]
    face = [(int(x * w), int(y * h)) for x, y in facts.face] if facts.face else None
    body = {name: (int(x * w), int(y * h)) for name, x, y, _ in facts.body or ()}
    chest = _between(body, "left_shoulder", "right_shoulder")
    wrist = (int(hands[0][0][WRIST].x * w), int(hands[0][0][WRIST].y * h)) if hands and hands[0][0] else None
    targets = {"FACE ID": face[FOREHEAD] if face else None, "FACE MODEL": face[NOSE] if face else None,
               "HAND MODEL": wrist, "POSE MODEL": chest, "RUBY": (w // 2, h - 48),
               "MEDICAL": chest or (face[NOSE] if face else None)}
    running = dict(facts.systems)
    nodes = [(name, (int(x * w), int(y * h))) for name, (x, y) in _NODES.items() if name in running]
    for (_, a), (_, b) in zip(nodes, nodes[1:] + nodes[:1]):
        cv2.line(canvas, a, b, DIM, 1, cv2.LINE_AA)
    for name, node in nodes:
        live = running[name]
        target = targets.get(name)
        if live and target is not None:
            cv2.line(canvas, node, target, WHITE, 1, cv2.LINE_AA)
            cv2.circle(canvas, target, 2, WHITE, -1, cv2.LINE_AA)
        _diamond(canvas, node, 6, WHITE if live else DIM, filled=False)
        marker = np.array(((node[0] + 10, node[1] + 8), (node[0] + 24, node[1] + 8), (node[0] + 17, node[1] + 20)),
                          np.int32)
        cv2.polylines(canvas, [marker], True, CYAN if live else DIM, 2, cv2.LINE_AA)
        words = name if live else f"{name} OFF"
        width = _width(words, SANS, 11, 600, 1)
        left = node[0] + 28 if node[0] + 28 + width + 10 < w else node[0] - 38 - width
        _box(canvas, left, node[1] + 6, width + 10, 17, WHITE if live else INK, 1.0 if live else 0.6)
        text(canvas, words, (left + 5, node[1] + 19), INK if live else DIM, 11, 600, tracking=1, shadow=False)


def _telemetry(canvas, rows):
    """The measured numbers, top left under the title."""
    if not rows:
        return
    x, y = 22, 92
    text(canvas, "TELEMETRY", (x, y), DIM, 11, 600, tracking=2)
    for i, (label, value) in enumerate(rows):
        row = y + 10 + 21 * i
        _box(canvas, x - 4, row, 214, 19, INK, 0.55)
        text(canvas, label, (x + 4, row + 14), DIM, 11, 500, tracking=1)
        text(canvas, value, (x + 202, row + 14), WHITE, 12, 600, cv2.PUT_TEXT_ALIGN_RIGHT, font=MONO)


def _chrome(canvas, facts, accent):
    """The instrument frame: a dotted grid, edge rulers, corner marks and a frame-rate gauge."""
    h, w = canvas.shape[:2]
    canvas[60:h - 60:40, 40:w - 40:40] = (95, 95, 95)
    for x in range(0, w, 12):  # top and bottom rulers, longer every 60 px
        tall = 9 if x % 60 == 0 else 4
        cv2.line(canvas, (x, 0), (x, tall), DIM, 1)
        cv2.line(canvas, (x, h - 1), (x, h - 1 - tall), DIM, 1)
    for y in range(0, h, 12):
        tall = 9 if y % 60 == 0 else 4
        cv2.line(canvas, (0, y), (tall, y), DIM, 1)
        cv2.line(canvas, (w - 1, y), (w - 1 - tall, y), DIM, 1)
    for x in range(w // 2 % 96, w, 96):  # the picture's width in tens of percent, from the middle
        text(canvas, f"{round((x - w / 2) / w * 100):d}", (x, 22), DIM, 9, 500, cv2.PUT_TEXT_ALIGN_CENTER)
    centre, radius = (64, int(h * 0.52)), 30
    cv2.circle(canvas, centre, radius + 8, DIM, 1, cv2.LINE_AA)
    for tick in range(12):
        angle = np.radians(tick * 30)
        inner, outer = radius + 8, radius + 13
        cv2.line(canvas, (int(centre[0] + inner * np.cos(angle)), int(centre[1] + inner * np.sin(angle))),
                 (int(centre[0] + outer * np.cos(angle)), int(centre[1] + outer * np.sin(angle))), DIM, 1)
    fps = facts.fps if facts.fps == facts.fps else 0.0
    cv2.ellipse(canvas, centre, (radius, radius), -90, 0, 360 * min(fps / 30.0, 1.0), accent, 2, cv2.LINE_AA)
    text(canvas, f"{fps:.0f}", (centre[0], centre[1] + 6), WHITE, 18, 500, cv2.PUT_TEXT_ALIGN_CENTER)
    text(canvas, "FPS", (centre[0], centre[1] + radius + 28), DIM, 10, 600, cv2.PUT_TEXT_ALIGN_CENTER, tracking=2)


_HEADLINE = {
    "checking": "Checking identity…",
    "unknown": "Unknown person. Not enrolled.",
    "uncertain": "Face unclear.",
    "body_only": "Face not visible.",
    "no_face": "No one in view.",
}


def _profile(canvas, facts, face_crop, accent):
    """The Watch Dogs 1 card: name, one headline, a few dim rows. Only what face_id decided."""
    person = facts.person
    if person is None or facts.face is None:
        return
    h, w = canvas.shape[:2]
    named = person.state == "named"
    name = person.name.upper() if named else "UNKNOWN"
    if named:
        headline = "Face hidden. Followed by body." if person.by_body else "Identity confirmed."
    else:
        headline = _HEADLINE.get(person.state, person.state)
    xs = [x * w for x, _ in facts.face]
    ys = [y * h for _, y in facts.face]
    # The name is on the card only: once above the head as well was once too often (owner, 5 December 2026).

    rows = []
    if person.score is not None:
        rows.append(f"Match: {person.score:.2f}")
    if facts.posture:
        rows.append(f"Posture: {facts.posture}")
    if facts.yaw is not None and facts.pitch is not None:
        rows.append(f"Head: yaw {facts.yaw:+.0f}°, pitch {facts.pitch:+.0f}°")
    head_w = _width(headline, SANS, 17, 600) + 28
    width = max(head_w, max((_width(row, SANS, 13, 400) for row in rows), default=0) + 20, 170)
    thumb = 70
    card_h = 22 + 30 + 22 * len(rows)
    left = int(max(xs)) + 50
    if left + thumb + 6 + width > w - 12:
        left = int(min(xs)) - 50 - thumb - 6 - width
    left = int(min(max(left, 12), w - 12 - thumb - 6 - width))
    y = int(min(max(sum(ys) / len(ys), 70), h - 60 - max(card_h, thumb)))
    x = left + thumb + 6

    if face_crop is not None:
        canvas[y:y + thumb, left:left + thumb] = cv2.resize(face_crop, (thumb, thumb))
        cv2.rectangle(canvas, (left, y), (left + thumb, y + thumb), WHITE, 1)
    _box(canvas, x, y, _width(name, SANS, 13, 600) + 20, 22, INK)
    text(canvas, name, (x + 10, y + 16), WHITE, 13, 600)
    y += 24
    cv2.rectangle(canvas, (x, y), (x + head_w, y + 28), WHITE, -1)
    cv2.rectangle(canvas, (x, y), (x + 4, y + 28), accent, -1)
    pointer = np.array(((x - 9, y + 14), (x, y + 6), (x, y + 22)), np.int32)
    cv2.fillConvexPoly(canvas, pointer, WHITE, cv2.LINE_AA)
    text(canvas, headline, (x + 14, y + 20), INK, 17, 600, shadow=False)
    y += 30
    for row in rows:
        _box(canvas, x, y, _width(row, SANS, 13, 400) + 20, 20, INK, 0.7)
        text(canvas, row, (x + 10, y + 15), SOFT, 13, 400)
        y += 22


def _crop_face(canvas, face):
    """The face as the camera shows it now, for the card. Shown only, never kept."""
    if not face:
        return None
    h, w = canvas.shape[:2]
    xs = [x * w for x, _ in face]
    ys = [y * h for _, y in face]
    side = max(max(xs) - min(xs), max(ys) - min(ys)) * 1.5
    cx, cy = sum(xs) / len(xs), sum(ys) / len(ys) - side * 0.1
    x0, y0 = int(max(cx - side / 2, 0)), int(max(cy - side / 2, 0))
    x1, y1 = int(min(cx + side / 2, w)), int(min(cy + side / 2, h))
    if x1 - x0 < 8 or y1 - y0 < 8:
        return None
    return canvas[y0:y1, x0:x1].copy()


# --- always shown ----------------------------------------------------------------------
def _frame_text(canvas, banner, facts, accent, now):
    h, w = canvas.shape[:2]
    cv2.rectangle(canvas, (22, 22), (34, 34), WHITE, -1)
    text(canvas, "GESTURELAYER", (46, 34), WHITE, 16, 500, tracking=3)
    text(canvas, "LOCAL / LIVE", (w - 22, 34), WHITE, 13, 500, cv2.PUT_TEXT_ALIGN_RIGHT, tracking=2)
    text(canvas, facts.vertical.upper(), (w - 22, 54), accent, 12, 500, cv2.PUT_TEXT_ALIGN_RIGHT, tracking=2)
    y = 80
    if banner is not None:  # is this program moving the mouse? never a layer
        words = banner[0]
        if words == "MOUSE CONTROL ON":
            colour = accent
        elif words == "MOUSE CONTROL OFF":
            colour = DIM
        else:
            colour = RED if int(now * 3) % 2 else WHITE
        right = w - 22
        width = _width(words, SANS, 12, 600, 2)
        cv2.rectangle(canvas, (right - width - 18, y - 9), (right - width - 10, y - 1), colour, -1)
        text(canvas, words, (right, y), colour, 12, 600, cv2.PUT_TEXT_ALIGN_RIGHT, tracking=2)
        y += 22
    if facts.recording:
        name, _, dropped = facts.recording
        words = f"REC {name}" + (f"  DROPPED {dropped}" if dropped else "")
        if int(now * 2) % 2:
            cv2.circle(canvas, (w - 22 - _width(words, SANS, 12, 600, 2) - 12, y - 5), 4, RED, -1)
        text(canvas, words, (w - 22, y), RED, 12, 600, cv2.PUT_TEXT_ALIGN_RIGHT, tracking=2)
    # Ruby, bottom centre: a small sound mark and her state.
    words = {"listening": "RUBY · LISTENING", "off": "RUBY · OFF"}.get(facts.ruby, "RUBY · UNAVAILABLE")
    total = _width(words, SANS, 14, 500, 2.5) + 50
    x = (w - total) // 2
    for i, bar in enumerate((4, 9, 14, 7, 16, 10, 5, 12, 6)):
        cv2.line(canvas, (x + 4 * i, h - 40 - bar // 2), (x + 4 * i, h - 40 + bar // 2),
                 WHITE if facts.ruby == "listening" else DIM, 1, cv2.LINE_AA)
    text(canvas, words, (x + 50, h - 35), WHITE, 14, 500, tracking=2.5)
    text(canvas, f"{facts.fps:.0f} FPS / ON DEVICE", (w - 22, h - 35), WHITE, 12, 500, cv2.PUT_TEXT_ALIGN_RIGHT,
         tracking=2)


def _feed(canvas, context):
    """What Ruby, the lab and the medical layer say, bottom left. Not a layer: it can be about safety."""
    lines = [words for words in context if not words.startswith(("URGENT", "  "))][-4:]
    h, w = canvas.shape[:2]
    for i, words in enumerate(lines):
        y = h - 70 - 20 * (len(lines) - 1 - i)
        _box(canvas, 18, y - 14, min(_width(words, SANS, 13, 400) + 16, w // 2), 19, INK, 0.55)
        text(canvas, _fit(words, w // 2 - 16, 13), (26, y), SOFT, 13, 400)


def _layer_line(canvas, shown, preset):
    h = canvas.shape[0]
    names = " · ".join(title(name).upper() for name in LAYERS if name in shown) or "NONE"
    words = f"LAYERS {names}   ({preset.upper()})"
    if _width(words, SANS, 11, 500, 1.5) > canvas.shape[1] // 2 - 150:  # clear of Ruby's strip
        words = f"LAYERS {len(shown)} ON   ({preset.upper()})"
    text(canvas, words, (22, h - 35), DIM, 11, 500, tracking=1.5)
    text(canvas, "L LAYERS   TAB PRESET   H DEBUG", (22, h - 18), DIM, 10, 500, tracking=1.5)


def _menu(canvas, shown, preset, accent):
    rows = [(key.upper(), title(name).upper(), name in shown) for key, name in MENU_KEYS.items()]
    x, y = 22, 96
    _box(canvas, x - 8, y - 22, 250, 40 + 24 * len(rows) + 44, INK, 0.75)
    text(canvas, "LAYERS", (x + 4, y), WHITE, 13, 600, tracking=3)
    for i, (key, name, on) in enumerate(rows):
        row = y + 30 + 24 * i
        text(canvas, key, (x + 4, row), accent, 13, 600, font=MONO)
        text(canvas, name, (x + 34, row), WHITE if on else DIM, 13, 500, tracking=2)
        text(canvas, "ON" if on else "OFF", (x + 226, row), accent if on else DIM, 12, 600,
             cv2.PUT_TEXT_ALIGN_RIGHT, tracking=1)
    row = y + 30 + 24 * len(rows) + 10
    text(canvas, f"TAB  PRESET: {preset.upper()}", (x + 4, row), SOFT, 11, 500, tracking=1.5)
    text(canvas, "ESC  CLOSE", (x + 4, row + 18), SOFT, 11, 500, tracking=1.5)


def _urgent(canvas, context):
    """An urgent card, large and in the middle, over every layer."""
    start = next(i for i, words in enumerate(context) if words.startswith("URGENT"))
    title = context[start].split(":", 1)[-1].strip()
    steps = [words.strip() for words in context[start + 1:] if words.startswith("  ")]
    h, w = canvas.shape[:2]
    width = min(w - 160, 640)
    wrapped = [part for step in steps for part in wrap(step, width - 30, 15)]
    x, y = (w - width) // 2, max(110, (h - (70 + 24 * len(wrapped))) // 2)
    _box(canvas, x, y, 110, 24, RED)
    text(canvas, "URGENT", (x + 12, y + 17), WHITE, 13, 700, tracking=3)
    y += 27
    cv2.rectangle(canvas, (x, y), (x + width, y + 36), WHITE, -1)
    cv2.rectangle(canvas, (x, y), (x + 5, y + 36), RED, -1)
    text(canvas, _fit(title, width - 30, 20), (x + 18, y + 26), INK, 20, 700, shadow=False)
    y += 39
    _box(canvas, x, y, width, 12 + 24 * len(wrapped), INK, 0.85)
    for i, words in enumerate(wrapped):
        text(canvas, words, (x + 15, y + 24 + 24 * i), WHITE, 15, 400)


# --- the 3D views ----------------------------------------------------------------------
# Side panels drawn on the graphics card (gpu3d): the body and the measured figure on the left,
# the face and the hands on the right. The face is the face model's own mesh; the body and the
# hands are a standard template posed by the models' joints and scaled to the person.
_PANEL_W = 330
_SWING = np.radians(35)  # how far the views turn each way
_FACE_SURFACE = np.array(FACE_TRIANGLES)
_FACE_EDGES = np.array(sorted({tuple(sorted(pair)) for a, b, c in FACE_TRIANGLES for pair in ((a, b), (b, c), (a, c))}))


def _absent(panel, words):
    h, w = panel.shape[:2]
    text(panel, words, (w // 2, h // 2 + 4), DIM, 10, 600, cv2.PUT_TEXT_ALIGN_CENTER, tracking=1.5)


def _brackets(canvas, box, colour):
    x, y, w, h = box
    for cx, cy, dx, dy in ((x, y, 1, 1), (x + w - 1, y, -1, 1), (x, y + h - 1, 1, -1), (x + w - 1, y + h - 1, -1, -1)):
        cv2.line(canvas, (cx, cy), (cx + 12 * dx, cy), colour, 1)
        cv2.line(canvas, (cx, cy), (cx, cy + 12 * dy), colour, 1)


def _scene(panel, meshes, turn, *, top=30, bottom=22, focus=None):
    """Draw meshes into the panel between its title and its footnote, framed on `focus` (gpu3d); the
    renderer, for place()."""
    h, w = panel.shape[:2]
    try:
        gpu = gpu3d.renderer()
    except gpu3d.Unavailable:
        _absent(panel, "3D NEEDS THE GRAPHICS CARD")
        return None
    area = panel[top:h - bottom]
    cv2.add(area, gpu.draw((w, h - top - bottom), meshes, turn, focus=focus), dst=area)
    return gpu


_TICKS = np.linspace(-1.0, 1.0, 9)
_GRID = np.array([((t, 0.0, -1.0), (t, 0.0, 1.0)) for t in _TICKS] + [((-1.0, 0.0, t), (1.0, 0.0, t)) for t in _TICKS],
                 float).reshape(-1, 3)
_GRID_EDGES = np.arange(len(_GRID)).reshape(-1, 2)


def _floor(centre, half):
    """A grid on the floor, `half` metres each way from `centre`: a mesh."""
    return _GRID * half + centre, _GRID_EDGES, (), DIM, 0.5, None


def _posed_body(joints, rest_template, colour):
    """The template posed by `joints`, as a mesh: what the model did not see is dim. None without shoulders."""
    posed = body_template.pose_body(joints)
    if posed is None:
        return None
    transforms, seen = posed
    vertices, edges, triangles, bones, weights = rest_template.body
    placed = body_template.skin(vertices, bones, weights, transforms)
    return placed, edges, triangles, colour, 1.0, 0.25 + 0.75 * (seen[bones] * weights).sum(axis=1)


def _body3d(hud, panel, facts, turn, accent, ink, hands, size):
    flat = {name: (x, y) for name, x, y, sure in facts.body or () if sure}
    solid = {name: np.array((x, y, z)) for name, x, y, z, sure in facts.skeleton3d or () if sure}
    if any(name not in flat or name not in solid for name in ("left_shoulder", "right_shoulder")):
        _absent(panel, "NO BODY IN VIEW")
        return
    sign = body_template.mirror_sign(flat["left_shoulder"], flat["right_shoulder"], solid["left_shoulder"],
                                     solid["right_shoulder"])
    joints = hud._ease("skeleton", {name: point * (sign, 1.0, 1.0) for name, point in solid.items()})
    template = body_template.template()
    body = _posed_body(joints, template, accent)
    # Framed on the whole standing template carried by the torso, so the view holds still as the arms
    # move, with the floor under its feet.
    torso = body_template.pose_body(joints)[0][0]
    rest = template.body[0]
    low, high = rest.min(axis=0), rest.max(axis=0)
    corners = np.array([(x, y, z) for x in (low[0], high[0]) for y in (low[1], high[1]) for z in (low[2], high[2])])
    frame = corners @ torso[:3, :3].T + torso[:3, 3]
    feet = frame[[2, 3, 6, 7]].mean(axis=0)  # the corners at the template's feet (largest y)
    _scene(panel, [_floor(feet, 0.45 * np.linalg.norm(torso[:3, 0])), body], turn, focus=frame)


_SCAN = 96  # the scan's grid, points a side
_SCAN_NEAR = 0.55  # metres: where the nearest part of the person is put
_SCAN_RELIEF = 0.3  # metres from the person's nearest part to their farthest. The model's nearness
# has no unit: this only shows its order, at about a seated person's depth.
_SCAN_JUMP = 0.035  # metres between neighbours beyond which they are not joined: an edge in depth
_SCAN_FOCAL = 0.9  # the camera's focal length in picture widths (about 58 degrees across)
_SCAN_CELLS = np.arange(_SCAN * _SCAN).reshape(_SCAN, _SCAN)
_SCAN_EDGES = np.concatenate((np.stack((_SCAN_CELLS[:, :-1], _SCAN_CELLS[:, 1:]), -1).reshape(-1, 2),
                              np.stack((_SCAN_CELLS[:-1], _SCAN_CELLS[1:]), -1).reshape(-1, 2)))
_SCAN_TRIANGLES = np.concatenate((
    np.stack((_SCAN_CELLS[:-1, :-1], _SCAN_CELLS[:-1, 1:], _SCAN_CELLS[1:, :-1]), -1).reshape(-1, 3),
    np.stack((_SCAN_CELLS[:-1, 1:], _SCAN_CELLS[1:, 1:], _SCAN_CELLS[1:, :-1]), -1).reshape(-1, 3)))


def _scan(depth, outline, colour):
    """The person in the camera picture as a surface in depth: a mesh, and the points on the person;
    None without enough of them. Only the side the camera sees: what it cannot see is not made up."""
    rows, cols = depth.nearness.shape
    mask = np.zeros((rows, cols), np.uint8)
    cv2.fillPoly(mask, [np.array([(x * cols, y * rows) for x, y in outline], np.int32)], 1)
    mask = cv2.erode(mask, np.ones((5, 5), np.uint8))  # the outline is drawn loosely round the person
    ys, xs = np.nonzero(mask)
    if len(xs) < 200:
        return None
    half = max(np.ptp(xs), np.ptp(ys)) / 2 + 1  # a square around the person, so the grid is one size
    u, v = np.meshgrid(np.linspace(-half, half, _SCAN) + (xs.min() + xs.max()) / 2,
                       np.linspace(-half, half, _SCAN) + (ys.min() + ys.max()) / 2)
    u, v = u.astype(np.float32), v.astype(np.float32)

    def sample(picture, border=cv2.BORDER_REPLICATE):
        return cv2.remap(picture.astype(np.float32), u, v, cv2.INTER_LINEAR, borderMode=border)

    inside = sample(mask, cv2.BORDER_CONSTANT) > 0.5  # nothing beyond the picture's edge
    near, grey = sample(depth.nearness), sample(depth.grey)
    low, high = np.percentile(near[inside], (5, 98))
    inside &= near >= low  # behind the person, though inside the outline: the room
    z = _SCAN_NEAR + _SCAN_RELIEF * (1 - np.clip((near - low) / max(high - low, 1e-6), 0, 1))
    focal = _SCAN_FOCAL * cols
    vertices = np.stack(((u - cols / 2) / focal * z, (v - rows / 2) / focal * z, z), -1).reshape(-1, 3)
    flat_in, flat_z = inside.ravel(), z.ravel()
    joined = flat_in[_SCAN_EDGES].all(axis=1) & (np.ptp(flat_z[_SCAN_EDGES], axis=1) < _SCAN_JUMP)
    filled = flat_in[_SCAN_TRIANGLES].all(axis=1) & (np.ptp(flat_z[_SCAN_TRIANGLES], axis=1) < _SCAN_JUMP)
    dark, light = np.percentile(grey[inside], (2, 98))
    shade = 0.35 + 1.6 * np.clip((grey.ravel() - dark) / max(light - dark, 1.0), 0, 1)  # the picture's light
    return ((vertices, np.where(joined[:, None], _SCAN_EDGES, 0), np.where(filled[:, None], _SCAN_TRIANGLES, 0),
             colour, 1.2, shade), vertices[flat_in])


def _scan3d(hud, panel, facts, turn, accent, ink, hands, size):
    if facts.depth3d is None:
        _absent(panel, "NO DEPTH YET")
        return
    made = _scan(facts.depth3d, facts.outline, accent) if facts.outline else None
    if made is None:
        _absent(panel, "NO BODY IN VIEW")
        return
    mesh, person = made
    _scene(panel, [mesh], turn * 0.7, focus=person)  # one side only: a smaller swing keeps it facing you


def _face3d(hud, panel, facts, turn, accent, ink, hands, size):
    if not facts.face3d:
        _absent(panel, "NO FACE IN VIEW")
        return
    w, h = size
    surface = hud._ease("face", np.array(facts.face3d) * (w, h, w))[:468]  # the mesh: the irises are not in it
    _scene(panel, [(surface, _FACE_EDGES, _FACE_SURFACE, accent, 1.3, None)], turn)


def _hands3d(hud, panel, facts, turn, accent, ink, hands, size):
    shown = [(track_id, points) for track_id, points in facts.hands3d if track_id in hands]
    if not shown:
        _absent(panel, "NO HANDS IN VIEW")
        return
    sides = dict(facts.handedness)
    template = body_template.template()
    vertices, edges, triangles, bones, weights = template.hand
    meshes = []
    for i, (track_id, points) in enumerate(shown):
        image, owns = hands[track_id]
        live = np.array(points, float)
        live[:, 0] *= body_template.mirror_sign((image[INDEX_MCP].x, 0), (image[PINKY_MCP].x, 0), live[INDEX_MCP],
                                                live[PINKY_MCP])
        live = hud._ease(f"hand {track_id}", live)
        # The template's hand has a right hand's shape in this frame (the mirrored picture), so a hand the
        # model calls left takes its mirror image: checked by which side of the palm the fingers curl to.
        flip = sides.get(track_id) == "Left"
        rest = body_template.mirrored(template.hand_rest) if flip else template.hand_rest
        surface = body_template.mirrored(vertices) if flip else vertices
        transforms = body_template.pose_hand(live, rest)
        placed = body_template.skin(surface, bones, weights, transforms)
        meshes.append((placed + ((i - (len(shown) - 1) / 2) * 0.16, 0.0, 0.0), edges, triangles,
                       accent if owns else ink, 1.0, None))
    _scene(panel, meshes, turn)


# The measured sizes beside the figure, in centimetres.
_SIZES = (("SHOULDERS", "shoulder_width_m"), ("HIPS", "hip_width_m"), ("TORSO", "torso_m"),
          ("UPPER ARM", "upper_arm_m"), ("FOREARM", "forearm_m"), ("THIGH", "thigh_m"), ("SHIN", "shin_m"))
# Each measured length: the joints it runs between, on both sides.
_LENGTHS = (("upper_arm_m", "shoulder", "elbow"), ("forearm_m", "elbow", "wrist"), ("thigh_m", "hip", "knee"),
            ("shin_m", "knee", "ankle"))


def _measured_joints(sizes, rest):
    """The template's joints standing, moved to the measured sizes: the widths and lengths are the
    person's, the standing pose and everything unmeasured the template's."""
    width = rest["left_shoulder"] - rest["right_shoulder"]
    scale = sizes["shoulder_width_m"] / np.linalg.norm(width)
    joints = {name: point * scale for name, point in rest.items()}
    neck = (joints["left_shoulder"] + joints["right_shoulder"]) / 2
    down = joints["left_hip"] + joints["right_hip"] - 2 * neck
    pelvis = neck + down / np.linalg.norm(down) * sizes["torso_m"]
    for side in ("left", "right"):
        hip = joints[f"{side}_hip"] - (joints["left_hip"] + joints["right_hip"]) / 2
        if "hip_width_m" in sizes:
            hip *= sizes["hip_width_m"] / (2 * np.linalg.norm(hip))
        moved = pelvis + hip - joints[f"{side}_hip"]
        for joint in ("hip", "knee", *_BELOW["knee"]):
            joints[f"{side}_{joint}"] = joints[f"{side}_{joint}"] + moved
        for field, start, end in _LENGTHS:
            if field in sizes:
                bone = rest[f"{side}_{end}"] - rest[f"{side}_{start}"]
                moved = joints[f"{side}_{start}"] + bone / np.linalg.norm(bone) * sizes[field] - joints[f"{side}_{end}"]
                for joint in (end, *_BELOW.get(end, ())):  # what hangs from the joint moves with it
                    joints[f"{side}_{joint}"] = joints[f"{side}_{joint}"] + moved
    return joints


_BELOW = {"elbow": ("wrist", "index", "pinky", "hand_end"), "wrist": ("index", "pinky", "hand_end"),
          "knee": ("ankle", "foot_index"), "ankle": ("foot_index",)}


def _mannequin(hud, panel, facts, turn, accent, ink, hands, size):
    """The template standing, at the named person's measured sizes, with its dimensions drawn."""
    sizes = dict(facts.mannequin or ())
    if "shoulder_width_m" not in sizes or "torso_m" not in sizes:
        _absent(panel, "NO MEASURED PROFILE")
        return
    key = (tuple(sorted(sizes.items())), accent)
    if hud._measured[0] != key:  # the figure stands still: made once for each set of sizes
        template = body_template.template()
        joints = _measured_joints(sizes, template.rest)
        body = _posed_body({name: point for name, point in joints.items() if not name.endswith("hand_end")},
                           template, accent)
        hud._measured = (key, joints, body[:5] + (None,))  # seen or not, every size here was measured
    _, joints, body = hud._measured
    placed = body[0]
    h, w = panel.shape[:2]
    figure = panel[:, :int(w * 0.62)]  # a view of its own, left of the sizes
    gpu = _scene(figure, [_floor((0.0, placed[:, 1].max() + 0.01, 0.0), 0.35), body], turn)
    if gpu is not None:
        top = placed[:, 1].min()
        neck = (joints["left_shoulder"] + joints["right_shoulder"]) / 2
        pelvis = (joints["left_hip"] + joints["right_hip"]) / 2
        _dimension(figure, gpu, joints["left_shoulder"], joints["right_shoulder"],
                   (0.0, top - neck[1] - 0.05, 0.0), f"{sizes['shoulder_width_m'] * 100:.0f}")
        _dimension(figure, gpu, neck, pelvis, (sizes["shoulder_width_m"] * 0.9, 0.0, 0.0),
                   f"{sizes['torso_m'] * 100:.0f}")
    x, y, step = w - 12, 44, min(26, (h - 76) // len(_SIZES))
    for i, (label, field) in enumerate(_SIZES):
        value = sizes.get(field)
        text(panel, label, (x, y + step * i), DIM, 8, 600, cv2.PUT_TEXT_ALIGN_RIGHT, tracking=1)
        text(panel, "--" if value is None else f"{value * 100:.0f} CM", (x, y + step * i + 12), WHITE, 11, 600,
             cv2.PUT_TEXT_ALIGN_RIGHT, font=MONO)


def _dimension(panel, gpu, a, b, away, words, top=30):
    """A drawing's dimension line: from a to b, set off by `away`, with end lines and the length."""
    ends = np.array((a, b), float)
    pixels = gpu.place(np.concatenate((ends, ends + away))) + (0, top)
    pa, pb, qa, qb = [tuple(int(v) for v in point) for point in np.round(pixels)]
    for start, end in ((pa, qa), (pb, qb)):
        cv2.line(panel, start, end, DIM, 1, cv2.LINE_AA)
    cv2.line(panel, qa, qb, WHITE, 1, cv2.LINE_AA)
    for point in (qa, qb):
        cv2.circle(panel, point, 2, WHITE, -1, cv2.LINE_AA)
    middle = ((qa[0] + qb[0]) // 2, (qa[1] + qb[1]) // 2)
    _box(panel, middle[0] - 13, middle[1] - 8, 26, 14, INK, 0.8)
    text(panel, words, (middle[0], middle[1] + 4), WHITE, 10, 600, cv2.PUT_TEXT_ALIGN_CENTER, font=MONO)


# (layer, title, footnote, column, drawing)
_VIEWS = (
    ("depth3d", "3D SCAN", "YOUR CAMERA PICTURE IN DEPTH / RELATIVE, ONE SIDE", 0, _scan3d),
    ("skeleton3d", "3D BODY", "TEMPLATE POSED BY YOUR JOINTS / DEPTH ESTIMATED", 0, _body3d),
    ("mannequin", "MEASURED BODY", "TEMPLATE AT YOUR MEASURED SIZES", 0, _mannequin),
    ("face3d", "3D FACE", "YOUR FACE MESH / 468 POINTS / DEPTH ESTIMATED", 1, _face3d),
    ("hands3d", "3D HANDS", "TEMPLATE POSED BY 21 POINTS A HAND", 1, _hands3d),
)


# --- drawing pieces --------------------------------------------------------------------
_RAMP = " .:-=+*#%@"  # dark to light


def _glyph(char):
    """One character as an 8 by 13 ink mask, drawn once for the ASCII layer."""
    cell = np.zeros((13, 8, 3), np.uint8)
    if char != " ":
        cv2.putText(cell, char, (1, 10), WHITE, MONO, 11, 500)
    return cell[:, :, 0]


_scratch = np.zeros((1, 1, 3), np.uint8)
_advances = {}


def _advance(char, font, size, weight):
    key = (char, id(font), size, weight)
    if key not in _advances:
        advance = cv2.putText(_scratch, char, (0, 0), WHITE, font, size, weight)[0][0]
        # OpenCV gives a space, a colon or a full stop about 2 px at these sizes, narrower than
        # the font draws them, so "Match: 0.71" ran together.
        _advances[key] = max(advance, size * 0.3) if char in " :;.,'" else advance
    return _advances[key]


def _width(words, font, size, weight, tracking=0.0):
    return int(sum(_advance(c, font, size, weight) for c in words) + tracking * max(len(words) - 1, 0))


def text(canvas, words, org, colour, size=13, weight=500, align=cv2.PUT_TEXT_ALIGN_LEFT, *, tracking=0.0,
         font=SANS, shadow=True):
    """Text with a soft dark edge so it reads on any background. `tracking` spaces the letters out.

    Set letter by letter: OpenCV's own layout drops the space after a colon.
    """
    x, y = int(org[0]), int(org[1])
    if align != cv2.PUT_TEXT_ALIGN_LEFT:
        width = _width(words, font, size, weight, tracking)
        x -= width if align == cv2.PUT_TEXT_ALIGN_RIGHT else width // 2
    cursor = x
    for char in words:
        if char != " ":
            if shadow:
                cv2.putText(canvas, char, (int(cursor) + 1, y + 1), INK, font, size, weight)
            cv2.putText(canvas, char, (int(cursor), y), colour, font, size, weight)
        cursor += _advance(char, font, size, weight) + tracking


def line(canvas, a, b, colour):
    """A thin line with a dark edge, so it shows on light and dark backgrounds alike."""
    cv2.line(canvas, a, b, INK, 3, cv2.LINE_AA)
    cv2.line(canvas, a, b, colour, 1, cv2.LINE_AA)


def callout(canvas, anchor, lines, colour, side):
    """A small square on the point, a leader line out and up, and the label on its shelf.

    side: 1 to put the label to the right of the point, -1 to the left; it flips when there is no room.
    """
    h, w = canvas.shape[:2]
    ax, ay = int(anchor[0]), int(anchor[1])
    width = max(_width(words, SANS, 13, 500, 1.5) for words in lines) + 10
    if not 14 <= ax + side * (50 + width) <= w - 14:
        side = -side
    elbow = (ax + side * 50, int(min(max(ay - 40, 24 + 17 * len(lines)), h - 60)))
    end_x = elbow[0] + side * width
    cv2.rectangle(canvas, (ax - 4, ay - 4), (ax + 4, ay + 4), INK, 3)
    cv2.rectangle(canvas, (ax - 4, ay - 4), (ax + 4, ay + 4), colour, 1)
    line(canvas, (ax + side * 4, ay - 4), elbow, colour)
    line(canvas, elbow, (end_x, elbow[1]), colour)
    left = min(elbow[0], end_x) + 5
    for i, words in enumerate(reversed(lines)):
        text(canvas, words, (left, elbow[1] - 7 - 17 * i), colour, 13, 500, tracking=1.5)


def _diamond(canvas, centre, size, colour, *, filled):
    """The Watch Dogs 1 target mark."""
    x, y = centre
    corners = np.array(((x, y - size), (x + size, y), (x, y + size), (x - size, y)), np.int32)
    cv2.polylines(canvas, [corners], True, INK, 3, cv2.LINE_AA)
    if filled:
        cv2.fillConvexPoly(canvas, corners, colour, cv2.LINE_AA)
    cv2.polylines(canvas, [corners], True, colour, 1, cv2.LINE_AA)
    cv2.circle(canvas, centre, 1, colour, -1)


def _box(canvas, x, y, w, h, colour, opacity=1.0):
    """A filled box; below full opacity the picture shows through."""
    x0, y0 = max(int(x), 0), max(int(y), 0)
    x1, y1 = min(int(x + w), canvas.shape[1]), min(int(y + h), canvas.shape[0])
    if x1 <= x0 or y1 <= y0:
        return
    region = canvas[y0:y1, x0:x1]
    if opacity >= 1.0:
        region[:] = colour
    else:
        cv2.addWeighted(region, 1 - opacity, np.full_like(region, colour), opacity, 0, dst=region)


def _fit(words, width, size):
    """Shorten to fit `width` pixels, with an ellipsis."""
    if _width(words, SANS, size, 400) <= width:
        return words
    while words and _width(words + "…", SANS, size, 400) > width:
        words = words[:-1]
    return words + "…"


def wrap(words, width, size):
    lines, current = [], ""
    for word in words.split():
        trial = f"{current} {word}".strip()
        if current and _width(trial, SANS, size, 400) > width:
            lines.append(current)
            current = word
        else:
            current = trial
    return lines + [current] if current else lines
