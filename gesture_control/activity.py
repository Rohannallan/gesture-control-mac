"""Activity over time (medical F5). UNPROVEN, held back (ACTIVITY_PROVEN).

Each second of the session is one of: moving (the middle of the shoulders went faster than
ACTIVITY_MOVING_WIDTHS_S shoulder-widths a second), still (seen, and not moving), or unseen (no
body reading with both shoulders). From the last ACTIVITY_HISTORY_S seconds it gives how long the
person has been still, and the share of the last minute and the last ten minutes they moved.

An unseen second is unavailable, never still: "still for" is only given when every second since
the last movement was seen. Stillness is movement the camera did not see, not a health result
(scope §26).
"""

import math
from collections import deque
from dataclasses import dataclass
from typing import Optional

from gesture_control.config import ACTIVITY_HISTORY_S, ACTIVITY_MOVING_WIDTHS_S, ACTIVITY_PROVEN

MOVING, STILL, UNSEEN = "moving", "still", "unseen"


@dataclass(frozen=True)
class Activity:
    still_for_s: Optional[float]  # seconds since the last movement, if every one since was seen
    moving_last_minute: Optional[float]  # share of the seen seconds; None when none were seen
    moving_last_ten_minutes: Optional[float]


class ActivityWatcher:
    """Seconds of the session, moving, still or unseen. One owner: MedicalWatch."""

    def __init__(self):
        self.reset()

    def reset(self):
        self._seconds = deque()  # (whole second, state), oldest first
        self._second = None
        self._state = UNSEEN
        self._last_body = None
        self._previous = None  # (time, middle x, middle y, width) of the last body reading

    def update(self, now, raw):
        second = math.floor(now)
        if self._second is not None and second != self._second:
            self._close(second)
        if self._second is None or second != self._second:
            self._second, self._state = second, UNSEEN
        body = raw.body
        if body is None or body.source_timestamp_ns == self._last_body:
            return
        self._last_body = body.source_timestamp_ns
        place = _middle(raw)
        if place is None:
            self._previous = None
            return
        if self._state == UNSEEN:
            self._state = STILL
        if self._previous is not None and now > self._previous[0]:
            speed = math.dist(place[:2], self._previous[1:3]) / place[2] / (now - self._previous[0])
            if speed > ACTIVITY_MOVING_WIDTHS_S:
                self._state = MOVING
        self._previous = (now, *place)

    def _close(self, next_second):
        self._seconds.append((self._second, self._state))
        for gap in range(self._second + 1, next_second):  # no frames at all in between: unseen
            self._seconds.append((gap, UNSEEN))
        while self._seconds and next_second - self._seconds[0][0] > ACTIVITY_HISTORY_S:
            self._seconds.popleft()

    def reading(self):
        """The Activity over the closed seconds."""
        still_for = 0.0
        for _, state in reversed(self._seconds):
            if state == MOVING:
                break
            if state == UNSEEN:
                still_for = None
                break
            still_for += 1.0
        else:
            still_for = still_for if self._seconds else None
        return Activity(still_for, self._share(60), self._share(600))

    def _share(self, span):
        recent = [state for _, state in list(self._seconds)[-span:] if state != UNSEEN]
        return sum(state == MOVING for state in recent) / len(recent) if recent else None


def _middle(raw):
    """(middle x, middle y, width) of the shoulders in pixels, or None when either is unseen."""
    joints = {joint.name: joint.landmark for joint in raw.body.joints} if raw.body.valid else {}
    left, right = joints.get("left_shoulder"), joints.get("right_shoulder")
    if left is None or right is None:
        return None
    width, height = raw.camera.width, raw.camera.height
    span = math.hypot((left.x - right.x) * width, (left.y - right.y) * height)
    if span <= 0:
        return None
    return (left.x + right.x) / 2 * width, (left.y + right.y) / 2 * height, span


def describe(activity):
    """One line for the lab, marked unproven while it is."""
    def share(value, span):
        return f"moving {value:.0%} of the last {span}" if value is not None else f"last {span} unseen"

    still = f"still {activity.still_for_s:.0f} s" if activity.still_for_s is not None else "still: unavailable"
    return (f"Activity{'' if ACTIVITY_PROVEN else ' (unproven)'}: {still}; "
            f"{share(activity.moving_last_minute, 'minute')}; {share(activity.moving_last_ten_minutes, '10 min')}")
