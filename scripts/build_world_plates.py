"""Render Cycles stills for the six atelier worlds.

Offline. Uses the local CC0 studio HDRI and procedural materials.
These are path-traced 3D stills, not photographs.

Run one probe:
  blender --background --python scripts/build_world_plates.py -- --world gold_hall --aspect landscape --samples 48

Run the set:
  blender --background --python scripts/build_world_plates.py -- --samples 96
"""
from __future__ import annotations

import math
import sys
from pathlib import Path

import bpy
from mathutils import Vector

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "public" / "visual" / "worlds"
HDRI = ROOT / "public" / "cinema" / "pbr" / "hdri" / "studio_small_09_2k.hdr"

WORLDS = (
    "gold_hall",
    "ice_field",
    "ember_room",
    "matcha_court",
    "porcelain_hall",
    "sage_court",
)


def argv_after_dash() -> list[str]:
    if "--" not in sys.argv:
        return []
    return sys.argv[sys.argv.index("--") + 1 :]


def parse_args(argv: list[str]) -> dict:
    world = None
    aspect = None
    samples = 96
    i = 0
    while i < len(argv):
        if argv[i] == "--world" and i + 1 < len(argv):
            world = argv[i + 1]
            i += 2
            continue
        if argv[i] == "--aspect" and i + 1 < len(argv):
            aspect = argv[i + 1]
            i += 2
            continue
        if argv[i] == "--samples" and i + 1 < len(argv):
            samples = int(argv[i + 1])
            i += 2
            continue
        raise SystemExit(f"unknown argument: {argv[i]}")
    if world is not None and world not in WORLDS:
        raise SystemExit(f"unknown world: {world}")
    if aspect is not None and aspect not in {"landscape", "portrait"}:
        raise SystemExit(f"unknown aspect: {aspect}")
    if samples < 8 or samples > 512:
        raise SystemExit("samples must be 8..512")
    return {"world": world, "aspect": aspect, "samples": samples}


def reset() -> None:
    bpy.ops.wm.read_factory_settings(use_empty=True)


def principled(
    name: str,
    color: tuple[float, float, float],
    *,
    metallic: float = 0.0,
    roughness: float = 0.4,
    transmission: float = 0.0,
    emission: tuple[float, float, float] | None = None,
    emission_strength: float = 0.0,
    coat: float = 0.0,
    ior: float = 1.45,
    subsurface: float = 0.0,
) -> bpy.types.Material:
    mat = bpy.data.materials.new(name)
    mat.use_nodes = True
    bsdf = mat.node_tree.nodes.get("Principled BSDF")
    bsdf.inputs["Base Color"].default_value = (*color, 1.0)
    bsdf.inputs["Metallic"].default_value = metallic
    bsdf.inputs["Roughness"].default_value = roughness
    if "Transmission Weight" in bsdf.inputs:
        bsdf.inputs["Transmission Weight"].default_value = transmission
    elif "Transmission" in bsdf.inputs:
        bsdf.inputs["Transmission"].default_value = transmission
    bsdf.inputs["IOR"].default_value = ior
    if "Coat Weight" in bsdf.inputs:
        bsdf.inputs["Coat Weight"].default_value = coat
    elif "Clearcoat" in bsdf.inputs:
        bsdf.inputs["Clearcoat"].default_value = coat
    if subsurface and "Subsurface Weight" in bsdf.inputs:
        bsdf.inputs["Subsurface Weight"].default_value = subsurface
        if "Subsurface Radius" in bsdf.inputs:
            bsdf.inputs["Subsurface Radius"].default_value = (0.8, 0.4, 0.3)
    if emission is not None:
        bsdf.inputs["Emission Color"].default_value = (*emission, 1.0)
        bsdf.inputs["Emission Strength"].default_value = emission_strength
    return mat


def textured(
    name: str,
    color: tuple[float, float, float],
    *,
    scale: float,
    roughness: float,
    bump: float,
    metallic: float = 0.0,
    coat: float = 0.0,
) -> bpy.types.Material:
    mat = principled(name, color, metallic=metallic, roughness=roughness, coat=coat)
    nt = mat.node_tree
    bsdf = nt.nodes["Principled BSDF"]
    noise = nt.nodes.new("ShaderNodeTexNoise")
    noise.inputs["Scale"].default_value = scale
    noise.inputs["Detail"].default_value = 8.0
    noise.inputs["Roughness"].default_value = 0.55
    ramp = nt.nodes.new("ShaderNodeValToRGB")
    ramp.color_ramp.elements[0].position = 0.32
    ramp.color_ramp.elements[0].color = (color[0] * 0.72, color[1] * 0.72, color[2] * 0.72, 1.0)
    ramp.color_ramp.elements[1].position = 0.72
    ramp.color_ramp.elements[1].color = (
        min(1.0, color[0] * 1.18),
        min(1.0, color[1] * 1.18),
        min(1.0, color[2] * 1.18),
        1.0,
    )
    bump_node = nt.nodes.new("ShaderNodeBump")
    bump_node.inputs["Strength"].default_value = bump
    bump_node.inputs["Distance"].default_value = 0.04
    nt.links.new(noise.outputs["Fac"], ramp.inputs["Fac"])
    nt.links.new(ramp.outputs["Color"], bsdf.inputs["Base Color"])
    nt.links.new(noise.outputs["Fac"], bump_node.inputs["Height"])
    nt.links.new(bump_node.outputs["Normal"], bsdf.inputs["Normal"])
    rough = nt.nodes.new("ShaderNodeMapRange")
    rough.inputs["From Min"].default_value = 0.0
    rough.inputs["From Max"].default_value = 1.0
    rough.inputs["To Min"].default_value = max(0.04, roughness - 0.12)
    rough.inputs["To Max"].default_value = min(1.0, roughness + 0.16)
    nt.links.new(noise.outputs["Fac"], rough.inputs["Value"])
    nt.links.new(rough.outputs["Result"], bsdf.inputs["Roughness"])
    return mat


def link(obj: bpy.types.Object, mat: bpy.types.Material) -> bpy.types.Object:
    obj.data.materials.append(mat)
    return obj


def bevel(obj: bpy.types.Object, width: float = 0.012, segments: int = 3) -> None:
    mod = obj.modifiers.new("Bevel", "BEVEL")
    mod.width = width
    mod.segments = segments
    mod.limit_method = "ANGLE"
    bpy.context.view_layer.objects.active = obj
    obj.select_set(True)
    bpy.ops.object.shade_smooth()
    obj.select_set(False)


def box(
    name: str,
    mat: bpy.types.Material,
    size: tuple[float, float, float],
    loc: tuple[float, float, float],
    rot: tuple[float, float, float] = (0.0, 0.0, 0.0),
    bevel_w: float = 0.01,
) -> bpy.types.Object:
    bpy.ops.mesh.primitive_cube_add(size=1.0, location=loc, rotation=rot)
    obj = bpy.context.active_object
    obj.name = name
    obj.scale = size
    bpy.ops.object.transform_apply(location=False, rotation=False, scale=True)
    link(obj, mat)
    if bevel_w > 0:
        bevel(obj, bevel_w)
    return obj


def cyl(
    name: str,
    mat: bpy.types.Material,
    radius: float,
    depth: float,
    loc: tuple[float, float, float],
    verts: int = 48,
    rot: tuple[float, float, float] = (0.0, 0.0, 0.0),
) -> bpy.types.Object:
    bpy.ops.mesh.primitive_cylinder_add(
        vertices=verts, radius=radius, depth=depth, location=loc, rotation=rot
    )
    obj = bpy.context.active_object
    obj.name = name
    link(obj, mat)
    bevel(obj, 0.008, 2)
    return obj


def sphere(
    name: str,
    mat: bpy.types.Material,
    radius: float,
    loc: tuple[float, float, float],
    seg: int = 32,
) -> bpy.types.Object:
    bpy.ops.mesh.primitive_uv_sphere_add(segments=seg, ring_count=seg // 2, radius=radius, location=loc)
    obj = bpy.context.active_object
    obj.name = name
    link(obj, mat)
    bpy.ops.object.shade_smooth()
    return obj


def area_light(
    name: str,
    loc: tuple[float, float, float],
    size: float,
    energy: float,
    color: tuple[float, float, float],
    rot: tuple[float, float, float],
) -> bpy.types.Object:
    data = bpy.data.lights.new(name, "AREA")
    data.energy = energy
    data.size = size
    data.color = color
    obj = bpy.data.objects.new(name, data)
    obj.location = loc
    obj.rotation_euler = rot
    bpy.context.collection.objects.link(obj)
    return obj


def look_at(cam: bpy.types.Object, target: tuple[float, float, float]) -> None:
    direction = Vector(target) - cam.location
    cam.rotation_euler = direction.to_track_quat("-Z", "Y").to_euler()


def setup_camera(loc: tuple[float, float, float], target: tuple[float, float, float], lens: float) -> None:
    data = bpy.data.cameras.new("Cam")
    data.lens = lens
    data.sensor_width = 36.0
    data.dof.use_dof = True
    data.dof.aperture_fstop = 8.0
    data.dof.focus_distance = (Vector(target) - Vector(loc)).length
    cam = bpy.data.objects.new("Cam", data)
    cam.location = loc
    bpy.context.collection.objects.link(cam)
    look_at(cam, target)
    bpy.context.scene.camera = cam


def setup_world_hdri(strength: float, rotation_z: float = 0.4) -> None:
    if not HDRI.is_file():
        raise SystemExit(f"missing HDRI: {HDRI}")
    world = bpy.data.worlds.new("World")
    bpy.context.scene.world = world
    world.use_nodes = True
    nt = world.node_tree
    nt.nodes.clear()
    tex = nt.nodes.new("ShaderNodeTexEnvironment")
    tex.image = bpy.data.images.load(str(HDRI))
    mapping = nt.nodes.new("ShaderNodeMapping")
    mapping.inputs["Rotation"].default_value[2] = rotation_z
    coord = nt.nodes.new("ShaderNodeTexCoord")
    bg = nt.nodes.new("ShaderNodeBackground")
    bg.inputs["Strength"].default_value = strength
    out = nt.nodes.new("ShaderNodeOutputWorld")
    nt.links.new(coord.outputs["Generated"], mapping.inputs["Vector"])
    nt.links.new(mapping.outputs["Vector"], tex.inputs["Vector"])
    nt.links.new(tex.outputs["Color"], bg.inputs["Color"])
    nt.links.new(bg.outputs["Background"], out.inputs["Surface"])


def setup_world_sky(elevation: float, rotation: float, strength: float, dust: float) -> None:
    world = bpy.data.worlds.new("World")
    bpy.context.scene.world = world
    world.use_nodes = True
    nt = world.node_tree
    nt.nodes.clear()
    sky = nt.nodes.new("ShaderNodeTexSky")
    sky_types = {item.identifier for item in sky.bl_rna.properties["sky_type"].enum_items}
    if "MULTIPLE_SCATTERING" in sky_types:
        sky.sky_type = "MULTIPLE_SCATTERING"
    elif "NISHITA" in sky_types:
        sky.sky_type = "NISHITA"
    if hasattr(sky, "sun_elevation"):
        sky.sun_elevation = elevation
    if hasattr(sky, "sun_rotation"):
        sky.sun_rotation = rotation
    if hasattr(sky, "dust_density"):
        sky.dust_density = dust
    bg = nt.nodes.new("ShaderNodeBackground")
    bg.inputs["Strength"].default_value = strength
    out = nt.nodes.new("ShaderNodeOutputWorld")
    nt.links.new(sky.outputs["Color"], bg.inputs["Color"])
    nt.links.new(bg.outputs["Background"], out.inputs["Surface"])


def cut_opening(wall: bpy.types.Object, cutter: bpy.types.Object) -> None:
    mod = wall.modifiers.new("Opening", "BOOLEAN")
    mod.operation = "DIFFERENCE"
    mod.object = cutter
    bpy.context.view_layer.objects.active = wall
    wall.select_set(True)
    bpy.ops.object.modifier_apply(modifier=mod.name)
    wall.select_set(False)
    bpy.data.objects.remove(cutter, do_unlink=True)


def displace_grid(name: str, mat: bpy.types.Material, size: float, subdiv: int, amp: float, freq: float) -> bpy.types.Object:
    bpy.ops.mesh.primitive_grid_add(x_subdivisions=subdiv, y_subdivisions=subdiv, size=size, location=(0.0, 0.0, 0.0))
    obj = bpy.context.active_object
    obj.name = name
    mesh = obj.data
    for vert in mesh.vertices:
        x, y = vert.co.x, vert.co.y
        h = (
            math.sin(x * freq) * math.cos(y * freq * 0.83)
            + 0.45 * math.sin(x * freq * 2.3 + 1.7) * math.cos(y * freq * 1.9)
            + 0.22 * math.sin(x * freq * 5.1) * math.sin(y * freq * 4.4)
        )
        # Raise the far ridge and keep the near field walkable.
        ridge = max(0.0, (y - size * 0.12) / (size * 0.38))
        vert.co.z = h * amp * (0.35 + ridge * 2.4)
    mesh.update()
    link(obj, mat)
    bpy.ops.object.shade_smooth()
    return obj


def build_gold_hall(portrait: bool) -> None:
    setup_world_hdri(0.32, 0.8)
    floor = textured("gold_floor", (0.045, 0.035, 0.028), scale=42.0, roughness=0.34, bump=0.06, coat=0.12)
    wall = textured("gold_wall", (0.18, 0.14, 0.09), scale=9.0, roughness=0.5, bump=0.1)
    stone = textured("gold_column", (0.34, 0.26, 0.16), scale=16.0, roughness=0.3, bump=0.14, coat=0.08)
    gold = principled("gold_metal", (0.78, 0.58, 0.24), metallic=1.0, roughness=0.22, coat=0.15)
    groove = principled("gold_groove", (0.03, 0.025, 0.02), roughness=0.45)
    glass = principled("gold_glass", (0.85, 0.78, 0.64), roughness=0.03, transmission=0.92, ior=1.45)
    outside = principled("gold_outside", (0.55, 0.38, 0.18), roughness=0.6, emission=(1.0, 0.72, 0.38), emission_strength=0.8)

    box("floor", floor, (18.0, 32.0, 0.12), (0.0, 6.0, -0.06), bevel_w=0.0)
    box("ceiling", wall, (18.0, 32.0, 0.2), (0.0, 6.0, 7.55), bevel_w=0.0)
    box("wall_l", wall, (0.3, 32.0, 7.5), (-8.6, 6.0, 3.7), bevel_w=0.0)
    box("wall_r", wall, (0.3, 32.0, 7.5), (8.6, 6.0, 3.7), bevel_w=0.0)
    far = box("wall_far", wall, (18.0, 0.3, 7.5), (0.0, 21.6, 3.7), bevel_w=0.0)
    cutter = box("window_cut", wall, (3.2, 0.8, 4.4), (0.0, 21.6, 3.35), bevel_w=0.0)
    cut_opening(far, cutter)
    box("base_l", gold, (0.08, 32.0, 0.16), (-8.4, 6.0, 0.12), bevel_w=0.004)
    box("base_r", gold, (0.08, 32.0, 0.16), (8.4, 6.0, 0.12), bevel_w=0.004)
    box("cornice_l", gold, (0.1, 32.0, 0.12), (-8.35, 6.0, 7.15), bevel_w=0.004)
    box("cornice_r", gold, (0.1, 32.0, 0.12), (8.35, 6.0, 7.15), bevel_w=0.004)

    for gx in range(-8, 9):
        box(f"grout_x_{gx}", groove, (0.018, 32.0, 0.004), (gx * 1.0, 6.0, 0.004), bevel_w=0.0)
    for gy in range(-8, 22):
        box(f"grout_y_{gy}", groove, (18.0, 0.018, 0.004), (0.0, float(gy), 0.004), bevel_w=0.0)

    box("frame_top", gold, (3.7, 0.1, 0.12), (0.0, 21.42, 5.62), bevel_w=0.006)
    box("frame_bot", gold, (3.7, 0.1, 0.12), (0.0, 21.42, 1.08), bevel_w=0.006)
    box("frame_l", gold, (0.12, 0.1, 4.66), (-1.79, 21.42, 3.35), bevel_w=0.006)
    box("frame_r", gold, (0.12, 0.1, 4.66), (1.79, 21.42, 3.35), bevel_w=0.006)
    box("window", glass, (3.15, 0.03, 4.35), (0.0, 21.34, 3.35), bevel_w=0.0)
    box("mullion", gold, (0.06, 0.06, 4.35), (0.0, 21.28, 3.35), bevel_w=0.002)
    box("transom", gold, (3.15, 0.06, 0.06), (0.0, 21.28, 3.35), bevel_w=0.002)
    box("outside", outside, (6.0, 0.08, 6.0), (0.0, 22.3, 3.3), bevel_w=0.0)
    box("outside_ground", principled("court", (0.12, 0.1, 0.07), roughness=0.7), (8.0, 4.0, 0.08), (0.0, 23.4, 0.4), bevel_w=0.0)

    for i, y in enumerate((-1.2, 2.6, 6.4, 10.2, 14.0, 17.8)):
        for side, x in (("l", -5.15), ("r", 5.15)):
            cyl(f"col_{side}_{i}", stone, 0.38, 6.35, (x, y, 3.25), verts=72)
            for flute in range(12):
                ang = flute * math.tau / 12.0
                fx = x + math.cos(ang) * 0.39
                fy = y + math.sin(ang) * 0.39
                cyl(f"flute_{side}_{i}_{flute}", stone, 0.022, 5.7, (fx, fy, 3.25), verts=10)
            cyl(f"base_{side}_{i}", gold, 0.5, 0.22, (x, y, 0.2), verts=48)
            cyl(f"cap_{side}_{i}", gold, 0.54, 0.24, (x, y, 6.52), verts=48)
            box(f"abacus_{side}_{i}", stone, (1.15, 1.15, 0.12), (x, y, 6.72), bevel_w=0.01)
        box(f"beam_{i}", stone, (10.6, 0.34, 0.28), (0.0, y, 7.05), bevel_w=0.01)

    for i, y in enumerate((0.6, 4.4, 8.2, 12.0, 15.8)):
        for side, x, yaw in (("l", -8.15, 90.0), ("r", 8.15, -90.0)):
            cyl(f"sconce_{side}_{i}", gold, 0.05, 0.28, (x, y, 3.15), verts=20)
            box(
                f"shade_{side}_{i}",
                principled(f"shade_mat_{side}_{i}", (0.9, 0.72, 0.4), roughness=0.4, emission=(1.0, 0.7, 0.35), emission_strength=1.1),
                (0.08, 0.16, 0.18),
                (x + (0.08 if side == "l" else -0.08), y, 3.28),
                bevel_w=0.004,
            )
            area_light(
                f"sconce_light_{side}_{i}",
                (x + (0.2 if side == "l" else -0.2), y, 3.25),
                0.28,
                70.0,
                (1.0, 0.74, 0.42),
                (0.0, math.radians(yaw), 0.0),
            )

    area_light("day", (0.0, 22.0, 3.4), 3.0, 180.0, (1.0, 0.82, 0.55), (math.radians(90), 0.0, 0.0))
    area_light("fill", (0.0, -5.5, 4.8), 7.0, 240.0, (0.78, 0.8, 0.9), (math.radians(62), 0.0, 0.0))
    area_light("ceiling_bounce", (0.0, 4.0, 7.2), 8.0, 80.0, (1.0, 0.9, 0.75), (math.radians(180), 0.0, 0.0))

    if portrait:
        setup_camera((0.35, -3.6, 1.48), (0.0, 9.0, 2.15), 26.0)
    else:
        setup_camera((0.55, -3.4, 1.5), (0.0, 9.2, 2.05), 32.0)


def build_ice_field(portrait: bool) -> None:
    setup_world_sky(math.radians(8.0), math.radians(140.0), 1.0, 0.4)
    snow = textured("snow", (0.78, 0.84, 0.9), scale=28.0, roughness=0.62, bump=0.22)
    ice = principled("ice", (0.55, 0.72, 0.82), roughness=0.08, transmission=0.55, ior=1.31, coat=0.4)
    rock = textured("rock", (0.18, 0.2, 0.23), scale=9.0, roughness=0.7, bump=0.28)
    displace_grid("snowfield", snow, 46.0, 160, 0.55, 0.22)
    box("far_rock", rock, (18.0, 4.0, 3.2), (-6.0, 16.0, 1.2), bevel_w=0.2)
    box("far_rock_b", rock, (10.0, 3.2, 2.2), (8.5, 14.5, 0.8), bevel_w=0.16)
    for i, (x, y, s) in enumerate(((-2.4, 2.2, 1.1), (1.8, 3.4, 0.8), (-0.6, 5.1, 1.4), (3.2, 1.4, 0.55))):
        block = box(f"ice_{i}", ice, (s, s * 0.7, s * 0.55), (x, y, s * 0.2), (0.2, 0.1, 0.4 * i), bevel_w=0.04)
        block.rotation_euler[2] = 0.5 * i
    sun = bpy.data.lights.new("sun", "SUN")
    sun.energy = 3.2
    sun.angle = math.radians(1.2)
    sun.color = (0.85, 0.92, 1.0)
    sun_obj = bpy.data.objects.new("sun", sun)
    sun_obj.rotation_euler = (math.radians(48), 0.0, math.radians(140))
    bpy.context.collection.objects.link(sun_obj)
    if portrait:
        setup_camera((0.4, -8.5, 1.7), (0.0, 6.0, 1.1), 26.0)
    else:
        setup_camera((0.6, -9.2, 1.85), (0.2, 5.5, 1.0), 30.0)


def build_ember_room(portrait: bool) -> None:
    setup_world_hdri(0.12, 1.4)
    wood = textured("ember_wood", (0.16, 0.08, 0.04), scale=14.0, roughness=0.38, bump=0.16)
    plaster = textured("ember_plaster", (0.12, 0.07, 0.05), scale=6.0, roughness=0.62, bump=0.08)
    leather = textured("ember_leather", (0.18, 0.06, 0.04), scale=22.0, roughness=0.42, bump=0.1)
    brass = principled("ember_brass", (0.55, 0.36, 0.16), metallic=1.0, roughness=0.28)
    ember = principled("ember_fire", (0.7, 0.22, 0.05), roughness=0.45, emission=(1.0, 0.32, 0.06), emission_strength=4.0)
    paper = principled("ember_paper", (0.72, 0.62, 0.46), roughness=0.55)

    box("floor", wood, (9.0, 11.0, 0.1), (0.0, 1.5, -0.05), bevel_w=0.0)
    box("ceiling", plaster, (9.0, 11.0, 0.12), (0.0, 1.5, 3.5), bevel_w=0.0)
    box("wall_back", plaster, (9.0, 0.16, 3.5), (0.0, 6.8, 1.75), bevel_w=0.0)
    box("wall_l", plaster, (0.16, 11.0, 3.5), (-4.4, 1.5, 1.75), bevel_w=0.0)
    box("wall_r", plaster, (0.16, 11.0, 3.5), (4.4, 1.5, 1.75), bevel_w=0.0)
    box("hearth", brass, (2.2, 0.7, 0.18), (0.0, 6.2, 0.12), bevel_w=0.01)
    box("firebox", ember, (1.4, 0.2, 0.9), (0.0, 6.45, 0.7), bevel_w=0.0)
    box("mantel", wood, (2.6, 0.28, 0.16), (0.0, 6.15, 1.35), bevel_w=0.008)
    box("desk", wood, (2.4, 1.1, 0.08), (-1.3, 2.2, 0.78), bevel_w=0.008)
    box("desk_leg_a", wood, (0.08, 0.08, 0.74), (-2.3, 1.8, 0.37), bevel_w=0.004)
    box("desk_leg_b", wood, (0.08, 0.08, 0.74), (-0.3, 1.8, 0.37), bevel_w=0.004)
    box("book", paper, (0.28, 0.2, 0.04), (-1.1, 2.15, 0.84), bevel_w=0.002)
    cyl("chair_seat", leather, 0.38, 0.12, (1.5, 1.4, 0.52), verts=40)
    cyl("chair_back", leather, 0.36, 0.7, (1.5, 1.05, 0.95), verts=40, rot=(math.radians(82), 0.0, 0.0))
    sphere("lamp", ember, 0.08, (-2.0, 2.3, 1.15), seg=20)
    area_light("fire", (0.0, 6.0, 0.7), 1.2, 260.0, (1.0, 0.42, 0.16), (math.radians(90), 0.0, 0.0))
    area_light("desk_lamp", (-2.0, 2.3, 1.2), 0.4, 35.0, (1.0, 0.7, 0.4), (math.radians(70), 0.0, 0.0))
    area_light("window", (3.8, 1.0, 2.2), 1.6, 80.0, (0.55, 0.62, 0.85), (0.0, math.radians(-80), 0.0))
    if portrait:
        setup_camera((0.3, -3.6, 1.45), (0.0, 3.2, 1.15), 28.0)
    else:
        setup_camera((0.8, -3.8, 1.48), (-0.2, 3.0, 1.1), 32.0)


def build_matcha_court(portrait: bool) -> None:
    setup_world_hdri(0.28, 2.1)
    tatami = textured("tatami", (0.45, 0.5, 0.28), scale=16.0, roughness=0.7, bump=0.14)
    wood = textured("matcha_wood", (0.22, 0.14, 0.08), scale=12.0, roughness=0.4, bump=0.12)
    paper = principled("shoji", (0.86, 0.84, 0.72), roughness=0.55, transmission=0.2)
    ceramic = principled("chawan", (0.18, 0.28, 0.16), roughness=0.28, coat=0.3)
    leaf = principled("leaf", (0.16, 0.32, 0.12), roughness=0.48, subsurface=0.15)

    box("floor", tatami, (8.5, 10.0, 0.08), (0.0, 1.2, -0.04), bevel_w=0.0)
    for i, x in enumerate((-2.8, -0.9, 0.9, 2.8)):
        box(f"seam_{i}", wood, (0.04, 10.0, 0.01), (x, 1.2, 0.01), bevel_w=0.0)
    box("ceiling", wood, (8.5, 10.0, 0.1), (0.0, 1.2, 3.15), bevel_w=0.0)
    box("shoji_l", paper, (0.06, 2.4, 2.3), (-4.1, 1.4, 1.3), bevel_w=0.0)
    box("shoji_r", paper, (0.06, 2.4, 2.3), (4.1, 1.4, 1.3), bevel_w=0.0)
    box("back", wood, (8.5, 0.12, 3.15), (0.0, 6.1, 1.55), bevel_w=0.0)
    box("tokonoma", paper, (1.6, 0.04, 1.8), (2.2, 6.0, 1.4), bevel_w=0.0)
    cyl("table", wood, 0.55, 0.08, (0.0, 1.6, 0.32), verts=48)
    cyl("bowl", ceramic, 0.09, 0.07, (0.08, 1.55, 0.4), verts=32)
    for i, (x, y) in enumerate(((-2.6, 4.4), (2.8, 4.6), (-3.1, 0.2))):
        cyl(f"pot_{i}", ceramic, 0.16, 0.22, (x, y, 0.14), verts=24)
        sphere(f"plant_{i}", leaf, 0.28, (x, y, 0.48), seg=20)
    area_light("shoji_l", (-3.6, 1.4, 1.5), 2.2, 220.0, (0.85, 0.95, 0.7), (0.0, math.radians(90), 0.0))
    area_light("shoji_r", (3.6, 1.4, 1.5), 2.2, 180.0, (0.8, 0.92, 0.68), (0.0, math.radians(-90), 0.0))
    area_light("top", (0.0, 1.0, 3.0), 3.0, 40.0, (1.0, 0.95, 0.85), (0.0, 0.0, 0.0))
    if portrait:
        setup_camera((0.2, -3.8, 1.35), (0.0, 2.4, 0.9), 28.0)
    else:
        setup_camera((1.1, -3.6, 1.38), (-0.2, 2.2, 0.85), 32.0)


def build_porcelain_hall(portrait: bool) -> None:
    setup_world_hdri(0.55, 0.2)
    marble = textured("marble", (0.82, 0.8, 0.76), scale=10.0, roughness=0.18, bump=0.05, coat=0.45)
    plaster = textured("porcelain_wall", (0.9, 0.88, 0.84), scale=5.0, roughness=0.55, bump=0.04)
    ink = principled("frame_ink", (0.08, 0.08, 0.09), roughness=0.35)
    panels = (
        (0.72, 0.22, 0.28),
        (0.18, 0.32, 0.62),
        (0.2, 0.48, 0.38),
    )
    box("floor", marble, (12.0, 16.0, 0.1), (0.0, 2.0, -0.05), bevel_w=0.0)
    box("ceiling", plaster, (12.0, 16.0, 0.12), (0.0, 2.0, 4.6), bevel_w=0.0)
    box("wall_back", plaster, (12.0, 0.16, 4.6), (0.0, 9.8, 2.3), bevel_w=0.0)
    box("wall_l", plaster, (0.16, 16.0, 4.6), (-5.9, 2.0, 2.3), bevel_w=0.0)
    box("wall_r", plaster, (0.16, 16.0, 4.6), (5.9, 2.0, 2.3), bevel_w=0.0)
    for i, color in enumerate(panels):
        x = -2.6 + i * 2.6
        canvas = principled(f"canvas_{i}", color, roughness=0.48)
        box(f"frame_{i}", ink, (1.7, 0.08, 2.2), (x, 9.65, 2.35), bevel_w=0.006)
        box(f"paint_{i}", canvas, (1.42, 0.03, 1.92), (x, 9.6, 2.35), bevel_w=0.0)
    box("plinth", marble, (1.1, 1.1, 0.7), (0.0, 4.2, 0.35), bevel_w=0.012)
    sphere("vase", principled("porcelain_vase", (0.92, 0.9, 0.86), roughness=0.12, coat=0.6), 0.28, (0.0, 4.2, 0.95), seg=48)
    area_light("gallery", (0.0, 4.0, 4.3), 5.0, 420.0, (1.0, 0.98, 0.94), (math.radians(180), 0.0, 0.0))
    area_light("window", (-5.4, 2.0, 2.6), 3.5, 260.0, (0.85, 0.9, 1.0), (0.0, math.radians(80), 0.0))
    if portrait:
        setup_camera((0.15, -4.6, 1.5), (0.0, 5.5, 1.6), 28.0)
    else:
        setup_camera((0.4, -5.0, 1.55), (0.0, 5.2, 1.55), 30.0)


def build_sage_court(portrait: bool) -> None:
    setup_world_hdri(0.4, 1.1)
    plaster = textured("sage_wall", (0.55, 0.6, 0.5), scale=5.5, roughness=0.58, bump=0.05)
    wood = textured("sage_wood", (0.28, 0.2, 0.12), scale=13.0, roughness=0.36, bump=0.12)
    linen = textured("sage_linen", (0.72, 0.7, 0.6), scale=20.0, roughness=0.7, bump=0.08)
    leaf = principled("sage_leaf", (0.18, 0.32, 0.16), roughness=0.5, subsurface=0.2)
    glass = principled("sage_glass", (0.7, 0.8, 0.78), roughness=0.04, transmission=0.85, ior=1.45)

    box("floor", wood, (9.0, 11.0, 0.1), (0.0, 1.4, -0.05), bevel_w=0.0)
    box("ceiling", plaster, (9.0, 11.0, 0.12), (0.0, 1.4, 3.3), bevel_w=0.0)
    box("wall_back", plaster, (9.0, 0.14, 3.3), (0.0, 6.7, 1.65), bevel_w=0.0)
    box("wall_l", plaster, (0.14, 11.0, 3.3), (-4.4, 1.4, 1.65), bevel_w=0.0)
    box("wall_r", plaster, (0.14, 11.0, 3.3), (4.4, 1.4, 1.65), bevel_w=0.0)
    box("window", glass, (2.4, 0.04, 1.8), (-1.6, 6.58, 1.9), bevel_w=0.0)
    box("sofa", linen, (2.2, 0.85, 0.42), (1.3, 2.0, 0.36), bevel_w=0.02)
    box("sofa_back", linen, (2.2, 0.18, 0.55), (1.3, 2.35, 0.78), bevel_w=0.02)
    box("table", wood, (1.1, 0.6, 0.06), (-1.4, 2.1, 0.42), bevel_w=0.006)
    cyl("pot", principled("sage_pot", (0.35, 0.28, 0.2), roughness=0.45), 0.18, 0.28, (-3.4, 5.4, 0.16), verts=28)
    sphere("plant", leaf, 0.42, (-3.4, 5.4, 0.7), seg=24)
    area_light("day", (-1.6, 6.2, 1.9), 2.2, 280.0, (0.9, 0.95, 0.85), (math.radians(90), 0.0, 0.0))
    area_light("bounce", (2.5, 0.5, 2.4), 2.0, 60.0, (1.0, 0.96, 0.9), (math.radians(40), 0.0, 0.0))
    if portrait:
        setup_camera((0.2, -3.7, 1.42), (0.0, 2.8, 1.05), 28.0)
    else:
        setup_camera((0.9, -3.9, 1.46), (-0.2, 2.6, 1.0), 32.0)


BUILDERS = {
    "gold_hall": build_gold_hall,
    "ice_field": build_ice_field,
    "ember_room": build_ember_room,
    "matcha_court": build_matcha_court,
    "porcelain_hall": build_porcelain_hall,
    "sage_court": build_sage_court,
}


def configure_render(samples: int, portrait: bool, exposure: float = 0.0) -> None:
    scene = bpy.context.scene
    scene.render.engine = "CYCLES"
    scene.cycles.device = "CPU"
    scene.cycles.samples = samples
    scene.cycles.use_denoising = True
    if hasattr(scene.cycles, "denoiser"):
        scene.cycles.denoiser = "OPENIMAGEDENOISE"
    scene.cycles.max_bounces = 8
    scene.cycles.transparent_max_bounces = 8
    scene.render.resolution_x = 1080 if portrait else 1920
    scene.render.resolution_y = 1920 if portrait else 1080
    scene.render.resolution_percentage = 100
    scene.render.image_settings.file_format = "PNG"
    scene.render.image_settings.color_mode = "RGB"
    scene.render.film_transparent = False
    scene.view_settings.view_transform = "AgX"
    scene.view_settings.look = "None"
    scene.view_settings.exposure = exposure
    scene.display_settings.display_device = "sRGB"


def render_one(world: str, aspect: str, samples: int) -> Path:
    reset()
    portrait = aspect == "portrait"
    BUILDERS[world](portrait)
    exposure = 0.35 if world in {"gold_hall", "ember_room"} else 0.0
    configure_render(samples, portrait, exposure)
    OUT.mkdir(parents=True, exist_ok=True)
    dest = OUT / f"{world}_{aspect}.png"
    bpy.context.scene.render.filepath = str(dest)
    bpy.ops.render.render(write_still=True)
    if not dest.is_file() or dest.stat().st_size < 40_000:
        raise SystemExit(f"render wrote no usable plate: {dest}")
    print(f"PLATE {dest} bytes={dest.stat().st_size}")
    return dest


def main() -> None:
    args = parse_args(argv_after_dash())
    worlds = (args["world"],) if args["world"] else WORLDS
    aspects = (args["aspect"],) if args["aspect"] else ("landscape", "portrait")
    for world in worlds:
        for aspect in aspects:
            render_one(world, aspect, args["samples"])


if __name__ == "__main__":
    main()
