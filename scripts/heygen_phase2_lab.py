"""HeyGen BYO lab: short talking-head clip after egress APPROVE + budget.

Usage::

  python scripts/egress_approve.py --host api.heygen.com --ttl-min 30 --uses 40
  python scripts/heygen_phase2_lab.py

  # list looks only (no generate):
  python scripts/heygen_phase2_lab.py --list-avatars

  # agent shell without TTY (exact phrase required):
  python scripts/heygen_phase2_lab.py --grant-confirm "APPROVE api.heygen.com"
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
    AVATAR_CREDITS_PER_SEC,
    HEYGEN_ENV,
    HEYGEN_HOST,
    AvatarAdapterError,
    estimate_avatar_credits,
    generate_avatar_clip,
    list_heygen_avatars,
    max_avatar_duration_for_budget,
)
from cinema_api import budget_status  # noqa: E402
from secret_guard import EgressApprovalRequired, ensure_egress_approval, grant_egress_approval  # noqa: E402

LAB_DIR = ROOT / "work" / "avatar_lab"
OUT_MP4 = ROOT / "out" / "heygen-phase2-lab.mp4"
RECEIPT = LAB_DIR / "phase2_lab_receipt.json"
CHOSEN = LAB_DIR / "chosen_avatar.json"
DEFAULT_SCRIPT = (
    "DUP Presenter is a local declarative studio: JSON decks, neural TTS, "
    "Remotion cinema, and Media QA. Photoreal talking-heads are an optional "
    "HeyGen bring-your-own path — not the default. Cinema Stage hosts stay local."
)


def _ensure_egress(grant_confirm: str) -> None:
    if grant_confirm:
        grant_egress_approval(
            HEYGEN_HOST,
            ttl_min=30,
            uses=40,
            confirm_text=grant_confirm.strip(),
        )
        print(f"[egress] grant recorded for {HEYGEN_HOST}")
    if ensure_egress_approval(HEYGEN_HOST) is None:
        raise SystemExit(
            f"FAIL: no egress grant. Run:\n"
            f"  python scripts/egress_approve.py --host {HEYGEN_HOST}\n"
            f'or: --grant-confirm "APPROVE {HEYGEN_HOST}"'
        )


def _pick_avatar(explicit: str, *, name_substr: str = "") -> tuple[str, str, str]:
    """Return (avatar_id, voice_id, name). Lists /v3/avatars when needed."""
    if explicit.strip():
        return explicit.strip(), "", ""
    env_aid = os.environ.get("HEYGEN_AVATAR_ID", "").strip()
    if env_aid:
        return env_aid, os.environ.get("HEYGEN_VOICE_ID", "").strip(), ""

    looks = list_heygen_avatars(limit=40)
    if not looks:
        raise SystemExit("FAIL: GET /v3/avatars returned no looks")

    chosen = looks[0]
    needle = name_substr.strip().lower()
    if needle:
        for item in looks:
            if needle in str(item.get("name") or "").lower():
                chosen = item
                break

    aid = str(chosen["avatar_id"])
    voice = str(chosen.get("default_voice_id") or "")
    name = str(chosen.get("name") or "")
    LAB_DIR.mkdir(parents=True, exist_ok=True)
    CHOSEN.write_text(
        json.dumps(
            {
                "avatar_id": aid,
                "voice_id": voice,
                "name": name,
                "picked_from": "GET /v3/avatars",
                "candidates_listed": len(looks),
            },
            indent=2,
        ),
        encoding="utf-8",
    )
    print(f"[avatars] picked name={name!r} id_prefix={aid[:8]}… ({len(looks)} listed → {CHOSEN})")
    return aid, voice, name


def _clamp_duration(requested: int) -> int:
    req = max(1, int(requested))
    cap_dur = max_avatar_duration_for_budget()
    budget = budget_status()
    rem = budget.get("remaining_credits")
    cost = estimate_avatar_credits(req)
    if cap_dur <= 0:
        raise SystemExit(
            f"FAIL budget: need ≥{AVATAR_CREDITS_PER_SEC} credits for 1s; "
            f"remaining={rem}. See docs/AVATAR_HEYGEN.md"
        )
    if req > cap_dur:
        print(
            f"[budget] clamp duration_sec {req} → {cap_dur} "
            f"(estimate {AVATAR_CREDITS_PER_SEC}×sec; remaining={rem}; "
            f"would cost {cost})"
        )
        return cap_dur
    print(
        f"[budget] duration_sec={req} estimate={estimate_avatar_credits(req)} "
        f"credits; remaining={rem}"
    )
    return req


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description="HeyGen BYO lab clip (API v3)")
    p.add_argument("--avatar-id", default="", help="HeyGen look / avatar id")
    p.add_argument("--avatar-name", default="", help="Substring match on look name when listing")
    p.add_argument("--voice-id", default="", help="Optional voice_id")
    p.add_argument("--script", default=DEFAULT_SCRIPT)
    p.add_argument("--duration-sec", type=int, default=8, help="Credit estimate seconds (clamped to daily cap)")
    p.add_argument("--list-avatars", action="store_true", help="List looks and exit (no generate)")
    p.add_argument(
        "--grant-confirm",
        default="",
        help='If set, must be exactly "APPROVE api.heygen.com"',
    )
    args = p.parse_args(argv)

    if not os.environ.get(HEYGEN_ENV, "").strip():
        print(f"FAIL: {HEYGEN_ENV} not set", file=sys.stderr)
        return 2

    try:
        _ensure_egress(args.grant_confirm)
    except EgressApprovalRequired as exc:
        print(f"FAIL egress: {exc}", file=sys.stderr)
        return 2
    except SystemExit as exc:
        print(exc, file=sys.stderr)
        return 2

    if args.list_avatars:
        try:
            looks = list_heygen_avatars(limit=40)
        except AvatarAdapterError as exc:
            print(f"FAIL list: {exc}", file=sys.stderr)
            return 1
        redacted = [
            {
                "name": x.get("name"),
                "avatar_id_prefix": str(x.get("avatar_id") or "")[:8],
                "has_voice": bool(x.get("default_voice_id")),
            }
            for x in looks
        ]
        print(json.dumps({"ok": True, "count": len(looks), "looks": redacted}, indent=2))
        return 0

    try:
        aid, voice_auto, _name = _pick_avatar(args.avatar_id, name_substr=args.avatar_name)
        voice = (args.voice_id or voice_auto).strip()
        dur = _clamp_duration(args.duration_sec)
    except SystemExit as exc:
        print(exc, file=sys.stderr)
        return 2

    LAB_DIR.mkdir(parents=True, exist_ok=True)
    lab_mp4 = LAB_DIR / "heygen-phase2-lab.mp4"

    try:
        result = generate_avatar_clip(
            provider="heygen",
            script=args.script,
            avatar_id=aid,
            out_path=lab_mp4,
            duration_sec=dur,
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
        "duration_sec_budget": dur,
        "credits_per_sec": AVATAR_CREDITS_PER_SEC,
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
