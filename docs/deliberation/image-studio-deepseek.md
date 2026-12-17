# Image Studio — DUP Presenter Console Upgrade

## 1) Top-project patterns → Presenter mapping

| Pattern (Canva / Figma / Midjourney-lite) | Presenter implementation |
|---|---|
| **Single canvas, side rail** (Canva) | Left rail = source picker (Upload / Stock / URL), center = before/after split, right rail = style preset + strength slider. No modal chains. |
| **Before/after slider** (Figma compare, Midjourney "Vary") | Draggable divider on same canvas; both images served from `/public/uploads` with cache-bust hash. Toggle button for mobile (stacked). |
| **Preset chips with thumbnails** (Canva styles, MJ style refs) | Render `art_restyler.STYLE_PRESETS` as chips; each chip shows a 64px sample rendered once and cached. Selected chip = single source of truth for `style_id`. |
| **"Regenerate" not "Retry"** (MJ) | Button label `Regenerate`; keeps seed + params visible; new output gets new filename, old stays in history strip (last 5). |
| **Source provenance badge** (Figma "linked" icon) | Badge on canvas: `local upload` / `stock:pexels` / `url:host`. Drives offline behavior and audit log. |
| **Non-destructive edit stack** (Figma) | Store `{source_ref, style_id, strength, engine, seed}` as JSON sidecar next to output; UI can re-open and re-run. Never overwrite source. |
| **Engine picker with cost/latency hint** (MJ fast/relax) | Segmented control: `ComfyUI (local)` / `Pollinations (cloud)` / `HF Space`. Cloud options disabled + tooltip when Internet OFF. |
| **"Send to…"** (Canva) | `Use as broll_cinematic plate` button → writes `{asset_id, kind:"broll_cinematic", source:"image_studio"}` into deck's broll slot. |
| **Empty-state with 3 doors** (Canva home) | Upload dropzone / Stock search / Paste URL — three equal cards, no hidden tabs. |

---

## 2) Minimal P0 API + UI checklist (ship this week)

### API (extend existing, don't fork)

- **`POST /api/art/restyle`** — add fields:
  - `source: { kind: "upload" | "stock" | "url", ref: string }`
  - `style_id: string` (validated against `STYLE_PRESETS` keys)
  - `strength: number` (0.1–1.0, clamp server-side)
  - `engine: "comfyui" | "pollinations" | "hf_space"`
  - `offline_only: boolean` (see §3)
  - Response: `{ asset_id, before_url, after_url, engine, seed, params_hash }`
- **`POST /api/art/import-url`** — new, thin: validates URL against allowlist (§3), fetches with size cap, stores to `/public/uploads/_src/<hash>.<ext>`, returns `{ source_ref }`. Restyle then references `source_ref`.
- **`GET /api/art/stock?q=`** — proxy to existing `/api/broll/search` (pexels|pixabay), returns normalized `{ id, thumb_url, full_url, provider, license }`. Reuse, don't duplicate.
- **`POST /api/deck/broll`** — accept `{ asset_id, kind: "broll_cinematic" }`; validate asset exists in `/public/uploads` and was produced by Image Studio (sidecar check).
- **`GET /api/art/presets`** — returns `STYLE_PRESETS` + cached 64px sample URLs. UI never hardcodes preset list.

### UI (one route: `/studio/image`)

- [ ] Source rail: Upload (drag/drop) · Stock (search box, gated by Internet toggle) · URL (paste, gated by allowlist)
- [ ] Canvas: before/after slider + provenance badge
- [ ] Style chips (from `/api/art/presets`) + strength slider (0.1–1.0)
- [ ] Engine segmented control; cloud options disabled when Internet OFF with tooltip `Internet is OFF — cloud engines unavailable`
- [ ] `Regenerate` button; history strip (last 5, click to restore params)
- [ ] `Use as broll_cinematic plate` button → calls `/api/deck/broll`, shows toast with deck slot
- [ ] Error states: `URL not allowed`, `File too large`, `Cloud engine blocked (offline)`, `ComfyUI unreachable`
- [ ] Loading: skeleton on canvas, disable Regenerate while in-flight, cancel button

### Wiring / non-negotiables

- [ ] All outputs written to `/public/uploads/<yyyy-mm>/<asset_id>.<ext>` + `.json` sidecar
- [ ] Origin/Host guard applied to all new routes (reuse existing middleware)
- [ ] Internet toggle read server-side per request (not cached) — cloud engines 403 when OFF
- [ ] Feature flag `IMAGE_STUDIO_ENABLED` default OFF until smoke-tested

---

## 3) Security

### URL import allowlist

- **Scheme:** `https` only. Reject `http`, `file`, `data`, `ftp`, `gopher`.
- **Host allowlist (explicit, config-driven):** `images.pexels.com`, `cdn.pixabay.com`, `upload.wikimedia.org`, plus operator-configured `URL_IMPORT_ALLOWLIST` env. No wildcard `*`.
- **DNS rebinding defense:** resolve host → reject if IP is private/loopback/link-local (`10/8`, `172.16/12`, `192.168/16`, `127/8`, `169.254/16`, `::1`, `fc00::/7`). Re-check after redirect.
- **Redirects:** max 3, each hop re-validated against allowlist + IP check.
- **Content-Type:** must be `image/jpeg|png|webp`. Sniff magic bytes, don't trust header.
- **Timeout:** 5s connect, 10s total. Abort on exceed.

### Size limits

- **Upload:** 10 MB max, 8192×8192 px max, decode-bomb guard (reject if decoded pixels > 64 MP).
- **URL import:** 10 MB max, same pixel cap; stream to temp file, enforce cap during stream (don't buffer whole body).
- **Stock proxy:** pass-through, but cap response at 10 MB.
- **Restyle output:** 4096 px longest edge; downscale before save if larger.
- **Rate limit:** 10 restyles/min/session, 30 URL imports/min/IP. 429 with `Retry-After`.

### `offline_only` semantics (fail-closed)

- **Client:** when Internet toggle OFF, cloud engine options are `disabled` + tooltip. Stock tab shows "Internet is OFF — stock search unavailable". URL tab shows same.
- **Server:** every request carries `offline_only: true` when toggle is OFF (derived from session state, not client-claimed). If `offline_only && engine in {pollinations, hf_space}` → **403 `cloud_blocked_offline`**. Never silently fall back to cloud.
- **ComfyUI path:** if `offline_only && engine == comfyui` and ComfyUI unreachable → **503 `local_engine_unavailable`**, no fallback.
- **Stock search:** if `offline_only` → **403 `stock_blocked_offline`** (don't proxy to pexels/pixabay).
- **Audit:** log `{ts, session, engine, offline_only, source_kind, host, outcome}` to existing audit sink. No image bytes in logs.

### Other

- **Path traversal:** `asset_id` is server-generated UUID; never accept client path. Sidecar read validates `asset_id` regex `^[a-f0-9-]{36}$`.
- **SSRF via stock proxy:** stock query params passed to pexels/pixabay only; no arbitrary URL.
- **CSRF:** existing Origin/Host guard covers POST; verify `Content-Type: application/json` on all new POSTs.
- **Deck injection:** `/api/deck/broll` verifies asset sidecar has `producer: "image_studio"` before attaching.

---

## 4) What NOT to promise

- **Not Photoshop.** No layers, masks, curves, clone stamp, content-aware fill, or non-destructive raster editing. Restyle is a single-pass transform with a strength knob.
- **Not pixel-perfect brand compliance.** Style presets are prompts, not enforced palettes. Output varies by engine and seed. Don't market "on-brand guaranteed."
- **Not text editing.** No OCR, no text replacement, no font matching. If the screenshot has text, restyle may mangle it — say so in UI hint.
- **Not real-time.** ComfyUI local is seconds-to-minutes depending on GPU; Pollinations is queue-dependent. No "instant" claim.
- **Not deterministic.** Same input + same preset ≠ same output across engines or seeds. History strip exists because of this.
- **Not a stock library.** Stock search is a thin proxy to pexels/pixabay; licensing, attribution, and availability are theirs. Show provider + license link, don't imply Presenter owns the assets.
- **Not offline-capable for cloud engines.** When Internet is OFF, cloud is blocked by design. Don't hint "it might work."
- **Not a video tool.** Image Studio outputs stills. `broll_cinematic` plate is a still; don't imply motion, Ken Burns, or transitions are generated here.
- **Not a DAM.** No tagging, versioning beyond last-5 history, no team sharing. Files live in `/public/uploads` until operator cleans up.