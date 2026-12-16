# QUALITY.md — Комедия (comedy)

## Creative checklist (before / while drafting)

### Good
- Camera / motion: Close-up / over_shoulder на cinema_stage
- Light: Яркий studio_3point / neon_studio
- Materials / assets: Стартовые actors nova/atlas — без фотореал GPU
- Motion / transitions: slide 10f, sfx louder
- Detail: Короткие реплики turns[]
- Color / theme: deck uses `cyber_magenta` (or alt `sunset_orange`)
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
