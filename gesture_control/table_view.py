"""How the electronics bench is zoomed and slid by hand. It lies still unless a hand means to move it.

Thumb and middle finger together, moved up or down, zoom at that hand, whatever is under it. Both hands pinched, moved
apart or together, zoom between them. Once zoomed in, a pinch on nothing slides it. It is never smaller than the whole
table, and its edges never come in past the screen's, so zoomed out it always lies where it did.
"""

import math
from dataclasses import replace

import numpy as np

from gesture_control.config import (
    CIRCUIT_AIM_CM, CIRCUIT_VIEW_S, CIRCUIT_ZOOM_CM, CIRCUIT_ZOOM_MOST, CIRCUIT_ZOOM_SLACK, REACH_LIMITS_CM,
)


class TableView:
    def __init__(self, home):
        self.home = home
        self._goal = None  # the pose it is on its way to
        self._from = None  # when these hands began: (they, its scale, the place on the board, where on the glass, span)

    def stop(self):
        self._goal = self._from = None

    def hands(self, pose, eye, hands):
        """The hands that move it, {track: Hand}, on one picture."""
        if not hands or not all(hand.seen for hand in hands.values()):
            self._from = None
            return
        at = np.mean([hand.point[:2] for hand in hands.values()], axis=0)
        own = [hand.point[:2] if hand.own is None else hand.own for hand in hands.values()]
        zooms = len(own) == 2 or any(hand.pulling for hand in hands.values())
        # Both are such that 1 more is e times as large.
        span = math.log(max(np.linalg.norm(own[1] - own[0]), 1.0)) if len(own) == 2 else own[0][1] / CIRCUIT_ZOOM_CM
        if self._from is None or self._from[0] != (hands.keys(), zooms):
            self._from = (set(hands), zooms), pose.scale, _on_board(pose, eye, at), at, span
            return
        _, scale, place, began, before = self._from
        if len(own) == 2 or not zooms:
            at = began + _past(at - began, CIRCUIT_AIM_CM)
        else:
            at = began
        if zooms:
            scale = scale * math.exp(float(_past(np.array([span - before]), CIRCUIT_ZOOM_SLACK)[0]))
        self._goal = self.placed(pose, eye, place, at, scale)

    def placed(self, pose, eye, place, at, scale):
        """The pose at `scale` that shows `place` on the board at `at` on the glass, as near as the edges let it."""
        scale = float(np.clip(scale, self.home.scale, self.home.scale * CIRCUIT_ZOOM_MOST))
        arm, larger = scale * pose.turn.apply((*place, 0.0)), scale / self.home.scale
        across = eye[:2] + (at - eye[:2]) * (eye[2] - arm[2]) / eye[2] - arm[:2]
        middle = self.home.position[:2] * larger
        across = np.clip(across, *(middle + np.array(limit) * (larger - 1) for limit in REACH_LIMITS_CM))
        return replace(pose, position=np.array((*across, self.home.position[2])), scale=scale)

    def advance(self, dt, pose):
        """The pose a moment later."""
        goal = self._goal
        if goal is None:
            return pose
        away, grown = goal.position - pose.position, goal.scale / pose.scale
        if self._from is None and np.linalg.norm(away) < 0.01 and abs(grown - 1) < 0.001:
            self._goal = None
            return replace(pose, position=goal.position, scale=goal.scale)
        share = 1 - math.exp(-dt / CIRCUIT_VIEW_S)
        return replace(pose, position=pose.position + away * share, scale=pose.scale * grown ** share)


def _on_board(pose, eye, at):
    """The place on the board that is seen at `at` on the glass, (x, y)."""
    back = pose.turn.inv()
    start = back.apply(eye - pose.position) / pose.scale
    way = back.apply(np.array((*at, 0.0)) - eye)
    return (start - way * start[2] / way[2])[:2]


def _past(moved, slack):
    """`moved` less its first `slack`, which a hand that only trembles does not get past."""
    far = float(np.linalg.norm(moved))
    return moved * max(far - slack, 0.0) / max(far, 1e-9)
