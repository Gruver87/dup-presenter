# Console dashboard audit — synthesis (DeepSeek + Qwen)

## Runners

- Runner: `deepseek-chat` @ `api.deepseek.com` — OK (`console-dashboard-deepseek.md`)
- Runner: Ollama `qwen2.5:14b` — OK (`console-dashboard-qwen.md`)

## Agreement (both models)

1. **Root cause confirmed:** `#pickBtn` → `POST /api/pick-folder` → PowerShell `FolderBrowserDialog` without browser owner → focus jumps to desktop / leaves the Presenter console.
2. **Preferred fix:** in-dashboard folder browser under `D:\DUP_Projects` (absolute paths kept).
3. Native WinForms only as optional fallback (TopMost + owner form).

## Shipped in this change set

| Item | Status |
|------|--------|
| `/api/browse-projects` + `list_project_dirs` / `project_browse_roots` | Done |
| In-page modal (`#folderModal`) in `console_ui.html` + `console_app.js` | Done |
| Default browse roots: `D:\DUP_Projects`, Desktop\DUP_Projects, presenter root (`DUP_PROJECT_BROWSE_ROOTS`) | Done |
| Native dialog fallback button + TopMost owner form in `pick_folder.ps1` + `-STA` | Done |
| `genBtn` loading / disable / try-catch / finally | Done |
| Host/Origin/Sec-Fetch-Site guard (already in `console_server.py`) | Already present |
| Unit tests for project browse jail | Done |

## Remaining (P1/P2 — not claimed done)

- Broader CSRF token cookie (beyond Origin/Sec-Fetch) — optional hardening
- Loading states on other long POSTs (feedback, cinema oneshot, …) — pattern from genBtn
- Single-flight lock on native picker if used heavily
- i18n for modal strings
- Existence check before `/api/generate`

Honesty: not PASS. Fix verified by unit tests + code path; live browser click not automated in this turn.
