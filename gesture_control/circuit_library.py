"""Every kind of component there is for the electronics bench: what it is called, what it is for, and how it behaves.

There is no end of any of them: a part is made by its name, "470 ohm resistor", and the next one is "470 ohm resistor
2". Resistors and capacitors come in any value that is asked for. The models are typical ones for the type named.
What he has built and stored, a module (circuit_module.py), is a kind like the others: MODULES.
"""

import re
from dataclasses import dataclass, replace

from gesture_control.circuit import (
    AMP_PINS, COUNTER_PINS, DIGIT_PINS, DISPLAY_PINS, DRIVER_PINS, FLIP_PINS, GATE_PINS, NANO_PINS, NOT_PINS,
    TIMER_PINS, Device,
)

_LEGS, _SIDES, _ENDS = ("long leg", "short leg"), ("left leg", "right leg"), ("one end", "other end")
WIRES = "yellow", "blue", "white", "orange", "red", "black", "green"


@dataclass(frozen=True)
class Kind:
    device: Device  # its name is what it is called
    about: str
    real: str = ""  # what to ask for in a shop
    inside: object = None  # the Module, of one that he built himself


def _kind(name, kind, ends, about, real="", value=0.0, model=""):
    return Kind(Device(name, kind, ends, value, model), about, real)


_LED = "A light that lets current through one way only, in at its long leg. It wants about 15 milliamps and does not " \
       "limit them itself, so something else has to."
_RESISTOR = "It holds the current back: the more ohms, the less flows. The coloured bands say how many."
_CAPACITOR = "It stores a little charge and gives it back, like a small tank. With a resistor it makes a delay."
_ELECTROLYTIC = _CAPACITOR + " This kind has a plus and a minus. The wrong way round it swells and pops."
_GATE = "Four small deciders in one chip. Each output is high when {}. Give the chip its supply first, and leave no " \
        "input you use joined to nothing."
_FIXED = [
    _kind("battery", "battery", ("plus", "minus"),
          "A 9 volt block. It pushes current out of its plus, the red lead, round to its minus, the black one.",
          "9 V battery (6LR61) with a switched holder"),
    _kind("red led", "led", _LEGS, _LED, "LED 5 mm red", model="IS=1e-18 N=1.8 RS=3"),  # 1.8 V at 15 mA
    _kind("green led", "led", _LEGS, _LED, "LED 5 mm green", model="IS=1e-20 N=1.9 RS=3"),  # 2.1 V
    _kind("yellow led", "led", _LEGS, _LED, "LED 5 mm yellow", model="IS=1e-19 N=1.9 RS=3"),
    _kind("blue led", "led", _LEGS, _LED + " Blue needs about 3 volts.", "LED 5 mm blue", model="IS=1e-26 N=2.1 RS=5"),
    _kind("white led", "led", _LEGS, _LED + " White is a blue one with a coating. It needs about 3 volts.",
          "LED 5 mm white", model="IS=1e-26 N=2.1 RS=5"),
    _kind("button", "button", _ENDS, "It joins its two legs only while it is pressed.", "Push button 6 x 6 mm"),
    _kind("switch", "switch", ("left pin", "middle pin", "right pin"),
          "Its middle pin is joined to the left pin or to the right one, whichever side the slider is on.",
          "Slide switch SPDT, 2.54 mm"),
    _kind("dial", "dial", ("left leg", "middle", "right leg"),
          "A resistor of 10 kilohms with a contact that slides along it: its middle leg. Turn it to share out the "
          "voltage. Engineers say potentiometer.", "Potentiometer 10k linear", 10_000.0),
    _kind("buzzer", "buzzer", ("plus", "minus"), "It beeps by itself from about 3 volts. Plus has the longer leg.",
          "Active buzzer 3 to 12 V"),
    _kind("motor", "motor", _ENDS,
          "Current turns it. Starting or held still it takes up to twenty times what it takes running free, because a "
          "turning motor pushes back. Swap its wires and it turns the other way.", "DC motor, size 130"),
    _kind("meter", "meter", ("red probe", "black probe"),
          "It measures. Volts: across a part. Amps: in the way of the current, never across the battery, or its fuse "
          "goes. Ohms: with the power off. A quick pinch on it changes what it measures.", "Multimeter"),
    _kind("light sensor", "light sensor", _SIDES,
          "Its resistance falls as light falls on it: about a million ohms in the dark, ten thousand in a lit room. "
          "Hold a hand over it.", "Photoresistor GL5528"),
    _kind("temperature sensor", "temperature sensor", _SIDES,
          "Its resistance falls as it warms: ten thousand ohms at 25 degrees. Hold a hand over it to warm it.",
          "NTC thermistor 10k B3950"),
    _kind("signal diode", "diode", ("plain end", "banded end"), "A one-way street for small currents: it goes on to "
          "its banded end, and keeps about 0.7 volts for itself.", "1N4148", model="IS=2.5e-9 N=1.75 RS=0.6"),
    _kind("power diode", "diode", ("plain end", "banded end"), "A one-way street for up to an amp. Put backwards "
          "across a motor or a relay it catches the kick when they are switched off.", "1N4001",
          model="IS=2.6e-9 N=1.7 RS=0.04"),
    _kind("zener diode", "diode", ("plain end", "banded end"), "Used backwards, behind a resistor: it lets through "
    "just "
          "enough to hold 5.1 volts.", "1N4733A", model="IS=1e-12 RS=2 BV=5.07 IBV=0.005"),
    _kind("coil", "inductor", _SIDES, "It stores energy as magnetism and will not have its current change at once. "
          "Engineers say inductor. This one is 10 millihenries.", "Inductor 10 mH", 0.01),
    _kind("npn transistor", "npn", ("emitter", "base", "collector"), "A switch worked by current: a little into the "
          "base lets about 200 times as much run from collector to emitter. The base needs a resistor.", "PN2222A",
          model="IS=1e-14 BF=200 VAF=100 RB=10 RC=0.3 RE=0.1"),
    _kind("pnp transistor", "pnp", ("emitter", "base", "collector"), "The mirror image of an NPN: it sits at the plus "
          "side, and turns on when its base is pulled down.", "PN2907A", model="IS=1e-14 BF=180 VAF=100 RB=10 "
          "RC=0.3 RE=0.1"),
    _kind("mosfet", "nmos", ("gate", "drain", "source"), "A switch worked by voltage: from about 2 volts on its "
    "gate it "
          "joins drain to source, strong enough for motors. Its gate takes no current, so tie it down with a "
          "resistor.", "IRLZ44N", model="LEVEL=1 VTO=1.8 KP=25 RD=0.01 RS=0.01"),
    _kind("relay", "relay", ("coil 1", "coil 2", "common", "rest", "work"), "A switch pulled over by a magnet. With "
          "9 volts on its coil, common lets go of rest and joins work. The two sides never touch electrically.",
          "Relay SPDT, 9 V coil"),
    _kind("regulator", "regulator", ("in", "ground", "out"), "It turns 7 volts or more into a steady 5, and the rest "
          "into heat.", "L7805", 5.0),
    _kind("timer chip", "timer", TIMER_PINS, "The 555. With two resistors and a capacitor it switches itself on and "
    "off "
          "for ever, or once for a set time.", "NE555"),
    _kind("op amp", "amp", AMP_PINS, "Two amplifiers. Each compares its plus and minus inputs and drives its output to "
          "make them equal, if you feed the output back. Without feedback it only says which is larger.", "LM358"),
    _kind("nand chip", "gate", GATE_PINS, _GATE.format("not both of its inputs are") + " Any logic can be built of "
          "these alone.", "CD4011BE", model="nand"),
    _kind("nor chip", "gate", GATE_PINS, _GATE.format("neither of its inputs is"), "CD4001BE", model="nor"),
    _kind("and chip", "gate", GATE_PINS, _GATE.format("both of its inputs are"), "CD4081BE", model="and"),
    _kind("or chip", "gate", GATE_PINS, _GATE.format("at least one of its inputs is"), "CD4071BE", model="or"),
    _kind("xor chip", "gate", GATE_PINS, _GATE.format("its two inputs differ") + " Adding two bits begins with this.",
          "CD4070BE", model="xor"),
    _kind("not chip", "gate", NOT_PINS, "Six inverters: each output is the opposite of its input.", "CD4069UBE",
          model="not"),
    _kind("flip flop chip", "flip flop", FLIP_PINS, "Two memories of one bit. At each rising clock it takes in what is "
          "on its data pin, and keeps it. All computer memory begins here.", "CD4013BE"),
    _kind("counter chip", "counter", COUNTER_PINS, "At each rising clock the next of its ten outputs goes high: "
    "running "
          "lights. Tie stop and reset to ground.", "CD4017BE"),
    _kind("digit chip", "digits", DIGIT_PINS, "It counts clocks from 0 to 9 and lights the right bars of a number "
          "display. Tie show to the supply, stop and reset to ground.", "CD4026BE"),
    _kind("arduino nano", "arduino", NANO_PINS,
          "A small computer that runs your program for ever: it reads its pins and "
          "switches them, 16 million steps a second. D2 to D13 are on or off, A0 to A7 also measure volts. Give it the "
          "battery at vin and ground; its 5v pin then feeds the rest. A pin gives 20 milliamps, so motors need a "
          "transistor or a motor driver.", "Arduino Nano, ATmega328P, with headers"),
    _kind("servo", "servo", ("plus", "ground", "signal"),
          "A motor with gears that turns its arm to an angle and stays there. A program tells it which, by how long a "
          "pulse on its signal lead is, 50 times a second. It wants 5 to 6 volts, and half an amp when something holds "
          "it.", "Micro servo SG90, 180 degrees"),
    _kind("distance sensor", "distance sensor", ("vcc", "trig", "echo", "ground"),
          "It finds how far away something is, as a bat does: it calls on trig, too high to hear, and its echo pin is "
          "high for as long as the sound is away. 58 millionths of a second for each centimetre. It wants 5 volts.",
          "HC-SR04"),
    _kind("motor driver", "driver", DRIVER_PINS,
          "It turns two motors both ways, from the small currents of a program. In 1 and in 2 say which way, enable 1 "
          "how hard; in 3, in 4 and enable 2 for the other motor. The motors get what comes in at motor supply, less "
          "about two volts. Supply wants 5 volts, for itself.", "L293D"),
    _kind("aa pack", "supply", ("plus", "minus"),
          "Four AA cells in a row, 6 volts together. They give amps where a 9 volt block gives up: this is what feeds "
          "motors and servos.", "Battery holder 4 x AA with leads, and 4 AA cells", 6.0, "0.8"),
    _kind("usb power", "supply", ("plus", "minus"),
          "Five steady volts and up to two amps, from a phone's charger. It can feed the Arduino at its 5v pin.",
          "USB charger 5 V 2 A, and a USB cable with bare ends", 5.0, "0.1"),
    _kind("connector", "connector", ("contact",), "A pin to bring a place in your circuit out. When the circuit is "
          "stored as a module, this becomes one of its pins. Give it a name: label the connector, signal.",
          "Pin header, 1 x 1"),
    _kind("number display", "display", DISPLAY_PINS, "Seven LEDs as bars that make a digit, with one minus for all of "
          "them, common. They need resistors like any LED.", "5161AS, common cathode", model="IS=1e-18 N=1.8 RS=10"),
]
KINDS = {kind.device.name: kind for kind in _FIXED}
KINDS.update({f"{colour} wire": _kind(f"{colour} wire", "wire", _ENDS, "It joins the two places its ends are in.",
                                      "Jumper wire") for colour in WIRES})
MODULES = {}  # name -> the Kind of each thing he has built and stored, the newest first


def module_kind(name, module):
    """The Kind for a Module."""
    pins = tuple(module.pins)
    about = module.about or "You built this one"
    return Kind(Device(name, "module", pins), f"{about.rstrip('.')}. Its pins: {', '.join(pins)}.", f"{name}, your own "
                "module", module)


OHMS = 100, 220, 330, 470, 1000, 2200, 4700, 10_000, 22_000, 47_000, 100_000, 1_000_000
FARADS = 100e-9, 1e-6, 10e-6, 100e-6, 470e-6, 1000e-6


def resistor(ohms):
    """What a resistor of so many ohms is called."""
    if ohms >= 1e6:
        return f"{ohms / 1e6:.4g}m resistor"
    return f"{ohms / 1e3:.4g}k resistor" if ohms >= 1e3 else f"{ohms:.4g} ohm resistor"


def capacitor(farads):
    return f"{farads * 1e9:.4g} nf capacitor" if farads < 0.9995e-6 else f"{farads * 1e6:.4g} uf capacitor"


# The parts box: what lies in each of its drawers, the simplest first.
DRAWERS = (
    ("Basics", ("red led", "green led", "yellow led", "blue led", "white led", "yellow wire",
                "button", "switch", "dial", "buzzer", "motor", "meter")),
    ("Resistors", tuple(map(resistor, OHMS))),
    ("Store, sense", (*map(capacitor, FARADS), "light sensor", "temperature sensor", "signal diode", "power diode",
                      "zener diode", "coil")),
    ("Switch, power", ("npn transistor", "pnp transistor", "mosfet", "relay", "regulator", "timer chip", "op amp",
                       "connector")),
    ("Logic", ("nand chip", "nor chip", "and chip", "or chip", "xor chip", "not chip", "flip flop chip", "counter chip",
               "digit chip", "number display")),
    ("Robots", ("arduino nano", "servo", "distance sensor", "motor driver", "aa pack", "usb power")),
)
_RESISTOR_NAME = re.compile(r"(\d+(?:\.\d+)?)( ohm|k|m) resistor")
_CAPACITOR_NAME = re.compile(r"(\d+(?:\.\d+)?) (nf|uf) capacitor")


def kind_of(name):
    """The Kind for "470 ohm resistor" or "red led 2", or None. Any value there can be has one."""
    base = base_of(name)
    if base in KINDS or base in MODULES:
        return KINDS.get(base) or MODULES[base]
    if (found := _RESISTOR_NAME.fullmatch(base)) is not None:
        ohms = float(found[1]) * {" ohm": 1, "k": 1e3, "m": 1e6}[found[2]]
        if 1 <= ohms <= 1e7 and resistor(ohms) == base:
            return _kind(base, "resistor", _SIDES, _RESISTOR, f"Resistor {base.removesuffix(' resistor')}, 1/4 W", ohms)
    if (found := _CAPACITOR_NAME.fullmatch(base)) is not None:
        farads = float(found[1]) * {"nf": 1e-9, "uf": 1e-6}[found[2]]
        if 0.9e-9 <= farads <= 10_000.1e-6 and capacitor(farads) == base:
            polar = farads >= 0.99e-6
            return _kind(base, "electrolytic" if polar else "capacitor", ("plus", "minus") if polar else _SIDES,
                         _ELECTROLYTIC if polar else _CAPACITOR,
                         f"{'Electrolytic' if polar else 'Ceramic'} capacitor {base.removesuffix(' capacitor')}, 16 V",
                         farads)
    return None


def base_of(name):
    """ "red led 2" -> "red led", and so is "red led 2 in blinker"."""
    return re.sub(r" \d+$", "", name.split(" in ")[0])


def make(name):
    """The Device called that. Raises KeyError when there is no such kind."""
    kind = kind_of(name)
    if kind is None:
        raise KeyError(name)
    return replace(kind.device, name=name)
