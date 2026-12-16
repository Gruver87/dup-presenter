"""Structural deck diff (free/CPU).

Usage:
    python scripts/deck_diff.py decks/a.json decks/b.json
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent.parent
TRACK = ("theme", "aspect", "lang", "director_preset", "brand_kit", "caption_style", "transition_style")


def diff_decks(a: dict[str, Any], b: dict[str, Any]) -> dict[str, Any]:
    top: list[str] = []
    for k in TRACK:
        if a.get(k) != b.get(k):
            top.append(f"{k}: {a.get(k)!r} → {b.get(k)!r}")
    sa = {str(s.get("id")): s for s in (a.get("slides") or []) if isinstance(s, dict)}
    sb = {str(s.get("id")): s for s in (b.get("slides") or []) if isinstance(s, dict)}
    added = sorted(set(sb) - set(sa))
    removed = sorted(set(sa) - set(sb))
    changed: list[str] = []
    for sid in sorted(set(sa) & set(sb)):
        ca, cb = sa[sid], sb[sid]
        fields = []
        for f in ("type", "title", "voice_text", "duration_sec"):
            if ca.get(f) != cb.get(f):
                fields.append(f)
        if fields:
            changed.append(f"{sid}: {', '.join(fields)}")
    return {
        "schema": "dup-presenter.deck_diff.v1",
        "ok": True,
        "ready": False,
        "top_level": top,
        "slides_added": added,
        "slides_removed": removed,
        "slides_changed": changed,
        "summary": {
            "top_changes": len(top),
            "added": len(added),
            "removed": len(removed),
            "changed": len(changed),
        },
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("deck_a", type=Path)
    parser.add_argument("deck_b", type=Path)
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args(argv)
    pa = args.deck_a if args.deck_a.is_absolute() else ROOT / args.deck_a
    pb = args.deck_b if args.deck_b.is_absolute() else ROOT / args.deck_b
    a = json.loads(pa.read_text(encoding="utf-8"))
    b = json.loads(pb.read_text(encoding="utf-8"))
    report = diff_decks(a, b)
    if args.json:
        print(json.dumps(report, ensure_ascii=False, indent=2))
    else:
        s = report["summary"]
        print(
            f"deck_diff top={s['top_changes']} added={s['added']} "
            f"removed={s['removed']} changed={s['changed']}"
        )
        for line in report["top_level"]:
            print(f"  TOP {line}")
        for sid in report["slides_added"]:
            print(f"  + {sid}")
        for sid in report["slides_removed"]:
            print(f"  - {sid}")
        for line in report["slides_changed"]:
            print(f"  ~ {line}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
