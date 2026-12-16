# PROMPT.md — Природа (nature)

## Mood
Пейзаж, вода, лес — спокойный documentary + cinema_clip при наличии MP4.

## Presenter mapping (required)
- **theme**: `deep_ocean` (alt `aurora_purple`)
- **director_preset**: `documentary`
- **aspect**: `16:9`
- **Idea Engine genre**: `short_60s`
- **Factory profile**: `short`
- **Preferred slide types**: `hero_3d`, `broll_cinematic`, `cinema_clip`, `quote`, `outro_3d`

## Style (summary)
- **Camera**: Wide ощущение через broll zoom 1.05–1.15
- **Light**: Мягкий объём, низкий SFX
- **Materials**: CC0/NASA/local plates only; fail-closed если нет файла
- **Motion**: Медленный Ken Burns; loop cinema_clip осторожно
- **Detail**: Один сильный природный мотив на сцену
- **Color**: Холодная глубина deep_ocean

## Story beats
1. **Hook**: Один кадр природы крупнее человека
2. **Tension**: Погода / время / хрупкость
3. **Release**: Ритм природы возвращается
4. **Finale**: Тихий outro без оверклейма

## Quality
Creative checklist → [`QUALITY.md`](QUALITY.md). Hard gate after render → Media QA (`run_media_qa`, `hard_fails=0` for that MP4). Creative OK ≠ Media QA OK.

## Agent command
1. Read [`STYLE.md`](STYLE.md), [`STORY.md`](STORY.md), [`QUALITY.md`](QUALITY.md).
2. Draft a **valid** Presenter deck (not a fictional JSON):

```powershell
python scripts/agent_video_factory.py "Один кадр природы крупнее человека" --profile short --write
```

Or MCP: `draft_from_prompt` with `genre=short_60s`, then set `theme`/`director_preset` from STYLE (explicit keys win over preset).

3. `deck_doctor` → `preview_stills` (optional) → `render_deck` → `run_media_qa`.
4. If QUALITY fails creatively, revise slides **before** another full render when possible.

See [`docs/guides/AGENT_VIDEO_FACTORY.md`](../../guides/AGENT_VIDEO_FACTORY.md).
