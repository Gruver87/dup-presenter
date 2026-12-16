# DUP Presenter Cookbook

_Generated 2026-12-16 UTC. Free/CPU DX. Not PASS/soak._

## Quick paths

1. Pick a mood under `docs/prompts/<mood>/` (STYLE + PROMPT).
2. Scaffold: `python scripts/idea_engine.py --mood …` or copy a showcase deck.
3. Gate: `python scripts/deck_doctor.py decks/….json`
4. Build offline: `python scripts/build_deck.py decks/….json --offline-only`
5. Media QA: `python scripts/media_qa.py --resolved src/generated/deck_resolved.json`

## Slide types (from help gallery)

Count: **30** · themes: **13** · moods: **10**

| Type | Remotion | Cinema-ish | Example decks |
|------|----------|------------|---------------|
| `animated_chart` | yes | — | `showcase-animated-chart.json` |
| `arch_flow` | yes | — | `dup-protocol-kpi-trial.json`, `radar-cosmic-v2.json` |
| `before_after` | yes | — | `showcase-before-after.json` |
| `bento_grid` | yes | — | `dup-inside-360.json`, `dup-presenter-byzantine-legend.json` |
| `brain_graph_3d` | yes | — | `dup-github-constellation-reveal.json`, `dup-presenter-brain-pipeline.json` |
| `broll_cinematic` | yes | — | `dup-skill-trust-plane.json`, `studio-universal-demo-v2.json` |
| `chart_story` | yes | — | `dup-presenter-byzantine-legend.json`, `dup-presenter-cinema-universe.json` |
| `cinema_clip` | yes | yes | `big-bang-cinema-real.json`, `cyber-mage-pollinations.json` |
| `cinema_stage` | yes | yes | `cinema-stage-demo.json`, `dup-inside-360.json` |
| `code_split` | yes | — | `dup-agent-roomba-cinema-en.json`, `dup-agent-roomba-cinema-ru.json` |
| `device_showcase` | yes | — | `dup-presenter-showreel.json` |
| `hero_3d` | yes | yes | `caption-bold-demo.json`, `caption-karaoke-demo.json` |
| `kpi` | yes | — | `dup-agent-roomba-cinema-en.json`, `dup-agent-roomba-cinema-ru.json` |
| `ledger_layers` | yes | — | `dup-inside-360.json`, `dup-presenter-byzantine-legend.json` |
| `mesh_network` | yes | — | `dup-protocol-cosmos-en.json`, `dup-protocol-cosmos.json` |
| `model_3d` | yes | — | `dup-github-constellation-reveal.json`, `dup-presenter-showreel.json` |
| `outro_3d` | yes | — | `caption-bold-demo.json`, `caption-karaoke-demo.json` |
| `protocol_cosmos` | yes | — | `dup-inside-360.json`, `dup-market-radar-arena.json` |
| `quote` | yes | — | `cyber-mage-pollinations.json`, `dup-agent-roomba-cinema-en.json` |
| `radar_arena` | yes | — | `dup-market-radar-arena.json`, `dup-market-radar-cinema-3d.json` |
| `radar_heart_3d` | yes | — | `dup-inside-360.json`, `dup-market-radar-3026.json` |
| `screen_split` | yes | — | `dup-presenter-showreel.json`, `dup-protocol-cosmos-en.json` |
| `silicon_inside_3d` | yes | — | `dup-presenter-platform-engine.json`, `dup-presenter-silicon-inside.json` |
| `stat_burst` | yes | — | `dup-presenter-brain-pipeline.json`, `dup-presenter-how-it-works.json` |
| `terminal` | yes | — | `dup-presenter-brain-pipeline.json`, `dup-presenter-platform-engine.json` |
| `timeline` | yes | — | `cinema-stage-demo.json`, `dup-agent-roomba-cinema-en.json` |
| `tx_journey` | yes | — | `dup-protocol-cosmos-en.json`, `dup-protocol-cosmos.json` |
| `ui_recording` | yes | — | `dup-inside-360.json`, `dup-presenter-byzantine-legend.json` |
| `universe_inside_3d` | yes | — | `dup-labs-universe-3d-inside.json` |
| `versus_split` | yes | — | `dup-blackbox-cinema-en.json`, `dup-blackbox-cinema-ru.json` |

## Mood packs

`action`, `city`, `comedy`, `dacha`, `drama`, `fantasy`, `horror`, `nature`, `retro`, `space`

## Capability registry

Schema: `dup-presenter.capability_registry.v1` · types: **30** · themes: **13**

Refresh: `python scripts/capability_registry.py --write`

## Related

- `docs/HELP_GALLERY.md` / `docs/HELP_GALLERY_THUMBS.md`
- `docs/PLATFORM_GAP_AUDIT.md`
- `python scripts/deck_stats.py`
