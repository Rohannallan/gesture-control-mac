"""Recording landmark sessions to disk and loading them back.

A recording is a JSON Lines text file. It holds hand landmarks and the control
settings that were changed, never camera images.

    {"format": "gesture-control-recording", "version": 1, "width": 640, "height": 480}
    {"t": 0.0, "hand": [[x, y], ... 21 points ...]}
    {"t": 0.0333, "hand": null}
    {"t": 0.0333, "toggle": "control"}

- First line: the header. `width` and `height` are the camera frame size in pixels.
- A `hand` line is one processed camera frame, in order. `t` is seconds since the first
  frame. The 21 points are MediaPipe's hand landmarks, normalized (0..1) to the mirrored
  frame; `null` means no hand was found on that frame.
- A `toggle` line records "control", "clicking" or "drag" being flipped after the frame
  above it. Control and drag start off, clicking starts on.
"""

import json
from dataclasses import dataclass
from typing import Optional

from gesture_control.perception import HandFrame, Point

FORMAT, VERSION = "gesture-control-recording", 1
TOGGLES = ("control", "clicking", "drag")


@dataclass(frozen=True)
class Frame:
    t: float
    hand: Optional[HandFrame]


@dataclass(frozen=True)
class Toggle:
    t: float
    name: str


@dataclass(frozen=True)
class Recording:
    width: int
    height: int
    events: tuple  # of Frame and Toggle, in the order they happened


class Recorder:
    """Writes one recording. Refuses to overwrite an existing file."""

    def __init__(self, path, width, height):
        self.path = path
        self.frames = 0
        self._t0 = self._t = None
        self._file = open(path, "x")
        self._write({"format": FORMAT, "version": VERSION, "width": width, "height": height})

    def frame(self, now, hand):
        if self._t0 is None:
            self._t0 = now
        self._t = round(now - self._t0, 4)
        points = None if hand is None else [[round(p.x, 5), round(p.y, 5)] for p in hand.image]
        self._write({"t": self._t, "hand": points})
        self.frames += 1

    def toggle(self, name):
        self._write({"t": self._t or 0.0, "toggle": name})

    def close(self):
        self._file.close()

    def _write(self, row):
        self._file.write(json.dumps(row, separators=(",", ":")) + "\n")


def load(path):
    with open(path) as f:
        rows = [json.loads(line) for line in f if line.strip()]
    header = rows[0] if rows else {}
    if header.get("format") != FORMAT:
        raise ValueError(f"{path} is not a gesture-control recording")
    if header.get("version") != VERSION:
        raise ValueError(f"{path} is recording version {header.get('version')}; this code reads version {VERSION}")
    events = []
    for row in rows[1:]:
        if "toggle" in row:
            if row["toggle"] not in TOGGLES:
                raise ValueError(f"{path}: unknown toggle {row['toggle']!r}")
            events.append(Toggle(row["t"], row["toggle"]))
        else:
            hand = row["hand"]
            events.append(Frame(row["t"], None if hand is None else HandFrame(tuple(Point(x, y, 0.0) for x, y in hand))))
    return Recording(header["width"], header["height"], tuple(events))
