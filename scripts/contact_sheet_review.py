"""Contact-sheet review — pin QA frame + note for agent follow-up.

Builds on ``visual_qa_frames`` contact sheet (8 stills). Writes
``work/<slug>/contact_sheet_review.json`` (schema v1). Not Media QA PASS.

Usage:
    python scripts/contact_sheet_review.py init --slug <slug>
    python scripts/contact_sheet_review.py pin --slug <slug> --sec 1.2 --note "title clips"
    python scripts/contact_sheet_review.py list --slug <slug> --json
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any
from uuid import uuid4

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))

SCHEMA = "dup-presenter.contact_sheet_review.v1"
WORK_DIR = ROOT / "work"
OUT_DIR = ROOT / "out"
SLUG_RE = re.compile(r"^[A-Za-z0-9_-]{1,80}$")
HONESTY = (
    "Operator pins on Visual QA stills — not Remotion pixel measure, not Media QA PASS"
)


class ContactSheetReviewError(ValueError):
    """Fail-closed contact-sheet review error."""


def _slug(raw: str) -> str:
    clean = (raw or "").strip()
    if not SLUG_RE.match(clean):
        raise ContactSheetReviewError(f"invalid slug: {raw!r}")
    return clean


def review_path(slug: str, *, work_dir: Path = WORK_DIR) -> Path:
    return work_dir / _slug(slug) / "contact_sheet_review.json"


def empty_review(slug: str) -> dict[str, Any]:
    clean = _slug(slug)
    return {
        "schema": SCHEMA,
        "slug": clean,
        "ready": False,
        "source_mp4": f"out/{clean}.mp4",
        "frames": [],
        "pins": [],
        "honesty": HONESTY,
    }


def load_review(slug: str, *, work_dir: Path = WORK_DIR) -> dict[str, Any]:
    path = review_path(slug, work_dir=work_dir)
    if not path.is_file():
        return empty_review(slug)
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise ContactSheetReviewError(f"unreadable review: {exc}") from exc
    if not isinstance(data, dict) or data.get("schema") != SCHEMA:
        raise ContactSheetReviewError("review schema mismatch")
    data.setdefault("ready", False)
    data["ready"] = False
    data.setdefault("pins", [])
    data.setdefault("frames", [])
    data.setdefault("honesty", HONESTY)
    return data


def save_review(review: dict[str, Any], *, work_dir: Path = WORK_DIR) -> Path:
    clean = _slug(str(review.get("slug") or ""))
    review = dict(review)
    review["schema"] = SCHEMA
    review["slug"] = clean
    review["ready"] = False
    review["honesty"] = HONESTY
    path = review_path(clean, work_dir=work_dir)
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".json.part")
    tmp.write_text(json.dumps(review, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    tmp.replace(path)
    return path


def init_from_frames(
    slug: str,
    *,
    out_dir: Path = OUT_DIR,
    work_dir: Path = WORK_DIR,
    max_frames: int = 8,
) -> dict[str, Any]:
    """Extract/reuse QA frames and seed review JSON."""
    from visual_qa_frames import VisualQAError, extract_qa_frames

    clean = _slug(slug)
    try:
        sheet = extract_qa_frames(
            clean, out_dir=out_dir, work_dir=work_dir, max_frames=max_frames
        )
    except VisualQAError as exc:
        raise ContactSheetReviewError(str(exc)) from exc

    review = load_review(clean, work_dir=work_dir)
    frames: list[dict[str, Any]] = []
    for f in sheet.get("frames") or []:
        if not isinstance(f, dict):
            continue
        frames.append(
            {
                "file": str(f.get("file") or ""),
                "sec": float(f.get("sec") or 0),
                "url": str(f.get("url") or f"/qa-frame/{clean}/{f.get('file')}"),
            }
        )
    review["frames"] = frames
    review["source_mp4"] = f"out/{clean}.mp4"
    path = save_review(review, work_dir=work_dir)
    return {
        "ok": True,
        "path": str(path),
        "frame_count": len(frames),
        "pin_count": len(review.get("pins") or []),
        "review": review,
    }


def _nearest_frame(frames: list[dict[str, Any]], sec: float) -> str | None:
    if not frames:
        return None
    best = min(frames, key=lambda f: abs(float(f.get("sec") or 0) - sec))
    return str(best.get("file") or "") or None


def add_pin(
    slug: str,
    *,
    sec: float,
    note: str,
    severity: str = "info",
    frame_file: str | None = None,
    work_dir: Path = WORK_DIR,
) -> dict[str, Any]:
    clean = _slug(slug)
    note_s = str(note or "").strip()
    if not note_s:
        raise ContactSheetReviewError("note is required")
    if len(note_s) > 2000:
        raise ContactSheetReviewError("note too long (max 2000)")
    sev = str(severity or "info").strip().lower()
    if sev not in {"soft", "hard", "info"}:
        raise ContactSheetReviewError("severity must be soft|hard|info")
    try:
        t = float(sec)
    except (TypeError, ValueError) as exc:
        raise ContactSheetReviewError(f"bad sec: {exc}") from exc
    if t < 0:
        raise ContactSheetReviewError("sec must be >= 0")

    review = load_review(clean, work_dir=work_dir)
    ff = (frame_file or "").strip() or _nearest_frame(list(review.get("frames") or []), t)
    pin = {
        "id": f"pin_{uuid4().hex[:10]}",
        "sec": round(t, 3),
        "frame_file": ff,
        "note": note_s,
        "severity": sev,
        "created_utc": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
    }
    pins = list(review.get("pins") or [])
    pins.append(pin)
    review["pins"] = pins
    path = save_review(review, work_dir=work_dir)
    return {"ok": True, "path": str(path), "pin": pin, "pin_count": len(pins)}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Contact-sheet review pins")
    sub = parser.add_subparsers(dest="cmd", required=True)

    p_init = sub.add_parser("init", help="Extract QA frames + seed review JSON")
    p_init.add_argument("--slug", required=True)
    p_init.add_argument("--limit", type=int, default=8)

    p_pin = sub.add_parser("pin", help="Add a pin note at timestamp")
    p_pin.add_argument("--slug", required=True)
    p_pin.add_argument("--sec", type=float, required=True)
    p_pin.add_argument("--note", required=True)
    p_pin.add_argument("--severity", choices=("soft", "hard", "info"), default="info")
    p_pin.add_argument("--frame-file", default=None)

    p_list = sub.add_parser("list", help="Show review JSON")
    p_list.add_argument("--slug", required=True)
    p_list.add_argument("--json", action="store_true")

    args = parser.parse_args(argv)
    try:
        if args.cmd == "init":
            res = init_from_frames(args.slug, max_frames=args.limit)
            print(json.dumps({k: v for k, v in res.items() if k != "review"}, ensure_ascii=False, indent=2))
            return 0
        if args.cmd == "pin":
            res = add_pin(
                args.slug,
                sec=args.sec,
                note=args.note,
                severity=args.severity,
                frame_file=args.frame_file,
            )
            print(json.dumps(res, ensure_ascii=False, indent=2))
            return 0
        if args.cmd == "list":
            review = load_review(args.slug)
            if args.json:
                print(json.dumps(review, ensure_ascii=False, indent=2))
            else:
                print(
                    f"contact_sheet slug={review['slug']} "
                    f"frames={len(review.get('frames') or [])} "
                    f"pins={len(review.get('pins') or [])}"
                )
                for p in review.get("pins") or []:
                    print(f"  [{p['severity']}] @{p['sec']}s {p['note']}")
            return 0
    except ContactSheetReviewError as exc:
        print(f"FAIL: {exc}", file=sys.stderr)
        return 1
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
