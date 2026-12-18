"""Optional headless Blender (Cycles / EEVEE) backend for DUP Presenter `cinema_stage` slides (Wave 5C).

Exports any validated `cinema_stage` slide (from `decks/<slug>.json` or `src/generated/deck_resolved.json`)
into a self-contained, reproducible Blender Python script (`scene.py`) + JSON manifest (`scene_manifest.json`)
using the exact same declarative stage, actor `.glb` files, lighting preset, camera cuts, `lip_envelope`,
`viseme_frames`, and emotion curves as the local Three.js Remotion renderer.

Fail-closed guarantees:
  - Exporting `scene.py` works on any machine (pure Python, zero `bpy` dependency at export time).
  - Live rendering (`render=True` / `--render`) requires a real Blender executable (`DUP_BLENDER_BIN`,
    `PATH`, or standard OS install directories). Missing Blender or non-zero exit fails closed — never
    fabricates success.
  - Generated `scene.py` supports Blender 3.6, 4.x, and 5.x (`BLENDER_EEVEE` / `BLENDER_EEVEE_NEXT` /
    `CYCLES`, AgX / Filmic color management, glTF 2.0 import, Shape Key animation, and Track-To camera).

Usage:
    python scripts/blender_stage_export.py decks/cinema-stage-demo.json --slide cs1
    python scripts/blender_stage_export.py decks/cinema-stage-demo.json --slide cs1 --render --engine cycles --samples 32 --still-frame 55
"""

from __future__ import annotations

import argparse
import glob
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent.parent
SCRIPTS_DIR = ROOT / "scripts"
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

from actor_catalog import (  # noqa: E402
    ALLOWED_STAGE_LIGHTING,
    DEFAULT_SLOTS_BY_COUNT,
    ensure_starter_assets,
)
from blender_master import BlenderMasterError, master_blender_clip  # noqa: E402
from blender_universe_scene import BLENDER_UNIVERSE_3D_SCENE_TEMPLATE  # noqa: E402
from spring_bones import SpringBoneError, attach_actor_spring_tracks  # noqa: E402
from build_deck import DeckValidationError, PUBLIC_DIR, RESOLVED_JSON, prepare_deck  # noqa: E402

WORK_BLENDER_DIR = ROOT / "work" / "blender"
ALLOWED_ENGINES: frozenset[str] = frozenset({"eevee", "cycles"})
ALLOWED_DEVICES: frozenset[str] = frozenset({"auto", "gpu", "cpu"})


class BlenderExportError(ValueError):
    """Fail-closed error during Blender scene export or validation."""


class BlenderNotFoundError(RuntimeError):
    """Raised when headless Blender rendering is requested but no Blender binary is available."""


def find_blender_executable() -> Path | None:
    """Locate a real Blender executable on disk (DUP_BLENDER_BIN -> PATH -> standard install dirs)."""
    env_bin = str(os.environ.get("DUP_BLENDER_BIN") or "").strip()
    if env_bin:
        p = Path(env_bin).expanduser()
        if p.is_file():
            return p.resolve()
        return None

    which = shutil.which("blender")
    if which:
        return Path(which).resolve()

    candidates: list[str] = []
    if sys.platform.startswith("win"):
        candidates.extend(sorted(glob.glob(r"C:\Program Files\Blender Foundation\Blender *\blender.exe"), reverse=True))
        candidates.extend(sorted(glob.glob(r"C:\Program Files (x86)\Blender Foundation\Blender *\blender.exe"), reverse=True))
    elif sys.platform == "darwin":
        candidates.append("/Applications/Blender.app/Contents/MacOS/Blender")
    else:
        candidates.extend(["/usr/bin/blender", "/usr/local/bin/blender", "/snap/bin/blender"])

    for cand in candidates:
        p = Path(cand)
        if p.is_file():
            return p.resolve()
    return None


def probe_blender() -> dict[str, Any]:
    """Return honest availability and version info for Blender on this host."""
    exe = find_blender_executable()
    if exe is None:
        return {"available": False, "executable": None, "version": None}
    try:
        out = subprocess.check_output([str(exe), "--version"], text=True, stderr=subprocess.STDOUT, timeout=15)
        first = next((line.strip() for line in out.splitlines() if line.strip()), "")
        return {"available": True, "executable": str(exe), "version": first}
    except Exception as exc:
        return {"available": False, "executable": str(exe), "version": None, "error": str(exc)}


def _load_source_slide(
    deck_path: Path,
    slide_id: str | None = None,
    *,
    resolved_path: Path = RESOLVED_JSON,
) -> tuple[dict[str, Any], dict[str, Any], str]:
    """Load deck + target `cinema_stage` slide, preferring matching `deck_resolved.json` for exact timings."""
    if not deck_path.is_file():
        raise BlenderExportError(f"Deck file not found: {deck_path}")
    raw_deck = json.loads(deck_path.read_text(encoding="utf-8"))
    try:
        prepared = prepare_deck(raw_deck, check_assets=True)
    except DeckValidationError as exc:
        raise BlenderExportError(f"Deck validation failed: {exc}") from exc

    slug = str(prepared.get("slug") or deck_path.stem)
    timing_source = "estimated"
    chosen_deck = prepared

    # Use resolved deck when slug matches and contains synthesized resolved_turns / viseme_frames
    if resolved_path.is_file():
        try:
            res = json.loads(resolved_path.read_text(encoding="utf-8"))
            if isinstance(res, dict) and str(res.get("slug") or "") == slug and isinstance(res.get("slides"), list):
                chosen_deck = res
                timing_source = "resolved"
        except (OSError, json.JSONDecodeError):
            pass

    stage_slides = [
        sl for sl in (chosen_deck.get("slides") or [])
        if isinstance(sl, dict) and sl.get("type") in {"cinema_stage", "universe_inside_3d"}
    ]
    if not stage_slides:
        raise BlenderExportError(f"Deck {deck_path.name!r} has no 'cinema_stage' or 'universe_inside_3d' slides")

    if slide_id:
        matches = [sl for sl in stage_slides if str(sl.get("id") or "") == slide_id]
        if not matches:
            avail = [str(sl.get("id")) for sl in stage_slides]
            raise BlenderExportError(f"Slide {slide_id!r} not found among exportable 3D slides: {avail}")
        slide = matches[0]
    else:
        slide = stage_slides[0]

    return chosen_deck, slide, timing_source


def _build_universe_3d_manifest(
    deck: dict[str, Any],
    slide: dict[str, Any],
    *,
    timing_source: str,
    engine: str,
    device: str,
    samples: int,
    still_frame: int | None,
    frame_range: tuple[int, int] | None,
    out_media: Path,
) -> dict[str, Any]:
    """Assemble the synchronized Stage 2 Blender manifest for a `universe_inside_3d` slide."""
    u3 = slide.get("universe3d") or {}
    u_scene = str(u3.get("scene") or "").strip()
    if not u_scene:
        raise BlenderExportError(f"Slide {slide.get('id')!r}: missing universe3d.scene")
    hdri_path = (PUBLIC_DIR / "cinema" / "universe3d_studio.hdr").resolve()
    if not hdri_path.is_file():
        raise BlenderExportError(f"Shared HDRI not found (fail-closed): {hdri_path}")

    fps = int(deck.get("fps") or 30)
    aspect = str(deck.get("aspect") or "16:9")
    width, height = (1080, 1920) if aspect == "9:16" else (1080, 1080) if aspect == "1:1" else (1920, 1080)
    dur_sec = float(slide.get("duration_sec") or 24.0)
    duration_frames = max(2, int(round(dur_sec * fps)))

    if still_frame is not None:
        clamped = min(still_frame, duration_frames - 1)
        f_range = [clamped, clamped]
    elif frame_range is not None:
        f_range = [max(0, min(frame_range[0], duration_frames - 1)), max(0, min(frame_range[1], duration_frames - 1))]
    else:
        f_range = [0, duration_frames - 1]

    return {
        "slide_type": "universe_inside_3d",
        "slug": str(deck.get("slug") or "deck"),
        "slide_id": str(slide.get("id") or "u0"),
        "universe_scene": u_scene,
        "timing_source": timing_source,
        "engine": engine,
        "device": device,
        "samples": samples,
        "fps": fps,
        "width": width,
        "height": height,
        "duration_sec": dur_sec,
        "duration_frames": duration_frames,
        "frame_range": f_range,
        "still_frame": still_frame,
        "hdri_path": str(hdri_path),
        "out_media": str(out_media.resolve()),
        "actors": [],
        "turns": [],
        "viseme_frames": [],
    }


def _build_scene_manifest(
    deck: dict[str, Any],
    slide: dict[str, Any],
    *,
    timing_source: str,
    engine: str,
    device: str,
    samples: int,
    still_frame: int | None,
    frame_range: tuple[int, int] | None,
    out_media: Path,
) -> dict[str, Any]:
    """Assemble the complete, absolute-path scene manifest consumed by Blender `scene.py`."""
    if slide.get("type") == "universe_inside_3d":
        return _build_universe_3d_manifest(
            deck,
            slide,
            timing_source=timing_source,
            engine=engine,
            device=device,
            samples=samples,
            still_frame=still_frame,
            frame_range=frame_range,
            out_media=out_media,
        )
    ensure_starter_assets(overwrite_glbs=False)
    cs = slide.get("cinema_stage") or {}
    fps = int(deck.get("fps") or 30)
    aspect = str(deck.get("aspect") or "16:9")
    width, height = (1080, 1920) if aspect == "9:16" else (1080, 1080) if aspect == "1:1" else (1920, 1080)

    lighting = str(cs.get("lighting") or "studio_3point")
    if lighting not in ALLOWED_STAGE_LIGHTING:
        raise BlenderExportError(f"Unsupported lighting preset: {lighting!r}")

    stage_file_rel = cs.get("stage_file")
    stage_abs: str | None = None
    if stage_file_rel:
        p = (PUBLIC_DIR / str(stage_file_rel)).resolve()
        if not p.is_file():
            raise BlenderExportError(f"Stage GLB not found: {p}")
        stage_abs = str(p)

    raw_actors = cs.get("actors") or []
    if not raw_actors:
        raise BlenderExportError("cinema_stage.actors is empty")
    default_slots = DEFAULT_SLOTS_BY_COUNT[min(3, max(1, len(raw_actors)))]
    actors_manifest: list[dict[str, Any]] = []
    for i, a in enumerate(raw_actors):
        rel = str(a.get("model") or "")
        p = (PUBLIC_DIR / rel).resolve()
        if not p.is_file():
            raise BlenderExportError(f"Actor GLB not found: {p}")
        actors_manifest.append({
            "id": str(a.get("id") or f"actor_{i}"),
            "label": str(a.get("label") or a.get("id") or f"Actor {i + 1}"),
            "slot": str(a.get("slot") or default_slots[i]),
            "scale": float(a.get("scale") or 1.0),
            "yaw_deg": float(a.get("yaw_deg") or 0.0),
            "glb_path": str(p),
            "vrm_version": a.get("vrm_version"),
            "humanoid_bones": dict(a.get("humanoid_bones") or {}),
            "physics": a.get("physics"),
        })

    # Turns: use resolved_turns if present, else estimate 3.0s per turn deterministically
    turns_in = cs.get("resolved_turns") or cs.get("turns") or []
    turns_manifest: list[dict[str, Any]] = []
    cur = 0.0
    for t in turns_in:
        s0 = float(t["start_sec"]) if t.get("start_sec") is not None else cur
        if t.get("end_sec") is not None:
            s1 = float(t["end_sec"])
        else:
            words = max(4, len(str(t.get("text") or "").split()))
            s1 = s0 + round(max(1.5, words / 2.6), 3)
        turns_manifest.append({
            "actor": str(t.get("actor") or actors_manifest[0]["id"]),
            "label": str(t.get("label") or t.get("actor") or ""),
            "text": str(t.get("text") or ""),
            "camera": str(t.get("camera") or "auto"),
            "emotion": str(t.get("emotion") or "neutral"),
            "gaze": str(t.get("gaze") or "auto"),
            "start_sec": round(s0, 3),
            "end_sec": round(s1, 3),
        })
        cur = s1 + 0.25

    duration_sec = float(slide.get("duration_sec") or max(3.0, cur + 0.8))
    # Spring-bone tracks cover the full slide with the same frame count the Three.js side uses.
    try:
        actors_manifest = attach_actor_spring_tracks(
            actors_manifest,
            public_dir=PUBLIC_DIR,
            frames=max(1, int(round(duration_sec * fps))),
            fps=fps,
        )
    except SpringBoneError as exc:
        raise BlenderExportError(f"spring-bone bake failed: {exc}") from exc
    total_frames = max(30, int(round(duration_sec * fps)))

    norm_range: list[int] | None = None
    if frame_range is not None:
        r0, r1 = int(frame_range[0]), int(frame_range[1])
        if r0 < 0 or r1 < r0 or r0 >= total_frames:
            raise BlenderExportError(
                f"frame_range [{r0}, {r1}] out of bounds for slide total_frames={total_frames}"
            )
        norm_range = [r0, min(r1, total_frames - 1)]

    props_manifest: list[dict[str, Any]] = []
    for pr in cs.get("props") or []:
        pp = (PUBLIC_DIR / str(pr.get("model") or "")).resolve()
        if not pp.is_file():
            raise BlenderExportError(f"Prop GLB not found: {pp}")
        props_manifest.append({
            "id": str(pr.get("id") or pp.stem),
            "glb_path": str(pp),
            "x": float(pr.get("x") or 0.0),
            "y": float(pr.get("y") or 0.0),
            "z": float(pr.get("z") or 0.0),
            "height": float(pr.get("height") or 1.0),
            "yaw_deg": float(pr.get("yaw_deg") or 0.0),
        })

    voice_abs: str | None = None
    v_rel = slide.get("voice_file") or slide.get("audio_file")
    if v_rel:
        vp = (PUBLIC_DIR / str(v_rel)).resolve()
        if vp.is_file():
            voice_abs = str(vp)

    return {
        "schema": "dup-blender-stage/1",
        "slug": str(deck.get("slug") or "cinema-stage"),
        "slide_id": str(slide.get("id") or "cs1"),
        "timing_source": timing_source,
        "engine": engine,
        "device": device,
        "samples": int(samples),
        "width": width,
        "height": height,
        "fps": fps,
        "total_frames": total_frames,
        "still_frame": int(still_frame) if still_frame is not None else None,
        "frame_range": norm_range,
        "out_media": str(out_media.resolve()),
        "lighting": lighting,
        "stage_glb": stage_abs,
        "voice_wav": voice_abs,
        "actors": actors_manifest,
        "props": props_manifest,
        "turns": turns_manifest,
        "word_captions": list(slide.get("word_captions") or []),
        "lip_envelope": list(cs.get("lip_envelope") or []),
        "viseme_frames": dict(cs.get("viseme_frames") or {}),
    }


_BLENDER_SCRIPT_TEMPLATE = r'''"""Auto-generated headless Blender Cycles/EEVEE script for DUP Presenter `cinema_stage` (Wave 5C).

Run via:
    blender --background --python scene.py -- --manifest scene_manifest.json
Compatible with Blender 3.6, 4.x, and 5.x (Z-up coordinates matched to DUP Three.js Y-up stage).
"""

import json
import math
import os
import re
import sys
from pathlib import Path

import bpy
from mathutils import Euler, Quaternion, Vector

# Three.js (X right, Y up, Z front) -> Blender (X right, Y back, Z up):
#   bl_x =  three_x
#   bl_y = -three_z
#   bl_z =  three_y
SLOT_X = {"left": -1.08, "center": 0.0, "right": 1.08}
SLOT_YAW = {"left": 0.24, "center": 0.0, "right": -0.24}

EMOTION_POSES = {
    "neutral": {"smile": 0.0, "browUp": 0.0, "browDown": 0.0, "jawBoost": 1.0},
    "happy": {"smile": 0.65, "browUp": 0.30, "browDown": 0.0, "jawBoost": 1.06},
    "serious": {"smile": 0.0, "browUp": 0.0, "browDown": 0.88, "jawBoost": 0.94},
    "surprised": {"smile": 0.08, "browUp": 0.94, "browDown": 0.0, "jawBoost": 1.22},
}


def three_to_bl(x, y, z):
    return Vector((x, -z, y))


def clamp01(v):
    return max(0.0, min(1.0, float(v)))


def smoothstep(t):
    x = clamp01(t)
    return x * x * (3.0 - 2.0 * x)


def parse_manifest_path():
    argv = sys.argv
    if "--" in argv:
        extra = argv[argv.index("--") + 1 :]
        if "--manifest" in extra:
            idx = extra.index("--manifest")
            if idx + 1 < len(extra):
                return Path(extra[idx + 1]).resolve()
    return Path(__file__).resolve().parent / "scene_manifest.json"


def clear_scene():
    bpy.ops.wm.read_factory_settings(use_empty=True)


def _configure_cycles_device(scene, device_pref):
    pref = str(device_pref or "auto").lower()
    if pref == "cpu":
        scene.cycles.device = "CPU"
        print("[blender_stage] cycles_device=CPU (requested)")
        return
    addon = bpy.context.preferences.addons.get("cycles")
    cprefs = addon.preferences if addon else None
    if cprefs is not None:
        for backend in ("OPTIX", "CUDA", "HIP", "ONEAPI", "METAL"):
            try:
                cprefs.compute_device_type = backend
                devs = cprefs.get_devices_for_type(backend) if hasattr(cprefs, "get_devices_for_type") else []
                gpu_devs = [d for d in devs if getattr(d, "type", "CPU") != "CPU"]
                if gpu_devs:
                    for d in devs:
                        d.use = getattr(d, "type", "CPU") != "CPU"
                    scene.cycles.device = "GPU"
                    names = ", ".join(getattr(d, "name", backend) for d in gpu_devs)
                    print(f"[blender_stage] cycles_device=GPU ({backend}: {names})")
                    return
            except Exception:
                continue
    if pref == "gpu":
        raise RuntimeError("device='gpu' requested for Cycles, but no GPU compute backend (OPTIX/CUDA/HIP/ONEAPI/METAL) is available")
    scene.cycles.device = "CPU"
    print("[blender_stage] cycles_device=CPU (auto fallback: no GPU backend detected)")


def _configure_optical_compositor(scene):
    """Enable physical optical Fog Glow + subtle lens dispersion (0.004) on Blender 5.x and 4.x."""
    try:
        if hasattr(scene, "compositing_node_group"):
            nt = bpy.data.node_groups.new("DupOpticalCompositor", "CompositorNodeTree")
            nt.interface.new_socket(name="Image", in_out="OUTPUT", socket_type="NodeSocketColor")
            rl = nt.nodes.new("CompositorNodeRLayers")
            glare = nt.nodes.new("CompositorNodeGlare")
            if "Type" in glare.inputs:
                glare.inputs["Type"].default_value = "Fog Glow"
            if "Quality" in glare.inputs:
                glare.inputs["Quality"].default_value = "High"
            if "Threshold" in glare.inputs:
                glare.inputs["Threshold"].default_value = 1.25
            if "Strength" in glare.inputs:
                glare.inputs["Strength"].default_value = 0.24
            # Cinema mix (negative = subtler Fog Glow; Infinigen / Blender 5.3 photoreal pass)
            if "Mix" in glare.inputs:
                glare.inputs["Mix"].default_value = -0.6
            elif hasattr(glare, "mix"):
                glare.mix = -0.6
            lens = nt.nodes.new("CompositorNodeLensdist")
            if "Dispersion" in lens.inputs:
                lens.inputs["Dispersion"].default_value = 0.004
            if "Fit" in lens.inputs:
                lens.inputs["Fit"].default_value = True
            out = nt.nodes.new("NodeGroupOutput")
            nt.links.new(rl.outputs["Image"], glare.inputs["Image"])
            nt.links.new(glare.outputs["Image"], lens.inputs["Image"])
            nt.links.new(lens.outputs["Image"], out.inputs["Image"])
            if hasattr(scene, "use_nodes"):
                scene.use_nodes = True
            scene.compositing_node_group = nt
        elif hasattr(scene, "use_nodes"):
            scene.use_nodes = True
            nt = scene.node_tree
            if nt:
                nt.nodes.clear()
                rl = nt.nodes.new("CompositorNodeRLayers")
                glare = nt.nodes.new("CompositorNodeGlare")
                glare.glare_type = "FOG_GLOW"
                glare.quality = "HIGH"
                glare.threshold = 1.25
                glare.mix = -0.6
                lens = nt.nodes.new("CompositorNodeLensdist")
                lens.use_fit = True
                if "Dispersion" in lens.inputs:
                    lens.inputs["Dispersion"].default_value = 0.004
                elif hasattr(lens, "dispersion"):
                    lens.dispersion = 0.004
                comp = nt.nodes.new("CompositorNodeComposite")
                nt.links.new(rl.outputs["Image"], glare.inputs["Image"])
                nt.links.new(glare.outputs["Image"], lens.inputs["Image"])
                nt.links.new(lens.outputs["Image"], comp.inputs["Image"])
    except Exception as exc:
        print(f"[blender_stage] compositor warning: {exc}")


def _enhance_actor_skin_sss(objs):
    """Apply physical Subsurface Scattering (Weight=0.35) to 3D actor skin/face Principled BSDF materials."""
    for o in objs:
        if o.type != "MESH" or not o.data:
            continue
        for mat in o.data.materials:
            if not mat or not mat.use_nodes or not mat.node_tree:
                continue
            if not re.search(r"(skin|face|head|body|flesh|human)", mat.name, re.I):
                continue
            for node in mat.node_tree.nodes:
                if node.type == "BSDF_PRINCIPLED":
                    for sock_name in ("Subsurface Weight", "Subsurface"):
                        if sock_name in node.inputs:
                            node.inputs[sock_name].default_value = 0.35
                            break


def configure_render(scene, m):
    engine_pref = str(m.get("engine") or "eevee").lower()
    if engine_pref == "cycles":
        scene.render.engine = "CYCLES"
        scene.cycles.samples = int(m.get("samples") or 64)
        scene.cycles.use_adaptive_sampling = True
        scene.cycles.adaptive_threshold = 0.015
        scene.cycles.max_bounces = 12
        scene.cycles.diffuse_bounces = 4
        scene.cycles.glossy_bounces = 4
        scene.cycles.transmission_bounces = 8
        scene.cycles.volume_bounces = 2
        scene.cycles.sample_clamp_indirect = 10.0
        if hasattr(scene.cycles, "volume_step_rate"):
            scene.cycles.volume_step_rate = 1.5
        scene.cycles.use_denoising = True
        if hasattr(scene.cycles, "denoiser"):
            scene.cycles.denoiser = "OPENIMAGEDENOISE"
        if hasattr(scene.cycles, "denoising_input_passes"):
            scene.cycles.denoising_input_passes = "RGB_ALBEDO_NORMAL"
        _configure_cycles_device(scene, m.get("device") or "auto")
    else:
        # Blender 5.x uses BLENDER_EEVEE; Blender 4.2-4.5 uses BLENDER_EEVEE_NEXT
        available = {item.identifier for item in bpy.types.RenderSettings.bl_rna.properties["engine"].enum_items}
        if "BLENDER_EEVEE_NEXT" in available:
            scene.render.engine = "BLENDER_EEVEE_NEXT"
        else:
            scene.render.engine = "BLENDER_EEVEE"
        if hasattr(scene, "eevee"):
            if hasattr(scene.eevee, "taa_render_samples"):
                scene.eevee.taa_render_samples = int(m.get("samples") or 32)
            if hasattr(scene.eevee, "use_raytracing"):
                scene.eevee.use_raytracing = True
            if hasattr(scene.eevee, "use_fast_gi"):
                scene.eevee.use_fast_gi = True
            if hasattr(scene.eevee, "use_shadows"):
                scene.eevee.use_shadows = True

    scene.render.resolution_x = int(m.get("width") or 1920)
    scene.render.resolution_y = int(m.get("height") or 1080)
    scene.render.resolution_percentage = 100
    scene.render.fps = int(m.get("fps") or 30)
    scene.render.use_motion_blur = True
    scene.render.motion_blur_shutter = 0.5
    fr = m.get("frame_range")
    if isinstance(fr, list) and len(fr) == 2:
        scene.frame_start = int(fr[0]) + 1
        scene.frame_end = int(fr[1]) + 1
    else:
        scene.frame_start = 1
        scene.frame_end = int(m.get("total_frames") or 90)

    # Color management: AgX Medium High Contrast (cinema highlight roll-off)
    try:
        scene.view_settings.view_transform = "AgX"
        scene.view_settings.look = "AgX - Medium High Contrast"
    except Exception:
        try:
            scene.view_settings.view_transform = "Filmic"
        except Exception:
            pass
    scene.view_settings.exposure = 0.1

    # Physical sky (NISHITA) as HDRI complement / fallback — shared policy with blender_fpv_scene.py
    world = bpy.data.worlds.new("DUPStudioWorld")
    scene.world = world
    if getattr(world, "node_tree", None) is None and hasattr(world, "use_nodes"):
        try:
            world.use_nodes = True
        except Exception:
            pass
    if getattr(world, "node_tree", None):
        nt = world.node_tree
        bg = nt.nodes.get("Background")
        hdri_path = str(m.get("hdri_path") or "").strip()
        sky_mode = str(m.get("sky_mode") or "").lower()
        force_nishita = sky_mode == "nishita"
        if bg and hdri_path and Path(hdri_path).is_file() and not force_nishita:
            env = nt.nodes.new("ShaderNodeTexEnvironment")
            env.image = bpy.data.images.load(hdri_path)
            nt.links.new(env.outputs["Color"], bg.inputs["Color"])
            bg.inputs[1].default_value = float(m.get("hdri_strength") or 0.75)
            # Reserve Nishita node (street/interior complement; operator can mix later)
            try:
                sky = nt.nodes.new("ShaderNodeTexSky")
                sky_enums = {it.identifier for it in sky.bl_rna.properties["sky_type"].enum_items}
                sky.sky_type = "NISHITA" if "NISHITA" in sky_enums else (
                    "MULTIPLE_SCATTERING" if "MULTIPLE_SCATTERING" in sky_enums else "HOSEK_WILKIE"
                )
                sky.label = "NishitaReserve"
                sky.location = (-600, -200)
            except Exception:
                pass
        elif bg and (force_nishita or not (hdri_path and Path(hdri_path).is_file())):
            sky = nt.nodes.new("ShaderNodeTexSky")
            sky_enums = {it.identifier for it in sky.bl_rna.properties["sky_type"].enum_items}
            sky.sky_type = "NISHITA" if "NISHITA" in sky_enums else (
                "MULTIPLE_SCATTERING" if "MULTIPLE_SCATTERING" in sky_enums else "HOSEK_WILKIE"
            )
            nt.links.new(sky.outputs["Color"], bg.inputs["Color"])
            bg.inputs[1].default_value = 0.35
        elif bg:
            bg.inputs[0].default_value = (0.012, 0.018, 0.042, 1.0)
            bg.inputs[1].default_value = 0.35
    else:
        world.color = (0.012, 0.018, 0.042)

    _configure_optical_compositor(scene)
    # Prefer shared FPV photoreal pass when the helper is importable (headless export cwd).
    try:
        from blender_fpv_scene import apply_cycles_firefly_and_volume  # type: ignore

        apply_cycles_firefly_and_volume(scene)
    except Exception:
        pass


def add_light(name, ltype, loc_three, target_three, energy, color, spot_deg=42.0):
    ldata = bpy.data.lights.new(name=name, type=ltype)
    ldata.energy = energy
    ldata.color = color
    if ltype == "AREA":
        ldata.size = 2.6
    elif ltype == "SPOT":
        ldata.spot_size = math.radians(spot_deg)
        ldata.spot_blend = 0.55
    lobj = bpy.data.objects.new(name=name, object_data=ldata)
    bpy.context.scene.collection.objects.link(lobj)
    lobj.location = three_to_bl(*loc_three)
    direction = three_to_bl(*target_three) - lobj.location
    if direction.length > 1e-4:
        lobj.rotation_euler = direction.to_track_quat("-Z", "Y").to_euler()
    return lobj


def setup_lights(preset):
    if preset == "dramatic":
        add_light("KeyLight", "AREA", (3.2, 4.5, 4.2), (0, 1.1, 0), 420.0, (1.0, 0.94, 0.86))
        add_light("FillLight", "AREA", (-4.0, 2.0, 2.5), (0, 1.1, 0), 110.0, (0.30, 0.48, 1.0))
        add_light("RimLight", "AREA", (0.0, 3.5, -4.5), (0, 1.2, 0), 340.0, (1.0, 0.31, 0.85))
    elif preset == "neon_studio":
        add_light("KeyLight", "AREA", (2.8, 4.2, 4.8), (0, 1.1, 0), 320.0, (0.93, 0.97, 1.0))
        add_light("FillLight", "AREA", (-4.2, 2.4, 2.2), (0, 1.1, 0), 185.0, (0.19, 0.84, 1.0))
        add_light("RimLight", "AREA", (2.4, 3.0, -4.2), (0, 1.2, 0), 310.0, (0.85, 0.27, 0.94))
    else:
        add_light("KeyLight", "AREA", (3.4, 4.4, 5.0), (0, 1.1, 0), 360.0, (1.0, 0.96, 0.91))
        add_light("FillLight", "AREA", (-4.2, 2.5, 3.4), (0, 1.1, 0), 160.0, (0.38, 0.65, 0.98))
        add_light("RimLight", "AREA", (0.0, 3.4, -4.4), (0, 1.2, 0), 280.0, (0.22, 0.74, 0.97))
    return add_light("SpeakerSpot", "SPOT", (0.0, 3.9, 2.5), (0, 1.2, 0), 260.0, (1.0, 1.0, 1.0), spot_deg=38.0)


def import_glb(filepath):
    before = set(bpy.data.objects)
    bpy.ops.import_scene.gltf(filepath=str(filepath))
    added = [o for o in bpy.data.objects if o not in before]
    return added


def world_bbox(objs):
    mins = Vector((1e9, 1e9, 1e9))
    maxs = Vector((-1e9, -1e9, -1e9))
    found = False
    for o in objs:
        if o.type != "MESH":
            continue
        for corner in o.bound_box:
            w = o.matrix_world @ Vector(corner)
            mins.x = min(mins.x, w.x)
            mins.y = min(mins.y, w.y)
            mins.z = min(mins.z, w.z)
            maxs.x = max(maxs.x, w.x)
            maxs.y = max(maxs.y, w.y)
            maxs.z = max(maxs.z, w.z)
            found = True
    if not found:
        return Vector((0, 0, 0)), Vector((0, 0, 1.72))
    return mins, maxs


def collect_shape_key_bindings(objs):
    bindings = []
    for o in objs:
        if o.type != "MESH" or not o.data or not getattr(o.data, "shape_keys", None):
            continue
        kbs = o.data.shape_keys.key_blocks
        b = {
            "blocks": kbs,
            "jawOpen": [],
            "mouthFunnel": [],
            "mouthSmile": [],
            "mouthClose": [],
            "eyeBlink": [],
            "browUp": [],
            "browDown": [],
        }
        for kb in kbs:
            k = kb.name
            if k == "Basis":
                continue
            if re.search(r"^(jawopen|mouthopen|viseme_aa|vrc\.v_aa|aa)$", k, re.I) or re.search(r"(jaw.?open|viseme.?aa)", k, re.I):
                b["jawOpen"].append(kb)
            elif re.search(r"(mouth.?funnel|mouth.?pucker|viseme_?[ou]|vrc\.v_o[hu]|^(oh|ou)$)", k, re.I):
                b["mouthFunnel"].append(kb)
            elif re.search(r"(mouth.?smile|mouth.?stretch|viseme_?[ei]|vrc\.v_[ei]|^(ee|ih|smile|happy)$)", k, re.I):
                b["mouthSmile"].append(kb)
            elif re.search(r"(mouth.?close|mouth.?press|viseme_?pp|viseme_?sil)", k, re.I):
                b["mouthClose"].append(kb)
            elif re.search(r"(eye.?blink|blink|eyelid|eyeclose)", k, re.I):
                b["eyeBlink"].append(kb)
            elif re.search(r"(brow.*up|eyebrow.*up)", k, re.I):
                b["browUp"].append(kb)
            elif re.search(r"(brow.*down|eyebrow.*down|frown)", k, re.I):
                b["browDown"].append(kb)
        if any(b[k] for k in ("jawOpen", "mouthFunnel", "mouthSmile", "mouthClose", "eyeBlink", "browUp", "browDown")):
            bindings.append(b)
    return bindings


def resolve_turn(turns, t_sec):
    if not turns:
        return None, -1, None, 0.0, 0.0
    for idx, tr in enumerate(turns):
        s0, s1 = float(tr["start_sec"]), float(tr["end_sec"])
        if s0 <= t_sec <= s1:
            dur = max(0.05, s1 - s0)
            prev = turns[idx - 1] if idx > 0 else None
            return tr, idx, prev, clamp01((t_sec - s0) / dur), max(0.0, t_sec - s0)
    for idx in range(len(turns) - 1, -1, -1):
        if t_sec > float(turns[idx]["end_sec"]):
            return None, -1, turns[idx], 1.0, 1.0
    return None, -1, turns[0], 0.0, 0.0


def camera_pose_three(mode, actor, turn_idx, progress, actor_count):
    wide_z = 5.15 if actor_count >= 3 else (4.45 if actor_count == 2 else 3.9)
    eff = mode
    if eff == "auto":
        if not actor:
            eff = "wide"
        elif turn_idx == 0 and progress < 0.34:
            eff = "wide"
        elif actor_count >= 2 and turn_idx % 3 == 2:
            eff = "over_shoulder"
        else:
            eff = "closeup"

    if eff == "wide" or not actor:
        drift = (progress - 0.5) * 0.16
        return (drift, 1.46, wide_z - progress * 0.18), (0.0, 1.04, 0.0), 35.0

    head_y = actor["head_y"]
    bx = actor["base_x"]
    if eff == "closeup":
        return (bx + bx * 0.14, head_y + 0.04, 2.42 - progress * 0.22), (bx, head_y - 0.14, 0.05), 32.0

    side = -1.0 if bx >= 0 else 1.0
    return (bx + side * 1.48, head_y + 0.12, 2.9 - progress * 0.2), (bx * 0.72, head_y - 0.14, 0.0), 33.0


def sample_arr(arr, idx):
    if not arr:
        return 0.0
    return clamp01(arr[min(idx, len(arr) - 1)])


def clamp_range(v, lo, hi):
    return max(lo, min(hi, float(v)))


def _snapshot_quat(target):
    if target.rotation_mode == "QUATERNION":
        return target.rotation_quaternion.copy()
    q = target.rotation_euler.to_quaternion()
    target.rotation_mode = "QUATERNION"
    target.rotation_quaternion = q
    return q.copy()


def collect_humanoid_pose_bones(objs, humanoid_bones):
    """Resolve humanoid rig targets across both Armature pose bones (VRM/Mixamo/RPM)
    and hierarchical glTF Object nodes (starter avatars), preserving exact glTF rest
    quaternions and stripping Blender `.001` duplicate suffixes.
    """
    hb = humanoid_bones if isinstance(humanoid_bones, dict) else {}
    found = {"head": None, "leftUpperArm": None, "rightUpperArm": None, "leftEye": None, "rightEye": None}
    patterns = {
        "head": re.compile(r"(^|[:_.\-\s])head($|[:_.\-\s])", re.I),
        "leftUpperArm": re.compile(r"(arm.?left|left.?upper.?arm|left.?arm|l.?upper.?arm|upperarm.?l)", re.I),
        "rightUpperArm": re.compile(r"(arm.?right|right.?upper.?arm|right.?arm|r.?upper.?arm|upperarm.?r)", re.I),
        "leftEye": re.compile(r"(eye.?left|left.?eye|l.?faceeye|eye.?l($|[:_.\-\s]))", re.I),
        "rightEye": re.compile(r"(eye.?right|right.?eye|r.?faceeye|eye.?r($|[:_.\-\s]))", re.I),
    }

    def _clean_bl_name(name):
        return re.sub(r"\.\d{3}$", "", str(name or ""))

    # 1. Prefer skinned Armature pose bones (VRM 0.x/1.0, Mixamo, Ready Player Me)
    for o in objs:
        if o.type != "ARMATURE" or not o.pose:
            continue
        pbones = o.pose.bones
        for role, exact_name in hb.items():
            if role in found and exact_name and exact_name in pbones and found[role] is None:
                pb = pbones[exact_name]
                found[role] = ("pose_bone", pb, _snapshot_quat(pb))
        for role, pat in patterns.items():
            if found[role] is not None:
                continue
            for pb in pbones:
                if pat.search(pb.name):
                    found[role] = ("pose_bone", pb, _snapshot_quat(pb))
                    break

    # 2. Fallback to hierarchical glTF Object nodes (e.g. DUP starter avatars Head / ArmLeft / ArmRight)
    for role in list(found.keys()):
        if found[role] is not None:
            continue
        exact_name = hb.get(role)
        pat = patterns[role]
        for o in objs:
            if o.type == "ARMATURE":
                continue
            cname = _clean_bl_name(o.name)
            if (exact_name and cname == exact_name) or pat.search(cname):
                found[role] = ("object", o, _snapshot_quat(o))
                break
    return found


def _apply_rig_euler(entry, pitch_x, yaw_up, roll_fwd, bf):
    if entry is None:
        return
    kind, target, base_q = entry
    if kind == "object":
        # Post-multiplied onto glTF-imported object rest quat:
        # +X = pitch down, +Y = roll, +Z = yaw toward +X (verified on Blender 5.3)
        delta_q = Euler((pitch_x, roll_fwd, yaw_up), "XYZ").to_quaternion()
    else:
        # Armature pose bone (Y-along-bone): +X = pitch, +Y = yaw, +Z = roll
        delta_q = Euler((pitch_x, yaw_up, roll_fwd), "XYZ").to_quaternion()
    target.rotation_quaternion = base_q @ delta_q
    target.keyframe_insert(data_path="rotation_quaternion", frame=bf)


# glTF (x, y, z) -> Blender (x, -z, y) is a +90 deg rotation about X. Baked spring deltas are glTF-frame
# quaternions; conjugating by this basis moves them into Blender armature space.
SPRING_BASIS = Quaternion((1.0, 0.0, 0.0), math.radians(90.0))


def build_spring_rig(objs, track, actor_id):
    """Bind a baked spring track (`spring_bones.py`) to this actor's armature pose bones. Fail-closed."""
    if not track:
        return None
    arm = next((o for o in objs if o.type == "ARMATURE" and o.pose), None)
    if arm is None:
        raise RuntimeError(f"[blender_stage] actor {actor_id}: spring track needs an armature with pose bones")
    pbs = arm.pose.bones
    entries = []
    for j in track.get("joints") or []:
        name = str(j["name"])
        pb = pbs.get(name)
        if pb is None:
            raise RuntimeError(f"[blender_stage] actor {actor_id}: spring joint {name!r} has no pose bone")
        if j.get("parent") is not None and pb.parent is None:
            raise RuntimeError(f"[blender_stage] actor {actor_id}: spring joint {name!r} is a root bone, expected a parent")
        w_node = pb.bone.matrix_local.to_quaternion()
        w_parent = pb.parent.bone.matrix_local.to_quaternion() if pb.parent else Quaternion()
        entries.append({"name": name, "parent": j.get("parent"), "pb": pb, "w_node": w_node, "w_parent": w_parent})
    names = {e["name"] for e in entries}
    unbound = [n for n in (track.get("nodes") or {}) if n not in names]
    if unbound:
        raise RuntimeError(f"[blender_stage] actor {actor_id}: spring nodes not bound: {unbound[:5]}")
    print(f"[blender_stage] spring actor={actor_id} joints={len(entries)} driving={len(track.get('nodes') or {})}")
    return {
        "entries": entries,
        "nodes": track.get("nodes") or {},
        "frames": int(track.get("frames") or 0),
        "actor_id": actor_id,
    }


def apply_spring_frame(rig, frame_idx, bf):
    """Pose all spring joints for track frame `frame_idx` (0 = rest) and keyframe them at Blender frame `bf`.

    Per joint: N = delta_world @ rest_world (parent-first). Local pose Q = rest_local^-1 @ (N_parent^-1 @ N).
    Non-spring parents (head, hips) contribute their rest world rotation, so their gaze/idle motion layers on top.
    """
    if rig["frames"] <= 0:
        return
    idx = min(max(0, int(frame_idx)), rig["frames"] - 1)
    world_n = {}
    for e in rig["entries"]:
        dq = Quaternion()
        d = rig["nodes"].get(e["name"])
        if d is not None:
            dq = SPRING_BASIS @ Quaternion(d["deltas"][idx]) @ SPRING_BASIS.inverted()
        n_world = dq @ e["w_node"]
        n_parent = world_n.get(e["parent"], e["w_parent"])
        world_n[e["name"]] = n_world
        rest_local = e["w_parent"].inverted() @ e["w_node"]
        lam = n_parent.inverted() @ n_world
        pb = e["pb"]
        pb.rotation_mode = "QUATERNION"
        pb.rotation_quaternion = rest_local.inverted() @ lam
        pb.keyframe_insert(data_path="rotation_quaternion", frame=bf)


def main():
    manifest_path = parse_manifest_path()
    m = json.loads(manifest_path.read_text(encoding="utf-8"))

    clear_scene()
    scene = bpy.context.scene
    configure_render(scene, m)
    spot_obj = setup_lights(m.get("lighting") or "studio_3point")

    if m.get("stage_glb"):
        import_glb(m["stage_glb"])

    # Import & normalize actors to height ~1.72 * scale resting on Z=0
    rigs = []
    for i, spec in enumerate(m.get("actors") or []):
        objs = import_glb(spec["glb_path"])
        _enhance_actor_skin_sss(objs)
        bpy.context.view_layer.update()
        mins, maxs = world_bbox(objs)
        raw_h = max(maxs.z - mins.z, 0.01)
        target_h = 1.72 * float(spec.get("scale") or 1.0)
        fit = target_h / raw_h
        cx = 0.5 * (mins.x + maxs.x)
        cy = 0.5 * (mins.y + maxs.y)

        pivot = bpy.data.objects.new(f"ActorPivot_{spec['id']}", None)
        scene.collection.objects.link(pivot)
        top_level = [o for o in objs if o.parent not in objs]
        for o in top_level:
            o.parent = pivot
            o.scale = (o.scale.x * fit, o.scale.y * fit, o.scale.z * fit)
            o.location = ((o.location.x - cx) * fit, (o.location.y - cy) * fit, (o.location.z - mins.z) * fit)
            if spec.get("vrm_version") == "0.x":
                # VRM 0.x faces -Z in glTF; turn 180 deg about world Z so it faces the studio camera.
                # glTF-imported roots use rotation_mode=QUATERNION, where writing rotation_euler is a silent
                # no-op. Compose on the quaternion explicitly (same invariant as _snapshot_quat).
                _cur_q = o.rotation_quaternion.copy() if o.rotation_mode == "QUATERNION" else o.rotation_euler.to_quaternion()
                o.rotation_mode = "QUATERNION"
                o.rotation_quaternion = Quaternion((0.0, 0.0, 1.0), math.pi) @ _cur_q
            _yaw_deg = float(spec.get("yaw_deg") or 0.0)
            if abs(_yaw_deg) > 0.001:
                # Per-actor facing correction from the deck (e.g. Tripo GLBs facing +X need -90 here).
                _cur_q = o.rotation_quaternion.copy() if o.rotation_mode == "QUATERNION" else o.rotation_euler.to_quaternion()
                o.rotation_mode = "QUATERNION"
                o.rotation_quaternion = Quaternion((0.0, 0.0, 1.0), math.radians(_yaw_deg)) @ _cur_q

        slot = spec.get("slot") or "center"
        bx = SLOT_X.get(slot, 0.0)
        byaw = SLOT_YAW.get(slot, 0.0)
        pivot.location = three_to_bl(bx, 0.0, 0.0)
        pivot.rotation_euler = (0.0, 0.0, byaw)

        rigs.append({
            "id": spec["id"],
            "index": i,
            "base_x": bx,
            "base_yaw": byaw,
            "head_y": target_h * 0.84,
            "pivot": pivot,
            "bindings": collect_shape_key_bindings(objs),
            "pose_bones": collect_humanoid_pose_bones(objs, spec.get("humanoid_bones")),
            "spring": build_spring_rig(objs, spec.get("spring_track"), spec.get("id")),
        })

    # Static props (any GLB): fit to `height` metres, bottom at `y`, placed at Three.js (x, z), turned by yaw_deg.
    for pspec in m.get("props") or []:
        pobjs = import_glb(pspec["glb_path"])
        bpy.context.view_layer.update()
        pmins, pmaxs = world_bbox(pobjs)
        pfit = float(pspec.get("height") or 1.0) / max(pmaxs.z - pmins.z, 0.01)
        pcx = 0.5 * (pmins.x + pmaxs.x)
        pcy = 0.5 * (pmins.y + pmaxs.y)
        ppivot = bpy.data.objects.new(f"PropPivot_{pspec['id']}", None)
        scene.collection.objects.link(ppivot)
        for o in [o for o in pobjs if o.parent not in pobjs]:
            o.parent = ppivot
            o.scale = (o.scale.x * pfit, o.scale.y * pfit, o.scale.z * pfit)
            o.location = ((o.location.x - pcx) * pfit, (o.location.y - pcy) * pfit, (o.location.z - pmins.z) * pfit)
        ppivot.location = three_to_bl(float(pspec.get("x") or 0.0), float(pspec.get("y") or 0.0), float(pspec.get("z") or 0.0))
        ppivot.rotation_euler = (0.0, 0.0, math.radians(float(pspec.get("yaw_deg") or 0.0)))

    # Setup tracked studio camera (animate `lens` in mm, since `angle` is non-animatable in Blender)
    cam_data = bpy.data.cameras.new("CinemaStageCam")
    cam_data.lens_unit = "MILLIMETERS"
    cam_data.sensor_fit = "HORIZONTAL"
    cam_data.dof.use_dof = True
    cam_data.dof.aperture_fstop = 2.2
    cam_data.sensor_width = 36.0
    cam_obj = bpy.data.objects.new("CinemaStageCam", cam_data)
    scene.collection.objects.link(cam_obj)
    scene.camera = cam_obj

    target_empty = bpy.data.objects.new("CameraTarget", None)
    scene.collection.objects.link(target_empty)
    track = cam_obj.constraints.new(type="TRACK_TO")
    track.target = target_empty
    track.track_axis = "TRACK_NEGATIVE_Z"
    track.up_axis = "UP_Y"

    turns = m.get("turns") or []
    lip_env = m.get("lip_envelope") or []
    vf = m.get("viseme_frames") or {}
    has_visemes = any(isinstance(vf.get(k), list) and len(vf.get(k)) > 0 for k in ("aa", "ee", "oh", "ou", "pp"))
    fps = int(m.get("fps") or 30)
    total_frames = int(m.get("total_frames") or 90)
    still_frame = m.get("still_frame")
    fr = m.get("frame_range")

    # Keyframe every frame in target range (or only target still frame when rendering a preview still)
    if still_frame is not None:
        frames_to_bake = [int(still_frame)]
    elif isinstance(fr, list) and len(fr) == 2:
        frames_to_bake = list(range(int(fr[0]), int(fr[1]) + 1))
    else:
        frames_to_bake = list(range(total_frames))

    for f0 in frames_to_bake:
        bf = f0 + 1  # Blender frames are 1-indexed
        t_sec = f0 / max(1, fps)
        active, act_idx, prev, prog, since = resolve_turn(turns, t_sec)
        act_id = active["actor"] if active else None
        cur_emo_key = (active.get("emotion") if active else "neutral") or "neutral"
        prev_emo_key = (prev.get("emotion") if prev else "neutral") or "neutral"
        e_cur = EMOTION_POSES.get(cur_emo_key, EMOTION_POSES["neutral"])
        e_prev = EMOTION_POSES.get(prev_emo_key, EMOTION_POSES["neutral"])
        alpha_e = smoothstep(since / 0.35) if (prev and active and since < 0.35) else 1.0
        emo = {k: e_prev[k] + (e_cur[k] - e_prev[k]) * alpha_e for k in e_cur}

        lip = sample_arr(lip_env, f0) if (lip_env and act_id) else (0.45 if act_id else 0.0)
        v_aa = sample_arr(vf.get("aa"), f0) if (has_visemes and act_id) else lip
        v_ee = sample_arr(vf.get("ee"), f0) if (has_visemes and act_id) else 0.0
        v_oh = sample_arr(vf.get("oh"), f0) if (has_visemes and act_id) else 0.0
        v_ou = sample_arr(vf.get("ou"), f0) if (has_visemes and act_id) else 0.0
        v_pp = sample_arr(vf.get("pp"), f0) if (has_visemes and act_id) else 0.0

        active_rig = next((r for r in rigs if r["id"] == act_id), None)
        prev_rig = next((r for r in rigs if prev and r["id"] == prev["actor"]), None)

        # Compute camera pose first so eye-gaze targets the active lens cleanly
        cur_mode = (active.get("camera") if active else "wide") or "wide"
        c_pos, c_tgt, c_fov = camera_pose_three(cur_mode, active_rig, max(0, act_idx), prog, len(rigs))
        if prev and active and since < 0.44:
            p_mode = prev.get("camera") or "wide"
            p_pos, p_tgt, p_fov = camera_pose_three(p_mode, prev_rig, max(0, act_idx - 1), 1.0, len(rigs))
            a = smoothstep(since / 0.44)
            c_pos = tuple(p_pos[k] + (c_pos[k] - p_pos[k]) * a for k in range(3))
            c_tgt = tuple(p_tgt[k] + (c_tgt[k] - p_tgt[k]) * a for k in range(3))
            c_fov = p_fov + (c_fov - p_fov) * a

        turn_gaze = (active.get("gaze") if active else "auto") or "auto"
        gaze_tr = smoothstep(since / 0.45) if (prev and active and since < 0.45) else 1.0

        for rig in rigs:
            is_spk = rig["id"] == act_id

            blink_cyc = (t_sec + rig["index"] * 1.45) % 4.3
            blink_val = math.sin((blink_cyc / 0.16) * math.pi) if blink_cyc < 0.16 else 0.0

            if is_spk:
                if has_visemes:
                    bd = 1.0 - v_pp * 0.85
                    funnel = clamp01((v_oh * 0.85 + v_ou * 1.0) * bd)
                    jaw = clamp01((v_aa * 0.96 + v_ee * 0.44 + v_oh * 0.34 + v_ou * 0.16) * bd * emo["jawBoost"])
                    smile = clamp01(emo["smile"] * (1.0 - funnel * 0.65) + v_ee * 0.68 * (1.0 - funnel * 0.7))
                    close = clamp01(v_pp * 0.95)
                else:
                    jaw = clamp01(lip * 0.96 * emo["jawBoost"])
                    funnel = 0.0
                    smile = clamp01(emo["smile"])
                    close = 0.0
                brow_up = clamp01(emo["browUp"] + (0.0 if emo["browDown"] > 0.2 else lip * 0.12))
                brow_dn = clamp01(emo["browDown"])
            else:
                jaw = funnel = close = 0.0
                smile = 0.28 if cur_emo_key == "happy" else 0.06
                brow_up = 0.35 if cur_emo_key == "surprised" else 0.0
                brow_dn = 0.25 if cur_emo_key == "serious" else 0.0

            vals = {
                "jawOpen": jaw,
                "mouthFunnel": funnel,
                "mouthSmile": smile,
                "mouthClose": close,
                "eyeBlink": blink_val,
                "browUp": brow_up,
                "browDown": brow_dn,
            }
            for b in rig["bindings"]:
                for key, val in vals.items():
                    for kb in b[key]:
                        kb.value = val
                        kb.keyframe_insert(data_path="value", frame=bf)

            breathe = math.sin(t_sec * 2.1 + rig["index"] * 1.7) * 0.015
            lift = lip * 0.032 if is_spk else 0.0
            pivot_z_three = 0.08 if is_spk else 0.0
            speak_yaw = math.sin(t_sec * 3.2) * 0.045 if is_spk else 0.0
            listen_turn = (
                (1.0 if active_rig["base_x"] > rig["base_x"] else -1.0) * 0.14 * gaze_tr
                if (not is_spk and active_rig and abs(active_rig["base_x"] - rig["base_x"]) > 0.05)
                else 0.0
            )
            eff_yaw = rig["base_yaw"] + speak_yaw + listen_turn
            rig["pivot"].location = three_to_bl(rig["base_x"], breathe + lift, pivot_z_three)
            rig["pivot"].rotation_euler = (0.0, 0.0, eff_yaw)
            rig["pivot"].keyframe_insert(data_path="location", frame=bf)
            rig["pivot"].keyframe_insert(data_path="rotation_euler", frame=bf)

            # Wave 6B: Humanoid eye-gaze (head + eyes) and speech-driven arm gestures
            other_rig = next((r for r in rigs if r["id"] != rig["id"]), None)
            tx, ty, tz = c_pos[0], c_pos[1], c_pos[2]
            if is_spk:
                if turn_gaze == "speaker" and other_rig:
                    tx, ty, tz = other_rig["base_x"], other_rig["head_y"], 0.12
                elif turn_gaze == "audience":
                    tx, ty, tz = 0.0, rig["head_y"], 4.5
                elif turn_gaze == "auto" and other_rig and cur_mode != "closeup":
                    gw = smoothstep((math.sin(t_sec * 0.9 + rig["index"]) - 0.55) / 0.35)
                    tx = c_pos[0] + (other_rig["base_x"] - c_pos[0]) * gw * 0.72
                    ty = c_pos[1] + (other_rig["head_y"] - c_pos[1]) * gw * 0.72
                    tz = c_pos[2] + (0.12 - c_pos[2]) * gw * 0.72
            elif active_rig:
                lw = 0.85 * gaze_tr
                tx = c_pos[0] + (active_rig["base_x"] - c_pos[0]) * lw
                ty = c_pos[1] + (active_rig["head_y"] - c_pos[1]) * lw
                tz = c_pos[2] + (0.15 - c_pos[2]) * lw

            dx = tx - rig["base_x"]
            dy = ty - rig["head_y"]
            dz = max(0.35, tz - pivot_z_three)
            world_yaw = math.atan2(dx, dz)
            head_yaw = clamp_range(world_yaw - eff_yaw, -0.44, 0.44) * 0.78
            head_pitch = clamp_range(-math.atan2(dy, math.hypot(dx, dz)), -0.22, 0.22) * 0.65
            speech_nod = (-lip * 0.11 * math.sin(t_sec * 5.2 + rig["index"])) if is_spk else (math.sin(t_sec * 1.4 + rig["index"]) * 0.025)
            speech_tilt = (math.sin(t_sec * 2.8 + rig["index"]) * 0.055 * (0.35 + lip)) if is_spk else 0.0
            pbones = rig.get("pose_bones") or {}
            _apply_rig_euler(
                pbones.get("head"),
                clamp_range(head_pitch + speech_nod, -0.28, 0.28),
                head_yaw,
                speech_tilt,
                bf,
            )
            eye_yaw = clamp_range(head_yaw * 0.42, -0.20, 0.20)
            eye_pitch = clamp_range(head_pitch * 0.42, -0.14, 0.14)
            for ek in ("leftEye", "rightEye"):
                _apply_rig_euler(pbones.get(ek), eye_pitch, eye_yaw, 0.0, bf)
            gest_amp = (0.14 + lip * 0.26) if is_spk else 0.03
            l_arm = math.sin(t_sec * 3.1 + rig["index"] * 1.3) * gest_amp
            r_arm = math.sin(t_sec * 3.1 + math.pi * 0.85 + rig["index"] * 1.3) * gest_amp
            _apply_rig_euler(pbones.get("leftUpperArm"), -abs(l_arm) * 0.85, 0.0, l_arm * 0.35, bf)
            _apply_rig_euler(pbones.get("rightUpperArm"), -abs(r_arm) * 0.85, 0.0, -r_arm * 0.35, bf)
            # Hair / cloth spring bones: pre-baked deterministic track indexed by the same frame as gaze.
            if rig.get("spring"):
                apply_spring_frame(rig["spring"], f0, bf)

        cam_obj.location = three_to_bl(*c_pos)
        target_empty.location = three_to_bl(*c_tgt)
        # Convert vertical FOV to focal length (mm) for sensor_fit='HORIZONTAL'
        aspect_r = scene.render.resolution_x / max(1, scene.render.resolution_y)
        tan_half_h = math.tan(math.radians(c_fov) * 0.5) * aspect_r
        cam_data.lens = (cam_data.sensor_width * 0.5) / max(1e-4, tan_half_h)
        cam_obj.keyframe_insert(data_path="location", frame=bf)
        target_empty.keyframe_insert(data_path="location", frame=bf)
        cam_data.keyframe_insert(data_path="lens", frame=bf)

        spot_x = active_rig["base_x"] if active_rig else 0.0
        spot_obj.location = three_to_bl(spot_x * 0.65, 3.9, 2.5)
        spot_obj.keyframe_insert(data_path="location", frame=bf)

    out_media = Path(m["out_media"])
    out_media.parent.mkdir(parents=True, exist_ok=True)

    if still_frame is not None:
        scene.frame_set(int(still_frame) + 1)
        if hasattr(scene.render.image_settings, "media_type"):
            scene.render.image_settings.media_type = "IMAGE"
        scene.render.image_settings.file_format = "PNG"
        scene.render.filepath = str(out_media)
        bpy.ops.render.render(write_still=True)
    else:
        if hasattr(scene.render.image_settings, "media_type"):
            scene.render.image_settings.media_type = "VIDEO"
        else:
            scene.render.image_settings.file_format = "FFMPEG"
        scene.render.ffmpeg.format = "MPEG4"
        scene.render.ffmpeg.codec = "H264"
        scene.render.ffmpeg.constant_rate_factor = "HIGH"
        scene.render.use_file_extension = False
        scene.render.filepath = str(out_media)
        if m.get("voice_wav") and Path(m["voice_wav"]).is_file() and not m.get("skip_blender_audio"):
            if not scene.sequence_editor:
                scene.sequence_editor_create()
            seq_coll = getattr(scene.sequence_editor, "strips", None) or getattr(scene.sequence_editor, "sequences", None)
            if seq_coll is not None:
                seq_coll.new_sound("Narration", m["voice_wav"], 1, 1)
                scene.render.ffmpeg.audio_codec = "AAC"
        bpy.ops.render.render(animation=True)

    print(f"[blender_stage] DONE -> {out_media}")


if __name__ == "__main__":
    main()
'''


def export_blender_stage(
    deck_path: Path | str,
    *,
    slide_id: str | None = None,
    engine: str = "eevee",
    device: str = "auto",
    samples: int = 32,
    still_frame: int | None = None,
    frame_range: tuple[int, int] | list[int] | None = None,
    out_dir: Path | None = None,
    write: bool = True,
    render: bool = False,
    master: bool = False,
    burn_captions: bool = True,
    target_lufs: float = -16.0,
    resolved_path: Path = RESOLVED_JSON,
) -> dict[str, Any]:
    """Export (and optionally headless-render + broadcast-master) a `cinema_stage` slide for Blender.

    When `write=False` (dry-run), validates the slide and returns the exact target paths and manifest
    summary without writing any files or launching Blender.
    """
    eng = str(engine or "eevee").strip().lower()
    if eng not in ALLOWED_ENGINES:
        raise BlenderExportError(f"engine must be one of {sorted(ALLOWED_ENGINES)}, got {engine!r}")
    dev = str(device or "auto").strip().lower()
    if dev not in ALLOWED_DEVICES:
        raise BlenderExportError(f"device must be one of {sorted(ALLOWED_DEVICES)}, got {device!r}")
    if isinstance(samples, bool) or not isinstance(samples, int) or not (1 <= samples <= 512):
        raise BlenderExportError(f"samples must be an integer in [1, 512], got {samples!r}")
    if still_frame is not None and (isinstance(still_frame, bool) or not isinstance(still_frame, int) or still_frame < 0):
        raise BlenderExportError(f"still_frame must be a non-negative integer, got {still_frame!r}")
    parsed_range: tuple[int, int] | None = None
    if frame_range is not None:
        if still_frame is not None:
            raise BlenderExportError("still_frame and frame_range are mutually exclusive")
        if not isinstance(frame_range, (list, tuple)) or len(frame_range) != 2:
            raise BlenderExportError("frame_range must be a 2-element [start, end] integer pair")
        f0, f1 = frame_range[0], frame_range[1]
        if any(isinstance(x, bool) or not isinstance(x, int) for x in (f0, f1)) or f0 < 0 or f1 < f0:
            raise BlenderExportError(f"frame_range must satisfy 0 <= start <= end, got {frame_range!r}")
        parsed_range = (int(f0), int(f1))
    if master and still_frame is not None:
        raise BlenderExportError("master=True requires animation render (still_frame must be None)")

    deck, slide, timing_source = _load_source_slide(Path(deck_path), slide_id=slide_id, resolved_path=resolved_path)
    slug = str(deck.get("slug") or Path(deck_path).stem)
    sid = str(slide.get("id") or "cs1")

    target_dir = Path(out_dir).resolve() if out_dir is not None else (WORK_BLENDER_DIR / f"{slug}_{sid}").resolve()
    script_path = target_dir / "scene.py"
    manifest_path = target_dir / "scene_manifest.json"
    if still_frame is not None:
        out_media = target_dir / f"frame_{still_frame}.png"
    elif parsed_range is not None:
        out_media = target_dir / f"{slug}_{sid}_{eng}_{parsed_range[0]}_{parsed_range[1]}.mp4"
    else:
        out_media = target_dir / f"{slug}_{sid}_{eng}.mp4"

    manifest = _build_scene_manifest(
        deck,
        slide,
        timing_source=timing_source,
        engine=eng,
        device=dev,
        samples=samples,
        still_frame=still_frame,
        frame_range=parsed_range,
        out_media=out_media,
    )
    if master:
        manifest["skip_blender_audio"] = True

    blender_info = probe_blender()
    cli_cmd = [
        blender_info["executable"] or "blender",
        "--background",
        "--python-exit-code",
        "1",
        "--python",
        str(script_path),
        "--",
        "--manifest",
        str(manifest_path),
    ]

    result: dict[str, Any] = {
        "ok": True,
        "dry_run": not write,
        "slug": slug,
        "slide_id": sid,
        "engine": eng,
        "device": dev,
        "samples": samples,
        "still_frame": still_frame,
        "frame_range": manifest["frame_range"],
        "timing_source": timing_source,
        "actors_count": len(manifest["actors"]),
        "turns_count": len(manifest["turns"]),
        "has_visemes": bool(manifest["viseme_frames"]),
        "script_path": str(script_path),
        "manifest_path": str(manifest_path),
        "out_media": str(out_media),
        "blender": blender_info,
        "command": cli_cmd,
        "rendered": False,
        "master": None,
    }

    if not write:
        if render:
            raise BlenderExportError("render=True requires write=True")
        return result

    target_dir.mkdir(parents=True, exist_ok=True)
    tmp_m = manifest_path.with_suffix(".json.tmp")
    tmp_m.write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    tmp_m.replace(manifest_path)

    tmp_s = script_path.with_suffix(".py.tmp")
    script_src = (
        BLENDER_UNIVERSE_3D_SCENE_TEMPLATE
        if manifest.get("slide_type") == "universe_inside_3d"
        else _BLENDER_SCRIPT_TEMPLATE
    )
    tmp_s.write_text(script_src, encoding="utf-8")
    tmp_s.replace(script_path)

    if render:
        if not blender_info["available"] or not blender_info["executable"]:
            raise BlenderNotFoundError(
                "Blender executable not found (set DUP_BLENDER_BIN or install Blender to render; "
                f"exported script is ready at {script_path})"
            )
        proc = subprocess.run(
            cli_cmd,
            cwd=str(target_dir),
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=1800,
        )
        if proc.returncode != 0:
            tail = (proc.stderr or proc.stdout or "")[-1500:]
            raise RuntimeError(f"Blender exited with code {proc.returncode}:\n{tail}")
        if not out_media.is_file() or out_media.stat().st_size == 0:
            raise RuntimeError(f"Blender finished cleanly but expected output file is missing or empty: {out_media}")
        result["rendered"] = True
        result["rendered_bytes"] = out_media.stat().st_size
        # Surface actual Cycles device log line when present
        for ln in (proc.stdout or "").splitlines():
            if "[blender_stage] cycles_device=" in ln:
                result["cycles_device_log"] = ln.split("cycles_device=", 1)[1].strip()
                break

        if master:
            try:
                m_res = master_blender_clip(
                    out_media,
                    manifest,
                    burn_captions=burn_captions,
                    target_lufs=target_lufs,
                    run_qa=True,
                )
            except BlenderMasterError as exc:
                raise RuntimeError(f"Blender broadcast mastering failed: {exc}") from exc
            result["master"] = m_res
            if m_res.get("qa_ok") is False:
                result["ok"] = False

    return result


def _parse_frame_range_arg(raw: str | None) -> tuple[int, int] | None:
    if not raw:
        return None
    parts = str(raw).replace("-", ":").split(":")
    if len(parts) != 2:
        raise BlenderExportError(f"--frame-range must be START:END (e.g. 0:119), got {raw!r}")
    return (int(parts[0]), int(parts[1]))


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Export (and optionally render + master) a DUP cinema_stage slide in headless Blender.")
    parser.add_argument("deck", help="Path to deck JSON (e.g. decks/cinema-stage-demo.json)")
    parser.add_argument("--slide", default=None, help="Target cinema_stage slide id (default: first cinema_stage slide)")
    parser.add_argument("--engine", choices=("eevee", "cycles"), default="eevee", help="Blender render engine")
    parser.add_argument("--device", choices=("auto", "gpu", "cpu"), default="auto", help="Cycles compute device (auto/gpu/cpu)")
    parser.add_argument("--samples", type=int, default=32, help="Render samples (1..512, default 32)")
    parser.add_argument("--still-frame", type=int, default=None, help="Render a single 0-based still frame to PNG")
    parser.add_argument("--frame-range", default=None, help="Optional 0-based inclusive frame range START:END (e.g. 0:119)")
    parser.add_argument("--out-dir", default=None, help="Output directory (default: work/blender/<slug>_<slide>)")
    parser.add_argument("--render", action="store_true", help="Run headless Blender immediately (fails closed if missing)")
    parser.add_argument("--master", action="store_true", help="Run broadcast H.264 + ASS captions + -16 LUFS + Media QA after render")
    parser.add_argument("--no-captions", action="store_true", help="Disable ASS caption/badge burn-in during --master")
    args = parser.parse_args(argv)

    res = export_blender_stage(
        args.deck,
        slide_id=args.slide,
        engine=args.engine,
        device=args.device,
        samples=args.samples,
        still_frame=args.still_frame,
        frame_range=_parse_frame_range_arg(args.frame_range),
        out_dir=Path(args.out_dir) if args.out_dir else None,
        write=True,
        render=args.render,
        master=args.master,
        burn_captions=not args.no_captions,
    )
    print(json.dumps(res, ensure_ascii=False, indent=2))
    return 0 if res.get("ok") else 1


if __name__ == "__main__":
    raise SystemExit(main())
