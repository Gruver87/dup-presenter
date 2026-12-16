# PROMPT.md — Экшн (action)

## Mood
Динамика: fast_shorts / whip-pan, cinema_clip, stat_burst.

## Presenter mapping (required)
- **theme**: `neon_cyber` (alt `cyber_magenta`)
- **director_preset**: `fast_shorts`
- **aspect**: `9:16`
- **Idea Engine genre**: `short_60s`
- **Factory profile**: `short`
- **Preferred slide types**: `stat_burst`, `cinema_clip`, `broll_cinematic`, `kpi`, `outro_3d`

## Style (summary)
- **Camera**: Быстрый pan; playback_rate cinema до 1.25
- **Light**: Высокий контраст, вспышки sfx
- **Materials**: Живой MP4 предпочтительнее still-only hero
- **Motion**: whip-pan / flash-cut; короткие слайды
- **Detail**: Крупные chips/KPI
- **Color**: Electric neon_cyber

## Story beats
1. **Hook**: Ударная цифра / старт гонки
2. **Tension**: Препятствия нарастают
3. **Release**: Прорыв одним действием
4. **Finale**: Победный кадр + CTA

## Quality
Creative checklist → [`QUALITY.md`](QUALITY.md). Hard gate after render → Media QA (`run_media_qa`, `hard_fails=0` for that MP4). Creative OK ≠ Media QA OK.

## Agent command
1. Read [`STYLE.md`](STYLE.md), [`STORY.md`](STORY.md), [`QUALITY.md`](QUALITY.md).
2. Draft a **valid** Presenter deck (not a fictional JSON):

```powershell
python scripts/agent_video_factory.py "Ударная цифра / старт гонки" --profile short --write
```

Or MCP: `draft_from_prompt` with `genre=short_60s`, then set `theme`/`director_preset` from STYLE (explicit keys win over preset).

3. `deck_doctor` → `preview_stills` (optional) → `render_deck` → `run_media_qa`.
4. If QUALITY fails creatively, revise slides **before** another full render when possible.

See [`docs/guides/AGENT_VIDEO_FACTORY.md`](../../guides/AGENT_VIDEO_FACTORY.md).
