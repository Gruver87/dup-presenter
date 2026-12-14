# DUP Presenter — code audit brief (WIP Nexus / art restyle line)

Date: 2026-12-14. Not PASS / not soak. Media (public/uploads/, out/, public/cinema/, public/models3d/) is gitignored — audit CODE only.

## Modified tracked files (git diff --stat)
```
 CHANGELOG.md                          |  28 ++++  docs/DECK_SCHEMA.md                   |  29 ++++-  requirements.txt                      |   2 +  scripts/build_deck.py                 |  17 +++  scripts/ci_model3d_smoke.py           |   1 +  scripts/console_post_routes.py        |  60 +++++++++  scripts/console_static/console_app.js |  44 +++++++  scripts/console_ui.html               |  29 +++++  src/UniverseInside3D.tsx              |  43 +++++-  src/composition/model3d.tsx           | 237 +++++++++++++++++++++++++++++-----  src/types.ts                          |  15 +++  tests/test_model3d_slide.py           |  15 +++  tests/test_universe_inside_3d.py      |  11 ++  13 files changed, 491 insertions(+), 40 deletions(-)
```

## New untracked code files
- src/composition/premiumGlbMaterials.ts — 371 lines
- scripts/art_restyler.py — 620 lines
- scripts/comfyui_bridge.py — 261 lines
- scripts/blender_crystal_render.py — 346 lines
- scripts/blender_depth_export.py — 235 lines
- scripts/nexus_comfy_pilot.py — 256 lines
- scripts/nexus_depth_parallax.py — 140 lines
- scripts/build_github_constellation_glb.py — 465 lines
- tests/test_art_restyler.py — 236 lines
- tests/test_comfyui_bridge.py — 72 lines
- tests/test_blender_crystal_render.py — 53 lines
- tests/test_nexus_comfy_pilot.py — 90 lines
- tests/test_nexus_depth_parallax.py — 113 lines
- tests/test_github_constellation_glb.py — 36 lines
- tests/test_cyber_crystal_tuning.py — 58 lines


## Diff excerpts (modified, truncated)

### src/types.ts
```
diff --git a/src/types.ts b/src/types.ts index 5d3c294..14419b0 100644 --- a/src/types.ts +++ b/src/types.ts @@ -344,12 +344,22 @@ export interface RadarHeartData {  }    /** `model_3d` slide data. `model` is a .glb path relative to public/ (validated in build_deck.py). */ +/** Premium GLB material look for raw / Sculta meshes (`raw` = leave authored materials). */ +export type MaterialPreset = "cyber_crystal" | "liquid_chrome" | "neon_glass" | "raw"; +  export interface Model3DData {    model: string;    scale?: number;    rotate_deg_per_sec?: number;    headline?: string;    caption?: string; +  /** Optional look: `cinema_nexus` = cosmic nebula plate + metallic 3-point + cyan rim. */ +  look?: "studio" | "cinema_nexus"; +  /** +   * Premium offline materials + RoomEnvironment (+ Bloom for cyber_crystal / neon_glass). +   * Default `raw` keeps authored / grey materials (backward compatible). +   */ +  material_preset?: MaterialPreset;  }    export type CinemaStageSlot = "left" | "center" | "right"; @@ -512,6 +522,11 @@ export interface UniverseInside3DData {    gallery_frames?: string[];    /** Lab preview / spatial deck: replace neon floor. */    deck_floor?: "obsidian_plinth" | "glass_deck" | "techno_circuit" | "reactor_pit" | "cinema_live"; +  /** +   * Premium materials for Tripo/Sculta emblem GLBs in spatial_3d. +   * Default `raw` keeps existing polishEmblemMaterials path. +   */ +  material_preset?: MaterialPreset;    /** Video plate for `cinema_live` (e.g. cinema/radar3d/radar_3d_06_integer_core.mp4). */    deck_floor_video?: string;    /** Loop length for floor video; default 10s. */
```

### scripts/console_post_routes.py
```
diff --git a/scripts/console_post_routes.py b/scripts/console_post_routes.py index 1d96478..38f1f7a 100644 --- a/scripts/console_post_routes.py +++ b/scripts/console_post_routes.py @@ -282,6 +282,66 @@ def dispatch_post(h: Any, srv: Any) -> None:          h._json(200, {"ok": True, "model": model})          return   +    # Art restyle (pollinations / hf_space / comfyui) — JSON after this point for other routes; +    # this endpoint accepts JSON and runs art_restyler fail-closed. +    if path == "/api/art/restyle": +        try: +            body = h._read_json() +        except json.JSONDecodeError as exc: +            h._json(400, {"ok": False, "error": f"Invalid JSON: {exc}"}) +            return +        try: +            from art_restyler import ArtRestylerError, run_image, run_video, resolve_path, slugify, UPLOADS +        except Exception as exc:  # noqa: BLE001 +            h._json(500, {"ok": False, "error": f"art_restyler import failed: {exc}"}) +            return +        mode = str(body.get("mode") or "image").strip().lower() +        provider = str(body.get("provider") or "pollinations").strip().lower() +        style = (body.get("style") or None) +        prompt = (body.get("prompt") or None) +        slug = slugify(str(body.get("slug") or "nexus")) +        space = (body.get("space") or None) +        offline_only = bool(body.get("offline_only") or False) +        inp = resolve_path(str(body.get("input") or "").strip() or None) +        try: +            if mode == "video": +                if inp is None: +                    h._json(400, {"ok": False, "error": "video mode requires input image path"}) +                    return +                out = resolve_path(str(body.get("out") or "")) or (UPLOADS / f"clip_{slug}.mp4") +                path_out = run_video( +                    provider=provider, +                    input_image=inp, +                    out=out, +                    space=space, +                    prompt=str(prompt) if prompt else None, +                    offline_only=offline_only, +                ) +            else: +                out = resolve_path(str(body.get("out") or "")) or (UPLOADS / f"art_{slug}.png") +                path_out = run_image( +                    provider=provider, +                    style=str(style) if style else None, +                    prompt=str(prompt) if prompt else None, +                    input_image=inp, +                    out=out, +                    slug=slug, +                    space=str(space) if space else None, +                    offline_only=offline_only, +                    width=int(body.get("width") or 1920), +                    height=int(body.get("height") or 1080), +                    seed=int(body["seed"]) if body.get("seed") is not None else None, +                ) +        except ArtRestylerError as exc: +            h._json(503, {"ok": False, "error": str(exc)}) +            return +        except Exception as exc:  # noqa: BLE001 +            h._json(500, {"ok": False, "error": f"art restyle failed: {exc}"}) +            return +        rel = path_out.relative_to(ROOT).as_posix() if path_out.is_relative_to(ROOT) else str(path_out) +        h._json(200, {"ok": True, "file": rel, "mode": mode, "provider": provider, "slug": slug}) +        return +      # Direct binary .glb import (Mixamo / Sketchfab / Ready Player Me) into public/actors/ or public/stages/.      if path == "/api/actors/import-glb":          qs = parse_qs(parsed.query)
```

### src/composition/model3d.tsx
```
diff --git a/src/composition/model3d.tsx b/src/composition/model3d.tsx index 3485bfe..16bc834 100644 --- a/src/composition/model3d.tsx +++ b/src/composition/model3d.tsx @@ -2,17 +2,23 @@ import React, { useEffect, useLayoutEffect, useRef, useState } from "react";  import { AbsoluteFill, continueRender, delayRender, staticFile, useCurrentFrame, useVideoConfig } from "remotion";  import * as THREE from "three";  import { GLTFLoader } from "three/examples/jsm/loaders/GLTFLoader.js"; -import type { ResolvedSlide } from "../types"; +import type { MaterialPreset, ResolvedSlide } from "../types";  import { FONT_SANS } from "../fonts"; +import { +  CYBER_CRYSTAL_TUNING, +  addPremiumStudioLights, +  applyMaterialPreset, +  attachRoomEnvironment, +  cosmicBackgroundStyle, +  createPremiumBloomComposer, +  wantsBloom, +  wantsPremiumLook, +  type BloomBundle, +} from "./premiumGlbMaterials";    /** - * `model_3d` slide: shows a local .glb model (public/ relative path from deck `model3d.model`). - * - * Loading is wrapped in delayRender/continueRender, so a frame is never captured before the - * model is parsed. Each frame is drawn synchronously from the frame number, which keeps the - * rotation deterministic: angle = frame / fps * rotate_deg_per_sec. The draw also runs inside - * the load callback: continueRender alone does not re-render React, so without that draw the - * first captured frame would be an empty canvas. + * `model_3d` slide: local .glb turntable (deterministic spin from frame index). + * Optional `material_preset` upgrades raw/Sculta geometry to chrome / glass / neon + RoomEnvironment + Bloom.   */  export const Model3DSlide: React.FC<{ slide: ResolvedSlide }> = ({ slide }) => {    const frame = useCurrentFrame(); @@ -24,11 +30,14 @@ export const Model3DSlide: React.FC<{ slide: ResolvedSlide }> = ({ slide }) => {    const modelFile = cfg?.model ?? "";    const scaleFactor = cfg?.scale ?? 1;    const spinDegPerSec = cfg?.rotate_deg_per_sec ?? 20; -  // Latest timing values, read by the async load callback (which runs outside React render). +  const look = cfg?.look ?? "studio"; +  const cinema = look === "cinema_nexus"; +  const materialPreset: MaterialPreset = cfg?.material_preset ?? "raw"; +  const premium = wantsPremiumLook(materialPreset); +  const bloomOn = wantsBloom(materialPreset);    const timing = useRef({ frame, fps, spinDegPerSec });    timing.current = { frame, fps, spinDegPerSec };   -  // Load the model once per slide. The handle keeps Remotion from capturing an unloaded scene.    useEffect(() => {      const canvas = canvasRef.current;      if (!canvas || !modelFile) return; @@ -39,18 +48,74 @@ export const Model3DSlide: React.FC<{ slide: ResolvedSlide }> = ({ slide }) => {      renderer.setPixelRatio(dpr);      renderer.setSize(width, height, false);      renderer.setClearColor(0x000000, 0); +    renderer.outputColorSpace = THREE.SRGBColorSpace; +    if (cinema || premium) { +      renderer.toneMapping = THREE.ACESFilmicToneMapping; +      renderer.toneMappingExposure = premium +        ? CYBER_CRYSTAL_TUNING.toneMappingExposure +        : 1.15; +    }        const scene = new THREE.Scene(); -    scene.add(new THREE.AmbientLight(0xffffff, 0.8)); -    const key = new THREE.DirectionalLight(0xffffff, 1.6); -    key.position.set(3, 4, 5); -    scene.add(key); -    const rim = new THREE.DirectionalLight(0x66ccff, 0.9); -    rim.position.set(-4, 2, -3); -    scene.add(rim); -    const camera = new THREE.PerspectiveCamera(35, width / height, 0.1, 100); -    camera.position.set(0, 0.6, 6); -    camera.lookAt(0, 0, 0); +    let pmrem: THREE.PMREMGenerator | null = null; +    let envTex: THREE.Texture | null = null; +    let bloom: BloomBundle | null = null; + +    if (premium) { +      const envIntensity = +        materialPreset === "liquid_chrome" +          ? 0.85 +          : materialPreset === "neon_glass" +            ? 0.55 +            : CYBER_CRYSTAL_TUNING.environmentIntensity; +      const env = attachRoomEnvironment(renderer, scene, envIntensity); +      pmrem = env.pmrem; +      envTex = env.envTex; +      addPremiumStudioLights(scene, { cyber: materialPreset === "cyber_crystal" }); +      if (materialPreset === "liquid_chrome") { +        const violetCore = new THREE.PointLight(0xa855f7, 1.4, 10, 2); +        violetCore.position.set(0, -0.15, 0.2); +        scene.add(violetCore); +        const whiteCore = new THREE.PointLight(0xffffff, 0.9, 6, 2); +        whiteCore.position.set(0, 0.05, 0.15); +        scene.add(whiteCore); +      } +      scene.fog = new THREE.FogExp2(0x020617, materialPreset === "liquid_chrome" ? 0.018 : 0.028); +    } else if (cinema) { +      scene.fog = new THREE.FogExp2(0x050818, 0.045); +      scene.add(new THREE.AmbientLight(0x6a7cff, 0.35)); +      const key = new THREE.DirectionalLight(0xfff2e0, 2.1); +      key.position.set(4.2, 5.5, 3.2); +      scene.add(key); +      const rim = new THREE.DirectionalLight(0x38dcff, 1.55); +      rim.position.set(-5.5, 1.8, -3.5); +      scene.add(rim); +      const fill = new THREE.DirectionalLight(0xa78bfa, 0.65); +      fill.position.set(-1.5, -2.5, 4); +      scene.add(fill); +      const core = new THREE.PointLight(0x66e8ff, 3.2, 14, 2); +      core.position.set(0, 0.1, 0.35); +      scene.add(core); +      const spark = new THREE.PointLight(0xffe08a, 1.1, 8, 2); +      spark.position.set(1.2, 1.4, 1.8); +      scene.add(spark); +    } else { +      scene.add(new THREE.AmbientLight(0xffffff, 0.8)); +      const key = new THREE.DirectionalLight(0xffffff, 1.6); +      key.position.set(3, 4, 5); +      scene.add(key); +      const rim = new THREE.DirectionalLight(0x66ccff, 0.9); +      rim.position.set(-4, 2, -3); +      scene.add(rim); +    } + +    const camera = new THREE.PerspectiveCamera(cinema || premium ? 32 : 35, width / height, 0.1, 100); +    camera.position.set(0, cinema || premium ? 0.85 : 0.6, cinema || premium ? 5.4 : 6); +    camera.lookAt(0, cinema || premium ? 0.05 : 0, 0); + +    if (bloomOn) { +      bloom = createPremiumBloomComposer(renderer, scene, camera, width, height); +    }        const pivot = new THREE.Group();      scene.add(pivot); @@ -60,16 +125,32 @@ export const Model3DSlide: React.FC<{ slide: ResolvedSlide }> = ({ slide }) => {        (gltf) => {          if (disposed) return;          const root = gltf.scene; -        // Normalise: centre the model at the origin and fit its largest side to 2.2 units. +        if (premium) { +          applyMaterialPreset(root, materialPreset); +        }          const box = new THREE.Box3().setFromObject(root);          const size = box.getSize(new THREE.Vector3());          const centre = box.getCenter(new THREE.Vector3());          const longest = Math.max(size.x, size.y, size.z) || 1;          root.position.sub(centre); -        const fit = (2.2 / longest) * scaleFactor; +        const fit = ((cinema || premium ? 2.45 : 2.2) / longest) * scaleFactor;          pivot.add(root);          pivot.scale.setScalar(fit); -        const stage: Stage = { renderer, scene, camera, pivot, dispose: () => renderer.dispose() }; +        const stage: Stage = { +          renderer, +          scene, +          camera, +          pivot, +          cinema, +          premium, +          bloom, +          dispose: () => { +            bloom?.dispose(); +            envTex?.dispose(); +            pmrem?.dispose(); +            renderer.dispose(); +          }, +        };          stageRef.current = stage;          const t = timing.current;          drawStage(stage, t.frame, t.fps, t.spinDegPerSec); @@ -77,9 +158,10 @@ export const Model3DSlide: React.FC<{ slide: ResolvedSlide }> = ({ slide }) => {        },        undefined,        () => { -        // Fail closed: record the error and rethrow it during render, so the render fails -        // instead of capturing empty frames.          renderer.dispose(); +        bloom?.dispose(); +        envTex?.dispose(); +        pmrem?.dispose();          setLoadError(new Error(`model_3d: failed to load ${modelFile} for slide ${slide.id}`));          continueRender(handle);        } @@ -90,9 +172,8 @@ export const Model3DSlide: React.FC<{ slide: ResolvedSlide }> = ({ slide }) => {        stageRef.current?.dispose();        stageRef.current = null;      }; -  }, [modelFile, slide.id, scaleFactor, width, height]); +  }, [modelFile, slide.id, scaleFactor, width, height, cinema, materialPreset, premium, bloomOn]);   -  // Deterministic per-frame draw. Runs after every render so the canvas matches the current frame.    useLayoutEffect(() => {      const stage = stageRef.current;      if (!stage) return; @@ -101,9 +182,47 @@ export const Model3DSlide: React.FC<{ slide: ResolvedSlide }> = ({ slide }) => {      if (loadError) throw loadError;   +  const background = +    cinema || premium +      ? cosmicBackgroundStyle() +      : { background: "linear-gradient(160deg, #05070d 0%, #0b1220 100%)" }; +    return ( -    <AbsoluteFill style={{ background: "linear-gradient(160deg, #05070d 0%, #0b1220 100%)" }}> +    <AbsoluteFill style={background}> +      {cinema || premium ? <StarDust width={width} height={height} frame={frame} fps={fps} /> : null}        <canvas ref={canvasRef} width={width} height={height} style={{ position: "absolute", inset: 0, width, height }} /> +      {cinema || premium ? ( +        <> +          <div +            style={{ +              position: "absolute", +              inset: 0, +              pointerEvents: "none", +              background: "radial-gradient(circle at 50% 45%, rgba(56,220,255,0.14) 0%, transparent 42%)", +              mixBlendMode: "screen", +            }} +          /> +          <div +            style={{ +              position: "absolute", +              inset: 0, +              pointerEvents: "none", +              background: +                "linear-gradient(90deg, transparent 0%, rgba(255,255,255,0.05) 48%, rgba(56,220,255,0.1) 50%, rgba(255,255,255,0.05) 52%, transparent 100%)", +              mixBlendMode: "screen", +              opacity: 0.5, +            }} +          /> +          <div +            style={{ +              position: "absolute", +              inset: 0, +              pointerEvents: "none", +              boxShadow: "inset 0 0 120px rgba(3,5,14,0.65)", +            }} +          /> +        </> +      ) : null}        {cfg?.headline ? (          <div            style={{ @@ -116,6 +235,8 @@ export const Model3DSlide: React.FC<{ slide: ResolvedSlide }> = ({ slide }) => {              fontFamily: FONT_SANS,              fontWeight: 800,              fontSize: Math.round(height * 0.055), +            textShadow: cinema || premium ? "0 0 24px rgba(56,220,255,0.35)" : undefined, +            zIndex: 2,            }}          >            {cfg.headline} @@ -129,9 +250,10 @@ export const Model3DSlide: React.FC<{ slide: ResolvedSlide }> = ({ slide }) => {              left: 0,              right: 0,              textAlign: "center", -            color: "#9fb3c8", +            color: cinema || premium ? "#9ec9e8" : "#9fb3c8",              fontFamily: FONT_SANS,              fontSize: Math.round(height * 0.032), +            zIndex: 2,            }}          >            {cfg.caption} @@ -141,17 +263,68 @@ export const Model3DSlide: React.FC<{ slide: ResolvedSlide }> = ({ slide }) => {    );  };   +const StarDust: React.FC<{ width: number; height: number; frame: number; fps: number }> = ({ +  width, +  height, +  frame, +  fps, +}) => { +  const stars = React.useMemo(() => { +    const out: { x: number; y: number; s: number; a: number }[] = []; +    let seed = 87; +    const rnd = () => { +      seed = (seed * 1103515245 + 12345) & 0x7fffffff; +      return seed / 0x7fffffff; +    }; +    for (let i = 0; i < 90; i++) { +      out.push({ x: rnd(), y: rnd(), s: 0.8 + rnd() * 2.2, a: 0.25 + rnd() * 0.55 }); +    } +    return out; +  }, []); +  const twinkle = 0.65 + 0.35 * Math.sin((frame / fps) * Math.PI * 2 * 0.35); +  return ( +    <AbsoluteFill style={{ pointerEvents: "none" }}> +      {stars.map((st, i) => ( +        <div +          key={i} +          style={{ +            position: "absolute", +            left: st.x * width, +            top: st.y * height, +            width: st.s, +            height: st.s, +            borderRadius: "50%", +            background: i % 7 === 0 ? "#9ae6ff" : "#e8f0ff", +            opacity: st.a * twinkle, +            boxShadow: i % 11 === 0 ? "0 0 6px rgba(56,220,255,0.8)" : undefined, +          }} +        /> +      ))} +    </AbsoluteFill> +  ); +}; +  type Stage = {    renderer: THREE.WebGLRenderer;    scene: THREE.Scene;    camera: THREE.PerspectiveCamera;    pivot: THREE.Group; +  cinema: boolean; +  premium: boolean; +  bloom: BloomBundle | null;    dispose: () => void;  };   -/** Deterministic draw for one frame: rotation depends only on the frame index. */  function drawStage(stage: Stage, frame: number, fps: number, spinDegPerSec: number): void {    const angle = THREE.MathUtils.degToRad((frame / fps) * spinDegPerSec); -  stage.pivot.rotation.set(0, angle, 0); -  stage.renderer.render(stage.scene, stage.camera); +  if (stage.cinema || stage.premium) { +    stage.pivot.rotation.set(0.12, angle, 0.04); +  } else { +    stage.pivot.rotation.set(0, angle, 0); +  } +  if (stage.bloom) { +    stage.bloom.composer.render(); +  } else { +    stage.renderer.render(stage.scene, stage.camera); +  }  }
```

### scripts/build_deck.py
```
diff --git a/scripts/build_deck.py b/scripts/build_deck.py index 07a3b52..61dde1f 100644 --- a/scripts/build_deck.py +++ b/scripts/build_deck.py @@ -1035,6 +1035,17 @@ def _validate_and_annotate(deck: dict, *, check_assets: bool = True) -> None:                  val = m3.get(opt_key)                  if val is not None and (not isinstance(val, str) or not val.strip()):                      raise DeckValidationError(f"Slide {sid}: model3d.{opt_key} must be a non-empty string") +            look = m3.get("look") +            if look is not None and look not in ("studio", "cinema_nexus"): +                raise DeckValidationError( +                    f"Slide {sid}: model3d.look must be studio|cinema_nexus when set" +                ) +            mat_preset = m3.get("material_preset", "raw") +            if mat_preset not in ("cyber_crystal", "liquid_chrome", "neon_glass", "raw"): +                raise DeckValidationError( +                    f"Slide {sid}: model3d.material_preset must be " +                    "cyber_crystal|liquid_chrome|neon_glass|raw" +                )            if stype == "bento_grid":              bg_cfg = slide.get("bento") @@ -1360,6 +1371,12 @@ def _validate_and_annotate(deck: dict, *, check_assets: bool = True) -> None:                          raise DeckValidationError(                              f"Slide {sid}: universe3d.deck_floor_clip_sec must be in 1..120"                          ) +            mat_preset = u3.get("material_preset", "raw") +            if mat_preset not in ("cyber_crystal", "liquid_chrome", "neon_glass", "raw"): +                raise DeckValidationError( +                    f"Slide {sid}: universe3d.material_preset must be " +                    "cyber_crystal|liquid_chrome|neon_glass|raw" +                )              if check_assets and not (PUBLIC_DIR / "cinema" / "universe3d_skybox_360.jpg").is_file():                  raise DeckValidationError(                      f"Slide {sid}: universe_inside_3d requires public/cinema/universe3d_skybox_360.jpg"
```

### requirements.txt
```
diff --git a/requirements.txt b/requirements.txt index bf146bb..56d55cc 100644 --- a/requirements.txt +++ b/requirements.txt @@ -5,6 +5,8 @@  #   ASR captions: faster-whisper  #   Live UI recording: playwright (then `python -m playwright install chromium`)  #   Vision (Auto-Reframe face tracking, bundled Haar cascade, no model download): opencv-python-headless +#   Art restyle HF Spaces (scripts/art_restyler.py --provider hf_space): gradio_client +#     (kept optional — without it hf_space fails closed with an install hint; pollinations/comfyui work)  numpy==2.2.6  scipy==1.17.1  httpx==0.28.1
```

## New file heads (first 80 lines each, truncated pack)

### scripts/art_restyler.py
```
#!/usr/bin/env python3
"""Neural restyle / animate of raw 3D stills into director-cut plates & clips.

Modes:
  --mode image   3D still or prompt → public/uploads/art_<slug>.png
  --mode video   art PNG → public/uploads/clip_<slug>.mp4 (HF Space I2V)

Providers:
  pollinations  free prompt→image (image.pollinations.ai), no API key
  hf_space      Gradio client to a public Hugging Face Space (optional package)
  comfyui       local loopback via comfyui_bridge.py (CPU OK)

Fail-closed: --offline-only refuses pollinations / hf_space (comfyui allowed).

Examples:
  python scripts/art_restyler.py --mode image --style neon_nexus --provider pollinations --slug nexus
  python scripts/art_restyler.py --mode image --style cyber_clockwork --provider pollinations --out public/uploads/art_clock.png
  python scripts/art_restyler.py --mode video --provider hf_space --input public/uploads/art_nexus.png --space OWNER/SPACE --slug nexus
"""
from __future__ import annotations

import argparse
import hashlib
import json
import shutil
import subprocess
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent.parent
SCRIPTS = ROOT / "scripts"
UPLOADS = ROOT / "public" / "uploads"
sys.path.insert(0, str(SCRIPTS))

from secret_guard import SecretLeakError, install_egress_guard  # noqa: E402

install_egress_guard()

POLLINATIONS_BASE = "https://image.pollinations.ai/prompt"
MIN_IMAGE_BYTES = 20_480
MIN_VIDEO_BYTES = 40_960
DEFAULT_WIDTH = 1920
DEFAULT_HEIGHT = 1080

STYLE_PRESETS: dict[str, str] = {
    "cyber_clockwork": (
        "Hyper-detailed futuristic mechanical glass sphere, intricate golden and bronze "
        "clockwork gears, optical camera lenses, iridescent refracting crystal shards, "
        "glowing volumetric ribbons, dark cosmic background, 8k octane cinema render, "
        "dramatic rim lighting"
    ),
    "crystal_lotus": (
        "Bioluminescent futuristic crystal lotus flower floating over glowing cyan circuit "
        "architecture, intricate faceted sapphire glass petals, radiant energy core beam, "
        "volumetric light, dark deep space, 8k cinema VFX"
    ),
    "neon_nexus": (
        "Hyper-detailed director-cut product emblem: polished chrome crescent cage blades "
        "forming an open spherical armature, nested gold gear rings, one vivid neon purple "
        "orbit ring, white-hot cyan star core with lens-flare spikes, iridescent sapphire "
        "glass shards, dark cosmic void with thin orbital arcs and cyan bokeh, 8k octane "
        "cinema VFX, dramatic rim lighting, no UI text, no watermark"
    ),
}

VIDEO_MOTION_PROMPT = (
    "slow cinematic orbit, glowing energy particles, rotating gears and iridescent light "
    "reflections, smooth 24fps, premium VFX"
)


class ArtRestylerError(RuntimeError):
    """Fail-closed restyle error (never invent a substitute plate)."""


```

### scripts/comfyui_bridge.py
```
#!/usr/bin/env python3
"""Local ComfyUI bridge: depth/canny or img2img polish of a 3D preview still.

Fail-closed to loopback only (reuses comfyui_adapter).

Usage:
  python scripts/comfyui_bridge.py --image out/preview/s1.png \\
      --prompt "premium cyber crystal nexus, dark chrome, sapphire glass, neon core" \\
      --slug nexus --url http://127.0.0.1:8188

Writes public/uploads/comfy_<slug>.png for broll_cinematic slides.
"""
from __future__ import annotations

import argparse
import json
import mimetypes
import sys
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))

from comfyui_adapter import (  # noqa: E402
    ComfyUIError,
    probe_comfyui,
    queue_workflow,
    resolve_comfyui_url,
)

UPLOADS = ROOT / "public" / "uploads"


def log(msg: str) -> None:
    print(f"[comfyui-bridge] {msg}", flush=True)


def fail(msg: str) -> None:
    raise SystemExit(f"[comfyui-bridge] FAIL: {msg}")


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--image", required=True, help="Reference still (e.g. from --preview-stills)")
    p.add_argument("--prompt", required=True, help="Positive prompt for art polish")
    p.add_argument("--slug", default="crystal", help="Output basename: public/uploads/comfy_<slug>.png")
    p.add_argument("--url", default=None, help="ComfyUI base URL (default DUP_COMFYUI_URL or 127.0.0.1:8188)")
    p.add_argument("--denoise", type=float, default=0.55, help="img2img denoise 0..1 (default 0.55)")
    p.add_argument("--seed", type=int, default=87)
    p.add_argument("--ckpt", default="sd_xl_base_1.0.safetensors")
    p.add_argument("--timeout", type=float, default=300.0)
    p.add_argument("--negative", default="blurry, washed out, white bloom, text, watermark, logo")
    return p.parse_args(argv)


def resolve_image(raw: str) -> Path:
    path = Path(raw)
    if not path.is_absolute():
        path = (ROOT / path).resolve()
    return path


def _http_object_info(url: str, timeout: float = 5.0) -> dict[str, Any]:
    req = urllib.request.Request(f"{url}/object_info", headers={"Accept": "application/json"})
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        data = json.loads(resp.read().decode("utf-8"))
    return data if isinstance(data, dict) else {}


def upload_image(url: str, image_path: Path, timeout: float = 30.0) -> str:
    """POST multipart to ComfyUI /upload/image; returns server-side filename."""
    boundary = "----DupPresenterComfyBoundary7MA4YWxk"
    filename = image_path.name
    ctype = mimetypes.guess_type(filename)[0] or "application/octet-stream"
    body = (
        f"--{boundary}\r\n"
```

### scripts/nexus_comfy_pilot.py
```
#!/usr/bin/env python3
"""Pilot: Nexus depth + hero style via local ComfyUI (ControlNet Depth + IP-Adapter).

Requires ComfyUI at http://127.0.0.1:8188 with SD1.5 + depth CN + IP-Adapter weights.
Does not auto-overwrite art_nexus_cn.png (deck winner is chosen after A/B).
"""
from __future__ import annotations

import argparse
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

from comfyui_adapter import ComfyUIError, probe_comfyui, queue_workflow, resolve_comfyui_url  # noqa: E402
from comfyui_bridge import upload_image  # noqa: E402

DEPTH_DEFAULT = ROOT / "public" / "uploads" / "nexus_depth.png"
DEPTH_MILD = ROOT / "public" / "uploads" / "nexus_depth_mild.png"
HERO_DEFAULT = ROOT / "public" / "uploads" / "art_nexus_hero.png"
HERO_SQ = ROOT / "public" / "uploads" / "art_nexus_hero_square.png"
OUT_DEFAULT = ROOT / "public" / "uploads" / "art_nexus_cn_pilot.png"
PROMPT = (
    "hyper-detailed polished chrome crescent cage with orbiting rings and cubic crystal pods, "
    "neon purple equatorial ring, white-hot cyan star core, gold gear reflections, "
    "dark cosmic void, 8k octane cinema, no text"
)
NEG = "blurry, text, watermark, logo, washed out, low quality, deformed, soft blob, melted geometry"

# Defaults match deck winner pilot #2
DEFAULT_CN = 0.92
DEFAULT_CN_END = 1.0
DEFAULT_IP = 0.42
DEFAULT_SEED = 91
DEFAULT_STEPS = 22
DEFAULT_CFG = 6.5


def log(msg: str) -> None:
    print(f"[nexus-pilot] {msg}", flush=True)


def ensure_square_hero(src: Path, dest: Path) -> Path:
    """Center-crop hero to square so CLIPVision does not side-crop the core."""
    from PIL import Image

    img = Image.open(src).convert("RGB")
    w, h = img.size
    side = min(w, h)
    left = (w - side) // 2
    top = (h - side) // 2
    cropped = img.crop((left, top, left + side, top + side))
    if side > 1024:
        cropped = cropped.resize((1024, 1024), Image.Resampling.LANCZOS)
    dest.parent.mkdir(parents=True, exist_ok=True)
    cropped.save(dest, format="PNG")
    log(f"square hero {w}x{h} -> {cropped.size[0]}x{cropped.size[1]} ({dest.name})")
    return dest


def mild_depth(src: Path, dest: Path) -> Path:
    """Percentile-stretch Blender depth without unsharp (keeps continuous Z)."""
    import numpy as np
    from PIL import Image

    arr = np.asarray(Image.open(src).convert("L"), dtype=np.float32)
    mask = arr > 2.0
    if not np.any(mask):
        raise SystemExit(f"FAIL: empty depth foreground in {src}")
    lo, hi = np.percentile(arr[mask], [5, 95])
    stretched = np.clip((arr - lo) / max(float(hi - lo), 1e-6), 0.0, 1.0)
    out = np.where(mask, stretched, 0.0)
    pil = Image.fromarray((out * 255.0).astype(np.uint8))
    dest.parent.mkdir(parents=True, exist_ok=True)
    pil.save(dest, format="PNG")
    log(f"depth mild {src.name} -> {dest.name} lo={lo:.1f} hi={hi:.1f}")
    return dest

```

### scripts/nexus_depth_parallax.py
```
#!/usr/bin/env python3
"""Bake a 2.5D parallax MP4 from a Nexus plate + Blender depth (ffmpeg displace).

Honest claim: depth-driven pixel shift + optional mild zoom — not diffusion I2V.
"""
from __future__ import annotations

import argparse
import shutil
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def log(msg: str) -> None:
    print(f"[nexus-parallax] {msg}", flush=True)


def find_ffmpeg() -> str:
    which = shutil.which("ffmpeg")
    if which:
        return which
    try:
        import imageio_ffmpeg

        return imageio_ffmpeg.get_ffmpeg_exe()
    except Exception as exc:  # noqa: BLE001
        raise SystemExit(f"FAIL: ffmpeg not found ({exc})") from exc


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument(
        "--plate",
        default=str(ROOT / "public" / "uploads" / "art_nexus_cn.png"),
    )
    p.add_argument(
        "--depth",
        default=str(ROOT / "public" / "uploads" / "nexus_depth.png"),
    )
    p.add_argument(
        "--out",
        default=str(ROOT / "public" / "uploads" / "clip_nexus_cn_parallax.mp4"),
    )
    p.add_argument("--seconds", type=float, default=5.0)
    p.add_argument("--fps", type=int, default=30)
    p.add_argument("--amp-x", type=float, default=14.0, help="max X displace px scale")
    p.add_argument("--amp-y", type=float, default=9.0, help="max Y displace px scale")
    return p.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    plate = Path(args.plate)
    depth = Path(args.depth)
    out = Path(args.out)
    if not plate.is_absolute():
        plate = (ROOT / plate).resolve()
    else:
        plate = plate.resolve()
    if not depth.is_absolute():
        depth = (ROOT / depth).resolve()
    else:
        depth = depth.resolve()
    if not out.is_absolute():
        out = (ROOT / out).resolve()
    else:
        out = out.resolve()
    if not plate.is_file():
        raise SystemExit(f"FAIL: missing plate {plate}")
    if not depth.is_file():
        raise SystemExit(f"FAIL: missing depth {depth}")
    if args.seconds <= 0:
        raise SystemExit("FAIL: --seconds must be > 0")

    ff = find_ffmpeg()
    out.parent.mkdir(parents=True, exist_ok=True)
    # 128 = no move; brighter depth (near) shifts more. Mild zoompan after displace.
    # T is seconds in geq.
```

### scripts/blender_depth_export.py
```
#!/usr/bin/env python3
"""Export a normalized depth (mist) PNG from a .glb for ControlNet.

Host usage:
  python scripts/blender_depth_export.py --glb public/models3d/dup-github-constellation-open.glb \\
      --out public/uploads/nexus_depth.png

Fail-closed if Blender missing. Offline only.
"""
from __future__ import annotations

import argparse
import math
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
```

### scripts/blender_crystal_render.py
```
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
```

### src/composition/premiumGlbMaterials.ts
```
/**
 * Premium offline materials for raw / Sculta / Tripo GLBs.
 * Used by `model_3d` and `universe_inside_3d` when `material_preset` ≠ `raw`.
 *
 * cyber_crystal is tuned for headless Chromium / SwiftShader: low env + soft bloom
 * so RoomEnvironment + glass + emissive do not crush into a white blob.
 */
import * as THREE from "three";
import { RoomEnvironment } from "three/examples/jsm/environments/RoomEnvironment.js";
import { EffectComposer } from "three/examples/jsm/postprocessing/EffectComposer.js";
import { OutputPass } from "three/examples/jsm/postprocessing/OutputPass.js";
import { RenderPass } from "three/examples/jsm/postprocessing/RenderPass.js";
import { UnrealBloomPass } from "three/examples/jsm/postprocessing/UnrealBloomPass.js";
import type { MaterialPreset } from "../types";

export type { MaterialPreset };

export const MATERIAL_PRESETS: readonly MaterialPreset[] = [
  "cyber_crystal",
  "liquid_chrome",
  "neon_glass",
  "raw",
] as const;

/** Tunable constants — keep in sync with docs/DECK_SCHEMA.md + tests/test_cyber_crystal_tuning.py */
export const CYBER_CRYSTAL_TUNING = {
  backgroundTop: "#020617",
  backgroundBottom: "#09152b",
  environmentIntensity: 0.45,
  envMapIntensity: 0.45,
  bloomStrength: 0.16,
  bloomThreshold: 0.9,
  bloomRadius: 0.35,
  toneMappingExposure: 0.95,
  chromeColor: "#1e293b",
  chromeMetalness: 0.92,
  chromeRoughness: 0.14,
  glassColor: "#0284c7",
  glassEmissive: "#1e40af",
  glassEmissiveIntensity: 0.25,
  glassOpacity: 0.8,
  coreColor: "#0ea5e9",
  coreEmissive: "#00d4ff",
  coreEmissiveIntensity: 0.55,
  edgeColor: "#38bdf8",
  edgeOpacity: 0.55,
} as const;

export function isMaterialPreset(v: unknown): v is MaterialPreset {
  return typeof v === "string" && (MATERIAL_PRESETS as readonly string[]).includes(v);
}

export type MeshRole = "chrome" | "glass" | "core" | "keep";

// Underscore-safe: GLB nodes are often `iris_mesh_0` / `reactor_mesh_1` where `\b` fails on `_`.
const CORE_RE = /(^|[^a-z])(core|heart|nucleus|reactor|hub|emit|emissive|glow)([^a-z]|$)/i;
const CHROME_RE =
  /(^|[^a-z])(chrome|ring|rim|torus|gyro|orbit|cage|rail|band|frame|strap|gear|blade|iris|shell|hull|armor|strut|gimbal|hoop|wire|seal|braid|flare|spike)([^a-z]|$)/i;
const GLASS_RE =
  /(^|[^a-z])(glass|crystal|gem|shard|petal|cry|node|dome|lens|prism|facet|jewel|diamond|icosa|octa|sat)([^a-z]|$)/i;

/** Classify a mesh for premium materials (name-first, then centrality heuristic). */
export function classifyMeshRole(
  obj: THREE.Mesh,
  rootCenter: THREE.Vector3,
  rootRadius: number,
): MeshRole {
  const name = `${obj.name || ""} ${Array.isArray(obj.material) ? "" : (obj.material as THREE.Material)?.name || ""}`;
  if (CORE_RE.test(name)) return "core";
  if (CHROME_RE.test(name)) return "chrome";
  if (GLASS_RE.test(name)) return "glass";

  const box = new THREE.Box3().setFromObject(obj);
  const center = box.getCenter(new THREE.Vector3());
  const size = box.getSize(new THREE.Vector3());
  const dist = center.distanceTo(rootCenter);
  const longest = Math.max(size.x, size.y, size.z) || 1;
  const volumeProxy = size.x * size.y * size.z;

  if (rootRadius > 1e-6 && dist < rootRadius * 0.18 && longest < rootRadius * 0.45) {
```

### scripts/build_github_constellation_glb.py
```
#!/usr/bin/env python3
"""Build DUP Fail-Closed Nexus GLBs — product emblem (own principle).

Principle
---------
Outer iris = fail-closed seal (fully opaque when uncertain — no leaks).
Inner cyan reactor = evidence core (visible only when the seal opens).
Braided torus = hash-chain / proof braid linking product crystals.
Eight satellite crystals = living repos on the governance gimbal.

Exports (public/models3d/, gitignored):
  dup-github-constellation-closed.glb
  dup-github-constellation-open.glb

Offline procedural mesh only — no network.
"""
from __future__ import annotations

import argparse
import math
from pathlib import Path

import numpy as np
import trimesh

ROOT = Path(__file__).resolve().parent.parent
OUT_DIR = ROOT / "public" / "models3d"

CHROME = (210, 218, 230, 255)
CHROME_DARK = (120, 132, 148, 255)
OBSIDIAN = (12, 16, 28, 255)
CYAN = (56, 220, 255, 255)
CYAN_HOT = (200, 248, 255, 255)
CYAN_GLOW = (56, 220, 255, 90)
GOLD = (234, 179, 8, 240)
VIOLET = (167, 139, 250, 230)
BRAID = (34, 211, 238, 220)

CRYSTALS: tuple[tuple[str, str, tuple[int, int, int, int]], ...] = (
    ("protocol", "icosa", (34, 211, 238, 255)),
    ("presenter", "octa", (167, 139, 250, 255)),
    ("proofpack", "box", (52, 211, 153, 255)),
    ("roomba", "pyramid", (251, 113, 133, 255)),
    ("blackbox", "dodeca", (96, 165, 250, 255)),
    ("engine", "icosa", (250, 204, 21, 255)),
    ("radar", "octa", (248, 113, 113, 255)),
    ("faultline", "box", (45, 212, 191, 255)),
)

PETAL_COUNT = 14
IRIS_RADIUS = 1.08
RING_RADIUS = 2.05


def log(msg: str) -> None:
    print(f"[dup-nexus] {msg}", flush=True)


def fail(msg: str) -> None:
    raise SystemExit(f"[dup-nexus] FAIL: {msg}")


def paint(mesh: trimesh.Trimesh, rgba: tuple[int, int, int, int]) -> trimesh.Trimesh:
    out = mesh.copy()
    out.visual = trimesh.visual.ColorVisuals(
        mesh=out, face_colors=np.tile(np.asarray(rgba, dtype=np.uint8), (len(out.faces), 1))
    )
    return out


def shade_facets(mesh: trimesh.Trimesh, rgba: tuple[int, int, int, int], mix: float = 0.45) -> trimesh.Trimesh:
    out = mesh.copy()
    base = np.asarray(rgba, dtype=np.float64)
    normals = np.nan_to_num(out.face_normals, nan=0.0)
    light = np.array([0.42, 0.78, 0.46], dtype=np.float64)
    light /= np.linalg.norm(light)
    lambert = np.clip(normals @ light, 0.18, 1.0)
    # Soft specular lobe toward camera-ish (+Z)
    view = np.array([0.15, 0.25, 0.96], dtype=np.float64)
    view /= np.linalg.norm(view)
```

## Audit questions (answer all)
1. Fail-closed / secrets: any risk of leaking keys, writing uploads into git, or inventing PASS?
2. Architecture fit: does art_restyler + comfy bridge + blender depth/beauty belong in Presenter vs separate package?
3. Bugs / footguns in CLI pilots (paths, timeouts, auto-overwrite winners)?
4. Console API /api/art/restyle — auth/CSRF/offline-only gaps?
5. Test gaps: what must be covered before commit?
6. What to merge first vs keep local WIP?
7. Rank severity findings P0/P1/P2 with concrete file:line or symbol names.

