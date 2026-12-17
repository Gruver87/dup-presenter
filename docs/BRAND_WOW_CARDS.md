# Brand WOW cards (Presenter local path)

Movie-poster style product cards via **local ComfyUI** + sharp typography overlay.

**Not** Cursor `GenerateImage`. **Not** PASS / soak / audit.

## Cost honesty

| Path | Cost |
|------|------|
| `--provider comfyui` (default) + `--offline-only` | Local GPU only ($0 egress). Needs ComfyUI on `127.0.0.1:8188` + checkpoint. |
| `--provider pollinations` | Public network; rate limits / third-party terms. **Refused** under `--offline-only`. |
| Cursor `GenerateImage` / Grok Imagine | Separate subscription burn — **not this script**. Warn before using those. |

## Commands

```powershell
# Probe (no generation)
python scripts/brand_wow_cards.py --dry-run --json

# List products
python scripts/brand_wow_cards.py --list

# One card — local ComfyUI (fail-closed if Comfy down)
python scripts/brand_wow_cards.py --id dup-forkcast --offline-only

# All catalog cards
python scripts/brand_wow_cards.py --all --offline-only

# Typography only on an existing hero still (e.g. prior GenerateImage art)
python scripts/brand_wow_cards.py --id dup-forkcast --layout-only --from-image path\to\hero.png
```

Outputs: `public/cinema/product_emblems/card-<id>.png`  
Catalog: `data/brand_wow_catalog.json`  
Builder: `scripts/brand_wow_cards.py` (txt2img helper in `scripts/comfyui_bridge.py`)

## Setup ComfyUI

1. Install [ComfyUI](https://github.com/comfyanonymous/ComfyUI) locally.
2. Place a checkpoint (default name `sd_xl_base_1.0.safetensors` — override with `--ckpt`).
3. Start on loopback: `http://127.0.0.1:8188` (or set `DUP_COMFYUI_URL`).
4. Re-run with `--offline-only`.

Remote Comfy hosts are **refused** (loopback-only adapter).
