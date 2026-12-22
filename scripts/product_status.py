"""Honest product snapshot for the local console dashboard.

Reports what is on disk. Does not grade quality and does not claim PASS or soak.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import sys

ROOT = Path(__file__).resolve().parent.parent
_SCRIPTS = Path(__file__).resolve().parent
if str(_SCRIPTS) not in sys.path:
    sys.path.insert(0, str(_SCRIPTS))

from deck_constants import ASPECT_DIMS  # noqa: E402
from director_presets import DIRECTOR_PRESETS  # noqa: E402
from theme_catalog import THEME_IDS  # noqa: E402
from world_plates import plate_status  # noqa: E402

SCHEMA = "dup-presenter.product_status.v1"


def _version() -> str:
    try:
        from dup_presenter import __version__

        return str(__version__)
    except Exception:
        data = json.loads((ROOT / "package.json").read_text(encoding="utf-8"))
        return str(data.get("version") or "unknown")


def _vendor_packs() -> list[dict[str, Any]]:
    folder = ROOT / "docs" / "evidence" / "vendor_schema"
    rows: list[dict[str, Any]] = []
    if not folder.is_dir():
        return rows
    for path in sorted(folder.glob("*.json")):
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            rows.append({"id": path.stem, "verified_live": False, "error": "unreadable"})
            continue
        rows.append(
            {
                "id": path.stem,
                "verified_live": bool(data.get("verified_live")),
            }
        )
    return rows


def _brand_kits() -> int:
    folder = ROOT / "config" / "brands"
    if not folder.is_dir():
        return 0
    return len(list(folder.glob("*.json")))


def product_status() -> dict[str, Any]:
    vendors = _vendor_packs()
    plates = plate_status()
    photos = sum(
        1
        for row in plates
        if row.get("photo_landscape") or row.get("photo_portrait") or row.get("photo_square")
    )
    cycles = sum(1 for row in plates if row.get("cycles_landscape") or row.get("cycles_portrait"))
    return {
        "schema": SCHEMA,
        "ready": False,
        "version": _version(),
        "aspects": [
            {"id": key, "width": dims[0], "height": dims[1]}
            for key, dims in ASPECT_DIMS.items()
        ],
        "themes": len(THEME_IDS),
        "director_presets": len(DIRECTOR_PRESETS),
        "brand_kits": _brand_kits(),
        "caption_clearance": {
            "portrait_caption_bottom": 220,
            "portrait_caption_right": 148,
            "portrait_content_bottom": 400,
            "square_caption_bottom": 72,
            "square_content_bottom": 180,
        },
        "plates": {
            "themes_with_photo": photos,
            "themes_with_cycles": cycles,
            "note": "Photo and Cycles plates attach only when the file is on disk. Illustrated worlds stay the fallback.",
            "rows": plates,
        },
        "vendors": vendors,
        "vendors_live": [row["id"] for row in vendors if row.get("verified_live")],
        "vendors_unverified": [row["id"] for row in vendors if not row.get("verified_live")],
        "open": [
            "Vendor labs stay unverified until a live pack is on disk.",
            "Illustrated worlds are drawings, not photographs.",
            "Incremental Remotion skip is not claimed.",
            "CapCut-grade editor and hosted marketplace are non-goals.",
        ],
        "honesty": "Dashboard status is an inventory of the checkout, not a quality PASS.",
    }
