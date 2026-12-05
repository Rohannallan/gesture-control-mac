"""Breathing movement from the shoulders (medical F4). UNPROVEN, held back (BREATHING_PROVEN).

Sitting still, the shoulders rise and fall a little with each breath. Over the last
BREATHING_WINDOW_S of body readings this takes the shoulders' height in shoulder-widths (the same
near or far), removes the slow drift, and finds the strongest rhythm between 6 and 42 a minute.

It says one of three things, and never more:
- "measured": a rate a minute, when the person was still and the rhythm stood out;
- "moving": they moved too much for breathing to be seen;
- "unclear": still, but no rhythm stood out, or too few readings to tell.
"Unclear" is not "not breathing", and a rate is not a health result (scope §26): this is
movement the camera sees, and a missing measurement stays missing.
"""

from collections import deque
from dataclasses import dataclass
from typing import Optional

import numpy as np

from gesture_control.config import (
    BREATHING_MIN_STRENGTH, BREATHING_PROVEN, BREATHING_STILL_WIDTHS, BREATHING_WINDOW_S,
)
from gesture_control.drop import shoulders

_RATE_HZ = 15.0  # the body model's rate, which the readings are resampled to
_BAND_HZ = (0.1, 0.7)  # 6 to 42 a minute
_COVERAGE = 0.8  # the share of the window that must have readings


@dataclass(frozen=True)
class Breathing:
    state: str  # "measured", "moving" or "unclear"
    per_minute: Optional[float] = None
    strength: Optional[float] = None  # the rhythm's peak over the band's middle
    movement_widths: Optional[float] = None  # standard deviation of the shoulders' height, drift removed


def breathing(times, heights):
    """The Breathing of shoulder heights (in shoulder-widths) at times (seconds), oldest first."""
    times, heights = np.asarray(times, float), np.asarray(heights, float)
    if len(times) < 2 or times[-1] - times[0] < _COVERAGE * BREATHING_WINDOW_S \
            or len(times) < _COVERAGE * BREATHING_WINDOW_S * _RATE_HZ / 2:
        return Breathing("unclear")
    grid = np.arange(times[0], times[-1], 1 / _RATE_HZ)
    signal = np.interp(grid, times, heights)
    signal = signal - np.polyval(np.polyfit(grid - grid[0], signal, 1), grid - grid[0])
    movement = float(signal.std())
    if movement > BREATHING_STILL_WIDTHS:
        return Breathing("moving", movement_widths=movement)
    size = 4096
    spectrum = np.abs(np.fft.rfft(signal * np.hanning(len(signal)), size))
    freqs = np.fft.rfftfreq(size, 1 / _RATE_HZ)
    band = np.flatnonzero((freqs >= _BAND_HZ[0]) & (freqs <= _BAND_HZ[1]))
    peak = band[np.argmax(spectrum[band])]
    middle = float(np.median(spectrum[band]))
    strength = float(spectrum[peak]) / middle if middle > 0 else 0.0
    if strength < BREATHING_MIN_STRENGTH:
        return Breathing("unclear", strength=strength, movement_widths=movement)
    return Breathing("measured", round(float(freqs[peak]) * 60, 1), strength, movement)


class BreathingWatcher:
    """The shoulders' height over the window. One owner: MedicalWatch."""

    def __init__(self):
        self.reset()

    def reset(self):
        self._readings = deque()
        self._last = None

    def update(self, now, raw):
        """Take one frame's body reading at session time `now` (each new reading once)."""
        body = raw.body
        if body is None or body.source_timestamp_ns == self._last:
            return
        self._last = body.source_timestamp_ns
        found = shoulders(raw)
        if found is not None and found[1] > 0:
            self._readings.append((now, found[0] / found[1]))
        while self._readings and now - self._readings[0][0] > BREATHING_WINDOW_S:
            self._readings.popleft()

    def reading(self):
        if not self._readings:
            return Breathing("unclear")
        times, heights = zip(*self._readings)
        return breathing(times, heights)


def describe(reading):
    """One line for the lab, marked unproven while it is."""
    words = {"measured": f"{reading.per_minute:.0f} a minute" if reading.per_minute is not None else "measured",
             "moving": "moving too much to see", "unclear": "unclear"}[reading.state]
    return f"Breathing movement{'' if BREATHING_PROVEN else ' (unproven)'}: {words}"
