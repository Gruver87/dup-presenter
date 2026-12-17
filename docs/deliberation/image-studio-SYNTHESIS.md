# Image Studio — synthesis (DeepSeek + Qwen Ollama)

**Runners:** see `image-studio-RUNNERS.md`.  
DashScope qwen-max: SSL EOF — not used. Ollama `qwen2.5:14b` fallback.  
Not PASS / soak. `ready=false`.

## Shipped vs audit P0

| Audit ask (DeepSeek / Qwen) | Status in this pass |
|---|---|
| Dedicated Image Studio tab + drag-drop | Done — nav `06 · Image Studio` |
| Before/after preview | Done (side-by-side; no drag-slider yet) |
| `/api/art/upload` + gallery | Done |
| Stock when Internet ON | Done — `/api/art/stock-search` fail-closed offline |
| Allowlisted URL import | Done — https-only + host allowlist |
| More style presets | Done — dashboard_neon, product_card_wow, ui_glass, dark_saas |
| `/api/art/styles` | Done |
| Strength slider / sidecar JSON / history strip | Deferred |
| `/api/deck/broll` one-click bind | Deferred — clipboard path for now |
| DNS rebinding / redirect hop checks | Deferred — host allowlist + size cap |
| Feature flag IMAGE_STUDIO_ENABLED | Skipped — tab always visible, APIs fail-closed |

## Operator check

```powershell
.\scripts\verify_image_studio.ps1
```

Console: open `http://127.0.0.1:8790` → **06 · Image Studio**.  
Internet OFF → stock/import/cloud restyle refuse. ON → Pexels/Pixabay keys needed for stock.
