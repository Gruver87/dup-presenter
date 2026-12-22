"""Build DUP Presenter atelier GLBs in Blender.

Offline only. Each model is authored here, not copied from older emblem GLBs.
Hero meshes use high segment counts, bevels, and named Principled materials.

Run:
  blender --background --python scripts/build_presenter_atelier_models.py
"""
from __future__ import annotations

import math
from pathlib import Path

import bpy

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "public" / "models3d"


def reset() -> None:
    bpy.ops.wm.read_factory_settings(use_empty=True)


def principled(
    name: str,
    color: tuple[float, float, float],
    *,
    metallic: float = 0.0,
    roughness: float = 0.35,
    transmission: float = 0.0,
    emission: tuple[float, float, float] | None = None,
    emission_strength: float = 0.0,
    coat: float = 0.0,
    ior: float = 1.45,
) -> bpy.types.Material:
    mat = bpy.data.materials.new(name)
    mat.use_nodes = True
    bsdf = mat.node_tree.nodes.get("Principled BSDF")
    bsdf.inputs["Base Color"].default_value = (*color, 1.0)
    bsdf.inputs["Metallic"].default_value = metallic
    bsdf.inputs["Roughness"].default_value = roughness
    if "IOR" in bsdf.inputs:
        bsdf.inputs["IOR"].default_value = ior
    if "Transmission Weight" in bsdf.inputs:
        bsdf.inputs["Transmission Weight"].default_value = transmission
    if coat and "Coat Weight" in bsdf.inputs:
        bsdf.inputs["Coat Weight"].default_value = coat
        if "Coat Roughness" in bsdf.inputs:
            bsdf.inputs["Coat Roughness"].default_value = 0.08
    if emission is not None and "Emission Color" in bsdf.inputs:
        bsdf.inputs["Emission Color"].default_value = (*emission, 1.0)
        bsdf.inputs["Emission Strength"].default_value = emission_strength
    return mat


def assign(obj: bpy.types.Object, mat: bpy.types.Material, name: str) -> bpy.types.Object:
    obj.name = name
    if obj.data.materials:
        obj.data.materials[0] = mat
    else:
        obj.data.materials.append(mat)
    return obj


def _active(obj: bpy.types.Object) -> None:
    bpy.ops.object.select_all(action="DESELECT")
    bpy.context.view_layer.objects.active = obj
    obj.select_set(True)


def apply_mods(obj: bpy.types.Object) -> None:
    _active(obj)
    for mod in list(obj.modifiers):
        bpy.ops.object.modifier_apply(modifier=mod.name)
    obj.select_set(False)


def finish(
    obj: bpy.types.Object,
    *,
    bevel: float = 0.0,
    segments: int = 3,
    smooth: bool = True,
) -> None:
    if bevel > 0:
        mod = obj.modifiers.new("atelier_bevel", "BEVEL")
        mod.width = bevel
        mod.segments = segments
        mod.limit_method = "ANGLE"
        apply_mods(obj)
    if smooth:
        _active(obj)
        bpy.ops.object.shade_smooth()
        try:
            bpy.ops.object.shade_smooth_by_angle(angle=math.radians(38))
        except Exception:
            pass
        wn = obj.modifiers.new("atelier_wn", "WEIGHTED_NORMAL")
        wn.keep_sharp = True
        apply_mods(obj)
        obj.select_set(False)


def cut(target: bpy.types.Object, cutter: bpy.types.Object) -> None:
    mod = target.modifiers.new("atelier_cut", "BOOLEAN")
    mod.operation = "DIFFERENCE"
    mod.solver = "EXACT"
    mod.object = cutter
    apply_mods(target)
    bpy.data.objects.remove(cutter, do_unlink=True)


def export_glb(path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    bpy.ops.export_scene.gltf(
        filepath=str(path),
        export_format="GLB",
        export_apply=True,
        export_materials="EXPORT",
        export_yup=True,
    )


def cyl(name: str, mat: bpy.types.Material, radius: float, depth: float, loc, rot=(0.0, 0.0, 0.0), verts: int = 64):
    bpy.ops.mesh.primitive_cylinder_add(radius=radius, depth=depth, vertices=verts, location=loc, rotation=rot)
    obj = assign(bpy.context.active_object, mat, name)
    return obj


def torus(name: str, mat: bpy.types.Material, major: float, minor: float, loc, rot=(0.0, 0.0, 0.0), maj=80, minu=18):
    bpy.ops.mesh.primitive_torus_add(
        major_radius=major,
        minor_radius=minor,
        major_segments=maj,
        minor_segments=minu,
        location=loc,
        rotation=rot,
    )
    return assign(bpy.context.active_object, mat, name)


def cube(name: str, mat: bpy.types.Material, scale, loc, rot=(0.0, 0.0, 0.0)):
    bpy.ops.mesh.primitive_cube_add(size=1.0, location=loc, rotation=rot)
    obj = assign(bpy.context.active_object, mat, name)
    obj.scale = scale
    _active(obj)
    bpy.ops.object.transform_apply(location=False, rotation=False, scale=True)
    obj.select_set(False)
    return obj


def sphere(name: str, mat: bpy.types.Material, radius: float, loc, scale=(1.0, 1.0, 1.0), seg: int = 48):
    bpy.ops.mesh.primitive_uv_sphere_add(radius=radius, segments=seg, ring_count=max(16, seg // 2), location=loc)
    obj = assign(bpy.context.active_object, mat, name)
    obj.scale = scale
    _active(obj)
    bpy.ops.object.transform_apply(location=False, rotation=False, scale=True)
    obj.select_set(False)
    return obj


def cone(name: str, mat: bpy.types.Material, r1: float, r2: float, depth: float, loc, verts: int = 64):
    bpy.ops.mesh.primitive_cone_add(radius1=r1, radius2=r2, depth=depth, vertices=verts, location=loc)
    return assign(bpy.context.active_object, mat, name)


# Lens faces the camera after glTF Y-up: disk lies in XZ, normal along Y.
FACE = (math.radians(90), 0.0, 0.0)


def build_iris() -> None:
    reset()
    brass = principled("brass", (0.78, 0.56, 0.24), metallic=1.0, roughness=0.18, coat=0.35)
    steel = principled("steel", (0.55, 0.58, 0.62), metallic=1.0, roughness=0.22)
    dark = principled("obsidian", (0.025, 0.028, 0.035), metallic=0.65, roughness=0.28)
    glass = principled(
        "lens_glass",
        (0.35, 0.78, 0.95),
        roughness=0.06,
        transmission=0.15,
        ior=1.52,
        coat=1.0,
        emission=(0.25, 0.7, 0.95),
        emission_strength=0.55,
    )
    rubber = principled("grip", (0.04, 0.04, 0.045), metallic=0.05, roughness=0.72)

    barrel = cyl("barrel", dark, 0.78, 0.42, (0.0, 0.0, 0.15), FACE, 96)
    finish(barrel, bevel=0.012, segments=3)
    grip = cyl("focus_grip", rubber, 0.82, 0.16, (0.0, 0.08, 0.15), FACE, 96)
    finish(grip, bevel=0.008, segments=2)
    for i in range(28):
        ang = i * math.tau / 28
        ridge = cube(
            f"grip_ridge_{i}",
            rubber,
            (0.018, 0.05, 0.07),
            (math.cos(ang) * 0.82, 0.08, 0.15 + math.sin(ang) * 0.82),
            (0.0, -ang, 0.0),
        )
        finish(ridge, bevel=0.003, segments=2, smooth=False)

    front = torus("front_ring", brass, 0.8, 0.045, (0.0, -0.24, 0.15), FACE, 96, 20)
    finish(front)
    rear = torus("rear_ring", steel, 0.74, 0.03, (0.0, 0.22, 0.15), FACE, 80, 16)
    finish(rear)

    lens = sphere("front_lens", glass, 0.52, (0.0, -0.2, 0.15), (1.0, 0.22, 1.0), 64)
    finish(lens)
    inner = sphere("inner_lens", glass, 0.34, (0.0, -0.02, 0.15), (1.0, 0.16, 1.0), 48)
    finish(inner)

    for i in range(12):
        ang = i * math.tau / 12
        blade = cube(
            f"iris_blade_{i}",
            steel,
            (0.34, 0.012, 0.11),
            (math.cos(ang) * 0.28, -0.30, 0.15 + math.sin(ang) * 0.28),
            (0.0, -ang, math.radians(18)),
        )
        finish(blade, bevel=0.004, segments=2)

    for i in range(8):
        ang = i * math.tau / 8
        screw = cyl(
            f"mount_screw_{i}",
            brass,
            0.028,
            0.03,
            (math.cos(ang) * 0.7, -0.26, 0.15 + math.sin(ang) * 0.7),
            FACE,
            16,
        )
        finish(screw, bevel=0.003, segments=2)

    foot = cube("foot", dark, (0.7, 0.42, 0.1), (0.0, 0.02, -0.82))
    finish(foot, bevel=0.02, segments=3)
    neck = cyl("foot_neck", steel, 0.12, 0.28, (0.0, 0.02, -0.62), verts=32)
    finish(neck)
    export_glb(OUT / "atelier-presenter-iris.glb")


def build_folio() -> None:
    reset()
    paper = principled("paper", (0.94, 0.9, 0.8), roughness=0.58, coat=0.05)
    cover = principled("cover", (0.28, 0.16, 0.1), roughness=0.42, coat=0.2)
    ink = principled("ink", (0.1, 0.08, 0.07), roughness=0.38)
    gold = principled("gold_spine", (0.8, 0.6, 0.24), metallic=1.0, roughness=0.2, coat=0.4)
    ribbon = principled("ribbon", (0.55, 0.12, 0.14), roughness=0.45)

    board = cube("cover_board", cover, (1.7, 1.15, 0.07), (0.0, 0.0, -0.28))
    finish(board, bevel=0.02, segments=3)
    pages = cube("page_block", paper, (1.58, 1.05, 0.22), (0.02, 0.0, -0.12))
    finish(pages, bevel=0.01, segments=2)
    for i in range(6):
        leaf = cube(
            f"leaf_{i}",
            paper if i % 2 == 0 else ink,
            (1.52, 1.0, 0.012),
            (0.03, 0.01 * i, 0.02 + i * 0.018),
            (0.0, 0.0, math.radians(-2 + i)),
        )
        finish(leaf, bevel=0.004, segments=2, smooth=False)
    top = cube("top_sheet", paper, (1.5, 0.98, 0.014), (0.05, 0.02, 0.16), (0.0, 0.0, math.radians(7)))
    finish(top, bevel=0.004, segments=2, smooth=False)
    spine = cube("spine", gold, (0.08, 1.16, 0.42), (-0.86, 0.0, -0.06))
    finish(spine, bevel=0.012, segments=3)
    band = cube("ribbon", ribbon, (0.07, 1.2, 0.02), (0.15, 0.0, 0.2))
    finish(band, bevel=0.004, segments=2)
    plate = cube("title_plate", gold, (0.55, 0.28, 0.012), (0.15, -0.28, -0.23))
    finish(plate, bevel=0.006, segments=2)
    export_glb(OUT / "atelier-deck-folio.glb")


def build_voice() -> None:
    reset()
    chrome = principled("chrome", (0.84, 0.86, 0.9), metallic=1.0, roughness=0.1, coat=0.5)
    body_mat = principled("body", (0.06, 0.07, 0.09), metallic=0.75, roughness=0.24)
    glow = principled(
        "capsule_glow",
        (0.25, 0.9, 0.95),
        metallic=0.15,
        roughness=0.12,
        emission=(0.25, 0.92, 1.0),
        emission_strength=3.2,
        transmission=0.35,
    )
    dark = principled("grille", (0.03, 0.035, 0.04), metallic=0.8, roughness=0.3)

    body = cyl("mic_body", body_mat, 0.26, 1.05, (0.0, 0.0, 0.15), verts=72)
    finish(body, bevel=0.01, segments=3)
    for i, z in enumerate((-0.15, 0.0, 0.15, 0.3, 0.45)):
        ring = torus(f"grille_ring_{i}", chrome, 0.265, 0.012, (0.0, 0.0, z), maj=64, minu=10)
        finish(ring)
    cap = sphere("capsule", glow, 0.27, (0.0, 0.0, 0.78), (1.0, 1.0, 0.82), 56)
    finish(cap)
    mesh_cap = torus("capsule_rim", chrome, 0.26, 0.02, (0.0, 0.0, 0.66), maj=64, minu=12)
    finish(mesh_cap)
    yoke_l = cube("yoke_left", chrome, (0.04, 0.04, 0.55), (-0.38, 0.0, 0.2))
    yoke_r = cube("yoke_right", chrome, (0.04, 0.04, 0.55), (0.38, 0.0, 0.2))
    finish(yoke_l, bevel=0.008, segments=2)
    finish(yoke_r, bevel=0.008, segments=2)
    hoop = torus("shock_hoop", chrome, 0.4, 0.025, (0.0, 0.0, 0.18), FACE, 72, 12)
    finish(hoop)
    stem = cyl("stem", chrome, 0.045, 0.7, (0.0, 0.0, -0.7), verts=24)
    finish(stem)
    base = cyl("base", dark, 0.46, 0.08, (0.0, 0.0, -1.08), verts=72)
    finish(base, bevel=0.015, segments=3)
    export_glb(OUT / "atelier-voice-capsule.glb")


def build_reel() -> None:
    reset()
    metal = principled("reel_metal", (0.78, 0.8, 0.84), metallic=1.0, roughness=0.16, coat=0.3)
    film = principled("film", (0.07, 0.06, 0.05), roughness=0.4)
    gold = principled("hub_gold", (0.84, 0.64, 0.26), metallic=1.0, roughness=0.16)
    dark = principled("hole", (0.02, 0.02, 0.025), metallic=0.4, roughness=0.35)

    for side, y in (("front", -0.2), ("back", 0.2)):
        disk = cyl(f"flange_{side}", metal, 1.05, 0.055, (0.0, y, 0.2), FACE, 96)
        finish(disk, bevel=0.006, segments=2, smooth=False)
        for i in range(6):
            ang = i * math.tau / 6
            hole = cyl(
                f"cutter_{side}_{i}",
                dark,
                0.16,
                0.12,
                (math.cos(ang) * 0.58, y, 0.2 + math.sin(ang) * 0.58),
                FACE,
                28,
            )
            cut(disk, hole)
            _active(disk)
            bpy.ops.object.mode_set(mode="EDIT")
            bpy.ops.mesh.select_all(action="SELECT")
            bpy.ops.mesh.normals_make_consistent(inside=False)
            bpy.ops.object.mode_set(mode="OBJECT")
            disk.select_set(False)
        rim = torus(f"flange_rim_{side}", gold, 1.02, 0.02, (0.0, y, 0.2), FACE, 96, 12)
        finish(rim)

    hub = cyl("hub", gold, 0.26, 0.46, (0.0, 0.0, 0.2), FACE, 48)
    finish(hub, bevel=0.008, segments=2)
    coil = torus("film_coil", film, 0.7, 0.09, (0.0, 0.0, 0.2), FACE, 96, 16)
    finish(coil)
    for i in range(8):
        ang = i * math.tau / 8
        spoke = cyl(
            f"spoke_{i}",
            gold,
            0.035,
            0.42,
            (math.cos(ang) * 0.42, 0.0, 0.2 + math.sin(ang) * 0.42),
            (0.0, math.radians(90), ang),
            16,
        )
        finish(spoke)
    stand = cube("reel_stand", metal, (0.7, 0.28, 0.08), (0.0, 0.0, -0.95))
    finish(stand, bevel=0.015, segments=3)
    post = cyl("reel_post", metal, 0.05, 0.7, (0.0, 0.0, -0.55), verts=20)
    finish(post)
    export_glb(OUT / "atelier-timeline-reel.glb")


def build_prism() -> None:
    reset()
    glass = principled("prism_glass", (0.78, 0.92, 1.0), roughness=0.015, transmission=1.0, ior=1.6, coat=1.0)
    metal = principled("stand", (0.12, 0.13, 0.15), metallic=0.92, roughness=0.2)
    gold = principled("collar", (0.76, 0.58, 0.24), metallic=1.0, roughness=0.18)

    bpy.ops.mesh.primitive_cylinder_add(radius=0.78, depth=1.35, vertices=3, location=(0.0, 0.0, 0.25), rotation=FACE)
    prism = assign(bpy.context.active_object, glass, "prism_glass")
    finish(prism, bevel=0.025, segments=3, smooth=False)
    base = cyl("prism_base", metal, 0.62, 0.1, (0.0, 0.0, -0.7), verts=64)
    finish(base, bevel=0.018, segments=3)
    collar = torus("prism_collar", gold, 0.42, 0.025, (0.0, 0.0, -0.58), maj=64, minu=12)
    finish(collar)
    foot = cyl("prism_foot", metal, 0.28, 0.16, (0.0, 0.0, -0.82), verts=32)
    finish(foot)
    export_glb(OUT / "atelier-qa-prism.glb")


def build_arch() -> None:
    reset()
    stone = principled("stone", (0.34, 0.28, 0.22), roughness=0.55, coat=0.02)
    glow = principled("inlay", (0.95, 0.74, 0.3), metallic=0.85, roughness=0.18, emission=(1.0, 0.72, 0.28), emission_strength=0.7)
    dark = principled("plinth", (0.22, 0.18, 0.15), roughness=0.4)

    for side, x in (("left", -0.92), ("right", 0.92)):
        col = cyl(f"column_{side}", stone, 0.16, 1.7, (x, 0.0, 0.05), verts=48)
        finish(col, bevel=0.01, segments=2)
        cap = cube(f"capital_{side}", stone, (0.42, 0.42, 0.1), (x, 0.0, 0.95))
        finish(cap, bevel=0.015, segments=3)
        base = cube(f"column_base_{side}", stone, (0.4, 0.4, 0.1), (x, 0.0, -0.85))
        finish(base, bevel=0.015, segments=3)
    arch = torus("arch_stone", stone, 0.92, 0.13, (0.0, 0.0, 0.95), FACE, 96, 20)
    finish(arch)
    inlay = torus("arch_inlay", glow, 0.92, 0.035, (0.0, -0.15, 0.95), FACE, 96, 12)
    finish(inlay)
    key = cube("keystone", glow, (0.16, 0.12, 0.2), (0.0, -0.02, 1.85))
    finish(key, bevel=0.01, segments=2)
    step = cube("step", dark, (2.5, 0.7, 0.1), (0.0, 0.0, -1.05))
    finish(step, bevel=0.02, segments=3)
    step2 = cube("step_upper", stone, (2.15, 0.5, 0.08), (0.0, 0.0, -0.94))
    finish(step2, bevel=0.015, segments=2)
    export_glb(OUT / "atelier-studio-arch.glb")


def build_beacon() -> None:
    reset()
    dark = principled("tower", (0.07, 0.09, 0.14), metallic=0.55, roughness=0.28, coat=0.15)
    glass = principled(
        "lamp_glass",
        (0.18, 0.48, 0.72),
        roughness=0.08,
        transmission=0.2,
        emission=(0.25, 0.65, 0.9),
        emission_strength=0.05,
        ior=1.5,
    )
    brass = principled("band", (0.74, 0.54, 0.22), metallic=1.0, roughness=0.18)
    glow = principled("window", (1.0, 0.82, 0.4), roughness=0.3, emission=(1.0, 0.78, 0.35), emission_strength=2.2)

    tower = cone("tower", dark, 0.52, 0.26, 1.9, (0.0, 0.0, 0.05), 72)
    finish(tower, bevel=0.008, segments=2)
    for i, z in enumerate((-0.45, -0.05, 0.35)):
        band = torus(f"tower_band_{i}", brass, 0.4 - i * 0.04, 0.025, (0.0, 0.0, z), maj=64, minu=12)
        finish(band)
        win = cube(f"window_{i}", glow, (0.08, 0.04, 0.12), (0.0, -0.34 + i * 0.03, z))
        finish(win, bevel=0.004, segments=2)
    gallery = cyl("gallery", dark, 0.4, 0.08, (0.0, 0.0, 0.98), verts=64)
    finish(gallery, bevel=0.01, segments=2)
    rail = torus("gallery_rail", brass, 0.4, 0.018, (0.0, 0.0, 1.08), maj=64, minu=10)
    finish(rail)
    lamp = sphere("lamp", glass, 0.3, (0.0, 0.0, 1.28), seg=56)
    finish(lamp)
    roof = cone("lamp_roof", brass, 0.34, 0.02, 0.28, (0.0, 0.0, 1.62), 48)
    finish(roof, bevel=0.006, segments=2)
    base = cyl("beacon_base", dark, 0.72, 0.14, (0.0, 0.0, -0.98), verts=64)
    finish(base, bevel=0.02, segments=3)
    plinth = cyl("beacon_plinth", dark, 0.86, 0.08, (0.0, 0.0, -1.1), verts=64)
    finish(plinth, bevel=0.015, segments=2)
    export_glb(OUT / "atelier-city-beacon.glb")


def build_crystal() -> None:
    reset()
    glass = principled("crystal", (0.9, 0.74, 0.42), roughness=0.04, transmission=0.95, ior=1.55, coat=0.8)
    core = principled("crystal_core", (1.0, 0.86, 0.5), roughness=0.08, emission=(1.0, 0.8, 0.4), emission_strength=1.4)
    metal = principled("foot", (0.22, 0.16, 0.12), metallic=0.85, roughness=0.24)
    gold = principled("rim", (0.8, 0.6, 0.25), metallic=1.0, roughness=0.18)

    bpy.ops.mesh.primitive_ico_sphere_add(subdivisions=2, radius=0.78, location=(0.0, 0.0, 0.25))
    crystal = assign(bpy.context.active_object, glass, "crystal")
    crystal.scale = (0.72, 0.72, 1.28)
    _active(crystal)
    bpy.ops.object.transform_apply(location=False, rotation=False, scale=True)
    finish(crystal, smooth=False)
    inner = sphere("crystal_core", core, 0.28, (0.0, 0.0, 0.22), (0.7, 0.7, 1.1), 32)
    finish(inner)
    foot = cyl("crystal_foot", metal, 0.46, 0.12, (0.0, 0.0, -0.85), verts=6)
    finish(foot, bevel=0.015, segments=2, smooth=False)
    rim = torus("crystal_rim", gold, 0.4, 0.02, (0.0, 0.0, -0.76), maj=48, minu=10)
    finish(rim)
    export_glb(OUT / "atelier-paper-crystal.glb")


def build_camera() -> None:
    reset()
    body_mat = principled("camera_body", (0.08, 0.085, 0.1), metallic=0.55, roughness=0.32)
    brass = principled("brass", (0.76, 0.56, 0.24), metallic=1.0, roughness=0.18)
    glass = principled("lens_glass", (0.7, 0.88, 0.96), roughness=0.02, transmission=1.0, ior=1.5)
    dark = principled("matte", (0.04, 0.04, 0.045), metallic=0.2, roughness=0.55)

    body = cube("camera_body", body_mat, (1.15, 0.62, 0.72), (0.0, 0.1, 0.15))
    finish(body, bevel=0.03, segments=3)
    grip = cube("camera_grip", dark, (0.28, 0.42, 0.62), (0.62, -0.05, 0.05))
    finish(grip, bevel=0.025, segments=3)
    lens = cyl("camera_lens", dark, 0.28, 0.42, (0.0, -0.42, 0.18), FACE, 64)
    finish(lens, bevel=0.008, segments=2)
    glass_el = sphere("camera_glass", glass, 0.22, (0.0, -0.64, 0.18), (1.0, 0.28, 1.0), 48)
    finish(glass_el)
    ring = torus("camera_ring", brass, 0.29, 0.02, (0.0, -0.55, 0.18), FACE, 64, 12)
    finish(ring)
    view = cube("viewfinder", body_mat, (0.28, 0.22, 0.2), (-0.28, 0.05, 0.58))
    finish(view, bevel=0.015, segments=2)
    dial = cyl("top_dial", brass, 0.08, 0.05, (0.28, 0.05, 0.54), verts=24)
    finish(dial)
    export_glb(OUT / "atelier-cinema-camera.glb")


def build_fresnel() -> None:
    reset()
    metal = principled("housing", (0.12, 0.13, 0.15), metallic=0.8, roughness=0.28)
    brass = principled("yoke", (0.72, 0.54, 0.22), metallic=1.0, roughness=0.2)
    glass = principled(
        "fresnel_glass",
        (1.0, 0.92, 0.7),
        roughness=0.08,
        transmission=0.55,
        emission=(1.0, 0.86, 0.55),
        emission_strength=0.45,
    )
    dark = principled("barn", (0.05, 0.05, 0.055), metallic=0.4, roughness=0.4)

    housing = cyl("fresnel_housing", metal, 0.62, 0.38, (0.0, 0.05, 0.35), FACE, 72)
    finish(housing, bevel=0.012, segments=3)
    lens = cyl("fresnel_lens", glass, 0.5, 0.06, (0.0, -0.16, 0.35), FACE, 72)
    finish(lens)
    for i, rad in enumerate((0.18, 0.3, 0.42)):
        ring = torus(f"fresnel_ring_{i}", glass, rad, 0.012, (0.0, -0.2, 0.35), FACE, 64, 10)
        finish(ring)
    for side, ang in (("left", 28), ("right", -28), ("top", 0)):
        if side == "top":
            barn = cube("barn_top", dark, (0.7, 0.04, 0.28), (0.0, -0.28, 0.78), (math.radians(-35), 0.0, 0.0))
        else:
            x = -0.55 if side == "left" else 0.55
            barn = cube(f"barn_{side}", dark, (0.28, 0.04, 0.62), (x, -0.28, 0.35), (0.0, 0.0, math.radians(ang)))
        finish(barn, bevel=0.008, segments=2)
    yoke = torus("fresnel_yoke", brass, 0.7, 0.03, (0.0, 0.05, 0.35), (0.0, math.radians(90), 0.0), 72, 12)
    finish(yoke)
    stem = cyl("fresnel_stem", metal, 0.045, 0.85, (0.0, 0.15, -0.45), verts=20)
    finish(stem)
    base = cyl("fresnel_base", metal, 0.42, 0.07, (0.0, 0.15, -0.9), verts=48)
    finish(base, bevel=0.012, segments=2)
    export_glb(OUT / "atelier-studio-fresnel.glb")


def build_clapper() -> None:
    reset()
    board_mat = principled("slate", (0.08, 0.08, 0.09), roughness=0.4)
    stripe = principled("stripe", (0.92, 0.92, 0.9), roughness=0.35)
    ink = principled("ink_bar", (0.05, 0.05, 0.05), roughness=0.4)
    metal = principled("hinge", (0.7, 0.72, 0.75), metallic=1.0, roughness=0.18)

    board = cube("clapper_board", board_mat, (1.5, 0.08, 1.05), (0.0, 0.0, 0.0))
    finish(board, bevel=0.015, segments=2)
    arm = cube("clapper_arm", board_mat, (1.5, 0.07, 0.22), (0.0, -0.02, 0.62), (math.radians(-18), 0.0, 0.0))
    finish(arm, bevel=0.01, segments=2)
    for i in range(6):
        mark = cube(
            f"stripe_{i}",
            stripe if i % 2 == 0 else ink,
            (0.18, 0.02, 0.16),
            (-0.6 + i * 0.24, -0.06, 0.62),
            (math.radians(-18), 0.0, math.radians(18)),
        )
        finish(mark, smooth=False)
    hinge = cyl("clapper_hinge", metal, 0.05, 0.12, (-0.72, 0.0, 0.5), (0.0, math.radians(90), 0.0), 20)
    finish(hinge)
    for i, z in enumerate((0.22, 0.0, -0.22)):
        line = cube(f"slate_line_{i}", stripe, (1.15, 0.012, 0.025), (0.05, -0.045, z))
        finish(line, smooth=False)
    export_glb(OUT / "atelier-clapper.glb")


def build_waveform() -> None:
    reset()
    metal = principled("wave_metal", (0.7, 0.78, 0.86), metallic=1.0, roughness=0.16, coat=0.3)
    glow = principled("wave_glow", (0.2, 0.85, 0.95), metallic=0.2, roughness=0.2, emission=(0.2, 0.9, 1.0), emission_strength=2.0)
    dark = principled("wave_base", (0.06, 0.07, 0.09), metallic=0.6, roughness=0.3)

    base = cube("wave_base", dark, (2.2, 0.45, 0.08), (0.0, 0.0, -0.85))
    finish(base, bevel=0.015, segments=2)
    for i in range(17):
        x = -1.0 + i * 0.125
        h = 0.25 + 0.7 * abs(math.sin(i * 0.7))
        bar = cube(f"wave_bar_{i}", glow if i % 3 == 0 else metal, (0.06, 0.08, h), (x, 0.0, -0.75 + h * 0.5))
        finish(bar, bevel=0.008, segments=2)
    rail = cube("wave_rail", metal, (2.15, 0.04, 0.04), (0.0, 0.0, -0.72))
    finish(rail, bevel=0.006, segments=2)
    export_glb(OUT / "atelier-waveform.glb")


def build_palette() -> None:
    reset()
    wood = principled("palette_wood", (0.45, 0.28, 0.16), roughness=0.48)
    colors = (
        (0.85, 0.18, 0.22),
        (0.95, 0.55, 0.15),
        (0.95, 0.82, 0.2),
        (0.25, 0.7, 0.35),
        (0.15, 0.45, 0.85),
        (0.45, 0.25, 0.75),
    )
    board = cyl("palette_board", wood, 0.95, 0.06, (0.0, 0.0, 0.1), FACE, 72)
    finish(board, bevel=0.01, segments=2)
    hole = cyl("palette_hole_cut", wood, 0.16, 0.12, (0.42, 0.0, -0.35), FACE, 28)
    cut(board, hole)
    for i, col in enumerate(colors):
        ang = math.radians(200) + i * math.radians(28)
        paint = principled(f"paint_{i}", col, roughness=0.28, coat=0.45)
        dab = sphere(
            f"paint_dab_{i}",
            paint,
            0.13,
            (math.cos(ang) * 0.62, -0.06, 0.1 + math.sin(ang) * 0.62),
            (1.0, 0.35, 1.0),
            28,
        )
        finish(dab)
    export_glb(OUT / "atelier-color-palette.glb")


def build_seal() -> None:
    reset()
    wax = principled("wax", (0.55, 0.08, 0.1), roughness=0.32, coat=0.5)
    gold = principled("seal_gold", (0.82, 0.62, 0.24), metallic=1.0, roughness=0.18, coat=0.3)
    dark = principled("stamp", (0.12, 0.08, 0.06), metallic=0.4, roughness=0.35)

    blob = cyl("wax_blob", wax, 0.62, 0.12, (0.0, 0.0, -0.15), verts=64)
    finish(blob, bevel=0.03, segments=4)
    emblem = cyl("seal_emblem", gold, 0.38, 0.05, (0.0, 0.0, -0.05), verts=48)
    finish(emblem, bevel=0.008, segments=2)
    ring = torus("seal_ring", gold, 0.4, 0.025, (0.0, 0.0, -0.04), maj=64, minu=12)
    finish(ring)
    handle = cyl("stamp_handle", dark, 0.09, 0.62, (0.95, 0.15, 0.28), verts=28)
    finish(handle, bevel=0.01, segments=2)
    knob = sphere("stamp_knob", gold, 0.13, (0.95, 0.15, 0.66), seg=32)
    finish(knob)
    stamp_foot = cyl("stamp_foot", gold, 0.16, 0.08, (0.95, 0.15, -0.08), verts=28)
    finish(stamp_foot, bevel=0.008, segments=2)
    export_glb(OUT / "atelier-proof-seal.glb")


def build_easel() -> None:
    reset()
    wood = principled("easel_wood", (0.42, 0.27, 0.15), roughness=0.5)
    paper = principled("story_paper", (0.95, 0.93, 0.88), roughness=0.55)
    ink = principled("story_ink", (0.15, 0.16, 0.18), roughness=0.4)
    brass = principled("clip", (0.75, 0.58, 0.24), metallic=1.0, roughness=0.2)

    for side, x in (("left", -0.55), ("right", 0.55)):
        leg = cube(f"leg_{side}", wood, (0.07, 0.07, 1.7), (x, 0.15, 0.0), (math.radians(8), 0.0, 0.0))
        finish(leg, bevel=0.01, segments=2)
    back = cube("leg_back", wood, (0.07, 0.07, 1.55), (0.0, -0.45, -0.05), (math.radians(-16), 0.0, 0.0))
    finish(back, bevel=0.01, segments=2)
    tray = cube("tray", wood, (1.35, 0.16, 0.05), (0.0, 0.05, -0.35))
    finish(tray, bevel=0.01, segments=2)
    sheet = cube("story_sheet", paper, (1.15, 0.04, 0.85), (0.0, 0.02, 0.25), (math.radians(8), 0.0, 0.0))
    finish(sheet, bevel=0.006, segments=2, smooth=False)
    for i, (x, z) in enumerate(((-0.28, 0.38), (0.28, 0.38), (-0.28, 0.08), (0.28, 0.08))):
        frame = cube(f"story_frame_{i}", ink, (0.42, 0.02, 0.26), (x, -0.01, z), (math.radians(8), 0.0, 0.0))
        finish(frame, smooth=False)
    clip = cube("sheet_clip", brass, (0.16, 0.04, 0.06), (0.0, -0.02, 0.68))
    finish(clip, bevel=0.006, segments=2)
    export_glb(OUT / "atelier-storyboard-easel.glb")


def build_gimbal() -> None:
    reset()
    metal = principled("gimbal_metal", (0.72, 0.75, 0.8), metallic=1.0, roughness=0.16, coat=0.25)
    dark = principled("gimbal_dark", (0.07, 0.08, 0.1), metallic=0.6, roughness=0.28)
    glow = principled("gimbal_core", (0.3, 0.85, 1.0), roughness=0.15, emission=(0.25, 0.85, 1.0), emission_strength=2.2)

    outer = torus("gimbal_outer", metal, 0.95, 0.045, (0.0, 0.0, 0.2), FACE, 96, 16)
    finish(outer)
    mid = torus("gimbal_mid", metal, 0.7, 0.035, (0.0, 0.0, 0.2), (0.0, math.radians(90), 0.0), 88, 14)
    finish(mid)
    inner = torus("gimbal_inner", metal, 0.46, 0.03, (0.0, 0.0, 0.2), (math.radians(90), 0.0, math.radians(25)), 80, 12)
    finish(inner)
    core = sphere("gimbal_core", glow, 0.16, (0.0, 0.0, 0.2), seg=36)
    finish(core)
    stem = cyl("gimbal_stem", dark, 0.05, 0.7, (0.0, 0.0, -0.7), verts=20)
    finish(stem)
    base = cyl("gimbal_base", dark, 0.4, 0.08, (0.0, 0.0, -1.08), verts=48)
    finish(base, bevel=0.012, segments=2)
    export_glb(OUT / "atelier-camera-gimbal.glb")


def main() -> None:
    builders = (
        build_iris,
        build_folio,
        build_voice,
        build_reel,
        build_prism,
        build_arch,
        build_beacon,
        build_crystal,
        build_camera,
        build_fresnel,
        build_clapper,
        build_waveform,
        build_palette,
        build_seal,
        build_easel,
        build_gimbal,
    )
    for builder in builders:
        builder()
        print(f"[atelier] built {builder.__name__}", flush=True)
    print(f"[atelier] wrote {len(builders)} models to {OUT}", flush=True)


if __name__ == "__main__":
    main()
