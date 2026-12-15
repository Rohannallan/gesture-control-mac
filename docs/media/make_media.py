"""Make the pictures in the repository README from what is already in the repository.

    .venv/bin/python docs/media/make_media.py

gestures.gif: recorded hand landmarks (tests/fixtures/recordings) beside what the program did
with them (tests/fixtures/expected, which the replay tests check). No camera picture exists.

workshop.gif: the workshop's own renderer and engine model. The turn is scripted, not a hand.

Needs ffmpeg on the PATH.
"""

import json
import math
import subprocess
import sys
from pathlib import Path

import cv2
import numpy as np

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

FIXTURES = ROOT / "tests" / "fixtures"
MEDIA = Path(__file__).resolve().parent
FPS = 15
W, H = 960, 440
BACK, PANEL, GRID, DIM, WHITE = (16, 13, 11), (25, 20, 17), (44, 36, 31), (150, 138, 128), (240, 236, 232)  # BGR
CYAN, AMBER = (224, 208, 63), (74, 170, 255)
BONES = ((0, 1), (1, 2), (2, 3), (3, 4), (0, 5), (5, 6), (6, 7), (7, 8), (5, 9), (9, 10), (10, 11), (11, 12),
         (9, 13), (13, 14), (14, 15), (15, 16), (13, 17), (17, 18), (18, 19), (19, 20), (0, 17))
HAND, SCREEN = (24, 64, 432, 324), (480, 64, 456, 324)  # x, y, width, height
DISPLAY = (1000, 800)  # the fake display the expected files were made on

# title, recording, expected file, from and to in seconds
CLIPS = (
    ("POINT", "pointer_targets", "pointer_normal__pointer_targets", 9.1, 13.4),
    ("PINCH TO CLICK", "single_clicks_drag_mode", "single_click__single_clicks_drag_mode", 1.5, 7.0),
    ("DOUBLE PINCH TO OPEN", "double_pinch_drag_mode", "double_click__double_pinch_drag_mode", 0.3, 4.3),
    ("HOLD TO DRAG", "drag_window", "drag__drag_window", 0.5, 5.0),
    ("MIDDLE FINGER TO SCROLL", "scroll_travel", "scroll_not_click__scroll_travel", 1.0, 5.5),
)


def words(picture, text, at, colour=WHITE, size=0.5, thick=1):
    cv2.putText(picture, text, at, cv2.FONT_HERSHEY_DUPLEX, size, colour, thick, cv2.LINE_AA)


def load(recording, expected):
    rows = [json.loads(line) for line in (FIXTURES / "recordings" / f"{recording}.jsonl").read_text().splitlines()[1:]]
    frames = [(row["t"], row["hand"]) for row in rows if "hand" in row]
    return frames, json.loads((FIXTURES / "expected" / f"{expected}.json").read_text())


def on_screen(x, y):
    left, top, width, height = SCREEN
    return int(left + x / DISPLAY[0] * width), int(top + y / DISPLAY[1] * height)


def base(title):
    picture = np.full((H, W, 3), BACK, np.uint8)
    for left, top, width, height in (HAND, SCREEN):
        cv2.rectangle(picture, (left, top), (left + width, top + height), PANEL, -1)
        cv2.rectangle(picture, (left, top), (left + width, top + height), GRID, 1, cv2.LINE_AA)
    words(picture, title, (24, 40), WHITE, 0.75)
    words(picture, "recorded hand landmarks", (24, 414), DIM, 0.45)
    words(picture, "what the program did with them", (480, 414), DIM, 0.45)
    return picture


def gestures():
    for title, recording, expected, start, end in CLIPS:
        frames, did = load(recording, expected)
        if len(frames) != len(did["states"]):
            raise SystemExit(f"{recording}: {len(frames)} frames, {len(did['states'])} states")
        cursor = {row[0]: row[2:4] for row in did["cursor"]}
        actions = {}
        for frame, kind, clicks, scroll, x, y in did["actions"]:
            actions.setdefault(frame, []).append((kind, clicks, scroll, x, y))
        path, at, clicks_seen, scrolled, down, due = [], None, [], 0, False, start
        for index, (t, hand) in enumerate(frames):
            at = cursor.get(index, at)
            for kind, clicks, scroll, x, y in actions.get(index, ()):
                at = [x, y]
                if kind == "down":
                    down = True
                    clicks_seen.append((t, x, y, clicks))
                elif kind == "up":
                    down = False
                else:
                    scrolled += scroll
            if at and t >= start:
                path.append(at)
            if t < due:
                continue
            if t > end:
                break
            due += 1 / FPS
            picture = base(title)
            left, top, width, height = SCREEN
            if recording == "scroll_travel":
                for line in range(-40, 80):
                    y = top + 22 + line * 26 + int(scrolled * 0.07) % (26 * 8)
                    if top + 8 < y < top + height - 8:
                        cv2.line(picture, (left + 60, y), (left + 60 + 150 + (line % 8) * 24, y), GRID, 5, cv2.LINE_AA)
            for a, b in zip(path[-24:], path[-23:]):
                cv2.line(picture, on_screen(*a), on_screen(*b), CYAN if not down else AMBER, 1, cv2.LINE_AA)
            for when, x, y, clicks in clicks_seen:
                age = t - when
                if 0 <= age < 0.6:
                    for ring in range(clicks):
                        cv2.circle(picture, on_screen(x, y), int(8 + 45 * age) + 8 * ring, AMBER, 2, cv2.LINE_AA)
            if at:
                cv2.circle(picture, on_screen(*at), 6, AMBER if down else CYAN, -1, cv2.LINE_AA)
            state = did["states"][index]
            active = state != "open"
            if hand:
                # Recorded already mirrored, as its owner sees it.
                x0, y0, w, h = HAND
                points = [(int(x0 + x * w), int(y0 + y * h)) for x, y in hand]
                layer = picture[y0:y0 + h, x0:x0 + w]
                local = [(x - x0, y - y0) for x, y in points]
                for a, b in BONES:
                    cv2.line(layer, local[a], local[b], (130, 118, 60), 2, cv2.LINE_AA)
                for i, point in enumerate(local):
                    tip = i in (4, 8, 12)
                    cv2.circle(layer, point, 6 if tip else 3, (AMBER if active else CYAN) if tip else DIM, -1, cv2.LINE_AA)
            name = {"open": "open hand", "PINCHED": "pinch", "SCROLL": "scroll"}.get(state, state.lower())
            words(picture, name, (480, 40), AMBER if active else CYAN, 0.6)
            yield picture


def workshop():
    from gesture_control.engine_model import engine
    from gesture_control.manipulate import Workshop
    from gesture_control.workshop_view import WorkshopView

    view = WorkshopView((W, 520), engine())
    placed = Workshop(view.reach).matrix()
    count = 6 * FPS
    for i in range(count):
        turn = 2 * math.pi * i / count
        tilt = 0.35 + 0.12 * math.sin(turn)
        c, s, ct, st = math.cos(turn), math.sin(turn), math.cos(tilt), math.sin(tilt)
        spin = np.eye(4)
        spin[:3, :3] = np.array(((1, 0, 0), (0, ct, -st), (0, st, ct))) @ np.array(((c, 0, s), (0, 1, 0), (-s, 0, c)))
        model = placed.copy()
        model[:3, :3] = np.eye(3) * 1.35 * np.cbrt(np.linalg.det(placed[:3, :3]))
        yield cv2.resize(view.draw(model @ spin)[:, 130:830], (560, 416), interpolation=cv2.INTER_AREA)
    view.close()


def save(name, pictures, colours):
    writer = None
    for picture in pictures:
        if writer is None:
            height, width = picture.shape[:2]
            writer = subprocess.Popen(
                ["ffmpeg", "-y", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "bgr24", "-s", f"{width}x{height}",
                 "-r", str(FPS), "-i", "-", "-filter_complex",
                 f"split[a][b];[a]palettegen=max_colors={colours}[p];[b][p]paletteuse=dither=none:diff_mode=rectangle",
                 str(MEDIA / name)], stdin=subprocess.PIPE)
        writer.stdin.write(np.ascontiguousarray(picture).tobytes())
    writer.stdin.close()
    if writer.wait():
        raise SystemExit(f"ffmpeg could not write {name}")


if __name__ == "__main__":
    save("gestures.gif", gestures(), 48)
    save("workshop.gif", workshop(), 64)
