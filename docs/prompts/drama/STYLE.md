# STYLE.md — Драма (drama)

## Real Presenter levers (use these)

| Lever | Value |
|-------|-------|
| `theme` | `deep_ocean` (alt `ember_ink`, `paper_warm`) |
| `director_preset` | `documentary` |
| `aspect` | `16:9` |
| `transition_style` | `fade` |
| `caption_style` | `box` |
| Idea Engine `genre` | `case_study` |
| Factory `--profile` | `lesson` |
| Voice | rate 94%, паузы / measured |

## Camera
Closeup / over_shoulder

## Light
Мягкий объём, dramatic lighting на stage

## Materials
Актёры starter; эмоции serious/happy sparingly

## Motion
Длинные fades 18–22f

## Detail
Короткие правдивые реплики

## Color
Глубокий deep_ocean / тёплый paper_warm

## Preferred `slide.type` (ALLOWED_TYPES only)
`hero_3d`, `quote`, `cinema_stage`, `before_after`, `timeline`, `outro_3d`

Unknown types (`hyperframes`, `kinetic_typography`, free `engine: remotion` scene graphs) are **invalid**. Validator source: `scripts/build_deck.py` → `ALLOWED_TYPES`.

## Offline / no-GPU
Prefer Remotion templates + local TTS (Edge / Silero / Kokoro). Do not require discrete GPU particles or paid cloud I2V for this mood pack.
