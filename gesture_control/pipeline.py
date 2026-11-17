"""The per-frame path from a raw signal frame to input commands.

Live control and replay both run frames through this one class, so a recording is
judged by exactly the code that drives the real cursor.
"""

from dataclasses import dataclass
from typing import Optional

from gesture_control.config import HAND_GONE_S
from gesture_control.derive import SignalDeriver
from gesture_control.gestures import GestureFacts, GestureRecognizer
from gesture_control.identity import TRACK_IDS
from gesture_control.intent import Interpreter
from gesture_control.interaction import InteractionController
from gesture_control.signals import DerivedSignalFrame, IntentFrame, to_seconds
from gesture_control.tracking import PointerTracker


@dataclass(frozen=True)
class HandState:
    """Where one hand's control path stands after a frame."""

    track_id: str
    seen: bool  # the hand was detected on this frame
    facts: GestureFacts
    holding: bool  # this hand holds the mouse button down
    dragging: bool  # and the hold has become a drag
    pointer_raw: Optional[tuple]  # pointer before smoothing, in region coordinates; None with no hand
    pointer_filtered: Optional[tuple]  # and after


@dataclass(frozen=True)
class StepResult:
    timestamp_ns: int
    hands: tuple[HandState, ...]  # one per track, in track order
    derived: DerivedSignalFrame
    intent: IntentFrame
    commands: tuple

    @property
    def primary(self):
        """The hand to show and summarise: the one that drives the cursor, else one in view."""
        owner = self.intent.pointer_owner_track_id
        return next((hand for hand in self.hands if hand.track_id == owner),
                    next((hand for hand in self.hands if hand.seen), self.hands[0]))


class HandPipeline:
    """One hand's recognizer, pointer and controller: the whole of V1's per-frame path."""

    def __init__(self, display):
        self.recognizer = GestureRecognizer()
        self.pointer = PointerTracker()
        self.controller = InteractionController(display)

    def step(self, hand, width, height, now):
        """Advance one frame. `hand` is a HandObservation, or None when this hand was not found.

        Returns (facts, commands).
        """
        held = self.controller.dragging  # a drag gets tolerance for blur; a click does not
        if hand is None:
            facts = self.recognizer.hand_lost(now, held)
            commands = self.controller.hand_lost(facts)
            if not (facts.scrolling or facts.pinched):  # otherwise a brief dropout mid-scroll or mid-drag
                self.pointer.reset()
            return facts, commands
        landmarks = hand.image_landmarks
        facts = self.recognizer.update(landmarks, width, height, now, held)
        pos = self.pointer.update(landmarks, facts.fingertip_steers, now)
        commands, restart_smoothing = self.controller.update(facts, pos, now)
        if restart_smoothing:
            self.pointer.restart_smoothing()
        return facts, commands


class Pipeline:
    """Both hands' paths, and the rule for which one hand drives the one cursor.

    Each track has its own recognizer, pointer and controller, so nothing about one hand's
    gesture can leak into the other's. Only the owner's controller is switched on; the other
    hand is measured in full and sends nothing.

    Ownership: a hand takes the cursor when no hand has it. It keeps it for as long as it is
    in view, and through any absence short enough to be a tracking flicker (HAND_GONE_S).
    Only then, with its controller switched off and so nothing held, can the other hand take
    over. Which hand MediaPipe happens to list first never matters.
    """

    def __init__(self, display):
        self.display = display
        self.hands = {track_id: HandPipeline(display) for track_id in TRACK_IDS}
        self.owner = None  # the track whose controller may send commands
        self.transfers = 0  # times the cursor passed from one hand to the other
        self.control = False  # the user's switches; commands are only produced while control is on
        self.clicking = True
        self.drag = False  # pinch-hold drags instead of clicking at once
        self._owner_seen_t = 0.0
        self._last_owner = None
        self._deriver = SignalDeriver()
        self._interpreter = Interpreter()

    def step(self, raw):
        """Advance one camera frame."""
        seen = {hand.track_id: hand for hand in raw.hands}
        return self._advance(raw.processed_timestamp_ns, seen, raw.camera.width, raw.camera.height,
                             self._deriver.update(raw))

    def stall(self, timestamp_ns):
        """Advance through a moment with no camera frame: every hand counts as not found."""
        return self._advance(timestamp_ns, {}, 0, 0, self._deriver.no_frame(timestamp_ns))

    def _advance(self, timestamp_ns, seen, width, height, derived):
        now = to_seconds(timestamp_ns)
        states, commands = [], self._arbitrate(seen, now)
        for track_id, hand in self.hands.items():
            facts, sent = hand.step(seen.get(track_id), width, height, now)
            commands += sent
            states.append(HandState(track_id, track_id in seen, facts, hand.controller.holding, hand.controller.dragging,
                                    _point(hand.pointer.raw), _point(hand.pointer.filtered)))
        states = tuple(states)
        intent = self._interpreter.interpret(timestamp_ns, self.owner, states, derived)
        return StepResult(timestamp_ns, states, derived, intent, tuple(commands))

    def _arbitrate(self, seen, now):
        """Decide who owns the cursor for this frame. Returns the commands a handover needs."""
        commands = []
        if self.owner in seen:
            self._owner_seen_t = now
        elif self.owner is not None and now - self._owner_seen_t > HAND_GONE_S:
            # Gone for good. Switching its controller off lets go of anything it could still hold.
            commands += self.hands[self.owner].controller.set_control(False)
            self.owner = None
        if self.owner is None:
            self.owner = next((track_id for track_id in TRACK_IDS if track_id in seen), None)
            if self.owner is not None:
                self._owner_seen_t = now
                self.transfers += self._last_owner not in (None, self.owner)
                self._last_owner = self.owner
                commands += self.hands[self.owner].controller.set_control(self.control)
        return commands

    def toggle(self, name):
        """Flip "control", "clicking" or "drag". Returns the commands that makes necessary."""
        setattr(self, name, not getattr(self, name))
        commands = []
        for track_id, hand in self.hands.items():
            if name == "control":
                commands += hand.controller.set_control(self.control and track_id == self.owner)
            else:
                commands += getattr(hand.controller, f"toggle_{name}")()
        return commands

    def shutdown(self):
        """Leave no button held, whichever hand held it. Safe to call any number of times."""
        return [command for hand in self.hands.values() for command in hand.controller.shutdown()]


def _point(position):
    return None if position is None else (float(position[0]), float(position[1]))
