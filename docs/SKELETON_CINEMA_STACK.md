# Skeleton → Cinema stack (honest map)

**Product:** [DUP Presenter](https://github.com/Gruver87/dup-presenter)  
**Goal:** turn Blender/Three **skeleton plates** into cinematic stills/video without pretending we *are* Runway/Kling.

## What top products actually do (2025–2026)

| Product | Role | Direct API / site | Presenter hook |
|---------|------|-------------------|----------------|
| **Runway Gen-3/4** | Image→video, Motion Brush, one camera move | `api.dev.runwayml.com` · [help.runwayml.com](https://help.runwayml.com) | `cinema_router` → `runway` (`RUNWAYML_API_SECRET`) |
| **Kling** | Strong motion, FLF, long clips | `api.klingai.com` · [kling.ai](https://kling.ai) | `cinema_router` → `kling` (`KLING_API_KEY`) — mid/native-audio **gated** until `verified_live` |
| **Luma Ray** | I2V + refs | `api.lumalabs.ai` · [lumalabs.ai](https://lumalabs.ai) | `cinema_router` → `luma` |
| **Google Veo** | I2V + native audio | Generative Language API | `cinema_router` → `veo` |
| **fal.ai** | Wan / Kling / multi-model queue | `queue.fal.run` · [fal.ai](https://fal.ai) | `cinema_router` → `fal` (`FAL_KEY`) — best **paid previs** when local Comfy down |
| **ComfyUI + Wan/LTX/CogVideoX** | Local open I2V | `127.0.0.1:8188` · [comfy.org](https://docs.comfy.org) | `comfyui_adapter` ($0 loopback) |
| **Blender EEVEE/Cycles** | Locked camera, layer passes, PBR | local | `blender_silicon_*` — **structure authority** |
| **Remotion** | Replace-wrap, grade, VO, QA | local | `SiliconInside3D` + `build_deck` |
| **Ollama** | Local LLM director | `127.0.0.1:11434` | `idea_engine --mode ollama`, `skeleton_cinema_director` |
| **DeepSeek / DUP_LLM** | Cloud art-direct | `api.deepseek.com/v1` | `silicon_art_direct`, `skeleton_cinema_director --llm deepseek` |
| **Cursor / MCP** | Agent orchestration | Presenter MCP 41 tools | `generate_ideas`, cinema oneshot, this director CLI |

### Runway / Kling principles we copy offline

1. **First frame = quality** (Blender beauty plate).  
2. **Prompt = motion only** (camera + subject action).  
3. **One primary camera move** per shot.  
4. **Motion Brush / region reveal** = our point-mask wrap (not full-frame morph).  
5. **Low intensity** for professional look.

## Presenter pipeline (authoritative)

```text
free_skeleton_cinema.py          ← primary FREE orchestrator ($0)
  ├─ L0→L4 beauty + depth/normal/edge   (Blender; skip if on disk)
  ├─ control_depth_16fps.mp4            (Remotion ffmpeg)
  ├─ Ollama / DeepSeek art-direct       → work/skeleton_cinema_plan.json
  ├─ --apply-deck                       → Remotion grade/dolly/VO
  ├─ comfy_vace_handoff.json + stub     → workflows/comfy_wan_vace_control_stub.json
  ├─ Remotion replace-wrap master       → out/dup-presenter-silicon-inside.mp4
  └─ optional later: local Wan VACE OR cinema_router --gen fal (paid)
```

### Structure lock (why we beat pure text-to-video)

Top AI renderers (Mickmumpitz AI Renderer 2.0, blender-wan-6gb, Comfy Wan VACE) keep **Blender depth** as the motion/geometry authority and only ask the model for materials/light. Presenter mirrors that: exact View-Z depth + L4 start frame + LLM motion prompt.

## Where to get what (direct)

| Need | Source | License / cost |
|------|--------|----------------|
| PBR textures | [ambientCG](https://ambientcg.com), [Poly Haven](https://polyhaven.com) | CC0 |
| HDRI | Poly Haven `studio_small_09` | CC0 |
| Open video weights | Wan / CogVideoX via ComfyUI | Apache / open |
| Paid I2V queue | fal Wan 2.x / Kling on fal | `FAL_KEY` |
| Local director LLM | `ollama pull qwen2.5:14b` (+ optional `qwen2.5vl` vision) | free local |
| Cloud director LLM | DeepSeek chat | `DEEPSEEK_API_KEY` / `DUP_LLM_*` |

## Honesty gates

- No silent synthetic cinema if provider/key/Comfy missing.  
- `verified_live=false` vendor packs → capability advertised but **not** claimed green.  
- `--offline-only` deck render refuses cloud TTS/cinema.  
- Skeleton wrap Remotion path stays free forever; cloud I2V is **opt-in** (`--gen`).

## Commands

### A) Free path (primary — no fal balance)

```powershell
# One shot: control MP4 + Ollama plan + deck patch + Remotion offline master
python scripts/free_skeleton_cinema.py --skip-blender --llm ollama

# Later: local ComfyUI + Wan VACE 1.3B ($0 GPU) using work/comfy_vace_handoff.json
# Probe honesty: python scripts/comfy_vace_probe.py → work/comfy_vace_status.json (verified_live=false until real CUDA MP4)
# Weights: https://huggingface.co/Comfy-Org/Wan-2.1
# Template: Wan2.1 VACE Control Video
# Stub API graph: workflows/comfy_wan_vace_control_stub.json
```

### B) Paid cloud I2V (optional)

```powershell
python scripts/egress_approve.py --host queue.fal.run
python scripts/skeleton_cinema_director.py --from-plan --gen fal --tier previs
```

### C) Manual pieces

```powershell
blender --background --python scripts/blender_silicon_control_passes.py
python scripts/skeleton_cinema_director.py --llm ollama --apply-deck --handoff-comfy
python scripts/build_deck.py decks/dup-presenter-silicon-inside.json --offline-only --render --overwrite
```

**Stock neon look (iStock/Magnific style) — free layers, no Wan:**
```powershell
python scripts/bake_neon_glow_overlays.py
# deck.silicon: neon_mode=dual | cyan | magenta, glow_strength=0.8, cinema_grade=neon_cyan
python scripts/build_deck.py decks/dup-presenter-silicon-inside.json --offline-only --render --overwrite
```
Overlays = Blender `edge.png` → emissive cyan/magenta traces + glass stack + data nodes (`screen` blend in Remotion).

**Honest ceiling without paid APIs:** Remotion + Blender beauty/control + neon overlays already covers the stock “glowing PCB” look. “Kling-like” free *motion* still needs **NVIDIA Comfy + Wan VACE**. Intel-only / CPU Comfy is not practical.

**This workstation:**
- ffmpeg: winget `Gyan.FFmpeg` (PATH) — keep
- ComfyUI/Wan weights: **removed** (no NVIDIA). Reinstall only on a CUDA GPU machine.
- Probe / handoff scripts remain for when GPU Comfy exists elsewhere.

## Cinema-clip path (skeleton + chips, 2026-12-04)

If Blender L0–L4 already exist and **operator-approved** Imagine plates were baked to `public/cinema/silicon_skeleton/*_16x9.mp4`:

```powershell
python scripts/build_deck.py decks/dup-silicon-skeleton-cinema.json --offline-only --render --overwrite --hq
```

**Do not** call Grok Imagine / `GenerateVideo` to refill those plates unless the operator explicitly asks (see `.cursor/rules/no-grok-imagine-unless-asked.mdc`). Missing plates → refuse / ask; do not silently Ken Burns cards.

Outer-orbit cinema sibling: `decks/dup-labs-nine-lenses.json` + `public/cinema/nine_lenses/` (same offline assemble rule). Full A→Z: `docs/CINEMA_AZ_PIPELINE.md`.

## Cursor / agent role

Use MCP `generate_ideas` (ollama|deepseek) for decks; use this director for **skeleton→motion prompts + optional I2V**. Cursor does not replace Blender structure — it orchestrates LLM + router + Remotion.
