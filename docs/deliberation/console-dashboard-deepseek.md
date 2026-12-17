# Console Dashboard Audit — Folder Picker & UX Risks

## 1. Root cause of "desktop / focus jump" (confirmed)

- **`scripts/pick_folder.ps1`** creates a `System.Windows.Forms.FolderBrowserDialog` and calls `$dialog.ShowDialog()` **without an owner window**. In WinForms, `ShowDialog()` with no owner uses the *active window of the calling thread* — but the PowerShell process has **no visible window**, so Windows falls back to the desktop / last foreground window as the owner.
- The dialog is therefore **owned by `powershell.exe`**, not by the browser tab. Windows' foreground-lock rules then:
  - steal focus from Edge/Chrome,
  - minimize or push the browser behind the dialog,
  - and on close, return focus to the **desktop** (the owner) rather than the browser.
- The HTTP request `POST /api/pick-folder` is **synchronous and blocking** for the duration of the dialog. The browser tab shows no spinner, no disabled state, and the user perceives "the dashboard froze and jumped to desktop".
- Secondary: `FolderBrowserDialog` is the legacy Win32 tree (no address bar, no quick-access, no `D:\DUP_Projects` shortcut), which is why users feel they "can't reach" their project folders even when the dialog is visible.

**Verdict:** confirmed. The bug is architectural (out-of-process native dialog owned by a headless host), not a CSS/JS glitch.

---

## 2. Recommended fix

### 2a. Primary — in-dashboard folder browser (preferred)

- Add a **modal in-page folder browser** (HTML/CSS/JS) that calls the existing sandboxed `GET /api/workspace/list?path=…` endpoint.
- **Widen the jail** in the backend (see P0 below) so `D:\DUP_Projects` (and optionally `%USERPROFILE%\Desktop\keyframes`) is a legal root. Keep path traversal protection (`..`, symlinks, drive letters outside allow-list).
- UI: breadcrumb + list + "Select this folder" button. On select → fill `#folderInput`, auto-derive `#slugInput` (same logic as today), close modal, focus returns to `#folderInput` **inside the browser** — no OS focus change.
- Benefits: no PowerShell spawn, no focus theft, works over remote/headless, testable, i18n-able, no blocking POST.

### 2b. Fallback — native dialog with TopMost (only if 2a is rejected)

If a native picker is still required for arbitrary drives:

- In `pick_folder.ps1`:
  - Create a hidden owner `Form` (`ShowInTaskbar=$false`, `Opacity=0`, `StartPosition=Manual`, off-screen), call `$dialog.ShowDialog($ownerForm)`.
  - Set `$ownerForm.TopMost = $true` before `ShowDialog`.
  - Optionally `[System.Windows.Forms.SendKeys]` / `SetForegroundWindow` on the owner to force foreground.
- In `console_app.js`:
  - Disable `#pickBtn`, show a spinner + "Ожидание диалога…" label, `AbortController` with a long timeout (e.g. 120 s), re-enable on resolve/reject.
  - After resolve, call `window.focus()` and `$("folderInput").focus()` to pull focus back to the tab.
- In the route: enforce a **single-flight lock** so two dialogs can't stack; return `409` if one is already open.

**Recommendation:** ship 2a. Keep 2b behind a feature flag (`?nativePicker=1`) for edge cases (network drives, UNC paths).

---

## 3. Other console UX bugs / risks inferred from this architecture

### Security / robustness
- **No CSRF token** on `POST /api/pick-folder`, `/api/generate`, and any other mutating route. Any page on `localhost` (or a malicious tab) can POST to `:8790` and trigger a native dialog or a generation run. Add a per-session token (cookie + `X-CSRF-Token` header) or at minimum `Origin`/`Sec-Fetch-Site` checks.
- **No auth on localhost** — acceptable for single-user, but combined with CSRF it's a real risk (drive-by `fetch` from any website the user visits).
- **`/api/pick-folder` has no body validation** — `body: "{}"` is sent but the route presumably ignores it; add schema check and reject unknown fields.
- **Path jail too narrow** — `/api/workspace/list` default root is `dup-presenter` + optional Desktop keyframes. `D:\DUP_Projects\*` is unreachable, which is the actual user pain. Widen via config (`WORKSPACE_ROOTS` env / `console_config.json`), not hardcoded.
- **No path canonicalization** shown — ensure `realpath` + prefix check after resolving symlinks and `..`.

### Blocking / frozen UI
- `pickBtn.onclick` awaits `fetch` with **no loading state, no disabled button, no timeout, no error branch**. If the dialog is open for 60 s, the button looks dead; double-click spawns a second PowerShell.
- `genBtn.onclick` sets `genMsg.textContent = "..."` — a literal ellipsis, not a spinner, and **no `try/catch`** around `fetch`/`r.json()`. Network error or non-JSON response leaves the UI stuck on `"..."` forever.
- No `AbortController` anywhere → navigating away or closing the tab leaves orphaned PowerShell / generation processes.
- No `finally` block to re-enable buttons.

### Error handling
- `if (d.ok && d.path)` — silent failure on `ok:false` or missing `path`. User gets no feedback when they cancel the dialog or when the route errors.
- `r.json()` will throw on 500 HTML error pages; not caught.
- No distinction between "user cancelled" (`ok:true, path:""`) and "route failed" (`ok:false, error:"…"`).

### i18n gaps
- `pick_folder.ps1` hardcodes Russian `"Выбери папку проекта для ролика"` — not localized, not driven by `langSelect`.
- `genMsg` uses `"..."` — no localized "Генерация…" / "Generating…".
- Error strings from backend likely English-only; UI has no translation layer visible.

### File inputs vs path needs
- The dashboard requires **absolute paths** for `/api/generate`, but the only affordances are a text input and the broken native picker. There is no drag-and-drop, no "recent folders", no validation that the path exists before submit.
- `#folderInput` `oninput` derives slug but does **not** validate existence or trailing-slash normalization consistently with `pickBtn` (pickBtn strips trailing slashes, oninput does too — but pickBtn also strips `.git`, oninput does too; still, no existence check).

### Media Hub / tabs
- Not shown in excerpts, but the architecture (single `console_app.js`, `$()` helper, no framework) suggests:
  - Tab state likely not persisted across reload.
  - Media Hub probably re-fetches on every tab switch (no cache) — risk of flicker and duplicate requests.
  - No `aria-*` / keyboard focus management for modals (relevant once 2a is added).

### Concurrency
- No single-flight guard on `/api/pick-folder` or `/api/generate`. Two rapid clicks → two dialogs / two generation jobs.
- No job ID / polling shown for `/api/generate` — if it's long-running, the POST blocks the tab.

---

## 4. Priority fix list

### P0 — must fix
| # | File | Change |
|---|------|--------|
| 1 | `scripts/console_get_routes.py` (or config) | Widen `/api/workspace/list` jail to include `D:\DUP_Projects` (configurable `WORKSPACE_ROOTS`). Canonicalize + prefix-check after `realpath`. |
| 2 | `scripts/console_ui.html` + `console_app.js` | Add in-dashboard folder browser modal (breadcrumb, list, select). Wire `#pickBtn` to open it instead of `POST /api/pick-folder`. |
| 3 | `console_app.js` | Wrap `pickBtn` and `genBtn` handlers in `try/catch/finally`; disable button + show spinner during await; re-enable in `finally`. |
| 4 | `console_post_routes.py` | Add CSRF token check (`X-CSRF-Token` + cookie) on all POST routes; reject missing/mismatched with `403`. |
| 5 | `console_post_routes.py` | Single-flight lock on `/api/pick-folder` (return `409` if dialog already open). |

### P1 — should fix
| # | File | Change |
|---|------|--------|
| 6 | `pick_folder.ps1` | If native fallback kept: hidden owner `Form` + `TopMost=$true` + `ShowDialog($owner)`. |
| 7 | `console_app.js` | `AbortController` with timeout (e.g. 120 s) on pick/generate; `window.focus()` + `folderInput.focus()` after resolve. |
| 8 | `console_app.js` | Distinguish cancel vs error: `if (!r.ok) showError(...)`; `if (d.ok && !d.path) showInfo("Отменено")`. |
| 9 | `console_app.js` | Replace `"..."` with localized spinner + text; add `langSelect`-driven strings. |
| 10 | `console_ui.html` | Add `aria-modal`, focus trap, `Esc` to close for the new folder modal. |
| 11 | `console_app.js` | Validate `#folderInput` path exists (call `/api/workspace/stat` or reuse list) before enabling `#genBtn`. |

### P2 — nice to have
| # | File | Change |
|---|------|--------|
| 12 | `console_app.js` | Persist active tab + last folder in `localStorage`. |
| 13 | `console_app.js` | Cache `/api/workspace/list` responses per path for the session. |
| 14 | `console_app.js` | Drag-and-drop folder onto `#folderInput` (uses `DataTransferItem.webkitGetAsEntry`). |
| 15 | `console_app.js` | "Recent folders" dropdown from `localStorage`. |
| 16 | `pick_folder.ps1` | Localize `Description` from a passed `-Lang` param. |
| 17 | `console_post_routes.py` | Return structured `{ok:false, code, message}` on all errors; UI maps codes to i18n. |

---

## 5. Test plan — Windows Edge / Chrome on `localhost:8790`

### Setup
- Windows 10/11, Edge (Chromium) and Chrome, both latest stable.
- `D:\DUP_Projects\` with at least 3 project folders (one with spaces in name, one with Cyrillic, one nested).
- Console server running on `:8790`.

### A. Folder picker (in-dashboard, after P0 fix)
1. Click **Browse folder…** → modal opens **inside the tab**; browser window keeps focus (verify with Alt+Tab: no `powershell.exe` window, no desktop flash).
2. Navigate breadcrumb to `D:\DUP_Projects` → select a project → `#folderInput` filled, `#slugInput` auto-derived (unless manually edited).
3. Select folder with spaces / Cyrillic → slug sanitized to `[A-Za-z0-9_-]`, path preserved verbatim.
4. Press `Esc` → modal closes, focus returns to `#pickBtn` (not desktop).
5. Attempt path traversal: type `..\..\Windows` in breadcrumb (if editable) or craft `GET /api/workspace/list?path=..\..\Windows` → expect `403`/`400`, no listing.
6. Symlink inside `D:\DUP_Projects` pointing outside jail → expect rejection.

### B. Native fallback (if enabled)
1. `?nativePicker=1` → click Browse → dialog appears **on top** of browser (TopMost), owned by hidden form.
2. Cancel → focus returns to browser tab (not desktop). Verify with Alt+Tab.
3. Double-click Browse rapidly → second request returns `409`, only one dialog.
4. Leave dialog open 60 s → button shows spinner, tab responsive, no second dialog.

### C. Generate flow
1. Valid folder + slug → click Generate → button disabled, spinner shown, `genMsg` localized.
2. Invalid folder (nonexistent path) → error message shown, button re-enabled, no stuck `"..."`.
3. Kill server mid-request → UI shows network error within timeout, button re-enabled.
4. Rapid double-click Generate → single job (verify server log).

### D. CSRF
1. From a different origin (e.g. `http://example.com` opened in another tab, or `curl` without token) → `POST /api/pick-folder` and `/api/generate` return `403`.
2. From dashboard → succeeds with token.

### E. Focus / accessibility
1. Tab through modal: focus trapped, `Esc` closes, focus returns to trigger.
2. Screen reader (Narrator) announces modal title and list items.
3. `langSelect` switch → modal labels and `genMsg` update.

### F. Cross-browser
- Repeat A–E in Edge and Chrome. Confirm no `powershell.exe` process spawned during in-dashboard flow (Task Manager / `Get-Process powershell`).
- Confirm no desktop focus jump via `Alt+Tab` immediately after clicking Browse and after closing modal.

### G. Regression
- Existing `/api/workspace/list` callers (if any) still work with widened jail.
- Desktop keyframes root still accessible.
- `slugInput` manual-edit flag (`dataset.manual`) still respected after picker selection.