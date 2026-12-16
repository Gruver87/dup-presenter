"""Offline vendor schema pack verify (free/CPU) — evidence, not soak.

Scans docs/evidence/vendor_schema/*.json for verified_live / schema fields.
Does not call paid APIs.

Usage:
    python scripts/vendor_pack_verify.py
    python scripts/vendor_pack_verify.py --json
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent.parent
EVIDENCE = ROOT / "docs" / "evidence" / "vendor_schema"
SCHEMA = "dup-presenter.vendor_pack_verify.v1"


def verify_packs(evidence_dir: Path = EVIDENCE) -> dict[str, Any]:
    rows: list[dict[str, Any]] = []
    hard: list[str] = []
    if not evidence_dir.is_dir():
        return {
            "schema": SCHEMA,
            "ok": False,
            "ready": False,
            "hard": [f"missing {evidence_dir}"],
            "packs": [],
            "note": "No vendor evidence dir — not soak",
        }
    for path in sorted(evidence_dir.glob("*.json")):
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except json.JSONDecodeError as exc:
            hard.append(f"{path.name}: json {exc}")
            rows.append({"file": path.name, "ok": False, "error": str(exc)})
            continue
        if not isinstance(data, dict):
            hard.append(f"{path.name}: root not object")
            continue
        live = data.get("verified_live")
        row = {
            "file": path.name,
            "ok": True,
            "verified_live": bool(live) if live is not None else None,
            "vendor": data.get("vendor") or data.get("provider") or path.stem,
            "schema_version": data.get("schema_version") or data.get("schema"),
            "supports_mid_keyframes": data.get("supports_mid_keyframes"),
            "native_audio": data.get("native_audio") or data.get("supports_native_audio"),
            "keys": sorted(data.keys())[:20],
        }
        rows.append(row)
    live_n = sum(1 for r in rows if r.get("verified_live") is True)
    return {
        "schema": SCHEMA,
        "ok": len(hard) == 0,
        "ready": False,
        "packs": len(rows),
        "verified_live_true": live_n,
        "hard": hard,
        "rows": rows,
        "honesty": (
            "Offline evidence scan only — verified_live=true is a lab pack flag, "
            "not soak, not mainnet, not PASS"
        ),
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args(argv)
    report = verify_packs()
    if args.json:
        print(json.dumps(report, ensure_ascii=False, indent=2))
    else:
        print(
            f"vendor_pack_verify ok={report['ok']} packs={report['packs']} "
            f"verified_live_true={report['verified_live_true']}"
        )
        for h in report.get("hard") or []:
            print(f"  HARD {h}")
        for r in report.get("rows") or []:
            print(f"  · {r.get('file')} live={r.get('verified_live')}")
    return 0 if report["ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
