"""His swipes: an open hand sweeping fast across in front of him, from its own side to the other, or down.

Found from his own takes and set against half an hour of his hands doing other things
(docs/experiments/2026-12-16-swipe.md). The sweep inwards counts and the slow way back does not, so each hand
has one direction. One hand only: with two in the picture the hand model can swap them, which looks like a sweep.

No camera, window or clock: times come in.
"""

from collections import deque

import numpy as np

from gesture_control.config import (
    SWIPE_DOWN_FAR, SWIPE_DOWN_FROM, SWIPE_DOWN_GAP_S, SWIPE_DOWN_LEVEL, SWIPE_DOWN_S, SWIPE_FAR, SWIPE_FAST,
    SWIPE_FASTEST, SWIPE_GAP_S, SWIPE_LEVEL, SWIPE_OPEN, SWIPE_REST_S, SWIPE_S, SWIPE_SAME, SWIPE_STRAIGHT,
    WORKSHOP_LOWERED,
)
from gesture_control.hand_rig import palm

_FINGERS = (8, 6), (12, 10), (16, 14), (20, 18)  # the tip and the middle joint of each
# What the hand model calls each hand in the mirrored picture, and the way it sweeps there.
_INWARDS = {"Left": ("left", -1), "Right": ("right", 1)}


def _straight(hand):
    """How many of the four fingers are straight."""
    at = np.array([(p.x, p.y, p.z) for p in hand.world_landmarks])
    far = np.linalg.norm(at - at[0], axis=1)
    return sum(far[tip] > SWIPE_STRAIGHT * far[joint] for tip, joint in _FINGERS)


class Swipes:
    def __init__(self):
        # {what the model calls the hand: its (time, palm in picture heights, straight fingers)}. Kept apart, as a
        # blurred hand is called the other one for a picture.
        self._paths = {label: deque() for label in _INWARDS}
        self._after = -np.inf

    def _clear(self):
        for path in self._paths.values():
            path.clear()

    def step(self, now, hands, width, height, free):
        """"left", "right" or "down" when one has just been made, else None. `free`: no hand is holding or pulling."""
        if len(hands) == 2 and np.linalg.norm(np.subtract(*(palm(one.image_landmarks, width, height) for one in hands))
                                              ) < SWIPE_SAME:
            hands = hands[:1]  # one blurred hand, found twice
        if not free or len(hands) > 1:
            self._clear()
            return None
        if not hands or hands[0].handedness_label not in _INWARDS:
            return None  # a fast hand is missed for a picture or two
        hand, here = hands[0], palm(hands[0].image_landmarks, width, height)
        path = self._paths[hand.handedness_label]
        if path:
            then, there, _ = path[-1]
            if now - then > SWIPE_DOWN_GAP_S or abs(here[0] - there[0]) > SWIPE_FASTEST * (now - then):
                path.clear()
        path.append((now, here, _straight(hand)))
        while now - path[0][0] > SWIPE_DOWN_S:
            path.popleft()
        if now < self._after:
            return None
        points = list(path)
        for i, (then, there, _) in enumerate(points[:-1]):
            way = _way(hand.handedness_label, there, here, now - then, max(np.diff([at for at, _, _ in points[i:]])))
            if way is not None and np.median([straight for _, _, straight in points[i:]]) >= SWIPE_OPEN:
                self._clear()
                self._after = now + SWIPE_REST_S
                return way
        return None


def _way(label, there, here, took, gap):
    """Which swipe going from `there` to `here` is, or None. `gap`: the longest it was not seen for."""
    across, down = here - there
    way, sign = _INWARDS[label]
    if (across * sign >= max(SWIPE_FAR, SWIPE_FAST * took) and abs(down) <= SWIPE_LEVEL * abs(across)
            and took <= SWIPE_S and gap <= SWIPE_GAP_S and max(there[1], here[1]) <= WORKSHOP_LOWERED):
        return way
    if (down >= max(SWIPE_DOWN_FAR, SWIPE_FAST * took) and abs(across) <= SWIPE_DOWN_LEVEL * down
            and there[1] <= SWIPE_DOWN_FROM):
        return "down"
    return None
