"""Hands in 3D from two cameras: the Mac's camera, and the Kreo wherever it stands.

The Mac's camera gives each hand's direction and a distance of its own, from the size of the hand
model's 3D hand in the picture. That distance is good while the palm faces the camera and wrong by
up to 10 cm when the hand tilts (docs/experiments/2026-12-13-hand-depth.md), so where the Kreo
sees the same hand the distance comes from where the two lines of sight meet.

Which way a palm faces comes from both pictures too: seen from the front alone, a nod and a turn of
the door-knob kind look nearly the same.

Where the Kreo stands is worked out from one open hand moved about for a few seconds (`fit`).

Positions are in cm from the Mac's camera: x to the right of the mirrored picture, y down, z away
from the screen. Nothing here reads a clock, opens a camera or moves anything.
"""

import itertools
import json
import math
from collections import deque
from dataclasses import dataclass
from pathlib import Path
from typing import Optional

import numpy as np
from scipy.optimize import least_squares, minimize_scalar
from scipy.spatial.transform import Rotation

from gesture_control.config import (
    DEPTH_BLEND_S, DRAG_GRACE_S, GESTURE_FRAMES, HAND_GONE_S, HAND_SETTLE_S, KREO_FOCAL, LID_HINGE_CM, LID_TILT_DEG,
    MAC_FOCAL, PINCH_ENTER, PINCH_OPEN, RIG_CHECK_FRAMES, RIG_DISAGREE_CM, RIG_FACING_DEG, RIG_FIT, RIG_JUMP_CM,
    RIG_MATCHED, RIG_MISS, RIG_PALM_CM, RIG_PALM_VARIES, RIG_REACH_CM, RIG_SETUP_RANGE_CM, RIG_TURN_JUMP_DEG,
    WORKSHOP_ARM, WORKSHOP_BETA, WORKSHOP_CUTOFF, WORKSHOP_FAR_BETA, WORKSHOP_FAR_CUTOFF, WORKSHOP_FIST,
    WORKSHOP_FIST_FRAMES, WORKSHOP_FIST_S, WORKSHOP_OPEN_FRAMES, WORKSHOP_REST_CM, WORKSHOP_SLACK, WORKSHOP_SLACK_S,
    WORKSHOP_SPREAD, WORKSHOP_TURN_BETA, WORKSHOP_TURN_MAX_DEG_S, WORKSHOP_TURN_MIN_CUTOFF, WORKSHOP_TURN_SLACK_DEG,
)
from gesture_control.tracking import OneEuro

RIG_PATH = Path.home() / "Library" / "Application Support" / "GestureLayer" / "workshop_rig.json"
PALM = (0, 5, 9, 13, 17)  # the wrist and the four knuckles: they barely move when fingers do


def palm_points(image_landmarks, width, height):
    """The PALM points about the middle of the picture, in picture heights: a row (across, down) for each."""
    return np.array([((image_landmarks[i].x - 0.5) * width / height, image_landmarks[i].y - 0.5) for i in PALM])


def palm(image_landmarks, width, height):
    """The palm's centre, the same way: (across, down)."""
    return palm_points(image_landmarks, width, height).mean(axis=0)


def own_distance(image_landmarks, world_landmarks, width, height):
    """The Mac's camera's own distance to a hand, in cm, or None when the hand model gave no 3D hand."""
    if world_landmarks is None:
        return None
    seen = np.array([(image_landmarks[i].x * width / height, image_landmarks[i].y) for i in PALM])
    solid = np.array([(world_landmarks[i].x, world_landmarks[i].y) for i in PALM])
    seen, solid = seen - seen.mean(axis=0), solid - solid.mean(axis=0)
    scale = float((seen * solid).sum()) / max(float((solid ** 2).sum()), 1e-9)  # picture heights a metre covers
    return MAC_FOCAL * 100 / scale if scale > 1e-3 else None


def palm_turn(world_landmarks):
    """Which way a palm faces, as a Rotation in the scene (x right, y up, z towards the viewer), from
    the hand model's 3D hand, or None without one. Only its changes mean anything."""
    if world_landmarks is None:
        return None
    wrist, index, middle, little = (np.array((p.x, -p.y, p.z)) for p in (world_landmarks[i] for i in (0, 5, 9, 17)))
    fingers = middle - wrist
    facing = np.cross(index - little, fingers)
    if min(np.linalg.norm(fingers), np.linalg.norm(facing)) < 1e-6:
        return None
    fingers, facing = fingers / np.linalg.norm(fingers), facing / np.linalg.norm(facing)
    return Rotation.from_matrix(np.column_stack((np.cross(fingers, facing), fingers, facing)))


def arm_offset(world_landmarks):
    """From a palm's centre to the point near its wrist that a turning hand moves least, in cm along the
    camera's axes, from the hand model's 3D hand. No 3D hand: none, the palm itself."""
    if world_landmarks is None:
        return np.zeros(3)
    palm_points = np.array([(p.x, p.y, p.z) for p in (world_landmarks[i] for i in PALM)]) * 100
    return (palm_points[0] - palm_points.mean(axis=0)) * WORKSHOP_ARM


def between(mac_turn, kreo_turn):
    """The turn from the Mac's camera to the Kreo, in camera axes, by one palm's `palm_turn` from each."""
    flip = np.diag((1.0, -1.0, 1.0))  # the scene's y is up, a camera's down
    return Rotation.from_matrix(flip @ (kreo_turn * mac_turn.inv()).as_matrix() @ flip)


class SmoothTurn:
    """The One Euro filter, for a rotation: steady when slow, quick when fast. What it gives out follows
    the filter WORKSHOP_TURN_SLACK_DEG behind, so a trembling hand turns nothing."""

    def __init__(self):
        self._turn = self._raw = self._given = None
        self._speed, self._t = np.zeros(3), -math.inf

    def __call__(self, turn, t):
        if self._turn is None or t - self._t > HAND_GONE_S:
            self._turn = self._raw = self._given = turn
            self._speed, self._t = np.zeros(3), t
            return turn
        dt = max(t - self._t, 1e-3)
        change = (turn * self._turn.inv()).as_rotvec(degrees=True)
        # The speed keeps its direction, so that trembling back and forth comes to none.
        speed = (turn * self._raw.inv()).as_rotvec(degrees=True) / dt
        self._speed = self._speed + _alpha(dt, 1.0) * (speed - self._speed)
        share = _alpha(dt, WORKSHOP_TURN_MIN_CUTOFF + WORKSHOP_TURN_BETA * float(np.linalg.norm(self._speed)))
        step = _at_most(change * share, WORKSHOP_TURN_MAX_DEG_S * dt)
        self._turn = Rotation.from_rotvec(step, degrees=True) * self._turn
        self._raw, self._t = turn, t
        behind = (self._turn * self._given.inv()).as_rotvec(degrees=True)
        step = behind - _at_most(behind, WORKSHOP_TURN_SLACK_DEG)
        self._given = Rotation.from_rotvec(step, degrees=True) * self._given
        return self._given


class JoinedTurn:
    """One palm's turn without a break, from the Mac's reading and, where there is one, both cameras'.

    The two differ by some 20 degrees for one and the same palm. Only changes of it mean anything, so where
    the reading changes over, or leaps, it goes on from where the palm was, by the Mac's own change."""

    def __init__(self):
        self._given = self._mac = self._carry = None
        self._joint, self._t = False, -math.inf

    def __call__(self, mac, both, t):
        turn, joint = (mac, False) if both is None else (both, True)
        if self._given is None or t - self._t > HAND_GONE_S:
            self._carry = Rotation.identity()
        else:
            expected = mac * self._mac.inv() * self._given
            leap = (turn * self._carry * expected.inv()).magnitude()
            if joint != self._joint or leap > math.radians(RIG_TURN_JUMP_DEG):
                self._carry = turn.inv() * expected
        self._given, self._mac, self._joint, self._t = turn * self._carry, mac, joint, t
        return self._given


class Grip:
    """Whether one hand holds, from its thumb-to-index reading. Once closed it takes a plain opening to
    let go: fingers loosen, and read looser than they are, while a hand moves and tilts."""

    def __init__(self):
        self.closed = False
        self._run = 0  # pictures in a row towards the other state
        self._firm_t = self._seen_t = self._entered_t = -math.inf

    def update(self, ratio, now):
        """`ratio` is None while the hand is out of sight."""
        if ratio is None:
            self._run = 0
            self.closed = self.closed and now - self._seen_t <= DRAG_GRACE_S
            return self.closed
        if now - self._seen_t > HAND_GONE_S:
            self._entered_t = now
        self._seen_t = now
        if self.closed:
            if ratio <= WORKSHOP_SLACK:
                self._firm_t = now
            self._run = self._run + 1 if ratio > PINCH_OPEN else 0
            changed = self._run >= WORKSHOP_OPEN_FRAMES or now - self._firm_t > WORKSHOP_SLACK_S
        else:
            self._run = self._run + 1 if ratio < PINCH_ENTER and now - self._entered_t >= HAND_SETTLE_S else 0
            changed = self._run >= GESTURE_FRAMES
        if changed:
            self.closed, self._run, self._firm_t = not self.closed, 0, now
        return self.closed


class Fist:
    """Whether the whole hand has closed, as about a handle: from open to every finger in."""

    def __init__(self):
        self.closed = False
        self._run, self._open_t, self._seen_t = 0, -math.inf, -math.inf

    def update(self, world_landmarks, now):
        """`world_landmarks` is None while the hand, or its 3D, is out of sight."""
        if world_landmarks is None:
            self._run = 0
            self.closed = self.closed and now - self._seen_t <= DRAG_GRACE_S
            return self.closed
        self._seen_t = now
        hand = np.array([(p.x, p.y, p.z) for p in world_landmarks])
        away = np.linalg.norm(hand - hand[0], axis=1)
        fingers = away[[8, 12, 16, 20]] / np.maximum(away[[6, 10, 14, 18]], 1e-6)  # tips, over the middle joints
        spread = fingers[1:].mean() > WORKSHOP_SPREAD
        if spread:
            self._open_t = now
        if self.closed:
            self._run = self._run + 1 if spread else 0
        else:
            begun = self._run or now - self._open_t <= WORKSHOP_FIST_S
            self._run = self._run + 1 if fingers.max() < WORKSHOP_FIST and begun else 0
        if self._run >= WORKSHOP_FIST_FRAMES:
            self.closed, self._run = not self.closed, 0
        return self.closed


def _at_most(vector, length):
    return vector * min(1.0, length / max(float(np.linalg.norm(vector)), 1e-9))


def _alpha(dt, cutoff):
    return 1.0 / (1.0 + 1.0 / (2 * math.pi * cutoff * dt))


def _ray(across_down):
    """The direction of a point in the Mac's picture, per cm of distance."""
    return np.append(np.asarray(across_down) / MAC_FOCAL, 1.0)


@dataclass(frozen=True)
class Rig:
    """Where the Kreo stands. A point p is at `turn` p + `shift` for the Kreo, whose focal length is `focal`."""

    turn: np.ndarray
    shift: np.ndarray
    focal: float

    def distance(self, mac_point, kreo_point):
        """(z in cm, miss): where the Mac's line of sight to a hand passes nearest the Kreo's, and by
        how much they miss, in Kreo picture heights. (None, inf) when they do not meet in front."""
        ray, seen = self.turn @ _ray(mac_point), np.asarray(kreo_point)
        a = seen * ray[2] - self.focal * ray[:2]
        b = self.focal * self.shift[:2] - seen * self.shift[2]
        z = float(a @ b) / max(float(a @ a), 1e-12)
        at = ray * z + self.shift
        if z <= 0 or at[2] <= 1.0:
            return None, math.inf
        return z, float(np.linalg.norm(self.focal * at[:2] / at[2] - seen))

    def points(self, mac_points, kreo_points):
        """Points in cm, a row each, where the Mac's lines of sight to them meet the Kreo's."""
        rays = np.column_stack((mac_points / MAC_FOCAL, np.ones(len(mac_points))))
        turned = rays @ self.turn.T
        a = kreo_points * turned[:, 2:] - self.focal * turned[:, :2]
        b = self.focal * self.shift[:2] - kreo_points * self.shift[2]
        return rays * ((a * b).sum(axis=1) / np.maximum((a * a).sum(axis=1), 1e-12))[:, None]

    def off(self, samples):
        """How far four in five of these samples (see `fit`) are within, in Kreo picture heights: near nothing
        while the Kreo stands here."""
        missed = []
        for mac, _, kreo, _ in samples:
            at = self.points(mac, kreo) @ self.turn.T + self.shift
            missed.append(np.abs(self.focal * at[:, :2] / np.maximum(at[:, 2:], 5.0) - kreo).mean())
        return float(np.percentile(missed, 80))

    def tilted(self, degrees):
        """This place as it is once the Mac's lid, and the camera in it, has turned on its hinge."""
        turn, hinge = Rotation.from_euler("x", degrees, degrees=True).as_matrix(), np.array((0.0, LID_HINGE_CM, 0.0))
        return Rig(self.turn @ turn, self.turn @ (hinge - turn @ hinge) + self.shift, self.focal)

    def with_the_lid_moved(self, samples):
        """The tilt of the lid that fits these samples best."""
        def off(degrees):
            return self.tilted(degrees).off(samples)

        near = min(np.arange(-LID_TILT_DEG, LID_TILT_DEG + 1, 2), key=off)
        return self.tilted(minimize_scalar(off, bounds=(near - 2, near + 2), method="bounded").x)

    def palm_turn(self, mac_points, kreo_points, world_landmarks, found=None):
        """`palm_turn` from both pictures' palm points, or None where they do not make up a palm. The hand
        model's 3D hand gives the palm's shape, and the two lines of sight to each point how it lies, or
        `found`, the palm's points in 3D where they are known already."""
        mac = palm_turn(world_landmarks)
        if mac is None:
            return None
        found = (self.points(mac_points, kreo_points) if found is None else found) * (1, -1, 1)  # the scene's axes
        shape = np.array([(p.x, -p.y, p.z) for p in (world_landmarks[i] for i in PALM)]) * 100
        turn, off = Rotation.align_vectors(found - found.mean(axis=0), shape - shape.mean(axis=0))
        return turn * mac if off / math.sqrt(len(PALM)) <= RIG_PALM_CM else None

    def save(self, path=RIG_PATH):
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps({"turn": self.turn.tolist(), "shift": self.shift.tolist(), "focal": self.focal}),
                        encoding="utf-8")

    @classmethod
    def load(cls, path=RIG_PATH):
        """The saved rig, or None when there is none that can be read, or it has another focal length."""
        try:
            saved = json.loads(path.read_text(encoding="utf-8"))
            rig = cls(np.array(saved["turn"], float).reshape(3, 3), np.array(saved["shift"], float).reshape(3),
                      float(saved["focal"]))
        except (OSError, ValueError, KeyError, TypeError):
            return None
        return rig if rig.focal == KREO_FOCAL else None


def fit(samples):
    """(Rig, None), or (None, why not), from one open hand moved about: [(mac palm points, own distance, kreo
    palm points, the palm's turn from the Mac's view to the Kreo's by `between`)]."""
    if len(samples) < 60:
        return None, "Both cameras need to see your hand. Try again."
    samples = samples[::max(1, len(samples) // 150)]
    distances = np.array([sample[1] for sample in samples])
    between_them = Rotation.concatenate([sample[3] for sample in samples])
    if np.ptp(np.percentile(distances, (5, 95))) < RIG_SETUP_RANGE_CM:
        return None, "Reach closer and further away."
    mac, kreo = (np.concatenate([sample[i] for sample in samples]) for i in (0, 2))
    middle = np.mean([_ray(points.mean(axis=0)) * z for points, z, *_ in samples], axis=0)

    def rig(p):
        return Rig(Rotation.from_rotvec(p[:3]).as_matrix(), p[3:6], KREO_FOCAL)

    def palms(p):
        """(how far off each point is in the Kreo's picture, how far it is from the Kreo, the palms in cm,
        their lengths, how far off the palms' turns are)."""
        points = rig(p).points(mac, kreo)
        at = points @ rig(p).turn.T + p[3:6]
        points = points.reshape(len(samples), len(PALM), 3)
        off = KREO_FOCAL * at[:, :2] / np.maximum(at[:, 2:], 5.0) - kreo
        turned = (between_them * Rotation.from_rotvec(p[:3]).inv()).magnitude()
        return off, at[:, 2], points, np.linalg.norm(points[:, 0] - points[:, 2], axis=1), turned

    def misses(p):
        # Every point is in one place for both, the palm keeps its length, is about as far as the Mac says, and
        # faces as each of them reads it. That last is rough, and tells the Kreo's side from its mirror image.
        # Behind the Kreo is no place for a hand.
        off, away, points, lengths, turned = palms(p)
        return np.concatenate((off.ravel() / 0.01, np.minimum(away - 5.0, 0.0),
                               (points[:, :, 2].mean(axis=1) / distances - 1) / 0.1,
                               (lengths / max(float(np.median(lengths)), 1.0) - 1) / 0.1,
                               turned / 0.35))

    best = None
    # It starts from the palm turn most of the others agree with, and from near, middling and far.
    facing = min(between_them[::10], key=lambda turn: np.median((between_them * turn.inv()).magnitude()))
    for away in (40.0, 70.0, 110.0):
        start = np.r_[facing.as_rotvec(), np.array((0, 0, away)) - facing.apply(middle)]
        found = least_squares(misses, start, loss="soft_l1", max_nfev=80,
                              x_scale=np.r_[np.full(3, 0.3), np.full(3, 20.0)])
        if best is None or found.cost < best.cost:
            best = found
    off, _, _, lengths, turned = palms(best.x)
    spread = float(np.ptp(np.percentile(lengths, (25, 75))) / np.median(lengths))
    missed = np.abs(off).reshape(len(samples), -1).mean(axis=1)
    if (np.percentile(missed, 80) > RIG_FIT or spread > RIG_PALM_VARIES
            or math.degrees(np.median(turned)) > RIG_FACING_DEG):
        return None, "The two cameras did not agree. Keep an open hand where both see it."
    return rig(best.x), None


@dataclass(frozen=True)
class HandPoint:
    position: np.ndarray  # the palm's centre, smoothed, in cm
    arm: np.ndarray  # the point near the wrist, the same way
    kreo: Optional[int]  # which of the Kreo's hands gave the distance, or None: the Mac's camera alone

    @property
    def paired(self):
        return self.kreo is not None


class _SmoothPoint:
    """A point in cm from the camera, smoothed apart across its line of sight and along it: the pictures show the one
    well and the other badly, and one filter for both would hold the hand back for the sake of its distance."""

    def __init__(self):
        self._across, self._far = (OneEuro(WORKSHOP_CUTOFF, WORKSHOP_BETA),
                                   OneEuro(WORKSHOP_FAR_CUTOFF, WORKSHOP_FAR_BETA))

    def __call__(self, at, t):
        far = float(self._far(at[2:], t)[0])
        across = self._across(at[:2] / at[2] * WORKSHOP_REST_CM[2], t) / WORKSHOP_REST_CM[2]  # in cm, for the filter
        return np.array((*across * far, far))


class _Track:
    def __init__(self):
        self.smooth, self.smooth_arm = _SmoothPoint(), _SmoothPoint()
        self.seen_t = -math.inf
        self.paired = None
        self.z = self.own = None  # the last distance given out, and the Mac's own at that moment
        self.offset = 0.0


class HandSpace:
    """Each tracked hand's place in 3D, one Mac picture at a time."""

    def __init__(self, rig=None):
        self.rig = rig
        self._tracks = {}
        self._fits = deque(maxlen=RIG_CHECK_FRAMES)

    def place(self, rig):
        """The Kreo stands elsewhere, or (None) is not to be used. Hands go on from where they were."""
        self.rig = rig
        self._fits.clear()

    @property
    def moved(self):
        """The Kreo sees hands that fit nowhere: it no longer stands where it was set up."""
        return len(self._fits) == RIG_CHECK_FRAMES and sum(self._fits) < RIG_MATCHED * RIG_CHECK_FRAMES

    def step(self, now, hands, kreo_points, arms=None, distance=None):
        """{track: HandPoint} for `hands`, {track: (mac point, own distance)}, beside the palms the Kreo saw
        at the same moment. A hand with no distance from either camera is left out. `arms` is {track: its
        arm_offset}. `distance`, given a track and which Kreo hand it is, says a paired hand's distance in place
        of where the two lines of sight cross, or None."""
        pairs = self._pair(hands, kreo_points)
        if self.rig is not None and hands and kreo_points:
            self._fits.append(bool(pairs))
        found = {}
        for name, (point, own) in hands.items():
            z, seen_by_kreo = pairs.get(name, (own, None))
            if distance is not None and seen_by_kreo is not None:
                better = distance(name, seen_by_kreo)
                z = z if better is None else better
            if z is None:
                continue
            track = self._tracks.get(name)
            if track is None or now - track.seen_t > HAND_GONE_S:
                track = self._tracks[name] = _Track()
            paired = name in pairs
            if track.paired is not None:
                # The two ways differ by up to 10 cm on a tilted hand. A change between them, or a jump,
                # starts from where the hand was, carried by the Mac's own change, and fades to the new one.
                track.offset *= math.exp(-(now - track.seen_t) / DEPTH_BLEND_S)
                # The Mac's own can leap too, so it carries the hand no further than that either.
                carried = own - track.own if own is not None and track.own is not None else 0.0
                change = z + track.offset - track.z
                if paired != track.paired or min(abs(change), abs(change - carried)) > RIG_JUMP_CM:
                    track.offset = track.z + min(max(carried, -RIG_JUMP_CM), RIG_JUMP_CM) - z
            z += track.offset
            track.seen_t, track.paired, track.z, track.own = now, paired, z, own
            at = _ray(point) * z
            arm = at + arms[name] if arms else at
            found[name] = HandPoint(track.smooth(at, now), track.smooth_arm(arm, now), seen_by_kreo)
        return found

    def _pair(self, hands, kreo_points):
        """{track: (z from both cameras, which Kreo hand)}: the pairing of hands that misses least, where any fits."""
        if self.rig is None or not kreo_points:
            return {}
        names = list(hands)
        fits = {}
        for name, (i, seen) in itertools.product(names, enumerate(kreo_points)):
            point, own = hands[name]
            z, miss = self.rig.distance(point, seen)
            apart = 0.0 if own is None or z is None else abs(z - own)
            if (z is not None and miss <= RIG_MISS and apart <= RIG_DISAGREE_CM
                    and RIG_REACH_CM[0] <= z <= RIG_REACH_CM[1]):
                fits[name, i] = z, miss / RIG_MISS + apart / RIG_DISAGREE_CM
        best, best_cost = {}, math.inf
        slots = [*range(len(kreo_points)), *[None] * len(names)]
        for chosen in set(itertools.permutations(slots, len(names))):
            if any(i is not None and (name, i) not in fits for name, i in zip(names, chosen)):
                continue
            pairs = {name: (fits[name, i][0], i) for name, i in zip(names, chosen) if i is not None}
            cost = sum(2.0 if i is None else fits[name, i][1] for name, i in zip(names, chosen))
            if cost < best_cost:
                best, best_cost = pairs, cost
        return best
