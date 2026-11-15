"""Coordinate mapping: camera image -> active region -> primary display.

The one place these transforms are written down. Image coordinates are normalized
(0..1) in the mirrored camera frame, so moving the hand right moves the cursor right.
"""

from typing import NamedTuple

import numpy as np

from gesture_control.config import ACTIVE_REGION


class Display(NamedTuple):
    """The primary display in screen points."""

    x: float
    y: float
    width: float
    height: float


def to_region(x, y):
    """Camera-normalized point -> 0..1 inside the active region (unclamped)."""
    l, t, r, b = ACTIVE_REGION
    return np.array([(x - l) / (r - l), (y - t) / (b - t)])


def to_screen(n, display):
    """Region-normalized point -> screen points, kept 1pt inside the display."""
    x = display.x + min(max(n[0], 0.0), 1.0) * (display.width - 1)
    y = display.y + min(max(n[1], 0.0), 1.0) * (display.height - 1)
    return (x, y)
