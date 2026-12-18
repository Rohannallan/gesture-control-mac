"""What can be asked for on the electronics bench, by a key, a word or Ruby: each thing is done, and said.

A part that is named and is not on the bench yet comes out of the parts box. Sentences are read in circuit_words.py.
"""

import math

from gesture_control.assembly import Pose
from gesture_control.circuit import FAR_CM, TWINS, Device, roots
from gesture_control.circuit_library import base_of, kind_of
from gesture_control.circuit_module import cut
from gesture_control.circuit_courses import COURSES, lesson_called
from gesture_control.circuit_parts import ABOUT, BOARD, BODIES, HOLES, RAILS, drawers, legs, loose, rail, strip
from gesture_control.circuit_sense import advice, reached
from gesture_control.config import CIRCUIT_PRESS_S, CIRCUIT_REWIND_S, CIRCUIT_SLOW
from gesture_control.robot_floor import MAZE

_LARGE = 1.9  # how large the board is when one part is zoomed into
_ELSEWHERE = "That is for the machines. Here you plug things in"
# What is meant by a word that names no one thing: what to take for it, and what else it may be.
_LIKELY = {"led": "red led", "resistor": "470 ohm resistor", "wire": "yellow wire", "capacitor": "100 uf capacitor",
           "diode": "power diode", "transistor": "npn transistor"}
_PARTS_ASKED = ("connect", "swap", "flip", "off", "on", "new", "put", "away", "throw", "find", "what", "zoom", "hold",
                "let go", "cover", "uncover", "warm", "cool", "dial", "measure", "meter", "far")
# What can be done to a part that is inside a module.
_WORKED = "find", "what", "zoom", "throw", "hold", "let go", "cover", "uncover", "warm", "cool", "dial", "far"
_ON_FLOOR = "floor", "table", "follow", "box", "no boxes", "maze", "start line"


class Asking:
    """`shop`: the CircuitShop it is asked of."""

    def __init__(self, shop):
        self.shop = shop

    def asked(self, command, now, hands, what):
        """Does what a key or a word asks for here. What to say, None, or NotImplemented: it is as with any model."""
        shop = self.shop
        if command in ("next", "back", "again", "help", "answer", "expert", "lesson", "lessons", "inside"):
            return self._teaching(command, now, what)
        if command in _PARTS_ASKED:
            if command == "zoom" and shop.on_floor:
                if not what:
                    shop.floor.look(True)
                    return "Closer"
                shop.go(False)  # its parts are to be seen on the table
            return self._of_parts(command, now, hands, what)
        if command in ("slow", "pause", "normal speed", "rewind"):
            return self._time(command, now, what)
        if command == "drawer":
            if shop.lesson is not None:
                return "In the lesson all you need is on the mat. Say expert mode for the parts box"
            shop.drawer, shop.page = int(what), 0
            name, kinds = drawers()[shop.drawer]
            if shop.drawer < len(drawers()) - 1:
                return f"The drawer with {name.lower()}"
            return f"In storage: {', '.join(kinds)}" if kinds else (
                "The storage is empty. Build something, then say: store this as, and a name")
        if command == "no code":
            shop.program = None
            return None
        if command in ("code", "restart"):
            return self._arduino(command, what)
        if command in ("label", "bring out"):
            return self._pin(command, *what)
        if command in ("run", "stop"):
            return self._power(command)
        if command in _ON_FLOOR:
            return self._on_floor(command)
        if command == "undo":
            if shop.held_parts():
                return "Let go of it first"
            if not shop.undo_last():
                return "Nothing to undo"
            return "Undone, but what is burnt stays burnt" if shop.state.burnt else "Undone"
        if command == "reset":
            if shop.lesson is not None:
                shop.teach(now)
                shop.reset(now)
                return "All of it is back beside the board, as new"
            shop.reset(now)
            shop.project = shop.editing = None
            return "The bench is empty. Undo brings it back"
        if command in ("everything", "zoom out"):
            shop.tapped(now)
            return "The whole room" if shop.on_floor else "The whole bench"
        if command in ("turn", "keep turning", "size", "fine", "free", "straighten", "view"):
            return NotImplemented
        return _ELSEWHERE

    def _on_floor(self, command):
        """What is asked of the robot and its room."""
        shop, floor = self.shop, self.shop.floor
        if command == "table":
            if not shop.on_floor:
                return "It is on the table already"
            shop.go(False)
            return "Back on the table. The robot waits where it was"
        if shop.lesson is not None:
            return "The robot is for expert mode. Say expert mode first"
        if not floor.motors():
            return "There is no motor on this bench to turn a wheel. Say: build me a robot, for one that is ready"
        if shop.held_parts():
            return "Let go of it first"
        if not shop.on_floor:
            shop.go(True)
        if command == "floor":
            motors = floor.motors()
            return (f"On wheels. {motors[0].capitalize()} turns the left one" + (
                f" and {motors[1]} the right one" if len(motors) > 1 else ", and the right one has no motor yet")
                + ("" if shop.state.on else ". Say: switch it on"))
        if command == "follow":
            floor.look(True)
            return "Right behind it"
        if command == "box":
            return "A box in its way" if floor.add_box() else "All the boxes are in the room already"
        if command == "start line":
            floor.lay_boxes(list(floor.body.boxes.values()))
            return "Back at the start"
        floor.lay_boxes(MAZE if command == "maze" else ())
        return "Find your way out of that" if command == "maze" else "The room is empty"

    def _teaching(self, command, now, what):
        """What belongs to the lesson, or to being without one."""
        shop = self.shop
        if command == "expert":
            shop.choosing = False
            if shop.lesson is not None:
                shop.know()
            return ("Expert mode. The parts box is open, with every part, and I build with you. "
                    "Say learner mode to learn")
        if command == "lesson" and what is not None and (course := lesson_called(what)) is None:
            return f"There is no lesson called {what}. Say: show the lessons"
        if command == "lesson":
            shop.teach(now, what and course.title)
            return None
        if command == "lessons":
            shop.choosing = not shop.choosing
            done = sum(course.title in shop.learnt for course in COURSES)
            return f"{len(COURSES)} lessons, {done} done. Pinch one, or say its name" if shop.choosing else None
        if command == "inside" and shop.seen_inside() and not shop.inside:
            return "You are looking inside it now: each strip joins five holes"
        if command == "inside":
            shop.inside = not shop.inside
            return "Inside the board: each strip joins its holes" if shop.inside else "The board is closed"
        if shop.lesson is None:
            return "There is no lesson on. Say learner mode to begin one"
        lesson = shop.lesson
        if command == "answer":
            return lesson.guess(int(what) - 1)
        if command == "again":
            return lesson.words(lesson.step.why) or lesson.words(lesson.step.do)
        if command == "help":
            return lesson.help(now)
        return getattr(lesson, command)()

    def _time(self, command, now, what):
        shop = self.shop
        if command == "rewind":
            went = shop.rewind(now, float(what or CIRCUIT_REWIND_S))
            return "There is nothing to go back to" if went is None else (
                f"{went:.0f} seconds back, and time stands still. Say slow motion, or normal speed")
        if command == "slow" and shop.pace == CIRCUIT_SLOW:
            command = "normal speed"
        shop.pace = {"slow": CIRCUIT_SLOW, "pause": 0.0, "normal speed": 1.0}[command]
        return {"slow": f"Slow motion: {1 / CIRCUIT_SLOW:.0f} times slower", "pause": "Time stands still",
                "normal speed": "Normal speed"}[command]

    def arduino(self, name):
        """The Arduino that is meant, the only one there is if none was named. Raises ValueError, in words for him."""
        found = self.which(name or "arduino nano")
        if found is None or self.shop.devices[found].kind != "arduino":
            raise ValueError("There is no Arduino on this bench. Say: put an Arduino in")
        return found

    def _arduino(self, command, name):
        shop = self.shop
        try:
            board = self.arduino(name)
        except ValueError as error:
            return str(error)
        if command == "restart":
            shop.boards.off(board)
            return f"The program of the {board} starts again"
        shop.program, shop.shelf = board, None
        return None

    def _power(self, command):
        shop = self.shop
        if shop.state.on == (command == "run"):
            return f"It is {'on' if shop.state.on else 'off'} already"
        shop.throw("battery")
        if not shop.state.on:
            return "Power off"
        return "Power on" if (shop.fed_by(), "minus") in reached(shop, "plus") else (
            f"Power on, but nothing flows. {advice(shop)}")

    # Parts

    def _of_parts(self, command, now, hands, what):
        shop = self.shop
        whats = [] if what is None else [what] if isinstance(what, str) else list(what)
        extra = []
        if command in ("dial", "meter", "far"):  # how far, or what it is to measure
            whats, extra = whats[:-1], whats[-1:]
            whats = whats or [{"far": "distance sensor"}.get(command, command)]
        if not whats:
            under = shop.under_hand(hands)
            if command == "zoom" and under is None:
                shop.nearer(now)
                return "Closer"
            if under is None:
                return "Say which part, or put a hand on it"
            whats = [under]
        if command == "new":
            return self._new(whats[0])
        named = [self.which(name) for name in whats]
        if command == "swap" and len(named) == 2:
            return self._swap(*whats)
        if None in named and command not in ("put", "connect", "what", "measure"):
            name = whats[named.index(None)]
            return f"There is no {name} on this bench" + ("" if kind_of(name) is None and name not in _LIKELY else
                                                          ". Say: give me one")
        if command not in _WORKED and any(name in shop.inner for name in named):
            owner = next(name for name in named if name in shop.inner).rsplit(" in ", 1)[1]
            return f"That is inside the {owner}. Say: open the {base_of(owner)}, to change what is in it"
        if command not in ("find", "what", "zoom", "cover", "uncover", "warm", "cool") and shop.held_parts():
            return "Let go of it first"
        if command in ("put", "connect", "what", "measure"):
            return getattr(self, f"_{command}")(*whats)
        if command == "zoom":
            return self._zoom(now, *named)
        if command == "find":
            shop.pointed = self._device(named[0]), now
            return f"The {named[0]} is lit up"
        if command in ("throw", "hold", "let go"):
            return self._work(command, now, *named)
        if command in ("cover", "uncover", "warm", "cool"):
            return self._sensor(command, self._device(named[0]))
        return getattr(self, f"_{command}")(*named, *extra)

    def which(self, name):
        """A name on the bench from what was said: "resistor" is the one on the board, if there is only one. None: there
        is none."""
        shop = self.shop
        if shop.thing(name) or name == BOARD or self.lead(name) or rail(name):
            return name
        kind, _, owner = name.rpartition(" in ")
        if kind:  # "the LED in the blinker"
            owner = self.which(owner)
            return next((one for one, device in shop.inner.items() if one.endswith(f" in {owner}")
                         and (base_of(one) == base_of(kind) or self._is_a(device, base_of(kind)))), None)
        whole = self._split(name)
        if whole is None:
            return None
        kind, end = whole
        if not name.startswith(f"{kind} {end}".strip()):  # "red led 2", and there is no second one
            return None
        of_kind = [device.name for device in shop.devices.values()
                   if base_of(device.name) == kind or kind in _LIKELY and self._is_a(device, kind)]
        of_kind.sort(key=lambda one: not shop.placed(one))
        return f"{of_kind[0]} {end}".strip() if of_kind else None

    def _is_a(self, device, word):
        return {"capacitor": device.kind in ("capacitor", "electrolytic"), "transistor": device.kind in ("npn", "pnp")
                }.get(word, device.kind == word)

    def _split(self, name):
        """("470 ohm resistor", "left leg") of a kind's name with an end, or with none; None: there is no such."""
        if kind_of(name) is not None or base_of(name) in _LIKELY:
            return base_of(name), ""
        words = name.split()
        for at in range(len(words) - 1, 0, -1):
            kind, end = " ".join(words[:at]), " ".join(words[at:])
            known = kind_of(_LIKELY.get(kind, kind))
            if known is not None and _end(known.device, end) is not None:
                return base_of(kind), end
        return None

    def lead(self, name):
        """(device, end) for "battery plus", "red led 2 long leg" or "timer chip pin 3", or None."""
        for device in self.shop.devices.values():
            if name.startswith(device.name + " ") and (end := _end(device, name[len(device.name) + 1:])) is not None:
                return device.name, end
        return None

    def _device(self, name):
        return (self.lead(name) or (name,))[0]

    def _bring(self, name, fresh=False):
        """The name of a part that is asked for, with its end, out of the box when it is not on the bench; None: there
        is none of it. `fresh`: not one that is in use."""
        shop, here = self.shop, self.which(name)
        if here is not None and (name in shop.devices or self._device(here) == "battery"
                                 or not (fresh and self._is_in(self.lead(here) or (here, None)))):
            return here
        whole = self._split(name)
        if whole is None:
            return here
        spare = next((device.name for device in shop.devices.values()
                      if not shop.placed(device.name) and (base_of(device.name) == whole[0] or whole[0] in _LIKELY
                                                           and self._is_a(device, whole[0]))), None)
        made = spare or (shop.add(_LIKELY.get(whole[0], whole[0])) if shop.lesson is None else None)
        return made and f"{made} {whole[1]}".strip()

    def _none(self, name):
        if self.shop.lesson is not None:
            return "In the lesson all you need is on the mat. Say expert mode for the parts box"
        return f"There is no {name} in the parts box"

    def _new(self, name):
        shop = self.shop
        here = self.which(name)
        if here is not None and shop.burnt_in(here):
            return self.renew(here)
        burnt = [one for one in shop.state.burnt & shop.devices.keys()
                 if name in _LIKELY and self._is_a(shop.devices[one], name)]
        if burnt:
            return self.renew(burnt[0])
        whole = self._split(name)
        if whole is None:
            return f"There is no {name} in the parts box"
        if shop.lesson is not None:
            return "In the lesson all you need is on the mat. Say expert mode for the parts box"
        shop.remember()
        made = shop.add(_LIKELY.get(whole[0], whole[0]))
        return "There is no room on the mat for another" if made is None else f"On the mat: {made}"

    def renew(self, name):
        """A new one in place of a burnt one."""
        shop = self.shop
        for one in shop.burnt_in(name):
            shop.state.burnt.discard(one)
            shop.state.memory.pop(one, None)
            shop.gone.pop(one, None)
        shop.work_out()
        return f"A new {name}. If nothing else is changed, it will go the same way"

    def _on(self, name):
        return self.renew(name) if self.shop.burnt_in(name) else self._put(name)

    def find_place(self, key, lead=None, node=None):
        """(holes, quarter) for a thing: `lead` in the joined holes `node`, the other legs where nothing else is, or
        with no `lead` all of them so. None when there is no room."""
        shop = self.shop
        mine, taken = shop.leads(key), shop.taken_by_others(key)
        others = {at for other, at in shop.nodes().items() if other not in mine}
        offset = None if lead is None else mine[lead]
        module = shop.devices[key[0]].kind == "module"
        best = None
        for quarter in range(4 if len(mine) > 1 else 1):
            if lead is None:
                firsts = HOLES
            else:  # only where that leg is in one of the five
                way = ((1, 0, 0, 1), (0, -1, 1, 0), (-1, 0, 0, -1), (0, 1, -1, 0))[quarter]
                turned = way[0] * offset[0] + way[1] * offset[1], way[2] * offset[0] + way[3] * offset[1]
                firsts = [first for hole in strip(node) if (first := shop.hole_near(
                    HOLES[hole][0] - turned[0], HOLES[hole][1] - turned[1])) is not None]
            for hole in firsts:
                if module and (hole[1], quarter) not in (("a", 0), ("j", 2)):
                    continue  # its board stands out over the edge, and hides no holes
                holes = shop.holes_for(key, hole, quarter)
                if holes is None or taken & shop.covers(key, holes):
                    continue
                nodes = {other: strip(h)[0] for other, h in holes.items()}
                free = [n for other, n in nodes.items() if other != lead]
                if (lead is not None and nodes[lead] != node or set(free) & others or any(n[1] in RAILS for n in free)
                        or len(set(nodes.values())) < len(nodes)):
                    continue
                # Near the middle, along the columns, with room beside the next part and not in front of or behind one.
                cost = (sum(math.hypot(*HOLES[h]) for h in holes.values()) / len(holes) + (3 if quarter % 2 else 0)
                        + sum(4 for n in free for beside in ((n[0] - 1, n[1]), (n[0] + 1, n[1])) if beside in others)
                        + sum(4 for n in free for half in "af" if (n[0], half) in others))
                if best is None or cost < best[0]:
                    best = cost, holes, quarter
        return None if best is None else best[1:]

    def _keyed(self, device, end):
        if (device, None) in self.shop.spots:
            return device, None
        return device, end or self.shop.devices[device].ends[0]

    def _put(self, name):
        shop = self.shop
        if name == BOARD:
            return "That is on the table already"
        before = shop.layout()
        name, asked = self._bring(name, fresh=True), name
        if name is None:
            return self._none(asked)
        if name in shop.state.burnt:
            return self.renew(name)
        device, end = self.lead(name) or (name, None)
        if self._is_in((device, end)):
            return f"The {name} is in already"
        if device in shop.bodies and end is None:  # its wires are plugged in one by one
            shop.remember(before)
            return f"On the mat: {name}. Its wires are for you to plug in"
        key = self._keyed(device, end)
        found = self.find_place(key)
        if found is None:
            shop.lay(before)
            return "There is no room for it on the board"
        self.plug(key, *found)
        return f"In: {name}"

    def plug(self, key, holes, quarter):
        self.shop.remember()
        self.shop.put(key, holes, (0, 0, quarter))
        self.shop.work_out()

    def _connect(self, *two):
        shop = self.shop
        if len(two) != 2:
            return "Say what to connect, and what to"
        if BOARD in two:
            return self._put(two[0] if two[1] == BOARD else two[1])
        before, leads = shop.layout(), []
        for name in two:
            brought = name if rail(name) else self._bring(name)
            if brought is None:
                shop.lay(before)
                return self._none(name)
            leads.append(("rail", brought) if rail(name) else self.lead(brought) or (brought, None))
        if leads[0][0] == leads[1][0] and None in (leads[0][1], leads[1][1]) or leads[0] == leads[1]:
            return "Those are the same thing"
        said = self._join(leads)
        if said is not None:
            shop.lay(before)
            return said
        shop.remember(before)
        shop.work_out()
        return f"Connected: {' and '.join(two)}"

    def join(self, *leads):
        """Joins two leads, (device, end) or (a rail, None), as a lesson does them for him. What to say when it cannot
        be, or None."""
        shop, before = self.shop, self.shop.layout()
        said = self._join([("rail", name) if rail(name) else (name, end) for name, end in leads])
        if said is not None:
            shop.lay(before)
            return said
        shop.remember(before)
        shop.work_out()
        return None

    def _join(self, leads):
        """Joins two leads, (device, end or None). What to say when it cannot be, or None."""
        shop = self.shop
        leads = [(name, end or self._free_end(name)) for name, end in leads]
        # What lies on the board stays; what is loose comes to it, and of those a wire or a battery lead comes last.
        fixed, free = sorted(leads, key=lambda lead: (not self._is_in(lead), (lead[0], None) not in shop.spots))
        if not self._is_in(fixed):
            key = self._keyed(*fixed)
            found = self.find_place(key)
            if found is None:
                return "There is no room for it on the board"
            shop.put(key, found[0], (0, 0, found[1]))
        at, other = self._node(fixed), self._node(free)
        if at == other:
            return "They are joined already"
        if other is None:
            key = self._keyed(*free)
            if (found := self._beside(key, free, at)) is not None:
                shop.put(key, found[0], (0, 0, found[1]))
                return None
            found = self.find_place(key)  # no room beside it: elsewhere, and a wire between them
            if found is None or key[1] is not None:
                return "There is no room to join those"
            shop.put(key, found[0], (0, 0, found[1]))
            other = self._node(free)
        wire = next((name for name, d in shop.devices.items() if d.kind == "wire" and not shop.placed(name)), None)
        if wire is None and shop.lesson is None:
            wire = shop.add("yellow wire")
        if wire is None:
            return "There is no wire left to join those"
        for end, to in zip(shop.devices[wire].ends, (at, other)):
            if (found := self._beside((wire, end), (wire, end), to)) is None:
                return "There is no hole free there for a wire"
            shop.put((wire, end), found[0], (0, 0, 0))
        return None

    def _beside(self, key, lead, node):
        """(holes, quarter) for a lead in what is joined to `node`, or None. When that has one hole left, a wire goes
        from there to holes where nothing is yet: there is always room for one more."""
        shop, places = self.shop, (node, *self._also(node))
        taken = shop.taken_by_others(key)
        left = [place for place in places for hole in strip(place) if hole not in taken]
        if len(left) == 1 and loose(key[0]) and shop.lesson is None:
            longer = shop.add("yellow wire")
            near, far = ((longer, end) for end in shop.devices[longer].ends)
            here, there = self.find_place(near, near, left[0]), self.find_place(far)
            if here is None or there is None:
                shop.remove(longer)
            else:
                for end, found in ((near, here), (far, there)):
                    shop.put(end, found[0], (0, 0, 0))
                places = self._node(far), *places
        return next((found for place in places if (found := self.find_place(key, lead, place)) is not None), None)

    def _also(self, node):
        """Other holes that come to the same as these: joined to them by a wire, or inside a chip."""
        shop = self.shop
        devices, nodes = list(shop.devices.values()), shop.nodes()
        for name, pins in [(device.name, pins) for device in devices for pins in TWINS.get(device.kind, ())
                           if shop.placed(device.name)]:
            for pin in pins[1:]:
                twins = Device(f"{pin} in {name}", "wire", (pins[0], pin))
                devices.append(twins)
                nodes.update({(twins.name, end): nodes[name, end] for end in twins.ends})
        root = roots(devices, nodes)
        return [other for other, top in root.items() if other != node and top == root.get(node, node)]

    def _node(self, lead):
        return strip(rail(lead[1]))[0] if lead[0] == "rail" else self.shop.nodes().get(lead)

    def _is_in(self, lead):
        name, end = lead
        if name == "rail":
            return True
        return self.shop.placed(name) if end is None or (name, None) in self.shop.spots else lead in self.shop.holes

    def _free_end(self, name):
        """The end of a part that nothing is joined to yet, or its first."""
        nodes, ends = self.shop.nodes(), self.shop.devices[name].ends
        free = [end for end in ends if sum(nodes.get((name, end), end) == at for at in nodes.values()) < 2]
        unplugged = [end for end in free if (name, end) not in nodes]
        return (unplugged or free or ends)[0]

    def _swap(self, first, second):
        """Puts the second part where the first one is."""
        shop, before = self.shop, self.shop.layout()
        old, new = self.which(first), self.which(second)
        if old is None or not shop.placed(self._device(old)):
            if new is None or not shop.placed(self._device(new)):
                return f"The {first} is not on the board"
            old, second, new = new, first, old
        if new is None or shop.placed(new) and base_of(new) == base_of(old):
            new = self._bring(second, fresh=True)
        if new is None:
            return self._none(second)
        if (old, None) not in shop.spots or (new, None) not in shop.spots:
            shop.lay(before)
            return "Those two cannot change places"
        if list(legs(old).values()) != list(legs(new).values()):
            shop.lay(before)
            return "Those two have their legs in different places. Take the one out and put the other in"
        ends, others = shop.devices[old].ends, shop.devices[new].ends
        mine, theirs = ([shop.holes.get((name, end)) for end in its] for name, its in ((old, ends), (new, others)))
        was, other = shop.spots[old, None], shop.spots[new, None]
        shop.put((old, None), None, other)
        shop.put((new, None), dict(zip(((new, end) for end in others), mine)), was)
        if None not in theirs:
            shop.put((old, None), dict(zip(((old, end) for end in ends), theirs)), other)
        elif shop.lesson is None:
            shop.remove(old)
        elif old in shop.kit():
            shop.put((old, None), None, shop.home((old, None)))
        shop.remember(before)
        shop.work_out()
        return f"The {new} is in, in place of the {old}"

    def _flip(self, name):
        shop = self.shop
        if (name, None) not in shop.spots or not 1 < len(shop.devices[name].ends) < 4:
            return f"The {name} has no right way round"
        if not shop.placed(name):
            x, y, quarter = shop.spots[name, None]
            shop.spots[name, None] = x, y, quarter + 2
            return f"Turned round: {name}"
        ends = shop.devices[name].ends
        there = [shop.holes[name, end] for end in ends]
        self.plug((name, None), {(name, end): hole for end, hole in zip(ends, there[::-1])},
                  shop.spots[name, None][2] + 2)
        return f"Turned round: {name}"

    def _off(self, name):
        shop = self.shop
        if name == BOARD:
            return "Everything is built on that"
        device, end = self.lead(name) or (name, None)
        keys = [key for key in shop.spots if key[0] == device and (end is None or key[1] in (None, end))]
        if not any(lead in shop.holes for key in keys for lead in shop.leads(key)):
            return "It is out already"
        shop.remember()
        for key in keys:
            shop.put(key, None, shop.home(key))
            if key[1] is not None and loose(device) and shop.devices[device].kind not in BODIES and shop.lesson is None:
                x, y, _ = shop.spots[key]
                shop.spots[key] = x + (5.0 if key[1] == shop.devices[device].ends[1] else 0.0), y, 0
        shop.work_out()
        return f"Out: {name}"

    def _away(self, name):
        shop, device = self.shop, self._device(name)
        if device in (BOARD, "battery"):
            return "That stays on the table"
        if shop.lesson is not None:
            return self._off(name)
        shop.remember()
        shop.remove(device)
        shop.work_out()
        return f"Back in the box: {device}"

    # What can be worked

    def _work(self, command, now, name):
        shop, name = self.shop, self._device(name)
        kind = shop.thing(name).kind if shop.thing(name) else None
        if kind == "module" and (knob := shop.knob_of(name)) is not None:
            name, kind = knob, shop.thing(knob).kind
        if command == "let go":
            shop.state.pressed.discard(name)
            shop.work_out()
            return f"Let go of the {name}"
        if kind in ("button", "motor", "servo"):
            if not shop.in_circuit(name):
                return f"The {name} is not on the board yet"
            shop.press(name, now, CIRCUIT_PRESS_S if command == "throw" else math.inf)
            return f"The {name} is {'pressed' if kind == 'button' else 'held still'}"
        if kind not in ("battery", "supply", "switch"):
            return f"The {name} cannot be switched"
        shop.throw(name)
        if kind != "switch":
            return f"Power {'on' if shop.state.on else 'off'}"
        return f"The {name} is to the {shop.state.thrown[name].split()[0]}"

    def _sensor(self, command, name):
        shop = self.shop
        light = command in ("cover", "uncover")
        if shop.thing(name).kind != ("light sensor" if light else "temperature sensor"):
            return f"The {name} does not feel that"
        kept = shop.covered if light else shop.warmed
        (kept.add if command in ("cover", "warm") else kept.discard)(name)
        return {"cover": f"It is dark on the {name}", "uncover": f"The {name} is in the light",
                "warm": f"The {name} gets warm: 60 degrees", "cool": f"The {name} cools down"}[command]

    def _far(self, name, cm):
        """Puts something so many centimetres before a distance sensor, or takes it away again."""
        shop, name = self.shop, self._device(name)
        if shop.thing(name).kind != "distance sensor":
            return f"The {name} does not look at anything"
        if cm == "away":
            shop.put_before.pop(name, None)
            return f"There is only the wall before the {name}, {FAR_CM:.0f} centimetres away"
        shop.put_before[name] = float(cm)
        return f"Something is {cm} centimetres before the {name}"

    def _dial(self, name, how):
        shop, name = self.shop, self._device(name)
        if shop.thing(name).kind != "dial":
            return f"The {name} cannot be turned like that"
        share = shop.state.turned.get(name, 0.5)
        share = share + 0.1 if how == "up" else share - 0.1 if how == "down" else float(how) / 100
        shop.remember()
        shop.state.turned[name] = min(max(share, 0.0), 1.0)
        shop.work_out()
        return f"The {name} is at {100 * shop.state.turned[name]:.0f} percent"

    def _meter(self, name, how):
        shop, name = self.shop, self._device(name)
        shop.remember()
        shop.state.turned[name] = how
        shop.trace.pop(name, None)
        shop.work_out()
        if how == "amps":
            return "It measures amps. Put it in the way of the current, never across the battery"
        return f"It measures {how}" + (". Switch the power off for that" if how == "ohms" and shop.state.on else "")

    def _measure(self, *two):
        """Puts the meter's probes on both ends of a part, or on two places."""
        shop, before = self.shop, self.shop.layout()
        if len(two) == 1:
            name = self.which(two[0])
            if name is None or name in (BOARD, "rail") or not shop.placed(self._device(name)):
                return f"The {two[0]} is not on the board"
            ends = shop.devices[self._device(name)].ends
            places = [(self._device(name), end) for end in (ends[0], ends[-1])]
        else:
            places = [("rail", name) if rail(name) else self.lead(self.which(name) or "") for name in two]
        nodes = [None if place is None else self._node(place) for place in places]
        if None in nodes:
            return "Say what to measure by its name, such as the red LED, or two ends"
        if shop.lesson is not None:
            return "The meter is in the parts box. Say expert mode"
        meter = next((name for name, d in shop.devices.items() if d.kind == "meter"), None) or shop.add("meter")
        if meter is None:
            return "There is no room on the mat for the meter"
        for end in shop.devices[meter].ends:
            shop.put((meter, end), None, shop.home((meter, end)))
        for end, node in zip(shop.devices[meter].ends, nodes):
            found = self.find_place((meter, end), (meter, end), node)
            if found is None:
                shop.lay(before)
                return "There is no hole free there for a probe"
            shop.put((meter, end), found[0], (0, 0, 0))
        shop.state.turned[meter] = "volts"
        shop.trace.pop(meter, None)
        shop.remember(before)
        shop.work_out()
        return f"{shop.meter(meter)[0]:.2f} volts"

    # Modules

    def _pin(self, command, name, called):
        """Gives a connector its name, or puts one at a place in the circuit: a pin of the module to be."""
        shop = self.shop
        if called is None:
            return "Say its name too, such as: label the connector, signal"
        before = shop.layout()
        if command == "label":
            name = self.which(name)
            if name is None or shop.devices[self._device(name)].kind != "connector":
                return "Only a connector has a label. Say: give me a connector"
            name = self._device(name)
        else:
            at = self.lead(self.which(name) or "")
            if at is None or not self._is_in(at):
                return "Say which leg to bring out, of a part that is in the board"
            if shop.lesson is not None:
                return self._none("connector")
            name = shop.add("connector")
            if (said := self._join([at, (name, None)])) is not None:
                shop.lay(before)
                return said
        shop.remember(before)
        shop.state.turned[name] = called
        shop.work_out()
        return f"That is {called} now"

    def cut(self, names, was, made_in):
        """The Module of what is in the board, or of some parts by name. Raises ValueError, in words for him."""
        chosen = None
        if names:
            chosen = [self.which(name) for name in names]
            if None in chosen or not all(self.shop.placed(self._device(one)) for one in chosen):
                missing = next(name for name, one in zip(names, chosen)
                               if one is None or not self.shop.placed(self._device(one)))
                raise ValueError(f"The {missing} is not on the board")
            chosen = {self._device(one) for one in chosen}
        return cut(self.shop.layout(), chosen, was, made_in=made_in or "")

    # What is looked at

    def _what(self, name):
        here = self._device(self.which(name) or name)
        if here == BOARD:
            return f"Breadboard: {ABOUT[BOARD]}"
        whole = None if self.shop.thing(here) else self._split(name)
        kind = kind_of(here) or whole and kind_of(_LIKELY.get(whole[0], whole[0]))
        return f"There is no {name} in the parts box" if not kind else f"{here.capitalize()}: {kind.about}"

    def _zoom(self, now, name):
        shop, name = self.shop, self._device(name)
        x, y = (0, 0) if name == BOARD or rail(name) else shop.middle(name)
        turn = shop.facing.turn
        shop.look(now, Pose(turn.apply((x, y, 0.0)) * -_LARGE, turn, _LARGE))
        return name.capitalize()


def _end(device, said):
    """An end of a device by its own name, or by its number: "pin 3"; None: it has none such."""
    if said in device.ends:
        return said
    words = said.split()
    if device.kind == "arduino" and words[:1] == ["pin"]:  # its makers count those that a program works
        return f"d{words[-1]}" if f"d{words[-1]}" in device.ends else None
    if words[:1] == ["pin"] and words[-1].isdigit() and 1 <= int(words[-1]) <= len(device.ends):
        return device.ends[int(words[-1]) - 1]
    return None
