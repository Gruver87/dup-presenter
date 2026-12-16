# PROMPT.md — Дача (dacha)

## Mood
Дачный участок: тепло, гроза, быт — documentary pacing, живые stills/b-roll.

## Presenter mapping (required)
- **theme**: `paper_warm` (alt `sunset_orange`)
- **director_preset**: `documentary`
- **aspect**: `16:9`
- **Idea Engine genre**: `case_study`
- **Factory profile**: `lesson`
- **Preferred slide types**: `hero_3d`, `broll_cinematic`, `timeline`, `quote`, `before_after`, `outro_3d`

## Style (summary)
- **Camera**: Ken Burns по stills; медленный drift
- **Light**: Тёплый закатный / пасмурный объём
- **Materials**: Дерево/зелень через broll; без выдуманных GLB грядок
- **Motion**: Медленные fades 18–20f
- **Detail**: Конкретные предметы в callouts (лейка, грядка, туча)
- **Color**: Тёплые охра/зелень paper_warm

## Story beats
1. **Hook**: Утро на участке — план на день
2. **Tension**: Гроза / сорняки / сломанный инструмент
3. **Release**: Соседская помощь или смекалка
4. **Finale**: Вечерний свет, короткая мораль без пафоса

## Quality
Creative checklist → [`QUALITY.md`](QUALITY.md). Hard gate after render → Media QA (`run_media_qa`, `hard_fails=0` for that MP4). Creative OK ≠ Media QA OK.

## Agent command
1. Read [`STYLE.md`](STYLE.md), [`STORY.md`](STORY.md), [`QUALITY.md`](QUALITY.md).
2. Draft a **valid** Presenter deck (not a fictional JSON):

```powershell
python scripts/agent_video_factory.py "Утро на участке — план на день" --profile lesson --write
```

Or MCP: `draft_from_prompt` with `genre=case_study`, then set `theme`/`director_preset` from STYLE (explicit keys win over preset).

3. `deck_doctor` → `preview_stills` (optional) → `render_deck` → `run_media_qa`.
4. If QUALITY fails creatively, revise slides **before** another full render when possible.

See [`docs/guides/AGENT_VIDEO_FACTORY.md`](../../guides/AGENT_VIDEO_FACTORY.md).
