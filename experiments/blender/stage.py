"""Living-room geometry and six calibrated indoor views."""
from math import atan2, cos, degrees, radians, sin, tan

import bpy
from mathutils import Vector

from spec import SIZE

X, Y = 4.85, 3.75
LIGHTS = ("Window light", "Ceiling room light", "Lamp")
LIGHT_PRESETS = {
    "daylight": ((1800, 460, 38), 0.50),
    "evening": ((120, 1050, 205), 0.075),
    "dim_lamp": ((24, 235, 215), 0.018),
}



def material(name, color, roughness=0.6):
    result = bpy.data.materials.new(name)
    result.diffuse_color = (*color, 1)
    result.use_nodes = True
    shader = result.node_tree.nodes.get("Principled BSDF")
    shader.inputs["Base Color"].default_value = (*color, 1)
    shader.inputs["Roughness"].default_value = roughness
    return result


def box(name, center, size, surface, bevel=0):
    bpy.ops.mesh.primitive_cube_add(size=1, location=center)
    obj = bpy.context.object
    obj.name = name
    obj.dimensions = size
    bpy.ops.object.transform_apply(location=False, rotation=False, scale=True)
    obj.data.materials.append(surface)
    if bevel:
        modifier = obj.modifiers.new("Rounded edges", "BEVEL")
        modifier.width = bevel
        modifier.segments = 3
        obj.modifiers.new("Face normals", "WEIGHTED_NORMAL")
    return obj


def zone(name, kind, center, size):
    x, y, z = center
    dx, dy = (d / 2 for d in size)
    return {"id": name, "kind": kind, "corners": [
        [x - dx, y - dy, z], [x + dx, y - dy, z],
        [x + dx, y + dy, z], [x - dx, y + dy, z],
    ]}


def add_room(settings):
    surfaces = {
        "paint": material("Warm white walls", (0.65, 0.60, 0.49)),
        "trim": material("Soft white trim", (0.76, 0.71, 0.62)),
        "oak": material("Oak", (0.29, 0.17, 0.084)),
        "dark": material("Dark walnut", (0.092, 0.050, 0.028)),
        "sofa": material("Sage canvas", (0.16, 0.22, 0.18)),
        "sofa_light": material("Sage cushions", (0.22, 0.30, 0.24)),
        "bed": material("Cotton quilt", (0.56, 0.66, 0.68)),
        "pillow": material("Cotton pillow", (0.64, 0.69, 0.70)),
        "screen": material("TV glass", (0.019, 0.025, 0.032), 0.52),
        "rug": material("Woven wool", (0.27, 0.34, 0.37)),
        "mat": material("Yoga mat", (0.30, 0.18, 0.25)),
    }
    oak = surfaces["oak"]
    box("Floor", (0, 0, -0.087), (2 * X, 2 * Y, 0.15), oak)
    # Long oak boards with a narrow seam and a few subtly different finishes.
    for index in range(28):
        shade = (0.92, 1.01, 0.97, 1.07, 1.0)[index % 5]
        name = f"Board finish {shade}"
        finish = bpy.data.materials.get(name)
        if finish is None:
            finish = material(name, tuple(component * shade for component in (0.31, 0.185, 0.095)))
        step = 2 * Y / 28
        box(f"Floor board {index:02d}", (0, -Y + (index + 0.5) * step, -0.005),
            (2 * X, step - 0.003, 0.01), finish)
    box("Ceiling", (0, 0, 3.27), (2 * X, 2 * Y, 0.12), surfaces["trim"])
    # Side walls stop at the inner face of each end wall, and end walls sit between the side walls.
    for x in (-X, X):
        for y, width in ((-2.22, 2.94), (1.945, 3.49)):
            box("Side wall", (x, y, 1.6), (0.12, width, 3.2), surfaces["paint"])
    for y in (-Y, Y):
        box("End wall", (0, y, 1.6), (2 * X - 0.12, 0.12, 3.2), surfaces["paint"])
        box("Skirting", (0, y * 0.977, 0.072), (2 * X - 0.16, 0.032, 0.144), surfaces["trim"])
    for x in (-1.2, 0, 1.2):
        box("Window mullion", (x, Y - 0.085, 1.93), (0.045, 0.055, 1.43), surfaces["trim"])
    pane = material("Soft daylight window", (0.45, 0.57, 0.66))
    pane_shader = pane.node_tree.nodes.get("Principled BSDF")
    pane_shader.inputs["Emission Color"].default_value = (0.45, 0.64, 0.90, 1)
    pane_shader.inputs["Emission Strength"].default_value = 0.5
    box("Window", (0, Y - 0.069, 1.93), (2.43, 0.02, 1.48), pane, 0.012)
    box("Window sill", (0, Y - 0.135, 1.19), (2.53, 0.22, 0.055), surfaces["trim"], 0.02)
    box("TV cabinet", (0.4, -3.28, 0.26), (2.25, 0.455, 0.52), surfaces["dark"], 0.035)
    television = box("TV", (0.4, -3.40, 1.10), (1.52, 0.09, 0.90), surfaces["screen"], 0.030)
    television.visible_shadow = False
    book_covers = ((0.23, 0.052, 0.04), (0.052, 0.16, 0.21), (0.36, 0.22, 0.07))
    for index, color in enumerate(book_covers):
        cover = material(f"Book cover {index + 1}", color)
        book = box("Book beside TV", (-0.46 + 0.025 * index, -3.20, 0.539 + 0.034 * index),
                   (0.26 - 0.02 * index, 0.18, 0.032), cover, 0.004)
        book.rotation_euler.z = (index - 1) * 0.16
    box("TV remote", (1.17, -3.20, 0.532), (0.165, 0.061, 0.023), surfaces["screen"], 0.010)
    for index, x in enumerate((2.72, 3.34)):
        box("Picture frame", (x, Y - 0.081, 1.85), (0.45, 0.037, 0.61), surfaces["dark"], 0.014)
        box("Print on wall", (x, Y - 0.103, 1.85), (0.39, 0.012, 0.55),
            material(f"Print {index + 1}", book_covers[index]), 0.005)
    zones = []
    # Keep the calibration area open for the distance test.
    if settings["id"] != "BH07":
        box("Sofa base", (-3.2, 2.62, 0.24), (2.7, 0.98, 0.47), surfaces["sofa"], 0.11)
        box("Sofa back", (-3.2, 3.0, 0.69), (2.7, 0.25, 0.77), surfaces["sofa"], 0.11)
        for x in (-4.44, -1.96):
            box("Sofa arm", (x, 2.57, 0.55), (0.22, 0.91, 0.44), surfaces["sofa"], 0.09)
        for x in (-4.0, -3.2, -2.4):
            box("Sofa cushion", (x, 2.52, 0.49), (0.78, 0.72, 0.12), surfaces["sofa_light"], 0.055)
        zones.append(zone("sofa", "sofa", (-3.2, 2.50, 0.55), (2.33, 0.75)))
    if settings["id"] == "BN01":
        x, y = 1.4, 0.45
        box("Daybed frame", (x, y, 0.20), (2.30, 1.30, 0.39), surfaces["dark"], 0.04)
        box("Daybed quilt", (x, y, 0.43), (2.28, 1.28, 0.17), surfaces["bed"], 0.07)
        box("Daybed pillow", (x + 0.87, y, 0.53), (0.46, 0.68, 0.07), surfaces["pillow"], 0.03)
        zones.append(zone("daybed", "bed", (x, y, 0.515), (2.28, 1.28)))
    if settings["id"] == "BN02":
        box("Yoga mat", (0, 0, 0.007), (2.3, 1.0, 0.014), surfaces["mat"], 0.006)
        zones.append(zone("mat", "mat", (0, 0, 0.014), (2.3, 1.0)))
    if settings["id"] == "BH02":
        box("Trip rug", (0, -0.12, 0.012), (1.9, 1.50, 0.024), surfaces["rug"], 0.01)
    floor = {
        "point": [0, 0, 0], "normal": [0, 0, 1],
        "outline": [[-X, -Y, 0], [X, -Y, 0], [X, Y, 0], [-X, Y, 0]],
    }
    return floor, zones


def aim_light(name, location, target, color, size):
    data = bpy.data.lights.new(name, "AREA")
    data.color = color
    data.shape = "DISK"
    data.size = size
    obj = bpy.data.objects.new(name, data)
    bpy.context.scene.collection.objects.link(obj)
    obj.location = location
    obj.rotation_euler = (Vector(target) - obj.location).to_track_quat("-Z", "Y").to_euler()
    return data


def _still(datablock):
    if getattr(datablock, "animation_data", None) is not None:
        datablock.animation_data_clear()


def set_lighting(scene, preset):
    """One preset for every frame. A light that changes mid-shot is not a second render."""
    powers, window_glow = LIGHT_PRESETS[preset]
    for name, power in zip(LIGHTS, powers):
        obj = scene.objects[name]
        _still(obj)
        _still(obj.data)
        obj.data.energy = power
    window_material = bpy.data.materials["Soft daylight window"]
    _still(window_material)
    _still(window_material.node_tree)
    window = window_material.node_tree.nodes.get("Principled BSDF")
    window.inputs["Emission Strength"].default_value = window_glow
    _still(scene.world)
    _still(scene.world.node_tree)
    scene.world.node_tree.nodes["Background"].inputs["Strength"].default_value = 0.16


def hold_lighting(scene):
    """Fail if the chosen preset is not the same on the first frame and the last."""
    def read():
        lights = tuple(sorted((obj.name, round(obj.data.energy, 4))
                              for obj in scene.objects if obj.type == "LIGHT"))
        glow = bpy.data.materials["Soft daylight window"].node_tree.nodes["Principled BSDF"]
        world = scene.world.node_tree.nodes["Background"].inputs["Strength"].default_value
        return lights, round(glow.inputs["Emission Strength"].default_value, 4), round(world, 4)

    current = scene.frame_current
    scene.frame_set(scene.frame_start)
    first = read()
    scene.frame_set(scene.frame_end)
    last = read()
    scene.frame_set(current)
    if first != last:
        raise RuntimeError(f"Light changed between the first and last frame: {first} -> {last}")
    return first


def add_lighting(scene, preset):
    scene.world.use_nodes = True
    scene.world.node_tree.nodes["Background"].inputs["Strength"].default_value = 0.16
    lights = (
        aim_light(LIGHTS[0], (0.2, 2.95, 2.75), (0, -1.1, 0.1), (0.76, 0.86, 1.0), 3.0),
        aim_light(LIGHTS[1], (-1.0, -0.85, 3.08), (0.35, 0.2, 0), (1, 0.83, 0.65), 2.1),
        aim_light(LIGHTS[2], (2.7, 1.9, 2.1), (0, 0.5, 0.2), (1, 0.73, 0.48), 1.1),
    )
    for light in lights:
        light.use_shadow_jitter = False
        light.shadow_filter_radius = 8
        light.shadow_maximum_resolution = 0.02
        light.shadow_jitter_overblur = 0
    set_lighting(scene, preset)


def add_cameras(scene, settings, interest):
    corners = ((-4.60, -3.49), (4.60, -3.49), (4.60, 3.49), (-4.60, 3.49))
    corner = corners[settings["corner"]]
    placements = (
        ("C1", (-3.85, -2.60, 1.0), 8, 95),
        ("C2", (3.80, -3.14, 1.8), 20, 91),
        ("C3", (*corner, 2.4), 35, 114),
        ("C4", (0.0, 0.0, 2.7), 90, 168),
        ("C5", (0.35, 3.58, 3.0), 30, 104),
        ("C6", (-4.70, -0.65, 1.4), 5, 105),
    )
    metadata = {}
    for name, position, tilt, fov in placements:
        data = bpy.data.cameras.new(name)
        obj = bpy.data.objects.new(name, data)
        scene.collection.objects.link(obj)
        obj.location = position
        dx, dy = interest[0] - position[0], interest[1] - position[1]
        turn = atan2(dy, dx)
        if name == "C4":
            data.type = "PANO"
            data.panorama_type = "FISHEYE_EQUIDISTANT"
            data.fisheye_fov = radians(fov)
            obj.rotation_euler = (0, 0, 0)
            turn = 0
        else:
            data.sensor_fit = "HORIZONTAL"
            data.sensor_width = 36
            data.lens = 18 / tan(radians(fov / 2))
            direction = Vector((cos(turn) * cos(radians(tilt)),
                                sin(turn) * cos(radians(tilt)), -sin(radians(tilt))))
            obj.rotation_euler = direction.to_track_quat("-Z", "Y").to_euler()
        data.clip_start = 0.035
        metadata[name] = {
            "position_m": list(position), "height_m": position[2], "tilt_down_deg": tilt,
            "turn_deg": degrees(turn), "field_of_view_deg": fov,
            "lens": "fisheye" if name == "C4" else "normal", "resolution": list(SIZE),
        }
    scene.camera = bpy.data.objects["C1"]
    return metadata
