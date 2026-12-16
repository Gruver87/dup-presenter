"""Explain reason codes / deck doctor findings (free/CPU).

Usage:
    python scripts/explain.py LQ_CPS
    python scripts/explain.py --deck decks/x.json
    python scripts/explain.py --json LQ_CPS
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent.parent
REGISTRY = ROOT / "config" / "reason_codes.explain.json"
sys.path.insert(0, str(ROOT / "scripts"))

SCHEMA = "dup-presenter.explain.v1"


def load_registry() -> dict[str, Any]:
    if not REGISTRY.is_file():
        return {"codes": {}}
    return json.loads(REGISTRY.read_text(encoding="utf-8"))


def explain_code(code: str) -> dict[str, Any]:
    reg = load_registry()
    codes = reg.get("codes") or {}
    key = str(code or "").strip()
    # Accept layout:detail prefixes
    bare = key.split(":", 1)[-1].strip() if ":" in key else key
    # Extract CODE from "layout:… LQ_CPS" style
    m = re.search(r"\b([A-Z]{2,}(?:_[A-Z0-9]+)+)\b", bare)
    if m and bare not in codes:
        bare = m.group(1)
    entry = codes.get(key) or codes.get(bare)
    if not entry:
        return {
            "schema": SCHEMA,
            "ok": False,
            "ready": False,
            "code": key,
            "known": False,
            "cause": "Unknown reason code — not in reason_codes.explain.json",
            "fix": "Add an entry to config/reason_codes.explain.json or check spelling",
            "doc": "docs/COOKBOOK.md",
        }
    return {
        "schema": SCHEMA,
        "ok": True,
        "ready": False,
        "code": bare if bare in codes else key,
        "known": True,
        "cause": entry.get("cause"),
        "fix": entry.get("fix"),
        "doc": entry.get("doc"),
    }


def explain_deck(deck_path: Path) -> dict[str, Any]:
    from deck_doctor import diagnose_deck

    deck = json.loads(deck_path.read_text(encoding="utf-8"))
    report = diagnose_deck(deck, check_assets=False)
    items: list[dict[str, Any]] = []
    for err in report.get("errors") or []:
        items.append({**explain_code(err), "severity": "error", "raw": err})
    for warn in report.get("warnings") or []:
        # Only attach known codes for warnings that look coded
        if re.search(r"\b([A-Z]{2,}_[A-Z0-9_]+)\b", warn):
            items.append({**explain_code(warn), "severity": "warning", "raw": warn})
    return {
        "schema": SCHEMA,
        "ok": bool(report.get("ok")),
        "ready": False,
        "slug": deck.get("slug"),
        "doctor_ok": bool(report.get("ok")),
        "explanations": items,
        "honesty": "Explain hints only — not Media QA, not PASS/soak",
    }


def coverage_report() -> dict[str, Any]:
    reg = load_registry()
    codes = sorted((reg.get("codes") or {}).keys())
    return {
        "schema": "dup-presenter.explain_coverage.v1",
        "ok": len(codes) > 0,
        "ready": False,
        "count": len(codes),
        "codes": codes,
        "path": str(REGISTRY.relative_to(ROOT)).replace("\\", "/"),
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Explain reason codes / deck findings")
    parser.add_argument("code", nargs="?", default=None)
    parser.add_argument("--deck", type=Path, default=None)
    parser.add_argument("--coverage", action="store_true")
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args(argv)
    if args.coverage:
        out = coverage_report()
    elif args.deck:
        path = args.deck if args.deck.is_absolute() else ROOT / args.deck
        out = explain_deck(path)
    elif args.code:
        out = explain_code(args.code)
    else:
        parser.print_help()
        return 2
    if args.json:
        print(json.dumps(out, ensure_ascii=False, indent=2))
    elif args.coverage:
        print(f"explain coverage codes={out['count']} path={out['path']}")
    elif args.deck:
        print(f"explain deck ok={out['ok']} items={len(out.get('explanations') or [])}")
        for it in out.get("explanations") or []:
            print(f"  [{it.get('severity')}] {it.get('code')}: {it.get('fix')}")
    else:
        print(f"{out.get('code')}: {out.get('cause')}")
        print(f"  fix: {out.get('fix')}")
        print(f"  doc: {out.get('doc')}")
    return 0 if out.get("ok", True) else 1


if __name__ == "__main__":
    raise SystemExit(main())
