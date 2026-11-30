"""Replayable bimanual interactions driven by the existing pinch recognizers."""

import cmath
import math
from dataclasses import dataclass

import numpy as np

from gesture_control.config import (
    HANDEDNESS_CONFIDENT, LAB_MAX_SCALE, LAB_MIN_SCALE, LAB_MIN_SPAN, LAB_MIN_TRACK_CONFIDENCE,
    LAB_OBJECT_SIDE, LAB_STEADY_SPEED, LAB_TAP_PAIR_S, PINCH_EXIT, SELECTION_SPEED,
    SMOOTH_BETA, SMOOTH_MIN_CUTOFF, TRACK_FRESH_S,
)
from gesture_control.tracking import OneEuro

MODES = ("transform", "adjust", "frame", "aim", "coordination")
INSTRUCTIONS = {
    "transform": "Pinch the square with both hands.",
    "adjust": "Pinch the square to anchor it. Raise the other pinch to grow it.",
    "frame": "Pinch opposite corners. Open both hands to select.",
    "aim": "Aim with the pointer hand. Pinch with the other hand to click.",
    "coordination": "Tap thumb to index together, then alternate hands.",
}


@dataclass(frozen=True)
class LabHand:
    track: str
    point: tuple
    pinched: bool
    open: bool


@dataclass(frozen=True)
class ObjectPose:
    center: tuple = (0.5, 0.5)
    scale: float = 1.0
    angle: float = 0.0  # radians, clockwise in the drawing area

    def contains(self, point):
        offset = (complex(*point) - complex(*self.center)) * cmath.rect(1.0, -self.angle)
        half = LAB_OBJECT_SIDE * self.scale / 2
        return max(abs(offset.real), abs(offset.imag)) <= half


@dataclass(frozen=True)
class LabEvent:
    name: str
    tracks: tuple = ()
    lag_ms: float | None = None


@dataclass(frozen=True)
class LabSnapshot:
    mode: str
    status: str
    hands: tuple
    object_pose: ObjectPose
    region: tuple | None
    selected: tuple | None
    last_pair: LabEvent | None
    events: tuple


@dataclass(frozen=True)
class _Grab:
    points: tuple
    pose: ObjectPose
    adjuster: int = 1


def _bounded(point):
    return tuple(min(1.0, max(0.0, value)) for value in point)


def _scale(value):
    return min(LAB_MAX_SCALE, max(LAB_MIN_SCALE, value))


def _transform(grab, points):
    a, b = (complex(*point) for point in grab.points)
    c, d = (complex(*point) for point in points)
    ratio = (d - c) / (b - a)
    scale = _scale(grab.pose.scale * abs(ratio))
    rotation = cmath.phase(ratio)
    offset = complex(*grab.pose.center) - (a + b) / 2
    center = (c + d) / 2 + cmath.rect(scale / grab.pose.scale, rotation) * offset
    return ObjectPose(_bounded((center.real, center.imag)), scale, grab.pose.angle + rotation)


class TwoHandLab:
    def __init__(self, mode):
        self.mode = mode
        self.object = ObjectPose()
        self.selected = None
        self.last_pair = None
        self._last_frame = None
        self.interrupt()

    def interrupt(self):
        """Preserve completed work and require fresh open hands before the next action."""
        self._armed = False
        self._locked_tracks = ()
        self._locked_labels = {}
        self._grip = None
        self._region = None
        self._finishing_region = False
        self._pending_tap = None
        self._pinched = set()
        self._independent_motion = None
        self._filters = {}

    def _hands(self, now, states, seen, signals):
        for state in states:
            track, facts = state.track_id, state.facts
            observation = seen.get(track)
            if (observation is None or not observation.detection_valid
                    or observation.identity_confidence < LAB_MIN_TRACK_CONFIDENCE
                    or facts.settling or state.pointer_filtered is None):
                continue
            point = state.pointer_filtered
            if self.mode != "aim":
                hand = signals[track]
                smoothing = self._filters.get(track)
                if smoothing is None:
                    smoothing = self._filters[track] = OneEuro(SMOOTH_MIN_CUTOFF, SMOOTH_BETA)
                filtered = smoothing(np.array((hand.control_point_x, hand.control_point_y)), now)
                point = tuple(float(value) for value in filtered)
            opened = facts.index_ratio > PINCH_EXIT and not facts.scrolling and not facts.pinched
            yield LabHand(track, point, facts.pinched, opened)

    def step(self, now, states, seen, derived, owner, enabled):
        gap = self._last_frame is not None and not 0 < now - self._last_frame <= TRACK_FRESH_S
        if gap:
            self._filters.clear()
        self._last_frame = now
        signals = {hand.track_id: hand for hand in derived}
        hands = tuple(self._hands(now, states, seen, signals))
        events = []
        tracks = tuple(hand.track for hand in hands)
        labels = {track: seen[track].handedness_label for track in tracks
                  if seen[track].handedness_label and (seen[track].handedness_confidence or 0) >= HANDEDNESS_CONFIDENT}
        label_switch = any(track in labels and labels[track] != label for track, label in self._locked_labels.items())
        if not enabled or len(hands) != 2 or gap or label_switch or (self._locked_tracks and self._locked_tracks != tracks):
            if self._grip is not None:
                events.append(LabEvent("tracking_interrupted", self._locked_tracks))
            self.interrupt()
        if not enabled:
            status = "Enable system control and clicking to aim."
        elif len(hands) != 2:
            status = "Show both hands clearly."
        elif gap or label_switch:
            status = "Tracking gap. Open both hands."
        else:
            if all(hand.open for hand in hands):
                self._armed, self._locked_tracks = True, tracks
                self._locked_labels.update(labels)
            if not self._armed and self._grip is None:
                status = "Open both hands to begin."
            elif self.mode == "aim":
                status = self._aim(hands, owner, events)
            elif self.mode == "coordination":
                status = self._coordination(now, hands, signals, events)
            else:
                status = self._canvas(hands, tracks, events)

        return LabSnapshot(self.mode, status, hands, self.object, self._region, self.selected, self.last_pair, tuple(events))

    def _canvas(self, hands, tracks, events):
        points = tuple(_bounded(hand.point) for hand in hands)
        both_pinched = all(hand.pinched for hand in hands)
        if self._grip is None:
            if not both_pinched:
                return INSTRUCTIONS[self.mode]
            inside = tuple(index for index, point in enumerate(points) if self.object.contains(point))
            if self.mode == "transform" and (len(inside) < 2 or math.dist(*points) < LAB_MIN_SPAN):
                return "Place both pinches apart inside the square."
            if self.mode == "adjust" and len(inside) != 1:
                return "Keep the anchor inside and the adjuster outside."
            self._grip = _Grab(points, self.object, 1 - inside[0] if inside else 1)
            events.append(LabEvent(f"{self.mode}_started", tracks))

        if self.mode == "frame":
            return self._frame(hands, points, tracks, both_pinched, events)
        if not both_pinched:
            events.append(LabEvent(f"{self.mode}_finished", tracks))
            self.interrupt()
            return "Released. Open both hands before the next grab."
        grab = self._grip
        if self.mode == "transform":
            if math.dist(*points) < LAB_MIN_SPAN:
                events.append(LabEvent("hands_too_close", tracks))
                self.interrupt()
                return "Hands too close. Open both hands before grabbing again."
            self.object = _transform(grab, points)
            return "Moving, resizing and rotating."
        rise = grab.points[grab.adjuster][1] - points[grab.adjuster][1]
        self.object = ObjectPose(grab.pose.center, _scale(grab.pose.scale * (2.0 ** (2 * rise))), grab.pose.angle)
        return f"Anchored. Adjusting with {tracks[grab.adjuster].replace('_', ' ')}."

    def _frame(self, hands, points, tracks, both_pinched, events):
        if any(hand.open for hand in hands):
            self._finishing_region = True
        if both_pinched and not self._finishing_region:
            a, b = points
            self._region = (min(a[0], b[0]), min(a[1], b[1]), max(a[0], b[0]), max(a[1], b[1]))
        if all(hand.open for hand in hands):
            left, top, right, bottom = self._region
            if min(right - left, bottom - top) >= LAB_MIN_SPAN:
                self.selected = self._region
                events.append(LabEvent("region_selected", tracks))
            self.interrupt()
            return "Region selected." if events else "Region too small. Try a wider frame."
        return "Open both hands to confirm the region."

    def _aim(self, hands, owner, events):
        aiming = next((hand for hand in hands if hand.track == owner), None)
        if aiming is None or not aiming.open:
            self._armed = False
            return "Keep the pointer hand open."
        confirming = next(hand for hand in hands if hand.track != owner)
        if confirming.pinched:
            self._armed = False
            events.append(LabEvent("aim_confirmed", (owner, confirming.track)))
            return "Clicked. Open the confirming hand to reset."
        return INSTRUCTIONS[self.mode]

    def _coordination(self, now, hands, signals, events):
        pressed = {hand.track for hand in hands if hand.pinched}
        for hand in hands:
            if hand.track not in pressed - self._pinched:
                continue
            events.append(LabEvent("tap", (hand.track,)))
            if self._pending_tap is not None:
                track, timestamp = self._pending_tap
                if track != hand.track and now - timestamp <= LAB_TAP_PAIR_S:
                    self.last_pair = LabEvent("tap_pair", (track, hand.track), (now - timestamp) * 1000)
                    events.append(self.last_pair)
                    self._pending_tap = None
                    continue
            self._pending_tap = (hand.track, now)
        self._pinched = pressed
        moving = None
        if all(hand.open and signals[hand.track].speed is not None for hand in hands):
            fast, steady = sorted(hands, key=lambda hand: signals[hand.track].speed, reverse=True)
            if signals[fast.track].speed >= SELECTION_SPEED and signals[steady.track].speed <= LAB_STEADY_SPEED:
                moving = (fast.track, steady.track)
        if moving is not None and moving != self._independent_motion:
            events.append(LabEvent("independent_motion", moving))
        self._independent_motion = moving
        if moving is not None:
            return f"{moving[0].replace('_', ' ')} moving / {moving[1].replace('_', ' ')} steady."
        return INSTRUCTIONS[self.mode]
