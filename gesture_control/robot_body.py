"""The two-wheeled robot that carries a circuit, and the room it drives in: MuJoCo works out how they move.

The circuit says how much current is in each motor; that turns the wheels, and how fast they turn goes back to the
circuit, so a robot that pushes against a wall draws more, as a real one does. In metres, seconds and radians. x is to
the right of the robot, y is where it looks, z is up. Nothing is drawn here.
"""

import math

import mujoco
import numpy as np

from gesture_control.circuit import MOTOR_K, MOTOR_OHM, MOTOR_RUB, SONAR_CM

ROOM = 1.70, 1.00  # inside its walls
WALL, WALL_HIGH = 0.014, 0.10
BOX, BALL = 0.10, 0.045  # a box's side, and the ball's radius: too large to get under the plate
BOXES = 12  # as many as there can be
WHEEL, WHEEL_WIDE, TRACK = 0.0325, 0.026, 0.156  # a wheel's radius and width, and from one to the other
DECK = 0.130, 0.205, 0.050, 0.003  # the plate: wide, long, how high its underside is, thick
DECK_Y, CASTER_Y, CASTER = 0.030, 0.095, 0.014  # the middle of the plate and the ball in front, ahead of the axle
START = (-0.62, -0.30, 0.0)  # where it begins: x, y, and the way it looks, 0 is along y
EYES = (0.0, 0.142, 0.070, 0.0), (-0.072, 0.095, 0.070, 90.0), (0.072, 0.095, 0.070, -90.0)
# Those are where up to three distance sensors are on it, and which way each looks: ahead, to the left and to the right.
GEAR, _GEAR_KEEPS = 48.0, 0.75  # a yellow gear motor: turns of the motor for one of its wheel; what the gears let past
_ROTOR = 4e-7  # kg m2: the motor's own turning part, without the fan that it has on the table
_HELD = 40.0  # times the rubbing, with fingers on it
_FLOWS_A = 1e-3  # less than this in a motor and nothing is joined to it
_STEP_S = 0.002
_BEAM_DEG = np.linspace(-12.0, 12.0, 9)
_AGAIN_S = 0.4  # it must be free for so long before another bump counts
_UNUSED_Z = -1.0  # a box that is not in the room waits under the floor


def _model():
    (wide, long), (deck_wide, deck_long, deck_z, thick) = ROOM, DECK
    walls = "".join(
        f'<geom name="wall{i}" type="box" size="{half_x} {half_y} {WALL_HIGH / 2}" pos="{x} {y} {WALL_HIGH / 2}"/>'
        for i, (half_x, half_y, x, y) in enumerate((
            (wide / 2 + WALL, WALL / 2, 0, long / 2 + WALL / 2), (wide / 2 + WALL, WALL / 2, 0, -long / 2 - WALL / 2),
            (WALL / 2, long / 2, wide / 2 + WALL / 2, 0), (WALL / 2, long / 2, -wide / 2 - WALL / 2, 0))))
    boxes = "".join(f'<body name="box{i}" mocap="true" pos="{i} 0 {_UNUSED_Z}"><geom name="box{i}" type="box" '
                    f'size="{BOX / 2} {BOX / 2} {BOX / 2}"/></body>' for i in range(BOXES))
    wheels = "".join(
        f'<body name="{side}" pos="{way * TRACK / 2} 0 {WHEEL}"><joint name="{side}" axis="-1 0 0" '
        f'armature="{_ROTOR * GEAR ** 2}" frictionloss="{MOTOR_RUB * GEAR}"/><geom name="{side}" type="cylinder" '
        f'size="{WHEEL} {WHEEL_WIDE / 2}" euler="0 90 0" mass="0.035" friction="0.9 0.005 0.0001"/></body>'
        for side, way in (("left", -1), ("right", 1)))
    return f"""<mujoco><option timestep="{_STEP_S}" integrator="implicitfast"/>
<worldbody><geom name="floor" type="plane" size="3 3 0.1"/>{walls}{boxes}
<body name="ball" pos="0.1 0.2 {BALL}"><freejoint name="ball"/><geom name="ball" type="sphere" size="{BALL}" mass="0.03"
 condim="6" friction="0.6 0.01 0.0006"/></body>
<body name="robot"><freejoint name="robot"/>
<geom name="deck" type="box" size="{deck_wide / 2} {deck_long / 2} {thick / 2}" pos="0 {DECK_Y} {deck_z + thick / 2}"
 mass="0.10"/>
<geom name="load" type="box" size="0.045 0.07 0.012" pos="0 {DECK_Y - 0.01} {deck_z + thick + 0.012}" mass="0.16"/>
<geom name="under" type="box" size="0.030 0.030 0.012" pos="0 0 {deck_z - 0.014}" mass="0.15"/>
<geom name="eyes" type="box" size="0.0225 0.008 0.010" pos="0 {DECK_Y + deck_long / 2 - 0.002} 0.070" mass="0.01"/>
<geom name="caster" type="sphere" size="{CASTER}" pos="0 {CASTER_Y} {CASTER}" mass="0.03" condim="1" priority="1"/>
{wheels}</body></worldbody></mujoco>"""


class Body:
    """The robot in its room. `hold` and the places of the boxes are his hands' to set."""

    def __init__(self):
        self._model = mujoco.MjModel.from_xml_string(_model())
        self._data = mujoco.MjData(self._model)
        self._wheels = [self._model.joint(side).dofadr[0] for side in ("left", "right")]
        self._angles = [self._model.joint(side).qposadr[0] for side in ("left", "right")]
        self._robot = self._model.body("robot").id
        self._mine = {self._robot, *(self._model.body(side).id for side in ("left", "right"))}
        self._solid = {self._model.geom(i).id for i in range(self._model.ngeom)
                       if self._model.geom(i).name not in ("floor", "ball")}
        self._owed = 0.0
        self.held = None  # (x, y, which way it looks) while a hand has it, or None
        self.boxes = {}  # number -> (x, y, degrees) of those that are in the room
        self.bumps, self._free = 0, _AGAIN_S  # how often it ran into a wall or a box, and how long it is free
        self.to_start()

    def to_start(self):
        """Puts the robot and the ball where they begin."""
        mujoco.mj_resetData(self._model, self._data)
        self._stand(*START)
        self.bumps, self._free, self._owed = 0, _AGAIN_S, 0.0
        self.put_boxes()

    def _stand(self, x, y, degrees, up=0.0005):
        joint, half = self._model.joint("robot"), math.radians(degrees) / 2
        at = joint.qposadr[0]
        self._data.qpos[at:at + 7] = x, y, up, math.cos(half), 0, 0, math.sin(half)
        self._data.qvel[joint.dofadr[0]:joint.dofadr[0] + 6] = 0
        mujoco.mj_kinematics(self._model, self._data)

    def put_boxes(self):
        """The boxes go where `boxes` has them."""
        for i in range(BOXES):
            x, y, degrees = self.boxes.get(i, (i, 0.0, 0.0))
            half = math.radians(degrees) / 2
            self._data.mocap_pos[i] = x, y, BOX / 2 if i in self.boxes else _UNUSED_Z
            self._data.mocap_quat[i] = math.cos(half), 0, 0, math.sin(half)
        mujoco.mj_kinematics(self._model, self._data)

    def kept(self):
        """How all of it is now, for `back_to`."""
        return self._data.qpos.copy(), self._data.qvel.copy(), dict(self.boxes), self.bumps

    def back_to(self, kept):
        self._data.qpos[:], self._data.qvel[:], boxes, self.bumps = kept
        self.boxes = dict(boxes)
        self.put_boxes()

    def hold(self, place):
        """A hand has the robot, over (x, y, degrees), or with None lets it down there."""
        if place is None and self.held is not None:
            self._stand(*self.held)
        self.held = place
        if place is not None:
            self._stand(*place, up=0.06)

    def put_ball(self, x, y):
        joint = self._model.joint("ball")
        self._data.qpos[joint.qposadr[0]:joint.qposadr[0] + 3] = x, y, BALL
        self._data.qvel[joint.dofadr[0]:joint.dofadr[0] + 6] = 0
        mujoco.mj_kinematics(self._model, self._data)

    def step(self, amps, stopped, seconds):
        """So many seconds on, with these amps in the left and the right motor. `stopped`: whether fingers hold each.
        How fast each motor turns then, in radians a second."""
        data, model = self._data, self._model
        for wheel, own, held in zip(self._wheels, amps, stopped):
            # As it turns faster it gets less, also before the circuit is worked out again.
            less = _GEAR_KEEPS * (MOTOR_K * GEAR) ** 2 / MOTOR_OHM if abs(own) > _FLOWS_A else 0.0
            model.dof_damping[wheel] = less
            data.qfrc_applied[wheel] = MOTOR_K * own * GEAR * _GEAR_KEEPS + less * data.qvel[wheel]
            model.dof_frictionloss[wheel] = MOTOR_RUB * GEAR * (_HELD if held else 1.0)
        self._owed += seconds
        while self._owed >= _STEP_S - 1e-9:
            self._owed -= _STEP_S
            if self.held is not None:
                self._stand(*self.held, up=0.06)
            mujoco.mj_step(model, data)
            if self._bumping():
                self.bumps += self._free >= _AGAIN_S
                self._free = 0.0
            else:
                self._free += _STEP_S
        return self.speeds()

    def _bumping(self):
        for i in range(self._data.ncon):
            pair = self._data.contact[i].geom
            mine = [self._model.geom_bodyid[one] in self._mine for one in pair]
            if mine[0] != mine[1] and pair[0] in self._solid and pair[1] in self._solid:
                return True
        return False

    def speeds(self):
        return tuple(float(self._data.qvel[wheel]) * GEAR for wheel in self._wheels)

    def wheels(self):
        """How far round each wheel is, in radians."""
        return tuple(float(self._data.qpos[at]) for at in self._angles)

    def place(self):
        """(where the robot is, its turn as 3x3)."""
        mine = self._data.body("robot")
        return mine.xpos.copy(), mine.xmat.reshape(3, 3).copy()

    def ball(self):
        mine = self._data.body("ball")
        return mine.xpos.copy(), mine.xmat.reshape(3, 3).copy()

    def moves(self):
        """How fast it goes where it looks, in metres a second."""
        _, turn = self.place()
        at = self._model.joint("robot").dofadr[0]
        return float(self._data.qvel[at:at + 3] @ turn[:, 1])

    def sees(self, eye):
        """(where the nearest thing is that a distance sensor has before it, or None, how many cm away). `eye`: which
        of EYES it is."""
        x, y, z, degrees = EYES[eye]
        at, turn = self.place()
        start, nearest = at + turn @ (x, y, z), None
        hit = np.zeros(1, np.int32)
        for aside in np.radians(_BEAM_DEG + degrees):
            way = turn @ (-math.sin(aside), math.cos(aside), 0.0)
            far = mujoco.mj_ray(self._model, self._data, start, way, None, 1, self._robot, hit)
            if far >= 0 and (nearest is None or far < nearest[0]):
                nearest = far, start + far * way
        if nearest is None or nearest[0] * 100 > SONAR_CM[1]:
            return None, 2 * SONAR_CM[1]
        return nearest[1], nearest[0] * 100
