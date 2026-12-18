"""The lessons of the electronics bench, in the order they are best taken: each part in the box, what it does, the
science of it, and what happens when it is joined to the others. The engine that runs them is circuit_lesson.py.

Every number said is the simulator's; what is written here is only how to say it.
"""

import re

from gesture_control.arduino import sketches
from gesture_control.circuit import BATTERY_V, LED_MOST_A, LED_RATED_A, SEGMENTS
from gesture_control.circuit_lesson import Course, Step, _milliamps
from gesture_control.circuit_library import WIRES, kind_of
from gesture_control.circuit_parts import strip
from gesture_control.circuit_sense import advice, turns

# Light your first LED

_ON = ("switch the power on",)
RESISTOR = "470 ohm resistor"
_FIRST = strip((11, "f"))[0]  # the five holes that are shown to him for the red lead


def _ways(lesson):
    """(the holes of the red lead, those of the resistor's other end, the LED in use, those of its short leg); None
    for what is not so yet."""
    nodes = lesson.shop.nodes()
    plus = nodes.get(("battery", "plus"))
    ends = [nodes.get((RESISTOR, end)) for end in kind_of(RESISTOR).device.ends]
    far = next((b for a, b in (ends, ends[::-1]) if plus is not None and a == plus and b not in (None, plus)), None)
    for led in ("red led", "green led"):
        long, short = nodes.get((led, "long leg")), nodes.get((led, "short leg"))
        if far is not None and long == far and short not in (far, plus):
            return plus, far, led, short
    return plus, far, None, None


def _has(lesson, what):
    plus, far, led, short = _ways(lesson)
    return {"plus": plus, "resistor": far, "led": led,
            "round": led is not None and lesson.shop.nodes().get(("battery", "minus")) == short}[what]


def _led_trouble(lesson):
    step, shop, nodes = lesson.step, lesson.shop, lesson.shop.nodes()
    if step.building and lesson.burnt():
        return "That LED is burnt out. A quick pinch on it gives you a new one"
    if step.building and _has(lesson, "plus") and not _has(lesson, "resistor"):
        plus = nodes[("battery", "plus")]
        other = next((name for (name, _), node in nodes.items()
                      if node == plus and shop.devices[name].kind == "resistor" and name != RESISTOR), None)
        if other is not None:
            return f"That is the {other}. You want 470 ohms: its stripes are yellow, violet, brown"
    if step.building and (far := _has(lesson, "resistor")) and not _has(lesson, "led"):
        if any(nodes.get((led, "short leg")) == far for led in ("red led", "green led")):
            return "That is its short leg, on the flat side of the rim. Turn your wrist to turn the LED round"
    if step.target is _past_it and not shop.state.on:
        return "The power is off. A quick pinch on the battery"
    if step.needs_round and not _has(lesson, "round") and shop.state.on:
        return advice(shop)
    return ""  # nothing else is wrong in this one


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
    plus = _has(lesson, "plus")
    return plus and ((RESISTOR, None), (RESISTOR, "left leg"), plus)


def _in_led(lesson):
    far = _has(lesson, "resistor")
    return far and (("red led", None), ("red led", "long leg"), far)


def _closing(lesson):
    short = _ways(lesson)[3]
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


LED = Course("Light your first LED", "The battery, the breadboard, a resistor and an LED: a circuit, and Ohm's law",
             ("470 ohm resistor", "100 ohm resistor", "10k resistor", "red led", "green led", "switch",
              "yellow wire", "blue wire", "white wire", "orange wire"), (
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
         "black wire.", done=lambda it: _has(it, "plus"),
         target=lambda it: (("battery", "plus"), ("battery", "plus"), _FIRST), building=True, inside=True,
         lit=("battery",)),
    Step("Add the bodyguard: a resistor",
         "Take the one striped yellow, violet, brown. Put one leg in the same five holes as the red wire.",
         "A resistor holds current back. An LED cannot limit itself: it takes all it is given and dies of it. "
         "The stripes are its number: yellow 4, violet 7, brown one zero. 470 ohms.",
         done=lambda it: _has(it, "resistor"), target=_in_resistor, building=True, inside=True, lit=(RESISTOR,)),
    Step("Add the light",
         "Take the red LED. Its long leg goes in the same five holes as the resistor's free leg.",
         "An LED is a one-way door: current goes in at the long leg only. The flat side of the rim marks the short "
         "leg. "
         "If it faces the wrong way, turn your wrist.",
         done=lambda it: _has(it, "led"), target=_in_led, building=True, inside=True, lit=("red led",)),
    Step("Close the circle",
         "Take the end of the black wire to the same five holes as the LED's short leg.",
         "Electricity needs a full circle: out of plus, through the resistor, through the LED, back to minus. Leave "
         "one "
         "gap anywhere and nothing moves. That is why it is called a circuit.",
         done=lambda it: _has(it, "round"), target=_closing, building=True, inside=True, lit=("battery",)),
    Step("Before you switch it on",
         "What do you think will happen?",
         "Say it or pinch it. Guessing first is what makes it stick, even when you are wrong.",
         asks=("It lights and stays lit", "It burns out", "Nothing happens")),
    Step("Switch it on", "A quick pinch on the battery.", "Watch the dots: they show which way the current goes.",
         done=lambda it: it.lights() is not None, needs_round=True, lit=("battery",), does=_ON),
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
         done=lambda it: not it.shop.state.on, lit=("battery",), does=("switch the power off",)),
    Step("Put the bodyguard back", "Take the red wire back to the resistor's free leg.",
         "Find the fault, then mend the cause, not only the part that died. A new LED alone would go the same way.",
         done=lambda it: _has(it, "round"), target=_to_resistor, inside=True),
    Step("A new LED", "A quick pinch on the dead LED gives you a new one.",
         "A burnt LED looks like a good one. On a real bench you test it, or swap it for one you trust.",
         done=lambda it: not it.burnt(), lit=("red led", "green led"), does=("replace the red led",)),
    Step("And on again", "A quick pinch on the battery.", "You broke it, found out why, and mended it.",
         done=lambda it: it.lights() is not None, needs_round=True, lit=("battery",), does=_ON),
    Step("Now you, alone",
         "The board is empty. Light an LED, and keep it alive. I show you nothing this time.",
         "Think of the circle: plus, resistor, long leg, short leg, minus. Ask for a hint if you are stuck; I count "
         "them.", done=lambda it: it.lights() is not None, alone=True,
         joins=((("battery", "plus"), (RESISTOR, "left leg")), ((RESISTOR, "right leg"), ("red led", "long leg")),
                (("red led", "short leg"), ("battery", "minus"))), does=_ON),
    Step("That is yours now", lambda it: _finished(it),
         "You know a circuit, a resistor, an LED, Ohm's law, and how to find a fault. Next: the meter, which measures "
         "volts and amps.", lit=("red led",)),
), _led_trouble)

# What the lessons after the first are made of

_RAILS = ("plus rail", "minus rail")


def _end(said):
    """("meter 2", "red probe") for "meter 2 red probe", ("plus rail", None) for a rail."""
    if said in _RAILS:
        return said, None
    words = said.split()
    for cut in range(len(words) - 1, 0, -1):
        name, end = " ".join(words[:cut]), " ".join(words[cut:])
        if (kind := kind_of(name)) is not None and end in kind.device.ends:
            return name, end
    raise ValueError(said)


def _j(*pairs):
    """The joins of "a to b" for each pair, as Step.joins."""
    return tuple(tuple(_end(one.strip()) for one in pair.split(" to ")) for pair in pairs)


def _on(lesson):
    return lesson.shop.state.on


def _read(lesson, meter="meter"):
    """What a meter shows, without its sign, or None."""
    shown = lesson.shop.meter(meter)
    return None if shown is None else abs(shown[0])


def _volts(lesson, name):
    return abs(lesson.shop.reading(name).volts)


def _amps(lesson, name):
    return abs(lesson.shop.reading(name).amps)


def _switch_on(why, **more):
    return Step("Switch it on", "A quick pinch on the battery.", why, done=_on, does=_ON, lit=("battery",), **more)


def _finished(lesson):
    """How it went, said at the end of a lesson."""
    return (f"{_alone(lesson)} " if lesson.took is not None else "") + "That is lesson " + (
        f"{COURSES.index(lesson.course) + 1} done.")


# Volts and amps: the meter

_IN_ROW = "1k resistor"
METER = Course("Volts and amps: the meter",
               "Measure the push and the flow, share out volts, and why a meter has a fuse",
               ("meter", "meter 2", RESISTOR, _IN_ROW, "red led", "yellow wire", "blue wire"), (
    Step("Two numbers rule every circuit",
         "Volts push and amps flow. Today you measure both, with two meters.",
         "Volts are the push between two points, like the pressure in a water pipe. Amps are how much flows past one "
         "point, like litres a second. A meter measures one of them at a time.", lit=("meter", "meter 2")),
    Step("Set the first meter to amps", "A quick pinch on the first meter changes what it measures. Make it amps.",
         "To count what flows, all of the current has to go through the meter. So inside, measuring amps, it is "
         "nearly a plain wire.", done=lambda it: it.shop.state.turned.get("meter") == "amps",
         does=("switch the meter to amps",), lit=("meter",)),
    Step("Two resistors in a row", "Put the 470 ohm and the 1k resistor in the board, a leg of each in the same five "
         "holes.", "One after the other, the same current has to get through both. Engineers say in series.",
         joins=_j(f"{RESISTOR} right leg to {_IN_ROW} left leg"), inside=True, lit=(RESISTOR, _IN_ROW)),
    Step("Plus into the meter", "Take the red wire, the battery's plus, to the same five holes as the first meter's "
         "red probe.", "The current comes out of plus and goes in at the meter's red probe.",
         joins=_j("battery plus to meter red probe"), inside=True, lit=("meter",)),
    Step("The meter into the resistors", "The first meter's black probe goes to the 470 ohm resistor's free leg.",
         "Now the meter is in the way of the current, as an amp meter must be.",
         joins=_j(f"meter black probe to {RESISTOR} left leg"), inside=True, lit=("meter", RESISTOR)),
    Step("Close the circle", "The black wire goes to the 1k resistor's free leg.",
         "Plus, meter, 470 ohms, 1k, and back to minus: one way round, with nowhere else to go.",
         joins=_j(f"{_IN_ROW} right leg to battery minus"), inside=True, lit=("battery",)),
    Step("Which takes more of the push?", "The battery gives 9 volts to the two resistors. Which gets more of them?",
         "Guess first. Then the meters will tell you.",
         asks=("The 470 ohm one", "The 1k one", "Both the same"), right=1),
    _switch_on("Watch the first meter: it counts the current going round."),
    Step("Read the current",
         lambda it: f"The first meter reads {_read(it) * 1000:.1f} milliamps." if _read(it) is not None else
         "The first meter reads the current.",
         lambda it: f"Work it out: 9 volts over 470 and 1000 ohms together, {9 / 1470 * 1000:.1f} milliamps, less a "
                    "little for the battery's own resistance. That is Ohm's law: amps are volts divided by ohms.",
         lit=("meter",)),
    Step("Measure the push across the 1k", "The second meter's red probe goes to the 1k's leg nearer the 470, and "
         "its black probe to the 1k's other leg.", "Volts are always between two points, so a volt meter goes "
         "across a part, beside it, never in the way.",
         joins=_j(f"meter 2 red probe to {_IN_ROW} left leg", f"meter 2 black probe to {_IN_ROW} right leg"),
         inside=True, lit=("meter 2", _IN_ROW)),
    Step("What the 1k gets",
         lambda it: f"{it.guessed('Which takes more of the push?')}{_read(it, 'meter 2') or 0:.2f} volts across "
                    "the 1k.",
         "The volts are shared out in the same way as the ohms: 1000 of the 1470 ohms is about two thirds, so about "
         "two thirds of the push. Engineers call two resistors like this a divider.", lit=("meter 2",)),
    Step("Now across the 470", "Move the second meter's probes to the 470 ohm resistor's legs: red on the leg nearer "
         "plus.", "Same current, fewer ohms: fewer volts.",
         joins=_j(f"meter 2 red probe to {RESISTOR} left leg", f"meter 2 black probe to {RESISTOR} right leg"),
         inside=True, lit=("meter 2", RESISTOR)),
    Step("They add up",
         lambda it: f"{_read(it, 'meter 2') or 0:.2f} volts across the 470. With the 1k's that is "
                    f"{_volts(it, RESISTOR) + _volts(it, _IN_ROW):.2f}, nearly all of the battery's push.",
         "Round any circle, the pushes add up to what the battery gives: none is lost. That is Kirchhoff's law. The "
         "last bit is the meter's own and the battery's.", lit=("meter 2",)),
    Step("The meter's one danger", "Now take the amp meter's black probe straight to the battery's minus. What will "
         "happen?", "Remember what an amp meter is inside.",
         asks=("It reads the battery's current", "Its fuse blows", "Nothing at all"), right=1),
    Step("Do it", "Move the first meter's black probe to the same five holes as the black wire.",
         "Nothing real can break here.", done=lambda it: "meter" in it.shop.state.burnt,
         joins=_j("meter black probe to battery minus"), inside=True, lit=("meter",)),
    Step("Why the fuse went",
         lambda it: f"{it.guessed('The meter\'s one danger')}Measuring amps the meter is almost a plain wire. Across "
                    "the battery nothing held the current back.",
         "The fuse is a thin wire made to melt first, so that the meter lives. An amp meter goes in the way of the "
         "current, a volt meter across a part. Switch off before you move probes.", lit=("meter",)),
    Step("Now you, alone",
         "The bench is new. Light the red LED with the 470 ohm resistor, and have the first meter count its current. "
         "Set it to amps yourself.", "In the way of the current, never across the battery. I count your hints.",
         done=lambda it: it.lights() is not None and it.shop.state.turned.get("meter") == "amps"
         and (_read(it) or 0) > 0.005, alone=True,
         joins=_j("battery plus to meter red probe", f"meter black probe to {RESISTOR} left leg",
                  f"{RESISTOR} right leg to red led long leg", "red led short leg to battery minus"),
         does=("switch the meter to amps", *_ON)),
    Step("You can measure now", _finished,
         "Volts across, amps in the way, ohms with the power off. Next: switches and buttons, the parts that open and "
         "close the circle.", lit=("meter",)),
))

# Switches and buttons

_SECOND = f"{RESISTOR} 2"
_PRESS_LOOP = _j("battery plus to button one end", f"button other end to {RESISTOR} left leg",
                 f"{RESISTOR} right leg to red led long leg", "red led short leg to battery minus")
SWITCHES = Course("Switches and buttons", "Open and close the circle: a button that springs back, a switch that "
                  "chooses", ("button", "switch", RESISTOR, _SECOND, "red led", "green led", "yellow wire", "blue wire",
                              "white wire"), (
    Step("A gap you control", "Every light switch, key and doorbell does one thing: it opens or closes the circle.",
         "Closed, the current goes round. Open, nothing moves anywhere in it, however strong the battery.",
         lit=("button", "switch")),
    Step("The button first", "Plus goes to one of the button's legs.",
         "Inside the button a metal dome joins its two legs only while you press it. Let go and it springs back.",
         joins=_PRESS_LOOP[:1], inside=True, lit=("button",)),
    Step("Then the resistor", "The button's other leg goes to the 470 ohm resistor.",
         "The resistor is the LED's bodyguard, as in the first lesson.", joins=_PRESS_LOOP[1:2], inside=True,
         lit=(RESISTOR,)),
    Step("Then the LED", "The resistor's free leg goes to the red LED's long leg.", "Long leg towards plus.",
         joins=_PRESS_LOOP[2:3], inside=True, lit=("red led",)),
    Step("Close the circle", "The black wire goes to the LED's short leg.", "Plus, button, resistor, LED, minus.",
         joins=_PRESS_LOOP[3:], inside=True, lit=("battery",)),
    Step("Before you press", "You switch the battery on, and do not touch the button. What happens?",
         "Think of where the gap is.", asks=("The LED lights", "Nothing, until I press", "It burns out"), right=1),
    _switch_on("The battery is on, and the circle still has a gap in it: the button."),
    Step("Press and hold", "Pinch the button and hold it.",
         lambda it: f"{it.guessed('Before you press')}The dome closes the gap, and the circle is whole.",
         done=lambda it: "button" in it.shop.state.pressed and it.glows("red led"),
         does=("hold the button down",), lit=("button",)),
    Step("Let go", "Let go of the button.",
         lambda it: f"{_milliamps(it.saw.get('lit', 0))} while you held it, nothing now. A button is a gap that you "
                    "close with a finger: a doorbell, a key on a keyboard, the button of a lift.",
         done=lambda it: "button" not in it.shop.state.pressed and not it.glows("red led"),
         does=("let go of the button",), lit=("button",)),
    Step("A switch that stays", "The slide switch has three legs. The middle one is joined to the left one or the "
         "right one, whichever side the slider is on.",
         "It stays where you put it, so it can choose: one way in, two ways out. Engineers say single pole, double "
         "throw.", lit=("switch",)),
    Step("Plus to the middle", "Plus goes to the switch's middle pin.", "Whatever comes in at the middle goes out "
         "at the side the slider is on.", joins=_j("switch middle pin to battery plus"), inside=True,
         lit=("switch",)),
    Step("Left: the red LED", "The switch's left pin goes to the 470 ohm resistor, where the button's leg is.",
         "Now the switch can feed the red LED past the button.",
         joins=_j("switch middle pin to battery plus", f"switch left pin to {RESISTOR} left leg"), inside=True,
         lit=("switch", RESISTOR)),
    Step("Right: a second way", "The switch's right pin goes to the second 470 ohm resistor.",
         "A second bodyguard, for a second LED.",
         joins=_j("switch middle pin to battery plus", f"switch left pin to {RESISTOR} left leg",
                  f"switch right pin to {_SECOND} left leg"), inside=True, lit=(_SECOND,)),
    Step("The green LED", "The second resistor's free leg goes to the green LED's long leg.", "Long leg to plus again.",
         joins=_j("switch middle pin to battery plus", f"switch left pin to {RESISTOR} left leg",
                  f"switch right pin to {_SECOND} left leg", f"{_SECOND} right leg to green led long leg"),
         inside=True, lit=("green led",)),
    Step("Its way back", "The green LED's short leg goes to minus, where the red one's is.",
         "Two circles now, sharing plus and minus. The switch chooses which one is closed.",
         joins=_j("switch middle pin to battery plus", f"switch left pin to {RESISTOR} left leg",
                  f"switch right pin to {_SECOND} left leg", f"{_SECOND} right leg to green led long leg",
                  "green led short leg to battery minus"), inside=True, lit=("green led",)),
    Step("Slide it over?", "The red LED is lit. Slide the switch the other way. What will happen?",
         "Follow the middle pin.", asks=("Both light", "The red goes out and the green lights", "Both go out"),
         right=1),
    Step("Slide it", "A quick pinch on the switch.",
         "Pinch it again and it goes back. It stays where you leave it: that is the difference from a button.",
         done=lambda it: it.glows("green led") and not it.glows("red led"), does=("press the switch",),
         lit=("switch",)),
    Step("One way in, two ways out",
         lambda it: f"{it.guessed('Slide it over?')}The middle pin now joins the right one.",
         "A torch is a switch with one way out. A railway point, a radio's band switch, the dimmer and the off on a "
         "lamp: switches that choose.", lit=("switch",)),
    Step("Now you, alone",
         "The bench is new. Build it so that the switch chooses the red LED one way and the green one the other.",
         "One way in at the middle, a resistor on each way out. I count your hints.",
         done=lambda it: it.shop.placed("switch") and it.glows("red led") != it.glows("green led"), alone=True,
         joins=_j("switch middle pin to battery plus", f"switch left pin to {RESISTOR} left leg",
                  f"{RESISTOR} right leg to red led long leg", "red led short leg to battery minus",
                  f"switch right pin to {_SECOND} left leg", f"{_SECOND} right leg to green led long leg",
                  "green led short leg to battery minus"), does=_ON),
    Step("Switched", _finished,
         "You know open and closed, and a switch that chooses. Next: the dial, which shares out the push.",
         lit=("switch",)),
))


# The dial

def _share(lesson, percent):
    return abs(lesson.shop.state.turned.get("dial", 0.5) - percent / 100) < 0.005


_DIVIDER = _j("battery plus to dial right leg", "dial left leg to battery minus", "meter red probe to dial middle",
              "meter black probe to battery minus")
_DIMMER = _j(f"dial middle to {RESISTOR} left leg", f"{RESISTOR} right leg to red led long leg",
             "red led short leg to battery minus")
DIAL = Course("The dial: share out the push", "A potentiometer: a divider you turn, and a dimmer for an LED",
              ("dial", "meter", RESISTOR, "red led", "yellow wire", "blue wire"), (
    Step("A resistor with a slider", "The dial is a 10k resistor with a third leg in the middle that slides along it "
         "when you turn the knob.", "Engineers call it a potentiometer: volume knobs, oven dials and joysticks are "
         "made of them.", lit=("dial",)),
    Step("Across the battery", "Plus to the dial's right leg.", "The whole 10k track goes across the battery.",
         joins=_DIVIDER[:1], inside=True, lit=("dial",)),
    Step("Its other end", "The dial's left leg goes to minus.", "Now 9 volts are spread along the track, from none "
         "at the left end to all of it at the right.", joins=_DIVIDER[:2], inside=True, lit=("dial",)),
    Step("Measure the middle", "The meter's red probe goes to the dial's middle leg.", "The middle leg picks off "
         "the push wherever it touches the track.", joins=_DIVIDER[:3], inside=True, lit=("meter", "dial")),
    Step("And its black probe", "The meter's black probe goes to minus.", "Volts from the middle down to minus.",
         joins=_DIVIDER, inside=True, lit=("meter",)),
    Step("Halfway round", "The knob is halfway. What will the meter read?", "Half the track is above the slider "
         "and half below it.", asks=("9 volts", "About 4.5 volts", "Nothing"), right=1),
    _switch_on("Read the meter."),
    Step("Halfway", lambda it: f"{it.guessed('Halfway round')}{_read(it) or 0:.2f} volts at the middle.",
         "Half the ohms below the slider, half the push. Two resistors in a row share volts as their ohms; the dial "
         "is two resistors whose share you choose.", lit=("meter",)),
    Step("Turn it down", "Turn the dial to 20 percent.", lambda it: f"Now {_read(it) or 0:.2f} volts.",
         done=lambda it: _share(it, 20), does=("turn the dial to 20 percent",), lit=("dial",)),
    Step("Turn it up", "Turn the dial to 90 percent.", lambda it: f"Now {_read(it) or 0:.2f} volts: any push from "
         "none to all of it, by hand.", done=lambda it: _share(it, 90), does=("turn the dial to 90 percent",),
         lit=("dial",)),
    Step("Feed an LED from it", "The dial's middle goes to the 470 ohm resistor.", "Now the middle leg feeds a "
         "circuit of its own.", joins=_DIMMER[:1], inside=True, lit=(RESISTOR,)),
    Step("The LED", "The resistor's free leg goes to the red LED's long leg.", "Long leg towards plus.",
         joins=_DIMMER[:2], inside=True, lit=("red led",)),
    Step("Its way back", "The LED's short leg goes to minus.", "The more push at the middle, the more current.",
         joins=_DIMMER, inside=True, lit=("red led",)),
    Step("Down low?", "Turn the dial to 10 percent. What does the LED do?", "Remember what an LED needs before it "
         "lets any current through.", asks=("Glows a little dimmer", "Goes out", "Burns out"), right=1),
    Step("Down low", "Turn the dial to 10 percent.",
         lambda it: f"{it.guessed('Down low?')}{_read(it) or 0:.2f} volts: less than the LED's 1.8 or so, and below "
                    "that it lets almost nothing through.",
         done=lambda it: _share(it, 10) and not it.glows("red led"), does=("turn the dial to 10 percent",),
         lit=("red led",)),
    Step("Bring it up slowly", "Turn the dial up to 60 percent.",
         lambda it: f"{_amps(it, 'red led') * 1000:.1f} milliamps: a dimmer. Turn it further and it gets "
                    "brighter, up to the most the resistor lets through.",
         done=lambda it: _share(it, 60) and it.glows("red led"), does=("turn the dial to 60 percent",),
         lit=("red led",)),
    Step("Now you, alone", "The bench is new. Make a dimmer: the dial sets how brightly the red LED shines.",
         "Track across the battery, middle to the resistor and the LED. I count your hints.",
         done=lambda it: it.glows("red led") and _amps(it, "dial") > 0.0001, alone=True,
         joins=(*_DIVIDER[:2], *_DIMMER), does=_ON),
    Step("A knob for anything", _finished,
         "A dial shares out the push. Next: diodes, the one-way streets, and why LEDs of other colours need more push.",
         lit=("dial",)),
))


# Diodes

_ONE_WAY = _j(f"battery plus to {RESISTOR} left leg", f"{RESISTOR} right leg to signal diode plain end",
              "signal diode banded end to red led long leg", "red led short leg to battery minus")
_ZENER = _j("battery plus to 1k resistor left leg", "1k resistor right leg to zener diode banded end",
            "zener diode plain end to battery minus", "meter red probe to zener diode banded end",
            "meter black probe to zener diode plain end")
DIODES = Course("Diodes: one-way streets", "A diode lets current one way only; LED colours; a zener holds 5 volts",
                ("signal diode", "zener diode", RESISTOR, "1k resistor", "red led", "blue led", "meter",
                 "yellow wire", "blue wire", "white wire"), (
    Step("A one-way street", "A diode lets current through in one direction only: in at its plain end, out at the "
         "end with the band.", "Every LED is a diode that also gives light. This one only does the one-way part.",
         lit=("signal diode",)),
    Step("Plus and the resistor", "Plus goes to the 470 ohm resistor.", "The bodyguard first, as always.",
         joins=_ONE_WAY[:1], inside=True, lit=(RESISTOR,)),
    Step("The diode, the right way", "The resistor's free leg goes to the diode's plain end.", "Plain end towards "
         "plus, band towards minus: the way it lets current through.", joins=_ONE_WAY[:2], inside=True,
         lit=("signal diode",)),
    Step("The LED after it", "The diode's banded end goes to the red LED's long leg.", "Two one-way streets in a row, "
         "both pointing the same way.", joins=_ONE_WAY[:3], inside=True, lit=("red led",)),
    Step("Back to minus", "The LED's short leg goes to minus.", "The circle is closed.", joins=_ONE_WAY,
         inside=True, lit=("battery",)),
    _switch_on("The LED lights: the diode lets the current through.", needs_round=True),
    Step("What the diode keeps", "Put the meter across the diode: red probe on its plain end, black on its band.",
         "A diode is not free: it keeps a little of the push for itself.",
         joins=_j("meter red probe to signal diode plain end", "meter black probe to signal diode banded end"),
         inside=True, lit=("meter",)),
    Step("0.7 volts", lambda it: f"The meter reads {_read(it) or 0:.2f} volts.",
         "Silicon diodes keep about 0.7 volts, whatever the current. The red LED keeps about 1.8, and that is what "
         "makes its light.", lit=("meter",)),
    Step("The wrong way round?", "Now turn the diode round. What will happen?", "One-way street.",
         asks=("Nothing changes", "The LED goes out", "The diode burns out"), right=1),
    Step("Turn it round", "Turn your wrist with the diode in your hand, or say: flip the diode.",
         lambda it: f"{it.guessed('The wrong way round?')}Backwards a diode lets almost nothing through: it guards "
                    "a circuit against a battery put in the wrong way.",
         done=lambda it: not it.glows("red led"), does=("flip the signal diode",), lit=("signal diode",)),
    Step("And back", "Turn it the right way again.", "The LED lights again.",
         done=lambda it: it.glows("red led"), does=("flip the signal diode",), lit=("signal diode",)),
    Step("Another colour", "Swap the red LED for the blue one.",
         lambda it: f"The blue one keeps {_volts(it, 'blue led'):.1f} volts, the red one kept about 1.8. Bluer light "
                    "carries more energy, and it takes more push to make." if it.shop.placed("blue led") else
         "Bluer light carries more energy, and it takes more push to make.",
         done=lambda it: it.glows("blue led"), does=("swap the red led for the blue led",), lit=("blue led",)),
    Step("A diode used backwards", "The zener diode is made to be used backwards, behind a resistor. Plus goes to "
         "the 1k resistor.", "Backwards, it lets nothing through until the push reaches 5.1 volts, then as much as "
         "it takes to hold it there.", joins=_ZENER[:1], inside=True, lit=("1k resistor",)),
    Step("The zener, band to plus", "The 1k's free leg goes to the zener's banded end.", "Backwards: band towards "
         "plus.", joins=_ZENER[:2], inside=True, lit=("zener diode",)),
    Step("Its plain end to minus", "The zener's plain end goes to minus.", "A second circle, beside the first.",
         joins=_ZENER[:3], inside=True, lit=("zener diode",)),
    Step("Measure it", "Put the meter across the zener: red on the band, black on the plain end.",
         "What is left of the 9 volts, the resistor takes.", joins=_ZENER, inside=True, lit=("meter",)),
    Step("A steady 5 volts", lambda it: f"The meter reads {_read(it) or 0:.2f} volts.",
         lambda it: f"The 1k takes the other {_volts(it, '1k resistor'):.1f}. As the battery runs down, the zener "
                    "still holds about 5.1: a steady supply from an unsteady one.", lit=("meter",)),
    Step("Now you, alone", "The bench is new. Make a steady 5 volts with the zener, and show it on the meter.",
         "A resistor from plus, the zener backwards to minus, the meter across the zener. I count your hints.",
         done=lambda it: it.shop.state.turned.get("meter", "volts") == "volts" and 4.6 < (_read(it) or 0) < 5.6
         and _amps(it, "zener diode") > 0.0005, alone=True, joins=_ZENER, does=_ON),
    Step("One way only", _finished, "You know diodes, LED colours and a zener. Next: the capacitor, a small tank of "
         "charge.", lit=("zener diode",)),
))

# The capacitor

_TANK = "1000 uf capacitor"
_FILL = _j("battery plus to button one end", f"button other end to {RESISTOR} left leg",
           f"{RESISTOR} right leg to {_TANK} plus", f"{_TANK} minus to battery minus",
           f"{_TANK} plus to 1k resistor left leg", "1k resistor right leg to red led long leg",
           "red led short leg to battery minus")
CAPACITOR = Course("The capacitor: a small tank", "It fills with charge and gives it back: a fade, a delay, and why "
                   "its stripe matters", (_TANK, "button", RESISTOR, "1k resistor", "red led",
                                          "yellow wire", "blue wire", "white wire"), (
    Step("A tank for charge", "A capacitor is two metal sheets very close together. Push current in and charge "
         "piles up on them; take the push away and it flows back out.",
         "This one is big: 1000 microfarads. Its stripe marks its minus leg, and it must never be put in the other "
         "way.", lit=(_TANK,)),
    Step("Through the button", "Plus goes to one of the button's legs.", "The button will fill the tank.",
         joins=_FILL[:1], inside=True, lit=("button",)),
    Step("A resistor to fill through", "The button's other leg goes to the 470 ohm resistor.", "An empty tank takes "
         "all the current it can get, for a moment, like a short circuit. The 470 ohms keep that moment gentle.",
         joins=_FILL[:2], inside=True, lit=(RESISTOR,)),
    Step("Into the tank", "The 470's free leg goes to the capacitor's plus, the long leg away from the stripe.",
         "Plus to plus.", joins=_FILL[:3], inside=True, lit=(_TANK,)),
    Step("The tank's minus", "The capacitor's minus goes to the black wire.", "Pressing the button now fills it "
         "from the battery.", joins=_FILL[:4], inside=True, lit=(_TANK,)),
    Step("Something to empty into", "The capacitor's plus also goes to the 1k resistor.",
         "The tank will empty through the resistor and the LED.", joins=_FILL[:5], inside=True,
         lit=("1k resistor",)),
    Step("The LED", "The 1k's free leg goes to the red LED's long leg.", "Long leg towards plus.",
         joins=_FILL[:6], inside=True, lit=("red led",)),
    Step("Back to minus", "The LED's short leg goes to minus.", "Press the button and the LED is fed by the "
         "battery; let go and only the tank is left.", joins=_FILL, inside=True, lit=("red led",)),
    Step("Press, then let go", "You will press the button once and let go. What will the LED do?",
         "Think of a tank of water with a small tap at the bottom.",
         asks=("Go out at once", "Fade out slowly", "Stay lit"), right=1),
    _switch_on("Nothing yet: the button is open, and the tank is empty."),
    Step("Hold it down", "Pinch the button and hold it for a couple of seconds.", lambda it: f"The tank fills: "
         f"{_volts(it, _TANK):.1f} volts. 470 ohms times 1000 microfarads is about half a second; after a few of "
         "those it is as full as it gets.", done=lambda it: "button" in it.shop.state.pressed and _volts(it, _TANK) > 6,
         does=("hold the button down",), lit=("button",)),
    Step("Let go, and watch", "Let go of the button and watch the LED.",
         lambda it: f"{it.guessed('Press, then let go')}1k ohms times 1000 microfarads is one second: in each second "
                    "the tank loses about two thirds of what is left. Engineers call that the time constant.",
         done=lambda it: "button" not in it.shop.state.pressed and not it.glows("red led"),
         does=("let go of the button",), lit=(_TANK,)),
    Step("All tanks", "A camera's flash, the delay of a stair light, the smoothing in a phone charger: each is a "
         "capacitor filling and emptying.", "The bigger the tank or the smaller the tap, the longer it lasts.",
         lit=(_TANK,)),
    Step("The stripe matters", "Turn the capacitor round, so its plus is on minus, and hold the button. What "
         "happens?", "Its inside is a film a few millionths of a millimetre thick, made by the right push.",
         asks=("It fills the other way", "It swells and pops", "Nothing"), right=1),
    Step("Do it", "Turn it round with your wrist, or say: flip the capacitor. Then hold the button down.",
         "Nothing real can break here. Give it a few seconds.", done=lambda it: _TANK in it.shop.state.burnt,
         does=(f"flip the {_TANK}", "hold the button down"), lit=(_TANK,)),
    Step("Why it went",
         lambda it: f"{it.guessed('The stripe matters')}Backwards, the film that keeps its sheets apart is eaten "
                    "away, the current gets through, and it boils.",
         "A real one bulges, hisses and can burst. Read the stripe every time.", lit=(_TANK,)),
    Step("A new one, the right way", "Let go of the button. A quick pinch on the dead capacitor gives you a new one; "
         "put it in with its plus towards the 470 ohm resistor.", "Plus to the higher side.",
         done=lambda it: _TANK not in it.shop.state.burnt and it.holds(_FILL[2:4]),
         does=("let go of the button", f"replace the {_TANK}", f"flip the {_TANK}"), lit=(_TANK,)),
    Step("Now you, alone", "The bench is new. Make the LED stay lit for a while after you let go of the button.",
         "A tank behind the button, and the LED emptying it. I count your hints.",
         done=lambda it: it.glows("red led") and "button" not in it.shop.state.pressed and _amps(it, _TANK) > 0.0002,
         alone=True, joins=_FILL, does=(*_ON, "hold the button down", "let go of the button")),
    Step("Charge kept", _finished, "You know the capacitor, the time constant, and its stripe. Next: sensors that "
         "turn light and heat into volts.", lit=(_TANK,)),
))


# Sensors

_LIGHT = _j("battery plus to light sensor left leg", "light sensor right leg to 10k resistor left leg",
            "10k resistor right leg to battery minus", "meter red probe to 10k resistor left leg",
            "meter black probe to 10k resistor right leg")
_WARM = _j("battery plus to temperature sensor left leg", "temperature sensor right leg to 10k resistor left leg")


def _bright_then_dark(lesson):
    """Whether the meter showed the light, and then the dark."""
    if "light sensor" not in lesson.shop.covered and (_read(lesson) or 0) > 3:
        lesson.saw["bright"] = True
    return lesson.saw.get("bright", False) and "light sensor" in lesson.shop.covered and (_read(lesson) or 9) < 1


SENSORS = Course("Sensors: light and heat", "Parts whose ohms change with the world, read as volts with a divider",
                 ("light sensor", "temperature sensor", "10k resistor", "meter", "yellow wire", "blue wire"), (
    Step("Parts that feel", "A sensor is a part whose ohms change with the world. The light sensor has about ten "
         "thousand ohms in a lit room, and a million in the dark.",
         "A circuit cannot read ohms, but it can read volts. So the sensor is put in a divider, as in the dial "
         "lesson, with a resistor that stays the same.", lit=("light sensor",)),
    Step("The sensor from plus", "Plus goes to the light sensor's left leg.", "The sensor is the top half of the "
         "divider.", joins=_LIGHT[:1], inside=True, lit=("light sensor",)),
    Step("The resistor below it", "The sensor's other leg goes to the 10k resistor.", "The 10k is the bottom half.",
         joins=_LIGHT[:2], inside=True, lit=("10k resistor",)),
    Step("Down to minus", "The 10k's free leg goes to minus.", "The push is shared between them by their ohms.",
         joins=_LIGHT[:3], inside=True, lit=("10k resistor",)),
    Step("Watch the bottom half", "Put the meter across the 10k: red probe on the leg the sensor is on, black on the "
         "other.", "This is the volts a circuit would read.", joins=_LIGHT, inside=True, lit=("meter",)),
    _switch_on("Read the meter."),
    Step("In the light", lambda it: f"{_read(it) or 0:.2f} volts across the 10k.", "In the light the sensor has about "
         "as many ohms as the 10k, so they share the push about equally.", lit=("meter",)),
    Step("In the dark?", "Now cover the sensor with your hand. What will the meter do?",
         "The sensor's ohms go up a hundred times.", asks=("Go up", "Go down", "Stay the same"), right=1),
    Step("Cover it", "Hold your hand over the light sensor, or say: cover the light sensor.",
         lambda it: f"{it.guessed('In the dark?')}{_read(it) or 0:.2f} volts: the sensor takes nearly all of the "
                    "push now.", done=lambda it: "light sensor" in it.shop.covered and (_read(it) or 9) < 1,
         does=("cover the light sensor",), lit=("light sensor",)),
    Step("Uncover it", "Take your hand away.", "Street lights, a phone's screen that dims, a camera's exposure: a "
         "light sensor in a divider.", done=lambda it: "light sensor" not in it.shop.covered and (_read(it) or 0) > 3,
         does=("uncover the light sensor",), lit=("light sensor",)),
    Step("Take it out", "Take the light sensor out of the board.", "Its place is for the temperature sensor.",
         done=lambda it: not it.shop.placed("light sensor"), does=("put the light sensor away",),
         lit=("light sensor",)),
    Step("The heat sensor", "Plus goes to the temperature sensor.", "Its ohms fall as it warms: 10k at 25 degrees. "
         "Engineers say thermistor.", joins=_WARM[:1], inside=True, lit=("temperature sensor",)),
    Step("Into the divider", "Its other leg goes to the 10k, where the light sensor's was.", "The same divider, "
         "another sensor.", joins=_WARM, inside=True, lit=("temperature sensor",)),
    Step("Warm it?", "You will warm it with your hand. What will the meter do?", "Fewer ohms on top.",
         asks=("Go up", "Go down", "Stay the same"), right=0),
    Step("Warm it", "Hold your hand over the temperature sensor, or say: warm the temperature sensor. Give it a few "
         "seconds.", lambda it: f"{it.guessed('Warm it?')}{_read(it) or 0:.2f} volts, and rising as it warms.",
         done=lambda it: "temperature sensor" in it.shop.warmed and (_read(it) or 0) > 5.0,
         does=("warm the temperature sensor",), lit=("temperature sensor",)),
    Step("Heat is slow", lambda it: f"{_read(it) or 0:.2f} volts.", "Light changes the sensor at once; heat takes "
         "seconds to soak in. Fridges, kettles, a fever thermometer and a car's engine all read a thermistor like "
         "this.", lit=("meter",)),
    Step("Now you, alone", "The bench is new. Build a light meter: show the meter in the light, then cover the "
         "sensor and show it in the dark.", "A divider, and the meter across its bottom half. I count your hints.",
         done=_bright_then_dark, alone=True, joins=_LIGHT, does=(*_ON, "cover the light sensor")),
    Step("The world as volts", _finished, "Every sensor becomes volts like this. Next: the transistor, which lets a "
         "small current switch a big one.", lit=("light sensor",)),
))


# Transistors

_LAMP = _j(f"battery plus to {RESISTOR} left leg", f"{RESISTOR} right leg to red led long leg",
           "red led short leg to npn transistor collector", "npn transistor emitter to battery minus")
_BASE = _j("battery plus to button one end", "button other end to 10k resistor left leg",
           "10k resistor right leg to npn transistor base")
_DARK = _j("battery plus to 1m resistor left leg", "1m resistor right leg to npn transistor base",
           "npn transistor base to light sensor left leg", "light sensor right leg to battery minus")
_MIRROR = _j("battery plus to pnp transistor emitter", "pnp transistor collector to green led long leg",
             f"green led short leg to {_SECOND} left leg", f"{_SECOND} right leg to battery minus",
             f"button 2 other end to {_SECOND} right leg", "button 2 one end to 10k resistor 2 right leg",
             "10k resistor 2 left leg to pnp transistor base")
TRANSISTORS = Course("The transistor: a switch worked by current",
                     "A small current into the base lets a big one through: a night light, and NPN and PNP",
                     ("npn transistor", "pnp transistor", RESISTOR, _SECOND, "10k resistor", "10k resistor 2",
                      "1m resistor", "red led", "green led", "button", "button 2", "light sensor", "yellow wire",
                      "blue wire", "white wire", "orange wire", "green wire", "red wire"), (
    Step("Three legs", "A transistor has three legs: collector, base and emitter. A little current into the base "
         "lets a lot run from collector to emitter.", "It is a tap: a small hand turns a big flow. Every chip in "
         "your phone is billions of them.", lit=("npn transistor",)),
    Step("The LED's way", "Plus goes to the 470 ohm resistor.", "First the big current's way: plus, resistor, LED, "
         "then the transistor.", joins=_LAMP[:1], inside=True, lit=(RESISTOR,)),
    Step("The LED", "The resistor's free leg goes to the red LED's long leg.", "Long leg to plus.", joins=_LAMP[:2],
         inside=True, lit=("red led",)),
    Step("Into the collector", "The LED's short leg goes to the transistor's collector.", "The collector is the leg "
         "the big current comes in at.", joins=_LAMP[:3], inside=True, lit=("npn transistor",)),
    Step("Out at the emitter", "The transistor's emitter goes to minus.", "Now the tap is in the way of the LED's "
         "current, and it is shut.", joins=_LAMP, inside=True, lit=("npn transistor",)),
    Step("The small current", "Plus also goes to a leg of the button.", "The button will feed the base.",
         joins=_BASE[:1], inside=True, lit=("button",)),
    Step("The base's resistor", "The button's other leg goes to the 10k resistor.", "The base needs a resistor, as an "
         "LED does: past about 0.7 volts it takes all it is given.", joins=_BASE[:2], inside=True,
         lit=("10k resistor",)),
    Step("Into the base", "The 10k's free leg goes to the transistor's base, its middle leg.", "The small current's "
         "way: plus, button, 10k, base, out at the emitter.", joins=_BASE, inside=True, lit=("npn transistor",)),
    Step("Before you press", "You switch on and do not press. Will the LED light?", "Is any current going into the "
         "base?", asks=("Yes", "No, not until I press", "It burns out"), right=1),
    _switch_on("The tap is shut: no current into the base."),
    Step("Press and hold", "Pinch the button and hold it.", lambda it: it.guessed("Before you press"),
         done=lambda it: "button" in it.shop.state.pressed and it.glows("red led"), does=("hold the button down",),
         lit=("button",)),
    Step("A little lets a lot",
         lambda it: f"{_amps(it, '10k resistor') * 1000:.2f} milliamps into the base let "
                    f"{_amps(it, 'red led') * 1000:.1f} through the LED: "
                    f"{_amps(it, 'red led') / max(_amps(it, '10k resistor'), 1e-9):.0f} times as much.",
         "This transistor could give 200 times its base current, but the 470 ohms hold the LED's current to what it "
         "is. The transistor is fully on: engineers say saturated. That is how it works as a switch.",
         lit=("npn transistor",)),
    Step("Let go", "Let go of the button.", "No base current, no collector current.",
         done=lambda it: "button" not in it.shop.state.pressed and not it.glows("red led"),
         does=("let go of the button",), lit=("button",)),
    Step("A light that comes on in the dark", "Now the light sensor works the base instead of the button. Take the "
         "button out.", "The sensor and a resistor will make a divider for the base, as in the sensor lesson.",
         done=lambda it: not it.shop.placed("button"), does=("put the button away",), lit=("button",)),
    Step("A big resistor from plus", "Plus goes to the 1 megohm resistor, brown, black, green.",
         "A million ohms: very little current, enough for a base.", joins=_DARK[:1], inside=True,
         lit=("1m resistor",)),
    Step("To the base", "Its other leg goes to the transistor's base.", "On its own this would switch the LED on.",
         joins=_DARK[:2], inside=True, lit=("npn transistor",)),
    Step("The sensor pulls it down", "The base also goes to the light sensor's leg.", "In the light the sensor has "
         "few ohms and takes the base's current away to minus.", joins=_DARK[:3], inside=True,
         lit=("light sensor",)),
    Step("Its other leg to minus", "The light sensor's other leg goes to minus.", "In the light: dark. In the dark: "
         "light.", joins=_DARK, inside=True, lit=("light sensor",)),
    Step("Make it dark", "Cover the light sensor with your hand.", "In the dark the sensor has a million ohms, the "
         "base gets its current, and the LED comes on: a night light.",
         done=lambda it: "light sensor" in it.shop.covered and it.glows("red led"),
         does=("cover the light sensor",), lit=("light sensor",)),
    Step("Its mirror image", "There is a second kind: the PNP. It sits on the plus side, and turns on when its base "
         "is pulled down to minus. Plus goes to the PNP's emitter.", "The NPN you used is the more common kind.",
         joins=_MIRROR[:1], inside=True, lit=("pnp transistor",)),
    Step("Its collector to the green LED", "The PNP's collector goes to the green LED's long leg.", "The current "
         "comes out of the collector this time.", joins=_MIRROR[:2], inside=True, lit=("green led",)),
    Step("A resistor below the LED", "The green LED's short leg goes to the second 470 ohm resistor.",
         "The bodyguard can be on either side of the LED.", joins=_MIRROR[:3], inside=True, lit=(_SECOND,)),
    Step("And to minus", "The second 470's free leg goes to minus.", "The big current's way is done.",
         joins=_MIRROR[:4], inside=True, lit=(_SECOND,)),
    Step("A button from minus", "The second button goes beside the second 470's free leg, which is on minus.",
         "The button will pull the base down.", joins=_MIRROR[:5], inside=True, lit=("button 2",)),
    Step("The base's resistor", "The second button's other leg goes to the second 10k resistor.", "Its base current "
         "flows out of the base, down through this, to minus.", joins=_MIRROR[:6], inside=True,
         lit=("10k resistor 2",)),
    Step("To the base", "The second 10k's free leg goes to the PNP's base.", "Press the button and the PNP turns on.",
         joins=_MIRROR, inside=True, lit=("pnp transistor",)),
    Step("Press it", "Pinch the second button and hold it.", "Pulled down, the PNP turns on. It switches the plus "
         "side; the NPN switched the minus side.",
         done=lambda it: "button 2" in it.shop.state.pressed and it.glows("green led"),
         does=("hold button 2 down",), lit=("button 2",)),
    Step("Now you, alone", "The bench is new. Build a night light: the red LED comes on when the light sensor is "
         "covered.", "The LED's way through the NPN, a divider of the 1 megohm and the sensor on its base. I count "
         "your hints.", done=lambda it: "light sensor" in it.shop.covered and it.glows("red led"), alone=True,
         joins=(*_LAMP, *_DARK), does=(*_ON, "cover the light sensor")),
    Step("Small turns big", _finished, "You know NPN and PNP, and a switch worked by light. The mosfet, which is "
         "worked by volts, comes in the motor lesson.", lit=("npn transistor",)),
))

# Motors

def _rpm(lesson):
    return turns(lesson.shop, "motor") if lesson.shop.placed("motor") else 0.0


_SPIN = _j("battery plus to motor one end", "motor other end to battery minus")
_GATE = _j("motor other end to mosfet drain", "mosfet source to battery minus", "battery plus to button one end",
           "button other end to mosfet gate", "mosfet gate to 10k resistor left leg",
           "10k resistor right leg to battery minus", "power diode banded end to battery plus",
           "power diode plain end to mosfet drain")
MOTORS = Course("Motors and the mosfet", "Current turns a motor; held still it takes twenty times as much; a mosfet "
                "switches it", ("motor", "mosfet", "button", "10k resistor", "power diode", "yellow wire",
                                "blue wire", "white wire", "orange wire"), (
    Step("Current into motion", "Inside a motor, current in a coil of wire makes a magnet, and magnets push it round.",
         "Fans, drills, toothbrushes, drones and the wheels of the robot: all of them.", lit=("motor",)),
    Step("Straight to the battery", "Plus goes to one of the motor's wires.", "The motor stays on the mat; its wires "
         "come to the board.", joins=_SPIN[:1], inside=True, lit=("motor",)),
    Step("And back", "The motor's other wire goes to minus.", "Nothing holds the current back but the motor itself.",
         joins=_SPIN, inside=True, lit=("motor",)),
    _switch_on("Watch it spin."),
    Step("Running free", lambda it: f"{_rpm(it):.0f} turns a minute, on {_amps(it, 'motor') * 1000:.0f} "
         "milliamps.", "A turning motor makes a push of its own, against the battery's: engineers say back EMF. "
         "So once it is fast, it takes little current.", lit=("motor",)),
    Step("Hold it still?", "You will hold the motor's shaft so it cannot turn. What happens to the current?",
         "Think of the push it made while it turned.", asks=("It falls", "It rises a lot", "It stays the same"),
         right=1),
    Step("Hold it", "Pinch the motor and hold it still, or say: hold the motor still.",
         lambda it: f"{it.guessed('Hold it still?')}{_amps(it, 'motor') * 1000:.0f} milliamps now.",
         done=lambda it: "motor" in it.shop.state.pressed and _amps(it, "motor") > 0.5,
         does=("hold the motor still",), lit=("motor",)),
    Step("Why it rose", "Held still, it makes no push of its own, and only the copper's few ohms hold the current "
         "back.", "A stalled motor is nearly a short circuit: that is why they burn when they are stuck, and why a "
         "motor's switch must be strong.", lit=("motor",)),
    Step("Let it go", "Let go of the motor.", "Back to running free.",
         done=lambda it: "motor" not in it.shop.state.pressed, does=("let go of the motor",), lit=("motor",)),
    Step("The other way round", "Swap the motor's two wires, and it turns the other way.",
         "Current the other way through the coil makes the magnet the other way. The robot's wheels go forward and "
         "back like this.", lit=("motor",)),
    Step("A switch for it", "Switch off, and take the motor's wire out of minus.", "The motor will be switched by a "
         "mosfet: a switch worked by volts on its gate. It takes no current to hold it on, and it is strong enough "
         "for motors.", done=lambda it: not _on(it) and not it.holds(_SPIN[1:]),
         does=("switch the power off", "take the motor other end out"), lit=("mosfet",)),
    Step("Into the drain", "The motor's other wire goes to the mosfet's drain, its middle leg.", "The drain is where "
         "the motor's current comes in.", joins=_GATE[:1], inside=True, lit=("mosfet",)),
    Step("Out at the source", "The mosfet's source goes to minus.", "The motor's way: plus, motor, drain, source, "
         "minus.", joins=_GATE[:2], inside=True, lit=("mosfet",)),
    Step("A button for the gate", "Plus goes to a leg of the button.", "Pressing it will put 9 volts on the gate.",
         joins=_GATE[:3], inside=True, lit=("button",)),
    Step("To the gate", "The button's other leg goes to the gate.", "From about 2 volts on the gate, it turns on.",
         joins=_GATE[:4], inside=True, lit=("mosfet",)),
    Step("Hold the gate down", "The gate also goes to the 10k resistor.", "A gate takes no current, so on its own it "
         "keeps whatever charge it last had. The 10k empties it when the button lets go.", joins=_GATE[:5],
         inside=True, lit=("10k resistor",)),
    Step("The 10k to minus", "The 10k's free leg goes to minus.", "Now the gate is off unless the button holds it "
         "on.", joins=_GATE[:6], inside=True, lit=("10k resistor",)),
    Step("A diode for the kick", "The power diode goes across the motor, backwards: its band on plus.", "A motor "
         "is a coil. Switched off at once, a coil kicks back with a spike of volts that can kill a mosfet. The diode "
         "gives that kick a way round.", joins=_GATE[:7], inside=True, lit=("power diode",)),
    Step("Its plain end", "The diode's plain end goes to the drain, where the motor's other wire is.", "Backwards, "
         "it does nothing while the motor runs.", joins=_GATE, inside=True, lit=("power diode",)),
    _switch_on("Nothing turns: the gate is off."),
    Step("Press and hold", "Pinch the button and hold it.", lambda it: f"{_rpm(it):.0f} turns a minute. The button "
         "only carries the gate's charge; the mosfet carries the motor's current.",
         done=lambda it: "button" in it.shop.state.pressed and _rpm(it) > 1000, does=("hold the button down",),
         lit=("motor",)),
    Step("Let go", "Let go of the button.", "The 10k empties the gate and the motor coasts to a stop.",
         done=lambda it: "button" not in it.shop.state.pressed and _rpm(it) < 100, does=("let go of the button",),
         lit=("motor",)),
    Step("Now you, alone", "The bench is new. Make the button switch the motor through the mosfet, with the diode "
         "across the motor.", "Motor between plus and drain, source to minus, button and 10k on the gate. I count "
         "your hints.", done=lambda it: "button" in it.shop.state.pressed and _rpm(it) > 1000
         and it.holds(_GATE[6:]), alone=True, joins=(*_SPIN[:1], *_GATE), does=(*_ON, "hold the button down")),
    Step("Things that move", _finished, "You know motors, their stall current, a mosfet and the diode that guards "
         "it. Next: the buzzer and the relay.", lit=("motor",)),
))


# The buzzer and the relay

_BEEP = _j("battery plus to buzzer plus", "buzzer minus to battery minus")
_CLICK = _j("battery plus to button one end", "button other end to relay coil 1", "relay coil 2 to battery minus",
            "power diode banded end to relay coil 1", "power diode plain end to relay coil 2",
            "relay common to battery plus", f"relay work to {RESISTOR} left leg",
            f"{RESISTOR} right leg to red led long leg", "red led short leg to battery minus")
RELAY = Course("The buzzer and the relay", "Sound from volts, and a switch thrown by a magnet",
               ("buzzer", "relay", "button", "power diode", RESISTOR, "red led", "yellow wire", "blue wire",
                "white wire", "orange wire", "green wire", "red wire"), (
    Step("Parts you hear", "The buzzer has its own little circuit inside: give it about 3 volts or more and it "
         "beeps. Its plus is the longer leg.", "Inside, a thin disc is pushed back and forth thousands of times a "
         "second.", lit=("buzzer",)),
    Step("Plus to its plus", "Plus goes to the buzzer's plus.", "This kind cares which way round.",
         joins=_BEEP[:1], inside=True, lit=("buzzer",)),
    Step("Its minus", "The buzzer's minus goes to minus.", "That is all it needs.", joins=_BEEP, inside=True,
         lit=("buzzer",)),
    _switch_on("Listen.", needs_round=True),
    Step("Take it out", "Switch off, and take the buzzer out again.", "Now a switch that is thrown by a magnet.",
         done=lambda it: not _on(it) and not it.shop.placed("buzzer"), does=("switch the power off",
                                                                            "put the buzzer away"),
         lit=("buzzer",)),
    Step("The relay", "A relay is a coil and a switch in one box. Current in the coil makes a magnet, and the magnet "
         "pulls the switch from its rest contact to its work contact.", "The coil's side and the switch's side never "
         "touch: a small 9 volt circuit can switch a big one, even the mains.", lit=("relay",)),
    Step("The button to the coil", "Plus goes to a leg of the button.", "The button will feed the coil.",
         joins=_CLICK[:1], inside=True, lit=("button",)),
    Step("Into coil 1", "The button's other leg goes to the relay's coil 1.", "Coil 1 and coil 2 are the two ends "
         "of the magnet's wire.", joins=_CLICK[:2], inside=True, lit=("relay",)),
    Step("Coil 2 to minus", "The relay's coil 2 goes to minus.", "Press the button and the coil pulls.",
         joins=_CLICK[:3], inside=True, lit=("relay",)),
    Step("A diode across the coil", "The power diode goes across the coil, backwards: band on coil 1.", "As with the "
         "motor: a coil switched off kicks back, and the diode takes the kick.", joins=_CLICK[:4], inside=True,
         lit=("power diode",)),
    Step("Its plain end", "The diode's plain end goes to coil 2.", "That is the coil's side done.",
         joins=_CLICK[:5], inside=True, lit=("power diode",)),
    Step("The switch's side", "Plus also goes to the relay's common, the middle of its switch.", "Common is joined to "
         "rest until the coil pulls, then to work.", joins=_CLICK[:6], inside=True, lit=("relay",)),
    Step("Work: the LED", "The relay's work contact goes to the 470 ohm resistor.", "What is on work comes on while "
         "the coil pulls.", joins=_CLICK[:7], inside=True, lit=(RESISTOR,)),
    Step("The LED", "The resistor's free leg goes to the red LED's long leg.", "Long leg to plus.",
         joins=_CLICK[:8], inside=True, lit=("red led",)),
    Step("Back to minus", "The LED's short leg goes to minus.", "Now the buzzer goes on rest.",
         joins=_CLICK, inside=True, lit=("red led",)),
    Step("The buzzer on rest", "The relay's rest contact goes to the buzzer's plus, and the buzzer's minus to minus.",
         "Rest is joined while the coil does not pull.",
         joins=(*_CLICK, *_j("relay rest to buzzer plus", "buzzer minus to battery minus")), inside=True,
         lit=("buzzer",)),
    Step("Before you press", "You switch on and do not press. What do you hear and see?", "Which contact is common "
         "joined to?", asks=("The LED, no sound", "The buzzer, no light", "Nothing"), right=1),
    _switch_on("Listen."),
    Step("Press and hold", "Pinch the button and hold it.",
         lambda it: f"{it.guessed('Before you press')}The coil pulls: common leaves rest for work. The buzzer stops "
                    "and the LED lights.", done=lambda it: "button" in it.shop.state.pressed and it.glows("red led"),
         does=("hold the button down",), lit=("relay",)),
    Step("Let go", "Let go of the button.", "The spring pulls the switch back to rest. In a real one you would hear "
         "it click.", done=lambda it: "button" not in it.shop.state.pressed and it.shop.buzzing,
         does=("let go of the button",), lit=("relay",)),
    Step("Coils", "The coil in the parts box is the same idea without a switch: a coil keeps its current from "
         "changing at once.", "Coils smooth current in chargers and store energy in the supplies of every phone. "
         "Engineers say inductor.", lit=("relay",)),
    Step("Now you, alone", "The bench is new. Make the button light the LED through the relay, with a diode across "
         "its coil.", "Coil side: button, coil, minus, diode backwards. Switch side: common, work, the LED. I count "
         "your hints.", done=lambda it: "button" in it.shop.state.pressed and it.glows("red led")
         and it.holds(_CLICK[3:5]), alone=True, joins=_CLICK, does=(*_ON, "hold the button down")),
    Step("Thrown by a magnet", _finished, "You know the buzzer, the relay and why coils kick. Next: power, and a "
         "steady 5 volts.", lit=("relay",)),
))


# Power

_FIVE = _j("battery plus to regulator in", "regulator ground to battery minus", "meter red probe to regulator out",
           "meter black probe to battery minus")
_FED = _j(f"regulator out to {RESISTOR} left leg", f"{RESISTOR} right leg to red led long leg",
          "red led short leg to battery minus")
POWER = Course("Power: cells and a steady 5 volts", "The three supplies on the bench, a regulator, and where the "
               "spare volts go", ("regulator", "aa pack", "usb power", "meter", RESISTOR, "red led", "yellow wire",
                                  "blue wire", "white wire"), (
    Step("Where the push comes from", "Three supplies are on the bench: the 9 volt battery, a pack of four AA cells, "
         "and a USB charger.", "Each cell of a battery is a chemical reaction that pushes about 1.5 volts. Put "
         "cells in a row and their pushes add.", lit=("aa pack", "usb power")),
    Step("Measure the AA pack", "The meter's red probe goes to the AA pack's red lead, its plus.", "Its plus.",
         joins=_j("meter red probe to aa pack plus"), inside=True, lit=("meter", "aa pack")),
    Step("And its minus", "The meter's black probe goes to the AA pack's black lead.", "Four cells of 1.5.",
         joins=_j("meter red probe to aa pack plus", "meter black probe to aa pack minus"), inside=True,
         lit=("meter",)),
    Step("Six volts", lambda it: f"The meter reads {_read(it) or 0:.2f} volts.", "Four AA cells give less push than "
         "the 9 volt block, but they can give amps: the 9 volt block is six tiny cells, and gives up when a motor "
         "pulls hard. That is why the robot runs on AA cells.", lit=("aa pack",)),
    Step("Measure the USB power", "Move the meter's probes to the USB lead: red to its plus, black to its minus.",
         "A phone charger.", joins=_j("meter red probe to usb power plus", "meter black probe to usb power minus"),
         inside=True, lit=("usb power",)),
    Step("Five volts", lambda it: f"{_read(it) or 0:.2f} volts.", "USB is always 5 volts: it is made from the mains "
         "by a little circuit that holds it there. The Arduino runs on 5.", lit=("usb power",)),
    Step("A steady 5 from 9", "The regulator turns 7 volts or more into a steady 5. Plus goes to its in, its left "
         "leg.", "Engineers call this one a 7805.", joins=_FIVE[:1], inside=True, lit=("regulator",)),
    Step("Its ground", "The regulator's middle leg, ground, goes to minus.", "Everything is measured from ground.",
         joins=_FIVE[:2], inside=True, lit=("regulator",)),
    Step("Measure its out", "Move the meter's red probe to the regulator's out, its right leg, and its black probe "
         "to the battery's minus.", "What comes out.", joins=_FIVE, inside=True, lit=("meter",)),
    Step("Before you switch on", "What will the meter read?", "The battery gives 9.",
         asks=("9 volts", "5 volts", "4 volts"), right=1),
    _switch_on("Read the meter."),
    Step("Steady", lambda it: f"{it.guessed('Before you switch on')}{_read(it) or 0:.2f} volts.", "As the battery "
         "runs down from 9 to 7, this stays at 5.", lit=("meter",)),
    Step("Feed an LED from it", "The regulator's out goes to the 470 ohm resistor.", "Something to use the 5 volts.",
         joins=_FED[:1], inside=True, lit=(RESISTOR,)),
    Step("The LED", "The resistor's free leg goes to the red LED's long leg.", "Long leg to plus.",
         joins=_FED[:2], inside=True, lit=("red led",)),
    Step("Back to minus", "The LED's short leg goes to minus.", "The LED runs on the steady 5.", joins=_FED,
         inside=True, lit=("red led",)),
    Step("Where the other volts go",
         lambda it: f"The regulator keeps {_volts(it, 'regulator'):.1f} volts for itself, at "
                    f"{_amps(it, 'regulator') * 1000:.1f} milliamps: "
                    f"{_volts(it, 'regulator') * _amps(it, 'regulator') * 1000:.0f} "
                    "milliwatts of heat.",
         "Volts times amps is watts. At half an amp it would be 2 watts, and it would need a metal fin to lose them. "
         "Switching supplies, as in a phone charger, waste far less.", lit=("regulator",)),
    Step("Now you, alone", "The bench is new. Make a steady 5 volts from the battery, and light the LED from it.",
         "In, ground, out. I count your hints.",
         done=lambda it: it.glows("red led") and _amps(it, "regulator") > 0.001, alone=True,
         joins=(*_FIVE[:2], *_FED), does=_ON),
    Step("Powered", _finished, "You know cells, USB, a regulator and heat. Next: the timer chip, which blinks by "
         "itself.", lit=("regulator",)),
))

# Chips

_WIRES = (*(f"{colour} wire" for colour in WIRES), *(f"{colour} wire 2" for colour in WIRES[:5]))
_MORE_WIRES = (*_WIRES, *(f"{colour} wire 2" for colour in WIRES[5:]), *(f"{colour} wire 3" for colour in WIRES))
_RAILED = _j("battery plus to plus rail", "battery minus to minus rail")
_SHOWN = _j(f"{RESISTOR} right leg to red led long leg", "red led short leg to minus rail")


def _fed(chip):
    """A chip's supply and ground joined to the rails."""
    return _j(f"{chip} supply to plus rail", f"{chip} ground to minus rail")


def _rails_step(lit):
    return Step("The rails", "The battery's plus goes to the plus rail, the long red line, and its minus to the "
                "minus rail.", "From here on, everything that wants plus or minus takes it from a rail.",
                joins=_RAILED, inside=True, lit=lit)


def _chip_step(chip, what):
    return Step("Feed the chip", f"The {what}'s supply goes to the plus rail, and its ground to the minus rail.",
                "Every chip needs its own supply, and a chip that has none does nothing at all. Its pins are counted "
                "from the notch, round the chip.", joins=(*_RAILED, *_fed(chip)), inside=True, lit=(chip,))


def _blink(lesson):
    return lesson.shop.blinks("red led")


_TIMER = "timer chip"
_BLINKER = (*_RAILED, *_fed(_TIMER), *_j(
    f"{_TIMER} reset to plus rail", f"{_TIMER} trigger to {_TIMER} threshold", "10 uf capacitor plus to "
    f"{_TIMER} threshold", "10 uf capacitor minus to minus rail", "10k resistor left leg to plus rail",
    f"10k resistor right leg to {_TIMER} discharge", f"47k resistor left leg to {_TIMER} discharge",
    f"47k resistor right leg to {_TIMER} threshold", f"{_TIMER} output to {RESISTOR} left leg"), *_SHOWN)
TIMER = Course("The timer chip: a blinker", "A chip that fills a capacitor and empties it for ever: blinking, and how "
               "fast", (_TIMER, "10k resistor", "47k resistor", "100k resistor", "10 uf capacitor", RESISTOR, "red led",
                        *_WIRES), (
    Step("Your first chip", "A chip is a whole circuit, of many transistors, in a small black box with legs. This "
         "one is the 555: perhaps the most made chip there is.", "It watches a capacitor fill. At two thirds of "
         "the supply it empties it, at one third it lets it fill again, and its output says which it is doing.",
         lit=(_TIMER,)),
    _rails_step((_TIMER,)),
    _chip_step(_TIMER, "timer chip"),
    Step("Reset off", "The chip's reset goes to the plus rail too.", "Reset to minus stops it; tied to plus it "
         "runs.", joins=_BLINKER[:5], inside=True, lit=(_TIMER,)),
    Step("The tank", "The chip's trigger goes to its threshold, and the 10 microfarad capacitor's plus goes there "
         "too, its minus to the minus rail.", "Both pins watch the same capacitor: threshold for full, trigger for "
         "empty.", joins=_BLINKER[:8], inside=True, lit=("10 uf capacitor",)),
    Step("The way in", "The 10k goes from the plus rail to the chip's discharge pin.", "The capacitor will fill "
         "through this.", joins=_BLINKER[:10], inside=True, lit=("10k resistor",)),
    Step("The way out", "The 47k goes from discharge to threshold.", "It fills through both resistors, and empties "
         "through the 47k alone, into the discharge pin.", joins=_BLINKER[:12], inside=True, lit=("47k resistor",)),
    Step("Something to see", "The chip's output goes to the 470 ohm resistor, and the resistor to the red LED, its "
         "short leg to the minus rail.", "The output is high while the capacitor fills.", joins=_BLINKER,
         inside=True, lit=("red led",)),
    Step("How fast?", "When you switch on, how often will it blink?", "57 thousand ohms through 10 microfarads.",
         asks=("About once a second", "Ten times a second", "Once a minute"), right=0),
    _switch_on("Watch the LED."),
    Step("It blinks", lambda it: f"{it.guessed('How fast?')}Once every {_blink(it) or 0:.2f} seconds.",
         "0.69 times the ohms, the 10k and twice the 47k, times the farads: 0.72 seconds. Every blinking light, "
         "beeping alarm and dimmer of the 1980s began like this.", done=lambda it: _blink(it) is not None,
         lit=("red led",)),
    Step("Bigger?", "You will swap the 47k for a 100k. Faster or slower?", "More ohms, slower filling.",
         asks=("Faster", "Slower", "The same"), right=1),
    Step("Swap it", "Swap the 47k resistor for the 100k: say swap the 47k resistor for a 100k resistor.",
         lambda it: f"{it.guessed('Bigger?')}Once every {_blink(it) or 0:.2f} seconds now.",
         done=lambda it: it.shop.placed("100k resistor") and (_blink(it) or 0) > 1.2,
         does=("swap the 47k resistor for a 100k resistor",), lit=("100k resistor",)),
    Step("Now you, alone", "The bench is new. Build the blinker again.", "Rails, the chip's supply and reset, the "
         "tank on threshold and trigger, two resistors, the LED on the output. I count your hints.",
         done=lambda it: _blink(it) is not None, alone=True, joins=_BLINKER, does=_ON),
    Step("Ticking", _finished, "You know the 555, and how a capacitor and resistors set time. Next: the op amp, "
         "which compares.", lit=(_TIMER,)),
))


_AMP = "op amp"
_COMPARE = (*_RAILED, *_fed(_AMP), *_j(
    "dial right leg to plus rail", "dial left leg to minus rail", f"dial middle to {_AMP} 1 plus",
    "light sensor left leg to plus rail", f"light sensor right leg to {_AMP} 1 minus",
    f"{_AMP} 1 minus to 10k resistor left leg", "10k resistor right leg to minus rail",
    f"{_AMP} 1 out to {RESISTOR} left leg"), *_SHOWN)
AMP = Course("The op amp: which is larger?", "Two inputs compared, a hundred thousand times over: a light switch that "
             "you set", (_AMP, "dial", "light sensor", "10k resistor", RESISTOR, "red led", *_WIRES), (
    Step("A chip that compares", "An op amp has two inputs, plus and minus, and one output. It takes the difference "
         "between them and makes it a hundred thousand times larger.", "So the smallest difference sends the "
         "output all the way up, or all the way down: it says which input is larger. Engineers call that a "
         "comparator.", lit=(_AMP,)),
    _rails_step((_AMP,)),
    _chip_step(_AMP, "op amp"),
    Step("A level you set", "The dial goes across the rails, right leg to plus, left leg to minus, and its middle "
         "goes to the op amp's 1 plus input.", "As in the dial lesson: the middle gives any volts you turn it to.",
         joins=_COMPARE[:7], inside=True, lit=("dial",)),
    Step("A level the light sets", "The light sensor goes from the plus rail to the op amp's 1 minus input, and the "
         "10k from there to the minus rail.", "As in the sensor lesson: about half the push in the light, almost "
         "none in the dark.", joins=_COMPARE[:11], inside=True, lit=("light sensor",)),
    Step("The output", "The op amp's 1 out goes to the 470 ohm resistor, the resistor to the red LED, and its short "
         "leg to the minus rail.", "The output feeds the LED.", joins=_COMPARE, inside=True, lit=("red led",)),
    Step("Set the level", "Turn the dial to 30 percent.", "That is 2.7 volts on the plus input.",
         done=lambda it: 0.15 < it.shop.state.turned.get("dial", 0.5) < 0.45, does=("turn the dial to 30 percent",),
         lit=("dial",)),
    Step("In the light?", "In the light the minus input has about 4.5 volts and the plus input 2.7. Will the LED be "
         "lit?", "Its output goes up when plus is the larger.", asks=("Lit", "Dark"), right=1),
    _switch_on("Look at the LED."),
    Step("Make it dark", "Cover the light sensor.", lambda it: f"{it.guessed('In the light?')}Covered, the minus "
         "input falls below 2.7 volts, plus is the larger, and the output jumps up.",
         done=lambda it: "light sensor" in it.shop.covered and it.glows("red led"),
         does=("cover the light sensor",), lit=("light sensor",)),
    Step("Sharp", "Uncover it.", "No dimming in between: the op amp is either full on or full off. The dial sets "
         "how dark is dark. Thermostats, battery alarms and the robot's line sensors work like this.",
         done=lambda it: "light sensor" not in it.shop.covered and not it.glows("red led"),
         does=("uncover the light sensor",), lit=("light sensor",)),
    Step("More than switches", "With a resistor from its output back to its minus input, the op amp stops jumping "
         "and copies the difference, larger by as much as the resistors say.", "That is how a microphone's "
         "thousandths of a volt are made loud enough to hear.", lit=(_AMP,)),
    Step("Now you, alone", "The bench is new. Make the LED come on in the dark, through the op amp.", "Dial on the "
         "plus input, sensor and 10k on the minus input. I count your hints.",
         done=lambda it: "light sensor" in it.shop.covered and it.glows("red led"), alone=True, joins=_COMPARE,
         does=(*_ON, "turn the dial to 30 percent", "cover the light sensor")),
    Step("Compared", _finished, "You know the op amp as a comparator. Next: logic, where volts become yes and no.",
         lit=(_AMP,)),
))


_NAND = "nand chip"


def _inputs(chip):
    return _j("button one end to plus rail", f"button other end to {chip} 1a", f"{chip} 1a to 10k resistor left leg",
              "10k resistor right leg to minus rail", "button 2 one end to plus rail",
              f"button 2 other end to {chip} 1b",
              f"{chip} 1b to 10k resistor 2 left leg", "10k resistor 2 right leg to minus rail",
              f"{chip} 1 out to {RESISTOR} left leg")


_LOGIC = (*_RAILED, *_fed(_NAND), *_inputs(_NAND), *_SHOWN)


def _held(lesson, *buttons):
    return lesson.shop.state.pressed & {"button", "button 2"} == set(buttons)


LOGIC = Course("Logic gates: yes and no", "Volts as yes and no, and chips that decide: NAND, XOR and the rest",
               (_NAND, "xor chip", "button", "button 2", "10k resistor", "10k resistor 2", RESISTOR, "red led",
                *_WIRES), (
    Step("High and low", "Inside a computer there are only two kinds of volts: high, near the supply, and low, near "
         "nothing. High is one, or yes; low is zero, or no.", "A gate is a little decider: it looks at its inputs "
         "and makes its output high or low.", lit=(_NAND,)),
    _rails_step((_NAND,)),
    _chip_step(_NAND, "NAND chip"),
    Step("Input A", "Button one goes from the plus rail to the chip's 1a, and the 10k from 1a to the minus rail.",
         "Pressed, 1a is high. Let go, the 10k pulls it low. An input left floating says anything at all: never "
         "leave one.", joins=_LOGIC[:8], inside=True, lit=("button",)),
    Step("Input B", "Button two goes from the plus rail to 1b, and the second 10k from 1b to the minus rail.",
         "The same for the second input.", joins=_LOGIC[:12], inside=True, lit=("button 2",)),
    Step("The answer", "The chip's 1 out goes to the 470 ohm resistor, then the red LED, its short leg to the "
         "minus rail.", "Lit is yes.", joins=_LOGIC, inside=True, lit=("red led",)),
    Step("NAND", "NAND means not and: its output is low only when both inputs are high. With neither button "
         "pressed, is the LED lit?", "Both inputs are low.", asks=("Lit", "Dark"), right=0),
    _switch_on("Look at the LED."),
    Step("One button", lambda it: f"{it.guessed('NAND')}Hold the first button.", "One high input is not both: still "
         "lit.", done=lambda it: _held(it, "button") and it.glows("red led"), does=("hold the button down",),
         lit=("button",)),
    Step("Both", "Hold the second one as well.", "Both high, and only now the output goes low.",
         done=lambda it: _held(it, "button", "button 2") and not it.glows("red led"),
         does=("hold the button down", "hold button 2 down"), lit=("button 2",)),
    Step("Every gate from NAND", "Let go of both.", "Any logic at all can be built from NANDs alone, a computer "
         "included. The other chips in the box are shortcuts: AND, OR, NOR, NOT, XOR.",
         done=lambda it: _held(it), does=("let go of the button", "let go of button 2"), lit=(_NAND,)),
    Step("Swap for XOR", "Swap the NAND chip for the XOR chip: say swap the nand chip for an xor chip.", "XOR is "
         "yes when its inputs differ. Its pins are the same as the NAND's.",
         done=lambda it: it.shop.placed("xor chip"), does=("swap the nand chip for an xor chip",),
         lit=("xor chip",)),
    Step("Both again?", "With XOR, when you hold both buttons, is the LED lit?", "The same, or different?",
         asks=("Lit", "Dark"), right=1),
    Step("Try it", "Hold one button, then both.", lambda it: f"{it.guessed('Both again?')}One, it lights; both, it "
         "goes dark. XOR is the first half of adding: 1 and 1 make 0, carry 1.",
         done=lambda it: _held(it, "button", "button 2") and not it.glows("red led") and it.shop.placed("xor chip"),
         does=("hold the button down", "hold button 2 down"), lit=("xor chip",)),
    Step("Now you, alone", "The bench is new. Build the NAND: the LED goes dark only while both buttons are held.",
         "Two buttons with their 10k each on 1a and 1b, the LED on 1 out. I count your hints.",
         done=lambda it: _held(it, "button", "button 2") and not it.glows("red led") and it.holds(_LOGIC[2:]),
         alone=True, joins=_LOGIC, does=(*_ON, "hold the button down", "hold button 2 down")),
    Step("Decided", _finished, "You know high and low, NAND and XOR. Next: a chip that remembers.", lit=(_NAND,)),
))


_FLIP = "flip flop chip"
_TOGGLE = (*_RAILED, *_fed(_FLIP), *_j(
    f"{_FLIP} 1 set to minus rail", f"{_FLIP} 1 reset to minus rail", f"{_FLIP} 1 data to {_FLIP} 1 not q",
    "button one end to plus rail", f"button other end to {_FLIP} 1 clock", f"{_FLIP} 1 clock to 10k resistor left leg",
    "10k resistor right leg to minus rail", f"{_FLIP} 1 q to {RESISTOR} left leg"), *_SHOWN)


def _toggled(lesson, times):
    """Whether the LED has changed this many times since the step began."""
    lit, was = lesson.glows("red led"), ("was", lesson.at)
    if lesson.saw.get(was) != lit:
        lesson.saw[was], lesson.saw["changes", lesson.at] = lit, lesson.saw.get(("changes", lesson.at), -1) + 1
    return lesson.saw["changes", lesson.at] >= times


MEMORY = Course("Memory: the flip-flop", "A chip that keeps one bit: press once for on, again for off",
                (_FLIP, "button", "10k resistor", RESISTOR, "red led", *_WIRES), (
    Step("One bit", "A flip-flop keeps one bit, a one or a zero. At the moment its clock goes from low to high it "
         "takes in what is on its data pin, and keeps it on its q pin until the next time.", "Not q is always the "
         "opposite of q. Every memory, every register in a processor, is built of these.", lit=(_FLIP,)),
    _rails_step((_FLIP,)),
    _chip_step(_FLIP, "flip-flop chip"),
    Step("Set and reset", "The chip's 1 set and 1 reset go to the minus rail.", "Those two force it to one or zero "
         "whatever the clock says. Low, they leave it alone.", joins=_TOGGLE[:6], inside=True, lit=(_FLIP,)),
    Step("Feed it its opposite", "1 data goes to 1 not q.", "Whatever it holds, its data is the opposite. So each "
         "clock flips it.", joins=_TOGGLE[:7], inside=True, lit=(_FLIP,)),
    Step("A clock you press", "The button goes from the plus rail to 1 clock, and the 10k from 1 clock to the minus "
         "rail.", "Each press is one rising edge.", joins=_TOGGLE[:11], inside=True, lit=("button",)),
    Step("Show what it holds", "1 q goes to the 470 ohm resistor, then the red LED, its short leg to the minus "
         "rail.", "Lit is one.", joins=_TOGGLE, inside=True, lit=("red led",)),
    _switch_on("It starts at zero."),
    Step("Twice?", "Press once, the LED lights. What does a second press do?", "Its data is always the opposite of "
         "what it holds.", asks=("Lights it more", "Turns it off", "Nothing"), right=1),
    Step("Press it", "Press the button, let go, and press it again.", lambda it: f"{it.guessed('Twice?')}One press "
         "on, the next off: a toggle. And it divides: two presses in, one blink out. Chain them and they count in "
         "binary.", done=lambda it: _toggled(it, 2), does=("press the button",), lit=("button",)),
    Step("It remembers", "Leave it lit, and nothing changes until the next press.", "Unlike a capacitor, it does "
         "not fade: it holds for as long as it has a supply. Take the supply away and it forgets: that is why a "
         "computer's memory empties when it is turned off.", lit=(_FLIP,)),
    Step("Now you, alone", "The bench is new. Build the toggle: each press turns the LED on, then off.",
         "Set and reset low, data to not q, a button with its 10k on the clock, the LED on q. I count your hints.",
         done=lambda it: _toggled(it, 2), alone=True, joins=_TOGGLE, does=(*_ON, "press the button")),
    Step("Remembered", _finished, "You know the flip-flop, a bit of memory. Next: chips that count, and a number "
         "display.", lit=(_FLIP,)),
))


_COUNT = "digit chip"
_DISPLAY = "number display"
_BARS = _j(*(f"{_COUNT} {bar} to {_DISPLAY} {bar}" for bar in "abcdefg"))
_COUNTER = (*_RAILED, *_fed(_COUNT), *_j(
    f"{_COUNT} show to plus rail", f"{_COUNT} stop to minus rail", f"{_COUNT} reset to minus rail",
    "button one end to plus rail", f"button other end to {_COUNT} clock", f"{_COUNT} clock to 10k resistor left leg",
    "10k resistor right leg to minus rail"), *_BARS, *_j(f"{_DISPLAY} common to {RESISTOR} left leg",
                                                         f"{RESISTOR} right leg to minus rail"))


def _digit(lesson):
    """The number the display shows, or None."""
    bars = {name.rsplit("/", 1)[1] for name in lesson.shop.bars()}
    return next((number for number, lit in enumerate(SEGMENTS) if set(lit) == bars), None)


def _counted(lesson, number):
    """Whether the display has come to this number."""
    return _digit(lesson) == number


def _past_nine(lesson):
    """Whether the display has shown 9 in this step, and 0 since."""
    nine = ("nine", lesson.at)
    lesson.saw[nine] = lesson.saw.get(nine, False) or _counted(lesson, 9)
    return lesson.saw[nine] and _counted(lesson, 0)


COUNTING = Course("Counting: a number display", "A chip that counts clocks and lights the bars of a digit",
                  (_COUNT, _DISPLAY, "button", "10k resistor", RESISTOR, *_MORE_WIRES), (
    Step("Seven bars", "The number display is seven LEDs shaped as bars, a to g, with one minus for all of them, "
         "its common.", "Light the right bars and you draw any digit: a 1 is b and c, an 8 is all seven.",
         lit=(_DISPLAY,)),
    Step("A counting chip", "The digit chip counts clocks, 0 to 9, and lights the bars for the number it is on.",
         "Inside it are flip-flops counting, and gates that turn the count into bars. Engineers call it a decade "
         "counter with a decoder.", lit=(_COUNT,)),
    _rails_step((_COUNT,)),
    _chip_step(_COUNT, "digit chip"),
    Step("Show, stop and reset", "The chip's show goes to the plus rail; its stop and reset go to the minus rail.",
         "Show on lets the bars light. Stop and reset low let it count.", joins=_COUNTER[:7], inside=True,
         lit=(_COUNT,)),
    Step("A clock you press", "The button goes from the plus rail to the chip's clock, and the 10k from the clock "
         "to the minus rail.", "Each press, one count.", joins=_COUNTER[:11], inside=True, lit=("button",)),
    Step("The bars", "Each of the chip's bars, a to g, goes to the same bar of the display.", "Seven joins: this is "
         "the long part. I can do it for you if you ask.", joins=_COUNTER[:18], inside=True, lit=(_DISPLAY,)),
    Step("Its common", "The display's common goes to the 470 ohm resistor, and the resistor to the minus rail.",
         "One resistor for all the bars: a real design gives each its own, so an 8 is as bright as a 1.",
         joins=_COUNTER, inside=True, lit=(_DISPLAY,)),
    _switch_on("It shows 0."),
    Step("Count to three", "Press the button three times.", "Each rising edge, one more.",
         done=lambda it: _counted(it, 3), does=("press the button",), lit=("button",)),
    Step("After nine?", "What will it show after 9?", "It only has one digit.", asks=("10", "0", "It stops at 9"),
         right=1),
    Step("Count on", "Press until it goes past 9.", lambda it: f"{it.guessed('After nine?')}Back to 0, and its "
         "carry pin gives one clock to the next chip: put two side by side and they count to 99, as a clock does.",
         done=_past_nine, does=("press the button",), lit=("button",)),
    Step("The counter chip", "The other counter in the box has ten outputs instead of bars: at each clock the next "
         "one goes high.", "With LEDs on its outputs and the 555 on its clock, it makes running lights.",
         lit=(_COUNT,)),
    Step("Now you, alone", "The bench is new. Build the counter, and count to 2.", "Show high, stop and reset low, "
         "the button on the clock, the bars to the display. I count your hints.",
         done=lambda it: _counted(it, 2), alone=True, joins=_COUNTER, does=(*_ON, "press the button")),
    Step("Counted", _finished, "You know how chips count and show numbers. Next: the Arduino, a chip that runs your "
         "program.", lit=(_DISPLAY,)),
))

# The Arduino

_NANO = "arduino nano"
_POWERED = _j(f"battery plus to {_NANO} vin", f"battery minus to {_NANO} ground")
_LAMP9 = _j(f"{_NANO} d9 to {RESISTOR} left leg", f"{RESISTOR} right leg to red led long leg",
            f"red led short leg to {_NANO} ground")
_DIALED = _j(f"{_NANO} 5v to dial right leg", "dial middle to arduino nano a0", f"dial left leg to {_NANO} ground")


def _runs(lesson, program):
    """Whether the Arduino has this program of the bench's, and the power is on."""
    return _on(lesson) and lesson.shop.programs().get(_NANO) == sketches()[program]


def _swings(lesson, name="red led"):
    """Whether the LED has been both dark and bright in this step."""
    light = lesson.shop.light(name)
    low, high = ("low", lesson.at), ("high", lesson.at)
    lesson.saw[low] = lesson.saw.get(low, False) or light < 0.05
    lesson.saw[high] = lesson.saw.get(high, False) or light > 0.3
    return lesson.saw[low] and lesson.saw[high]


ARDUINO = Course("The Arduino: a chip you program", "A small computer that runs your program for ever: blink, fade, "
                 "and a dial it reads", (_NANO, RESISTOR, "red led", "dial", *_WIRES), (
    Step("A computer on a board", "The Arduino is a small computer: a chip that runs a program, 16 million steps a "
         "second, for ever. It reads its pins and switches them.", "Everything else in the box does one thing. This "
         "does whatever its program says, and the program can be changed without touching a wire.", lit=(_NANO,)),
    Step("Power it", "The battery's plus goes to the Arduino's vin, and its minus to its ground.", "Vin takes 7 to 12 "
         "volts, and the board makes its own steady 5 from it, with a regulator like the one in the power lesson.",
         joins=_POWERED, inside=True, lit=(_NANO,)),
    _switch_on("Look at the board's own little light."),
    Step("Its first program", "It blinks its own light: the program it is sold with, called blink.", "A program has "
         "two parts. Setup runs once, at the start. Loop runs again and again, for ever: pin 13 high, wait a second, "
         "pin 13 low, wait a second.", lit=(_NANO,)),
    Step("An LED on pin 9", "Pin 9 goes to the 470 ohm resistor, the resistor to the red LED, and its short leg to "
         "the Arduino's ground.", "A pin gives 5 volts and at most about 20 milliamps: still the LED needs its "
         "resistor.", joins=(*_POWERED, *_LAMP9), inside=True, lit=("red led",)),
    Step("Dimming?", "A pin is only ever fully on or fully off. How could it make the LED dim?", "Think of how fast "
         "it is.", asks=("Switch on and off very fast", "Give fewer volts", "It cannot"), right=0),
    Step("Load fade", "Say: load fade on the arduino. The bench compiles it and puts it on the chip.",
         lambda it: f"{it.guessed('Dimming?')}It switches pin 9 490 times a second. On longer each time, the LED "
                    "looks brighter. Engineers say PWM, pulse width modulation.",
         done=lambda it: _runs(it, "fade") and _swings(it), does=("load fade on the arduino", *_ON),
         lit=(_NANO,)),
    Step("A dial it reads", "The dial's right leg goes to the Arduino's 5v, its left leg to ground, and its middle "
         "to a0.", "A0 to A7 can measure volts: 0 to 5 volts become a number from 0 to 1023.",
         joins=(*_POWERED, *_LAMP9, *_DIALED), inside=True, lit=("dial",)),
    Step("Load dial", "Say: load dial on the arduino. Then turn the dial right up.", "Its loop reads a0, divides by "
         "four, and sets pin 9's brightness from it, ten times a second.",
         done=lambda it: _runs(it, "dial") and it.shop.state.turned.get("dial", 0.5) > 0.85 and it.glows("red led"),
         does=("load dial on the arduino", "turn the dial to 95 percent"), lit=("dial",)),
    Step("Down", "Turn it down low.", "The same wires as the dimmer in the dial lesson could do this. Here the "
         "program decides: it could as well make the LED blink faster as you turn, or light only above half.",
         done=lambda it: _runs(it, "dial") and it.shop.state.turned.get("dial", 0.5) < 0.15,
         does=("turn the dial to 5 percent",), lit=("dial",)),
    Step("Programs of your own", "You can write programs in Arduino's language, which is C++, or ask Ruby to write "
         "one for you: say what it should do.", "Whatever is written runs only on this simulated chip, never on your "
         "Mac.", lit=(_NANO,)),
    Step("Now you, alone", "The bench is new. Power the Arduino, put the LED on pin 9, and make it fade.",
         "Vin and ground, the LED and its resistor from pin 9 to ground, then load fade. I count your hints.",
         done=lambda it: _runs(it, "fade") and _swings(it), alone=True, joins=(*_POWERED, *_LAMP9),
         does=(*_ON, "load fade on the arduino")),
    Step("Programmed", _finished, "You know what a program does with pins: outputs, PWM and reading volts. Next: the "
         "parts of a robot.", lit=(_NANO,)),
))


# Robot parts

_ONE_GROUND = f"aa pack minus to {_NANO} ground 2"
_COMMON = _j(_ONE_GROUND)
_SERVO = _j("aa pack plus to servo plus", "aa pack minus to servo ground", f"servo signal to {_NANO} d9")
_SONAR = _j(f"distance sensor vcc to {_NANO} 5v", f"distance sensor ground to {_NANO} ground",
            f"distance sensor trig to {_NANO} d7", f"distance sensor echo to {_NANO} d8")
_DRIVER = _j(f"{_NANO} 5v to motor driver supply", f"motor driver ground to {_NANO} ground 2",
             "aa pack plus to motor driver motor supply", _ONE_GROUND, f"motor driver enable 1 to {_NANO} d5",
             f"motor driver in 1 to {_NANO} d4", f"motor driver in 2 to {_NANO} d3",
             "motor one end to motor driver out 1", "motor other end to motor driver out 2")


def _angle(lesson):
    return lesson.shop.state.memory.get("servo", {}).get("angle", 90.0)


def _both_ways(lesson):
    """Whether the motor has turned each way in this step."""
    amps = lesson.shop.reading("motor").amps
    for way, seen in (("ahead", amps > 0.02), ("back", amps < -0.02)):
        lesson.saw[way, lesson.at] = lesson.saw.get((way, lesson.at), False) or seen
    return lesson.saw["ahead", lesson.at] and lesson.saw["back", lesson.at]


ROBOT = Course("Robot parts: servo, distance and motors", "An arm that turns to an angle, a sensor that hears how "
               "far, and a driver that turns motors both ways", (_NANO, "servo", "distance sensor", "motor driver",
                                                                  "motor", "aa pack", *_WIRES[:6]), (
    Step("What a robot is made of", "A robot senses, decides and moves. The Arduino decides; these three parts sense "
         "and move.", "The two-wheeled robot on this bench is made of exactly these.", lit=(_NANO,)),
    Step("Power the Arduino", "The battery's plus goes to vin, its minus to the Arduino's ground.", "As in the last "
         "lesson.", joins=_POWERED, inside=True, lit=(_NANO,)),
    Step("The motor driver", "The motor driver's supply goes to the Arduino's 5v, and its ground to "
         "ground 2.", "A pin's 20 milliamps cannot turn a motor. The driver is four strong switches round the motor, "
         "worked by the pins: an H-bridge.", joins=(*_POWERED, *_DRIVER[:2]), inside=True, lit=("motor driver",)),
    Step("Power for the motor", "The AA pack's plus goes to the driver's motor supply, and its minus to the "
         "Arduino's ground 2.", "The motors' current comes from the AA cells, and only passes through the driver. "
         "One ground for all: the pins' volts are measured from the Arduino's ground, and mean nothing to a part "
         "whose ground is apart.", joins=(*_POWERED, *_DRIVER[:4]), inside=True, lit=("motor driver", "aa pack")),
    Step("Which way and how hard", "Enable 1 goes to pin 5, in 1 to pin 4, and in 2 to pin 3.", "In 1 high and in 2 "
         "low: one way. The other way round: backwards. Enable 1 is how hard, with PWM.",
         joins=(*_POWERED, *_DRIVER[:7]),
         inside=True, lit=("motor driver",)),
    Step("The motor", "The motor's wires go to the driver's out 1 and out 2.", "The driver joins them to plus or "
         "minus, either way round.", joins=(*_POWERED, *_DRIVER), inside=True, lit=("motor",)),
    Step("Load drive", "Say: load drive on the arduino, and switch on. Watch the motor.", "Its loop: full ahead, "
         "stop, half power backwards, stop. Two of these and a wheel on each is the robot.",
         done=lambda it: _runs(it, "drive") and _both_ways(it), does=("load drive on the arduino", *_ON),
         lit=("motor",)),
    Step("The servo's power", "Switch off. The AA pack's plus goes to the servo's plus, and its minus to "
         "the servo's ground.",
         "A servo wants 5 to 6 volts, and half an amp when it pushes: more than a 9 volt block or the Arduino's "
         "pins can give.", joins=(*_POWERED, *_DRIVER, *_SERVO[:2]), inside=True, lit=("servo", "aa pack")),
    Step("The servo's signal", "The servo's signal goes to pin 9.", "50 times a second the program sends a pulse: one "
         "thousandth of a second long for 0 degrees, two for 180. Inside, a motor, gears, and a dial that tells it "
         "where it is.", joins=(*_POWERED, *_DRIVER, *_SERVO), inside=True, lit=("servo",)),
    Step("The distance sensor", "The distance sensor's vcc goes to the Arduino's 5v and its ground to ground; "
         "its "
         "trig goes to pin 7 and its echo to pin 8.", "It calls, too high to hear, and listens for the echo, as a "
         "bat does.", joins=(*_POWERED, *_DRIVER, *_SERVO, *_SONAR), inside=True, lit=("distance sensor",)),
    Step("How long?", "Sound goes 343 metres a second. Something is 10 centimetres away. How long until the echo "
         "comes back?", "There and back: 20 centimetres.",
         asks=("About half a thousandth of a second", "About a tenth of a second", "About a second"), right=0),
    Step("Load barrier", "Say: load barrier on the arduino, and switch on.", lambda it: f"{it.guessed('How long?')}"
         "0.58 thousandths. The sensor holds its echo pin high that long, and the program divides by 58 to get "
         "centimetres.", done=lambda it: _runs(it, "barrier"), does=("load barrier on the arduino", *_ON),
         lit=(_NANO,)),
    Step("Come near", "Hold your hand in front of the sensor, or say: put something 10 centimetres from the distance "
         "sensor.", "Nearer than 20 centimetres, the program lifts the barrier to 90 degrees.",
         done=lambda it: _runs(it, "barrier") and abs(_angle(it) - 90) < 5,
         does=("put something 10 centimetres from the distance sensor",), lit=("distance sensor",)),
    Step("Go away", "Take your hand away.", "Further than 30, it lowers it. The gap between 20 and 30 keeps it from "
         "shaking when something stands at the edge: engineers say hysteresis.",
         done=lambda it: _runs(it, "barrier") and _angle(it) < 5,
         does=("take the thing away from the distance sensor",), lit=("servo",)),
    Step("Now you, alone", "The bench is new. Build the barrier: the servo lifts when something comes near the "
         "sensor.", "Battery to the Arduino, AA pack to the servo with one ground, signal on 9, the sensor on 7 and "
         "8. I count your hints.", done=lambda it: _runs(it, "barrier") and abs(_angle(it) - 90) < 5, alone=True,
         joins=(*_POWERED, *_COMMON, *_SERVO, *_SONAR),
         does=(*_ON, "load barrier on the arduino", "put something 10 centimetres from the distance sensor")),
    Step("Every part in the box", _finished, "You have used every part there is. Expert mode is yours now: say "
         "expert mode, and Ruby builds with you.", lit=(_NANO,)),
))

COURSES = (LED, METER, SWITCHES, DIAL, DIODES, CAPACITOR, SENSORS, TRANSISTORS, MOTORS, RELAY, POWER, TIMER, AMP,
           LOGIC, MEMORY, COUNTING, ARDUINO, ROBOT)


def lesson_called(said):
    """The course that is meant by "3", "the transistor lesson" or its title, or None."""
    said = re.sub(r"\b(?:the|lesson|lessons|on|about|number|a|an)\b", " ", said.lower())
    said = " ".join(said.split())
    if said.isdigit():
        return COURSES[int(said) - 1] if 1 <= int(said) <= len(COURSES) else None
    for meant in (said, *said.split()):  # the whole of it, or else a word of it: "arduino nano"
        for word in (meant, meant.removesuffix("s")):  # "capacitors" is the capacitor lesson
            found = next((course for where in ("title", "about") for course in COURSES
                          if len(word) > 2 and word in getattr(course, where).lower()), None)
            if found is not None:
                return found
    return None
