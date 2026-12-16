"""Hands between the camera's pictures: the screen is drawn some 80 times a second and the camera gives 30, already old.

Each hand goes on as it was moving, for a share of the time since its picture. Nothing is made up of a hand that is
not seen: it stays where it was.
"""

from collections import deque
from dataclasses import replace

from scipy.spatial.transform import Rotation

from gesture_control.config import HAND_GONE_S, WORKSHOP_LEAD, WORKSHOP_LEAD_BACK, WORKSHOP_LEAD_MOST_S


class Lead:
    def __init__(self):
        self._stamp, self._hands = None, {}
        self._past = {}  # track -> its last seen (stamp, Hand)s

    def see(self, stamp, hands):
        """One picture's hands, {track: Hand}."""
        self._stamp, self._hands = stamp, hands
        for name, hand in hands.items():
            if not hand.seen:
                continue
            past = self._past.setdefault(name, deque(maxlen=WORKSHOP_LEAD_BACK + 1))
            if past and stamp - past[-1][0] > HAND_GONE_S:
                past.clear()
            past.append((stamp, hand))

    def at(self, now):
        """The hands as they will be about `now`."""
        return {name: self._ahead(name, hand, now) for name, hand in self._hands.items()}

    def _ahead(self, name, hand, now):
        past = self._past.get(name, ())
        if not hand.seen or len(past) <= WORKSHOP_LEAD_BACK:
            return hand
        since, then = past[0]
        share = min(max(now - self._stamp, 0.0), WORKSHOP_LEAD_MOST_S) * WORKSHOP_LEAD / (self._stamp - since)
        turn, arm = hand.turn, hand.arm
        if turn is not None and then.turn is not None:
            turn = Rotation.from_rotvec((turn * then.turn.inv()).as_rotvec() * share) * turn
        if arm is not None and then.arm is not None:
            arm = arm + (arm - then.arm) * share
        return replace(hand, point=hand.point + (hand.point - then.point) * share, turn=turn, arm=arm)
