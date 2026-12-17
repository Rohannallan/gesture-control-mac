"""What a circuit does: ngspice works out the volts and amps, and from them follows what moves, gets hot and burns.

No hands, pictures or clock here: which ends are joined comes in, readings come out. The parts are typical ones, not
measured ones. How long a part lasts when it is given too much is worked out from its heat, and is a fair guess, no
more.

Time goes in small steps. In each, ngspice finds the steady state of a circuit in which a capacitor stands as a battery
of the volts it has now behind a resistance of step / farads (backward Euler), a motor as the volts it makes by turning,
and a chip's output as a small resistance to one of its supply pins. What each of them remembers is then moved on. The
program of an Arduino runs along, step by step, outside (arduino.py): here are only its pins.
"""

import ctypes
import math
from dataclasses import dataclass, field

_LIBRARIES = "/opt/homebrew/lib/libngspice.dylib", "/usr/local/lib/libngspice.dylib", "libngspice.dylib"
BATTERY_V, BATTERY_OHM = 9.0, 1.7
WIRE_OHM = 0.02
LED_RATED_A, LED_MOST_A, LED_REVERSE_V, LED_SEEN_A = 0.020, 0.030, 5.0, 0.0003
RESISTOR_MOST_W = 0.25
SHORT_A = 2.0  # more than this out of a small battery is a short circuit
FUSE_A = 0.2  # of the meter, when it measures amps
BUZZER_V = 3.0  # from here on it sounds
_LEAK_OHM = 1e9  # so that an end joined to nothing still has a voltage to work out
# kind -> (degrees hotter for each watt, seconds to get most of the way there, degrees hotter at which it is gone)
_HEAT = {"led": (300.0, 2.0, 100.0), "resistor": (340.0, 8.0, 250.0), "diode": (200.0, 4.0, 150.0),
         "npn": (200.0, 5.0, 125.0), "pnp": (200.0, 5.0, 125.0), "nmos": (62.0, 20.0, 150.0)}
_DRIVER_HEAT = 35.0, 15.0, 125.0  # of its whole body: a motor held still is told of, and after a while too much
SMOKES_AT = 0.6  # of the way to being gone
_CAP_REVERSE_V, _CAP_REVERSE_S = 1.0, 3.0  # an electrolytic one the wrong way round goes after about so long
STEP_S, MOST_STEPS = 0.002, 8  # the longest step, and how many at most for one picture
_SETTLED = 1e-4  # nothing remembered changes by more in a step: there is nothing to go on working out
_FAST_STEPS = 6  # an output that turns round more often than this many steps is not followed any more
# A small toy motor: ohms, volts for each radian a second, the newton metres it loses to rubbing, and its inertia.
_MOTOR_OHM, _MOTOR_K, _MOTOR_RUB, _MOTOR_J = 6.0, 0.010, 0.0006, 2.5e-6
_HELD = 40.0  # times the rubbing, with fingers on its shaft
_TIMER_HIGH_OHM, _TIMER_LOW_OHM = 80.0, 10.0
_CMOS_OHM, _CMOS_MOST_A, _CMOS_LEAST_V = 400.0, 0.01, 3.0  # a 4000 chip's output at 10 V: it gives no more than this
_RELAY_OHM, _RELAY_ON_V, _RELAY_OFF_V = 225.0, 6.5, 1.2
DARK_OHM, ROOM_OHM = 1e6, 10_000.0  # a light sensor's, in the dark and in a lit room
_WARM_B, _WARM_OHM = 3950.0, 10_000.0  # a temperature sensor's: how steeply it falls, and its ohms at 25 degrees
MOVES = {"capacitor", "electrolytic", "inductor", "motor", "timer", "counter", "digits", "flip flop", "arduino",
         "servo"}
_REMEMBERS = MOVES | {"gate", "relay", "driver"}


# A small servo, as an SG90: what it takes standing, turning and held, its volts, and how it is told where to go.
_SERVO_REST_OHM, _SERVO_TURNS_OHM, _SERVO_HELD_OHM = 600.0, 22.0, 7.5
SERVO_LEAST_V, SERVO_MOST_V, _SERVO_DEG_S = 4.0, 6.5, 100.0  # degrees a second for each volt
_SERVO_PULSE_US = 544.0, 2400.0  # at 0 and at 180 degrees, as the Servo library has it
_SERVO_HEARS_US = 400.0, 2600.0
_DRIVER_HIGH_V, _DRIVER_LOW_V = 2.3, 1.5  # at an input of the motor driver: between these it stays as it was
DRIVER_MOST_A, _DRIVER_LOSES_V = 1.2, 2.4  # both motors together; what it keeps for itself
_NANO_GIVES_A = 0.6  # from its 5 volt pin: past this the volts give way
FAR_CM, _SONAR_CM = 100.0, (2.0, 400.0)  # what a distance sensor sees with nothing put before it: a wall; its reach


@dataclass(frozen=True)
class Device:
    name: str
    kind: str  # one of those in _lines
    ends: tuple
    value: float = 0.0  # ohms, farads or henries
    model: str = ""  # for ngspice: how a diode or a transistor behaves; for a gate: what it does


@dataclass(frozen=True)
class Reading:
    volts: float  # from its first end to its last; a chip's: its supply; a transistor's: across what it switches
    amps: float  # in at its first end; a battery's: out of its plus; a switch's: left to right, where it is joined

    @property
    def watts(self):
        return abs(self.volts * self.amps)


class Solved(dict):
    """{name: Reading}, and `at`: {(device, end): volts above the battery's minus}."""

    def __init__(self, readings, at):
        super().__init__(readings)
        self.at = at


@dataclass
class State:
    """What is switched on, how each thing is set, what is burnt out, and what the parts remember."""

    on: bool = False
    thrown: dict = field(default_factory=dict)  # a switch -> the outer end its middle is joined to
    burnt: set = field(default_factory=set)
    pressed: set = field(default_factory=set)  # buttons held down, and motors held still
    turned: dict = field(default_factory=dict)  # a dial -> 0 to 1; a meter -> "volts", "amps" or "ohms"
    light: dict = field(default_factory=dict)  # a light sensor -> 0 dark to 1 a lit room
    far: dict = field(default_factory=dict)  # a distance sensor -> cm to what is before it
    warm: dict = field(default_factory=dict)  # a temperature sensor -> degrees
    memory: dict = field(default_factory=dict)  # volts of a capacitor, amps of a coil, speed of a motor, a chip's bits


class _Vector(ctypes.Structure):
    _fields_ = [
        ("name", ctypes.c_char_p),
        ("type", ctypes.c_int),
        ("flags", ctypes.c_short),
        ("real", ctypes.POINTER(ctypes.c_double)),
        ("complex", ctypes.c_void_p),
        ("length", ctypes.c_int),
    ]


class _Spice:
    """The one ngspice there is in a process. Raises OSError when it is not installed."""

    def __init__(self):
        for path in _LIBRARIES:
            try:
                self._lib = ctypes.CDLL(path)
                break
            except OSError:
                continue
        else:
            raise OSError("the circuit simulator is not installed. In Terminal: brew install libngspice")
        said = ctypes.CFUNCTYPE(ctypes.c_int, ctypes.c_char_p, ctypes.c_int, ctypes.c_void_p)
        ended = ctypes.CFUNCTYPE(
            ctypes.c_int, ctypes.c_int, ctypes.c_bool, ctypes.c_bool, ctypes.c_int, ctypes.c_void_p
        )
        # It calls these for as long as it lives, so they are kept.
        self._calls = said(lambda *_: 0), said(lambda *_: 0), ended(lambda *_: 0)
        self._lib.ngGet_Vec_Info.restype = ctypes.POINTER(_Vector)
        self._lib.ngSpice_Init(*self._calls, None, None, None, None)

    def solve(self, lines, wanted):
        """The steady value of each of `wanted`, or None when it found none."""
        lines = ["circuit", *lines, ".end"]
        self._lib.ngSpice_Circ((ctypes.c_char_p * (len(lines) + 1))(*[line.encode() for line in lines], None))
        self._lib.ngSpice_Command(b"op")
        found = {}
        for name in wanted:
            vector = self._lib.ngGet_Vec_Info(name.encode())
            if not vector or vector.contents.length < 1:
                found = None
                break
            found[name] = vector.contents.real[0]
        for tidy in (b"destroy all", b"remcirc"):
            self._lib.ngSpice_Command(tidy)
        return found


_spice = None

DRIVER_PINS = ("enable 1", "in 1", "out 1", "ground", "ground 2", "out 2", "in 2", "motor supply",
               "enable 2", "in 3", "out 3", "ground 3", "ground 4", "out 4", "in 4", "supply")
# The pins of a thing that are one inside it.
TWINS = {"arduino": (("ground", "ground 2"), ("reset", "reset 2")), "display": (("common", "common 2"),),
         "driver": (("ground", "ground 2", "ground 3", "ground 4"),)}
# The pins of the chips, from pin 1, as their makers number them.
TIMER_PINS = "ground", "trigger", "output", "reset", "control", "threshold", "discharge", "supply"
GATE_PINS = "1a", "1b", "1 out", "2 out", "2a", "2b", "ground", "3a", "3b", "3 out", "4 out", "4a", "4b", "supply"
NOT_PINS = "1 in", "1 out", "2 in", "2 out", "3 in", "3 out", "ground", "4 out", "4 in", "5 out", "5 in", "6 out", \
    "6 in", "supply"
FLIP_PINS = ("1 q", "1 not q", "1 clock", "1 reset", "1 data", "1 set", "ground",
             "2 set", "2 data", "2 reset", "2 clock", "2 not q", "2 q", "supply")
COUNTER_PINS = ("out 5", "out 1", "out 0", "out 2", "out 6", "out 7", "out 3", "ground", "out 8", "out 4", "out 9",
                "carry", "stop", "clock", "reset", "supply")
DIGIT_PINS = ("clock", "stop", "show", "show out", "carry", "f", "g", "ground", "d", "a", "e", "b", "c", "c always",
              "reset", "supply")
DISPLAY_PINS = "e", "d", "common", "c", "dot", "b", "a", "common 2", "f", "g"
# An Arduino Nano's, round from the corner of D1. Those a program works, in the order the chip has them:
NANO_PINS = ("d1", "d0", "reset", "ground", *(f"d{n}" for n in range(2, 14)), "3v3", "aref",
             *(f"a{n}" for n in range(8)), "5v", "reset 2", "ground 2", "vin")
NANO_WORKED = *(f"d{n}" for n in range(14)), *(f"a{n}" for n in range(6))
PIN_MOST_A, PIN_MOST_V = 0.040, 5.5  # of one of its pins: more harms a real one
_PIN_IN_OHM = 50e6  # of one that listens: enough to tie down what floats, and too little to spoil what it measures
_PIN_OHM, _PULL_OHM, _NANO_OHM, _NANO_LEAST_V = 25.0, 35_000.0, 265.0, 2.7
AMP_PINS = "1 out", "1 minus", "1 plus", "ground", "2 plus", "2 minus", "2 out", "supply"
_GATES = {"nand": lambda a, b: not (a and b), "nor": lambda a, b: not (a or b), "and": lambda a, b: a and b,
          "or": lambda a, b: a or b, "xor": lambda a, b: a != b}
SEGMENTS = ("abcdef", "bc", "abged", "abgcd", "fgbc", "afgcd", "afgecd", "abc", "abcdefg", "abcdfg")


def roots(devices, nodes):
    """{place: one place that stands for all that wires join it to}."""
    root = {node: node for node in nodes.values()}

    def top(node):
        while root[node] != node:
            node = root[node]
        return node

    for device in devices:
        if device.kind == "wire":
            ends = [nodes[device.name, end] for end in device.ends if (device.name, end) in nodes]
            if len(ends) == 2:
                root[top(ends[0])] = top(ends[1])
    return {node: top(node) for node in root}


def is_source(device):
    return device.kind in ("battery", "supply")


def source(devices, nodes):
    """The battery or supply that volts are counted from: the first that is plugged in, or the battery."""
    sources = [device for device in devices if is_source(device)]
    return next((one for one in sources if (one.name, one.ends[-1]) in nodes), sources[0])


def _outputs(device, kept):
    """{an output pin: whether it is high} of a chip, from what it remembers."""
    if device.kind == "gate":
        return dict(kept)
    if device.kind == "flip flop":
        return {f"{n} {pin}": kept[f"{n}"] == (pin == "q") for n in (1, 2) for pin in ("q", "not q")}
    if device.kind == "counter":
        return {**{f"out {n}": kept["count"] == n for n in range(10)}, "carry": kept["count"] < 5}
    on = SEGMENTS[kept["count"]] if kept["show"] else ""
    return {**{segment: segment in on for segment in "abcdefg"}, "show out": kept["show"],
            "carry": kept["count"] < 5, "c always": kept["count"] != 2}


_DRIVER_INPUTS = tuple(pin for pin in DRIVER_PINS if pin.startswith(("in", "enable")))


def _new(device):
    """What a thing remembers before anything has happened to it."""
    if device.kind == "gate":
        outs = [end for end in device.ends if end.endswith("out")]
        return dict.fromkeys(outs, False)
    if device.kind == "flip flop":
        return {"1": False, "2": False, "clocks": (True, True)}
    if device.kind == "arduino":
        return {"pins": ("in",) * len(NANO_WORKED), "owed": (0.0,) * len(NANO_WORKED),
                "were": ("in",) * len(NANO_WORKED)}
    if device.kind == "servo":
        return {"angle": 90.0, "goal": None, "turns": False}
    if device.kind == "driver":
        return dict.fromkeys(_DRIVER_INPUTS, False)
    if device.kind in ("counter", "digits"):
        return {"count": 0, "show": True, "clock": True}
    return {"timer": False, "relay": False}.get(device.kind, 0.0)


def _lines(device, number, node, state, dt):
    """What ngspice is told of a device. The meter Vm<number> is in the way of the amps that are read off it."""
    n, name = number, device.name
    first, last, x = node(device.ends[0]), node(device.ends[-1]), f"x{n}"
    meter = f"Vm{n} {first} {x} 0"
    burnt, kept = name in state.burnt, state.memory.get(name)
    kind = device.kind
    if kind == "battery":
        return [meter, f"Vb{n} {x} y{n} {BATTERY_V if state.on else 0}",
                f"Rb{n} y{n} {last} {BATTERY_OHM if state.on else _LEAK_OHM}"]
    if kind == "supply":  # its model is the ohms inside it
        return [meter, f"Vb{n} {x} y{n} {device.value if state.on else 0}",
                f"Rb{n} y{n} {last} {device.model if state.on else _LEAK_OHM}"]
    if kind == "switch" or kind == "relay":
        if kind == "switch":
            middle, left = node(device.ends[1]), state.thrown.get(name, device.ends[0]) == device.ends[0]
            on, off, more = first, last, []
        else:  # ends: coil, coil 2, common, rest, work
            middle, left = node("common"), not kept
            on, off = node("rest"), node("work")
            more = [f"Rc{n} {first} {node('coil 2')} {_RELAY_OHM}"]
        near, far = (on, off) if left else (off, on)
        # The meter is on the side that is joined, and reads from left to right.
        into, out = (near, middle) if left else (middle, near)
        return [f"Vm{n} {into} {x} 0", f"Rs{n} {x} {out} {WIRE_OHM}", f"Ro{n} {far} {middle} {_LEAK_OHM}", *more]
    if kind == "dial":
        share = min(max(state.turned.get(name, 0.5), 0.0), 1.0)
        middle = node("middle")
        return [meter, f"Ra{n} {x} {middle} {max(device.value * share, 1.0)}",
                f"Rb{n} {middle} {last} {max(device.value * (1 - share), 1.0)}"]
    if kind == "display":
        common = node("common")
        found = [f"Vm{n} {node('common 2')} {common} 0"]
        for pin in ("a", "b", "c", "d", "e", "f", "g", "dot"):
            found.append(f"Dd{n}{pin} {node(pin)} {common} seg{n}")
        return [*found, f".model seg{n} D({device.model})"]
    if burnt and kind not in _CHIPS:
        return [meter, f"Rr{n} {x} {last} {_LEAK_OHM}"]
    if kind in ("led", "diode"):
        return [meter, f"Dd{n} {x} {last} d{n}", f".model d{n} D({device.model})"]
    if kind in ("npn", "pnp"):  # ends: emitter, base, collector
        return [f"Vm{n} {last} {x} 0", f"Qq{n} {x} {node('base')} {first} q{n}", f".model q{n} {kind}({device.model})"]
    if kind == "nmos":  # ends: gate, drain, source
        return [f"Vm{n} {node('drain')} {x} 0", f"Mm{n} {x} {first} {last} {last} m{n}",
                f"Dd{n} {last} {x} b{n}", f".model m{n} NMOS({device.model})", f".model b{n} D(IS=1e-12 RS=0.02)"]
    if kind in ("capacitor", "electrolytic"):
        if dt is None:
            return [meter, f"Rr{n} {x} {last} {_LEAK_OHM}"]
        return [meter, f"Vc{n} {x} y{n} {kept or 0.0}", f"Rr{n} y{n} {last} {dt / device.value + 0.05}"]
    if kind == "inductor":
        if dt is None:
            return [meter, f"Rr{n} {x} {last} 0.5"]
        return [meter, f"Rs{n} {x} y{n} 0.5", f"Rl{n} y{n} {last} {device.value / dt}", f"Il{n} y{n} {last} "
        f"{kept or 0.0}"]
    if kind == "motor":
        return [meter, f"Rr{n} {x} y{n} {_MOTOR_OHM}", f"Ve{n} y{n} {last} {_MOTOR_K * (kept or 0.0)}"]
    if kind == "servo":
        ohms = (_SERVO_HELD_OHM if name in state.pressed else _SERVO_TURNS_OHM) if kept["turns"] else _SERVO_REST_OHM
        return [meter, f"Rr{n} {x} {node('ground')} {ohms}", f"Rs{n} {last} {node('ground')} 100000"]
    if kind == "distance sensor":
        return [meter, f"Rr{n} {x} {last} 330", f"Rt{n} {node('trig')} {last} 100000",
                f"Re{n} {node('echo')} {last} 10000"]
    if kind == "driver":
        return _driver(device, n, node, kept, burnt)
    if kind == "buzzer":
        return [meter, f"Dd{n} {x} y{n} d{n}", f"Rr{n} y{n} {last} 350", f".model d{n} D(IS=1e-9)"]
    if kind == "light sensor":
        share = min(max(state.light.get(name, 1.0), 0.0), 1.0)
        return [meter, f"Rr{n} {x} {last} {DARK_OHM * (ROOM_OHM / DARK_OHM) ** share}"]
    if kind == "temperature sensor":
        kelvin = state.warm.get(name, 25.0) + 273.15
        return [meter, f"Rr{n} {x} {last} {_WARM_OHM * math.exp(_WARM_B * (1 / kelvin - 1 / 298.15))}"]
    if kind == "regulator":  # ends: in, ground, out. What comes out goes in as well, and it keeps 1.5 V for itself.
        ground = node("ground")
        return [f"Bg{n} y{n} {ground} V=min({device.value},max(0,v({first})-v({ground})-1.5))", f"Vm{n} y{n} {x} 0",
                f"Rr{n} {x} {last} 0.1", f"Fi{n} {first} {ground} Vm{n} 1", f"Rq{n} {first} {ground} 2000"]
    if kind == "meter":
        how = state.turned.get(name, "volts")
        if how == "ohms":  # it sends a little current through, and reads the volts
            return [meter, f"It{n} {last} {x} 1e-4", f"Rr{n} {x} {last} 1e8"]
        return [meter, f"Rr{n} {x} {last} {1e7 if how == 'volts' else 0.1}"]
    if kind in _CHIPS:
        return _chip(device, n, node, kept, burnt)
    if kind == "arduino":
        return [f"Vm{n} {node('vin')} x{n} 0", *_arduino(n, node, kept)]
    return [meter, f"Rr{n} {x} {last} {device.value or WIRE_OHM}"]  # a resistor, a wire; a button:


_CHIPS = {"timer", "gate", "flip flop", "counter", "digits", "amp", "driver"}


def _arduino(n, node, kept):
    """Its regulators, which only ever give, and its pins as the program has them now."""
    ground, five = node("ground"), node("5v")

    def regulator(name, source, out, volts, ohms, keeps_v, most_a):  # the diode, nearly perfect, keeps it from taking
        s = f"{name}{n}"
        return [f"Bg{s} g{s} {ground} V=min({volts + 0.06},max(0,v({source})-v({ground})-{keeps_v}))"
                f"-20*max(0,i(Vg{s})-{most_a})",
                f"Vg{s} g{s} h{s} 0", f"Rg{s} h{s} k{s} {ohms}", f"Dg{s} k{s} {out} reg{s}",
                f".model reg{s} D(IS=1e-12 N=0.1)", f"Fg{s} {source} {ground} Vg{s} 1"]

    found = [*regulator("v", f"x{n}", five, 5.0, 0.1, 1.1, _NANO_GIVES_A),
             *regulator("w", five, node("3v3"), 3.3, 2.0, 0.1, 0.05),
             f"Rq{n} {five} {ground} {_NANO_OHM}", f"Rg{n} {ground} {node('ground 2')} {WIRE_OHM}",
             f"Rr{n} {node('reset')} {node('reset 2')} {WIRE_OHM}", f"Rp{n} {node('reset')} {five} 10000"]
    for pin, how in zip(NANO_WORKED, kept["pins"]):
        if how == "in":
            found.append(f"Rd{n}{pin} {node(pin)} {ground} {_PIN_IN_OHM}")
        else:
            rail, ohms = ground if how == "low" else five, _PULL_OHM if how == "pull" else _PIN_OHM
            found.append(f"Rd{n}{pin} {node(pin)} {rail} {ohms}")
    return found


def _driver(device, n, node, kept, burnt):
    """Four halves of two bridges. Each joins its output to the motor supply or to ground, and keeps over a volt. What
    flows in at the motor supply is measured."""
    motors, ground = node("motor supply"), node("ground")
    found = [f"Vm{n} {motors} x{n} 0", f"Rq{n} {node('supply')} {ground} 250",
             *(f"Ri{n}{_DRIVER_INPUTS.index(pin)} {node(pin)} {ground} 100000" for pin in _DRIVER_INPUTS),
             *(f"Rg{n}{twin[-1]} {ground} {node(twin)} {WIRE_OHM}" for twin in TWINS["driver"][0][1:])]
    if burnt:
        return found
    for half in range(1, 5):
        if kept["enable 1" if half < 3 else "enable 2"]:
            ends = (f"x{n}", f"d{n}h{half}") if kept[f"in {half}"] else (f"d{n}h{half}", ground)
            found += [f"Dh{n}h{half} {' '.join(ends)} half{n}", f"Rh{n}h{half} d{n}h{half} {node(f'out {half}')} 0.5"]
    return [*found, f".model half{n} D(IS=1e-12 N=1.75)"]


def pin_amps(name, pin, kept, at):
    """What comes out of a pin of an Arduino that drives something, less than nothing when it goes in. `at`: the volts
    of the last step, so it is how its pins were then that counts."""
    how = kept["were"][NANO_WORKED.index(pin)]
    rail = {"low": "ground", "high": "5v"}.get(how)
    return 0.0 if rail is None else (at[name, rail] - at[name, pin]) / _PIN_OHM


def _chip(device, n, node, kept, burnt):
    supply, ground = node("supply"), node("ground")
    found = [f"Vm{n} {supply} x{n} 0", f"Rq{n} x{n} {ground} {15_000 if device.kind in ('timer', 'amp') else 1e7}"]
    if burnt:
        return found
    if device.kind == "timer":
        found += [f"Rt{n} x{n} {node('control')} 5000", f"Ru{n} {node('control')} {ground} 10000",
                  f"Ro{n} {node('output')} {f'x{n}' if kept else ground} {_TIMER_HIGH_OHM if kept else _TIMER_LOW_OHM}",
                  f"Rd{n} {node('discharge')} {ground} {_LEAK_OHM if kept else _TIMER_LOW_OHM}"]
        return found
    if device.kind == "amp":  # its output cannot come nearer than 1.4 V to its supply
        for side in (1, 2):
            s = f"{n}s{side}"
            found += [f"Bo{s} o{s} 0 V=v({ground})+0.02+max(0,v(x{n})-v({ground})-1.4)*(0.5+0.5*"
                      f"tanh(4000*(v({node(f'{side} plus')})-v({node(f'{side} minus')}))))",
                      f"Vo{s} o{s} p{s} 0", f"Ro{s} p{s} {node(f'{side} out')} 50",
                      f"Bh{s} x{n} 0 I=max(0,i(Vo{s}))", f"Bl{s} 0 {ground} I=max(0,-i(Vo{s}))"]
        return found
    for at, (pin, high) in enumerate(_outputs(device, kept).items()):
        rail = f"x{n}" if high else ground
        found.append(f"Bo{n}p{at} {node(pin)} {rail} "
                     f"I={_CMOS_MOST_A}*tanh(v({node(pin)},{rail})/{_CMOS_MOST_A * _CMOS_OHM})")
    return found


def solve(devices, nodes, state, dt=None):
    """The Solved circuit. `nodes`: {(device, end): what it is plugged into}; ends in the same are joined, and one that
    is not there hangs loose. `dt`: seconds that a step takes, or None: everything has come to rest. Raises
    RuntimeError when ngspice finds no answer."""
    global _spice
    _spice = _spice or _Spice()
    numbers, lines, battery = {}, [], source(devices, nodes)
    minus = battery.name, battery.ends[-1]
    numbers[nodes.get(minus, minus)] = "0"
    for device in devices:
        if device.kind in _REMEMBERS and device.name not in state.memory:
            state.memory[device.name] = _new(device)
    for number, device in enumerate(devices):
        def node(end, device=device):
            lead = device.name, end
            return numbers.setdefault(nodes.get(lead, lead), f"n{len(numbers)}")

        if device.kind == "button":
            device = Device(device.name, "wire", device.ends, 0.0 if device.name in state.pressed else _LEAK_OHM)
        lines += _lines(device, number, node, state, dt)
        for end in device.ends:
            node(end)
    lines += [f"Rleak{name} {name} 0 {_LEAK_OHM}" for name in numbers.values() if name != "0"]
    wanted = [f"vm{number}#branch" for number in range(len(devices))]
    found = _spice.solve(lines, wanted + [name for name in numbers.values() if name != "0"])
    if found is None:
        raise RuntimeError("the simulator found no answer for this circuit")
    found["0"] = 0.0
    at = {(device.name, end): found[numbers[nodes.get((device.name, end), (device.name, end))]]
          for device in devices for end in device.ends}
    readings = {}
    for number, device in enumerate(devices):
        amps, name = found[wanted[number]], device.name
        first, last = {"npn": (2, 0), "pnp": (2, 0), "nmos": (1, 2), "relay": (0, 1), "servo": (0, 1)}.get(device.kind,
                                                                                                           (0, -1))
        if device.kind in _CHIPS | {"arduino"}:
            first = device.ends.index("5v" if device.kind == "arduino" else "supply")
            last = device.ends.index("ground")
        volts = at[name, device.ends[first]] - at[name, device.ends[last]]
        readings[name] = Reading(volts, -amps if is_source(device) else amps)
    return Solved(readings, at)


def _moved_on(device, kept, reading, at, dt, held):
    """What a device remembers after a step of `dt` seconds, or when it has come to rest (None)."""
    name, kind = device.name, device.kind
    if kind in ("capacitor", "electrolytic"):
        return kept if dt is None else kept + reading.amps * dt / device.value
    if kind == "inductor":
        return reading.amps
    if kind == "motor":
        if dt is None:
            return kept
        push = _MOTOR_K * reading.amps
        rub = _MOTOR_RUB * (_HELD if held else 1.0)
        if kept == 0.0 and abs(push) <= rub:
            return 0.0
        moved = kept + (push - math.copysign(rub, kept or push)) * dt / _MOTOR_J
        return 0.0 if kept * moved < 0 else moved
    if kind == "relay":
        volts = abs(reading.volts)
        return volts > (_RELAY_OFF_V if kept else _RELAY_ON_V)
    supply = at[name, "supply"] - at[name, "ground"]

    def high(pin, share=0.5):
        return at[name, pin] - at[name, "ground"] > share * supply

    if kind == "timer":
        if supply < _CMOS_LEAST_V or not high("reset", 0.08):
            return False
        control = at[name, "control"] - at[name, "ground"]
        if at[name, "trigger"] - at[name, "ground"] < control / 2:
            return True
        return False if at[name, "threshold"] - at[name, "ground"] > control else kept
    if supply < _CMOS_LEAST_V:
        return _new(device)
    if kind == "driver":
        given = {pin: at[name, pin] - at[name, "ground"] for pin in kept}
        return {pin: volts > _DRIVER_HIGH_V or kept[pin] and volts > _DRIVER_LOW_V for pin, volts in given.items()}
    if kind == "gate":
        if device.model == "not":
            return {f"{n} out": not high(f"{n} in") for n in range(1, 7)}
        return {f"{n} out": bool(_GATES[device.model](high(f"{n}a"), high(f"{n}b"))) for n in range(1, 5)}
    if kind == "flip flop":
        found = {"clocks": tuple(high(f"{n} clock") for n in (1, 2))}
        for n in (1, 2):
            rising = found["clocks"][n - 1] and not kept["clocks"][n - 1]
            found[f"{n}"] = (high(f"{n} set") or not high(f"{n} reset") and
                             (high(f"{n} data") if rising else kept[f"{n}"]))
        return found
    clock = high("clock")
    count = kept["count"] + (clock and not kept["clock"] and not high("stop"))
    return {"count": 0 if high("reset") else count % 10, "clock": clock, "show": kind == "counter" or high("show")}


def talks(devices, nodes):
    """What hears or answers an Arduino in less time than a step: {servo: (Arduino, pin)} and {Arduino: {distance
    sensor: (the pin at its trig, the one at its echo)}}. Only what is joined by wires is heard."""
    root = roots(devices, nodes)
    place = {lead: root[node] for lead, node in nodes.items() if node in root}
    pins = {place[device.name, pin]: (device.name, pin) for device in devices if device.kind == "arduino"
            for pin in NANO_WORKED if (device.name, pin) in place}
    found = {}
    for device in devices:
        if device.kind == "servo" and (pin := pins.get(place.get((device.name, "signal")))) is not None:
            found[device.name] = pin
        elif device.kind == "distance sensor":
            trig, echo = (pins.get(place.get((device.name, end))) for end in ("trig", "echo"))
            if trig and echo and trig[0] == echo[0]:
                found.setdefault(trig[0], {})[device.name] = trig[1], echo[1]
    return found


class Live:
    """A circuit as time goes on: `step` moves it, `settle` finds how it is at rest after a change."""

    def __init__(self, boards=None):
        self._boards = boards  # an arduino.Boards, which runs the programs, where there are any
        self._pulses = {}  # (an Arduino, its pin) -> the microseconds it was last high for
        self.moving = False
        self.too_fast = set()  # chips that turn round faster than is followed
        self.average = {}  # name -> its amps over the last `step`: what the eye makes of a light that flickers
        self._since = {}  # a chip -> steps since its output turned round

    def _remember(self, devices, nodes, state, solved, dt):
        """Moves on what is remembered. The most that anything changed by."""
        most, talk = 0.0, talks(devices, nodes) if any(device.kind == "arduino" for device in devices) else {}
        for device in sorted(devices, key=lambda device: device.kind != "arduino"):
            if device.kind not in _REMEMBERS:
                continue
            was = state.memory[device.name]
            now = (self._ran(device, was, solved.at, dt, state, talk) if device.kind == "arduino" else
                   self._turned(device, was, solved[device.name].volts, dt, state, talk) if device.kind == "servo" else
                   _moved_on(device, was, solved[device.name], solved.at, dt, device.name in state.pressed))
            state.memory[device.name] = now
            if isinstance(was, (dict, bool)):
                turned = now != was
                most = max(most, float(turned))
                if device.kind == "timer" and dt is not None:
                    since = self._since.get(device.name, 1000) + 1
                    if turned:
                        (self.too_fast.add if since < _FAST_STEPS else self.too_fast.discard)(device.name)
                        since = 0
                    self._since[device.name] = since
            else:
                most = max(most, abs(now - was) / (1.0 if device.kind != "motor" else 100.0))
        return most

    def _ran(self, device, kept, at, dt, state, talk):
        """An Arduino after its program has run for `dt` seconds. A pin that is switched faster than that is on in as
        many steps as it was on of the time, which comes to the same for what follows slower."""
        name = device.name
        ground = at[name, "ground"]
        supply = at[name, "5v"] - ground
        if name in state.burnt or supply < _NANO_LEAST_V or at[name, "reset"] - ground < 0.2 * supply:
            self._boards.off(name)
            return _new(device)
        sonars = [(NANO_WORKED.index(trig), NANO_WORKED.index(echo), far if _SONAR_CM[0] <= (
                       far := state.far.get(sensor, FAR_CM)) <= _SONAR_CM[1] else None)
                  for sensor, (trig, echo) in talk.get(name, {}).items()
                  if at[sensor, "vcc"] - at[sensor, "ground"] > SERVO_LEAST_V]
        ran = self._boards.run(name, dt, [at[name, pin] - ground for pin in (*NANO_WORKED, "a6", "a7")], supply, sonars)
        if ran is None:
            return _new(device)
        pins, owed = [], []
        for pin, (how, share, pulse), before in zip(NANO_WORKED, ran, kept["owed"]):
            if pulse is not None:
                self._pulses[name, pin] = pulse
            if how in ("low", "high"):
                before += share
                how = "high" if before >= 0.5 else "low"
                before -= how == "high"
            else:
                before = 0.0
            pins.append(how)
            owed.append(before)
        return {"pins": tuple(pins), "owed": tuple(owed), "were": kept["pins"]}

    def _turned(self, device, kept, volts, dt, state, talk):
        """A servo so many seconds on. It goes where the last pulse on its signal told it to."""
        name = device.name
        if volts < SERVO_LEAST_V or name in state.burnt:
            return {**kept, "turns": False}
        goal = kept["goal"]
        pulse = self._pulses.pop(talk[name], None) if name in talk else None
        if pulse is not None and _SERVO_HEARS_US[0] < pulse < _SERVO_HEARS_US[1]:
            low, high = _SERVO_PULSE_US
            goal = min(max(180 * (pulse - low) / (high - low), 0.0), 180.0)
        away = 0.0 if goal is None else goal - kept["angle"]
        reach = 0.0 if name in state.pressed else _SERVO_DEG_S * volts * dt
        return {"angle": kept["angle"] + math.copysign(min(abs(away), reach), away), "goal": goal,
                "turns": abs(away) > 1.0}

    def settle(self, devices, nodes, state):
        """How it is just after a change. Chips answer one another until none of them changes, or goes round."""
        self.average = {}
        self.moving = any(device.kind in MOVES for device in devices)
        dt = 1e-6 if self.moving else None
        for _ in range(8):
            solved = solve(devices, nodes, state, dt)
            if not self._remember(devices, nodes, state, solved, dt) or self.moving:
                return solved
        self.moving = True  # gates that chase one another round
        return solved

    def step(self, devices, nodes, state, seconds):
        """The Solved circuit so many seconds on."""
        steps = min(max(math.ceil(seconds / STEP_S - 1e-9), 1), MOST_STEPS)
        total = dict.fromkeys((device.name for device in devices), 0.0)
        for _ in range(steps):
            solved = solve(devices, nodes, state, seconds / steps)
            for name, reading in solved.items():
                total[name] += reading.amps / steps
            most = self._remember(devices, nodes, state, solved, seconds / steps)
        self.average = total
        if most < _SETTLED * min(seconds / steps / STEP_S, 1.0) and not any(
                device.kind in ("timer", "arduino", "servo") for device in devices):
            self.moving = False
        return solved

    def forget(self, names):
        """Nothing more is known of chips that are not used now."""
        self.too_fast -= set(names)


class Heat:
    """How hot each part is. `warm` says which of them have just been burnt out by it."""

    def __init__(self):
        self.share = {}  # name -> how far it is to being gone, 0 to 1

    def warm(self, devices, readings, dt):
        gone = []
        for device in devices:
            reading, name = readings[device.name], device.name
            if device.kind in _HEAT:
                per_watt, seconds, most = _HEAT[device.kind]
                goal = reading.watts * per_watt / most
            elif device.kind == "electrolytic":
                goal, seconds = 2.0 * (reading.volts < -_CAP_REVERSE_V), _CAP_REVERSE_S
            elif device.kind == "meter":
                goal, seconds = 2.0 * (abs(reading.amps) > FUSE_A), 0.05
            elif device.kind == "driver":
                per_watt, seconds, most = _DRIVER_HEAT
                goal = abs(reading.amps) * _DRIVER_LOSES_V * per_watt / most
            elif device.kind in ("servo", "distance sensor"):
                goal, seconds = 2.0 * (reading.volts > SERVO_MOST_V or reading.volts < -1.0), 2.0
            elif device.kind == "arduino":
                ground = readings.at[name, "ground"]
                given = [readings.at[name, pin] - ground for pin in (*NANO_WORKED, "a6", "a7", "5v", "3v3")]
                goal, seconds = 2.0 * (max(given) > 1.2 * PIN_MOST_V or min(given) < -1.0), 0.3
            else:
                continue
            was = self.share.get(name, 0.0)
            self.share[name] = share = goal + (was - goal) * math.exp(-dt / seconds)
            if share >= 1.0:
                gone.append(name)
                self.share[name] = 0.0
        return gone
