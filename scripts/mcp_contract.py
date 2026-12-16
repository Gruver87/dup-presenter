"""MCP contract hardening helpers (free/CPU) — audit + idempotency + paid preflight.

Does **not** add MCP tools (count stays 18/45). Provides:
  - tool catalog audit (annotations, dry_run on write tools, paid markers)
  - idempotency key store under work/mcp_idempotency/
  - paid preflight checklist (estimate before spend)
  - stable error taxonomy codes

Usage:
    python scripts/mcp_contract.py audit
    python scripts/mcp_contract.py audit --json
"""
from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys
import time
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))

STORE_DIR = ROOT / "work" / "mcp_idempotency"
SCHEMA = "dup-presenter.mcp_contract.v1"

# Tools that can spend money / egress credentials.
# cinema_oneshot: budget required (hard). skeleton_cinema_direct: optional gen (soft if no budget).
PAID_TOOLS = frozenset({"cinema_oneshot", "skeleton_cinema_direct"})
PAID_BUDGET_REQUIRED = frozenset({"cinema_oneshot"})

# Tools that write files; prefer dry_run default true or idempotentHint.
WRITEISH_HINTS = frozenset(
    {
        "run_batch_factory",
        "transcript_cut",
        "import_markdown",
        "import_office",
        "draft_from_prompt",
        "apply_brand_kit",
        "auto_fix_deck",
        "render_deck",
        "cinema_oneshot",
        "write_provenance_sidecar",
    }
)

ERROR_TAXONOMY: dict[str, str] = {
    "MCP_INVALID_PARAMS": "Bad or missing tool arguments",
    "MCP_PROFILE_DENIED": "Tool requires --profile full while session is core",
    "MCP_PAID_ESTIMATE_REQUIRED": "Paid tool refused without estimate/budget gate",
    "MCP_IDEMPOTENCY_REPLAY": "Same idempotency_key returned cached result (no re-spend)",
    "MCP_EGRESS_REQUIRED": "Outbound credentials need interactive egress APPROVE",
    "MCP_QA_HARD_FAIL": "Media QA hard_fails > 0",
    "MCP_NOT_FOUND": "Deck/asset/resource missing",
    "MCP_INTERNAL": "Unexpected failure — see message; not PASS/soak",
}


class McpContractError(ValueError):
    """Fail-closed MCP contract error."""


def _fingerprint(payload: dict[str, Any]) -> str:
    blob = json.dumps(payload, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(blob.encode("utf-8")).hexdigest()


def idempotency_path(key: str) -> Path:
    clean = re.sub(r"[^a-zA-Z0-9._-]{1,128}", "_", str(key or "").strip())[:128]
    if not clean:
        raise McpContractError("idempotency_key empty")
    STORE_DIR.mkdir(parents=True, exist_ok=True)
    return STORE_DIR / f"{clean}.json"


def lookup_idempotency(key: str, *, tool: str, args_fp: str) -> dict[str, Any] | None:
    path = idempotency_path(key)
    if not path.is_file():
        return None
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return None
    if data.get("tool") != tool or data.get("args_fp") != args_fp:
        raise McpContractError(
            f"idempotency_key {key!r} reused with different tool/args "
            f"(refuse silent cross-call replay)"
        )
    return data


def store_idempotency(
    key: str,
    *,
    tool: str,
    args_fp: str,
    result: dict[str, Any],
) -> Path:
    path = idempotency_path(key)
    payload = {
        "schema": "dup-presenter.mcp_idempotency.v1",
        "tool": tool,
        "args_fp": args_fp,
        "created_unix": int(time.time()),
        "result": result,
        "honesty": "Cached tool result for idempotency replay — not PASS/soak",
    }
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return path


def args_fingerprint(tool: str, arguments: dict[str, Any]) -> str:
    # Drop volatile keys that must not bust cache incorrectly.
    cleaned = {k: v for k, v in arguments.items() if k not in {"idempotency_key"}}
    return _fingerprint({"tool": tool, "arguments": cleaned})


def paid_preflight(
    tool: str,
    *,
    estimate: int | None,
    budget: int | None,
    estimate_only: bool = False,
    offline_only: bool = False,
) -> dict[str, Any]:
    """Fail-closed gate before paid MCP tools spend."""
    if tool not in PAID_TOOLS:
        return {"ok": True, "paid": False, "tool": tool}
    if offline_only:
        raise McpContractError(f"{tool}: offline_only refuses paid cloud spend")
    if estimate is None:
        raise McpContractError(
            f"{tool}: {ERROR_TAXONOMY['MCP_PAID_ESTIMATE_REQUIRED']} (estimate missing)"
        )
    if budget is None:
        raise McpContractError(f"{tool}: budget required before spend")
    if int(budget) < int(estimate):
        raise McpContractError(
            f"{tool}: budget {budget} < estimate {estimate} (fail-closed)"
        )
    return {
        "ok": True,
        "paid": True,
        "tool": tool,
        "estimate": int(estimate),
        "budget": int(budget),
        "estimate_only": bool(estimate_only),
        "ready": False,
    }


def audit_tools(tools: list[dict[str, Any]] | None = None) -> dict[str, Any]:
    if tools is None:
        import mcp_server as mcp

        tools = list(mcp.TOOLS)
    soft: list[str] = []
    hard: list[str] = []
    rows: list[dict[str, Any]] = []
    for t in tools:
        name = str(t.get("name") or "")
        ann = t.get("annotations") or {}
        props = ((t.get("inputSchema") or {}).get("properties")) or {}
        has_dry = "dry_run" in props
        # Legacy write=false / estimate_only count as dry-run gates when dry_run absent
        has_write_gate = "write" in props and not has_dry
        has_budget = "budget" in props
        has_estimate_only = "estimate_only" in props
        has_estimate_gate = has_estimate_only and not has_dry
        has_idem = "idempotency_key" in props
        dry_gated = has_dry or has_write_gate or has_estimate_gate
        row = {
            "name": name,
            "readOnlyHint": ann.get("readOnlyHint"),
            "idempotentHint": ann.get("idempotentHint"),
            "destructiveHint": ann.get("destructiveHint"),
            "openWorldHint": ann.get("openWorldHint"),
            "has_dry_run": dry_gated,
            "has_budget": has_budget,
            "has_estimate_only": has_estimate_only,
            "has_idempotency_key": has_idem,
            "paid": name in PAID_TOOLS,
        }
        rows.append(row)
        if name in PAID_BUDGET_REQUIRED and not has_budget:
            hard.append(f"{name}: paid tool missing budget in inputSchema")
        elif name in PAID_TOOLS and not has_budget:
            soft.append(f"{name}: paid-capable tool missing budget in inputSchema")
        if name in PAID_TOOLS and not has_estimate_only:
            soft.append(f"{name}: paid tool missing estimate_only (prefer estimate before spend)")
        if name in WRITEISH_HINTS and not dry_gated and not ann.get("readOnlyHint"):
            soft.append(f"{name}: write-ish tool without dry_run property")
        if ann.get("idempotentHint") is None:
            soft.append(f"{name}: missing idempotentHint annotation")
    return {
        "schema": SCHEMA,
        "ok": len(hard) == 0,
        "ready": False,
        "counts": {"tools": len(rows), "paid": sum(1 for r in rows if r["paid"]), "hard": len(hard), "soft": len(soft)},
        "hard": hard,
        "soft": soft,
        "error_taxonomy": ERROR_TAXONOMY,
        "paid_tools": sorted(PAID_TOOLS),
        "tools": rows,
        "note": "Audit of declared contracts — runtime still fail-closed per tool handler",
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="MCP contract audit / helpers")
    parser.add_argument("cmd", nargs="?", default="audit", choices=("audit",))
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args(argv)
    report = audit_tools()
    if args.json:
        print(json.dumps(report, ensure_ascii=False, indent=2))
    else:
        c = report["counts"]
        print(
            f"mcp_contract ok={report['ok']} tools={c['tools']} paid={c['paid']} "
            f"hard={c['hard']} soft={c['soft']}"
        )
        for h in report["hard"]:
            print(f"  HARD {h}")
        for s in report["soft"][:12]:
            print(f"  soft {s}")
        if len(report["soft"]) > 12:
            print(f"  soft … +{len(report['soft']) - 12} more")
    return 0 if report["ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
