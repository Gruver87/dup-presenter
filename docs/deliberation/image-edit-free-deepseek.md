# DUP Presenter Image Studio — EDIT pipeline (local PNG → edited PNG)

Scope reminder: this is **instruction EDIT of an existing local PNG** (change background, add sword in hands, keep same character). Not T2I from scratch. ComfyUI is OFF, no CUDA. `FAL_KEY` and `OPENAI_API_KEY` are present. Pollinations free GET T2I currently ignores the input image (bug). Sidebar internet is fail-closed. `localhost:8790` serves `public/uploads/` but remote APIs cannot fetch `127.0.0.1`.

---

## 1) Free / freemium EDIT backends that accept local file upload OR data-URI (ranked)

Ranking criteria: (a) accepts the image bytes directly (multipart or data-URI), (b) free tier usable without card, (c) instruction-following quality for "keep character, change background, add sword", (d) works from a browser/Node client on this PC without CUDA.

| # | Backend | Transport | Free? | Notes |
|---|---------|-----------|-------|-------|
| 1 | **Pollinations image edit (multipart)** | `POST https://image.pollinations.ai/prompt/{prompt}` with `image` file part | Free, no key | The GET T2I path ignores the image today — that's the bug. The **multipart POST** path is the one that actually carries the reference image. Treat as primary free path; verify per-request that the response is not just a fresh T2I (see §5). |
| 2 | **Hugging Face Inference / Spaces (img2img, instruction edit)** | `POST https://api-inference.huggingface.co/models/{repo}` (binary body) or Space `gradio_client` | Free tier w/ HF token; Spaces free | Instruction-edit models (e.g. InstructPix2Pix-style, Kontext-small mirrors, Qwen-Image-Edit demos) exist as Spaces. Rate-limited, cold-start, and Spaces can sleep — treat as best-effort. |
| 3 | **Replicate free-ish models** | `POST https://api.replicate.com/v1/predictions` with `input.image` as data-URI | Paid per-run, but some models have free trial credits | Not truly free; keep behind `paid` picker. Useful as a second paid fallback if Fal is down. |
| 4 | **Fal Kontext (paid)** | `POST https://fal.run/fal-ai/flux-pro/kontext` with `image_url` = data-URI | Paid (`FAL_KEY`) | Best instruction-edit quality on this box. Data-URI works because Fal accepts inline base64 — no need to expose `127.0.0.1`. |
| 5 | **OpenAI `images/edits` (paid)** | `POST https://api.openai.com/v1/images/edits` multipart | Paid (`OPENAI_API_KEY`) | Good for "change background" style edits; weaker at "keep exact character + add object in hands". Use as paid fallback #2. |

**Free-first chain (honest):**
`Pollinations multipart edit` → (on 4xx/5xx/timeout/empty) → `HF Space img2img` → (if user allows paid) → `Fal Kontext` → `OpenAI images/edits`.

Never silently escalate to paid. The picker (`auto|free|paid`) decides; `auto` = free chain only, paid requires explicit `paid` or a user-confirmed prompt.

---

## 2) Concrete API shapes

### 2.1 Pollinations — multipart edit (the fix for the GET bug)

The GET endpoint `https://image.pollinations.ai/prompt/{prompt}` is T2I and ignores any image. The edit path is a **POST with multipart form**:

```http
POST https://image.pollinations.ai/prompt/{urlencoded_prompt}
Content-Type: multipart/form-data; boundary=----dup

------dup
Content-Disposition: form-data; name="image"; filename="input.png"
Content-Type: image/png

<PNG bytes>
------dup
Content-Disposition: form-data; name="model"

kontext
------dup
Content-Disposition: form-data; name="seed"

<optional int>
------dup--
```

Client (Node, no extra deps beyond `fetch` + `FormData`):

```js
const fd = new FormData();
fd.append("image", new Blob([pngBytes], { type: "image/png" }), "input.png");
fd.append("model", "kontext");
const r = await fetch(
  `https://image.pollinations.ai/prompt/${encodeURIComponent(instruction)}`,
  { method: "POST", body: fd, signal: AbortSignal.timeout(60_000) }
);
if (!r.ok) throw new Error(`pollinations ${r.status}`);
const out = Buffer.from(await r.arrayBuffer());
```

Guard: if `out` is byte-identical to a known T2I response shape (e.g. no `image` part honored), surface "free edit unavailable" rather than pretending success. Do **not** claim the GET bug is fixed until the multipart path is verified end-to-end on this PC.

### 2.2 OpenAI `images/edits`

```http
POST https://api.openai.com/v1/images/edits
Authorization: Bearer $OPENAI_API_KEY
Content-Type: multipart/form-data; boundary=----dup

------dup
Content-Disposition: form-data; name="image"; filename="input.png"
Content-Type: image/png

<PNG bytes>
------dup
Content-Disposition: form-data; name="prompt"

Keep the same character. Change background to <X>. Add a sword in their hands.
------dup
Content-Disposition: form-data; name="model"

gpt-image-1
------dup
Content-Disposition: form-data; name="size"

1024x1024
------dup--
```

Response: `{ data: [{ b64_json }] }` (or `url`). Decode `b64_json` → save to `public/uploads/`.

### 2.3 HF Space img2img (gradio_client shape)

```python
from gradio_client import Client, handle_file
c = Client("black-forest-labs/FLUX.1-Kontext-Dev")  # example Space
out = c.predict(
    image=handle_file("/abs/path/input.png"),
    prompt="Keep the same character. Change background to <X>. Add a sword in their hands.",
    api_name="/infer",
)
```

From Node, either shell out to a tiny Python helper or call the Space's `/gradio_api/call/{api_name}` REST endpoint with `{"data": [{"path": "<data-URI or uploaded file>"}, "<prompt>"]}`. Spaces accept data-URI in the `path` field for many demos; if not, upload to the Space's `/upload` first. Cold-start can take 30–90 s — set a generous timeout and a "warming up" UI state.

### 2.4 Fal Kontext (paid)

```http
POST https://fal.run/fal-ai/flux-pro/kontext
Authorization: Key $FAL_KEY
Content-Type: application/json

{
  "prompt": "Keep the same character. Change background to <X>. Add a sword in their hands.",
  "image_url": "data:image/png;base64,<...>",
  "num_images": 1,
  "output_format": "png"
}
```

`image_url` accepts a data-URI, so no need to expose `127.0.0.1`. Response: `{ images: [{ url }] }` — download and save.

---

## 3) UX

**Gallery (Save / Delete)**
- Every successful edit writes to `public/uploads/<uuid>.png` and appends a row to `gallery.json` (or SQLite) with `{id, createdAt, provider, instruction, sourceId, outputPath}`.
- **Save** = explicit button; auto-save is off by default so failed/paid runs don't pollute the gallery.
- **Delete** = soft-delete row + unlink file; confirm dialog; never delete outside `public/uploads/` (see §4).
- Show provider badge on each card (`free:pollinations`, `free:hf`, `paid:fal`, `paid:openai`) so the user can see what cost money.

**Provider picker: `auto | free | paid`**
- `auto` (default): free chain only. If all free backends fail, show "Free edit unavailable — switch to Paid?" with an explicit button. Never auto-charge.
- `free`: same as `auto` but hard-fails with a clear message instead of offering paid.
- `paid`: tries Fal first, then OpenAI. Shows estimated cost hint before running.
- Persist the choice in `localStorage`; show it in the header.

**Russian instruction field**
- Label: `Инструкция (по-русски)`.
- Placeholder: `Например: «Оставь того же персонажа, поменяй фон на ночной город, добавь меч в руки»`.
- Do **not** translate client-side before sending — send the Russian text as-is; Kontext/Pollinations/OpenAI handle RU prompts. If a backend rejects RU, show the raw error, don't silently rewrite the user's instruction.
- Keep the original PNG visible next to the result (before/after slider) so "same character" can be eyeballed.

---

## 4) Security

**Uploads allowlist**
- Accept only `image/png`, `image/jpeg`, `image/webp` by **magic bytes**, not by `Content-Type` header or extension.
- Max size (e.g. 8 MB) enforced before buffering.
- Re-encode through `sharp` (or `pngjs`) to strip EXIF and normalize; reject if decode fails.
- Store under `public/uploads/<uuid>.<ext>` — never trust the client filename. Keep the original filename only as metadata.

**Delete path traversal**
- Delete endpoint takes an **id**, not a path. Resolve `id → row.outputPath` server-side.
- Before `unlink`, assert `path.resolve(outputPath).startsWith(path.resolve("public/uploads") + path.sep)`.
- Reject any `id` containing `/`, `\`, `..`, or null bytes. Return 404 for unknown ids (don't leak existence).
- Same guard on the static file server: `express.static` with `dotfiles: "deny"` and a root pinned to `public/uploads`.

**`offline_only`**
- A single boolean in config. When `true`:
  - Sidebar internet is forced OFF (fail-closed).
  - All provider calls short-circuit with `{ error: "offline_only" }` before any `fetch`.
  - The provider picker shows only `free` (local) and disables `paid`.
- When sidebar internet is OFF but `offline_only` is false, still block outbound calls — the sidebar toggle is the source of truth, and it's fail-closed.
- Log every blocked attempt with reason (`offline_only`, `sidebar_off`, `no_key`) so the user can see why nothing happened.

**Keys**
- `FAL_KEY` and `OPENAI_API_KEY` stay server-side only; never sent to the browser. The picker only sends `provider: "fal" | "openai"`, the server attaches the key.

---

## 5) What NOT to promise

- **Do not claim the Pollinations GET bug is fixed.** The GET endpoint still ignores the image; only the multipart POST path is a candidate fix, and it must be verified per-request. If the response looks like a fresh T2I (different character, no sword), surface "free edit did not honor the input image" — don't save it as a success.
- **Do not promise "same character" is guaranteed.** Instruction-edit models drift; the before/after slider is the honest UI. No "identity preserved" badge.
- **Do not promise free tier is always available.** Pollinations and HF Spaces rate-limit, cold-start, and sleep. The free chain can fail; the honest fallback is the paid prompt, not a silent charge.
- **Do not promise paid cost estimates are exact.** Show a range or "may incur cost"; Fal/OpenAI pricing changes.
- **Do not promise `localhost:8790` is reachable by remote APIs.** It isn't. All remote calls must send bytes (multipart or data-URI). Any code path that passes `http://127.0.0.1:8790/...` to a remote API is a bug.
- **Do not promise offline mode still edits.** `offline_only` blocks all remote providers; with ComfyUI OFF and no CUDA, there is no local edit backend. Offline = view gallery only.
- **Do not claim PASS/soak.** This document describes wiring and guards; it is not a test result.