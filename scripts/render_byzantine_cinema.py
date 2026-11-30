"""Wave 9 — Byzantine-Fantasy PBR 3D Cinema & Living VRM Studio Generator (Blender 5.3 EEVEE).

Upgrades bare procedural scenes into rich, museum-grade Byzantine-Futurist sci-fi architecture:
  - Gold-veined obsidian marble mosaic floors (Voronoi + Wave + Noise + Bump + Gold metallic inlay)
  - Ornate stained-glass & filigree concave cathedral walls (Voronoi edge lattice + jewel tones)
  - Sculpted convex fluted crystal columns with Byzantine gold capitals & hovering astrolabe crowns
  - Unfolding 12-petal Byzantine-Gold & Sapphire Sphere revealing the glowing DUP Presenter Emblem
  - Fantasy cosmic-nebula 6-gate tunnel with floating crystal shards & radial audio-bars
  - Living animated VRM 0.x & 1.0 characters (speaking hand/arm gestures, torso sway, head nods)

Usage:
    blender -b --python-exit-code 1 -P scripts/render_byzantine_cinema.py -- --scene bz_01 --mode still --still-frame 135
    blender -b --python-exit-code 1 -P scripts/render_byzantine_cinema.py -- --scene bz_01 --mode render --frames 210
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
WORK_DIR = ROOT / "work" / "byzantine_blender"
ACTORS_DIR = ROOT / "public" / "actors"


def _parse_args() -> argparse.Namespace:
    argv = sys.argv
    argv = argv[argv.index("--") + 1 :] if "--" in argv else []
    p = argparse.ArgumentParser()
    p.add_argument("--scene", required=True, choices=["bz_01", "bz_02", "bz_03", "bz_04"])
    p.add_argument("--mode", default="still", choices=["still", "render"])
    p.add_argument("--frames", type=int, default=210)
    p.add_argument("--samples", type=int, default=16)
    p.add_argument("--still-frame", type=int, default=135)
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
        # Disable EEVEE screen-space raytracing on Intel iGPU to prevent VK_ERROR_DEVICE_LOST freezes
        if hasattr(scene.eevee, "use_raytracing"):
            scene.eevee.use_raytracing = False

    try:
        scene.view_settings.view_transform = "AgX"
        scene.view_settings.look = "AgX - High Contrast"
    except Exception:
        pass
    scene.view_settings.exposure = 0.15

    # Rich cosmic Byzantine twilight sky (procedural nebula world)
    world = bpy.data.worlds.new("ByzantineCosmos")
    scene.world = world
    world.use_nodes = True
    nt = world.node_tree
    nt.nodes.clear()
    tc = nt.nodes.new("ShaderNodeTexCoord")
    noise = nt.nodes.new("ShaderNodeTexNoise")
    noise.inputs["Scale"].default_value = 3.2
    noise.inputs["Detail"].default_value = 8.0
    noise.inputs["Roughness"].default_value = 0.62
    ramp = nt.nodes.new("ShaderNodeValToRGB")
    ramp.color_ramp.elements[0].position = 0.30
    ramp.color_ramp.elements[0].color = (0.004, 0.006, 0.020, 1.0)
    e1 = ramp.color_ramp.elements.new(0.58)
    e1.color = (0.035, 0.015, 0.085, 1.0)  # imperial Byzantine purple nebula
    ramp.color_ramp.elements[2].position = 0.85
    ramp.color_ramp.elements[2].color = (0.015, 0.095, 0.16, 1.0)  # deep sapphire glow
    bg = nt.nodes.new("ShaderNodeBackground")
    bg.inputs["Strength"].default_value = 0.85
    out = nt.nodes.new("ShaderNodeOutputWorld")
    nt.links.new(tc.outputs["Generated"], noise.inputs["Vector"])
    nt.links.new(noise.outputs["Fac"], ramp.inputs["Fac"])
    nt.links.new(ramp.outputs["Color"], bg.inputs["Color"])
    nt.links.new(bg.outputs["Background"], out.inputs["Surface"])
    return scene


# ─────────────────────────────────────────────────────────────────────────────
# BYZANTINE-FANTASY PROCEDURAL PBR SHADER LIBRARY
# ─────────────────────────────────────────────────────────────────────────────
def _mat_emissive(name: str, rgb: tuple[float, float, float], strength: float) -> bpy.types.Material:
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    nt = m.node_tree
    nt.nodes.clear()
    em = nt.nodes.new("ShaderNodeEmission")
    em.inputs["Color"].default_value = (*rgb, 1.0)
    em.inputs["Strength"].default_value = strength
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    nt.links.new(em.outputs["Emission"], out.inputs["Surface"])
    return m


def _mat_byzantine_gold(name: str = "ByzantineGold", roughness: float = 0.16) -> bpy.types.Material:
    """Engraved antique Byzantine gold with subtle hammered Voronoi micro-relief."""
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    nt = m.node_tree
    nt.nodes.clear()
    tc = nt.nodes.new("ShaderNodeTexCoord")
    vor = nt.nodes.new("ShaderNodeTexVoronoi")
    vor.feature = "DISTANCE_TO_EDGE"
    vor.inputs["Scale"].default_value = 18.0
    noise = nt.nodes.new("ShaderNodeTexNoise")
    noise.inputs["Scale"].default_value = 12.0
    noise.inputs["Detail"].default_value = 6.0
    ramp = nt.nodes.new("ShaderNodeValToRGB")
    ramp.color_ramp.elements[0].position = 0.08
    ramp.color_ramp.elements[0].color = (0.48, 0.28, 0.05, 1.0)  # antique bronze crevice
    ramp.color_ramp.elements[1].position = 0.35
    ramp.color_ramp.elements[1].color = (1.0, 0.78, 0.26, 1.0)   # rich Byzantine gold
    bump = nt.nodes.new("ShaderNodeBump")
    bump.inputs["Strength"].default_value = 0.22
    bump.inputs["Distance"].default_value = 0.03
    bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")
    bsdf.inputs["Metallic"].default_value = 0.98
    bsdf.inputs["Roughness"].default_value = roughness
    if "Coat Weight" in bsdf.inputs:
        bsdf.inputs["Coat Weight"].default_value = 0.6
    out = nt.nodes.new("ShaderNodeOutputMaterial")

    nt.links.new(tc.outputs["Object"], vor.inputs["Vector"])
    nt.links.new(tc.outputs["Object"], noise.inputs["Vector"])
    nt.links.new(vor.outputs["Distance"], ramp.inputs["Fac"])
    nt.links.new(ramp.outputs["Color"], bsdf.inputs["Base Color"])
    nt.links.new(vor.outputs["Distance"], bump.inputs["Height"])
    nt.links.new(bump.outputs["Normal"], bsdf.inputs["Normal"])
    nt.links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])
    return m


def _mat_byzantine_marble_floor(name: str = "ByzantineMarbleFloor") -> bpy.types.Material:
    """Deep obsidian-sapphire marble floor inlaid with golden Byzantine mosaic veins & subtle glow."""
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    nt = m.node_tree
    nt.nodes.clear()
    tc = nt.nodes.new("ShaderNodeTexCoord")

    # Gold mosaic tile lattice via Voronoi Distance-to-Edge
    vor = nt.nodes.new("ShaderNodeTexVoronoi")
    vor.feature = "DISTANCE_TO_EDGE"
    vor.inputs["Scale"].default_value = 0.45
    vor.inputs["Randomness"].default_value = 0.25

    # Marble veining via Wave + Noise distortion
    wave = nt.nodes.new("ShaderNodeTexWave")
    wave.wave_type = "RINGS"
    wave.inputs["Scale"].default_value = 0.35
    wave.inputs["Distortion"].default_value = 6.5
    wave.inputs["Detail"].default_value = 6.0

    # Gold seam mask
    seam_ramp = nt.nodes.new("ShaderNodeValToRGB")
    seam_ramp.color_ramp.elements[0].position = 0.0
    seam_ramp.color_ramp.elements[0].color = (1.0, 1.0, 1.0, 1.0)
    seam_ramp.color_ramp.elements[1].position = 0.055
    seam_ramp.color_ramp.elements[1].color = (0.0, 0.0, 0.0, 1.0)

    # Color mix: dark royal sapphire-obsidian marble vs Byzantine gold mosaic inlay
    stone_ramp = nt.nodes.new("ShaderNodeValToRGB")
    stone_ramp.color_ramp.elements[0].position = 0.2
    stone_ramp.color_ramp.elements[0].color = (0.010, 0.016, 0.042, 1.0)
    stone_ramp.color_ramp.elements[1].position = 0.85
    stone_ramp.color_ramp.elements[1].color = (0.06, 0.035, 0.14, 1.0)

    mix_col = nt.nodes.new("ShaderNodeMix")
    mix_col.data_type = "RGBA"
    mix_col.inputs["B"].default_value = (1.0, 0.76, 0.22, 1.0)  # molten Byzantine gold

    bump = nt.nodes.new("ShaderNodeBump")
    bump.inputs["Strength"].default_value = 0.15
    bump.inputs["Distance"].default_value = 0.02

    bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")
    bsdf.inputs["Metallic"].default_value = 0.85
    bsdf.inputs["Roughness"].default_value = 0.08
    if "Coat Weight" in bsdf.inputs:
        bsdf.inputs["Coat Weight"].default_value = 1.0
        bsdf.inputs["Coat Roughness"].default_value = 0.03
    if "Emission Color" in bsdf.inputs:
        bsdf.inputs["Emission Color"].default_value = (1.0, 0.72, 0.18, 1.0)

    out = nt.nodes.new("ShaderNodeOutputMaterial")

    nt.links.new(tc.outputs["Object"], vor.inputs["Vector"])
    nt.links.new(tc.outputs["Object"], wave.inputs["Vector"])
    nt.links.new(vor.outputs["Distance"], seam_ramp.inputs["Fac"])
    nt.links.new(wave.outputs["Fac"], stone_ramp.inputs["Fac"])
    nt.links.new(seam_ramp.outputs["Color"], mix_col.inputs["Factor"])
    nt.links.new(stone_ramp.outputs["Color"], mix_col.inputs["A"])
    nt.links.new(mix_col.outputs["Result"], bsdf.inputs["Base Color"])
    if "Emission Strength" in bsdf.inputs:
        em_mult = nt.nodes.new("ShaderNodeMath")
        em_mult.operation = "MULTIPLY"
        em_mult.inputs[1].default_value = 2.4
        nt.links.new(seam_ramp.outputs["Color"], em_mult.inputs[0])
        nt.links.new(em_mult.outputs["Value"], bsdf.inputs["Emission Strength"])
    nt.links.new(vor.outputs["Distance"], bump.inputs["Height"])
    nt.links.new(bump.outputs["Normal"], bsdf.inputs["Normal"])
    nt.links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])
    return m


def _mat_byzantine_stained_glass(
    name: str,
    jewel_a: tuple[float, float, float],
    jewel_b: tuple[float, float, float],
    gold_glow: float = 3.2,
    scale: float = 1.15,
) -> bpy.types.Material:
    """Byzantine cathedral stained-glass mosaic with golden filigree leading & jewel luminescence."""
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    nt = m.node_tree
    nt.nodes.clear()
    tc = nt.nodes.new("ShaderNodeTexCoord")

    vor_edge = nt.nodes.new("ShaderNodeTexVoronoi")
    vor_edge.feature = "DISTANCE_TO_EDGE"
    vor_edge.inputs["Scale"].default_value = scale
    vor_edge.inputs["Randomness"].default_value = 0.35

    vor_cell = nt.nodes.new("ShaderNodeTexVoronoi")
    vor_cell.feature = "F1"
    vor_cell.inputs["Scale"].default_value = scale
    vor_cell.inputs["Randomness"].default_value = 0.35

    # Jewel color variation per mosaic cell
    jewel_ramp = nt.nodes.new("ShaderNodeValToRGB")
    jewel_ramp.color_ramp.elements[0].position = 0.15
    jewel_ramp.color_ramp.elements[0].color = (*jewel_a, 1.0)
    e_mid = jewel_ramp.color_ramp.elements.new(0.55)
    e_mid.color = (*jewel_b, 1.0)
    jewel_ramp.color_ramp.elements[2].position = 0.88
    jewel_ramp.color_ramp.elements[2].color = (0.95, 0.68, 0.16, 1.0)  # golden amber mosaic glass

    # Filigree gold edge mask
    edge_ramp = nt.nodes.new("ShaderNodeValToRGB")
    edge_ramp.color_ramp.elements[0].position = 0.0
    edge_ramp.color_ramp.elements[0].color = (1.0, 1.0, 1.0, 1.0)
    edge_ramp.color_ramp.elements[1].position = 0.08
    edge_ramp.color_ramp.elements[1].color = (0.0, 0.0, 0.0, 1.0)

    mix_base = nt.nodes.new("ShaderNodeMix")
    mix_base.data_type = "RGBA"
    mix_base.inputs["B"].default_value = (1.0, 0.78, 0.25, 1.0)

    bump = nt.nodes.new("ShaderNodeBump")
    bump.inputs["Strength"].default_value = 0.45
    bump.inputs["Distance"].default_value = 0.05

    bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")
    bsdf.inputs["Metallic"].default_value = 0.78
    bsdf.inputs["Roughness"].default_value = 0.11
    if "Coat Weight" in bsdf.inputs:
        bsdf.inputs["Coat Weight"].default_value = 1.0
    if "Emission Strength" in bsdf.inputs:
        bsdf.inputs["Emission Strength"].default_value = gold_glow * 0.22

    out = nt.nodes.new("ShaderNodeOutputMaterial")

    nt.links.new(tc.outputs["Object"], vor_edge.inputs["Vector"])
    nt.links.new(tc.outputs["Object"], vor_cell.inputs["Vector"])
    nt.links.new(vor_cell.outputs["Distance"], jewel_ramp.inputs["Fac"])
    nt.links.new(vor_edge.outputs["Distance"], edge_ramp.inputs["Fac"])
    nt.links.new(edge_ramp.outputs["Color"], mix_base.inputs["Factor"])
    nt.links.new(jewel_ramp.outputs["Color"], mix_base.inputs["A"])
    nt.links.new(mix_base.outputs["Result"], bsdf.inputs["Base Color"])
    if "Emission Color" in bsdf.inputs:
        nt.links.new(mix_base.outputs["Result"], bsdf.inputs["Emission Color"])
    nt.links.new(vor_edge.outputs["Distance"], bump.inputs["Height"])
    nt.links.new(bump.outputs["Normal"], bsdf.inputs["Normal"])
    nt.links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])
    return m


def _mat_jewel_column(name: str, deep_rgb: tuple[float, float, float], bright_rgb: tuple[float, float, float]) -> bpy.types.Material:
    """Sculpted Byzantine jewel-crystal column with golden spiral filigree veins and Fresnel glow."""
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    nt = m.node_tree
    nt.nodes.clear()
    tc = nt.nodes.new("ShaderNodeTexCoord")

    wave = nt.nodes.new("ShaderNodeTexWave")
    wave.wave_type = "BANDS"
    wave.bands_direction = "DIAGONAL"
    wave.inputs["Scale"].default_value = 2.8
    wave.inputs["Distortion"].default_value = 3.2

    lw = nt.nodes.new("ShaderNodeLayerWeight")
    lw.inputs["Blend"].default_value = 0.38

    col_ramp = nt.nodes.new("ShaderNodeValToRGB")
    col_ramp.color_ramp.elements[0].position = 0.25
    col_ramp.color_ramp.elements[0].color = (*deep_rgb, 1.0)
    e_mid = col_ramp.color_ramp.elements.new(0.70)
    e_mid.color = (*bright_rgb, 1.0)
    col_ramp.color_ramp.elements[2].position = 0.92
    col_ramp.color_ramp.elements[2].color = (1.0, 0.80, 0.26, 1.0)  # golden filigree highlight

    bump = nt.nodes.new("ShaderNodeBump")
    bump.inputs["Strength"].default_value = 0.35
    bump.inputs["Distance"].default_value = 0.04

    bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")
    bsdf.inputs["Metallic"].default_value = 0.85
    bsdf.inputs["Roughness"].default_value = 0.08
    if "Coat Weight" in bsdf.inputs:
        bsdf.inputs["Coat Weight"].default_value = 1.0
    if "Emission Strength" in bsdf.inputs:
        bsdf.inputs["Emission Strength"].default_value = 0.55

    out = nt.nodes.new("ShaderNodeOutputMaterial")
    nt.links.new(tc.outputs["Object"], wave.inputs["Vector"])
    nt.links.new(wave.outputs["Fac"], col_ramp.inputs["Fac"])
    nt.links.new(col_ramp.outputs["Color"], bsdf.inputs["Base Color"])
    if "Emission Color" in bsdf.inputs:
        nt.links.new(col_ramp.outputs["Color"], bsdf.inputs["Emission Color"])
    nt.links.new(wave.outputs["Fac"], bump.inputs["Height"])
    nt.links.new(bump.outputs["Normal"], bsdf.inputs["Normal"])
    nt.links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])
    return m


# ─────────────────────────────────────────────────────────────────────────────
# SHARED ARCHITECTURAL HELPERS
# ─────────────────────────────────────────────────────────────────────────────
def _add_byzantine_cathedral_floor(radius: float = 65.0, z: float = 0.0) -> None:
    bpy.ops.mesh.primitive_circle_add(vertices=64, radius=radius, fill_type="NGON", location=(0, 0, z))
    floor = bpy.context.active_object
    floor.data.materials.append(_mat_byzantine_marble_floor())

    mat_gold = _mat_byzantine_gold("FloorGoldTrim")
    ring_em = [
        _mat_emissive("FR_Gold", (1.0, 0.74, 0.18), 6.5),
        _mat_emissive("FR_Cyan", (0.04, 0.88, 1.0), 6.5),
        _mat_emissive("FR_Violet", (0.72, 0.25, 1.0), 6.0),
    ]
    for i, r in enumerate([3.2, 6.2, 10.0, 14.5]):
        bpy.ops.mesh.primitive_torus_add(
            major_segments=96, minor_segments=14, major_radius=r, minor_radius=0.055, location=(0, 0, z + 0.03)
        )
        bpy.context.active_object.data.materials.append(mat_gold)
        bpy.ops.mesh.primitive_torus_add(
            major_segments=96, minor_segments=10, major_radius=r + 0.09, minor_radius=0.022, location=(0, 0, z + 0.04)
        )
        bpy.context.active_object.data.materials.append(ring_em[i % len(ring_em)])


def _add_star_dust(count: int = 160, r_min: float = 7.0, r_max: float = 34.0, z_min: float = 0.8, z_max: float = 17.0) -> None:
    mats = [
        _mat_emissive("DustGold", (1.0, 0.78, 0.22), 9.0),
        _mat_emissive("DustCyan", (0.06, 0.92, 1.0), 9.0),
        _mat_emissive("DustAmethyst", (0.78, 0.30, 1.0), 8.0),
    ]
    for i in range(count):
        ang = i * 2.399963229728653
        frac = (i + 0.5) / count
        r = r_min + (r_max - r_min) * math.sqrt(frac)
        z = z_min + (z_max - z_min) * ((math.sin(i * 1.7) + 1.0) * 0.5)
        sz = 0.038 + 0.055 * ((i * 7) % 5) / 5.0
        bpy.ops.mesh.primitive_ico_sphere_add(subdivisions=1, radius=sz, location=(r * math.cos(ang), r * math.sin(ang), z))
        bpy.context.active_object.data.materials.append(mats[i % len(mats)])


def _make_curved_cathedral_wall(
    name: str,
    radius: float,
    arc_deg: float,
    height: float,
    thickness: float,
    z_center: float,
    yaw_deg: float,
    mat_glass: bpy.types.Material,
    mat_gold: bpy.types.Material,
    mat_glow: bpy.types.Material,
    segments: int = 24,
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
    obj.data.materials.append(mat_glass)

    # Ornate Byzantine gold framing pilasters along the concave wall
    for k in range(5):
        a = math.radians(yaw_deg) - half_arc + (2.0 * half_arc) * (k / 4.0)
        rx = (r_in - 0.10) * math.cos(a)
        ry = (r_in - 0.10) * math.sin(a)
        bpy.ops.mesh.primitive_cylinder_add(vertices=10, radius=0.12, depth=height + 0.35, location=(rx, ry, z_center))
        bpy.context.active_object.data.materials.append(mat_gold)
        # Capital & base jewel ring
        for dz in (-half_h, half_h):
            bpy.ops.mesh.primitive_torus_add(
                major_segments=24, minor_segments=10, major_radius=0.18, minor_radius=0.045, location=(rx, ry, z_center + dz)
            )
            bpy.context.active_object.data.materials.append(mat_glow)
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
# SCENE 1: UNFOLDING BYZANTINE-GOLD SPHERE REVEALING THE DUP PRESENTER SYMBOL!
# ─────────────────────────────────────────────────────────────────────────────
def build_bz_01(scene: bpy.types.Scene, frames: int) -> None:
    _add_byzantine_cathedral_floor(radius=65.0, z=0.0)
    _add_star_dust(count=180, r_min=7.5, r_max=34.0, z_min=1.0, z_max=17.0)

    mat_gold = _mat_byzantine_gold("CoreByzGold", roughness=0.14)
    mat_sapphire = _mat_jewel_column("PetalSapphire", (0.02, 0.10, 0.32), (0.06, 0.85, 1.0))
    mat_cyan = _mat_emissive("SymCyan", (0.06, 0.94, 1.0), 12.0)
    mat_gold_glow = _mat_emissive("SymGoldGlow", (1.0, 0.76, 0.20), 11.0)
    mat_ruby = _mat_emissive("SymRuby", (1.0, 0.22, 0.58), 9.5)

    mat_stained_a = _mat_byzantine_stained_glass("StainedSapphire", (0.02, 0.14, 0.42), (0.28, 0.08, 0.52), gold_glow=2.2)
    mat_stained_b = _mat_byzantine_stained_glass("StainedImperial", (0.22, 0.05, 0.36), (0.03, 0.34, 0.42), gold_glow=2.2)

    core_z = 4.6

    # Ornate Byzantine Stained-Glass Cathedral Amphitheater surrounding the sphere
    for i in range(8):
        _make_curved_cathedral_wall(
            name=f"ByzArch_{i}",
            radius=11.5, arc_deg=34.0, height=7.2, thickness=0.22, z_center=4.2, yaw_deg=i * 45.0,
            mat_glass=mat_stained_a if i % 2 == 0 else mat_stained_b,
            mat_gold=mat_gold,
            mat_glow=mat_gold_glow if i % 2 == 0 else mat_cyan,
            segments=18,
        )

    # ── THE UNFOLDING 12-PETAL BYZANTINE-GOLD & SAPPHIRE SPHERE ──
    # Two rings of 6 sculpted curved lotus/iris petals (upper & lower hemisphere) that UNFOLD dramatically!
    bpy.ops.object.empty_add(type="PLAIN_AXES", location=(0, 0, core_z))
    sphere_root = bpy.context.active_object
    sphere_root.rotation_euler = (0, 0, 0)
    sphere_root.keyframe_insert(data_path="rotation_euler", frame=1)
    sphere_root.rotation_euler = (0, 0, math.tau * 0.45)
    sphere_root.keyframe_insert(data_path="rotation_euler", frame=frames)

    for hemi, hemi_sign in [("Upper", 1.0), ("Lower", -1.0)]:
        for p in range(6):
            ang = p * (math.tau / 6.0) + (0.0 if hemi_sign > 0 else math.pi / 6.0)
            # Hinge pivot sits at equator of the sphere (radius 2.2)
            bpy.ops.object.empty_add(type="PLAIN_AXES", location=(0, 0, core_z))
            hinge = bpy.context.active_object
            hinge.parent = sphere_root
            hinge.location = (0, 0, 0)
            hinge.rotation_euler = (0, 0, ang)

            # Petal arm pivots outward around local Y
            bpy.ops.object.empty_add(type="PLAIN_AXES", location=(0, 0, core_z))
            pivot = bpy.context.active_object
            pivot.parent = hinge
            pivot.location = (2.15, 0, 0)

            # Sculpted golden-sapphire faceted petal shield
            bpy.ops.mesh.primitive_ico_sphere_add(subdivisions=2, radius=1.25, location=(0, 0, 0))
            petal = bpy.context.active_object
            petal.parent = pivot
            petal.scale = (0.28, 0.85, 1.55)
            petal.location = (-0.55, 0, hemi_sign * 1.15)
            petal.data.materials.append(mat_sapphire if p % 2 == 0 else mat_gold)

            # Golden filigree rib down the center of each petal
            bpy.ops.mesh.primitive_cylinder_add(vertices=8, radius=0.075, depth=2.6, location=(0, 0, 0))
            rib = bpy.context.active_object
            rib.parent = pivot
            rib.location = (-0.42, 0, hemi_sign * 1.15)
            rib.data.materials.append(mat_gold_glow)

            # Animate UNFOLDING: closed (frames 1..40) -> dramatic bloom open (frames 40..130) -> radiant open (130..frames)
            closed_y = hemi_sign * math.radians(-28.0)
            open_y = hemi_sign * math.radians(68.0)
            pivot.rotation_euler = (0, closed_y, 0)
            pivot.keyframe_insert(data_path="rotation_euler", frame=1)
            pivot.keyframe_insert(data_path="rotation_euler", frame=38)
            pivot.rotation_euler = (0, open_y, 0)
            pivot.keyframe_insert(data_path="rotation_euler", frame=125)
            pivot.rotation_euler = (0, open_y + hemi_sign * math.radians(8.0), 0)
            pivot.keyframe_insert(data_path="rotation_euler", frame=frames)

    # ── INSIDE THE UNFOLDED SPHERE: THE GLOWING SYMBOL OF DUP PRESENTER! ──
    # 1. Central levitating Sapphire-Diamond Optical Lens Prism (Octahedron crystal)
    bpy.ops.mesh.primitive_ico_sphere_add(subdivisions=1, radius=0.92, location=(0, 0, core_z))
    emblem_core = bpy.context.active_object
    emblem_core.scale = (1.0, 1.0, 1.38)
    emblem_core.data.materials.append(mat_cyan)
    emblem_core.rotation_euler = (0, 0, 0)
    emblem_core.keyframe_insert(data_path="rotation_euler", frame=1)
    emblem_core.rotation_euler = (0, 0, math.tau * 2.0)
    emblem_core.keyframe_insert(data_path="rotation_euler", frame=frames)

    # 2. 6 Sculpted Golden Cinema-Aperture Blades orbiting the diamond lens (the DUP Presenter Iris!)
    bpy.ops.object.empty_add(type="PLAIN_AXES", location=(0, 0, core_z))
    iris_root = bpy.context.active_object
    iris_root.rotation_euler = (0, 0, 0)
    iris_root.keyframe_insert(data_path="rotation_euler", frame=1)
    iris_root.rotation_euler = (math.tau * 0.5, math.tau * 0.5, -math.tau * 1.5)
    iris_root.keyframe_insert(data_path="rotation_euler", frame=frames)

    for b in range(6):
        ba = b * (math.tau / 6.0)
        bpy.ops.mesh.primitive_cube_add(size=1.0, location=(0, 0, 0))
        blade = bpy.context.active_object
        blade.parent = iris_root
        blade.scale = (0.14, 0.58, 1.35)
        blade.location = (1.35 * math.cos(ba), 1.35 * math.sin(ba), 0)
        blade.rotation_euler = (0.28, 0.25, ba + 0.55)
        blade.data.materials.append(mat_gold)

    # 3. 3 Counter-rotating Byzantine Golden Astrolabe Rings around the Emblem
    for rad, spd, m_ring in [
        (1.95, (1.0, 0.6, 0.4), mat_gold),
        (2.85, (-0.7, 1.1, 0.3), mat_gold_glow),
        (3.85, (0.4, -0.5, 1.0), mat_gold),
    ]:
        bpy.ops.mesh.primitive_torus_add(
            major_segments=96, minor_segments=18, major_radius=rad, minor_radius=0.075, location=(0, 0, core_z)
        )
        rg = bpy.context.active_object
        rg.data.materials.append(m_ring)
        rg.rotation_euler = (0, 0, 0)
        rg.keyframe_insert(data_path="rotation_euler", frame=1)
        rg.rotation_euler = (math.tau * spd[0], math.tau * spd[1], math.tau * spd[2])
        rg.keyframe_insert(data_path="rotation_euler", frame=frames)

    # 4. Luminous Golden-Cyan Energy Beams radiating from the unfolded symbol!
    for ray_i in range(6):
        ra = ray_i * (math.tau / 6.0)
        bpy.ops.mesh.primitive_cylinder_add(
            vertices=10, radius=0.055, depth=14.0,
            location=(0, 0, core_z),
            rotation=(math.radians(78.0), 0, ra),
        )
        ray = bpy.context.active_object
        ray.data.materials.append(mat_cyan if ray_i % 2 == 0 else mat_gold_glow)
        # Beams ignite as the sphere unfolds (frame 70 -> 130)
        ray.scale = (0.01, 0.01, 0.01)
        ray.keyframe_insert(data_path="scale", frame=1)
        ray.keyframe_insert(data_path="scale", frame=65)
        ray.scale = (1.0, 1.0, 1.0)
        ray.keyframe_insert(data_path="scale", frame=130)

    # Dramatic Byzantine cathedral lighting (disable shadows on fill point lights to avoid EEVEE shadow-buffer overflow)
    for loc, col, energy in [
        ((0, 0, core_z), (0.2, 0.92, 1.0), 3600),
        ((0, 0, core_z + 2.5), (1.0, 0.78, 0.25), 3200),
        ((8, -8, 9), (1.0, 0.72, 0.26), 3400),
        ((-8, 8, 8), (0.62, 0.24, 1.0), 2800),
    ]:
        bpy.ops.object.light_add(type="POINT", location=loc)
        lt = bpy.context.active_object
        lt.data.color = col
        lt.data.energy = energy
        if hasattr(lt.data, "use_shadow"):
            lt.data.use_shadow = False

    # Camera: sweeps around the ornate Byzantine sphere, then dives in close as the 12 petals unfold to reveal the symbol!
    cam, target = _setup_camera_track(scene, (0, 0, core_z))
    cam.data.lens = 24.0
    for f in range(1, frames + 1):
        t = (f - 1) / max(1, frames - 1)
        angle = -math.pi * 0.55 + t * math.tau * 0.95
        radius = 13.8 - 3.6 * math.sin(t * math.pi * 0.85)
        z = 6.6 - 1.6 * math.sin(t * math.pi) + 0.8 * math.cos(t * math.tau)
        cam.location = (radius * math.cos(angle), radius * math.sin(angle), max(2.6, z))
        cam.keyframe_insert(data_path="location", frame=f)


# ─────────────────────────────────────────────────────────────────────────────
# SCENE 2: BYZANTINE CONVEX CRYSTAL COLUMNS & CONCAVE STAINED-GLASS DOMES
# ─────────────────────────────────────────────────────────────────────────────
def build_bz_02(scene: bpy.types.Scene, frames: int) -> None:
    _add_byzantine_cathedral_floor(radius=65.0, z=0.0)
    _add_star_dust(count=160, r_min=10.0, r_max=36.0, z_min=1.0, z_max=18.0)

    mat_gold = _mat_byzantine_gold("ColByzGold", roughness=0.14)
    mat_gold_glow = _mat_emissive("ColGoldGlow", (1.0, 0.76, 0.20), 9.0)
    mat_cyan_glow = _mat_emissive("ColCyanGlow", (0.05, 0.92, 1.0), 9.0)

    # 4 Towering Sculpted Byzantine Convex 3D Columns (34, 26, 12, 10)
    col_specs = [
        (-4.7, 1.5, 8.2, (0.02, 0.14, 0.36), (0.05, 0.92, 1.0)),    # Sapphire (34)
        (-1.55, -0.5, 6.4, (0.02, 0.24, 0.14), (0.06, 0.96, 0.56)), # Emerald (26)
        (1.55, -0.5, 4.3, (0.34, 0.18, 0.02), (1.0, 0.78, 0.18)),   # Imperial Gold (12)
        (4.7, 1.5, 3.4, (0.32, 0.04, 0.18), (1.0, 0.22, 0.62)),     # Imperial Ruby (10)
    ]

    for idx, (x, y, h, deep_rgb, bright_rgb) in enumerate(col_specs):
        mat_col = _mat_jewel_column(f"ByzCol_{idx}", deep_rgb, bright_rgb)
        mat_vein = _mat_emissive(f"ByzVein_{idx}", bright_rgb, 10.0)

        # Fluted 16-sided convex crystal shaft
        bpy.ops.mesh.primitive_cylinder_add(vertices=16, radius=0.94, depth=h, location=(x, y, h * 0.5 + 0.35))
        shaft = bpy.context.active_object
        bev = shaft.modifiers.new("Bevel", "BEVEL")
        bev.width = 0.06
        bev.segments = 2
        shaft.data.materials.append(mat_col)

        # Byzantine sculpted golden base plinth & ornate golden capital
        for cz, r_cap, d_cap in [(0.22, 1.32, 0.42), (h + 0.52, 1.28, 0.36)]:
            bpy.ops.mesh.primitive_cylinder_add(vertices=12, radius=r_cap, depth=d_cap, location=(x, y, cz))
            bpy.context.active_object.data.materials.append(mat_gold)

        # Glowing golden filigree rings banding the column
        for frac in (0.25, 0.5, 0.75):
            bpy.ops.mesh.primitive_torus_add(
                major_segments=48, minor_segments=12, major_radius=1.02, minor_radius=0.055,
                location=(x, y, 0.35 + h * frac),
            )
            bpy.context.active_object.data.materials.append(mat_gold)

        # 6 Vertical glowing crystal ribs hugging the convex shaft
        for v in range(6):
            va = v * (math.tau / 6.0)
            bpy.ops.mesh.primitive_cylinder_add(
                vertices=8, radius=0.042, depth=h * 0.96,
                location=(x + 0.96 * math.cos(va), y + 0.96 * math.sin(va), h * 0.5 + 0.35),
            )
            bpy.context.active_object.data.materials.append(mat_vein)

        # Hovering golden astrolabe crown rotating above each column
        bpy.ops.mesh.primitive_torus_add(
            major_segments=48, minor_segments=14, major_radius=1.18, minor_radius=0.06, location=(x, y, h + 1.25)
        )
        crown = bpy.context.active_object
        crown.data.materials.append(mat_gold)
        crown.rotation_euler = (0.28, 0.0, 0.0)
        crown.keyframe_insert(data_path="rotation_euler", frame=1)
        crown.rotation_euler = (0.28, 0.0, math.tau)
        crown.keyframe_insert(data_path="rotation_euler", frame=frames + 1)

    # Sweeping CONCAVE Byzantine Stained-Glass Cathedral Domes behind & around the columns
    _make_curved_cathedral_wall(
        "ByzDomeBack",
        radius=13.0, arc_deg=120.0, height=9.0, thickness=0.22, z_center=4.6, yaw_deg=90.0,
        mat_glass=_mat_byzantine_stained_glass("DomeStainA", (0.02, 0.14, 0.44), (0.34, 0.08, 0.54), gold_glow=2.4),
        mat_gold=mat_gold, mat_glow=mat_gold_glow, segments=32,
    )
    _make_curved_cathedral_wall(
        "ByzDomeFront",
        radius=13.0, arc_deg=96.0, height=7.2, thickness=0.20, z_center=3.8, yaw_deg=-90.0,
        mat_glass=_mat_byzantine_stained_glass("DomeStainB", (0.26, 0.05, 0.38), (0.03, 0.32, 0.46), gold_glow=2.2),
        mat_gold=mat_gold, mat_glow=mat_cyan_glow, segments=28,
    )

    for loc, col, energy in [
        ((0, -9, 10), (1.0, 0.80, 0.36), 4200),
        ((-8, 6, 9), (0.12, 0.94, 0.65), 3000),
        ((8, 6, 9), (0.68, 0.28, 1.0), 3000),
    ]:
        bpy.ops.object.light_add(type="POINT", location=loc)
        lt = bpy.context.active_object
        lt.data.color = col
        lt.data.energy = energy

    cam, target = _setup_camera_track(scene, (0, 0.4, 4.1))
    cam.data.lens = 24.0
    for f in range(1, frames + 1):
        t = (f - 1) / max(1, frames - 1)
        angle = -math.pi * 0.58 + t * math.tau * 0.95
        radius = 12.4 - 1.8 * math.sin(t * math.pi)
        z = 2.8 + 4.2 * math.sin(t * math.pi) + 0.6 * math.cos(t * math.tau)
        cam.location = (radius * math.cos(angle), radius * math.sin(angle), z)
        cam.keyframe_insert(data_path="location", frame=f)


# ─────────────────────────────────────────────────────────────────────────────
# SCENE 3: FANTASY BYZANTINE-COSMIC NEBULA TUNNEL (6 Glowing Portal Arches)
# ─────────────────────────────────────────────────────────────────────────────
def build_bz_03(scene: bpy.types.Scene, frames: int) -> None:
    mat_gold = _mat_byzantine_gold("TunnelByzGold", roughness=0.14)
    mat_nebula_wall = _mat_byzantine_stained_glass(
        "TunnelStainedNebula", (0.03, 0.08, 0.34), (0.36, 0.06, 0.48), gold_glow=1.9, scale=0.65
    )

    stage_colors = [
        (0.05, 0.92, 1.0),   # 1. JSON Schema
        (0.26, 0.56, 1.0),   # 2. Neural TTS
        (0.75, 0.26, 1.0),   # 3. 3D Optical Core
        (1.0, 0.76, 0.18),   # 4. Music Director Drop
        (1.0, 0.42, 0.14),   # 5. Broadcast -16 LUFS
        (0.08, 0.98, 0.56),  # 6. Media QA Gate PASS
    ]

    spacing = 11.5
    total_len = spacing * (len(stage_colors) + 0.6)

    # Outer sculpted fantasy stained-glass cylindrical cathedral vault surrounding the tunnel!
    bpy.ops.mesh.primitive_cylinder_add(
        vertices=32, radius=5.6, depth=total_len + 16.0,
        location=(0, total_len * 0.42, 0),
        rotation=(math.pi * 0.5, 0, 0),
    )
    vault = bpy.context.active_object
    vault.data.materials.append(mat_nebula_wall)

    for idx, rgb in enumerate(stage_colors):
        y = idx * spacing
        mat_glow = _mat_emissive(f"PortalGlow_{idx}", rgb, 9.0)

        # Ornate Byzantine golden portal ring
        bpy.ops.mesh.primitive_torus_add(
            major_segments=64, minor_segments=18, major_radius=4.6, minor_radius=0.28,
            location=(0, y, 0), rotation=(math.pi * 0.5, 0, 0),
        )
        bpy.context.active_object.data.materials.append(mat_gold)

        # Inner glowing crystal energy halo
        bpy.ops.mesh.primitive_torus_add(
            major_segments=64, minor_segments=12, major_radius=4.05, minor_radius=0.09,
            location=(0, y, 0), rotation=(math.pi * 0.5, 0, 0),
        )
        bpy.context.active_object.data.materials.append(mat_glow)

        # 12 Floating faceted jewel crystal shards orbiting inside each portal
        for b in range(12):
            ang = b * (math.tau / 12.0) + idx * 0.35
            bar_len = 0.55 + 1.05 * ((b + idx) % 4) / 3.0
            bpy.ops.mesh.primitive_ico_sphere_add(
                subdivisions=1, radius=0.24,
                location=(3.45 * math.cos(ang), y, 3.45 * math.sin(ang)),
            )
            shard = bpy.context.active_object
            shard.scale = (bar_len, 0.5, 0.5)
            shard.rotation_euler = (0, ang, 0)
            shard.data.materials.append(mat_glow if b % 2 == 0 else mat_gold)

        bpy.ops.object.light_add(type="POINT", location=(0, y, 0))
        lt = bpy.context.active_object
        lt.data.color = rgb
        lt.data.energy = 3600

    # 6 Helical golden energy conduits & racing star-packets
    for k in range(6):
        ang = k * (math.tau / 6.0)
        bpy.ops.mesh.primitive_cylinder_add(
            vertices=10, radius=0.07, depth=total_len,
            location=(4.35 * math.cos(ang), total_len * 0.42, 4.35 * math.sin(ang)),
            rotation=(math.pi * 0.5, 0, 0),
        )
        bpy.context.active_object.data.materials.append(mat_gold if k % 2 == 0 else _mat_emissive(f"CR_{k}", stage_colors[k], 7.5))

    for p in range(18):
        ang = p * (math.tau / 18.0)
        bpy.ops.mesh.primitive_ico_sphere_add(subdivisions=1, radius=0.14, location=(2.2 * math.cos(ang), -4.0, 2.2 * math.sin(ang)))
        pkt = bpy.context.active_object
        pkt.data.materials.append(_mat_emissive(f"FP_{p}", stage_colors[p % len(stage_colors)], 11.0))
        pkt.location = (2.1 * math.cos(ang), -6.0 + p * 2.8, 2.1 * math.sin(ang))
        pkt.keyframe_insert(data_path="location", frame=1)
        pkt.location = (2.1 * math.cos(ang + 2.4), total_len + p * 2.8, 2.1 * math.sin(ang + 2.4))
        pkt.keyframe_insert(data_path="location", frame=frames)

    bpy.ops.object.camera_add(location=(0, -9.0, 0), rotation=(math.pi * 0.5, 0, 0))
    cam = bpy.context.active_object
    cam.data.lens = 20.0
    cam.data.clip_end = 500.0
    scene.camera = cam
    for f in range(1, frames + 1):
        t = (f - 1) / max(1, frames - 1)
        y = -8.5 + t * (spacing * 5.65)
        x = 0.70 * math.sin(t * math.tau * 1.5)
        z = 0.48 * math.cos(t * math.tau * 2.0)
        roll = math.radians(16.0 * math.sin(t * math.tau * 1.5))
        cam.location = (x, y, z)
        cam.rotation_euler = (math.pi * 0.5 - 0.04 * math.sin(t * math.tau), roll, -0.06 * math.cos(t * math.tau * 1.5))
        cam.keyframe_insert(data_path="location", frame=f)
        cam.keyframe_insert(data_path="rotation_euler", frame=f)


# ─────────────────────────────────────────────────────────────────────────────
# SCENE 4: LIVING ANIMATED VRM CHARACTERS IN BYZANTINE-SCI-FI CATHEDRAL STUDIO
# ─────────────────────────────────────────────────────────────────────────────
def _animate_living_vrm(armature_obj: bpy.types.Object, frames: int, phase: float, is_vrm1: bool) -> None:
    """Drive natural, expressive full-body gestures, breathing, head turns & speaking arm motion."""
    if armature_obj.type != "ARMATURE" or not armature_obj.pose:
        return
    pb = armature_obj.pose.bones
    step = 6  # smooth 5-Hz spline keyframes across the full shot
    sample_frames = list(range(1, frames + 1, step))
    if sample_frames[-1] != frames:
        sample_frames.append(frames)

    for bone in pb:
        bn = bone.name
        bnl = bn.lower()
        bone.rotation_mode = "XYZ"

        is_l_up = bn in ("J_Bip_L_UpperArm", "LeftArm")
        is_r_up = bn in ("J_Bip_R_UpperArm", "RightArm")
        is_l_low = bn in ("J_Bip_L_LowerArm", "LeftForeArm")
        is_r_low = bn in ("J_Bip_R_LowerArm", "RightForeArm")
        is_spine = bnl in ("spine", "j_bip_c_spine", "chest", "j_bip_c_chest")
        is_head = bnl in ("head", "j_bip_c_head")

        if not (is_l_up or is_r_up or is_l_low or is_r_low or is_spine or is_head):
            continue

        for f in sample_frames:
            t_sec = (f - 1) / 30.0
            # Alternate active speaker every ~3.2s so one gestures while the other nods & listens!
            speaking = math.sin(t_sec * 0.95 + phase) > -0.15
            wave_l = math.sin(t_sec * 2.9 + phase)
            wave_r = math.sin(t_sec * 2.9 + phase + 1.8)
            breath = math.sin(t_sec * 2.1 + phase)

            if is_l_up or is_r_up:
                if is_vrm1:
                    drop_sign = -1.0 if is_l_up else 1.0
                    base_drop = 48.0
                else:
                    drop_sign = 1.0 if is_l_up else -1.0
                    base_drop = 62.0
                w = wave_l if is_l_up else wave_r
                lift = (14.0 + 16.0 * max(0.0, w)) if speaking else (3.0 * breath)
                fwd = (18.0 + 16.0 * abs(w)) if speaking else (6.0 + 2.0 * breath)
                bone.rotation_euler = (
                    math.radians(fwd),
                    0.0,
                    drop_sign * math.radians(max(12.0, base_drop - lift)),
                )
            elif is_l_low or is_r_low:
                w = wave_l if is_l_low else wave_r
                bend = (26.0 + 28.0 * max(0.0, w)) if speaking else (12.0 + 4.0 * breath)
                inward = 1.0 if is_l_low else -1.0
                bone.rotation_euler = (math.radians(bend), inward * math.radians(bend * 0.4), 0.0)
            elif is_spine:
                lean = 4.5 if speaking else 1.5
                bone.rotation_euler = (
                    math.radians(lean + 1.6 * breath),
                    math.radians(4.0 * math.sin(t_sec * 1.1 + phase)),
                    math.radians(2.2 * math.sin(t_sec * 0.9 + phase)),
                )
            elif is_head:
                nod = 6.0 * math.sin(t_sec * 3.8 + phase) if speaking else 4.5 * math.sin(t_sec * 1.7 + phase)
                yaw = 12.0 * math.sin(t_sec * 0.85 + phase)
                tilt = 4.0 * math.sin(t_sec * 1.9 + phase)
                bone.rotation_euler = (math.radians(nod), math.radians(yaw), math.radians(tilt))

            bone.keyframe_insert(data_path="rotation_euler", frame=f)


def _import_living_vrm(vrm_path: Path, loc: tuple[float, float, float], yaw_deg: float, target_height: float, frames: int, phase: float, is_vrm1: bool) -> None:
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
            # Also animate subtle VRM mouth/blink shape keys if present!
            if o.data and getattr(o.data, "shape_keys", None):
                kb = o.data.shape_keys.key_blocks
                for kname in kb.keys():
                    kl = kname.lower()
                    if any(m in kl for m in ("blink", "eye_close")):
                        for f in range(1, frames + 1, 3):
                            cyc = ((f / 30.0) + phase) % 3.8
                            kb[kname].value = math.sin((cyc / 0.16) * math.pi) if cyc < 0.16 else 0.0
                            kb[kname].keyframe_insert(data_path="value", frame=f)
                    elif kl in ("aa", "a", "fcl_mth_a", "jawopen"):
                        for f in range(1, frames + 1, 4):
                            t_sec = (f - 1) / 30.0
                            speaking = math.sin(t_sec * 0.95 + phase) > -0.15
                            kb[kname].value = (0.35 + 0.45 * abs(math.sin(t_sec * 7.5 + phase))) if speaking else 0.0
                            kb[kname].keyframe_insert(data_path="value", frame=f)
        elif o.type == "ARMATURE":
            _animate_living_vrm(o, frames, phase=phase, is_vrm1=is_vrm1)

    h = max(0.2, max_z - min_z) if max_z > min_z else 1.6
    scale_f = target_height / h

    bpy.ops.object.empty_add(type="PLAIN_AXES", location=loc)
    holder = bpy.context.active_object
    holder.rotation_euler = (0, 0, math.radians(yaw_deg))
    holder.scale = (scale_f, scale_f, scale_f)
    for r in roots:
        r.parent = holder
        r.location = (r.location.x, r.location.y, r.location.z - min_z)


def build_bz_04(scene: bpy.types.Scene, frames: int) -> None:
    _add_byzantine_cathedral_floor(radius=55.0, z=0.0)
    _add_star_dust(count=130, r_min=6.5, r_max=28.0, z_min=1.0, z_max=11.0)

    mat_gold = _mat_byzantine_gold("StageByzGold", roughness=0.14)
    mat_gold_glow = _mat_emissive("StageGoldGlow", (1.0, 0.76, 0.22), 7.5)
    mat_cyan_glow = _mat_emissive("StageCyanGlow", (0.05, 0.92, 1.0), 7.5)

    # Ornate Byzantine Mosaic Broadcast Dais
    bpy.ops.mesh.primitive_cylinder_add(vertices=64, radius=2.85, depth=0.24, location=(0, 0, 0.12))
    bpy.context.active_object.data.materials.append(_mat_byzantine_marble_floor("DaisByzMarble"))
    bpy.ops.mesh.primitive_torus_add(
        major_segments=64, minor_segments=16, major_radius=2.88, minor_radius=0.075, location=(0, 0, 0.24)
    )
    bpy.context.active_object.data.materials.append(mat_gold)
    bpy.ops.mesh.primitive_torus_add(
        major_segments=64, minor_segments=10, major_radius=2.98, minor_radius=0.025, location=(0, 0, 0.26)
    )
    bpy.context.active_object.data.materials.append(mat_gold_glow)

    # Concave Byzantine Stained-Glass Cathedral Sanctuary Wall behind the hosts
    _make_curved_cathedral_wall(
        "ByzSanctuaryBack",
        radius=7.4, arc_deg=135.0, height=5.8, thickness=0.20, z_center=3.0, yaw_deg=90.0,
        mat_glass=_mat_byzantine_stained_glass("SanctuaryGlass", (0.03, 0.14, 0.42), (0.32, 0.08, 0.50), gold_glow=2.1),
        mat_gold=mat_gold, mat_glow=mat_gold_glow, segments=32,
    )

    # Orbiting golden astrolabe halos around the living hosts
    for idx, (rad, z, tilt, mat_r) in enumerate([
        (3.6, 1.55, 0.15, mat_gold),
        (4.4, 2.45, -0.18, mat_cyan_glow),
    ]):
        bpy.ops.mesh.primitive_torus_add(
            major_segments=96, minor_segments=12, major_radius=rad, minor_radius=0.035, location=(0, 0, z)
        )
        rg = bpy.context.active_object
        rg.data.materials.append(mat_r)
        rg.rotation_euler = (tilt, 0, 0)
        rg.keyframe_insert(data_path="rotation_euler", frame=1)
        rg.rotation_euler = (tilt, 0, math.tau * (1 if idx == 0 else -1))
        rg.keyframe_insert(data_path="rotation_euler", frame=frames + 1)

    # Import BOTH real VRM humanoid characters with full living animation!
    _import_living_vrm(ACTORS_DIR / "alicia-director.vrm", (-0.82, 0.0, 0.24), yaw_deg=162.0, target_height=1.64, frames=frames, phase=0.0, is_vrm1=False)
    _import_living_vrm(ACTORS_DIR / "vrm-architect.vrm", (0.82, 0.0, 0.24), yaw_deg=-18.0, target_height=1.70, frames=frames, phase=2.6, is_vrm1=True)

    # Warm Byzantine gold + crisp studio key + sapphire rim lights
    for loc, col, energy, sz in [
        ((0.0, -4.5, 3.1), (1.0, 0.96, 0.90), 540.0, 3.2),
        ((-3.8, -1.2, 2.8), (0.12, 0.88, 1.0), 460.0, 2.4),
        ((3.8, -1.2, 2.8), (1.0, 0.72, 0.22), 480.0, 2.4),
        ((0.0, 3.6, 3.6), (0.68, 0.28, 1.0), 520.0, 3.2),
    ]:
        bpy.ops.object.light_add(type="AREA", location=loc)
        lt = bpy.context.active_object
        lt.data.color = col
        lt.data.energy = energy
        lt.data.size = sz
        c = lt.constraints.new(type="TRACK_TO")
        bpy.ops.object.empty_add(type="PLAIN_AXES", location=(0, 0, 1.2))
        c.target = bpy.context.active_object
        c.track_axis = "TRACK_NEGATIVE_Z"
        c.up_axis = "UP_Y"

    cam, target = _setup_camera_track(scene, (0, 0, 1.25))
    cam.data.lens = 38.0
    for f in range(1, frames + 1):
        t = (f - 1) / max(1, frames - 1)
        angle = math.radians(-132.0 + 84.0 * t)
        radius = 4.3 - 0.85 * math.sin(t * math.pi)
        z = 1.48 + 0.36 * math.sin(t * math.tau)
        cam.location = (radius * math.cos(angle), radius * math.sin(angle), z)
        cam.keyframe_insert(data_path="location", frame=f)


def main() -> None:
    args = _parse_args()
    t0 = time.time()
    scene = _reset_scene(args.frames, args.samples, args.res_scale)
    {"bz_01": build_bz_01, "bz_02": build_bz_02, "bz_03": build_bz_03, "bz_04": build_bz_04}[args.scene](scene, args.frames)

    out_dir = WORK_DIR / args.scene
    out_dir.mkdir(parents=True, exist_ok=True)
    if args.mode == "still":
        scene.frame_set(args.still_frame)
        still_path = out_dir / f"still_f{args.still_frame:03d}.png"
        scene.render.filepath = str(still_path)
        bpy.ops.render.render(write_still=True)
        print(f"STILL_OK {args.scene} -> {still_path} ({time.time() - t0:.2f}s)")
    else:
        scene.render.filepath = str(out_dir / "frame_")
        bpy.ops.render.render(animation=True)
        print(f"ANIM_OK {args.scene} frames={args.frames} -> {out_dir} ({time.time() - t0:.2f}s)")


if __name__ == "__main__":
    main()
