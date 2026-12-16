"""Mood pack × theme lint (free/CPU).

Parses docs/prompts/*/STYLE.md theme hints vs THEME_IDS and preferred slide types
vs ALLOWED_TYPES.

Usage:
    python scripts/mood_lint.py
    python scripts/mood_lint.py --json
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent.parent
PROMPTS = ROOT / "docs" / "prompts"
sys.path.insert(0, str(ROOT / "scripts"))


def _allowed_types() -> set[str]:
    text = (ROOT / "scripts" / "build_deck.py").read_text(encoding="utf-8")
    m = re.search(r"ALLOWED_TYPES\s*=\s*\{([^}]+)\}", text, re.S)
    return set(re.findall(r'"([a-z0-9_]+)"', m.group(1))) if m else set()


def lint_moods() -> dict[str, Any]:
    from theme_catalog import THEME_IDS

    allowed = _allowed_types()
    hard: list[str] = []
    soft: list[str] = []
    rows: list[dict[str, Any]] = []
    moods = sorted(p.name for p in PROMPTS.iterdir() if p.is_dir() and not p.name.startswith(".")) if PROMPTS.is_dir() else []
    for mood in moods:
        style = PROMPTS / mood / "STYLE.md"
        prompt = PROMPTS / mood / "PROMPT.md"
        missing = [n for n, p in (("STYLE.md", style), ("PROMPT.md", prompt)) if not p.is_file()]
        themes: list[str] = []
        types: list[str] = []
        if style.is_file():
            text = style.read_text(encoding="utf-8")
            for m in re.finditer(r"\|\s*`theme`\s*\|\s*`([^`]+)`", text):
                themes.extend(re.findall(r"[a-z][a-z0-9_]+", m.group(1)))
            themes = [t for t in sorted(set(themes)) if t not in ("alt", "theme")]
            # Preferred types listed as `type_name`
            for m in re.finditer(r"`([a-z][a-z0-9_]+)`", text):
                tok = m.group(1)
                if tok in allowed:
                    types.append(tok)
            types = sorted(set(types))
        for th in themes:
            if th not in THEME_IDS:
                hard.append(f"{mood}: unknown theme {th!r} in STYLE.md")
        for t in types:
            if t not in allowed:
                hard.append(f"{mood}: unknown type {t!r}")
        if missing:
            hard.append(f"{mood}: missing {missing}")
        if not themes:
            soft.append(f"{mood}: no theme row in STYLE.md")
        rows.append({"mood": mood, "themes": themes, "types": types, "missing_files": missing})
    return {
        "schema": "dup-presenter.mood_lint.v1",
        "ok": len(hard) == 0,
        "ready": False,
        "moods": len(rows),
        "hard": hard,
        "soft": soft,
        "rows": rows,
        "note": "STYLE hints are advisory for agents — not deck validation",
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args(argv)
    report = lint_moods()
    if args.json:
        print(json.dumps(report, ensure_ascii=False, indent=2))
    else:
        print(f"mood_lint ok={report['ok']} moods={report['moods']} hard={len(report['hard'])}")
        for h in report["hard"]:
            print(f"  HARD {h}")
        for s in report["soft"][:8]:
            print(f"  soft {s}")
    return 0 if report["ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
