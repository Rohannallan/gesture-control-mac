"""What the hands do to a model in the workshop. No camera, no window and no clock: times come in.

A pinch on the model, or near it, holds it. It is fixed to that hand where it was taken: it moves, tilts and
turns as the hand does. Its moves are taken near the wrist, which a hand turns about, so that turning
the wrist turns the model in place. A second pinch, anywhere, joins in, and then the model also grows and
shrinks with the space between the hands. Either hand may let go first, and the other keeps hold. Let go, it
stays where it was put. A pinch well beside the model turns it about its middle, and letting go while
moving spins it. Two quick pinches in place put it back as it began.

Whenever the hands that hold it change, the hold starts again from where the model is, so it never
jumps to a hand. While a holding hand is out of sight, or the two are too close together to tell
how the line between them lies, the model waits.

The scene: x right, y up, z towards the viewer, in cm, its middle where the model begins.
"""

import math
from collections import deque
from dataclasses import dataclass
from typing import Optional

import numpy as np
from scipy.spatial.transform import Rotation, Slerp

from gesture_control.config import (
    WORKSHOP_BOUNDS_CM, WORKSHOP_EYE_CM, WORKSHOP_LET_GO_S, WORKSHOP_MAX_SPIN_DEG_S, WORKSHOP_MIN_SPAN_CM,
    WORKSHOP_NEAR_CM, WORKSHOP_REACH, WORKSHOP_RESET_S, WORKSHOP_REST_CM, WORKSHOP_SCALE, WORKSHOP_SETTLE_S,
    WORKSHOP_SPIN_S, WORKSHOP_TAP_CM, WORKSHOP_TAP_PAIR_S, WORKSHOP_TAP_S, WORKSHOP_THROW_DEG_S, WORKSHOP_TOUCH_CM,
    WORKSHOP_TURN_DEG,
)

_THROW_OVER_S = 0.1  # a throw's speed is taken over about this long


@dataclass(frozen=True)
class Hand:
    point: np.ndarray  # in the scene
    turn: Optional[Rotation]  # which way the palm faces, or None when that was not read
    pinched: bool
    seen: bool = True  # False: lost for a moment, and this is where it was
    arm: Optional[np.ndarray] = None  # the point near the wrist, in the scene; None: not known, `point` serves


@dataclass(frozen=True)
class Pose:
    position: np.ndarray
    turn: Rotation
    scale: float


HOME = Pose(np.zeros(3), Rotation.from_euler("xy", (18, -32), degrees=True), 1.0)


def in_scene(position):
    """A hand's place in the scene, from cm from the Mac's camera (x right, y down, z from the screen)."""
    across, down, out = (np.asarray(position, float) - WORKSHOP_REST_CM) * WORKSHOP_REACH
    return np.array((across, -down, out))


class Workshop:
    def __init__(self, reach):
        self.pose, self.reach = HOME, np.asarray(reach, float)
        self.mode = "idle"  # or "hold", or "spin": a pinch beside the model
        self._held = {}  # the pinched hands, as they were last seen
        self._taken = None  # (the model's pose, the point it turns about, the hands) when this hold began
        self._lost = False  # on the last picture a holding hand was out of sight, or the two were together
        self._spin = np.zeros(3)  # degrees a second about each axis
        self._poses = deque()  # (time, pose) while held: WORKSHOP_LET_GO_S of them
        self._glide = None  # (since, how long, from, to): on its way somewhere by itself
        self._pinches = {}  # track -> (when it closed, where, where it was last)
        self._last_tap = -math.inf

    def matrix(self):
        """The 4x4 that places the model in the scene."""
        placed = np.eye(4)
        placed[:3, :3] = self.pose.turn.as_matrix() * self.pose.scale
        placed[:3, 3] = self.pose.position
        return placed

    def touches(self, point, margin=WORKSHOP_TOUCH_CM):
        """Whether a hand at `point` is over the model as the viewer sees it, or `margin` beside, at any depth."""
        eye = np.array((0.0, 0.0, WORKSHOP_EYE_CM))
        back = self.pose.turn.inv()
        start, along = back.apply(eye - self.pose.position), back.apply(np.asarray(point) - eye)
        box = self.reach * self.pose.scale + margin
        along = np.where(np.abs(along) < 1e-9, 1e-9, along)
        a, b = (-box - start) / along, (box - start) / along
        return bool(np.minimum(a, b).max() <= np.maximum(a, b).min() and np.maximum(a, b).min() > 0)

    def reset(self, now):
        self._glide, self._spin = (now, WORKSHOP_RESET_S, self.pose, HOME), np.zeros(3)

    def hands(self, now, dt, hands):
        """One picture's hands, {track: Hand}, `dt` seconds after the last."""
        held = {name: hand for name, hand in hands.items() if hand.pinched}
        if held.keys() != self._held.keys():
            self._change(now, held)
        elif held and (not all(hand.seen for hand in held.values()) or _together(held)):
            self._lost = True
            return
        elif held and self._lost:
            self._take(held)
        elif self.mode == "hold":
            self.pose = _carried(*self._taken, held)
            self._poses.append((now, self.pose))
            while now - self._poses[0][0] > WORKSHOP_LET_GO_S + 1e-6:
                self._poses.popleft()
        elif self.mode == "spin":
            self._turn_by(dt, *held.values(), *self._held.values())
        self._held = held
        self._taps(now, held)

    def advance(self, now, dt):
        """Time passing between pictures: the model glides where it was sent, or spins down."""
        if self._glide is not None:
            since, seconds, start, end = self._glide
            done = min(max((now - since) / seconds, 0.0), 1.0)
            ease = done * done * (3 - 2 * done)
            self.pose = Pose(start.position + (end.position - start.position) * ease,
                             Slerp((0, 1), Rotation.concatenate((start.turn, end.turn)))(ease),
                             start.scale * (end.scale / start.scale) ** ease)
            if done >= 1.0:
                self._glide = None
        elif not self._held and self._spin.any():
            turned = Rotation.from_rotvec(self._spin * dt, degrees=True) * self.pose.turn
            self.pose = Pose(self.pose.position, turned, self.pose.scale)
            self._spin = self._spin * math.exp(-dt / WORKSHOP_SPIN_S)
            if np.linalg.norm(self._spin) < 2.0:
                self._spin = np.zeros(3)

    def _change(self, now, held):
        """Other hands are pinched than on the last picture."""
        if not held:
            if self.mode == "hold" and self._poses:
                self._glide = now, WORKSHOP_SETTLE_S, self.pose, self._poses[0][1]
            elif np.linalg.norm(self._spin) < WORKSHOP_THROW_DEG_S:
                self._spin = np.zeros(3)
            self.mode = "idle"
            self._lost = False
            return
        if len(held) == 2 or self.mode == "hold" or any(self.touches(hand.point, WORKSHOP_NEAR_CM) for hand in held.values()):
            self.mode = "hold"
        else:
            self.mode = "spin"
        self._take(held)

    def _take(self, held):
        grip = sum(hand.point for hand in held.values()) / len(held)
        # It turns about the place on it under the hand, as deep as the model is, since a hand can take it
        # from any depth. Taken from beside it, about its middle. About the hand, it would swing away.
        pivot = self.pose.position
        if self.touches(grip):
            eye = np.array((0.0, 0.0, WORKSHOP_EYE_CM))
            pivot = eye + (grip - eye) * (pivot[2] - eye[2]) / (grip[2] - eye[2])
        self._taken, self._lost = (self.pose, pivot, held), _together(held)
        self._spin, self._glide = np.zeros(3), None
        self._poses.clear()

    def _turn_by(self, dt, hand, before):
        right, up, _ = (hand.point - before.point) * WORKSHOP_TURN_DEG / WORKSHOP_REACH
        step = np.array((-up, right, 0.0))  # about x and y: the near side follows the hand
        self.pose = Pose(self.pose.position, Rotation.from_rotvec(step, degrees=True) * self.pose.turn, self.pose.scale)
        share = min(dt / _THROW_OVER_S, 1.0)
        spin = self._spin + share * (step / max(dt, 1e-3) - self._spin)
        self._spin = spin * min(1.0, WORKSHOP_MAX_SPIN_DEG_S / max(float(np.linalg.norm(spin)), 1e-9))

    def _taps(self, now, held):
        for name in self._pinches.keys() - held.keys():
            since, start, last = self._pinches.pop(name)
            if now - since > WORKSHOP_TAP_S or np.linalg.norm(last - start) > WORKSHOP_TAP_CM:
                continue
            if now - self._last_tap <= WORKSHOP_TAP_PAIR_S:
                self.reset(now)
                self._last_tap = -math.inf
            else:
                self._last_tap = now
        for name, hand in held.items():
            since, start, _ = self._pinches.get(name, (now, hand.point, None))
            self._pinches[name] = since, start, hand.point


def _together(held):
    points = [hand.point for hand in held.values()]
    return len(points) == 2 and np.linalg.norm(points[1] - points[0]) < WORKSHOP_MIN_SPAN_CM


def _carried(pose, pivot, then, now):
    """Where a model at `pose` when the hands were `then` is with them as they are `now`."""
    names = sorted(then)
    was, at = [then[name].point for name in names], [now[name].point for name in names]
    turns = [now[name].turn * then[name].turn.inv() if now[name].turn is not None and then[name].turn is not None
             else Rotation.identity() for name in names]
    if len(names) == 1:
        turn, scale = turns[0], pose.scale
        if then[names[0]].arm is not None and now[names[0]].arm is not None:
            was, at = [then[names[0]].arm], [now[names[0]].arm]
    else:
        turn, grown = _between(was[1] - was[0], at[1] - at[0], turns)
        scale = float(np.clip(pose.scale * grown, *WORKSHOP_SCALE))
    # The point of the model that was taken stays in the hand, or midway between the two.
    moved = (sum(at) - sum(was)) / len(at)
    position = pivot + moved + turn.apply(pose.position - pivot) * (scale / pose.scale)
    bounds = np.array(WORKSHOP_BOUNDS_CM) * (max(scale, 1.0), max(scale, 1.0), 1.0)
    return Pose(np.clip(position, -bounds, bounds), turn * pose.turn, scale)


def _between(before, after, turns):
    """(turn, growth) of the line between two hands, and the twist about it that both hands made."""
    spans = float(np.linalg.norm(before)), float(np.linalg.norm(after))
    axis = np.cross(before, after)
    sine = float(np.linalg.norm(axis))
    swing = Rotation.from_rotvec(axis / sine * math.atan2(sine, float(before @ after))) if sine > 1e-9 \
        else Rotation.identity()
    # The line cannot show a twist about itself. The palms can: only as far as both made it.
    line = before / spans[0]
    twists = [2 * math.atan2(float(q[:3] @ line), q[3]) for q in ((swing.inv() * turn).as_quat() for turn in turns)]
    twists = [(twist + math.pi) % (2 * math.pi) - math.pi for twist in twists]
    both = math.copysign(min(map(abs, twists)), twists[0]) if twists[0] * twists[1] > 0 else 0.0
    return swing * Rotation.from_rotvec(line * both), spans[1] / spans[0]
