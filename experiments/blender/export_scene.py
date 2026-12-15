"""Export selected label-check frames or all Batch 1 frames from one built scene."""
import argparse
from dataclasses import dataclass
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys

import bpy
from mathutils import Vector
import numpy as np

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent))
from spec import CAMERAS, FPS, KEYPOINTS, SIZE, SEQUENCES, frame
from stage import LIGHT_PRESETS, hold_lighting, set_lighting


@dataclass
class Camera:
    object: object

    def __post_init__(self):
        self.inverse = np.array(self.object.matrix_world.inverted(), dtype=np.float64)
        self.fisheye = self.object.data.type == "PANO"
        self.width, self.height = SIZE
        self.half_width, self.half_height = self.width / 2, self.height / 2
        self.focal = self.width * self.object.data.lens / self.object.data.sensor_width

    def project(self, points):
        local = np.asarray(points) @ self.inverse[:3, :3].T + self.inverse[:3, 3]
        x, y, z = local.T
        if self.fisheye:
            radius = np.hypot(x, y)
            theta = np.arctan2(radius, -z)
            fov = self.object.data.fisheye_fov
            multiplier = np.divide(theta / fov, radius, out=np.zeros_like(theta), where=radius > 1e-8)
            pixels = np.column_stack((self.half_width + self.width * x * multiplier,
                                      self.half_height - self.height * y * multiplier))
            in_lens = theta <= fov / 2
        else:
            depth = np.maximum(1e-8, -z)
            pixels = np.column_stack((self.half_width + self.focal * x / depth,
                                      self.half_height - self.focal * y / depth))
            in_lens = -z >= self.object.data.clip_start
        in_frame = (in_lens & (pixels[:, 0] >= 0) & (pixels[:, 0] < self.width)
                    & (pixels[:, 1] >= 0) & (pixels[:, 1] < self.height))
        return pixels, in_lens, in_frame


def write_json(path, data):
    path.write_text(json.dumps(data, indent=2, allow_nan=False) + "\n", encoding="utf-8")


def make_mask_material():
    material = bpy.data.materials.new("Segmentation pass")
    material.use_nodes = True
    nodes = material.node_tree.nodes
    nodes.clear()
    info = nodes.new("ShaderNodeObjectInfo")
    emission = nodes.new("ShaderNodeEmission")
    output = nodes.new("ShaderNodeOutputMaterial")
    material.node_tree.links.new(info.outputs["Color"], emission.inputs["Color"])
    material.node_tree.links.new(emission.outputs[0], output.inputs["Surface"])
    return material


def save_render(scene, path):
    scene.render.filepath = str(path)
    bpy.ops.render.render(write_still=True)


def read_mask(path):
    image = bpy.data.images.load(str(path), check_existing=False)
    try:
        image.colorspace_settings.name = "Non-Color"
        pixels = np.empty(SIZE[0] * SIZE[1] * 4, dtype=np.float32)
        image.pixels.foreach_get(pixels)
        return pixels.reshape(SIZE[1], SIZE[0], 4)[::-1, :, 0] >= 0.5
    finally:
        bpy.data.images.remove(image)


def mask_box(mask):
    y, x = np.nonzero(mask)
    if not x.size:
        return None
    return [int(x.min()), int(y.min()), int(x.max()) + 1, int(y.max()) + 1]


def render_masks(scene, layer, mask_material, other_objects, scratch, preview, camera_id, number):
    layer.material_override = mask_material
    scene.view_settings.view_transform = "Standard"
    scene.render.film_transparent = True
    scene.render.use_motion_blur = False
    scene.eevee.taa_render_samples = 8
    scene.cycles.use_denoising = False
    scene.cycles.samples = 2
    path = scratch / "mask.png"
    try:
        save_render(scene, path)
        visible_mask = read_mask(path)
        if preview:
            shutil.copyfile(path, preview / f"{camera_id}_{number:05d}_visible.png")
        for obj in other_objects:
            obj.hide_render = True
        save_render(scene, path)
        whole_mask = read_mask(path)
        if preview:
            shutil.copyfile(path, preview / f"{camera_id}_{number:05d}_whole.png")
    finally:
        for obj in other_objects:
            obj.hide_render = False
        layer.material_override = None
        scene.render.film_transparent = False
        scene.view_settings.view_transform = "AgX"
    return visible_mask, whole_mask


def all_vertices(objects, depsgraph):
    world = []
    for obj in objects:
        evaluated = obj.evaluated_get(depsgraph)
        coords = np.empty(len(evaluated.data.vertices) * 3, dtype=np.float32)
        evaluated.data.vertices.foreach_get("co", coords)
        matrix = np.array(evaluated.matrix_world)
        world.append(coords.reshape(-1, 3) @ matrix[:3, :3].T + matrix[:3, 3])
    return np.concatenate(world)


def visibility(scene, depsgraph, camera, joint, name, person_scale):
    origin = camera.object.matrix_world.translation
    direction = joint - origin
    distance = direction.length
    if distance < 1e-5:
        return 1
    # Surface landmarks and internal joint centres have different skin depth.
    depth = {"shoulder": 0.115, "elbow": 0.055, "wrist": 0.037,
             "hip": 0.125, "knee": 0.068, "ankle": 0.045}
    tolerance = depth.get(name.split("_")[-1], 0.012) * person_scale
    hit, spot, _, _, obj, _ = scene.ray_cast(depsgraph, origin, direction.normalized(),
                                             distance=distance + 0.007)
    if not hit:
        return 2
    return 2 if obj.get("anatomy_body") and (spot - joint).length <= tolerance else 1


def label_person(scene, depsgraph, camera, mesh_points, joints, person, posture,
                 current_zone, visible_mask, whole_mask):
    whole = mask_box(whole_mask)
    if whole is None:
        return []
    visible_mask &= whole_mask
    projected, front, _ = camera.project(mesh_points)
    valid = projected[front]
    box = whole
    if valid.size:
        x1, y1 = np.minimum(valid.min(axis=0), whole[:2])
        x2, y2 = np.maximum(valid.max(axis=0), whole[2:])
        box = [round(value, 3) for value in (x1, y1, x2, y2)]
    coords, _, on_image = camera.project(joints)
    values = []
    for name, joint, (x, y), inside in zip(KEYPOINTS, joints, coords, on_image):
        if inside:
            value = visibility(scene, depsgraph, camera, joint, name, person["height_m"] / 1.66)
            values.append([round(x, 4), round(y, 4), value])
        else:
            values.append([0, 0, 0])
    return [{
        "id": person["id"], "box": box, "visible_box": mask_box(visible_mask),
        "visible": round(float(np.count_nonzero(visible_mask) / np.count_nonzero(whole_mask)), 6),
        "points": values, "points_3d": [[round(coordinate, 6) for coordinate in joint] for joint in joints],
        "posture": posture, "head_above_floor_m": round(joints[0].z, 6), "in_zone": current_zone,
    }]


def active_zone(posture, zones, joints):
    if posture not in {"sitting", "lying"}:
        return None
    hips = (joints[11] + joints[12]) / 2
    for zone in zones:
        x0, y0, z = zone["corners"][0]
        x1, y1, _ = zone["corners"][2]
        if x0 <= hips.x <= x1 and y0 <= hips.y <= y1 and z - 0.03 <= hips.z <= z + 0.45:
            return zone["id"]
    return None


def assemble_video(scratch, folder, camera, settings):
    encoder = shutil.which("ffmpeg")
    if not encoder:
        raise RuntimeError("ffmpeg is required to encode the H.264 clips.")
    extra = ["-vf", "noise=alls=5:allf=t+u:all_seed=37", "-crf", "28"] if settings["camera_artifacts"] else ["-crf", "18"]
    output = folder / f"cam_{camera}.mp4"
    temporary = folder / f"cam_{camera}.partial.mp4"
    subprocess.run([encoder, "-hide_banner", "-loglevel", "error", "-y",
                    "-framerate", str(FPS), "-start_number", "0",
                    "-i", str(scratch / f"{camera}_%05d.png"), "-c:v", "libx264", "-preset", "fast",
                    *extra, "-pix_fmt", "yuv420p", "-movflags", "+faststart", str(temporary)], check=True)
    temporary.replace(output)


def projection_probes(scene, cameras, mask_material, mesh_objects, preview):
    output = preview / "projection"
    output.mkdir(exist_ok=True)
    for obj in mesh_objects:
        obj.hide_render = True
    markers = []
    for channel in range(3):
        bpy.ops.mesh.primitive_uv_sphere_add(segments=16, ring_count=8, radius=0.028)
        marker = bpy.context.object
        marker.color = tuple(float(index == channel) for index in range(3)) + (1,)
        markers.append(marker)
    bpy.context.view_layer.material_override = mask_material
    scene.view_settings.view_transform = "Standard"
    scene.render.film_transparent = True
    scene.render.use_motion_blur = False
    scene.cycles.use_denoising = False
    scene.cycles.samples = 6
    references = {}
    for camera_id, camera in cameras.items():
        scene.camera = camera.object
        scene.render.engine = "CYCLES" if camera.fisheye else "BLENDER_EEVEE"
        for marker, local in zip(markers, ((-0.85, 0.38, -2.1), (0.69, 0.82, -2.9), (0.33, -0.77, -2.4))):
            marker.location = camera.object.matrix_world @ Vector(local)
        bpy.context.view_layer.update()
        pixels, _, on_image = camera.project([obj.location for obj in markers])
        if not on_image.all():
            raise ValueError(f"Projection probe fell outside {camera_id}")
        references[camera_id] = pixels.tolist()
        save_render(scene, output / f"{camera_id}.png")
    write_json(preview / "projection.json", references)


def render_state(scene, rig, lights, include_neighbors):
    def read():
        return [*rig.location, *(component for bone in rig.pose.bones
                                 for component in bone.rotation_quaternion),
                *(light.energy for light in lights)]

    center = read()
    if not include_neighbors:
        return np.asarray(center)
    # The neighbouring shutter states must also match when reusing a blurred still.
    number = scene.frame_current
    states = []
    for offset in (-0.25, 0.25):
        sample = number + offset
        whole = int(np.floor(sample))
        scene.frame_set(whole, subframe=sample - whole)
        states.extend(read())
    scene.frame_set(number)
    return np.asarray(center + states)


def configure_rgb(scene, camera, motion_blur):
    scene.camera = camera
    near_tv = camera.name in {"C1", "C2"}
    scene.render.engine = "CYCLES" if camera.data.type == "PANO" else "BLENDER_EEVEE"
    scene.eevee.use_raytracing = False
    scene.eevee.taa_render_samples = 64 if near_tv else 32
    scene.eevee.shadow_ray_count = 8 if near_tv else 4
    scene.eevee.shadow_step_count = 16
    scene.cycles.samples = 16
    scene.cycles.adaptive_threshold = 0.18
    scene.cycles.adaptive_min_samples = 4
    scene.cycles.max_bounces = 4
    scene.cycles.diffuse_bounces = 2
    scene.cycles.glossy_bounces = 2
    scene.cycles.use_denoising = True
    scene.render.use_motion_blur = motion_blur


def render(folder, preview_only, preset):
    scene = bpy.context.scene
    packed = json.loads(scene["batch1"])
    run = packed["settings"]
    set_lighting(scene, preset)
    hold_lighting(scene)
    preview = folder / "label_check" / preset if preview_only else None
    export = preview if preview is not None else (
        folder if preset == run["lighting"][0] else folder / f"lighting_{preset}"
    )
    labels = export / "labels"
    labels.mkdir(parents=True, exist_ok=True)
    scratch = export / "frames"
    scratch.mkdir(exist_ok=True)
    write_json(export / "lighting.json", {"preset": preset, "fixed": True})
    for name in ("cameras", "floor", "zones", "people", "events"):
        write_json(export / (name + ".json"), packed[name])
    timeline = [(frame(time), posture) for time, posture in packed["timeline"]]
    frames = (tuple(frame(time) for time in SEQUENCES[run["id"]].checks) if preview_only
              else range(scene.frame_start, scene.frame_end + 1))
    mesh_objects = [obj for obj in scene.objects if obj.type == "MESH" and not obj.hide_render]
    humans = [obj for obj in mesh_objects if obj.get("person_id") == 1]
    other = [obj for obj in mesh_objects if obj not in humans]
    for obj in mesh_objects:
        obj.color = (1, 1, 1, 1) if obj in humans else (0, 0, 0, 1)
    bpy.data.objects["Person 1 · body"]["anatomy_body"] = True

    bpy.context.view_layer.update()
    cams = {key: Camera(bpy.data.objects[key]) for key in CAMERAS}
    rows = {key: [] for key in CAMERAS}
    mask_material = make_mask_material()
    scene.render.image_settings.file_format = "PNG"
    scene.render.image_settings.color_mode = "RGB"
    scene.render.image_settings.compression = 10
    scene.render.dither_intensity = 0
    rig = bpy.data.objects["Person 1 · armature"]
    lights = [obj.data for obj in scene.objects if obj.type == "LIGHT"]
    previous_state, previous_frame = None, None
    for number in frames:
        scene.frame_set(number)
        if not preview_only:
            state = render_state(scene, rig, lights, run["camera_artifacts"])
            if previous_state is not None and np.allclose(state, previous_state, rtol=0, atol=1e-6):
                for camera_id in CAMERAS:
                    path = scratch / f"{camera_id}_{number:05d}.png"
                    path.unlink(missing_ok=True)
                    os.link(scratch / f"{camera_id}_{previous_frame:05d}.png", path)
                    rows[camera_id].append({"frame": number, "t": number / FPS,
                                            "people": rows[camera_id][-1]["people"]})
                continue
            previous_state, previous_frame = state, number
        joints = [bpy.data.objects[name].matrix_world.translation.copy() for name in KEYPOINTS]
        depsgraph = bpy.context.evaluated_depsgraph_get()
        points = all_vertices(humans, depsgraph)
        posture = next(posture for start, posture in reversed(timeline) if number >= start)
        zone = active_zone(posture, packed["zones"], joints)
        for camera_id, camera in cams.items():
            configure_rgb(scene, camera.object, run["camera_artifacts"])
            rgb = scratch / f"{camera_id}_{number:05d}.png"
            save_render(scene, rgb)
            if not camera.fisheye:
                scene.render.engine = "BLENDER_EEVEE"
            visible, full = render_masks(scene, bpy.context.view_layer, mask_material, other,
                                         scratch, preview, camera_id, number)
            depsgraph = bpy.context.evaluated_depsgraph_get()
            people = label_person(scene, depsgraph, camera, points, joints, run["person"],
                                  posture, zone, visible, full)
            rows[camera_id].append({"frame": number, "t": number / FPS, "people": people})

    for camera_id, batch in rows.items():
        path = labels / f"cam_{camera_id}.jsonl"
        path.write_text("".join(json.dumps(row, allow_nan=False) + "\n" for row in batch), encoding="utf-8")
        if not preview_only:
            assemble_video(scratch, export, camera_id, run)
    if preview_only:
        projection_probes(scene, cams, mask_material, mesh_objects, preview)
    else:
        shutil.rmtree(scratch)
    return run


def render_preview_video(folder, camera_id, preset):
    scene = bpy.context.scene
    packed = json.loads(scene["batch1"])
    run = packed["settings"]
    set_lighting(scene, preset)
    hold_lighting(scene)
    preview = folder / "label_check" / preset
    output = preview / f"video_frames_{camera_id}"
    output.mkdir(parents=True, exist_ok=True)
    configure_rgb(scene, bpy.data.objects[camera_id], motion_blur=False)
    scene.render.use_persistent_data = True
    scene.render.image_settings.file_format = "PNG"
    scene.render.image_settings.color_mode = "RGB"
    scene.render.image_settings.compression = 8
    scene.render.use_motion_blur = False
    rig = bpy.data.objects["Person 1 · armature"]
    lights = [obj.data for obj in scene.objects if obj.type == "LIGHT"]
    previous, last_render = None, None
    for number in range(scene.frame_start, scene.frame_end + 1):
        scene.frame_set(number)
        state = render_state(scene, rig, lights, include_neighbors=False)
        path = output / f"{camera_id}_{number:05d}.png"
        if previous is not None and np.allclose(state, previous, rtol=0, atol=1e-5):
            path.unlink(missing_ok=True)
            os.link(last_render, path)
        else:
            save_render(scene, path)
            previous, last_render = state, path
    assemble_video(output, preview, camera_id, run)
    shutil.rmtree(output)


def main():
    parser = argparse.ArgumentParser(__doc__)
    modes = parser.add_mutually_exclusive_group()
    modes.add_argument("--preview", action="store_true")
    modes.add_argument("--video-camera", choices=CAMERAS)
    parser.add_argument("--lighting", required=True, choices=LIGHT_PRESETS)
    args = parser.parse_args(sys.argv[sys.argv.index("--") + 1:])
    folder = Path(bpy.data.filepath).parent
    configured = json.loads(bpy.context.scene["batch1"])["settings"]["lighting"]
    if args.lighting not in configured:
        parser.error(f"Choose a preset assigned to this scene: {configured}")
    if args.video_camera:
        render_preview_video(folder, args.video_camera, args.lighting)
    else:
        render(folder, args.preview, args.lighting)


if __name__ == "__main__":
    main()
