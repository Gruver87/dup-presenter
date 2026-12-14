# Nexus ComfyUI pilot #1 — 2026-12-14

Not PASS. Not soak. Local CPU only.

## Command path

1. ComfyUI: `D:\DUP_Projects\ComfyUI\.venv\Scripts\python.exe main.py --cpu --listen 127.0.0.1 --port 8188`
2. Presenter: `python scripts/nexus_comfy_pilot.py`

## Result

| | |
|--|--|
| Wall-clock | 00:16:18 (`Prompt executed`) |
| Steps | 22 × ~45 s on CPU |
| Files | `public/uploads/art_nexus_cn_pilot.png`, `art_nexus_cn.png` |
| Deck | `r1cn` in `dup-github-constellation-reveal.json` |

## Honest read (#1)

- Neon/chrome look from IP + prompt is visible.
- Depth silhouette is softer than the Blender GLB depth (cage simplified; cubes/rings under-expressed).

## Pilot #2

| | |
|--|--|
| Knobs | square hero 1024; CN 0.92 end=1.0; IP 0.42; seed 91; cfg 6.5 |
| Wall | **1027.3 s** (~17.1 min), client exit 0 |
| Files | `art_nexus_cn_v2.png` → `art_nexus_cn.png` |

Read: cage/rings/side pods clearer than #1; cubes still soft.

## Pilot #3 (rejected for deck)

| | |
|--|--|
| Knobs | enhanced depth (stretch+unsharp); CN 0.95; IP 0.38; seed 103 |
| Wall | **1025.6 s**, exit 0 |
| Files | `art_nexus_cn_v3.png` |

Read: style-heavy liquid chrome; silhouette worse than #2. Deck `art_nexus_cn.png` restored from **v2**.

## Local Ken Burns (post-static)

| | |
|--|--|
| Src | `art_nexus_cn.png` (#2) |
| Out | `public/uploads/clip_nexus_cn_kb.mp4` — 5.0 s · 1920×1080 · h264 crf18 |
| Deck | `r1cn_kb` |
| Claim | ffmpeg zoompan only — not diffusion I2V |

## 2.5D parallax

| | |
|--|--|
| Script | `scripts/nexus_depth_parallax.py` |
| Out | `public/uploads/clip_nexus_cn_parallax.mp4` (5 s · 1080p) |
| Deck | `r1cn_px` |
| Claim | ffmpeg `displace` from Blender depth — not I2V |

## Offline draft render

| | |
|--|--|
| Cmd | `python scripts/build_deck.py --render --draft --offline-only decks/dup-github-constellation-reveal.json` |
| Out | `out/dup-github-constellation-reveal_draft.mp4` |
| QA | PASS (draft gates) · 108.4 s · 960×540 |
| Note | Master untouched; not soak |

## Storyboard (2026-12-14)

| | |
|--|--|
| Build | `python scripts/storyboard_gate.py build dup-github-constellation-reveal` → 11 frames |
| Status | `storyboard_ready=true`, **`approved=false`**, `can_master=false` |
| Reason | раскадровка не одобрена |

## Pilot #4 (rejected for deck)

| | |
|--|--|
| Knobs | mild depth 5–95 stretch, no unsharp; CN 0.90; IP 0.42; seed 111 |
| Wall | **1036.4 s**, exit 0 |
| Files | `art_nexus_cn_v4.png` |

Read: orbital/atom aesthetic; cage/side pods weaker than #2. Winner unchanged.

## Tooling

- `nexus_comfy_pilot.py` CLI: `--cn/--ip/--seed/--depth-mode raw|mild/--out/--dry-run` (defaults = #2).
- Relative `--out` paths resolved under repo root (fix after s120 relative_to crash).
- Contact: `out/nexus_cn_pilots_contact.png`, `out/nexus_cn_seeds_contact.png`
- CUDA on this host: **false** (cpu-only) — no local diffusion I2V here.

## Seed batch (option 2) — same knobs as #2

| Seed | File | Wall | Read |
|------|------|------|------|
| 120 | `art_nexus_cn_s120.png` | ~17 min (client relative_to bug after write; file OK) | rings/orb; cage weaker than #2 |
| 140 | `art_nexus_cn_s140.png` | 1038.6 s | side pods ok; still softer cage than #2 |
| 160 | `art_nexus_cn_s160.png` | 1035.9 s | atom + planet; worst for GLB lock |

**Winner unchanged: #2.** No deck promote.

Next (only when asked): `storyboard_gate.py approve` → master; cloud I2V opt-in.
