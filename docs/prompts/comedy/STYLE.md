# STYLE.md — Комедия (comedy)

## Real Presenter levers (use these)

| Lever | Value |
|-------|-------|
| `theme` | `cyber_magenta` (alt `sunset_orange`) |
| `director_preset` | `fast_shorts` |
| `aspect` | `9:16` |
| `transition_style` | `slide` |
| `caption_style` | `bold` |
| Idea Engine `genre` | `versus_battle` |
| Factory `--profile` | `short` |
| Voice | podcast dual optional; rate 104% / punchy |

## Camera
Close-up / over_shoulder на cinema_stage

## Light
Яркий studio_3point / neon_studio

## Materials
Стартовые actors nova/atlas — без фотореал GPU

## Motion
slide 10f, sfx louder

## Detail
Короткие реплики turns[]

## Color
Magenta punch cyber_magenta

## Preferred `slide.type` (ALLOWED_TYPES only)
`stat_burst`, `versus_split`, `cinema_stage`, `quote`, `outro_3d`

Unknown types (`hyperframes`, `kinetic_typography`, free `engine: remotion` scene graphs) are **invalid**. Validator source: `scripts/build_deck.py` → `ALLOWED_TYPES`.

## Offline / no-GPU
Prefer Remotion templates + local TTS (Edge / Silero / Kokoro). Do not require discrete GPU particles or paid cloud I2V for this mood pack.
