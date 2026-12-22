# STYLE.md — Хоррор (horror)

## Real Presenter levers (use these)

| Lever | Value |
|-------|-------|
| `theme` | `mono_graphite` (alt `ember_ink`, `deep_ocean`) |
| `director_preset` | `documentary` |
| `aspect` | `16:9` |
| `transition_style` | `flash-cut` |
| `caption_style` | `minimal` |
| Idea Engine `genre` | `short_60s` |
| Factory `--profile` | `short` |
| Voice | низкий rate 90–94%, паузы / low and sparse |

## Camera
Узкие ракурсы; letterbox на cinema_clip

## Light
Низкий ключ, резкие тени

## Materials
cinema.grade noir; без fake blood VFX

## Motion
flash-cut / glitch-cut sparingly

## Detail
1 объект-фобия на сцену

## Color
Desaturated mono_graphite

## Preferred `slide.type` (ALLOWED_TYPES only)
`stat_burst`, `cinema_clip`, `broll_cinematic`, `quote`, `outro_3d`

Unknown types (`hyperframes`, `kinetic_typography`, free `engine: remotion` scene graphs) are **invalid**. Validator source: `scripts/build_deck.py` → `ALLOWED_TYPES`.

## Offline / no-GPU
Prefer Remotion templates + local TTS (Edge / Silero / Kokoro). Do not require discrete GPU particles or paid cloud I2V for this mood pack.
