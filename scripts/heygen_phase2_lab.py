"""Phase 2 HeyGen lab: short BYO talking-head clip after egress APPROVE + budget.

Usage (interactive approve first if needed)::

  python scripts/egress_approve.py --host api.heygen.com --ttl-min 30 --uses 40
  python scripts/heygen_phase2_lab.py

Or with --grant-confirm (same phrase as CLI) when running under an agent that
cannot attach a TTY — still requires the exact APPROVE string; never silent.
"""

from __future__ import annotations

import argparse
import json
import os
import shutil
import sys
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))

from avatar_adapter import (  # noqa: E402
    HEYGEN_ENV,
    HEYGEN_HOST,
    AvatarAdapterError,
    generate_avatar_clip,
)
from secret_guard import EgressApprovalRequired, ensure_egress_approval, grant_egress_approval  # noqa: E402

LAB_DIR = ROOT / "work" / "avatar_lab"
OUT_MP4 = ROOT / "out" / "heygen-phase2-lab.mp4"
RECEIPT = LAB_DIR / "phase2_lab_receipt.json"
DEFAULT_SCRIPT = (
    "DUP Presenter is a local declarative studio: JSON decks, neural TTS, "
    "Remotion cinema, and Media QA. Photoreal talking-heads are an optional "
    "HeyGen bring-your-own path — not the default. Cinema Stage hosts stay local."
)


def _pick_avatar_id(explicit: str) -> tuple[str, str]:
    if explicit.strip():
        return explicit.strip(), ""
    # Prefer workspace first look from a prior curl dump if present; else env.
    chosen = Path(os.environ.get("TEMP", "") or "/tmp") / "hg_chosen_avatar.json"
    if chosen.is_file():
        data = json.loads(chosen.read_text(encoding="utf-8"))
        aid = str(data.get("avatar_id") or "").strip()
        voice = str(data.get("voice_id") or "").strip()
        if aid:
            return aid, voice
    env_aid = os.environ.get("HEYGEN_AVATAR_ID", "").strip()
    if env_aid:
        return env_aid, os.environ.get("HEYGEN_VOICE_ID", "").strip()
    raise SystemExit(
        "No avatar_id. Pass --avatar-id or set HEYGEN_AVATAR_ID "
        "(list via GET https://api.heygen.com/v3/avatars)."
    )


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description="Phase 2 HeyGen lab clip")
    p.add_argument("--avatar-id", default="", help="HeyGen look / avatar id")
    p.add_argument("--voice-id", default="", help="Optional voice_id")
    p.add_argument("--script", default=DEFAULT_SCRIPT)
    p.add_argument("--duration-sec", type=int, default=12)
    p.add_argument(
        "--grant-confirm",
        default="",
        help='If set, must be exactly "APPROVE api.heygen.com" to create a short-lived grant',
    )
    args = p.parse_args(argv)

    if not os.environ.get(HEYGEN_ENV, "").strip():
        print(f"FAIL: {HEYGEN_ENV} not set", file=sys.stderr)
        return 2

    if args.grant_confirm:
        try:
            grant_egress_approval(
                HEYGEN_HOST,
                ttl_min=30,
                uses=40,
                confirm_text=args.grant_confirm.strip(),
            )
            print(f"[egress] grant recorded for {HEYGEN_HOST}")
        except EgressApprovalRequired as exc:
            print(f"FAIL egress grant: {exc}", file=sys.stderr)
            return 2

    if ensure_egress_approval(HEYGEN_HOST) is None:
        print(
            f"FAIL: no egress grant. Run:\n"
            f"  python scripts/egress_approve.py --host {HEYGEN_HOST}\n"
            f'or: python scripts/heygen_phase2_lab.py --grant-confirm "APPROVE {HEYGEN_HOST}"',
            file=sys.stderr,
        )
        return 2

    aid, voice_from_file = _pick_avatar_id(args.avatar_id)
    voice = (args.voice_id or voice_from_file).strip()

    LAB_DIR.mkdir(parents=True, exist_ok=True)
    lab_mp4 = LAB_DIR / "heygen-phase2-lab.mp4"

    try:
        result = generate_avatar_clip(
            provider="heygen",
            script=args.script,
            avatar_id=aid,
            out_path=lab_mp4,
            duration_sec=max(8, int(args.duration_sec)),
            voice_id=voice,
            offline_only=False,
            poll_timeout_sec=420.0,
        )
    except (AvatarAdapterError, EgressApprovalRequired) as exc:
        print(f"FAIL generate: {exc}", file=sys.stderr)
        return 1

    OUT_MP4.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(lab_mp4, OUT_MP4)
    receipt = {
        "ok": True,
        "verified_at": datetime.now(timezone.utc).isoformat(),
        "provider": "heygen",
        "api": "v3",
        "avatar_id_prefix": aid[:8],
        "video_id": result.get("video_id"),
        "out_lab": str(lab_mp4.relative_to(ROOT)).replace("\\", "/"),
        "out_publicish": str(OUT_MP4.relative_to(ROOT)).replace("\\", "/"),
        "bytes": OUT_MP4.stat().st_size,
        "credits_estimate": result.get("credits"),
        "ai_disclosure": result.get("ai_disclosure"),
        "default": False,
        "honesty": "BYO HeyGen photoreal path; Cinema Stage hosts remain offline default.",
    }
    RECEIPT.write_text(json.dumps(receipt, indent=2), encoding="utf-8")
    print(json.dumps({k: receipt[k] for k in receipt if k != "video_id"}, indent=2))
    print(f"[ok] {OUT_MP4} ({receipt['bytes']} bytes)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
