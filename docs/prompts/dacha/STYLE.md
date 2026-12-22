# STYLE.md — Дача (dacha)

## Real Presenter levers (use these)

| Lever | Value |
|-------|-------|
| `theme` | `paper_warm` (alt `sage_studio`, `sunset_orange`) |
| `director_preset` | `documentary` |
| `aspect` | `16:9` |
| `transition_style` | `fade` |
| `caption_style` | `box` |
| Idea Engine `genre` | `case_study` |
| Factory `--profile` | `lesson` |
| Voice | silero eugene / edge dmitry, rate ~94% / kokoro, спокойный |

## Camera
Ken Burns по stills; медленный drift

## Light
Тёплый закатный / пасмурный объём

## Materials
Дерево/зелень через broll; без выдуманных GLB грядок

## Motion
Медленные fades 18–20f

## Detail
Конкретные предметы в callouts (лейка, грядка, туча)

## Color
Тёплые охра/зелень paper_warm

## Preferred `slide.type` (ALLOWED_TYPES only)
`hero_3d`, `broll_cinematic`, `timeline`, `quote`, `before_after`, `outro_3d`

Unknown types (`hyperframes`, `kinetic_typography`, free `engine: remotion` scene graphs) are **invalid**. Validator source: `scripts/build_deck.py` → `ALLOWED_TYPES`.

## Offline / no-GPU
Prefer Remotion templates + local TTS (Edge / Silero / Kokoro). Do not require discrete GPU particles or paid cloud I2V for this mood pack.
