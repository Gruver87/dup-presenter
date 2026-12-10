"""Avatar lab readiness report (HeyGen opt-in). Fail-closed honesty.

Does **not** call vendors by default. Use ``heygen_phase2_lab`` / ``avatar_adapter`` for
generation only after egress APPROVE + key + budget. Reads on-disk evidence pack when present.
"""

from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent.parent
HEYGEN_EVIDENCE = ROOT / "docs" / "evidence" / "vendor_schema" / "heygen_status_endpoint.json"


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


def avatar_lab_status() -> dict[str, Any]:
    """Honest readiness snapshot — verified_live only when evidence pack says so."""
    from avatar_adapter import AVATAR_CREDITS_PER_SEC, HEYGEN_ENV, HEYGEN_HOST, avatar_status
    from cinema_api import budget_status

    st = avatar_status()
    hey = (st.get("providers") or {}).get("heygen") or {}
    keyed = bool(hey.get("configured"))
    pack = _heygen_pack()
    live = bool(pack.get("verified_live"))
    return {
        "ok": True,
        "verified_live": live,
        "default": False,
        "honesty": (
            "avatar adapters remain opt-in; cinema_stage VRM is the offline default. "
            "verified_live follows docs/evidence/vendor_schema/heygen_status_endpoint.json only "
            "(TTY/grant egress APPROVE + HEYGEN_API_KEY + budget + successful v3 lab)."
        ),
        "heygen": {
            "configured": keyed,
            "env_var": HEYGEN_ENV,
            "host": HEYGEN_HOST,
            "api": "v3",
            "credits_per_sec": AVATAR_CREDITS_PER_SEC,
            "key_present": bool(os.environ.get(HEYGEN_ENV, "").strip()),
            "evidence": pack,
        },
        "eleven_avatars": {
            "productized": False,
            "honesty": "Eleven Avatars not wired; open backlog item",
        },
        "budget": budget_status(),
        "providers_status": st,
        "docs": {
            "hosts_default": "docs/CINEMA_STAGE_HOSTS.md",
            "heygen_byo": "docs/AVATAR_HEYGEN.md",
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
