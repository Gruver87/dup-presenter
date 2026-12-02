"""Vendor API schema honesty gates for cinema adapters.

Live provider schemas (fal wan-i2v tail, Luma mid frames, Veo download auth,
HeyGen status URL) are **unverified** until an on-disk evidence file sets
``verified_live: true``. Adapters may still run; status/reports must not claim
verified continuity without the pack.

Evidence layout: ``docs/evidence/vendor_schema/<provider>_<feature>.json``.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent.parent
EVIDENCE_DIR = ROOT / "docs" / "evidence" / "vendor_schema"

# Features that must not be advertised as verified without a live pack.
FEATURE_KEYS = frozenset({
    "fal_previs_tail_frame",
    "luma_mid_keyframes",
    "veo_last_frame",
    "veo_download_auth",
    "heygen_status_endpoint",
    "kling_native_audio",
    "kling_mid_keyframes",
    "multi_ref_identity_lock",
    "cloud_upscale_submit",
})


class VendorSchemaError(RuntimeError):
    """Fail-closed vendor schema / evidence error."""


def evidence_path(feature: str) -> Path:
    key = str(feature or "").strip()
    if key not in FEATURE_KEYS:
        raise VendorSchemaError(f"unknown vendor feature {feature!r}; allowed: {sorted(FEATURE_KEYS)}")
    return EVIDENCE_DIR / f"{key}.json"


def load_evidence(feature: str) -> dict[str, Any]:
    path = evidence_path(feature)
    if not path.is_file():
        return {
            "feature": feature,
            "verified_live": False,
            "honesty": "no evidence pack on disk; treat adapter claims as unverified_schema",
            "path": str(path.relative_to(ROOT)).replace("\\", "/"),
        }
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise VendorSchemaError(f"corrupt vendor evidence {path}: {exc}") from exc
    if not isinstance(data, dict):
        raise VendorSchemaError(f"vendor evidence must be a JSON object: {path}")
    return data


def is_verified_live(feature: str) -> bool:
    data = load_evidence(feature)
    return bool(data.get("verified_live") is True)


def require_verified_live(feature: str, *, action: str) -> None:
    """Refuse a paid path that depends on an unverified schema claim."""
    if is_verified_live(feature):
        return
    path = evidence_path(feature)
    raise VendorSchemaError(
        f"{action} requires verified_live evidence at {path.relative_to(ROOT).as_posix()}; "
        "run a live lab and set verified_live=true, or use a verified provider/model"
    )


def vendor_schema_status() -> dict[str, Any]:
    """Honest catalog for console/MCP — never implies soak or mainnet."""
    features: dict[str, Any] = {}
    for key in sorted(FEATURE_KEYS):
        ev = load_evidence(key)
        features[key] = {
            "verified_live": bool(ev.get("verified_live") is True),
            "model": ev.get("model"),
            "notes": ev.get("honesty") or ev.get("notes"),
            "evidence": ev.get("path") or str(evidence_path(key).relative_to(ROOT)).replace("\\", "/"),
        }
    return {
        "ok": True,
        "schema": "dup-vendor-schema/1",
        "evidence_dir": str(EVIDENCE_DIR.relative_to(ROOT)).replace("\\", "/"),
        "features": features,
        "honesty": "verified_live=false until a live evidence JSON is written; unit tests are not evidence",
    }
