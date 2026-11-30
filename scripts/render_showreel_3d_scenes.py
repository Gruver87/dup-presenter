"""Bespoke Blender 5.3 EEVEE 3D Sci-Fi Cinema Scene Generator for DUP Presenter Showreel (v2 — Cinematic Jewel & Fresnel).

Generates 4 deterministic, 100% procedural + real-VRM 1920x1080 30fps sci-fi clips:
  1. dp_01_inside_camera_world  — Camera diving INSIDE the 3D volumetric camera aperture & concave hologram amphitheater
  2. dp_02_volumetric_columns   — Towering convex faceted 3D crystal columns + sweeping concave holographic domes (360° orbit)
  3. dp_03_pipeline_reactor     — First-person spacecraft flythrough through the 6 glowing engine stages & concave tunnel ribs
  4. dp_04_vrm_hologram_stage   — Real VRM 0.x & VRM 1.0 humanoid characters (posed heroically) on a sci-fi stage (hero orbit)
"""

from __future__ import annotations

import argparse
import math
import sys
import time
from pathlib import Path

import bpy
from mathutils import Vector

ROOT = Path(r"C:\Users\vovun\Desktop\DUP_Projects\dup-presenter")
WORK_FRAMES = ROOT / "work" / "showreel_blender"
ACTORS_DIR = ROOT / "public" / "actors"


def _parse_args() -> argparse.Namespace:
    argv = sys.argv
    argv = argv[argv.index("--") + 1 :] if "--" in argv else []
    p = argparse.ArgumentParser()
    p.add_argument("--scene", required=True, choices=["dp_01", "dp_02", "dp_03", "dp_04"])
    p.add_argument("--mode", default="still", choices=["still", "render"])
    p.add_argument("--frames", type=int, default=180)
    p.add_argument("--samples", type=int, default=16)
    p.add_argument("--still-frame", type=int, default=45)
    p.add_argument("--res-scale", type=int, default=100)
    return p.parse_args(argv)


def _reset_scene(frames: int, samples: int, res_scale: int) -> bpy.types.Scene:
    bpy.ops.wm.read_factory_settings(use_empty=True)
    scene = bpy.context.scene
    for eng in ("BLENDER_EEVEE", "BLENDER_EEVEE_NEXT"):
        try:
            scene.render.engine = eng
            break
        except Exception:
            pass
    scene.render.resolution_x = 1920
    scene.render.resolution_y = 1080
    scene.render.resolution_percentage = res_scale
    scene.render.fps = 30
    scene.frame_start = 1
    scene.frame_end = frames
    scene.render.image_settings.file_format = "PNG"
    scene.render.image_settings.color_mode = "RGB"
    scene.render.image_settings.compression = 15

    if hasattr(scene, "eevee"):
        if hasattr(scene.eevee, "taa_render_samples"):
            scene.eevee.taa_render_samples = samples
        if hasattr(scene.eevee, "use_raytracing"):
            scene.eevee.use_raytracing = True

    try:
        scene.view_settings.view_transform = "AgX"
        scene.view_settings.look = "AgX - High Contrast"
    except Exception:
        try:
            scene.view_settings.view_transform = "AgX"
        except Exception:
            pass
    scene.view_settings.exposure = 0.0

    # Deep sapphire-black cosmic void
    world = bpy.data.worlds.new("CosmicVoid")
    scene.world = world
    world.use_nodes = True
    nt = world.node_tree
    nt.nodes.clear()
    bg = nt.nodes.new("ShaderNodeBackground")
    bg.inputs["Color"].default_value = (0.002, 0.005, 0.016, 1.0)
    bg.inputs["Strength"].default_value = 0.5
    out = nt.nodes.new("ShaderNodeOutputWorld")
    nt.links.new(bg.outputs["Background"], out.inputs["Surface"])
    return scene


def _mat_emissive(name: str, rgba: tuple[float, float, float], strength: float) -> bpy.types.Material:
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    nt = m.node_tree
    nt.nodes.clear()
    em = nt.nodes.new("ShaderNodeEmission")
    em.inputs["Color"].default_value = (*rgba, 1.0)
    em.inputs["Strength"].default_value = strength
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    nt.links.new(em.outputs["Emission"], out.inputs["Surface"])
    return m


def _mat_metal(
    name: str,
    rgba: tuple[float, float, float],
    metallic: float = 0.96,
    roughness: float = 0.12,
    emission: tuple[float, float, float] | None = None,
    emission_strength: float = 0.0,
) -> bpy.types.Material:
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    nt = m.node_tree
    bsdf = nt.nodes.get("Principled BSDF")
    bsdf.inputs["Base Color"].default_value = (*rgba, 1.0)
    bsdf.inputs["Metallic"].default_value = metallic
    bsdf.inputs["Roughness"].default_value = roughness
    if emission is not None and "Emission Color" in bsdf.inputs:
        bsdf.inputs["Emission Color"].default_value = (*emission, 1.0)
        bsdf.inputs["Emission Strength"].default_value = emission_strength
    return m


def _mat_fresnel_crystal(
    name: str,
    base_rgb: tuple[float, float, float],
    rim_rgb: tuple[float, float, float],
    rim_strength: float = 5.5,
    roughness: float = 0.06,
) -> bpy.types.Material:
    """Dark jewel-toned metallic glass with glowing Fresnel neon edges — true sci-fi hologram look!"""
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    nt = m.node_tree
    nt.nodes.clear()

    out = nt.nodes.new("ShaderNodeOutputMaterial")
    bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")
    bsdf.inputs["Base Color"].default_value = (*base_rgb, 1.0)
    bsdf.inputs["Metallic"].default_value = 0.82
    bsdf.inputs["Roughness"].default_value = roughness
    if "Coat Weight" in bsdf.inputs:
        bsdf.inputs["Coat Weight"].default_value = 1.0
        bsdf.inputs["Coat Roughness"].default_value = 0.03

    lw = nt.nodes.new("ShaderNodeLayerWeight")
    lw.inputs["Blend"].default_value = 0.35

    ramp = nt.nodes.new("ShaderNodeValToRGB")
    ramp.color_ramp.elements[0].position = 0.25
    ramp.color_ramp.elements[0].color = (base_rgb[0] * 0.25, base_rgb[1] * 0.25, base_rgb[2] * 0.25, 1.0)
    ramp.color_ramp.elements[1].position = 0.85
    ramp.color_ramp.elements[1].color = (*rim_rgb, 1.0)

    nt.links.new(lw.outputs["Facing"], ramp.inputs["Fac"])
    if "Emission Color" in bsdf.inputs:
        nt.links.new(ramp.outputs["Color"], bsdf.inputs["Emission Color"])
        bsdf.inputs["Emission Strength"].default_value = rim_strength
    nt.links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])
    return m


def _add_obsidian_floor(radius: float = 65.0, z: float = 0.0) -> None:
    bpy.ops.mesh.primitive_circle_add(vertices=64, radius=radius, fill_type="NGON", location=(0, 0, z))
    floor = bpy.context.active_object
    floor.name = "ObsidianMirrorFloor"
    floor.data.materials.append(_mat_metal("ObsidianMirror", (0.01, 0.015, 0.032), metallic=0.92, roughness=0.06))

    ring_colors = [(0.0, 0.85, 1.0), (0.55, 0.22, 1.0), (1.0, 0.68, 0.12)]
    for i, r in enumerate([3.2, 6.2, 9.8, 14.0, 19.5]):
        bpy.ops.mesh.primitive_torus_add(
            major_segments=96, minor_segments=10, major_radius=r, minor_radius=0.022, location=(0, 0, z + 0.02)
        )
        bpy.context.active_object.data.materials.append(_mat_emissive(f"FloorRing_{i}", ring_colors[i % len(ring_colors)], 4.5))


def _add_starfield(count: int = 130, r_min: float = 9.0, r_max: float = 36.0, z_min: float = 0.8, z_max: float = 17.0) -> None:
    mats = [
        _mat_emissive("SparkCyan", (0.05, 0.9, 1.0), 8.0),
        _mat_emissive("SparkGold", (1.0, 0.72, 0.16), 8.0),
        _mat_emissive("SparkViolet", (0.65, 0.25, 1.0), 8.0),
    ]
    for i in range(count):
        ang = i * 2.399963229728653
        frac = (i + 0.5) / count
        r = r_min + (r_max - r_min) * math.sqrt(frac)
        z = z_min + (z_max - z_min) * ((math.sin(i * 1.7) + 1.0) * 0.5)
        sz = 0.04 + 0.055 * ((i * 7) % 5) / 5.0
        bpy.ops.mesh.primitive_ico_sphere_add(subdivisions=1, radius=sz, location=(r * math.cos(ang), r * math.sin(ang), z))
        bpy.context.active_object.data.materials.append(mats[i % len(mats)])


def _make_curved_arc_panel(
    name: str,
    radius: float,
    arc_deg: float,
    height: float,
    thickness: float,
    z_center: float,
    yaw_deg: float,
    mat_body: bpy.types.Material,
    mat_edge: bpy.types.Material,
    segments: int = 24,
    add_ribs: bool = True,
) -> bpy.types.Object:
    import bmesh

    mesh = bpy.data.meshes.new(name)
    obj = bpy.data.objects.new(name, mesh)
    bpy.context.collection.objects.link(obj)
    bm = bmesh.new()

    half_arc = math.radians(arc_deg * 0.5)
    half_h = height * 0.5
    r_in = radius - thickness * 0.5
    r_out = radius + thickness * 0.5

    bot_in, top_in, bot_out, top_out = [], [], [], []
    for i in range(segments + 1):
        a = -half_arc + (2.0 * half_arc) * (i / segments)
        ca, sa = math.cos(a), math.sin(a)
        bot_in.append(bm.verts.new((r_in * ca, r_in * sa, -half_h)))
        top_in.append(bm.verts.new((r_in * ca, r_in * sa, half_h)))
        bot_out.append(bm.verts.new((r_out * ca, r_out * sa, -half_h)))
        top_out.append(bm.verts.new((r_out * ca, r_out * sa, half_h)))

    for i in range(segments):
        bm.faces.new((bot_in[i], bot_in[i + 1], top_in[i + 1], top_in[i]))
        bm.faces.new((bot_out[i + 1], bot_out[i], top_out[i], top_out[i + 1]))
        bm.faces.new((top_in[i], top_in[i + 1], top_out[i + 1], top_out[i]))
        bm.faces.new((bot_out[i], bot_out[i + 1], bot_in[i + 1], bot_in[i]))
    bm.faces.new((bot_out[0], bot_in[0], top_in[0], top_out[0]))
    bm.faces.new((bot_in[-1], bot_out[-1], top_out[-1], top_in[-1]))

    bm.to_mesh(mesh)
    bm.free()
    obj.location = (0, 0, z_center)
    obj.rotation_euler = (0, 0, math.radians(yaw_deg))
    obj.data.materials.append(mat_body)

    if add_ribs:
        # Glowing neon vertical holographic ribs along the concave face
        for k in range(5):
            a = math.radians(yaw_deg) - half_arc + (2.0 * half_arc) * (k / 4.0)
            rx = (r_in - 0.04) * math.cos(a)
            ry = (r_in - 0.04) * math.sin(a)
            bpy.ops.mesh.primitive_cylinder_add(vertices=8, radius=0.032, depth=height + 0.15, location=(rx, ry, z_center))
            bpy.context.active_object.data.materials.append(mat_edge)
    return obj


def _setup_camera_track(scene: bpy.types.Scene, target_loc: tuple[float, float, float]) -> tuple[bpy.types.Object, bpy.types.Object]:
    bpy.ops.object.empty_add(type="PLAIN_AXES", location=target_loc)
    target = bpy.context.active_object
    bpy.ops.object.camera_add(location=(0, -12, 4))
    cam = bpy.context.active_object
    cam.data.lens = 26.0
    cam.data.clip_end = 500.0
    c = cam.constraints.new(type="TRACK_TO")
    c.target = target
    c.track_axis = "TRACK_NEGATIVE_Z"
    c.up_axis = "UP_Y"
    scene.camera = cam
    return cam, target


# ─────────────────────────────────────────────────────────────────────────────
# SCENE 1: INSIDE THE 3D CAMERA WORLD (Quantum Aperture Core + Concave Dome)
# ─────────────────────────────────────────────────────────────────────────────
def build_dp_01(scene: bpy.types.Scene, frames: int) -> None:
    _add_obsidian_floor(radius=65.0, z=0.0)
    _add_starfield(count=150, r_min=7.5, r_max=34.0, z_min=0.8, z_max=16.0)

    mat_gold = _mat_metal("BrassGold", (0.95, 0.68, 0.18), metallic=0.98, roughness=0.12)
    mat_chrome = _mat_metal("SapphireChrome", (0.55, 0.78, 0.98), metallic=0.98, roughness=0.09)
    mat_cyan = _mat_emissive("GlowCyan", (0.04, 0.88, 1.0), 8.5)
    mat_gold_em = _mat_emissive("GlowGold", (1.0, 0.68, 0.12), 7.5)
    mat_violet = _mat_emissive("GlowViolet", (0.65, 0.22, 1.0), 7.5)
    mat_holo_c = _mat_fresnel_crystal("HoloCyan", (0.02, 0.12, 0.26), (0.05, 0.92, 1.0), rim_strength=4.5)
    mat_holo_v = _mat_fresnel_crystal("HoloViolet", (0.10, 0.03, 0.22), (0.72, 0.25, 1.0), rim_strength=4.5)

    core_z = 4.2

    # Central faceted sapphire-crystal optical core with glowing gold lattice
    bpy.ops.mesh.primitive_ico_sphere_add(subdivisions=2, radius=1.08, location=(0, 0, core_z))
    core = bpy.context.active_object
    core.data.materials.append(_mat_fresnel_crystal("CoreJewel", (0.02, 0.28, 0.55), (0.1, 0.95, 1.0), rim_strength=8.5))

    bpy.ops.mesh.primitive_ico_sphere_add(subdivisions=2, radius=1.55, location=(0, 0, core_z))
    cage = bpy.context.active_object
    mod = cage.modifiers.new("Wire", "WIREFRAME")
    mod.thickness = 0.06
    cage.data.materials.append(mat_gold)
    cage.rotation_euler = (0, 0, 0)
    cage.keyframe_insert(data_path="rotation_euler", frame=1)
    cage.rotation_euler = (math.tau * 0.5, math.tau, 0)
    cage.keyframe_insert(data_path="rotation_euler", frame=frames + 1)

    # 3 Giant Counter-Rotating Metallic Cinema-Camera Aperture Rings
    ring_specs = [
        (2.45, 0.16, mat_gold, (1.0, 0.6, 0.3), mat_cyan),
        (3.25, 0.14, mat_chrome, (-0.7, 1.1, 0.4), mat_gold_em),
        (4.10, 0.12, mat_gold, (0.4, -0.5, 1.2), mat_violet),
    ]
    for rad, minor, mat, speeds, strip_mat in ring_specs:
        bpy.ops.mesh.primitive_torus_add(
            major_segments=96, minor_segments=24, major_radius=rad, minor_radius=minor, location=(0, 0, core_z)
        )
        ring = bpy.context.active_object
        ring.data.materials.append(mat)

        bpy.ops.mesh.primitive_torus_add(
            major_segments=96, minor_segments=10, major_radius=rad - minor * 0.95, minor_radius=0.035, location=(0, 0, core_z)
        )
        strip = bpy.context.active_object
        strip.data.materials.append(strip_mat)
        strip.parent = ring

        ring.rotation_euler = (0, 0, 0)
        ring.keyframe_insert(data_path="rotation_euler", frame=1)
        ring.rotation_euler = (math.tau * speeds[0], math.tau * speeds[1], math.tau * speeds[2])
        ring.keyframe_insert(data_path="rotation_euler", frame=frames + 1)

    # 8 Curved CONCAVE dark-crystal holographic cinema screens with glowing vertical neon ribs
    for i in range(8):
        yaw = i * 45.0
        _make_curved_arc_panel(
            name=f"ConcaveScreen_{i}",
            radius=10.2,
            arc_deg=34.0,
            height=5.2,
            thickness=0.14,
            z_center=core_z,
            yaw_deg=yaw,
            mat_body=mat_holo_c if i % 2 == 0 else mat_holo_v,
            mat_edge=mat_cyan if i % 2 == 0 else mat_violet,
            segments=18,
            add_ribs=True,
        )
        ang = math.radians(yaw + 22.5)
        bpy.ops.mesh.primitive_cylinder_add(
            vertices=6, radius=0.32, depth=5.8, location=(9.5 * math.cos(ang), 9.5 * math.sin(ang), 2.9)
        )
        bpy.context.active_object.data.materials.append(mat_gold if i % 2 == 0 else mat_chrome)
        bpy.ops.mesh.primitive_cylinder_add(
            vertices=6, radius=0.11, depth=6.4, location=(9.5 * math.cos(ang), 9.5 * math.sin(ang), 3.2)
        )
        bpy.context.active_object.data.materials.append(mat_gold_em if i % 2 == 0 else mat_cyan)

    for loc, col, energy in [
        ((0, 0, core_z), (0.15, 0.85, 1.0), 2200),
        ((7, -7, 9), (1.0, 0.72, 0.28), 3200),
        ((-8, 8, 7), (0.65, 0.25, 1.0), 2600),
        ((0, -9, 3), (0.2, 0.75, 1.0), 1800),
    ]:
        bpy.ops.object.light_add(type="POINT", location=loc)
        lt = bpy.context.active_object
        lt.data.color = col
        lt.data.energy = energy

    cam, target = _setup_camera_track(scene, (0, 0, core_z))
    cam.data.lens = 24.0
    for f in range(1, frames + 1):
        t = (f - 1) / max(1, frames - 1)
        angle = -math.pi * 0.5 + t * math.tau * 1.15
        radius = 15.5 - 9.4 * (1.0 - math.exp(-4.2 * t)) + 1.0 * math.sin(t * math.tau * 2.0)
        z = 7.2 - 3.4 * math.sin(t * math.pi) + 1.2 * math.cos(t * math.tau)
        cam.location = (radius * math.cos(angle), radius * math.sin(angle), max(1.5, z))
        cam.keyframe_insert(data_path="location", frame=f)
        target.location = (0.3 * math.cos(angle * 2), 0.3 * math.sin(angle * 2), core_z + 0.25 * math.sin(t * math.tau))
        target.keyframe_insert(data_path="location", frame=f)


# ─────────────────────────────────────────────────────────────────────────────
# SCENE 2: CONVEX & CONCAVE VOLUMETRIC 3D COLUMNS CATHEDRAL (360° Orbit)
# ─────────────────────────────────────────────────────────────────────────────
def build_dp_02(scene: bpy.types.Scene, frames: int) -> None:
    _add_obsidian_floor(radius=65.0, z=0.0)
    _add_starfield(count=140, r_min=10.5, r_max=36.0, z_min=1.0, z_max=18.0)

    mat_chrome = _mat_metal("ChromeFrame", (0.72, 0.86, 0.98), metallic=0.98, roughness=0.08)
    mat_gold = _mat_metal("GoldCrown", (0.98, 0.72, 0.18), metallic=0.98, roughness=0.10)

    # 4 Towering CONVEX Faceted Volumetric 3D Crystal Columns (34, 26, 12, 10)
    col_specs = [
        (-4.6, 1.5, 8.0, (0.02, 0.18, 0.32), (0.04, 0.92, 1.0)),    # 34 MCP Tools — Sapphire Cyan
        (-1.55, -0.5, 6.2, (0.02, 0.22, 0.14), (0.06, 0.96, 0.56)), # 26 Slide Types — Emerald
        (1.55, -0.5, 4.1, (0.28, 0.16, 0.02), (1.0, 0.72, 0.12)),   # 12 Themes — Molten Gold
        (4.6, 1.5, 3.2, (0.28, 0.03, 0.16), (1.0, 0.20, 0.62)),     # 10 SFX — Ruby Magenta
    ]

    for idx, (x, y, h, dark_rgb, rim_rgb) in enumerate(col_specs):
        mat_body = _mat_fresnel_crystal(f"ColCrystal_{idx}", dark_rgb, rim_rgb, rim_strength=5.2, roughness=0.05)
        mat_vein = _mat_emissive(f"ColVein_{idx}", rim_rgb, 9.5)

        # Convex beveled crystal tower
        bpy.ops.mesh.primitive_cylinder_add(vertices=12, radius=0.94, depth=h, location=(x, y, h * 0.5))
        outer = bpy.context.active_object
        bev = outer.modifiers.new("Bevel", "BEVEL")
        bev.width = 0.09
        bev.segments = 3
        outer.data.materials.append(mat_body)

        # 6 glowing vertical neon energy veins hugging the convex outer surface
        for v in range(6):
            va = v * (math.tau / 6.0)
            bpy.ops.mesh.primitive_cylinder_add(
                vertices=8, radius=0.045, depth=h * 0.98,
                location=(x + 0.95 * math.cos(va), y + 0.95 * math.sin(va), h * 0.5),
            )
            vein = bpy.context.active_object
            vein.data.materials.append(mat_vein)
            vein.parent = outer
            vein.location = (0.95 * math.cos(va), 0.95 * math.sin(va), 0.0)

        # Metallic chrome base ring & glowing floor pulse
        bpy.ops.mesh.primitive_torus_add(
            major_segments=48, minor_segments=16, major_radius=1.22, minor_radius=0.09, location=(x, y, 0.12)
        )
        bpy.context.active_object.data.materials.append(mat_chrome)
        bpy.ops.mesh.primitive_torus_add(
            major_segments=48, minor_segments=10, major_radius=1.38, minor_radius=0.03, location=(x, y, 0.04)
        )
        bpy.context.active_object.data.materials.append(mat_vein)

        # Hovering golden orbital crown ring above each column
        bpy.ops.mesh.primitive_torus_add(
            major_segments=48, minor_segments=14, major_radius=1.12, minor_radius=0.055, location=(x, y, h + 0.55)
        )
        crown = bpy.context.active_object
        crown.data.materials.append(mat_gold)
        crown.rotation_euler = (0.22, 0.0, 0.0)
        crown.keyframe_insert(data_path="rotation_euler", frame=1)
        crown.rotation_euler = (0.22, 0.0, math.tau)
        crown.keyframe_insert(data_path="rotation_euler", frame=frames + 1)

        # Rise animation
        outer.scale = (1.0, 1.0, 0.08)
        outer.location = (x, y, h * 0.04)
        outer.keyframe_insert(data_path="scale", frame=1)
        outer.keyframe_insert(data_path="location", frame=1)
        outer.scale = (1.0, 1.0, 1.0)
        outer.location = (x, y, h * 0.5)
        outer.keyframe_insert(data_path="scale", frame=28 + idx * 5)
        outer.keyframe_insert(data_path="location", frame=28 + idx * 5)

    # 2 Sweeping CONCAVE Dark-Crystal Holographic Domes curving around the columns
    _make_curved_arc_panel(
        "ConcaveDomeBack",
        radius=12.8, arc_deg=115.0, height=8.2, thickness=0.16, z_center=4.4, yaw_deg=90.0,
        mat_body=_mat_fresnel_crystal("DomeCyan", (0.02, 0.10, 0.24), (0.05, 0.92, 1.0), rim_strength=4.2),
        mat_edge=_mat_emissive("DomeEdgeC", (0.05, 0.92, 1.0), 8.0),
        segments=32, add_ribs=True,
    )
    _make_curved_arc_panel(
        "ConcaveDomeFront",
        radius=12.8, arc_deg=95.0, height=6.6, thickness=0.14, z_center=3.8, yaw_deg=-90.0,
        mat_body=_mat_fresnel_crystal("DomeViolet", (0.10, 0.03, 0.22), (0.72, 0.25, 1.0), rim_strength=4.0),
        mat_edge=_mat_emissive("DomeEdgeV", (0.72, 0.25, 1.0), 7.5),
        segments=28, add_ribs=True,
    )

    bpy.ops.mesh.primitive_torus_add(
        major_segments=96, minor_segments=16, major_radius=8.4, minor_radius=0.09, location=(0, 0.5, 10.2)
    )
    bpy.context.active_object.data.materials.append(_mat_emissive("HaloGold", (1.0, 0.72, 0.18), 8.0))

    for loc, col, energy in [
        ((0, -8, 10), (0.25, 0.82, 1.0), 3800),
        ((-8, 6, 8), (0.12, 0.96, 0.58), 2600),
        ((8, 6, 8), (1.0, 0.68, 0.20), 2800),
    ]:
        bpy.ops.object.light_add(type="POINT", location=loc)
        lt = bpy.context.active_object
        lt.data.color = col
        lt.data.energy = energy

    cam, target = _setup_camera_track(scene, (0, 0.4, 3.8))
    cam.data.lens = 24.0
    for f in range(1, frames + 1):
        t = (f - 1) / max(1, frames - 1)
        angle = -math.pi * 0.55 + t * math.tau * 0.95
        radius = 12.2 - 1.6 * math.sin(t * math.pi)
        z = 2.6 + 4.2 * math.sin(t * math.pi) + 0.5 * math.cos(t * math.tau)
        cam.location = (radius * math.cos(angle), radius * math.sin(angle), z)
        cam.keyframe_insert(data_path="location", frame=f)
        target.location = (0.0, 0.4, 3.6 + 0.6 * math.sin(t * math.pi))
        target.keyframe_insert(data_path="location", frame=f)


# ─────────────────────────────────────────────────────────────────────────────
# SCENE 3: FIRST-PERSON FLYTHROUGH THROUGH THE 6-STAGE ENGINE TUNNEL
# ─────────────────────────────────────────────────────────────────────────────
def build_dp_03(scene: bpy.types.Scene, frames: int) -> None:
    _add_starfield(count=140, r_min=7.0, r_max=24.0, z_min=-10.0, z_max=10.0)

    stage_colors = [
        (0.04, 0.88, 1.0),   # 1. JSON Schema
        (0.18, 0.48, 1.0),   # 2. Neural TTS
        (0.68, 0.22, 1.0),   # 3. 3D Optical Core
        (1.0, 0.68, 0.12),   # 4. Music Director Drop
        (1.0, 0.36, 0.10),   # 5. Broadcast -16 LUFS
        (0.06, 0.96, 0.52),  # 6. Media QA Gate PASS
    ]
    mat_chrome = _mat_metal("TunnelChrome", (0.35, 0.48, 0.65), metallic=0.98, roughness=0.14)
    mat_hull = _mat_metal("TunnelHull", (0.03, 0.05, 0.10), metallic=0.90, roughness=0.22)

    spacing = 11.0
    for idx, rgb in enumerate(stage_colors):
        y = idx * spacing
        mat_glow = _mat_emissive(f"GateGlow_{idx}", rgb, 7.5)

        # Heavy dark-chrome outer portal + intermediate concave structural ribs
        bpy.ops.mesh.primitive_torus_add(
            major_segments=64, minor_segments=18, major_radius=4.8, minor_radius=0.26,
            location=(0, y, 0), rotation=(math.pi * 0.5, 0, 0),
        )
        bpy.context.active_object.data.materials.append(mat_chrome)

        bpy.ops.mesh.primitive_torus_add(
            major_segments=64, minor_segments=12, major_radius=4.1, minor_radius=0.085,
            location=(0, y, 0), rotation=(math.pi * 0.5, 0, 0),
        )
        bpy.context.active_object.data.materials.append(mat_glow)

        # Intermediate dark hull rib halfway to next gate for speed perception
        bpy.ops.mesh.primitive_torus_add(
            major_segments=48, minor_segments=12, major_radius=5.0, minor_radius=0.18,
            location=(0, y + spacing * 0.5, 0), rotation=(math.pi * 0.5, 0, 0),
        )
        bpy.context.active_object.data.materials.append(mat_hull)

        # 16 Radial volumetric 3D audio-visualizer bars inside each portal
        for b in range(16):
            ang = b * (math.tau / 16.0)
            bar_len = 0.65 + 1.15 * ((b + idx) % 4) / 3.0
            bx = 3.65 * math.cos(ang)
            bz = 3.65 * math.sin(ang)
            bpy.ops.mesh.primitive_cube_add(size=1.0, location=(bx, y, bz), rotation=(0, ang, 0))
            bar = bpy.context.active_object
            bar.scale = (bar_len * 0.45, 0.26, 0.14)
            bar.data.materials.append(mat_glow)

        bpy.ops.object.light_add(type="POINT", location=(0, y, 0))
        lt = bpy.context.active_object
        lt.data.color = rgb
        lt.data.energy = 3200

    total_len = spacing * (len(stage_colors) + 0.5)
    for k in range(6):
        ang = k * (math.tau / 6.0) + math.pi / 6.0
        bpy.ops.mesh.primitive_cylinder_add(
            vertices=12, radius=0.055, depth=total_len,
            location=(4.4 * math.cos(ang), total_len * 0.42, 4.4 * math.sin(ang)),
            rotation=(math.pi * 0.5, 0, 0),
        )
        bpy.context.active_object.data.materials.append(_mat_emissive(f"Rail_{k}", stage_colors[k], 6.5))

    for p in range(14):
        ang = p * (math.tau / 14.0)
        bpy.ops.mesh.primitive_ico_sphere_add(subdivisions=2, radius=0.14, location=(2.2 * math.cos(ang), -4.0, 2.2 * math.sin(ang)))
        pkt = bpy.context.active_object
        pkt.data.materials.append(_mat_emissive(f"Packet_{p}", stage_colors[p % len(stage_colors)], 10.0))
        pkt.location = (2.1 * math.cos(ang), -6.0 + p * 3.0, 2.1 * math.sin(ang))
        pkt.keyframe_insert(data_path="location", frame=1)
        pkt.location = (2.1 * math.cos(ang + 2.2), total_len + p * 3.0, 2.1 * math.sin(ang + 2.2))
        pkt.keyframe_insert(data_path="location", frame=frames)

    bpy.ops.object.camera_add(location=(0, -9.0, 0), rotation=(math.pi * 0.5, 0, 0))
    cam = bpy.context.active_object
    cam.data.lens = 20.0
    cam.data.clip_end = 500.0
    scene.camera = cam

    for f in range(1, frames + 1):
        t = (f - 1) / max(1, frames - 1)
        y = -8.5 + t * (spacing * 5.65)
        x = 0.65 * math.sin(t * math.tau * 1.5)
        z = 0.45 * math.cos(t * math.tau * 2.0)
        roll = math.radians(15.0 * math.sin(t * math.tau * 1.5))
        cam.location = (x, y, z)
        cam.rotation_euler = (math.pi * 0.5 - 0.04 * math.sin(t * math.tau), roll, -0.06 * math.cos(t * math.tau * 1.5))
        cam.keyframe_insert(data_path="location", frame=f)
        cam.keyframe_insert(data_path="rotation_euler", frame=f)


# ─────────────────────────────────────────────────────────────────────────────
# SCENE 4: REAL VRM CHARACTERS (POSED HEROICALLY) ON SCI-FI HOLOGRAPHIC STAGE
# ─────────────────────────────────────────────────────────────────────────────
def _pose_vrm_relaxed(armature_obj: bpy.types.Object, frames: int, phase: float = 0.0) -> None:
    """Lower VRM arms out of T-pose into a natural confident broadcast host stance + subtle alive motion."""
    if armature_obj.type != "ARMATURE" or not armature_obj.pose:
        return
    pb = armature_obj.pose.bones
    for bone in pb:
        bn = bone.name
        bnl = bn.lower()
        bone.rotation_mode = "XYZ"
        if bn in ("J_Bip_L_UpperArm", "J_Bip_R_UpperArm"):
            sign = -1.0 if "_L_" in bn else 1.0
            bone.rotation_euler = (math.radians(6.0), 0.0, sign * math.radians(46.0))
        elif bn in ("J_Bip_L_LowerArm", "J_Bip_R_LowerArm"):
            sign = -1.0 if "_L_" in bn else 1.0
            bone.rotation_euler = (math.radians(10.0), 0.0, sign * math.radians(8.0))
        elif bn in ("LeftArm", "RightArm"):
            sign = 1.0 if bn == "LeftArm" else -1.0
            bone.rotation_euler = (math.radians(8.0), 0.0, sign * math.radians(62.0))
        elif bn in ("LeftForeArm", "RightForeArm"):
            sign = 1.0 if bn == "LeftForeArm" else -1.0
            bone.rotation_euler = (math.radians(12.0), 0.0, sign * math.radians(8.0))
        elif bnl in ("head", "j_bip_c_head"):
            for f in (1, frames // 3, (2 * frames) // 3, frames):
                t = (f - 1) / max(1, frames - 1)
                yaw = math.radians(10.0 * math.sin(t * math.tau + phase))
                pitch = math.radians(3.5 * math.cos(t * math.tau * 2.0 + phase))
                bone.rotation_euler = (pitch, yaw, 0.0)
                bone.keyframe_insert(data_path="rotation_euler", frame=f)


def _import_vrm_placed(vrm_path: Path, loc: tuple[float, float, float], yaw_deg: float, target_height: float, frames: int, phase: float) -> list[bpy.types.Object]:
    before = set(bpy.data.objects)
    bpy.ops.import_scene.gltf(filepath=str(vrm_path))
    added = [o for o in bpy.data.objects if o not in before]
    roots = [o for o in added if o.parent is None]

    min_z, max_z = 1e9, -1e9
    for o in added:
        if o.type == "MESH":
            for corner in o.bound_box:
                wc = o.matrix_world @ Vector(corner)
                min_z = min(min_z, wc.z)
                max_z = max(max_z, wc.z)
        elif o.type == "ARMATURE":
            _pose_vrm_relaxed(o, frames, phase=phase)
    h = max(0.2, max_z - min_z) if max_z > min_z else 1.6
    scale_f = target_height / h

    bpy.ops.object.empty_add(type="PLAIN_AXES", location=loc)
    holder = bpy.context.active_object
    holder.rotation_euler = (0, 0, math.radians(yaw_deg))
    holder.scale = (scale_f, scale_f, scale_f)

    for r in roots:
        r.parent = holder
        r.location = (r.location.x, r.location.y, r.location.z - min_z)
    return added


def build_dp_04(scene: bpy.types.Scene, frames: int) -> None:
    _add_obsidian_floor(radius=55.0, z=0.0)
    _add_starfield(count=120, r_min=6.5, r_max=28.0, z_min=0.8, z_max=11.0)

    # Elevated obsidian holographic broadcast dais
    bpy.ops.mesh.primitive_cylinder_add(vertices=64, radius=2.7, depth=0.22, location=(0, 0, 0.11))
    bpy.context.active_object.data.materials.append(_mat_metal("DaisObsidian", (0.02, 0.035, 0.075), metallic=0.94, roughness=0.07))

    bpy.ops.mesh.primitive_torus_add(
        major_segments=64, minor_segments=14, major_radius=2.72, minor_radius=0.045, location=(0, 0, 0.22)
    )
    bpy.context.active_object.data.materials.append(_mat_emissive("DaisRim", (0.04, 0.90, 1.0), 8.5))

    # Orbiting sci-fi holographic rings
    for idx, (rad, z, tilt, rgb) in enumerate([
        (3.5, 1.45, 0.16, (0.04, 0.88, 1.0)),
        (4.3, 2.35, -0.20, (1.0, 0.70, 0.16)),
    ]):
        bpy.ops.mesh.primitive_torus_add(
            major_segments=96, minor_segments=10, major_radius=rad, minor_radius=0.025, location=(0, 0, z)
        )
        rg = bpy.context.active_object
        rg.data.materials.append(_mat_emissive(f"StageOrbit_{idx}", rgb, 6.5))
        rg.rotation_euler = (tilt, 0, 0)
        rg.keyframe_insert(data_path="rotation_euler", frame=1)
        rg.rotation_euler = (tilt, 0, math.tau * (1 if idx == 0 else -1))
        rg.keyframe_insert(data_path="rotation_euler", frame=frames + 1)

    # Concave dark-crystal holographic backdrop behind the characters (+Y)
    _make_curved_arc_panel(
        "StageConcaveBack",
        radius=6.8, arc_deg=125.0, height=5.0, thickness=0.14, z_center=2.7, yaw_deg=90.0,
        mat_body=_mat_fresnel_crystal("StageHolo", (0.02, 0.10, 0.22), (0.05, 0.90, 1.0), rim_strength=3.8),
        mat_edge=_mat_emissive("StageEdge", (0.05, 0.90, 1.0), 6.5),
        segments=28, add_ribs=True,
    )

    # Import BOTH real VRM humanoid characters facing FRONT (-Y)
    # Note: VRM 0.x (Alicia) faces +Y after glTF import -> yaw 180° turns her to face -Y (camera)!
    # VRM 1.0 (vrm-architect) faces -Y after glTF import -> yaw -18° angles her toward camera!
    vrm0 = ACTORS_DIR / "alicia-director.vrm"
    vrm1 = ACTORS_DIR / "vrm-architect.vrm"
    _import_vrm_placed(vrm0, (-0.78, 0.0, 0.22), yaw_deg=162.0, target_height=1.64, frames=frames, phase=0.0)
    _import_vrm_placed(vrm1, (0.78, 0.0, 0.22), yaw_deg=-18.0, target_height=1.70, frames=frames, phase=1.4)

    # Dramatic 3-point sci-fi lighting
    lights = [
        ("AREA", (0.0, -4.5, 3.0), (1.0, 0.98, 0.96), 520.0, 3.2),     # clean hero front key
        ("AREA", (-3.8, -1.2, 2.7), (0.12, 0.88, 1.0), 420.0, 2.4),    # cyan left rim
        ("AREA", (3.8, -1.2, 2.7), (1.0, 0.70, 0.22), 420.0, 2.4),     # gold right rim
        ("AREA", (0.0, 3.6, 3.5), (0.62, 0.28, 1.0), 500.0, 3.2),      # violet back halo
    ]
    for ltype, loc, col, energy, sz in lights:
        bpy.ops.object.light_add(type=ltype, location=loc)
        lt = bpy.context.active_object
        lt.data.color = col
        lt.data.energy = energy
        lt.data.size = sz
        c = lt.constraints.new(type="TRACK_TO")
        bpy.ops.object.empty_add(type="PLAIN_AXES", location=(0, 0, 1.2))
        c.target = bpy.context.active_object
        c.track_axis = "TRACK_NEGATIVE_Z"
        c.up_axis = "UP_Y"

    # Camera: sweeping cinematic front-hemisphere hero arc (-140° to -40°) -> faces ALWAYS clearly visible!
    cam, target = _setup_camera_track(scene, (0, 0, 1.25))
    cam.data.lens = 40.0
    for f in range(1, frames + 1):
        t = (f - 1) / max(1, frames - 1)
        # Sweep from front-left (-135°) through dead-front (-90°) to front-right (-45°)
        angle = math.radians(-135.0 + 90.0 * t)
        radius = 4.35 - 0.85 * math.sin(t * math.pi)
        z = 1.45 + 0.35 * math.sin(t * math.tau)
        cam.location = (radius * math.cos(angle), radius * math.sin(angle), z)
        cam.keyframe_insert(data_path="location", frame=f)


def main() -> None:
    args = _parse_args()
    t0 = time.time()
    scene = _reset_scene(args.frames, args.samples, args.res_scale)
    {"dp_01": build_dp_01, "dp_02": build_dp_02, "dp_03": build_dp_03, "dp_04": build_dp_04}[args.scene](scene, args.frames)

    out_dir = WORK_FRAMES / args.scene
    out_dir.mkdir(parents=True, exist_ok=True)

    if args.mode == "still":
        scene.frame_set(args.still_frame)
        still_path = out_dir / f"preview_v2_f{args.still_frame:03d}.png"
        scene.render.filepath = str(still_path)
        bpy.ops.render.render(write_still=True)
        print(f"STILL_OK {args.scene} -> {still_path} ({time.time() - t0:.2f}s)")
    else:
        scene.render.filepath = str(out_dir / "frame_")
        bpy.ops.render.render(animation=True)
        print(f"ANIM_OK {args.scene} frames={args.frames} -> {out_dir} ({time.time() - t0:.2f}s)")


if __name__ == "__main__":
    main()
