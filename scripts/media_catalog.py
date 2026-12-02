"""Unified free-media catalog status for console / MCP / Privacy Lock.

Honest inventory of keyed vs offline providers. Never prints secret values.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent.parent
LOCAL_PACK_MANIFEST = ROOT / "assets" / "broll_pack" / "manifest.json"


def _pexels_pixabay_status() -> list[dict[str, Any]]:
    from stock_media import load_media_keys

    keys = load_media_keys()
    return [
        {
            "provider": "pexels",
            "kinds": ["video", "image"],
            "keyed": bool(keys.get("PEXELS_API_KEY")),
            "attribution": "required",
            "offline": False,
            "productized": True,
            "notes": "First-class B-roll via videos/search; 200 req/h free tier",
        },
        {
            "provider": "pixabay",
            "kinds": ["video", "image"],
            "keyed": bool(keys.get("PIXABAY_API_KEY")),
            "attribution": "requested",
            "offline": False,
            "productized": True,
            "notes": "Background + Media Hub",
        },
        {
            "provider": "unsplash",
            "kinds": ["image"],
            "keyed": bool(keys.get("UNSPLASH_API_KEY")),
            "attribution": "required",
            "offline": False,
            "productized": True,
            "notes": "Still photography only",
        },
        {
            "provider": "freesound",
            "kinds": ["audio"],
            "keyed": bool(keys.get("FREESOUND_API_KEY")),
            "attribution": "depends_on_license_filter_cc0",
            "offline": False,
            "productized": True,
            "notes": "CC0 filter in stock_media.search_freesound_audio",
        },
    ]


def _coverr_status() -> dict[str, Any]:
    from coverr_adapter import adapter_status

    st = adapter_status()
    return {
        **st,
        "offline": False,
        "attribution": st.get("attribution") or "required_on_demo_tier",
    }


def _local_pack_status() -> dict[str, Any]:
    present = LOCAL_PACK_MANIFEST.is_file()
    entries = 0
    downloaded = 0
    license_notes = ""
    if present:
        try:
            data = json.loads(LOCAL_PACK_MANIFEST.read_text(encoding="utf-8"))
            items = data.get("items") or []
            entries = len(items)
            license_notes = str(data.get("license_notes") or "")
            for it in items:
                rel = str(it.get("file") or "")
                if rel and (ROOT / rel).is_file():
                    downloaded += 1
        except (OSError, ValueError, TypeError):
            present = False
    return {
        "provider": "local_broll_pack",
        "kinds": ["video"],
        "keyed": False,
        "offline": True,
        "productized": True,
        "manifest": str(LOCAL_PACK_MANIFEST.relative_to(ROOT)).replace("\\", "/") if present else None,
        "entries": entries,
        "downloaded": downloaded,
        "attribution": "see_manifest",
        "license_notes": license_notes
        or "Curated Mixkit/Coverr hero B-roll; fetch via scripts/fetch_broll_pack.py",
        "notes": "No API key; Privacy Lock safe when files already on disk",
    }


def media_catalog_status(*, offline_only: bool = False) -> dict[str, Any]:
    """Return keyed/offline inventory. When offline_only, mark cloud providers unavailable."""
    raw: list[dict[str, Any]] = []
    raw.extend(_pexels_pixabay_status())
    raw.append(_coverr_status())
    raw.append(_local_pack_status())

    providers: list[dict[str, Any]] = []
    for p in raw:
        row = dict(p)
        if offline_only and not row.get("offline"):
            row["available"] = False
            row["reason"] = "privacy_lock_offline_only"
        elif offline_only and row.get("offline"):
            row["available"] = int(row.get("downloaded") or 0) > 0
        else:
            row["available"] = bool(row.get("keyed") or row.get("offline"))
        providers.append(row)

    return {
        "schema": "dup-media-catalog/1",
        "ok": True,
        "offline_only": bool(offline_only),
        "keyed_providers": [p["provider"] for p in providers if p.get("keyed")],
        "offline_providers": [p["provider"] for p in providers if p.get("offline")],
        "providers": providers,
        "honesty": (
            "Catalog reports key presence only — not live API health. "
            "Coverr/Pexels require egress APPROVE when Privacy Lock is off."
        ),
    }
