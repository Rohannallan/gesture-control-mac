"""Activity over time (medical F5). UNPROVEN, held back (ACTIVITY_PROVEN).

Each second of the session is one of: moving, still, or unseen. A second is seen when the body
was read with both shoulders at least ACTIVITY_MIN_READINGS times in it; fewer, and it is unseen:
a slumped or turned body is read in rare, jumping guesses that are not a measurement. A seen
second is moving when the middle of the shoulders got further than ACTIVITY_MOVING_WIDTHS_S rulers a
second from its first reading to its last. The ruler is the larger of the shoulder span and the
distance from the nose to the middle of the shoulders, so it does not shrink to nothing when the
shoulders overlap, from the side or slumped. Measuring across the whole second lets landmark jitter
cancel; frame to frame, it read a still person as moving (docs/experiments/two_camera_takes.md).

From the last ACTIVITY_HISTORY_S seconds it gives how long the person has been still, and the share
of the last minute and the last ten minutes they moved: a share only when at least
ACTIVITY_SEEN_SHARE of that span was seen. An unseen second is unavailable, never still. Stillness
is movement the camera did not see, not a health result (scope §26).
"""

import math
import statistics
from collections import deque
from dataclasses import dataclass
from typing import Optional

from gesture_control.config import (
    ACTIVITY_HISTORY_S, ACTIVITY_MIN_READINGS, ACTIVITY_MOVING_WIDTHS_S, ACTIVITY_PROVEN, ACTIVITY_SEEN_SHARE,
)

MOVING, STILL, UNSEEN = "moving", "still", "unseen"


@dataclass(frozen=True)
class Activity:
    still_for_s: Optional[float]  # seconds since the last movement, if every one since was seen
    moving_last_minute: Optional[float]  # share of the seen seconds; None when too few were seen
    moving_last_ten_minutes: Optional[float]


class ActivityWatcher:
    """Seconds of the session, moving, still or unseen. One owner: MedicalWatch."""

    def __init__(self):
        self.reset()

    def reset(self):
        self._seconds = deque()  # (whole second, state), oldest first
        self._second = None
        self._readings = []  # (time, middle x, middle y, ruler) of this second's body readings
        self._last_body = None

    def update(self, now, raw):
        second = math.floor(now)
        if self._second is not None and second != self._second:
            self._close(second)
        if self._second is None or second != self._second:
            self._second, self._readings = second, []
        body = raw.body
        if body is None or body.source_timestamp_ns == self._last_body:
            return
        self._last_body = body.source_timestamp_ns
        place = _middle(raw)
        if place is not None:
            self._readings.append((now, *place))

    def _state(self):
        readings = self._readings
        if len(readings) < ACTIVITY_MIN_READINGS or readings[-1][0] <= readings[0][0]:
            return UNSEEN
        first, last = readings[0], readings[-1]
        ruler = statistics.median(reading[3] for reading in readings)
        speed = math.dist(first[1:3], last[1:3]) / ruler / (last[0] - first[0])
        return MOVING if speed > ACTIVITY_MOVING_WIDTHS_S else STILL

    def _close(self, next_second):
        self._seconds.append((self._second, self._state()))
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
        window = [state for _, state in list(self._seconds)[-span:]]
        seen = [state for state in window if state != UNSEEN]
        if not seen or len(seen) < ACTIVITY_SEEN_SHARE * len(window):
            return None
        return sum(state == MOVING for state in seen) / len(seen)


def _middle(raw):
    """(middle x, middle y, ruler) of the shoulders in pixels, or None when either is unseen.

    The ruler is the larger of the shoulder span and the nose's distance from their middle."""
    joints = {joint.name: joint.landmark for joint in raw.body.joints} if raw.body.valid else {}
    left, right, nose = joints.get("left_shoulder"), joints.get("right_shoulder"), joints.get("nose")
    if left is None or right is None:
        return None
    width, height = raw.camera.width, raw.camera.height
    x, y = (left.x + right.x) / 2 * width, (left.y + right.y) / 2 * height
    ruler = math.hypot((left.x - right.x) * width, (left.y - right.y) * height)
    if nose is not None:
        ruler = max(ruler, math.hypot(nose.x * width - x, nose.y * height - y))
    if ruler <= 0:
        return None
    return x, y, ruler


def describe(activity):
    """One line for the lab, marked unproven while it is."""
    def share(value, span):
        return f"moving {value:.0%} of the last {span}" if value is not None else f"last {span} mostly unseen"

    still = f"still {activity.still_for_s:.0f} s" if activity.still_for_s is not None else "still: unavailable"
    return (f"Activity{'' if ACTIVITY_PROVEN else ' (unproven)'}: {still}; "
            f"{share(activity.moving_last_minute, 'minute')}; {share(activity.moving_last_ten_minutes, '10 min')}")
