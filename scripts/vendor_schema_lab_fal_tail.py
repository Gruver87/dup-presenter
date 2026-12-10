#!/usr/bin/env python3
"""Fal FLF schema lab — probe public docs; optional live paid call.

Default (no flags): print honest status + schema notes (no egress, no spend).
``--live``: requires FAL_KEY + egress APPROVE for queue.fal.run, runs one short
previs FLF job, then writes redacted notes into the evidence pack and sets
``verified_live=true`` only on HTTP success.

Usage::

  python scripts/vendor_schema_lab_fal_tail.py
  python scripts/egress_approve.py --host queue.fal.run --ttl-min 30 --uses 20
  python scripts/vendor_schema_lab_fal_tail.py --live
"""

from __future__ import annotations

import argparse
import json
import sys
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))

from cinema_router import CinemaRouterError, route_generate  # noqa: E402
from vendor_schema import evidence_path, is_verified_live, load_evidence  # noqa: E402

FEATURE = "fal_previs_tail_frame"
FLF_MODEL = "fal-ai/wan/v2.7/image-to-video"


def _write_tiny_png(path: Path, rgb: tuple[int, int, int]) -> None:
    """Write a solid PNG large enough for Fal Wan 2.7 (min 240×240)."""
    from PIL import Image

    Image.new("RGB", (256, 256), rgb).save(path)


def cmd_status() -> int:
    ev = load_evidence(FEATURE)
    print(json.dumps({
        "feature": FEATURE,
        "verified_live": is_verified_live(FEATURE),
        "model_target": FLF_MODEL,
        "evidence": str(evidence_path(FEATURE).relative_to(ROOT)).replace("\\", "/"),
        "honesty": ev.get("honesty"),
        "lab_command": ev.get("lab_command"),
        "redacted_notes": ev.get("redacted_notes"),
        "note": "Public schema probe already recorded; paid --live still required for verified_live=true",
    }, ensure_ascii=False, indent=2))
    return 0


def cmd_live() -> int:
    work = ROOT / "work" / "vendor_schema_lab_fal"
    work.mkdir(parents=True, exist_ok=True)
    start = work / "start.png"
    end = work / "end.png"
    out = work / "flf_lab.mp4"
    _write_tiny_png(start, (30, 60, 120))
    _write_tiny_png(end, (120, 60, 30))
    try:
        res = route_generate(
            "fal",
            "video",
            prompt="slow locked tripod pan, product desk, soft daylight, no text",
            out_path=out,
            image_path=start,
            end_image_path=end,
            duration=5,
            tier="previs",
            model=FLF_MODEL,
            schema_lab=True,
        )
    except CinemaRouterError as exc:
        print(f"[FAIL] live FLF lab refused/failed: {exc}", file=sys.stderr)
        return 1
    except Exception as exc:  # noqa: BLE001 — surface egress/budget errors honestly
        print(f"[FAIL] {type(exc).__name__}: {exc}", file=sys.stderr)
        return 1

    pack = {
        "feature": FEATURE,
        "verified_live": True,
        "verified_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "model": str(res.get("model") or FLF_MODEL),
        "honesty": "Live Fal FLF lab OK: end_image_url on fal-ai/wan/v2.7/image-to-video. Single call ≠ soak.",
        "lab_command": "python scripts/vendor_schema_lab_fal_tail.py --live",
        "redacted_notes": {
            "provider": "fal",
            "endpoint_model": str(res.get("model") or FLF_MODEL),
            "task_id": res.get("task_id"),
            "tier": res.get("tier"),
            "duration_sec": 5,
            "first_last_frame": res.get("first_last_frame"),
            "out_exists": out.is_file(),
            "credits_estimate": res.get("credits"),
            "secrets": "redacted",
        },
    }
    path = evidence_path(FEATURE)
    path.write_text(json.dumps(pack, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({"ok": True, "wrote": str(path.relative_to(ROOT)).replace("\\", "/"), "verified_live": True}, indent=2))
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description="Fal FLF vendor schema lab")
    parser.add_argument("--live", action="store_true", help="Paid live FLF call (egress + FAL_KEY)")
    args = parser.parse_args()
    return cmd_live() if args.live else cmd_status()


if __name__ == "__main__":
    raise SystemExit(main())
