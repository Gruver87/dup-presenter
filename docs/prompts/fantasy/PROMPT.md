# PROMPT.md — Фантастика (fantasy)

## Mood
Волшебный / sci-fi мир без фейковых GLB: 3D-герой, кинематографичный b-roll, космос Presenter.

## Presenter mapping (required)
- **theme**: `aurora_purple` (alt `quantum_ledger`)
- **director_preset**: `cinema_cosmos`
- **aspect**: `16:9`
- **Idea Engine genre**: `tech_explainer`
- **Factory profile**: `product`
- **Preferred slide types**: `hero_3d`, `broll_cinematic`, `cinema_clip`, `universe_inside_3d`, `quote`, `outro_3d`

## Style (summary)
- **Camera**: Медленный orbit / push-in; избегать статичного hero без follow-up
- **Light**: Высокий контраст, rim light, цветовые акценты theme
- **Materials**: material_preset cyber_crystal или neon_glass на model_3d / universe
- **Motion**: Плавный fade 12–15f; без GPU particle-систем
- **Detail**: 1–2 сильных визуала на сцену; не пустой фон
- **Color**: Фиолетово-бирюзовая палитра aurora_purple / quantum_ledger

## Story beats
1. **Hook**: Странный артефакт меняет правила мира
2. **Tension**: Силы мира сжимаются вокруг героя
3. **Release**: Цена силы становится ясной
4. **Finale**: Новый баланс — коротко и честно

## Quality
Creative checklist → [`QUALITY.md`](QUALITY.md). Hard gate after render → Media QA (`run_media_qa`, `hard_fails=0` for that MP4). Creative OK ≠ Media QA OK.

## Agent command
1. Read [`STYLE.md`](STYLE.md), [`STORY.md`](STORY.md), [`QUALITY.md`](QUALITY.md).
2. Draft a **valid** Presenter deck (not a fictional JSON):

```powershell
python scripts/agent_video_factory.py "Странный артефакт меняет правила мира" --profile product --write
```

Or MCP: `draft_from_prompt` with `genre=tech_explainer`, then set `theme`/`director_preset` from STYLE (explicit keys win over preset).

3. `deck_doctor` → `preview_stills` (optional) → `render_deck` → `run_media_qa`.
4. If QUALITY fails creatively, revise slides **before** another full render when possible.

See [`docs/guides/AGENT_VIDEO_FACTORY.md`](../../guides/AGENT_VIDEO_FACTORY.md).
