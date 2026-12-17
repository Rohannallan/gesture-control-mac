"""What the hands and words do on the electronics bench, and what comes of it.

A pinch takes the nearest leg or wire end, or a part by its body. It goes to the hole he sees it over, however far his
hand is from the screen, and the hole is shown before he lets go. Each hand can have one. A pinch on none of them
holds the whole board, as with any model. A short pinch on the battery or the switch throws it.

The board is always live: every change is worked out by the simulator (circuit.py) as it is made, and what it says is
what is lit, gets hot or burns.
"""

import math
from collections import deque
from dataclasses import dataclass, field, replace

import numpy as np
from scipy.spatial.transform import Rotation

from gesture_control.assembly import Pose
from gesture_control.circuit import (
    BATTERY_V,
    LED_MOST_A,
    LED_RATED_A,
    LED_REVERSE_V,
    LED_SEEN_A,
    RESISTOR_MOST_W,
    SHORT_A,
    SMOKES_AT,
    Heat,
    State,
    solve,
)
from gesture_control.circuit_parts import (
    BATTERY_AT,
    BATTERY_TOP,
    BOARD,
    BY_NAME,
    CLIPS,
    COLUMNS,
    DEVICES,
    HOLES,
    LIES,
    MM,
    PITCH,
    TRAY,
    about,
    cable,
    legs,
    parts,
    strip,
    strip_name,
)
from gesture_control.circuit_lesson import Lesson
from gesture_control.config import (
    CIRCUIT_EASE_S,
    CIRCUIT_QUARTER_DEG,
    CIRCUIT_STICK,
    CIRCUIT_TAKE_CM,
    WORKSHOP_APART_S,
    WORKSHOP_FINE,
    WORKSHOP_LET_GO_S,
    WORKSHOP_TAP_S,
)
from gesture_control.manipulate import Workshop
from gesture_control.viewpoint import on_glass

NAMES = (BOARD, *BY_NAME)
FACING = Pose(np.array((0.0, -1.2, 0.0)), Rotation.from_euler("x", -24, degrees=True), 0.95)
_UNDO = 50
_LIFT = 1.6  # cm above the board while it is held
_TOP = 10.5  # cm up the mat: what is laid higher is hidden by the card
_LARGE = 2.2  # how large the board is when one part is zoomed into
# Where what can be pinched on the screen is: left, low, right, high, in halves of the screen's height from its middle.
BUTTONS = {
    "next": (0.62, 0.46, 0.94, 0.56),
    "expert": (0.62, 0.84, 0.94, 0.92),
    "lesson": (0.62, 0.84, 0.94, 0.92),
    **{f"answer {i + 1}": (-0.94 + 0.64 * i, 0.46, -0.34 + 0.64 * i, 0.56) for i in range(3)},
}
_ELSEWHERE = "That is for the machines. Here you plug things in"


@dataclass
class _Held:
    key: tuple
    offset: np.ndarray  # from the hand, on the board, to the thing's first leg
    start: np.ndarray  # where the hand was
    turn: object  # the palm's turn then, or None
    quarter: int
    since: float
    before: dict  # the layout, for undo and for a drop that cannot be
    aims: deque = field(default_factory=deque)  # (time, (x, y, quarter), the holes or None)
    moved: bool = False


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

    def __init__(self):
        self.drawn = parts()
        super().__init__([part for part in self.drawn if part.name == BOARD])
        self.solid, self.pose = True, FACING
        self.state = State()
        self.spots = {
            key: (*at, 0) for key, at in TRAY.items()
        }  # what can be taken -> where it is: x, y, quarter turns
        self.holes = {}  # (device, end) -> the hole it is in
        self._shown = {
            key: np.array((*at, LIES[BY_NAME[key[0]].kind][1], 0.0, float(LIES[BY_NAME[key[0]].kind][0])))
            for key, at in TRAY.items()
        }  # as drawn: x, y, up, degrees, and how far on its side, 0 to 1
        self._in_hand = {}  # track -> _Held
        self._presses = {}  # track -> (the thing that a short pinch throws, when, where)
        self._layouts = deque(maxlen=_UNDO)
        self._heat, self._news, self._known = Heat(), deque(), set()
        self.gone = {}  # what burnt out -> when, for its smoke
        self.readings = {}
        self.lesson = None  # the Lesson he is in, or None: he knows his way, and has the instruments
        self.inside = False  # the board is shown with the strips in it
        self._on_button, self._last_pinched = set(), set()  # the hands whose pinch was on a button, or was anywhere
        self._work_out()

    # What is where

    def _leads(self, key):
        """{(device, end): (x, y) from the first leg} of what is taken as one."""
        name, end = key
        return {(name, end): (0.0, 0.0)} if end is not None else {(name, e): at for e, at in legs(name).items()}

    def _key(self, name):
        return next(key for key in self.spots if key[0] == name)

    def placed(self, name):
        return any(device == name for device, _ in self.holes)

    def nodes(self):
        return {lead: strip(hole)[0] for lead, hole in self.holes.items()}

    def _fit(self, key, x, y, quarter, reach=1.2):
        """The free holes nearest to where a thing is, {lead: hole}, or None: it is beside the board, or they are
        taken."""
        taken = {hole for lead, hole in self.holes.items() if lead not in self._leads(key)}
        for held in self._in_hand.values():
            if held.key != key and held.aims and held.aims[-1][2]:
                taken |= set(held.aims[-1][2].values())
        wanted = {lead: np.add((x, y), _turned(at, quarter)) for lead, at in self._leads(key).items()}
        first = next(iter(wanted))
        by_place = {(round(hx / PITCH * 2), round(hy / PITCH * 2)): hole for hole, (hx, hy) in HOLES.items()}
        best = None
        for hole, at in HOLES.items():
            away = math.hypot(at[0] - wanted[first][0], at[1] - wanted[first][1])
            if away > reach * PITCH or hole in taken or best is not None and away >= best[0]:
                continue
            found = {}
            for lead, leg in self._leads(key).items():
                lx, ly = np.add(at, _turned(leg, quarter))
                found[lead] = by_place.get((round(lx / PITCH * 2), round(ly / PITCH * 2)))
            if None not in found.values() and not taken & set(found.values()):
                best = away, found
        return None if best is None else best[1]

    def _put(self, key, holes=None, spot=None):
        """Plugs a thing into `holes`, or lays it at `spot`."""
        for lead in self._leads(key):
            self.holes.pop(lead, None)
        if holes is not None:
            self.holes.update(holes)
            spot = (*HOLES[next(iter(holes.values()))], self.spots[key][2] if spot is None else spot[2])
        self.spots[key] = spot

    def _layout(self):
        return {
            "spots": dict(self.spots),
            "holes": dict(self.holes),
            "on": self.state.on,
            "thrown": dict(self.state.thrown),
        }

    def _lay(self, layout):
        self.spots, self.holes = dict(layout["spots"]), dict(layout["holes"])
        self.state.on, self.state.thrown = layout["on"], dict(layout["thrown"])

    def _lies(self, key):
        """Whether it is on the mat, and not in the board or a hand."""
        return not any(lead in self.holes for lead in self._leads(key)) and not any(
            held.key == key and held.moved for held in self._in_hand.values())

    def lying(self):
        """What can be taken from the mat where it lay at first."""
        return {key for key, at in TRAY.items() if self._lies(key) and self.spots[key][:2] == at}

    def _up(self, key):
        """How far up from the board's face its first leg is, when no hand has it."""
        return LIES[BY_NAME[key[0]].kind][1] if self._lies(key) else 0.0

    # The hands

    def buttons(self):
        """The names in BUTTONS of those that are there now."""
        if self.lesson is None:
            return ("lesson",)
        step = self.lesson.step
        first = [f"answer {i + 1}" for i in range(len(step.asks))] or (["next"] if step.done is None else [])
        return (*first, "expert")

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
        """What a pinch at `point` would take: a key of `spots`, "battery" to switch it, or None."""
        best = None
        most = CIRCUIT_TAKE_CM / self.pose.scale
        for key, (x, y, quarter) in self.spots.items():
            if any(held.key == key for held in self._in_hand.values()):
                continue
            at = self._on_board(point, self._up(key))
            legs_, body = self._leads(key).values(), (0.0, LIES[BY_NAME[key[0]].kind][2] if self._lies(key) else 0.0)
            away = math.inf
            for by in ((0.0, 0.0), body):  # by its legs, or by its body beside them
                ends = [np.add((x, y), _turned(np.add(leg, by), quarter)) for leg in legs_]
                away = min(away, _from_line(at, ends[0], ends[-1]), *(float(np.linalg.norm(at - end)) for end in ends))
            if away <= most and (best is None or away < best[0]):
                best = away, key
        if best is not None:
            return best[1]
        across, up = np.abs(self._on_board(point, BATTERY_TOP) - BATTERY_AT)
        return "battery" if across < 13.3 * MM and up < 24 * MM else None

    def hands(self, now, dt, hands):
        rest = {}
        for track, hand in hands.items():
            if hand.pinched and (track in self._on_button or track not in self._last_pinched
                                 and (button := self.button_at(hand.point)) is not None):
                if track not in self._on_button:
                    self._on_button.add(track)
                    self._pressed(now, button)
                continue
            self._on_button.discard(track)
            mine = track in self._in_hand or track in self._presses
            if hand.pinched and not mine and track not in self._held and (key := self._nearest(hand.point)) is not None:
                self._take_up(now, track, hand, key)
                mine = True
            if mine and hand.pinched:
                if track in self._in_hand and hand.seen:
                    self._carry(now, self._in_hand[track], hand)
            else:
                rest[track] = replace(hand, pulling=False)
        for track in [*self._presses.keys() | self._in_hand.keys()]:
            if track not in hands or not hands[track].pinched:
                self._drop(now, track)
        self._last_pinched = {track for track, hand in hands.items() if hand.pinched}
        super().hands(now, dt, rest)

    def _pressed(self, now, button):
        command, _, which = button.partition(" ")
        said = self.asked(command, now, {}, which or None)
        if said is not None:
            self._news.append((said, False))

    def _take_up(self, now, track, hand, key):
        name = key if key == "battery" else key[0]
        if key == "battery" or name == "switch" or name in self.state.burnt:
            self._presses[track] = name, now, np.array(hand.point)
        if key != "battery":
            x, y, quarter = self.spots[key]
            at = self._on_board(hand.point)
            offset = (x, y) - self._on_board(hand.point, self._up(key))
            if self._lies(key) and LIES[BY_NAME[name].kind][0]:  # it stands up in the hand, its legs under it
                way = np.array(_turned((1.0, 0.0), quarter))
                offset = way * (offset @ way)
            self._in_hand[track] = _Held(key, offset, at, hand.turn, quarter, now, self._layout())

    def _carry(self, now, held, hand):
        at = self._on_board(hand.point)
        if not held.moved:
            held.moved = np.linalg.norm(at - held.start) * self.pose.scale > PITCH / 2
            if not held.moved:
                return
            for lead in self._leads(held.key):  # out of its holes: what it carried stops
                self.holes.pop(lead, None)
            self._work_out()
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
        thing, since, _ = self._presses.pop(track, (None, 0.0, None))
        if held is None or not held.moved:
            if thing is not None and (held is None or now - since <= WORKSHOP_TAP_S):
                if thing in self.state.burnt:
                    self._news.append((self._do_on(now, thing), False))
                else:
                    self.throw(thing)
            return
        self._layouts.append(held.before)
        _, (x, y, quarter), holes = held.aims[0] if held.aims else (now, self.spots[held.key], None)
        beside = holes is None and not _over_board(x, y)
        if beside:  # it falls to the mat where it was seen
            eye = self._in_model(self.eye)
            share = (eye[2] - LIES[BY_NAME[held.key[0]].kind][1]) / eye[2]
            x, y = eye[:2] + (np.array((x, y)) - eye[:2]) * share
        self._plug(held.key, holes, (float(x), float(y), quarter), held.before, beside)

    def _plug(self, key, holes, spot, before, beside):
        if holes is None and not beside:
            was = {lead: hole for lead, hole in before["holes"].items() if lead in self._leads(key)}
            self._put(key, was or None, before["spots"][key])
            self._news.append((f"The {key[0]} does not fit there. It is back where it was", False))
        else:
            if holes is None and spot[1] > _TOP:
                spot = (*TRAY[key], 0)  # it would lie behind the card
            self._put(key, holes, spot)
            nodes = [strip(hole)[0] for hole in (holes or {}).values()]
            if len(nodes) > 1 and len(set(nodes)) == 1:
                self._news.append(
                    (
                        f"All the legs of the {key[0]} are in the same five holes. Those are joined inside "
                        "the board, so the current goes past it, not through",
                        True,
                    )
                )
        self._work_out()

    def throw(self, thing):
        """Slides the battery's switch, or the one on the board, to the other side."""
        self._layouts.append(self._layout())
        if thing == "battery":
            self.state.on = not self.state.on
        else:
            ends = BY_NAME[thing].ends
            other = self.state.thrown.get(thing, ends[0]) == ends[0]
            self.state.thrown[thing] = ends[-1] if other else ends[0]
        self._work_out()

    # What comes of it

    def _work_out(self):
        self.readings = solve(DEVICES, self.nodes(), self.state)

    def advance(self, now, dt):
        super().advance(now, dt)
        for name in self._heat.warm(DEVICES, self.readings, dt):
            reading = self.readings[name]
            self.state.burnt.add(name)
            self.gone[name] = now
            if self.lesson is not None:
                self.lesson.burnt_out(name, reading.amps)
            made_for = (
                f"it is made for {LED_RATED_A * 1000:.0f} milliamps"
                if BY_NAME[name].kind == "led"
                else f"it can take a quarter of a watt and got {reading.watts:.1f}"
            )
            aloud = self.lesson is None or self.lesson.step.alone  # else the lesson says it
            self._news.append((f"The {name} burnt out. {_amps(reading.amps)} went through it, and {made_for}", aloud))
            self._work_out()
        share = 1 - math.exp(-dt / CIRCUIT_EASE_S)
        held = {item.key: item for item in self._in_hand.values() if item.moved}
        for key, (x, y, quarter) in self.spots.items():
            up, side = self._up(key), float(self._lies(key) and LIES[BY_NAME[key[0]].kind][0])
            if key in held:
                up, side = _LIFT, 0.0
                if held[key].aims and (holes := held[key].aims[-1][2]):
                    x, y = HOLES[next(iter(holes.values()))]
            was = self._shown[key]
            turn = (quarter * 90 - was[3] + 180) % 360 - 180
            was += np.array((x - was[0], y - was[1], up - was[2], turn, side - was[4])) * share

    def findings(self, readings=None):
        """What is worth knowing about a circuit as it is, or with these readings, the gravest first: {what: words}."""
        readings = self.readings if readings is None else readings
        found = {}
        if readings["battery"].amps > SHORT_A and not any(
            abs(readings[d.name].amps) > SHORT_A / 2 and d.kind == "led" for d in DEVICES
        ):
            found["short"] = (
                f"Short circuit. {_amps(readings['battery'].amps)} run straight from plus to minus with "
                "nothing to hold them back. A real battery gets hot. Switch it off"
            )
        for device in DEVICES:
            reading, name = readings[device.name], device.name
            if name in self.state.burnt:
                continue
            if device.kind == "led":
                if reading.amps > LED_MOST_A:
                    found[f"much {name}"] = (
                        f"The {name} gets {_amps(reading.amps)}. {LED_MOST_A * 1000:.0f} is the most "
                        "it is made for, so it will not last. More resistance would save it"
                    )
                elif reading.amps > LED_SEEN_A:
                    dim = ", so it only glows" if reading.amps < LED_RATED_A / 10 else ""
                    found[f"lit {name}"] = f"The {name} is lit: {_amps(reading.amps)}{dim}"
                elif reading.volts < -1:
                    past = (
                        f", and {LED_REVERSE_V:.0f} volts backwards is all it is made for"
                        if (reading.volts < -LED_REVERSE_V)
                        else ""
                    )
                    found[f"back {name}"] = (
                        f"The {name} is in backwards. Current goes in at the long leg only{past}. Turn it round"
                    )
            elif device.kind == "resistor" and reading.watts > RESISTOR_MOST_W:
                found[f"hot {name}"] = (
                    f"The {name} is getting hot: {reading.watts:.1f} watts, and it is made for a quarter of one"
                )
        return found

    def news(self, now):
        """(What has just happened, whether to say it aloud), or None. Call once a picture, with the time."""
        found = self.findings()
        taught = self.lesson is not None and not self.lesson.step.alone
        for what in [what for what in found if what not in self._known]:
            if not (taught and what.startswith(("lit", "much", "short"))):  # the lesson says these itself
                self._news.append((found[what], True))
        self._known = set(found)
        if self.lesson is not None and (said := self.lesson.see(now)) is not None:
            self._news.append((said, True))
        return self._news.popleft() if self._news else None

    def smoke(self, now):
        """{name: how much, 0 to 1} of what smokes."""
        found = {name: max(0.0, 1 - (now - since) / 6) for name, since in self.gone.items()}
        for name, share in self._heat.share.items():
            if share > SMOKES_AT and BY_NAME[name].kind == "resistor":
                found[name] = max(found.get(name, 0.0), (share - SMOKES_AT) / (1 - SMOKES_AT))
        return {name: share for name, share in found.items() if share > 0}

    def light(self, name):
        """How brightly an LED shines, 0 to 1."""
        amps = 0.0 if name in self.state.burnt else self.readings[name].amps
        return 0.0 if amps < LED_SEEN_A else min(1.0, (amps / LED_RATED_A) ** 0.5)

    # The way round

    def _reached(self, end):
        """The leads that current could get to from an end of the battery, going through whatever conducts."""
        nodes, reached, todo = self.nodes(), {("battery", end)}, [("battery", end)]
        while todo:
            lead = todo.pop()
            beside = [other for other in nodes if nodes.get(lead) is not None and nodes[other] == nodes[lead]]
            device = BY_NAME[lead[0]]
            if device.kind == "switch":
                joined = {device.ends[1], self.state.thrown.get(device.name, device.ends[0])}
                beside += [(device.name, other) for other in joined if lead[1] in joined]
            elif device.kind != "battery" and device.name not in self.state.burnt:
                beside += [(device.name, other) for other in device.ends]
            todo += [other for other in beside if other not in reached]
            reached.update(beside)
        return reached

    def advice(self):
        """The next thing to do, for a light that works."""
        if self.state.burnt:
            name = sorted(self.state.burnt)[0]
            return f"The {name} is burnt out. Say: give me a new {name}. First find out why it went"
        for end in ("plus", "minus"):
            if ("battery", end) not in self.holes:
                return f"Put the battery's {'red' if end == 'plus' else 'black'} lead, its {end}, into any hole"
        from_plus, nodes = self._reached("plus"), self.nodes()
        if ("battery", "minus") not in from_plus:
            alone = [
                lead
                for lead in sorted(from_plus)
                if lead in nodes and lead[0] != "battery" and sum(nodes[lead] == n for n in nodes.values()) == 1
            ]
            if not alone:
                return (
                    "After the battery's plus the way stops. Put a resistor's leg in the same five holes as the red "
                    "lead"
                )
            name, end = alone[0]
            return (
                f"The way from plus stops at the {end} of the {name}. Put the next part in the same five holes, "
                "until you are back at the black lead"
            )
        ready = self.findings(solve(DEVICES, nodes, State(True, self.state.thrown, self.state.burnt)))
        if not self.state.on:
            trouble = [words for what, words in ready.items() if not what.startswith("lit")]
            return (
                "The way round is closed. Before you switch it on, say what you think will happen"
                if not trouble
                else "The way round is closed. Look again before you switch it on: what holds the current back, and "
                "which way round is the LED?"
            )
        if trouble := [words for what, words in ready.items() if not what.startswith("lit")]:
            return trouble[0]
        if any(what.startswith("lit") for what in ready):
            return "It works. Now change one thing: another resistor, the LED round the other way, or a second LED"
        return "Current can get round, but not through an LED. Put one in its way"

    def what_if(self):
        """What the simulator says would happen if one thing were different, in words, for what is on the board."""
        nodes, on = self.nodes(), State(True, self.state.thrown, self.state.burnt)
        if ("battery", "minus") not in self._reached("plus"):
            return []
        tried = [("switched on as it is", DEVICES, nodes)]
        for device in DEVICES:
            if not self.placed(device.name):
                continue
            if device.kind == "resistor":
                for ohms in (100, 220, 470, 1000, 10_000, 0):
                    if ohms != device.ohms:
                        others = [replace(d, ohms=ohms) if d is device else d for d in DEVICES]
                        tried.append((f"a {ohms} ohm resistor" if ohms else "a plain wire", others, nodes))
                        tried[-1] = (f"{tried[-1][0]} in place of the {device.name}", *tried[-1][1:])
            elif device.kind == "led":
                (first, last) = ((device.name, end) for end in device.ends)
                swapped = {lead: at for lead, at in nodes.items() if lead not in (first, last)}
                swapped.update({a: nodes[b] for a, b in ((first, last), (last, first)) if b in nodes})
                tried.append((f"the {device.name} the other way round", DEVICES, swapped))
        told = []
        for words, devices, where in tried:
            found = solve(devices, where, on)
            lights = [
                f"{d.name} {_amps(max(found[d.name].amps, 0.0))}"
                for d in DEVICES
                if d.kind == "led" and self.placed(d.name)
            ]
            told.append(f"{words}: battery {_amps(found['battery'].amps)}" + "".join(f", {light}" for light in lights))
        return told

    # What is asked for

    def _teaching(self, command, now, what):
        """What belongs to the lesson, or to being without one."""
        if command in ("expert", "lesson"):
            if command == "expert":
                self.lesson = None
                return "Expert mode. No lesson, all the instruments. Say learner mode to be guided again"
            self.teach(now)
            return None
        if command == "inside" and self.seen_inside() and not self.inside:
            return "You are looking inside it now: each strip joins five holes"
        if command == "inside":
            self.inside = not self.inside
            return "Inside the board: each strip joins five holes" if self.inside else "The board is closed"
        if self.lesson is None:
            return "There is no lesson on. Say learner mode to begin one"
        if command == "answer":
            return self.lesson.guess(int(what) - 1)
        if command == "again":
            return self.lesson.words(self.lesson.step.why) or self.lesson.words(self.lesson.step.do)
        return getattr(self.lesson, command)()

    def teach(self, now):
        """Begins the lesson, on an empty board."""
        self.clear(now)
        self.lesson = Lesson(self)

    def asked(self, command, now, hands, what):
        """Does what a key or a word asks for here. What to say, None, or NotImplemented: it is as with any model."""
        if command in ("next", "back", "again", "help", "answer", "expert", "lesson", "inside"):
            return self._teaching(command, now, what)
        if command in ("connect", "swap", "flip", "off", "on", "put", "throw", "find", "what", "zoom"):
            whats = [] if what is None else [what] if isinstance(what, str) else list(what)
            named = [self._which(name) for name in whats] or (
                [self.under_hand(hands)] if self.under_hand(hands) else []
            )
            if not named:
                return "Say which part, or put a hand on it"
            if None in named:
                return f"There is no {whats[named.index(None)]} on this bench"
            if command not in ("find", "what", "zoom") and self._in_hand:
                return "Let go of it first"
            return getattr(self, f"_do_{command}")(now, *named)
        if command in ("run", "stop"):
            if command == "stop" and (self._turning is not None or self._spin.any()):
                self._turning, self._spin = None, np.zeros(3)
                return "Stopped"
            if self.state.on == (command == "run"):
                return f"It is {'on' if self.state.on else 'off'} already"
            self.throw("battery")
            closed = ("battery", "minus") in self._reached("plus")
            return (
                "Power off"
                if not self.state.on
                else "Power on"
                if closed
                else (f"Power on, but nothing flows. {self.advice()}")
            )
        if command == "undo":
            if self._in_hand or not self._layouts:
                return "Let go of it first" if self._in_hand else "Nothing to undo"
            self._lay(self._layouts.pop())
            self._work_out()
            return "Undone, but what is burnt stays burnt" if self.state.burnt else "Undone"
        if command == "reset":
            self.reset(now)
            if self.lesson is not None:
                self.lesson = Lesson(self)
            return "All of it is back beside the board, as new"
        if command in ("everything", "zoom out"):
            self._look(now, FACING)
            return "The whole bench"
        if command in ("turn", "keep turning", "size", "fine", "free", "straighten", "view"):
            return NotImplemented
        return _ELSEWHERE

    def _which(self, name):
        """A name from what was said: "resistor" is the one on the board, if there is only one."""
        if name in BY_NAME or name == BOARD or self._lead(name):
            return name
        kind, _, end = name.partition(" ")
        of_kind = [device for device in DEVICES if device.kind == kind and (not end or end in device.ends)]
        of_kind.sort(key=lambda device: not self.placed(device.name))
        return None if not of_kind else f"{of_kind[0].name} {end}".strip()

    def _lead(self, name):
        """(device, end) for "battery plus" or "red led long leg", or None."""
        return next(((d.name, end) for d in DEVICES for end in d.ends if name == f"{d.name} {end}"), None)

    def plug(self, key, holes, quarter):
        self._layouts.append(self._layout())
        self._put(key, holes, (0, 0, quarter))
        self._work_out()

    def find_place(self, key, lead=None, node=None):
        """(holes, quarter) for a thing: `lead` in the five holes `node`, the other legs where nothing else is, or
        with no
        `lead` all of them so. None when there is no room."""
        mine = self._leads(key)
        others = {other: at for other, at in self.nodes().items() if other not in mine}
        best = None
        for quarter in range(4 if len(mine) > 1 else 1):
            for hole, at in HOLES.items():
                holes = self._fit(key, *at, quarter, 0.1)
                if holes is None:
                    continue
                nodes = {other: strip(h)[0] for other, h in holes.items()}
                free = [n for other, n in nodes.items() if other != lead]
                if (
                    lead is not None
                    and nodes[lead] != node
                    or set(free) & set(others.values())
                    or (len(set(nodes.values())) < len(nodes))
                ):
                    continue
                # Near the middle, along the columns, and a little room between one part and the next.
                cost = (
                    sum(math.hypot(*HOLES[h]) for h in holes.values()) / len(holes)
                    + (3 if quarter % 2 else 0)
                    + sum(
                        4 for n in free for other in others.values() if n[1] == other[1] and abs(n[0] - other[0]) == 1
                    )
                )
                if best is None or cost < best[0]:
                    best = cost, holes, quarter
        return None if best is None else best[1:]

    def _do_put(self, now, name):
        if name in self.state.burnt:
            return self._do_on(now, name)
        device, end = self._lead(name) or (name, None)
        if name == BOARD or self._is_in((device, end)):
            return f"The {name} is in already"
        key = (device, None) if (device, None) in self.spots else (device, end or BY_NAME[device].ends[0])
        found = self.find_place(key)
        if found is None:
            return "There is no room for it on the board"
        self.plug(key, *found)
        return f"In: {name}"

    def _do_connect(self, now, *two):
        if len(two) != 2:
            return "Say what to connect, and what to"
        leads = []
        for name, other in zip(two, two[::-1]):
            lead = self._lead(name)
            device = lead[0] if lead else name
            if device == BOARD:
                return self._do_put(now, (self._lead(other) or (other,))[0])
            leads.append((device, lead and lead[1]))
        if leads[0][0] == leads[1][0] and None in (leads[0][1], leads[1][1]):
            return "Those are the same thing"
        before = self._layout()
        # What lies on the board stays; what is loose comes to it, and of those a wire or a battery lead comes last.
        fixed, loose = sorted(leads, key=lambda lead: (not self._is_in(lead), (lead[0], None) not in self.spots))
        if not self._is_in(fixed):
            key = (
                (fixed[0], None) if (fixed[0], None) in self.spots else (fixed[0], fixed[1] or self._free_end(fixed[0]))
            )
            found = self.find_place(key)
            if found is None:
                return "There is no room for it on the board"
            self._put(key, found[0], (0, 0, found[1]))
        fixed = fixed[0], fixed[1] or self._free_end(fixed[0])
        loose = loose[0], loose[1] or self._free_end(loose[0])
        nodes = self.nodes()
        if fixed in nodes and nodes.get(loose) == nodes[fixed]:
            self._lay(before)
            return "They are joined already"
        key = (loose[0], None) if (loose[0], None) in self.spots else loose
        if not self._is_in(loose):
            found = self.find_place(key, loose, nodes[fixed])
            if found is not None:
                self._put(key, found[0], (0, 0, found[1]))
        else:  # both are in: a wire between them
            wire = next((d for d in DEVICES if d.kind == "wire" and not self.placed(d.name)), None)
            found = None
            if wire is not None:
                for end, to in zip(wire.ends, (fixed, loose)):
                    found = self.find_place((wire.name, end), (wire.name, end), nodes[to])
                    if found is None:
                        break
                    self._put((wire.name, end), found[0], (0, 0, 0))
        if found is None:
            self._lay(before)
            return "There is no room, or no wire left, to join those"
        self._layouts.append(before)
        self._work_out()
        return f"Connected: {' '.join(fixed)} and {' '.join(loose)}"

    def _is_in(self, lead):
        name, end = lead
        return self.placed(name) if end is None or (name, None) in self.spots else lead in self.holes

    def _free_end(self, name):
        """The end of a part that nothing is joined to yet, or its first."""
        nodes, ends = self.nodes(), BY_NAME[name].ends
        free = [end for end in ends if sum(nodes.get((name, end), end) == at for at in nodes.values()) < 2]
        loose = [end for end in free if (name, end) not in nodes]
        return (loose or free or ends)[0]

    def _do_swap(self, now, *two):
        """Puts the second part where the first one is."""
        if len(two) != 2:
            return "Say what to swap, and for what"
        old, new = two if self.placed(two[0]) else two[::-1]
        if not self.placed(old) or (old, None) not in self.spots or (new, None) not in self.spots:
            return f"The {old} is not on the board" if not self.placed(old) else "Those two cannot change places"
        if len(BY_NAME[old].ends) != len(BY_NAME[new].ends) or BY_NAME[old].kind != BY_NAME[new].kind:
            return "Those two have their legs in different places. Take the one out and put the other in"
        self._layouts.append(self._layout())
        mine = [self.holes[(old, end)] for end in BY_NAME[old].ends]
        theirs = [self.holes.get((new, end)) for end in BY_NAME[new].ends]
        was, other = self.spots[(old, None)], self.spots[(new, None)]
        self._put((new, None), dict(zip(((new, end) for end in BY_NAME[new].ends), mine)), was)
        self._put(
            (old, None),
            dict(zip(((old, end) for end in BY_NAME[old].ends), theirs)) if None not in theirs else None,
            other if None not in theirs else (*TRAY[(old, None)], 0),
        )
        self._work_out()
        return f"The {new} is in, in place of the {old}"

    def _do_flip(self, now, name):
        if (name, None) not in self.spots:
            return f"The {name} has no right way round"
        if not self.placed(name):
            x, y, quarter = self.spots[(name, None)]
            self.spots[(name, None)] = x, y, quarter + 2
            return f"Turned round: {name}"
        ends = BY_NAME[name].ends
        there = [self.holes[(name, end)] for end in ends]
        self.plug(
            (name, None), {(name, end): hole for end, hole in zip(ends, there[::-1])}, self.spots[(name, None)][2] + 2
        )
        return f"Turned round: {name}"

    def _do_off(self, now, name):
        if name == BOARD:
            return "Everything is built on that"
        name, end = self._lead(name) or (name, None)
        keys = [key for key in self.spots if key[0] == name and (end is None or key[1] in (None, end))]
        if not any(lead in self.holes for key in keys for lead in self._leads(key)):
            return "It is out already"
        self._layouts.append(self._layout())
        for key in keys:
            self._put(key, None, (*TRAY[key], 0))
        self._work_out()
        return f"Out: {name}"

    def _do_on(self, now, name):
        if name not in self.state.burnt:
            return self._do_put(now, name)
        self.state.burnt.discard(name)
        self.gone.pop(name, None)
        self._work_out()
        return f"A new {name}. If nothing else is changed, it will go the same way"

    def _do_throw(self, now, name):
        if name not in ("battery", "switch"):
            return f"The {name} cannot be switched"
        self.throw(name)
        if name == "battery":
            return f"Power {'on' if self.state.on else 'off'}"
        return f"The switch is to the {self.state.thrown[name].split()[0]}"

    def _do_find(self, now, name):
        self.pointed = (self._lead(name) or (name,))[0], now
        return f"The {name} is lit up"

    def _do_what(self, now, name):
        name = (self._lead(name) or (name,))[0]
        return f"{name.capitalize()}: {about(name)}"

    def _do_zoom(self, now, name):
        name = (self._lead(name) or (name,))[0]
        x, y = (0, 0) if name == BOARD else BATTERY_AT if name == "battery" else self.middle(name)
        away = FACING.turn.apply((x, y, 0.0)) * -_LARGE
        self._look(now, Pose(away, FACING.turn, _LARGE))
        return name.capitalize()

    def _look(self, now, pose):
        self._turning, self._spin = None, np.zeros(3)
        self._glides[None] = now, WORKSHOP_APART_S, self.pose, pose

    def reset(self, now):
        self.clear(now)
        self._look(now, FACING)

    def clear(self, now):
        """Everything back beside the board, as new, and the power off."""
        self._in_hand.clear()
        self._layouts.append(self._layout())
        self._lay({"spots": {key: (*at, 0) for key, at in TRAY.items()}, "holes": {}, "on": False, "thrown": {}})
        self.state.burnt.clear()
        self.gone.clear()
        self._heat = Heat()
        self._work_out()

    def tapped(self, now):
        """Two quick pinches beside everything square the view up. They do not clear the board."""
        self._look(now, FACING)

    # For the picture, and for Ruby

    pointed = None, -math.inf  # the part asked after, and when

    def middle(self, name):
        """Where on the board a part is drawn, (x, y)."""
        shown = [self._shown[key] for key in self.spots if key[0] == name]
        if (name, None) not in self.spots:
            return tuple(np.mean([at[:2] for at in shown], axis=0))
        far = next(reversed(legs(name).values()))[0] / 2
        angle = math.radians(shown[0][3])
        return shown[0][0] + far * math.cos(angle), shown[0][1] + far * math.sin(angle)

    def end_at(self, name, end):
        """Where an end of a device is drawn, (x, y, z)."""
        if (name, end) in self.spots:
            x, y, up, *_ = self._shown[(name, end)]
            return x, y, up
        x, y, up, degrees, _ = self._shown[(name, None)]
        far, angle = legs(name)[end][0], math.radians(degrees)
        return x + far * math.cos(angle), y + far * math.sin(angle), up

    def cables(self):
        """{name: (the skin, the path along the middle)} of every wire as it lies now."""
        found = {f"battery/{end}": cable(CLIPS[end], self.end_at("battery", end), 2.0) for end in CLIPS}
        for device in DEVICES:
            if device.kind == "wire":
                flat = all(self._lies((device.name, end)) for end in device.ends)
                found[device.name] = cable(*(self.end_at(device.name, end) for end in device.ends), flat=flat)
        return found

    def matrices(self):
        board = self.pose.matrix()
        inside = self.seen_inside()
        placed = {part.name: board for part in self.drawn if inside or "/strip " not in part.name}
        for (name, end), (x, y, up, degrees, side) in self._shown.items():
            if end is None:
                at = np.eye(4)
                at[:3, :3] = Rotation.from_euler("ZX", (degrees, -90 * side), degrees=True).as_matrix()
                at[:3, 3] = x, y, up
                for part in self.drawn:
                    if part.name.split("/")[0] == name:
                        placed[part.name] = board @ at
        for name, (_, path) in self.cables().items():
            for end, last, before in (("start", 0, 2), ("finish", -1, -3)):
                if (tip := f"{name}/{end}") in placed:
                    placed[tip] = board @ _pointing(path[last], path[last] - path[before])
        ends = BY_NAME["switch"].ends
        for name, along in (
            ("battery/slider", 1.1 if self.state.on else -1.1),
            ("switch/slider", 0.6 if self.state.thrown.get("switch", ends[0]) == ends[-1] else -0.6),
        ):
            slid = np.eye(4)
            slid[0, 3] = along
            placed[name] = placed[name] @ slid
        return placed

    def glow(self, now, hands):
        """{what is drawn: how brightly}."""
        lit = {device.name: 2.0 * self.light(device.name) for device in DEVICES if device.kind == "led"}
        marked = {held.key[0]: held.key for held in self._in_hand.values()}
        for hand in hands.values():
            if not hand.pinched and (key := self._nearest(hand.point)) is not None:
                marked.setdefault("battery" if key == "battery" else key[0], key)
        if self.lesson is not None and not self._in_hand:
            for name in self.lesson.step.lit:
                marked.setdefault(name, (name, None))
        name, when = self.pointed
        if now - when < 4:
            marked.setdefault(name, (name, None))
        found, used = {}, self.colours()
        for part in self.drawn:
            name = part.name.split("/")[0]
            found[part.name] = 0.6 if part.name in used else lit.get(name, 0.0)
            if name in marked and (
                name != "battery" or marked[name] == "battery" or marked[name][1] in (None, part.name.split("/")[-1])
            ):
                found[part.name] += 0.8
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
        return (points[:, 2] < BATTERY_TOP) & (across < 13.3 * MM) & (up < 24.3 * MM)

    def in_scene(self, at):
        """Where a point on the board, (x, y, z), is in the scene."""
        return self.pose.position + self.pose.scale * self.pose.turn.apply(at)

    def out(self):
        return {name for name in BY_NAME if not self.placed(name)}

    def part_at(self, point):
        key = self._nearest(point)
        return key if key is None or key == "battery" else key[0]

    def part_of(self, track):
        return self._in_hand[track].key[0] if track in self._in_hand else None

    def under_hand(self, hands):
        return next(
            (part for part in [*self.held_parts(), *(self.part_at(hand.point) for hand in hands.values())] if part),
            None,
        )

    def aims(self):
        """The holes that what is held would go into if let go now, {lead: hole}."""
        found = {}
        for held in self._in_hand.values():
            if held.aims and held.aims[-1][2]:
                found.update(held.aims[-1][2])
        return found

    def says(self, name, pinched):
        """The words beside a hand that is on a part, or has it."""
        if pinched:
            aims = [(end, hole) for (device, end), hole in self.aims().items() if device == name]
            if not aims:
                return name
            where = ", ".join(f"{end} {row}{column}" for end, (column, row) in aims)
            nodes = self.nodes()
            with_ = sorted(
                {
                    f"{d} {e}"
                    for _, hole in aims
                    for (d, e), node in nodes.items()
                    if node == strip(hole)[0] and d != name
                }
            )
            return where + (f"  joins {' and '.join(with_)}" if with_ else "")
        if name in self.state.burnt:
            return f"{name}: burnt out"
        reading = self.readings[name]
        if name == "battery":
            return f"battery: {'on' if self.state.on else 'off'}, {_amps(reading.amps, 'mA')}"
        return f"{name}: {abs(reading.volts):.1f} V, {_amps(abs(reading.amps), 'mA')}" if self.placed(name) else name

    def colours(self):
        """{what is drawn: RGB} of the strips in the board that something is in, by how many volts they have."""
        if not self.seen_inside():
            return {}
        levels = self.levels() if self.state.on else {}
        low, high = np.array((0.15, 0.35, 0.85)), np.array((0.90, 0.16, 0.10))
        return {strip_name(node): tuple(low + (high - low) * min(max(levels[node] / BATTERY_V, 0.0), 1.0))
                if node in levels else (0.95, 0.62, 0.15) for node in set(self.nodes().values())}

    def levels(self):
        """{five holes that are joined: volts above the battery's minus} of those that something is plugged into."""
        nodes = self.nodes()
        found, todo = {}, [nodes.get(("battery", "minus"))]
        if todo[0] is None:
            return found
        found[todo[0]] = 0.0
        while todo:
            at = todo.pop()
            for device in DEVICES:
                first, last = (nodes.get((device.name, end)) for end in (device.ends[0], device.ends[-1]))
                if device.kind == "switch" or None in (first, last) or at not in (first, last):
                    continue
                other = last if at == first else first
                if other not in found:
                    volts = self.readings[device.name].volts
                    found[other] = found[at] + (volts if other == first else -volts)
                    todo.append(other)
        return found

    def told(self):
        """For Ruby's conversation model: what is built, what the simulator says of it, and of one change to it."""
        joined = {}
        for (name, end), node in self.nodes().items():
            joined.setdefault(node, []).append(f"{name} {end}")
        groups = [leads for leads in joined.values() if len(leads) > 1]
        return {
            "bench": "electronics",
            "lesson": "none: expert mode" if self.lesson is None else self.lesson.told(),
            "battery_volts": BATTERY_V,
            "power": "on" if self.state.on else "off",
            "there_is": list(NAMES),
            "on_the_board": [name for name in BY_NAME if self.placed(name)],
            "joined": groups,
            "legs_joined_to_nothing": [leads[0] for leads in joined.values() if len(leads) == 1],
            "burnt_out": sorted(self.state.burnt),
            "switch_joins_middle_to": self.state.thrown.get("switch", BY_NAME["switch"].ends[0]),
            "simulator_says_now": {
                name: f"{abs(r.volts):.2f} V, {_amps(abs(r.amps))}"
                for name, r in self.readings.items()
                if self.placed(name)
            }
            if self.state.on
            else "the power is off",
            "to_know": list(self.findings().values()),
            "next_step": self.advice() if self.lesson is None else "as the lesson has it",
            "simulator_says_if": self.what_if(),
            "columns": COLUMNS,
        }


def _over_board(x, y):
    return max(abs(x) / (25 * MM), abs(y) / (19 * MM)) < 1


def _pointing(at, way):
    """The place of something made along z, for it to go from a point in a direction."""
    z = way / max(float(np.linalg.norm(way)), 1e-9)
    x = np.cross((0.0, 1.0, 0.0) if abs(z[1]) < 0.9 else (1.0, 0.0, 0.0), z)
    x /= np.linalg.norm(x)
    placed = np.eye(4)
    placed[:3, :3], placed[:3, 3] = np.column_stack((x, np.cross(z, x), z)), at
    return placed


def _from_line(at, start, end):
    along = np.subtract(end, start)
    size = float(along @ along)
    share = 0.0 if size == 0 else min(max(float((at - start) @ along) / size, 0.0), 1.0)
    return float(np.linalg.norm(at - (start + along * share)))


def _amps(amps, small="milliamps"):
    return f"{amps:.1f} amps" if abs(amps) >= 0.5 else f"{amps * 1000:.{0 if abs(amps) >= 0.0095 else 1}f} {small}"
