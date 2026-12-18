"""A lesson on the electronics bench: one part, what it does, the science of it, and what it does joined to others.
The lessons themselves are circuit_courses.py's.

Each step says what to do and why, and is done when the circuit shows it, however he got there. A step that stops
being true (a leg pulled out again) comes back. Numbers are the simulator's, never written here. Before anything is
switched on he is asked what will happen, and what he answered is said back to him after he has seen it.
"""

from dataclasses import dataclass
from itertools import product
from typing import Callable, Optional, Union

from gesture_control.arduino import sketches
from gesture_control.circuit import LED_MOST_A, LED_SEEN_A
from gesture_control.circuit_parts import rail, strip
from gesture_control.circuit_sense import advice
from gesture_control.circuit_words import understood

Words = Union[str, Callable]
_EITHER_WAY = {"resistor", "capacitor", "light sensor", "temperature sensor", "inductor", "button", "wire"}


@dataclass(frozen=True)
class Step:
    title: str
    do: Words
    why: Words = ""
    done: Optional[Callable] = None  # of the lesson: whether the circuit shows it. None: `joins`, or he says go on
    target: Optional[Callable] = None  # of the lesson: (what to take, its end, the five holes for it), or None
    asks: tuple = ()  # the answers to choose from
    right: int = 0
    needs_round: bool = False  # the way round must be closed for it
    building: bool = False
    alone: bool = False
    inside: bool = False  # the board is shown with what is in it
    lit: tuple = ()  # the parts to look at
    joins: tuple = ()  # ((device, end), (device, end) or (a rail, None)): what this step joins, with those before it
    does: tuple = ()  # what is said on the bench to do this step for him after `joins`; alone, only to test it


@dataclass(frozen=True)
class Course:
    title: str
    about: str  # what it teaches, in a line
    kit: tuple  # what lies on the mat for it, besides the battery
    steps: tuple
    trouble: Optional[Callable] = None  # of the lesson: what is wrong in this one in words; "" nothing; None: look on


def _builds(step):
    return step.building or bool(step.joins) and not step.alone


def _milliamps(amps):
    return f"{amps * 1000:.0f} milliamps" if amps < 0.5 else f"{amps:.1f} amps"


class Lesson:
    def __init__(self, shop, course):
        self.shop, self.course, self.at, self.hints = shop, course, 0, 0
        self.answers = {}  # step -> which answer he gave
        self.saw = {}  # what the simulator said when it mattered
        self._began = None  # when he began alone
        self.took = None  # and how many seconds it was
        self._target = None, None
        self._said = None

    @property
    def steps(self):
        return self.course.steps

    @property
    def step(self):
        return self.steps[self.at]

    # What is true of the circuit

    def burnt(self):
        return any(self.shop.devices[name].kind == "led" for name in self.shop.state.burnt)

    def lights(self):
        """The amps of an LED that is lit and will stay so, or None."""
        amps = [self.shop.reading(name).amps for name, device in self.shop.devices.items()
                if device.kind == "led"]
        good = [a for a in amps if LED_SEEN_A * 10 < a <= LED_MOST_A]
        return good[0] if good and not self.shop.state.burnt and max(amps) <= LED_MOST_A else None

    def glows(self, name):
        """Whether that LED is lit, and not burnt."""
        return name not in self.shop.state.burnt and self.shop.light(name) > 0

    def _nets(self):
        """What each end is joined to, wires followed: a function of (device, end) or (a rail, None), None when it is
        in no hole."""
        nodes, parent = self.shop.nodes(), {}

        def root(node):
            while parent.get(node, node) != node:
                node = parent[node]
            return node

        for name, device in self.shop.devices.items():
            if device.kind == "wire" and all((name, end) in nodes for end in device.ends):
                first, second = (root(nodes[name, end]) for end in device.ends)
                parent[first] = second

        def net(end):
            node = strip(rail(end[0]))[0] if rail(end[0]) else nodes.get(end)
            return None if node is None else root(node)

        return net

    def _fits(self, joins):
        """(how many of the joins hold, from the first, and {end: the end it stands for}), with each part whose two
        ends are alike taken whichever way round fits best. A part with two of its ends joined holds nothing."""
        net, best = self._nets(), (-1, {})
        alike = sorted({name for join in joins for name, _ in join
                        if name in self.shop.devices and self.shop.devices[name].kind in _EITHER_WAY})
        for turned in product((False, True), repeat=len(alike)):
            way = {}
            for name, turn in zip(alike, turned):
                ends = self.shop.devices[name].ends
                way.update({(name, ends[0]): (name, ends[turn]), (name, ends[1]): (name, ends[1 - turn])})
            count = 0
            for join in joins:
                one, other = (net(way.get(end, end)) for end in join)
                if one is None or one != other or any(self._shorted(name, net) for name, _ in join):
                    break
                count += 1
            if count > best[0]:
                best = count, way
        return best

    def holds(self, joins):
        """Whether all of these joins hold now, as Step.joins."""
        return self._fits(joins)[0] == len(joins)

    def _shorted(self, name, net):
        device = self.shop.devices.get(name)
        found = [net((name, end)) for end in device.ends] if device is not None else []
        return len(found) == 2 and found[0] is not None and found[0] == found[1]

    def _group(self, at):
        """The steps of building that go together with this one."""
        first = last = at
        while first > 0 and _builds(self.steps[first - 1]):
            first -= 1
        while last + 1 < len(self.steps) and _builds(self.steps[last + 1]):
            last += 1
        return range(first, last + 1)

    def _wanted(self, at):
        """What has to be joined for a step to be done."""
        if not _builds(self.steps[at]):
            return self.steps[at].joins
        return tuple(join for i in self._group(at) if i <= at for join in self.steps[i].joins)

    def _checked(self, step):
        """Whether the circuit says when it is done."""
        return step.done is not None or bool(step.joins)

    def _done(self, at):
        step = self.steps[at]
        if step.done is not None:
            return step.done(self)
        return self.holds(self._wanted(at))

    def _missing(self):
        """(the first join that does not hold yet, as the ends that stand for it), or None."""
        wanted = self._wanted(self.at)
        count, way = self._fits(wanted)
        return None if count == len(wanted) else tuple(way.get(end, end) for end in wanted[count])

    # Going on

    def see(self, now):
        """Looks at the circuit, and goes on when a step is done. What is to be said aloud now, or None."""
        self._alone(now)
        step = self.step
        if _builds(step):
            group = self._group(self.at)
            self.at = next((i for i in group if not self._done(i)), group[-1] + 1)
        elif self._checked(step) and self._done(self.at):
            if step.alone:
                self.took = now - self._began
            self.at += 1
        self._alone(now)
        if (amps := self.lights()) is not None:
            self.saw["lit"] = amps
        if self._said != self.at:
            self._said = self.at
            step = self.step
            choices = " ".join(f"{i + 1}: {answer}." for i, answer in enumerate(step.asks))
            return f"{step.title}{'' if step.title.endswith('?') else '.'} {self.words(step.do)} {choices}".strip()
        return None

    def _alone(self, now):
        """He begins alone on a bench that is new."""
        if self.step.alone and self._began is None:
            self._began = now
            self.shop.clear(now)

    @property
    def finished(self):
        return self.at == len(self.steps) - 1

    def next(self):
        """What to say when it cannot go on yet, or None."""
        if self.step.asks:
            return "Choose an answer first. A wrong one teaches you more than none"
        if self._checked(self.step):
            return "Do this one with your hands, or tell me to. I go on by myself when it is right"
        self.at = min(self.at + 1, len(self.steps) - 1)
        return None

    def back(self):
        told = [i for i in range(self.at) if not self._checked(self.steps[i])]
        self.at = told[-1] if told else 0

    def guess(self, which):
        if not self.step.asks or which >= len(self.step.asks):
            return "There is no question now"
        self.answers[self.at] = which
        self.at += 1
        return None

    def help(self, now):
        """Does the move of this step for him. What to say when there is none."""
        step = self.step
        if step.alone:
            return "This one is yours. Ask for a hint if you are stuck"
        if step.joins and (missing := self._missing()) is not None:
            return self._join(missing)
        if step.does:
            for sentence in step.does:
                command, what = understood(sentence, {})
                if command == "program":  # one of the bench's own: his projects are not needed for it
                    self.shop.load(self.shop.asking.arduino(what[0]), sketches()[what[1]])
                    said = None
                else:
                    said = self.shop.asked(command, now, {}, what)
            return None if said is NotImplemented else said
        if (target := self.target()) is None:
            return self.next() if step.done is None else self.words(step.do)
        self.shop.asking.plug(step.target(self)[0], *target)
        return None

    def _join(self, missing):
        """Joins two ends for him. A meter's probe that is somewhere else is taken from there, so that it is moved and
        not joined to more. What to say when it cannot be done, or None."""
        shop, before = self.shop, self.shop.layout()
        probes = [end for end in missing if end in shop.holes and shop.devices[end[0]].kind == "meter"]
        if probes and all(end in shop.holes or rail(end[0]) for end in missing):
            shop.put(probes[-1], None, shop.home(probes[-1]))
        said = shop.asking.join(*missing)
        if said is not None:
            shop.lay(before)
        return said

    def hint(self):
        step = self.step
        self.hints += step.alone
        if step.alone and step.joins and (missing := self._missing()) is not None:
            return f"One join is missing: {_spoken(missing[0])} goes to {_spoken(missing[1])}"
        return self.trouble() or (advice(self.shop) if step.alone or step.needs_round else self.words(step.do))

    def burnt_out(self, name, amps):
        self.saw["burnt"] = name, amps

    # What is shown and said

    def words(self, words):
        return words(self) if callable(words) else words

    def trouble(self):
        """What is wrong just now, in words, or None. Alone he finds it out himself."""
        step, shop = self.step, self.shop
        if step.alone or not self._checked(step):
            return None
        if self.course.trouble is not None and (said := self.course.trouble(self)) is not None:
            return said or None  # "": nothing is wrong that the lesson does not know of
        if _builds(step) and shop.state.burnt:
            name = sorted(shop.state.burnt)[0]
            return f"The {name} is burnt out. A quick pinch on it gives you a new one"
        if step.needs_round and shop.state.on and not self._done(self.at):
            return advice(shop)
        return None

    def target(self):
        """({leg: the hole it would go into}, quarter turns) of what is to be moved now, or None."""
        if self.shop.held_parts() and self.trouble():
            return None
        wanted = self.step.target(self) if self.step.target is not None else self._aim()
        if wanted is None:
            return None
        key = self.at, frozenset(self.shop.holes.items())
        if key != self._target[0]:
            self._target = key, self.shop.asking.find_place(*wanted)
        return self._target[1]

    def _aim(self):
        """(what to take, its end, the five holes for it) for the join that is missing, or None: it cannot be shown."""
        if self.step.alone or not self.step.joins or (missing := self._missing()) is None:
            return None
        nodes, shop = self.shop.nodes(), self.shop
        for here, there in (missing, missing[::-1]):
            if rail(there[0]) or there[0] not in shop.devices:
                continue
            key = (there[0], None) if (there[0], None) in shop.spots else there
            if any(lead in shop.holes for lead in shop.leads(key)):
                continue
            if rail(here[0]):
                return key, there, strip(rail(here[0]))[0]
            if here in nodes:
                return key, there, nodes[here]
        return None

    def guessed(self, title):
        """What he said would happen, against what did."""
        at = next(i for i, step in enumerate(self.steps) if step.title == title)
        if at not in self.answers:
            return ""
        said = self.steps[at].asks[self.answers[at]]
        return (f'You said "{said}". Right. ' if self.answers[at] == self.steps[at].right
                else f'You said "{said}". Now you know, and you will not forget it. ')

    def told(self):
        """For Ruby's conversation model."""
        step = self.step
        told = {"title": self.course.title, "step": f"{self.at + 1} of {len(self.steps)}",
                "he_is_asked_to": self.words(step.do), "why": self.words(step.why), "wrong_now": self.trouble()}
        if step.asks:
            told["question_waiting_for_his_answer"] = step.asks
        if step.alone:
            told["he_is_on_his_own"] = "ask him questions; do not give the answer or do it for him"
        return {what: words for what, words in told.items() if words}


def _spoken(end):
    name, which = end
    return f"the {name}" if which is None else f"the {name}'s {which}"
