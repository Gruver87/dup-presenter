"""First-class B-roll helpers (Pexels Videos / Coverr / local pack).

Separate from slide ``background`` still/loop path: returns cinema-ready clip
candidates with attribution for oneshot inserts or Media Hub.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent.parent
LOCAL_MANIFEST = ROOT / "assets" / "broll_pack" / "manifest.json"


class BrollMediaError(RuntimeError):
    """B-roll search/fetch failed fail-closed."""


def search_broll(
    query: str,
    *,
    provider: str = "pexels",
    aspect: str = "16:9",
    limit: int = 6,
    offline_only: bool = False,
) -> list[dict[str, Any]]:
    """Search B-roll. ``provider``: pexels|coverr|local|auto."""
    prov = (provider or "pexels").strip().lower()
    if offline_only and prov not in {"local", "auto"}:
        raise BrollMediaError("offline_only refuses cloud B-roll (use provider=local)")
    if prov == "auto":
        # Prefer local when files exist; else pexels; else coverr.
        local = search_broll(query, provider="local", aspect=aspect, limit=limit, offline_only=False)
        if local:
            return local
        if offline_only:
            raise BrollMediaError("auto+offline_only: local pack empty")
        try:
            return search_broll(query, provider="pexels", aspect=aspect, limit=limit)
        except BrollMediaError:
            return search_broll(query, provider="coverr", aspect=aspect, limit=limit)

    if prov == "local":
        return _search_local(query, limit=limit)

    if prov == "pexels":
        from stock_media import StockMediaError, search_stock_items

        try:
            items = search_stock_items("pexels", query, kind="video", limit=limit)
        except StockMediaError as exc:
            raise BrollMediaError(str(exc)) from exc
        return items

    if prov == "coverr":
        from coverr_adapter import CoverrAdapterError, search_videos

        try:
            return search_videos(query, aspect=aspect, limit=limit)
        except CoverrAdapterError as exc:
            raise BrollMediaError(str(exc)) from exc

    raise BrollMediaError(f"unknown B-roll provider {provider!r}; use pexels|coverr|local|auto")


def _search_local(query: str, *, limit: int = 6) -> list[dict[str, Any]]:
    if not LOCAL_MANIFEST.is_file():
        return []
    try:
        data = json.loads(LOCAL_MANIFEST.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return []
    q = " ".join(str(query or "").lower().split())
    tokens = [t for t in q.split() if len(t) > 2]
    out: list[dict[str, Any]] = []
    for it in data.get("items") or []:
        rel = str(it.get("file") or "")
        path = ROOT / rel if rel else None
        if path is None or not path.is_file():
            continue
        blob = " ".join(
            [
                str(it.get("id") or ""),
                str(it.get("title") or ""),
                " ".join(it.get("preset_tags") or []),
                str(it.get("notes") or ""),
            ]
        ).lower()
        if tokens and not any(t in blob for t in tokens):
            continue
        out.append(
            {
                "source": "local_broll_pack",
                "provider": "local",
                "source_id": str(it.get("id") or ""),
                "kind": "video",
                "title": str(it.get("title") or it.get("id") or ""),
                "creator": str(it.get("source") or "local"),
                "license": "see_manifest",
                "source_url": str(it.get("page") or ""),
                "asset_url": rel.replace("\\", "/"),
                "file": rel.replace("\\", "/"),
                "credit": str(it.get("credit") or "Local B-roll pack"),
                "offline": True,
            }
        )
        if len(out) >= limit:
            break
    return out
