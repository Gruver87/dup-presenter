# Image Studio · UI redesign (Comfy + Fal)

Honesty: **not PASS / soak**. Local Comfy is optional; without it Studio uses Pollinations/Fal.

## Studio jobs (industry: Canva Magic Studio / Ideogram / InstructDesign)

| Job | What you do | What runs |
|-----|-------------|-----------|
| **Создать** (`generate`) | Text → new plate (открытка, постер) | T2I; leftover uploads ignored |
| **Править** (`edit`) | Change uploaded PNG | img2img / Fal / OpenAI edit |
| **UI редизайн** (`ui_redesign`) | Console/dashboard → new design | Fal iterative full/skin |
| **Сборка** (`compose`) | Character + refs | Fal Kontext multi |

«Открытка к Новому году» with a leftover console PNG → **generate/rebuild**, not UI restyle.

UI intensity (only `ui_redesign`):

- **Полный редизайн** — new layout + widgets
- **Только скин** — layout-locked tokens

Presets: `kpi_enterprise`, `cyber_command`, `soft_peach`, `glass_violet`, `neo_brutal`, `nord_minimal`  
API: `GET /api/art/ui-presets` · smart body: `studio_job`, `ui_preset`, `ui_intensity`, `style_ref`

## ComfyUI (local GPU)

UI restyle needs **img2img**. ComfyUI is the best free local option when GPU/checkpoint exist. Header chip `ComfyUI: OFF` means nothing on `127.0.0.1:8188`.

```powershell
cd D:\DUP_Projects\dup-presenter
$env:COMFYUI_ROOT = "D:\ComfyUI"   # if Comfy lives elsewhere
.\scripts\start_comfyui.ps1
python -c "import sys; sys.path.insert(0,'scripts'); from comfyui_adapter import probe_comfyui; print(probe_comfyui())"
```

Expect `"available": true`. Refresh Studio → `ComfyUI: ON`.

## Without Comfy

Enable **платный fallback** → smart router uses **iterative Fal Kontext** (`full` or `skin`). Still not PASS.
