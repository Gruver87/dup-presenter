# STYLE.md — Природа (nature)

## Real Presenter levers (use these)

| Lever | Value |
|-------|-------|
| `theme` | `deep_ocean` (alt `matcha_noir`, `sage_studio`) |
| `director_preset` | `documentary` |
| `aspect` | `16:9` |
| `transition_style` | `fade` |
| `caption_style` | `minimal` |
| Idea Engine `genre` | `short_60s` |
| Factory `--profile` | `short` |
| Voice | тихий rate 92–96% / calm kokoro |

## Camera
Wide ощущение через broll zoom 1.05–1.15

## Light
Мягкий объём, низкий SFX

## Materials
CC0/NASA/local plates only; fail-closed если нет файла

## Motion
Медленный Ken Burns; loop cinema_clip осторожно

## Detail
Один сильный природный мотив на сцену

## Color
Холодная глубина deep_ocean

## Preferred `slide.type` (ALLOWED_TYPES only)
`hero_3d`, `broll_cinematic`, `cinema_clip`, `quote`, `outro_3d`

Unknown types (`hyperframes`, `kinetic_typography`, free `engine: remotion` scene graphs) are **invalid**. Validator source: `scripts/build_deck.py` → `ALLOWED_TYPES`.

## Offline / no-GPU
Prefer Remotion templates + local TTS (Edge / Silero / Kokoro). Do not require discrete GPU particles or paid cloud I2V for this mood pack.
