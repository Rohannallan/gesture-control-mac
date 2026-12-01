"""The per-frame path from a raw signal frame to input commands.

Live control and replay both run frames through this one class, so a recording is
judged by exactly the code that drives the real cursor.
"""

from dataclasses import dataclass
from typing import Optional

from gesture_control.config import HAND_GONE_S
from gesture_control.derive import SignalDeriver
from gesture_control.dictation import DictationGesture, LegacyDictationGesture
from gesture_control.dual_pinch import DualPinch
from gesture_control.gestures import GestureFacts, GestureRecognizer
from gesture_control.identity import TRACK_IDS
from gesture_control.intent import Interpreter
from gesture_control.interaction import (
    AIM_PERMISSIONS,
    NO_PERMISSIONS,
    OWNER_PERMISSIONS,
    SECONDARY_PERMISSIONS,
    InteractionController,
    Press,
    Release,
    Scroll,
)
from gesture_control.lab import LabSnapshot, TwoHandLab
from gesture_control.mapping import to_screen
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
    lab: LabSnapshot | None = None
    transform_ready: bool | None = None

    @property
    def primary(self):
        """The hand to show and summarise: the one that drives the cursor, else one in view."""
        owner = self.intent.pointer_owner_track_id
        return next((hand for hand in self.hands if hand.track_id == owner),
                    next((hand for hand in self.hands if hand.seen), self.hands[0]))


class HandPipeline:
    """One hand's recognizer, pointer and controller: the whole of V1's per-frame path."""

    def __init__(self, display, *, steady_pointer=False):
        self.recognizer = GestureRecognizer()
        self.pointer = PointerTracker(steady=steady_pointer)
        self.controller = InteractionController(display)

    def step(self, hand, width, height, now, *, reserved=False):
        """Advance one frame. `hand` is a HandObservation, or None when this hand was not found.

        Returns (facts, commands).
        """
        held = self.controller.dragging  # a drag gets tolerance for blur; a click does not
        if hand is None or reserved:
            facts = self.recognizer.hand_lost(now, held, visible=hand is not None)
            commands = self.controller.hand_lost(facts)
            if not (facts.scrolling or facts.pinched):  # otherwise a brief dropout mid-scroll or mid-drag
                self.pointer.reset()
            return facts, commands
        landmarks = hand.image_landmarks
        facts = self.recognizer.update(landmarks, width, height, now, held)
        pos = self.pointer.update(landmarks, facts.fingertip_steers, now)
        commands, restart_smoothing = self.controller.update(facts, pos, now, pointing=self.pointer.pointing)
        if restart_smoothing:
            self.pointer.restart_smoothing()
        return facts, commands


class Pipeline:
    """Both hands' paths, and the rule for which one hand drives the one cursor.

    Each track has its own recognizer, pointer and controller, so nothing about one hand's
    gesture can leak into the other's. What each may send is set by its permissions: the
    owner moves the cursor, clicks, drags and scrolls; the other hand can only scroll.

    Ownership: a hand takes the cursor when no hand has it. It keeps it for as long as it is
    in view, and through any absence short enough to be a tracking flicker (HAND_GONE_S).
    Only then, with its permissions withdrawn and so nothing held, can the other hand take
    over, and not in the middle of a scroll of its own: a hand does not change role
    mid-gesture. Scrolling never takes the cursor. Which hand MediaPipe happens to list
    first never matters.

    Scrolling: only one hand's scroll is sent at a time, never the two added together. The
    hand that starts keeps it until its scroll ends. When both start on the same frame the
    owner has it.
    """

    def __init__(self, display, *, wispr_flow=False, control_on=False, legacy_wispr_flow=False, lab_mode=None,
                 desktop_transform=False, two_hand=True, steady_pointer=False):
        self.display = display
        self.hands = {track_id: HandPipeline(display, steady_pointer=steady_pointer) for track_id in TRACK_IDS}
        self.owner = None  # the track whose controller may send commands
        self.transfers = 0  # times the cursor passed from one hand to the other
        self.scroll_source = None  # the track whose scroll is being sent to macOS
        self.secondary_scrolls = 0  # times the hand without the cursor became the scroll source
        self.control = control_on  # commands are only produced while control is on
        self.clicking = True
        self.drag = False  # pinch-hold drags instead of clicking at once
        self._owner_seen_t = 0.0
        self._last_owner = None
        self._scrolling = set()  # the tracks that were scrolling after the last frame
        self._deriver = SignalDeriver()
        self._interpreter = Interpreter()
        self._dictation = DictationGesture() if wispr_flow and not legacy_wispr_flow else None
        self._legacy_dictation = LegacyDictationGesture() if wispr_flow and legacy_wispr_flow else None
        self._lab = TwoHandLab(lab_mode) if lab_mode else None
        self._transform = DualPinch() if desktop_transform else None
        self.two_hand = desktop_transform and two_hand

    def step(self, raw, *, transform_ready=False):
        """Advance one camera frame."""
        seen = {hand.track_id: hand for hand in raw.hands}
        return self._advance(raw.processed_timestamp_ns, seen, raw.camera.width, raw.camera.height,
                             self._deriver.update(raw), raw.camera.source_timestamp_ns, transform_ready)

    def stall(self, timestamp_ns):
        """Advance through a moment with no camera frame: every hand counts as not found."""
        return self._advance(timestamp_ns, {}, 0, 0, self._deriver.no_frame(timestamp_ns))

    def _advance(self, timestamp_ns, seen, width, height, derived, source_timestamp_ns=None, transform_ready=False):
        now = to_seconds(timestamp_ns)
        states, commands, sent_by = [], self._arbitrate(seen, now), {}
        dictation, blocked, consumed = None, (), ()
        if self._dictation is not None and self.control:
            frame_time = to_seconds(source_timestamp_ns) if source_timestamp_ns is not None else now
            protected = self._scrolling | {key for key, hand in self.hands.items() if hand.controller.holding}
            dictation, blocked = self._dictation.step(frame_time, seen, width, height, protected=protected)
        if self._transform is not None:
            frame_time = to_seconds(source_timestamp_ns) if source_timestamp_ns is not None else now
            candidates = {key: hand for key, hand in seen.items() if key not in blocked}
            eligible = (self.two_hand and self.control and transform_ready and not self._scrolling
                        and not any(hand.controller.holding for hand in self.hands.values()))
            transform, consumed = self._transform.step(frame_time, candidates, width, height, eligible, self.owner)
            if transform is not None:
                commands.append(transform)
        for track_id, hand in self.hands.items():
            observation = None if track_id in blocked else seen.get(track_id)
            facts, sent_by[track_id] = hand.step(observation, width, height, now, reserved=track_id in consumed)
            states.append(HandState(track_id, track_id in seen, facts, hand.controller.holding, hand.controller.dragging,
                                    _point(hand.pointer.raw), _point(hand.pointer.filtered)))
        states = tuple(states)
        self._scrolling = {state.track_id for state in states if state.facts.scrolling}
        self._choose_scroll_source()
        for track_id, sent in sent_by.items():
            commands += [c for c in sent if track_id == self.scroll_source or not isinstance(c, Scroll)]
        if self._legacy_dictation is not None and self.control:
            if source_timestamp_ns is None or any(hand.holding or hand.facts.scrolling for hand in states):
                self._legacy_dictation.reset()
            else:
                dictation = self._legacy_dictation.step(to_seconds(source_timestamp_ns), seen, derived.hands)
        if dictation is not None:
            commands.append(dictation)
        lab = None
        if self._lab is not None:
            lab_seen = {key: value for key, value in seen.items() if key not in blocked and key not in consumed}
            lab_time = to_seconds(source_timestamp_ns) if source_timestamp_ns is not None else now
            lab = self._lab.step(lab_time, states, lab_seen, derived.hands, self.owner,
                                 self._lab.mode != "aim" or (self.control and self.clicking))
            if any(event.name == "aim_confirmed" for event in lab.events):
                aim = next(hand.point for hand in lab.hands if hand.track == self.owner)
                point = to_screen(aim, self.display)
                commands.extend((Press(point, 1), Release(point, 1)))
        intent = self._interpreter.interpret(timestamp_ns, self.owner, states, derived, self.scroll_source)
        return StepResult(timestamp_ns, states, derived, intent, tuple(commands), lab,
                          transform_ready if self._transform is not None else None)

    def _choose_scroll_source(self):
        """Keep the hand that is scrolling as the source until it stops; then the owner first, the other second."""
        allowed = [track_id for track_id in sorted(self._scrolling, key=lambda t: (t != self.owner, t))
                   if self.hands[track_id].controller.permissions.can_scroll]
        if self.scroll_source not in allowed:
            self.scroll_source = allowed[0] if allowed else None
            self.secondary_scrolls += self.scroll_source not in (None, self.owner)

    def _arbitrate(self, seen, now):
        """Decide who owns the cursor for this frame. Returns the commands a handover needs."""
        commands = []
        if self.owner in seen:
            self._owner_seen_t = now
        elif self.owner is not None and now - self._owner_seen_t > HAND_GONE_S:
            self.owner = None  # gone for good
            commands += self._grant()  # withdrawing its permissions lets go of anything it could still hold
        if self.owner is None:
            # A hand in the middle of its own scroll waits until that scroll is over.
            self.owner = next((t for t in TRACK_IDS if t in seen and t not in self._scrolling), None)
            if self.owner is not None:
                self._owner_seen_t = now
                self.transfers += self._last_owner not in (None, self.owner)
                self._last_owner = self.owner
                commands += self._grant()
        return commands

    def _grant(self):
        """Give every hand the permissions of its present role. Returns the releases that needs."""
        commands = []
        for track_id, hand in self.hands.items():
            role = NO_PERMISSIONS
            if self.control:
                if self._lab is None:
                    role = OWNER_PERMISSIONS if track_id == self.owner else SECONDARY_PERMISSIONS
                elif self._lab.mode == "aim" and track_id == self.owner:
                    role = AIM_PERMISSIONS
            commands += hand.controller.set_permissions(role)
        return commands

    def set_flag(self, name, on):
        """Set mouse control, clicking, or drag. None means it was already in that state."""
        if getattr(self, name) == on:
            return None
        return self.toggle(name)

    def toggle(self, name):
        """Flip a control setting and return any releases required by the change."""
        setattr(self, name, not getattr(self, name))
        if name == "two_hand":
            return self._end_transform()
        if name == "control":
            if self._lab is not None:
                self._lab.interrupt()
            if self._legacy_dictation is not None:
                self._legacy_dictation.reset()
            return self._grant() + self._release_dictation() + self._end_transform()
        return [command for hand in self.hands.values() for command in getattr(hand.controller, f"toggle_{name}")()]

    def shutdown(self):
        """Leave no button held, whichever hand held it. Safe to call any number of times."""
        releases = [command for hand in self.hands.values() for command in hand.controller.shutdown()]
        return releases + self._release_dictation() + self._end_transform()

    def _end_transform(self):
        command = self._transform.interrupt() if self._transform is not None else None
        return [] if command is None else [command]

    def _release_dictation(self):
        command = self._dictation.release() if self._dictation is not None else None
        return [] if command is None else [command]


def _point(position):
    return None if position is None else (float(position[0]), float(position[1]))
