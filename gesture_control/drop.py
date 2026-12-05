"""A sudden drop with the face hidden: falling forward onto the desk (scenario RW01).

The chin-down rule needs the face, so it cannot see a fall onto folded arms: the face vanishes.
This watches what stays visible, the shoulders, from raw body landmarks in camera pixels.

A drop is: the face goes out of view, and within DROP_WINDOW_S the middle of the shoulders
falls by at least DROP_WIDTHS shoulder-widths below where it was just before. Measuring in the
person's own shoulder-widths makes it the same near or far from the camera. A slow settle (a
nap) has already sunk before the face goes, so it shows little drop at that moment.

The person stays down while the face is still hidden and the shoulders stay at least
DROP_STAY_WIDTHS below where they were. A visible face, or shoulders back up, ends it. Missing
shoulders are unknown, not up: they change nothing. This is a movement pattern, not a reading
of what caused it (scope §26).
"""

from collections import deque

from gesture_control.config import DROP_STAY_WIDTHS, DROP_WIDTHS, DROP_WINDOW_S

_BEFORE_S = (2.0, 0.3)  # the "just before" span, in seconds before the face went


def shoulders(raw):
    """(middle y, width) of the shoulders in camera pixels, or None when either is not seen."""
    body = raw.body
    if body is None or not body.valid:
        return None
    joints = {joint.name: joint.landmark for joint in body.joints}
    left, right = joints.get("left_shoulder"), joints.get("right_shoulder")
    if left is None or right is None:
        return None
    width, height = raw.camera.width, raw.camera.height
    span = (((left.x - right.x) * width) ** 2 + ((left.y - right.y) * height) ** 2) ** 0.5
    return (left.y + right.y) / 2 * height, span


class DropWatcher:
    """Whether the person dropped suddenly and is still down. One owner: MedicalWatch."""

    def __init__(self):
        self.reset()

    def reset(self):
        self._seen = deque()  # (time, middle y, width) while the face was in view
        self._face_gone_at = None
        self._before = None  # (middle y, width) just before the face went
        self.down = False

    def update(self, now, raw, face_visible):
        shoulder = shoulders(raw)
        if face_visible:
            self._face_gone_at = self._before = None
            self.down = False
            if shoulder is not None:
                self._seen.append((now, *shoulder))
            while self._seen and now - self._seen[0][0] > _BEFORE_S[0]:
                self._seen.popleft()
            return False
        if self._face_gone_at is None:
            self._face_gone_at = now
            before = [(y, w) for t, y, w in self._seen if now - _BEFORE_S[0] <= t <= now - _BEFORE_S[1]]
            self._before = (sum(y for y, _ in before) / len(before),
                            sum(w for _, w in before) / len(before)) if before else None
            self._seen.clear()
        if self._before is None or shoulder is None:
            return self.down
        base_y, width = self._before
        fallen = (shoulder[0] - base_y) / width
        if not self.down and now - self._face_gone_at <= DROP_WINDOW_S and fallen >= DROP_WIDTHS:
            self.down = True
        elif self.down and fallen < DROP_STAY_WIDTHS:
            self.down = False
            self._before = None  # back up: a new drop needs the face seen again first
        return self.down
