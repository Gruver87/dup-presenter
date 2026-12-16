# QUALITY.md — Фантастика (fantasy)

## Creative checklist (before / while drafting)

### Good
- Camera / motion: Медленный orbit / push-in; избегать статичного hero без follow-up
- Light: Высокий контраст, rim light, цветовые акценты theme
- Materials / assets: material_preset cyber_crystal или neon_glass на model_3d / universe
- Motion / transitions: Плавный fade 12–15f; без GPU particle-систем
- Detail: 1–2 сильных визуала на сцену; не пустой фон
- Color / theme: deck uses `aurora_purple` (or alt `quantum_ledger`)
- Sound: TTS voice present; music ducked; not silent unless intentional horror pause then resolve

### Bad (revise deck JSON — do not spam full re-renders)
- Static single still as entire video with no motion/transitions
- Flat lighting / wrong theme for this mood
- Missing or invented assets (`cinema.src` / GLB must exist — fail-closed)
- Empty slides / placeholder lorem
- Grey default look when STYLE asked for a strong palette
- No `voice_text` / silent deck by accident

## Hard gate (after render)

Creative checklist **does not** replace Media QA.

```powershell
# after draft/master MP4 exists
python scripts/agent_video_factory.py --media-qa <slug>
# or MCP run_media_qa
```

Ship only when Media QA reports `ok` and `hard_fails=0` **for that file**.

## Rule
If any **Bad** item is true → fix the deck. If Media QA fails → fix audio/video issues and re-run QA — do not relabel failure as success.
