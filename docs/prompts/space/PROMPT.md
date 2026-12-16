# PROMPT.md — Космос (space)

## Mood
Космос Presenter: quantum_ledger, universe_inside_3d, cinema_cosmos.

## Presenter mapping (required)
- **theme**: `quantum_ledger` (alt `cosmic_radar`)
- **director_preset**: `cinema_cosmos`
- **aspect**: `16:9`
- **Idea Engine genre**: `tech_explainer`
- **Factory profile**: `product`
- **Preferred slide types**: `hero_3d`, `universe_inside_3d`, `protocol_cosmos`, `model_3d`, `kpi`, `outro_3d`

## Style (summary)
- **Camera**: Orbit / universe shots из каталога u0…
- **Light**: Concave warp quantum_ledger + emissive accents
- **Materials**: cyber_crystal / liquid_chrome; GLB must exist
- **Motion**: fade 15f; без выдуманных particle GPU
- **Detail**: Станции/эмблемы с подписями
- **Color**: Ledger purple/cyan quantum_ledger

## Story beats
1. **Hook**: Пустота → точка света / узел сети
2. **Tension**: Масштаб системы давит
3. **Release**: Один понятный слой архитектуры
4. **Finale**: Финальный orbit + бренд

## Quality
Creative checklist → [`QUALITY.md`](QUALITY.md). Hard gate after render → Media QA (`run_media_qa`, `hard_fails=0` for that MP4). Creative OK ≠ Media QA OK.

## Agent command
1. Read [`STYLE.md`](STYLE.md), [`STORY.md`](STORY.md), [`QUALITY.md`](QUALITY.md).
2. Draft a **valid** Presenter deck (not a fictional JSON):

```powershell
python scripts/agent_video_factory.py "Пустота → точка света / узел сети" --profile product --write
```

Or MCP: `draft_from_prompt` with `genre=tech_explainer`, then set `theme`/`director_preset` from STYLE (explicit keys win over preset).

3. `deck_doctor` → `preview_stills` (optional) → `render_deck` → `run_media_qa`.
4. If QUALITY fails creatively, revise slides **before** another full render when possible.

See [`docs/guides/AGENT_VIDEO_FACTORY.md`](../../guides/AGENT_VIDEO_FACTORY.md).
