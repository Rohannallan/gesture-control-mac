"""Level 3: what the hands are taken to be doing, from named deterministic rules.

The V1 gesture geometry is the authority. An intent is reported only for a gesture the
recognizer has already confirmed, and nothing here feeds back into control: these frames
are shown and recorded, so that rules can be judged on recordings before any of them is
allowed to act. Context can raise or lower a confidence. It cannot create a click.

Every confidence is the plain average of the terms below that are available, each 0..1.
A term with no data (no head tracking, a window not yet full) is left out, not counted as 0.

    closed    how firmly the pinch is closed: 0 at the release threshold, 1 fully closed
    closing   how far a click pinch has formed: 0 at POINTER_FREEZE, 1 at PINCH_ENTER
    steady    how slowly the hand is moving: 1 at rest, 0 at SELECTION_SPEED or faster
    active    1 if the hand has gestured, or travelled on purpose, in the last ACTIVE_S
    facing    the head's facing score, if the head observation is no older than HEAD_MAX_AGE_S
"""

from gesture_control.config import (
    ACTIVE_S,
    HEAD_MAX_AGE_S,
    MIDDLE_CLEAR,
    MOVING_PERSISTENCE,
    PINCH_ENTER,
    PINCH_EXIT,
    POINTER_FREEZE,
    SCROLL_ENTER,
    SCROLL_EXIT,
    SELECTION_SPEED,
)
from gesture_control.signals import IntentFrame, to_seconds


class Interpreter:
    def __init__(self):
        self._active_t = float("-inf")  # when the owner last gestured or travelled on purpose

    def interpret(self, timestamp_ns, owner, hands, derived, scroll_source=None):
        """The intent frame for one moment.

        owner: the track that drives the cursor, or None. hands: every track's HandState.
        derived: the Level 2 frame of the same moment. scroll_source: the track whose scroll
        is being sent to macOS, which may be the hand that does not own the cursor.
        """
        now = to_seconds(timestamp_ns)
        state = next((hand for hand in hands if hand.track_id == owner), None)
        signals = next((hand for hand in derived.hands if hand.track_id == owner), None)
        facing = None
        if derived.head is not None and derived.head_age_ms is not None and derived.head_age_ms <= HEAD_MAX_AGE_S * 1000:
            facing = derived.head.facing_screen_confidence

        engaged = state is not None and (state.seen or state.facts.pinched or state.facts.scrolling)
        scrolling = engaged and state.facts.scrolling
        dragging = engaged and state.dragging
        clicking = engaged and state.facts.pinched and not dragging

        index = None if signals is None else signals.index_pinch_ratio
        middle = None if signals is None else signals.middle_pinch_ratio
        # The scroll that counts is the one being sent; with control off none is, and the owner's is reported.
        scroller = scroll_source if scroll_source is not None else owner if scrolling else None
        scroller_signals = next((hand for hand in derived.hands if hand.track_id == scroller), None)
        scroller_middle = None if scroller_signals is None else scroller_signals.middle_pinch_ratio
        steady = None if signals is None or signals.speed is None else 1.0 - min(1.0, signals.speed / SELECTION_SPEED)
        travelling = (signals is not None and signals.directional_persistence is not None
                      and signals.directional_persistence >= MOVING_PERSISTENCE and signals.speed)
        if engaged and (state.facts.pinched or scrolling or travelling):
            self._active_t = now
        active = 1.0 if now - self._active_t <= ACTIVE_S else 0.0

        # Target selection can be read before the click is confirmed: the pinch is forming.
        forming = (engaged and not scrolling and not dragging and index is not None
                   and index < POINTER_FREEZE and middle > MIDDLE_CLEAR)
        closing = None if not forming else _unit((POINTER_FREEZE - index) / (POINTER_FREEZE - PINCH_ENTER))
        # A pinch-like reading from a hand that has only just appeared, with the head turned fully away.
        incidental = (engaged and facing == 0.0 and state.facts.settling and index is not None
                      and (index < PINCH_ENTER or middle < SCROLL_ENTER))
        return IntentFrame(
            timestamp_ns=timestamp_ns,
            pointer_owner_track_id=owner,
            engaged=engaged,
            # Being tracked counts twice: it is the one thing engagement cannot do without.
            engagement_confidence=_average(1.0, 1.0, active, facing) if engaged else 0.0,
            pointing_track_id=owner if engaged and state.seen and not (state.facts.pinched or scrolling) else None,
            click_intent_track_id=owner if clicking else None,
            click_confidence=_average(_closed(index, PINCH_EXIT), steady, facing) if clicking else 0.0,
            scroll_intent_track_id=scroller,
            scroll_confidence=_average(_closed(scroller_middle, SCROLL_EXIT), facing) if scroller is not None else 0.0,
            drag_intent_track_id=owner if dragging else None,
            drag_confidence=_average(_closed(index, PINCH_EXIT), facing) if dragging else 0.0,
            target_selection_confidence=_average(closing, steady, facing) if forming else 0.0,
            suppress_incidental_action=incidental,
            active_scroll_source_track_id=scroll_source,
        )


def _unit(value):
    return max(0.0, min(1.0, value))


def _closed(ratio, release):
    """How firmly a pinch is closed, or None when the hand is not in view to be read."""
    return None if ratio is None else _unit(1.0 - ratio / release)


def _average(*terms):
    """The mean of the terms that have a value. With none, 1.0: the gesture itself is the evidence."""
    known = [term for term in terms if term is not None]
    return sum(known) / len(known) if known else 1.0
