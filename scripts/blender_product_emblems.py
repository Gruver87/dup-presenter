"""REAL-level DUP product emblems — match main-film chrome ribbon sculptures.

Reference language (neural-cinema / card heroes):
  - FACETED interlocking chrome straps (angular metal, NOT smooth plastic tubes)
  - Nested glass orbs with liquid cyan/product energy
  - Bright plasma core bleeding through metal gaps
  - Peripheral glass sensor nodes
  - Radial god-ray streaks

Run:
  & "C:\\Program Files\\Blender Foundation\\Blender 5.3\\blender.exe" -b -P scripts/blender_product_emblems.py
"""
from __future__ import annotations

import json
import math
from pathlib import Path

import bpy
import bmesh
from mathutils import Euler, Vector

SCRIPT_DIR = Path(__file__).resolve().parent
ROOT = SCRIPT_DIR.parent
OUT_DIR = ROOT / "public" / "cinema" / "product_emblems" / "glb"


def log(msg: str) -> None:
    print(f"[product-emblems] {msg}", flush=True)


def reset_scene() -> None:
    bpy.ops.object.select_all(action="SELECT")
    bpy.ops.object.delete(use_global=False)
    for col in list(bpy.data.collections):
        bpy.data.collections.remove(col)
    for block in (bpy.data.meshes, bpy.data.curves, bpy.data.materials):
        for b in list(block):
            if b.users == 0:
                block.remove(b)


def new_collection(name: str) -> bpy.types.Collection:
    col = bpy.data.collections.new(name)
    bpy.context.scene.collection.children.link(col)
    return col


# ---------------------------------------------------------------------------
# Materials — hard-surface cinema (glTF-safe for Three.js ACES)
# ---------------------------------------------------------------------------

def _set_input(bsdf, names, value) -> None:
    if isinstance(names, str):
        names = (names,)
    for n in names:
        sock = bsdf.inputs.get(n)
        if sock is not None:
            sock.default_value = value
            return


def make_mat(name, *, base=(0.8, 0.8, 0.8, 1), metal=0.0, rough=0.3,
             emission=(0, 0, 0, 1), emission_strength=0.0,
             transmission=0.0, ior=1.45, coat=0.0, coat_rough=0.05) -> bpy.types.Material:
    mat = bpy.data.materials.new(name=name)
    mat.use_nodes = True
    nt = mat.node_tree
    for n in list(nt.nodes):
        nt.nodes.remove(n)
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")
    nt.links.new(bsdf.outputs[0], out.inputs[0])
    _set_input(bsdf, ("Base Color",), base)
    _set_input(bsdf, ("Metallic",), metal)
    _set_input(bsdf, ("Roughness",), rough)
    _set_input(bsdf, ("Emission Color", "Emission"), emission)
    _set_input(bsdf, ("Emission Strength",), emission_strength)
    _set_input(bsdf, ("Transmission Weight", "Transmission"), transmission)
    _set_input(bsdf, ("IOR",), ior)
    _set_input(bsdf, ("Coat Weight", "Clearcoat"), coat)
    _set_input(bsdf, ("Coat Roughness", "Clearcoat Roughness"), coat_rough)
    if transmission > 0.01:
        mat.blend_method = "HASHED"
    return mat


def mat_chrome(name="Chrome"):
    # Dark brushed steel — export dark so Three.js ACES doesn't blow to white plastic
    return make_mat(name, base=(0.42, 0.48, 0.56, 1), metal=1.0, rough=0.26,
                    coat=0.85, coat_rough=0.1, emission=(0.12, 0.22, 0.35, 1), emission_strength=0.2)


def mat_chrome_dark(name="ChromeDark"):
    return make_mat(name, base=(0.14, 0.16, 0.2, 1), metal=1.0, rough=0.34,
                    coat=0.6, coat_rough=0.16)


def mat_gold(name="Gold"):
    return make_mat(name, base=(0.9, 0.58, 0.12, 1), metal=1.0, rough=0.2,
                    coat=0.9, coat_rough=0.08, emission=(0.9, 0.5, 0.08, 1), emission_strength=0.35)


def mat_gunmetal(name="Gunmetal"):
    return make_mat(name, base=(0.04, 0.05, 0.07, 1), metal=0.96, rough=0.32, coat=0.5, coat_rough=0.18)


def mat_glass(name="Glass", rgb=(0.15, 0.55, 0.95), em=None, strength=2.2):
    e = (*(em or rgb), 1)
    return make_mat(name, base=(*rgb, 1), metal=0.05, rough=0.02, emission=e,
                    emission_strength=strength, transmission=0.92, ior=1.52, coat=1.0, coat_rough=0.02)


def mat_liquid(name="Liquid", rgb=(0.1, 0.85, 1.0), strength=8.0):
    """Inner liquid energy — bright but not white-out."""
    return make_mat(name, base=(*rgb, 1), metal=0.0, rough=0.08, emission=(*rgb, 1),
                    emission_strength=strength, transmission=0.35, ior=1.33, coat=0.4)


def mat_plasma(name="Plasma", rgb=(0.2, 0.95, 1.0), strength=14.0):
    return make_mat(name, base=(*rgb, 1), metal=0.05, rough=0.05, emission=(*rgb, 1),
                    emission_strength=strength, coat=0.3)


def mat_crystal(name="Crystal", rgb=(0.6, 0.25, 0.95), em=None, strength=3.5):
    e = (*(em or rgb), 1)
    return make_mat(name, base=(*rgb, 1), metal=0.12, rough=0.04, emission=e,
                    emission_strength=strength, transmission=0.5, ior=2.2, coat=1.0, coat_rough=0.02)


# ---------------------------------------------------------------------------
# Geometry — FACETED hard-surface (the reference look)
# ---------------------------------------------------------------------------

def link_object(obj, collection):
    collection.objects.link(obj)
    sc = bpy.context.scene.collection
    if obj.name not in sc.objects:
        try:
            sc.objects.link(obj)
        except RuntimeError:
            pass
    return obj


def new_mesh_object(name, mesh, collection):
    return link_object(bpy.data.objects.new(name, mesh), collection)


def assign_mat(obj, mat):
    if obj.data.materials:
        obj.data.materials[0] = mat
    else:
        obj.data.materials.append(mat)


def shade_flat(obj):
    for p in obj.data.polygons:
        p.use_smooth = False


def shade_smooth(obj):
    for p in obj.data.polygons:
        p.use_smooth = True


def add_bevel(obj, width=0.008, segments=2):
    mod = obj.modifiers.new(name="Bevel", type="BEVEL")
    mod.width = width
    mod.segments = segments
    mod.limit_method = "ANGLE"
    mod.angle_limit = math.radians(40)


def apply_modifiers(obj):
    bpy.context.view_layer.objects.active = obj
    obj.select_set(True)
    for mod in list(obj.modifiers):
        try:
            bpy.ops.object.modifier_apply(modifier=mod.name)
        except Exception as exc:  # noqa: BLE001
            log(f"mod skip {obj.name}: {exc}")
    obj.select_set(False)


def edge_split(obj, angle_deg=30):
    mod = obj.modifiers.new(name="EdgeSplit", type="EDGE_SPLIT")
    mod.split_angle = math.radians(angle_deg)
    mod.use_edge_angle = True


def uv_sphere(name, radius, collection, location=(0, 0, 0), segments=48, rings=28, smooth=True):
    mesh = bpy.data.meshes.new(name + "_mesh")
    bm = bmesh.new()
    bmesh.ops.create_uvsphere(bm, u_segments=segments, v_segments=rings, radius=radius)
    bm.to_mesh(mesh)
    bm.free()
    obj = new_mesh_object(name, mesh, collection)
    obj.location = location
    if smooth:
        shade_smooth(obj)
    else:
        shade_flat(obj)
    return obj


def icosphere(name, radius, collection, location=(0, 0, 0), subdivisions=2, flat=True):
    mesh = bpy.data.meshes.new(name + "_mesh")
    bm = bmesh.new()
    bmesh.ops.create_icosphere(bm, subdivisions=subdivisions, radius=radius)
    bm.to_mesh(mesh)
    bm.free()
    obj = new_mesh_object(name, mesh, collection)
    obj.location = location
    if flat:
        shade_flat(obj)
        add_bevel(obj, width=radius * 0.03, segments=2)
    else:
        shade_smooth(obj)
    return obj


def octahedron(name, size, collection, location=(0, 0, 0), scale=(1, 1, 1)):
    verts = [(0, 0, size), (0, 0, -size), (size, 0, 0), (-size, 0, 0), (0, size, 0), (0, -size, 0)]
    faces = [(0, 2, 4), (0, 4, 3), (0, 3, 5), (0, 5, 2), (1, 4, 2), (1, 3, 4), (1, 5, 3), (1, 2, 5)]
    mesh = bpy.data.meshes.new(name + "_mesh")
    mesh.from_pydata(verts, [], faces)
    mesh.update()
    obj = new_mesh_object(name, mesh, collection)
    obj.location = location
    obj.scale = scale
    shade_flat(obj)
    add_bevel(obj, width=size * 0.035, segments=2)
    return obj


def cylinder(name, radius, depth, collection, location=(0, 0, 0), vertices=24, smooth=True):
    mesh = bpy.data.meshes.new(name + "_mesh")
    bm = bmesh.new()
    bmesh.ops.create_cone(bm, cap_ends=True, cap_tris=False, segments=vertices,
                          radius1=radius, radius2=radius, depth=depth)
    bm.to_mesh(mesh)
    bm.free()
    obj = new_mesh_object(name, mesh, collection)
    obj.location = location
    if smooth:
        shade_smooth(obj)
    else:
        shade_flat(obj)
    return obj


def ensure_uv(obj) -> None:
    """Smart-project UVs so Poly Haven metal PBR maps actually stick to ribbons."""
    bpy.context.view_layer.objects.active = obj
    obj.select_set(True)
    try:
        bpy.ops.object.mode_set(mode="EDIT")
        bpy.ops.mesh.select_all(action="SELECT")
        bpy.ops.uv.smart_project(angle_limit=1.15, island_margin=0.02)
        bpy.ops.object.mode_set(mode="OBJECT")
    except Exception as exc:  # noqa: BLE001
        log(f"uv skip {obj.name}: {exc}")
        try:
            bpy.ops.object.mode_set(mode="OBJECT")
        except Exception:  # noqa: BLE001
            pass
    obj.select_set(False)


def _curve_to_mesh(obj, collection, *, faceted=True):
    for c in list(obj.users_collection):
        c.objects.unlink(obj)
    link_object(obj, collection)
    bpy.context.view_layer.objects.active = obj
    obj.select_set(True)
    bpy.ops.object.convert(target="MESH")
    obj.select_set(False)
    ensure_uv(obj)
    if faceted:
        shade_flat(obj)
        edge_split(obj, 28)
        add_bevel(obj, width=0.01, segments=3)
        apply_modifiers(obj)
        ensure_uv(obj)
    else:
        shade_smooth(obj)
    return obj


def flat_chrome_ribbon(name, radius, band_width, thickness, collection, *,
                       tilt_x=0.0, tilt_y=0.0, twist=0.0, location=(0, 0, 0),
                       segs=64):
    """
    FLAT machined chrome ribbon (card/reference language) —
    curve.extrude = wide band, bevel_depth = thin plate edge. Not a soft tube.
    """
    curve_data = bpy.data.curves.new(name + "_curve", type="CURVE")
    curve_data.dimensions = "3D"
    curve_data.resolution_u = 4
    curve_data.fill_mode = "FULL"
    curve_data.extrude = band_width * 0.5  # flat ribbon width
    curve_data.bevel_depth = thickness * 0.5
    curve_data.bevel_resolution = 1
    spline = curve_data.splines.new("NURBS")
    spline.points.add(segs)
    spline.order_u = 4
    spline.use_cyclic_u = True
    for i in range(segs + 1):
        t = i / segs
        a = t * math.pi * 2
        # slight oval + wave so ribbons interlock instead of perfect circles
        rr = radius * (1.0 + 0.04 * math.sin(a * 3 + twist))
        x = math.cos(a) * rr
        y = math.sin(a) * rr
        z = 0.08 * radius * math.sin(a * 2 + twist)
        spline.points[i].co = (x, y, z, 1.0)
    obj = bpy.data.objects.new(name, curve_data)
    obj.location = location
    obj.rotation_euler = (tilt_x, tilt_y, twist)
    return _curve_to_mesh(obj, collection, faceted=True)


def torus_knot_ribbon(name, collection, *, R=0.85, band_width=0.09, thickness=0.028,
                      p=2, q=3, segs=160, location=(0, 0, 0), scale=1.0):
    """
    Woven torus-knot chrome ribbon — the intertwined cage from card-dup-protocol /
    main-film reference (not stacked flat tori).
    """
    curve_data = bpy.data.curves.new(name + "_curve", type="CURVE")
    curve_data.dimensions = "3D"
    curve_data.resolution_u = 3
    curve_data.fill_mode = "FULL"
    curve_data.extrude = band_width * 0.5
    curve_data.bevel_depth = thickness * 0.5
    curve_data.bevel_resolution = 1
    spline = curve_data.splines.new("NURBS")
    spline.points.add(segs)
    spline.order_u = 4
    spline.use_cyclic_u = True
    for i in range(segs + 1):
        t = (i / segs) * math.pi * 2
        # Standard (p,q) torus knot
        ct, st = math.cos(t), math.sin(t)
        r = R * (0.55 + 0.45 * math.cos(q * t))
        x = r * math.cos(p * t) * scale
        y = r * math.sin(p * t) * scale
        z = R * 0.42 * math.sin(q * t) * scale
        spline.points[i].co = (x, y, z, 1.0)
    obj = bpy.data.objects.new(name, curve_data)
    obj.location = location
    return _curve_to_mesh(obj, collection, faceted=True)


def faceted_chrome_strap(name, radius, width, collection, *,
                         tilt_x=0.0, tilt_y=0.0, twist=0.0,
                         major_seg=28, location=(0, 0, 0)):
    """Legacy square-tube strap — kept for gear/housing accents."""
    bpy.ops.mesh.primitive_torus_add(
        major_radius=radius,
        minor_radius=width,
        major_segments=major_seg,
        minor_segments=4,
        location=location,
        rotation=(tilt_x, tilt_y, twist),
    )
    obj = bpy.context.active_object
    obj.name = name
    for c in list(obj.users_collection):
        c.objects.unlink(obj)
    link_object(obj, collection)
    shade_flat(obj)
    edge_split(obj, 35)
    add_bevel(obj, width=width * 0.12, segments=2)
    return obj


def glass_node(name, radius, collection, location, glass_mat, liquid_mat):
    """Peripheral glass orb with liquid energy core (reference sensor nodes)."""
    shell = uv_sphere(f"{name}_shell", radius, collection, location=location, segments=36, rings=22)
    assign_mat(shell, glass_mat)
    core = uv_sphere(f"{name}_liquid", radius * 0.58, collection, location=location, segments=24, rings=14)
    assign_mat(core, liquid_mat)
    return shell


def glass_lens_wedge(name, size, collection, location, rotation, glass_mat):
    """Faceted crystalline glass segment nestled between chrome ribbons."""
    mesh = bpy.data.meshes.new(name + "_mesh")
    bm = bmesh.new()
    bmesh.ops.create_cone(bm, cap_ends=True, cap_tris=False, segments=6,
                          radius1=size, radius2=size * 0.35, depth=size * 1.4)
    bm.to_mesh(mesh)
    bm.free()
    obj = new_mesh_object(name, mesh, collection)
    obj.location = location
    obj.rotation_euler = rotation
    shade_flat(obj)
    add_bevel(obj, width=size * 0.04, segments=2)
    assign_mat(obj, glass_mat)
    return obj


def god_rays(prefix, collection, count, length, radius, mat, start_r=0.3):
    for i in range(count):
        a = (i / count) * math.pi * 2
        elev = math.sin(i * 1.7) * 0.15
        mid = (math.cos(a) * (start_r + length * 0.5), math.sin(a) * (start_r + length * 0.5), elev)
        ray = cylinder(f"{prefix}_ray_{i}", radius, length, collection, location=mid, vertices=8, smooth=True)
        ray.rotation_euler = (0, math.pi / 2, a)
        assign_mat(ray, mat)


def gear(name, outer_r, inner_r, teeth, thickness, collection, location=(0, 0, 0), rotation=(0, 0, 0)):
    mesh = bpy.data.meshes.new(name + "_mesh")
    bm = bmesh.new()
    n = teeth * 2
    vo, vi = [], []
    for i in range(n):
        a = (i / n) * math.pi * 2
        r = outer_r if i % 2 == 0 else outer_r * 0.78
        vo.append(bm.verts.new((math.cos(a) * r, math.sin(a) * r, -thickness * 0.5)))
        vi.append(bm.verts.new((math.cos(a) * inner_r, math.sin(a) * inner_r, -thickness * 0.5)))
    bm.verts.ensure_lookup_table()
    for i in range(n):
        j = (i + 1) % n
        bm.faces.new((vo[i], vo[j], vi[j], vi[i]))
    geom = bmesh.ops.extrude_face_region(bm, geom=list(bm.faces))
    extruded = [e for e in geom["geom"] if isinstance(e, bmesh.types.BMVert)]
    bmesh.ops.translate(bm, verts=extruded, vec=(0, 0, thickness))
    bm.to_mesh(mesh)
    bm.free()
    obj = new_mesh_object(name, mesh, collection)
    obj.location = location
    obj.rotation_euler = rotation
    shade_flat(obj)
    add_bevel(obj, width=0.01, segments=2)
    return obj


def helix_tube(name, collection, *, radius, height, turns, tube, phase=0.0, segs=120, faceted=False):
    curve_data = bpy.data.curves.new(name + "_curve", type="CURVE")
    curve_data.dimensions = "3D"
    curve_data.resolution_u = 3
    curve_data.bevel_depth = tube
    curve_data.bevel_resolution = 2 if faceted else 6
    curve_data.fill_mode = "FULL"
    spline = curve_data.splines.new("NURBS")
    spline.points.add(segs)
    spline.order_u = 4
    for i in range(segs + 1):
        t = i / segs
        a = t * math.pi * 2 * turns + phase
        r = radius * (0.85 + 0.15 * math.sin(t * math.pi))
        spline.points[i].co = (math.cos(a) * r, math.sin(a) * r, (t - 0.5) * height, 1.0)
    obj = bpy.data.objects.new(name, curve_data)
    link_object(obj, collection)
    bpy.context.view_layer.objects.active = obj
    obj.select_set(True)
    bpy.ops.object.convert(target="MESH")
    obj.select_set(False)
    if faceted:
        shade_flat(obj)
        edge_split(obj, 30)
    else:
        shade_smooth(obj)
    return obj


# ---------------------------------------------------------------------------
# Hero kit — exact reference sculpture language
# ---------------------------------------------------------------------------

def build_chrome_ribbon_hero(prefix, collection, *, radius=1.0, loc=(0, 0, 0),
                             glass_rgb=(0.12, 0.55, 0.95), liquid_rgb=(0.15, 0.9, 1.0),
                             straps=11, satellites=0, gold=False):
    """
    Card-faithful sculpture (the objects on product cards / in film):
      woven torus-knot chrome|gold ribbons + orbit bands + glass liquid nodes
      + crystalline wedges + contained product plasma.
    """
    chrome = mat_gold(f"{prefix}_chrome") if gold else mat_chrome(f"{prefix}_chrome")
    chrome_d = mat_chrome_dark(f"{prefix}_chrome_d") if not gold else mat_gunmetal(f"{prefix}_chrome_d")
    glass = mat_glass(f"{prefix}_glass", rgb=glass_rgb, em=liquid_rgb, strength=2.0)
    liquid = mat_liquid(f"{prefix}_liquid", rgb=liquid_rgb, strength=5.5)
    plasma = mat_plasma(f"{prefix}_plasma", rgb=liquid_rgb, strength=3.2)

    # Small contained plasma — never a white star that eats chrome
    core = uv_sphere(f"{prefix}_plasma", radius * 0.2, collection, location=loc, segments=40, rings=24)
    assign_mat(core, plasma)
    inner = uv_sphere(f"{prefix}_inner", radius * 0.12, collection, location=loc, segments=28, rings=16)
    assign_mat(inner, mat_liquid(f"{prefix}_inner_liq", rgb=tuple(c * 0.55 for c in liquid_rgb), strength=2.0))

    # --- WOVEN TORUS-KNOT chrome ribbons (the card look) ---
    # Denser woven cage — more knots = main-film filigree density
    knot_specs = (
        (2, 3, 0.98, 0.12, 0.032),
        (3, 2, 0.90, 0.10, 0.028),
        (3, 5, 0.82, 0.09, 0.026),
        (2, 5, 0.74, 0.08, 0.024),
        (4, 3, 0.66, 0.07, 0.022),
        (5, 3, 0.58, 0.055, 0.018),
        (3, 4, 0.52, 0.05, 0.016),
    )
    for i, (p, q, sc, bw, th) in enumerate(knot_specs):
        knot = torus_knot_ribbon(
            f"{prefix}_knot_{i}", collection,
            R=radius * 0.95, band_width=radius * bw, thickness=radius * th,
            p=p, q=q, segs=220, location=loc, scale=sc,
        )
        assign_mat(knot, chrome if i % 2 == 0 else chrome_d)

    # --- Flat orbital chrome bands (interlocking gyro rings) ---
    n_bands = max(8, straps // 2)
    for i in range(n_bands):
        band = flat_chrome_ribbon(
            f"{prefix}_band_{i}",
            radius * (0.48 + (i % 4) * 0.09),
            radius * (0.10 + (i % 3) * 0.02),
            radius * 0.028,
            collection,
            tilt_x=math.pi / 2 + (0.55 if i % 2 == 0 else -0.62),
            tilt_y=(i * math.pi * 2) / n_bands + i * 0.11,
            twist=i * 0.35,
            location=loc,
            segs=56,
        )
        assign_mat(band, chrome if i % 3 != 0 else chrome_d)

    # --- Glass sensor nodes with liquid cores (reference satellites on cage) ---
    node_count = 9
    for i in range(node_count):
        a = (i * math.pi * 2) / node_count + 0.12
        elev = math.sin(a * 2.2) * radius * 0.32
        nloc = (loc[0] + math.cos(a) * radius * 0.92,
                loc[1] + math.sin(a) * radius * 0.92,
                loc[2] + elev)
        glass_node(f"{prefix}_node_{i}", radius * (0.14 if i % 2 == 0 else 0.11),
                   collection, nloc, glass, liquid)

    # --- Crystalline glass wedges in metal gaps ---
    for i in range(7):
        a = (i * math.pi * 2) / 7 + 0.4
        wloc = (loc[0] + math.cos(a) * radius * 0.58,
                loc[1] + math.sin(a) * radius * 0.58,
                loc[2] + math.cos(a * 2) * radius * 0.2)
        glass_lens_wedge(
            f"{prefix}_wedge_{i}", radius * 0.12, collection, wloc,
            (0.4, a, 0.2), glass,
        )

    # Tiny shards catching speculars
    for i in range(5):
        a = (i * math.pi * 2) / 5
        shard = octahedron(
            f"{prefix}_shard_{i}", radius * 0.06, collection,
            location=(loc[0] + math.cos(a) * radius * 0.72,
                      loc[1] + math.sin(a) * radius * 0.72,
                      loc[2] + math.sin(a * 3) * radius * 0.12),
            scale=(0.4, 0.15, 1.0),
        )
        assign_mat(shard, mat_crystal(f"{prefix}_shard_mat", rgb=glass_rgb, em=liquid_rgb, strength=1.6))

    for i in range(satellites):
        a = (i * math.pi * 2) / max(1, satellites) + 0.35
        sloc = (
            loc[0] + math.cos(a) * radius * 1.55,
            loc[1] + math.sin(a) * radius * 1.55,
            loc[2] + math.sin(a * 1.5) * radius * 0.35,
        )
        build_chrome_ribbon_hero(
            f"{prefix}_sat_{i}", collection, radius=radius * 0.42, loc=sloc,
            glass_rgb=glass_rgb, liquid_rgb=liquid_rgb, straps=6, satellites=0, gold=gold,
        )


# ---------------------------------------------------------------------------
# Per-product builders
# ---------------------------------------------------------------------------

def camera_lens(name, collection, *, radius, depth, location, rotation, glass_mat, chrome_mat, rim_mat):
    """Real volumetric cinema optic — barrel + glass element + chrome rim (not a flat disc)."""
    barrel = cylinder(f"{name}_barrel", radius * 1.05, depth, collection, location=location, vertices=32, smooth=False)
    barrel.rotation_euler = rotation
    assign_mat(barrel, chrome_mat)
    add_bevel(barrel, width=radius * 0.04, segments=2)
    # Glass element sits slightly proud of the barrel
    axis = Vector((0.0, 0.0, 1.0))
    axis.rotate(Euler(rotation))
    gloss_loc = (
        location[0] + axis.x * depth * 0.35,
        location[1] + axis.y * depth * 0.35,
        location[2] + axis.z * depth * 0.35,
    )
    glass = cylinder(f"{name}_glass", radius * 0.88, depth * 0.22, collection, location=gloss_loc, vertices=28, smooth=True)
    glass.rotation_euler = rotation
    assign_mat(glass, glass_mat)
    rim = cylinder(f"{name}_rim", radius * 1.12, depth * 0.12, collection, location=location, vertices=28, smooth=False)
    rim.rotation_euler = rotation
    assign_mat(rim, rim_mat)
    return barrel


def build_faceted_cage(prefix, collection, *, radius, metal_mat, dark_mat, crystal_mat):
    """Open hard-surface cage — real VOLUME straps/struts so internals stay visible."""
    _ = crystal_mat  # shards added by product builders
    # Few thick interlocking bands — readable sculpture, gaps show clockwork
    for i, (tx, ty, sc) in enumerate((
        (math.pi / 2, 0.15, 1.0),
        (0.2, math.pi / 2, 0.95),
        (math.pi / 2.3, math.pi / 3.2, 1.05),
        (-0.75, 0.55, 0.98),
        (0.55, -1.05, 1.02),
    )):
        band = flat_chrome_ribbon(
            f"{prefix}_cage_band_{i}",
            radius * sc,
            radius * 0.16,
            radius * 0.048,
            collection,
            tilt_x=tx,
            tilt_y=ty,
            twist=i * 0.28,
            segs=64,
        )
        assign_mat(band, metal_mat if i % 2 == 0 else dark_mat)
    # Sparse struts — cube-like depth without burying the core
    strut_len = radius * 1.05
    for i in range(6):
        a = (i * math.pi * 2) / 6 + 0.2
        elev = (0.32 if i % 2 == 0 else -0.32) * radius
        s = cylinder(
            f"{prefix}_strut_{i}",
            radius * 0.04,
            strut_len,
            collection,
            location=(math.cos(a) * radius * 0.52, math.sin(a) * radius * 0.52, elev),
            vertices=8,
            smooth=False,
        )
        s.rotation_euler = (0.55 * (1 if elev > 0 else -1), 0.2, a)
        assign_mat(s, metal_mat if i % 2 == 0 else dark_mat)


def build_clockwork_core(prefix, collection, *, gold_mat, chrome_mat, glass_mat, plasma_mat, amber=True):
    """Internal mechanical assembly — gears + 3 cinema lenses + plasma core (true 3D)."""
    # Larger, readable gear stack (must show through cage gaps)
    gear_specs = (
        (0.55, 0.16, 18, 0.09, (0.0, 0.0, -0.05), (0, 0, 0.15)),
        (0.42, 0.12, 16, 0.08, (0.32, 0.18, 0.12), (0.5, 0.25, 0.4)),
        (0.36, 0.1, 14, 0.07, (-0.3, -0.22, 0.08), (-0.35, 0.55, -0.25)),
        (0.28, 0.08, 12, 0.06, (0.18, -0.32, -0.2), (0.7, -0.25, 0.7)),
        (0.48, 0.14, 20, 0.075, (-0.08, 0.35, 0.28), (1.05, 0.15, 0.35)),
    )
    for i, (outer, inner, teeth, th, loc, rot) in enumerate(gear_specs):
        g = gear(f"{prefix}_gear_{i}", outer, inner, teeth, th, collection, location=loc, rotation=rot)
        assign_mat(g, gold_mat if i % 2 == 0 else chrome_mat)

    # Three cinema lenses poking OUT through the cage (film optics signature)
    lens_glass = mat_glass(
        f"{prefix}_lens_glass",
        rgb=(0.05, 0.12, 0.1) if amber else (0.05, 0.15, 0.25),
        em=(0.15, 0.55, 0.35) if amber else (0.2, 0.7, 1.0),
        strength=1.4,
    )
    lens_poses = (
        ((0.72, 0.2, 0.25), (0, math.pi / 2.15, 0.25)),
        ((-0.5, 0.58, 0.15), (0.15, -math.pi / 2.3, 0.75)),
        ((0.15, -0.68, 0.3), (-0.25, math.pi / 2.05, -0.45)),
    )
    for i, (loc, rot) in enumerate(lens_poses):
        camera_lens(
            f"{prefix}_lens_{i}",
            collection,
            radius=0.22,
            depth=0.28,
            location=loc,
            rotation=rot,
            glass_mat=lens_glass,
            chrome_mat=chrome_mat,
            rim_mat=gold_mat,
        )

    # Contained plasma / amber core — small, inside the cage
    core_rgb = (1.0, 0.55, 0.15) if amber else (0.2, 0.9, 1.0)
    core = uv_sphere(f"{prefix}_plasma", 0.22, collection, segments=36, rings=22)
    assign_mat(core, mat_plasma(f"{prefix}_plasma_mat", rgb=core_rgb, strength=4.0))
    inner = uv_sphere(f"{prefix}_inner", 0.12, collection, segments=24, rings=14)
    assign_mat(inner, mat_liquid(f"{prefix}_inner_liq", rgb=core_rgb, strength=3.0))

    # Plasma ribbons as REAL tubes orbiting the volume (not a photo wash)
    wisp_rgb = (1.0, 0.3, 0.55) if amber else (0.25, 0.85, 1.0)
    for i, (rad, turns, tube, phase) in enumerate(((1.15, 1.6, 0.035, 0.0), (1.35, 2.1, 0.028, 1.2), (1.05, 1.2, 0.022, 2.4))):
        w = helix_tube(
            f"{prefix}_wisp_{i}",
            collection,
            radius=rad,
            height=1.6,
            turns=turns,
            tube=tube,
            phase=phase,
            segs=140,
            faceted=False,
        )
        assign_mat(w, mat_plasma(f"{prefix}_wisp_mat_{i}", rgb=wisp_rgb, strength=5.0))


def build_flesh_and_skin(prefix, collection, *, radius, gun_mat, plate_mat, accent_mat):
    """
    MEAT + SKIN over the cage skeleton:
      - flesh_hull  = solid body under the rings
      - flesh_panel = armor tiles (Three.js skins these with film/card = cinema skin)
      - housing     = module blocks / meat chunks between straps
    """
    # Primary MEAT body — fills the empty gimbal (must read as mass)
    hull = uv_sphere(f"{prefix}_flesh_hull", radius * 0.7, collection, segments=56, rings=32, smooth=True)
    assign_mat(hull, gun_mat)
    ensure_uv(hull)

    # Outer SKIN shell — continuous surface for cinema film cladding
    skin_shell = uv_sphere(f"{prefix}_flesh_skin", radius * 0.84, collection, segments=48, rings=28, smooth=True)
    assign_mat(skin_shell, plate_mat)
    ensure_uv(skin_shell)

    # Few LARGE armor panels (not 20 tiny shards) — cinema skin tiles
    for i in range(8):
        a = (i * math.pi * 2) / 8
        elev = math.sin(i * 1.1) * radius * 0.28
        r = radius * 0.9
        loc = (math.cos(a) * r, math.sin(a) * r, elev)
        mesh = bpy.data.meshes.new(f"{prefix}_flesh_panel_{i}_mesh")
        bm = bmesh.new()
        bmesh.ops.create_cube(bm, size=1.0)
        bm.to_mesh(mesh)
        bm.free()
        panel = new_mesh_object(f"{prefix}_flesh_panel_{i}", mesh, collection)
        panel.scale = (radius * 0.48, radius * 0.07, radius * 0.38)
        panel.location = loc
        panel.rotation_euler = (elev * 0.25, 0.1, a + math.pi / 2)
        shade_flat(panel)
        add_bevel(panel, width=radius * 0.015, segments=2)
        assign_mat(panel, plate_mat if i % 2 == 0 else accent_mat)
        ensure_uv(panel)

    # Housing modules — chunky meat between straps
    for i in range(8):
        a = (i * math.pi * 2) / 8 + 0.2
        elev = (0.2 if i % 2 == 0 else -0.24) * radius
        r = radius * 0.5
        h = cylinder(
            f"{prefix}_housing_{i}",
            radius * (0.14 + (i % 3) * 0.02),
            radius * 0.32,
            collection,
            location=(math.cos(a) * r, math.sin(a) * r, elev),
            vertices=12,
            smooth=False,
        )
        h.rotation_euler = (0.35, 0.15, a)
        assign_mat(h, gun_mat if i % 2 == 0 else accent_mat)
        ensure_uv(h)

    # Thick armor flanges — skin belts on the skeleton
    for i, sc in enumerate((0.92, 1.0)):
        bpy.ops.mesh.primitive_torus_add(
            major_radius=radius * sc,
            minor_radius=radius * 0.07,
            major_segments=48,
            minor_segments=12,
            location=(0, 0, 0),
            rotation=(math.pi / 2 + i * 0.4, i * 0.6, 0),
        )
        flange = bpy.context.active_object
        flange.name = f"{prefix}_armor_flange_{i}"
        for c in list(flange.users_collection):
            c.objects.unlink(flange)
        link_object(flange, collection)
        shade_smooth(flange)
        assign_mat(flange, plate_mat)
        ensure_uv(flange)


def build_protocol(col):
    """dup-protocol — CARD reference: woven chrome multi-orb cluster + cyan plasma."""
    build_chrome_ribbon_hero(
        "protocol",
        col,
        radius=1.05,
        glass_rgb=(0.1, 0.45, 0.95),
        liquid_rgb=(0.2, 0.9, 1.0),
        straps=11,
        satellites=3,
        gold=False,
    )


def build_presenter(col):
    """dup-presenter — CARD reference: gold faceted ribbon crystal + magenta/amber trails."""
    build_chrome_ribbon_hero(
        "presenter",
        col,
        radius=1.15,
        glass_rgb=(0.95, 0.45, 0.15),
        liquid_rgb=(1.0, 0.35, 0.65),
        straps=10,
        satellites=0,
        gold=True,
    )
    trail = mat_plasma("PresenterTrail", rgb=(1.0, 0.35, 0.7), strength=9.0)
    for i in range(6):
        a = (i * math.pi * 2) / 6
        w = helix_tube(
            f"presenter_trail_{i}",
            col,
            radius=0.95 + (i % 3) * 0.08,
            height=1.6,
            turns=1.6 + i * 0.1,
            tube=0.018,
            phase=a,
            segs=100,
            faceted=False,
        )
        assign_mat(w, trail)


def build_market_radar(col):
    build_chrome_ribbon_hero("radar", col, radius=1.0,
                             glass_rgb=(0.05, 0.55, 0.35), liquid_rgb=(0.1, 0.95, 0.55),
                             straps=10, satellites=0)
    crimson = mat_plasma("RadarCrimson", rgb=(1.0, 0.1, 0.25), strength=12.0)
    bpy.ops.mesh.primitive_torus_add(major_radius=1.0, minor_radius=0.07, major_segments=36,
                                     minor_segments=8, location=(0, 0, -1.05), rotation=(math.pi / 2, 0, 0))
    cres = bpy.context.active_object
    cres.name = "radar_crescent"
    for c in list(cres.users_collection):
        c.objects.unlink(cres)
    link_object(cres, col)
    cres.scale = (1, 1, 0.45)
    shade_flat(cres)
    assign_mat(cres, crimson)


def build_trust(col):
    build_chrome_ribbon_hero("trust", col, radius=1.05,
                             glass_rgb=(0.45, 0.2, 0.85), liquid_rgb=(0.75, 0.4, 1.0),
                             straps=9, satellites=0)
    cry = mat_crystal("TrustCry", rgb=(0.55, 0.2, 0.9), em=(0.8, 0.45, 1.0), strength=4.0)
    crystal = octahedron("trust_crystal", 0.95, col, scale=(0.75, 0.75, 1.65))
    assign_mat(crystal, cry)
    for i, rgb in enumerate([(0.7, 0.35, 0.98), (0.2, 0.85, 0.6), (0.8, 0.5, 1.0)]):
        ring = faceted_chrome_strap(f"trust_ring_{i}", 1.3 + i * 0.28, 0.04, col,
                                    tilt_x=math.pi / 2, major_seg=28)
        ring.location = (0, 0, -1.15)
        assign_mat(ring, mat_plasma(f"TrustRing{i}", rgb=rgb, strength=7.0))


def build_lab(col):
    build_chrome_ribbon_hero("lab", col, radius=0.95,
                             glass_rgb=(0.35, 0.15, 0.7), liquid_rgb=(0.2, 0.95, 1.0),
                             straps=8, satellites=0)
    petal = mat_crystal("LabPetal", rgb=(0.4, 0.15, 0.75), em=(0.7, 0.55, 1.0), strength=3.0)
    for layer in range(3):
        n = 8 + layer * 2
        for i in range(n):
            a = (i * math.pi * 2) / n + layer * 0.15
            r = 0.65 + layer * 0.3
            p = octahedron(f"lab_petal_{layer}_{i}", 0.45, col,
                           location=(math.cos(a) * r, math.sin(a) * r, -0.1 + layer * 0.12),
                           scale=(0.35, 0.14, 1.4))
            p.rotation_euler = (0.55, 0, -a + math.pi / 2)
            assign_mat(p, petal)


def build_policy_gate(col):
    gun = mat_gunmetal("PolicyGun")
    chrome = mat_chrome("PolicyChrome")
    glass = mat_glass("PolicyGlass", rgb=(0.35, 0.05, 0.1), em=(1.0, 0.2, 0.35), strength=2.0)
    plasma = mat_plasma("PolicyPlasma", rgb=(1.0, 0.12, 0.28), strength=12.0)
    laser = mat_plasma("PolicyLaser", rgb=(0.1, 0.95, 0.55), strength=16.0)

    for name, maj, minor, rot in (
        ("policy_housing", 1.45, 0.22, (0, math.pi / 2, 0)),
        ("policy_rim", 1.2, 0.08, (0, math.pi / 2, 0)),
    ):
        bpy.ops.mesh.primitive_torus_add(major_radius=maj, minor_radius=minor, major_segments=32,
                                         minor_segments=4, rotation=rot)
        obj = bpy.context.active_object
        obj.name = name
        for c in list(obj.users_collection):
            c.objects.unlink(obj)
        link_object(obj, col)
        shade_flat(obj)
        edge_split(obj, 35)
        assign_mat(obj, gun if "housing" in name else glass)

    g = gear("policy_gear", 1.05, 0.4, 22, 0.18, col, rotation=(0, math.pi / 2, 0))
    assign_mat(g, chrome)
    core = uv_sphere("policy_core", 0.42, col, segments=36, rings=22)
    assign_mat(core, glass)
    inner = uv_sphere("policy_inner", 0.2, col, segments=24, rings=14)
    assign_mat(inner, plasma)
    beam = cylinder("policy_laser", 0.05, 6.8, col, vertices=16)
    beam.rotation_euler = (0, math.pi / 2, 0)
    assign_mat(beam, laser)
    for i in range(16):
        a = (i / 16) * math.pi * 2
        s = octahedron(f"policy_spark_{i}", 0.08, col,
                       location=(0.5 + math.cos(a) * 0.5, math.sin(a) * 0.7, math.sin(a * 2) * 0.3))
        assign_mat(s, mat_plasma(f"Spark{i}", rgb=(1.0, 0.15, 0.3) if i % 2 == 0 else (1.0, 0.75, 0.15), strength=11.0))


def build_experimental(col):
    build_chrome_ribbon_hero("exp", col, radius=1.05,
                             glass_rgb=(0.25, 0.2, 0.7), liquid_rgb=(0.65, 0.4, 1.0),
                             straps=10, satellites=0)
    for i in range(3):
        k = faceted_chrome_strap(f"exp_knot_{i}", 0.75, 0.16, col,
                                 tilt_x=math.pi / 2 + (0.5 if i % 2 == 0 else -0.5),
                                 tilt_y=i * 0.9, major_seg=30)
        assign_mat(k, mat_chrome(f"ExpKnot{i}"))


def build_evidence(col):
    build_chrome_ribbon_hero("evidence", col, radius=0.85,
                             glass_rgb=(0.7, 0.4, 0.1), liquid_rgb=(1.0, 0.8, 0.25),
                             straps=8, satellites=0)
    colors = [(0.7, 0.35, 0.98), (0.15, 0.85, 0.95), (0.8, 0.5, 1.0), (0.4, 0.9, 0.98),
              (0.9, 0.45, 0.98), (0.25, 0.75, 1.0), (0.95, 0.7, 0.25), (0.2, 0.85, 0.55)]
    for i, rgb in enumerate(colors):
        a = (i * math.pi * 2) / 8
        elev = (i % 2) * 0.5 - 0.15
        loc = (math.cos(a) * 1.5, math.sin(a) * 1.5, elev)
        node = icosphere(f"ev_node_{i}", 0.3, col, location=loc, subdivisions=2, flat=True)
        assign_mat(node, mat_crystal(f"EvN{i}", rgb=rgb, em=rgb, strength=3.2))
        shell = uv_sphere(f"ev_shell_{i}", 0.4, col, location=loc, segments=24, rings=14)
        assign_mat(shell, mat_glass(f"EvS{i}", rgb=rgb, em=rgb, strength=1.5))


def build_hub(col):
    build_chrome_ribbon_hero("hub", col, radius=1.2,
                             glass_rgb=(0.1, 0.5, 0.9), liquid_rgb=(0.25, 0.95, 1.0),
                             straps=13, satellites=0)
    gold = faceted_chrome_strap("hub_gold", 1.65, 0.07, col, tilt_x=math.pi / 2.3, major_seg=30)
    assign_mat(gold, mat_gold("HubGold"))


def build_agent_skills(col):
    chrome = mat_chrome("DNAChrome")
    liquid = mat_liquid("DNALiquid", rgb=(0.2, 0.95, 0.6), strength=8.0)
    for strand, phase in (("a", 0.0), ("b", math.pi)):
        obj = helix_tube(f"dna_{strand}", col, radius=0.5, height=2.4, turns=4.0, tube=0.07,
                         phase=phase, segs=140, faceted=True)
        assign_mat(obj, chrome)
    for i in range(12):
        t = i / 11
        y = (t - 0.5) * 2.2
        a = t * math.pi * 4.0
        r = 0.5
        mid = (math.cos(a) * 0.01, math.sin(a) * 0.01, y)
        # approximate rung
        rung = cylinder(f"dna_rung_{i}", 0.018, r * 2, col, location=(0, 0, y), vertices=8)
        rung.rotation_euler = (0, math.pi / 2, a)
        assign_mat(rung, liquid)
    core = cylinder("dna_core", 0.15, 2.2, col, vertices=20)
    assign_mat(core, mat_glass("DNAGlass", rgb=(0.4, 0.15, 0.7), em=(0.7, 0.4, 1.0), strength=2.0))


def build_content_engine(col):
    build_chrome_ribbon_hero("content", col, radius=0.95,
                             glass_rgb=(0.9, 0.35, 0.1), liquid_rgb=(1.0, 0.45, 0.55),
                             straps=9, satellites=0)
    gun = mat_gunmetal("ContentGun")
    gold = mat_gold("ContentGold")
    bpy.ops.mesh.primitive_torus_add(major_radius=1.2, minor_radius=0.16, major_segments=28,
                                     minor_segments=4, rotation=(math.pi / 2, 0, 0))
    ring = bpy.context.active_object
    ring.name = "content_ring"
    for c in list(ring.users_collection):
        c.objects.unlink(ring)
    link_object(ring, col)
    shade_flat(ring)
    assign_mat(ring, gun)
    for i in range(10):
        a = (i * math.pi * 2) / 10
        mesh = bpy.data.meshes.new(f"blade_{i}")
        bm = bmesh.new()
        bmesh.ops.create_cube(bm, size=1.0)
        bm.to_mesh(mesh)
        bm.free()
        obj = new_mesh_object(f"content_blade_{i}", mesh, col)
        obj.scale = (0.6, 0.18, 0.08)
        obj.location = (math.cos(a) * 0.8, math.sin(a) * 0.8, 0)
        obj.rotation_euler = (0, 0, a)
        shade_flat(obj)
        assign_mat(obj, gold)


def build_market_ping(col):
    glass = mat_glass("PingGlass", rgb=(0.05, 0.55, 0.5), em=(0.2, 0.95, 0.85), strength=2.2)
    plasma = mat_plasma("PingPlasma", rgb=(0.2, 0.95, 0.85), strength=12.0)
    for i in range(10):
        t = i / 9
        y = (t - 0.5) * 2.0
        r = 0.35 + math.sin(t * math.pi) * 0.65
        bpy.ops.mesh.primitive_torus_add(major_radius=r, minor_radius=0.055, major_segments=28,
                                         minor_segments=4, location=(0, 0, y), rotation=(math.pi / 2, 0, 0))
        ring = bpy.context.active_object
        ring.name = f"ping_ring_{i}"
        for c in list(ring.users_collection):
            c.objects.unlink(ring)
        link_object(ring, col)
        shade_flat(ring)
        assign_mat(ring, glass)
    beam = cylinder("ping_beam", 0.04, 2.2, col, vertices=16)
    assign_mat(beam, plasma)


def build_radar_news(col):
    build_chrome_ribbon_hero("news", col, radius=0.95,
                             glass_rgb=(0.05, 0.5, 0.3), liquid_rgb=(0.1, 0.95, 0.5),
                             straps=8, satellites=0)
    petal = mat_crystal("NewsPetal", rgb=(0.05, 0.45, 0.3), em=(0.1, 0.9, 0.5), strength=3.0)
    for i in range(5):
        a = (i * math.pi * 2) / 5
        p = octahedron(f"news_petal_{i}", 0.6, col,
                       location=(math.cos(a) * 0.28, math.sin(a) * 0.28, 0), scale=(0.35, 0.16, 1.5))
        p.rotation_euler = (0.1, 0, -a)
        assign_mat(p, petal)


def build_security_scan(col):
    glass = mat_glass("SecGlass", rgb=(0.4, 0.05, 0.4), em=(1.0, 0.4, 0.75), strength=2.0)
    cry = mat_crystal("SecCry", rgb=(0.7, 0.08, 0.15), em=(1.0, 0.15, 0.3), strength=4.0)
    scan = mat_plasma("SecScan", rgb=(1.0, 0.8, 0.2), strength=14.0)
    top = uv_sphere("sec_top", 0.95, col, location=(0, 0, 0.05), segments=40, rings=22)
    assign_mat(top, glass)
    bot = uv_sphere("sec_bot", 0.95, col, location=(0, 0, -0.05), segments=40, rings=22)
    assign_mat(bot, glass)
    crystal = octahedron("sec_crystal", 0.45, col, scale=(0.8, 0.8, 1.4))
    assign_mat(crystal, cry)
    beam = cylinder("sec_scan", 0.04, 3.1, col, vertices=16)
    beam.rotation_euler = (0, math.pi / 2, 0)
    assign_mat(beam, scan)


def build_skills_eval(col):
    build_chrome_ribbon_hero("eval", col, radius=1.0,
                             glass_rgb=(0.4, 0.15, 0.75), liquid_rgb=(0.75, 0.45, 1.0),
                             straps=9, satellites=0)
    emit = mat_plasma("EvalNode", rgb=(0.1, 0.95, 0.55), strength=10.0)
    for i in range(8):
        a = (i * math.pi * 2) / 8
        n = uv_sphere(f"eval_node_{i}", 0.09, col,
                      location=(math.cos(a) * 1.0, math.sin(a) * 1.0, math.sin(a * 2) * 0.35),
                      segments=16, rings=10)
        assign_mat(n, emit)


EMBLEMS = [
    ("dup-protocol", build_protocol),
    ("dup-presenter", build_presenter),
    ("dup-market-radar", build_market_radar),
    ("dup-skill-trust-plane", build_trust),
    ("dup-lab", build_lab),
    ("dup-policy-gate", build_policy_gate),
    ("dup-protocol-experimental", build_experimental),
    ("dup-evidence-graph", build_evidence),
    ("dup-labs-hub", build_hub),
    ("dup-agent-skills", build_agent_skills),
    ("dup-content-engine", build_content_engine),
    ("dup-market-ping", build_market_ping),
    ("dup-radar-news-mcp", build_radar_news),
    ("dup-skill-security-scan", build_security_scan),
    ("dup-skills-eval", build_skills_eval),
]


def export_scene_glb(out_path: Path) -> None:
    meshes = [o for o in bpy.context.scene.objects if o.type == "MESH"]
    log(f"meshes: {len(meshes)}")
    if not meshes:
        raise RuntimeError(f"no meshes for {out_path.name}")
    for obj in meshes:
        obj.hide_set(False)
        try:
            apply_modifiers(obj)
        except Exception as exc:  # noqa: BLE001
            log(f"mod skip {obj.name}: {exc}")
    out_path.parent.mkdir(parents=True, exist_ok=True)
    bpy.ops.export_scene.gltf(
        filepath=str(out_path), use_selection=False, export_format="GLB",
        export_apply=True, export_yup=True, export_materials="EXPORT",
    )
    size = out_path.stat().st_size
    log(f"exported {out_path.name} ({size} bytes)")
    if size < 4096:
        raise RuntimeError(f"GLB too small: {out_path}")


def main() -> int:
    import sys

    args = sys.argv[sys.argv.index("--") + 1 :] if "--" in sys.argv else []
    only = {a for a in args if not a.startswith("-")}
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    bpy.ops.wm.read_factory_settings(use_empty=False)
    built = 0
    for emblem_id, builder in EMBLEMS:
        if only and emblem_id not in only:
            continue
        log(f"building {emblem_id} (card-faithful chrome-ribbon)")
        reset_scene()
        col = new_collection(emblem_id)
        builder(col)
        export_scene_glb(OUT_DIR / f"{emblem_id}.glb")
        built += 1
    files = sorted(p.name for p in OUT_DIR.glob("*.glb"))
    (OUT_DIR / "manifest.json").write_text(
        json.dumps({"emblems": files, "count": len(files), "quality": "card_faithful_ribbon_v1"}, indent=2),
        encoding="utf-8",
    )
    log(f"done: built={built} total_on_disk={len(files)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
