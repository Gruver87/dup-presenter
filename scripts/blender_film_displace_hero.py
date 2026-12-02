"""Film-Medal hero bake — readable Runway emblem plate (not chaotic displace blob).

Builds an ORBITABLE volume from a neural-cinema crop:
  thick rounded medal + CLEAR planar film face + chrome bezel/rings.

Run (Blender 5.3):
  & "...\\blender.exe" -b -P scripts/blender_film_displace_hero.py -- --all
  & "...\\blender.exe" -b -P scripts/blender_film_displace_hero.py -- --id dup-protocol
"""
from __future__ import annotations

import hashlib
import json
import math
import sys
from pathlib import Path

import bpy
import bmesh

SCRIPT_DIR = Path(__file__).resolve().parent
ROOT = SCRIPT_DIR.parent
sys.path.insert(0, str(SCRIPT_DIR))
from hero_capture_catalog import CHAPTER_HEROES as HEROES  # noqa: E402

FRAMES = ROOT / "public" / "cinema" / "universe3d_frames"
OUT_DIR = ROOT / "public" / "cinema" / "product_emblems" / "capture"
QUALITY = "runway_film_medal_v1"


def log(msg: str) -> None:
    print(f"[film-medal] {msg}", flush=True)


def argv_after_dd() -> list[str]:
    if "--" in sys.argv:
        return sys.argv[sys.argv.index("--") + 1 :]
    return []


def reset_scene() -> None:
    bpy.ops.object.select_all(action="SELECT")
    bpy.ops.object.delete(use_global=False)
    for block in (bpy.data.meshes, bpy.data.materials, bpy.data.images, bpy.data.textures):
        for b in list(block):
            if b.users == 0:
                block.remove(b)


def load_image(path: Path) -> bpy.types.Image:
    img = bpy.data.images.load(str(path), check_existing=False)
    img.colorspace_settings.name = "sRGB"
    return img


def make_film_face_mat(name: str, img: bpy.types.Image) -> bpy.types.Material:
    """Front face: film is clearly readable (planar UV), slight emissive + clearcoat."""
    mat = bpy.data.materials.new(name=name)
    mat.use_nodes = True
    nt = mat.node_tree
    for n in list(nt.nodes):
        nt.nodes.remove(n)
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")
    tex = nt.nodes.new("ShaderNodeTexImage")
    tex.image = img
    tex.interpolation = "Closest"
    nt.links.new(tex.outputs["Color"], bsdf.inputs["Base Color"])
    em_c = bsdf.inputs.get("Emission Color") or bsdf.inputs.get("Emission")
    if em_c is not None:
        nt.links.new(tex.outputs["Color"], em_c)
    em = bsdf.inputs.get("Emission Strength")
    if em is not None:
        em.default_value = 0.35
    bsdf.inputs["Metallic"].default_value = 0.15
    bsdf.inputs["Roughness"].default_value = 0.35
    coat = bsdf.inputs.get("Coat Weight") or bsdf.inputs.get("Clearcoat")
    if coat is not None:
        coat.default_value = 0.85
    coat_r = bsdf.inputs.get("Coat Roughness") or bsdf.inputs.get("Clearcoat Roughness")
    if coat_r is not None:
        coat_r.default_value = 0.06
    nt.links.new(bsdf.outputs[0], out.inputs[0])
    return mat


def make_chrome_mat(name: str, *, gold: bool = False) -> bpy.types.Material:
    mat = bpy.data.materials.new(name=name)
    mat.use_nodes = True
    nt = mat.node_tree
    bsdf = nt.nodes.get("Principled BSDF")
    if bsdf is None:
        for n in nt.nodes:
            if n.type == "BSDF_PRINCIPLED":
                bsdf = n
                break
    assert bsdf is not None
    if gold:
        bsdf.inputs["Base Color"].default_value = (0.9, 0.62, 0.15, 1)
    else:
        bsdf.inputs["Base Color"].default_value = (0.78, 0.84, 0.92, 1)
    bsdf.inputs["Metallic"].default_value = 1.0
    bsdf.inputs["Roughness"].default_value = 0.14
    coat = bsdf.inputs.get("Coat Weight") or bsdf.inputs.get("Clearcoat")
    if coat is not None:
        coat.default_value = 1.0
    return mat


def apply_mods(obj: bpy.types.Object) -> None:
    bpy.context.view_layer.objects.active = obj
    obj.select_set(True)
    for mod in list(obj.modifiers):
        try:
            bpy.ops.object.modifier_apply(modifier=mod.name)
        except Exception as exc:  # noqa: BLE001
            log(f"mod skip {obj.name}/{mod.name}: {exc}")
    obj.select_set(False)


def build_medal_body(img: bpy.types.Image, *, gold: bool) -> bpy.types.Object:
    """Thick rounded box medal — front face gets planar film UV (readable)."""
    bpy.ops.mesh.primitive_cube_add(size=2.0, location=(0, 0, 0))
    body = bpy.context.active_object
    assert body is not None
    body.name = "film_medal_body"
    body.scale = (1.0, 1.0, 0.14)
    bpy.ops.object.transform_apply(location=False, rotation=False, scale=True)

    # Bevel for coin-like edge
    bev = body.modifiers.new("Bevel", type="BEVEL")
    bev.width = 0.06
    bev.segments = 4
    bev.limit_method = "ANGLE"
    sub = body.modifiers.new("Subsurf", type="SUBSURF")
    sub.levels = 2
    sub.render_levels = 2
    apply_mods(body)

    # Planar project from +Z so the film face is upright and readable
    bpy.context.view_layer.objects.active = body
    body.select_set(True)
    bpy.ops.object.mode_set(mode="EDIT")
    bpy.ops.mesh.select_all(action="SELECT")
    bpy.ops.uv.cube_project(cube_size=2.0)
    bpy.ops.object.mode_set(mode="OBJECT")

    # Prefer projecting from camera/+Y for front: use Project from View alternative via smart project
    bpy.ops.object.mode_set(mode="EDIT")
    bpy.ops.mesh.select_all(action="SELECT")
    bpy.ops.uv.smart_project(angle_limit=math.radians(66), island_margin=0.02)
    bpy.ops.object.mode_set(mode="OBJECT")
    body.select_set(False)

    film = make_film_face_mat("FilmMedalFace", img)
    chrome = make_chrome_mat("MedalChrome", gold=gold)
    # Slot 0 = film (most faces), we'll assign chrome to side faces by normal
    body.data.materials.append(film)
    body.data.materials.append(chrome)

    # Faces with normal mostly in XY plane (edges) → chrome; ±Z → film
    mesh = body.data
    for poly in mesh.polygons:
        n = poly.normal
        if abs(n.z) < 0.55:
            poly.material_index = 1
        else:
            poly.material_index = 0
        poly.use_smooth = True

    # Ensure front (+Z) gets clean planar UV mapped 0..1
    _planar_uv_front(body)
    return body


def _planar_uv_front(obj: bpy.types.Object) -> None:
    """Map XY of mesh into UV 0..1 so the Runway crop reads correctly on the face."""
    mesh = obj.data
    if not mesh.uv_layers:
        mesh.uv_layers.new(name="UVMap")
    uv_layer = mesh.uv_layers.active
    assert uv_layer is not None
    # Bounds in XY
    xs = [v.co.x for v in mesh.vertices]
    ys = [v.co.y for v in mesh.vertices]
    min_x, max_x = min(xs), max(xs)
    min_y, max_y = min(ys), max(ys)
    dx = max(max_x - min_x, 1e-6)
    dy = max(max_y - min_y, 1e-6)
    for poly in mesh.polygons:
        if abs(poly.normal.z) < 0.55:
            continue
        for li in poly.loop_indices:
            vi = mesh.loops[li].vertex_index
            co = mesh.vertices[vi].co
            u = (co.x - min_x) / dx
            v = (co.y - min_y) / dy
            # Flip V so image is upright in glTF Y-up after export
            uv_layer.data[li].uv = (u, 1.0 - v)


def add_bezel_and_rings(*, gold: bool) -> None:
    chrome = make_chrome_mat("CaptureChrome", gold=gold)
    # Outer bezel torus in medal plane
    bpy.ops.mesh.primitive_torus_add(
        major_radius=1.28,
        minor_radius=0.045,
        major_segments=96,
        minor_segments=16,
        location=(0, 0, 0),
        rotation=(math.pi / 2, 0, 0),
    )
    bezel = bpy.context.active_object
    assert bezel is not None
    bezel.name = "capture_bezel"
    bezel.data.materials.append(chrome)
    for p in bezel.data.polygons:
        p.use_smooth = True

    # Thin accent rings (readable armature, not hiding the face)
    specs = (
        (1.05, 0.018, (math.pi / 2, 0.15, 0), 0.02),
        (1.15, 0.014, (0.25, math.pi / 2, 0.3), -0.02),
    )
    for i, (maj, minor, rot, z) in enumerate(specs):
        bpy.ops.mesh.primitive_torus_add(
            major_radius=maj,
            minor_radius=minor,
            major_segments=64,
            minor_segments=12,
            location=(0, 0, z),
            rotation=rot,
        )
        ring = bpy.context.active_object
        assert ring is not None
        ring.name = f"capture_armature_{i}"
        ring.data.materials.append(chrome)
        for p in ring.data.polygons:
            p.use_smooth = True


def export_glb(path: Path) -> int:
    meshes = [o for o in bpy.context.scene.objects if o.type == "MESH"]
    if not meshes:
        raise RuntimeError(f"no meshes for {path.name}")
    path.parent.mkdir(parents=True, exist_ok=True)
    bpy.ops.export_scene.gltf(
        filepath=str(path),
        use_selection=False,
        export_format="GLB",
        export_apply=True,
        export_yup=True,
        export_materials="EXPORT",
        export_texcoords=True,
        export_normals=True,
        export_image_format="JPEG",
    )
    size = path.stat().st_size
    if size < 4096:
        raise RuntimeError(f"GLB too small: {path}")
    return size


def count_tris() -> int:
    total = 0
    for obj in bpy.context.scene.objects:
        if obj.type != "MESH":
            continue
        mesh = obj.data
        mesh.calc_loop_triangles()
        total += len(mesh.loop_triangles)
    return total


def bake_one(emblem_id: str) -> dict:
    cfg = HEROES[emblem_id]
    frame_name = str(cfg["frame"])
    frame_path = FRAMES / frame_name

    reset_scene()
    crop_path = OUT_DIR / f"{emblem_id}_crop.png"
    if not crop_path.is_file():
        raise FileNotFoundError(
            f"missing crop {crop_path}; run: python scripts/hero_capture_local.py --bake"
        )
    if not frame_path.is_file():
        log(f"warn: still frame missing {frame_path.name}; using crop only")
    img = load_image(crop_path)
    gold = cfg["armature"] == "gold"
    _body = build_medal_body(img, gold=gold)
    _ = _body
    add_bezel_and_rings(gold=gold)

    # Orient medal facing camera (+Y in Blender → forward after Y-up export)
    for obj in list(bpy.context.scene.objects):
        if obj.type == "MESH":
            obj.rotation_euler = (math.radians(90), 0, 0)

    out_path = OUT_DIR / f"{emblem_id}.glb"
    size = export_glb(out_path)
    raw = out_path.read_bytes()
    if raw[:4] != b"glTF":
        raise RuntimeError(f"bad GLB magic: {out_path}")
    sha = hashlib.sha256(raw).hexdigest()
    tris = count_tris()
    log(f"exported {out_path.name} bytes={size} tris≈{tris} sha={sha[:12]}")
    return {
        "id": emblem_id,
        "glb": f"cinema/product_emblems/capture/{emblem_id}.glb",
        "source_frame": f"cinema/universe3d_frames/{frame_name}",
        "source_skin": f"cinema/product_emblems/capture/{emblem_id}_crop.png",
        "crop": f"cinema/product_emblems/capture/{emblem_id}_crop.png",
        "bytes": size,
        "sha256": sha,
        "approx_tris": tris,
        "displace": 0.0,
        "quality": QUALITY,
    }


def _parse_ids(args: list[str]) -> list[str]:
    if "--all" in args or not args:
        return list(HEROES.keys())
    ids: list[str] = []
    i = 0
    while i < len(args):
        if args[i] == "--id":
            if i + 1 >= len(args):
                raise SystemExit("usage: --id <emblem-id> [--id <emblem-id> ...]")
            ids.append(args[i + 1])
            i += 2
            continue
        if not args[i].startswith("-"):
            ids.append(args[i])
        i += 1
    return ids


def main() -> int:
    args = argv_after_dd()
    ids = _parse_ids(args)

    OUT_DIR.mkdir(parents=True, exist_ok=True)
    man_path = OUT_DIR / "capture_manifest.json"
    by_id: dict[str, dict] = {}
    if man_path.is_file():
        try:
            prev = json.loads(man_path.read_text(encoding="utf-8"))
            for e in prev.get("emblems") or []:
                if isinstance(e, dict) and e.get("id"):
                    by_id[str(e["id"])] = e
        except Exception as exc:  # noqa: BLE001
            log(f"warn: could not merge previous manifest: {exc}")

    for emblem_id in ids:
        if emblem_id not in HEROES:
            raise SystemExit(f"unknown emblem id {emblem_id!r}; known={list(HEROES)}")
        log(f"baking {emblem_id}")
        by_id[emblem_id] = bake_one(emblem_id)

    ordered = [by_id[k] for k in HEROES if k in by_id]
    for k, v in by_id.items():
        if k not in HEROES:
            ordered.append(v)

    manifest = {
        "quality": QUALITY,
        "local_only": False,
        "provider": "runway_skin + blender_film_medal",
        "connected_api": "RUNWAYML_API_SECRET (skin from I2V/HD crops)",
        "emblems": ordered,
        "count": len(ordered),
    }
    man_path.write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    log(f"manifest -> {man_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
