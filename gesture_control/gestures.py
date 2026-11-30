"""Gesture recognition: hand landmarks in, gesture facts out. No cursor, no macOS events.

Pinch = thumb-tip to fingertip distance / hand size, measured in the flat image. The
middle finger tells the two gestures apart: near the thumb means scroll, well clear of it
leaves the index finger free to click. See config.py for where the thresholds came from.
"""

import math
from dataclasses import dataclass

from gesture_control.config import (
    DRAG_GRACE_S,
    GESTURE_FRAMES,
    HAND_GONE_S,
    HAND_SETTLE_S,
    MIDDLE_CLEAR,
    PINCH_ENTER,
    PINCH_EXIT,
    PINCH_OPEN,
    POINTER_FREEZE,
    SCROLL_ENTER,
    SCROLL_EXIT,
    SCROLL_GRACE_S,
    SCROLL_OPEN,
)
from gesture_control.perception import INDEX_TIP, MIDDLE_MCP, MIDDLE_TIP, THUMB_TIP, WRIST


def distance(landmarks, a, b, width, height):
    """Distance between two landmarks in pixels (aspect-correct)."""
    return math.hypot((landmarks[a].x - landmarks[b].x) * width, (landmarks[a].y - landmarks[b].y) * height)


def hand_size(landmarks, width, height):
    """Wrist to middle knuckle, in pixels: what pinch distances are divided by."""
    return distance(landmarks, WRIST, MIDDLE_MCP, width, height)


def pinch_ratio(landmarks, width, height, tip):
    """Thumb-to-fingertip distance over hand size, in pixel space (aspect-correct)."""
    return distance(landmarks, THUMB_TIP, tip, width, height) / max(hand_size(landmarks, width, height), 1e-6)


@dataclass(frozen=True)
class GestureFacts:
    """What the hand is doing on one frame."""

    index_ratio: float  # thumb to index tip, in hand sizes (nan with no hand)
    middle_ratio: float  # thumb to middle tip, in hand sizes (nan with no hand)
    pinched: bool  # a click pinch is active
    scrolling: bool  # a scroll pinch is active
    scroll_live: bool  # the scroll pinch was actually seen closed on this frame, not just kept alive
    fingertip_steers: bool  # hand open enough for the fingertip, not the knuckle, to steer the pointer
    settling: bool = False  # just came into view: no gesture can start yet


class GestureRecognizer:
    """Decides, frame by frame, whether a click pinch or a scroll pinch is active.

    One gesture at a time. A pinch must hold for GESTURE_FRAMES frames before it counts.
    A scroll survives SCROLL_GRACE_S of the pinch reading slightly open or the hand
    vanishing, but ends at once when the fingers are plainly apart for GESTURE_FRAMES frames.
    A click pinch ends the moment it reads open, unless the caller says it has become a
    drag: then it gets the same tolerance, with DRAG_GRACE_S and PINCH_OPEN.
    A hand that has just come into view after HAND_GONE_S away cannot start a gesture
    until it has been visible for HAND_SETTLE_S.
    After a scroll, a click pinch cannot start until the index finger has been seen open:
    an index finger that rested on the thumb during the scroll is not a new click.
    """

    def __init__(self):
        self._gone_t = None  # when the hand went missing; None while it is in view
        self._entered_t = float("-inf")  # when it last came into view after a real absence
        self._index_must_open = False  # a scroll has ended and the index finger has not been seen open since
        self._reset()

    def _reset(self):
        self._pinched = self._scrolling = False
        self._click_run = self._scroll_run = self._open_run = 0
        self._scroll_ok_t = self._pinch_ok_t = 0.0
        self._ratio = self._mratio = float("nan")

    def update(self, landmarks, width, height, now, held=False):
        """Advance with a visible hand. `held` says this pinch is an established drag."""
        ratio = self._ratio = pinch_ratio(landmarks, width, height, INDEX_TIP)
        mratio = self._mratio = pinch_ratio(landmarks, width, height, MIDDLE_TIP)
        if self._gone_t is not None:
            if now - self._gone_t > HAND_GONE_S:
                self._entered_t = now
            self._gone_t = None
        settled = now - self._entered_t >= HAND_SETTLE_S
        if self._scrolling:
            if mratio < SCROLL_EXIT:
                self._scroll_ok_t = now
            self._open_run = self._open_run + 1 if mratio > SCROLL_OPEN else 0
            self._scrolling = now - self._scroll_ok_t <= SCROLL_GRACE_S and self._open_run < GESTURE_FRAMES
            self._index_must_open = not self._scrolling and ratio <= PINCH_EXIT
        elif self._pinched:
            if ratio < PINCH_EXIT:
                self._pinch_ok_t = now
            if held:
                self._open_run = self._open_run + 1 if ratio > PINCH_OPEN else 0
                self._pinched = now - self._pinch_ok_t <= DRAG_GRACE_S and self._open_run < GESTURE_FRAMES
            else:
                self._pinched = ratio < PINCH_EXIT
        else:
            if ratio > PINCH_EXIT:
                self._index_must_open = False
            may_click = settled and not self._index_must_open
            self._click_run = self._click_run + 1 if may_click and ratio < PINCH_ENTER and mratio > MIDDLE_CLEAR else 0
            self._scroll_run = self._scroll_run + 1 if settled and mratio < SCROLL_ENTER else 0
            if self._scroll_run >= GESTURE_FRAMES:
                self._scrolling, self._scroll_ok_t, self._open_run = True, now, 0
            elif self._click_run >= GESTURE_FRAMES:
                self._pinched, self._pinch_ok_t, self._open_run = True, now, 0
            if self._pinched or self._scrolling:
                self._click_run = self._scroll_run = 0
        # A pinch in progress never lets the fingertip steer, even when blur makes it read open.
        return self._facts(now, fingertip_steers=min(ratio, mratio) > POINTER_FREEZE and not self._pinched,
                           settling=not settled)

    def hand_lost(self, now, held=False, *, visible=False):
        """End a gesture on loss or when a visible hand is reserved for a transform."""
        self._open_run = 0  # "plainly apart" has to be seen on consecutive frames
        if visible:
            self._gone_t = None
        elif self._gone_t is None:
            self._gone_t = now
        keep_scroll = self._scrolling and now - self._scroll_ok_t <= SCROLL_GRACE_S
        keep_drag = held and self._pinched and now - self._pinch_ok_t <= DRAG_GRACE_S
        if not (keep_scroll or keep_drag):
            self._index_must_open = self._index_must_open or (self._scrolling and self._ratio <= PINCH_EXIT)
            self._reset()
        return self._facts(now, fingertip_steers=False)

    def _facts(self, now, fingertip_steers, settling=False):
        return GestureFacts(self._ratio, self._mratio, self._pinched, self._scrolling,
                            self._scrolling and self._scroll_ok_t == now, fingertip_steers, settling)
