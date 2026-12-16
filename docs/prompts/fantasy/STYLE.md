# STYLE.md — Фантастика (fantasy)

## Real Presenter levers (use these)

| Lever | Value |
|-------|-------|
| `theme` | `aurora_purple` (alt `quantum_ledger`) |
| `director_preset` | `cinema_cosmos` |
| `aspect` | `16:9` |
| `transition_style` | `fade` |
| `caption_style` | `karaoke` |
| Idea Engine `genre` | `tech_explainer` |
| Factory `--profile` | `product` |
| Voice | edge_tts / dmitry или silero eugene / kokoro am_michael |

## Camera
Медленный orbit / push-in; избегать статичного hero без follow-up

## Light
Высокий контраст, rim light, цветовые акценты theme

## Materials
material_preset cyber_crystal или neon_glass на model_3d / universe

## Motion
Плавный fade 12–15f; без GPU particle-систем

## Detail
1–2 сильных визуала на сцену; не пустой фон

## Color
Фиолетово-бирюзовая палитра aurora_purple / quantum_ledger

## Preferred `slide.type` (ALLOWED_TYPES only)
`hero_3d`, `broll_cinematic`, `cinema_clip`, `universe_inside_3d`, `quote`, `outro_3d`

Unknown types (`hyperframes`, `kinetic_typography`, free `engine: remotion` scene graphs) are **invalid**. Validator source: `scripts/build_deck.py` → `ALLOWED_TYPES`.

## Offline / no-GPU
Prefer Remotion templates + local TTS (Edge / Silero / Kokoro). Do not require discrete GPU particles or paid cloud I2V for this mood pack.
