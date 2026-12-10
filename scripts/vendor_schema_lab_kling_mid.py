#!/usr/bin/env python3
"""Kling mid-keyframe schema lab — status only until key + adapter wiring exist.

Honesty: ``cinema_router`` Kling ``image2video`` does **not** serialize mid frames today
(``supports_mid_keyframes=false``). This lab refuses ``--live`` until that is fixed and
``KLING_API_KEY`` + egress APPROVE are present. Never invent ``verified_live=true``.

Usage::

  python scripts/vendor_schema_lab_kling_mid.py
  python scripts/vendor_schema_lab_kling_mid.py --live   # fail-closed until wired
"""

from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))

from cinema_router import CLOUD_ADAPTER_SPECS  # noqa: E402
from vendor_schema import evidence_path, is_verified_live, load_evidence  # noqa: E402

FEATURE = "kling_mid_keyframes"
HOST = "api.klingai.com"


def cmd_status() -> int:
    ev = load_evidence(FEATURE)
    spec = CLOUD_ADAPTER_SPECS.get("kling") or {}
    print(
        json.dumps(
            {
                "feature": FEATURE,
                "verified_live": is_verified_live(FEATURE),
                "adapter_supports_mid_keyframes": bool(spec.get("supports_mid_keyframes")),
                "kling_key_present": bool(os.environ.get("KLING_API_KEY", "").strip()),
                "evidence": str(evidence_path(FEATURE).relative_to(ROOT)).replace("\\", "/"),
                "honesty": ev.get("honesty"),
                "lab_command": ev.get("lab_command"),
                "redacted_notes": ev.get("redacted_notes"),
                "niche": (
                    "DUP Presenter refuses silent mid drop. Mid stays off until wiring + live pack. "
                    "Not a HeyGen/Synthesia chase."
                ),
            },
            ensure_ascii=False,
            indent=2,
        )
    )
    return 0


def cmd_live() -> int:
    spec = CLOUD_ADAPTER_SPECS.get("kling") or {}
    if not spec.get("supports_mid_keyframes"):
        print(
            "[FAIL] Kling mid not wired in cinema_router image2video "
            "(supports_mid_keyframes=false). Refuse live pack. "
            "Wire vendor mid field first, then re-run with KLING_API_KEY + egress APPROVE "
            f"{HOST}.",
            file=sys.stderr,
        )
        return 2
    if not os.environ.get("KLING_API_KEY", "").strip():
        print("[FAIL] KLING_API_KEY not set; refuse silent lab", file=sys.stderr)
        return 2
    print(
        "[FAIL] Live Kling mid path not implemented in this lab yet "
        "(adapter flag true but lab runner still scaffolding). Leave verified_live=false.",
        file=sys.stderr,
    )
    return 2


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description="Kling mid-keyframe evidence lab (fail-closed)")
    p.add_argument("--live", action="store_true", help="Attempt paid mid lab (refuses until wired)")
    args = p.parse_args(argv)
    return cmd_live() if args.live else cmd_status()


if __name__ == "__main__":
    raise SystemExit(main())
