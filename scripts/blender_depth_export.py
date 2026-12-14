#!/usr/bin/env python3
"""Export a normalized depth (mist) PNG from a .glb for ControlNet.

Host usage:
  python scripts/blender_depth_export.py --glb public/models3d/dup-github-constellation-open.glb \\
      --out public/uploads/nexus_depth.png

Fail-closed if Blender missing. Offline only.
"""
from __future__ import annotations

import argparse
import os
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def log(msg: str) -> None:
    print(f"[blender-depth] {msg}", flush=True)


def fail(msg: str) -> None:
    raise SystemExit(f"[blender-depth] FAIL: {msg}")


def find_blender() -> str | None:
    which = shutil.which("blender")
    if which:
        return which
    if sys.platform == "win32":
        bases = [
            Path(os.environ.get("ProgramFiles", r"C:\Program Files")) / "Blender Foundation",
            Path(os.environ.get("LOCALAPPDATA", "")) / "Programs" / "Blender Foundation",
        ]
        for base in bases:
            if not base.is_dir():
                continue
            for child in sorted(base.glob("Blender *"), reverse=True):
                exe = child / "blender.exe"
                if exe.is_file():
                    return str(exe)
    return None


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--glb", required=True)
    p.add_argument("--out", required=True)
    p.add_argument("--res-x", type=int, default=1024)
    p.add_argument("--res-y", type=int, default=1024)
    return p.parse_args(argv)


def resolve_path(raw: str) -> Path:
    path = Path(raw)
    if not path.is_absolute():
        path = (ROOT / path).resolve()
    return path


def host_main(argv: list[str]) -> int:
    if argv and argv[0] == "--":
        argv = argv[1:]
    args = parse_args(argv)
    glb = resolve_path(args.glb)
    out = resolve_path(args.out)
    if not glb.is_file():
        fail(f"GLB not found: {glb}")
    blender = find_blender()
    if not blender:
        fail("Blender not found — install from https://www.blender.org/download/")
    out.parent.mkdir(parents=True, exist_ok=True)
    cmd = [
        blender,
        "--background",
        "--python",
        str(Path(__file__).resolve()),
        "--",
        "--glb",
        str(glb),
        "--out",
        str(out),
        "--res-x",
        str(args.res_x),
        "--res-y",
        str(args.res_y),
    ]
    log(f"exec: {blender}")
    return int(subprocess.run(cmd, cwd=str(ROOT)).returncode)


def blender_depth(args: argparse.Namespace) -> None:
    import bpy
    import mathutils

    glb = resolve_path(args.glb)
    out = resolve_path(args.out)
    bpy.ops.wm.read_factory_settings(use_empty=True)
    scene = bpy.context.scene

    before = set(bpy.data.objects)
    bpy.ops.import_scene.gltf(filepath=str(glb))
    meshes = [o for o in bpy.data.objects if o not in before and o.type == "MESH"]
    if not meshes:
        fail(f"no mesh from {glb}")

    # Flat white materials — depth only cares about geometry
    mat = bpy.data.materials.new("DepthWhite")
    mat.use_nodes = True
    nt = mat.node_tree
    nt.nodes.clear()
    out_n = nt.nodes.new("ShaderNodeOutputMaterial")
    em = nt.nodes.new("ShaderNodeEmission")
    em.inputs["Color"].default_value = (1, 1, 1, 1)
    em.inputs["Strength"].default_value = 1.0
    nt.links.new(em.outputs["Emission"], out_n.inputs["Surface"])
    for o in meshes:
        if o.data.materials:
            o.data.materials[0] = mat
        else:
            o.data.materials.append(mat)

    min_c = mathutils.Vector((1e9, 1e9, 1e9))
    max_c = mathutils.Vector((-1e9, -1e9, -1e9))
    for o in meshes:
        for corner in o.bound_box:
            w = o.matrix_world @ mathutils.Vector(corner)
            min_c = mathutils.Vector((min(min_c.x, w.x), min(min_c.y, w.y), min(min_c.z, w.z)))
            max_c = mathutils.Vector((max(max_c.x, w.x), max(max_c.y, w.y), max(max_c.z, w.z)))
    center = (min_c + max_c) * 0.5
    radius = (max_c - min_c).length * 0.5 or 1.0

    cam_data = bpy.data.cameras.new("DepthCam")
    cam_data.lens = 50
    cam = bpy.data.objects.new("DepthCam", cam_data)
    scene.collection.objects.link(cam)
    scene.camera = cam
    # Match blender_crystal_render framing
    cam.location = (center.x + radius * 2.4, center.y - radius * 2.6, center.z + radius * 1.2)
    direction = center - cam.location
    cam.rotation_euler = direction.to_track_quat("-Z", "Y").to_euler()

    dist = (cam.location - center).length
    scene.world = bpy.data.worlds.new("DepthWorld")
    scene.world.use_nodes = True
    bg = scene.world.node_tree.nodes.get("Background")
    if bg:
        bg.inputs["Color"].default_value = (0, 0, 0, 1)
        bg.inputs["Strength"].default_value = 0.0

    # Fast Workbench / EEVEE silhouette → ControlNet-friendly grayscale.
    # Blender 5.x: mist compositor APIs moved; use Z-pass via Cycles + normalize if available,
    # else emission beauty (still encodes silhouette for CN depth/canny fallbacks).
    scene.render.resolution_x = int(args.res_x)
    scene.render.resolution_y = int(args.res_y)
    scene.render.resolution_percentage = 100
    scene.render.image_settings.file_format = "PNG"
    scene.render.image_settings.color_mode = "BW"
    scene.render.filepath = str(out)

    used_depth = False
    try:
        scene.render.engine = "CYCLES"
        scene.cycles.device = "CPU"
        scene.cycles.samples = 4
        scene.cycles.use_denoising = False
        view = scene.view_layers[0]
        if hasattr(view, "use_pass_z"):
            view.use_pass_z = True
        # Try compositor Z normalize
        scene.use_nodes = True
        tree = scene.node_tree
        if tree is not None:
            tree.nodes.clear()
            rl = tree.nodes.new("CompositorNodeRLayers")
            norm = tree.nodes.new("CompositorNodeNormalize")
            inv = tree.nodes.new("CompositorNodeInvert")
            inv.invert_rgb = True
            comp = tree.nodes.new("CompositorNodeComposite")
            z_sock = None
            for s in rl.outputs:
                if s.name in {"Depth", "Z", "Depth.Z"}:
                    z_sock = s
                    break
            if z_sock is not None:
                tree.links.new(z_sock, norm.inputs["Value"] if "Value" in norm.inputs else list(norm.inputs)[0])
                # Normalize node output name varies
                n_out = norm.outputs[0]
                tree.links.new(n_out, inv.inputs["Color"] if "Color" in inv.inputs else inv.inputs[1])
                inv_out = inv.outputs[0]
                tree.links.new(inv_out, comp.inputs["Image"])
                used_depth = True
                log(f"Cycles Z-pass depth (cam_dist≈{dist:.2f})")
    except Exception as exc:  # noqa: BLE001
        log(f"Cycles depth setup skipped: {exc}")

    if not used_depth:
        try:
            scene.render.engine = "BLENDER_EEVEE_NEXT"
        except Exception:
            try:
                scene.render.engine = "BLENDER_EEVEE"
            except Exception:
                scene.render.engine = "CYCLES"
        log("fallback emission silhouette render")

    bpy.ops.render.render(write_still=True)
    if not out.is_file():
        fail(f"render finished but missing {out}")
    log(f"wrote {out} ({out.stat().st_size} B)")


def main(argv: list[str] | None = None) -> int:
    argv = list(sys.argv[1:] if argv is None else argv)
    try:
        import bpy  # noqa: F401

        if "--" in argv:
            argv = argv[argv.index("--") + 1 :]
        blender_depth(parse_args(argv))
        return 0
    except ImportError:
        return host_main(argv)


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except KeyboardInterrupt:
        raise SystemExit(130) from None
