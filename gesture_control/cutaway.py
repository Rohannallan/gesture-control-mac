"""Looking inside: an open hand as the blade that cuts the model, along one of its own three ways.

The cut lies through the hand, across the way the palm faces, and goes with the hand as it moves. What is on his
side of it is not drawn. Let go of, the cut stays in the model and turns with it.
"""

import numpy as np

from gesture_control.config import CUT_SWITCH


class Cut:
    def __init__(self):
        self.following = True  # it goes with an open hand; False: it stays
        self._axis, self._side, self._at = 2, 1.0, 0.0  # across the model's own z, through its middle

    def step(self, workshop, hands):
        """One picture's hands. A pinch leaves the cut where it is, and the hand free to hold things."""
        if any(hand.pinched for hand in hands.values()):
            self.following = False
        back = workshop.pose.turn.inv()
        eye = back.apply(workshop.eye - workshop.pose.position)
        hand = next((hand for hand in hands.values() if hand.seen and hand.turn is not None), None)
        if not self.following or hand is None or hand.pulling:
            return
        faces = np.abs(back.apply(hand.turn.as_matrix()[:, 2]))
        axis = int(np.argmax(faces))
        if faces[axis] > faces[self._axis] + CUT_SWITCH:  # clearly another way, not a hand between two
            self._axis = axis
        self._side = 1.0 if eye[self._axis] >= 0 else -1.0
        most = workshop.assembly.reach()[self._axis]
        at = back.apply(hand.point - workshop.pose.position)[self._axis] / workshop.pose.scale
        self._at = float(np.clip(at, -most, most))

    def plane(self, pose):
        """(a direction, how far): points of the scene further than that along it are cut away."""
        along = pose.turn.apply(np.eye(3)[self._axis] * self._side)
        return along, float(along @ pose.position) + pose.scale * self._side * self._at
