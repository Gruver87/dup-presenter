# PROMPT.md — Комедия (comedy)

## Mood
Лёгкий ритм, versus и punchy shorts — без клоунского GPU.

## Presenter mapping (required)
- **theme**: `cyber_magenta` (alt `sunset_orange`)
- **director_preset**: `fast_shorts`
- **aspect**: `9:16`
- **Idea Engine genre**: `versus_battle`
- **Factory profile**: `short`
- **Preferred slide types**: `stat_burst`, `versus_split`, `cinema_stage`, `quote`, `outro_3d`

## Style (summary)
- **Camera**: Close-up / over_shoulder на cinema_stage
- **Light**: Яркий studio_3point / neon_studio
- **Materials**: Стартовые actors nova/atlas — без фотореал GPU
- **Motion**: slide 10f, sfx louder
- **Detail**: Короткие реплики turns[]
- **Color**: Magenta punch cyber_magenta

## Story beats
1. **Hook**: Абсурдная претензия в одну строку
2. **Tension**: Эскалация спора A vs B
3. **Release**: Твист / punchline
4. **Finale**: Быстрый CTA

## Quality
Creative checklist → [`QUALITY.md`](QUALITY.md). Hard gate after render → Media QA (`run_media_qa`, `hard_fails=0` for that MP4). Creative OK ≠ Media QA OK.

## Agent command
1. Read [`STYLE.md`](STYLE.md), [`STORY.md`](STORY.md), [`QUALITY.md`](QUALITY.md).
2. Draft a **valid** Presenter deck (not a fictional JSON):

```powershell
python scripts/agent_video_factory.py "Абсурдная претензия в одну строку" --profile short --write
```

Or MCP: `draft_from_prompt` with `genre=versus_battle`, then set `theme`/`director_preset` from STYLE (explicit keys win over preset).

3. `deck_doctor` → `preview_stills` (optional) → `render_deck` → `run_media_qa`.
4. If QUALITY fails creatively, revise slides **before** another full render when possible.

See [`docs/guides/AGENT_VIDEO_FACTORY.md`](../../guides/AGENT_VIDEO_FACTORY.md).
