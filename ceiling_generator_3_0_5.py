bl_info = {
    "name": "Ceiling Generator 3.0.5",
    "author": "Zedesh",
    "version": (3, 0, 5),
    "blender": (5, 3, 0),
    "location": "View3D > Sidebar > Create > Ceiling Generator",
    "description": "Procedural suspended ceiling generator with custom light assets and presets",
    "category": "Add Mesh",
}

import bpy
import math
import random
import os
import json
from bpy.props import (EnumProperty, FloatProperty, IntProperty, BoolProperty,
                       PointerProperty, StringProperty)

ROOT_COLLECTION = "Ceiling_Generator"
FRAME_COLLECTION = "Ceiling_Frame_Parts"
PANELS_COLLECTION = "Ceiling_Panel_Parts"
ASSETS_COLLECTION = "Ceiling_Assets"
FRAME_OBJECT = "Ceiling_Frame"
PANELS_OBJECT = "Ceiling_Panels"
_IS_UPDATING = False


def get_material(name, color, roughness=0.75, emission=0.0):
    mat = bpy.data.materials.get(name)
    if mat is None:
        mat = bpy.data.materials.new(name)
    mat.diffuse_color = (*color, 1.0)
    mat.use_nodes = True
    bsdf = mat.node_tree.nodes.get("Principled BSDF") if mat.node_tree else None
    if bsdf:
        bsdf.inputs["Base Color"].default_value = (*color, 1.0)
        bsdf.inputs["Roughness"].default_value = roughness
        if emission > 0:
            if "Emission Color" in bsdf.inputs:
                bsdf.inputs["Emission Color"].default_value = (*color, 1.0)
            if "Emission Strength" in bsdf.inputs:
                bsdf.inputs["Emission Strength"].default_value = emission
    return mat


def create_procedural_frame_material(preset="CLEAN", seed=1):
    """Build a procedural finish for the suspended ceiling metal grid."""
    configs = {
        "CLEAN": {
            "color": (0.48, 0.53, 0.56),
            "dark": (0.28, 0.32, 0.35),
            "light": (0.66, 0.70, 0.72),
            "metallic": 0.78, "rough_min": 0.27, "rough_max": 0.43,
            "bump": 0.025, "bump_distance": 0.000025,
        },
        "OLD": {
            "color": (0.40, 0.41, 0.39),
            "dark": (0.22, 0.24, 0.23),
            "light": (0.56, 0.55, 0.50),
            "metallic": 0.62, "rough_min": 0.38, "rough_max": 0.60,
            "bump": 0.035, "bump_distance": 0.000035,
        },
        "ABANDONED": {
            "color": (0.31, 0.29, 0.25),
            "dark": (0.13, 0.15, 0.14),
            "light": (0.48, 0.31, 0.19),
            "metallic": 0.38, "rough_min": 0.52, "rough_max": 0.82,
            "bump": 0.045, "bump_distance": 0.000045,
        },
    }
    cfg = configs.get(preset, configs["CLEAN"])
    name = "CG_Frame_Metal_" + preset.title().replace("_", "")
    mat = bpy.data.materials.get(name)
    if mat is None:
        mat = bpy.data.materials.new(name)

    mat.diffuse_color = (*cfg["color"], 1.0)
    mat.use_nodes = True
    nodes = mat.node_tree.nodes
    links = mat.node_tree.links
    nodes.clear()

    output = nodes.new("ShaderNodeOutputMaterial")
    output.location = (650, 80)
    bsdf = nodes.new("ShaderNodeBsdfPrincipled")
    bsdf.location = (390, 80)
    bsdf.inputs["Metallic"].default_value = cfg["metallic"]
    bsdf.inputs["Roughness"].default_value = (cfg["rough_min"] + cfg["rough_max"]) * 0.5
    links.new(bsdf.outputs["BSDF"], output.inputs["Surface"])

    geometry = nodes.new("ShaderNodeNewGeometry")
    geometry.location = (-900, 80)

    broad = nodes.new("ShaderNodeTexNoise")
    broad.location = (-680, 260)
    broad.inputs["Scale"].default_value = 34.0 if preset == "CLEAN" else 19.0
    broad.inputs["Detail"].default_value = 3.0
    broad.inputs["Roughness"].default_value = 0.72
    broad.inputs["Distortion"].default_value = 0.12
    links.new(geometry.outputs["Position"], broad.inputs["Vector"])

    color_ramp = nodes.new("ShaderNodeValToRGB")
    color_ramp.location = (-400, 260)
    color_ramp.color_ramp.elements[0].position = 0.32
    color_ramp.color_ramp.elements[0].color = (*cfg["dark"], 1.0)
    color_ramp.color_ramp.elements[1].position = 0.70
    color_ramp.color_ramp.elements[1].color = (*cfg["light"], 1.0)
    links.new(broad.outputs["Fac"], color_ramp.inputs["Fac"])
    links.new(color_ramp.outputs["Color"], bsdf.inputs["Base Color"])

    fine = nodes.new("ShaderNodeTexNoise")
    fine.location = (-680, -80)
    fine.inputs["Scale"].default_value = 310.0
    fine.inputs["Detail"].default_value = 2.0
    fine.inputs["Roughness"].default_value = 0.8
    links.new(geometry.outputs["Position"], fine.inputs["Vector"])

    rough = nodes.new("ShaderNodeMapRange")
    rough.location = (-120, 40)
    rough.inputs["From Min"].default_value = 0.0
    rough.inputs["From Max"].default_value = 1.0
    rough.inputs["To Min"].default_value = cfg["rough_min"]
    rough.inputs["To Max"].default_value = cfg["rough_max"]
    links.new(fine.outputs["Fac"], rough.inputs["Value"])
    links.new(rough.outputs["Result"], bsdf.inputs["Roughness"])

    bump = nodes.new("ShaderNodeBump")
    bump.location = (120, -160)
    bump.inputs["Strength"].default_value = cfg["bump"]
    bump.inputs["Distance"].default_value = cfg["bump_distance"]
    links.new(fine.outputs["Fac"], bump.inputs["Height"])
    links.new(bump.outputs["Normal"], bsdf.inputs["Normal"])

    if preset == "ABANDONED":
        rust = nodes.new("ShaderNodeTexNoise")
        rust.location = (-680, 560)
        rust.inputs["Scale"].default_value = 8.0
        rust.inputs["Detail"].default_value = 4.0
        rust.inputs["Roughness"].default_value = 0.78
        links.new(geometry.outputs["Position"], rust.inputs["Vector"])

        rust_ramp = nodes.new("ShaderNodeValToRGB")
        rust_ramp.location = (-400, 560)
        rust_ramp.color_ramp.elements[0].position = 0.56
        rust_ramp.color_ramp.elements[0].color = (0.0, 0.0, 0.0, 1.0)
        rust_ramp.color_ramp.elements[1].position = 0.76
        rust_ramp.color_ramp.elements[1].color = (0.42, 0.16, 0.055, 1.0)
        links.new(rust.outputs["Fac"], rust_ramp.inputs["Fac"])

        rust_mix = nodes.new("ShaderNodeMixRGB")
        rust_mix.blend_type = "MIX"
        rust_mix.location = (100, 300)
        # Use the ramp's grayscale factor as the rust mask.  The previous
        # version incorrectly connected its COLOR output to the scalar Fac
        # socket, which made the corrosion blend unpredictable.
        links.new(rust.outputs["Fac"], rust_mix.inputs["Fac"])
        links.new(color_ramp.outputs["Color"], rust_mix.inputs["Color1"])
        rust_mix.inputs["Color2"].default_value = (0.34, 0.105, 0.035, 1.0)
        links.new(rust_mix.outputs["Color"], bsdf.inputs["Base Color"])

    mat["CG_Frame_Finish"] = preset
    mat["CG_Procedural"] = True
    mat["CG_Procedural_Seed"] = int(seed)
    return mat


def create_fine_fissured_material(name, base_color, seed=0, dirty=False, panel_x=0.75, panel_y=0.75):
    """Create a procedural, matte mineral-fiber ceiling tile material."""
    mat = bpy.data.materials.get(name)
    if mat is None:
        mat = bpy.data.materials.new(name)

    rng = random.Random(seed * 7919 + (313 if dirty else 97))
    variation = rng.uniform(-0.025, 0.025)
    dirt_shift = 0.0
    color = tuple(max(0.02, min(1.0, c + variation - dirt_shift))
                  for c in base_color)

    mat.diffuse_color = (*color, 1.0)
    mat.use_nodes = True
    nodes = mat.node_tree.nodes
    links = mat.node_tree.links
    nodes.clear()

    output = nodes.new("ShaderNodeOutputMaterial")
    output.location = (760, 80)
    principled = nodes.new("ShaderNodeBsdfPrincipled")
    principled.location = (500, 80)
    principled.inputs["Base Color"].default_value = (*color, 1.0)
    principled.inputs["Roughness"].default_value = 0.91
    principled.inputs["Metallic"].default_value = 0.0
    links.new(principled.outputs["BSDF"], output.inputs["Surface"])

    # World-space coordinates keep the grain at a consistent physical scale.
    texcoord = nodes.new("ShaderNodeTexCoord")
    texcoord.location = (-900, 100)
    geometry = nodes.new("ShaderNodeNewGeometry")
    geometry.location = (-900, -180)

    broad = nodes.new("ShaderNodeTexNoise")
    broad.location = (-650, 330)
    broad.inputs["Scale"].default_value = 22.0
    broad.inputs["Detail"].default_value = 3.0
    broad.inputs["Roughness"].default_value = 0.72
    links.new(geometry.outputs["Position"], broad.inputs["Vector"])

    color_ramp = nodes.new("ShaderNodeValToRGB")
    color_ramp.location = (-380, 330)
    color_ramp.color_ramp.elements[0].position = 0.22
    color_ramp.color_ramp.elements[0].color = (
        max(0.0, color[0] * 0.91), max(0.0, color[1] * 0.91),
        max(0.0, color[2] * 0.91), 1.0)
    color_ramp.color_ramp.elements[1].position = 0.70
    color_ramp.color_ramp.elements[1].color = (
        min(1.0, color[0] * 1.035), min(1.0, color[1] * 1.035),
        min(1.0, color[2] * 1.035), 1.0)
    links.new(broad.outputs["Fac"], color_ramp.inputs["Fac"])
    # Fine mineral grain: subtle tonal speckling layered over the broad variation.
    fine_grain = nodes.new("ShaderNodeTexNoise")
    fine_grain.location = (-650, 560)
    fine_grain.inputs["Scale"].default_value = 420.0
    fine_grain.inputs["Detail"].default_value = 2.5
    fine_grain.inputs["Roughness"].default_value = 0.82
    links.new(geometry.outputs["Position"], fine_grain.inputs["Vector"])

    grain_color = nodes.new("ShaderNodeValToRGB")
    grain_color.location = (-380, 560)
    grain_color.color_ramp.elements[0].position = 0.28
    grain_color.color_ramp.elements[0].color = (0.82, 0.82, 0.82, 1.0)
    grain_color.color_ramp.elements[1].position = 0.72
    grain_color.color_ramp.elements[1].color = (1.0, 1.0, 1.0, 1.0)
    links.new(fine_grain.outputs["Fac"], grain_color.inputs["Fac"])

    color_grain_mix = nodes.new("ShaderNodeMixRGB")
    color_grain_mix.blend_type = "MULTIPLY"
    color_grain_mix.location = (100, 320)
    color_grain_mix.inputs["Fac"].default_value = 0.16
    links.new(color_ramp.outputs["Color"], color_grain_mix.inputs["Color1"])
    links.new(grain_color.outputs["Color"], color_grain_mix.inputs["Color2"])

    # Small dark mineral flecks scattered across the tile surface.
    speckles = nodes.new("ShaderNodeTexVoronoi")
    speckles.location = (-650, 760)
    speckles.distance = "EUCLIDEAN"
    speckles.inputs["Scale"].default_value = 54.0
    speckles.inputs["Randomness"].default_value = 1.0
    links.new(geometry.outputs["Position"], speckles.inputs["Vector"])

    speckle_mask = nodes.new("ShaderNodeValToRGB")
    speckle_mask.location = (-380, 760)
    speckle_mask.color_ramp.elements[0].position = 0.11
    speckle_mask.color_ramp.elements[0].color = (0.055, 0.052, 0.048, 1.0)
    speckle_mask.color_ramp.elements[1].position = 0.22
    speckle_mask.color_ramp.elements[1].color = (1.0, 1.0, 1.0, 1.0)
    links.new(speckles.outputs["Distance"], speckle_mask.inputs["Fac"])

    speckle_mix = nodes.new("ShaderNodeMixRGB")
    speckle_mix.blend_type = "MULTIPLY"
    speckle_mix.location = (330, 300)
    speckle_mix.inputs["Fac"].default_value = 0.78
    links.new(color_grain_mix.outputs["Color"], speckle_mix.inputs["Color1"])
    links.new(speckle_mask.outputs["Color"], speckle_mix.inputs["Color2"])

    final_color = speckle_mix.outputs["Color"]
    if dirty:
        # Soft grime is restricted to narrow bands along the panel perimeter.
        dirt_noise = nodes.new("ShaderNodeTexNoise")
        dirt_noise.location = (-650, 1120)
        dirt_noise.inputs["Scale"].default_value = 12.0
        dirt_noise.inputs["Detail"].default_value = 3.0
        dirt_noise.inputs["Roughness"].default_value = 0.72
        dirt_noise.inputs["Distortion"].default_value = 0.18
        links.new(geometry.outputs["Position"], dirt_noise.inputs["Vector"])

        # Compute distance to the nearest regular panel-grid edge in world space.
        separate = nodes.new("ShaderNodeSeparateXYZ")
        separate.location = (-900, 900)
        links.new(geometry.outputs["Position"], separate.inputs["Vector"])

        edge_distances = []
        for axis, pitch, offset, y in (
            ("X", panel_x, 0.0, 900),
            ("Y", panel_y, 0.0, 700),
        ):
            modulo = nodes.new("ShaderNodeMath")
            modulo.operation = "PINGPONG"
            modulo.location = (-650, y)
            modulo.inputs[1].default_value = pitch
            links.new(separate.outputs[axis], modulo.inputs[0])

            edge_distances.append(modulo)

        edge_min = nodes.new("ShaderNodeMath")
        edge_min.operation = "MINIMUM"
        edge_min.location = (-380, 820)
        links.new(edge_distances[0].outputs[0], edge_min.inputs[0])
        links.new(edge_distances[1].outputs[0], edge_min.inputs[1])

        edge_ramp = nodes.new("ShaderNodeMapRange")
        edge_ramp.location = (-120, 820)
        edge_ramp.clamp = True
        edge_ramp.inputs["From Min"].default_value = 0.0
        edge_ramp.inputs["From Max"].default_value = 0.085
        edge_ramp.inputs["To Min"].default_value = 1.0
        edge_ramp.inputs["To Max"].default_value = 0.0
        links.new(edge_min.outputs[0], edge_ramp.inputs["Value"])

        dirt_mask = nodes.new("ShaderNodeValToRGB")
        dirt_mask.location = (-380, 1120)
        dirt_mask.color_ramp.elements[0].position = 0.32
        dirt_mask.color_ramp.elements[1].position = 0.66
        links.new(dirt_noise.outputs["Fac"], dirt_mask.inputs["Fac"])

        edge_noise_mix = nodes.new("ShaderNodeMath")
        edge_noise_mix.operation = "MULTIPLY"
        edge_noise_mix.location = (120, 900)
        links.new(edge_ramp.outputs["Result"], edge_noise_mix.inputs[0])
        links.new(dirt_mask.outputs["Color"], edge_noise_mix.inputs[1])

        dirt_color = nodes.new("ShaderNodeRGB")
        dirt_color.location = (120, 1120)
        dirt_color.outputs["Color"].default_value = (0.30, 0.28, 0.24, 1.0)

        dirt_mix = nodes.new("ShaderNodeMixRGB")
        dirt_mix.blend_type = "MIX"
        dirt_mix.location = (360, 560)
        dirt_mix.inputs["Fac"].default_value = 0.58
        links.new(edge_noise_mix.outputs[0], dirt_mix.inputs["Fac"])
        links.new(final_color, dirt_mix.inputs["Color1"])
        links.new(dirt_color.outputs["Color"], dirt_mix.inputs["Color2"])
        final_color = dirt_mix.outputs["Color"]

    links.new(final_color, principled.inputs["Base Color"])

    fibers = nodes.new("ShaderNodeTexNoise")
    fibers.location = (-650, 20)
    fibers.inputs["Scale"].default_value = 185.0
    fibers.inputs["Detail"].default_value = 4.0
    fibers.inputs["Roughness"].default_value = 0.78
    links.new(geometry.outputs["Position"], fibers.inputs["Vector"])

    pores = nodes.new("ShaderNodeTexVoronoi")
    pores.location = (-650, -260)
    pores.distance = "EUCLIDEAN"
    pores.inputs["Scale"].default_value = 115.0
    pores.inputs["Randomness"].default_value = 1.0
    links.new(geometry.outputs["Position"], pores.inputs["Vector"])

    pore_ramp = nodes.new("ShaderNodeValToRGB")
    pore_ramp.location = (-380, -250)
    pore_ramp.color_ramp.elements[0].position = 0.08
    pore_ramp.color_ramp.elements[1].position = 0.72
    links.new(pores.outputs["Distance"], pore_ramp.inputs["Fac"])

    grain_mix = nodes.new("ShaderNodeMixRGB")
    grain_mix.blend_type = "MULTIPLY"
    grain_mix.location = (-120, -40)
    grain_mix.inputs["Fac"].default_value = 0.32
    links.new(fibers.outputs["Fac"], grain_mix.inputs["Color1"])
    links.new(pore_ramp.outputs["Color"], grain_mix.inputs["Color2"])

    # Broader porous relief plus a second, finer bump layer for visible grain.
    micro_bump = nodes.new("ShaderNodeBump")
    micro_bump.location = (-100, -80)
    micro_bump.inputs["Strength"].default_value = 0.12
    micro_bump.inputs["Distance"].default_value = 0.00022
    links.new(fine_grain.outputs["Fac"], micro_bump.inputs["Height"])

    bump = nodes.new("ShaderNodeBump")
    bump.location = (220, -80)
    bump.inputs["Strength"].default_value = 0.22
    bump.inputs["Distance"].default_value = 0.00065
    links.new(grain_mix.outputs["Color"], bump.inputs["Height"])
    links.new(micro_bump.outputs["Normal"], bump.inputs["Normal"])
    links.new(bump.outputs["Normal"], principled.inputs["Normal"])

    roughness_noise = nodes.new("ShaderNodeMapRange")
    roughness_noise.location = (-100, -360)
    roughness_noise.inputs["From Min"].default_value = 0.0
    roughness_noise.inputs["From Max"].default_value = 1.0
    roughness_noise.inputs["To Min"].default_value = 0.86
    roughness_noise.inputs["To Max"].default_value = 0.97
    links.new(fibers.outputs["Fac"], roughness_noise.inputs["Value"])
    links.new(roughness_noise.outputs["Result"], principled.inputs["Roughness"])

    mat["CG_Material_Type"] = "Fine Fissured Procedural - Dark Mineral Speckles"
    mat["CG_Procedural_Seed"] = int(seed)
    mat["CG_Dirty_Variant"] = bool(dirty)
    return mat


def make_panel_variant(base_color, index, dirty=False, panel_x=0.75, panel_y=0.75):
    prefix = "CG_Panel_Dirty_" if dirty else "CG_Panel_Variant_"
    return create_fine_fissured_material(
        prefix + str(index), base_color, seed=index, dirty=dirty,
        panel_x=panel_x, panel_y=panel_y)


def add_panel_bevel(obj, width=0.0008):
    if width <= 0:
        return
    bevel = obj.modifiers.new("Panel edge micro bevel", 'BEVEL')
    bevel.width = width
    bevel.segments = 2
    bevel.limit_method = 'ANGLE'
    bpy.context.view_layer.objects.active = obj
    try:
        bpy.ops.object.modifier_apply(modifier=bevel.name)
    except Exception:
        pass


def remove_collection_tree(collection):
    for child in list(collection.children):
        remove_collection_tree(child)
        bpy.data.collections.remove(child)
    for obj in list(collection.objects):
        bpy.data.objects.remove(obj, do_unlink=True)


def create_or_clear_root(scene):
    root = bpy.data.collections.get(ROOT_COLLECTION)
    if root:
        remove_collection_tree(root)
    else:
        root = bpy.data.collections.new(ROOT_COLLECTION)
        scene.collection.children.link(root)
    if root.name not in scene.collection.children:
        scene.collection.children.link(root)
    frame_col = bpy.data.collections.new(FRAME_COLLECTION)
    panels_col = bpy.data.collections.new(PANELS_COLLECTION)
    assets_col = bpy.data.collections.new(ASSETS_COLLECTION)
    root.children.link(frame_col)
    root.children.link(panels_col)
    root.children.link(assets_col)
    return root, frame_col, panels_col, assets_col


def make_cube(name, location, dimensions, material, collection, rotation=(0, 0, 0)):
    bpy.ops.mesh.primitive_cube_add(size=1, location=location, rotation=rotation)
    obj = bpy.context.object
    obj.name = name
    obj.dimensions = dimensions
    bpy.ops.object.transform_apply(location=False, rotation=False, scale=True)
    if material:
        obj.data.materials.append(material)
    for col in list(obj.users_collection):
        col.objects.unlink(obj)
    collection.objects.link(obj)
    return obj


def make_cylinder(name, location, radius, depth, material, collection):
    bpy.ops.mesh.primitive_cylinder_add(vertices=32, radius=radius, depth=depth, location=location)
    obj = bpy.context.object
    obj.name = name
    if material:
        obj.data.materials.append(material)
    for col in list(obj.users_collection):
        col.objects.unlink(obj)
    collection.objects.link(obj)
    return obj


def join_collection_meshes(context, collection, object_name):
    meshes = [obj for obj in collection.objects if obj.type == 'MESH']
    if not meshes:
        return None
    bpy.ops.object.select_all(action='DESELECT')
    for obj in meshes:
        obj.select_set(True)
    context.view_layer.objects.active = meshes[0]
    if len(meshes) > 1:
        bpy.ops.object.join()
    result = context.view_layer.objects.active
    result.name = object_name
    result.data.name = object_name + "_Data"
    bpy.ops.object.origin_set(type='ORIGIN_GEOMETRY', center='BOUNDS')
    return result


def duplicate_asset(source, name, location, target_x, target_y, target_z, collection):
    """Duplicate a single mesh asset, uniformly fit its XY footprint and preserve its materials."""
    if source is None or source.type != 'MESH':
        return None
    dims = source.dimensions
    src_x = max(float(dims.x), 0.0001)
    src_y = max(float(dims.y), 0.0001)
    fit = min(target_x / src_x, target_y / src_y)
    dup = source.copy()
    dup.data = source.data.copy()
    dup.name = name
    collection.objects.link(dup)
    # Asset convention: model local X/Y lie in the ceiling plane and local Z points down/up.
    # Apply object rotation on the source before assigning it if a different orientation is needed.
    dup.rotation_mode = source.rotation_mode
    dup.rotation_euler = source.rotation_euler.copy()
    dup.scale = (source.scale.x * fit, source.scale.y * fit, source.scale.z * fit)
    dup.location = location
    return dup


def assign_material(obj, material):
    if obj and obj.type == 'MESH' and material:
        if len(obj.data.materials) == 0:
            obj.data.materials.append(material)
        else:
            obj.data.materials[0] = material




class MeshBuilder:
    """Build multiple disconnected but manifold profile components into one mesh."""
    def __init__(self):
        self.verts = []
        self.faces = []

    def add_extruded_profile(self, axis, start, end, offset, z_base, profile):
        n = len(profile)
        base = len(self.verts)
        for along in (start, end):
            for lateral, height in profile:
                if axis == 'Y':
                    self.verts.append((offset + lateral, along, z_base + height))
                else:
                    self.verts.append((along, offset + lateral, z_base + height))
        self.faces.append(tuple(base + i for i in reversed(range(n))))
        self.faces.append(tuple(base + n + i for i in range(n)))
        for i in range(n):
            j = (i + 1) % n
            self.faces.append((base + i, base + j, base + n + j, base + n + i))

    def add_cylinder(self, x, y, z0, z1, radius=0.0015, sides=8):
        base = len(self.verts)
        for z in (z0, z1):
            for i in range(sides):
                a = (2.0 * math.pi * i) / sides
                self.verts.append((x + math.cos(a) * radius,
                                   y + math.sin(a) * radius, z))
        self.faces.append(tuple(base + i for i in reversed(range(sides))))
        self.faces.append(tuple(base + sides + i for i in range(sides)))
        for i in range(sides):
            j = (i + 1) % sides
            self.faces.append((base + i, base + j,
                               base + sides + j, base + sides + i))

    def add_box(self, center, dimensions):
        cx, cy, cz = center
        dx, dy, dz = (v * 0.5 for v in dimensions)
        base = len(self.verts)
        self.verts.extend([
            (cx-dx, cy-dy, cz-dz), (cx+dx, cy-dy, cz-dz),
            (cx+dx, cy+dy, cz-dz), (cx-dx, cy+dy, cz-dz),
            (cx-dx, cy-dy, cz+dz), (cx+dx, cy-dy, cz+dz),
            (cx+dx, cy+dy, cz+dz), (cx-dx, cy+dy, cz+dz),
        ])
        self.faces.extend([
            (base+0, base+3, base+2, base+1),
            (base+4, base+5, base+6, base+7),
            (base+0, base+1, base+5, base+4),
            (base+1, base+2, base+6, base+5),
            (base+2, base+3, base+7, base+6),
            (base+3, base+0, base+4, base+7),
        ])

    def to_object(self, name, material, collection):
        mesh = bpy.data.meshes.new(name + "_Data")
        mesh.from_pydata(self.verts, [], self.faces)
        mesh.validate(verbose=False)
        mesh.update()
        obj = bpy.data.objects.new(name, mesh)
        collection.objects.link(obj)
        if material:
            mesh.materials.append(material)
        # Recalculate normals for the disconnected profile islands.
        bpy.ops.object.select_all(action='DESELECT')
        bpy.context.view_layer.objects.active = obj
        obj.select_set(True)
        try:
            bpy.ops.object.mode_set(mode='EDIT')
            bpy.ops.mesh.select_all(action='SELECT')
            bpy.ops.mesh.normals_make_consistent(inside=False)
            bpy.ops.object.mode_set(mode='OBJECT')
        except Exception:
            if obj.mode != 'OBJECT':
                bpy.ops.object.mode_set(mode='OBJECT')
        obj.select_set(False)
        return obj



def create_detailed_t_grid(context, collection, material, nx, ny,
                           panel_x, panel_y, start_x, start_y, settings):
    """Build a formed-sheet T24-style grid with distinct mains, cross tees,
    end connectors, wall angles and suspension clips. All frame parts are
    generated into one Mesh object."""
    builder = MeshBuilder()
    end_x = start_x + nx * panel_x
    end_y = start_y + ny * panel_y

    width = settings.profile_width
    height = settings.profile_height
    metal = settings.metal_thickness
    flange_t = max(metal, 0.0006)
    web_t = max(metal * 0.85, 0.0006)
    bulb_w = max(width * 0.20, 0.0045)
    bulb_h = max(height * 0.10, 0.0035)
    z_base = -0.021

    def rail(axis, start, end, offset, main=False):
        # The rail is assembled from thin formed-sheet components. Small
        # interruptions in the web create real open slots, not painted marks.
        # Visible underside is a shallow angular rail/channel, not a flat
        # strip with decorative ribs. From below it reads as a long narrow
        # recessed face bounded by two crisp folded shoulders.
        half = width * 0.5
        shoulder = min(0.0030, max(0.0018, width * 0.12))
        bevel_run = min(0.0020, max(0.0010, width * 0.08))
        face_z = 0.0007
        edge_z = shoulder
        lower_flange = [
            (-half, flange_t),
            (-half, edge_z),
            (-half + bevel_run, face_z),
            (-half + bevel_run * 1.8, 0.0),
            (half - bevel_run * 1.8, 0.0),
            (half - bevel_run, face_z),
            (half, edge_z),
            (half, flange_t),
        ]
        builder.add_extruded_profile(axis, start, end, offset, z_base,
                                     lower_flange)

        web_bottom = flange_t
        web_top = max(web_bottom + 0.004, height - bulb_h)
        slot_spacing = 0.085 if main else 0.075
        slot_length = 0.010 if main else 0.008
        cursor = start
        slot_index = 0
        web = [(-web_t/2, web_bottom), (web_t/2, web_bottom),
               (web_t/2, web_top), (-web_t/2, web_top)]
        while cursor < end - 0.0001:
            slot_center = start + (slot_index + 0.5) * slot_spacing
            if slot_center - slot_length / 2 >= end:
                seg_end = end
            else:
                seg_end = min(end, max(cursor, slot_center - slot_length / 2))
            if seg_end > cursor + 0.0005:
                builder.add_extruded_profile(axis, cursor, seg_end, offset,
                                             z_base, web)
            cursor = max(seg_end, slot_center + slot_length / 2)
            slot_index += 1
            if slot_index > int((end - start) / slot_spacing) + 2:
                break

        # Narrow folded top bulb/cap with tiny return lips.
        cap_profile = [
            (-bulb_w/2, web_top), (bulb_w/2, web_top),
            (bulb_w/2, height - 0.0015),
            (bulb_w/2 - 0.0012, height),
            (-bulb_w/2 + 0.0012, height),
            (-bulb_w/2, height - 0.0015)
        ]
        builder.add_extruded_profile(axis, start, end, offset, z_base,
                                     cap_profile)

    # Main runners: primary rails run in Y and are spaced every two panel bays.
    main_x_indices = list(range(0, nx + 1, 2))
    if main_x_indices[-1] != nx:
        main_x_indices.append(nx)
    for ix in main_x_indices:
        x = start_x + ix * panel_x
        rail('Y', start_y, end_y, x, main=True)

    # Cross tees run only BETWEEN main runners.  The previous implementation
    # ran every cross tee through the main runners, creating overlapping
    # profile geometry at every intersection.  Those coincident surfaces can
    # read as widened, uneven or apparently skewed joints in the viewport.
    # Segmenting the tees at the exact main-runner center lines gives clean,
    # repeatable T-grid intersections.
    for iy in range(ny + 1):
        y = start_y + iy * panel_y
        for segment_index in range(len(main_x_indices) - 1):
            ix0 = main_x_indices[segment_index]
            ix1 = main_x_indices[segment_index + 1]
            x0 = start_x + ix0 * panel_x
            x1 = start_x + ix1 * panel_x
            if x1 > x0:
                rail('X', x0, x1, y, main=False)

    # Intermediate Y-running tees complete each double bay.  They terminate
    # exactly at the cross-tee center lines and never receive random offsets.
    for ix in range(1, nx, 2):
        x = start_x + ix * panel_x
        for iy in range(ny):
            y0 = start_y + iy * panel_y
            y1 = start_y + (iy + 1) * panel_y
            rail('Y', y0, y1, x, main=False)

    # Compact formed-sheet end clips at cross-tee / main-runner joints.
    # Kept deliberately subtle: thin connector plate, folded side cheeks,
    # and a small locking tongue instead of oversized block-like tabs.
    tab_z = z_base + height * 0.56
    clip_t = max(metal, 0.0007)
    for iy in range(ny + 1):
        y = start_y + iy * panel_y
        for ix in main_x_indices:
            x = start_x + ix * panel_x
            # Thin saddle plate sitting against the runner web.
            builder.add_box((x, y, tab_z),
                            (0.020, 0.034, clip_t * 1.8))
            # Folded cheeks wrap around the runner sides.
            for side in (-1, 1):
                builder.add_box((x + side * 0.0105, y,
                                 tab_z + 0.0045),
                                (clip_t * 1.6, 0.026, 0.010))
                # Short return lip at the end of each cheek.
                builder.add_box((x + side * 0.0075, y + 0.014,
                                 tab_z + 0.009),
                                (0.006, 0.004, 0.004))
            # Locking tongue projecting into the main-runner slot.
            builder.add_box((x, y - 0.018, tab_z + 0.002),
                            (0.008, 0.010, 0.003))

    # Perimeter L-angle: two thin legs with a small folded return at the edge.
    angle_w = 0.024
    angle_h = 0.024
    angle_profile = [
        (-angle_w/2, 0.0), (angle_w/2, 0.0),
        (angle_w/2, metal), (-angle_w/2 + metal, metal),
        (-angle_w/2 + metal, angle_h),
        (-angle_w/2 + metal + 0.003, angle_h),
        (-angle_w/2 + metal + 0.003, angle_h - metal),
        (-angle_w/2, angle_h - metal)
    ]
    for x in (start_x, end_x):
        builder.add_extruded_profile('Y', start_y, end_y, x, z_base,
                                     angle_profile)
    for y in (start_y, end_y):
        builder.add_extruded_profile('X', start_x, end_x, y, z_base,
                                     angle_profile)

    return builder.to_object(FRAME_OBJECT, material, collection)



def import_model_file(filepath, context):
    """Import a user model from .blend, .fbx, .obj or .stl and return imported mesh objects."""
    ext = os.path.splitext(filepath)[1].lower()
    before = set(bpy.data.objects)
    if ext == ".blend":
        with bpy.data.libraries.load(filepath, link=False) as (data_from, data_to):
            data_to.objects = list(data_from.objects)
        for obj in data_to.objects:
            if obj:
                context.scene.collection.objects.link(obj)
    elif ext == ".fbx":
        bpy.ops.import_scene.fbx(filepath=filepath)
    elif ext == ".obj":
        if hasattr(bpy.ops.wm, "obj_import"):
            bpy.ops.wm.obj_import(filepath=filepath)
        else:
            bpy.ops.import_scene.obj(filepath=filepath)
    elif ext == ".stl":
        if hasattr(bpy.ops.wm, "stl_import"):
            bpy.ops.wm.stl_import(filepath=filepath)
        else:
            bpy.ops.import_mesh.stl(filepath=filepath)
    else:
        raise RuntimeError("Supported model formats: .blend, .fbx, .obj, .stl")
    imported = [obj for obj in bpy.data.objects if obj not in before and obj.type == 'MESH']
    if not imported:
        raise RuntimeError("The selected file did not contain an importable Mesh object.")
    if len(imported) > 1:
        bpy.ops.object.select_all(action='DESELECT')
        for obj in imported:
            obj.select_set(True)
        context.view_layer.objects.active = imported[0]
        bpy.ops.object.join()
        imported = [context.view_layer.objects.active]
    return imported[0]


def create_fluorescent_light_material(name="CG_Fluorescent_Emission"):
    """Emission surface placed beneath the glass diffuser."""
    mat = bpy.data.materials.get(name)
    if mat is None:
        mat = bpy.data.materials.new(name)
    mat.use_nodes = True
    mat.diffuse_color = (0.78, 0.88, 1.0, 1.0)
    nodes = mat.node_tree.nodes
    links = mat.node_tree.links
    nodes.clear()
    output = nodes.new("ShaderNodeOutputMaterial")
    output.location = (320, 40)
    emission = nodes.new("ShaderNodeEmission")
    emission.location = (40, 40)
    emission.inputs["Color"].default_value = (0.78, 0.88, 1.0, 1.0)
    emission.inputs["Strength"].default_value = 5.0
    links.new(emission.outputs["Emission"], output.inputs["Surface"])
    return mat


def create_fluorescent_diffuser_material(name="CG_Fluorescent_Glass_Diffuser"):
    """Cool, lightly tinted glass diffuser over the emissive light surface."""
    mat = bpy.data.materials.get(name)
    if mat is None:
        mat = bpy.data.materials.new(name)
    mat.use_nodes = True
    mat.diffuse_color = (0.78, 0.88, 1.0, 0.32)
    nodes = mat.node_tree.nodes
    links = mat.node_tree.links
    nodes.clear()
    output = nodes.new("ShaderNodeOutputMaterial")
    output.location = (320, 40)
    glass = nodes.new("ShaderNodeBsdfGlass")
    glass.location = (40, 40)
    glass.inputs["Color"].default_value = (0.78, 0.88, 1.0, 1.0)
    glass.inputs["Roughness"].default_value = 0.18
    glass.inputs["IOR"].default_value = 1.45
    links.new(glass.outputs["BSDF"], output.inputs["Surface"])
    return mat


def generate_ceiling(context, settings):
    if context.mode != 'OBJECT':
        raise RuntimeError("Switch to Object Mode before generating or updating the ceiling.")

    scene = context.scene
    existing_root = bpy.data.collections.get(ROOT_COLLECTION)
    if existing_root:
        generated_objects = set(existing_root.all_objects)
        for source in (settings.lamp_asset,):
            if source and source in generated_objects:
                raise RuntimeError("Custom source models must stay outside the generated Ceiling_Generator collection.")
    root, frame_col, panels_col, assets_col = create_or_clear_root(scene)

    panel_x = 0.75 if settings.panel_type == 'P75' else 1.30
    panel_y = 0.75
    size_x, size_y = settings.size_x, settings.size_y
    nx = max(1, math.ceil(size_x / panel_x))
    ny = max(1, math.ceil(size_y / panel_y))
    total = nx * ny
    start_x = -(nx * panel_x) / 2
    start_y = -(ny * panel_y) / 2

    panel_mat = create_fine_fissured_material(
        "CG_Panel_Fine_Fissured", (0.76, 0.76, 0.73), seed=settings.seed)
    rail_mat = create_procedural_frame_material(settings.environment_preset, settings.seed)
    light_mat = create_fluorescent_light_material()
    diffuser_mat = create_fluorescent_diffuser_material()

    cells = [(ix, iy) for ix in range(nx) for iy in range(ny)]
    rng = random.Random(settings.seed)
    rng.shuffle(cells)

    counts = [settings.missing_count, settings.displaced_count,
              settings.tilted_count, settings.lamp_count,
              settings.dirty_count]
    remaining = len(cells)
    effective = []
    for count in counts:
        use_count = min(count, remaining)
        effective.append(use_count)
        remaining -= use_count
    cursor = 0
    missing_cells = set(cells[cursor:cursor + effective[0]]); cursor += effective[0]
    displaced_cells = set(cells[cursor:cursor + effective[1]]); cursor += effective[1]
    tilted_cells = set(cells[cursor:cursor + effective[2]]); cursor += effective[2]
    lamp_cells = set(cells[cursor:cursor + effective[3]]); cursor += effective[3]
    dirty_cells = set(cells[cursor:cursor + effective[4]])

    base_color = tuple(panel_mat.diffuse_color[:3])
    variant_mats = [panel_mat]
    if settings.variation_mode == 'HYBRID':
        variant_mats.extend(make_panel_variant(base_color, i) for i in range(1, 5))
    dirty_mat = None
    if dirty_cells:
        dirty_mat = make_panel_variant(base_color, 1, dirty=True,
                                       panel_x=panel_x, panel_y=panel_y)

    # Panels: 20 mm thickness, selectable edge profile and hybrid material variation.
    for ix in range(nx):
        for iy in range(ny):
            cell = (ix, iy)
            x = start_x + (ix + 0.5) * panel_x
            y = start_y + (iy + 0.5) * panel_y
            if cell in missing_cells or cell in lamp_cells:
                continue
            location = (x, y, -0.010)
            rotation = (0.0, 0.0, 0.0)
            if cell in displaced_cells:
                # Dropped tiles should remain close to the suspended grid.
                # A modest offset lets them look loose without floating far
                # below the ceiling assembly.
                location = (x + rng.uniform(-0.045, 0.045),
                            y + rng.uniform(-0.045, 0.045),
                            -rng.uniform(0.035, 0.065))
                rotation = (math.radians(rng.uniform(-8, 8)),
                            math.radians(rng.uniform(-8, 8)),
                            math.radians(rng.uniform(-5, 5)))
            elif cell in tilted_cells:
                # Tilted panels hang just beneath the frame rather than
                # being dropped a full 12-30 cm below it.
                location = (x + rng.uniform(-0.015, 0.015),
                            y + rng.uniform(-0.015, 0.015),
                            -rng.uniform(0.045, 0.080))
                rotation = (math.radians(rng.uniform(12, 24)),
                            math.radians(rng.uniform(12, 24)),
                            math.radians(rng.uniform(-5, 5)))

            # Ordinary panels stay at one consistent Z level. Random height
            # variation was removed because it made the T-grid appear crooked.
            # Deliberately displaced/tilted panels remain controlled by their
            # separate user-facing counts above.

            inset = 0.0
            panel_obj = make_cube("Ceiling_Panel_Part", location,
                (panel_x - 0.012 - inset, panel_y - 0.012 - inset, settings.panel_thickness),
                panel_mat, panels_col, rotation)
            add_panel_bevel(panel_obj, settings.panel_bevel)
            if cell in dirty_cells:
                assign_material(panel_obj, dirty_mat)
            elif settings.variation_mode == 'HYBRID':
                assign_material(panel_obj, rng.choice(variant_mats))

    # Detailed high-poly T-grid frame, wall angles and suspension wires.
    create_detailed_t_grid(context, frame_col, rail_mat, nx, ny,
                           panel_x, panel_y, start_x, start_y, settings)

    # Custom fixture assets replace placeholder primitives when assigned.
    for ix, iy in lamp_cells:
        x = start_x + (ix + 0.5) * panel_x
        y = start_y + (iy + 0.5) * panel_y
        if settings.lamp_asset:
            duplicate_asset(settings.lamp_asset, "Custom_Fluorescent_Light",
                            (x, y, 0.002), panel_x - 0.045, panel_y - 0.045,
                            0.08, assets_col)
        else:
            fixture_x = panel_x - 0.045
            fixture_y = panel_y - 0.045
            # Emissive core sits just below a separate glass diffuser.
            make_cube("Fluorescent_Emission", (x, y, 0.010),
                      (fixture_x, fixture_y, 0.012),
                      light_mat, panels_col)
            make_cube("Fluorescent_Glass_Diffuser", (x, y, 0.020),
                      (fixture_x, fixture_y, 0.008),
                      diffuser_mat, panels_col)

    frame_obj = join_collection_meshes(context, frame_col, FRAME_OBJECT)
    panels_obj = join_collection_meshes(context, panels_col, PANELS_OBJECT)
    if frame_obj:
        frame_obj["ceiling_generator_part"] = "frame"
        bevel = frame_obj.modifiers.new("Micro edge bevels", 'BEVEL')
        bevel.width = 0.00035
        bevel.segments = 2
        bevel.limit_method = 'ANGLE'
    if panels_obj:
        panels_obj["ceiling_generator_part"] = "panels"

    bpy.ops.object.select_all(action='DESELECT')
    for obj in (frame_obj, panels_obj):
        if obj:
            obj.select_set(True)
    context.view_layer.objects.active = panels_obj or frame_obj

    return nx, ny, total, len(lamp_cells)


class CEILINGGENERATOR_OT_import_asset(bpy.types.Operator):
    bl_idname = "ceiling_generator.import_asset"
    bl_label = "Load Model From Device"
    bl_description = "Choose a model file from your computer and use it as a ceiling asset"
    filepath: StringProperty(subtype='FILE_PATH')
    filter_glob: StringProperty(default="*.blend;*.fbx;*.obj;*.stl", options={'HIDDEN'})
    asset_type: EnumProperty(items=[('LAMP', "Light", "")], default='LAMP')

    def invoke(self, context, event):
        context.window_manager.fileselect_add(self)
        return {'RUNNING_MODAL'}

    def execute(self, context):
        s = context.scene.ceiling_generator_settings
        try:
            obj = import_model_file(self.filepath, context)
            obj.name = "CG_Source_" + self.asset_type.title()
            target = 'lamp_asset'
            setattr(s, target, obj)
            self.report({'INFO'}, "Loaded model: " + obj.name)
            return {'FINISHED'}
        except Exception as exc:
            self.report({'ERROR'}, str(exc))
            return {'CANCELLED'}


class CEILINGGENERATOR_OT_apply_preset(bpy.types.Operator):
    bl_idname = "ceiling_generator.apply_preset"
    bl_label = "Apply Ceiling Preset"
    bl_description = "Apply panel condition, lighting count and matching procedural frame finish"

    def execute(self, context):
        s = context.scene.ceiling_generator_settings
        # Preset damage is calculated from the actual ceiling cell count.
        # Fixed small counts made Abandoned Office almost invisible on larger ceilings.
        panel_x = 0.75 if s.panel_type == 'P75' else 1.30
        panel_y = 0.75
        nx = max(1, math.ceil(s.size_x / panel_x))
        ny = max(1, math.ceil(s.size_y / panel_y))
        total = nx * ny

        def cells_for(ratio, minimum=0):
            return min(total, max(minimum, int(round(total * ratio))))

        presets = {
            'CLEAN': {
                "lamp_count": max(1, cells_for(0.025)),
                "missing_count": 0, "displaced_count": 0, "tilted_count": 0,
                "dirty_count": 0, "variation_mode": 'HYBRID',
            },
            'OLD': {
                "lamp_count": max(1, cells_for(0.02)),
                "missing_count": cells_for(0.015),
                "displaced_count": cells_for(0.025),
                "tilted_count": cells_for(0.015),
                "dirty_count": cells_for(0.12), "variation_mode": 'HYBRID',
            },
            'ABANDONED': {
                "lamp_count": max(1, cells_for(0.015)),
                "missing_count": cells_for(0.12, 1),
                "displaced_count": cells_for(0.10, 1),
                "tilted_count": cells_for(0.07, 1),
                "dirty_count": cells_for(0.30, 1), "variation_mode": 'HYBRID',
            },
        }

        for prop_name, value in presets[s.environment_preset].items():
            setattr(s, prop_name, value)

        self.report({'INFO'}, f"Applied preset: {s.environment_preset} ({nx} x {ny} cells)")
        return {'FINISHED'}


class CEILINGGENERATOR_OT_generate(bpy.types.Operator):
    bl_idname = "ceiling_generator.generate"
    bl_label = "Generate Ceiling"
    bl_description = "Generate the ceiling using the current settings and optional custom light model"
    bl_options = {'REGISTER', 'UNDO'}

    def execute(self, context):
        s = context.scene.ceiling_generator_settings
        try:
            nx, ny, total, lamps = generate_ceiling(context, s)
        except Exception as exc:
            self.report({'ERROR'}, str(exc))
            return {'CANCELLED'}
        self.report({'INFO'}, f"Generated ceiling: {nx} x {ny} cells. Lights: {lamps}.")
        return {'FINISHED'}



CUSTOM_PRESETS_KEY = "ceiling_generator_custom_presets"
CUSTOM_PRESET_FIELDS = (
    "panel_type", "size_x", "size_y", "lamp_count", "missing_count",
    "displaced_count", "tilted_count", "dirty_count", "panel_thickness",
    "panel_bevel", "variation_mode", "seed", "environment_preset",
    "profile_width", "profile_height", "metal_thickness",
)


def _custom_presets(scene):
    """Read custom presets stored inside the .blend scene datablock."""
    raw = scene.get(CUSTOM_PRESETS_KEY, "{}")
    try:
        data = json.loads(raw) if isinstance(raw, str) else {}
    except (TypeError, ValueError):
        return {}
    if not isinstance(data, dict):
        return {}
    # Ignore malformed entries rather than breaking the entire panel.
    return {
        str(name): preset
        for name, preset in data.items()
        if isinstance(name, str) and name.strip() and isinstance(preset, dict)
    }


def _store_custom_presets(scene, data):
    scene[CUSTOM_PRESETS_KEY] = json.dumps(
        data, ensure_ascii=False, sort_keys=True, separators=(",", ":")
    )


class CEILINGGENERATOR_OT_custom_preset_save(bpy.types.Operator):
    bl_idname = "ceiling_generator.custom_preset_save"
    bl_label = "Save Custom Ceiling Preset"
    bl_description = "Save the current ceiling settings in this Blender file"
    preset_name: StringProperty(name="Preset Name", default="My Ceiling Preset")

    def invoke(self, context, event):
        return context.window_manager.invoke_props_dialog(self, width=360)

    def execute(self, context):
        name = self.preset_name.strip()
        if not name:
            self.report({'ERROR'}, "Enter a name for the custom preset.")
            return {'CANCELLED'}

        scene = context.scene
        data = _custom_presets(scene)
        if name in data:
            self.report({'ERROR'}, f"A preset named '{name}' already exists. Delete it first or choose another name.")
            return {'CANCELLED'}

        settings = scene.ceiling_generator_settings
        preset = {key: getattr(settings, key) for key in CUSTOM_PRESET_FIELDS}
        # Object pointers cannot be serialized to JSON. Store the source
        # object's datablock name and resolve it again when the preset loads.
        preset["lamp_asset_name"] = settings.lamp_asset.name if settings.lamp_asset else ""
        data[name] = preset
        _store_custom_presets(scene, data)
        self.report({'INFO'}, f"Saved '{name}' in the current .blend file.")
        return {'FINISHED'}


class CEILINGGENERATOR_OT_custom_preset_load(bpy.types.Operator):
    bl_idname = "ceiling_generator.custom_preset_load"
    bl_label = "Load Custom Ceiling Preset"
    bl_description = "Load saved ceiling settings; press Generate Ceiling to rebuild"
    preset_name: StringProperty(name="Preset Name")

    def execute(self, context):
        scene = context.scene
        data = _custom_presets(scene)
        preset = data.get(self.preset_name)
        if not isinstance(preset, dict):
            self.report({'ERROR'}, "Custom preset not found or damaged.")
            return {'CANCELLED'}

        settings = scene.ceiling_generator_settings
        try:
            for key in CUSTOM_PRESET_FIELDS:
                if key in preset:
                    setattr(settings, key, preset[key])
        except (TypeError, ValueError, AttributeError) as exc:
            self.report({'ERROR'}, f"Preset contains an invalid setting: {exc}")
            return {'CANCELLED'}

        asset_name = preset.get("lamp_asset_name", "")
        if asset_name:
            asset = bpy.data.objects.get(asset_name)
            if asset and asset.type == 'MESH':
                settings.lamp_asset = asset
            else:
                settings.lamp_asset = None
                self.report({'WARNING'}, f"Preset loaded, but light model '{asset_name}' was not found.")
                return {'FINISHED'}
        else:
            settings.lamp_asset = None

        self.report({'INFO'}, f"Loaded '{self.preset_name}'. Press Generate Ceiling to rebuild.")
        return {'FINISHED'}


class CEILINGGENERATOR_OT_custom_preset_delete(bpy.types.Operator):
    bl_idname = "ceiling_generator.custom_preset_delete"
    bl_label = "Delete Custom Ceiling Preset"
    bl_description = "Delete this saved custom preset"
    preset_name: StringProperty(name="Preset Name")

    def execute(self, context):
        scene = context.scene
        data = _custom_presets(scene)
        if self.preset_name not in data:
            self.report({'ERROR'}, "Custom preset not found.")
            return {'CANCELLED'}

        del data[self.preset_name]
        _store_custom_presets(scene, data)
        self.report({'INFO'}, f"Deleted '{self.preset_name}'.")
        return {'FINISHED'}

class CEILINGGENERATOR_PT_panel(bpy.types.Panel):
    bl_label = "Ceiling Generator"
    bl_idname = "CEILINGGENERATOR_PT_panel"
    bl_space_type = 'VIEW_3D'
    bl_region_type = 'UI'
    bl_category = "Create"

    def draw(self, context):
        layout = self.layout
        s = context.scene.ceiling_generator_settings

        generate_box = layout.box()
        generate_box.operator("ceiling_generator.generate", text="Generate Ceiling", icon='FILE_REFRESH')
        generate_box.label(text="Parameter changes do not rebuild automatically.", icon='INFO')

        box = layout.box()
        box.label(text="Environment Preset", icon='PRESET')
        box.prop(s, "environment_preset", text="Preset")
        box.operator("ceiling_generator.apply_preset", text="Apply Preset", icon='CHECKMARK')
        custom = _custom_presets(context.scene)
        box.separator()
        box.label(text="Custom Ceiling Presets", icon='PRESET')
        box.operator("ceiling_generator.custom_preset_save", text="Save Current Settings", icon='ADD')
        if custom:
            box.label(text=f"Saved in this .blend file: {len(custom)}")
            for preset_name in sorted(custom, key=str.casefold):
                row = box.row(align=True)
                op = row.operator("ceiling_generator.custom_preset_load", text=preset_name, icon='IMPORT')
                op.preset_name = preset_name
                op = row.operator("ceiling_generator.custom_preset_delete", text="", icon='TRASH')
                op.preset_name = preset_name
        else:
            box.label(text="No custom presets saved yet.", icon='INFO')

        box = layout.box()
        box.label(text="Panel Settings", icon='MESH_GRID')
        box.prop(s, "panel_type", text="Panel Size")
        box.prop(s, "size_x", text="Size X (m)")
        box.prop(s, "size_y", text="Size Y (m)")
        box.separator()
        box.label(text="Panel Geometry")
        box.prop(s, "panel_thickness", text="Thickness (m)")
        box.prop(s, "panel_bevel", text="Edge Bevel (m)")
        box.label(text="Fine Fissured surface with hybrid variation", icon='TEXTURE')

        box = layout.box()
        box.label(text="Lighting", icon='LIGHT')
        box.prop(s, "lamp_count", text="Fluorescent Lights")

        box = layout.box()
        box.label(text="Panel Condition", icon='MODIFIER')
        box.prop(s, "missing_count", text="Missing Panels")
        box.prop(s, "displaced_count", text="Displaced Panels")
        box.prop(s, "tilted_count", text="Tilted Panels")
        box.prop(s, "dirty_count", text="Dirty Panels")
        box.prop(s, "variation_mode", text="Material Variation")
        box.prop(s, "seed", text="Seed")

        box = layout.box()
        box.label(text="Custom Assets", icon='ASSET_MANAGER')
        box.label(text="Assign source Mesh Objects from the scene:")
        box.prop(s, "lamp_asset", text="Light Model")
        op = box.operator("ceiling_generator.import_asset", text="Load Light From Device", icon='FILE_FOLDER')
        op.asset_type = 'LAMP'
        box.label(text="Supported: .blend, .fbx, .obj, .stl", icon='INFO')

        box = layout.box()
        box.label(text="Reference T-Grid Frame", icon='MOD_BUILD')
        box.prop(s, "profile_width", text="Flange Width (m)")
        box.prop(s, "profile_height", text="Profile Height (m)")
        box.prop(s, "metal_thickness", text="Sheet Thickness (m)")
        box.label(text="Formed web slots and folded top cap are generated automatically.", icon='INFO')
        box.label(text="Angular recessed rail-shaped underside.", icon='INFO')



class CEILINGGENERATOR_PG_settings(bpy.types.PropertyGroup):
    environment_preset: EnumProperty(name="Environment Preset",
        items=[
            ('CLEAN', "Clean Office", "Clean, maintained office ceiling"),
            ('OLD', "Old Office", "Aged office with moderate dirt and wear"),
            ('ABANDONED', "Abandoned Office", "Heavily neglected ceiling with missing, displaced and dirty panels"),
        ],
        default='CLEAN')

    panel_type: EnumProperty(name="Panel Type",
        items=[('P75', "75 x 75 cm", "Square panels"), ('P130', "130 x 75 cm", "Rectangular panels")],
        default='P75')
    size_x: FloatProperty(name="Size X", default=10.0, min=0.75, max=100.0, unit='LENGTH')
    size_y: FloatProperty(name="Size Y", default=10.0, min=0.75, max=100.0, unit='LENGTH')
    lamp_count: IntProperty(name="Fluorescent Lights", default=6, min=0, max=1000)
    missing_count: IntProperty(name="Missing Panels", default=0, min=0, max=1000)
    displaced_count: IntProperty(name="Displaced Panels", default=0, min=0, max=1000)
    tilted_count: IntProperty(name="Tilted Panels", default=0, min=0, max=1000)
    dirty_count: IntProperty(name="Dirty Panels", default=0, min=0, max=1000)
    panel_thickness: FloatProperty(name="Panel Thickness", default=0.020, min=0.008, max=0.05, subtype='DISTANCE')
    panel_bevel: FloatProperty(name="Panel Bevel", default=0.0008, min=0.0, max=0.004, subtype='DISTANCE')
    variation_mode: EnumProperty(name="Material Variation",
        items=[('HYBRID', "Hybrid", "Shared variants with deterministic per-panel variation"), ('NONE', "None", "Uniform material")],
        default='HYBRID')
    seed: IntProperty(name="Seed", default=1, min=0, max=999999)
    profile_width: FloatProperty(name="Profile Flange Width", default=0.024, min=0.012, max=0.06, subtype='DISTANCE')
    profile_height: FloatProperty(name="Profile Height", default=0.038, min=0.015, max=0.10, subtype='DISTANCE')
    metal_thickness: FloatProperty(name="Metal Thickness", default=0.0008, min=0.0005, max=0.004, subtype='DISTANCE')
    lamp_asset: PointerProperty(name="Light Model", type=bpy.types.Object,
        poll=lambda self, obj: obj.type == 'MESH')


CLASSES = (CEILINGGENERATOR_PG_settings, CEILINGGENERATOR_OT_import_asset, CEILINGGENERATOR_OT_apply_preset, CEILINGGENERATOR_OT_custom_preset_save, CEILINGGENERATOR_OT_custom_preset_load, CEILINGGENERATOR_OT_custom_preset_delete, CEILINGGENERATOR_OT_generate, CEILINGGENERATOR_PT_panel)


def register():
    for cls in CLASSES:
        bpy.utils.register_class(cls)
    bpy.types.Scene.ceiling_generator_settings = PointerProperty(type=CEILINGGENERATOR_PG_settings)


def unregister():
    if hasattr(bpy.types.Scene, "ceiling_generator_settings"):
        del bpy.types.Scene.ceiling_generator_settings
    for cls in reversed(CLASSES):
        bpy.utils.unregister_class(cls)


if __name__ == "__main__":
    register()
