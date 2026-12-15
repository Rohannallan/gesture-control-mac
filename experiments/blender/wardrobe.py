"""Build fitted hair and separate, folded garment meshes around the rest rig."""
from math import cos, pi, sin

import bpy
from mathutils import Vector

from stage import material

PALETTE = ((0.05, 0.34, 0.48), (0.08, 0.20, 0.46), (0.06, 0.36, 0.22),
           (0.52, 0.08, 0.11), (0.28, 0.10, 0.42))
TROUSER = (0.09, 0.11, 0.30)
STYLES = {
    "kurta_pyjama", "western_casual", "salwar_kameez_dupatta", "saree",
    "dhoti", "lungi", "abaya", "burqa",
}


def rigged_mesh(name, vertices, faces, rig, weights, surface, thickness=0.004):
    mesh = bpy.data.meshes.new(name)
    mesh.from_pydata(vertices, [], faces)
    mesh.update()
    obj = bpy.data.objects.new(name, mesh)
    bpy.context.scene.collection.objects.link(obj)
    mesh.materials.append(surface)
    obj.parent = rig
    obj["person_id"] = rig["person_id"]
    obj["actor_part"] = name
    for vertex_index, influences in enumerate(weights):
        for bone, amount in influences.items():
            if amount <= 0:
                continue
            group = obj.vertex_groups.get(bone)
            if group is None:
                group = obj.vertex_groups.new(name=bone)
            group.add([vertex_index], amount, "REPLACE")
    for face in mesh.polygons:
        face.use_smooth = True
    armature = obj.modifiers.new("Skin to human rig", "ARMATURE")
    armature.object = rig
    if thickness:
        shell = obj.modifiers.new("Fabric thickness", "SOLIDIFY")
        shell.thickness = thickness
        shell.offset = 1.0
    return obj


def rings(name, profiles, rig, surface, steps=40):
    vertices, faces, weights = [], [], []
    for ring_index, (center, right, front, width, depth, influence, folds) in enumerate(profiles):
        for index in range(steps):
            angle = 2 * pi * index / steps
            ripple = folds * (0.69 * cos(9 * angle + ring_index * 0.38)
                              + 0.31 * sin(15 * angle - ring_index * 0.82))
            vertices.append(center + (width + ripple) * cos(angle) * right
                            + (depth + ripple) * sin(angle) * front)
            weights.append(influence(angle) if callable(influence) else influence)
            if ring_index:
                vertex = ring_index * steps + index
                adjacent = ring_index * steps + (index + 1) % steps
                faces.append((vertex - steps, adjacent - steps, adjacent, vertex))
    return rigged_mesh(name, vertices, faces, rig, weights, surface)


def clip01(value):
    return max(0.0, min(1.0, value))


def body_shell(rig, surface, name, hem, skirt_width, cover_chest=True):
    """A loose garment. The chest is wider than the body, and the hem swings with the legs."""
    bones = rig.data.bones
    hip = bones["Hips"].head_local
    neck = bones["Neck"].head_local
    shoulder = max(abs(bones[side + "Arm"].head_local.x) for side in ("Left", "Right"))
    hip_width = max(abs(bones[side + "UpLeg"].head_local.x) for side in ("Left", "Right"))
    size = (neck.z - hip.z) / 0.53
    waist = max(shoulder * 0.86, hip_width * 1.52)
    right, front = Vector((1, 0, 0)), Vector((0, 1, 0))
    ease = 0.07 * size
    profiles = []
    below_hip = max(0.0, hip.z - hem)
    if below_hip:
        for fraction in (1, 0.92, 0.83, 0.72, 0.61, 0.49, 0.37, 0.24, 0.12):
            offset = fraction * below_hip
            z = hip.z - offset
            following = min(0.88, 0.12 + offset / (0.23 * size))
            knee = bones["LeftLeg"].head_local.z
            calf = 0.54 * clip01((knee + 0.10 * size - z) / (0.24 * size))
            width = waist + ease + (0.04 + skirt_width * fraction) * size
            depth = (0.18 + 0.04 * fraction + skirt_width * 0.28) * size

            def weights(angle, following=following, calf=calf):
                left = clip01(0.5 + 1.68 * cos(angle))
                return {"Hips": 1 - following,
                        "LeftUpLeg": following * left * (1 - calf),
                        "RightUpLeg": following * (1 - left) * (1 - calf),
                        "LeftLeg": following * left * calf,
                        "RightLeg": following * (1 - left) * calf}

            profiles.append((Vector((0, hip.y, z)), right, front, width, depth,
                             weights, (0.008 + 0.004 * fraction) * size))
    profiles.append((Vector((0, hip.y, hip.z + 0.04 * size)), right, front,
                     waist + ease, 0.18 * size, {"LowerBack": 1}, 0.006 * size))
    if cover_chest:
        chest_top = neck.z - 0.055 * size
        start = hip.z + 0.04 * size
        for fraction, bone in ((0.34, "Spine"), (0.67, "Spine"), (1.0, "Spine1")):
            z = start + fraction * (chest_top - start)
            profiles.append((Vector((0, hip.y - 0.02 * size, z)), right, front,
                             waist + ease * 0.85, 0.17 * size, {bone: 1}, 0.005 * size))
    return rings(name, profiles, rig, surface)


def limb_shell(rig, surface, name, side, bone_names, radii, extent=1.0):
    upper, lower, end = (rig.data.bones[side + bone].head_local for bone in bone_names)
    upper_bone, lower_bone = (side + bone for bone in bone_names[:2])
    size = rig.data.bones["Head"].length / 0.148
    elbow_fraction = (lower - upper).length / ((end - lower).length + (lower - upper).length)
    profiles = []
    for fraction, radius in radii:
        position = fraction * extent
        if position <= elbow_fraction:
            direction = (lower - upper).normalized()
            center = upper.lerp(lower, position / elbow_fraction)
        else:
            direction = (end - lower).normalized()
            center = lower.lerp(end, (position - elbow_fraction) / (1 - elbow_fraction))
        across = direction.cross(Vector((0, 1, 0))).normalized()
        second = direction.cross(across).normalized()
        lower_share = clip01((position - elbow_fraction + 0.14) / 0.28)
        weights = {upper_bone: 1 - lower_share, lower_bone: lower_share}
        profiles.append((center, across, second, radius * size, radius * size * 0.96,
                         weights, (0.003 if position > 0.16 else 0.001) * size))
    return rings(name, profiles, rig, surface, steps=28)


def over_shoulder(rig, surface, name, long_tail):
    bones = rig.data.bones
    shoulder = bones["LeftArm"].head_local.lerp(bones["Neck"].head_local, 0.44)
    hip = bones["Hips"].head_local
    size = (shoulder.z - hip.z) / 0.43
    # A folded panel crosses the chest, loops over the shoulder and hangs down the back.
    waypoints = (
        (Vector((-0.12 * size, hip.y - 0.147 * size, hip.z - 0.021 * size)), "LowerBack"),
        (Vector((0.0, hip.y - 0.172 * size, hip.z + 0.16 * size)), "Spine"),
        (shoulder + Vector((0.007, -0.115 * size, 0.017 * size)), "Spine1"),
        (shoulder + Vector((0.007, -0.022 * size, 0.04 * size)), "LeftShoulder"),
        (shoulder + Vector((0.014, 0.083 * size, 0.022 * size)), "LeftShoulder"),
        (shoulder + Vector((0.005, 0.158 * size, -0.14 * size)), "Spine1"),
        (shoulder + Vector((0.04 * size, 0.147 * size, -long_tail * size)), "Spine"),
    )
    vertices, faces, weights = [], [], []
    columns = 7
    for row, (center, bone) in enumerate(waypoints):
        for column in range(columns):
            offset = (column / (columns - 1) - 0.5) * 0.16 * size
            vertices.append(center + Vector((offset, 0.011 * size * cos(column * 2.1), offset * -0.26)))
            weights.append({bone: 1.0})
            if row and column:
                index = row * columns + column
                faces.append((index - columns - 1, index - columns, index, index - 1))
    rigged_mesh(name, vertices, faces, rig, weights, surface)


def surface_shell(body, rig, name, material, select, offset, thickness):
    """Cut from the body topology and inherit the same skin weights for a clean fit."""
    mask = body.modifiers["Hide helpers"]
    mask.show_viewport = False
    try:
        bpy.context.view_layer.update()
        mesh = body.evaluated_get(bpy.context.evaluated_depsgraph_get()).data
        valid = body.vertex_groups["body"].index
        rig_bones = set(rig.data.bones.keys())
        group_names = {group.index: group.name for group in body.vertex_groups if group.name in rig_bones}
        vertices, weights, faces, indices = [], [], [], {}
        for vertex, deformed in zip(body.data.vertices, mesh.vertices):
            if not any(group.group == valid and group.weight > 0.5 for group in vertex.groups):
                continue
            influences = {group_names[g.group]: g.weight for g in vertex.groups if g.group in group_names}
            position = deformed.co
            if not select(position, influences):
                continue
            indices[vertex.index] = len(vertices)
            vertices.append(position + deformed.normal * offset(position))
            weights.append(influences)
        for face in mesh.polygons:
            if all(index in indices for index in face.vertices):
                faces.append(tuple(indices[index] for index in face.vertices))
        return rigged_mesh(name, vertices, faces, rig, weights, material, thickness)
    finally:
        mask.show_viewport = True
        bpy.context.view_layer.update()


def keep_cloth_outside(garment, target, allowance):
    clearance = garment.modifiers.new("Keep fabric outside " + target.name, "SHRINKWRAP")
    clearance.target = target
    clearance.wrap_method = "NEAREST_SURFACEPOINT"
    clearance.wrap_mode = "OUTSIDE"
    clearance.offset = allowance
    garment.modifiers.move(len(garment.modifiers) - 1, len(garment.modifiers) - 2)


def dyed(name, color):
    result = material(name, color, 0.93)
    result.node_tree.nodes["Principled BSDF"].inputs["Specular IOR Level"].default_value = 0.1
    return result


def sleeves(rig, surface, length):
    radii = ((-0.04, 0.120), (0.18, 0.112), (0.42, 0.102), (0.70, 0.092), (0.90, 0.084), (1.0, 0.076))
    for side in ("Left", "Right"):
        limb_shell(rig, surface, side + " loose sleeve", side,
                   ("Arm", "ForeArm", "Hand"), radii, extent=length)


def trouser_legs(rig, surface, scale):
    radii = tuple((along, radius * scale) for along, radius in (
        (-0.08, 0.128), (0.06, 0.132), (0.28, 0.120), (0.50, 0.106),
        (0.70, 0.092), (0.88, 0.078), (1.0, 0.064)))
    made = []
    for side in ("Left", "Right"):
        made.append(limb_shell(rig, surface, side + " loose trouser leg", side,
                               ("UpLeg", "Leg", "Foot"), radii, extent=0.97))
    return made


def dress_person(body, rig, style, seed):
    if style not in STYLES:
        raise ValueError(f"Missing garment design for {style}")
    bones = rig.data.bones
    hip, knee = (bones[name].head_local.z for name in ("Hips", "LeftLeg"))
    ankle = bones["LeftFoot"].head_local.z
    size = (hip - ankle) / 0.79
    top = dyed("Dyed tunic", PALETTE[seed % len(PALETTE)])
    bottom = dyed("Dyed trousers", TROUSER)
    accent = dyed("Dyed drape", (0.55, 0.12, 0.16))
    if style in {"kurta_pyjama", "western_casual", "salwar_kameez_dupatta"}:
        hem = hip - 0.16 * size if style == "western_casual" else knee - 0.06 * size
        flare = 0.055 if style == "western_casual" else 0.095
        name = {"kurta_pyjama": "Knee-length kurta", "western_casual": "Loose shirt",
                "salwar_kameez_dupatta": "Knee-length kameez"}[style]
        tunic = body_shell(rig, top, name, hem, flare)
        sleeves(rig, top, 0.42 if style == "western_casual" else 0.96)
        for leg in trouser_legs(rig, bottom, 1.16 if style == "salwar_kameez_dupatta" else 1.0):
            keep_cloth_outside(tunic, leg, 0.012 * size)
        if style == "salwar_kameez_dupatta":
            over_shoulder(rig, accent, "Dupatta", 0.44)
    elif style == "saree":
        body_shell(rig, accent, "Loose saree", ankle + 0.045 * size, 0.11)
        sleeves(rig, accent, 0.40)
        over_shoulder(rig, accent, "Saree pallu", 0.57)
    elif style in {"abaya", "burqa"}:
        body_shell(rig, top, f"Loose {style}", ankle + 0.03 * size, 0.13)
        sleeves(rig, top, 0.96)
        if style == "burqa":
            head = bones["Head"]
            surface_shell(body, rig, "Full head veil", top,
                          lambda point, influences: point.z > head.head_local.z - 0.095 * size,
                          lambda point: 0.031 * size, 0.003)
    else:
        length = 0.34 if style == "lungi" else 0.16
        wrap = body_shell(rig, accent, "Wrapped lungi" if style == "lungi" else "Pleated dhoti",
                          ankle + length * size, 0.09, cover_chest=False)
        shirt = body_shell(rig, top, "Loose shirt over wrap", hip - 0.05 * size, 0.05)
        sleeves(rig, top, 0.40)
        keep_cloth_outside(shirt, wrap, 0.01 * size)


def add_hair(body, rig, age, seed):
    head = rig.data.bones["Head"]
    base = head.head_local
    height = head.length
    color = (0.068, 0.059, 0.051) if age == "older" else (0.012, 0.007, 0.004)
    surface = material("Short textured hair", color, 0.81)
    shader = surface.node_tree.nodes.get("Principled BSDF")
    shader.inputs["Specular IOR Level"].default_value = 0.21

    def select(point, influences):
        side = point - base
        toward_face = clip01(-side.y / (height * 0.50))
        toward_back = clip01(side.y / (height * 0.53))
        hairline = height * (0.36 + 0.28 * toward_face - 0.26 * toward_back)
        return side.z >= hairline and influences.get("Head", 0) > 0.2

    def offset(point):
        side = point - base
        wave = 0.5 + 0.5 * cos(side.x * 188 + side.y * 85 + seed % 13)
        crown = clip01(side.z / height)
        return (0.012 + 0.020 * wave * crown + 0.012 * crown) * height / 0.148

    return surface_shell(body, rig, "Fitted scalp hair", surface, select, offset, 0.002)
