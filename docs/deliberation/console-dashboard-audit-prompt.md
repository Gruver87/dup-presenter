# Console dashboard full audit prompt (for DeepSeek + Qwen)

You are auditing DUP Presenter **local console dashboard** (HTTP server ~:8790, static UI in `scripts/console_ui.html` + `scripts/console_static/console_app.js`, routes in `scripts/console_post_routes.py` / `console_get_routes.py`).

## Confirmed user bug

"Browse folder…" (`#pickBtn` → `POST /api/pick-folder` → `scripts/pick_folder.ps1` WinForms `FolderBrowserDialog`) opens a **native Windows dialog owned by PowerShell**, not the browser window. Focus jumps away from the dashboard (often feels like jumping to the desktop). Absolute paths are required for `POST /api/generate` local folder analysis.

There is already a sandboxed `/api/workspace/list` but default jail is only `dup-presenter` root (+ optional Desktop keyframes) — too narrow to pick `D:\DUP_Projects\*` project folders.

## Your task

Return a structured audit in Russian+English bullets:

1. **Root cause** of folder picker desktop/focus jump (confirm).
2. **Recommended fix** (prefer in-dashboard folder browser under `D:\DUP_Projects` + optional native fallback with TopMost).
3. **Other console UX bugs / risks** you can infer from this architecture: fetch without CSRF, blocking POST while dialog open, frozen UI, missing loading states, i18n gaps, file inputs vs path needs, Media Hub, tabs, error handling.
4. **Priority fix list** (P0/P1/P2) — concrete file-level changes.
5. **Test plan** for Windows Edge/Chrome localhost.

Be specific. No PASS claims. No invented file contents beyond what is described here.
