"""YouTube chapters / description validator + writer (free/CPU).

Uses deck_resolved or deck slides. Fail-closed on YouTube chapter rules.

Usage:
    python scripts/publish_youtube.py --deck decks/showcase-before-after.json
    python scripts/publish_youtube.py --resolved src/generated/deck_resolved.json --write
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent.parent
SCHEMA = "dup-presenter.publish_youtube.v1"
MIN_CHAPTERS = 3
MIN_GAP_SEC = 10.0


def _fmt(sec: float) -> str:
    s = max(0, int(sec))
    h, rem = divmod(s, 3600)
    m, sec2 = divmod(rem, 60)
    if h:
        return f"{h}:{m:02d}:{sec2:02d}"
    return f"{m}:{sec2:02d}"


def chapters_from_slides(slides: list[Any]) -> list[dict[str, Any]]:
    chapters: list[dict[str, Any]] = []
    running = 0.0
    for idx, s in enumerate(slides):
        if not isinstance(s, dict):
            continue
        start = 0.0 if idx == 0 else float(s.get("start_sec", running))
        title = " ".join(str(s.get("title") or s.get("id") or f"s{idx}").split())
        chapters.append({"start_sec": round(start, 2), "time": _fmt(start), "title": title, "id": s.get("id")})
        running = start + float(s.get("duration_sec") or 4.0)
    return chapters


def validate_chapters(chapters: list[dict[str, Any]]) -> dict[str, Any]:
    hard: list[str] = []
    soft: list[str] = []
    if not chapters:
        hard.append("no chapters")
        return {"ok": False, "hard": hard, "soft": soft, "reason_codes": ["publish.chapters_invalid"]}
    first = chapters[0].get("start_sec")
    if first is None or abs(float(first)) > 1e-9:
        hard.append("first chapter must start at 00:00")
    if len(chapters) < MIN_CHAPTERS:
        soft.append(f"YouTube recommends ≥{MIN_CHAPTERS} chapters (got {len(chapters)})")
    for i in range(1, len(chapters)):
        gap = float(chapters[i]["start_sec"]) - float(chapters[i - 1]["start_sec"])
        if gap < MIN_GAP_SEC:
            soft.append(f"chapter gap {gap:.1f}s < {MIN_GAP_SEC}s between {chapters[i-1].get('id')}→{chapters[i].get('id')}")
    codes = ["publish.chapters_invalid"] if hard else []
    return {"ok": len(hard) == 0, "hard": hard, "soft": soft, "reason_codes": codes}


def build_pack(deck_or_resolved: dict[str, Any]) -> dict[str, Any]:
    slides = deck_or_resolved.get("slides") or []
    chapters = chapters_from_slides(slides if isinstance(slides, list) else [])
    val = validate_chapters(chapters)
    slug = deck_or_resolved.get("slug") or "deck"
    lines = [f"{c['time']} {c['title']}" for c in chapters]
    desc = [
        str(deck_or_resolved.get("brand") or "DUP Presenter"),
        "",
        "Chapters:",
        *lines,
        "",
        "Not financial advice. ready=false. Media QA hard_fails=0 ≠ PASS/soak.",
    ]
    return {
        "schema": SCHEMA,
        "ok": bool(val["ok"]),
        "ready": False,
        "slug": slug,
        "chapters": chapters,
        "validation": val,
        "chapters_txt": "\n".join(lines) + "\n",
        "description_md": "\n".join(desc) + "\n",
        "honesty": "YouTube pack aid — not upload, not PASS/soak",
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--deck", type=Path, default=None)
    parser.add_argument("--resolved", type=Path, default=None)
    parser.add_argument("--write", action="store_true")
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args(argv)
    data: dict[str, Any] = {}
    if args.resolved:
        rp = args.resolved if args.resolved.is_absolute() else ROOT / args.resolved
        data = json.loads(rp.read_text(encoding="utf-8"))
    if args.deck:
        dp = args.deck if args.deck.is_absolute() else ROOT / args.deck
        data = json.loads(dp.read_text(encoding="utf-8"))
    if not data:
        print("FAIL: --deck or --resolved required", file=sys.stderr)
        return 2
    pack = build_pack(data)
    if args.write:
        out = ROOT / "out"
        out.mkdir(parents=True, exist_ok=True)
        slug = pack["slug"]
        (out / f"{slug}_youtube_chapters.txt").write_text(pack["chapters_txt"], encoding="utf-8")
        (out / f"{slug}_youtube_description.md").write_text(pack["description_md"], encoding="utf-8")
        print(f"wrote {slug}_youtube_chapters.txt {slug}_youtube_description.md")
    if args.json:
        slim = {k: v for k, v in pack.items() if k not in ("chapters_txt", "description_md")}
        print(json.dumps(slim, ensure_ascii=False, indent=2))
    else:
        v = pack["validation"]
        print(f"publish_youtube ok={pack['ok']} chapters={len(pack['chapters'])} soft={len(v['soft'])}")
        for h in v["hard"]:
            print(f"  HARD {h}")
        for s in v["soft"]:
            print(f"  soft {s}")
    return 0 if pack["ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
