"""The floor of the electronics bench: the circuit rides on a robot, in a room where hands can move things.

A pinch takes the robot, the ball or a box; a turn of the wrist turns it. Boxes come from the pile beside the room, and
go back there when they are let go outside the walls. How it all moves is robot_body.py's; this is where it is seen.
"""

import math
from collections import deque
from dataclasses import dataclass, replace
from functools import lru_cache

import cv2
import numpy as np
from scipy.spatial.transform import Rotation

from gesture_control.assembly import Pose
from gesture_control.circuit_parts import MAT, MM, shape
from gesture_control.config import FLOOR_FOLLOW_S, FLOOR_TAKE_CM
from gesture_control.robot_body import (
    BALL, BOX, BOXES, CASTER, CASTER_Y, DECK, DECK_Y, EYES, ROOM, TRACK, WALL, WALL_HIGH, WHEEL, WHEEL_WIDE, Body,
)
from gesture_control.solids import Part, box, join, lathe, rod, slab
from gesture_control.table_view import TableView

_M = 1000 * MM  # what a metre is on the bench
FACING = Pose(np.array((-1.7, -5.3, -4.0)), Rotation.from_euler("x", -38, degrees=True), 0.058)
_RIDING = 0.235, -60.0, (0.0, -7.5, -6.0)  # following it: the size, how far it is tilted back, where it is on the glass
_PILE = 0.98, -0.30  # where the boxes lie that are not in the room
_TRAIL, _TRAIL_M = 400, 0.015  # how many places of its way are shown, and how far one is from the next
_ORANGE, _WHITE, _BLACK, _YELLOW = (0.88, 0.40, 0.08), (0.90, 0.90, 0.88), (0.09, 0.09, 0.10), (0.93, 0.74, 0.08)
MAZE = ((-0.40, -0.45, 0), (-0.40, -0.35, 0), (-0.40, -0.25, 0), (-0.40, -0.15, 0), (0.00, 0.45, 0), (0.00, 0.35, 0),
        (0.00, 0.25, 0), (0.00, 0.15, 0), (0.42, -0.45, 0), (0.42, -0.35, 0), (0.42, -0.25, 0), (0.42, -0.15, 0))
# Where what stays on the mat is on the robot, as the breadboard there has it: x, y, quarter turns. Its ends follow it.
_CARRIED = {"battery": ((0.0, -62.0, 1),), "aa pack": ((0.0, -20.0, 1),), "servo": ((45.0, 47.0, 0), (-45.0, 47.0, 0))}
_BOARD_Y = DECK_Y + 0.005  # the middle of the breadboard, ahead of the axle


@dataclass
class _Hand:
    what: str  # "robot", "ball", or "box 3"
    offset: np.ndarray  # from the hand on the floor to its middle
    turn: object  # the palm's turn then, or None
    degrees: float  # the way it lay


def _tinted(name, *pieces):
    """One part of solids with a colour and a metal of their own: (solid, colour, metal)."""
    tints = np.vstack([np.tile((*colour, metal), (len(solid[0]), 1)) for solid, colour, metal in pieces])
    return Part(name, *join(*(solid for solid, _, _ in pieces)), pieces[0][1], tints=tints)


def _floor():
    """Pale boards, with the walls' foot on them and a mark where it starts."""
    wide, high, fine = 1600.0, 1400.0, 1.6
    w, h = round(wide * fine), round(high * fine)
    grain = np.random.default_rng(5)
    long = cv2.resize(grain.normal(0, 1, (h // 4, 16)).astype("f4"), (w, h), interpolation=cv2.INTER_CUBIC)
    face = np.array((206, 198, 186), "f4") * (1 + 0.022 * long)[:, :, None]
    for y in range(0, h, round(0.09 * _M * fine)):
        face[y:y + 2] *= 0.86
    face = np.ascontiguousarray(np.clip(face, 0, 255).astype(np.uint8))

    def at(x, y):
        return round((x * _M + wide / 2) * fine), round((high / 2 - y * _M) * fine)

    for i in range(-8, 9):  # every ten centimetres
        cv2.line(face, at(i / 10, -0.5), at(i / 10, 0.5), (190, 182, 170), 1, cv2.LINE_AA)
    for i in range(-4, 5):
        cv2.line(face, at(-0.85, i / 10), at(0.85, i / 10), (190, 182, 170), 1, cv2.LINE_AA)
    (left, low), (right, top) = at(-0.73, -0.38), at(-0.51, -0.12)
    cv2.rectangle(face, (left, top), (right, low), (70, 130, 170), 3, cv2.LINE_AA)
    return Part("floor", *box((wide, high, 1.0), (0, 0, -0.5)), (0.8, 0.77, 0.72), metal=0.0, printed=face)


def _walls():
    wide, long = (size * _M for size in ROOM)
    thick, high = WALL * _M, WALL_HIGH * _M
    sides = [box((wide + 2 * thick, thick, high), (0, way * (long + thick) / 2, high / 2)) for way in (-1, 1)]
    sides += [box((thick, long, high), (way * (wide + thick) / 2, 0, high / 2)) for way in (-1, 1)]
    return Part("walls", *join(*sides), (0.80, 0.82, 0.84), metal=0.0)


def _crate(name):
    """A cardboard box with tape over it."""
    side = BOX * _M
    return _tinted(name, (slab((side, side, side), (0, 0, 0), 0.8), (0.72, 0.52, 0.32), 0.0),
                   (box((side * 0.16, side + 0.1, side + 0.1), (0, 0, 0)), (0.82, 0.70, 0.50), 0.0))


def _wheel(name, way):
    radius, wide = WHEEL * _M, WHEEL_WIDE * _M
    spokes = [slab((wide * 0.5, radius * 1.5, radius * 0.26), (0, 0, 0), 0.2)]
    turned = []
    for angle in (0, 60, 120):
        v, t = spokes[0]
        turned.append((Rotation.from_euler("x", angle, degrees=True).apply(v), t))
    return _tinted(name, (rod(radius, wide, "x", (0, 0, 0), 48), _BLACK, 0.0),
                   (rod(radius * 0.80, wide + 0.1, "x", (0, 0, 0), 40), (0.30, 0.30, 0.31), 0.0),
                   (join(*((v * (2.12, 1, 1), t) for v, t in turned)), _YELLOW, 0.0),
                   (rod(radius * 0.24, wide + 0.5, "x", (0, 0, 0), 24), _YELLOW, 0.0))


def _chassis():
    """The plate, the yellow gear motors under it, and the ball it leans on in front. From between its wheels."""
    (wide, long, up, thick), w = (size * _M for size in DECK), WHEEL * _M
    plate = slab((wide, long, thick), (0, DECK_Y * _M, up + thick / 2), 5.0)
    sides = [way * (TRACK / 2 - 0.028) * _M for way in (-1, 1)]
    gears = [slab((19 * MM, 64 * MM, 22 * MM), (x, -0.012 * _M, w), 0.6) for x in sides]
    cans = [rod(9.5 * MM, 24 * MM, "y", (x, -0.055 * _M, w), 24) for x in sides]
    posts = [rod(3 * MM, (0.050 - CASTER) * 1000 * MM, "z",
                 (x * _M, CASTER_Y * _M, (0.050 + CASTER) * _M / 2), 14) for x in (-0.012, 0.012)]
    return _tinted("chassis", (plate, (0.10, 0.11, 0.13), 0.2), (join(*gears), _YELLOW, 0.0),
                   (join(*cans), _WHITE, 0.6), (join(*posts), (0.78, 0.62, 0.30), 0.9),
                   (rod(CASTER * _M, 18 * MM, "x", (0, CASTER_Y * _M, CASTER * _M), 24), (0.8, 0.8, 0.8), 0.9))


@lru_cache(maxsize=1)
def floor_parts():
    ball = BALL * _M
    round_ = [(ball * math.sin(a), -ball * math.cos(a)) for a in np.linspace(0, math.pi, 25)]
    v, t = lathe([(max(r, 0.0), z) for r, z in round_], (0, 0, 0), 40)
    stripe = np.where(np.abs(v[:, [0]]) < ball * 0.28, np.array([(*_WHITE, 0.1)]), np.array([(*_ORANGE, 0.1)]))
    return (_floor(), _walls(), *(_crate(f"box {i}") for i in range(BOXES)), *(_crate(f"pile {i}") for i in range(3)),
            Part("ball", v, t, _ORANGE, tints=stripe), _chassis(), _wheel("wheel 0", -1), _wheel("wheel 1", 1))


class Floor:
    """`shop`: the CircuitShop whose circuit drives."""

    def __init__(self, shop):
        self.shop, self.body = shop, Body()
        self.pose, self.view = FACING, TableView(FACING)
        self.following, self._home = False, False  # whether the view goes with it, or is on its way back to the room
        self._hands = {}  # track -> _Hand
        self.trail = deque(maxlen=_TRAIL)

    # The circuit's side

    def motors(self):
        """The motors that turn its left and its right wheel."""
        return [name for name, device in self.shop.devices.items() if device.kind == "motor"][:2]

    def eyes(self):
        """{distance sensor: which of EYES it is}."""
        sensors = [name for name, device in self.shop.devices.items() if device.kind == "distance sensor"]
        return {name: i for i, name in enumerate(sensors[:len(EYES)])}

    def drive(self, amps, held, seconds):
        """Moves the robot on with these amps in its motors, {motor: amps}. {motor: how fast it turns then}."""
        motors = self.motors()
        both = [amps.get(name, 0.0) for name in motors] + [0.0] * (2 - len(motors))
        stopped = [name in held for name in motors] + [False] * (2 - len(motors))
        return dict(zip(motors, self.body.step(both, stopped, seconds)))

    def far(self, sensor):
        return self.body.sees(self.eyes()[sensor])[1] if sensor in self.eyes() else None

    # Where things are

    def robot(self):
        """Where the robot is, seen from here: a Pose of what is measured from between its wheels on the ground."""
        at, turn = self.body.place()
        return self.pose.of(Pose(at * _M, Rotation.from_matrix(turn), 1.0))

    def board(self):
        """Where the breadboard on it is."""
        up = (DECK[2] + DECK[3]) * _M - MAT
        return self.robot().of(Pose(np.array((0.0, _BOARD_Y * _M, up)), Rotation.identity(), 1.0))

    def mount(self, name):
        """Where what stays on the mat is on the robot, as 4x4 from the breadboard, or None: it is not carried."""
        base, _, number = name.rpartition(" ") if name[-1].isdigit() else (name, "", "1")
        at, number = np.eye(4), int(number) - 1
        if base == "motor" and number < 2:  # its wires come out of the gear motor
            way = -1 if number == 0 else 1
            at[:3, 3] = way * (TRACK / 2 - 0.028) * _M, (-0.060 - _BOARD_Y) * _M, -0.035 * _M
            return at
        if base == "distance sensor" and number < len(EYES):
            x, y, _, degrees = EYES[number]
            at[:3, :3] = Rotation.from_euler("z", degrees + 180, degrees=True).as_matrix()
            at[:3, 3] = x * _M, (y - 0.012 - _BOARD_Y) * _M, 2.0
            return at
        if number >= len(_CARRIED.get(base, ())):
            return None
        x, y, quarters = _CARRIED[base][number]
        at[:3, :3] = Rotation.from_euler("z", 90 * quarters, degrees=True).as_matrix()
        at[:3, 3] = x * MM, y * MM, 0.0 if base != "aa pack" else -0.0325 * _M
        return at

    def carried(self, name):
        """The parts that are drawn of what is on the bench, when it is on the robot."""
        if name not in self.shop.bodies:
            return shape(name)
        if self.mount(name) is None:
            return ()
        ends = tuple(f"{name}/{end}" for end in self.shop.devices[name].ends)  # of a motor the wires: it has wheels now
        return tuple(part for part in shape(name)
                     if self.shop.devices[name].kind != "motor" or part.name.startswith(ends))

    def matrices(self):
        """{what is drawn: 4x4} of the room and the robot."""
        pose, body = self.pose, self.body
        found = {"floor": pose.matrix(), "walls": pose.matrix()}
        for i, (x, y, degrees) in body.boxes.items():
            found[f"box {i}"] = self._at(x, y, BOX / 2, degrees)
        for i, (x, y, z, degrees) in enumerate(((0, 0, 0.5, 4), (0.005, 0.115, 0.5, -6), (0.0, 0.055, 1.5, 12))):
            if len(body.boxes) + i < BOXES:
                found[f"pile {i}"] = self._at(_PILE[0] + x, _PILE[1] + y, z * BOX, degrees)
        at, turn = body.ball()
        found["ball"] = pose.of(Pose(at * _M, Rotation.from_matrix(turn), 1.0)).matrix()
        robot = self.robot()
        found["chassis"] = robot.matrix()
        for i, round_ in enumerate(body.wheels()):
            place = np.array(((2 * i - 1) * TRACK / 2, 0.0, WHEEL)) * _M
            found[f"wheel {i}"] = robot.of(Pose(place, Rotation.from_euler("x", -round_), 1.0)).matrix()
        return found

    def _at(self, x, y, z, degrees):
        turn = Rotation.from_euler("z", degrees, degrees=True)
        return self.pose.of(Pose(np.array((x, y, z)) * _M, turn, 1.0)).matrix()

    def in_scene(self, at):
        """Where a place in the room, in metres, is in the scene."""
        return self.pose.position + self.pose.scale * self.pose.turn.apply(np.asarray(at) * _M)

    def beams(self):
        """(from where, to where, cm) of each distance sensor that has power, in metres in the room."""
        at, turn = self.body.place()
        found = []
        for name, eye in self.eyes().items():
            if self.shop.reading(name).volts > 4:
                hit, cm = self.body.sees(eye)
                found.append((at + turn @ EYES[eye][:3], hit, cm))
        return found

    # The hands

    def _on_floor(self, point, up=0.0):
        """Where in the room a hand is seen, (x, y) in metres, on a plane so far up."""
        back, eye = self.pose.turn.inv(), self.shop.eye
        start = back.apply(eye - self.pose.position) / self.pose.scale
        way = back.apply(np.asarray(point) - eye)
        return (start + way * (up * _M - start[2]) / way[2])[:2] / _M

    def near(self, point):
        """What a pinch would take: "robot", "ball", "box 3", "pile", or None."""
        slack = FLOOR_TAKE_CM / self.pose.scale / _M
        (robot, turn), (ball, _), found = self.body.place(), self.body.ball(), []
        middle = robot + turn @ (0, DECK_Y, 0)
        for what, at, up, size in (
                ("robot", middle[:2], 0.06, 0.09), ("ball", ball[:2], BALL, BALL),
                ("pile", (_PILE[0], _PILE[1] + 0.05), BOX, 0.09),
                *((f"box {i}", (x, y), BOX, BOX * 0.6) for i, (x, y, _) in self.body.boxes.items())):
            away = np.linalg.norm(self._on_floor(point, up) - at) - size
            if away < slack and (what != "pile" or len(self.body.boxes) < BOXES):
                found.append((away, what))
        return min(found)[1] if found else None

    def hands(self, hands, fresh):
        """The hands that are on no button. `fresh`: those whose pinch has just begun."""
        for track in [track for track in self._hands if track not in hands or not hands[track].pinched]:
            self._let_go(self._hands.pop(track))
        moving = {}
        for track, hand in hands.items():
            if track in self._hands:
                if hand.seen:
                    self._carry(self._hands[track], hand)
            elif hand.pinched and track in fresh and (what := self.near(hand.point)) is not None and not any(
                    held.what == what for held in self._hands.values()):
                self._take(track, hand, what)
            elif hand.pulling or hand.pinched:
                moving[track] = hand
        if moving and self.following:  # from here on the hands have it
            self.look(False)
        elif moving:
            self._home = False
        self.view.hands(self.pose, self.shop.eye, moving)

    def _take(self, track, hand, what):
        at = self._on_floor(hand.point, BOX)
        if what == "pile":
            number = next(i for i in range(BOXES) if i not in self.body.boxes)
            what, self.body.boxes[number] = f"box {number}", (*map(float, at), 0.0)
        own, degrees = self._where(what)
        self._hands[track] = _Hand(what, own - at, hand.turn, degrees)

    def _where(self, what):
        """(where its middle is, which way it lies)."""
        if what == "ball":
            return self.body.ball()[0][:2], 0.0
        if what == "robot":
            at, turn = self.body.place()
            return at[:2], math.degrees(math.atan2(-turn[0, 1], turn[1, 1]))
        x, y, degrees = self.body.boxes[int(what[4:])]
        return np.array((x, y)), degrees

    def _carry(self, held, hand):
        x, y = map(float, self._on_floor(hand.point, BOX) + held.offset)
        degrees = held.degrees
        if hand.turn is not None and held.turn is not None:
            degrees += math.degrees((hand.turn * held.turn.inv()).as_rotvec()[2])
        if held.what == "robot":
            self.body.hold((*_inside(x, y, 0.11), degrees))
            self.trail.clear()
        elif held.what == "ball":
            self.body.put_ball(*_inside(x, y, BALL))
        else:
            self.body.boxes[int(held.what[4:])] = x, y, degrees
            self.body.put_boxes()

    def _let_go(self, held):
        if held.what == "robot":
            self.body.hold(None)
        elif held.what != "ball":
            self.place_box(int(held.what[4:]), *self.body.boxes[int(held.what[4:])])

    def place_box(self, number, x, y, degrees=0.0):
        """Puts a box down in the room, beside the robot if that is there, or outside it back on the pile."""
        if abs(x) > ROOM[0] / 2 + 0.02 or abs(y) > ROOM[1] / 2 + 0.02:
            self.body.boxes.pop(number, None)
        else:
            x, y = _inside(x, y, BOX / 2)
            at, turn = self.body.place()
            away = np.array((x, y)) - (at + turn @ (0, DECK_Y, 0))[:2]
            if (far := float(np.linalg.norm(away))) < 0.19:
                x, y = np.array((x, y)) + (away / far if far > 1e-6 else np.array((1.0, 0.0))) * (0.19 - far)
            self.body.boxes[number] = float(x), float(y), degrees
        self.body.put_boxes()

    def add_box(self):
        """Puts one in front of the robot, a hand's width away. Whether there was one left."""
        number = next((i for i in range(BOXES) if i not in self.body.boxes), None)
        if number is None:
            return False
        at, turn = self.body.place()
        self.place_box(number, *_inside(*(at + turn @ (0, 0.45, 0))[:2], BOX / 2))
        return True

    def lay_boxes(self, places):
        self.body.boxes = {i: tuple(map(float, place)) for i, place in enumerate(places)}
        self.body.to_start()
        self.trail.clear()

    def let_go(self):
        for track in [*self._hands]:
            self._let_go(self._hands.pop(track))

    def held(self):
        return {track: one.what for track, one in self._hands.items()}

    def says(self, what, pinched):
        """The words beside a hand that is on something here, or has it."""
        if what == "pile":
            return "a box: pinch to take one"
        name = what.split()[0]
        return name if pinched else f"{name}: pinch to move it"

    def glows(self, what):
        """The names of what is drawn of something here."""
        return {"robot": ("chassis",), "pile": ("pile 2",)}.get(what, (what,))

    # As time goes on

    def look(self, following):
        """Goes along behind the robot, or shows the whole room."""
        self.following, self._home = following, not following
        self.view.stop()

    def advance(self, dt):
        at, _ = self.body.place()
        if self.body.held is None and (not self.trail or np.linalg.norm(at[:2] - self.trail[-1]) > _TRAIL_M):
            self.trail.append(at[:2])
        if not (self.following or self._home):
            self.pose = self.view.advance(dt, self.pose)
            return
        goal = FACING
        if self.following:
            size, tilt, glass = _RIDING
            _, degrees = self._where("robot")
            turn = Rotation.from_euler("x", tilt, degrees=True) * Rotation.from_euler("z", -degrees, degrees=True)
            goal = Pose(np.array(glass) - size * turn.apply(at * _M), turn, size)
        share = 1 - math.exp(-dt / FLOOR_FOLLOW_S)
        between = (goal.turn * self.pose.turn.inv()).as_rotvec() * share
        turn = Rotation.from_rotvec(between) * self.pose.turn
        scale = self.pose.scale * (goal.scale / self.pose.scale) ** share
        # What is eased is where the robot is on the glass, so that it stays there however fast it goes.
        was, wanted = (pose.position + pose.scale * pose.turn.apply(at * _M) for pose in (self.pose, goal))
        middle = was + (wanted - was) * share
        self.pose = replace(self.pose, position=middle - scale * turn.apply(at * _M), turn=turn, scale=scale)
        if self._home and np.linalg.norm(between) < 1e-4 and np.linalg.norm(wanted - was) < 0.01:
            self.pose, self._home = FACING, False

    def told(self):
        """For Ruby's conversation model."""
        at, _ = self.body.place()
        return {"robot_at_cm_from_the_middle": [round(100 * float(v)) for v in at[:2]],
                "cm_a_second": round(100 * self.body.moves(), 1),
                "ran_into_a_wall_or_box_times": self.body.bumps, "boxes_in_the_room": len(self.body.boxes),
                "left_motor_and_right_motor": self.motors(),
                "distance_sensors_look": {name: ("ahead", "left", "right")[eye] for name, eye in self.eyes().items()}}


def _inside(x, y, half):
    """The place in the room nearest to that, for something so wide."""
    return tuple(float(np.clip(v, half - size / 2, size / 2 - half)) for v, size in zip((x, y), ROOM))
