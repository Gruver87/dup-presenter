# Brief — free/local stack for Fail-Closed Nexus director-cut plates

**Date:** 2026-12-14  
**Product:** dup-presenter Nexus reveal (chrome cage · purple neon ring · cyan star core)  
**Constraint:** laptop without discrete GPU preferred; **avoid ZeroGPU one-shot quotas** (LTX/Pollinations already burned).  
**Not PASS / not soak.**

## Goal

Find **GitHub repos + sites** that can help produce director-cut quality **without** waiting a month on free cloud quotas. Prefer:

1. Local/offline or generous free tiers  
2. Composition lock from our 3D still / Blender depth  
3. Image polish (chrome/neon) then optional I2V  

## What we already have (honest)

- Procedural GLB + Remotion `liquid_chrome` (structure improving)  
- `scripts/art_restyler.py` (pollinations / hf_space / comfyui)  
- Blender Cycles CPU stills  
- Best free plate: purple-ring hero (Pollinations) — not chrome-cage lock  
- HF Spaces ZeroGPU exhausted for LTX; Pollinations often 402  

## Candidate repos / stacks (principal pre-scan)

| Repo / project | Why | Risk on laptop no dGPU |
|---|---|---|
| [rupeshs/fastsdcpu](https://github.com/rupeshs/fastsdcpu) | OpenVINO CPU; **FLUX.3 Image Klein int4** claims **image editing** ~8–9 GB RAM, minutes not days | License FLUX Kommunity; quality TBD vs Imagine |
| [openvino-dev-samples/comfyui_openvino](https://github.com/openvino-dev-samples/comfyui_openvino) | ComfyUI on Intel CPU/iGPU/NPU | Warm-up compile; workflow complexity |
| [openvinotoolkit/openvino.genai](https://github.com/openvinotoolkit/openvino.genai) `image2image.py` | Official OV img2img samples | Model conversion effort |
| ComfyUI + Depth ControlNet + IP-Adapter (workflows on setuproll / ComfyUI.org) | Lock 3D silhouette via depth; style via IP-Adapter / hero plate | Needs weights disk + RAM; CPU slow |
| [Lightricks/LTX-Video](https://github.com/Lightricks/LTX-Video) / [Lightricks/LTX-2](https://github.com/Lightricks/LTX-2) | Local I2V (no ZeroGPU) | **Needs CUDA GPU**; Mac MPS forks exist; CPU unrealistic |
| [leejet/stable-diffusion.cpp](https://github.com/leejet/stable-diffusion.cpp) Wan GGUF | Quantized Wan I2V/T2V; CPU possible | Hours per clip; huge RAM |
| [lllyasviel/FramePack](https://github.com/lllyasviel/FramePack) | Practical video diffusion | CUDA / low-VRAM pain; CPU not practical |
| [Tech-Multiverse/4k-ai-video-workflows](https://github.com/Tech-Multiverse/4k-ai-video-workflows) | Wan I2V Comfy on 8 GB laptop | Needs NVIDIA 8 GB; 10–60 min/clip |
| Presenter-local ffmpeg Ken Burns | Already works offline | Motion only, not gear animation |

## Sites / docs (not GitHub)

- https://ltx.io / docs.ltx.io — LTX-2.5 local path  
- https://blog.comfy.org — OpenVINO × ComfyUI  
- https://uselamina.ai/blog/use-3d-models-to-lock-stable-diffusion-product-scenes — depth + IP-Adapter product lock pattern  
- Hugging Face model cards for OpenVINO int4 FLUX Klein  

## Questions for DeepSeek + Qwen

1. Rank top **5** free/local options for our Nexus goal (chrome cage fidelity + neon), given **no discrete GPU**.  
2. What is the **minimum install path** for #1 (disk GB, RAM, wall-clock first image)?  
3. Should we invest in **depth+ControlNet from Blender** before any I2V?  
4. What to **reject** (quota traps, vaporware, Mac-only)?  
5. Concrete next experiment for dup-presenter (`art_restyler` provider or docs only)?  

## Refuse

Invented PASS/soak; claiming Imagine-quality without GPU; recommending ZeroGPU Spaces as primary.
