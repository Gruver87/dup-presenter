# Rule: Deck Schema, Brand Kits & Slide Types

## Top-Level Deck Fields

| Key | Purpose |
|-----|---------|
| `slug` | Unique URL-safe ID (`^[a-z0-9][a-z0-9-]{0,60}$`) -> writes `out/<slug>.mp4` |
| `lang` | `"en"` or `"ru"` (EN decks fail closed in `deck_doctor` if Cyrillic appears) |
| `brand` | Short header/watermark label rendered on slides (e.g. `"DUP LABS"`) |
| `brand_kit` | Optional reusable profile ID from `config/brands/<id>.json` (`dup-labs`, `investor-clean`, `dev-launch`) |
| `director_preset` | Optional directing preset (`cinema_cosmos`, `fast_shorts`, `documentary`, `news_flash`, `tech_pitch`) |
| `theme` | One of 12 themes (`scripts/theme_catalog.py`): Dark: `neon_cyber`, `quantum_ledger`, `cosmic_radar`, `terminal_green`, `deep_ocean`, `sunset_orange`, `cyber_magenta`, `aurora_purple`, `mono_graphite`; Light: `minimal_light`, `paper_warm`, `corporate_blue` |
| `aspect` | `"16:9"`, `"9:16"`, or `"1:1"` |
| `caption_style` | `"box"`, `"karaoke"`, or `"bold"` (`burn_captions: true|false`) |
| `audio.loudness_profile` | `"broadcast"` (default, -16 LUFS) or `"streaming"` (-14 LUFS); Media QA follows the profile target |
| `sfx.profile` | `"subtle"`, `"standard"` (default), or `"punchy"`; gain on the global transition/pop bus, result must stay <= 0.5 |
| `voice.speaker` | Also `local:<voice>` for a loopback OpenAI-compatible TTS server (`DUP_LOCAL_TTS_URL`); set `voice.lang` explicitly |

**Resolution precedence** in `build_deck.py`:
1. Explicit keys in `decks/<slug>.json` always win.
2. `brand_kit` fills missing brand/theme/aspect/caption/voice/transition/SFX/music and `outro_3d` defaults.
3. `director_preset` fills any remaining unset pacing/transition/audio defaults.

Unknown `brand_kit` or `director_preset` IDs fail closed during validation.

## 30 Slide Types (`build_deck.ALLOWED_TYPES`)

- **Core & storytelling (20)**: `hero_3d`, `outro_3d`, `code_split`, `screen_split`, `ui_recording`, `arch_flow`, `timeline`, `terminal`, `kpi`, `quote`, `ledger_layers`, `tx_journey`, `mesh_network`, `protocol_cosmos`, `versus_split`, `chart_story`, `stat_burst`, `broll_cinematic`, `cinema_clip`, `model_3d`.
- **Showcase (3, Wave 4C)**: `bento_grid` (adaptive 2/3-column card grid), `device_showcase` (3D laptop/phone/browser mockup with live image/video & callouts), `animated_chart` (multi-series area & grouped bar visualization).
- **3D Cinema Stage (1, Wave 5A–6B)**: `cinema_stage` (full-bleed Three.js studio & optional headless Blender Cycles/EEVEE backend with 1–3 `.glb`/`.vrm` actors — VRM 0.x/1.0, Mixamo, Ready Player Me, starter — from `list_actors` / `config/actor_catalog.json`, optional 3D stage environment, multi-voice dialogue `turns`, deterministic `AnimationMixer.setTime`, 30 fps RU/EN acoustic-phonetic ARKit/VRM viseme lip-sync (`aa`/`ee`/`oh`/`ou`/`pp`), expressive brow/smile emotions, deterministic eye-gaze `turns[].gaze` (`auto`/`camera`/`speaker`/`audience`) & speech-driven arm gestures, 3-point lighting, and camera cuts `wide` / `closeup` / `over_shoulder` / `auto`).
- **Specialized 3D (2)**: `radar_arena`, `radar_heart_3d`.
- **Comparison + flagship universe (2)**: `before_after` (wipe comparison), `universe_inside_3d` (FPV-style 360° Blender/Three universe scenes).
- **Flagship interiors (2)**: `brain_graph_3d`, `silicon_inside_3d`.

Always confirm exact field names against `docs/DECK_SCHEMA.md` when authoring non-trivial slide types (`cinema_clip`, `model_3d`, `brain_graph_3d`, `silicon_inside_3d`, `ui_recording`, `code`).

## Markdown Importer Syntax (`import_markdown`)

Only these front-matter keys are allowed: `slug`, `lang`, `theme`, `aspect`, `caption_style`, `burn_captions`.

```markdown
---
slug: quick-release-demo
lang: en
theme: neon_cyber
aspect: 16:9
caption_style: karaoke
---
## [hero_3d] Release v1.0
tag: LAUNCH
subtitle: Deterministic presentations from JSON or Markdown
voice: Today we ship version one point zero with full OpenTimelineIO export.

## [kpi] Verified Numbers
voice: Six hundred eighty eight automated tests pass on CI.
- 688 :: passing pytest checks
- 41 :: MCP tools

## [outro_3d] Try It Locally
url: https://github.com/Gruver87/dup-presenter
tagline: uvx dup-presenter
voice: Install with uvx dup-presenter and export your first video in minutes.
```

Supported Markdown slide types: `hero_3d`, `outro_3d`, `kpi`, `timeline`. For `cinema_clip`, `model_3d`, `code`, or `ui_recording`, author or patch the JSON deck via `update_slide` / `insert_slide`.
