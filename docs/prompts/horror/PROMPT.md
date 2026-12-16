# PROMPT.md — Хоррор (horror)

## Mood
Напряжение через свет и тишину — mono/deep_ocean, noir grade, без gore-GPU.

## Presenter mapping (required)
- **theme**: `mono_graphite` (alt `deep_ocean`)
- **director_preset**: `documentary`
- **aspect**: `16:9`
- **Idea Engine genre**: `short_60s`
- **Factory profile**: `short`
- **Preferred slide types**: `stat_burst`, `cinema_clip`, `broll_cinematic`, `quote`, `outro_3d`

## Style (summary)
- **Camera**: Узкие ракурсы; letterbox на cinema_clip
- **Light**: Низкий ключ, резкие тени
- **Materials**: cinema.grade noir; без fake blood VFX
- **Motion**: flash-cut / glitch-cut sparingly
- **Detail**: 1 объект-фобия на сцену
- **Color**: Desaturated mono_graphite

## Story beats
1. **Hook**: Что-то не так в обычном кадре
2. **Tension**: Нарастание без объяснения
3. **Release**: Короткий reveal
4. **Finale**: Обрыв / тихий outro

## Quality
Creative checklist → [`QUALITY.md`](QUALITY.md). Hard gate after render → Media QA (`run_media_qa`, `hard_fails=0` for that MP4). Creative OK ≠ Media QA OK.

## Agent command
1. Read [`STYLE.md`](STYLE.md), [`STORY.md`](STORY.md), [`QUALITY.md`](QUALITY.md).
2. Draft a **valid** Presenter deck (not a fictional JSON):

```powershell
python scripts/agent_video_factory.py "Что-то не так в обычном кадре" --profile short --write
```

Or MCP: `draft_from_prompt` with `genre=short_60s`, then set `theme`/`director_preset` from STYLE (explicit keys win over preset).

3. `deck_doctor` → `preview_stills` (optional) → `render_deck` → `run_media_qa`.
4. If QUALITY fails creatively, revise slides **before** another full render when possible.

See [`docs/guides/AGENT_VIDEO_FACTORY.md`](../../guides/AGENT_VIDEO_FACTORY.md).
