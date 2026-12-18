# Bounded NLE preview — not CapCut

**Honesty:** scene-level inspect / trim / retime / replace only. `ready=false`. Not a multi-track editor.

## Allowed ops

| Op | Effect |
|----|--------|
| `inspect` | Timeline blocks (start/duration from WAV or word estimate) |
| `trim_slide` | `cinema_clip` single-`src` start/end (same as console clip_edit trim) |
| `retime_slide` | Set slide `duration_sec` in `[1, 120]` |
| `replace_slide_media` | Swap `cinema.src` or `broll.image` under `public/` |

## Forbidden (non-goals)

- Multi-track timeline / freeform composite  
- Effect stacks / CapCut-style marketplace  
- Global `deck.camera` / city FPV  
- Arbitrary keyframe curves  

## CLI

```powershell
python scripts/nle_preview.py inspect --deck decks/saas-product-demo.json
python scripts/nle_preview.py retime_slide --deck decks/x.json --slide s2 --duration-sec 6
python scripts/nle_preview.py retime_slide --deck decks/x.json --slide s2 --duration-sec 6 --write
```

Default is dry (no write). Pass `--write` to persist.

## Console

- `POST /api/nle/preview` `{ "slug": "…" }`  
- `POST /api/nle/op` `{ "slug", "op", "slide_id?", …, "write": false }`  

## MCP

Resource: `dup://docs/nle-boundary` (this file). No MCP tool for the NLE preview itself.
