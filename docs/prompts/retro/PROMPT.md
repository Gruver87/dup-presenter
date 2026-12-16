# PROMPT.md — Ретро (retro)

## Mood
Ностальгия: тёплый paper/sunset, хронология, цитаты эпохи.

## Presenter mapping (required)
- **theme**: `sunset_orange` (alt `paper_warm`)
- **director_preset**: `documentary`
- **aspect**: `16:9`
- **Idea Engine genre**: `case_study`
- **Factory profile**: `lesson`
- **Preferred slide types**: `hero_3d`, `timeline`, `broll_cinematic`, `quote`, `before_after`, `outro_3d`

## Style (summary)
- **Camera**: Slow push на архивные stills
- **Light**: Тёплый закат, мягкие тени
- **Materials**: Сканы/фото под public/; grade cinema_warm на cinema_clip
- **Motion**: Длинные fades
- **Detail**: Даты и факты на timeline
- **Color**: Sunset amber / paper cream

## Story beats
1. **Hook**: Предмет из прошлого крупным планом
2. **Tension**: Тогда vs сейчас
3. **Release**: Что сохранило ценность
4. **Finale**: Тёплая точка / без «раньше было лучше»-клише

## Quality
Creative checklist → [`QUALITY.md`](QUALITY.md). Hard gate after render → Media QA (`run_media_qa`, `hard_fails=0` for that MP4). Creative OK ≠ Media QA OK.

## Agent command
1. Read [`STYLE.md`](STYLE.md), [`STORY.md`](STORY.md), [`QUALITY.md`](QUALITY.md).
2. Draft a **valid** Presenter deck (not a fictional JSON):

```powershell
python scripts/agent_video_factory.py "Предмет из прошлого крупным планом" --profile lesson --write
```

Or MCP: `draft_from_prompt` with `genre=case_study`, then set `theme`/`director_preset` from STYLE (explicit keys win over preset).

3. `deck_doctor` → `preview_stills` (optional) → `render_deck` → `run_media_qa`.
4. If QUALITY fails creatively, revise slides **before** another full render when possible.

See [`docs/guides/AGENT_VIDEO_FACTORY.md`](../../guides/AGENT_VIDEO_FACTORY.md).
