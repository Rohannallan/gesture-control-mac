"""Named postures (medical B3): a word for how the body is placed, from the body measurements.

Each posture has one written definition, checked in this order:

- out of view: the pose model ran and did not see both shoulders.
- up: the hips are seen, the shoulders are narrower than POSTURE_UP_SPAN of the frame height and
  their middle is above POSTURE_UP_SHOULDERS_Y: standing, or bent down beside the desk. The
  owner's takes could not tell standing from bending reliably, so they share one name.
- leaning left / leaning right: the ears are POSTURE_SIDE_WIDTHS shoulder-widths or more to that
  side of the shoulders, the person's own left or right.
- head low: the ears are less than POSTURE_HEAD_LOW_WIDTHS shoulder-widths above the shoulders:
  leaning forward toward the screen, or the head down on the desk. With the face still in view
  these looked the same in the owner's takes, so they share one name.
- sitting: none of these. Upright, slouched, reclined and low in the chair all land here: from
  one camera at the desk they differ mostly in how far from the camera the person sits.

A posture is named once it has held POSTURE_HOLD_S; until the first one has, it is None. These
are descriptions of where the body is, never conclusions about the person (scope §26): head low
is not unconsciousness, out of view is not a collapse. No rule acts on a posture yet.
"""

from gesture_control.config import (
    POSTURE_HEAD_LOW_WIDTHS,
    POSTURE_HOLD_S,
    POSTURE_SIDE_WIDTHS,
    POSTURE_UP_SHOULDERS_Y,
    POSTURE_UP_SPAN,
)

OUT_OF_VIEW, UP, LEANING_LEFT, LEANING_RIGHT, HEAD_LOW, SITTING = (
    "out of view", "up", "leaning left", "leaning right", "head low", "sitting")


def classify(body_ran, body):
    """The posture of one reading. `body_ran`: the pose model gave a reading; `body`: its
    BodyDerivedSignals, None when it saw no one. None when there is no reading to name."""
    if not body_ran:
        return None
    if body is None or not body.shoulders_visible:
        return OUT_OF_VIEW
    if (body.hips_visible and body.shoulder_span is not None and body.shoulder_span < POSTURE_UP_SPAN
            and body.shoulder_mid_y is not None and body.shoulder_mid_y < POSTURE_UP_SHOULDERS_Y):
        return UP
    offset, rise = body.head_offset_widths, body.head_rise_widths
    if offset is not None and abs(offset) >= POSTURE_SIDE_WIDTHS:
        # Leaning to their own left gave a negative offset in the owner's take P06.
        return LEANING_LEFT if offset < 0 else LEANING_RIGHT
    if rise is not None and rise < POSTURE_HEAD_LOW_WIDTHS:
        return HEAD_LOW
    return SITTING


class PostureWatcher:
    """The named posture, with a hold so one odd reading does not rename it. One owner: MedicalWatch."""

    def __init__(self):
        self.reset()

    def reset(self):
        self.posture = None
        self._candidate = None
        self._since = None

    def update(self, now, body_ran, body):
        seen = classify(body_ran, body)
        if seen is None or seen == self.posture:
            self._candidate = None
        elif seen != self._candidate:
            self._candidate, self._since = seen, now
        elif now - self._since >= POSTURE_HOLD_S:
            self.posture, self._candidate = seen, None
        return self.posture
