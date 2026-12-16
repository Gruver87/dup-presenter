# PROMPT.md — Город (city)

## Mood
Городской ритм: экраны, UI, неон — device_showcase и bento.

## Presenter mapping (required)
- **theme**: `neon_cyber` (alt `mono_graphite`)
- **director_preset**: `news_flash`
- **aspect**: `16:9`
- **Idea Engine genre**: `news_digest`
- **Factory profile**: `changelog`
- **Preferred slide types**: `stat_burst`, `device_showcase`, `screen_split`, `bento_grid`, `timeline`, `outro_3d`

## Style (summary)
- **Camera**: Tilt device mockups; быстрые wipes
- **Light**: Неон + контраст UI
- **Materials**: Реальные скрины под public/; не сток-фейки
- **Motion**: wipe 8–12f, sfx on
- **Detail**: Читаемые URL/UI callouts
- **Color**: Neon cyan/magenta neon_cyber

## Story beats
1. **Hook**: Город просыпается цифрой/экраном
2. **Tension**: Пробки / шум / перегруз интерфейсов
3. **Release**: Один ясный маршрут через хаос
4. **Finale**: Ночной skyline + CTA

## Quality
Creative checklist → [`QUALITY.md`](QUALITY.md). Hard gate after render → Media QA (`run_media_qa`, `hard_fails=0` for that MP4). Creative OK ≠ Media QA OK.

## Agent command
1. Read [`STYLE.md`](STYLE.md), [`STORY.md`](STORY.md), [`QUALITY.md`](QUALITY.md).
2. Draft a **valid** Presenter deck (not a fictional JSON):

```powershell
python scripts/agent_video_factory.py "Город просыпается цифрой/экраном" --profile changelog --write
```

Or MCP: `draft_from_prompt` with `genre=news_digest`, then set `theme`/`director_preset` from STYLE (explicit keys win over preset).

3. `deck_doctor` → `preview_stills` (optional) → `render_deck` → `run_media_qa`.
4. If QUALITY fails creatively, revise slides **before** another full render when possible.

See [`docs/guides/AGENT_VIDEO_FACTORY.md`](../../guides/AGENT_VIDEO_FACTORY.md).
