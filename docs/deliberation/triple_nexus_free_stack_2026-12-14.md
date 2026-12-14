# Triple — Nexus free/local stack (GitHub + sites)

**Principal synthesis.** Date: 2026-12-14.  
Sources: [brief](nexus_free_stack_brief_2026-12-14.md), [DeepSeek](deepseek_nexus_free_stack_2026-12-14.md), [Qwen](qwen_nexus_free_stack_2026-12-14.md).

## Runners (honest — not Grok Task)

| Role | Runner |
|------|--------|
| DeepSeek | `deepseek-chat` @ `https://api.deepseek.com/v1` (`DUP_LLM_API_KEY`) |
| Qwen | local Ollama `qwen2.5:14b` `/api/generate` (DashScope key present but **not** used this run) |
| Principal | this agent + live GitHub/web scan |

**Not PASS. Not soak. Not 48h.**

## Agreed (DeepSeek ∩ Qwen ∩ principal)

1. **ZeroGPU / Pollinations Spaces — не primary.** Уже сожгли квоты; месяц на одну модель — верно отвергаем.  
2. **Depth из Blender → composition lock до любого I2V.** Оба модели «да»; principal подтверждает (I2V размазывает слабый still).  
3. **Отвергнуть как основной путь без dGPU:** LTX-Video/LTX-2, FramePack, Tech-Multiverse Wan workflows (нужен NVIDIA).  
4. **ffmpeg Ken Burns** — валидный offline fallback (уже в деке как `clip_nexus_hero_kb.mp4`).  

## Rank (principal adopts DeepSeek order; Qwen weaker)

| Rank | Stack | Почему |
|------|--------|--------|
| **1** | **ComfyUI + Depth ControlNet (SDXL) + IP-Adapter** | Лочит клетку по depth; стиль с hero через IP-Adapter; offline |
| **2** | **rupeshs/fastsdcpu** (OpenVINO FLUX Klein int4 edit) | Быстрее на CPU; **качество chrome не доказано** — один пилот-кадр |
| **3** | **comfyui_openvino** | Ускорение #1 на Intel iGPU/NPU, не отдельная стратегия |
| **4** | **stable-diffusion.cpp Wan GGUF** | I2V на CPU возможен, но часы/клип — только после статики |
| **5** | **ffmpeg Ken Burns / 2.5D** | Shipable сегодня |

Qwen поставил fastsdcpu #1 — слишком оптимистично без кадра; оставляем #2 как пилот.

## Минимальный next experiment (один кадр, без I2V)

1. Экспорт **Blender Z-depth** с open Nexus GLB.  
2. Локальный ComfyUI (или FastSDCPU пилот): depth CN + IP-Adapter на `art_nexus_hero.png`.  
3. Критерий: overlay depth vs output (силуэт), chrome/neon читаются.  
4. Лог wall-clock + RAM; без PASS.  
5. Wire в `art_restyler` только после зелёного пилота (`provider` новый или расширенный `comfyui`).

## Refuse

- Imagine-качество «бесплатно на CPU» без доказательства кадром  
- ZeroGPU Spaces как основной конвейер  
- Месяц ожидания квоты  
- Swap Qwen/DeepSeek → Grok Task  

## Next (when user says «продолжай»)

Пилот #1 install path из DeepSeek §Q2 **или** быстрый FastSDCPU edit-кадр — выбрать по RAM ноутбука (16 GB мин для SDXL-CN).
