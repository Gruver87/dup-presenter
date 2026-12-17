# Image Studio workability — synthesis (pre v0.1.56)

Runners: `image-studio-workability-RUNNERS.md`  
DeepSeek: `image-studio-workability-deepseek.md`  
Qwen: Ollama fallback (`image-studio-workability-qwen-ollama.md`); DashScope SSL EOF — not used.

## Verdict for ship

Must-fix from DeepSeek addressed in this release:

| Gap | Fix |
|-----|-----|
| Silent paid escalate | `allow_paid` flag + UI checkbox «платный fallback»; `is_paid` in response |
| Touch compose (no Shift) | Gallery button **+ в сборку** |
| Status keys invisible | `/api/art/status` exposes FAL/OpenAI/Poly/HF booleans + `features.compose_multi`; stock msg shows them |
| import-url no UI | URL field + **Импорт URL** |
| Clipboard fail silent | Fallback: path into input + message |
| Delete confirm | Already `confirm()` in JS |

Honest limits kept: Pollinations often 401 without key; compose needs FAL_KEY; no PASS/soak; `ready=false`.

## Not blocking ship

Upscale uses Real-ESRGAN/Lanczos (not ComfyUI) — DeepSeek assumed Comfy for upscale; current path is local Pillow/ESRGAN when available.
