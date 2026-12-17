"""A module: something that was built on the electronics bench, as one part with named pins, to be used in what is built
next.

It is cut out of a layout: the parts, and a pin wherever they were joined to something that does not go along, such as
the battery. A module can have modules in it. The simulator is always given what is inside, down to the last part.
"""

from dataclasses import dataclass, replace

from gesture_control.circuit import Device
from gesture_control.circuit_library import kind_of, make
from gesture_control.circuit_parts import BODIES, strip

MOST_PINS = 16
_WIRE_ENDS = "one end", "other end"
_PLAIN_ENDS = {"left leg", "right leg", "one end", "other end", "plus", "minus", "long leg", "short leg"}


@dataclass(frozen=True)
class Module:
    layout: dict  # what it was built as, to go on with it
    pins: dict  # the name of a pin -> the lead inside that it goes to
    about: str = ""
    made_in: str = ""  # the project it was first built in

    def parts(self):
        """(the devices in it, {lead: where it is plugged in})."""
        there = {name for name, _ in self.layout["holes"]}
        devices = [make(name) for name in self.layout["devices"] if name in there]
        devices = [device for device in devices if device.kind not in BODIES | {"connector"}]
        names = {device.name for device in devices}
        return devices, {lead: strip(hole)[0] for lead, hole in self.layout["holes"].items() if lead[0] in names}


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


def cut(layout, chosen=None, was=None, about="", made_in=""):
    """The Module of what is in the board, or of the devices `chosen`. `was`: the Module that this is a new version of,
    whose pins it keeps. Raises ValueError, in words for him."""
    devices = [make(name) for name in layout["devices"]]
    nodes = {lead: strip(hole)[0] for lead, hole in layout["holes"].items()}
    kinds, placed = {device.name: device.kind for device in devices}, {name for name, _ in nodes}
    inner = {name for name in placed if kinds[name] not in BODIES | {"connector", "wire"}
             and (chosen is None or name in chosen)}
    if not inner:
        raise ValueError("There is nothing on the board to make it of")
    root = roots(devices, nodes)
    groups = {}
    for lead in sorted(nodes, key=lambda lead: layout["devices"].index(lead[0])):
        groups.setdefault(root[nodes[lead]], []).append(lead)
    groups = {top: leads for top, leads in groups.items() if any(name in inner for name, _ in leads)}
    pins = {pin: lead for pin, lead in (was.pins.items() if was else ()) if lead[0] in inner and lead in nodes}
    named = {root[nodes[lead]] for lead in pins.values()}
    for top, leads in groups.items():
        lead = next(lead for lead in leads if lead[0] in inner)
        pin = _pin(leads, inner, kinds, layout["turned"])
        if pin is not None and top not in named:
            pins[next(name for name in (pin, *(f"{pin} {i}" for i in range(2, 100))) if name not in pins)] = lead
    if not pins:
        raise ValueError("Nothing goes in or out of it. Join it to the battery, or bring a pin out first")
    if len(pins) > MOST_PINS:
        raise ValueError(f"It would have {len(pins)} pins, and {MOST_PINS} is the most a module has")
    pins = dict(sorted(pins.items(), key=lambda pin: {"plus": 0, "minus": 1}.get(pin[0], 2)))
    along = inner | {name for leads in groups.values() for name, _ in leads
                     if kinds[name] in BODIES | {"connector", "wire"} and kinds[name] != "meter"} | {"battery"}
    kept = {**layout, "on": False, "devices": tuple(name for name in layout["devices"] if name in along),
            "bodies": {name: at for name, at in layout["bodies"].items() if name in along}}
    for what in ("spots", "holes"):
        kept[what] = {key: at for key, at in layout[what].items() if key[0] in along}
    for what in ("thrown", "turned"):
        kept[what] = {name: how for name, how in layout[what].items() if name.rsplit(" in ", 1)[-1] in along}
    return Module(kept, pins, about or (was.about if was else ""), made_in or (was.made_in if was else ""))


def _pin(leads, inner, kinds, labels):
    """What the pin for leads that are joined is called, or None: nothing outside is joined to them."""
    outside = [lead for lead in leads if lead[0] not in inner and kinds[lead[0]] not in ("wire", "meter")]
    for kind in ("connector", "battery", "motor"):
        for name, end in outside:
            if kinds[name] == kind:
                return labels.get(name, name) if kind == "connector" else end if kind == "battery" else f"{name} {end}"
    if not outside:
        return None
    name, end = next((lead for lead in leads if lead[0] in inner and lead[1] not in _PLAIN_ENDS),
                     next(lead for lead in leads if lead[0] in inner))
    return end if end not in _PLAIN_ENDS and not end[0].isdigit() else f"{name} {end}"


def expand(devices, nodes):
    """The same circuit with what is in each module in place of it: (devices, nodes). A part is then called "red led in
    blinker", and the way in at a pin, "plus of blinker", is a wire of its own, so that its current is known."""
    found, where = [], {lead: node for lead, node in nodes.items()}
    for device in devices:
        if device.kind != "module":
            found.append(device)
            continue
        module = kind_of(device.name).inside
        inner, inside = expand(*module.parts())
        found += [replace(part, name=f"{part.name} in {device.name}") for part in inner]
        where.update({(f"{name} in {device.name}", end): (device.name, node) for (name, end), node in inside.items()})
        for pin, (name, end) in module.pins.items():
            if (device.name, pin) in nodes:
                wire = Device(f"{pin} of {device.name}", "wire", _WIRE_ENDS)
                found.append(wire)
                where[wire.name, "one end"] = nodes[device.name, pin]
                where[wire.name, "other end"] = device.name, strip(module.layout["holes"][name, end])[0]
            where.pop((device.name, pin), None)
    return found, where


def settings(devices):
    """({switch: the end it is at}, {dial: how far}) of what is inside modules, as it was when they were stored."""
    thrown, turned = {}, {}
    for device in devices:
        if device.kind == "module":
            module = kind_of(device.name).inside
            deeper = settings(module.parts()[0])
            for found, inner, own in ((thrown, deeper[0], module.layout["thrown"]),
                                      (turned, deeper[1], module.layout["turned"])):
                found.update({f"{name} in {device.name}": how for name, how in {**inner, **own}.items()})
    return thrown, turned


def modules_in(devices):
    """The names of the kinds of module among some names of devices, and of those inside them."""
    found = set()
    for name in devices:
        kind = kind_of(name)
        if kind is not None and kind.inside is not None:
            found |= {kind.device.name} | modules_in(kind.inside.layout["devices"])
    return found
