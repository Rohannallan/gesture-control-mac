"""Pointer tracking: which part of the hand steers the cursor, and how it is smoothed."""

import math

import numpy as np

from gesture_control.config import (
    POINTER_BASE,
    POINTER_FINGER_LAG,
    POINTER_LANDMARK,
    SMOOTH_BETA,
    SMOOTH_D_CUTOFF,
    SMOOTH_MIN_CUTOFF,
)
from gesture_control.mapping import to_region


class OneEuro:
    """One Euro filter for a small vector (Casiez et al. 2012)."""

    def __init__(self, min_cutoff, beta, d_cutoff=SMOOTH_D_CUTOFF):
        self.min_cutoff, self.beta, self.d_cutoff = min_cutoff, beta, d_cutoff
        self.reset()

    def reset(self):
        self.x = self.dx = self.t = None

    @staticmethod
    def _alpha(dt, cutoff):
        return 1.0 / (1.0 + 1.0 / (2 * math.pi * cutoff * dt))

    def __call__(self, x, t):
        if self.x is None:
            self.x, self.dx, self.t = x, np.zeros_like(x), t
            return x
        dt = max(t - self.t, 1e-3)
        a_d = self._alpha(dt, self.d_cutoff)
        self.dx = a_d * (x - self.x) / dt + (1 - a_d) * self.dx
        cutoff = self.min_cutoff + self.beta * float(np.linalg.norm(self.dx))
        a = self._alpha(dt, cutoff)
        self.x, self.t = a * x + (1 - a) * self.x, t
        return self.x


class PointerTracker:
    """Turns hand landmarks into a smoothed pointer position in region coordinates (0..1).

    The pointer is "index knuckle + fingertip offset". While the hand is open the offset
    trails the fingertip, so the fingertip steers. While a pinch is forming the offset is
    left alone, so curling the finger toward the thumb does not drag the pointer with it.
    """

    def __init__(self):
        self._smooth = OneEuro(SMOOTH_MIN_CUTOFF, SMOOTH_BETA)
        self._offset = None
        self._t = 0.0
        self.raw = self.filtered = None  # the last position before and after smoothing; None with no hand

    def update(self, landmarks, fingertip_steers, now):
        tip, base = landmarks[POINTER_LANDMARK], landmarks[POINTER_BASE]
        base_pos = to_region(base.x, base.y)
        reach = to_region(tip.x, tip.y) - base_pos
        if self._offset is None:
            self._offset = reach
        elif fingertip_steers:
            dt = now - self._t
            self._offset = self._offset + dt / (POINTER_FINGER_LAG + dt) * (reach - self._offset)
        self._t = now
        self.raw = base_pos + self._offset
        self.filtered = self._smooth(self.raw, now)
        return self.filtered

    def restart_smoothing(self):
        """Forget the filter's history so the next position is taken as-is.

        Used when the cursor has been held somewhere else, so it does not slide back.
        """
        self._smooth.reset()

    def reset(self):
        """Forget everything, for when the hand has gone."""
        self._offset = None
        self._smooth.reset()
        self.raw = self.filtered = None
