"""A build on the electronics bench as files: kept to go on with, and written out as a reference to build it for real.

Holes have the same names on a real half-size breadboard, so the guide can be followed hole by hole. The KiCad
netlist is where a printed circuit board begins. Everything stays on this Mac:

    projects/arm/project.json              a project
    projects/robots/arm/project.json       a project in a space, called "robots/arm"
    projects/storage/blinker/module.json   what he built to use again, and every version before it in "before"
    projects/lessons.json                  the lessons he has done to the end
"""

import csv
import json
import re
import struct
from collections import Counter
from pathlib import Path

import numpy as np

from gesture_control.circuit import BATTERY_OHM, BATTERY_V, is_source, roots, source
from gesture_control.circuit_library import MODULES, base_of, kind_of, make, module_kind
from gesture_control.circuit_module import Module, expand, modules_in
from gesture_control.circuit_parts import BODIES, MM, RAILS, shape
from gesture_control.circuit_parts import board_parts

LAST = "last build"
STORAGE = "storage"
_FILE, _MODULE_FILE, _LESSONS, _VERSION = "project.json", "module.json", "lessons.json", 1
_REFS = {"battery": "BT", "resistor": "R", "led": "D", "diode": "D", "capacitor": "C", "electrolytic": "C",
         "inductor": "L", "button": "SW", "switch": "SW", "dial": "RV", "buzzer": "BZ", "motor": "M", "relay": "K",
         "npn": "Q", "pnp": "Q", "nmos": "Q", "light sensor": "R", "temperature sensor": "TH", "display": "DS",
         "connector": "J", "arduino": "A", "servo": "M", "supply": "BT", "distance sensor": "J"}
_BACKWARDS = {"led", "diode"}  # KiCad counts their cathode as pin 1
_FOOTPRINTS = {
    "arduino": "Module:Arduino_Nano",
    "resistor": "Resistor_THT:R_Axial_DIN0207_L6.3mm_D2.5mm_P10.16mm_Horizontal", "led": "LED_THT:LED_D5.0mm",
    "capacitor": "Capacitor_THT:C_Disc_D5.0mm_W2.5mm_P5.00mm",
    "electrolytic": "Capacitor_THT:CP_Radial_D5.0mm_P2.50mm", "npn": "Package_TO_SOT_THT:TO-92_Inline",
    "pnp": "Package_TO_SOT_THT:TO-92_Inline", "nmos": "Package_TO_SOT_THT:TO-220-3_Vertical",
    "regulator": "Package_TO_SOT_THT:TO-220-3_Vertical", "button": "Button_Switch_THT:SW_PUSH_6mm",
    "battery": "Connector_PinHeader_2.54mm:PinHeader_1x02_P2.54mm_Vertical",
    "motor": "Connector_PinHeader_2.54mm:PinHeader_1x02_P2.54mm_Vertical",
    "supply": "Connector_PinHeader_2.54mm:PinHeader_1x02_P2.54mm_Vertical",
    "servo": "Connector_PinHeader_2.54mm:PinHeader_1x03_P2.54mm_Vertical",
    "distance sensor": "Connector_PinHeader_2.54mm:PinHeader_1x04_P2.54mm_Vertical",
    "connector": "Connector_PinHeader_2.54mm:PinHeader_1x01_P2.54mm_Vertical",
}


def folder_name(name):
    """A name as it is kept, or None when nothing is left of it."""
    return " ".join(re.findall(r"[a-z0-9]+", name.lower()))[:60] or None


def _plain(layout):
    return {"version": _VERSION, "devices": list(layout["devices"]), "on": False, "thrown": layout["thrown"],
            "turned": layout["turned"], "bodies": {body: list(at) for body, at in layout["bodies"].items()},
            "spots": [[*key, *map(float, at[:2]), int(at[2])] for key, at in layout["spots"].items()],
            "holes": [[*lead, *hole] for lead, hole in layout["holes"].items()]}


def _layout(kept):
    if kept["version"] != _VERSION:
        raise ValueError
    return {"devices": tuple(kept["devices"]), "on": False, "thrown": kept["thrown"], "turned": kept["turned"],
            "bodies": {body: tuple(at) for body, at in kept["bodies"].items()},
            "spots": {(device, end): (x, y, quarter) for device, end, x, y, quarter in kept["spots"]},
            "holes": {(device, end): (column, row) for device, end, column, row in kept["holes"]}}


def _write(path, plain):
    path.parent.mkdir(parents=True, exist_ok=True)
    fresh = path.with_name(path.name + ".new")
    fresh.write_text(json.dumps(plain, indent=1), encoding="utf-8")
    fresh.replace(path)  # never half a file


def save(folder, name, layout):
    """Keeps a layout. Raises OSError when it cannot be written."""
    place = Path(folder) / name
    _write(place / _FILE, _plain(layout))
    return place


def saved(folder):
    """The names of what is kept, "arm" or with its space "robots/arm", the newest first."""
    if folder is None or not Path(folder).is_dir():
        return []
    paths = [path for many in (f"*/{_FILE}", f"*/*/{_FILE}") for path in Path(folder).glob(many)]
    found = [(path.stat().st_mtime, path.parent.relative_to(folder).as_posix()) for path in paths]
    return [name for _, name in sorted(found, reverse=True) if name.split("/")[0] != STORAGE]


def learnt(folder):
    """The titles of the lessons he has done to the end. Raises ValueError when the file cannot be read."""
    path = None if folder is None else Path(folder) / _LESSONS
    if path is None or not path.is_file():
        return set()
    kept = json.loads(path.read_text(encoding="utf-8"))
    if kept.get("version") != _VERSION:
        raise ValueError
    return set(kept["learnt"])


def keep_learnt(folder, titles):
    """Raises OSError when it cannot be written."""
    _write(Path(folder) / _LESSONS, {"version": _VERSION, "learnt": sorted(titles)})


def found(names, said):
    """Which of the names of projects is meant by "arm", "robots arm" or "robots/arm". A list: it may be several."""
    said = said.replace("/", " ")
    whole = [name for name in names if name.replace("/", " ") == said]
    return whole or [name for name in names if name.split("/")[-1] == said]


def move(folder, name, space):
    """Puts a project in a space, or with None in none. Its new name. Raises ValueError, in words for him."""
    last = name.split("/")[-1]
    new = f"{space}/{last}" if space else last
    start, end = Path(folder) / name, Path(folder) / new
    if (Path(folder) / (space or "") / _FILE).exists():
        raise ValueError(f"{space} is a project, not a space")
    if end.exists():
        raise ValueError(f"There is a project called {new} already")
    end.parent.mkdir(parents=True, exist_ok=True)
    start.rename(end)
    return new


def load(folder, name):
    """The layout that was kept. Raises ValueError, in words for him, when it cannot be read."""
    try:
        layout = _layout(json.loads((Path(folder) / name / _FILE).read_text(encoding="utf-8")))
    except (OSError, ValueError, KeyError, TypeError) as error:
        raise ValueError(f"The project {name} cannot be read") from error
    if unknown := [one for one in layout["devices"] if kind_of(one) is None]:
        raise ValueError(f"The project {name} cannot be read: there is no {base_of(unknown[0])} any more")
    return layout


def store(folder, name, module):
    """Keeps a Module under a name, and the one that was there before it beside it."""
    path = Path(folder) / STORAGE / name / _MODULE_FILE
    if path.exists():
        before = path.parent / "before"
        before.mkdir(exist_ok=True)
        path.rename(before / f"{len(list(before.iterdir())) + 1}.json")
    _write(path, {**_plain(module.layout), "pins": {pin: list(lead) for pin, lead in module.pins.items()},
                  "about": module.about, "made_in": module.made_in})
    kept = {other: kind for other, kind in MODULES.items() if other != name}
    MODULES.clear()
    MODULES.update({name: module_kind(name, module), **kept})


def open_storage(folder):
    """Makes MODULES what is in storage. The names of those that cannot be read, or that need one of those."""
    paths = [] if folder is None else sorted(Path(folder).glob(f"{STORAGE}/*/{_MODULE_FILE}"),
                                             key=lambda path: -path.stat().st_mtime)
    MODULES.clear()
    bad = []
    for path in paths:
        try:
            kept = json.loads(path.read_text(encoding="utf-8"))
            module = Module(_layout(kept), {pin: tuple(lead) for pin, lead in kept["pins"].items()}, kept["about"],
                            kept["made_in"])
            if not module.pins or not set(module.pins.values()) <= module.layout["holes"].keys():
                raise ValueError
            MODULES[path.parent.name] = module_kind(path.parent.name, module)
        except (OSError, ValueError, KeyError, TypeError):
            bad.append(path.parent.name)
    while missing := [name for name, kind in MODULES.items()
                      if any(kind_of(one) is None for one in kind.inside.layout["devices"])]:
        for name in missing:  # what is in it is gone
            del MODULES[name]
        bad += missing
    return bad


def uses(folder):
    """{project: the names of the modules it has on its bench, and of those inside them}."""
    found = {}
    for name in saved(folder):
        try:
            found[name] = modules_in(load(folder, name)["devices"])
        except ValueError:
            found[name] = set()
    return found


def references(devices):
    """{name: "R1"} as on a drawing; a wire and a meter have none."""
    count, found = Counter(), {}
    for device in devices:
        if device.kind not in ("wire", "meter"):
            letter = _REFS.get(device.kind, "U")
            count[letter] += 1
            found[device.name] = f"{letter}{count[letter]}"
    return found


def nets(devices, nodes):
    """{the net's name: its leads}: what is joined, through the board and through wires."""
    top, groups = roots(devices, nodes), {}
    for device in devices:
        for end in device.ends:
            if device.kind not in ("wire", "meter") and (device.name, end) in nodes:
                groups.setdefault(top[nodes[device.name, end]], []).append((device.name, end))
    volts = {device.name: device.value if device.kind == "supply" else BATTERY_V for device in devices
             if is_source(device)}
    main = source(devices, nodes).name if volts else None
    found, number = {}, 0
    for leads in groups.values():
        feeds = next((name for name, end in leads if name in volts and end == "plus"), None)
        if (main, "minus") in leads:
            found["GND"] = leads
        elif feeds is not None and f"+{volts[feeds]:g}V" not in found:
            found[f"+{volts[feeds]:g}V"] = leads
        else:
            number += 1
            found[f"N{number}"] = leads
    return found


def export(shop, folder, name):
    """Writes everything that is needed to build it for real. The folder. What is in modules is written part by part, so
    that the netlist is of one whole circuit."""
    place = save(folder, name, shop.layout())
    devices, nodes = expand([device for device in shop.devices.values() if shop.placed(device.name)], shop.nodes())
    refs, joined = references(devices), nets(devices, nodes)
    _parts_list(place / "parts.csv", devices, refs)
    with (place / "wiring.csv").open("w", newline="", encoding="utf-8") as file:
        rows = csv.writer(file)
        rows.writerow(("part", "name", "leg", "pin", "hole", "net"))
        net_of = {lead: net for net, leads in joined.items() for lead in leads}
        for device in devices:
            for number, end in enumerate(device.ends, 1):
                inside = device.name.partition(" in ")[2]
                rows.writerow((refs.get(device.name, ""), device.name, end, number, f"on the {inside}" if inside else
                               hole_in_words(shop.holes.get((device.name, end))),
                               net_of.get((device.name, end), "")))
    for board, program in shop.programs().items():
        (place / f"{board}.ino").write_text(program, encoding="utf-8")
    (place / "circuit.cir").write_text(_spice(name, devices, refs, joined), encoding="utf-8")
    (place / "circuit.net").write_text(_kicad(name, devices, refs, joined), encoding="utf-8")
    (place / "build.md").write_text(_guide(name, shop, devices, refs, joined), encoding="utf-8")
    (place / "bench.glb").write_bytes(_glb(shop))
    return place


def hole_in_words(hole):
    if hole is None:
        return "nowhere"
    column, row = hole
    return f"{RAILS[row][0]}, column {column}" if row in RAILS else f"{row}{column}"


def _parts_list(path, devices, refs):
    count, names = Counter(), {}
    for device in devices:
        if (kind := kind_of(device.name)) is None:  # the way in to a module
            continue
        count[kind.real] += 1
        names.setdefault(kind.real, []).append(refs.get(device.name, device.name))
    with path.open("w", newline="", encoding="utf-8") as file:
        rows = csv.writer(file)
        rows.writerow(("how many", "what to ask for", "which"))
        rows.writerow((1, "Breadboard, half size, 400 holes", ""))
        rows.writerows((number, real, " ".join(names[real])) for real, number in count.items())


def _spice(name, devices, refs, joined):
    """For any SPICE. What has no standard model is named and left out, not made up."""
    net_of = {lead: "0" if net == "GND" else net.strip("+") for net, leads in joined.items() for lead in leads}
    lines, models, left = [f"* {name}, from the workshop's electronics bench"], set(), []
    for device in devices:
        if device.name not in refs:
            continue
        ref, kind = refs[device.name], device.kind
        at = [net_of.get((device.name, end), f"open_{ref}_{i}") for i, end in enumerate(device.ends, 1)]
        model = re.sub(r"\W", "_", base_of(device.name))
        if is_source(device):
            volts, ohms = (device.value, device.model) if kind == "supply" else (BATTERY_V, BATTERY_OHM)
            lines += [f"V{ref} {ref}_in {at[1]} {volts}", f"R{ref} {ref}_in {at[0]} {ohms}"]
        elif kind == "resistor":
            lines.append(f"{ref} {at[0]} {at[1]} {device.value:g}")
        elif kind in ("capacitor", "electrolytic", "inductor"):
            lines.append(f"{ref} {at[0]} {at[1]} {device.value:g}")
        elif kind in ("led", "diode"):
            lines.append(f"{ref} {at[0]} {at[1]} {model}")
            models.add(f".model {model} D({device.model})")
        elif kind in ("npn", "pnp"):
            lines.append(f"{ref} {at[2]} {at[1]} {at[0]} {model}")
            models.add(f".model {model} {kind.upper()}({device.model})")
        elif kind == "nmos":
            lines.append(f"M{ref} {at[1]} {at[0]} {at[2]} {at[2]} {model}")
            models.add(f".model {model} NMOS({device.model})")
        else:
            left.append(f"* {ref} {kind_of(device.name).real} on {' '.join(at)}: add a model of it")
    return "\n".join([*lines, *left, *sorted(models), ".tran 1m 1 uic", ".end", ""])


def _kicad(name, devices, refs, joined):
    def text(words):
        return '"' + str(words).replace("\\", "/").replace('"', "'") + '"'

    by_name, comps, lines = {device.name: device for device in devices}, [], []
    for device in devices:
        if device.name in refs:
            size = 2.54 * len(device.ends) / 2
            chip = f"Package_DIP:DIP-{len(device.ends)}_W7.62mm" if refs[device.name][0] == "U" and size > 8 else ""
            print_ = _FOOTPRINTS.get(device.kind) or chip
            comps.append(f"    (comp (ref {text(refs[device.name])}) (value {text(kind_of(device.name).real)})"
                         + (f" (footprint {text(print_)})" if print_ else "") + ")")
    for code, (net, leads) in enumerate(joined.items(), 1):
        pins = []
        for part, end in leads:
            device = by_name[part]
            number = device.ends.index(end) + 1
            number = 3 - number if device.kind in _BACKWARDS else number
            pins.append(f"(node (ref {text(refs[part])}) (pin {text(number)}))")
        lines.append(f"    (net (code {text(code)}) (name {text(net)}) {' '.join(pins)})")
    return "\n".join([f"(export (version \"E\")\n  (design (source {text(name)}))\n  (components", *comps, "  )\n  "
    "(nets",
                      *lines, "  ))", ""])


def _guide(name, shop, devices, refs, joined):
    lines = [f"# {name.capitalize()}", "", "Built in the workshop, on a half-size breadboard (30 columns, rows a to "
    "j). "
             "The holes have the same names on a real one. Keep the battery off until the last step, and check each "
             "part's own data sheet: the pins here are those of the types named.", "", "![The bench](bench.png)", "",
             "## Parts", ""]
    for device in devices:
        if device.kind != "wire":
            lines.append(f"- {refs.get(device.name, 'Instrument')}: {kind_of(device.name).real} (the {device.name})")
    for module in sorted(modules_in(shop.devices)):
        inside = kind_of(module).inside
        parts = dict.fromkeys(name for name, _ in inside.layout["holes"])
        lines += ["", f"## First the {module}, on a board of its own", "",
                  *_steps([make(part) for part in parts], inside.layout["holes"]), "", "Its pins:", "",
                  *(f"- {pin}: the {end} of the {part}" for pin, (part, end) in inside.pins.items())]
    lines += ["", "## Build", "", *_steps([device for name, device in shop.devices.items() if shop.placed(name)],
                                         shop.holes)]
    if boards := shop.programs():
        lines += ["", "## Program", "",
                  "Open the file in the Arduino program, choose the board Arduino Nano, and upload.", ""]
        lines += [f"- {board}: {board}.ino" for board in boards]
    lines += ["", "## What is joined", ""]
    lines += [f"- {net}: {', '.join(f'{refs[part]} {end}' for part, end in leads)}" for net, leads in joined.items()
              if len(leads) > 1]
    dials = [f"- {device.name}: turned to {100 * shop.state.turned.get(device.name, 0.5):.0f} percent"
             for device in devices if device.kind == "dial"]
    things = {device.name for device in devices if device.kind != "wire"}
    if shop.state.on:
        lines += ["", "## What the simulator read when this was written", "", "Typical parts, not measured ones.", ""]
        lines += [f"- {name}: {abs(read.volts):.2f} V, {abs(read.amps) * 1000:.2f} mA"
                  for name, read in shop.readings.items() if name in things]
    return "\n".join([*lines, *(["", "## Set", "", *dials] if dials else []), ""])


def _steps(devices, holes):
    order = sorted(devices, key=lambda d: (is_source(d), d.kind in BODIES, d.kind != "wire" and len(d.ends) < 6,
                                           d.kind == "wire"))
    found = []
    for number, device in enumerate(order, 1):
        ends = [f"{end} in {hole_in_words(holes.get((device.name, end)))}" for end in device.ends]
        found.append(f"{number}. {device.name.capitalize()}: {', '.join(ends)}.")
    return found


def _glb(shop):
    """The board with what is on it, at its real size in metres, y up."""
    placed, undo = shop.matrices(), np.linalg.inv(shop.pose.matrix())
    parts = [part for part in board_parts()[1:3]]
    parts += [part for name in shop.devices if shop.placed(name) for part in shape(name)]
    skins = {name: skin for name, (skin, _) in shop.cables().items()}
    blob, views, accessors, meshes, nodes, materials = b"", [], [], [], [], []

    def add(array, kind, width, target):
        nonlocal blob
        data = array.tobytes()
        views.append({"buffer": 0, "byteOffset": len(blob), "byteLength": len(data), "target": target})
        blob += data + bytes(-len(data) % 4)
        accessors.append({"bufferView": len(views) - 1, "componentType": kind, "count": len(array), "type": width})
        return len(accessors) - 1

    for part in parts:
        at = undo @ placed[part.name]
        points = skins.get(part.name, part.vertices) @ at[:3, :3].T + at[:3, 3]
        points = (points[:, [0, 2, 1]] * (1, 1, -1) / MM / 1000).astype("<f4")
        position = add(points, 5126, "VEC3", 34962)
        accessors[position].update(min=points.min(0).tolist(), max=points.max(0).tolist())
        attributes = {"POSITION": position}
        if part.tints is not None:
            attributes["COLOR_0"] = add(np.column_stack((part.tints[:, :3] ** 2.2, np.ones(len(part.tints)))).astype(
                "<f4"), 5126, "VEC4", 34962)
        colour = (1.0, 1.0, 1.0) if part.tints is not None else tuple(float(c) ** 2.2 for c in part.colour)
        glass = {"alphaMode": "BLEND"} if part.shell else {}
        materials.append({"pbrMetallicRoughness": {"baseColorFactor": [*colour, 0.5 if part.shell else 1.0],
                                                   "metallicFactor": 0.0, "roughnessFactor": 0.6}, **glass})
        corners = add(part.triangles.astype("<u4").ravel(), 5125, "SCALAR", 34963)
        meshes.append({"name": part.name, "primitives": [{"attributes": attributes, "indices": corners,
                                                          "material": len(materials) - 1}]})
        nodes.append({"name": part.name, "mesh": len(meshes) - 1})
    words = json.dumps({"asset": {"version": "2.0"}, "scene": 0, "scenes": [{"nodes": list(range(len(nodes)))}],
                        "nodes": nodes, "meshes": meshes, "materials": materials, "accessors": accessors,
                        "bufferViews": views, "buffers": [{"byteLength": len(blob)}]}).encode()
    words += b" " * (-len(words) % 4)
    return (struct.pack("<4sII", b"glTF", 2, 28 + len(words) + len(blob)) + struct.pack("<I4s", len(words), b"JSON")
            + words + struct.pack("<I4s", len(blob), b"BIN\0") + blob)
