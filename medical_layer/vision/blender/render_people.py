"""Run inside Blender on a built scene: the person alone, on a clear background, from any height and side.

Blender -b scene.blend -P render_people.py -- OUT --count 60 --seed 1
"""

import argparse
import json
import random
import sys
from math import cos, radians, sin, tan
from pathlib import Path

import bpy
from mathutils import Vector

SIZE = 448
# Lying and falling are what public photos lack, so most pictures show those.
SHARE = {"lying": 0.55, "falling": 0.25}
OTHER = 0.20
MARGIN_M = 0.22     # flesh, hair and cloth beyond the joints


def moments(packed, scene):
    """Frames grouped by the posture the animation gives them."""
    fps = scene.render.fps
    starts = [(round(t * fps), posture) for t, posture in packed["timeline"]]
    groups = {}
    for number in range(scene.frame_start, scene.frame_end + 1):
        posture = next(p for start, p in reversed(starts) if number >= start)
        groups.setdefault(posture, []).append(number)
    return groups


def choose(groups, rng):
    names = sorted(groups)
    weights = [SHARE.get(n, OTHER) for n in names]
    posture = rng.choices(names, weights)[0]
    return posture, rng.choice(groups[posture])


def place_camera(camera, joints, rng):
    """Aim at the body from a random side and height, near or far, so that all of it fits."""
    middle = sum(joints, Vector()) / len(joints)
    radius = max((j - middle).length for j in joints) + MARGIN_M
    field, height = rng.uniform(28, 80), rng.uniform(3, 88)
    side = rng.uniform(0, 360)
    distance = radius / sin(radians(field / 2)) * rng.uniform(1.0, 1.25)
    way = Vector((cos(radians(side)) * cos(radians(height)), sin(radians(side)) * cos(radians(height)),
                  sin(radians(height))))
    camera.location = middle + way * distance
    camera.location.z = max(camera.location.z, 0.15)
    camera.rotation_euler = (middle - camera.location).to_track_quat("-Z", "Y").to_euler()
    camera.data.type = "PERSP"
    camera.data.sensor_fit = "HORIZONTAL"
    camera.data.sensor_width = 36
    camera.data.lens = 18 / tan(radians(field / 2))
    return dict(height_deg=round(height, 1), field_deg=round(field, 1), distance_m=round(distance, 2))


def recolour(materials, rng):
    """Mostly dark and muted, as real clothes are. The first real miss was dark clothes on a dark floor."""
    for surface in materials:
        shade = rng.uniform(0.004, 0.05) if rng.random() < 0.45 else rng.uniform(0.05, 0.7)
        strength = rng.uniform(0.0, 0.35) if rng.random() < 0.75 else rng.uniform(0.35, 0.9)
        colour = surface.node_tree.nodes["Principled BSDF"].inputs["Base Color"]
        colour.default_value = (*(shade * (1 - strength * rng.random()) for _ in range(3)), 1)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("out", type=Path)
    parser.add_argument("--count", type=int, required=True)
    parser.add_argument("--seed", type=int, required=True)
    args = parser.parse_args(sys.argv[sys.argv.index("--") + 1:])
    scene = bpy.context.scene
    packed = json.loads(scene["batch1"])
    run = packed["settings"]
    rng = random.Random(f"{args.seed} {run['folder']}")
    args.out.mkdir(parents=True, exist_ok=True)

    humans = [o for o in scene.objects if o.type == "MESH" and o.get("person_id") == 1 and not o.hide_render]
    for obj in scene.objects:
        if obj.type == "MESH" and obj not in humans:
            obj.hide_render = True
    clothes = {m for o in humans for m in o.data.materials
               if m and m.use_nodes and not m.name.startswith(("Skin", "Short textured hair"))
               and not m.node_tree.nodes["Principled BSDF"].inputs["Base Color"].is_linked}
    markers = [o for o in scene.objects if o.type == "EMPTY" and o.parent_type == "BONE"]
    if len(markers) != 17 or not humans:
        raise RuntimeError(f"unexpected scene: {len(markers)} joints, {len(humans)} person meshes")
    camera = scene.camera = bpy.data.objects["C1"]
    lights = [o.data for o in scene.objects if o.type == "LIGHT"]

    scene.render.engine = "BLENDER_EEVEE"
    scene.eevee.taa_render_samples = 16
    scene.render.use_motion_blur = False
    scene.render.film_transparent = True
    scene.render.resolution_x = scene.render.resolution_y = SIZE
    scene.render.image_settings.file_format = "PNG"
    scene.render.image_settings.color_mode = "RGBA"
    groups, rows = moments(packed, scene), []
    for n in range(args.count):
        posture, number = choose(groups, rng)
        scene.frame_set(number)
        view = place_camera(camera, [m.matrix_world.translation.copy() for m in markers], rng)
        recolour(clothes, rng)
        for light in lights:
            light.energy = rng.uniform(20, 900)
        scene.world.node_tree.nodes["Background"].inputs["Strength"].default_value = rng.uniform(0.15, 1.0)
        name = f"{run['folder']}_{n:03d}.png"
        scene.render.filepath = str(args.out / name)
        bpy.ops.render.render(write_still=True)
        rows.append(dict(file=name, scene=run["id"], version=run["version"], frame=number, posture=posture, **view))
    (args.out / f"{run['folder']}.json").write_text(json.dumps(rows, indent=1))


if __name__ == "__main__":
    main()
