"""Use a closed fist and open palm to hold and release the dictation key."""

from dataclasses import dataclass

from gesture_control.config import (
    DICTATION_CURLED_RATIO,
    DICTATION_FIST_S,
    DICTATION_HOLD_S,
    DICTATION_LOSS_S,
    DICTATION_MIN_TRACK_CONFIDENCE,
    DICTATION_NEUTRAL_S,
    DICTATION_PALM_S,
    DICTATION_STRAIGHT_RATIO,
    HANDEDNESS_CONFIDENT,
    MIDDLE_CLEAR,
    PINCH_EXIT,
    TRACK_FRESH_S,
)
from gesture_control.gestures import distance
from gesture_control.interaction import DictationShortcut
from gesture_control.perception import WRIST

FIST_PROFILE = "fist-fn"
_FINGER_BASES = (5, 9, 13, 17)


def _pose(hand, width, height):
    points = hand.image_landmarks
    ratios = []
    for base in _FINGER_BASES:
        length = sum(distance(points, i, i + 1, width, height) for i in range(base, base + 3))
        if not length > 0:
            return None
        ratios.append(distance(points, base, base + 3, width, height) / length)
    if max(ratios) <= DICTATION_CURLED_RATIO:
        return "fist"
    if min(ratios) >= DICTATION_STRAIGHT_RATIO and all(
        distance(points, WRIST, base + 3, width, height) > distance(points, WRIST, base + 1, width, height)
        for base in _FINGER_BASES
    ):
        return "palm"
    return None


def _handedness(hand):
    if (hand.handedness_confidence or 0) >= HANDEDNESS_CONFIDENT:
        return hand.handedness_label
    return None


class DictationGesture:
    """One hand owns Fn until its palm opens, tracking times out, or control is paused."""

    def __init__(self):
        self._reset()

    def _reset(self):
        self._held = None
        self._label = None
        self._last_pose_at = None
        self._last_frame = None
        self._armed = set()
        self._poses = {}

    def release(self):
        command = DictationShortcut(self._held, False) if self._held is not None else None
        self._reset()
        return command

    def step(self, now, observations, width, height, *, protected=()):
        if self._last_frame is not None and not 0 < now - self._last_frame <= TRACK_FRESH_S:
            self._poses.clear()
            self._armed.clear()
        self._last_frame = now
        candidates = {
            key: (hand, _pose(hand, width, height)) for key, hand in observations.items()
            if hand.detection_valid and hand.identity_confidence >= DICTATION_MIN_TRACK_CONFIDENCE
            and (key not in protected or key == self._held)
        }
        self._armed.intersection_update(candidates)
        held = self._held
        if held in candidates and self._label is not None and _handedness(candidates[held][0]) not in (None, self._label):
            del candidates[held]

        poses = {}
        for key, (_, pose) in candidates.items():
            previous, since = self._poses.get(key, (None, now))
            poses[key] = (pose, since if pose == previous else now)
            if pose == "palm" and now - poses[key][1] >= DICTATION_PALM_S:
                self._armed.add(key)
        # A single ambiguous landmark sample should not reset a V2 pointer or scroll.
        blocked = {key for key, (pose, _) in poses.items() if pose == "fist" and key in self._armed
                   and self._poses.get(key, (None,))[0] == "fist"}
        self._poses = poses

        if held is not None:
            blocked.add(held)
            if now - self._last_pose_at >= DICTATION_LOSS_S:
                return self.release(), blocked
            if held in candidates:
                pose, since = poses[held]
                if pose is not None:
                    self._last_pose_at = now
                if pose == "palm" and now - since >= DICTATION_PALM_S:
                    command = self.release()
                    self._armed.add(held)
                    return command, blocked
            return None, blocked

        for key, (pose, since) in poses.items():
            if key in self._armed and pose == "fist" and now - since >= DICTATION_FIST_S:
                self._held, self._label, self._last_pose_at = key, _handedness(candidates[key][0]), now
                return DictationShortcut(key, True), blocked
        return None, blocked


@dataclass
class _LegacyHand:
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


class LegacyDictationGesture:
    """Retain deterministic replay for recordings made with the first dictation gesture."""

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
            state = self._hands.setdefault(hand.track_id, _LegacyHand(now))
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
