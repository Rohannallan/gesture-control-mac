"""Interaction: gesture facts and a pointer position in, plain input commands out.

This module decides what should happen (move, click, double-click, drag, scroll) and
owns all the state that takes. It never talks to macOS; output.py does that.
"""

from collections import deque
from dataclasses import dataclass
from typing import Optional

import numpy as np

from gesture_control.config import (
    CLICK_LOOKBACK_S,
    CURSOR_HISTORY_S,
    DOUBLE_PINCH_RADIUS,
    DOUBLE_PINCH_S,
    DRAG_START_DISTANCE,
    DRAG_START_S,
    SCROLL_GAIN,
)
from gesture_control.mapping import to_screen


# --- Input commands: what the controller asks the output to do. Positions are screen points.
@dataclass(frozen=True)
class Move:
    pos: tuple


@dataclass(frozen=True)
class Drag:  # a move with the button held
    pos: tuple
    clicks: int


@dataclass(frozen=True)
class Press:
    pos: tuple
    clicks: int  # 2 marks the press as the second half of a double-click


@dataclass(frozen=True)
class Release:
    pos: Optional[tuple]  # None: wherever the cursor is now
    clicks: int


@dataclass(frozen=True)
class Scroll:
    pixels: int  # vertical; positive moves the page content down


@dataclass(frozen=True)
class DictationShortcut:
    track_id: str
    key_down: bool | None = None  # None encodes the legacy Fn+Space toggle


@dataclass(frozen=True)
class HandControlPermissions:
    """What one hand's gestures are allowed to send to macOS. Recognition never depends on it."""

    can_move_pointer: bool
    can_click: bool
    can_drag: bool
    can_scroll: bool


NO_PERMISSIONS = HandControlPermissions(False, False, False, False)  # mouse control is off
OWNER_PERMISSIONS = HandControlPermissions(True, True, True, True)  # the hand that drives the cursor
SECONDARY_PERMISSIONS = HandControlPermissions(False, False, False, True)  # the other hand: scroll only
AIM_PERMISSIONS = HandControlPermissions(True, False, False, False)


class InteractionController:
    """Turns "what the hand is doing" into input commands, one frame at a time.

    Positions coming in are region coordinates (0..1, unclamped); commands going out
    carry screen points on `display`. Which commands may go out is set by `permissions`.
    """

    def __init__(self, display):
        self.display = display
        self.permissions = NO_PERMISSIONS
        self.clicking = True
        self.drag = False  # pinch-hold drags instead of clicking at once
        self._pinched = self._scrolling = False
        self._down = self._dragging = False
        self._press_t, self._press_pos = 0.0, np.zeros(2)
        self._clicks = 1
        self._history = deque()  # (time, position) for the click lookback
        self._frozen = None  # position the cursor is held at during a click pinch or a scroll
        self._drag_offset = np.zeros(2)
        self._last_click_t, self._last_click_pos = -1e9, np.zeros(2)
        self._scroll_last = self._scroll_rem = 0.0

    @property
    def control(self):
        """Whether this hand drives the cursor."""
        return self.permissions.can_move_pointer

    @control.setter
    def control(self, on):
        self.permissions = OWNER_PERMISSIONS if on else NO_PERMISSIONS

    @property
    def holding(self):
        """Whether the mouse button is currently held down."""
        return self._down

    @property
    def dragging(self):
        """Whether the held button has become a drag: held long enough, or moved far enough.

        A press that is neither is still just a click, and must end as promptly as one.
        """
        return self._down and self._dragging

    def update(self, facts, pos, now, *, pointing=None):
        """Advance with a visible hand.

        Returns (commands, restart_smoothing). The second is True on the frame the cursor
        stops being held, when the pointer filter should forget where it was.
        """
        was, was_scrolling = self._pinched, self._scrolling
        pinched, scrolling = self._pinched, self._scrolling = facts.pinched, facts.scrolling
        out, restart_smoothing = [], False
        self._history.append((now, pos))
        while self._history and now - self._history[0][0] > CURSOR_HISTORY_S:
            self._history.popleft()

        if (pinched and not was) or (scrolling and not was_scrolling):
            # Anchor where the cursor was before the pinch moved the fingertip.
            anchor = next((q for ts, q in self._history if now - ts <= CLICK_LOOKBACK_S), pos)
            self._frozen = anchor

        if pinched and not was:
            if self.permissions.can_click and self.clicking:
                double = (now - self._last_click_t <= DOUBLE_PINCH_S
                          and np.linalg.norm(anchor - self._last_click_pos) <= DOUBLE_PINCH_RADIUS)
                if double:
                    anchor = self._frozen = self._last_click_pos  # land exactly on the first click
                    self._last_click_t = -1e9  # a third pinch starts a fresh click
                else:
                    self._last_click_t, self._last_click_pos = now, anchor
                spos = to_screen(anchor, self.display)
                out.append(self._move(spos))
                out += self._press(spos, 2 if double else 1)
                self._press_t, self._press_pos = now, anchor
                if not (self.drag and self.permissions.can_drag):
                    out += self._release(spos)
            self._drag_offset = anchor - pos
        elif was and not pinched:
            out += self._release(to_screen(pos + self._drag_offset, self.display))
            self._frozen = None
            restart_smoothing = True  # avoid a slide from the held spot
        elif scrolling and not was_scrolling:
            self._scroll_last, self._scroll_rem = pos[1], 0.0
        elif scrolling and facts.scroll_live:  # skip frames where the pinch reads open
            self._scroll_rem += (pos[1] - self._scroll_last) * SCROLL_GAIN
            self._scroll_last = pos[1]
            step = int(self._scroll_rem)  # carry the sub-pixel remainder
            self._scroll_rem -= step
            if step and self.permissions.can_scroll:
                out.append(Scroll(step))
        elif was_scrolling and not scrolling:
            self._frozen = None
            restart_smoothing = True

        if self._down and not self._dragging:
            moved = np.linalg.norm(pos + self._drag_offset - self._press_pos)
            self._dragging = bool(moved >= DRAG_START_DISTANCE or now - self._press_t >= DRAG_START_S)  # not a numpy bool

        if self.permissions.can_move_pointer:
            if scrolling or (pinched and not (self.drag and self._down)):
                target = self._frozen  # hold still during a click pinch or a scroll
            elif pinched:
                target = pos + self._drag_offset
            else:
                target = pointing if pointing is not None and not restart_smoothing else pos
            out.append(self._move(to_screen(target, self.display)))
        return out, restart_smoothing

    def hand_lost(self, facts):
        """Advance with no hand in view. Gives the mouse back unless a scroll or drag is being kept alive."""
        self._pinched, self._scrolling = facts.pinched, facts.scrolling
        if facts.scrolling or facts.pinched:
            return []
        self._frozen = None
        self._history.clear()
        return self._release_in_place()

    def toggle_control(self):
        return self.set_control(not self.control)

    def set_control(self, on):
        """Make this hand the one that drives the cursor, or take all output from it."""
        return self.set_permissions(OWNER_PERMISSIONS if on else NO_PERMISSIONS)

    def set_permissions(self, permissions):
        """Change what this hand may send. Any change lets go of a held button first."""
        if permissions == self.permissions:
            return []
        self.permissions = permissions
        return self._release_in_place()

    def toggle_clicking(self):
        self.clicking = not self.clicking
        return self._release_in_place()

    def toggle_drag(self):
        self.drag = not self.drag
        return self._release_in_place()

    def shutdown(self):
        """Leave no button held. Safe to call any number of times."""
        return self._release_in_place()

    def _move(self, pos):
        return Drag(pos, self._clicks) if self._down else Move(pos)

    def _press(self, pos, clicks):
        if self._down:
            return []
        self._down, self._dragging, self._clicks = True, False, clicks
        return [Press(pos, clicks)]

    def _release(self, pos):
        if not self._down:
            return []
        self._down = self._dragging = False
        return [Release(pos, self._clicks)]

    def _release_in_place(self):
        return self._release(None)
