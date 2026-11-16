"""Level 3: what the hands are taken to be doing, from named deterministic rules.

The V1 gesture geometry is the authority: an intent is reported only for a gesture the
recognizer has already confirmed. Nothing here can create a click.
"""

from gesture_control.signals import IntentFrame


def interpret(timestamp_ns, owner, hands, derived):
    """The intent frame for one moment.

    owner: the track that drives the cursor, or None. hands: every track's HandState.
    """
    state = next((hand for hand in hands if hand.track_id == owner), None)
    engaged = state is not None and (state.seen or state.facts.pinched or state.facts.scrolling)
    scrolling = engaged and state.facts.scrolling
    dragging = engaged and state.dragging
    clicking = engaged and state.facts.pinched and not dragging
    return IntentFrame(
        timestamp_ns=timestamp_ns,
        pointer_owner_track_id=owner,
        engaged=engaged,
        engagement_confidence=1.0 if engaged else 0.0,
        pointing_track_id=owner if engaged and state.seen and not (state.facts.pinched or scrolling) else None,
        click_intent_track_id=owner if clicking else None,
        click_confidence=1.0 if clicking else 0.0,
        scroll_intent_track_id=owner if scrolling else None,
        scroll_confidence=1.0 if scrolling else 0.0,
        drag_intent_track_id=owner if dragging else None,
        drag_confidence=1.0 if dragging else 0.0,
        target_selection_confidence=1.0 if clicking else 0.0,
        suppress_incidental_action=False,
    )
