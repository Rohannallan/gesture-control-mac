"""Hand signs a person can make when they cannot speak (medical M3c; SCENARIOS.md, Hand signs).

- The Signal for Help: palm to the camera with the thumb tucked in, then the fingers fold down
  over the thumb. Once, Ruby asks for it again; twice sends. During a check-in, once is enough.
- The held open palm: fingers spread, at face height, still for 5 s. Ruby warns; 3 s more sends.
- A thumbs up answers a check-in with "I'm okay".

Shapes are read from the raw 2D hand landmarks, never the cursor's smoothed points. Each is told
apart from gesture control's own shapes by the thumb: Wispr Flow's fist keeps the thumb outside,
the Signal for Help traps it inside; a click is thumb to index. A shape that cannot be read
clearly is no sign. These are unvalidated first rules: they run in the lab until the owner's
recordings pass them (M4).
"""

import math

from gesture_control.config import (
    SIGN_CURLED, SIGN_EXTENDED, SIGN_REPEAT_S, SIGN_SHAPE_S, SIGN_SPREAD, SIGN_STEP_S, SIGN_THUMB_IN,
    SIGN_THUMBS_UP_S, SOS_PALM_SEND_S, SOS_PALM_WARN_S, STILL_SPEED,
)

_FINGERS = ((5, 6, 8), (9, 10, 12), (13, 14, 16), (17, 18, 20))  # knuckle, middle joint, tip
WRIST, THUMB_TIP, INDEX_MCP, MIDDLE_MCP, RING_MCP, INDEX_TIP, PINKY_TIP = 0, 4, 5, 9, 13, 8, 20


def _distance(a, b):
    return math.hypot(a.x - b.x, a.y - b.y)


def shape(points):
    """The shape of one hand: open, tucked_palm, tucked_fist, thumbs_up, fist, or None.

    `points` are 21 image landmarks (x, y in frame fractions; y grows downward).
    """
    size = _distance(points[WRIST], points[MIDDLE_MCP])
    if size <= 0:
        return None
    straight, folded = [], []
    for knuckle, joint, tip in _FINGERS:
        reach, bend = _distance(points[WRIST], points[tip]), _distance(points[WRIST], points[joint])
        straight.append(reach >= SIGN_EXTENDED * bend)
        folded.append(reach <= SIGN_CURLED * bend)
    thumb = points[THUMB_TIP]
    tucked = min(_distance(thumb, points[MIDDLE_MCP]), _distance(thumb, points[RING_MCP])) <= SIGN_THUMB_IN * size
    if all(straight):
        if tucked:
            return "tucked_palm"
        spread = _distance(points[INDEX_TIP], points[PINKY_TIP]) >= SIGN_SPREAD * size
        return "open" if spread else None
    if all(folded):
        if tucked:
            return "tucked_fist"
        up = thumb.y < min(points[tip].y for _, _, tip in _FINGERS) and points[INDEX_MCP].y - thumb.y >= 0.5 * size
        return "thumbs_up" if up else "fist"
    return None


def at_face_height(points, face):
    """Whether the palm is level with the face. None without a face to compare with."""
    if face is None:
        return None
    forehead, chin = face
    tall = chin - forehead
    palm = (points[WRIST].y + points[MIDDLE_MCP].y) / 2
    return forehead - 0.5 * tall <= palm <= chin + 0.5 * tall


class SignWatcher:
    """Turns shapes over time into signs. One owner: the camera loop. Follows the first hand only:
    M1 follows one person, and a sign needs one clear hand."""

    def __init__(self):
        self.reset()

    def reset(self):
        self._shape, self._shape_since = None, None
        self._palm_seen_at = None  # when the tucked palm was last held long enough
        self._signals = []  # times of completed Signals for Help
        self._palm_since, self._warned = None, False
        self._thumbs_reported = False

    def update(self, now, points, speed, face, *, checking):
        """Signs completed in this frame: help_signal, help_again, palm_warn, palm_send,
        palm_cancel, thumbs_up. `checking` is true while a check-in waits for an answer."""
        current = shape(points) if points is not None else None
        if current != self._shape:
            self._shape, self._shape_since = current, now
            self._thumbs_reported = False
        held = now - self._shape_since if self._shape_since is not None else 0.0
        signs = []
        if current == "tucked_palm" and held >= SIGN_SHAPE_S - 1e-6:
            self._palm_seen_at = now
        if (current == "tucked_fist" and held >= SIGN_SHAPE_S - 1e-6 and self._palm_seen_at is not None
                and now - self._palm_seen_at <= SIGN_STEP_S + SIGN_SHAPE_S):
            self._palm_seen_at = None
            self._signals = [t for t in self._signals if now - t <= SIGN_REPEAT_S] + [now]
            signs.append("help_signal" if checking or len(self._signals) >= 2 else "help_again")
            if signs[-1] == "help_signal":
                self._signals = []
        if current == "thumbs_up" and checking and held >= SIGN_THUMBS_UP_S - 1e-6 and not self._thumbs_reported:
            self._thumbs_reported = True
            signs.append("thumbs_up")
        level = at_face_height(points, face) if current == "open" else None
        if current == "open" and level and speed is not None and speed < STILL_SPEED:
            if self._palm_since is None:
                self._palm_since = now
            waited = now - self._palm_since
            if not self._warned and waited >= SOS_PALM_WARN_S - 1e-6:
                self._warned = True
                signs.append("palm_warn")
            elif self._warned and waited >= SOS_PALM_WARN_S + SOS_PALM_SEND_S - 1e-6:
                self._palm_since, self._warned = None, False
                signs.append("palm_send")
        else:
            if self._warned:
                signs.append("palm_cancel")
            self._palm_since, self._warned = None, False
        return signs
