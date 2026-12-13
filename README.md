<p align="center">
  <a href="https://github.com/Gruver87">
    <img src="https://raw.githubusercontent.com/Gruver87/Gruver87/main/assets/card-dup-presenter.png" alt="dup-presenter — Interactive 3D & Cinema Production Studio" width="880" />
  </a>
</p>

[Demo video](https://github.com/user-attachments/assets/d678db30-d5b6-45d5-a610-3ee616c30b0b)


# DUP Presenter

mcp-name: io.github.Gruver87/dup-presenter

[![CI](https://github.com/Gruver87/dup-presenter/actions/workflows/ci.yml/badge.svg)](https://github.com/Gruver87/dup-presenter/actions/workflows/ci.yml)
[![Release](https://img.shields.io/github/v/release/Gruver87/dup-presenter)](https://github.com/Gruver87/dup-presenter/releases/latest)
[![License: MIT](https://img.shields.io/badge/License-MIT-blue.svg)](LICENSE)
[![Python 3.12+](https://img.shields.io/badge/Python-3.12%2B-3776ab.svg)](https://www.python.org/)
[![Node 22](https://img.shields.io/badge/Node-22-339933.svg)](package.json)
[![DUP Presenter MCP server – quality and maintenance score on Glama](https://glama.ai/mcp/servers/Gruver87/dup-presenter/badges/score.svg)](https://glama.ai/mcp/servers/Gruver87/dup-presenter)
[![DUP Presenter MCP server – card on Glama](https://glama.ai/mcp/servers/Gruver87/dup-presenter/badges/card.svg)](https://glama.ai/mcp/servers/Gruver87/dup-presenter)
[![DUP Presenter MCP on mcprush](https://mcprush.com/badge/dup-presenter-mcp/score.svg)](https://mcprush.com/to/dup-presenter-mcp?ref=badge)
[![DUP Presenter — listed on Serverdex](https://serverdex.io/brand/badge.svg)](https://serverdex.io/server/io-github-gruver87-dup-presenter?utm_source=badge)

**Declarative 3D Product Presentation Engine** by **DUP Labs** (JSON/Markdown deck → neural TTS + STFT de-esser + dynamic music ducking + word-level karaoke captions → Remotion 4 3D slides & cosmic themes → broadcast `−16 LUFS` 1080p/9:16 MP4 + fail-closed Media QA Gate + Publish Pack).

It builds reproducible product 3D presentations (16:9 and 9:16) with live code, real screenshots, UI recordings, holographic 3D architecture, KPI metrics, and fact checks against the repository source — **without manual video editing**.

**English** · [Русский](README.ru.md)

### First 10 minutes

New here? → **[docs/GETTING_STARTED.md](docs/GETTING_STARTED.md)** · [`first_run.ps1`](scripts/first_run.ps1) · Docker: `ghcr.io/gruver87/dup-presenter` / [`docker_console.ps1`](scripts/docker_console.ps1) → http://127.0.0.1:8787 · [docs hub](docs/README.md)

```powershell
.\scripts\first_run.ps1
python scripts/console_server.py --open
python scripts/build_deck.py decks/studio-universal-demo-v2.json --render
# → out/studio-universal-demo-v2.mp4
```

---

## Demo videos (GitHub Releases)

MP4 files are not committed to git (100 MB limit). Ready renders with subtitles `.srt/.vtt`, chapters, and Media QA Gate reports are published in **GitHub Releases**:

### 1. DUP Labs Universe — Director's Cut (RU & EN, 1080p)

The whole DUP Labs ecosystem as a cinema-style film, rendered end-to-end by DUP Presenter. Each language version has its own release with MP4, subtitles `.srt/.vtt` and chapters.

| Russian version | English version |
|---|---|
| [![DUP Labs Universe RU](docs/media/dup-labs-universe-ru-thumb.jpg)](https://github.com/Gruver87/dup-presenter/releases/tag/media-dup-labs-universe-director-cut) | [![DUP Labs Universe EN](docs/media/dup-labs-universe-en-thumb.jpg)](https://github.com/Gruver87/dup-presenter/releases/tag/media-dup-labs-universe-director-cut-en) |

- Releases: [**`media-dup-labs-universe-director-cut`**](https://github.com/Gruver87/dup-presenter/releases/tag/media-dup-labs-universe-director-cut) (RU) and [**`media-dup-labs-universe-director-cut-en`**](https://github.com/Gruver87/dup-presenter/releases/tag/media-dup-labs-universe-director-cut-en) (EN).
- This is a marketing showcase of the DUP Labs projects. Its statements are not a substitute for the evidence packs in the linked repositories.

### 2. DUP Protocol Cosmos (`quantum_ledger` · RU & EN)

| Russian version (`229.4 s`, `−16.0 LUFS`, Edge Neural `dmitry`) | English version (`245.5 s`, `−16.06 LUFS`, Kokoro `am_michael`) |
|---|---|
| [![DUP Protocol Cosmos RU](docs/media/dup-protocol-cosmos-ru-thumb.jpg)](https://github.com/Gruver87/dup-presenter/releases/tag/media-dup-protocol-cosmos) | [![DUP Protocol Cosmos EN](docs/media/dup-protocol-cosmos-en-thumb.jpg)](https://github.com/Gruver87/dup-presenter/releases/tag/media-dup-protocol-cosmos) |

- Decks: [`decks/dup-protocol-cosmos.json`](decks/dup-protocol-cosmos.json) (RU) and [`decks/dup-protocol-cosmos-en.json`](decks/dup-protocol-cosmos-en.json) (EN), theme `quantum_ledger`, 10 scenes, flagship slides `protocol_cosmos`, `ledger_layers`, `tx_journey`, `mesh_network`.
- Release with MP4, `.srt/.vtt`, `_chapters.txt` and `_qa.json`: [**`media-dup-protocol-cosmos`**](https://github.com/Gruver87/dup-presenter/releases/tag/media-dup-protocol-cosmos).

### 3. DUP Market Radar Showcase v2 (`142 s`, `−16 LUFS`, Media QA `hard_fails=0`)

[![Watch the demo: DUP Market Radar](docs/media/radar-showcase-v2-thumb.jpg)](https://github.com/Gruver87/dup-presenter/releases/download/media-radar-showcase-v2/radar-showcase-v2.mp4)

- Deck: [`decks/radar-showcase-v2.json`](decks/radar-showcase-v2.json) · Release: [**`media-radar-showcase-v2`**](https://github.com/Gruver87/dup-presenter/releases/tag/media-radar-showcase-v2).
- Sample deck about the **DUP Market Radar** product (separate repository [`Gruver87/dup-market-radar`](https://github.com/Gruver87/dup-market-radar)), rendered by DUP Presenter.

### 4. DUP ProofPack cinema (EN & RU, 1080p)

Fail-closed content-seal pitch with living emblem plates (Grok Imagine HD orbits + Remotion). Media QA `hard_fails=0`. Trailer ≠ PASS / ≠ authentic / ≠ soak.

| Russian (`77.8 s`, `−16 LUFS`) | English (`100.8 s`, `−16.1 LUFS`) |
|---|---|
| [![ProofPack cinema RU](docs/media/dup-proofpack-cinema-ru-thumb.jpg)](https://github.com/Gruver87/dup-presenter/releases/tag/media-dup-proofpack-cinema) | [![ProofPack cinema EN](docs/media/dup-proofpack-cinema-en-thumb.jpg)](https://github.com/Gruver87/dup-presenter/releases/tag/media-dup-proofpack-cinema) |

- Decks: [`decks/dup-proofpack-cinema-ru.json`](decks/dup-proofpack-cinema-ru.json) · [`decks/dup-proofpack-cinema-en.json`](decks/dup-proofpack-cinema-en.json)
- Release: [**`media-dup-proofpack-cinema`**](https://github.com/Gruver87/dup-presenter/releases/tag/media-dup-proofpack-cinema)
- Product repo: [`Gruver87/dup-proofpack`](https://github.com/Gruver87/dup-proofpack)

### 4b. DUP ProofPack IMAX trailer (EN, 1080p)

Longer Hole-Map trailer (`152.5 s`, `−16.1 LUFS`, Media QA `hard_fails=0`). EN only in this media tag; RU deck is in-repo, MP4 not shipped yet. Trailer ≠ PASS / ≠ authentic / ≠ soak.

[![ProofPack IMAX EN](docs/media/dup-proofpack-imax-en-thumb.jpg)](https://github.com/Gruver87/dup-presenter/releases/tag/media-dup-proofpack-imax)

- Decks: [`decks/dup-proofpack-imax-en.json`](decks/dup-proofpack-imax-en.json) · [`decks/dup-proofpack-imax-ru.json`](decks/dup-proofpack-imax-ru.json)
- Brief: [`docs/guides/factory_briefs/proofpack-imax.md`](docs/guides/factory_briefs/proofpack-imax.md)
- Release: [**`media-dup-proofpack-imax`**](https://github.com/Gruver87/dup-presenter/releases/tag/media-dup-proofpack-imax)

### 4c. DUP BlackBox cinema (EN, 1080p)

Local MCP flight-recorder pitch (hash-chain · hole map · seal). Own Grok HD plates `dup_11_*` + product card/emblem + Tripo GLB. Media QA `hard_fails=0`. Seal ≠ PASS / ≠ soak / ≠ authentic.

[![BlackBox cinema EN](docs/media/dup-blackbox-cinema-en-thumb.jpg)](https://github.com/Gruver87/dup-presenter/releases/tag/media-dup-blackbox-cinema)

English (`95.3 s`, broadcast loudnorm ≈ `−16 LUFS`). EN only in this media tag; RU deck is in-repo, MP4 not shipped yet. Trailer ≠ PASS.

- Decks: [`decks/dup-blackbox-cinema-en.json`](decks/dup-blackbox-cinema-en.json) · [`decks/dup-blackbox-cinema-ru.json`](decks/dup-blackbox-cinema-ru.json)
- Brief: [`docs/guides/factory_briefs/blackbox.md`](docs/guides/factory_briefs/blackbox.md)
- Release: [**`media-dup-blackbox-cinema`**](https://github.com/Gruver87/dup-presenter/releases/tag/media-dup-blackbox-cinema)
- Product repo: [`Gruver87/dup-blackbox`](https://github.com/Gruver87/dup-blackbox)

### 5. DUP Agent Roomba cinema (EN & RU, 1080p)

Local AI-junk cleaner pitch (discover → dry-run → Recycle Bin). Media QA `hard_fails=0`. Cleaning ≠ readiness grade.

| Russian (`79.8 s`, `−16 LUFS`) | English (`105.8 s`, `−16.2 LUFS`) |
|---|---|
| [![Roomba cinema RU](docs/media/dup-agent-roomba-cinema-ru-thumb.jpg)](https://github.com/Gruver87/dup-presenter/releases/tag/media-dup-agent-roomba-cinema) | [![Roomba cinema EN](docs/media/dup-agent-roomba-cinema-en-thumb.jpg)](https://github.com/Gruver87/dup-presenter/releases/tag/media-dup-agent-roomba-cinema) |

- Decks: [`decks/dup-agent-roomba-cinema-ru.json`](decks/dup-agent-roomba-cinema-ru.json) · [`decks/dup-agent-roomba-cinema-en.json`](decks/dup-agent-roomba-cinema-en.json)
- Release: [**`media-dup-agent-roomba-cinema`**](https://github.com/Gruver87/dup-presenter/releases/tag/media-dup-agent-roomba-cinema)
- Product repo: [`Gruver87/dup-agent-roomba`](https://github.com/Gruver87/dup-agent-roomba)

### 6. SaaS / light corporate corridor (`corporate_blue`)

- Decks (no crypto/cosmos claims):
  - [`decks/saas-product-demo.json`](decks/saas-product-demo.json) — product walkthrough
  - [`decks/saas-feature-launch.json`](decks/saas-feature-launch.json) — feature announce
  - [`decks/saas-changelog.json`](decks/saas-changelog.json) — weekly notes film
  - [`decks/saas-tutorial.json`](decks/saas-tutorial.json) — operator how-to
- Director preset `saas_product` (16:9) · brand kit `saas-clean` · vertical creator path: preset `creator_clean` (9:16, `minimal_light`).
- Investor light path remains `tech_pitch` / brand kit `investor-clean` (`minimal_light`).

---

## Pipeline architecture

```text
decks/<slug>.json  (or examples/*.md -> scripts/md_deck.py)
   │
   ▼  python scripts/build_deck.py decks/<slug>.json --render
1. Fail-closed schema validation + deck_doctor + optional Claim Audit (--audit-repo)
2. Voiceover RU (Edge TTS dmitry + offline Silero v5 eugene) / EN (Kokoro-82M v1.0 am_michael)
   + STFT de-esser + speech detector for dynamic music ducking
   + word-level caption timings (Edge WordBoundary for RU / local faster-whisper ASR for EN)
   + procedural SFX (transition whoosh + UI pop)
3. Render in Remotion 4 (TransitionSeries fade/slide/wipe/whip-pan/light-leak/zoom-blur/flash-cut/glitch-cut + 12 themes + 30 slide templates, including `before_after`, `cinema_stage`, `universe_inside_3d`, `brain_graph_3d`, `silicon_inside_3d`, and 2 specialized radar 3D templates)
4. Audio mastering to -16.0 LUFS / -1.5 dBTP (two-pass ffmpeg loudnorm, 48 kHz AAC 320 kbps)
5. Media QA Gate (ffprobe + LUFS + True Peak + dead-air check) -> out/<slug>_qa.json
6. Publish Pack: out/<slug>.srt/.vtt, _chapters.txt, _post_copy.md, _metadata.json, _thumb.png
```

Detailed diagram and module map: [**`docs/ARCHITECTURE.md`**](docs/ARCHITECTURE.md) · Full deck schema: [**`docs/DECK_SCHEMA.md`**](docs/DECK_SCHEMA.md).

### 3D Cinema Stage hosts (avatar story — Phase 1)

Shipped path for on-screen “hosts”: stylized multi-actor **`cinema_stage`** (Nova + Atlas starters, morph lip-sync, local TTS) — **not** HeyGen/Synthesia photoreal talking-heads. Guide: [**`docs/CINEMA_STAGE_HOSTS.md`**](docs/CINEMA_STAGE_HOSTS.md) · demo deck `decks/cinema-stage-demo.json`.

---

## Two-Stage Workflow: Max Out Free Resources → Upgrade on Top

DUP Presenter is built so you do not burn paid API tokens on trial-and-error drafts — paid credits go strictly into upgrading an already approved cut:

1. **Stage 1 — Extract 100% from Free & Local Tools ($0\*):**
   - Build and direct the entire video end-to-end on free/local tools: local Ollama or Markdown scripts, free neural voices (Edge TTS online, or fully offline Silero / Kokoro), Wikimedia / NASA / Openverse media, built-in 3D templates & `cinema_stage` preview in Three.js, word-level captions, and `−16 LUFS` mastering.
   - At this point, the deck structure, theme colors, layout rules, and camera cuts are deterministically locked in code.
2. **Stage 2 — Targeted High-End Upgrade on Top (Single Pass):**
   - Once the cut is approved, layer upgrades directly onto the locked foundation in a single pass: swap in premium voices (ElevenLabs, OpenAI), add AI-generated 3D assets (Tripo3D / Fal.ai), render photorealistic `cinema_stage` scenes via headless Blender Cycles/EEVEE (`export_blender_stage`), or export the `.otio` timeline to DaVinci Resolve / Premiere Pro.
   - Deck structure, theme colors, and layout rules stay intact from the first frame to the last (when swapping narration voices, slide durations and word captions automatically re-sync to the new voice without manual re-editing).

*Free for individuals and teams of up to 3 under Remotion's license terms (see Licenses below); Silero/Kokoro run fully offline, Edge TTS uses Microsoft's online endpoint.*

---

## 30 slide templates (`type`)

Core templates:

| Template | Description |
|----------|-------------|
| `hero_3d` | Title slide with a gradient, colored badges and a rotating 3D cube (`backfaceVisibility: hidden`) |
| `protocol_cosmos` | Central rotating crypto reactor, 6 concave 3D stations with fiber-optic beams and a red `fail-closed` shield |
| `ledger_layers` | 3D stack of architecture layers (3–6 layers) with step-by-step focus and a localized `GUARANTEE:` / `ГАРАНТИЯ:` badge |
| `tx_journey` | Transaction lifecycle: Merkle tree collapse, `prev_hash` block linking and a `SEALED ✓` stamp |
| `mesh_network` | 3D topology of 3–4 network nodes with block propagation pulses, consistency probes and recovery cards |
| `versus_split` | **A vs B** comparison (two concave 3D columns, a pulsing `VS` center and a `VERDICT` badge) |
| `chart_story` | Animated charts (`bar`, `line`, `donut`) with spring-animated value growth and labels |
| `stat_burst` | Dynamic hook slide for the first 3–5 seconds (a giant floating number/thesis + energy ring) |
| `broll_cinematic` | Full-screen cinematic slide with Ken Burns, vignetting and thesis cards |
| `cinema_clip` | Full-screen video with no frames or diagrams: `cinema.src` (MP4 under `public/`, duration read via `ffprobe`, looped to the voiceover) or a stock background from `background_query`. If the file is missing, the build fails (fail-closed) |
| `code_split` | Split screen: thesis on the left, a 3D window with real code on the right, animated line by line |
| `screen_split` | Split screen with real screenshots and a virtual camera with auto-zoom (`focus: {x, y, zoom}`) |
| `ui_recording` | Live recording of a UI scenario via Playwright (`scripts/record_ui.py`) with duration auto-fitted through `ffprobe` |
| `arch_flow` | 3D architecture pipeline with animated packet flows |
| `kpi` | Key metrics (1–4 cards; in `quantum_ledger` — concave shelves and floating numbers) |
| `timeline` | Step-by-step pipeline / roadmap (2–6 steps) |
| `terminal` | Animated terminal output |
| `quote` | Quote in a 3D card (`title`, up to 220 characters) with attribution in `subtitle` |
| `outro_3d` | Closing slide with a repository link, badges, a tagline and a 3D cube |
| `model_3d` | Full-screen turntable of a local `.glb` model (`model3d.model`, under `public/`); rotation is deterministic per frame and a load failure fails the render |
| `brain_graph_3d` | Neural graph / knowledge constellation (Three.js, deterministic layout) |
| `silicon_inside_3d` | Silicon die / fab interior flythrough (Three.js + Remotion-deterministic dust) |

Two additional domain-specific 3D templates (`radar_arena`, `radar_heart_3d`), 3 showcase templates (`bento_grid`, `device_showcase`, `animated_chart`), 1 split-screen comparison template (`before_after` — animated wipe divider over paired images or metric cards), 1 full 3D multi-actor cinema studio template (`cinema_stage` — 1–3 `.glb` actors, multi-voice dialogue turns, deterministic `AnimationMixer.setTime`, 30 fps RU/EN ARKit/VRM viseme lip-sync & emotions, 3-point lighting, HDRI world lighting, camera cuts, and optional headless Blender Cycles/EEVEE export via `export_blender_stage`), and the flagship full-screen 3D flythrough template `universe_inside_3d` (FPV-style 360° orbit / spatial constellation with synced Bullet Time for 3D + music, real CC0/NASA textures, Tripo card-emblem GLBs, and Blender Cycles photoreal path via `blender_universe_scene.py` + `blender_fpv_scene.py`) are also supported in `ALLOWED_TYPES` (30 total).

Any slide can also set `lower_third: { name, role?, badge?, accent?, start_sec?, duration_sec? }` for a broadcast speaker chyron, `transition` (`fade` / `slide` / `wipe` / `none` / `whip-pan` / `light-leak` / `zoom-blur` / `flash-cut` / `glitch-cut` with auto-paired SFX), `voice_audio` + `voice_words` (live recorded speech track from `scripts/voice_to_deck.py`, bypassing TTS), and `target_duration_sec` (isochronous auto-dubbing within `0.92x–1.12x` via `scripts/translate_deck.py`).

Any slide can set `audio_viz: "bars"` for a 32-bar spectrum driven by its own narration. Voices can also be optional adapters, `openai:<voice>` or `elevenlabs:<voice_id>` (cloud, env key, per-host egress approval, refused under `--offline-only`), or `qwen3:<name>` (local GPU and local weights; implemented, but verified only against a mocked model, not on real GPU hardware), or `local:<voice>` (any loopback OpenAI-compatible `/v1/audio/speech` server, no key, no egress, allowed under `--offline-only`). Loudness targets `audio.loudness_profile` (`broadcast` -16 / `streaming` -14 LUFS) and SFX gain `sfx.profile` (`subtle` / `standard` / `punchy`). See [docs/DECK_SCHEMA.md](docs/DECK_SCHEMA.md).

## New studio tools (Idea Engine, Presets, Thumbnail Studio, Video Pack)

```powershell
# A) Built-in Idea Engine (7 genres, offline templates / Ollama / Cloud / DeepSeek, 1 step -> deck draft)
python scripts/idea_engine.py --topic "Python vs Rust in 2026" --genre versus_battle --lang en --write-first
# LLM modes are fail-closed: --mode ollama (local), --mode cloud (OPENAI_API_KEY or DEEPSEEK_API_KEY),
# --mode deepseek (needs DEEPSEEK_API_KEY; model DEEPSEEK_MODEL, default deepseek-chat).
# Keys come only from environment variables; if the provider fails, templates are NOT substituted.
python scripts/idea_engine.py --topic "The Big Bang" --lang en --mode deepseek --write-first
# Optional --multi-agent: multi-agent council (Screenwriter proposals + Director-critic judge +
# consensus check in Media QA / real-media ranking). Needs LLM mode; refused with mode=template.
python scripts/idea_engine.py --topic "L1 tip-safety" --mode ollama --multi-agent --write-first

# B) Clickable 1280x720 cover generator (Thumbnail Studio)
python scripts/thumbnail_studio.py --deck decks/dup-protocol-cosmos.json --badge "0 FLOAT · 48H PASS" --out out/cover.png

# C) Multi-format Video Pack (16:9 + 9:16 Short + translation + cover + combined QA manifest)
python scripts/video_pack.py decks/radar-pro.json --translate-to en --preset cinema_cosmos --plan-only
```

## Studio in the web console (`python scripts/console_server.py --open`)

Honesty Console (localhost only). RU/EN/ES/PT/DE chrome · theme · density · clocks · Scratch.  
`ready=false`. Media QA `hard_fails=0` ≠ PASS. Guide: [`docs/CONSOLE.md`](docs/CONSOLE.md)

| Русский | English |
|---------|---------|
| ![пульт RU](docs/console/console-ru.png) | ![console EN](docs/console/console-en.png) |

| 02 · Editor (RU) | 02 · Editor (EN) |
|------------------|------------------|
| ![editor RU](docs/console/console-editor-ru.png) | ![editor EN](docs/console/console-editor-en.png) |

All features are optional; the CLI (`build_deck.py`, `idea_engine.py`, `publish_pack.py`) works as before.

| Tab | What it does |
|---|---|
| 01 · New video | Build from a local folder or GitHub; Idea Engine with optional web search for fresh facts (LLM modes Ollama / Cloud only) |
| 02 · Editor | Drag-and-drop images and video (up to 100 MB) from Windows, from an https link, or from a search of Wikimedia / NASA / Openverse straight onto a slide; asset inspector with license info (CC BY / CC BY-SA are added to `_post_copy.md` automatically); timeline with slide reordering and voiceover preview; storyboard and master approval |
| 03 · Merge | Combine several MP4 files into one, with format and audio alignment |
| 05 · 3D Studio | Image-to-3D (Tripo3D / Fal.ai) and `.glb` preview in a Three.js viewport (rotate, zoom, grid) |

Keys are **only Windows user environment variables**, never files in the repository. Without a key the feature refuses explicitly (fail-closed); there is no substitution:

| Variable | Used for |
|---|---|
| `SERPER_API_KEY` or `BRAVE_API_KEY` | Web search for Idea Engine (Serper takes priority) |
| `TRIPO_API_KEY` or `FAL_KEY` | 3D model generation from an image |
| `DUP_LLM_API_KEY` / `DEEPSEEK_API_KEY` / `OPENAI_API_KEY` | Cloud LLM for plans and ideas |

```powershell
[Environment]::SetEnvironmentVariable("SERPER_API_KEY", "<key>", "User")
# the console picks up a new key from the registry without restart (refresh the page);
# for CLI scripts open a NEW PowerShell window
```

The console listens only on `127.0.0.1` and rejects requests with a foreign `Host` (DNS rebinding) and cross-site POSTs from other browser tabs.

## 12 visual themes (`theme`)

Single source of truth: `src/themes.ts` ↔ `scripts/theme_catalog.py`.

- **Dark:** `quantum_ledger` (concave cosmic 3D funnel, 22 transaction beams, concave shelves and floating text), `neon_cyber` (default), `cosmic_radar`, `terminal_green`, `deep_ocean`, `sunset_orange`, `cyber_magenta`, `aurora_purple`, `mono_graphite`.
- **Light:** `minimal_light`, `paper_warm`, `corporate_blue`.
- **Director presets (light corridor):** `saas_product` → `corporate_blue` · `tech_pitch` → `minimal_light` · `creator_clean` → 9:16 `minimal_light` (bold).

## Caption styles (`caption_style`)

- `box` (default) — the whole line in a neat panel.
- `karaoke` — word-by-word highlight as the speech plays. Timing sources, in priority order:
  1. Russian Edge TTS voices (`WordBoundary`) give exact per-word timing from the TTS.
  2. English voices (Kokoro-82M, Silero EN) get exact timing from local recognition with `faster-whisper` (`base.en`, CPU).
  3. If the ASR package is not installed, words are estimated proportionally to their length, and the log says `estimated` explicitly (honest status, no faked result).
- `bold` — large white text with a shadow and no panel (for vertical 9:16 videos).
- `minimal` — subtle translucent broadcast subtitle strip with minimal screen footprint.
- `highlight` — viral Shorts-style active-word neon pill highlight.

---

## Presentation from Markdown (no JSON)

```powershell
python scripts/md_deck.py examples/md-talk-demo.md --out decks/md-talk-demo.json
python scripts/build_deck.py decks/md-talk-demo.json --render
```

Supported types: `hero_3d`, `outro_3d`, `kpi`, `timeline`. An unclear line, an unknown key or an unsupported type gives a fail-closed refusal with the line number; no file is created.

---

## Quick start

Beginners: **[docs/GETTING_STARTED.md](docs/GETTING_STARTED.md)** (3 steps) · [ONE_CLICK.md](docs/ONE_CLICK.md) · [TROUBLESHOOTING.md](docs/TROUBLESHOOTING.md).

```powershell
.\scripts\first_run.ps1
python scripts/build_deck.py decks/studio-universal-demo-v2.json --render

# HQ / single-slide / stills / Privacy Lock
python scripts/build_deck.py decks/studio-universal-demo-v2.json --render --hq
python scripts/build_deck.py decks/radar-pro.json --only-slide s5 --render
python scripts/build_deck.py decks/radar-pro.json --preview-stills
python scripts/build_deck.py decks/radar-pro.json --offline-only --render

python scripts/claim_audit.py decks/radar-pro.json --repo C:\path\to\repo
python scripts/make_cutdown.py decks/radar-pro.json
python scripts/translate_deck.py decks/radar-pro.json --to en
python scripts/console_server.py --open
python scripts/mcp_server.py
```

## MCP server (18 core by default / 45 tools full — stdio & `--http` Streamable HTTP, 4 catalog resources + one per deck, 3 prompts)

`scripts/mcp_server.py` speaks newline-delimited JSON-RPC 2.0 over stdio (and Streamable HTTP 2025-11-25 via `--http --port 8795`). **Default `--profile core` exposes 18 happy-path tools**; `--profile full` exposes all **45**. A call to a full-only tool under `core` returns an explicit `isError` (never a silent no-op). It negotiates MCP protocol `2025-11-25` and still accepts `2024-11-05`. Startup uses only the Python standard library (heavy runtime deps like `numpy`/`scipy`/`pillow`/`httpx` are loaded lazily with fail-closed hints). In 2025-11-25 sessions, tool results include `structuredContent` that matches each tool's `outputSchema`; text content is always included for older clients.

- Tools (**18** default / **45** full): core = doctor → render → Media QA → publish path; full adds cinema, batch, OTIO, avatar lab, etc. Matrix: [`docs/MCP_TOOL_MAP.md`](docs/MCP_TOOL_MAP.md).
- Resources: `dup://catalog/themes`, `dup://catalog/templates`, `dup://catalog/actors`, `dup://docs/deck-schema`, `dup://decks/<file>`.
- Prompts: `create-product-video`, `audit-and-fix`, `make-short`.
- Agent Skill: `skills/dup-presenter/SKILL.md` describes the pipeline and the rules for agents.

Add to Cursor (`.cursor/mcp.json`) or Claude Desktop:

```json
{
  "mcpServers": {
    "dup-presenter": {
      "command": "python",
      "args": ["/absolute/path/to/dup-presenter/scripts/mcp_server.py"]
    }
  }
}
```

For the full catalog: add `"--profile", "full"` to `args`. Default is core (18 tools).

**Sibling (optional):** keep [DUP ProofPack](https://github.com/Gruver87/dup-proofpack) as a **second** MCP — do not merge tool lists. After render + Media QA, you may seal `out/<slug>.mp4` for an honesty hole map (`docs/PROOFPACK_BRIDGE.md`, `scripts/seal_render_with_proofpack.py`). Seal ≠ Media QA PASS ≠ authentic. Dual Cursor example: ProofPack `examples/cursor-mcp.dup-labs.example.json`.

`uvx dup-presenter` (or `pip install dup-presenter`) starts the MCP server from a bundled copy of `scripts/`, `decks/`, `config/`, and `skills/`, unpacked on first run into `%LOCALAPPDATA%/dup-presenter/home` (or `$XDG_DATA_HOME/dup-presenter/home`). No checkout is needed for the MCP tools that do not render (default core lists 18 tools; pass `--profile full` for 45). The bundle does not include `public/` media, `player.js` or Remotion: render tools (`render_deck`, etc.) need Node.js and the Remotion toolchain, so use a git checkout (`DUP_PRESENTER_HOME=/path/to/dup-presenter`, which is refused if it is not a checkout) or the Docker `full` image. The deck builder CLI is `dup-presenter-build`; `dup-presenter-console` starts the preview console. In a checkout, `pip install .` provides the same commands.

### Docker (prebuilt GHCR — preferred)

Images: **`ghcr.io/gruver87/dup-presenter`** (`lite`, `full`, `latest`=`full`). Published on version tags via GitHub Actions. Package must be **public** for anonymous pull. Details: [docs/ONE_CLICK.md](docs/ONE_CLICK.md).

```bash
# MCP (stdio) — no git clone required
docker run -i --rm ghcr.io/gruver87/dup-presenter:lite
docker run -i --rm ghcr.io/gruver87/dup-presenter:full

# Web console on loopback (ENTRYPOINT override; mounts optional but useful)
docker run --rm -p 127.0.0.1:8787:8787 \
  -e DUP_CONSOLE_ALLOW_LAN=1 \
  --entrypoint python \
  ghcr.io/gruver87/dup-presenter:full \
  /app/scripts/console_server.py --port 8787 --bind 0.0.0.0 --allow-lan --no-auto-ollama
# → http://127.0.0.1:8787
```

Windows: `.\scripts\docker_console.ps1` (pulls `:full`, compose profile `console`).

| Target | Contents | Use for |
|---|---|---|
| `lite` | Python, ffmpeg, pinned `requirements.txt` | validation, audit, slide edits, Media QA, publish pack. Render tools return a clear error. |
| `full` | `lite` + Node 22, Remotion, headless Chromium, pinned narration engines (`requirements-tts.txt`) | everything, including narration, stills, renders, and console UI |

### Docker (build from Dockerfile — contributors)

```bash
docker build --target lite -t dup-presenter:lite .
docker build --target full -t dup-presenter:full .
docker run -i --rm dup-presenter:lite
docker run -i --rm \
  -v "$PWD/assets:/app/assets:ro" \
  -v "$PWD/public:/app/public" \
  -v "$PWD/models:/app/models:ro" \
  -v "$PWD/out:/app/out" \
  dup-presenter:full
```

Mounts for `full`: `public/` must be writable because narration WAVs are written to `public/voice/`. `models/kokoro` holds the Kokoro-82M weights for English narration; they are not in git or in the image. Edge TTS (the default Russian voice) needs outbound HTTPS. Silero (torch) is not installed in the image, so offline Russian narration is not available inside the container.

## Pronunciation dictionary

Edit `config/pronunciation.json`, or use the web console API `GET/POST /api/pronunciation`.

## What is not published to Git

- `decks/dup-protocol.json`, `decks/dup-protocol-story.json`, `decks/dup-protocol-cosmos.json` and `decks/dup-protocol-cosmos-en.json` reference local screenshots in `public/screens/dup-protocol/` (listed in `.gitignore`). On a clean clone `deck_doctor` returns `missing screen file`, and rendering does not start (fail-closed).
- `out/` (MP4 renders and reports), `work/`, `public/voice/`, `public/music/`, `public/ui_recordings/`, `public/uploads/` (console uploads), `public/models3d/` (3D models), `models/` and `secrets/` are not committed to git.

## Tests and checks

```powershell
npx tsc --noEmit
python -m py_compile scripts/*.py
python -m unittest discover -s tests -v

# Live check of the web console in Chromium (the console must be running on the right port)
python scripts/console_server.py --port 8790 --no-auto-ollama
python scripts/console_ui_check.py --url http://127.0.0.1:8790/

# Live check of the 3D viewport: loading a real .glb (Three.js served locally via /vendor/three/, fully offline)
python scripts/glb_viewer_check.py --url http://127.0.0.1:8790/

# 1-frame Remotion render smoke (verifies Rspack bundle, offline fonts, inputProps and Chromium render)
python scripts/ci_render_smoke.py

# Click audit of the console: every visible button/checkbox on every tab is clicked once.
# POST/PUT/DELETE are intercepted and get a mock response (nothing is published or written); report: out/preview/click_audit.json
python scripts/console_click_audit.py --url http://127.0.0.1:8790/

# Backup of user data outside git (decks, work/ with licenses, uploads, 3D models; keys are not copied)
powershell -ExecutionPolicy Bypass -File scripts\backup_user_data.ps1 -Destination "D:\DUP_backup"
```

Current CI status: `npx tsc --noEmit`, `npx eslint src`, `py_compile`, `ruff --select F`, the full **Python unit/gate test suite** in `tests/` (including a live Playwright UI recording test; the Windows Credential Manager round-trip test is skipped on Linux) and a **1-frame Remotion render smoke** (`scripts/ci_render_smoke.py`, which also fails if a Remotion temp bundle is left behind) run on every push/PR in [`.github/workflows/ci.yml`](.github/workflows/ci.yml). Python test dependencies are pinned in [`requirements-dev.txt`](requirements-dev.txt).

## Documentation and the DUP Labs ecosystem

- **In this repository:** [ARCHITECTURE.md](docs/ARCHITECTURE.md) · [DECK_SCHEMA.md](docs/DECK_SCHEMA.md) · [CHANGELOG.md](CHANGELOG.md) · [CONTRIBUTING.md](CONTRIBUTING.md) · [SECURITY.md](SECURITY.md) · [CITATION.cff](CITATION.cff)
- **Related DUP Labs repositories:**
  - [`Gruver87/dup-protocol`](https://github.com/Gruver87/dup-protocol) — industrial L1 audit-pin (Python + Rust)
  - [`Gruver87/dup-protocol-experimental`](https://github.com/Gruver87/dup-protocol-experimental) — R&D sandbox for DUP Protocol
  - [`Gruver87/dup-market-radar`](https://github.com/Gruver87/dup-market-radar) — DUP Market Radar
  - [`Gruver87`](https://github.com/Gruver87) — all DUP Labs projects (profile portfolio with CI status and honesty boundaries)

## Licenses of third-party components

- **`dup-presenter` license**: MIT (see [`LICENSE`](LICENSE)). It covers the project's code and templates. It does not grant any rights to Remotion or other third-party components.
- **Disclaimer**: the software is provided "as is". The user is responsible for content, visual rights, keys and compliance with platform rules. See [`DISCLAIMER.md`](DISCLAIMER.md).
- **Remotion**: free license for individuals and teams of up to 3 people ([remotion.dev/docs/license/pricing](https://www.remotion.dev/docs/license/pricing)). Check Remotion's terms before commercial use.
- **Silero TTS v5** (MIT), **Kokoro-82M ONNX** (Apache-2.0), **faster-whisper** (MIT), **Edge TTS** (online Microsoft service).
