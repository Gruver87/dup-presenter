# Nexus plate pipeline — Depth ControlNet + IP-Adapter (main free path)

Not PASS / not soak. ZeroGPU Spaces are **not** the primary path.

## Goal

**Primary (max local, no GPU):** Blender Cycles beauty from the real open GLB → motion via
ffmpeg. Comfy Depth+IP is archived as an experiment (winner was pilot #2; did not beat GLB fidelity).

Legacy secondary: depth + IP-Adapter style transfer — only if Beauty is unavailable.

## Layout on this machine

| Piece | Path |
|-------|------|
| ComfyUI | `D:\DUP_Projects\ComfyUI` |
| Presenter | `D:\DUP_Projects\dup-presenter` |
| Depth export | `python scripts/blender_depth_export.py` |
| Bridge | `python scripts/comfyui_bridge.py` (img2img ± ControlNet when nodes present) |

## 1. Depth from GLB

```powershell
cd D:\DUP_Projects\dup-presenter
python scripts/blender_depth_export.py `
  --glb public/models3d/dup-github-constellation-open.glb `
  --out public/uploads/nexus_depth.png `
  --res-x 1024 --res-y 1024
```

## 2. Start ComfyUI (loopback)

```powershell
cd D:\DUP_Projects\ComfyUI
.\.venv\Scripts\python.exe main.py --cpu --listen 127.0.0.1 --port 8188
```

## 3. Weights (download once)

Into ComfyUI folders (approx sizes):

| File | Folder | ~GB |
|------|--------|-----|
| `sd_xl_base_1.0.safetensors` **or** SD1.5 for lighter CPU | `models/checkpoints/` | 7 / 4 |
| Depth ControlNet SDXL or `control_v11f1p_sd15_depth.pth` | `models/controlnet/` | 2.5 / 1.4 |
| IP-Adapter SDXL / SD15 + CLIP vision | `models/ipadapter/`, `models/clip_vision/` | ~3 |

Helper (from Presenter, after `huggingface_hub` available in Comfy venv):

```powershell
D:\DUP_Projects\ComfyUI\.venv\Scripts\huggingface-cli.exe download `
  lllyasviel/ControlNet-v1-1 control_v11f1p_sd15_depth.pth `
  --local-dir D:\DUP_Projects\ComfyUI\models\controlnet
```

## 4. Pilot criteria (one frame)

```powershell
cd D:\DUP_Projects\dup-presenter
# Winner defaults (= pilot #2 knobs). Does NOT overwrite art_nexus_cn.png.
python scripts\nexus_comfy_pilot.py --dry-run
python scripts\nexus_comfy_pilot.py --out public\uploads\art_nexus_cn_v5.png --seed 120 --prefix nexus_cn_v5
# Mild depth variant:
python scripts\nexus_comfy_pilot.py --depth-mode mild --cn 0.90 --out public\uploads\art_nexus_cn_vN.png
```

A/B contact strips:
- `out/nexus_cn_pilots_contact.png` (#1–#4; **#2 WIN**)
- `out/nexus_cn_seeds_contact.png` (#2 vs s120/s140/s160) — seed batch same knobs; **no promote**

- Overlay depth vs output: cage silhouette readable  
- Purple ring / cyan core not lost vs hero style  
- Log wall-clock + peak RAM  
- **No PASS / soak language**

### Pilot #1 log (2026-12-14, CPU `--cpu`)

| Field | Value |
|-------|--------|
| Stack | SD1.5 + `control_v11f1p_sd15_depth` + IP-Adapter SD15 |
| Size / steps | 768² / 22 euler / seed 87 |
| CN strength | 0.75 (0–0.85) · IP weight 0.65 |
| Wall-clock | **00:16:18** (Comfy `Prompt executed`) · ~45 s/step |
| Host RAM | ~32 GB total (measured after run; peak not instrumented) |
| Output | `public/uploads/art_nexus_cn_pilot.png` → also `art_nexus_cn.png` |
| Comfy raw | `D:\DUP_Projects\ComfyUI\output\nexus_cn_pilot_00001_.png` |
| Notes | Client timeout was 900s mid-VAE — raise to **1800s**. Style (chrome/neon) landed; full GLB cage/cubes from depth only partially. |

### Pilot #2 log (same day, CPU) — **deck winner**

| Field | Value |
|-------|--------|
| Changes | Square hero crop (`art_nexus_hero_square.png`); CN **0.92**/0–1.0; IP **0.42**; seed 91; cfg 6.5 |
| Wall-clock | **1027.3 s** (~17.1 min) client OK (timeout 1800s) |
| Output | `public/uploads/art_nexus_cn_v2.png` → `art_nexus_cn.png` for deck `r1cn` |
| Read | Cage/rings/side orbs clearer vs #1; GLB cubes still soft; not PASS |

### Pilot #3 log (same day, CPU) — rejected for deck

| Field | Value |
|-------|--------|
| Changes | `nexus_depth_enhanced.png` (percentile + unsharp); CN **0.95**; IP **0.38**; seed 103 |
| Wall-clock | **1025.6 s** (~17.1 min) |
| Output | `public/uploads/art_nexus_cn_v3.png` (kept on disk) |
| Read | More “liquid chrome” / less GLB cage than #2 — enhance over-sharpened depth toward edge map. **Deck stays on #2.** |

### Pilot #4 log (same day, CPU) — rejected for deck

| Field | Value |
|-------|--------|
| Changes | `nexus_depth_mild.png` (percentile 5–95, **no unsharp**); CN **0.90**; IP **0.42**; seed 111 |
| Wall-clock | **1036.4 s** (~17.3 min) |
| Output | `public/uploads/art_nexus_cn_v4.png` (kept on disk) |
| Read | More orbital/atom look; golden cage + side pods weaker than #2. **Deck stays on #2.** |

## 5. Wire into deck (Beauty primary)

| Slide | Asset |
|-------|--------|
| `r1cn` | `uploads/art_nexus_beauty.png` (Cycles **256** / 1920×1080 — free ceiling) |
| `r1cn_kb` | `uploads/clip_nexus_beauty_kb.mp4` |
| `r1cn_px` | `uploads/clip_nexus_beauty_parallax.mp4` |

```powershell
python scripts\blender_crystal_render.py `
  --glb public\models3d\dup-github-constellation-open.glb `
  --out public\uploads\art_nexus_beauty.png --res-x 1920 --res-y 1080 --samples 256
```

Final free-tool matrix: `docs/deliberation/nexus_free_ceiling_final_2026-12-14.md` — **do not re-loop** Comfy/Pollinations for this Nexus.

## 6. Local motion (after static lock)

Honest fallback — not AI I2V:

```powershell
# Ken Burns: public/uploads/clip_nexus_cn_kb.mp4 → deck r1cn_kb
# 2.5D parallax:
python scripts\nexus_depth_parallax.py
# → public/uploads/clip_nexus_cn_parallax.mp4 → deck r1cn_px
```

- `zoompan` = Ken Burns only  
- `displace` + Blender depth = 2.5D parallax  
Do **not** claim gear animation or diffusion I2V.

## 7. Offline draft render (verify plates in timeline)

```powershell
cd D:\DUP_Projects\dup-presenter
python scripts\build_deck.py --render --draft --offline-only decks\dup-github-constellation-reveal.json
```

### Draft log 2026-12-14 (post CN / KB / parallax slides)

| Field | Value |
|-------|--------|
| Out | `out/dup-github-constellation-reveal_draft.mp4` (21.48 MB, 0.5×) |
| Wall | ~480 s end-to-end (Remotion ~420 s) |
| QA | **PASS** · 960×540 · 108.4 s · LUFS≈−16.4 · TP≈−1.37 |
| New TTS | `r1cn`, `r1cn_kb`, `r1cn_px` (Silero eugene, offline) |
| Claim | Draft only — not master, not soak, not PASS for release |

Mid-slide stills (from draft): `out/dup-github-constellation-reveal_cn_stills/{r1cn,r1cn_kb,r1cn_px}.png` — badges/captions OK on visual check.

Unit: `python -m unittest tests.test_nexus_depth_parallax -v`

## Reject

ZeroGPU as primary; I2V before static lock; inventing Imagine parity.
