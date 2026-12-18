# DUP Presenter · Image Studio (global)

Honesty: **ready=false** always. Not PASS / soak.

## Product contract (any task)

Like **InvokeAI / Canva Magic Studio / Ideogram / Fooocus**: the user picks an **operation**, then writes any natural-language goal. The studio must not overfit to «дашборд» or «открытка» — those are examples, not the product.

| Job | When | Needs source? | Engine |
|-----|------|---------------|--------|
| **generate** | New plate from text (card, poster, product, anything) | No (upload ignored) | T2I: Pollinations → Comfy → (paid later) |
| **edit** | Change THIS image (add/remove/restyle subject) | Yes | Kontext edit: Fal / Pollinations / HF / OpenAI / Comfy img2img |
| **ui_redesign** | Console/dashboard → new design system | Yes | Fal iterative full/skin, or Comfy img2img |
| **compose** | Character + object refs → one scene | Yes (+ refs) | Fal Kontext multi |
| **upscale** | Sharper / larger | Yes | Existing upscale path |
| **auto** | Infer job from source + instruction | Optional | Rules below |

### Auto rules (no domain laundry list)

1. No source → **generate**
2. Explicit «из этого / from this» → **edit** (or **ui_redesign** if UI words)
3. UI/console/dashboard redesign words + source → **ui_redesign**
4. «открой/нарисуй/сгенерируй/создай …» without «из этого» → **generate** (even if a leftover PNG is loaded)
5. Compose chips / «собери» → **compose**
6. «чётче / upscale» alone → **upscale**
7. Else with source → **edit** (default for any modification task)

## Bridges (GitHub / APIs we actually call)

| Bridge | Role | Repo / endpoint |
|--------|------|-----------------|
| **ComfyUI** | Local T2I + img2img (no Pollinations logo) | [ComfyUI](https://github.com/comfyanonymous/ComfyUI) — UI select `comfyui` or `только бесплатно` prefers Comfy first |
| **Fal FLUX Kontext** | Instruction edit + multi | `fal-ai/flux-pro/kontext` (+ `/multi`) |
| **Pollinations** | Free T2I + Kontext-ish edit | `image.pollinations.ai` |
| **OpenAI Images** | Paid edits | Images API when `OPENAI_API_KEY` |
| **HF Inference** | Free edit attempt | when token present |
| **InstructDesign pattern** | UI redesign step packs | Inspired by [InstructDesign-Flow](https://github.com/tercumantanumut/InstructDesign-Flow) / Design-System Restyler — prompts in `art_studio.py`, not a mandatory clone |

Optional later (documented, not auto-installed): InvokeAI canvas, Fooocus vary/upscale, BFL FLUX.1-Kontext-dev local.

## API

- `GET /api/art/status` — keys + Comfy probe
- `GET /api/art/ui-presets` — UI redesign packs only
- `GET /api/art/studio` — **operations + bridges catalog**
- `POST /api/art/smart` — `{ instruction, input?, studio_job, ui_preset?, ui_intensity?, style_ref?, allow_paid }`

## Manual vs automatic

- **Manual**: user sets job (Создать / Править / UI / Сборка) then runs Умный путь or Compose.
- **Automatic**: `studio_job=auto` — rules above; LLM refine may enrich prompts but must not flip generate↔edit against the rules.
