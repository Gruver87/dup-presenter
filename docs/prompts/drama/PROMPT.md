# PROMPT.md — Драма (drama)

## Mood
Человеческая ставка: documentary, quote, cinema_stage диалог.

## Presenter mapping (required)
- **theme**: `deep_ocean` (alt `paper_warm`)
- **director_preset**: `documentary`
- **aspect**: `16:9`
- **Idea Engine genre**: `case_study`
- **Factory profile**: `lesson`
- **Preferred slide types**: `hero_3d`, `quote`, `cinema_stage`, `before_after`, `timeline`, `outro_3d`

## Style (summary)
- **Camera**: Closeup / over_shoulder
- **Light**: Мягкий объём, dramatic lighting на stage
- **Materials**: Актёры starter; эмоции serious/happy sparingly
- **Motion**: Длинные fades 18–22f
- **Detail**: Короткие правдивые реплики
- **Color**: Глубокий deep_ocean / тёплый paper_warm

## Story beats
1. **Hook**: Личный выбор / цена
2. **Tension**: Конфликт ценностей
3. **Release**: Признание правды
4. **Finale**: Тихий outro без морализаторства

## Quality
Creative checklist → [`QUALITY.md`](QUALITY.md). Hard gate after render → Media QA (`run_media_qa`, `hard_fails=0` for that MP4). Creative OK ≠ Media QA OK.

## Agent command
1. Read [`STYLE.md`](STYLE.md), [`STORY.md`](STORY.md), [`QUALITY.md`](QUALITY.md).
2. Draft a **valid** Presenter deck (not a fictional JSON):

```powershell
python scripts/agent_video_factory.py "Личный выбор / цена" --profile lesson --write
```

Or MCP: `draft_from_prompt` with `genre=case_study`, then set `theme`/`director_preset` from STYLE (explicit keys win over preset).

3. `deck_doctor` → `preview_stills` (optional) → `render_deck` → `run_media_qa`.
4. If QUALITY fails creatively, revise slides **before** another full render when possible.

See [`docs/guides/AGENT_VIDEO_FACTORY.md`](../../guides/AGENT_VIDEO_FACTORY.md).
