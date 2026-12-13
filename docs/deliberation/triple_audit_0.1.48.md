# Triple audit — DUP Presenter console kit 0.1.48

**Principal synthesis.** Date: 2026-12-14.  
Sources: [Qwen](qwen_full_audit_0.1.48.md), [DeepSeek](deepseek_full_audit_0.1.48.md).

## Runners (honest — not Grok Task)

| Role | Runner |
|------|--------|
| DeepSeek | `deepseek-chat` @ `https://api.deepseek.com/v1` (`DUP_LLM_API_KEY`) |
| Qwen | local Ollama `qwen2.5:14b` `/api/generate` (DashScope not used) |
| Principal | this agent after live gates |

**Not PASS. Not soak. Not 48h.**

## Local gates in this chat (executed)

- `unittest` pulpit + version alignment + wave4a health + console bind/dashboard — OK
- Live `/api/health`: `version=0.1.48`, `ready=false`, `X-Frame-Options: DENY`
- Live `/api/scratch`: decks/out/work paths, `ready=false`
- Screenshots: `docs/console/console-ru.png`, `console-en.png` (this pass)
- POST Host/Origin CSRF-style guard already covered by `tests/test_console_dashboard.py::test_cross_site_and_dns_rebinding_requests_refused` (DeepSeek flagged missing from pulpit slice — correct for that prompt; gate exists)

## Agreed

- Product remains Presenter studio (tabs 01–06); kit is chrome honesty, not new PASS theatre.
- `ready=false` forced on JSON; Scratch = repo `decks/`/`out/`/`work/` (not a fake PASS home).
- Open folder = Windows `pick_folder.ps1`; POSIX paste by hand (documented).
- ES/PT/DE = shell chrome; studio field copy stays RU/EN-heavy (documented).

## DeepSeek (harsh, fragment-aware)

Useful backlog (not blockers for kit ship language):

- Pulpit tests are marker/GET-level; behaviour of lang/theme/clocks not UI-automated.
- CSRF-style = Host/Origin filter, not a bearer token — keep wording honest.
- Docker bind honesty is separate from host `:8790` (existing `--allow-lan` discipline).
- Prompt slice omitted post routes — principal confirms dashboard CSRF tests exist.

## Qwen (Ollama)

Shallow / mixed-language notes; mistook studio features for kit gaps. Treat as weak secondary only. Prefer DeepSeek + principal gates for ship language.

## Refuse

PASS, soak, ops-ready, «CSRF полностью защищён», «полная локализация 5 языков», Grok-as-Qwen/DeepSeek.

## Next

User «залей» → commit (no TEMP/) → push → CI → optional tag/PyPI if asked.
