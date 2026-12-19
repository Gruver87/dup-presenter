"""Deck schema migration helpers (v1) — free/CPU.

Currently: stamp ``schema_version``, fill default lang/theme when missing,
refuse unknown types. Not a silent rewrite of creative content.

Usage:
    python scripts/deck_migrate.py decks/x.json --dry-run
    python scripts/deck_migrate.py decks/x.json --write
"""
from __future__ import annotations

import argparse
import copy
import json
import re
import sys
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent.parent
TARGET = "1"


def _allowed_types() -> set[str]:
    text = (ROOT / "scripts" / "deck_constants.py").read_text(encoding="utf-8")
    m = re.search(r"ALLOWED_TYPES\s*=\s*\{([^}]+)\}", text, re.S)
    return set(re.findall(r'"([a-z0-9_]+)"', m.group(1))) if m else set()


def migrate_deck(deck: dict[str, Any]) -> tuple[dict[str, Any], list[str]]:
    out = copy.deepcopy(deck)
    changes: list[str] = []
    if out.get("schema_version") != TARGET:
        out["schema_version"] = TARGET
        changes.append(f"schema_version={TARGET}")
    if not out.get("lang"):
        voice = out.get("voice") or {}
        lang = voice.get("lang") or "ru"
        out["lang"] = lang if lang in ("ru", "en") else "ru"
        changes.append(f"lang={out['lang']} (defaulted)")
    if not out.get("theme"):
        out["theme"] = "neon_cyber"
        changes.append("theme=neon_cyber (defaulted)")
    allowed = _allowed_types()
    for idx, slide in enumerate(out.get("slides") or []):
        if not isinstance(slide, dict):
            continue
        st = slide.get("type")
        if st and st not in allowed:
            raise ValueError(f"slides[{idx}] unknown type {st!r} — refuse migrate")
    return out, changes


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("deck", type=Path)
    parser.add_argument("--write", action="store_true")
    parser.add_argument("--dry-run", action="store_true", default=True)
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args(argv)
    # --write implies not dry
    dry = not args.write
    path = args.deck if args.deck.is_absolute() else ROOT / args.deck
    deck = json.loads(path.read_text(encoding="utf-8"))
    try:
        updated, changes = migrate_deck(deck)
    except ValueError as exc:
        print(f"FAIL: {exc}", file=sys.stderr)
        return 1
    report = {
        "schema": "dup-presenter.deck_migrate.v1",
        "ok": True,
        "ready": False,
        "path": str(path),
        "changes": changes,
        "written": False,
        "target_schema_version": TARGET,
    }
    if not dry and changes:
        path.write_text(json.dumps(updated, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        report["written"] = True
    if args.json:
        print(json.dumps(report, ensure_ascii=False, indent=2))
    else:
        print(f"deck_migrate changes={len(changes)} written={report['written']}")
        for c in changes:
            print(f"  · {c}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
