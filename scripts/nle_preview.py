"""Bounded NLE preview — scene-level inspect / trim / retime / replace only.

Hard CapCut boundary (non-goals):
  - NO multi-track editor
  - NO effect stacks / transitions marketplace
  - NO freeform composite / keyframes UI
  - NO global deck.camera

Allowed ops (whitelist):
  inspect | trim_slide | retime_slide | replace_slide_media

Usage:
    python scripts/nle_preview.py inspect --deck decks/saas-product-demo.json
    python scripts/nle_preview.py trim_slide --deck decks/x.json --slide s2 --start-sec 1 --end-sec 4 --write
    python scripts/nle_preview.py retime_slide --deck decks/x.json --slide s2 --duration-sec 6 --write
    python scripts/nle_preview.py replace_slide_media --deck decks/x.json --slide s2 --src cinema/foo.mp4 --write
"""
from __future__ import annotations

import argparse
import copy
import json
import sys
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))

from cinema_clip_edit import CinemaClipEditError, trim_cinema_clip  # noqa: E402
from console_system import build_timeline  # noqa: E402

ALLOWED_OPS = frozenset({"inspect", "trim_slide", "retime_slide", "replace_slide_media"})
FORBIDDEN = (
    "multi-track timeline",
    "effect stacks",
    "CapCut-style marketplace",
    "global deck.camera",
    "freeform composite",
    "arbitrary keyframe curves",
)
SCHEMA = "dup-presenter.nle_preview.v1"


class NlePreviewError(ValueError):
    """Fail-closed bounded NLE error."""


def boundary_doc() -> dict[str, Any]:
    return {
        "schema": SCHEMA,
        "allowed_ops": sorted(ALLOWED_OPS),
        "forbidden": list(FORBIDDEN),
        "honesty": "Read-mostly scene ops — not a CapCut clone. ready=false always.",
        "ready": False,
    }


def inspect_deck(deck: dict[str, Any], *, slug: str | None = None) -> dict[str, Any]:
    if not isinstance(deck, dict):
        raise NlePreviewError("deck must be object")
    use_slug = str(slug or deck.get("slug") or "deck")
    timeline = build_timeline(use_slug, deck)
    return {
        "schema": SCHEMA,
        "ok": True,
        "ready": False,
        "op": "inspect",
        "slug": use_slug,
        "slide_count": len(deck.get("slides") or []),
        "timeline": timeline,
        "boundary": boundary_doc(),
        "note": "Durations from voice WAV when present, else word estimate — not Media QA",
    }


def retime_slide(deck: dict[str, Any], slide_id: str, *, duration_sec: float) -> dict[str, Any]:
    if duration_sec < 1.0 or duration_sec > 120.0:
        raise NlePreviewError("duration_sec must be in [1, 120]")
    out = copy.deepcopy(deck)
    slides = out.get("slides")
    if not isinstance(slides, list):
        raise NlePreviewError("slides missing")
    found = False
    for s in slides:
        if isinstance(s, dict) and str(s.get("id")) == slide_id:
            s["duration_sec"] = float(duration_sec)
            found = True
            break
    if not found:
        raise NlePreviewError(f"slide {slide_id!r} not found")
    return out


def replace_slide_media(deck: dict[str, Any], slide_id: str, *, src: str) -> dict[str, Any]:
    cleaned = str(src or "").strip().replace("\\", "/")
    if not cleaned or cleaned.startswith("/") or ".." in cleaned.split("/"):
        raise NlePreviewError(f"unsafe media path: {src!r}")
    if not any(cleaned.lower().endswith(ext) for ext in (".mp4", ".webm", ".mov", ".png", ".jpg", ".jpeg", ".webp")):
        raise NlePreviewError("replace_slide_media supports video/image under public/ only")
    full = ROOT / "public" / cleaned
    if not full.is_file():
        raise NlePreviewError(f"media not found: public/{cleaned}")
    out = copy.deepcopy(deck)
    slides = out.get("slides")
    if not isinstance(slides, list):
        raise NlePreviewError("slides missing")
    for s in slides:
        if not isinstance(s, dict) or str(s.get("id")) != slide_id:
            continue
        st = str(s.get("type") or "")
        if st == "cinema_clip":
            cinema = s.get("cinema")
            if not isinstance(cinema, dict):
                raise NlePreviewError("cinema_clip missing cinema object")
            if cinema.get("shots"):
                raise NlePreviewError("replace_slide_media refuses multi-shot cinema.shots (use single src)")
            cinema["src"] = cleaned
            s["cinema"] = cinema
            return out
        if st == "broll_cinematic":
            broll = s.get("broll") if isinstance(s.get("broll"), dict) else {}
            broll["image"] = cleaned
            s["broll"] = broll
            return out
        raise NlePreviewError(
            f"replace_slide_media supports cinema_clip|broll_cinematic only, got {st!r}"
        )
    raise NlePreviewError(f"slide {slide_id!r} not found")


def apply_op(
    deck: dict[str, Any],
    op: str,
    *,
    slide_id: str | None = None,
    start_sec: float | None = None,
    end_sec: float | None = None,
    duration_sec: float | None = None,
    src: str | None = None,
) -> dict[str, Any]:
    op_l = str(op or "").strip().lower()
    if op_l not in ALLOWED_OPS:
        raise NlePreviewError(
            f"op {op!r} not allowed; allowed={sorted(ALLOWED_OPS)}; "
            f"forbidden includes CapCut-style multi-track/effects"
        )
    if op_l == "inspect":
        return {"deck": deck, "changed": False, "report": inspect_deck(deck)}
    if not slide_id:
        raise NlePreviewError(f"{op_l} requires slide_id")
    if op_l == "trim_slide":
        if start_sec is None:
            raise NlePreviewError("trim_slide requires start_sec")
        try:
            updated = trim_cinema_clip(deck, slide_id, start_sec=float(start_sec), end_sec=end_sec)
        except CinemaClipEditError as exc:
            raise NlePreviewError(str(exc)) from exc
        return {"deck": updated, "changed": True, "report": inspect_deck(updated)}
    if op_l == "retime_slide":
        if duration_sec is None:
            raise NlePreviewError("retime_slide requires duration_sec")
        updated = retime_slide(deck, slide_id, duration_sec=float(duration_sec))
        return {"deck": updated, "changed": True, "report": inspect_deck(updated)}
    if op_l == "replace_slide_media":
        if not src:
            raise NlePreviewError("replace_slide_media requires src")
        updated = replace_slide_media(deck, slide_id, src=src)
        return {"deck": updated, "changed": True, "report": inspect_deck(updated)}
    raise NlePreviewError(f"unhandled op {op_l}")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Bounded NLE preview (not CapCut)")
    parser.add_argument("op", choices=sorted(ALLOWED_OPS))
    parser.add_argument("--deck", type=Path, required=True)
    parser.add_argument("--slide", default=None)
    parser.add_argument("--start-sec", type=float, default=None)
    parser.add_argument("--end-sec", type=float, default=None)
    parser.add_argument("--duration-sec", type=float, default=None)
    parser.add_argument("--src", default=None)
    parser.add_argument("--write", action="store_true", help="Write deck JSON back (default dry inspect/plan)")
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args(argv)

    path = args.deck if args.deck.is_absolute() else ROOT / args.deck
    if not path.is_file():
        print(f"FAIL: deck not found {path}", file=sys.stderr)
        return 2
    try:
        deck = json.loads(path.read_text(encoding="utf-8"))
        result = apply_op(
            deck,
            args.op,
            slide_id=args.slide,
            start_sec=args.start_sec,
            end_sec=args.end_sec,
            duration_sec=args.duration_sec,
            src=args.src,
        )
    except (NlePreviewError, json.JSONDecodeError, OSError) as exc:
        print(f"FAIL: {exc}", file=sys.stderr)
        return 1

    if result["changed"] and args.write:
        path.write_text(json.dumps(result["deck"], ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        result["report"]["written"] = True
        result["report"]["path"] = str(path)
    elif result["changed"] and not args.write:
        result["report"]["written"] = False
        result["report"]["note_write"] = "pass --write to persist (default is dry)"

    if args.json or args.op == "inspect":
        print(json.dumps(result["report"], ensure_ascii=False, indent=2))
    else:
        rep = result["report"]
        print(
            f"nle_preview op={args.op} ok={rep.get('ok')} slides={rep.get('slide_count')} "
            f"written={result['changed'] and args.write}"
        )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
