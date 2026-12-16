"""MCP catalog scorecard (free/CPU) — coverage artifact, not Glama claim.

Usage:
    python scripts/mcp_score.py
    python scripts/mcp_score.py --json
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))

SCHEMA = "dup-presenter.mcp_score.v1"


def build_score() -> dict[str, Any]:
    import mcp_contract as mc
    import mcp_server as mcp

    audit = mc.audit_tools()
    tools = list(mcp.TOOLS)
    core = sorted(mcp.CORE_TOOL_NAMES)
    full = sorted(t["name"] for t in tools)
    with_examples = 0
    with_output = 0
    for t in tools:
        # "example" not always present; count description length as soft signal
        if t.get("description") and len(str(t["description"])) > 80:
            with_examples += 1
        if t["name"] in getattr(mcp, "OUTPUT_SCHEMAS", {}):
            with_output += 1
    resources = []
    try:
        resources = list(mcp._list_resources())
    except Exception:  # noqa: BLE001
        resources = []
    return {
        "schema": SCHEMA,
        "ok": bool(audit.get("ok")),
        "ready": False,
        "counts": {
            "tools_full": len(full),
            "tools_core": len(core),
            "resources": len(resources),
            "paid": audit["counts"]["paid"],
            "hard": audit["counts"]["hard"],
            "soft": audit["counts"]["soft"],
            "with_long_description": with_examples,
            "with_output_schema": with_output,
        },
        "ratios": {
            "mcp_contract_hard_zero": audit["counts"]["hard"] == 0,
            "dry_run_gates_ok": not any("without dry_run" in s for s in audit.get("soft") or []),
            "core_le_full": len(core) <= len(full),
        },
        "core": core,
        "full": full,
        "resource_uris": [r.get("uri") for r in resources],
        "honesty": "Scorecard of declared contracts — not Glama score, not PASS/soak, not latency SLA",
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--json", action="store_true")
    parser.add_argument("--write", action="store_true")
    args = parser.parse_args(argv)
    score = build_score()
    if args.write:
        out = ROOT / "docs" / "mcp_score.json"
        out.write_text(json.dumps(score, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        print(f"wrote {out.relative_to(ROOT)}")
    if args.json or not args.write:
        if args.json:
            print(json.dumps(score, ensure_ascii=False, indent=2))
        else:
            c = score["counts"]
            print(
                f"mcp_score ok={score['ok']} full={c['tools_full']} core={c['tools_core']} "
                f"resources={c['resources']} soft={c['soft']} hard={c['hard']}"
            )
    return 0 if score["ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
