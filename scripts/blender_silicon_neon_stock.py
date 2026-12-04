"""Apply iStock-style neon cyan stock look to the silicon skeleton and re-render plates.

Transforms our Motherboard/Trace/CHIP scene toward the reference look:
  - dark navy PCB (not green clay)
  - cyan/teal emissive traces + vias
  - chip packages with cool rim emission
  - macro camera, EEVEE bloom, shallow DOF

Outputs (overwrite industrial layer set used by Remotion wrap):
  public/cinema/silicon_inside/layers/L0_skeleton.png
  public/cinema/silicon_inside/layers/L1_pcb.png
  public/cinema/silicon_inside/layers/L4_beauty.png
  public/cinema/silicon_inside/layers/L4_neon_stock.png  (same as L4, explicit alias)

Also writes control/edge-friendly still used by bake_neon_glow_overlays.

Usage (Blender 5.x):
  blender --background --python scripts/blender_silicon_neon_stock.py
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
LAYERS = ROOT / "public" / "cinema" / "silicon_inside" / "layers"
LAYERS.mkdir(parents=True, exist_ok=True)

sys.path.insert(0, str(SCRIPTS))
import blender_silicon_motherboard as sib  # noqa: E402
import blender_silicon_layer_passes as layers  # noqa: E402

# Closer macro — like the iStock CPU hero
CAM_LOC = (4.2, -4.6, 3.4)
CAM_ROT = (math.radians(58), 0, math.radians(32))


def neon_stock_look() -> None:
    """Push materials toward cyan neon PCB stock (emissive traces, dark board)."""
    world = bpy.context.scene.world
    if world and world.use_nodes:
        for n in world.node_tree.nodes:
            if n.type == "BACKGROUND":
                n.inputs["Color"].default_value = (0.01, 0.02, 0.045, 1)
                n.inputs["Strength"].default_value = 0.08

    for mat in bpy.data.materials:
        if not mat.use_nodes:
            continue
        bsdf = next((n for n in mat.node_tree.nodes if n.type == "BSDF_PRINCIPLED"), None)
        if not bsdf:
            continue
        # Detach image textures so emission reads clean (stock stylized)
        for n in mat.node_tree.nodes:
            if n.type == "TEX_IMAGE":
                for link in list(n.outputs["Color"].links):
                    mat.node_tree.links.remove(link)

        name_u = mat.name.upper()
        if "COPPER" in name_u or "TRACE" in name_u or "LASER" in name_u:
            bsdf.inputs["Base Color"].default_value = (0.15, 0.55, 0.95, 1)
            if "Emission Color" in bsdf.inputs:
                bsdf.inputs["Emission Color"].default_value = (0.2, 0.85, 1.0, 1)
            if "Emission Strength" in bsdf.inputs:
                bsdf.inputs["Emission Strength"].default_value = 18.0
            if "Metallic" in bsdf.inputs:
                bsdf.inputs["Metallic"].default_value = 0.95
            if "Roughness" in bsdf.inputs:
                bsdf.inputs["Roughness"].default_value = 0.18
        elif "PCB" in name_u:
            bsdf.inputs["Base Color"].default_value = (0.02, 0.05, 0.12, 1)
            if "Emission Strength" in bsdf.inputs:
                bsdf.inputs["Emission Strength"].default_value = 0.0
            if "Metallic" in bsdf.inputs:
                bsdf.inputs["Metallic"].default_value = 0.05
            if "Roughness" in bsdf.inputs:
                bsdf.inputs["Roughness"].default_value = 0.72
        elif "CHIP" in name_u or "EPOXY" in name_u or "DIE" in name_u:
            bsdf.inputs["Base Color"].default_value = (0.04, 0.05, 0.07, 1)
            if "Emission Color" in bsdf.inputs:
                bsdf.inputs["Emission Color"].default_value = (0.35, 0.75, 1.0, 1)
            if "Emission Strength" in bsdf.inputs:
                bsdf.inputs["Emission Strength"].default_value = 2.8
            if "Metallic" in bsdf.inputs:
                bsdf.inputs["Metallic"].default_value = 0.35
            if "Roughness" in bsdf.inputs:
                bsdf.inputs["Roughness"].default_value = 0.35
        elif "METAL" in name_u or "CAP" in name_u or "RAM" in name_u or "VIA" in name_u:
            bsdf.inputs["Base Color"].default_value = (0.55, 0.72, 0.85, 1)
            if "Emission Color" in bsdf.inputs:
                bsdf.inputs["Emission Color"].default_value = (0.4, 0.9, 1.0, 1)
            if "Emission Strength" in bsdf.inputs:
                bsdf.inputs["Emission Strength"].default_value = 4.5
            if "Metallic" in bsdf.inputs:
                bsdf.inputs["Metallic"].default_value = 0.9
            if "Roughness" in bsdf.inputs:
                bsdf.inputs["Roughness"].default_value = 0.22
        else:
            if "Emission Color" in bsdf.inputs:
                bsdf.inputs["Emission Color"].default_value = (0.2, 0.6, 1.0, 1)
            if "Emission Strength" in bsdf.inputs:
                bsdf.inputs["Emission Strength"].default_value = 0.6

    # Cool rim / fill lights
    for obj in bpy.data.objects:
        if obj.type != "LIGHT":
            continue
        name = obj.name.upper()
        if "RIM" in name or "FILL" in name or "KEY" in name:
            if hasattr(obj.data, "color"):
                obj.data.color = (0.45, 0.75, 1.0)
            if hasattr(obj.data, "energy"):
                obj.data.energy = max(getattr(obj.data, "energy", 200), 900)


def neon_wire_edges() -> None:
    """Cyan emissive wireframe on motherboard + chips (skeleton readability)."""
    wire_mat = bpy.data.materials.new("NeonWireEdge")
    wire_mat.use_nodes = True
    bsdf = next((n for n in wire_mat.node_tree.nodes if n.type == "BSDF_PRINCIPLED"), None)
    if bsdf:
        bsdf.inputs["Base Color"].default_value = (0.02, 0.08, 0.15, 1)
        if "Emission Color" in bsdf.inputs:
            bsdf.inputs["Emission Color"].default_value = (0.25, 0.95, 1.0, 1)
        if "Emission Strength" in bsdf.inputs:
            bsdf.inputs["Emission Strength"].default_value = 12.0
        if "Roughness" in bsdf.inputs:
            bsdf.inputs["Roughness"].default_value = 1.0
    targets = [
        o
        for o in bpy.data.objects
        if o.type == "MESH"
        and (
            o.name == "Motherboard"
            or (o.name.startswith("CHIP_") and not any(x in o.name for x in ("_BGA", "_WIRE", "_DIE", "_TOP", "_SLUG")))
        )
    ]
    for obj in targets[:14]:
        bpy.context.view_layer.objects.active = obj
        obj.select_set(True)
        try:
            bpy.ops.object.modifier_add(type="WIREFRAME")
            mod = obj.modifiers[-1]
            mod.thickness = 0.01
            mod.use_replace = False
            if wire_mat.name not in [m.name for m in obj.data.materials]:
                obj.data.materials.append(wire_mat)
        except Exception as e:
            print("wire skip", obj.name, e)
        obj.select_set(False)


def configure_eevee_neon() -> None:
    sib.configure_eevee()
    scene = bpy.context.scene
    eevee = scene.eevee
    # Blender 5 EEVEE Next — bloom knobs vary; set what exists
    for attr, val in (
        ("use_bloom", True),
        ("bloom_threshold", 0.35),
        ("bloom_knee", 0.55),
        ("bloom_radius", 6.5),
        ("bloom_intensity", 0.55),
    ):
        if hasattr(eevee, attr):
            try:
                setattr(eevee, attr, val)
            except Exception:
                pass
    cam = scene.camera
    if cam and hasattr(cam.data, "dof"):
        cam.data.dof.use_dof = True
        cam.data.dof.focus_distance = 6.2
        cam.data.dof.aperture_fstop = 1.4
        try:
            cam.data.lens = 55
        except Exception:
            pass


def lock_macro() -> None:
    cam = bpy.data.objects.get("SiliconCam")
    if not cam:
        return
    cam.location = CAM_LOC
    cam.rotation_euler = CAM_ROT
    bpy.context.scene.camera = cam


def rebuild_neon() -> None:
    sib.clear_scene()
    sib.build_board()
    configure_eevee_neon()
    lock_macro()
    neon_stock_look()


def render_to(path: Path) -> None:
    bpy.context.scene.render.filepath = str(path)
    bpy.ops.render.render(write_still=True)
    print("neon plate", path.name, path.stat().st_size if path.is_file() else 0)


def main() -> None:
    # L0 skeleton neon
    rebuild_neon()
    neon_wire_edges()
    layers.set_visible(lambda n: not n.startswith("LASER_"))
    render_to(LAYERS / "L0_skeleton.png")

    # L1 PCB + traces only
    rebuild_neon()
    layers.set_visible(lambda n: n == "Motherboard" or n.startswith("Trace_"))
    render_to(LAYERS / "L1_pcb.png")

    # Full neon beauty (EEVEE bloom — fast on this Intel host)
    rebuild_neon()
    layers.set_visible(lambda n: True)
    render_to(LAYERS / "L4_beauty.png")
    # Explicit alias for docs / A-B
    import shutil

    shutil.copy2(LAYERS / "L4_beauty.png", LAYERS / "L4_neon_stock.png")

    # Keep metal/chips coherent with neon palette (quick EEVEE)
    rebuild_neon()
    layers.set_visible(layers._metal_names)
    render_to(LAYERS / "L2_metal.png")
    rebuild_neon()
    layers.set_visible(layers._chip_names)
    render_to(LAYERS / "L3_chips.png")

    manifest = {
        "schema": "dup-silicon-neon-stock/1",
        "look": "istock_cyan_neon_pcb",
        "camera": {"loc": list(CAM_LOC), "rot_deg": [58, 0, 32]},
        "plates": [
            "L0_skeleton.png",
            "L1_pcb.png",
            "L2_metal.png",
            "L3_chips.png",
            "L4_beauty.png",
            "L4_neon_stock.png",
        ],
        "honest": "Stylized neon stock look on OUR geometry — not a 1:1 copy of iStock photos",
    }
    (LAYERS / "neon_stock_manifest.json").write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
    print("DONE neon stock ->", LAYERS)


if __name__ == "__main__":
    main()
