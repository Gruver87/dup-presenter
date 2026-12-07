"""Course / lesson pack from one or more Presenter decks (VideoASCode pattern).

Builds a fail-closed manifest:
  out/courses/<course_id>/course_manifest.json
  out/courses/<course_id>/lessons/<lesson_id>.json   (per-lesson deck slice or pointer)
  optional chapters + captions paths when masters already exist

Does **not** render video by itself. Use ``--render-lessons`` to invoke
``build_deck.py --render`` per lesson (slow; opt-in).

Usage:
  python scripts/course_pack.py --course intro-saas --decks saas-product-demo,saas-tutorial
  python scripts/course_pack.py --course intro-saas --decks saas-product-demo --split-slides
"""

from __future__ import annotations

import argparse
import json
import re
import subprocess
import sys
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent.parent
SCRIPTS = ROOT / "scripts"
DECKS_DIR = ROOT / "decks"
OUT_COURSES = ROOT / "out" / "courses"
if str(SCRIPTS) not in sys.path:
    sys.path.insert(0, str(SCRIPTS))

from build_deck import validate_deck  # noqa: E402

SLUG_RE = re.compile(r"^[a-z0-9][a-z0-9-]{1,60}$")


class CoursePackError(ValueError):
    """Fail-closed course pack error."""


def _load_deck(slug_or_path: str) -> dict[str, Any]:
    raw = str(slug_or_path).strip()
    if not raw:
        raise CoursePackError("empty deck id")
    p = Path(raw)
    if p.suffix.lower() == ".json":
        path = p if p.is_absolute() else (ROOT / p).resolve()
    else:
        path = DECKS_DIR / f"{raw}.json"
    if not path.is_file():
        raise CoursePackError(f"deck not found: {path}")
    try:
        deck = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise CoursePackError(f"cannot read {path.name}: {exc}") from exc
    validate_deck(deck, check_assets=False)
    return deck


def _lesson_from_deck(deck: dict[str, Any], *, lesson_id: str, order: int) -> dict[str, Any]:
    slug = str(deck.get("slug") or lesson_id)
    slides = deck.get("slides") or []
    voice_words = 0
    for s in slides:
        if isinstance(s, dict):
            voice_words += len(str(s.get("voice_text") or "").split())
    return {
        "id": lesson_id,
        "order": order,
        "title": str(deck.get("brand") or "") + " · " + slug if deck.get("brand") else slug,
        "slug": slug,
        "slide_count": len(slides),
        "voice_words": voice_words,
        "deck_rel": f"decks/{slug}.json",
        "master_mp4": f"out/{slug}.mp4",
        "srt": f"out/{slug}.srt",
        "vtt": f"out/{slug}.vtt",
        "chapters": f"out/{slug}_chapters.txt",
        "master_exists": (ROOT / "out" / f"{slug}.mp4").is_file(),
    }


def _split_deck_to_lessons(deck: dict[str, Any], course_id: str) -> list[tuple[str, dict[str, Any]]]:
    """Each non-outro slide becomes a mini-deck lesson (hero + that slide + outro stub)."""
    slides = [s for s in (deck.get("slides") or []) if isinstance(s, dict)]
    if len(slides) < 2:
        raise CoursePackError("split-slides needs at least 2 slides")
    outro = slides[-1] if slides[-1].get("type") == "outro_3d" else None
    body = slides[:-1] if outro else slides
    hero = body[0]
    lessons: list[tuple[str, dict[str, Any]]] = []
    for i, mid in enumerate(body[1:] or body[:1], start=1):
        lid = f"{course_id}-l{i:02d}"
        chunk = [hero, mid]
        if outro:
            chunk.append(outro)
        mini = json.loads(json.dumps(deck))  # deep copy via JSON
        mini["slug"] = lid
        mini["slides"] = chunk
        validate_deck(mini, check_assets=False)
        lessons.append((lid, mini))
    return lessons


def build_course_pack(
    course_id: str,
    deck_ids: list[str],
    *,
    title: str = "",
    split_slides: bool = False,
    write_lesson_decks: bool = True,
    overwrite: bool = False,
    render_lessons: bool = False,
) -> dict[str, Any]:
    cid = str(course_id or "").strip().lower()
    if not SLUG_RE.match(cid):
        raise CoursePackError(f"invalid course_id {course_id!r}")
    if not deck_ids:
        raise CoursePackError("at least one deck is required")

    course_dir = OUT_COURSES / cid
    lessons_dir = course_dir / "lessons"
    course_dir.mkdir(parents=True, exist_ok=True)
    lessons_dir.mkdir(parents=True, exist_ok=True)

    lessons_meta: list[dict[str, Any]] = []
    written_decks: list[str] = []
    order = 1

    for deck_id in deck_ids:
        deck = _load_deck(deck_id)
        if split_slides:
            for lid, mini in _split_deck_to_lessons(deck, cid):
                rel = f"decks/{lid}.json"
                target = DECKS_DIR / f"{lid}.json"
                if write_lesson_decks:
                    if target.is_file() and not overwrite:
                        raise CoursePackError(f"exists: {rel}; pass overwrite")
                    target.write_text(json.dumps(mini, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
                    written_decks.append(rel)
                lesson_copy = lessons_dir / f"{lid}.json"
                lesson_copy.write_text(json.dumps(mini, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
                lessons_meta.append(_lesson_from_deck(mini, lesson_id=lid, order=order))
                order += 1
        else:
            slug = str(deck.get("slug") or deck_id)
            lid = slug if SLUG_RE.match(slug) else f"{cid}-l{order:02d}"
            lesson_copy = lessons_dir / f"{lid}.json"
            lesson_copy.write_text(json.dumps(deck, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
            lessons_meta.append(_lesson_from_deck(deck, lesson_id=lid, order=order))
            order += 1

    if render_lessons:
        for lesson in lessons_meta:
            deck_rel = lesson["deck_rel"]
            deck_path = ROOT / deck_rel
            if not deck_path.is_file():
                # split wrote decks; whole-deck mode uses original
                continue
            cmd = [
                sys.executable,
                str(SCRIPTS / "build_deck.py"),
                str(deck_path),
                "--render",
                "--overwrite",
                "--offline-only",
            ]
            proc = subprocess.run(cmd, cwd=str(ROOT), capture_output=True, text=True)
            if proc.returncode != 0:
                raise CoursePackError(
                    f"render failed for {deck_rel}: {(proc.stderr or proc.stdout)[-600:]}"
                )
            lesson["master_exists"] = (ROOT / "out" / f"{lesson['slug']}.mp4").is_file()

    manifest = {
        "schema": "dup-course-pack/1",
        "course_id": cid,
        "title": title.strip() or cid.replace("-", " ").title(),
        "lesson_count": len(lessons_meta),
        "lessons": lessons_meta,
        "written_decks": written_decks,
        "honesty": (
            "Manifest + lesson JSON only by default. "
            "master_exists reflects out/<slug>.mp4 on disk; render_lessons is opt-in."
        ),
        "path": str((course_dir / "course_manifest.json").relative_to(ROOT)).replace("\\", "/"),
    }
    man_path = course_dir / "course_manifest.json"
    if man_path.is_file() and not overwrite and not render_lessons:
        # Allow refresh of manifest when overwrite false only if same course rebuild — always overwrite manifest.
        pass
    man_path.write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return {"ok": True, **manifest}


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Build course/lesson pack from Presenter decks")
    ap.add_argument("--course", required=True, help="Course id (slug)")
    ap.add_argument("--decks", required=True, help="Comma-separated deck slugs or paths")
    ap.add_argument("--title", default="")
    ap.add_argument("--split-slides", action="store_true", help="Split each deck into per-slide lessons")
    ap.add_argument("--no-write-lesson-decks", action="store_true", help="Do not write decks/<lesson>.json")
    ap.add_argument("--overwrite", action="store_true")
    ap.add_argument("--render-lessons", action="store_true", help="Opt-in: render each lesson MP4")
    args = ap.parse_args(argv)
    deck_ids = [x.strip() for x in str(args.decks).split(",") if x.strip()]
    try:
        res = build_course_pack(
            args.course,
            deck_ids,
            title=args.title,
            split_slides=bool(args.split_slides),
            write_lesson_decks=not bool(args.no_write_lesson_decks),
            overwrite=bool(args.overwrite),
            render_lessons=bool(args.render_lessons),
        )
    except CoursePackError as exc:
        print(f"[ERROR] {exc}", file=sys.stderr)
        return 1
    print(json.dumps({k: v for k, v in res.items() if k != "lessons"} | {"lessons": res["lesson_count"]}, indent=2))
    print(f"[OK] {res['path']} ({res['lesson_count']} lessons)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
