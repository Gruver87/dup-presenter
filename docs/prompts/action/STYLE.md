# STYLE.md — Экшн (action)

## Real Presenter levers (use these)

| Lever | Value |
|-------|-------|
| `theme` | `neon_cyber` (alt `cyber_magenta`) |
| `director_preset` | `fast_shorts` |
| `aspect` | `9:16` |
| `transition_style` | `whip-pan` |
| `caption_style` | `bold` |
| Idea Engine `genre` | `short_60s` |
| Factory `--profile` | `short` |
| Voice | rate 104–108% / high energy |

## Camera
Быстрый pan; playback_rate cinema до 1.25

## Light
Высокий контраст, вспышки sfx

## Materials
Живой MP4 предпочтительнее still-only hero

## Motion
whip-pan / flash-cut; короткие слайды

## Detail
Крупные chips/KPI

## Color
Electric neon_cyber

## Preferred `slide.type` (ALLOWED_TYPES only)
`stat_burst`, `cinema_clip`, `broll_cinematic`, `kpi`, `outro_3d`

Unknown types (`hyperframes`, `kinetic_typography`, free `engine: remotion` scene graphs) are **invalid**. Validator source: `scripts/build_deck.py` → `ALLOWED_TYPES`.

## Offline / no-GPU
Prefer Remotion templates + local TTS (Edge / Silero / Kokoro). Do not require discrete GPU particles or paid cloud I2V for this mood pack.
