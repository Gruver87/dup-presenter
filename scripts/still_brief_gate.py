"""Fail-closed still size gate. No GPU.

Cinema stills must be at least 1920x1080. This gate does not count beads or
grooves: that check is not reliable on the current masters and is not claimed.

Usage:
    python scripts/still_brief_gate.py --still still.png
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any

from PIL import Image

CINEMA_MIN = (1920, 1080)


class StillBriefError(RuntimeError):
    """Raised when a still fails the brief gate."""


def check_still(
    path: Path,
    *,
    min_width: int = CINEMA_MIN[0],
    min_height: int = CINEMA_MIN[1],
) -> dict[str, Any]:
    if not path.is_file():
        raise StillBriefError(f"нет файла: {path}")
    with Image.open(path) as im:
        width, height = im.size
    reasons: list[str] = []
    if width < min_width or height < min_height:
        reasons.append(
            f"стилл {width}x{height} меньше cinema минимума {min_width}x{min_height}"
        )
    return {
        "ok": not reasons,
        "path": str(path),
        "width": width,
        "height": height,
        "reasons": reasons,
        "ready": False,
    }


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Still size gate")
    ap.add_argument("--still", type=Path, required=True)
    ap.add_argument("--min-width", type=int, default=CINEMA_MIN[0])
    ap.add_argument("--min-height", type=int, default=CINEMA_MIN[1])
    args = ap.parse_args(argv)
    try:
        report = check_still(args.still, min_width=args.min_width, min_height=args.min_height)
    except StillBriefError as exc:
        print(json.dumps({"ok": False, "reasons": [str(exc)]}, ensure_ascii=False))
        return 2
    print(json.dumps(report, ensure_ascii=False, indent=2))
    return 0 if report["ok"] else 2


if __name__ == "__main__":
    raise SystemExit(main())
