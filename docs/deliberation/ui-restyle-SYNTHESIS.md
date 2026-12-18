# UI screenshot restyle — synthesis

{
  "honesty": "Deliberation only — not PASS / soak.",
  "web_refs": [
    "Design-System Restyler (Devpost): iterative fal-ai/flux-kontext/dev steps",
    "Layer/WaveSpeed Kontext: Keep [layout]. Change [style]. guidance 2.5-4.5",
    "ComfyUI img2img: denoise ~0.45-0.65; Canny ControlNet optional"
  ],
  "implement_in_presenter": [
    "Multi-step Fal UI restyle (colors → glass → accents)",
    "guidance_scale on Fal edit payload",
    "Comfy start helper + header chip when OFF"
  ],
  "runners": {
    "deepseek": {
      "ok": true,
      "runner": "deepseek-chat @ api.deepseek.com",
      "error": null
    },
    "qwen": {
      "ok": true,
      "runner": "Ollama qwen2.5:14b",
      "error": null
    }
  }
}

## DeepSeek
```json
{
  "ok": true,
  "runner": "deepseek-chat @ api.deepseek.com",
  "json": {
    "root_cause": "Single-pass Kontext edit at default guidance/strength is too conservative: it preserves source pixel structure and palette, so 'modern style' is interpreted as a mild retouch rather than a restyle. Screenshot UIs also have high-frequency text/grid structure that img2img models anchor to, and absent a keep-layout clause the model splits the difference between fidelity and restyle.",
    "recommended_pipeline": [
      "Step 0 — Segment the screenshot: identify chrome (nav, cards, tables, buttons) vs. content, and lock the layout grid before editing.",
      "Step 1 — Single-element Kontext restyle: crop one region (e.g. top nav + primary card) and prompt ONE change at a time ('apply a modern flat design system, neutral slate surfaces, 8px radii, subtle 1px borders') with an explicit layout-preservation clause; guidance 3.0–4.0, 2–4 steps.",
      "Step 2 — Color/style transfer pass: run a second Kontext step on the output using a palette/style reference image or color-token text to force the new token set (dark-slate bg, indigo accent) so colors actually shift.",
      "Step 3 — Repeat per region (sidebar, table, modals), then composite back onto the locked grid.",
      "Step 4 — Structure guard: before accepting, run a Canny/edge ControlNet img2img pass (denoise 0.45–0.55) or edge-diff check so text blocks, alignment and hit targets don't drift; regenerate any region whose edge IoU drops.",
      "Step 5 — Final polish: upscale + text-sharpening pass, then human QA against a checklist (contrast, spacing scale, component consistency)."
    ],
    "fal_params": {
      "endpoint_hint": "fal-ai/flux-pro/kontext (iterative: 1 cropped region + 1 style/color step per iteration; guidance mid-range, low step count per call)",
      "guidance_scale": 3.5,
      "steps_count": 3
    },
    "comfy_params": {
      "denoise": 0.55,
      "need_controlnet": true
    },
    "prompt_template_en": "Restyle this dashboard screenshot into a modern design system while preserving the exact layout, grid, component positions, and all text content verbatim. Change ONLY visual styling: flat surfaces, neutral slate background (#0F172A or #F8FAFC per theme), one indigo accent (#4F46E5), 8px corner radii, 1px subtle borders, soft 2-level elevation, 8px spacing scale, clean sans-serif type hierarchy. Do not move, add, remove, or resize any element; do not alter labels, numbers, or icons. Output the same composition with modern styling applied.",
    "honesty": "not PASS"
  }
}
```

## Qwen
```json
{
  "ok": true,
  "runner": "Ollama qwen2.5:14b",
  "json": {
    "root_cause": "User requests modernization of a console/dashboard screenshot with minimal changes to layout.",
    "recommended_pipeline": [
      "step",
      "Design-System Restyler",
      "Layer/WaveSpeed",
      "ComfyUI img2img denoise"
    ],
    "fal_params": {
      "endpoint_hint": "modern_ui_style",
      "guidance_scale": 2.5,
      "steps_count": 4.5
    },
    "comfy_params": {
      "denoise": 0.55,
      "need_controlnet": true
    },
    "prompt_template_en": "Transform the given console/dashboard screenshot into a more modern and sleek design, maintaining the original layout and functionality. Enhance the color scheme and overall aesthetics to align with contemporary UI trends.",
    "honesty": "not PASS"
  }
}
```
