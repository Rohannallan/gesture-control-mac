"""Rigged MakeHuman characters and the CMU performances used by Batch 1."""
from importlib import import_module
from math import atan2, cos, pi, sin

import bpy
from mathutils import Matrix, Quaternion, Vector
import numpy as np

from spec import FPS, KEYPOINTS, SEQUENCES, frame
from stage import material
from wardrobe import add_hair, dress_person

TRIALS = {
    "BH01": ("90_18",), "BH02": ("02_01", "90_16", "140_01"), "BH05": ("02_01", "90_16", "140_01"),
    "BH07": ("140_08",), "BN01": ("111_12",), "BN02": ("111_38", "113_08"),
    "BN03": ("113_08",), "BN05": ("02_06",),
}
TONES = (
    (0.72, 0.49, 0.36), (0.63, 0.38, 0.27), (0.54, 0.31, 0.21), (0.45, 0.24, 0.16),
    (0.37, 0.18, 0.11), (0.29, 0.13, 0.08), (0.22, 0.095, 0.05), (0.15, 0.065, 0.033),
    (0.10, 0.040, 0.021), (0.062, 0.024, 0.014),
)
BONE_NAMES = (
    "LeftArm", "RightArm", "LeftForeArm", "RightForeArm", "LeftHand", "RightHand",
    "LeftUpLeg", "RightUpLeg", "LeftLeg", "RightLeg", "LeftFoot", "RightFoot",
)

LIMB_ENDS = {
    "LeftArm": "LeftForeArm", "RightArm": "RightForeArm",
    "LeftForeArm": "LeftHand", "RightForeArm": "RightHand",
    "LeftUpLeg": "LeftLeg", "RightUpLeg": "RightLeg",
    "LeftLeg": "LeftFoot", "RightLeg": "RightFoot",
    "LeftFoot": "LeftToeBase", "RightFoot": "RightToeBase",
}


def marker(rig, name, bone, rest_position):
    obj = bpy.data.objects.new(name, None)
    bpy.context.scene.collection.objects.link(obj)
    obj.empty_display_type = "SPHERE"
    obj.empty_display_size = 0.018
    obj.parent = rig
    obj.parent_type = "BONE"
    obj.parent_bone = bone
    obj.matrix_world = Matrix.Translation(rig.matrix_world @ rest_position)
    return obj


def properties(assets):
    extension = assets / "mpfb2-2.0.18" / "src"
    if not (extension / "mpfb" / "blender_manifest.toml").is_file():
        raise FileNotFoundError(f"MPFB source required at {extension}")
    repos = bpy.context.preferences.extensions.repos
    repos.new(name="Batch 1 assets", module="batch1", custom_directory=str(extension))
    name = "bl_ext.batch1.mpfb"
    bpy.ops.preferences.addon_enable(module=name)
    return (
        import_module(name + ".services.humanservice").HumanService,
        import_module(name + ".services.targetservice").TargetService,
    )


def make_person(assets, person, seed):
    human, target = properties(assets)
    macro = target.get_default_macro_info_dict()
    macro.update(age={"child": 0.21, "adult": 0.5, "older": 0.92}[person["age_group"]],
                 weight={"slim": 0.25, "medium": 0.5, "heavy": 0.73}[person["build"]],
                 gender=0.28 if person["clothing"] in {"saree", "salwar_kameez_dupatta", "abaya", "burqa"} else 0.72)
    body = human.create_human(macro_detail_dict=macro)
    rig = human.add_builtin_rig(body, "cmu_mb")
    body.name, rig.name = "Person 1 · body", "Person 1 · armature"
    body["person_id"] = person["id"]
    rig["person_id"] = person["id"]
    bpy.context.view_layer.update()
    head = rig.data.bones["Head"].head_local
    skin = material("Skin · Monk " + str(person["skin_tone"]), TONES[person["skin_tone"] - 1], 0.58)
    body.data.materials.clear()
    body.data.materials.append(skin)
    for face in body.data.polygons:
        face.material_index = 0
        face.use_smooth = True
    dress_person(body, rig, person["clothing"], seed)
    add_hair(body, rig, person["age_group"], seed)
    scale = person["height_m"] / body.dimensions.z
    rig.scale = (scale,) * 3
    bpy.context.view_layer.update()
    # Face landmarks use the morphed mesh's vertex positions, then follow the head bone.
    head_width = rig.data.bones["Head"].length / 0.148
    face_candidates = [
        head + head_width * Vector(offset) for offset in
        ((0, -0.123, 0.019), (0.030, -0.103, 0.039), (-0.030, -0.103, 0.039),
         (0.076, 0.008, 0.012), (-0.076, 0.008, 0.012))
    ]
    anatomical_mesh = body.evaluated_get(bpy.context.evaluated_depsgraph_get()).data
    for name, candidate in zip(KEYPOINTS[:5], face_candidates):
        position = min(anatomical_mesh.vertices, key=lambda vertex: (vertex.co - candidate).length_squared).co
        marker(rig, name, "Head", position)
    for name, bone_name in zip(KEYPOINTS[5:], BONE_NAMES):
        marker(rig, name, bone_name, rig.data.bones[bone_name].head_local)
    return body, rig


class Motion:
    def __init__(self, scene, path, rig):
        self.poses = {}
        self.scene = scene
        if not path.is_file():
            raise FileNotFoundError(f"CMU motion required: {path}")
        bpy.ops.import_anim.bvh(filepath=str(path), global_scale=0.045, frame_start=1,
                                update_scene_duration=False, use_fps_scale=False)
        self.actor = bpy.context.object
        self.actor.hide_render = True
        self.end = int(self.actor.animation_data.action.frame_range[1])
        self.rest = {bone.name: bone.matrix_local.to_quaternion().inverted()
                     for bone in self.actor.data.bones}
        self.directions = {}
        for start, end in LIMB_ENDS.items():
            capture = self.actor.data.bones
            target = rig.data.bones
            capture_axis = (capture[end].head_local - capture[start].head_local).normalized()
            target_axis = (target[end].head_local - target[start].head_local).normalized()
            self.directions[start] = (target_axis, capture_axis)


    def sample(self, frame_number):
        number = min(self.end, max(1, round(frame_number)))
        if number not in self.poses:
            self.scene.frame_set(number)
            bones = self.actor.pose.bones
            rotations = {bone.name: bone.matrix.to_quaternion() @ self.rest[bone.name] for bone in bones}
            for bone, (target_axis, capture_axis) in self.directions.items():
                turn = rotations[bone]
                rotations[bone] = (turn @ target_axis).rotation_difference(turn @ capture_axis) @ turn
            self.poses[number] = (bones["Hips"].head.copy(), rotations)
        return self.poses[number]

    def feet_direction(self, number):
        self.sample(number)
        bones = self.actor.pose.bones
        self.scene.frame_set(number)
        return (bones["LeftFoot"].head + bones["RightFoot"].head) / 2 - bones["Head"].head


def progress(time, start, stop):
    return max(0.0, min(1.0, (time - start) / (stop - start)))


def mix(a, b, ratio):
    origin, rotations = a
    destination, target = b
    return origin.lerp(destination, ratio), {
        name: rotation.slerp(target.get(name, rotation), ratio) for name, rotation in rotations.items()
    }


def clip_sample(motion, number, reference):
    location, rotations = motion.sample(number)
    anchor, _ = motion.sample(reference)
    return location - anchor, rotations


def rotated(clip, yaw):
    location, rotations = clip
    turn = Quaternion((0, 0, 1), yaw)
    return turn @ location, {name: turn @ rotation for name, rotation in rotations.items()}


def performance(scene_id, time, motions, prone_yaw):
    if scene_id == "BH01":
        motion = motions["90_18"]
        number = 32 + 140 * progress(time, 5, 6.5)
        return clip_sample(motion, number, 172)
    if scene_id in {"BH02", "BH05"}:
        walk, fall = (motions[name] for name in ("02_01", "90_16"))
        if time < 4:
            number = 30 + (time * 120) % 280
            location, rotations = clip_sample(walk, number, 30)
            location.y = 2.78 * (1 - time / 4)
            location.x *= 0.45
            # Join the capture of the fall before impact while preserving forward travel.
            amount = progress(time, 3.60, 4)
            return mix((location, rotations), clip_sample(fall, 393, 525), amount)
        rise = motions["140_01"]
        if scene_id == "BH05" and time >= 13:
            number = 68 + 500 * progress(time, 13, 17)
            return rotated(clip_sample(rise, number, 68), prone_yaw)
        prone = rotated(clip_sample(rise, 68, 68), prone_yaw)
        dropping = clip_sample(fall, 393 + 87 * progress(time, 4, 4.85), 480)
        return mix(dropping, prone, progress(time, 4.53, 5))
    if scene_id == "BH07":
        return clip_sample(motions["140_08"], 15, 15)
    if scene_id == "BN01":
        motion = motions["111_12"]
        return clip_sample(motion, 164 + 1110 * progress(time, 0, 4), 1274)
    if scene_id == "BN02":
        motion = motions["113_08"]
        number = 360 + 530 * progress(time, 2.5, 4) if time < 16 else 890 + 650 * progress(time, 16, 22)
        rest = clip_sample(motion, number, 890)
        if time < 3.25:
            yoga = clip_sample(motions["111_38"], 310 + 82 * time, 570)
            return mix(yoga, rest, progress(time, 2.45, 3.25))
        return rest
    if scene_id == "BN03":
        return clip_sample(motions["113_08"], 343, 343)
    motion = motions["02_06"]
    return clip_sample(motion, 993 + 317 * progress(time, 3, 8), 993)


def interest_point(settings):
    if settings["id"] == "BN01":
        return (1.4, 0.45)
    if settings["id"] == "BH07":
        corners = ((-4.6, -3.49), (4.6, -3.49), (4.6, 3.49), (-4.6, 3.49))
        origin = Vector(corners[settings["corner"]])
        direction = -origin.normalized()
        return tuple(origin + direction * settings["distance_m"])
    seed = settings["seed"]
    return ((seed % 13 - 6) * 0.075, (seed % 9 - 4) * 0.075)


def crossed_legs(rig, rotation):
    """Seat the hips and cross the shins while retaining the captured upper-body pose."""
    result = dict(rotation)
    bones = rig.data.bones
    result["Hips"] = Quaternion()
    for side, sign in (("Left", 1), ("Right", -1)):
        target = (
            ("UpLeg", "Leg", Vector((sign * 0.24, -0.34, -0.105))),
            ("Leg", "Foot", Vector((-sign * 0.40, -0.1, 0.004 * sign))),
            ("Foot", "ToeBase", Vector((-sign * 0.19, -0.12, 0.018))),
        )
        for start, end, vector in target:
            name = side + start
            rest = bones[side + end].head_local - bones[name].head_local
            result[name] = rest.rotation_difference(vector)
    return result


def animate(scene, body, rig, settings, assets):
    scene_id = settings["id"]
    center = Vector(interest_point(settings))
    motions = {name: Motion(scene, assets / "cmu" / (name + ".bvh"), rig) for name in TRIALS[scene_id]}
    yaw = (settings["seed"] % 17 - 8) * 0.037
    if scene_id in {"BH07", "BN01"}:
        view = bpy.data.objects["C3"].location.xy - center
        source = motions["140_08"].feet_direction(15) if scene_id == "BH07" else motions["111_12"].feet_direction(1274)
        direction = atan2(view.y, view.x) if scene_id == "BH07" else pi
        yaw = direction - atan2(source.y, source.x)
    rig.rotation_euler.z = yaw
    yaw_matrix = Matrix.Rotation(yaw, 2)
    bones = [bone for bone in rig.pose.bones if bone.name in motions[TRIALS[scene_id][0]].rest]
    target_rest = {bone.name: bone.bone.matrix_local.to_quaternion() for bone in bones}
    armature_scale = rig.scale.x
    floor = 0.515 if scene_id == "BN01" else 0.015 if scene_id == "BN02" else 0.023 if scene_id == "BH02" else 0
    total = frame(SEQUENCES[scene_id].seconds)
    prone_yaw = 0
    if scene_id in {"BH02", "BH05"}:
        target = motions["90_16"].feet_direction(480)
        recovery = motions["140_01"].feet_direction(68)
        prone_yaw = atan2(target.y, target.x) - atan2(recovery.y, recovery.x)
    performances = [performance(scene_id, index / FPS, motions, prone_yaw)
                    for index in range(total)]
    for motion in motions.values():
        bpy.data.objects.remove(motion.actor, do_unlink=True)
    scene.frame_set(0)
    last_rotation = {}
    rest_euler = Quaternion()
    for index, (displacement, rotations) in enumerate(performances):
        if scene_id == "BN03":
            rotations = crossed_legs(rig, rotations)
        desired = {name: rotations.get(name, rest_euler) @ rest for name, rest in target_rest.items()}
        for bone in bones:
            rest = target_rest[bone.name]
            expected = rest
            if bone.parent and bone.parent.name in desired:
                parent = bone.parent.name
                expected = desired[parent] @ target_rest[parent].inverted() @ rest
            rotation = expected.inverted() @ desired[bone.name]
            if bone.name in last_rotation:
                rotation.make_compatible(last_rotation[bone.name])
            last_rotation[bone.name] = rotation.copy()
            bone.rotation_mode = "QUATERNION"
            bone.rotation_quaternion = rotation
        x, y = center + yaw_matrix @ (displacement.xy * armature_scale)
        rig.location = (x, y, 0)
        bpy.context.view_layer.update()
        pose_mesh = body.evaluated_get(bpy.context.evaluated_depsgraph_get())
        coords = np.empty(len(pose_mesh.data.vertices) * 3, dtype=np.float32)
        pose_mesh.data.vertices.foreach_get("co", coords)
        rig.location.z = floor - float(np.min(coords[2::3])) * armature_scale
        for bone in bones:
            bone.keyframe_insert("rotation_quaternion", frame=index, group=bone.name)
        rig.keyframe_insert("location", frame=index)
    # Timestamps and video frames refer to exact baked poses.
    scene.frame_set(0)
