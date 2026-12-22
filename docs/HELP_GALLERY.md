# DUP Presenter — Help Gallery

_Generated `2026-12-22T15:29:38Z` from live catalogs._

## Snapshot

| Surface | Count |
|---------|------:|
| Slide types | 30 |
| Themes | 19 |
| Director presets | 13 |
| Mood packs | 10 |
| Shot recipes | 5 |
| Decks in corpus | 120 |
| MCP core / full | 18 / 49 |

## Product notes

- Binary C2PA embed: **refused** — JSON sidecar via write_provenance_sidecar / scripts/c2pa_sidecar.py; embed_c2pa_binary always refuses
- Media QA: hard_fails=0 is integrity only — 
- Non-goals: HyperFrames dual renderer; global deck.camera / city FPV; CapCut clone / template marketplace; multi-agent as default; unpaid Imagine without ask

## MCP profiles

Default agent surface is --profile core (18). Full catalog: --profile full (49).

### Core (default)

`audit_deck_claims`, `build_publish_pack`, `critique_deck`, `deck_doctor`, `draft_from_prompt`, `get_slide`, `import_markdown`, `list_assets`, `list_decks`, `make_short_cutdown`, `preview_stills`, `pronunciation_dictionary`, `render_deck`, `render_status`, `render_thumbnail`, `run_media_qa`, `storyboard_status`, `update_slide`

### Full-only

`apply_brand_kit`, `auto_fix_deck`, `avatar_lab_status`, `cinema_oneshot`, `course_pack`, `export_blender_stage`, `export_otio`, `export_pptx`, `find_semantic_shorts`, `generate_ideas`, `idea_to_deck`, `import_office`, `insert_slide`, `list_actors`, `list_brands`, `list_music_catalog`, `merge_videos`, `move_slide`, `plan_video_pack`, `remove_slide`, `render_slide_clip`, `run_batch_factory`, `screen_reframe`, `skeleton_cinema_direct`, `studio_health`, `studio_image_to_3d`, `studio_run_graph`, `studio_run_recipe`, `transcript_cut`, `translate_deck`, `write_provenance_sidecar`

See also [MCP_TOOL_MAP.md](MCP_TOOL_MAP.md).

## Shot recipes

Markdown cards mapped to existing slide types (no new ALLOWED_TYPES):

| Id | Slide type | Demo deck | Energy |
|----|------------|-----------|--------|
| `stat_burst` | `stat_burst` | `showcase-animated-chart.json` | high |
| `before_after` | `before_after` | `showcase-before-after.json` | medium |
| `device_showcase` | `device_showcase` | `dup-presenter-showreel.json` | medium |
| `versus_split` | `versus_split` | `studio-universal-demo.json` | high |
| `quote` | `quote` | `showcase-theme-paper-warm.json` | low |

Path: [`config/shot_recipes/index.json`](../config/shot_recipes/index.json).

## VO trim + contact-sheet review

- VO trim: `python scripts/voice_trim.py --script "..." --captions <caps.json> --json`
  — Filler/stutter vs script only; never cut fuzzy ASR mistranscribes
- Contact-sheet: `python scripts/contact_sheet_review.py init --slug <slug>`
  — schema [`contact_sheet_review.v1.schema.json`](../schemas/contact_sheet_review.v1.schema.json)

## Slide types → example decks

| Type | Example decks |
|------|---------------|
| `animated_chart` | `showcase-animated-chart.json` |
| `arch_flow` | `dup-protocol-kpi-trial.json`, `radar-cosmic-v2.json`, `radar-cosmic-v3.json` |
| `before_after` | `showcase-before-after.json` |
| `bento_grid` | `dup-inside-360.json`, `dup-presenter-byzantine-legend.json`, `dup-presenter-showreel.json` |
| `brain_graph_3d` | `dup-github-constellation-reveal.json`, `dup-presenter-brain-pipeline.json` |
| `broll_cinematic` | `dup-skill-trust-plane.json`, `studio-universal-demo-v2.json`, `studio-universal-demo.json` |
| `chart_story` | `dup-presenter-byzantine-legend.json`, `dup-presenter-cinema-universe.json`, `dup-presenter-showreel.json` |
| `cinema_clip` | `big-bang-cinema-real.json`, `cyber-mage-pollinations.json`, `dup-agent-roomba-cinema-en.json` |
| `cinema_stage` | `cinema-stage-city-box.json`, `cinema-stage-demo.json`, `cinema-stage-mage.json` |
| `code_split` | `dup-agent-roomba-cinema-en.json`, `dup-agent-roomba-cinema-ru.json`, `dup-blackbox-cinema-en.json` |
| `device_showcase` | `dup-presenter-showreel.json` |
| `hero_3d` | `caption-bold-demo.json`, `caption-karaoke-demo.json`, `dup-agent-roomba-cinema-en.json` |
| `kpi` | `dup-agent-roomba-cinema-en.json`, `dup-agent-roomba-cinema-ru.json`, `dup-blackbox-cinema-en.json` |
| `ledger_layers` | `dup-inside-360.json`, `dup-presenter-byzantine-legend.json`, `dup-presenter-cinema-universe.json` |
| `mesh_network` | `dup-protocol-cosmos-en.json`, `dup-protocol-cosmos.json`, `dup-protocol-story.json` |
| `model_3d` | `dup-github-constellation-reveal.json`, `dup-presenter-showreel.json`, `dup-proofpack-imax-en.json` |
| `outro_3d` | `caption-bold-demo.json`, `caption-karaoke-demo.json`, `cinema-stage-demo.json` |
| `protocol_cosmos` | `dup-inside-360.json`, `dup-market-radar-arena.json`, `dup-presenter-byzantine-legend.json` |
| `quote` | `cyber-mage-pollinations.json`, `dup-agent-roomba-cinema-en.json`, `dup-agent-roomba-cinema-ru.json` |
| `radar_arena` | `dup-market-radar-arena.json`, `dup-market-radar-cinema-3d.json` |
| `radar_heart_3d` | `dup-inside-360.json`, `dup-market-radar-3026.json`, `dup-market-radar-heart-3d.json` |
| `screen_split` | `dup-presenter-showreel.json`, `dup-protocol-cosmos-en.json`, `dup-protocol-cosmos.json` |
| `silicon_inside_3d` | `dup-presenter-platform-engine.json`, `dup-presenter-silicon-inside.json` |
| `stat_burst` | `dup-presenter-brain-pipeline.json`, `dup-presenter-how-it-works.json`, `dup-presenter-platform-engine.json` |
| `terminal` | `dup-presenter-brain-pipeline.json`, `dup-presenter-platform-engine.json`, `dup-skill-trust-plane.json` |
| `timeline` | `cinema-stage-demo.json`, `dup-agent-roomba-cinema-en.json`, `dup-agent-roomba-cinema-ru.json` |
| `tx_journey` | `dup-protocol-cosmos-en.json`, `dup-protocol-cosmos.json`, `dup-protocol-story.json` |
| `ui_recording` | `dup-inside-360.json`, `dup-presenter-byzantine-legend.json`, `dup-presenter-cinema-universe.json` |
| `universe_inside_3d` | `dup-labs-universe-3d-inside.json` |
| `versus_split` | `dup-blackbox-cinema-en.json`, `dup-blackbox-cinema-ru.json`, `dup-market-radar-arena.json` |

## Themes

| Id | Label | Mode |
|----|-------|------|
| `neon_cyber` | Neon Cyber (тёмная неон) | dark |
| `cosmic_radar` | Cosmic Radar (космос + 3D Земля + монеты) | dark |
| `minimal_light` | Minimal Light (светлая) | light |
| `terminal_green` | Terminal Green (матрица/код) | dark |
| `deep_ocean` | Deep Ocean (глубокий синий) | dark |
| `sunset_orange` | Sunset Orange (закат, тёплый) | dark |
| `cyber_magenta` | Cyber Magenta (розово-бирюзовый) | dark |
| `aurora_purple` | Aurora Purple (северное сияние) | dark |
| `mono_graphite` | Mono Graphite (графит, без цвета) | dark |
| `paper_warm` | Paper Warm (бумага, светлая) | light |
| `corporate_blue` | Corporate Blue (деловая, светлая) | light |
| `quantum_ledger` | Quantum Ledger (космическая 3D-воронка + свет транзакций) | dark |
| `neural_desk` | Neural Desk (Brain-стиль: хаб, лучи, кластеры, тикер) | dark |
| `obsidian_gold` | Obsidian Gold (чёрный зал, шампань) | dark |
| `glacier_signal` | Glacier Signal (лёд, сигнал) | dark |
| `ember_ink` | Ember Ink (тушь и уголь) | dark |
| `matcha_noir` | Matcha Noir (тёмная матча) | dark |
| `porcelain_ink` | Porcelain Ink (фарфор, светлая) | light |
| `sage_studio` | Sage Studio (шалфей, светлая) | light |

## Director presets

`atelier_gold`, `cinema_cosmos`, `creator_clean`, `documentary`, `editorial_porcelain`, `ember_editorial`, `fast_shorts`, `matcha_brief`, `news_flash`, `saas_product`, `sage_brief`, `signal_reel`, `tech_pitch`

## Mood packs

`action`, `city`, `comedy`, `dacha`, `drama`, `fantasy`, `horror`, `nature`, `retro`, `space`

Details: [prompts/README.md](prompts/README.md).

## Corpus lint

- Structural ok: `True`
- Hard-fail files: `0`
- Uncovered types: _(none)_

Run: `python scripts/corpus_lint.py`

## ASR realign

- MCP: `transcript_cut mode=asr_realign (faster-whisper)`
- CLI: `python scripts/transcript_cut.py --mode asr_realign --src <media> --dest <out> --edited-text "..."`
- Honesty: lab-grade phonetic path — not Descript-grade polish claim

## Machine schema

- JSON Schema: [`schemas/deck.v1.schema.json`](../schemas/deck.v1.schema.json)
- Human guide: [DECK_SCHEMA.md](DECK_SCHEMA.md)
- Export/check: `python scripts/export_deck_schema.py [--check]`

## Asset catalog + provenance (reuse-first)

```powershell
python scripts/asset_catalog.py
python scripts/provenance_ledger.py
python scripts/provenance_ledger.py --credits
python scripts/provenance_ledger.py --commercial-refuse
```

Policy: local catalog → free archives → paid Imagine only with explicit ask + APPROVE.

## Render lock (replay)

Master render writes `out/<slug>.render_lock.json` (deck SHA + MP4 SHA + QA).

```powershell
python scripts/render_lock.py verify --mp4 out/<slug>.mp4
```

Hash match = byte reproduction. Incremental scene re-render is not claimed.

## Golden corpus

Structural set: [`config/golden_corpus.json`](../config/golden_corpus.json) (showcase decks cover `animated_chart` / `before_after`).

## MCP contract + readability + NLE

```powershell
python scripts/mcp_contract.py audit
python scripts/readability_qa.py decks/saas-product-demo.json
python scripts/nle_preview.py inspect --deck decks/saas-product-demo.json
```

NLE boundary: [NLE_PREVIEW.md](NLE_PREVIEW.md) (CapCut clone = non-goal).
Paid oneshot: prefer `estimate_only=true` then real run; optional `idempotency_key`.
