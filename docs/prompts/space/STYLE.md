# STYLE.md — Космос (space)

## Real Presenter levers (use these)

| Lever | Value |
|-------|-------|
| `theme` | `quantum_ledger` (alt `cosmic_radar`) |
| `director_preset` | `cinema_cosmos` |
| `aspect` | `16:9` |
| `transition_style` | `fade` |
| `caption_style` | `karaoke` |
| Idea Engine `genre` | `tech_explainer` |
| Factory `--profile` | `product` |
| Voice | cinema_cosmos rate 96% / kokoro am_michael |

## Camera
Orbit / universe shots из каталога u0…

## Light
Concave warp quantum_ledger + emissive accents

## Materials
cyber_crystal / liquid_chrome; GLB must exist

## Motion
fade 15f; без выдуманных particle GPU

## Detail
Станции/эмблемы с подписями

## Color
Ledger purple/cyan quantum_ledger

## Preferred `slide.type` (ALLOWED_TYPES only)
`hero_3d`, `universe_inside_3d`, `protocol_cosmos`, `model_3d`, `kpi`, `outro_3d`

Unknown types (`hyperframes`, `kinetic_typography`, free `engine: remotion` scene graphs) are **invalid**. Validator source: `scripts/build_deck.py` → `ALLOWED_TYPES`.

## Offline / no-GPU
Prefer Remotion templates + local TTS (Edge / Silero / Kokoro). Do not require discrete GPU particles or paid cloud I2V for this mood pack.
