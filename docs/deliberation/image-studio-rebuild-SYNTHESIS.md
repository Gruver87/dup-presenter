# Image Studio rebuild — synthesis (DeepSeek + Qwen)

Honesty: deliberation + local smoke only. **Not PASS / not soak / not audit.**

## What broke (evidence)

UI showed `intent=rebuild · intent=llm:ollama` with an English dashboard brief, then
`Изменено через pollinations` still returned a **portrait**. Root cause is not the
Idea Engine brief — it is the **image path**:

- Pollinations/Fal **Kontext edit** is an identity-preserving *image-edit* model.
- Industry docs (BFL / Replicate Kontext): the source image anchors the subject;
  “transform into a dashboard” still keeps the face.
- Fix: `mode=rebuild` must **not** feed the portrait into Kontext. Use **T2I**
  (`pollinations` text→image) with a full scene prompt (`no people / no portrait`).

## Runners (this machine)

| Runner | Result |
|--------|--------|
| DeepSeek (`DUP_LLM_API_KEY` → api.deepseek.com) | Refine path: **OK** (`source=llm:deepseek`, t2i_prompt ~945 chars). Separate deliberation JSON parse once failed (no object) — not used as PASS. |
| Qwen (Ollama `qwen2.5:14b`) | Deliberation JSON **OK**: `correct_path=T2I`, Kontext fails because it edits existing pixels. |

## Code fix in tree

- `refine_edit_instruction`: DeepSeek → Ollama/Qwen; rebuild emits `t2i_prompt`.
- `edit_image_auto`: if `mode=rebuild` → `generate_rebuild_t2i` (path=`t2i`), skip Kontext.
- Local smoke: `public/uploads/art_rebuild_diag_20261217T235535_df1ecdadbb.png` — **dashboard UI**, not a portrait (AI gibberish labels expected).

## Residual risks

- Free Pollinations T2I quality varies; charts/text often illegible (still a dashboard plate).
- Paid Fal/OpenAI edit remains for **local_edit** (sword/face) only.
- Full “autonomous agent does any task” is out of scope of this Image Studio path — this pack only closes portrait→dashboard fail-closed routing.
