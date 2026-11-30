"""Recognize a held index-and-little-finger pose from either hand."""

from dataclasses import dataclass

from gesture_control.config import (
    DICTATION_HOLD_S,
    DICTATION_MIN_TRACK_CONFIDENCE,
    DICTATION_NEUTRAL_S,
    MIDDLE_CLEAR,
    PINCH_EXIT,
    TRACK_FRESH_S,
)
from gesture_control.interaction import DictationShortcut


@dataclass
class _Hand:
    last_seen: float
    neutral_since: float | None = None
    pose_since: float | None = None
    ready: bool = False

    def update(self, now, posed):
        self.last_seen = now
        if posed:
            self.neutral_since = None
            if self.pose_since is None:
                self.pose_since = now
            return self.ready and now - self.pose_since >= DICTATION_HOLD_S

        self.pose_since = None
        if self.neutral_since is None:
            self.neutral_since = now
        self.ready = now - self.neutral_since >= DICTATION_NEUTRAL_S
        return False


class DictationGesture:
    def __init__(self):
        self.reset()

    def reset(self):
        self._hands = {}
        self._fired = False

    def step(self, now, observations, signals):
        confident = {track_id for track_id, hand in observations.items()
                     if hand.identity_confidence >= DICTATION_MIN_TRACK_CONFIDENCE}
        self._hands = {track_id: state for track_id, state in self._hands.items()
                       if track_id in confident and 0 < now - state.last_seen <= TRACK_FRESH_S}
        posed = False
        candidates = []
        for hand in signals:
            if hand.track_id not in confident:
                continue
            state = self._hands.setdefault(hand.track_id, _Hand(now))
            is_pose = (hand.index_extended and hand.little_extended
                       and not hand.middle_extended and not hand.ring_extended
                       and hand.index_pinch_ratio > PINCH_EXIT and hand.middle_pinch_ratio > MIDDLE_CLEAR)
            posed = posed or is_pose
            if state.update(now, is_pose):
                candidates.append(hand.track_id)

        if not posed and any(state.ready for state in self._hands.values()):
            self._fired = False
        if candidates and not self._fired:
            self._fired = True
            return DictationShortcut(candidates[0])
        return None
