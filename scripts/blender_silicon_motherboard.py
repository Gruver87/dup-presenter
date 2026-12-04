"""
Blender 5.x headless: textured Presenter silicon motherboard → GLB + EEVEE stills.

Uses CC0 ambientCG plastics/metals + procedural IC/PCB maps under
public/cinema/silicon_inside/textures/.

Run:
  blender --background --python scripts/blender_silicon_motherboard.py
"""
from __future__ import annotations

import math
import sys
from pathlib import Path

import bpy

SCRIPT = Path(__file__).resolve() if "__file__" in dir() else Path(sys.argv[-1]).resolve()
ROOT = SCRIPT.parents[1]
OUT_DIR = ROOT / "public" / "cinema" / "silicon_inside"
TEX = OUT_DIR / "textures"
OUT_DIR.mkdir(parents=True, exist_ok=True)


def clear_scene() -> None:
    bpy.ops.object.select_all(action="SELECT")
    bpy.ops.object.delete(use_global=False)
    for block in (bpy.data.meshes, bpy.data.materials, bpy.data.curves, bpy.data.cameras, bpy.data.lights, bpy.data.images):
        for b in list(block):
            block.remove(b)


def load_img(path: Path):
    if not path.is_file():
        return None
    img = bpy.data.images.load(str(path))
    img.colorspace_settings.name = "sRGB" if "Normal" not in path.name and "normal" not in path.name and "Rough" not in path.name and "Metal" not in path.name and "nor_" not in path.name else "Non-Color"
    if "Color" in path.name or "diff" in path.name or "marking" in path.name or "pcb_" in path.name or "die" in path.name or "sapphire" in path.name:
        img.colorspace_settings.name = "sRGB"
    else:
        img.colorspace_settings.name = "Non-Color"
    return img


def principled(mat):
    for n in mat.node_tree.nodes:
        if n.type == "BSDF_PRINCIPLED":
            return n
    return mat.node_tree.nodes.get("Principled BSDF")


def link(nt, a, b):
    nt.links.new(a, b)


def pbr_material(
    name: str,
    color_path: Path | None,
    *,
    normal_path: Path | None = None,
    rough_path: Path | None = None,
    metal_path: Path | None = None,
    overlay_path: Path | None = None,
    scratch_normal: Path | None = None,
    metallic: float = 0.2,
    roughness: float = 0.4,
    emission: float = 0.0,
    emission_color=(1, 1, 1, 1),
    scale: float = 1.0,
    coat: float = 0.35,
    coat_rough: float = 0.12,
):
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    nt = m.node_tree
    for n in list(nt.nodes):
        if n.type not in {"BSDF_PRINCIPLED", "OUTPUT_MATERIAL"}:
            nt.nodes.remove(n)
    bsdf = principled(m)
    out = None
    for n in nt.nodes:
        if n.type == "OUTPUT_MATERIAL":
            out = n
            break
    texcoord = nt.nodes.new("ShaderNodeTexCoord")
    mapping = nt.nodes.new("ShaderNodeMapping")
    mapping.inputs["Scale"].default_value = (scale, scale, scale)
    link(nt, texcoord.outputs["UV"], mapping.inputs["Vector"])
    # Secondary mapping for micro-scratches (higher frequency)
    mapping_s = nt.nodes.new("ShaderNodeMapping")
    mapping_s.inputs["Scale"].default_value = (scale * 3.2, scale * 3.2, scale * 3.2)
    link(nt, texcoord.outputs["UV"], mapping_s.inputs["Vector"])

    def tex_node(img, label: str, map_node=mapping):
        n = nt.nodes.new("ShaderNodeTexImage")
        n.image = img
        n.label = label
        link(nt, map_node.outputs["Vector"], n.inputs["Vector"])
        return n

    base = None
    if color_path and color_path.is_file():
        img = load_img(color_path)
        if img:
            base = tex_node(img, "Color")
    if overlay_path and overlay_path.is_file():
        oimg = load_img(overlay_path)
        if oimg:
            ov = tex_node(oimg, "Overlay")
            mix = nt.nodes.new("ShaderNodeMix")
            mix.data_type = "RGBA"
            mix.inputs["Factor"].default_value = 0.72
            if base:
                link(nt, base.outputs["Color"], mix.inputs["A"])
            else:
                mix.inputs["A"].default_value = (0.05, 0.05, 0.06, 1)
            link(nt, ov.outputs["Color"], mix.inputs["B"])
            link(nt, mix.outputs["Result"], bsdf.inputs["Base Color"])
        elif base:
            link(nt, base.outputs["Color"], bsdf.inputs["Base Color"])
    elif base:
        link(nt, base.outputs["Color"], bsdf.inputs["Base Color"])

    if "Metallic" in bsdf.inputs:
        bsdf.inputs["Metallic"].default_value = metallic
    if "Roughness" in bsdf.inputs:
        bsdf.inputs["Roughness"].default_value = roughness
    if metal_path and metal_path.is_file():
        mimg = load_img(metal_path)
        if mimg and "Metallic" in bsdf.inputs:
            mn = tex_node(mimg, "Metalness")
            link(nt, mn.outputs["Color"], bsdf.inputs["Metallic"])
    if rough_path and rough_path.is_file():
        rimg = load_img(rough_path)
        if rimg and "Roughness" in bsdf.inputs:
            rn = tex_node(rimg, "Roughness")
            link(nt, rn.outputs["Color"], bsdf.inputs["Roughness"])

    # Clearcoat / Coat — epoxy & metal sheen (Blender 4+/5 Principled)
    for coat_key, val in (("Coat Weight", coat), ("Clearcoat", coat), ("Coat Roughness", coat_rough), ("Clearcoat Roughness", coat_rough)):
        if coat_key in bsdf.inputs:
            bsdf.inputs[coat_key].default_value = val
    if "Specular IOR Level" in bsdf.inputs:
        bsdf.inputs["Specular IOR Level"].default_value = 0.55

    nmap_main = None
    if normal_path and normal_path.is_file():
        nimg = load_img(normal_path)
        if nimg:
            nn = tex_node(nimg, "Normal")
            nmap_main = nt.nodes.new("ShaderNodeNormalMap")
            link(nt, nn.outputs["Color"], nmap_main.inputs["Color"])
    scratch = scratch_normal if scratch_normal and scratch_normal.is_file() else (TEX / "micro_scratch_normal.jpg")
    if scratch.is_file():
        simg = load_img(scratch)
        if simg:
            sn = tex_node(simg, "ScratchN", mapping_s)
            nmap_s = nt.nodes.new("ShaderNodeNormalMap")
            nmap_s.inputs["Strength"].default_value = 0.35
            link(nt, sn.outputs["Color"], nmap_s.inputs["Color"])
            if nmap_main:
                # Mix base normal with micro-scratches
                mixn = nt.nodes.new("ShaderNodeMix")
                mixn.data_type = "VECTOR"
                mixn.inputs["Factor"].default_value = 0.45
                link(nt, nmap_main.outputs["Normal"], mixn.inputs["A"])
                link(nt, nmap_s.outputs["Normal"], mixn.inputs["B"])
                link(nt, mixn.outputs["Result"], bsdf.inputs["Normal"])
            else:
                link(nt, nmap_s.outputs["Normal"], bsdf.inputs["Normal"])
    elif nmap_main:
        link(nt, nmap_main.outputs["Normal"], bsdf.inputs["Normal"])

    if emission > 0:
        if "Emission Color" in bsdf.inputs:
            bsdf.inputs["Emission Color"].default_value = emission_color
        if "Emission Strength" in bsdf.inputs:
            bsdf.inputs["Emission Strength"].default_value = emission

    if out is None:
        out = nt.nodes.new("ShaderNodeOutputMaterial")
    link(nt, bsdf.outputs["BSDF"], out.inputs["Surface"])
    m.diffuse_color = emission_color if emission > 0 else (0.2, 0.2, 0.2, 1)
    return m


def uv_unwrap(obj) -> None:
    bpy.context.view_layer.objects.active = obj
    obj.select_set(True)
    bpy.ops.object.mode_set(mode="EDIT")
    bpy.ops.mesh.select_all(action="SELECT")
    try:
        bpy.ops.uv.smart_project(angle_limit=math.radians(66), island_margin=0.02)
    except Exception:
        bpy.ops.uv.unwrap(method="ANGLE_BASED", margin=0.02)
    bpy.ops.object.mode_set(mode="OBJECT")
    obj.select_set(False)


def bevel(obj, width: float = 0.02, segments: int = 3) -> None:
    """Industrial edge break — kills the toy-cube look."""
    bpy.context.view_layer.objects.active = obj
    obj.select_set(True)
    try:
        bpy.ops.object.modifier_add(type="BEVEL")
        mod = obj.modifiers[-1]
        mod.width = width
        mod.segments = segments
        mod.limit_method = "ANGLE"
        mod.angle_limit = math.radians(30)
        bpy.ops.object.modifier_apply(modifier=mod.name)
    except Exception as e:
        print("bevel skip", obj.name, e)
    obj.select_set(False)


def shade_smooth(obj) -> None:
    try:
        bpy.context.view_layer.objects.active = obj
        obj.select_set(True)
        bpy.ops.object.shade_smooth()
        if hasattr(obj.data, "use_auto_smooth"):
            obj.data.use_auto_smooth = True
            obj.data.auto_smooth_angle = math.radians(60)
        obj.select_set(False)
    except Exception:
        pass


def add_box(name: str, loc, scale, material, *, do_bevel: float | None = 0.018):
    bpy.ops.mesh.primitive_cube_add(location=loc)
    obj = bpy.context.active_object
    obj.name = name
    obj.scale = scale
    bpy.ops.object.transform_apply(location=False, rotation=False, scale=True)
    obj.data.materials.clear()
    obj.data.materials.append(material)
    if do_bevel and do_bevel > 0:
        bevel(obj, width=do_bevel, segments=3)
    uv_unwrap(obj)
    shade_smooth(obj)
    return obj


def add_cylinder(name: str, loc, radius, depth, material, vertices: int = 24):
    bpy.ops.mesh.primitive_cylinder_add(vertices=vertices, radius=radius, depth=depth, location=loc)
    obj = bpy.context.active_object
    obj.name = name
    obj.data.materials.clear()
    obj.data.materials.append(material)
    bevel(obj, width=min(0.012, radius * 0.15), segments=2)
    uv_unwrap(obj)
    shade_smooth(obj)
    return obj


def add_heatsink(name: str, loc, footprint, material, fins: int = 7):
    """Fin stack heatsink — denser silhouette for macro cinema."""
    fx, fy, fz = footprint
    base = add_box(f"{name}_BASE", loc, (fx, fy, fz * 0.22), material, do_bevel=0.01)
    for i in range(fins):
        t = (i + 0.5) / fins
        x = loc[0] - fx + t * fx * 2
        add_box(
            f"{name}_FIN_{i}",
            (x, loc[1], loc[2] + fz * 0.55),
            (fx * 0.07, fy * 0.92, fz * 0.55),
            material,
            do_bevel=0.004,
        )
    return base


def add_curve_trace(name: str, points, material, bevel: float = 0.014):
    curve = bpy.data.curves.new(name, type="CURVE")
    curve.dimensions = "3D"
    curve.bevel_depth = bevel
    curve.bevel_resolution = 4
    spline = curve.splines.new("BEZIER")
    spline.bezier_points.add(len(points) - 1)
    for i, p in enumerate(points):
        bp = spline.bezier_points[i]
        bp.co = p
        bp.handle_left_type = "AUTO"
        bp.handle_right_type = "AUTO"
    obj = bpy.data.objects.new(name, curve)
    bpy.context.collection.objects.link(obj)
    obj.data.materials.append(material)
    return obj


def build_board() -> None:
    plastic_color = TEX / "plastic_epoxy" / "Plastic013A_1K-JPG_Color.jpg"
    plastic_n = TEX / "plastic_epoxy" / "Plastic013A_1K-JPG_NormalGL.jpg"
    plastic_r = TEX / "plastic_epoxy" / "Plastic013A_1K-JPG_Roughness.jpg"
    metal_color = TEX / "metal064" / "Metal064_1K-JPG_Color.jpg"
    if not metal_color.is_file():
        metal_color = TEX / "metal_lid" / "Metal027_1K-JPG_Color.jpg"
    metal_n = TEX / "metal064" / "Metal064_1K-JPG_NormalGL.jpg"
    if not metal_n.is_file():
        metal_n = TEX / "metal_lid" / "Metal027_1K-JPG_NormalGL.jpg"
    metal_r = TEX / "metal064" / "Metal064_1K-JPG_Roughness.jpg"
    if not metal_r.is_file():
        metal_r = TEX / "metal_lid" / "Metal027_1K-JPG_Roughness.jpg"
    metal_m = TEX / "metal064" / "Metal064_1K-JPG_Metalness.jpg"
    if not metal_m.is_file():
        metal_m = TEX / "metal_lid" / "Metal027_1K-JPG_Metalness.jpg"
    pcb_color = TEX / "pcb_green_traces.jpg"
    pcb_n = TEX / "pcb_normal.jpg"
    ic_a = TEX / "ic_photo_top.jpg"
    if not ic_a.is_file():
        ic_a = TEX / "ic_top_marking.jpg"
    ic_b = TEX / "ic_photo_top_b.jpg"
    if not ic_b.is_file():
        ic_b = TEX / "ic_top_marking_b.jpg"
    ic_n = TEX / "ic_photo_top_n.jpg"
    die = TEX / "silicon_die_laser.jpg"
    if not die.is_file():
        die = TEX / "silicon_die.jpg"
    die_n = TEX / "silicon_die_laser_n.jpg"
    sap = TEX / "sapphire_circuit.jpg"
    ph_diff = TEX / "ph_metal_plate_diff.jpg"

    pcb = pbr_material(
        "PCB_Textured",
        pcb_color,
        normal_path=pcb_n,
        metallic=0.18,
        roughness=0.52,
        scale=2.8,
        emission=0.08,
        emission_color=(0.05, 0.22, 0.12, 1),
    )
    epoxy_a = pbr_material(
        "IC_Epoxy_A",
        ic_a,
        normal_path=ic_n if ic_n.is_file() else plastic_n,
        rough_path=plastic_r,
        metallic=0.08,
        roughness=0.42,
        scale=1.0,
        coat=0.65,
        coat_rough=0.08,
    )
    epoxy_b = pbr_material(
        "IC_Epoxy_B",
        ic_b,
        normal_path=ic_n if ic_n.is_file() else plastic_n,
        rough_path=plastic_r,
        metallic=0.08,
        roughness=0.4,
        scale=1.0,
        coat=0.7,
        coat_rough=0.07,
    )
    die_mat = pbr_material(
        "SiliconDie",
        die,
        normal_path=die_n if die_n.is_file() else None,
        metallic=0.55,
        roughness=0.16,
        emission=0.7,
        emission_color=(0.45, 0.3, 0.85, 1),
        scale=1.0,
        coat=0.85,
        coat_rough=0.04,
    )
    lid = pbr_material(
        "MetalLid",
        metal_color if metal_color.is_file() else ph_diff,
        normal_path=metal_n,
        rough_path=metal_r,
        metal_path=metal_m,
        metallic=1.0,
        roughness=0.14,
        scale=1.6,
        emission=0.25,
        emission_color=(1.0, 0.78, 0.3, 1),
        coat=0.45,
        coat_rough=0.1,
    )
    copper = pbr_material(
        "CopperTrace",
        metal_color,
        metallic=1.0,
        roughness=0.28,
        emission=2.2,
        emission_color=(1.0, 0.45, 0.1, 1),
        scale=3.0,
    )
    cyan_cap = pbr_material(
        "CapCyan",
        sap if sap.is_file() else plastic_color,
        metallic=0.2,
        roughness=0.3,
        emission=1.4,
        emission_color=(0.2, 0.8, 1.0, 1),
        scale=2.0,
    )
    gold_cap = pbr_material(
        "CapGold",
        metal_color,
        metallic=1.0,
        roughness=0.2,
        emission=1.6,
        emission_color=(1.0, 0.75, 0.2, 1),
        scale=2.0,
    )

    add_box("Motherboard", (0, 0, 0), (6.5, 4.2, 0.08), pcb, do_bevel=0.03)

    # Dense electrolytic / ceramic caps
    for i in range(28):
        x = -5.6 + (i % 10) * 1.15
        y = -3.5 + (i // 10) * 3.4
        h = 0.28 + (i % 5) * 0.05
        add_cylinder(f"Cap_{i}", (x, y, 0.12 + h * 0.5), 0.11 + (i % 3) * 0.02, h, cyan_cap if i % 2 == 0 else gold_cap, 20)

    # SMD resistor / MLCC carpet (micro density)
    smd = pbr_material(
        "SMD_Body",
        plastic_color,
        normal_path=plastic_n,
        rough_path=plastic_r,
        metallic=0.05,
        roughness=0.55,
        scale=4.0,
    )
    for i in range(60):
        x = -5.8 + (i % 12) * 1.0 + (0.15 if (i // 12) % 2 else 0)
        y = -2.8 + (i // 12) * 1.15
        add_box(f"SMD_{i}", (x, y, 0.12), (0.18, 0.08, 0.04), smd if i % 3 else gold_cap, do_bevel=0.008)

    chips = [
        ("CHIP_BOOT", (-4.2, 2.0, 0.28), (0.9, 0.7, 0.18), epoxy_a),
        ("CHIP_IDEA", (-2.0, 2.2, 0.32), (1.1, 0.8, 0.22), epoxy_b),
        ("CHIP_JSON", (0.3, 2.0, 0.28), (1.0, 0.7, 0.18), epoxy_a),
        ("CHIP_DOCTOR", (2.5, 1.6, 0.3), (1.2, 0.85, 0.2), epoxy_b),
        ("CHIP_TTS", (-3.5, -0.2, 0.35), (1.4, 1.0, 0.25), epoxy_a),
        ("CHIP_REMOTION", (0.0, -0.4, 0.4), (1.8, 1.2, 0.28), epoxy_b),
        ("CHIP_QA", (3.2, -0.2, 0.32), (1.2, 0.9, 0.22), epoxy_a),
        ("CHIP_MP4", (4.6, -2.0, 0.3), (1.0, 0.7, 0.2), epoxy_b),
    ]
    laser_mat = pbr_material(
        "LaserHead",
        metal_color if metal_color.is_file() else ph_diff,
        metallic=1.0,
        roughness=0.15,
        emission=4.5,
        emission_color=(1.0, 0.35, 0.05, 1),
        scale=2.0,
    )
    solder = pbr_material(
        "SolderBall",
        metal_color if metal_color.is_file() else ph_diff,
        metallic=1.0,
        roughness=0.25,
        emission=0.4,
        emission_color=(0.85, 0.85, 0.9, 1),
        scale=4.0,
    )
    lead_mat = pbr_material(
        "LeadFrame",
        metal_color if metal_color.is_file() else ph_diff,
        normal_path=metal_n,
        rough_path=metal_r,
        metal_path=metal_m,
        metallic=1.0,
        roughness=0.22,
        scale=5.0,
        emission=0.15,
        emission_color=(1.0, 0.85, 0.45, 1),
    )

    for idx, (name, loc, scale, m) in enumerate(chips):
        body = add_box(name, loc, scale, m, do_bevel=0.035)
        top_mat = epoxy_a if idx % 2 == 0 else epoxy_b
        top = add_box(
            name + "_TOP",
            (loc[0], loc[1], loc[2] + scale[2] + 0.02),
            (scale[0] * 0.98, scale[1] * 0.98, 0.035),
            top_mat,
            do_bevel=0.012,
        )
        slug = add_box(
            name + "_SLUG",
            (loc[0] + scale[0] * 0.28, loc[1] - scale[1] * 0.28, loc[2] + scale[2] + 0.06),
            (scale[0] * 0.28, scale[1] * 0.28, 0.02),
            lid,
            do_bevel=0.008,
        )
        # Laser-etched die window
        die_obj = add_box(
            name + "_DIE",
            (loc[0], loc[1], loc[2] + scale[2] + 0.055),
            (scale[0] * 0.62, scale[1] * 0.55, 0.02),
            die_mat,
            do_bevel=0.006,
        )
        # Glass lid over die (thin sapphire feel)
        add_box(
            name + "_GLASS",
            (loc[0], loc[1], loc[2] + scale[2] + 0.078),
            (scale[0] * 0.66, scale[1] * 0.58, 0.008),
            die_mat,
            do_bevel=0.003,
        )
        # Gull-wing lead frame around package
        leads = 10
        for li in range(leads):
            t = li / max(1, leads - 1)
            # +Y side
            lx = loc[0] - scale[0] * 0.85 + t * scale[0] * 1.7
            add_box(
                f"{name}_LEAD_N_{li}",
                (lx, loc[1] + scale[1] + 0.12, loc[2] - scale[2] * 0.15),
                (0.045, 0.14, 0.03),
                lead_mat,
                do_bevel=0.004,
            )
            add_box(
                f"{name}_LEAD_S_{li}",
                (lx, loc[1] - scale[1] - 0.12, loc[2] - scale[2] * 0.15),
                (0.045, 0.14, 0.03),
                lead_mat,
                do_bevel=0.004,
            )
        # Dense BGA under package
        cols, rows = 8, 6
        for by in range(rows):
            for bx in range(cols):
                ox = loc[0] - scale[0] * 0.6 + bx * (scale[0] * 1.2 / max(1, cols - 1))
                oy = loc[1] - scale[1] * 0.6 + by * (scale[1] * 1.2 / max(1, rows - 1))
                add_cylinder(
                    f"{name}_BGA_{bx}_{by}",
                    (ox, oy, loc[2] - scale[2] - 0.015),
                    0.032,
                    0.05,
                    solder,
                    12,
                )
        # Bond wires — denser fanout
        for wi in range(14):
            t = wi / 13
            x0 = loc[0] - scale[0] * 0.28 + t * scale[0] * 0.56
            y0 = loc[1] - scale[1] * 0.15 + (wi % 3) * 0.08
            side = 1 if wi % 2 == 0 else -1
            x1 = loc[0] - scale[0] * 0.75 + t * scale[0] * 1.5
            y1 = loc[1] + side * scale[1] * 0.85
            add_curve_trace(
                f"{name}_WIRE_{wi}",
                [
                    (x0, y0, loc[2] + scale[2] + 0.09),
                    ((x0 + x1) * 0.5, (y0 + y1) * 0.5, loc[2] + scale[2] + 0.28),
                    (x1, y1, loc[2] + scale[2] + 0.06),
                ],
                lid,
                bevel=0.006,
            )
        # Heatsink on larger packages
        if scale[0] >= 1.3:
            add_heatsink(
                name + "_HS",
                (loc[0], loc[1], loc[2] + scale[2] + 0.22),
                (scale[0] * 0.75, scale[1] * 0.7, 0.35),
                lid,
                fins=8,
            )
        _ = (body, top, slug, die_obj)

    # Fab laser head hovering above Remotion chip
    add_box("LASER_GANTRY", (0.0, -0.4, 1.85), (0.35, 0.35, 0.15), laser_mat, do_bevel=0.02)
    add_cylinder("LASER_NOZZLE", (0.0, -0.4, 1.55), 0.08, 0.35, laser_mat, 20)
    add_curve_trace(
        "LASER_BEAM",
        [(0.0, -0.4, 1.35), (0.0, -0.4, 0.85), (0.0, -0.4, 0.55)],
        laser_mat,
        bevel=0.02,
    )

    for i in range(6):
        add_box(f"RAM_{i}", (-5.4 + i * 0.5, -1.5, 0.35), (0.18, 1.7, 0.22), cyan_cap, do_bevel=0.012)

    paths = [
        [(-4.2, 2.0, 0.12), (-3.1, 2.3, 0.12), (-2.0, 2.2, 0.12)],
        [(-2.0, 2.2, 0.12), (-0.8, 2.4, 0.12), (0.3, 2.0, 0.12)],
        [(0.3, 2.0, 0.12), (1.4, 1.9, 0.12), (2.5, 1.6, 0.12)],
        [(2.5, 1.6, 0.12), (1.2, 0.6, 0.12), (0.0, -0.4, 0.12)],
        [(-2.0, 2.2, 0.12), (-3.0, 1.0, 0.12), (-3.5, -0.2, 0.12)],
        [(-3.5, -0.2, 0.12), (-1.5, -0.5, 0.12), (0.0, -0.4, 0.12)],
        [(0.0, -0.4, 0.12), (1.8, -0.3, 0.12), (3.2, -0.2, 0.12)],
        [(3.2, -0.2, 0.12), (4.0, -1.0, 0.12), (4.6, -2.0, 0.12)],
        [(-4.2, 2.0, 0.12), (-4.5, 0.5, 0.12), (-3.5, -0.2, 0.12)],
        [(2.5, 1.6, 0.12), (3.5, 0.8, 0.12), (3.2, -0.2, 0.12)],
        [(0.3, 2.0, 0.12), (0.0, 0.8, 0.12), (0.0, -0.4, 0.12)],
        [(-5.2, -1.5, 0.12), (-3.5, -1.2, 0.12), (-3.5, -0.2, 0.12)],
        [(4.6, -2.0, 0.12), (2.0, -2.2, 0.12), (0.0, -0.4, 0.12)],
        [(-2.0, 2.2, 0.12), (2.5, 2.4, 0.12), (2.5, 1.6, 0.12)],
    ]
    for i, pts in enumerate(paths):
        add_curve_trace(f"Trace_{i}", pts, copper, bevel=0.018 if i < 4 else 0.012)

    for i in range(64):
        ang = i / 64 * math.tau
        r = 5.5 + (i % 5) * 0.12
        add_cylinder(
            f"Via_{i}",
            (math.cos(ang) * r * 0.72, math.sin(ang) * r * 0.48, 0.1),
            0.04,
            0.1,
            gold_cap,
            10,
        )

    bpy.ops.mesh.primitive_uv_sphere_add(radius=0.28, location=(-2.0, 2.2, 1.15))
    spark = bpy.context.active_object
    spark.name = "IDEA_SPARK"
    spark.data.materials.append(gold_cap)
    shade_smooth(spark)

    # Volumetric mist cube — soft atmosphere (Runway/Kling depth cue)
    bpy.ops.mesh.primitive_cube_add(location=(0, 0, 1.2), scale=(14, 10, 4))
    mist = bpy.context.active_object
    mist.name = "MIST_VOLUME"
    mist.display_type = "WIRE"
    mist_mat = bpy.data.materials.new("MistVolume")
    mist_mat.use_nodes = True
    nt = mist_mat.node_tree
    for n in list(nt.nodes):
        nt.nodes.remove(n)
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    vol = nt.nodes.new("ShaderNodeVolumePrincipled")
    if "Density" in vol.inputs:
        vol.inputs["Density"].default_value = 0.035
    if "Color" in vol.inputs:
        vol.inputs["Color"].default_value = (0.55, 0.65, 0.85, 1)
    if "Anisotropy" in vol.inputs:
        vol.inputs["Anisotropy"].default_value = 0.2
    link(nt, vol.outputs["Volume"], out.inputs["Volume"])
    mist.data.materials.clear()
    mist.data.materials.append(mist_mat)

    bpy.ops.object.camera_add(location=(7.5, -8.5, 5.5))
    cam = bpy.context.active_object
    cam.name = "SiliconCam"
    cam.rotation_euler = (math.radians(58), 0, math.radians(38))
    bpy.context.scene.camera = cam

    # Cinema 3-point: warm key, cool fill, hard orange rim (Kling/Runway light language)
    bpy.ops.object.light_add(type="AREA", location=(3.5, -4.5, 7.2))
    key = bpy.context.active_object
    key.name = "KEY_WARM"
    key.data.energy = 900
    key.data.size = 5.5
    key.data.color = (1.0, 0.86, 0.68)
    key.rotation_euler = (math.radians(48), 0, math.radians(35))

    bpy.ops.object.light_add(type="AREA", location=(-5.5, 3.2, 4.0))
    fill = bpy.context.active_object
    fill.name = "FILL_COOL"
    fill.data.energy = 280
    fill.data.size = 7.0
    fill.data.color = (0.45, 0.78, 1.0)

    bpy.ops.object.light_add(type="AREA", location=(6.5, 1.5, 2.2))
    rim = bpy.context.active_object
    rim.name = "RIM_ORANGE"
    rim.data.energy = 520
    rim.data.size = 2.2
    rim.data.color = (1.0, 0.42, 0.08)

    bpy.ops.object.light_add(type="POINT", location=(0.0, -0.4, 2.4))
    accent = bpy.context.active_object
    accent.name = "ACCENT_LASER"
    accent.data.energy = 180
    accent.data.color = (1.0, 0.55, 0.15)
    accent.data.shadow_soft_size = 0.15

    world = bpy.data.worlds.new("SiliconWorld")
    bpy.context.scene.world = world
    world.use_nodes = True
    nt = world.node_tree
    for n in list(nt.nodes):
        nt.nodes.remove(n)
    out = nt.nodes.new("ShaderNodeOutputWorld")
    bg = nt.nodes.new("ShaderNodeBackground")
    bg.inputs["Color"].default_value = (0.008, 0.012, 0.02, 1)
    bg.inputs["Strength"].default_value = 0.35
    hdri = TEX / "hdri_studio.hdr"
    if not hdri.is_file():
        hdri = TEX / "hdri_studio.exr"
    if hdri.is_file():
        env = nt.nodes.new("ShaderNodeTexEnvironment")
        env.image = bpy.data.images.load(str(hdri))
        try:
            env.image.colorspace_settings.name = "Linear Rec.709"
        except Exception:
            pass
        mapping = nt.nodes.new("ShaderNodeMapping")
        mapping.inputs["Rotation"].default_value = (0, 0, math.radians(25))
        texcoord = nt.nodes.new("ShaderNodeTexCoord")
        link(nt, texcoord.outputs["Generated"], mapping.inputs["Vector"])
        link(nt, mapping.outputs["Vector"], env.inputs["Vector"])
        link(nt, env.outputs["Color"], bg.inputs["Color"])
        # Dim HDRI — macro PCB cinema wants dark void, not blown studio white
        bg.inputs["Strength"].default_value = 0.22
    link(nt, bg.outputs["Background"], out.inputs["Surface"])


def configure_eevee() -> None:
    """Cinema-grade EEVEE plate: AgX, bloom, AO, soft DOF — Runway/Kling 'first frame' quality."""
    scene = bpy.context.scene
    scene.render.engine = "BLENDER_EEVEE"
    scene.render.resolution_x = 1920
    scene.render.resolution_y = 1080
    scene.render.resolution_percentage = 100
    scene.render.image_settings.file_format = "PNG"
    scene.render.image_settings.color_mode = "RGB"
    scene.render.film_transparent = False
    scene.render.use_motion_blur = False

    # Color management — AgX/Filmic = cinematic response
    try:
        scene.view_settings.view_transform = "AgX"
    except Exception:
        try:
            scene.view_settings.view_transform = "Filmic"
        except Exception:
            pass
    try:
        scene.view_settings.look = "AgX - Medium High Contrast"
    except Exception:
        try:
            scene.view_settings.look = "Medium High Contrast"
        except Exception:
            pass
    scene.view_settings.exposure = 0.15
    scene.view_settings.gamma = 1.0

    eevee = scene.eevee
    for attr, val in (
        ("taa_render_samples", 128),
        ("use_gtao", True),
        ("gtao_distance", 0.35),
        ("gtao_factor", 0.85),
        ("use_bloom", True),
        ("bloom_threshold", 0.65),
        ("bloom_intensity", 0.12),
        ("bloom_radius", 5.5),
        ("use_ssr", True),
        ("use_ssr_refraction", True),
        ("use_volumetric_lights", True),
        ("use_shadows", True),
        ("use_raytracing", True),
        ("ray_tracing_options", None),
    ):
        if attr == "ray_tracing_options":
            continue
        if hasattr(eevee, attr):
            try:
                setattr(eevee, attr, val)
            except Exception:
                pass

    cam = scene.camera
    if cam and hasattr(cam.data, "dof"):
        cam.data.dof.use_dof = True
        cam.data.dof.focus_distance = 9.2
        cam.data.dof.aperture_fstop = 1.8
        try:
            cam.data.dof.aperture_blades = 8
        except Exception:
            pass
        try:
            cam.data.lens = 50
        except Exception:
            pass
    # Mist pass cue for compositing depth
    if hasattr(scene, "view_layers"):
        try:
            scene.view_layers[0].use_pass_mist = True
        except Exception:
            pass
    if hasattr(scene.world, "mist_settings"):
        try:
            scene.world.mist_settings.use_mist = True
            scene.world.mist_settings.start = 4.0
            scene.world.mist_settings.depth = 14.0
        except Exception:
            pass


def render_still(path: Path, cam_loc, cam_rot) -> None:
    cam = bpy.data.objects.get("SiliconCam")
    if not cam:
        return
    cam.location = cam_loc
    cam.rotation_euler = cam_rot
    bpy.context.scene.render.filepath = str(path)
    bpy.ops.render.render(write_still=True)
    print("rendered", path)


def export_glb(path: Path) -> None:
    # Pack images so GLB carries textures for Remotion/Three.js
    try:
        bpy.ops.file.pack_all()
    except Exception:
        pass
    bpy.ops.export_scene.gltf(
        filepath=str(path),
        export_format="GLB",
        use_selection=False,
        export_apply=True,
        export_image_format="AUTO",
        export_texcoords=True,
        export_normals=True,
        export_materials="EXPORT",
    )
    print("exported", path)


def main() -> None:
    if not (TEX / "ic_top_marking.jpg").is_file() or not (TEX / "pcb_green_traces.jpg").is_file():
        raise SystemExit(f"Missing textures in {TEX}; run scripts/fetch_silicon_textures.py first")
    clear_scene()
    build_board()
    export_glb(OUT_DIR / "motherboard.glb")
    configure_eevee()
    render_still(OUT_DIR / "hero_boot.png", (8.2, -9.0, 6.2), (math.radians(60), 0, math.radians(40)))
    render_still(OUT_DIR / "hero_trace.png", (1.5, -3.5, 3.2), (math.radians(72), 0, math.radians(15)))
    render_still(OUT_DIR / "hero_eject.png", (6.5, -4.0, 2.4), (math.radians(68), 0, math.radians(55)))
    print("DONE textured silicon pack ->", OUT_DIR)


if __name__ == "__main__":
    main()
