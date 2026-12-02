# Vendor schema evidence packs

Live API field names / status URLs for cinema adapters are **unverified** until a pack here sets `"verified_live": true`.

## How to verify

1. With a real key + egress APPROVE, run one paid call for the feature.
2. Capture request/response redacted excerpts (no secrets) into the matching JSON.
3. Set `"verified_live": true`, `"verified_at": "<ISO8601>"`, `"model": "..."`.
4. Do **not** claim soak / mainnet from a single call.

## Features

| File | What must be proven |
|------|---------------------|
| `fal_previs_tail_frame.json` | `fal-ai/wan-i2v` (or pinned previs model) accepts tail/end frame |
| `luma_mid_keyframes.json` | Dream Machine accepts `frame0..N` mid keyframes |
| `veo_last_frame.json` | Veo preview accepts last-frame conditioning |
| `veo_download_auth.json` | Download URL works with documented auth under `DUP_OPEN_READ=0` |
| `heygen_status_endpoint.json` | Status path (`/v1` vs `/v2`) returns completed + HTTPS `video_url` |
| `kling_native_audio.json` | Native audio returned and kept through oneshot assemble |

Unit tests and CI green are **not** evidence.
