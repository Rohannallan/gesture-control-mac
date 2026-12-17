"""One hand reaches the whole electronics bench: each place a hand can be is a place on the screen, the same for both.

The bench asks for 58 cm of hand as it is; a hand keeps within about half of that. So the screen goes REACH_GAIN times
as far as the hand. A slow hand goes as it moves, to find a hole with, and what that puts it off its place is made up
for on its next quick move; it is never off by more than REACH_OFF_CM.

It once went further the quicker it moved, as a trackpad does, with no place of its own. In his takes the two hands were
then on each other's side of the screen for 58% of the time (17 December 2026).
"""

import math
from dataclasses import dataclass, replace

import numpy as np

from gesture_control.config import (
    REACH_FAST_CM_S, REACH_GAIN, REACH_HOME_CM, REACH_KEEP_S, REACH_LIMITS_CM, REACH_MIDDLE_CM, REACH_OFF_CM,
    REACH_SLACK_CM, REACH_SLOW_CM_S, REACH_SPEED_S,
)
from gesture_control.manipulate import on_the_glass


@dataclass
class _Track:
    hand: np.ndarray  # where on the glass the hand is
    shown: np.ndarray  # and where it is taken to be
    speed: np.ndarray  # cm a second, smoothed as a direction, so that a tremble is no speed
    when: float


class Reach:
    def __init__(self):
        self._tracks = {}

    def step(self, now, hands):
        """{track: Hand} with each hand where it reaches to."""
        found = {}
        for name, hand in hands.items():
            at, track = on_the_glass(hand.point), self._tracks.get(name)
            if track is None or now - track.when > REACH_KEEP_S:
                track = self._tracks[name] = _Track(at, _place(at), np.zeros(2), now)
            off = at - track.hand
            moved = off * max(1 - REACH_SLACK_CM / max(np.linalg.norm(off), 1e-9), 0.0)
            at, dt = track.hand + moved, now - track.when
            if dt > 0:
                track.speed = track.speed + (moved / dt - track.speed) * (1 - math.exp(-dt / REACH_SPEED_S))
            quick = (np.linalg.norm(track.speed) - REACH_SLOW_CM_S) / (REACH_FAST_CM_S - REACH_SLOW_CM_S)
            quick = min(max(quick, 0.0), 1.0)
            off = track.shown + moved * (1 + quick * (REACH_GAIN - 1)) - _place(at)
            off = off * math.exp(-quick * np.linalg.norm(moved) / REACH_HOME_CM)
            off = off * min(REACH_OFF_CM / max(np.linalg.norm(off), 1e-9), 1.0)
            track.shown = np.clip(_place(at) + off, *REACH_LIMITS_CM)
            track.hand, track.when = at, now
            found[name] = replace(hand, point=np.array((*track.shown, 0.0)), own=at)
        return found


def _place(at):
    """Where on the screen a hand at `at` on the glass belongs."""
    return np.clip((at - REACH_MIDDLE_CM) * REACH_GAIN, *REACH_LIMITS_CM)
