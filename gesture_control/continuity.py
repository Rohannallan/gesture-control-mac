"""Keeping a person's name while their face is hidden, by following their body (medical B7).

Face identity lets a name go once the face has been out of view for IDENTITY_LOST_S: a head
down on the desk, or bending to the floor, made the person "nobody" at the very moment an
incident needs to know whose it is. This follows the body instead.

The chain starts when the body and the face are seen together and belong together: the pose
model's nose within CONTINUITY_NOSE_WIDTHS shoulder-widths of the face model's nose. It holds
while both shoulders keep being seen, with no gap longer than CONTINUITY_GAP_S. A longer gap
breaks it, and only the face, seen again with the body, starts it again. While the chain holds,
the name already confirmed by the face is kept; nobody is named from the body alone.

Not compared with the person's body profile: in these takes a check on size would only have
added ways to break the chain during a fall. Telling two people apart by body waits for
recordings of a second person.
"""

import math

from gesture_control.config import CONTINUITY_GAP_S, CONTINUITY_NOSE_WIDTHS
from gesture_control.perception import NOSE


def _shoulders(body):
    if body is None or not body.valid:
        return None
    joints = {joint.name: joint.landmark for joint in body.joints}
    left, right = joints.get("left_shoulder"), joints.get("right_shoulder")
    return None if left is None or right is None else (joints.get("nose"), left, right)


def belongs(raw):
    """Whether the body in this frame is the face's: their noses together. False if either is missing."""
    seen = _shoulders(raw.body)
    head = raw.head
    if seen is None or head is None or not head.valid or not head.face_landmarks or seen[0] is None:
        return False
    nose, left, right = seen
    width, height = raw.camera.width, raw.camera.height
    span = math.hypot((left.x - right.x) * width, (left.y - right.y) * height)
    face_nose = head.face_landmarks[NOSE]
    apart = math.hypot((nose.x - face_nose.x) * width, (nose.y - face_nose.y) * height)
    return span > 0 and apart / span <= CONTINUITY_NOSE_WIDTHS


def body_in_view(raw):
    """Whether both shoulders of a body are in view in this frame."""
    return _shoulders(raw.body) is not None


class BodyContinuity:
    """Whether the body seen with the face is still in view. One owner: the camera loop."""

    def __init__(self):
        self.reset()

    def reset(self):
        self.holding = False
        self._seen_at = None

    def update(self, now, raw):
        """Follow one frame at session time `now`; returns whether the chain holds."""
        if _shoulders(raw.body) is not None:
            if self._seen_at is not None and now - self._seen_at > CONTINUITY_GAP_S:
                self.holding = False
            self._seen_at = now
        elif self._seen_at is None or now - self._seen_at > CONTINUITY_GAP_S:
            self.holding = False
        if belongs(raw):
            self.holding = True
        return self.holding
