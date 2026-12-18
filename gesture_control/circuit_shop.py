"""What the hands do on the electronics bench, and what comes of it.

A pinch takes the nearest leg or wire end, or a part by its body. It goes to the hole he sees it over, however far his
hand is from the screen, and the hole is shown before he lets go. Each hand can have one. A pinch on none of them
holds the whole board, as with any model. A short pinch on the battery or a switch throws it, a button is pressed for as
long as it is pinched, a dial turns with the wrist, and a hand held over a sensor shades or warms it. In the parts box
a pinch takes a new part out; what is dropped there is put away.

The board is always live: every change is worked out by the simulator (circuit.py) as it is made, and what it says is
what is lit, turns, gets hot or burns. What is asked for in words is in circuit_ask.py.
"""

import math
from collections import deque
from dataclasses import dataclass, field

import numpy as np
from scipy.spatial.transform import Rotation

from gesture_control.arduino import Boards, sketches
from gesture_control.assembly import Pose
from gesture_control.circuit import (
    BUZZER_V, FAR_CM, LED_MOST_A, LED_RATED_A, LED_SEEN_A, SMOKES_AT, Heat, Live, Reading, State, is_source, source,
)
from gesture_control.circuit_ask import Asking
from gesture_control.circuit_courses import COURSES
from gesture_control.circuit_lesson import Lesson
from gesture_control.circuit_library import MODULES, WIRES, base_of, kind_of, make
from gesture_control.circuit_module import expand, settings
from gesture_control.circuit_parts import (
    BATTERY_AT, BATTERY_ENDS, BATTERY_HALF, BATTERY_TOP, BOARD, BODIES, BODY_HALF, BODY_TOP, DIAL_AT, HIGH, HOLES, MAT,
    MOTOR_SHAFT, PITCH, SERVO_SHAFT, WIDE, board_parts, box_parts, cable, cell_at, clips, drawers, forget, in_box,
    kit_places, lamp_name, legs, lies, loose, middle, module_size, place_for, rests, sample_places, shape, strip,
    strip_name, tab_at,
)
from gesture_control.circuit_sense import NOTHING, amps_in_words, findings, levels, told
from gesture_control.config import (
    CIRCUIT_AIM_CM, CIRCUIT_EASE_S, CIRCUIT_HOLD_CM, CIRCUIT_LIT_A, CIRCUIT_QUARTER_DEG, CIRCUIT_STICK,
    CIRCUIT_TAKE_CM, CIRCUIT_TURN_DEG, CIRCUIT_TWIST_DEG, CIRCUIT_ZOOM_SAID, SONAR_HAND_CM, WORKSHOP_APART_S,
    WORKSHOP_BOTH_S,
    WORKSHOP_FINE, WORKSHOP_LET_GO_S, WORKSHOP_TAP_S,
)
from gesture_control.manipulate import Workshop
from gesture_control.robot_floor import Floor, floor_parts
from gesture_control.table_view import TableView
from gesture_control.viewpoint import on_glass

FACING = Pose(np.array((-2.4, -1.5, 0.0)), Rotation.from_euler("x", -24, degrees=True), 0.69)
_UNDO = 50
_LIFT = 1.6  # cm above the board while it is held
_REST_Y = -19.5  # where on the mat a part lies that was asked for, or taken out
_REST_X = -18.0, -12.0, -6.0, 0.0, 6.0, 12.0, 18.0
_BEYOND = 5.0  # cm from the end of a wire taken out of the box to its other end
_EYE_S = 0.03  # an eye does not see a light go off sooner than about this
_COVERED, _COVERS_S = 0.05, 0.15  # how light it is under a hand, and how soon
_HAND_C, _ROOM_C, _HOT_C, _WARMS_S = 34.0, 25.0, 60.0, 4.0  # degrees, and how soon a sensor follows
_KEPT, _KEPT_EVERY_S = 160, 0.25  # what there is to go back to in time
_SOLD_WITH = sketches()["blink"]  # the program of a new Arduino
METER_MODES = "volts", "amps", "ohms"
# Where what can be pinched on the screen is: left, low, right, high, in halves of the screen's height from its middle.
BUTTONS = {
    "next": (0.62, 0.46, 0.94, 0.56),
    "expert": (0.62, 0.84, 0.94, 0.92),
    "lesson": (0.62, 0.84, 0.94, 0.92),
    "slow": (0.14, 0.84, 0.36, 0.92),
    "rewind": (0.38, 0.84, 0.60, 0.92),
    "code": (0.62, 0.776, 0.94, 0.832),
    "floor": (0.14, 0.776, 0.60, 0.832),
    "projects": (-0.12, 0.84, 0.12, 0.92),
    **{f"shelf {i + 1}": (-0.94 + 0.95 * (i % 2), 0.66 - 0.13 * (i // 2), -0.02 + 0.95 * (i % 2),
                          0.77 - 0.13 * (i // 2))
       for i in range(8)},
    "lessons": (0.30, 0.84, 0.60, 0.92),
    **{f"course {i + 1}": (-0.94 + 0.635 * (i % 3), 0.68 - 0.1 * (i // 3), -0.33 + 0.635 * (i % 3),
                           0.765 - 0.1 * (i // 3))
       for i in range(18)},
    **{f"answer {i + 1}": (-0.94 + 0.64 * i, 0.46, -0.34 + 0.64 * i, 0.56) for i in range(3)},
}
CARD_LOW = 0.43  # in the same measure: what is laid higher up the mat would be behind the card


def _by_place(x, y):
    return round(x / PITCH * 2), round(y / PITCH * 2)


_HOLES, _PLACES = list(HOLES), np.array(list(HOLES.values()))
_AT_PLACE = {_by_place(*at): hole for hole, at in HOLES.items()}


@dataclass
class _Held:
    key: tuple
    offset: np.ndarray  # from the hand, on the board, to the thing's first leg
    start: np.ndarray  # where the hand was
    turn: object  # the palm's turn then, or None
    quarter: int
    since: float
    before: dict  # the layout, for undo and for a drop that cannot be
    share: float = 0.5  # where the dial was
    aims: deque = field(default_factory=deque)  # (time, (x, y, quarter), the holes or None)
    moved: bool = False
    turning: bool = False  # it is a dial, and the wrist turns it
    new: bool = False  # it came out of the box


def _twist(now, then):
    """Degrees a palm has turned as seen from the front."""
    if now is None or then is None:
        return 0.0
    return math.degrees((now * then.inv()).as_rotvec()[2])


def _turned(offset, quarter):
    x, y = offset
    return ((x, y), (-y, x), (-x, -y), (y, -x))[quarter % 4]


class CircuitShop(Workshop):
    """Raises OSError when the simulator is not installed."""

    facing = FACING

    def __init__(self):
        super().__init__([part for part in board_parts() if part.name == BOARD])
        self.solid, self.pose = True, FACING
        self.boards = Boards()  # what the Arduinos run
        self.state, self.live = State(), Live(self.boards)
        self.devices = {}  # name -> what is on the bench, on the board or beside it
        self.bodies = {}  # what stays on the mat and has wires of its own -> where its middle is
        self.spots = {}  # what can be taken -> where it is: x, y, quarter turns
        self.holes = {}  # (device, end) -> the hole it is in
        self._shown = {}  # what can be taken -> as drawn: x, y, up, degrees, and how far on its side, 0 to 1
        self._in_hand = {}  # track -> _Held
        self._presses = {}  # track -> (the thing that a short pinch works, when)
        self._layouts = deque(maxlen=_UNDO)
        self._news, self._known = deque(), set()
        self._heat, self._kept, self._kept_at = Heat(), deque(maxlen=_KEPT), -math.inf
        self.gone = {}  # what burnt out -> when, for its smoke
        self.readings = {}
        self.lesson = None  # the Lesson he is in, or None: he knows his way, and has the box and the instruments
        self.learnt = set()  # the titles of the lessons he has done to the end
        self.choosing = False  # the lessons are shown to choose from
        self.inside = False  # the board is shown with the strips in it
        self.drawer, self.page = 0, 0  # the one that is open in the parts box, and how far on in the storage
        self.inner = {}  # what is inside the modules on the bench, "red led in blinker" -> the device
        self.editing = None  # the module that is open on the board, to be changed and stored again
        self.shelf = None  # his projects, (what it is called, a line about it), while they are shown to choose from
        self.program = None  # the Arduino whose program and serial monitor are shown
        self.wanted = deque()  # (command, what) that is asked for here and is the Bench's to do
        self.pace = 1.0  # how fast time goes on the bench
        self.project = None  # what he calls what is built here
        self.covered, self.warmed = set(), set()  # sensors that are so because he said so
        self._near = set()  # sensors that a hand is over
        self._before = {}  # a distance sensor -> how many cm the nearest open hand is in front of it
        self.put_before = {}  # the same, as he said it
        self._bright, self._fans, self._drawn = {}, {}, ((), ())
        self.trace = {}  # meter -> deque of (seconds on the bench's clock, what it read)
        self._blinks = {}  # LED -> (whether it is lit, the last three times it came on)
        self._clock, self._let_up = 0.0, []  # the bench's clock; (name, when) of buttons that were pressed by a word
        self.unsolved = False
        self.floor, self.on_floor = Floor(self), False  # the room, and whether the circuit rides on the robot in it
        self.asking = Asking(self)
        self.view = TableView(FACING)
        self._moving = {}  # the hands that move the view
        self._began = {}  # track -> when its pinch closed
        self._as_one = set()  # two pinches that closed together: they are for the view, whatever is under them
        self._on_button, self._last_pinched = set(), set()  # the hands whose pinch was on a button, or was anywhere
        self.lay(self._table({}))

    def go(self, to_floor):
        """Puts the board on the robot and shows the room, or takes it back to the table."""
        self.floor.let_go()
        self.on_floor = to_floor
        self.put_before.clear()
        self.work_out()

    # What there is

    def _table(self, kit):
        """A layout with the battery, off, and what else is laid out: kit_places."""
        spots = {("battery", end): (*at, 0) for end, at in zip(("plus", "minus"), BATTERY_ENDS)}
        bodies = {"battery": BATTERY_AT}
        for name, at in kit.items():
            if at is None:
                bodies[name] = place_for(base_of(name), bodies)
                spots.update(zip(((name, end) for end in make(name).ends), rests(base_of(name), bodies[name])))
            elif loose(name):
                spots.update({(name, end): (*one, 0) for end, one in zip(make(name).ends, at)})
            else:
                spots[name, None] = (*at, 0)
        return {"devices": ("battery", *kit), "bodies": bodies, "spots": spots, "holes": {},
                "on": False, "thrown": {}, "turned": {}}

    def kit(self):
        """Where what the lesson needs lies before it is used, as kit_places; nothing without one."""
        return {} if self.lesson is None else kit_places(self.lesson.course.kit)

    def layout(self):
        return {"devices": tuple(self.devices), "bodies": dict(self.bodies), "spots": dict(self.spots),
                "holes": dict(self.holes), "on": self.state.on, "thrown": dict(self.state.thrown),
                "turned": dict(self.state.turned)}

    def lay(self, layout):
        self.devices = {name: self.devices.get(name) or make(name) for name in layout["devices"]}
        self.bodies = dict(layout["bodies"])
        self.spots, self.holes = dict(layout["spots"]), dict(layout["holes"])
        self.state.on, self.state.thrown = layout["on"], dict(layout["thrown"])
        self.state.turned = dict(layout["turned"])
        self._tidy()
        self.work_out()

    def _tidy(self):
        """What is not on the bench any more is not remembered either. What is in a module is there while that is."""
        self.inner = {device.name: device for device in expand(self.devices.values(), {})[0]
                      if device.name not in self.devices}
        for kept, stored in zip((self.state.thrown, self.state.turned), settings(self.devices.values())):
            for name, how in stored.items():
                kept.setdefault(name, how)
        here = self.devices.keys() | self.inner.keys()
        self.state.burnt &= here
        self.state.pressed &= here
        for kept in (self.state.memory, self.state.light, self.state.warm, self.state.far, self.put_before, self.gone,
                     self._bright, self._fans,
                     self._blinks, self.trace, self._heat.share):
            for name in kept.keys() - here:
                del kept[name]
        self._shown = {key: self._shown.get(key, self._rest(key)) for key in self.spots}
        self._in_hand = {track: held for track, held in self._in_hand.items() if held.key in self.spots}
        self._presses = {track: press for track, press in self._presses.items() if press[0] in here}
        if self.program not in here:
            self.program = None

    def _rest(self, key):
        x, y, quarter = self.spots[key]
        on_side, up, _ = lies(base_of(key[0]))
        return np.array((x, y, up, quarter * 90.0, float(on_side)))

    def add(self, kind, spot=None):
        """A new one of a kind on the mat, at `spot` or where there is room. Its name, or None: there is no room."""
        if base_of(kind).endswith("wire"):  # each of another colour, to tell them apart
            kind = next((f"{c} wire" for c in WIRES if f"{c} wire" not in self.devices), kind)
        base = base_of(kind)
        name = next(n for n in (base, *(f"{base} {i}" for i in range(2, 1000))) if n not in self.devices)
        device = make(name)
        if device.kind in BODIES:
            at = place_for(base, self.bodies)
            if at is None:
                return None
            self.bodies[name] = at
            self.spots.update({(name, end): spot for end, spot in zip(device.ends, rests(base, at))})
        else:
            x, y = spot or self.free_spot()
            if device.kind == "wire":
                self.spots[name, device.ends[0]] = (x, y, 0)
                self.spots[name, device.ends[1]] = ((x + _BEYOND, y, 0) if spot is None else
                                                    (min(max(x - _BEYOND, -WIDE / 2), WIDE / 2), _REST_Y + 4.0, 0))
            else:
                self.spots[name, None] = (x, y, 0)
        self.devices[name] = device
        self._tidy()
        return name

    def free_spot(self):
        taken = [at[:2] for key, at in self.spots.items() if self._lies(key)]
        free = [(x, _REST_Y) for x in _REST_X
                if all(math.hypot(x - a, _REST_Y - b) > 4.5 for a, b in taken)
                and all(abs(x + 2 - a) > 9 or abs(_REST_Y - b) > 5 for a, b in self.bodies.values())]
        return free[0] if free else (_REST_X[len(self.spots) % len(_REST_X)], _REST_Y + 2.5)

    def remove(self, name):
        """Puts a thing away, out of the board and off the bench."""
        for kept in (self.holes, self.spots):
            for key in [key for key in kept if key[0] == name]:
                del kept[key]
        self.bodies.pop(name, None)
        del self.devices[name]
        self._tidy()

    def home(self, key):
        """Where on the mat it goes when it is taken out."""
        name, end = key
        if name == "battery":
            return (*BATTERY_ENDS[self.devices[name].ends.index(end)], 0)
        if name in self.bodies:
            return rests(base_of(name), self.bodies[name])[self.devices[name].ends.index(end)]
        if (at := self.kit().get(name)) is not None:
            return (*(at if end is None else at[self.devices[name].ends.index(end)]), 0)
        x, y = self.free_spot()
        return x, y, 0

    @property
    def drawn(self):
        """All that is drawn here: solids.Part. The same tuple as long as nothing comes or goes."""
        key = self.on_floor, self.lesson is None, self.page, tuple(MODULES.values()), *self.devices
        if key != self._drawn[0] and self.on_floor:
            self._drawn = key, (*floor_parts(), *board_parts()[1:],
                                *(part for name in self.devices for part in self.floor.carried(name)))
        elif key != self._drawn[0]:
            self._drawn = key, (*board_parts(), *(box_parts(self.page) if self.lesson is None else ()),
                                *(part for name in self.devices for part in shape(name)))
        return self._drawn[1]

    # What is where

    def leads(self, key):
        """{(device, end): (x, y) from the first leg} of what is taken as one."""
        name, end = key
        return {(name, end): (0.0, 0.0)} if end is not None else {(name, e): at for e, at in legs(name).items()}

    def placed(self, name):
        return any(device == name for device, _ in self.holes)

    def thing(self, name):
        """The device called that, on the bench or inside a module, or None."""
        return self.devices.get(name) or self.inner.get(name)

    def things(self):
        """All of them, (name, device), those inside modules too; the modules themselves not."""
        return [one for one in (*self.devices.items(), *self.inner.items()) if one[1].kind != "module"]

    def renewed(self):
        """What is in storage is not as it was: the modules on the bench are the new ones."""
        forget()
        self._in_hand.clear()
        self.devices = {name: make(name) for name in self.devices}
        for lead in [lead for lead in self.holes if lead[1] not in self.devices[lead[0]].ends]:
            del self.holes[lead]
        for (name, end), (x, y, quarter) in list(self.spots.items()):  # it may have more pins than it had
            if end is None and self.devices[name].kind == "module" and self.placed(name):
                hole = next(hole for (device, _), hole in self.holes.items() if device == name)
                at = next(i for i, pin in enumerate(self.devices[name].ends) if self.holes.get((name, pin)) == hole)
                first = np.subtract(HOLES[hole], _turned((at * PITCH, 0.0), quarter))
                holes = self.holes_for((name, None), self.hole_near(*first), quarter) if self.hole_near(
                    *first) else None
                fits = holes is not None and not set(holes.values()) & self.taken_by_others((name, None))
                self.put((name, None), holes if fits else None, (*first, quarter) if fits else self.home((name, None)))
        self._tidy()
        self.work_out()

    def used(self):
        """The devices that are in the circuit."""
        there = {device for device, _ in self.holes} | {"battery"}
        return [device for name, device in self.devices.items() if name in there]

    def nodes(self):
        return {lead: strip(hole)[0] for lead, hole in self.holes.items()}

    def holes_for(self, key, hole, quarter):
        """{lead: hole} with its first leg in this hole, or None: not every leg has a hole."""
        found = {}
        for lead, leg in self.leads(key).items():
            found[lead] = _AT_PLACE.get(_by_place(*np.add(HOLES[hole], _turned(leg, quarter))))
            if found[lead] is None:
                return None
        if len(found) > 5 and len({strip(one)[0] for one in found.values()}) < len(found):
            return None  # a chip sits across the gap
        return found

    def hole_near(self, x, y):
        """The hole at a place on the board, or None."""
        return _AT_PLACE.get(_by_place(x, y))

    def covers(self, key, holes):
        """The holes that nothing else can be in when a thing is in these: its own, and what is under its body."""
        if len(holes) < 5 or self.devices[key[0]].kind == "module":  # that one's board stands out beside its pins
            return set(holes.values())
        at = np.array([HOLES[hole] for hole in holes.values()])
        low, high = at.min(0) - 0.1, at.max(0) + 0.1
        return {_HOLES[i] for i in np.flatnonzero(((_PLACES > low) & (_PLACES < high)).all(1))}

    def taken_by_others(self, key):
        mine = self.leads(key)
        taken = {hole for lead, hole in self.holes.items() if lead not in mine}
        for name, device in self.devices.items():
            if name != key[0] and len(device.ends) > 4 and self.placed(name):
                taken |= self.covers((name, None), {(name, end): self.holes[name, end] for end in device.ends
                                                    if (name, end) in self.holes})
        for held in self._in_hand.values():
            if held.key != key and held.aims and held.aims[-1][2]:
                taken |= set(held.aims[-1][2].values())
        return taken

    def _fit(self, key, x, y, quarter):
        """The free holes nearest to where a thing is, {lead: hole}, or None: it is beside the board, or they are
        taken."""
        taken = self.taken_by_others(key)
        away = np.hypot(*(_PLACES - (x, y)).T)
        reach = 1.2 * PITCH * (2 if len(self.leads(key)) > 5 else 1)
        for at in np.argsort(away):
            if away[at] > reach:
                return None
            found = self.holes_for(key, _HOLES[at], quarter)
            if found is not None and not taken & self.covers(key, found):
                return found
        return None

    def put(self, key, holes=None, spot=None):
        """Plugs a thing into `holes`, or lays it at `spot`."""
        for lead in self.leads(key):
            self.holes.pop(lead, None)
        if holes is not None:
            self.holes.update(holes)
            spot = (*HOLES[next(iter(holes.values()))], self.spots[key][2] if spot is None else spot[2])
        self.spots[key] = spot

    def _lies(self, key):
        """Whether it is on the mat, and not in the board or a hand."""
        return not any(lead in self.holes for lead in self.leads(key)) and not any(
            held.key == key and held.moved for held in self._in_hand.values())

    def lying(self):
        """What can be taken from the mat where the lesson laid it."""
        return {key for key in self.spots if key[0] in self.kit() and self._lies(key)
                and self.spots[key] == self.home(key)}

    def _up(self, key):
        """How far up from the board's face its first leg is, when no hand has it."""
        return lies(base_of(key[0]))[1] if self._lies(key) else 0.0

    # The hands

    def buttons(self):
        """The names in BUTTONS of those that are there now."""
        if self.choosing:
            return ("lessons", *(f"course {i + 1}" for i in range(len(COURSES))),
                    "expert" if self.lesson is not None else "lesson")
        if self.lesson is None:
            nano = ("code",) if any(device.kind == "arduino" for device in self.devices.values()) else ()
            wheels = ("floor",) if self.on_floor or self.floor.motors() else ()
            shelf = (f"shelf {i + 1}" for i in range(len(self.shelf or ())))
            return "projects", "slow", "rewind", "lesson", *nano, *wheels, *shelf
        step = self.lesson.step
        first = [f"answer {i + 1}" for i in range(len(step.asks))] or (
            [] if step.done or step.joins else ["next"])
        return (*first, "lessons", "expert")

    def button_at(self, point):
        across, up = on_glass(np.asarray(point), self.eye)
        for name in self.buttons():
            left, low, right, high = BUTTONS[name]
            if left <= across <= right and low <= up <= high:
                return name
        return None

    def _on_board(self, point, up=0.0):
        """Where on the board a hand is seen, (x, y), or on a plane so far up from its face."""
        eye, at = self._in_model(self.eye), self._in_model(np.asarray(point))
        along = at - eye
        if abs(along[2]) < 1e-6:
            return at[:2]
        return (eye + along * ((up - eye[2]) / along[2]))[:2]

    def _nearest(self, point):
        """What a pinch at `point` would take: a key of `spots`, the name of a thing on the mat to work it, ("box",
        a drawer's number or what to take out), or None."""
        best, most = None, CIRCUIT_TAKE_CM / self.pose.scale
        for key, (x, y, quarter) in self.spots.items():
            if any(held.key == key for held in self._in_hand.values()):
                continue
            lying = self._lies(key)
            at = self._on_board(point, self._up(key)) - (x, y)
            at = np.array(_turned(at, -quarter))  # as it was made
            ends = np.array([*self.leads(key).values()])
            low, high = ends.min(0), ends.max(0)
            if self.devices[key[0]].kind == "module":
                low, high = np.split(np.array(module_size(key[0])), 2)
            body = lies(base_of(key[0]))[2] if lying else 0.0
            away = min(float(np.linalg.norm(np.maximum(np.maximum(low + up - at, at - high - up), 0)))
                       for up in ((0.0, 0.0), (0.0, body)))  # by its legs, or by its body beside them
            if away <= most and (best is None or away < best[0]):
                best = away, key
        if best is not None:
            return best[1]
        for name, (x, y) in self.bodies.items():
            base = base_of(name)
            if (np.abs(self._on_board(point, BODY_TOP[base]) - (x, y)) < BODY_HALF[base]).all():
                return name
        at = self._on_board(point, MAT + 0.5)
        if self.lesson is None and in_box(*at):
            for i in range(len(drawers())):
                if _within(at, tab_at(i)):
                    return "box", i
            for i, kind in enumerate(drawers(self.page)[self.drawer][1]):
                if _within(at, cell_at(i)):
                    return "box", kind
        return None

    def hands(self, now, dt, hands):
        moving, free = {}, {}
        self._on_button &= hands.keys()
        for track, hand in hands.items():
            if hand.pinched and (track in self._on_button or track not in self._last_pinched
                                 and (button := self.button_at(hand.point)) is not None):
                if track not in self._on_button:
                    self._on_button.add(track)
                    self._pressed(now, button)
                continue
            self._on_button.discard(track)
            free[track] = hand
            if self.on_floor:
                continue
            mine = track in self._in_hand or track in self._presses
            if hand.pinched and not mine and track not in self._last_pinched | self._as_one:
                if (key := self._nearest(hand.point)) is not None:
                    self._take_up(now, track, hand, key)
                    mine = True
            if mine and hand.pinched:
                if track in self._in_hand and hand.seen:
                    self._carry(now, self._in_hand[track], hand)
            elif hand.pulling or hand.pinched and self._as_one != {track}:  # the last of two to open moves nothing
                moving[track] = hand
        for track in [*self._presses.keys() | self._in_hand.keys()]:
            if track not in hands or not hands[track].pinched:
                self._drop(now, track)
        fresh = {track for track, hand in hands.items() if hand.pinched} - self._last_pinched
        self._last_pinched = {track for track, hand in hands.items() if hand.pinched}
        self._near, self._before = set(), {}
        if self.on_floor:
            self.floor.hands(free, fresh)
            return
        for name, device in self.things():
            if device.kind == "distance sensor":
                away = [self._in_front(name, self._on_board(hand.point, 2.0)) for hand in hands.values()
                        if hand.seen and not hand.pinched]
                if any(away):
                    self._before[name] = min(filter(None, away))
            if device.kind in ("light sensor", "temperature sensor") and self.in_circuit(name):
                over = [self._on_board(hand.point, 2.0) - self.middle(name) for hand in hands.values()
                        if hand.seen and not hand.pinched]
                if any(np.linalg.norm(at) * self.pose.scale < CIRCUIT_HOLD_CM for at in over):
                    self._near.add(name)
        if moving and not self._moving:
            self._glides.pop(None, None)
            self._turning = None
        self._moving, self.mode = moving, "zoom" if moving else "idle"
        self.view.hands(self.pose, self.eye, moving)
        self._together(now, self._last_pinched)

    def _in_front(self, name, at):
        """How many centimetres of his table a place on the board is in front of a distance sensor, or None."""
        x, y = at - self.bodies[name]
        away = math.hypot(x, y) * self.pose.scale
        return away if away < SONAR_HAND_CM and -y > abs(x) * 2 else None

    def _together(self, now, pinched):
        """Two pinches that close together are for the view: what they took is put back. Not the two ends of a wire."""
        self._began = {track: self._began.get(track, now) for track in pinched}
        self._as_one &= pinched
        if len(pinched) < 2 or self._as_one or self._on_button or np.ptp([*self._began.values()]) > WORKSHOP_BOTH_S:
            return
        held = [self._in_hand.get(track) for track in pinched]
        if any(one is not None and (one.moved and not one.new or one.turning) for one in held) or (
                None not in held and len({one.key[0] for one in held}) == 1):
            return
        self._as_one = set(pinched)
        for track in pinched:
            one, (thing, _) = self._in_hand.pop(track, None), self._presses.pop(track, (None, 0.0))
            self.state.pressed.discard(thing)
            if one is not None and one.new:
                self.remove(one.key[0])
        self.work_out()

    def _pressed(self, now, button):
        command, _, which = button.partition(" ")
        if command == "code" and self.program is not None:
            command = "no code"
        if command == "floor" and self.on_floor:
            command = "table"
        if command == "projects":
            self.wanted.append(("shelf", None))
            return
        if command == "course":
            command, which = "lesson", COURSES[int(which) - 1].title
        if command == "shelf":
            self.wanted.append(("open project", self.shelf[int(which) - 1][0]))
            return
        if command == "slow" and self.pace != 1.0:
            command = "normal speed"
        said = self.asked(command, now, {}, which or None)
        if said is not None:
            self._news.append((said, False))

    def _take_up(self, now, track, hand, key):
        if key[0] == "box":
            if isinstance(key[1], int):
                turn = key[1] == self.drawer == len(drawers()) - 1  # the storage's name again: its next page
                self.page = self.page + 1 if turn and drawers(self.page + 1)[-1][1] else 0
                self.drawer = key[1]
                self._presses[track] = None, now
                return
            before, at = self.layout(), self._on_board(hand.point)
            name = self.add(key[1], (float(at[0]), float(at[1])))
            if name is None or name in self.bodies:
                self._layouts.append(before)
                self._news.append(("There is no room on the mat for another" if name is None else
                                   f"The {name} is on the mat. Its wires are for you to plug in", False))
                self._presses[track] = None, now
                return
            key = next(key for key in self.spots if key[0] == name)
            self._in_hand[track] = _Held(key, np.zeros(2), at, hand.turn, 0, now, before, moved=True, new=True)
            return
        name = key if isinstance(key, str) else key[0]
        kind = self.devices[name].kind
        works = name if kind != "module" else self.knob_of(name)
        if isinstance(key, str) or works and self.thing(works).kind in ("switch", "button") or self.burnt_in(name):
            self._presses[track] = works or name, now
        if works and self.thing(works).kind == "button" and self.placed(name) or key == name and kind in (
                "motor", "servo"):
            self.state.pressed.add(works)
            self.work_out()
        if not isinstance(key, str):
            x, y, quarter = self.spots[key]
            at = self._on_board(hand.point)
            offset = (x, y) - self._on_board(hand.point, self._up(key))
            if self._lies(key) and lies(base_of(name))[0]:  # it stands up in the hand, its legs under it
                way = np.array(_turned((1.0, 0.0), quarter))
                offset = way * (offset @ way)
            self._in_hand[track] = _Held(key, offset, at, hand.turn, quarter, now, self.layout(),
                                         self.state.turned.get(name, 0.5))

    def _carry(self, now, held, hand):
        at, name = self._on_board(hand.point), held.key[0]
        if not held.moved:
            if self.devices[name].kind == "dial" and self.placed(name):
                turned = _twist(hand.turn, held.turn)
                held.turning = held.turning or abs(turned) > CIRCUIT_TWIST_DEG
                if held.turning:
                    self.state.turned[name] = min(max(held.share - turned / CIRCUIT_TURN_DEG, 0.0), 1.0)
                    self.work_out()
                    return
            held.moved = np.linalg.norm(at - held.start) * self.pose.scale > CIRCUIT_AIM_CM
            if not held.moved:
                return
            self.state.pressed -= {name, self.knob_of(name)}
            for lead in self.leads(held.key):  # out of its holes: what it carried stops
                self.holes.pop(lead, None)
            self.work_out()
        share = WORKSHOP_FINE if self.fine else 1
        x, y = held.start + held.offset + (at - held.start) * share
        quarter = held.aims[-1][1][2] if held.aims else held.quarter
        if held.key[1] is None:
            turned = _twist(hand.turn, held.turn) - 90 * (quarter - held.quarter)
            if abs(turned) > CIRCUIT_QUARTER_DEG:
                quarter += int(math.copysign(1, turned))
        holes = self._fit(held.key, x, y, quarter)
        if holes is not None and held.aims and held.aims[-1][2] and held.aims[-1][1][2] == quarter:
            was = held.aims[-1][2]  # between two holes it stays with the one it had
            lead = next(iter(holes))
            near, kept = (math.hypot(*np.subtract(HOLES[some[lead]], (x, y))) for some in (holes, was))
            if kept - near < CIRCUIT_STICK * PITCH:
                holes = was
        held.aims.append((now, (x, y, quarter), holes))
        while now - held.aims[0][0] > WORKSHOP_LET_GO_S + 1e-6:
            held.aims.popleft()
        self.spots[held.key] = (x, y, quarter)

    def _drop(self, now, track):
        held = self._in_hand.pop(track, None)
        thing, since = self._presses.pop(track, (None, 0.0))
        if thing in self.state.pressed:
            self.state.pressed.discard(thing)
            self.work_out()
            return
        if held is not None and held.turning:
            self._layouts.append(held.before)
            return
        if held is None or not held.moved:
            if thing is not None and (held is None or now - since <= WORKSHOP_TAP_S):
                owner = thing.rsplit(" in ", 1)[-1]
                if self.burnt_in(owner):
                    self._news.append((self.asking.renew(owner), False))
                else:
                    self.throw(thing)
            return
        self._layouts.append(held.before)
        _, (x, y, quarter), holes = held.aims[0] if held.aims else (now, self.spots[held.key], None)
        name = held.key[0]
        if self.lesson is None and name not in self.bodies and holes is None and in_box(x, y):
            self.remove(name)
            self.work_out()
            return
        beside = holes is None and not _over_board(x, y)
        if beside:  # it falls to the mat where it was seen
            eye = self._in_model(self.eye)
            share = (eye[2] - lies(base_of(name))[1]) / eye[2]
            x, y = eye[:2] + (np.array((x, y)) - eye[:2]) * share
        self._plug(held, holes, (float(x), float(y), quarter), beside)

    def _plug(self, held, holes, spot, beside):
        key, before = held.key, held.before
        if holes is None and not beside:
            was = {lead: hole for lead, hole in before["holes"].items() if lead in self.leads(key)}
            self.put(key, was or None, self.home(key) if held.new else before["spots"][key])
            self._news.append((f"The {key[0]} does not fit there. It is "
                               f"{'on the mat' if held.new else 'back where it was'}", False))
        else:
            if holes is None and on_glass(self.in_scene((*spot[:2], MAT)), self.eye)[1] > CARD_LOW:
                spot = self.home(key)  # it would lie behind the card
            self.put(key, holes, spot)
            nodes = [strip(hole)[0] for hole in (holes or {}).values()]
            if len(nodes) > 1 and len(set(nodes)) == 1:
                self._news.append((f"All the legs of the {key[0]} are in the same five holes. Those are joined inside "
                                   "the board, so the current goes past it, not through", True))
        self.work_out()

    def throw(self, thing):
        """Works what a short pinch works: the battery's switch, one on the board, or what a meter measures."""
        self.remember()
        kind = self.thing(thing).kind
        if kind in ("battery", "supply"):
            self.state.on = not self.state.on
        elif kind == "meter":
            modes, now = METER_MODES, self.state.turned.get(thing, "volts")
            self.state.turned[thing] = modes[(modes.index(now) + 1) % len(modes)]
            self.trace.pop(thing, None)
        elif kind == "switch":
            ends = self.thing(thing).ends
            other = self.state.thrown.get(thing, ends[0]) == ends[0]
            self.state.thrown[thing] = ends[-1] if other else ends[0]
        self.work_out()

    def remember(self, layout=None):
        """How it was before something changes, for undo: as it is now, or that layout."""
        self._layouts.append(layout or self.layout())

    def load(self, board, source):
        """Puts a program on an Arduino, to be compiled."""
        self.remember()
        self.state.turned[board] = source

    def press(self, name, now, seconds):
        """Holds a button down, or a motor still, for so long."""
        self.state.pressed.add(name)
        self._let_up.append((name, now + seconds))
        self.work_out()

    # What comes of it

    def in_circuit(self, name):
        """Whether a thing is in the board, or in a module that is."""
        return self.placed(name.rsplit(" in ", 1)[-1])

    def knob_of(self, module):
        """The button or switch in a module that a short pinch on it works, its first, or None."""
        return next((name for name, device in self.inner.items()
                     if device.kind in ("button", "switch") and name.endswith(f" in {module}")), None)

    def burnt_in(self, name):
        """What is burnt out of a thing: itself, or what is in it."""
        return {one for one in self.state.burnt if one == name or one.endswith(f" in {name}")}

    def work_out(self):
        self.circuit = expand(self.used(), self.nodes())  # what the simulator is given, modules opened up
        self.live.forget((self.devices.keys() | self.inner.keys()) - {device.name for device in self.circuit[0]})
        try:
            self.readings = self._read(self.live.settle(*self.circuit, self.state))
            self.unsolved = False
        except RuntimeError:
            self._no_answer()

    def _read(self, solved):
        """The readings, with those of each module as a whole: the volts across its supply and the amps in at plus."""
        for name, device in self.devices.items():
            if device.kind != "module":
                continue
            for pin in device.ends:
                if (f"{pin} of {name}", "one end") in solved.at:
                    solved.at[name, pin] = solved.at[f"{pin} of {name}", "one end"]
            if (name, "plus") in solved.at and (name, "minus") in solved.at:
                solved[name] = Reading(solved.at[name, "plus"] - solved.at[name, "minus"],
                                       solved[f"plus of {name}"].amps)
        return solved

    def _no_answer(self):
        if not self.unsolved:
            self._news.append(("The simulator finds no answer for this circuit. What you see is from before the last "
                               "change", True))
        self.unsolved, self.live.moving = True, False
        missing = {device.name: NOTHING for device in self.circuit[0] if device.name not in self.readings}
        self.readings.update(missing)

    def reading(self, name):
        return self.readings.get(name, NOTHING)

    def advance(self, now, dt):
        super().advance(now, dt)
        for name, when in [one for one in self._let_up if now >= one[1]]:
            self._let_up.remove((name, when))
            self.state.pressed.discard(name)
            self.work_out()
        self.pose = self.view.advance(dt, self.pose)
        self._sense(dt)
        self._news.extend((words, True) for words in self.boards.want(self.programs()))
        on_bench = dt * self.pace
        if on_bench:
            self._clock += on_bench
            if self.live.moving:
                try:
                    self.readings = self._read(self.live.step(*self.circuit, self.state, on_bench))
                except RuntimeError:
                    self._no_answer()
            if self.on_floor:
                self._drive(on_bench)
            for name in self._heat.warm(self.circuit[0], self.readings, on_bench):
                self._burn(now, name)
            self._measure()
        for name, device in self.things():
            if device.kind == "led":
                amps = 0.0 if name in self.state.burnt else self.live.average.get(name, self.reading(name).amps)
                lit, came_on = self._blinks.get(name, (False, ()))
                if amps > CIRCUIT_LIT_A and not lit:
                    came_on = (*came_on, self._clock)[-3:]
                self._blinks[name] = amps > CIRCUIT_LIT_A, came_on
                was = self._bright.get(name, 0.0)
                self._bright[name] = was + (amps - was) * (1 - math.exp(-dt / _EYE_S))
            elif device.kind == "motor":  # drawn slower than it is, or it would seem to stand
                speed = self.state.memory.get(name, 0.0)
                self._fans[name] = self._fans.get(name, 0.0) + math.copysign(min(abs(speed) / 25, 30), speed) * on_bench
        if now - self._kept_at >= _KEPT_EVERY_S and self.pace and not self._in_hand:
            self._kept_at = now
            self._kept.append((now, self.layout(), _copied(self.state.memory), set(self.state.burnt),
                               dict(self._heat.share), self.floor.body.kept()))
        self._ease(dt)
        if self.on_floor:
            self.floor.advance(dt)

    def _drive(self, seconds):
        """The motors turn the robot's wheels, and how fast those turn is how fast the motors do."""
        amps = {name: self.live.average.get(name, self.reading(name).amps) for name in self.floor.motors()}
        turns = self.floor.drive(amps, self.state.pressed, seconds)
        self.state.memory.update({name: speed for name, speed in turns.items() if name in self.state.memory})
        self.live.moving = self.live.moving or bool(self.state.memory.keys() & turns.keys())

    def _sense(self, dt):
        """What hands and words do to the sensors."""
        changed = False
        for name, device in self.things():
            if device.kind == "light sensor":
                kept, goal, soon, least = self.state.light, 1.0, _COVERS_S, 0.004
                if name in self._near | self.covered:
                    goal = _COVERED
                was = kept.get(name, 1.0)
            elif device.kind == "temperature sensor":
                kept, soon, least = self.state.warm, _WARMS_S, 0.05
                goal = _HOT_C if name in self.warmed else _HAND_C if name in self._near else _ROOM_C
                was = kept.get(name, _ROOM_C)
            else:
                if device.kind == "distance sensor":
                    there = self.floor.far(name) if self.on_floor else None
                    self.state.far[name] = self._before.get(name, self.put_before.get(
                        name, FAR_CM if there is None else there))
                continue
            if abs(goal - was) > least:
                kept[name] = was + (goal - was) * (1 - math.exp(-dt / soon))
                changed = True
        if changed:
            self.work_out()

    def _burn(self, now, name):
        reading, kind = self.readings[name], self.thing(name).kind
        self.state.burnt.add(name)
        self.gone[name] = now
        if self.lesson is not None:
            self.lesson.burnt_out(name, reading.amps)
        aloud = self.lesson is None or self.lesson.step.alone  # else the lesson says it
        went = f"The {name} burnt out. {amps_in_words(reading.amps)} went through it, and "
        self._news.append(({
            "led": f"{went}it is made for {LED_RATED_A * 1000:.0f} milliamps",
            "resistor": f"{went}it can take a quarter of a watt and got {reading.watts:.1f}",
            "electrolytic": f"The {name} popped. It was in the wrong way round: its plus has to be the higher side",
            "arduino": f"The {name} is gone. One of its pins got more than 5 volts, or less than nothing",
            "servo": f"The {name} burnt out. It got {reading.volts:.1f} volts, and 6 is what it is made for",
            "distance sensor": f"The {name} burnt out. It got {reading.volts:.1f} volts, and 5 is what it is made for",
            "driver": f"{went}it is made for half of that. A motor that is held still takes the most",
            "meter": f"The fuse of the {name} went. Measuring amps, it is like a plain wire, so it belongs in the "
            f"way of "
                     "the current and never across the battery",
        }.get(kind, f"{went}it could not lose {reading.watts:.1f} watts of heat"), aloud))
        self.work_out()

    def programs(self):
        """{Arduino: the source of its program}. One has the program it is sold with until it gets another."""
        return {name: self.state.turned.get(name, _SOLD_WITH) for name, device in self.things()
                if device.kind == "arduino"}

    def _measure(self):
        for name, device in self.devices.items():
            if device.kind == "meter" and self.placed(name):
                if (read := self.meter(name)) is not None:
                    self.trace.setdefault(name, deque(maxlen=480)).append((self._clock, read[0]))

    def meter(self, name):
        """(what a meter reads, its unit), or None: it reads nothing."""
        reading, how = self.reading(name), self.state.turned.get(name, "volts")
        if name in self.state.burnt or not all((name, end) in self.holes for end in self.devices[name].ends):
            return None
        if how != "ohms":
            return (reading.volts, "V") if how == "volts" else (reading.amps, "A")
        return (abs(reading.volts) / 1e-4, "ohm") if not self.state.on and abs(reading.volts) < 1e3 else None

    def _ease(self, dt):
        """What is drawn follows what is."""
        share = 1 - math.exp(-dt / CIRCUIT_EASE_S)
        held = {item.key: item for item in self._in_hand.values() if item.moved}
        for key, (x, y, quarter) in self.spots.items():
            lying = self._lies(key)
            up, side = self._up(key), float(lying and lies(base_of(key[0]))[0])
            if key in held:
                up, side = _LIFT, 0.0
                if held[key].aims and (holes := held[key].aims[-1][2]):
                    x, y = HOLES[next(iter(holes.values()))]
            was = self._shown[key]
            turn = (quarter * 90 - was[3] + 180) % 360 - 180
            was += np.array((x - was[0], y - was[1], up - was[2], turn, side - was[4])) * share

    def rewind(self, now, seconds):
        """Puts the bench back to how it was so many seconds ago, and stops time there. The seconds, or None."""
        back = [kept for kept in self._kept if kept[0] <= now - seconds] or list(self._kept)[:1]
        if not back or self._in_hand:
            return None
        self.remember()
        when, layout, memory, burnt, heat, room = back[-1]
        self.floor.body.back_to(room)
        while self._kept and self._kept[-1][0] >= when:
            self._kept.pop()
        self.state.burnt = set(burnt)
        self.gone = {name: at for name, at in self.gone.items() if name in burnt}
        self._heat.share = dict(heat)
        self.lay(layout)
        self.state.memory = _copied(memory)
        self.pace = 0.0
        self._known = set(self.findings())
        return now - when

    def findings(self):
        return findings(self)

    def news(self, now):
        """(What has just happened, whether to say it aloud), or None. Call once a picture, with the time."""
        found = self.findings()
        taught = self.lesson is not None and not self.lesson.step.alone
        for what in [what for what in found if what not in self._known]:
            if not (taught and what.startswith(("lit", "much", "short"))):  # the lesson says these itself
                # What blinks is not told of at each blink.
                aloud = not (what.startswith("lit") and self.live.moving)
                self._news.append((found[what], aloud))
        self._known = set(found) | {what for what in self._known if what.startswith("lit") and self.state.on}
        if self.lesson is not None and (said := self.lesson.see(now)) is not None:
            self._news.append((said, True))
        if self.lesson is not None and self.lesson.finished:
            self.learnt.add(self.lesson.course.title)
        return self._news.popleft() if self._news else None

    def smoke(self, now):
        """{name: how much, 0 to 1} of what smokes."""
        found = {name: max(0.0, 1 - (now - since) / 6) for name, since in self.gone.items()}
        for name, share in self._heat.share.items():
            if share > SMOKES_AT and self.thing(name).kind not in ("led", "meter"):
                found[name] = max(found.get(name, 0.0), (share - SMOKES_AT) / (1 - SMOKES_AT))
        return {name: share for name, share in found.items() if share > 0}

    def blinks(self, name):
        """How many seconds there are from one time an LED comes on to the next, or None: it does not blink. The first
        time is longer, as a capacitor fills from empty, and is not counted."""
        _, came_on = self._blinks.get(name, (False, ()))
        every = came_on[2] - came_on[1] if len(came_on) == 3 else 0.0
        return every if self._clock - (came_on or (0.0,))[-1] < 1.5 * every else None

    def light(self, name):
        """How brightly an LED shines, 0 to 1."""
        amps = self._bright.get(name, 0.0)
        return 0.0 if amps < LED_SEEN_A else min(1.0, (amps / LED_RATED_A) ** 0.5)

    def bars(self):
        """{what is drawn of a number display's bars: how bright} of those that are lit."""
        found = {}
        for name, device in self.things():
            if device.kind == "display" and (name, "common") in getattr(self.readings, "at", ()) and (
                    not self.unsolved):
                common = self.readings.at[name, "common"]
                for bar in "abcdefg":
                    volts = self.readings.at[name, bar] - common  # as its model, without the last ohms
                    amps = 1e-18 * math.exp(min(max(volts, 0.0) / (1.8 * 0.02585), 42))
                    if amps > LED_SEEN_A:
                        found[f"{lamp_name(name)}/{bar}"] = min(1.0, (amps / LED_MOST_A) ** 0.5)
        return found

    @property
    def buzzing(self):
        return self.pace > 0 and any(
            device.kind == "buzzer" and self.reading(name).volts >= BUZZER_V for name, device in self.things())

    # What is asked for

    def teach(self, now, title=None):
        """Begins a lesson, with what it needs on the mat: that one, or the first he has not done to the end."""
        course = next((course for course in COURSES if course.title == title), None) or next(
            (course for course in COURSES if course.title not in self.learnt), COURSES[0])
        self._in_hand.clear()
        self.lesson, self.pace, self.project, self.choosing = Lesson(self, course), 1.0, None, False
        self.editing = self.shelf = self.program = None
        self.go(False)
        self.clear(now)
        self._layouts.clear()  # nothing goes back to before it: what it needs was not on the mat then
        self._kept.clear()

    def know(self):
        """Ends the lesson: what it did not use goes back in the box."""
        self.lesson = None
        for name in [name for name in self.devices if name != "battery" and not self.placed(name)]:
            self.remove(name)
        self.work_out()

    def asked(self, command, now, hands, what):
        return self.asking.asked(command, now, hands, what)

    def undo_last(self):
        """Whether there was something to undo."""
        if not self._layouts:
            return False
        self.lay(self._layouts.pop())
        return True

    def reset(self, now):
        self.clear(now)
        self.look(now, FACING)

    def clear(self, now):
        """The board empty, the power off, and all as new."""
        self._in_hand.clear()
        self.remember()
        self.state.burnt.clear()
        self.state.memory.clear()
        self.gone.clear()
        self._heat = Heat()
        self.covered, self.warmed = set(), set()
        self.lay(self._table(self.kit()))

    def empty_bench(self):
        return self._table({})

    def lay_out(self, layout):
        """Puts a saved build on the bench, in place of what is there."""
        self.remember()
        self.state.burnt.clear()
        self.state.memory.clear()
        self.gone.clear()
        self._heat = Heat()
        self.lay(layout)

    def nearer(self, now):
        """One step in, to the middle of what is seen."""
        middle = np.zeros(2)
        self.look(now, self.view.placed(self.pose, self.eye, self._on_board((0.0, 0.0, 0.0)), middle,
                                        self.pose.scale * CIRCUIT_ZOOM_SAID))

    def look(self, now, pose):
        self.view.stop()
        self._turning, self._spin = None, np.zeros(3)
        self._glides[None] = now, WORKSHOP_APART_S, self.pose, pose

    def tapped(self, now):
        """The whole table again, or the whole room."""
        if self.on_floor:
            self.floor.look(False)
            return
        self.look(now, FACING)

    # For the picture, and for Ruby

    pointed = None, -math.inf  # the part asked after, and when

    def middle(self, name):
        """Where on the board a part is drawn, (x, y), or what is inside a module."""
        if name in self.inner:
            owner = name.rsplit(" in ", 1)[1]
            lamp = next((part for part in shape(owner) if part.name == lamp_name(name)), None)
            return self._drawn_at(owner, middle(owner) if lamp is None else lamp.vertices.mean(0)[:2])
        if name in self.bodies:
            return self.bodies[name] if not self.on_floor else tuple(
                np.zeros(2) if (at := self.floor.mount(name)) is None else at[:2, 3])
        if (name, None) not in self.spots:
            return tuple(np.mean([at[:2] for key, at in self._shown.items() if key[0] == name], axis=0))
        return self._drawn_at(name, middle(name))

    def _drawn_at(self, name, leg):
        x, y, _, degrees, _ = self._shown[name, None]
        c, s = math.cos(math.radians(degrees)), math.sin(math.radians(degrees))
        return x + leg[0] * c - leg[1] * s, y + leg[0] * s + leg[1] * c

    def end_at(self, name, end):
        """Where an end of a device is drawn, (x, y, z)."""
        if (name, end) in self.spots:
            x, y, up, *_ = self._shown[name, end]
            return x, y, up
        return *self._drawn_at(name, legs(name)[end]), self._shown[name, None][2]

    def cables(self):
        """{name: (the skin, the path along the middle)} of every wire as it lies now."""
        found = {}
        for name, device in self.devices.items():
            if name in self.bodies:
                starts = clips(base_of(name), self.bodies[name])
                if self.on_floor:
                    if (at := self.floor.mount(name)) is None:
                        continue
                    starts = starts - np.array((*self.bodies[name], 0.0))
                    starts = starts @ at[:3, :3].T + at[:3, 3]
                for end, start in zip(device.ends, starts):
                    found[f"{name}/{end}"] = cable(start, self.end_at(name, end), 2.0)
            elif device.kind == "wire":
                flat = all(self._lies((name, end)) for end in device.ends)
                found[name] = cable(*(self.end_at(name, end) for end in device.ends), flat=flat)
        return found

    def _own_place(self, part):
        """Where a piece that moves is, seen from the thing it belongs to: 4x4."""
        name, _, piece = part.partition("/")
        at, state = np.eye(4), self.state
        if piece == "slider":
            if name in self.bodies:
                at[0, 3] = 1.1 if state.on else -1.1
            else:
                ends = self.devices[name].ends
                at[0, 3] = 0.6 if state.thrown.get(name, ends[0]) == ends[-1] else -0.6
        elif piece == "cap":
            at[2, 3] = -0.45 if name in state.pressed else 0.0
        elif piece == "knob":
            at[:3, :3] = Rotation.from_euler("z", 135 - CIRCUIT_TURN_DEG * state.turned.get(name, 0.5),
                                             degrees=True).as_matrix()
            at[:3, 3] = DIAL_AT
        elif piece == "fan":
            at[:3, :3] = Rotation.from_euler("x", self._fans.get(name, 0.0)).as_matrix()
            at[:3, 3] = MOTOR_SHAFT
        elif piece == "horn":  # at 90 degrees it points away from him
            angle = state.memory.get(name, {}).get("angle", 90.0)
            at[:3, :3] = Rotation.from_euler("z", angle - 90, degrees=True).as_matrix()
            at[:3, 3] = SERVO_SHAFT
        return at

    def matrices(self):
        board, inside = self.board().matrix(), self.seen_inside()
        placed = {part.name: board for part in board_parts() if inside or "/strip " not in part.name}
        if self.on_floor:
            placed.update(self.floor.matrices())
        elif self.lesson is None:
            box = f"box {self.drawer}"
            placed.update({part.name: board for part in box_parts(self.page) if part.name in (box, "box/walls")})
            placed.update({name: board @ at for name, at in sample_places(self.page).items()
                           if name.startswith(f"{box}:")})
        for name, device in self.devices.items():
            at = np.eye(4)
            if name in self.bodies and self.on_floor:
                if (at := self.floor.mount(name)) is None:
                    continue
            elif name in self.bodies:
                at[:2, 3] = self.bodies[name]
            elif device.kind != "wire":
                x, y, up, degrees, side = self._shown[name, None]
                at[:3, :3] = Rotation.from_euler("ZX", (degrees, -90 * side), degrees=True).as_matrix()
                at[:3, 3] = x, y, up
            at = board @ at
            for part in shape(name):
                placed[part.name] = at @ self._own_place(part.name) if part.name.endswith(
                    ("slider", "cap", "knob", "fan", "horn")) else at
        for name, (_, path) in self.cables().items():
            placed[name] = board
            for end, last, before in (("start", 0, 2), ("finish", -1, -3)):
                if (tip := f"{name}/{end}") in placed:
                    placed[tip] = board @ _pointing(path[last], path[last] - path[before])
        return placed

    def glow(self, now, hands):
        """{what is drawn: how brightly}."""
        marked = {held.key[0]: held.key for held in self._in_hand.values()}
        found = {part.name: 2.0 * self.light(name) for name, device in self.devices.items() if device.kind == "led"
                 for part in shape(name)}
        found.update({lamp_name(name): 2.0 * self.light(name) for name, device in self.inner.items()
                      if device.kind == "led"})
        found.update({f"{name}/light": 1.6 for name, device in self.devices.items() if device.kind == "arduino"
                      and self.state.memory.get(name, {}).get("pins", ())[13:14] == ("high",)})
        found.update(dict.fromkeys(self.colours(), 0.6))
        found.update({bar: 1.5 * share for bar, share in self.bars().items()})
        samples = set()
        if self.on_floor:
            on = [*self.floor.held().values(), *(self.floor.near(hand.point) for hand in hands.values()
                                                 if not hand.pinched)]
            found.update({part: 0.8 for what in on if what for part in self.floor.glows(what)})
            hands = {}
        for hand in hands.values():
            if not hand.pinched and (key := self._nearest(hand.point)) is not None:
                if key[0] == "box":
                    samples.add(f"box {self.drawer}:{key[1]}")
                else:
                    marked.setdefault(key if isinstance(key, str) else key[0], key)
        for name in sample_places(self.page) if samples else ():
            if name.split("/")[0] in samples:
                found[name] = 0.8
        if self.lesson is not None and not self._in_hand:
            for name in self.lesson.step.lit:
                marked.setdefault(name, (name, None))
        name, when = self.pointed
        if now - when < 4 and name in (BOARD, *self.devices):
            marked.setdefault(name, (name, None))
        for name, key in marked.items():
            for part in shape(name) if name != BOARD else board_parts()[1:2]:
                whole = isinstance(key, str) or key[1] is None or name not in self.bodies
                if whole or part.name.split("/")[-1] == key[1]:
                    found[part.name] = found.get(part.name, 0.0) + 0.8
        return found

    def held_parts(self):
        return [held.key[0] for held in self._in_hand.values()]

    def empty_place(self):
        return {}

    def seen_inside(self):
        """Whether the strips in the board show: asked for, or the lesson is about them."""
        return self.inside or self.lesson is not None and self.lesson.step.inside

    def behind_battery(self, points):
        """Which of some points on the board, (x, y, z), the battery hides."""
        eye = self._in_model(self.eye)
        share = (eye[2] - BATTERY_TOP) / (eye[2] - points[:, 2])
        across, up = np.abs(eye[:2] + (points[:, :2] - eye[:2]) * share[:, None] - BATTERY_AT).T
        return (points[:, 2] < BATTERY_TOP) & (across < BATTERY_HALF[0]) & (up < BATTERY_HALF[1])

    def board(self):
        """Where the board is: on the table, or on the robot."""
        return self.floor.board() if self.on_floor else self.pose

    def in_scene(self, at):
        """Where a point on the board, (x, y, z), is in the scene."""
        pose = self.board()
        return pose.position + pose.scale * pose.turn.apply(at)

    def out(self):
        return {name for name in self.devices if not self.placed(name)}

    def part_at(self, point):
        if self.on_floor:
            return self.floor.near(point)
        key = self._nearest(point)
        if key is None or isinstance(key, str):
            return key
        return (drawers()[key[1]][0] if isinstance(key[1], int) else key[1]) if key[0] == "box" else key[0]

    def part_of(self, track):
        if self.on_floor:
            return self.floor.held().get(track)
        return self._in_hand[track].key[0] if track in self._in_hand else None

    def under_hand(self, hands):
        return next((part for part in [*self.held_parts(), *(self.part_at(hand.point) for hand in hands.values())]
                     if part in self.devices), None)

    def aims(self):
        """The holes that what is held would go into if let go now, {lead: hole}."""
        found = {}
        for held in self._in_hand.values():
            if held.aims and held.aims[-1][2]:
                found.update(held.aims[-1][2])
        return found

    def says(self, name, pinched):
        """The words beside a hand that is on a part, or has it."""
        if self.on_floor:
            return self.floor.says(name, pinched)
        device = self.devices.get(name)
        if device is None:  # in the box
            return name if kind_of(name) is None else f"{name}: pinch to take one"
        if pinched:
            if device.kind == "dial" and self.placed(name) and any(held.key[0] == name and not held.moved
                                                                  for held in self._in_hand.values()):
                return f"{name}: {100 * self.state.turned.get(name, 0.5):.0f} percent"
            aims = [(end, hole) for (other, end), hole in self.aims().items() if other == name]
            if not aims:
                return name
            where = ", ".join(f"{end} {hole_name(hole)}" for end, hole in aims[:3])
            nodes = self.nodes()
            with_ = sorted({f"{d} {e}" for _, hole in aims for (d, e), node in nodes.items()
                            if node == strip(hole)[0] and d != name})
            return where + (f"  joins {' and '.join(with_[:3])}" if with_ else "")
        if burnt := self.burnt_in(name):
            return f"{min(burnt)}: burnt out"
        reading = self.reading(name)
        if name == "battery":
            return f"battery: {'on' if self.state.on else 'off'}, {amps_in_words(reading.amps, 'mA')}"
        if not self.placed(name):
            return name
        if device.kind == "servo":
            return f"{name}: at {self.state.memory[name]['angle']:.0f} degrees"
        if device.kind == "distance sensor":
            return f"{name}: {self.state.far.get(name, FAR_CM):.0f} cm"
        return f"{name}: {abs(reading.volts):.1f} V, {amps_in_words(abs(reading.amps), 'mA')}"

    def colours(self):
        """{what is drawn: RGB} of the strips in the board that something is in, by how many volts they have, and of the
        bars of a number display that are lit."""
        found = {bar: (1.0, 0.12, 0.06) for bar in self.bars()}
        if self.seen_inside():
            volts = levels(self) if self.state.on else {}
            low, high = np.array((0.15, 0.35, 0.85)), np.array((0.90, 0.16, 0.10))
            found.update({strip_name(node): tuple(low + (high - low) * min(max(volts[node] / 9.0, 0.0), 1.0))
                          if node in volts else (0.95, 0.62, 0.15) for node in set(self.nodes().values())})
        return found

    def fed_by(self):
        """The battery or supply that volts are counted from."""
        return source(*self.circuit).name

    def supplies(self):
        return [name for name, device in self.devices.items() if is_source(device)]

    def told(self):
        return {**told(self), "lessons": {course.title: "done" if course.title in self.learnt else "not yet"
                                          for course in COURSES}}


def hole_name(hole):
    column, row = hole
    return f"{row}{column}"


def _copied(memory):
    return {name: dict(kept) if isinstance(kept, dict) else kept for name, kept in memory.items()}


def _within(at, box):
    left, low, right, high = box
    return left <= at[0] <= right and low <= at[1] <= high


def _over_board(x, y):
    return abs(x) < WIDE / 2 + 1 and abs(y) < HIGH / 2 + 1


def _pointing(at, way):
    """The place of something made along z, for it to go from a point in a direction."""
    z = way / max(float(np.linalg.norm(way)), 1e-9)
    x = np.cross((0.0, 1.0, 0.0) if abs(z[1]) < 0.9 else (1.0, 0.0, 0.0), z)
    x /= np.linalg.norm(x)
    placed = np.eye(4)
    placed[:3, :3], placed[:3, 3] = np.column_stack((x, np.cross(z, x), z)), at
    return placed
