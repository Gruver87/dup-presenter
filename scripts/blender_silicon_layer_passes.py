"""
Render Runway/Kling-style progressive beauty layers from the SAME locked camera.

Offline principles (from Runway Image→Video + Kling Professional):
  - First frame = high-quality still (composition + light locked)
  - One primary reveal (motion-brush region), not whole-frame morph
  - Stable geometry / color across layers (rebuild same scene each pass)
  - L0 skeleton → L4 beauty materialization

Layer stack:
  L0_skeleton  — dark clay + rim + wire edges (structure only)
  L1_pcb       — green board + traces
  L2_metal     — caps / vias / copper / RAM
  L3_chips     — epoxy packages + markings
  L4_beauty    — die windows, bond wires, BGA, laser gantry (full)

Output: public/cinema/silicon_inside/layers/L*.png
"""
from __future__ import annotations

import json
import math
import sys
from pathlib import Path

import bpy

SCRIPT = Path(__file__).resolve() if "__file__" in dir() else Path(sys.argv[-1]).resolve()
ROOT = SCRIPT.parents[1]
SCRIPTS = ROOT / "scripts"
OUT = ROOT / "public" / "cinema" / "silicon_inside" / "layers"
OUT.mkdir(parents=True, exist_ok=True)

sys.path.insert(0, str(SCRIPTS))
import blender_silicon_motherboard as sib  # noqa: E402

# Locked macro camera — one framing for all layers (Runway consistency)
CAM_LOC = (6.4, -6.8, 4.9)
CAM_ROT = (math.radians(56), 0, math.radians(36))


def set_visible(predicate) -> None:
    for obj in bpy.data.objects:
        if obj.type in {"CAMERA", "LIGHT"}:
            obj.hide_render = False
            obj.hide_viewport = False
            continue
        # Always keep atmospheric mist volume
        if obj.name.startswith("MIST_"):
            obj.hide_render = False
            obj.hide_viewport = False
            continue
        show = predicate(obj.name)
        obj.hide_render = not show
        obj.hide_viewport = not show


def lock_camera() -> None:
    cam = bpy.data.objects.get("SiliconCam")
    if not cam:
        return
    cam.location = CAM_LOC
    cam.rotation_euler = CAM_ROT
    bpy.context.scene.camera = cam


def skeleton_look() -> None:
    """Dark matte clay + emissive edge feel — readable structure like AI 'structure' pass."""
    world = bpy.context.scene.world
    if world and world.use_nodes:
        for n in world.node_tree.nodes:
            if n.type == "BACKGROUND":
                n.inputs["Color"].default_value = (0.004, 0.006, 0.01, 1)
                n.inputs["Strength"].default_value = 0.15
    for mat in bpy.data.materials:
        if not mat.use_nodes:
            continue
        bsdf = None
        for n in mat.node_tree.nodes:
            if n.type == "BSDF_PRINCIPLED":
                bsdf = n
                break
        if not bsdf:
            continue
        # Mute image textures → solid clay
        for n in mat.node_tree.nodes:
            if n.type == "TEX_IMAGE":
                for link in list(n.outputs["Color"].links):
                    mat.node_tree.links.remove(link)
        name_u = mat.name.upper()
        if "COPPER" in name_u or "TRACE" in name_u or "LASER" in name_u:
            if "Base Color" in bsdf.inputs:
                bsdf.inputs["Base Color"].default_value = (0.95, 0.55, 0.18, 1)
            if "Emission Color" in bsdf.inputs:
                bsdf.inputs["Emission Color"].default_value = (1.0, 0.45, 0.08, 1)
            if "Emission Strength" in bsdf.inputs:
                bsdf.inputs["Emission Strength"].default_value = 2.4
            if "Metallic" in bsdf.inputs:
                bsdf.inputs["Metallic"].default_value = 0.9
            if "Roughness" in bsdf.inputs:
                bsdf.inputs["Roughness"].default_value = 0.25
        elif "PCB" in name_u:
            if "Base Color" in bsdf.inputs:
                bsdf.inputs["Base Color"].default_value = (0.12, 0.16, 0.14, 1)
            if "Emission Strength" in bsdf.inputs:
                bsdf.inputs["Emission Strength"].default_value = 0.0
            if "Metallic" in bsdf.inputs:
                bsdf.inputs["Metallic"].default_value = 0.05
            if "Roughness" in bsdf.inputs:
                bsdf.inputs["Roughness"].default_value = 0.9
        else:
            if "Base Color" in bsdf.inputs:
                bsdf.inputs["Base Color"].default_value = (0.42, 0.44, 0.46, 1)
            if "Emission Strength" in bsdf.inputs:
                bsdf.inputs["Emission Strength"].default_value = 0.0
            if "Metallic" in bsdf.inputs:
                bsdf.inputs["Metallic"].default_value = 0.15
            if "Roughness" in bsdf.inputs:
                bsdf.inputs["Roughness"].default_value = 0.78
    # Soft rim for silhouette readability
    for obj in bpy.data.objects:
        if obj.type == "LIGHT" and "RIM" in obj.name.upper():
            if hasattr(obj.data, "energy"):
                obj.data.energy = max(getattr(obj.data, "energy", 200), 700)
            if hasattr(obj.data, "color"):
                obj.data.color = (1.0, 0.7, 0.45)


def wire_edges() -> None:
    """Add thin wireframe shells on major meshes for skeleton readability."""
    wire_mat = bpy.data.materials.new("WireEdge")
    wire_mat.use_nodes = True
    bsdf = None
    for n in wire_mat.node_tree.nodes:
        if n.type == "BSDF_PRINCIPLED":
            bsdf = n
            break
    if bsdf:
        if "Base Color" in bsdf.inputs:
            bsdf.inputs["Base Color"].default_value = (0.05, 0.05, 0.06, 1)
        if "Emission Color" in bsdf.inputs:
            bsdf.inputs["Emission Color"].default_value = (0.85, 0.9, 1.0, 1)
        if "Emission Strength" in bsdf.inputs:
            bsdf.inputs["Emission Strength"].default_value = 1.8
        if "Roughness" in bsdf.inputs:
            bsdf.inputs["Roughness"].default_value = 1.0
    targets = [
        o
        for o in bpy.data.objects
        if o.type == "MESH"
        and (
            o.name == "Motherboard"
            or o.name.startswith("CHIP_")
            and not any(x in o.name for x in ("_BGA", "_WIRE", "_DIE", "_TOP", "_SLUG"))
        )
    ]
    for obj in targets[:12]:
        bpy.context.view_layer.objects.active = obj
        obj.select_set(True)
        try:
            bpy.ops.object.modifier_add(type="WIREFRAME")
            mod = obj.modifiers[-1]
            mod.thickness = 0.012
            mod.use_replace = False
            if "material_offset" in dir(mod):
                mod.material_offset = 1
            if wire_mat.name not in [m.name for m in obj.data.materials]:
                obj.data.materials.append(wire_mat)
        except Exception as e:
            print("wire skip", obj.name, e)
        obj.select_set(False)


def render_to(path: Path) -> None:
    bpy.context.scene.render.filepath = str(path)
    bpy.ops.render.render(write_still=True)
    print("layer", path.name, path.stat().st_size if path.is_file() else 0)


def dark_void() -> None:
    """Force near-black plate background (Kling professional atmosphere)."""
    world = bpy.context.scene.world
    if not world:
        return
    if world.use_nodes:
        for n in world.node_tree.nodes:
            if n.type == "BACKGROUND":
                n.inputs["Color"].default_value = (0.006, 0.008, 0.012, 1)
                n.inputs["Strength"].default_value = 0.12
    scene = bpy.context.scene
    try:
        scene.view_settings.exposure = -0.05
    except Exception:
        pass


def configure_cycles(samples: int = 96) -> None:
    """Cycles beauty — soft GI / reflections closer to Kling Professional.

    This host has no CUDA/HIP libs → force CPU + OIDN denoise.
    """
    scene = bpy.context.scene
    scene.render.engine = "CYCLES"
    scene.cycles.samples = samples
    scene.cycles.use_denoising = True
    try:
        scene.cycles.denoiser = "OPENIMAGEDENOISE"
    except Exception:
        pass
    # Prefer GPU if present; otherwise lock CPU (observed: compute NONE on this box)
    used = False
    try:
        prefs = bpy.context.preferences.addons["cycles"].preferences
        for compute in ("OPTIX", "CUDA", "HIP", "ONEAPI", "METAL"):
            try:
                prefs.compute_device_type = compute
                prefs.get_devices()
                gpus = [d for d in prefs.devices if d.type != "CPU"]
                if gpus:
                    for d in prefs.devices:
                        d.use = d.type != "CPU"
                    scene.cycles.device = "GPU"
                    used = True
                    print("cycles device GPU", compute)
                    break
            except Exception:
                continue
        if not used:
            prefs.compute_device_type = "NONE"
            prefs.get_devices()
            for d in prefs.devices:
                d.use = d.type == "CPU"
            scene.cycles.device = "CPU"
            print("cycles device CPU (no GPU libs)")
    except Exception as e:
        print("cycles device skip:", e)
        scene.cycles.device = "CPU"
    cam = scene.camera
    if cam and hasattr(cam.data, "dof"):
        cam.data.dof.use_dof = True
        cam.data.dof.focus_distance = 8.8
        cam.data.dof.aperture_fstop = 1.6
        try:
            cam.data.lens = 50
        except Exception:
            pass


def rebuild(engine: str = "EEVEE") -> None:
    sib.clear_scene()
    sib.build_board()
    if engine == "CYCLES":
        configure_cycles(96)
    else:
        sib.configure_eevee()
    lock_camera()
    dark_void()


def _metal_names(n: str) -> bool:
    return (
        n == "Motherboard"
        or n.startswith("Trace_")
        or n.startswith("Cap_")
        or n.startswith("Via_")
        or n.startswith("RAM_")
        or n.startswith("SMD_")
    )


def _chip_names(n: str) -> bool:
    return _metal_names(n) or n.startswith("CHIP_")


def main() -> None:
    layers = [
        ("L0_skeleton.png", lambda n: not n.startswith("LASER_"), "skeleton", "EEVEE"),
        ("L1_pcb.png", lambda n: n == "Motherboard" or n.startswith("Trace_"), "pcb", "EEVEE"),
        ("L2_metal.png", _metal_names, "metal", "EEVEE"),
        ("L3_chips.png", _chip_names, "chips", "EEVEE"),
        ("L4_beauty.png", lambda n: True, "beauty", "CYCLES"),
    ]

    for filename, pred, role, engine in layers:
        rebuild(engine)
        if role == "skeleton":
            skeleton_look()
            wire_edges()
        set_visible(pred)
        if role == "beauty" and engine == "EEVEE":
            eevee = bpy.context.scene.eevee
            if hasattr(eevee, "bloom_intensity"):
                eevee.bloom_intensity = 0.16
            cam = bpy.context.scene.camera
            if cam and hasattr(cam.data, "dof"):
                cam.data.dof.aperture_fstop = 2.4
        render_to(OUT / filename)

    manifest = {
        "schema": "dup-silicon-layers/2",
        "camera": "locked_macro_dolly_source",
        "principles": ["runway_first_frame", "kling_professional_detail", "one_reveal", "replace_wrap"],
        "layers": [
            {"id": "L0", "file": "layers/L0_skeleton.png", "role": "skeleton"},
            {"id": "L1", "file": "layers/L1_pcb.png", "role": "pcb"},
            {"id": "L2", "file": "layers/L2_metal.png", "role": "metal"},
            {"id": "L3", "file": "layers/L3_chips.png", "role": "chips"},
            {"id": "L4", "file": "layers/L4_beauty.png", "role": "beauty"},
        ],
    }
    (OUT / "manifest.json").write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
    print("DONE layer passes ->", OUT)


if __name__ == "__main__":
    main()
