"""Media, music, Poly Haven and asset search GET routes for the local DUP Presenter console.

Handlers receive the shared ConsoleCtx explicitly
(see console_context.py); console_get_routes.py assembles the route table.
"""

from __future__ import annotations

import logging
import re
import sys
from pathlib import Path
from typing import Any, Callable
from urllib.parse import parse_qs

_SCRIPTS_DIR = Path(__file__).resolve().parent
if str(_SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(_SCRIPTS_DIR))

from console_context import ConsoleCtx  # noqa: E402
from asset_store import AssetStoreError, inspect_asset, search_free_archives  # noqa: E402
from cloud_llm import cloud_llm_config  # noqa: E402
from llm_client import LLMError, chat_completion  # noqa: E402
from console_system import (  # noqa: E402
    _load_user_env_into_os,
    _valid_slug,
)


def _get_media_catalog(ctx: ConsoleCtx, h: Any, parsed: Any, qs: dict[str, list[str]], srv: Any) -> None:
    """GET /api/media/catalog"""
    try:
        from media_catalog import media_catalog_status

        offline = (qs.get("offline_only") or ["0"])[0].strip().lower() in {"1", "true", "yes"}
        h._json(200, media_catalog_status(offline_only=offline))
    except Exception as exc:  # noqa: BLE001 — surface catalog errors honestly
        h._json(500, {"ok": False, "error": f"{type(exc).__name__}: {exc}"})


def _get_media_hub(ctx: ConsoleCtx, h: Any, parsed: Any, qs: dict[str, list[str]], srv: Any) -> None:
    """GET /api/media/hub"""
    query = (qs.get("q") or [""])[0].strip()
    source = (qs.get("source") or ["wikimedia"])[0].strip().lower()
    kind = (qs.get("kind") or ["image"])[0].strip().lower()
    limit = max(1, min(12, int((qs.get("limit") or ["8"])[0] or 8)))
    if not query:
        h._json(400, {"ok": False, "error": "Query parameter 'q' is required"})
        return
    try:
        if source in {"pexels", "pixabay"}:
            from stock_media import StockMediaError, search_stock_items
            try:
                items = search_stock_items(source, query, kind=kind, limit=limit)
            except StockMediaError as exc:
                h._json(400, {"ok": False, "error": str(exc)})
                return
            h._json(200, {"ok": True, "source": source, "kind": kind, "items": items})
            return
        import archive_sources as arch
        fn_map = {
            "nasa": arch.search_nasa,
            "wikimedia": arch.search_wikimedia,
            "openverse": arch.search_openverse,
            "archive_org": arch.search_archive_org,
            "smithsonian": arch.search_smithsonian,
        }
        if source not in fn_map:
            h._json(400, {"ok": False, "error": f"Unknown source {source!r}; allowed: {sorted(list(fn_map) + ['pexels', 'pixabay'])}"})
            return
        items = fn_map[source](query, kind, limit)
        h._json(200, {"ok": True, "source": source, "kind": kind, "items": items})
    except Exception as exc:
        h._json(502, {"ok": False, "error": f"{type(exc).__name__}: {exc}"})


def _get_music_hub(ctx: ConsoleCtx, h: Any, parsed: Any, qs: dict[str, list[str]], srv: Any) -> None:
    """GET /api/music/hub"""
    query = (qs.get("q") or [""])[0].strip()
    source = (qs.get("source") or ["freepd"])[0].strip().lower()
    limit = max(1, min(16, int((qs.get("limit") or ["8"])[0] or 8)))
    try:
        from music_hub import MusicHubError, search_freepd, search_freesound
        if source == "freepd":
            items = search_freepd(query, limit=limit)
        elif source == "freesound":
            items = search_freesound(query, limit=limit)
        else:
            h._json(400, {"ok": False, "error": f"Unknown music source {source!r}; allowed: ['freepd', 'freesound']"})
            return
        h._json(200, {"ok": True, "source": source, "items": items})
    except MusicHubError as exc:
        h._json(400, {"ok": False, "error": str(exc)})
    except Exception as exc:
        h._json(502, {"ok": False, "error": f"{type(exc).__name__}: {exc}"})


def _get_polyhaven_search(ctx: ConsoleCtx, h: Any, parsed: Any, qs: dict[str, list[str]], srv: Any) -> None:
    """GET /api/polyhaven/search"""
    query = (qs.get("q") or [""])[0].strip()
    kind = (qs.get("kind") or ["hdris"])[0].strip().lower()
    limit = max(1, min(16, int((qs.get("limit") or ["8"])[0] or 8)))
    try:
        from polyhaven_catalog import PolyHavenError, list_local_polyhaven, search_polyhaven
        items = search_polyhaven(query, kind=kind, limit=limit)
        h._json(200, {"ok": True, "kind": kind, "items": items, "local": list_local_polyhaven()})
    except PolyHavenError as exc:
        h._json(502, {"ok": False, "error": str(exc)})
    except Exception as exc:
        h._json(500, {"ok": False, "error": f"{type(exc).__name__}: {exc}"})


def _get_polyhaven_local(ctx: ConsoleCtx, h: Any, parsed: Any, qs: dict[str, list[str]], srv: Any) -> None:
    """GET /api/polyhaven/local"""
    try:
        from polyhaven_catalog import list_local_polyhaven
        h._json(200, {"ok": True, "items": list_local_polyhaven()})
    except Exception as exc:
        h._json(500, {"ok": False, "error": f"{type(exc).__name__}: {exc}"})


def _get_music_catalog(ctx: ConsoleCtx, h: Any, parsed: Any, qs: dict[str, list[str]], srv: Any) -> None:
    """GET /api/music/catalog"""
    try:
        from music_director import MUSIC_CUE_ACTIONS
        from music_library import ALLOWED_MOODS, MUSIC_DIR, scan_music_library
        from sfx_library import LIBRARY_NAMES
        cat = scan_music_library(MUSIC_DIR, write=False)
        h._json(200, {
            "ok": True,
            "tracks": list(cat.get("tracks") or []),
            "allowed_moods": sorted(ALLOWED_MOODS),
            "music_cue_actions": sorted(MUSIC_CUE_ACTIONS),
            "sfx_library": sorted(LIBRARY_NAMES),
        })
    except Exception as exc:
        h._json(500, {"ok": False, "error": f"{type(exc).__name__}: {exc}"})


def _get_assets_inspect(ctx: ConsoleCtx, h: Any, parsed: Any, qs: dict[str, list[str]], srv: Any) -> None:
    """GET /api/assets/inspect"""
    qs = parse_qs(parsed.query)
    raw_slug = (qs.get("slug") or [""])[0]
    rel_file = (qs.get("file") or [""])[0]
    try:
        slug = _valid_slug(raw_slug)
        info = inspect_asset(slug, rel_file)
    except (ValueError, AssetStoreError) as exc:
        h._json(400, {"ok": False, "error": str(exc)})
        return
    h._json(200, {"ok": True, "asset": info})


def _get_assets_search(ctx: ConsoleCtx, h: Any, parsed: Any, qs: dict[str, list[str]], srv: Any) -> None:
    """GET /api/assets/search"""
    qs = parse_qs(parsed.query)
    q = (qs.get("q") or [""])[0].strip()
    kind = (qs.get("kind") or ["any"])[0]
    try:
        lim = int((qs.get("limit") or ["8"])[0])
    except ValueError:
        lim = 8
    translated_q = q
    translate_warning: str | None = None
    if srv.INTERNET_ENABLED and re.search(r"[а-яА-ЯёЁ]", q):
        _load_user_env_into_os()
        cloud = cloud_llm_config()
        if cloud:
            srv._sync_internet_approvals(True)
            api_key, base_url, cloud_model = cloud
            try:
                res = chat_completion(
                    base_url=base_url,
                    api_key=api_key,
                    model=cloud_model,
                    messages=[
                        {
                            "role": "system",
                            "content": "Translate the user's Russian image search request into 2-4 concise English keywords for Wikimedia/NASA/Openverse. Output ONLY the English keywords, no quotes, no punctuation.",
                        },
                        {"role": "user", "content": q},
                    ],
                    temperature=0.0,
                    max_tokens=30,
                    timeout=12.0,
                )
                cand = res.content.strip().strip('"\'.,')
                if cand and len(cand) <= 80:
                    translated_q = cand
            except LLMError as exc:
                translate_warning = f"{type(exc).__name__}: {exc}"
                logging.getLogger(__name__).warning(
                    "Archive search query translation failed; using original query: %s",
                    translate_warning,
                )
    try:
        res = search_free_archives(translated_q, kind=kind, limit=lim)
        if translated_q != q and isinstance(res, dict):
            res["translated_query"] = translated_q
        if translate_warning and isinstance(res, dict):
            res["translate_warning"] = translate_warning
    except AssetStoreError as exc:
        h._json(400, {"ok": False, "error": str(exc)})
        return
    h._json(200, res)


ROUTES: dict[str, Callable[[ConsoleCtx, Any, Any, dict, Any], None]] = {
    "/api/media/catalog": _get_media_catalog,
    "/api/media/hub": _get_media_hub,
    "/api/music/hub": _get_music_hub,
    "/api/polyhaven/search": _get_polyhaven_search,
    "/api/polyhaven/local": _get_polyhaven_local,
    "/api/music/catalog": _get_music_catalog,
    "/api/assets/inspect": _get_assets_inspect,
    "/api/assets/search": _get_assets_search,
}
