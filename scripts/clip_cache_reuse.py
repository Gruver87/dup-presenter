"""Bounded slide-clip reuse plan (free/CPU).

Inventories work/<slug>/clips/*.mp4 against scene_cache fingerprints.
Fail-closed when transitions are unsafe — never claims Remotion engine skip.

Usage:
    python scripts/clip_cache_reuse.py decks/showcase-before-after.json
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))

from scene_cache import build_plan  # noqa: E402

SCHEMA = "dup-presenter.clip_cache_reuse.v1"
UNSAFE_TRANSITIONS = frozenset({"morph", "whip", "glitch"})


def plan_reuse(deck: dict[str, Any]) -> dict[str, Any]:
    cache = build_plan(deck)
    slug = str(deck.get("slug") or cache.get("slug") or "deck")
    clips_dir = ROOT / "work" / slug / "clips"
    tr = str(deck.get("transition_style") or "fade")
    unsafe = tr in UNSAFE_TRANSITIONS
    reason_codes: list[str] = []
    if unsafe:
        reason_codes.append("cache.incremental_unsafe")
    rows: list[dict[str, Any]] = []
    reusable = 0
    for s in cache.get("slides") or []:
        sid = s["id"]
        clip = clips_dir / f"{sid}.mp4"
        exists = clip.is_file()
        can = bool(exists and not s.get("dirty") and not unsafe)
        if can:
            reusable += 1
        rows.append(
            {
                "id": sid,
                "hash": s.get("hash"),
                "dirty": s.get("dirty"),
                "clip_exists": exists,
                "reuse": can,
                "clip": str(clip.relative_to(ROOT)).replace("\\", "/") if exists else None,
            }
        )
    total = len(rows)
    return {
        "schema": SCHEMA,
        "ok": True,
        "ready": False,
        "slug": slug,
        "transition_style": tr,
        "unsafe_transition": unsafe,
        "reason_codes": reason_codes,
        "style_fp": cache.get("style_fp"),
        "slides": rows,
        "stats": {
            "total": total,
            "reusable": reusable,
            "must_render": total - reusable,
            "cache_hit_ratio": round(reusable / total, 3) if total else 0.0,
        },
        "honesty": (
            "Plan only — concatenating reusable clips is optional operator step. "
            "Not Remotion engine skip. Not PASS/soak. Fail-closed on unsafe transitions."
        ),
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("deck", type=Path)
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args(argv)
    path = args.deck if args.deck.is_absolute() else ROOT / args.deck
    deck = json.loads(path.read_text(encoding="utf-8"))
    report = plan_reuse(deck)
    if args.json:
        print(json.dumps(report, ensure_ascii=False, indent=2))
    else:
        st = report["stats"]
        print(
            f"clip_cache_reuse slug={report['slug']} reusable={st['reusable']}/{st['total']} "
            f"hit={st['cache_hit_ratio']} unsafe={report['unsafe_transition']}"
        )
        for c in report["reason_codes"]:
            print(f"  code {c}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
