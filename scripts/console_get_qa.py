"""Video QA and reframe GET routes for the local DUP Presenter console.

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
from console_system import (  # noqa: E402
    _valid_slug,
)


def _get_qa_videos(ctx: ConsoleCtx, h: Any, parsed: Any, qs: dict[str, list[str]], srv: Any) -> None:
    """GET /api/qa/videos"""
    videos = sorted(p.stem for p in ctx.out_dir.glob("*.mp4") if p.is_file())
    h._json(200, {"ok": True, "videos": videos})


def _get_reframe_windows(ctx: ConsoleCtx, h: Any, parsed: Any, qs: dict[str, list[str]], srv: Any) -> None:
    """GET /api/reframe/windows"""
    slug = (qs.get("slug") or [""])[0]
    try:
        clean = _valid_slug(slug)
        length = float((qs.get("length") or ["45"])[0])
        clips = int((qs.get("clips") or ["3"])[0])
    except (ValueError, TypeError) as exc:
        h._json(400, {"ok": False, "error": f"invalid reframe query: {exc}"})
        return
    try:
        from reframe_viral import ReframeError, find_viral_windows
        h._json(200, find_viral_windows(ctx.out_dir / f"{clean}.mp4", clip_sec=length, top_n=clips))
    except ReframeError as exc:
        h._json(400, {"ok": False, "error": str(exc)})
    except Exception as exc:
        h._json(500, {"ok": False, "error": f"{type(exc).__name__}: {exc}"})


def _get_qa_flags(ctx: ConsoleCtx, h: Any, parsed: Any, qs: dict[str, list[str]], srv: Any) -> None:
    """GET /api/qa/flags"""
    slug = (qs.get("slug") or [""])[0]
    try:
        from visual_qa_frames import VisualQAError, analyze_video_flags
        h._json(200, analyze_video_flags(slug, out_dir=ctx.out_dir, work_dir=ctx.work_dir))
    except VisualQAError as exc:
        h._json(404, {"ok": False, "error": str(exc)})
    except Exception as exc:
        h._json(500, {"ok": False, "error": f"{type(exc).__name__}: {exc}"})


def _get_qa_frames(ctx: ConsoleCtx, h: Any, parsed: Any, qs: dict[str, list[str]], srv: Any) -> None:
    """GET /api/qa/frames"""
    slug = (qs.get("slug") or [""])[0]
    max_f = int((qs.get("limit") or ["8"])[0] or 8)
    try:
        from visual_qa_frames import VisualQAError, extract_qa_frames
        h._json(200, extract_qa_frames(slug, out_dir=ctx.out_dir, work_dir=ctx.work_dir, max_frames=max_f))
    except VisualQAError as exc:
        h._json(404, {"ok": False, "error": str(exc)})
    except Exception as exc:
        h._json(500, {"ok": False, "error": f"{type(exc).__name__}: {exc}"})


def _get_qa_frame_full(ctx: ConsoleCtx, h: Any, parsed: Any, qs: dict[str, list[str]], srv: Any) -> None:
    """GET /api/qa/frame-full"""
    slug = (qs.get("slug") or [""])[0]
    sec_raw = (qs.get("sec") or [""])[0]
    try:
        from visual_qa_frames import VisualQAError, extract_full_frame
        h._json(200, extract_full_frame(slug, float(sec_raw), out_dir=ctx.out_dir, work_dir=ctx.work_dir))
    except (VisualQAError, ValueError) as exc:
        h._json(400, {"ok": False, "error": str(exc)})
    except Exception as exc:
        h._json(500, {"ok": False, "error": f"{type(exc).__name__}: {exc}"})


def _get_qa_compare(ctx: ConsoleCtx, h: Any, parsed: Any, qs: dict[str, list[str]], srv: Any) -> None:
    """GET /api/qa/compare"""
    before_slug = (qs.get("before") or [""])[0]
    after_slug = (qs.get("after") or [""])[0]
    sec_raw = (qs.get("sec") or ["1.0"])[0]
    try:
        from visual_qa_frames import VisualQAError, compare_qa_videos
        h._json(200, compare_qa_videos(before_slug, after_slug, float(sec_raw), out_dir=ctx.out_dir, work_dir=ctx.work_dir))
    except (VisualQAError, ValueError) as exc:
        h._json(400, {"ok": False, "error": str(exc)})
    except Exception as exc:
        h._json(500, {"ok": False, "error": f"{type(exc).__name__}: {exc}"})


def _get_qa_contact_sheet(ctx: ConsoleCtx, h: Any, parsed: Any, qs: dict[str, list[str]], srv: Any) -> None:
    """GET /api/qa/contact-sheet"""
    slug = (qs.get("slug") or [""])[0]
    try:
        from contact_sheet_review import ContactSheetReviewError, load_review

        review = load_review(slug, work_dir=ctx.work_dir)
        h._json(200, {"ok": True, **review})
    except ContactSheetReviewError as exc:
        h._json(400, {"ok": False, "error": str(exc)})
    except Exception as exc:
        h._json(500, {"ok": False, "error": f"{type(exc).__name__}: {exc}"})


ROUTES: dict[str, Callable[[ConsoleCtx, Any, Any, dict, Any], None]] = {
    "/api/qa/videos": _get_qa_videos,
    "/api/reframe/windows": _get_reframe_windows,
    "/api/qa/flags": _get_qa_flags,
    "/api/qa/frames": _get_qa_frames,
    "/api/qa/frame-full": _get_qa_frame_full,
    "/api/qa/compare": _get_qa_compare,
    "/api/qa/contact-sheet": _get_qa_contact_sheet,
}
