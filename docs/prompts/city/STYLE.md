# STYLE.md — Город (city)

## Real Presenter levers (use these)

| Lever | Value |
|-------|-------|
| `theme` | `neon_cyber` (alt `glacier_signal`, `mono_graphite`) |
| `director_preset` | `news_flash` |
| `aspect` | `16:9` |
| `transition_style` | `wipe` |
| `caption_style` | `karaoke` |
| Idea Engine `genre` | `news_digest` |
| Factory `--profile` | `changelog` |
| Voice | edge dmitry 100–104% / am_michael punchy |

## Camera
Tilt device mockups; быстрые wipes

## Light
Неон + контраст UI

## Materials
Реальные скрины под public/; не сток-фейки

## Motion
wipe 8–12f, sfx on

## Detail
Читаемые URL/UI callouts

## Color
Neon cyan/magenta neon_cyber

## Preferred `slide.type` (ALLOWED_TYPES only)
`stat_burst`, `device_showcase`, `screen_split`, `bento_grid`, `timeline`, `outro_3d`

Unknown types (`hyperframes`, `kinetic_typography`, free `engine: remotion` scene graphs) are **invalid**. Validator source: `scripts/build_deck.py` → `ALLOWED_TYPES`.

## Offline / no-GPU
Prefer Remotion templates + local TTS (Edge / Silero / Kokoro). Do not require discrete GPU particles or paid cloud I2V for this mood pack.
