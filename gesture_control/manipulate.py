"""What the hands do to a model in the workshop. No camera, no window and no clock: times come in.

A pinch on the model, or near it, holds it. It is fixed to that hand where it was taken: it moves, tilts and
turns as the hand does. Its moves are taken near the wrist, which a hand turns about, so that turning
the wrist turns the model in place. A second pinch, anywhere, joins in, and then the model also grows and
shrinks with the space between the hands. Either hand may let go first, and the other keeps hold. Let go, it
stays where it was put. A pinch well beside the model turns it about its middle, and letting go while
moving spins it. Two quick pinches in place put it back as it began.

Thumb and middle finger together pull it apart: one hand going up, or two going away from each other, and
the other way to put it together. Apart, a pinch on a part holds that part alone, in the same way, and let go
near its own place it goes back in. Whatever was done last can be undone.

Each hand can hold something of its own: one the whole model, or a part once it is pulled apart, and then, not in
the same moment, the other a part. Both hands closing together, or the second on the same part or on none, is one
hold with two hands. A part comes off the whole model the way it would off a real one: it slides until it is clear.
In real order a part comes off only when nothing that would hold a real one is still on, and goes back the same way.
A hand on a wheel of the engine pulls it off along its axle, or turns it and with it the whole engine.

For precision a hand's moves can be made finer, or a hold made exact: the model stays in place and turns about one
axis in steps. One part can be shown alone; a hand then holds it as it would the whole model.

Whenever the hands that hold it change, the hold starts again from where the model is, so it never
jumps to a hand. While a holding hand is out of sight, or the two are too close together to tell
how the line between them lies, the model waits.

The scene: x right, y up, z towards the viewer, in cm, its middle where the model begins.
"""

import math
from collections import deque
from dataclasses import dataclass, field
from typing import Optional

import numpy as np
from scipy.spatial.transform import Rotation, Slerp

from gesture_control.assembly import IN_PLACE, Assembly, Pose, under
from gesture_control.config import (
    ENGINE_EASE_S, ENGINE_RPM_LIMITS, WORKSHOP_APART_CM, WORKSHOP_APART_S, WORKSHOP_APART_SHRINK, WORKSHOP_BOTH_S,
    WORKSHOP_BOUNDS_CM, WORKSHOP_CLEAR_CM, WORKSHOP_DECIDE_CM, WORKSHOP_FINE, WORKSHOP_KEEP_DEG_S, WORKSHOP_LET_GO_S,
    WORKSHOP_LOCK_DEG,
    WORKSHOP_MAX_SPIN_DEG_S, WORKSHOP_MIN_SPAN_CM, WORKSHOP_NEAR_CM, WORKSHOP_ONE_BY_ONE_S, WORKSHOP_PARTS_APART,
    WORKSHOP_REACH, WORKSHOP_RESET_S, WORKSHOP_REST_CM, WORKSHOP_ROUND, WORKSHOP_SCALE, WORKSHOP_SEAT_CM,
    WORKSHOP_SETTLE_S,
    WORKSHOP_SPIN_S, WORKSHOP_STEP_DEG, WORKSHOP_STEP_PAST, WORKSHOP_TAP_CM, WORKSHOP_TAP_PAIR_S, WORKSHOP_TAP_S,
    WORKSHOP_THROW_DEG_S, WORKSHOP_TOGETHER, WORKSHOP_TOUCH_CM, WORKSHOP_TURN_DEG, WORKSHOP_TURN_DEG_S,
    WORKSHOP_ZOOM_CM,
)
from gesture_control.viewpoint import STRAIGHT

_THROW_OVER_S = 0.1  # a throw's speed is taken over about this long
_UNDO = 50  # steps
_HUB = 0.15  # of a wheel's radius


@dataclass(frozen=True)
class Hand:
    point: np.ndarray  # in the scene
    turn: Optional[Rotation]  # which way the palm faces, or None when that was not read
    pinched: bool
    seen: bool = True  # False: lost for a moment, and this is where it was
    arm: Optional[np.ndarray] = None  # the point near the wrist, in the scene; None: not known, `point` serves
    pulling: bool = False  # thumb and middle finger together
    own: Optional[np.ndarray] = None  # where on the glass the hand itself is, when `point` is taken further (reach.py)
    side: str = ""  # "L" or "R", his own, or not known


@dataclass
class _Beside:
    """The second hand's own part, while the first hand holds the whole or another."""

    track: str
    part: str
    since: float
    # "hold", "turn": a wheel and the engine with it, "undecided" between the two, or "stuck": it cannot come off yet
    doing: str
    taken: Optional[tuple] = None  # as Workshop._taken
    poses: deque = field(default_factory=deque)
    at: Optional[np.ndarray] = None  # where the hand was when this began, in the model
    wheel: Optional[tuple] = None  # as Workshop._wheel
    lost: bool = True  # its hold begins with the next picture that has it


HOME = Pose(np.zeros(3), Rotation.from_euler("xy", (18, -32), degrees=True), 1.0)
_FACING = {"front": Rotation.from_euler("x", 10, degrees=True), "top": Rotation.from_euler("x", 75, degrees=True),
           "bottom": Rotation.from_euler("x", -75, degrees=True)}  # a little short of square, to look solid


def in_scene(position):
    """A hand's place in the scene, from cm from the Mac's camera (x right, y down, z from the screen)."""
    across, down, out = (np.asarray(position, float) - WORKSHOP_REST_CM) * WORKSHOP_REACH
    return np.array((across, -down, out))


def on_the_glass(point):
    """Where on the glass a hand in the scene points, (x, y), by its direction from the camera alone: how far away it
    is, which one camera reads badly, does not move it."""
    across, up, out = np.asarray(point, float) / WORKSHOP_REACH
    nearer = WORKSHOP_REST_CM[2] / (WORKSHOP_REST_CM[2] + out)
    across, down = (across + WORKSHOP_REST_CM[0]) * nearer, (WORKSHOP_REST_CM[1] - up) * nearer
    return np.array((across - WORKSHOP_REST_CM[0], WORKSHOP_REST_CM[1] - down)) * WORKSHOP_REACH


class Workshop:
    def __init__(self, parts):
        self.pose, self.assembly = HOME, Assembly(parts)
        self.eye = STRAIGHT  # the viewer's, in the scene: what a hand is on is what he sees it over
        self.mode = "idle"  # or "hold", "spin": a pinch beside the model, or "pull": it is being pulled apart
        self.part = None  # the part that is held; None while holding: the whole model
        self.fine = self.exact = False  # precision, see above
        self.alone = None  # the one part that is shown, or zoomed into, or None: all of them alike
        self.before_zoom = None  # the model's pose before it was zoomed into, or None: it is not
        self._turning = None  # (axis, degrees still to go, degrees a second) while it turns as it was told
        self.stepped = 0  # degrees this exact hold has turned it
        self._axis = None  # the axis it turns about, once that is clear
        self._held = {}  # the pinched hands, as they were last seen
        self._taken = None  # (the held thing's pose, the point it turns about, the hands) when this hold began
        self._since = 0.0  # when it was taken
        self._beside = None  # the second hand's _Beside, or None
        self._sliding = set()  # the held parts that are still on their way out of the whole model
        self.solid = False  # the model is one piece: no part can be taken
        self.ordered = False  # parts come off, and go back, only in an order that would work on a real one
        self.refused = None  # (the part, what must be in before it) when one was just let go at its place too early
        self.building = False  # a build is on: no pulling it all apart, and no quick way to put it together
        self.hidden = set()  # parts that are not shown, and cannot be taken
        self.rpm = 0.0  # how fast the engine is to run by itself
        self.speed = 0.0  # degrees of crank a second now
        self._lost = False  # on the last picture a holding hand was out of sight, or the two were together
        self._spin = np.zeros(3)  # degrees a second about each axis
        self._poses = deque()  # (time, pose) while held: WORKSHOP_LET_GO_S of them
        self._pulled = None  # (the pulling hands, how far apart the model and they were) when this pull began
        # What is on its way somewhere by itself: a part's name, None for the model, "apart" for how far it is
        # pulled apart -> (since, how long, from, to).
        self._glides = {}
        self._undo = deque(maxlen=_UNDO)  # (pose, apart, the moved parts) before each thing done
        self._pinches = {}  # track -> (when it closed, where, where it was last)
        self._last_tap = -math.inf

    def matrices(self):
        """The 4x4 that places each part that is shown in the scene, {name: matrix}."""
        placed = {name: at for name, at in self.assembly.matrix(self.pose).items() if name not in self.hidden}
        return placed if self.alone is None or self.before_zoom else {self.alone: placed[self.alone]}

    def empty_place(self):
        """{name: 4x4} of where the held parts belong; empty when none is held."""
        return {part: self.assembly.place_matrix(self.pose, part) for part in self.held_parts()
                if part in self.assembly.moved}

    def held_parts(self):
        second = None if self._beside is None or self._beside.doing == "stuck" else self._beside.part
        return [part for part in (self.part, second) if part is not None]

    def part_of(self, track):
        """The part this holding hand has, or None: the whole model, or nothing."""
        if self._beside is not None and self._beside.track == track:
            return None if self._beside.doing == "stuck" else self._beside.part
        return self.part

    @property
    def stuck(self):
        """(the part a hand is trying to take, what must come off first), or None."""
        if self._beside is None or self._beside.doing != "stuck":
            return None
        return self._beside.part, self.assembly.way_to(self._beside.part)[0]

    @property
    def second(self):
        """The hand that has a part of its own beside the other's hold, or None."""
        return None if self._beside is None else self._beside.track

    @property
    def cranking(self):
        """Whether a hand is turning the engine."""
        return self._beside is not None and self._beside.doing == "turn"

    @property
    def settled(self):
        """Nothing is held or on its way anywhere."""
        return not self._held and not self._glides and not self._spin.any() and self._turning is None

    def precise(self, fine=False, exact=False):
        """From here on. What is held stays where it is and goes on from there."""
        self.fine, self.exact = fine, exact
        if self.mode == "hold":
            self._take(self._held)
        if self._beside is not None:
            self._beside.lost = True  # its hold begins again with the next picture

    def under_hand(self, hands):
        """The part that is held or a hand is on, even while the engine is together, or None."""
        if self.held_parts():
            return self.held_parts()[-1]
        found = (self._any_part_at(hand.point) for hand in hands.values())
        return next((part for part in found if part is not None), None)

    def fits(self, part):
        """Whether a held part would go back into its place if let go now."""
        return self.at_home(part) and not self._too_early(part)

    def _too_early(self, part):
        """What must be in before this part can go back, in real order."""
        return self.assembly.missing(part) if self.ordered and self.assembly.apart < WORKSHOP_PARTS_APART else []

    def at_home(self, part):
        """Whether a part that is out is near its place, or over the way it came out."""
        moved = self.assembly.moved.get(part)
        if moved is None:
            return False
        size = self.pose.scale * self.assembly.place(part).scale
        if float(np.linalg.norm(moved.position)) * size <= WORKSHOP_SEAT_CM:
            return True
        if (part in self._sliding or self.assembly.parts[part].off is None
                or self.assembly.apart >= WORKSHOP_PARTS_APART):
            return False
        along, aside, clear = self._along(part, moved)
        return 0 <= along <= clear and aside * size <= WORKSHOP_SEAT_CM

    def touches(self, point, margin=WORKSHOP_TOUCH_CM):
        """Whether a hand at `point` is over the model as the viewer sees it, or `margin` beside, at any depth."""
        if self.alone is not None:
            return self.assembly.touches(self.eye, self.pose, self.alone, point, margin)
        return under(self.eye, self.pose, self.assembly.reach(), point, margin) is not None

    def part_at(self, point):
        """The part a pinch at `point` would take, or None: the whole model, or nothing. While the model is not
        pulled apart that is one lying beside it; another hand must hold the model to take more out of it."""
        if self.mode == "hold" and len(self._held) == 1 and self._beside is None or (
                self.assembly.apart >= WORKSHOP_PARTS_APART):
            return self._any_part_at(point)
        return self._any_part_at(point, self.assembly.moved)

    def _any_part_at(self, point, among=None):
        if self.alone is not None or self.solid:
            return None
        among = (self.assembly.parts if among is None else among).keys() - self.hidden
        if self.ordered and self.assembly.apart < WORKSHOP_PARTS_APART:
            among = {part for part in among if part in self.assembly.moved or not self.assembly.in_the_way(part)}
        return self.assembly.part_at(self.eye, self.pose, point, among)

    def stuck_at(self, point):
        """The part at `point` when none there can come off yet, or None."""
        if self.alone is not None or self.solid or not self.ordered or self._any_part_at(point) is not None:
            return None
        return self.assembly.part_at(self.eye, self.pose, point, self.assembly.parts.keys() - self.hidden)

    def reset(self, now):
        self._remember()
        self.alone = self.before_zoom = None
        self.hidden = set()
        self.run(0)
        self._go(now, WORKSHOP_RESET_S, (HOME, 0.0, {}))

    def tapped(self, now):
        """Two quick pinches in place."""
        self.reset(now)

    def out(self):
        """The parts that are not in their places."""
        return set(self.assembly.moved)

    def says(self, part, pinched):
        """The words beside a hand that is on a part, or has it."""
        if pinched and self.fits(part):
            return f"{part}: let go to put it back"
        if pinched and self.cranking and self.held_parts()[-1] == part:
            return f"{part}: turning the engine"
        if self.assembly.parts[part].now and part not in self.assembly.moved:
            return f"{part}: {self.assembly.parts[part].now(self.assembly.crank)[0]}"
        return part

    def turn_by(self, axis, degrees):
        """Turns it by itself about an axis of the scene; degrees None: slowly, until `stop`."""
        self._remember()
        speed = WORKSHOP_KEEP_DEG_S if degrees is None else WORKSHOP_TURN_DEG_S
        self._spin = np.zeros(3)
        self._turning = np.array(axis, float), math.inf if degrees is None else degrees, speed

    def stop(self):
        self._turning, self._spin = None, np.zeros(3)
        self.run(0)

    def face(self, now, side):
        """Turns the model so that its front, top or bottom is towards him."""
        self._remember()
        self._turning, self._spin = None, np.zeros(3)
        self._glides[None] = now, WORKSHOP_RESET_S, self.pose, Pose(self.pose.position, _FACING[side], self.pose.scale)

    def turn_to(self, now, name):
        """Turns the model about the upright until a part is on the side towards him. One over its middle stays."""
        self._remember()
        self._turning, self._spin = None, np.zeros(3)
        across, _, out = self.pose.turn.apply(self.assembly.pose(name).position)
        if math.hypot(across, out) > 0.5:
            turn = Rotation.from_rotvec((0.0, -math.atan2(across, out), 0.0)) * self.pose.turn
            self._glides[None] = now, WORKSHOP_RESET_S, self.pose, Pose(self.pose.position, turn, self.pose.scale)

    def resize(self, now, times):
        """Makes the model so many times as large, as far as it goes."""
        self._remember()
        scale = float(np.clip(self.pose.scale * times, *WORKSHOP_SCALE))
        self._glides[None] = now, WORKSHOP_SETTLE_S, self.pose, Pose(self.pose.position, self.pose.turn, scale)

    def take_off(self, now, names):
        """Parts come off by themselves, one after another, each to where it lies beside the others when the model
        is pulled apart. In real order what is in the way goes first. The parts that went, in order."""
        steps = []
        for name in names:
            steps += [part for part in (self.assembly.way_to(name) if self.ordered else [name])
                      if part not in steps and part not in self.assembly.moved]
        self._remember()
        for i, name in enumerate(steps):
            place = self.assembly.place(name)
            out = np.multiply(self.assembly.parts[name].out, 1 - WORKSHOP_APART_SHRINK)
            away = Pose(place.turn.inv().apply(out), IN_PLACE.turn, 1.0)
            self._glides[name] = now + i * WORKSHOP_ONE_BY_ONE_S, WORKSHOP_RESET_S, IN_PLACE, away
        return steps

    def put_back(self, now, names):
        """Parts go back by themselves. In real order what must be in before them goes first. Those that went."""
        steps = []

        def visit(name):
            for other in self.assembly.missing(name) if self.ordered else []:
                if other not in steps:
                    visit(other)
            if name in self.assembly.moved and name not in steps:
                steps.append(name)
        for name in names:
            visit(name)
        self._remember()
        for i, name in enumerate(steps):
            since = now + i * WORKSHOP_ONE_BY_ONE_S
            self._glides[name] = since, WORKSHOP_RESET_S, self.assembly.moved[name], IN_PLACE
        return steps

    def zoom(self, now, name):
        """Brings a part to the middle, large. The others stay where they belong about it."""
        part = self.assembly.pose(name)
        size = float(self.assembly.half(name).max()) * part.scale
        scale = min(WORKSHOP_ZOOM_CM / size, WORKSHOP_SCALE[1])
        self._remember()
        self.before_zoom = self.before_zoom or self.pose
        self.alone = name
        self._turning, self._spin = None, np.zeros(3)
        to = Pose(-scale * self.pose.turn.apply(part.position), self.pose.turn, scale)
        self._glides[None] = now, WORKSHOP_APART_S, self.pose, to

    def show_all(self, now):
        """Every part again, and back from a zoom, turned as it is now."""
        if self.before_zoom is not None:
            self._turning = None
            self._glides[None] = now, WORKSHOP_APART_S, self.pose, self._unzoomed()
        self.alone = self.before_zoom = None
        self.hidden = set()

    def _unzoomed(self):
        if self.before_zoom is None:
            return self.pose
        return Pose(self.before_zoom.position, self.pose.turn, self.before_zoom.scale)

    def straighten(self, now):
        """Turns the model square to the screen, the nearest way."""
        self._remember()
        square = min(Rotation.create_group("O"), key=lambda turn: (self.pose.turn * turn.inv()).magnitude())
        self._spin = np.zeros(3)
        self._turning = None
        self._glides[None] = now, WORKSHOP_RESET_S, self.pose, Pose(self.pose.position, square, self.pose.scale)

    def pull(self, now):
        """Pulls it all the way apart by itself, or puts it together."""
        self.apart(now, self.assembly.apart < 0.5)

    def apart(self, now, wanted):
        self._remember()
        self._go(now, WORKSHOP_APART_S, (self._unzoomed(), float(wanted), {}))
        self.alone = self.before_zoom = None

    def undo(self, now):
        """Back to before the last thing done, if nothing is held."""
        if self.before_zoom is not None and not self._held:
            self.alone = self.before_zoom = None
        while self._undo and not self._held:
            before = self._undo.pop()
            if not _alike(before, self._state()):
                self._go(now, WORKSHOP_RESET_S, before)
                return

    def _state(self):
        return self.pose, self.assembly.apart, dict(self.assembly.moved)

    def _remember(self):
        self._undo.append(self._state())

    def _go(self, now, seconds, state):
        pose, apart, moved = state
        self._turning, self._spin = None, np.zeros(3)
        self._glides = {None: (now, seconds, self.pose, pose), "apart": (now, seconds, self.assembly.apart, apart)}
        for name in self.assembly.moved.keys() | moved.keys():
            self._glides[name] = (now, seconds, self.assembly.moved.get(name, IN_PLACE), moved.get(name, IN_PLACE))

    def fly(self, flights):
        """Sends parts somewhere by themselves: {name: (from when, for how long, from, to)}, seen from their places."""
        self._glides.update(flights)
        self._undo.clear()  # nothing before this is to come back

    def hands(self, now, dt, hands):
        """One picture's hands, {track: Hand}, `dt` seconds after the last."""
        held = {name: hand for name, hand in hands.items() if hand.pinched}
        pulling = {name: hand for name, hand in hands.items() if hand.pulling and not held and self.alone is None
                   and not self.building}
        if self._pulled is not None or pulling:
            self._pull_by(now, pulling)
        taps = dict(held)
        second = self._second_hand(now, held)
        self._first_moves(now, dt, held)
        if second is not None:  # after the model it may be a part of
            self._second_moves(now, dt, second)
        self._taps(now, taps)

    def _first_moves(self, now, dt, held):
        """The hands that hold the model, or one thing together."""
        if held.keys() != self._held.keys():
            self._change(now, held)
        elif held and (not all(hand.seen for hand in held.values()) or _together(held)):
            self._lost = True
            return
        elif held and self._lost:
            self._take(held)
        elif self.mode == "hold":
            pose = self._exactly(held) if self.exact else _carried(*self._taken, held, self._share())
            self._follow(now, self.part, pose, self._poses)
        elif self.mode == "spin":
            self._turn_by(dt, *held.values(), *self._held.values())
        self._held = held

    def advance(self, now, dt):
        """Time passing between pictures: things glide where they were sent, the model spins down, the engine runs."""
        if not self.cranking and (self.rpm or self.speed):
            self.speed += (self.rpm * 6 - self.speed) * (1 - math.exp(-dt / ENGINE_EASE_S))
            if not self.rpm and abs(self.speed) < 2.0:
                self.speed = 0.0
            self.assembly.turn_crank(self.speed * dt)
        for what, (since, seconds, start, end) in list(self._glides.items()):
            done = min(max((now - since) / seconds, 0.0), 1.0)
            at = _on_the_way(start, end, done * done * (3 - 2 * done))
            if what is None:
                self.pose = at
            elif what == "apart":
                self.assembly.apart = at
            else:
                self.assembly.put(what, at)
            if done >= 1.0:
                del self._glides[what]
                if end is IN_PLACE:
                    self.assembly.put(what, None)
        if self._turning is not None and None not in self._glides:
            axis, left, speed = self._turning
            step = min(left, speed * dt)
            self.pose = _about(self.pose, self._middle(self.pose), Rotation.from_rotvec(axis * step, degrees=True))
            self._turning = (axis, left - step, speed) if left > step else None
        if None not in self._glides and not self._held and self._spin.any():
            self.pose = _about(self.pose, self._middle(self.pose), Rotation.from_rotvec(self._spin * dt, degrees=True))
            self._spin = self._spin * math.exp(-dt / WORKSHOP_SPIN_S)
            if np.linalg.norm(self._spin) < 2.0:
                self._spin = np.zeros(3)

    def _exactly(self, held):
        """Where an exact hold has the model: in place, turned by whole steps about the axis the hand chose."""
        start, _, then = self._taken
        turn, _, _ = _moved(then, held)
        if self._axis is None:
            about = turn.as_rotvec(degrees=True)
            most = int(np.argmax(np.abs(about)))
            if abs(about[most]) < WORKSHOP_LOCK_DEG:
                return start
            self._axis = np.eye(3)[most]
        turned = math.degrees(_twist(turn, self._axis))
        if abs(turned - self.stepped) > WORKSHOP_STEP_PAST * WORKSHOP_STEP_DEG:
            self.stepped = round(turned / WORKSHOP_STEP_DEG) * WORKSHOP_STEP_DEG
        return _about(start, self._middle(start), Rotation.from_rotvec(self._axis * self.stepped, degrees=True))

    def _middle(self, pose):
        """What a thing at `pose` turns about: its middle, or that of the one part shown."""
        return pose.position if self.alone is None else pose.of(self.assembly.pose(self.alone)).position

    def _second_hand(self, now, held):
        """Takes the hand with a part of its own out of `held`: {its track: Hand}, or None when there is none."""
        mine = self._beside
        if mine is None:
            other = held.keys() - self._held.keys()
            if (self.mode != "hold" or self.exact or len(self._held) != 1 or len(held) != 2 or len(other) != 1
                    or now - self._since <= WORKSHOP_BOTH_S):
                return None
            (track,) = other
            part = self._any_part_at(held[track].point)
            if part is None and (stuck := self.stuck_at(held[track].point)) is not None:
                self._beside = _Beside(track, stuck, now, "stuck")
                return {track: held.pop(track)}
            if part is None or part == self.part:
                return None
            self._remember()
            self._glides.pop(part, None)
            self.run(0)
            self.speed = 0.0
            wheel = self.assembly.parts[part].cranks and self._on_its_way(part)
            mine = self._beside = _Beside(track, part, now, "undecided" if wheel else "hold")
        elif mine.track not in held:
            if mine.doing == "hold":
                self._release(now, mine.part, mine.poses)
            elif mine.doing != "stuck" and abs(self.speed) < WORKSHOP_THROW_DEG_S:
                self.speed = 0.0
            self._beside = None
            return None
        elif mine.doing not in ("turn", "stuck") and self._held and not held.keys() & self._held.keys():
            self._let_go(now)  # the first hand let go: this one goes on as the only one
            self.part, self._since, self._beside = mine.part, mine.since, None
            self._held, self._lost = dict(held), True  # its hold begins again from where the part is
            return None
        return {mine.track: held.pop(mine.track)}

    def _second_moves(self, now, dt, held):
        mine, (hand,) = self._beside, held.values()
        if mine.doing == "stuck":
            return
        if not hand.seen:
            mine.lost = True
            return
        at = self._in_model(hand.point)
        if mine.lost:
            mine.lost, mine.at = False, at
            if mine.doing == "hold":
                mine.taken = self._grip(held, mine.part)
                mine.poses.clear()
            else:
                mine.wheel = self._wheel(mine.part, hand.point)
        elif mine.doing == "hold":
            self._follow(now, mine.part, _carried(*mine.taken, held, self._share()), mine.poses)
        elif mine.doing == "turn":
            self._crank_by(dt, mine, hand.point)
        elif np.linalg.norm(at - mine.at) >= WORKSHOP_DECIDE_CM:
            along = abs((at - mine.at)[0])  # a wheel's axle lies along x
            mine.doing = "hold" if along > np.linalg.norm((at - mine.at)[1:]) else "turn"
            mine.lost = True  # from here, so that it does not jump

    def _in_model(self, point):
        return self.pose.turn.inv().apply(point - self.pose.position) / self.pose.scale

    def _wheel(self, name, point):
        """(the way to the viewer, where the hand is seen on the wheel, from its middle, its radius), in the model."""
        wheel = self.assembly.pose(name)
        eye, at = self._in_model(self.eye), self._in_model(point)
        toward = (eye - wheel.position) / np.linalg.norm(eye - wheel.position)
        # A hand can take it from any depth: what counts is the place on the wheel it is seen over.
        share = (eye - wheel.position) @ toward / ((eye - at) @ toward)
        radius = float(self.assembly.half(name).max()) * wheel.scale
        return toward, (eye + (at - eye) * share - wheel.position), radius

    def _crank_by(self, dt, mine, point):
        """A hand on a wheel turns the engine: round its face, or rolling the side that is towards the viewer."""
        (_, before, _), (toward, after, radius) = mine.wheel, self._wheel(mine.part, point)
        mine.wheel = toward, after, radius
        before, after = before[1:], after[1:]  # y and z: its axle lies along x
        if abs(toward[0]) > WORKSHOP_ROUND:
            turned = math.atan2(before[0] * after[1] - before[1] * after[0], float(before @ after))
            if min(np.linalg.norm(before), np.linalg.norm(after)) < radius * _HUB:
                turned = 0.0  # over the axle a hair's breadth is half a turn
        else:
            near = np.array((-toward[2], toward[1])) / np.linalg.norm(toward[1:])  # the way its near side goes
            turned = float(near @ (after - before)) / radius
        step = math.degrees(turned) * self.assembly.parts[mine.part].cranks * self._share()
        self.assembly.turn_crank(step)
        share = min(dt / _THROW_OVER_S, 1.0)
        self.speed += share * (step / max(dt, 1e-3) - self.speed)

    def run(self, rpm):
        """Runs the engine by itself from here on; 0: it dies away."""
        least, most = ENGINE_RPM_LIMITS
        self.rpm = float(np.clip(rpm, least, most)) if rpm else 0.0

    def _on_its_way(self, part):
        """Whether a part is in its place, or on the way it slides off the whole model."""
        off = self.assembly.parts[part].off
        if off is None or self.assembly.apart >= WORKSHOP_PARTS_APART:
            return False
        own = self.assembly.moved.get(part, IN_PLACE)
        along, aside, clear = self._along(part, own)
        return aside < 0.2 and -0.2 < along <= clear and own.turn.magnitude() < math.radians(3)

    def _along(self, part, own):
        """(how far a part is along the way it slides off, how far beside that way, how far until it is clear)."""
        off = self.assembly.place(part).turn.inv().apply(self.assembly.parts[part].off)
        clear = float(np.linalg.norm(off))
        along = float(own.position @ off) / clear
        return along, float(np.linalg.norm(own.position - off * along / clear)), clear

    def _slid(self, part, own):
        """Where a part taken out of the whole model is: on its way until it is clear, then more and more as held."""
        if part not in self._sliding:
            return own
        along, _, clear = self._along(part, own)
        free = float(np.clip((along - clear) / WORKSHOP_CLEAR_CM, 0.0, 1.0))
        if free == 1.0:
            self._sliding.discard(part)
            return own
        way = self.assembly.place(part).turn.inv().apply(self.assembly.parts[part].off) * max(along, 0.0) / clear
        return Pose(way + (own.position - way) * free, Rotation.from_rotvec(own.turn.as_rotvec() * free),
                    own.scale ** free)

    def _share(self):
        return WORKSHOP_FINE if self.fine else 1

    def _follow(self, now, part, pose, poses):
        """What is held goes to `pose`. `poses` remembers the last WORKSHOP_LET_GO_S of it."""
        if part is None:
            self.pose = pose
        else:
            pose = self._slid(part, self._own(pose, part))
            self.assembly.put(part, pose)
        poses.append((now, pose))  # a part's as seen from its place: the model may be moving
        while now - poses[0][0] > WORKSHOP_LET_GO_S + 1e-6:
            poses.popleft()

    def _thing(self, part):
        """Where a part, or None: the model, is in the scene."""
        return self.pose if part is None else self.pose.of(self.assembly.pose(part))

    def _own(self, pose, part):
        """A pose of what is held as it is kept: a part's is seen from its place."""
        return pose if part is None else pose.seen_from(self.pose).seen_from(self.assembly.place(part))

    def _change(self, now, held):
        """Other hands are pinched than on the last picture."""
        if not held:
            if self.mode == "hold":
                self._let_go(now)
            elif np.linalg.norm(self._spin) < WORKSHOP_THROW_DEG_S:
                self._spin = np.zeros(3)
            self.mode, self.part, self._lost = "idle", None, False
            return
        if self.mode != "hold":
            self._remember()
            self._since = now
            self.part = None if len(held) == 2 else self.part_at(*(hand.point for hand in held.values()))
        elif self.part is not None and len(held) == 2 and now - self._since <= WORKSHOP_BOTH_S:
            _, _, moved = self._undo[-1]
            self.assembly.moved, self.part = dict(moved), None
        if (len(held) == 2 or self.mode == "hold" or self.part is not None
                or any(self.touches(hand.point, WORKSHOP_NEAR_CM) for hand in held.values())):
            self.mode = "hold"
        else:
            self.mode = "spin"
        self._take(held)

    def _let_go(self, now):
        self._release(now, self.part, self._poses)

    def _release(self, now, part, poses):
        """It stays as it was held just before the fingers opened. A part by its own place goes into it."""
        if poses:
            (_, then), (_, at) = poses[0], poses[-1]
            home = self.fits(part) if part is not None else False
            if part is not None and not home and self.at_home(part):
                self.refused = part, self._too_early(part)[0]
            far = home and np.linalg.norm(at.position) > WORKSHOP_SEAT_CM
            self._glides[part] = now, WORKSHOP_RESET_S if far else WORKSHOP_SETTLE_S, at, IN_PLACE if home else then

    def _grip(self, held, part):
        """(where the thing is, the point it turns about, the hands): what a hold by these hands goes by."""
        if part is not None:
            (self._sliding.add if self._on_its_way(part) else self._sliding.discard)(part)
        grip = sum(hand.point for hand in held.values()) / len(held)
        thing = self._thing(part)
        # It turns about the place on it under the hand, as deep as the model is, since a hand can take it
        # from any depth. Taken from beside it, about its middle. About the hand, it would swing away.
        pivot = self._middle(thing)
        if self.touches(grip) if part is None else self.assembly.touches(self.eye, self.pose, part, grip):
            pivot = self.eye + (grip - self.eye) * (pivot[2] - self.eye[2]) / (grip[2] - self.eye[2])
        return thing, pivot, held

    def _take(self, held):
        self._taken, self._lost = self._grip(held, self.part), _together(held)
        self.stepped, self._axis = 0, None
        self._turning, self._spin = None, np.zeros(3)
        self._glides.pop(self.part, None)
        self._poses = deque()

    def _pull_by(self, now, hands):
        """Thumb and middle finger: up and down with one hand, away and together with two."""
        if not hands:
            self._pulled, self.mode = None, "idle"
            if self.assembly.apart <= WORKSHOP_TOGETHER:  # together, with every part in its place
                self._go(now, WORKSHOP_SETTLE_S, (self.pose, 0.0, {}))
            return
        if not all(hand.seen for hand in hands.values()):
            self._pulled = {}, 0.0, 0.0  # it starts again from here when they are back
            return
        points = [hand.point for hand in hands.values()]
        at = points[0][1] if len(points) == 1 else float(np.linalg.norm(points[1] - points[0]))
        if self._pulled is None:
            self._remember()
            self._glides.pop("apart", None)
            self._spin = np.zeros(3)
        if self._pulled is None or self._pulled[0] != hands.keys():
            self._pulled = set(hands), self.assembly.apart, at
        _, apart, start = self._pulled
        self.assembly.apart = float(np.clip(apart + (at - start) / WORKSHOP_APART_CM, 0.0, 1.0))
        self.mode = "pull"

    def _turn_by(self, dt, hand, before):
        right, up, _ = (hand.point - before.point) * WORKSHOP_TURN_DEG / WORKSHOP_REACH
        step = np.array((-up, right, 0.0))  # about x and y: the near side follows the hand
        self.pose = _about(self.pose, self._middle(self.pose), Rotation.from_rotvec(step, degrees=True))
        share = min(dt / _THROW_OVER_S, 1.0)
        spin = self._spin + share * (step / max(dt, 1e-3) - self._spin)
        self._spin = spin * min(1.0, WORKSHOP_MAX_SPIN_DEG_S / max(float(np.linalg.norm(spin)), 1e-9))

    def _taps(self, now, held):
        for name in self._pinches.keys() - held.keys():
            since, start, last = self._pinches.pop(name)
            if now - since > WORKSHOP_TAP_S or np.linalg.norm(last - start) > WORKSHOP_TAP_CM:
                continue
            if now - self._last_tap <= WORKSHOP_TAP_PAIR_S and not self.building:
                self.tapped(now)
                self._last_tap = -math.inf
            else:
                self._last_tap = now
        for name, hand in held.items():
            since, start, _ = self._pinches.get(name, (now, hand.point, None))
            self._pinches[name] = since, start, hand.point


def _on_the_way(start, end, share):
    if not isinstance(start, Pose):
        return start + (end - start) * share
    return Pose(start.position + (end.position - start.position) * share,
                Slerp((0, 1), Rotation.concatenate((start.turn, end.turn)))(share),
                start.scale * (end.scale / start.scale) ** share)


def _alike(a, b):
    """Whether two states differ by no more than a hand's tremble."""
    (pose, apart, moved), (other, other_apart, others) = a, b
    pairs = [(pose, other), *((moved.get(n, IN_PLACE), others.get(n, IN_PLACE)) for n in moved.keys() | others.keys())]
    return abs(apart - other_apart) < 0.02 and all(
        np.linalg.norm(p.position - q.position) < 0.5 and (p.turn * q.turn.inv()).magnitude() < math.radians(4)
        and abs(p.scale / q.scale - 1) < 0.03 for p, q in pairs)


def _together(held):
    points = [hand.point for hand in held.values()]
    return len(points) == 2 and np.linalg.norm(points[1] - points[0]) < WORKSHOP_MIN_SPAN_CM


def _about(pose, pivot, turn):
    return Pose(pivot + turn.apply(pose.position - pivot), turn * pose.turn, pose.scale)


def _moved(then, now):
    """(turn, growth, move) of the hands from `then` to `now`."""
    names = sorted(then)
    was, at = [then[name].point for name in names], [now[name].point for name in names]
    turns = [now[name].turn * then[name].turn.inv() if now[name].turn is not None and then[name].turn is not None
             else Rotation.identity() for name in names]
    if len(names) == 1:
        turn, grown = turns[0], 1.0
        if then[names[0]].arm is not None and now[names[0]].arm is not None:
            was, at = [then[names[0]].arm], [now[names[0]].arm]
    else:
        turn, grown = _between(was[1] - was[0], at[1] - at[0], turns)
    return turn, grown, (sum(at) - sum(was)) / len(at)


def _carried(pose, pivot, then, now, share=1):
    """Where a model at `pose` when the hands were `then` is with them as they are `now`, `share` of the way."""
    turn, grown, moved = _moved(then, now)
    if share != 1:
        turn, grown, moved = Rotation.from_rotvec(turn.as_rotvec() * share), grown ** share, moved * share
    least, most = WORKSHOP_SCALE
    scale = float(np.clip(pose.scale * grown, min(least, pose.scale), max(most, pose.scale)))
    # The point of the model that was taken stays in the hand, or midway between the two.
    position = pivot + moved + turn.apply(pose.position - pivot) * (scale / pose.scale)
    bounds = np.array(WORKSHOP_BOUNDS_CM) * (max(scale, 1.0), max(scale, 1.0), 1.0)
    bounds = np.maximum(bounds, np.abs(pose.position))  # zoomed into a part, the rest may lie further out
    return Pose(np.clip(position, -bounds, bounds), turn * pose.turn, scale)


def _twist(turn, axis):
    """How far a turn goes about `axis`, in radians from -pi to pi."""
    x, y, z, w = turn.as_quat()
    return (2 * math.atan2(float(np.array((x, y, z)) @ axis), w) + math.pi) % (2 * math.pi) - math.pi


def _between(before, after, turns):
    """(turn, growth) of the line between two hands, and the twist about it that both hands made."""
    spans = float(np.linalg.norm(before)), float(np.linalg.norm(after))
    axis = np.cross(before, after)
    sine = float(np.linalg.norm(axis))
    swing = Rotation.from_rotvec(axis / sine * math.atan2(sine, float(before @ after))) if sine > 1e-9 \
        else Rotation.identity()
    # The line cannot show a twist about itself. The palms can: only as far as both made it.
    line = before / spans[0]
    twists = [_twist(swing.inv() * turn, line) for turn in turns]
    both = math.copysign(min(map(abs, twists)), twists[0]) if twists[0] * twists[1] > 0 else 0.0
    return swing * Rotation.from_rotvec(line * both), spans[1] / spans[0]
