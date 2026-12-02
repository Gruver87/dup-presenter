"""Shared Cycles photoreal helpers for FPV-style / cinema Blender scenes (Infinigen / Blender 5.3).

Used by headless cinema exports (`blender_stage_export.py`, `blender_universe_scene.py`)
for firefly control (`sample_clamp_indirect=10`), volumetric step rate (`volume_step_rate=1.5`),
optical compositor (Fog Glow + lens dispersion), and Nishita (NISHITA) physical sky as HDRI
complement / fallback.

This module is Blender-runtime Python (imports ``bpy``). Unit tests cover pure helpers only.
"""
from __future__ import annotations

from pathlib import Path
from typing import Any


def apply_cycles_firefly_and_volume(scene: Any) -> None:
    """Clamp indirect samples (anti-fireflies) and speed up volume stepping."""
    cycles = getattr(scene, "cycles", None)
    if cycles is None:
        return
    cycles.sample_clamp_indirect = 10.0
    try:
        cycles.volume_step_rate = 1.5
    except Exception:
        pass


def _set_glare_fog_glow(glare: Any, *, mix: float = -0.6) -> None:
    """Configure Fog Glow with cinema mix (negative mix = subtler bloom)."""
    if "Type" in getattr(glare, "inputs", {}):
        glare.inputs["Type"].default_value = "Fog Glow"
    elif hasattr(glare, "glare_type"):
        glare.glare_type = "FOG_GLOW"
    if "Quality" in getattr(glare, "inputs", {}):
        glare.inputs["Quality"].default_value = "High"
    elif hasattr(glare, "quality"):
        glare.quality = "HIGH"
    if "Threshold" in getattr(glare, "inputs", {}):
        glare.inputs["Threshold"].default_value = 1.25
    elif hasattr(glare, "threshold"):
        glare.threshold = 1.25
    if "Strength" in getattr(glare, "inputs", {}):
        glare.inputs["Strength"].default_value = 0.24
    if hasattr(glare, "mix"):
        glare.mix = float(mix)
    elif "Mix" in getattr(glare, "inputs", {}):
        glare.inputs["Mix"].default_value = float(mix)


def _set_lens_dispersion(lens: Any, *, dispersion: float = 0.004) -> None:
    if "Dispersion" in getattr(lens, "inputs", {}):
        lens.inputs["Dispersion"].default_value = float(dispersion)
    elif hasattr(lens, "dispersion"):
        lens.dispersion = float(dispersion)
    if "Fit" in getattr(lens, "inputs", {}):
        lens.inputs["Fit"].default_value = True
    elif hasattr(lens, "use_fit"):
        lens.use_fit = True


def configure_optical_compositor(scene: Any, *, mix: float = -0.6, dispersion: float = 0.004) -> None:
    """Enable compositor: FOG_GLOW glare + micro lens dispersion (Blender 4.x and 5.x)."""
    import bpy  # Blender-only

    try:
        if hasattr(scene, "compositing_node_group"):
            nt = bpy.data.node_groups.new("DupFpvOpticalCompositor", "CompositorNodeTree")
            nt.interface.new_socket(name="Image", in_out="OUTPUT", socket_type="NodeSocketColor")
            rl = nt.nodes.new("CompositorNodeRLayers")
            glare = nt.nodes.new("CompositorNodeGlare")
            _set_glare_fog_glow(glare, mix=mix)
            lens = nt.nodes.new("CompositorNodeLensdist")
            _set_lens_dispersion(lens, dispersion=dispersion)
            out = nt.nodes.new("NodeGroupOutput")
            nt.links.new(rl.outputs["Image"], glare.inputs["Image"])
            nt.links.new(glare.outputs["Image"], lens.inputs["Image"])
            nt.links.new(lens.outputs["Image"], out.inputs["Image"])
            if hasattr(scene, "use_nodes"):
                scene.use_nodes = True
            scene.compositing_node_group = nt
            return

        if hasattr(scene, "use_nodes"):
            scene.use_nodes = True
            nt = scene.node_tree
            if not nt:
                return
            nt.nodes.clear()
            rl = nt.nodes.new("CompositorNodeRLayers")
            glare = nt.nodes.new("CompositorNodeGlare")
            _set_glare_fog_glow(glare, mix=mix)
            lens = nt.nodes.new("CompositorNodeLensdist")
            _set_lens_dispersion(lens, dispersion=dispersion)
            comp = nt.nodes.new("CompositorNodeComposite")
            nt.links.new(rl.outputs["Image"], glare.inputs["Image"])
            nt.links.new(glare.outputs["Image"], lens.inputs["Image"])
            nt.links.new(lens.outputs["Image"], comp.inputs["Image"])
    except Exception as exc:  # noqa: BLE001 — Blender API variance; warn, do not crash export
        print(f"[blender_fpv] compositor warning: {exc}")


def configure_world_hdri_nishita(
    world: Any,
    *,
    hdri_path: str = "",
    hdri_strength: float = 0.75,
    nishita_strength: float = 0.35,
    force_nishita: bool = False,
) -> str:
    """HDRI when present; Nishita physical sky as fallback or explicit complement/reserve.

    Returns mode label: ``hdri``, ``hdri+nishita``, ``nishita``, or ``solid``.
    """
    import bpy  # Blender-only

    if getattr(world, "node_tree", None) is None and hasattr(world, "use_nodes"):
        try:
            world.use_nodes = True
        except Exception:
            return "solid"
    nt = getattr(world, "node_tree", None)
    if nt is None:
        world.color = (0.012, 0.018, 0.042)
        return "solid"

    bg = nt.nodes.get("Background")
    if bg is None:
        for node in nt.nodes:
            if node.type == "BACKGROUND":
                bg = node
                break
    if bg is None:
        return "solid"

    path = str(hdri_path or "").strip()
    has_hdri = bool(path) and Path(path).is_file()

    def _add_nishita(strength: float) -> Any:
        sky = nt.nodes.new("ShaderNodeTexSky")
        sky_enums = {it.identifier for it in sky.bl_rna.properties["sky_type"].enum_items}
        sky.sky_type = (
            "NISHITA"
            if "NISHITA" in sky_enums
            else ("MULTIPLE_SCATTERING" if "MULTIPLE_SCATTERING" in sky_enums else "HOSEK_WILKIE")
        )
        bg.inputs[1].default_value = float(strength)
        nt.links.new(sky.outputs["Color"], bg.inputs["Color"])
        return sky

    if has_hdri and not force_nishita:
        env = nt.nodes.new("ShaderNodeTexEnvironment")
        env.image = bpy.data.images.load(path)
        nt.links.new(env.outputs["Color"], bg.inputs["Color"])
        bg.inputs[1].default_value = float(hdri_strength)
        # Reserve: keep a muted Nishita node in the tree for operators who swap Fac later.
        try:
            sky = nt.nodes.new("ShaderNodeTexSky")
            sky_enums = {it.identifier for it in sky.bl_rna.properties["sky_type"].enum_items}
            sky.sky_type = "NISHITA" if "NISHITA" in sky_enums else sky.sky_type
            sky.label = "NishitaReserve"
            sky.location = (-600, -200)
        except Exception:
            pass
        return "hdri+nishita_reserve"

    if force_nishita or not has_hdri:
        try:
            _add_nishita(nishita_strength)
            return "nishita"
        except Exception:
            bg.inputs[0].default_value = (0.012, 0.018, 0.042, 1.0)
            bg.inputs[1].default_value = 0.35
            return "solid"

    return "solid"


def apply_fpv_photoreal_pass(scene: Any, manifest: dict | None = None) -> dict[str, Any]:
    """One-shot apply: Cycles clamps + optical compositor + world Nishita/HDRI policy."""
    m = dict(manifest or {})
    apply_cycles_firefly_and_volume(scene)
    configure_optical_compositor(scene, mix=-0.6, dispersion=0.004)
    mode = "skipped_world"
    world = getattr(scene, "world", None)
    if world is not None:
        mode = configure_world_hdri_nishita(
            world,
            hdri_path=str(m.get("hdri_path") or ""),
            hdri_strength=float(m.get("hdri_strength") or 0.75),
            force_nishita=str(m.get("sky_mode") or "").lower() == "nishita",
        )
    return {
        "ok": True,
        "sample_clamp_indirect": 10.0,
        "volume_step_rate": 1.5,
        "glare": "FOG_GLOW",
        "glare_mix": -0.6,
        "lens_dispersion": 0.004,
        "world_mode": mode,
    }
