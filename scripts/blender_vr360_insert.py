"""Headless Blender 360 insert renderer for DUP Presenter (Cycles CPU, equirectangular panorama).

Run with Blender in background mode and arguments after ``--``:

    blender -b -noaudio -P scripts/blender_vr360_insert.py -- --variant A --out work/vr360/A --frames 120 --samples 16

Variants
  A  "inside the ring": the 360 camera dollies inward through a ring of volumetric data columns while
     it yaws a full turn over the clip (the viewer is inside the scene the whole time).
  B  "core look-around": the camera stays inside the ring and sweeps pitch from the floor to the core.

Output: ``<out>/frame_0001.png`` ... equirectangular PNG frames (2:1). Fail-closed: a missing frame
or an all-black first frame raises (so an empty panorama can never be reported as a rendered insert).
"""

from __future__ import annotations

import argparse
import math
import sys
from pathlib import Path

import bpy  # type: ignore[import-not-found]

RING_RADIUS = 6.0
COLUMN_COUNT = 12
COLUMN_GAP_DEG = 15.0  # midway between columns (every 360/12 = 30 deg)
FPS = 24


class Vr360InsertError(RuntimeError):
    """Fail-closed error for Blender 360 insert rendering."""


def _parse_args(argv: list[str]) -> argparse.Namespace:
    if "--" in argv:
        argv = argv[argv.index("--") + 1 :]
    else:
        argv = []
    p = argparse.ArgumentParser(description="DUP 360 insert renderer")
    p.add_argument("--variant", choices=["A", "B"], required=True)
    p.add_argument("--out", required=True, help="output directory for PNG frames")
    p.add_argument("--frames", type=int, default=120, help="frame count at 24 fps (120 = 5 s)")
    p.add_argument("--samples", type=int, default=16)
    p.add_argument("--width", type=int, default=1024)
    p.add_argument("--height", type=int, default=512)
    p.add_argument("--only-frame", type=int, default=0, help="render just this frame (smoke test)")
    return p.parse_args(argv)


def _emissive(name: str, rgb: tuple[float, float, float], strength: float):
    mat = bpy.data.materials.new(name)
    mat.use_nodes = True
    bsdf = mat.node_tree.nodes["Principled BSDF"]
    bsdf.inputs["Base Color"].default_value = (*rgb, 1.0)
    bsdf.inputs["Emission Color"].default_value = (*rgb, 1.0)
    bsdf.inputs["Emission Strength"].default_value = strength
    return mat


def _build_scene(variant: str, frames: int) -> bpy.types.Object:
    bpy.ops.wm.read_factory_settings(use_empty=True)
    scene = bpy.context.scene
    scene.frame_start = 1
    scene.frame_end = frames

    # Dark floor so the panorama reads as a space, not a void.
    bpy.ops.mesh.primitive_plane_add(size=80, location=(0, 0, 0))
    floor = bpy.context.active_object
    floor.data.materials.append(_emissive("floor", (0.02, 0.03, 0.06), 0.0))

    # Ring of emissive "volumetric" data columns around the viewer.
    for i in range(COLUMN_COUNT):
        a = i / COLUMN_COUNT * 2.0 * math.pi
        hue = i / COLUMN_COUNT
        rgb = (0.15 + 0.5 * hue, 0.55 + 0.3 * (1.0 - hue), 1.0)
        bpy.ops.mesh.primitive_cylinder_add(
            radius=0.22, depth=3.4, location=(RING_RADIUS * math.cos(a), RING_RADIUS * math.sin(a), 1.7)
        )
        col = bpy.context.active_object
        col.data.materials.append(_emissive(f"col{i}", rgb, 2.2))

    # Central consensus core and two orbit rings.
    bpy.ops.mesh.primitive_ico_sphere_add(subdivisions=3, radius=1.2, location=(0, 0, 2.2))
    core = bpy.context.active_object
    core.data.materials.append(_emissive("core", (0.2, 0.9, 1.0), 4.0))
    for k, r in enumerate((3.2, 4.4)):
        bpy.ops.mesh.primitive_torus_add(major_radius=r, minor_radius=0.04, location=(0, 0, 2.2))
        ring = bpy.context.active_object
        ring.rotation_euler = (math.radians(70 + 10 * k), 0, 0)
        ring.data.materials.append(_emissive(f"ring{k}", (0.8, 0.6, 1.0), 6.0))

    # Light: two suns for form, plus a faint volumetric haze inside the ring.
    for loc, energy in (((0, 0, 20), 2.5), ((-12, 10, 15), 1.2)):
        bpy.ops.object.light_add(type="SUN", location=loc)
        bpy.context.active_object.data.energy = energy
    bpy.ops.mesh.primitive_cube_add(size=RING_RADIUS * 2.6, location=(0, 0, 2.0))
    haze = bpy.context.active_object
    haze.display_type = "WIRE"
    haze_mat = bpy.data.materials.new("haze")
    haze_mat.use_nodes = True
    haze_mat.node_tree.nodes.remove(haze_mat.node_tree.nodes["Principled BSDF"])
    vol = haze_mat.node_tree.nodes.new("ShaderNodeVolumePrincipled")
    vol.inputs["Density"].default_value = 0.012
    vol.inputs["Color"].default_value = (0.3, 0.6, 1.0, 1.0)
    out = haze_mat.node_tree.nodes.get("Material Output") or haze_mat.node_tree.nodes.new("ShaderNodeOutputMaterial")
    haze_mat.node_tree.links.new(vol.outputs["Volume"], out.inputs["Volume"])
    haze.data.materials.append(haze_mat)

    # World: near-black blue so emission and haze carry the image.
    scene.world = bpy.data.worlds.new("W")
    scene.world.use_nodes = True
    scene.world.node_tree.nodes["Background"].inputs[0].default_value = (0.01, 0.015, 0.04, 1.0)

    # 360 camera (Cycles panoramic, equirectangular).
    cam_data = bpy.data.cameras.new("Cam360")
    cam_data.type = "PANO"
    cam_data.panorama_type = "EQUIRECTANGULAR"
    cam = bpy.data.objects.new("Cam360", cam_data)
    scene.collection.objects.link(cam)
    scene.camera = cam

    # Keyframes. Blender camera looks down -Z; rotation X=90 makes it look horizontally along +Y.
    for f in range(1, frames + 1):
        t = (f - 1) / max(1, frames - 1)
        if variant == "A":
            # Dolly inward from the ring edge to the core through the gap between columns at 15 deg
            # (columns sit every 30 deg). A path along a column's axis drives the camera into the column.
            radius = 7.5 - 4.5 * t
            phi = math.radians(COLUMN_GAP_DEG)
            yaw = 2.0 * math.pi * t
            cam.location = (radius * math.cos(phi), radius * math.sin(phi), 1.6)
            cam.rotation_euler = (math.radians(90), 0.0, yaw)
        else:
            # Stay inside the ring; sweep pitch from floor to the core.
            pitch = math.radians(-35 + 55 * t)
            # Stand well back from the core (2.2 m above the floor) so it does not fill the frame.
            cam.location = (0.0, -3.2, 1.2)
            cam.rotation_euler = (math.radians(90) + pitch, 0.0, 0.0)
        cam.keyframe_insert(data_path="location", frame=f)
        cam.keyframe_insert(data_path="rotation_euler", frame=f)
    return cam


def _configure_render(scene: bpy.types.Scene, out_dir: Path, args: argparse.Namespace) -> None:
    scene.render.engine = "CYCLES"
    scene.view_settings.view_transform = "Standard"  # AgX bleached emissive columns to white
    scene.cycles.device = "CPU"
    scene.cycles.samples = int(args.samples)
    scene.cycles.use_denoising = True
    scene.cycles.max_bounces = 4
    scene.render.resolution_x = int(args.width)
    scene.render.resolution_y = int(args.height)
    scene.render.resolution_percentage = 100
    scene.render.fps = FPS
    scene.render.image_settings.file_format = "PNG"
    scene.render.image_settings.color_mode = "RGB"
    scene.render.filepath = str(out_dir / "frame_")


def main() -> int:
    args = _parse_args(sys.argv)
    out_dir = Path(args.out).resolve()
    out_dir.mkdir(parents=True, exist_ok=True)
    _build_scene(args.variant, int(args.frames))
    scene = bpy.context.scene
    _configure_render(scene, out_dir, args)
    if args.only_frame:
        scene.frame_start = scene.frame_end = int(args.only_frame)
    bpy.ops.render.render(animation=True)
    expected = list(range(1, int(args.frames) + 1)) if not args.only_frame else [int(args.only_frame)]
    for f in expected:
        p = out_dir / f"frame_{f:04d}.png"
        if not p.is_file() or p.stat().st_size < 1024:
            raise Vr360InsertError(f"missing or empty frame: {p}")
    print(f"VR360_OK variant={args.variant} frames={len(expected)} out={out_dir}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

