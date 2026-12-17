# Image Studio free-first EDIT — synthesis

Sources: `image-edit-free-deepseek.md` (DeepSeek), `image-edit-free-qwen-ollama.md` (Ollama qwen2.5:14b). DashScope qwen-max: SSL EOF — not used. See `image-edit-free-RUNNERS.md`.

## Decisions shipped

1. **Edit ≠ restyle.** `/api/art/edit` → `edit_image_auto` (instruction edit of the current PNG). Restyle stays T2I/preset.
2. **Provider chain:** `pollinations` → `hf` → `openai` → `fal`. Picker: `auto | free | pollinations | hf | openai | fal`.
3. **Save / Delete:** `/api/art/save` → `art_saved_*`; `/api/art/delete` only `art_/comfy_/brand_*` under `public/uploads/`.
4. **Bytes out, not localhost URLs.** Multipart / data-URI only — remote APIs cannot fetch `127.0.0.1:8790`.
5. **Honesty:** Pollinations edit now often returns HTTP 401 without `POLLINATIONS_API_KEY` (enter.pollinations.ai). Free path is best-effort; paid Fal/OpenAI remain working fallbacks. No PASS / soak.

## Live checks (this session)

- Unit: `test_art_studio.py` 13 OK.
- Direct Fal Kontext edit of `art_cyber_mage.png` → `art_edit_mage-fal-direct_*.png` OK.
- Free-only via console: Pollinations 401 + HF DNS/rate — refused honestly.
- Secret-guard: shared `OPENAI_API_KEY`/`DASHSCOPE_API_KEY` value no longer blocks OpenAI auth (alias-aware binding).

## Not promised

- Same character identity guaranteed.
- Pollinations free without key.
- Offline edit without ComfyUI/CUDA.
