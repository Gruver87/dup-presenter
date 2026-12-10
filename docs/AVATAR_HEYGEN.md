# HeyGen BYO talking-head (Phase 2 — opt-in)

**Default avatar story remains Cinema Stage hosts** — see [CINEMA_STAGE_HOSTS.md](CINEMA_STAGE_HOSTS.md).  
HeyGen is **bring-your-own key**, cloud egress, shared cinema credit budget — never selected by Privacy Lock / `offline_only`.

## Prerequisites

1. `HEYGEN_API_KEY` in the environment (User or session). Create at https://platform.heygen.com/api-keys — **do not commit the key**.
2. Interactive egress grant for `api.heygen.com`:

```powershell
python scripts/egress_approve.py --host api.heygen.com --ttl-min 30 --uses 40
# type exactly: APPROVE api.heygen.com
```

3. Cinema daily budget (`DUP_CINEMA_DAILY_CREDITS`, default **150**). Avatar estimate = **`15 × duration_sec`** reserved credits (same ledger as cinema/Runway).

### Budget honesty (fail-closed)

| duration_sec | estimate credits | fits default daily 150? |
|--------------|------------------|-------------------------|
| 1 | 15 | yes |
| 8 | 120 | yes (recommended lab default) |
| 10 | 150 | exact cap — no headroom |
| 11+ | ≥165 | **refused** until remaining credits allow |

The lab **lists looks via `GET /v3/avatars`**, writes `work/avatar_lab/chosen_avatar.json`, and **clamps** `--duration-sec` to `max_avatar_duration_for_budget()` when the estimate would exceed remaining credits. Override remaining with `DUP_CINEMA_DAILY_CREDITS=unlimited` only when you intentionally disable the daily cap.

## Lab clip

```powershell
# List looks only (no generate; redacted id prefixes):
python scripts/heygen_phase2_lab.py --list-avatars

# Generate (auto-pick first look unless --avatar-id / HEYGEN_AVATAR_ID):
python scripts/heygen_phase2_lab.py --duration-sec 8

# Agent shell without TTY:
# python scripts/heygen_phase2_lab.py --grant-confirm "APPROVE api.heygen.com" --duration-sec 8
```

| Artifact | Path |
|----------|------|
| Lab MP4 | `out/heygen-phase2-lab.mp4` |
| Chosen look (full id, local) | `work/avatar_lab/chosen_avatar.json` |
| Receipt (redacted) | `work/avatar_lab/phase2_lab_receipt.json` |
| Evidence pack | [`evidence/vendor_schema/heygen_status_endpoint.json`](evidence/vendor_schema/heygen_status_endpoint.json) |

### Status without printing the key

```powershell
python scripts/avatar_lab.py
# Console: GET /api/avatar/lab
# MCP:    avatar_lab_status
```

Adapter: [`scripts/avatar_adapter.py`](../scripts/avatar_adapter.py) — **HeyGen API v3** (`POST /v3/videos`, poll `GET /v3/videos/{id}`, list `GET /v3/avatars`). v1/v2 generate endpoints are retired.

## Honesty

- Photoreal segment ≠ “DUP is Synthesia/HeyGen”.
- `verified_live` in the evidence pack means **this lab ran successfully on disk**, not a SaaS SLA.
- Media QA on a Remotion flagship that embeds the clip is separate from HeyGen’s own encode.
- Local VRM / Ready Player Me import path: [AVATAR_VRM_IMPORT.md](AVATAR_VRM_IMPORT.md).
