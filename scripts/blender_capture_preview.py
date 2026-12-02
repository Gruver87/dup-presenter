"""Render orbit stills of capture/*.glb into capture/preview/ (Blender 5.3)."""
from __future__ import annotations

import math
import sys
from pathlib import Path

import bpy

SCRIPT_DIR = Path(__file__).resolve().parent
ROOT = SCRIPT_DIR.parent
CAPTURE = ROOT / "public" / "cinema" / "product_emblems" / "capture"
OUT = CAPTURE / "preview"

IDS = (
    "dup-protocol",
    "dup-presenter",
    "dup-market-radar",
    "dup-skill-trust-plane",
    "dup-lab",
    "dup-policy-gate",
    "dup-protocol-experimental",
    "dup-evidence-graph",
)


def log(msg: str) -> None:
    print(f"[capture-preview] {msg}", flush=True)


def reset() -> None:
    bpy.ops.object.select_all(action="SELECT")
    bpy.ops.object.delete(use_global=False)
    for block in (bpy.data.meshes, bpy.data.materials, bpy.data.images, bpy.data.cameras, bpy.data.lights):
        for b in list(block):
            if b.users == 0:
                block.remove(b)


def setup_world() -> None:
    world = bpy.data.worlds.new("PreviewWorld")
    bpy.context.scene.world = world
    world.use_nodes = True
    nt = world.node_tree
    for n in list(nt.nodes):
        nt.nodes.remove(n)
    out = nt.nodes.new("ShaderNodeOutputWorld")
    bg = nt.nodes.new("ShaderNodeBackground")
    bg.inputs["Color"].default_value = (0.02, 0.03, 0.05, 1)
    bg.inputs["Strength"].default_value = 0.6
    nt.links.new(bg.outputs[0], out.inputs[0])


def frame_object(obj: bpy.types.Object) -> None:
    # Normalize: center + scale to ~2 units
    bpy.ops.object.select_all(action="DESELECT")
    obj.select_set(True)
    bpy.context.view_layer.objects.active = obj
    bpy.ops.object.origin_set(type="ORIGIN_GEOMETRY", center="BOUNDS")
    obj.location = (0, 0, 0)
    dims = obj.dimensions
    m = max(dims.x, dims.y, dims.z) or 1.0
    s = 2.2 / m
    obj.scale = (s, s, s)
    bpy.ops.object.transform_apply(location=False, rotation=False, scale=True)


def add_camera_light() -> None:
    cam_data = bpy.data.cameras.new("PreviewCam")
    cam_data.lens = 50
    cam = bpy.data.objects.new("PreviewCam", cam_data)
    bpy.context.scene.collection.objects.link(cam)
    cam.location = (3.2, -3.6, 1.8)
    # Point at origin
    direction = -cam.location
    cam.rotation_euler = direction.to_track_quat("-Z", "Y").to_euler()
    bpy.context.scene.camera = cam

    key = bpy.data.lights.new("Key", type="AREA")
    key.energy = 250
    key.size = 3
    key_o = bpy.data.objects.new("Key", key)
    bpy.context.scene.collection.objects.link(key_o)
    key_o.location = (2.5, -1.5, 3.5)

    rim = bpy.data.lights.new("Rim", type="AREA")
    rim.energy = 180
    rim.size = 2
    rim.color = (0.55, 0.85, 1.0)
    rim_o = bpy.data.objects.new("Rim", rim)
    bpy.context.scene.collection.objects.link(rim_o)
    rim_o.location = (-2.8, 2.0, 2.2)

    fill = bpy.data.lights.new("Fill", type="AREA")
    fill.energy = 80
    fill.size = 4
    fill_o = bpy.data.objects.new("Fill", fill)
    bpy.context.scene.collection.objects.link(fill_o)
    fill_o.location = (0.5, 3.0, 1.0)


def import_glb(path: Path) -> bpy.types.Object:
    before = set(bpy.data.objects)
    bpy.ops.import_scene.gltf(filepath=str(path))
    added = [o for o in bpy.data.objects if o not in before]
    meshes = [o for o in added if o.type == "MESH"]
    if not meshes:
        raise RuntimeError(f"no mesh in {path.name}")
    # Join into one for framing
    bpy.ops.object.select_all(action="DESELECT")
    for o in meshes:
        o.select_set(True)
    bpy.context.view_layer.objects.active = meshes[0]
    if len(meshes) > 1:
        bpy.ops.object.join()
    root = bpy.context.view_layer.objects.active
    assert root is not None
    return root


def render_one(emblem_id: str) -> Path:
    glb = CAPTURE / f"{emblem_id}.glb"
    if not glb.is_file():
        raise FileNotFoundError(glb)
    reset()
    setup_world()
    root = import_glb(glb)
    frame_object(root)
    # gentle turn for readable silhouette
    root.rotation_euler = (math.radians(8), math.radians(22), math.radians(-12))
    add_camera_light()

    scene = bpy.context.scene
    scene.render.engine = "BLENDER_EEVEE"
    scene.render.resolution_x = 1024
    scene.render.resolution_y = 1024
    scene.render.resolution_percentage = 100
    scene.render.image_settings.file_format = "PNG"
    scene.render.film_transparent = True

    OUT.mkdir(parents=True, exist_ok=True)
    out = OUT / f"{emblem_id}.png"
    scene.render.filepath = str(out)
    bpy.ops.render.render(write_still=True)
    log(f"{emblem_id} -> {out.name} ({out.stat().st_size} B)")
    return out


def main() -> int:
    args = sys.argv[sys.argv.index("--") + 1 :] if "--" in sys.argv else []
    ids = [a for a in args if not a.startswith("-")] or list(IDS)
    for eid in ids:
        render_one(eid)
    log("DONE")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
