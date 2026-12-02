"""Preview REAL product sculpture GLBs (cinema/product_emblems/glb) — the center path."""
from __future__ import annotations

import math
import sys
from pathlib import Path

import bpy

ROOT = Path(__file__).resolve().parent.parent
GLB_DIR = ROOT / "public" / "cinema" / "product_emblems" / "glb"
OUT = ROOT / "public" / "cinema" / "product_emblems" / "capture" / "preview" / "sculptures"

IDS = (
    "dup-protocol",
    "dup-presenter",
)


def log(msg: str) -> None:
    print(f"[sculpture-preview] {msg}", flush=True)


def reset() -> None:
    bpy.ops.object.select_all(action="SELECT")
    bpy.ops.object.delete(use_global=False)


def setup() -> None:
    world = bpy.data.worlds.new("W")
    bpy.context.scene.world = world
    world.use_nodes = True
    bg = world.node_tree.nodes.get("Background")
    if bg:
        bg.inputs["Color"].default_value = (0.02, 0.03, 0.05, 1)
        bg.inputs["Strength"].default_value = 0.5

    cam_d = bpy.data.cameras.new("C")
    cam_d.lens = 50
    cam = bpy.data.objects.new("C", cam_d)
    bpy.context.scene.collection.objects.link(cam)
    cam.location = (3.4, -3.8, 2.0)
    cam.rotation_euler = (-cam.location).to_track_quat("-Z", "Y").to_euler()
    bpy.context.scene.camera = cam

    for name, energy, loc, col in (
        ("K", 280, (2.8, -1.6, 3.6), (1, 1, 1)),
        ("R", 160, (-2.6, 2.2, 2.0), (0.55, 0.85, 1.0)),
        ("F", 70, (0.4, 3.2, 1.2), (1, 1, 1)),
    ):
        l = bpy.data.lights.new(name, type="AREA")
        l.energy = energy
        l.size = 3
        l.color = col
        o = bpy.data.objects.new(name, l)
        bpy.context.scene.collection.objects.link(o)
        o.location = loc


def render_one(eid: str) -> None:
    reset()
    setup()
    path = GLB_DIR / f"{eid}.glb"
    if not path.is_file():
        raise FileNotFoundError(path)
    before = set(bpy.data.objects)
    bpy.ops.import_scene.gltf(filepath=str(path))
    added = [o for o in bpy.data.objects if o not in before and o.type == "MESH"]
    if not added:
        raise RuntimeError(f"no mesh {eid}")
    bpy.ops.object.select_all(action="DESELECT")
    for o in added:
        o.select_set(True)
    bpy.context.view_layer.objects.active = added[0]
    if len(added) > 1:
        bpy.ops.object.join()
    root = bpy.context.view_layer.objects.active
    assert root
    bpy.ops.object.origin_set(type="ORIGIN_GEOMETRY", center="BOUNDS")
    root.location = (0, 0, 0)
    m = max(root.dimensions) or 1.0
    root.scale = (2.4 / m, 2.4 / m, 2.4 / m)
    bpy.ops.object.transform_apply(location=False, rotation=False, scale=True)
    root.rotation_euler = (math.radians(10), math.radians(25), math.radians(-15))

    sc = bpy.context.scene
    sc.render.engine = "BLENDER_EEVEE"
    sc.render.resolution_x = 1024
    sc.render.resolution_y = 1024
    sc.render.film_transparent = True
    sc.render.image_settings.file_format = "PNG"
    OUT.mkdir(parents=True, exist_ok=True)
    out = OUT / f"{eid}.png"
    sc.render.filepath = str(out)
    bpy.ops.render.render(write_still=True)
    log(f"{eid} sculpture -> {out} ({out.stat().st_size})")


def main() -> int:
    args = sys.argv[sys.argv.index("--") + 1 :] if "--" in sys.argv else []
    ids = [a for a in args if not a.startswith("-")] or list(IDS)
    for eid in ids:
        render_one(eid)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
