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
| `fal_previs_tail_frame.json` | **Live (2026-12-10/11):** `fal-ai/wan/v2.7/image-to-video` + `end_image_url` (not `wan-i2v` / not `tail_image_url`). Lab: `scripts/vendor_schema_lab_fal_tail.py --live`. Single call ≠ soak. |
| `kling_mid_keyframes.json` | **Not live.** Adapter `supports_mid_keyframes=false` until mid field is wired on `image2video` (no silent mid drop). Lab: `scripts/vendor_schema_lab_kling_mid.py` |
| `luma_mid_keyframes.json` | Dream Machine accepts `frame0..N` mid keyframes |
| `veo_last_frame.json` | Veo preview accepts last-frame conditioning |
| `veo_download_auth.json` | Download URL works with documented auth under `DUP_OPEN_READ=0` |
| `heygen_status_endpoint.json` | **Live (2026-12-10):** `POST /v3/videos` type=avatar + poll `GET /v3/videos/{id}` + HTTPS download. Lab: `scripts/heygen_phase2_lab.py`. (v2 generate retired.) |
| `kling_native_audio.json` | Native audio returned and kept through oneshot assemble |

Unit tests and CI green are **not** evidence.
