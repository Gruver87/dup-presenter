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

3. Cinema daily budget (`DUP_CINEMA_DAILY_CREDITS`, default 150). Avatar estimate = `15 × duration_sec` reserved credits.

## Lab clip

```powershell
# List looks (v3): curl with X-Api-Key → GET https://api.heygen.com/v3/avatars
python scripts/heygen_phase2_lab.py --duration-sec 8
# or with grant phrase when no TTY CLI:
# python scripts/heygen_phase2_lab.py --grant-confirm "APPROVE api.heygen.com" --duration-sec 8
```

| Artifact | Path |
|----------|------|
| Lab MP4 | `out/heygen-phase2-lab.mp4` |
| Receipt (redacted) | `work/avatar_lab/phase2_lab_receipt.json` |
| Evidence pack | [`evidence/vendor_schema/heygen_status_endpoint.json`](evidence/vendor_schema/heygen_status_endpoint.json) |

Adapter: [`scripts/avatar_adapter.py`](../scripts/avatar_adapter.py) — **HeyGen API v3** (`POST /v3/videos`, poll `GET /v3/videos/{id}`). v1/v2 generate endpoints are retired.

## Honesty

- Photoreal segment ≠ “DUP is Synthesia/HeyGen”.
- `verified_live` in the evidence pack means **this lab ran successfully on disk**, not a SaaS SLA.
- Media QA on a Remotion flagship that embeds the clip is separate from HeyGen’s own encode.
