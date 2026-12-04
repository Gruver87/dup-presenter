"""
Exact Blender control passes for Wan VACE / ComfyUI AI-renderer pipelines.

Industry pattern (Mickmumpitz / blender-wan / Comfy Wan VACE):
  depth  — Camera Z (near white → far black), Standard view, no AgX
  normal — world-space normals as RGB
  edge   — Freestyle / clay high-contrast outline surrogate

Same locked camera as beauty layers. Output:
  public/cinema/silicon_inside/control/{depth,normal,edge}.png
  + manifest.json for skeleton_cinema_director / Comfy handoff

Run:
  blender --background --python scripts/blender_silicon_control_passes.py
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
OUT = ROOT / "public" / "cinema" / "silicon_inside" / "control"
OUT.mkdir(parents=True, exist_ok=True)

sys.path.insert(0, str(SCRIPTS))
import blender_silicon_motherboard as sib  # noqa: E402
import blender_silicon_layer_passes as layers  # noqa: E402


def hide_mist() -> None:
    for obj in bpy.data.objects:
        if obj.name.startswith("MIST_"):
            obj.hide_render = True
            obj.hide_viewport = True


def setup_depth_material_override() -> bpy.types.Material:
    """View Z depth → grayscale (near=white)."""
    mat = bpy.data.materials.new("CTRL_Depth")
    mat.use_nodes = True
    nt = mat.node_tree
    for n in list(nt.nodes):
        nt.nodes.remove(n)
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    emission = nt.nodes.new("ShaderNodeEmission")
    cam = nt.nodes.new("ShaderNodeCameraData")
    map_range = nt.nodes.new("ShaderNodeMapRange")
    map_range.inputs["From Min"].default_value = 4.0
    map_range.inputs["From Max"].default_value = 18.0
    map_range.inputs["To Min"].default_value = 1.0
    map_range.inputs["To Max"].default_value = 0.0
    map_range.clamp = True
    nt.links.new(cam.outputs["View Z Depth"], map_range.inputs["Value"])
    nt.links.new(map_range.outputs["Result"], emission.inputs["Color"])
    emission.inputs["Strength"].default_value = 1.0
    nt.links.new(emission.outputs["Emission"], out.inputs["Surface"])
    return mat


def setup_normal_material_override() -> bpy.types.Material:
    mat = bpy.data.materials.new("CTRL_Normal")
    mat.use_nodes = True
    nt = mat.node_tree
    for n in list(nt.nodes):
        nt.nodes.remove(n)
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    emission = nt.nodes.new("ShaderNodeEmission")
    geom = nt.nodes.new("ShaderNodeNewGeometry")
    # Remap -1..1 normal to 0..1 RGB
    add = nt.nodes.new("ShaderNodeVectorMath")
    add.operation = "ADD"
    add.inputs[1].default_value = (1.0, 1.0, 1.0)
    mul = nt.nodes.new("ShaderNodeVectorMath")
    mul.operation = "SCALE"
    mul.inputs[3].default_value = 0.5
    nt.links.new(geom.outputs["Normal"], add.inputs[0])
    nt.links.new(add.outputs["Vector"], mul.inputs[0])
    nt.links.new(mul.outputs["Vector"], emission.inputs["Color"])
    emission.inputs["Strength"].default_value = 1.0
    nt.links.new(emission.outputs["Emission"], out.inputs["Surface"])
    return mat


def setup_edge_look() -> None:
    """High-contrast clay + strong rim for outline/edge control."""
    layers.skeleton_look()
    layers.wire_edges()
    world = bpy.context.scene.world
    if world and world.use_nodes:
        for n in world.node_tree.nodes:
            if n.type == "BACKGROUND":
                n.inputs["Color"].default_value = (0, 0, 0, 1)
                n.inputs["Strength"].default_value = 0.0


def standard_color_mgmt() -> None:
    scene = bpy.context.scene
    try:
        scene.view_settings.view_transform = "Standard"
    except Exception:
        pass
    try:
        scene.view_settings.look = "None"
    except Exception:
        pass
    scene.view_settings.exposure = 0.0
    scene.view_settings.gamma = 1.0
    # Disable DOF / filmic bloom for clean control maps
    cam = scene.camera
    if cam and hasattr(cam.data, "dof"):
        cam.data.dof.use_dof = False
    eevee = scene.eevee
    if hasattr(eevee, "use_bloom"):
        eevee.use_bloom = False


def apply_override(mat: bpy.types.Material | None) -> None:
    for obj in bpy.data.objects:
        if obj.type != "MESH":
            continue
        if obj.name.startswith("MIST_"):
            continue
        obj.data.materials.clear()
        if mat:
            obj.data.materials.append(mat)


def render_pass(name: str, setup_fn) -> Path:
    layers.rebuild("EEVEE")
    hide_mist()
    # Show full board geometry for structure control
    layers.set_visible(lambda n: True)
    hide_mist()
    standard_color_mgmt()
    setup_fn()
    path = OUT / f"{name}.png"
    bpy.context.scene.render.filepath = str(path)
    bpy.ops.render.render(write_still=True)
    print("control", path.name, path.stat().st_size if path.is_file() else 0)
    return path


def main() -> None:
    def depth_setup():
        mat = setup_depth_material_override()
        apply_override(mat)

    def normal_setup():
        mat = setup_normal_material_override()
        apply_override(mat)

    def edge_setup():
        setup_edge_look()

    render_pass("depth", depth_setup)
    render_pass("normal", normal_setup)
    render_pass("edge", edge_setup)

    manifest = {
        "schema": "dup-silicon-control/1",
        "camera": "locked_macro_same_as_beauty",
        "industry_refs": [
            "Wan VACE control_video (depth)",
            "ComfyUI Blender→AI Renderer 2.0",
            "blender-wan-6gb exact View Z",
        ],
        "passes": [
            {"id": "depth", "file": "control/depth.png", "role": "geometry_parallax"},
            {"id": "normal", "file": "control/normal.png", "role": "surface_orientation"},
            {"id": "edge", "file": "control/edge.png", "role": "silhouette_outline"},
        ],
        "beauty_ref": "layers/L4_beauty.png",
        "comfy_hint": "Feed depth.png as WanVaceToVideo control; L4_beauty.png as start/reference; LLM i2v_prompt_en as positive.",
    }
    (OUT / "manifest.json").write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
    print("DONE control passes ->", OUT)


if __name__ == "__main__":
    main()
