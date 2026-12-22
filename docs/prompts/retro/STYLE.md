# STYLE.md — Ретро (retro)

## Real Presenter levers (use these)

| Lever | Value |
|-------|-------|
| `theme` | `sunset_orange` (alt `porcelain_ink`, `paper_warm`) |
| `director_preset` | `documentary` |
| `aspect` | `16:9` |
| `transition_style` | `fade` |
| `caption_style` | `box` |
| Idea Engine `genre` | `case_study` |
| Factory `--profile` | `lesson` |
| Voice | спокойный 94% / warm |

## Camera
Slow push на архивные stills

## Light
Тёплый закат, мягкие тени

## Materials
Сканы/фото под public/; grade cinema_warm на cinema_clip

## Motion
Длинные fades

## Detail
Даты и факты на timeline

## Color
Sunset amber / paper cream

## Preferred `slide.type` (ALLOWED_TYPES only)
`hero_3d`, `timeline`, `broll_cinematic`, `quote`, `before_after`, `outro_3d`

Unknown types (`hyperframes`, `kinetic_typography`, free `engine: remotion` scene graphs) are **invalid**. Validator source: `scripts/build_deck.py` → `ALLOWED_TYPES`.

## Offline / no-GPU
Prefer Remotion templates + local TTS (Edge / Silero / Kokoro). Do not require discrete GPU particles or paid cloud I2V for this mood pack.
