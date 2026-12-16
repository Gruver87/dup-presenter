"""Deck corpus stats (free/CPU) — type/theme/lang histograms.

Usage:
    python scripts/deck_stats.py
    python scripts/deck_stats.py --json
"""
from __future__ import annotations

import argparse
import json
from collections import Counter
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent.parent
DECKS = ROOT / "decks"


def collect_stats() -> dict[str, Any]:
    types: Counter[str] = Counter()
    themes: Counter[str] = Counter()
    langs: Counter[str] = Counter()
    decks = 0
    slides = 0
    for path in sorted(DECKS.glob("*.json")):
        if path.name.startswith("_"):
            continue
        try:
            deck = json.loads(path.read_text(encoding="utf-8"))
        except json.JSONDecodeError:
            continue
        decks += 1
        themes[str(deck.get("theme") or "(none)")] += 1
        langs[str(deck.get("lang") or "(none)")] += 1
        for s in deck.get("slides") or []:
            if isinstance(s, dict):
                slides += 1
                types[str(s.get("type") or "(none)")] += 1
    return {
        "schema": "dup-presenter.deck_stats.v1",
        "ok": True,
        "ready": False,
        "decks": decks,
        "slides": slides,
        "by_type": dict(types.most_common()),
        "by_theme": dict(themes.most_common()),
        "by_lang": dict(langs.most_common()),
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args(argv)
    report = collect_stats()
    if args.json:
        print(json.dumps(report, ensure_ascii=False, indent=2))
    else:
        print(f"deck_stats decks={report['decks']} slides={report['slides']}")
        print("  types:", ", ".join(f"{k}={v}" for k, v in list(report["by_type"].items())[:12]))
        print("  themes:", ", ".join(f"{k}={v}" for k, v in report["by_theme"].items()))
        print("  langs:", ", ".join(f"{k}={v}" for k, v in report["by_lang"].items()))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
