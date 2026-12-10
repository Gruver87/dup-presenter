"""Avatar lab readiness report (HeyGen opt-in). Fail-closed honesty.

Does **not** call vendors by default. Use ``heygen_phase2_lab`` / ``avatar_adapter`` for
generation only after egress APPROVE + key + budget. Reads on-disk evidence pack + last
lab receipt when present. Never returns API key material.
"""

from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent.parent
HEYGEN_EVIDENCE = ROOT / "docs" / "evidence" / "vendor_schema" / "heygen_status_endpoint.json"
LAB_RECEIPT = ROOT / "work" / "avatar_lab" / "phase2_lab_receipt.json"
CHOSEN_AVATAR = ROOT / "work" / "avatar_lab" / "chosen_avatar.json"

_SECRET_KEYS = frozenset(
    {
        "api_key",
        "apikey",
        "heygen_api_key",
        "authorization",
        "token",
        "secret",
        "password",
        "x-api-key",
    }
)


def _heygen_pack() -> dict[str, Any]:
    if not HEYGEN_EVIDENCE.is_file():
        return {"verified_live": False, "pack_path": None, "error": "evidence pack missing"}
    try:
        data = json.loads(HEYGEN_EVIDENCE.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        return {"verified_live": False, "pack_path": str(HEYGEN_EVIDENCE), "error": str(exc)}
    if not isinstance(data, dict):
        return {"verified_live": False, "pack_path": str(HEYGEN_EVIDENCE), "error": "invalid pack"}
    return {
        "verified_live": bool(data.get("verified_live")),
        "verified_at": data.get("verified_at"),
        "model": data.get("model"),
        "lab_command": data.get("lab_command"),
        "pack_path": "docs/evidence/vendor_schema/heygen_status_endpoint.json",
    }


def _redact_dict(data: dict[str, Any]) -> dict[str, Any]:
    out: dict[str, Any] = {}
    for key, val in data.items():
        lk = str(key).lower()
        if lk in _SECRET_KEYS or "api_key" in lk or lk.endswith("_key"):
            out[key] = "[redacted]"
            continue
        if isinstance(val, dict):
            out[key] = _redact_dict(val)
        else:
            out[key] = val
    return out


def _last_receipt() -> dict[str, Any] | None:
    if not LAB_RECEIPT.is_file():
        return None
    try:
        data = json.loads(LAB_RECEIPT.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        return {"ok": False, "error": f"receipt unreadable: {exc}"}
    if not isinstance(data, dict):
        return {"ok": False, "error": "receipt not an object"}
    return _redact_dict(data)


def _chosen_avatar_summary() -> dict[str, Any] | None:
    if not CHOSEN_AVATAR.is_file():
        return None
    try:
        data = json.loads(CHOSEN_AVATAR.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return None
    if not isinstance(data, dict):
        return None
    aid = str(data.get("avatar_id") or "")
    return {
        "name": data.get("name"),
        "avatar_id_prefix": aid[:8] if aid else None,
        "picked_from": data.get("picked_from"),
        "candidates_listed": data.get("candidates_listed"),
        "has_voice": bool(data.get("voice_id")),
    }


def avatar_lab_status() -> dict[str, Any]:
    """Honest readiness snapshot — verified_live only when evidence pack says so."""
    from avatar_adapter import (
        AVATAR_CREDITS_PER_SEC,
        HEYGEN_ENV,
        HEYGEN_HOST,
        avatar_status,
        estimate_avatar_credits,
        max_avatar_duration_for_budget,
    )
    from cinema_api import budget_status

    st = avatar_status()
    hey = (st.get("providers") or {}).get("heygen") or {}
    keyed = bool(hey.get("configured"))
    pack = _heygen_pack()
    live = bool(pack.get("verified_live"))
    budget = budget_status()
    max_dur = max_avatar_duration_for_budget()
    example_dur = 8
    example_cost = estimate_avatar_credits(example_dur)
    rem = budget.get("remaining_credits")
    return {
        "ok": True,
        "verified_live": live,
        "default": False,
        "honesty": (
            "avatar adapters remain opt-in; cinema_stage VRM is the offline default. "
            "verified_live follows docs/evidence/vendor_schema/heygen_status_endpoint.json only "
            "(TTY/grant egress APPROVE + HEYGEN_API_KEY + budget + successful v3 lab). "
            "Never prints API keys."
        ),
        "heygen": {
            "configured": keyed,
            "env_var": HEYGEN_ENV,
            "host": HEYGEN_HOST,
            "api": "v3",
            "credits_per_sec": AVATAR_CREDITS_PER_SEC,
            "key_present": bool(os.environ.get(HEYGEN_ENV, "").strip()),
            "evidence": pack,
            "chosen_avatar": _chosen_avatar_summary(),
        },
        "budget": budget,
        "budget_honesty": {
            "credits_per_sec": AVATAR_CREDITS_PER_SEC,
            "example_duration_sec": example_dur,
            "example_estimate_credits": example_cost,
            "max_duration_sec_for_remaining": max_dur,
            "remaining_credits": rem,
            "formula": "estimate = 15 × duration_sec against DUP_CINEMA_DAILY_CREDITS (default 150)",
            "docs": "docs/AVATAR_HEYGEN.md",
        },
        "last_receipt": _last_receipt(),
        "eleven_avatars": {
            "productized": False,
            "honesty": "Eleven Avatars not wired; open backlog item",
        },
        "providers_status": st,
        "docs": {
            "hosts_default": "docs/CINEMA_STAGE_HOSTS.md",
            "heygen_byo": "docs/AVATAR_HEYGEN.md",
            "vrm_import": "docs/AVATAR_VRM_IMPORT.md",
        },
        "console": {"get": "/api/avatar/lab"},
        "lab_commands": {
            "status": "python scripts/avatar_lab.py",
            "list_avatars": "python scripts/heygen_phase2_lab.py --list-avatars",
            "generate": 'python scripts/heygen_phase2_lab.py --duration-sec 8',
        },
    }


def main() -> int:
    import argparse
    import sys

    sys.path.insert(0, str(ROOT / "scripts"))
    parser = argparse.ArgumentParser(description="Avatar lab readiness (no live call)")
    parser.parse_args()
    print(json.dumps(avatar_lab_status(), ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
