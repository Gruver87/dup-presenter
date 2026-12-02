# Cinema Oneshot (operator guide)

Paid **cloud** mini-blockbuster path: topic → plan → keyframes / FLF chain → one `cinema_clip` wired into a deck. Not a replacement for local Remotion `render_deck`.

## Entry points

| Surface | How |
|---------|-----|
| Web console | Cinema panel → **Собрать Oneshot** → `POST /api/cinema/oneshot` (JobRunner **202**, soft UI polls Live Log) |
| MCP | Tool `cinema_oneshot` — prefer **MCP Tasks** / progress notifications for long jobs |
| Budget | Mandatory `budget` credits; daily ledger `DUP_CINEMA_DAILY_CREDITS` (default **150**) |

## Planner

`oneshot_planner.py` modes: `template` | `script` | `llm`. Report includes `plan_label`. Identity still packs (`oneshot_refs`) are **not** a multi-ref lock claim.

## Fail-closed / honesty

- Missing API keys → refuse (no synthetic clip).  
- Egress may require operator **APPROVE**.  
- Vendor schema stubs may be `verified_live=false` until live labs — soft-omit unverified FLF/mid where policy says so.  
- Ambiguous post-submit: **BudgetKeepReservation** keeps spend (no silent refund).  
- Soak / “always works with every vendor” — **not** claimed.

## Related

- [DECK_SCHEMA.md](../DECK_SCHEMA.md) (cinema fields)  
- [MCP_TOOL_MAP.md](../MCP_TOOL_MAP.md)  
- [GLOSSARY.md](../GLOSSARY.md) (FLF, budget credits)  
- [FOR_COMPANIES.md](../FOR_COMPANIES.md)
