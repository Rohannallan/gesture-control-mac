"""What a circuit does: ngspice works out the volts and amps, and from them follows what gets hot and what burns.

No hands, pictures or clock here: which ends are joined comes in, readings come out. The parts are typical ones, not
measured ones: a 5 mm LED, a quarter-watt resistor, a 9 V alkaline block. How long a part lasts when it is given too
much
is worked out from its heat, and is a fair guess, no more.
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
_LEAK_OHM = 1e9  # so that an end joined to nothing still has a voltage to work out
# kind -> (degrees hotter for each watt, seconds to get most of the way there, degrees hotter at which it is gone)
_HEAT = {"led": (300.0, 2.0, 100.0), "resistor": (340.0, 8.0, 250.0)}
SMOKES_AT = 0.6  # of the way to being gone


@dataclass(frozen=True)
class Device:
    name: str
    kind: str  # "battery", "resistor", "led", "switch" or "wire"
    ends: tuple
    ohms: float = 0.0
    diode: str = ""  # an LED's: how its current grows with its voltage


@dataclass(frozen=True)
class Reading:
    volts: float  # from its first end to its last
    amps: float  # in at its first end; a battery's: out of its plus; a switch's: left to right, where it is joined

    @property
    def watts(self):
        return abs(self.volts * self.amps)


@dataclass
class State:
    """What is switched on, which way each switch lies, and what is burnt out."""

    on: bool = False
    thrown: dict = field(default_factory=dict)  # a switch -> the outer end its middle is joined to
    burnt: set = field(default_factory=set)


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


def solve(devices, nodes, state):
    """{name: Reading} of every device. `nodes`: {(device, end): what it is plugged into}; ends in the same are joined,
    and one that is not there hangs loose. Raises RuntimeError when ngspice finds no answer."""
    global _spice
    _spice = _spice or _Spice()
    numbers, lines, wanted, batteries = {}, [], [], [device for device in devices if device.kind == "battery"]

    def node(device, end):
        place = nodes.get((device.name, end))
        key = (device.name, end) if place is None else place
        return numbers.setdefault(key, f"n{len(numbers) + 1}")

    for number, device in enumerate(devices):
        first, last = node(device, device.ends[0]), node(device, device.ends[-1])
        meter = f"x{number}"
        lines.append(f"Vm{number} {first} {meter} 0")
        wanted.append(f"vm{number}#branch")
        open_ = device.name in state.burnt
        if device.kind == "battery":
            volts = BATTERY_V if state.on else 0
            lines += [
                f"Vb{number} {meter} y{number} {volts}",
                f"Rb{number} y{number} {last} {BATTERY_OHM if state.on else _LEAK_OHM}",
            ]
        elif device.kind == "switch":
            middle = node(device, device.ends[1])
            left = state.thrown.get(device.name, device.ends[0]) == device.ends[0]
            lines[-1] = f"Vm{number} {first if left else middle} {meter} 0"  # the meter is on the side that is joined
            lines += [
                f"Rs{number} {meter} {middle if left else last} {WIRE_OHM}",
                f"Ro{number} {last if left else first} {middle} {_LEAK_OHM}",
            ]
        elif device.kind == "led" and not open_:
            lines += [f"Dd{number} {meter} {last} led{number}", f".model led{number} D({device.diode})"]
        else:
            ohms = _LEAK_OHM if open_ else device.ohms or WIRE_OHM
            lines.append(f"Rr{number} {meter} {last} {ohms}")
    ground = numbers[
        next(
            (
                key
                for key in numbers
                if key
                == nodes.get((batteries[0].name, batteries[0].ends[-1]), (batteries[0].name, batteries[0].ends[-1]))
            )
        )
    ]
    lines = [" ".join("0" if word == ground else word for word in line.split()) for line in lines]
    lines += [f"Rleak{name} {name} 0 {_LEAK_OHM}" for name in numbers.values() if name != ground]
    found = _spice.solve(lines, wanted + [name for name in numbers.values() if name != ground])
    if found is None:
        raise RuntimeError("the simulator found no answer for this circuit")
    found[ground] = 0.0
    readings = {}
    for number, device in enumerate(devices):
        amps = found[f"vm{number}#branch"]
        volts = found[node(device, device.ends[0])] - found[node(device, device.ends[-1])]
        readings[device.name] = Reading(volts, -amps if device.kind == "battery" else amps)
    return readings


class Heat:
    """How hot each part is. `warm` says which of them have just been burnt out by it."""

    def __init__(self):
        self.share = {}  # name -> how far it is to being gone, 0 to 1

    def warm(self, devices, readings, dt):
        gone = []
        for device in devices:
            if device.kind not in _HEAT:
                continue
            per_watt, seconds, most = _HEAT[device.kind]
            goal, was = readings[device.name].watts * per_watt / most, self.share.get(device.name, 0.0)
            self.share[device.name] = share = goal + (was - goal) * math.exp(-dt / seconds)
            if share >= 1.0:
                gone.append(device.name)
                self.share[device.name] = 0.0
        return gone
