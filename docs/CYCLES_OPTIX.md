# Blender Cycles OptiX / GPU (Windows ops)

**Verdict:** Cycles is already a path tracer. OptiX is **GPU acceleration**, not a new “ray tracing product” and not Unreal Lumen.

## What Presenter already has

- `blender_stage_export.py` / `blender_fpv_scene.py` / `blender_universe_scene.py` — Cycles hero stills & FPV passes.
- Fail-closed when Blender binary is missing; probe via console `/api/status` blender block.

## OptiX on Windows (operator)

1. NVIDIA GPU with OptiX support (RTX recommended) + driver **≥ 575** (per Blender docs; verify on your Blender version).
2. Blender → Edit → Preferences → System → Cycles Render Devices → enable **OptiX** (and tick GPUs).
3. Scene / script path: Device = **GPU Compute** (otherwise Cycles stays on CPU).
4. VRAM is the hard limit; overspill to system RAM is slower but better than silent CPU-only claims.

## Honesty labels

| Claim | Allowed? |
|-------|----------|
| “Cycles path-traced hero stills” | Yes, when Blender Cycles ran |
| “OptiX-accelerated on this machine” | Only after operator enabled OptiX devices |
| “Real-time Unreal / Lumen pipeline” | **No** — out of scope (see PLATFORM_GAP non-goals) |
| “New ray-tracing engine in Presenter” | **No** |

## Soak

No 48h soak is claimed for OptiX toggles. Unit/lab evidence is Blender probe + export exit codes only.
