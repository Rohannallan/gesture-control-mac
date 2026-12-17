"""The first lesson on the electronics bench: light an LED, burn one, find out why, and do it again alone.

Each step says what to do and why, and is done when the circuit shows it, however he got there. A step that stops
being true (a leg pulled out again) comes back. Numbers are the simulator's, never written here. Before anything is
switched on he is asked what will happen, and what he answered is said back to him after he has seen it.
"""

from dataclasses import dataclass
from typing import Callable, Optional, Union

from gesture_control.circuit import BATTERY_V, LED_MOST_A, LED_RATED_A, LED_SEEN_A
from gesture_control.circuit_library import kind_of
from gesture_control.circuit_parts import strip
from gesture_control.circuit_sense import advice

TITLE = "Light your first LED"
RESISTOR = "470 ohm resistor"
_FIRST = strip((11, "f"))[0]  # the five holes that are shown to him for the red lead
Words = Union[str, Callable]


@dataclass(frozen=True)
class Step:
    title: str
    do: Words
    why: Words = ""
    done: Optional[Callable] = None  # of the lesson: whether the circuit shows it. None: he says when to go on
    target: Optional[Callable] = None  # of the lesson: (what to take, its end, the five holes for it), or None
    asks: tuple = ()  # the answers to choose from
    right: int = 0
    needs_round: bool = False  # the way round must be closed for it
    building: bool = False
    alone: bool = False
    inside: bool = False  # the board is shown with what is in it
    lit: tuple = ()  # the parts to look at


def _milliamps(amps):
    return f"{amps * 1000:.0f} milliamps" if amps < 0.5 else f"{amps:.1f} amps"


class Lesson:
    def __init__(self, shop):
        self.shop, self.at, self.hints = shop, 0, 0
        self.answers = {}  # step -> which answer he gave
        self.saw = {}  # what the simulator said when it mattered
        self._began = None  # when he began alone
        self.took = None  # and how many seconds it was
        self._target = None, None
        self._said = None

    @property
    def step(self):
        return STEPS[self.at]

    # What is true of the circuit

    def _ways(self):
        """(the holes of the red lead, those of the resistor's other end, the LED in use, those of its short leg); None
        for what is not so yet."""
        nodes = self.shop.nodes()
        plus = nodes.get(("battery", "plus"))
        ends = [nodes.get((RESISTOR, end)) for end in kind_of(RESISTOR).device.ends]
        far = next((b for a, b in (ends, ends[::-1]) if plus is not None and a == plus and b not in (None, plus)), None)
        for led in ("red led", "green led"):
            long, short = nodes.get((led, "long leg")), nodes.get((led, "short leg"))
            if far is not None and long == far and short not in (far, plus):
                return plus, far, led, short
        return plus, far, None, None

    def has(self, what):
        plus, far, led, short = self._ways()
        return {"plus": plus, "resistor": far, "led": led,
                "round": led is not None and self.shop.nodes().get(("battery", "minus")) == short}[what]

    def burnt(self):
        return any(self.shop.devices[name].kind == "led" for name in self.shop.state.burnt)

    def lights(self):
        """The amps of an LED that is lit and will stay so, or None."""
        amps = [self.shop.reading(name).amps for name, device in self.shop.devices.items()
                if device.kind == "led"]
        good = [a for a in amps if LED_SEEN_A * 10 < a <= LED_MOST_A]
        return good[0] if good and not self.shop.state.burnt and max(amps) <= LED_MOST_A else None

    # Going on

    def see(self, now):
        """Looks at the circuit, and goes on when a step is done. What is to be said aloud now, or None."""
        step = self.step
        if step.building:
            group = [i for i, other in enumerate(STEPS) if other.building]
            self.at = next((i for i in group if not STEPS[i].done(self)), group[-1] + 1)
        elif step.done is not None and step.done(self):
            if step.alone:
                self.took = now - self._began
            self.at += 1
        if self.step.alone and self._began is None:
            self._began = now
            self.shop.clear(now)
        if (amps := self.lights()) is not None:
            self.saw["lit"] = amps
        if self._said != self.at:
            self._said = self.at
            step = self.step
            choices = " ".join(f"{i + 1}: {answer}." for i, answer in enumerate(step.asks))
            return f"{step.title}{'' if step.title.endswith('?') else '.'} {self.words(step.do)} {choices}".strip()
        return None

    def next(self):
        """What to say when it cannot go on yet, or None."""
        if self.step.asks:
            return "Choose an answer first. A wrong one teaches you more than none"
        if self.step.done is not None:
            return "Do this one with your hands, or tell me to. I go on by myself when it is right"
        self.at = min(self.at + 1, len(STEPS) - 1)
        return None

    def back(self):
        told = [i for i in range(self.at) if STEPS[i].done is None]
        self.at = told[-1] if told else 0

    def guess(self, which):
        if not self.step.asks or which >= len(self.step.asks):
            return "There is no question now"
        self.answers[self.at] = which
        self.at += 1
        return None

    def help(self):
        """Does the move of this step for him. What to say when there is none."""
        if self.step.alone:
            return "This one is yours. Ask for a hint if you are stuck"
        if (target := self.target()) is None:
            return self.next() if self.step.done is None else self.words(self.step.do)
        wanted = self.step.target(self)
        self.shop.asking.plug(wanted[0], *target)
        return None

    def hint(self):
        self.hints += self.step.alone
        return self.trouble() or (advice(self.shop) if self.step.alone or self.step.needs_round
                                  else self.words(self.step.do))

    def burnt_out(self, name, amps):
        self.saw["burnt"] = name, amps

    # What is shown and said

    def words(self, words):
        return words(self) if callable(words) else words

    def trouble(self):
        """What is wrong just now, in words, or None. Alone he finds it out himself."""
        step, shop, nodes = self.step, self.shop, self.shop.nodes()
        if step.alone or step.done is None:
            return None
        if step.building and self.burnt():
            return "That LED is burnt out. A quick pinch on it gives you a new one"
        if step.building and self.has("plus") and not self.has("resistor"):
            plus = nodes[("battery", "plus")]
            other = next((name for (name, _), node in nodes.items()
                          if node == plus and shop.devices[name].kind == "resistor" and name != RESISTOR), None)
            if other is not None:
                return f"That is the {other}. You want 470 ohms: its stripes are yellow, violet, brown"
        if step.building and (far := self.has("resistor")) and not self.has("led"):
            if any(nodes.get((led, "short leg")) == far for led in ("red led", "green led")):
                return "That is its short leg, on the flat side of the rim. Turn your wrist to turn the LED round"
        if step.target is _past_it and not shop.state.on:
            return "The power is off. A quick pinch on the battery"
        if step.needs_round and not self.has("round") and shop.state.on:
            return advice(shop)
        return None

    def target(self):
        """({leg: the hole it would go into}, quarter turns) of what is to be moved now, or None."""
        if self.step.target is None or self.shop.held_parts() and self.trouble():
            return None
        key = self.at, frozenset(self.shop.holes.items())
        if key != self._target[0]:
            wanted = self.step.target(self)
            self._target = key, wanted and self.shop.asking.find_place(*wanted)
        return self._target[1]

    def guessed(self, title):
        """What he said would happen, against what did."""
        at = next(i for i, step in enumerate(STEPS) if step.title == title)
        if at not in self.answers:
            return ""
        said = STEPS[at].asks[self.answers[at]]
        return (f'You said "{said}". Right. ' if self.answers[at] == STEPS[at].right
                else f'You said "{said}". Now you know, and you will not forget it. ')

    def told(self):
        """For Ruby's conversation model."""
        step = self.step
        told = {"title": TITLE, "step": f"{self.at + 1} of {len(STEPS)}", "he_is_asked_to": self.words(step.do),
                "why": self.words(step.why), "wrong_now": self.trouble()}
        if step.asks:
            told["question_waiting_for_his_answer"] = step.asks
        if step.alone:
            told["he_is_on_his_own"] = "ask him questions; do not give the answer or do it for him"
        return {what: words for what, words in told.items() if words}


def _to_resistor(lesson):
    """The red lead, back to the leg of the resistor that the LED is not on."""
    nodes = lesson.shop.nodes()
    ends = [nodes.get((RESISTOR, end)) for end in kind_of(RESISTOR).device.ends]
    long = {nodes.get((led, "long leg")) for led in ("red led", "green led")} - {None}
    free = [end for end in ends if end is not None and end not in long]
    return (("battery", "plus"), ("battery", "plus"), free[0]) if free else None


def _past_it(lesson):
    nodes = lesson.shop.nodes()
    long = next((nodes[led, "long leg"] for led in ("red led", "green led") if (led, "long leg") in nodes), None)
    return long and (("battery", "plus"), ("battery", "plus"), long)


def _in_resistor(lesson):
    plus = lesson.has("plus")
    return plus and ((RESISTOR, None), (RESISTOR, "left leg"), plus)


def _in_led(lesson):
    far = lesson.has("resistor")
    return far and (("red led", None), ("red led", "long leg"), far)


def _closing(lesson):
    short = lesson._ways()[3]
    return short and (("battery", "minus"), ("battery", "minus"), short)


def _sum(lesson):
    amps = lesson.saw.get("lit")
    if amps is None:
        return ""
    ohms = kind_of(RESISTOR).device.value
    led = BATTERY_V - amps * ohms
    return (f"Work it out: {BATTERY_V:.0f} volts, less about {led:.1f} that the LED keeps, leaves {amps * ohms:.1f}. "
            f"Divide by {ohms:.0f} ohms: {_milliamps(amps)}. That is Ohm's law.")


def _death(lesson):
    name, amps = lesson.saw.get("burnt", ("led", None))
    if amps is None:
        return "It burnt out."
    return (f"{lesson.guessed('Now leave the resistor out')}{_milliamps(amps)} went through it. It is made for "
            f"{LED_RATED_A * 1000:.0f} milliamps, and {LED_MOST_A * 1000:.0f} is the most.")


def _alone(lesson):
    if lesson.took is None:
        return "You built it."
    helped = "without one hint" if not lesson.hints else f"with {lesson.hints} hint{'s' if lesson.hints > 1 else ''}"
    return f"You built it alone in {lesson.took:.0f} seconds, {helped}."


STEPS = (
    Step("What are we building?",
         "A light you control. One LED, one battery, and one small part that keeps the LED alive.",
         "The standby light on a TV, the numbers on a lift, the flash on a phone: all of them begin with this circuit. "
         "Get it right once and you can read half of any circuit board.", lit=("red led",)),
    Step("The breadboard: where you build",
         "Look inside it. The five holes in each short line are joined by a strip of metal.",
         "So two legs in the same five holes are connected, with no soldering. The gap across the middle joins "
         "nothing. "
         "This is the one thing to know about the board.", inside=True),
    Step("Bring in the power",
         "Pinch the end of the red wire and take it to the marked hole.",
         "Red is the battery's plus. Current comes out here, and it only flows if it can get all the way back to the "
         "black wire.", done=lambda it: it.has("plus"),
         target=lambda it: (("battery", "plus"), ("battery", "plus"), _FIRST), building=True, inside=True,
         lit=("battery",)),
    Step("Add the bodyguard: a resistor",
         "Take the one striped yellow, violet, brown. Put one leg in the same five holes as the red wire.",
         "A resistor holds current back. An LED cannot limit itself: it takes all it is given and dies of it. "
         "The stripes are its number: yellow 4, violet 7, brown one zero. 470 ohms.",
         done=lambda it: it.has("resistor"), target=_in_resistor, building=True, inside=True, lit=(RESISTOR,)),
    Step("Add the light",
         "Take the red LED. Its long leg goes in the same five holes as the resistor's free leg.",
         "An LED is a one-way door: current goes in at the long leg only. The flat side of the rim marks the short "
         "leg. "
         "If it faces the wrong way, turn your wrist.",
         done=lambda it: it.has("led"), target=_in_led, building=True, inside=True, lit=("red led",)),
    Step("Close the circle",
         "Take the end of the black wire to the same five holes as the LED's short leg.",
         "Electricity needs a full circle: out of plus, through the resistor, through the LED, back to minus. Leave "
         "one "
         "gap anywhere and nothing moves. That is why it is called a circuit.",
         done=lambda it: it.has("round"), target=_closing, building=True, inside=True, lit=("battery",)),
    Step("Before you switch it on",
         "What do you think will happen?",
         "Say it or pinch it. Guessing first is what makes it stick, even when you are wrong.",
         asks=("It lights and stays lit", "It burns out", "Nothing happens")),
    Step("Switch it on", "A quick pinch on the battery.", "Watch the dots: they show which way the current goes.",
         done=lambda it: it.lights() is not None, needs_round=True, lit=("battery",)),
    Step("You made light",
         lambda it: f"{it.guessed('Before you switch it on')}{_milliamps(it.saw.get('lit', 0))} are going round, the "
                    "same everywhere in the circle.", _sum, lit=("red led",)),
    Step("Now leave the resistor out",
         "Next, the red wire goes straight to the LED. What will happen?",
         "Nothing real can break here, so here is where to make the mistake.",
         asks=("It shines brighter and is fine", "It burns out", "It goes dark, unharmed"), right=1),
    Step("Do it", "Pinch the red wire's end and move it to the LED's long leg.",
         "The current now has a way round that misses the resistor.",
         done=lambda it: it.burnt(), target=_past_it, inside=True),
    Step("What killed it?", _death,
         "Past its 1.8 volts or so an LED hardly resists at all. With no resistor, only the battery's own small "
         "resistance was left to hold the current back. The heat did the rest."),
    Step("Power off first", "A quick pinch on the battery.",
         "Always switch off before you change a circuit. At 9 volts it is a habit. At a wall socket it saves your "
         "life.",
         done=lambda it: not it.shop.state.on, lit=("battery",)),
    Step("Put the bodyguard back", "Take the red wire back to the resistor's free leg.",
         "Find the fault, then mend the cause, not only the part that died. A new LED alone would go the same way.",
         done=lambda it: it.has("round"), target=_to_resistor, inside=True),
    Step("A new LED", "A quick pinch on the dead LED gives you a new one.",
         "A burnt LED looks like a good one. On a real bench you test it, or swap it for one you trust.",
         done=lambda it: not it.burnt(), lit=("red led", "green led")),
    Step("And on again", "A quick pinch on the battery.", "You broke it, found out why, and mended it.",
         done=lambda it: it.lights() is not None, needs_round=True, lit=("battery",)),
    Step("Now you, alone",
         "The board is empty. Light an LED, and keep it alive. I show you nothing this time.",
         "Think of the circle: plus, resistor, long leg, short leg, minus. Ask for a hint if you are stuck; I count "
         "them.", done=lambda it: it.lights() is not None, alone=True),
    Step("That is yours now", _alone,
         "You know a circuit, a resistor, an LED, Ohm's law, and how to find a fault. Go on to build what you like: "
         "two "
         "LEDs, the switch, the 10k resistor.", lit=("red led",)),
)

