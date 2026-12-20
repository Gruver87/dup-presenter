"""Timeline studio (07) GET API routes for the local DUP Presenter console.

Handlers receive the shared ConsoleCtx explicitly
(see console_context.py); console_get_routes.py assembles the route table.
"""

from __future__ import annotations

import sys
from pathlib import Path
from typing import Any, Callable

_SCRIPTS_DIR = Path(__file__).resolve().parent
if str(_SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(_SCRIPTS_DIR))

from console_context import ConsoleCtx  # noqa: E402
import timeline_studio as tl  # noqa: E402


def _get_tl_projects(ctx: ConsoleCtx, h: Any, parsed: Any, qs: dict[str, list[str]], srv: Any) -> None:
    """GET /api/tl/projects"""
    h._json(200, {"ok": True, "projects": tl.list_projects()})


def _get_tl_project(ctx: ConsoleCtx, h: Any, parsed: Any, qs: dict[str, list[str]], srv: Any) -> None:
    """GET /api/tl/project"""
    slug = (qs.get("slug") or [""])[0].strip()
    try:
        proj = tl.load_project(slug, create=True)
    except tl.TimelineError as exc:
        h._json(400, {"ok": False, "error": str(exc)})
        return
    h._json(200, {"ok": True, "project": proj, "projects": tl.list_projects()})


def _get_tl_job(ctx: ConsoleCtx, h: Any, parsed: Any, qs: dict[str, list[str]], srv: Any) -> None:
    """GET /api/tl/job"""
    try:
        job = tl.get_job((qs.get("id") or [""])[0])
    except tl.TimelineError as exc:
        h._json(404, {"ok": False, "error": str(exc)})
        return
    h._json(200, {"ok": True, "job": job})


def _get_tl_recipes(ctx: ConsoleCtx, h: Any, parsed: Any, qs: dict[str, list[str]], srv: Any) -> None:
    """GET /api/tl/recipes"""
    import studio_graph
    import studio_recipes

    h._json(200, {"ok": True, "recipes": studio_recipes.list_recipes() + studio_graph.as_recipes(),
                  "node_types": studio_graph.node_schema()})


def _get_tl_workers(ctx: ConsoleCtx, h: Any, parsed: Any, qs: dict[str, list[str]], srv: Any) -> None:
    """GET /api/tl/workers"""
    h._json(200, {"ok": True, **tl.workers_status()})


def _get_tl_jobs(ctx: ConsoleCtx, h: Any, parsed: Any, qs: dict[str, list[str]], srv: Any) -> None:
    """GET /api/tl/jobs"""
    h._json(200, {"ok": True, "jobs": tl.list_jobs(), "system": tl.system_stats(), "cache": tl.result_cache.stats()})


def _get_tl_models(ctx: ConsoleCtx, h: Any, parsed: Any, qs: dict[str, list[str]], srv: Any) -> None:
    """GET /api/tl/models"""
    h._json(200, {"ok": True, "models": tl.list_models3d(), "voices": list(tl.RU_VOICES), "luts": tl.list_luts()})


ROUTES: dict[str, Callable[[ConsoleCtx, Any, Any, dict, Any], None]] = {
    "/api/tl/projects": _get_tl_projects,
    "/api/tl/project": _get_tl_project,
    "/api/tl/job": _get_tl_job,
    "/api/tl/recipes": _get_tl_recipes,
    "/api/tl/workers": _get_tl_workers,
    "/api/tl/jobs": _get_tl_jobs,
    "/api/tl/models": _get_tl_models,
}
