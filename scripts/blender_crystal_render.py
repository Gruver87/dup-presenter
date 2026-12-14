#!/usr/bin/env python3
"""Offline Cycles CPU + OpenImageDenoise stills/orbit for premium crystal GLBs.

Usage (host Python — finds Blender, fail-closed if missing):
  python scripts/blender_crystal_render.py --glb public/models3d/x.glb --out out/crystal_plate.png
  python scripts/blender_crystal_render.py --glb … --out out/orbit/frame.png --frames 90 --fps 30

Inside Blender:
  blender --background --python scripts/blender_crystal_render.py -- --glb … --out …

Dark cosmic world (#020617), Principled chrome / transmission glass / neon core,
CYCLES device=CPU, samples=24, OIDN denoise, soft Fog Glow when compositor allows.
"""
from __future__ import annotations

import argparse
import math
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def log(msg: str) -> None:
    print(f"[blender-crystal] {msg}", flush=True)


def fail(msg: str) -> None:
    raise SystemExit(f"[blender-crystal] FAIL: {msg}")


def find_blender() -> str | None:
    which = shutil.which("blender")
    if which:
        return which
    if sys.platform == "win32":
        candidates = [
            Path(os.environ.get("ProgramFiles", r"C:\Program Files")) / "Blender Foundation",
            Path(os.environ.get("ProgramFiles(x86)", r"C:\Program Files (x86)")) / "Blender Foundation",
            Path(os.environ.get("LOCALAPPDATA", "")) / "Programs" / "Blender Foundation",
        ]
        for base in candidates:
            if not base.is_dir():
                continue
            for child in sorted(base.glob("Blender *"), reverse=True):
                exe = child / "blender.exe"
                if exe.is_file():
                    return str(exe)
    return None


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--glb", required=True, help="Input .glb path (absolute or repo-relative)")
    p.add_argument("--out", required=True, help="Output PNG (or stem for --frames orbit)")
    p.add_argument("--frames", type=int, default=1, help="Orbit frames (default 1 still)")
    p.add_argument("--fps", type=int, default=30, help="Nominal fps metadata for orbit (default 30)")
    p.add_argument("--res-x", type=int, default=1920)
    p.add_argument("--res-y", type=int, default=1080)
    p.add_argument("--samples", type=int, default=24, help="Cycles samples (CPU + OIDN)")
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
    if glb.suffix.lower() != ".glb":
        fail(f"expected .glb, got {glb.suffix}")
    blender = find_blender()
    if not blender:
        fail(
            "Blender not found in PATH (and no Blender Foundation install under Program Files). "
            "Install free Blender from https://www.blender.org/download/ then re-run, "
            "or add `blender` to PATH."
        )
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
        "--frames",
        str(args.frames),
        "--fps",
        str(args.fps),
        "--res-x",
        str(args.res_x),
        "--res-y",
        str(args.res_y),
        "--samples",
        str(args.samples),
    ]
    log(f"exec: {blender}")
    proc = subprocess.run(cmd, cwd=str(ROOT))
    return int(proc.returncode)


def _inside_blender() -> bool:
    try:
        import bpy  # noqa: F401

        return True
    except ImportError:
        return False


def blender_render(args: argparse.Namespace) -> None:
    import bpy
    import mathutils

    glb = resolve_path(args.glb)
    out = resolve_path(args.out)
    if not glb.is_file():
        fail(f"GLB not found: {glb}")

    bpy.ops.wm.read_factory_settings(use_empty=True)
    scene = bpy.context.scene

    before = set(bpy.data.objects)
    bpy.ops.import_scene.gltf(filepath=str(glb))
    meshes = [o for o in bpy.data.objects if o not in before and o.type == "MESH"]
    if not meshes:
        fail(f"no mesh imported from {glb}")

    # Cosmic world #020617 + soft blue haze
    world = bpy.data.worlds.new("CrystalCosmos")
    scene.world = world
    world.use_nodes = True
    nt = world.node_tree
    nt.nodes.clear()
    bg = nt.nodes.new("ShaderNodeBackground")
    bg.inputs["Color"].default_value = (0.012, 0.01, 0.05, 1.0)  # deep violet void
    bg.inputs["Strength"].default_value = 0.35
    out_w = nt.nodes.new("ShaderNodeOutputWorld")
    nt.links.new(bg.outputs["Background"], out_w.inputs["Surface"])

    def make_mat(name: str, kind: str):
        mat = bpy.data.materials.new(name)
        mat.use_nodes = True
        nodes = mat.node_tree.nodes
        links = mat.node_tree.links
        nodes.clear()
        out_n = nodes.new("ShaderNodeOutputMaterial")
        bsdf = nodes.new("ShaderNodeBsdfPrincipled")
        links.new(bsdf.outputs["BSDF"], out_n.inputs["Surface"])
        if kind == "chrome":
            bsdf.inputs["Base Color"].default_value = (0.118, 0.161, 0.231, 1)  # #1e293b
            bsdf.inputs["Metallic"].default_value = 1.0
            bsdf.inputs["Roughness"].default_value = 0.08
            if "Coat Weight" in bsdf.inputs:
                bsdf.inputs["Coat Weight"].default_value = 1.0
                bsdf.inputs["Coat Roughness"].default_value = 0.05
            if "Iridescence" in bsdf.inputs:
                bsdf.inputs["Iridescence"].default_value = 0.85
        elif kind == "glass":
            bsdf.inputs["Base Color"].default_value = (0.01, 0.52, 0.78, 1)  # #0284c7
            bsdf.inputs["Metallic"].default_value = 0.0
            bsdf.inputs["Roughness"].default_value = 0.05
            if "Transmission Weight" in bsdf.inputs:
                bsdf.inputs["Transmission Weight"].default_value = 0.95
            elif "Transmission" in bsdf.inputs:
                bsdf.inputs["Transmission"].default_value = 0.95
            bsdf.inputs["IOR"].default_value = 1.52
            if "Iridescence" in bsdf.inputs:
                bsdf.inputs["Iridescence"].default_value = 1.0
            if "Emission Color" in bsdf.inputs:
                bsdf.inputs["Emission Color"].default_value = (0.12, 0.25, 0.69, 1)
            if "Emission Strength" in bsdf.inputs:
                bsdf.inputs["Emission Strength"].default_value = 0.35
            mat.blend_method = "HASHED"
        else:
            bsdf.inputs["Base Color"].default_value = (0.055, 0.65, 0.91, 1)  # #0ea5e9
            bsdf.inputs["Emission Color"].default_value = (0.0, 0.83, 1.0, 1)  # #00d4ff
            if "Emission Strength" in bsdf.inputs:
                bsdf.inputs["Emission Strength"].default_value = 5.5
            bsdf.inputs["Roughness"].default_value = 0.22
        return mat

    chrome = make_mat("CrystalChrome", "chrome")
    glass = make_mat("CrystalGlass", "glass")
    core = make_mat("CrystalCore", "core")

    CORE_RE = re.compile(r"core|heart|nucleus|reactor|hub|emit|glow", re.I)
    CHROME_RE = re.compile(
        r"chrome|ring|rim|torus|gyro|orbit|cage|rail|frame|gear|blade|iris|shell|gimbal|wire|seal",
        re.I,
    )
    GLASS_RE = re.compile(r"glass|crystal|gem|shard|petal|dome|lens|prism|icosa|octa", re.I)

    min_c = mathutils.Vector((1e9, 1e9, 1e9))
    max_c = mathutils.Vector((-1e9, -1e9, -1e9))
    for o in meshes:
        for corner in o.bound_box:
            w = o.matrix_world @ mathutils.Vector(corner)
            min_c = mathutils.Vector((min(min_c.x, w.x), min(min_c.y, w.y), min(min_c.z, w.z)))
            max_c = mathutils.Vector((max(max_c.x, w.x), max(max_c.y, w.y), max(max_c.z, w.z)))
    center = (min_c + max_c) * 0.5
    radius = (max_c - min_c).length * 0.5 or 1.0

    for o in meshes:
        name = o.name
        kind = "chrome"
        if CORE_RE.search(name):
            kind = "core"
        elif GLASS_RE.search(name):
            kind = "glass"
        elif CHROME_RE.search(name):
            kind = "chrome"
        else:
            oc = o.matrix_world.translation
            dist = (oc - center).length
            dims = o.dimensions
            longest = max(dims.x, dims.y, dims.z) or 1.0
            if dist < radius * 0.18 and longest < radius * 0.45:
                kind = "core"
            elif min(dims) / longest < 0.22 and longest > radius * 0.55:
                kind = "chrome"
            elif dist > radius * 0.25:
                kind = "glass"
        mat = core if kind == "core" else glass if kind == "glass" else chrome
        if o.data.materials:
            o.data.materials[0] = mat
        else:
            o.data.materials.append(mat)

    cam_data = bpy.data.cameras.new("CrystalCam")
    cam_data.lens = 50
    cam = bpy.data.objects.new("CrystalCam", cam_data)
    scene.collection.objects.link(cam)
    scene.camera = cam
    cam.location = (center.x + radius * 2.4, center.y - radius * 2.6, center.z + radius * 1.2)
    direction = center - cam.location
    cam.rotation_euler = direction.to_track_quat("-Z", "Y").to_euler()

    def add_area(name: str, energy: float, loc, color):
        light = bpy.data.lights.new(name, type="AREA")
        light.energy = energy
        light.size = radius * 2.5
        light.color = color
        obj = bpy.data.objects.new(name, light)
        scene.collection.objects.link(obj)
        obj.location = loc

    add_area("KeyCyan", 280, (center.x - radius, center.y - radius, center.z + radius * 2), (0.22, 0.85, 1.0))
    add_area("FillMagenta", 160, (center.x + radius * 0.5, center.y + radius, center.z - radius), (0.75, 0.15, 0.95))
    add_area("RimGold", 140, (center.x + radius * 2, center.y, center.z + radius), (0.98, 0.72, 0.18))
    add_area("RimViolet", 120, (center.x - radius * 2, center.y + radius, center.z + radius * 0.5), (0.55, 0.2, 1.0))

    # Cycles CPU + OIDN
    scene.render.engine = "CYCLES"
    cycles = scene.cycles
    cycles.device = "CPU"
    cycles.samples = int(args.samples)
    cycles.use_denoising = True
    if hasattr(cycles, "denoiser"):
        try:
            cycles.denoiser = "OPENIMAGEDENOISE"
        except Exception:
            log("OIDN not available — using Cycles default denoiser")
    scene.render.resolution_x = int(args.res_x)
    scene.render.resolution_y = int(args.res_y)
    scene.render.film_transparent = False
    scene.render.image_settings.file_format = "PNG"
    scene.render.fps = int(args.fps)

    tree = getattr(scene, "node_tree", None)
    if tree is not None:
        scene.use_nodes = True
        tree.nodes.clear()
        rl = tree.nodes.new("CompositorNodeRLayers")
        glare = tree.nodes.new("CompositorNodeGlare")
        glare.glare_type = "FOG_GLOW"
        glare.quality = "MEDIUM"
        if hasattr(glare, "mix"):
            glare.mix = -0.55
        if hasattr(glare, "threshold"):
            glare.threshold = 0.9
        comp = tree.nodes.new("CompositorNodeComposite")
        tree.links.new(rl.outputs["Image"], glare.inputs["Image"])
        tree.links.new(glare.outputs["Image"], comp.inputs["Image"])
    else:
        log("Blender 5.x: compositor Fog Glow skipped (no scene.node_tree); Cycles OIDN still on")

    frames = max(1, int(args.frames))
    out.parent.mkdir(parents=True, exist_ok=True)
    for i in range(frames):
        if frames > 1:
            ang = (2.0 * math.pi * i) / frames
            cam.location = (
                center.x + radius * 2.4 * math.cos(ang),
                center.y + radius * 2.4 * math.sin(ang),
                center.z + radius * 1.1,
            )
            direction = center - cam.location
            cam.rotation_euler = direction.to_track_quat("-Z", "Y").to_euler()
            frame_out = out.with_name(f"{out.stem}_{i:03d}{out.suffix}")
        else:
            frame_out = out
        scene.render.filepath = str(frame_out)
        bpy.ops.render.render(write_still=True)
        log(f"wrote {frame_out}")


def main() -> int:
    argv = sys.argv
    if "--" in argv:
        argv = argv[argv.index("--") + 1 :]
    else:
        argv = argv[1:]

    if not _inside_blender():
        return host_main(argv)

    if not argv:
        fail("missing --glb / --out (pass after blender `--`)")
    args = parse_args(argv)
    blender_render(args)
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except KeyboardInterrupt:
        raise SystemExit(130) from None
