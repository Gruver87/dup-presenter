"""Avatar lab readiness report (HeyGen opt-in). Fail-closed honesty.

Does **not** call vendors or claim live avatar evidence. Use ``avatar_adapter`` for
generation only after egress APPROVE + key + budget. This lab is a status surface
for operators and console/MCP.
"""

from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent.parent


def avatar_lab_status() -> dict[str, Any]:
    """Honest readiness snapshot — never sets verified_live without a sealed pack."""
    from avatar_adapter import AVATAR_CREDITS_PER_SEC, HEYGEN_ENV, HEYGEN_HOST, avatar_status
    from cinema_api import budget_status

    st = avatar_status()
    hey = (st.get("providers") or {}).get("heygen") or {}
    keyed = bool(hey.get("configured"))
    return {
        "ok": True,
        "verified_live": False,
        "default": False,
        "honesty": (
            "avatar adapters remain opt-in; cinema_stage VRM is the offline default. "
            "verified_live stays false until a redacted live lab pack lands on disk "
            "(TTY egress APPROVE + HEYGEN_API_KEY + budget)."
        ),
        "heygen": {
            "configured": keyed,
            "env_var": HEYGEN_ENV,
            "host": HEYGEN_HOST,
            "credits_per_sec": AVATAR_CREDITS_PER_SEC,
            "key_present": bool(os.environ.get(HEYGEN_ENV, "").strip()),
        },
        "eleven_avatars": {
            "productized": False,
            "honesty": "Eleven Avatars not wired; open backlog item",
        },
        "budget": budget_status(),
        "providers_status": st,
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
