"""One hand reaches the whole electronics bench, as a trackpad reaches a whole screen.

The bench is 47 cm across where the hand is, which asks for 58 cm of hand; in his takes one hand keeps within about 20.
So a quick hand goes further than it moves, and a slow one goes as it moves, to find a hole with. Away from where it
came up it goes further than back towards it, which brings the hand home by itself over a few moves, not to the
camera's edge.
"""

import math
from dataclasses import dataclass, replace

import numpy as np

from gesture_control.config import (
    REACH_AWAY, REACH_BACK, REACH_FAST_CM_S, REACH_JUMP_CM_S, REACH_KEEP_S, REACH_LIMITS_CM, REACH_SLOW_CM_S,
    REACH_SPEED_S, WORKSHOP_EYE_CM,
)


@dataclass
class _Track:
    home: np.ndarray  # where on the glass the hand came up
    hand: np.ndarray  # where it is
    shown: np.ndarray  # and where it is taken to be
    speed: np.ndarray  # cm a second, smoothed as a direction, so that a tremble is no speed
    when: float


class Reach:
    def __init__(self):
        self._tracks = {}

    def step(self, now, hands, as_is=()):
        """{track: Hand} with each hand where it reaches to. `as_is`: those that hold the whole board, which goes as
        the hand does."""
        found = {}
        for name, hand in hands.items():
            near = WORKSHOP_EYE_CM / (WORKSHOP_EYE_CM - hand.point[2])  # on the glass, as seen
            at = hand.point[:2] * near
            track = self._tracks.get(name)
            if track is None or now - track.when > REACH_KEEP_S:
                track = self._tracks[name] = _Track(at, at, at, np.zeros(2), now)
            dt, moved = now - track.when, at - track.hand
            jumped = np.linalg.norm(moved) > REACH_JUMP_CM_S * dt
            if dt > 0 and not jumped:
                track.speed = track.speed + (moved / dt - track.speed) * (1 - math.exp(-dt / REACH_SPEED_S))
            further = 1.0 if jumped or name in as_is else _further(
                np.linalg.norm(track.speed), moved @ (track.hand - track.home))
            track.shown = np.clip(track.shown + moved * further, *REACH_LIMITS_CM)
            track.hand, track.when = at, now
            by = np.array((*(track.shown / near), hand.point[2])) - hand.point
            found[name] = replace(hand, point=hand.point + by, arm=None if hand.arm is None else hand.arm + by)
        return found


def _further(speed, outward):
    """How many cm it goes for one of the hand."""
    share = min(max((speed - REACH_SLOW_CM_S) / (REACH_FAST_CM_S - REACH_SLOW_CM_S), 0.0), 1.0)
    return 1 + share * ((REACH_AWAY if outward >= 0 else REACH_BACK) - 1)
