"""The workbench: the model that is on it, and everything that can be asked for, by a key, a word or Ruby.

On it are the hands' Workshop, the cut, a build and its clock, and his own models. No camera, window or microphone.
"""

import json
import time
from collections import deque

from gesture_control.challenge import Build
from gesture_control import circuit_project
from gesture_control.circuit_parts import BOARD
from gesture_control.circuit_sense import advice
from gesture_control.circuit_shop import CircuitShop
from gesture_control.circuit_words import BENCH as ELECTRONICS
from gesture_control.config import ENGINE_RPM, ENGINE_RPM_STEP, WORKSHOP_POINTED_S, WORKSHOP_SAID_SIZE
from gesture_control.cutaway import Cut
from gesture_control.engine_model import engine
from gesture_control.machines import drone, jet_engine
from gesture_control.manipulate import Workshop
from gesture_control.model_file import KINDS, load

_BUILT = {"engine": engine, "jet engine": jet_engine, "drone": drone, ELECTRONICS: tuple}
_PART_WORDS = ("what", "hide", "zoom", "isolate", "off", "on", "find", "face")
_ENDS_A_BUILD = ("reset", "pull", "apart", "together", "any order", "off", "on")
_SAY = ("You can say: take the flywheel off, put it back, show me the back, make it bigger, cut it open, run it, "
        "what does this do, or undo")
_SAY_CIRCUIT = ("You can say: put the resistor in, connect the battery's plus to the resistor, flip the LED, "
                "switch it on, swap the resistor for the 100 ohm one, give me a hint, next, say that again, "
                "look inside the board, expert mode, or undo")
_SAY_EXPERT = ("You can say: give me a 4.7k resistor, put a timer chip in, connect its pin 3 to the LED, "
               "measure the LED, open the logic drawer, slow motion, rewind, save this as blinker, show my "
               "projects, export it, or undo")
_AUTOSAVE_S = 2.0


class Bench:
    def __init__(self, folder=None, builds=None, projects=None):
        self._folder, self._builds = folder, builds  # his own models; the file of the builds he has done, or None
        self._projects = projects  # where what he builds on the electronics bench is kept, or None
        self._kept = None, 0.0  # the layout that was kept last by itself, and when it was looked at
        self.picture_to = None  # where the next picture of the bench is to be saved, or None
        self.name, self.parts = "engine", engine()
        self.workshop = Workshop(self.parts)
        self.cut = self.build = None
        self.hint = None  # the part to put in or take off next, when he asked
        self.sound = True
        self._stuck = None
        self._done = deque(maxlen=4)  # what was asked for last, in words
        self._spoken_of = None, float("-inf")  # the part last named, and when: what "it" is when no hand is on one

    @property
    def names(self):
        """What can be named on the bench."""
        shop = self.workshop
        return (BOARD, *shop.devices) if isinstance(shop, CircuitShop) else tuple(shop.assembly.parts)

    def models(self):
        """{name: how to get its parts} of every model there is."""
        found = dict(_BUILT)
        if self._folder is not None and self._folder.is_dir():
            for path in sorted(self._folder.iterdir()):
                name = " ".join("".join(c if c.isalnum() else " " for c in path.stem.lower()).split())
                if path.suffix.lower() in KINDS and name:
                    found.setdefault(name, lambda path=path: load(path))
        return found

    def own_models(self):
        return [name for name in self.models() if name not in _BUILT]

    def do(self, command, now, hands, what=None):
        """Does it. What to say about it, or None."""
        said = self._do(command, now, hands, what)
        detail = f" {what[2]}" if command in ("turn", "keep turning") else f" {_listed(_several(what))}" if isinstance(
            what, (str, list, tuple)) and what else ""
        self._done.append(f"{command}{detail}" + (f" ({said})" if said else ""))
        return said

    def told(self, hands):
        """What Ruby's conversation model is told. Nothing of his own models but that one is there."""
        shop = self.workshop
        if self.name not in _BUILT:
            return {"model": "one of his own; you are not told its name or its parts", "models": list(_BUILT)}
        if isinstance(shop, CircuitShop):
            under = shop.under_hand(hands)
            return {**shop.told(), "models": list(_BUILT), "in_hand_or_under_it": under, "just_done": list(self._done)}
        told = {"model": self.name, "models": list(_BUILT),
                "parts": {name: part.about for name, part in shop.assembly.parts.items()},
                "taken_off": sorted(shop.assembly.moved), "in_hand": shop.held_parts(),
                "holding_the_whole_model": shop.mode == "hold" and not shop.held_parts(),
                "under_hand": shop.under_hand(hands), "hidden": sorted(shop.hidden), "only_shown": shop.alone,
                "last_named": self._spoken_of[0], "pulled_apart": shop.assembly.apart > 0.5,
                "turns_a_minute": round(abs(shop.speed) / 6), "cut_open": self.cut is not None,
                "real_order": shop.ordered, "build_challenge_on": self.build is not None, "just_done": list(self._done)}
        return {key: value for key, value in told.items() if value not in (None, False, [], 0)}

    def _do(self, command, now, hands, what):
        shop = self.workshop
        if isinstance(shop, CircuitShop) and command not in ("sound off", "sound on", "commands", "open", "next model"):
            if command == "hint":
                return advice(shop) if shop.lesson is None else shop.lesson.hint()
            if command in ("save", "open project", "projects", "export"):
                return self._project(command, now, what)
            said = shop.asked(command, now, hands, what)
            return act(shop, command, now, hands, what) if said is NotImplemented else said
        if command in _PART_WORDS:
            for part in _several(what):
                if part not in shop.assembly.parts:
                    return f"There is no {part} in this one"
            if what is None and command != "isolate" and shop.under_hand(hands) is None:
                part, when = self._spoken_of
                what = part if now - when <= WORKSHOP_POINTED_S and part in shop.assembly.parts else None
                if what is None and command == "zoom":
                    command, what = "size", WORKSHOP_SAID_SIZE
            elif what is not None:
                self._spoken_of = _several(what)[-1], now
        if command in ("sound off", "sound on"):
            self.sound = command == "sound on"
            return "Sound on" if self.sound else "Sound off"
        if command == "commands":
            if not isinstance(shop, CircuitShop):
                return _SAY
            return _SAY_EXPERT if shop.lesson is None else _SAY_CIRCUIT
        if command == "together" and self.cut is not None and not shop.assembly.apart and not shop.assembly.moved:
            command = "close cut"  # "close it" is the cut when nothing else is open
        if command == "find":
            if what is None:
                return "Put a hand on a part first"
            self.hint = _several(what)[0]
            return f"The {self.hint} is lit"
        if command == "open" and what == self.name:
            command = "apart"  # "open the engine", when it is here
        if command in ("open", "next model"):
            names = list(self.models())
            return self.open(what or names[(names.index(self.name) + 1) % len(names)] if self.name in names
                             else what or names[0])
        if self.build is not None and self.build.seconds is None and command in _ENDS_A_BUILD:
            return "The build is on. Say end the build first"
        if command in ("cut", "close cut"):
            self.cut = Cut() if command == "cut" else None
            return "Move an open hand to cut. Pinch to leave it there" if self.cut else "Whole again"
        if command in ("ordered", "any order"):
            shop.ordered = command == "ordered"
            return "Real order: each part comes off only when a real one could" if shop.ordered else "Any order"
        if command == "build":
            if shop.mode != "idle":
                return "Let go of it first"
            self.cut = self.hint = None
            shop.precise()
            self.build = Build(shop, now, what or "easy", time.time_ns())
            return f"Build it: {len(self.build.parts)} parts. The clock is running"
        if command == "end build":
            if self.build is None:
                return "No build is on"
            self._end_build()
            shop.reset(now)
            return "The build is over"
        if command == "hint":
            return self._hint(hands)
        return act(shop, command, now, hands, what)

    def open(self, name):
        """Puts another model on the bench. What to say about it."""
        try:
            parts = self.models()[name]()
            shop = CircuitShop() if name == ELECTRONICS else Workshop(parts)
        except (OSError, ValueError) as error:
            return f"I could not open the {name}: {error}"
        eye = self.workshop.eye
        self.name, self.parts, self.workshop = name, shop.drawn if isinstance(shop, CircuitShop) else parts, shop
        self.workshop.eye = eye
        self.cut = self.build = self.hint = self._stuck = None
        self._done.clear()
        self._spoken_of = None, float("-inf")
        if isinstance(shop, CircuitShop):
            shop.teach(time.perf_counter())
            return "The electronics bench"
        return f"The {name}: {len(parts)} part{'s' if len(parts) > 1 else ''}"

    def _project(self, command, now, what):
        """Keeps, finds, opens or writes out what is built on the electronics bench."""
        shop = self.workshop
        if self._projects is None:
            return "There is nowhere to keep projects"
        names = circuit_project.saved(self._projects)
        mine = [name for name in names if name != circuit_project.LAST]
        if command == "projects":
            return (f"Your projects: {', '.join(mine)}" if mine
                    else "No project is saved yet. Say: save this as, and a name")
        if command == "open project":
            name = circuit_project.folder_name(what or "")
            if name not in names:
                return f"There is no project called {what}" + (f". There are: {', '.join(mine)}" if mine else "")
            try:
                layout = circuit_project.load(self._projects, name)
            except ValueError as error:
                return str(error)
            shop.lesson = None
            shop.lay_out(layout)
            shop.project = None if name == circuit_project.LAST else name
            return f"Here is {name}. The power is off"
        if not any(shop.placed(name) for name in shop.devices):
            return "Nothing is on the board yet"
        name = circuit_project.folder_name(what or shop.project or "") or next(
            f"build {i}" for i in range(1, 10_000) if f"build {i}" not in names)
        if command == "save" and name in names and name != shop.project:
            return f"There is a project called {name} already. Say another name"
        try:
            if command == "save":
                circuit_project.save(self._projects, name, shop.layout())
            else:
                self.picture_to = circuit_project.export(shop, self._projects, name) / "bench.png"
        except OSError as error:
            return f"I could not write it: {error}"
        shop.project = name
        if command == "save":
            return f"Saved: {name}"
        return (f"Written to projects, {name}: a build guide, the parts list, the wiring, the circuit for KiCad "
                "and SPICE, and the bench in 3D")

    def _keep(self, now):
        """Keeps what he is building by itself, so that closing the bench loses nothing."""
        shop, (layout, looked) = self.workshop, self._kept
        if self._projects is None or shop.lesson is not None or now - looked < _AUTOSAVE_S or shop.held_parts():
            return
        new = shop.layout()
        if new != layout and shop.holes:
            circuit_project.save(self._projects, circuit_project.LAST, new)
        self._kept = new, now

    def _end_build(self):
        self.build = self.hint = None
        self.workshop.ordered = self.workshop.building = False

    def _hint(self, hands):
        shop = self.workshop
        if self.build is not None and self.build.seconds is None:
            self.hint = next((part for part in self.build.next(shop) if part not in shop.held_parts()), None)
            return "Put in what you are holding" if self.hint is None else f"Next: the {self.hint}"
        held = shop.held_parts()
        part = held[-1] if held else next((part for part in (shop.stuck_at(hand.point) for hand in hands.values())
                                           if part is not None), None) or shop.under_hand(hands)
        if part is None:
            return "Put a hand on the part you want off"
        if part in shop.assembly.moved:
            first = shop.assembly.missing(part)
            return f"Put in the {first[0]} first" if first else f"The {part} can go in"
        self.hint, *rest = shop.assembly.way_to(part)
        if not rest:
            return f"The {part} can come off now"
        return f"To take off the {part}: first the " + ", then the ".join([self.hint, *rest[:-1]])

    def step(self, now, hands):
        """After each picture's hands. (What to say, whether it is worth saying aloud), or None."""
        shop, said = self.workshop, None
        if isinstance(shop, CircuitShop):
            self._keep(now)
            return shop.news(now)
        if self.cut is not None:
            self.cut.step(shop, hands)
        stuck = shop.stuck
        if stuck is not None and stuck != self._stuck:
            self.hint = stuck[1]
            said = f"The {stuck[0]} cannot come off yet. Take off the {stuck[1]} first", True
        self._stuck = stuck
        if self.hint in shop.held_parts():
            self.hint = None
        if self.build is not None and self.build.step(now, shop):
            said = self._built(), True
            self._end_build()
        elif shop.refused is not None:
            part, first = shop.refused
            said = f"The {part} cannot go in yet. Put in the {first} first", True
        shop.refused = None
        return said

    def _built(self):
        build = self.build
        mine = {"model": self.name, "level": build.level, "parts": len(build.parts)}
        before = []
        if self._builds is not None:
            if self._builds.exists():
                rows = [json.loads(line) for line in self._builds.read_text(encoding="utf-8").splitlines()]
                before = [row["seconds"] for row in rows if mine.items() <= row.items()]
            self._builds.parent.mkdir(parents=True, exist_ok=True)
            with self._builds.open("a", encoding="utf-8") as log:
                log.write(json.dumps({**mine, "seconds": round(build.seconds, 1), "wrong": build.wrong,
                                      "when": time.strftime("%Y-%m-%d %H:%M")}) + "\n")
        wrong = "nothing out of order" if not build.wrong else f"{build.wrong} out of order"
        best = "" if not before else (". Your best yet" if build.seconds < min(before)
                                      else f". Your best is {min(before):.0f} seconds")
        return f"Built in {build.seconds:.0f} seconds, {wrong}{best}"


def _several(what):
    return [] if what is None else [what] if isinstance(what, str) else list(what)


def _listed(parts):
    return parts[0] if len(parts) == 1 else f"{', '.join(parts[:-1])} and {parts[-1]}"


def act(workshop, command, now, hands, what=None):
    """Does what a key or a word asks for. What to say about it, or None. `what`: the part, or for a turn its
    (axis, degrees, words)."""
    if command in ("turn", "keep turning", "zoom", "zoom out", "view", "size", "face") and workshop.mode != "idle":
        return "Let go of it first"
    if command == "reset":
        workshop.reset(now)
    elif command == "pull":
        workshop.pull(now)
    elif command in ("apart", "together"):
        workshop.apart(now, command == "apart")
    elif command == "undo":
        workshop.undo(now)
    elif command == "straighten":
        workshop.straighten(now)
    elif command in ("fine", "exact", "free"):
        workshop.precise(**({} if command == "free" else {command: True}))
        return {"fine": "Fine: slow, small moves", "exact": "Exact: turns in place, 15 degrees at a time",
                "free": "Normal"}[command]
    elif command == "everything":
        workshop.show_all(now)
        return "All parts"
    elif command == "zoom out":
        workshop.show_all(now)
    elif command == "stop":
        workshop.stop()
    elif command == "run":
        if not any(part.runs for part in workshop.assembly.parts.values()):
            return "Nothing in this one runs"
        workshop.run(ENGINE_RPM)
        return "Running"
    elif command in ("faster", "slower") and workshop.rpm:
        workshop.run(workshop.rpm * ENGINE_RPM_STEP ** (1 if command == "faster" else -1))
        return f"{workshop.rpm:.0f} turns a minute"
    elif command == "faster":
        return "It is not running"
    elif command == "slower":
        return act(workshop, "fine", now, hands)
    elif command == "what":
        part = what or workshop.under_hand(hands)
        return "Put a hand on a part first" if part is None else (
            f"{part.capitalize()}: {workshop.assembly.parts[part].about}")
    elif command in ("hide", "off", "on"):
        parts = _several(what or workshop.under_hand(hands))
        if not parts:
            return "Put a hand on a part first"
        if set(parts) & set(workshop.held_parts()):
            return "Let go of it first"
        if command == "hide":
            workshop.hidden = workshop.hidden | set(parts)
            return f"Hidden: {_listed(parts)}"
        went = (workshop.take_off if command == "off" else workshop.put_back)(now, parts)
        if not went:
            return "It is off already" if command == "off" else "It is in its place"
        return f"{'Off' if command == 'off' else 'Back on'}: {_listed(went)}"
    elif command == "face":
        workshop.turn_to(now, _several(what)[0])
        return f"The {_several(what)[0]} towards you"
    elif command == "view":
        workshop.face(now, what)
        return f"The {what}"
    elif command == "size":
        workshop.resize(now, what)
        return "Larger" if what > 1 else "Smaller"
    elif command in ("turn", "keep turning"):
        axis, degrees, words = what
        workshop.turn_by(axis, degrees)
        return f"Turning {words}" + (": say stop" if degrees is None else f", {degrees:.0f} degrees")
    elif command == "zoom":
        part = next(iter(_several(what)), None) or workshop.under_hand(hands)
        if part is None:
            return "Put a hand on a part first"
        workshop.zoom(now, part)
        return part.capitalize()
    elif command == "isolate":
        if len(_several(what)) > 1:
            workshop.show_all(now)
            workshop.hidden = workshop.assembly.parts.keys() - set(what) - set(workshop.held_parts())
            return f"Only the {_listed(_several(what))}"
        part = what or workshop.under_hand(hands)
        if workshop.held_parts():  # it stays in the hand
            workshop.hidden = workshop.assembly.parts.keys() - {part, *workshop.held_parts()}
            return f"Only the {part}"
        workshop.show_all(now)
        workshop.alone = part
        return "Put a hand on a part first" if workshop.alone is None else f"Only the {workshop.alone}"
    return None
