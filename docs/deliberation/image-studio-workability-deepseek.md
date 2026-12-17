# Release Audit — DUP Presenter Console Image Studio (tab 06)

Verdict: **NOT release-ready.** Multiple claimed wires are unverified or broken-by-design; several operator-facing controls have no failure surfacing; one path silently escalates to paid providers; touch UX has no Shift equivalent. Below is the ruthless breakdown.

---

## 1) Feature → API → UI → Expected → Failure mode

| Feature | API | UI control | Expected behavior | Failure mode (observed / likely) |
|---|---|---|---|---|
| Gallery list | `GET /api/art/gallery` | "Обновить галерею" | Returns list of saved art items with thumbnails/paths | Empty list indistinguishable from "no items" vs "backend down"; no error toast spec'd |
| Styles list | `GET /api/art/styles` | (implicit in "Пересобрать стиль" dropdown) | Returns style presets | If styles endpoint 500s, "Пересобрать стиль" has no fallback list → dead button |
| Status | `GET /api/art/status` | (none visible) | Reports provider availability (pollinations/hf/fal/openai), ComfyUI, CUDA | **No UI surface.** Operator cannot see which providers are live before clicking "Изменить по описанию" |
| Upload | `POST /api/art/upload` | Upload button + drag/drop | Multipart/data-URI in, saved asset out | No size cap surfaced; no MIME rejection copy; drop zone on touch = no drag → upload button must be primary (verify) |
| Edit by description | `POST /api/art/edit` | "Изменить по описанию" + provider select (auto\|free\|pollinations\|hf\|openai\|fal) | `edit_image_auto` free-first; explicit provider honored | **`auto` silently escalates to paid (fal/openai) when free tier fails** — no confirmation, no cost badge. Pollinations 401 without key → auto falls through to paid. **Silent paid escalate = CRITICAL.** |
| Upscale | `POST /api/art/upscale` | "Сделать чётче" | Sharpen/upscale current image | If ComfyUI OFF / no CUDA → what? No documented fallback; button likely 500s with no toast |
| Restyle | `POST /api/art/restyle` | "Пересобрать стиль" | Re-apply style preset to current image | Depends on `/styles`; if style list empty → no-op with no message |
| Compose | `POST /api/art/compose` | "Собрать в одну" + Shift+click refs | `compose_images_fal` = `fal-ai/flux-pro/kontext/multi`, 2–4 refs | **Shift+click is desktop-only.** Touch/tablet operator cannot multi-select refs → compose unreachable. **CRITICAL for touch UX.** Also: <2 or >4 refs → error copy unspecified |
| Clear refs | (client-side) | "Очистить рефы" | Clears selection | Trivial; verify it also clears compose button enabled state |
| Save | `POST /api/art/save` | "Сохранить" | Persists current image to gallery | No overwrite/duplicate policy stated; no "saved as X" confirmation copy |
| Delete | `POST /api/art/delete` | "Удалить" | Removes item | No confirm dialog spec'd → accidental delete risk |
| Path→clipboard | (client-side) | "Путь→буфер" | Copies file path | Clipboard API fails on non-HTTPS / some browsers → silent fail, no fallback copy |
| Stock search | `POST /api/art/stock-search` | Stock search input | Returns stock image candidates | Remote cannot fetch 127.0.0.1 → stock search must proxy; if it returns URLs the browser can't load, thumbnails break silently |
| Import URL | `POST /api/art/import-url` | (claimed in API list, **no UI control listed**) | Fetch remote image into studio | **Missing UI wire** — API exists, no button/input in claimed UI surface. Dead endpoint or hidden control. |
| Gallery refresh | `GET /api/art/gallery` | "Обновить галерею" | Re-fetch list | No loading state / no error toast spec'd |

---

## 2) CRITICAL gaps (break operator workflow)

1. **Silent paid escalation in `edit_image_auto`.** Provider=`auto` is "free-first" but falls through to fal/openai on Pollinations 401 / HF failure. Operator sees no cost indicator, no confirmation, no "used paid provider" badge. On a host with Fal/OpenAI keys present, every failed free edit = silent spend. **Must surface: which provider actually ran + cost flag, and require explicit opt-in for paid fallback (or a visible "paid fallback allowed" toggle default OFF).**

2. **Shift+click refs = no touch path.** "Собрать в одну" requires Shift+click to multi-select 2–4 refs. On tablet/touch (the likely operator device for a presenter console) there is no Shift. Compose is effectively unreachable on touch. **Need: tap-to-toggle selection mode, or checkbox/long-press multi-select, or a "select refs" modal.**

3. **`POST /api/art/import-url` has no UI control.** Claimed API, no button/input in the shipped UI list. Either dead code or an undocumented hidden control. Operator cannot import a URL image despite the API existing.

4. **No status surface.** `GET /api/art/status` exists but nothing in the UI shows provider health. Operator clicks "Изменить по описанию" blind — doesn't know Pollinations is 401, HF is best-effort, ComfyUI is OFF. **Add a status chip/banner: pollinations ✓/✗, hf ✓/✗, fal ✓/✗, openai ✓/✗, comfyui ✓/✗, cuda ✓/✗.**

5. **Pollinations 401 without `POLLINATIONS_API_KEY` is a known, unhandled state.** "free" provider select will 401 on a fresh host. No preflight check, no copy explaining "set POLLINATIONS_API_KEY or pick another provider." Operator sees a generic failure.

6. **ComfyUI OFF / no CUDA has no documented degradation.** "Сделать чётче" (upscale) and possibly restyle depend on local inference. If ComfyUI is off, what happens? No fallback, no copy. Button likely 500s.

7. **Delete has no confirm.** "Удалить" on a gallery item with no confirmation dialog = one-tap data loss on touch.

8. **Path→clipboard silent fail.** `navigator.clipboard` requires secure context; on `http://127.0.0.1` it may work, but on LAN IP it won't. No fallback (e.g., show path in a selectable text field). Operator thinks path is copied, pastes stale clipboard.

9. **Stock search thumbnail loading.** Remote cannot fetch `127.0.0.1`. If stock-search returns direct URLs, browser loads them fine (browser is not the backend), but if it returns proxied local URLs, they break. Verify which. Also: no "no results" copy.

10. **Compose ref count validation.** 2–4 refs enforced by `fal-ai/flux-pro/kontext/multi`. What happens at 1 ref or 5 refs? No copy. Operator clicks "Собрать в одну" with 1 ref → silent fail or 500.

---

## 3) Must-fix before GitHub/PyPI release (file-level asks)

- **`edit_image_auto` (backend, likely `art/edit.py` or `services/art_edit.py`):**
  - Return `provider_used` and `is_paid: bool` in response.
  - Add `allow_paid_fallback: bool = False` param; default OFF. When OFF and free providers fail → return structured error `{error: "free_providers_failed", tried: [...], hint: "set POLLINATIONS_API_KEY or enable paid fallback"}`.
  - Never silently call fal/openai from `auto` without `allow_paid_fallback=true`.

- **UI provider select (tab 06 template/JS):**
  - Add visible "paid fallback" toggle (default OFF) next to provider select.
  - Show `provider_used` + paid badge on result.
  - Add status chip row fed by `GET /api/art/status` (pollinations/hf/fal/openai/comfyui/cuda).

- **Compose ref selection (UI):**
  - Replace Shift+click-only with tap-to-toggle selection mode (checkbox overlay on ref thumbnails) OR long-press multi-select. Shift+click can remain as desktop shortcut.
  - Enforce 2–4 refs client-side with disabled button + copy "выберите 2–4 референса".
  - Surface `compose_images_fal` errors (fal key missing, model error) as toast.

- **`POST /api/art/import-url` UI wire:**
  - Add URL input + "Импорт по URL" button, OR remove the endpoint from claimed surface. Do not ship a dead API.

- **Delete confirm:**
  - Add confirm dialog ("Удалить «name»?") before `POST /api/art/delete`.

- **Path→clipboard fallback:**
  - On clipboard failure, show path in a selectable `<input readonly>` + "скопируйте вручную" copy.

- **Upscale / restyle degradation:**
  - If ComfyUI OFF / no CUDA, disable "Сделать чётче" with tooltip "ComfyUI недоступен" (from `/status`), or return structured error with copy. No silent 500.

- **Pollinations preflight:**
  - In `/status`, report `pollinations: {ok: bool, reason: "no_api_key" | "401" | "ok"}`. UI shows "Pollinations: нет ключа" chip.

- **Stock search:**
  - Verify returned URLs are browser-loadable (not `127.0.0.1`). Add "нет результатов" copy. Add loading spinner.

- **Gallery refresh:**
  - Add loading state + error toast on `/gallery` failure.

- **Save:**
  - Add "сохранено как <name>" confirmation; define overwrite/duplicate policy.

- **Compose ref count:**
  - Client-side guard 2–4; server-side 400 with clear message.

- **`ready=false` invariant:**
  - Verify no code path flips `ready=true`. Add a test asserting `ready` stays false even when all providers healthy.

- **Secret guard:**
  - Verify `POLLINATIONS_API_KEY`, `FAL_KEY`, `OPENAI_API_KEY` never appear in `/status` response body or logs. Add test.

- **Offline-only / Internet sidebar fail-closed:**
  - Verify tab 06 respects `offline_only` — if offline, provider select should disable remote providers and show "офлайн: только локальные". Add test.

---

## 4) Nice-to-have after release

- Cost estimate badge per provider (fal/openai) before click.
- Undo for delete (soft-delete with 24h retention).
- Batch upscale / batch restyle.
- Drag-reorder refs for compose.
- History panel of last N edits with provider + cost.
- Keyboard shortcuts (Ctrl+Enter = edit, Ctrl+S = save).
- Thumbnail lazy-load + skeleton in gallery.
- "Copy path" also copies as `file://` URI variant.
- Provider latency display in status chip.
- Compose preview before commit (show which 2–4 refs are selected as chips).
- i18n pass on all error copy (currently mixed RU/EN in API errors).

---

## 5) What NOT to claim

- **No PASS / no soak.** This audit is static + claimed-surface review. No load test, no 24h soak, no concurrency test on `/compose` or `/edit`.
- **No guaranteed identity preservation.** `fal-ai/flux-pro/kontext/multi` and `edit_image_auto` are best-effort; do not claim "сохраняет лицо/идентичность". Kontext multi is good, not guaranteed.
- **"Free" is not always free.** `auto` free-first can escalate to paid fal/openai. Pollinations 401 without key. HF best-effort may rate-limit. Do not market "бесплатно" without the paid-fallback caveat.
- **No guaranteed uptime of Pollinations/HF/Fal/OpenAI.** External providers; status chip is point-in-time.
- **No claim that ComfyUI/CUDA is available.** Host often OFF/no CUDA; upscale/restyle may be unavailable.
- **No claim that touch UX is complete** until Shift+click ref selection is replaced.
- **No claim that `import-url` works** until UI wire exists.
- **No claim of "no silent spend"** until `allow_paid_fallback` default-OFF is shipped and verified.
- **No claim of secret safety** until `/status` and logs are tested for key leakage.
- **No claim of offline safety** until `offline_only` gating of remote providers is tested.