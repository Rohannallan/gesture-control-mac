"""What there is to say of the circuit on the electronics bench: what is wrong, what to do next, what would happen if.

All of it is read from the simulator's numbers, or worked out by asking it again. Nothing is changed here.
"""

from dataclasses import replace

from gesture_control.circuit import (
    BATTERY_V,
    BUZZER_V,
    LED_MOST_A,
    LED_RATED_A,
    LED_REVERSE_V,
    LED_SEEN_A,
    MOVES,
    NANO_WORKED,
    PIN_MOST_A,
    PIN_MOST_V,
    RESISTOR_MOST_W,
    SHORT_A,
    Reading,
    State,
    pin_amps,
    solve,
)
from gesture_control.circuit_library import kind_of
from gesture_control.circuit_parts import COLUMNS, drawers

NOTHING = Reading(0.0, 0.0)
CHIPS = {"timer", "gate", "flip flop", "counter", "digits", "amp"}
_HOT = {"resistor": RESISTOR_MOST_W, "npn": 0.5, "pnp": 0.5, "diode": 0.6, "nmos": 2.0}  # watts, in still air
_TRIES = 10  # changes that are worked out beforehand for Ruby
_STEPWISE = MOVES | {"gate", "relay"}  # what such a circuit does is not known from how it is at rest


def amps_in_words(amps, small="milliamps"):
    return f"{amps:.1f} amps" if abs(amps) >= 0.5 else f"{amps * 1000:.{0 if abs(amps) >= 0.0095 else 1}f} {small}"


def turns(shop, name):
    """Turns a minute of a motor."""
    return abs(shop.state.memory.get(name, 0.0)) * 9.549


def company(nodes):
    """{place: how many legs are in it}."""
    found = {}
    for node in nodes.values():
        found[node] = found.get(node, 0) + 1
    return found


def findings(shop, readings=None, on=None):
    """What is worth knowing about a circuit as it is, or with these readings, the gravest first: {what: words}."""
    readings = shop.readings if readings is None else readings
    on = shop.state.on if on is None else on
    (devices, nodes), found = shop.circuit, {}
    beside = company(nodes)
    used = [device for device in devices if device.name not in shop.state.burnt]
    if readings["battery"].amps > SHORT_A and not any(
        abs(readings[d.name].amps) > SHORT_A / 2 and d.kind == "led" for d in used
    ):
        found["short"] = (
            f"Short circuit. {amps_in_words(readings['battery'].amps)} run straight from plus to minus with "
            "nothing to hold them back. A real battery gets hot. Switch it off"
        )
    for device in used:
        reading, name, kind = readings[device.name], device.name, device.kind
        if kind == "led":
            if reading.amps > LED_MOST_A:
                found[f"much {name}"] = (
                    f"The {name} gets {amps_in_words(reading.amps)}. {LED_MOST_A * 1000:.0f} is the most "
                    "it is made for, so it will not last. More resistance would save it"
                )
            elif reading.amps > LED_SEEN_A:
                dim = ", so it only glows" if reading.amps < LED_RATED_A / 10 else ""
                found[f"lit {name}"] = f"The {name} is lit: {amps_in_words(reading.amps)}{dim}"
            elif reading.volts < -1:
                past = (f", and {LED_REVERSE_V:.0f} volts backwards is all it is made for"
                        if reading.volts < -LED_REVERSE_V else "")
                found[f"back {name}"] = (
                    f"The {name} is in backwards. Current goes in at the long leg only{past}. Turn it round"
                )
        elif kind == "electrolytic" and reading.volts < -1:
            found[f"back {name}"] = (f"The {name} is in backwards. This kind has a plus and a minus, and the wrong way "
                                     "round it goes. Switch off and turn it round")
        elif kind == "buzzer" and reading.volts >= BUZZER_V:
            found[f"lit {name}"] = f"The {name} sounds"
        elif kind == "motor" and turns(shop, name) > 100:
            found[f"lit {name}"] = f"The {name} turns"
        elif kind == "arduino" and on:
            found.update(_of_arduino(shop, name, readings, nodes, beside))
        elif kind in CHIPS and on and reading.volts < 3:
            found[f"dead {name}"] = (f"The {name} has no supply. Its supply pin, number "
                                     f"{device.ends.index('supply') + 1}, goes to plus, and its ground to minus")
        elif kind == "gate" and on:
            for at, end in enumerate(device.ends):
                if end.endswith("out") and beside.get(nodes.get((name, end)), 0) > 1:
                    inputs = [other for other in device.ends if other.split()[0].rstrip("ab") == end.split()[0]
                              and other != end]
                    loose = next((other for other in inputs if beside.get(nodes.get((name, other)), 0) < 2), None)
                    if loose is not None:
                        found[f"open {name} {loose}"] = (
                            f"Pin {device.ends.index(loose) + 1} of the {name} is joined to nothing. A real one "
                            "then does as it likes. Join it to plus or minus")
        elif kind == "regulator" and on and 0.5 < readings["battery"].volts and reading.amps > 0.001 and (
                shop.readings.at[name, "out"] - shop.readings.at[name, "ground"] < device.value - 0.2):
            found[f"low {name}"] = f"The {name} cannot hold {device.value:.0f} volts: too little comes in"
        if reading.watts > _HOT.get(kind, 1e9):
            most = "a quarter of one" if kind == "resistor" else f"{_HOT[kind]:g} at most"
            found[f"hot {name}"] = f"The {name} is getting hot: {reading.watts:.1f} watts, and it is made for {most}"
    for name in shop.live.too_fast:
        found[f"fast {name}"] = f"The {name} switches faster than I can follow here. Say slow motion"
    return found


def _of_arduino(shop, name, readings, nodes, beside):
    """What is wrong at the pins of an Arduino."""
    ground, found = readings.at[name, "ground"], {}
    if shop.boards.trouble is not None:
        found[f"dead {name}"] = shop.boards.trouble
    elif readings[name].volts < 4.5:
        found[f"dead {name}"] = (f"The {name} has too little supply: {max(readings[name].volts,
                                                                          0.0):.1f} volts where it "
                                 "wants 5. Join the battery's plus to its vin, and the minus to its ground")
    for pin in NANO_WORKED:
        amps = pin_amps(name, pin, shop.state.memory[name], readings.at)
        volts = readings.at[name, pin] - ground
        if abs(amps) > PIN_MOST_A:
            found[f"much {name} {pin}"] = (
                f"Pin {pin} of the {name} has {amps_in_words(abs(amps))} to carry, and {PIN_MOST_A * 1000:.0f} is the "
                "most for a real one. Put a resistor in its way, or let it work a transistor")
        if volts > PIN_MOST_V and beside.get(nodes.get((name, pin)), 0) > 1:
            found[f"over {name} {pin}"] = (f"Pin {pin} of the {name} gets {volts:.1f} volts, and more than 5 destroys "
                                           "it. Share the volts out with two resistors")
    return found


def reached(shop, end):
    """The leads that current could get to from an end of the battery, going through whatever conducts."""
    devices, nodes = shop.circuit
    devices = {device.name: device for device in devices}
    found, todo = {("battery", end)}, [("battery", end)]
    while todo:
        lead = todo.pop()
        beside = [other for other in nodes if nodes.get(lead) is not None and nodes[other] == nodes[lead]]
        device = devices[lead[0]]
        if device.kind == "switch":
            joined = {device.ends[1], shop.state.thrown.get(device.name, device.ends[0])}
            beside += [(device.name, other) for other in joined if lead[1] in joined]
        elif device.kind == "button":
            beside += [(device.name, other) for other in device.ends if device.name in shop.state.pressed]
        elif device.kind == "relay":
            kept = shop.state.memory.get(device.name)
            joined = {"coil 1", "coil 2"} if lead[1] in ("coil 1", "coil 2") else {"common", "work" if kept else "rest"}
            beside += [(device.name, other) for other in joined if lead[1] in joined]
        elif device.kind != "battery" and device.name not in shop.state.burnt:
            beside += [(device.name, other) for other in device.ends]
        todo += [other for other in beside if other not in found]
        found.update(beside)
    return found


def advice(shop):
    """The next thing to do, for a circuit that works."""
    if shop.state.burnt:
        name = sorted(shop.state.burnt)[0]
        return f"The {name} is burnt out. Say: give me a new {name.split(' in ')[-1]}. First find out why it went"
    for end in ("plus", "minus"):
        if ("battery", end) not in shop.holes:
            return f"Put the battery's {'red' if end == 'plus' else 'black'} lead, its {end}, into any hole"
    from_plus, nodes = reached(shop, "plus"), shop.nodes()
    if ("battery", "minus") not in from_plus:
        alone = [lead for lead in sorted(from_plus)
                 if lead in nodes and lead[0] in shop.devices and lead[0] != "battery"
                 and sum(nodes[lead] == n for n in nodes.values()) == 1]
        button = next((name for name, _ in sorted(from_plus) if name in shop.devices
                       and shop.devices[name].kind == "button" and name not in shop.state.pressed), None)
        if button is not None and all(sum(nodes.get((button, e)) == n for n in nodes.values()) > 1
                                      for e in shop.devices[button].ends):
            return f"The way goes through the {button}. Pinch it and hold it"
        if not alone:
            return ("After the battery's plus the way stops. Put a resistor's leg in the same five holes as the red "
                    "lead")
        name, end = alone[0]
        return (f"The way from plus stops at the {end} of the {name}. Put the next part in the same five holes, "
                "until you are back at the black lead")
    stepwise = any(device.kind in _STEPWISE | CHIPS for device in shop.circuit[0])
    ready = {} if stepwise and not shop.state.on else findings(shop) if shop.state.on else findings(
        shop, solve(*shop.circuit, State(True, shop.state.thrown, shop.state.burnt)), True)
    if not shop.state.on:
        if any(not what.startswith("lit") for what in ready):
            return ("The way round is closed. Look again before you switch it on: what holds the current back, and "
                    "which way round is the LED?")
        return "The way round is closed. Before you switch it on, say what you think will happen"
    if trouble := [words for what, words in ready.items() if not what.startswith("lit")]:
        return trouble[0]
    if any(what.startswith("lit") for what in ready):
        return "It works. Now change one thing: another resistor, the LED round the other way, or a second LED"
    return "Current can get round, but nothing shows it yet. Put an LED in its way, or measure with the meter"


def what_if(shop):
    """What the simulator says would happen if one thing were different, in words, for what is on the board."""
    used, nodes = shop.circuit
    if any(device.kind in _STEPWISE | CHIPS for device in used) or ("battery", "minus") not in reached(shop, "plus"):
        return []
    tried = [("switched on as it is", used, nodes)]
    for device in [device for device in used if device.name in shop.devices]:
        if device.kind == "resistor":
            for ohms in (100, 220, 470, 1000, 10_000, 0):
                if ohms != device.value:
                    tried.append((f"{f'a {ohms} ohm resistor' if ohms else 'a plain wire'} in place of the "
                                  f"{device.name}",
                                  [replace(d, value=ohms) if d is device else d for d in used], nodes))
        elif device.kind == "led":
            (first, last) = ((device.name, end) for end in device.ends)
            swapped = {lead: at for lead, at in nodes.items() if lead not in (first, last)}
            swapped.update({a: nodes[b] for a, b in ((first, last), (last, first)) if b in nodes})
            tried.insert(1, (f"the {device.name} the other way round", used, swapped))
    told, state = [], shop.state
    for words, devices, where in tried[:_TRIES]:
        found = solve(devices, where, replace(state, on=True, memory={}))
        lights = [f"{d.name} {amps_in_words(max(found[d.name].amps, 0.0))}" for d in used if d.kind == "led"]
        told.append(f"{words}: battery {amps_in_words(found['battery'].amps)}" + "".join(f", {one}" for one in lights))
    return told


def levels(shop):
    """{holes that are joined: volts above the battery's minus} of those that something is plugged into."""
    nodes = shop.nodes()
    if ("battery", "minus") not in nodes:
        return {}
    return {node: shop.readings.at[lead] for lead, node in nodes.items() if lead in shop.readings.at}


def told(shop):
    """For Ruby's conversation model: what is built, what the simulator says of it, and of one change to it."""
    joined = {}
    for (name, end), node in shop.nodes().items():
        device = shop.devices[name]
        pin = f"pin {device.ends.index(end) + 1} ({end})" if device.kind in CHIPS | {"display"} else end
        joined.setdefault(node, []).append(f"{name} {pin}")
    state = shop.state
    kinds = {kind_of(device.name).device.name for device in shop.used()}
    return {
        "bench": "electronics",
        "lesson": "none: expert mode" if shop.lesson is None else shop.lesson.told(),
        "project": shop.project,
        "battery_volts": BATTERY_V,
        "power": "on" if state.on else "off",
        "time": {1.0: "as it is", 0.0: "stopped"}.get(shop.pace, f"{shop.pace:g} of its speed"),
        "there_is": ["breadboard", *shop.devices],
        "parts_box": {name: list(kinds) for name, kinds in drawers()},
        "burnt_inside_modules": sorted(state.burnt - shop.devices.keys()),
        "changing_the_module": shop.editing,
        "on_the_board": [name for name in shop.devices if shop.placed(name)],
        "what_they_are": {name: kind_of(name).about for name in sorted(kinds)},
        "connectors_labelled": {name: state.turned.get(name, name) for name, device in shop.devices.items()
                                if device.kind == "connector"},
        "joined": [leads for leads in joined.values() if len(leads) > 1],
        "legs_joined_to_nothing": [leads[0] for leads in joined.values() if len(leads) == 1],
        "burnt_out": sorted(state.burnt),
        "switches_join_middle_to": {name: state.thrown.get(name, device.ends[0])
                                    for name, device in shop.devices.items() if device.kind == "switch"},
        "dials_at": {name: f"{100 * state.turned.get(name, 0.5):.0f} percent"
                     for name, device in shop.devices.items() if device.kind == "dial"},
        "motors": {name: f"{turns(shop, name):.0f} turns a minute"
                   for name, device in shop.devices.items() if device.kind == "motor" and shop.placed(name)},
        "blinks": {name: f"comes on every {shop.blinks(name):.2f} s at normal speed"
                   for name, device in shop.things() if device.kind == "led" and shop.blinks(name)},
        "simulator_says_now": {
            name: f"{abs(r.volts):.2f} V, {amps_in_words(abs(r.amps))}" for name, r in shop.readings.items()
            if name in shop.devices or name in shop.inner and shop.inner[name].kind in ("led", "motor", "buzzer")
        } if state.on else "the power is off",
        "arduinos": {name: {"program": source, "wrong_with_it": shop.boards.wrong.get(name),
                            "serial_monitor": list(shop.boards.serial.get(name, ()))[-8:],
                            "pins_now": {pin: how for pin, how in zip(NANO_WORKED, shop.state.memory.get(name, {}).get(
                                "pins", ())) if how != "in"}} for name, source in shop.programs().items()},
        "to_know": list(findings(shop).values()),
        "next_step": advice(shop) if shop.lesson is None else "as the lesson has it",
        "simulator_says_if": what_if(shop) or "not worked out: this one changes with time, so try it",
        "columns": COLUMNS,
    }
