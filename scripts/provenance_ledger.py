"""Provenance & license ledger across work/*/assets_meta.json (free/CPU).

Aggregates per-deck asset metadata into one ledger, emits a credits block, and
can refuse commercial use when any asset has unknown/empty licence.

Usage:
    python scripts/provenance_ledger.py
    python scripts/provenance_ledger.py --slug my-deck
    python scripts/provenance_ledger.py --commercial-refuse
    python scripts/provenance_ledger.py --credits
"""
from __future__ import annotations

import argparse
import json
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))

from asset_store import (  # noqa: E402
    ALLOWED_META_LICENCES,
    CREDIT_LICENCES,
    UNLICENSED_VALUES,
    load_assets_meta,
    meta_path_for,
)

WORK = ROOT / "work"
SCHEMA = "dup-presenter.provenance_ledger.v1"


class ProvenanceLedgerError(ValueError):
    """Fail-closed provenance ledger error."""


def _normalize_record(rel: str, raw: dict[str, Any], *, slug: str) -> dict[str, Any]:
    lic = str(raw.get("license") or raw.get("licence") or "unknown").strip().lower()
    if lic not in ALLOWED_META_LICENCES:
        lic = "unknown"
    return {
        "path": str(raw.get("file") or rel).replace("\\", "/"),
        "slug": slug,
        "kind": raw.get("kind") or "",
        "bytes": raw.get("bytes"),
        "license": lic,
        "license_url": str(raw.get("license_url") or ""),
        "creator": str(raw.get("creator") or ""),
        "source": str(raw.get("source") or ""),
        "page_url": str(raw.get("page_url") or ""),
        "title": str(raw.get("title") or ""),
        "needs_credit": bool(raw.get("needs_credit")) or lic in CREDIT_LICENCES,
        "retrieved_at": str(raw.get("updated_at") or raw.get("retrieved_at") or ""),
        "sha256": str(raw.get("sha256") or raw.get("digest") or ""),
    }


def list_slugs_with_meta() -> list[str]:
    if not WORK.is_dir():
        return []
    out: list[str] = []
    for meta in sorted(WORK.glob("*/assets_meta.json")):
        out.append(meta.parent.name)
    return out


def build_ledger(*, slug: str | None = None, commercial_refuse: bool = False) -> dict[str, Any]:
    slugs = [slug] if slug else list_slugs_with_meta()
    assets: list[dict[str, Any]] = []
    errors: list[str] = []
    for s in slugs:
        path = meta_path_for(s)
        if not path.is_file():
            if slug:
                errors.append(f"no assets_meta for slug {s!r}")
            continue
        try:
            meta = load_assets_meta(s)
        except Exception as exc:  # noqa: BLE001 — surface as ledger error
            errors.append(f"{s}: {exc}")
            continue
        for rel, raw in meta.items():
            if not isinstance(raw, dict):
                continue
            assets.append(_normalize_record(str(rel), raw, slug=s))

    unknown = [a for a in assets if a["license"] in UNLICENSED_VALUES]
    needs_credit = [a for a in assets if a["needs_credit"]]
    hard: list[str] = list(errors)
    ok = len(errors) == 0
    if commercial_refuse and unknown:
        ok = False
        hard.append(
            f"{len(unknown)} asset(s) with unknown/empty licence — commercial refuse "
            "(set license in assets_meta or replace asset)"
        )

    return {
        "schema": SCHEMA,
        "generated_utc": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "ok": ok,
        "ready": False,
        "commercial_refuse": bool(commercial_refuse),
        "hard": hard,
        "counts": {
            "slugs": len(slugs),
            "assets": len(assets),
            "unknown_license": len(unknown),
            "needs_credit": len(needs_credit),
        },
        "assets": assets,
        "unknown": [a["path"] for a in unknown],
        "c2pa_binary_embedded": False,
        "honesty": (
            "Ledger from assets_meta only; binary C2PA not claimed. "
            "Not PASS / soak. Pair with write_provenance_sidecar for MP4 binding."
        ),
    }


def credits_markdown(ledger: dict[str, Any]) -> str:
    lines = [
        "# Media credits",
        "",
        "_Auto-generated from provenance ledger. Not a C2PA claim._",
        "",
    ]
    credited = [a for a in ledger.get("assets") or [] if a.get("needs_credit") or a.get("creator") or a.get("source")]
    if not credited:
        lines.append("_(no attribution-required assets in ledger)_")
        lines.append("")
        return "\n".join(lines)
    for a in credited:
        bit = f"- `{a['path']}` — license `{a['license']}`"
        if a.get("creator"):
            bit += f", creator {a['creator']}"
        if a.get("source"):
            bit += f", source {a['source']}"
        if a.get("page_url"):
            bit += f" ([page]({a['page_url']}))"
        lines.append(bit)
    lines.append("")
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Provenance / license ledger from assets_meta")
    parser.add_argument("--slug", default=None)
    parser.add_argument("--commercial-refuse", action="store_true")
    parser.add_argument("--credits", action="store_true", help="Print markdown credits block")
    parser.add_argument("--json", action="store_true")
    parser.add_argument("--write", type=Path, default=None)
    args = parser.parse_args(argv)

    try:
        ledger = build_ledger(slug=args.slug, commercial_refuse=args.commercial_refuse)
    except ProvenanceLedgerError as exc:
        print(f"FAIL: {exc}", file=sys.stderr)
        return 1

    if args.write:
        args.write.parent.mkdir(parents=True, exist_ok=True)
        args.write.write_text(json.dumps(ledger, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        print(f"wrote {args.write}")

    if args.credits:
        print(credits_markdown(ledger))
    elif args.json:
        print(json.dumps(ledger, ensure_ascii=False, indent=2))
    else:
        c = ledger["counts"]
        print(
            f"provenance_ledger ok={ledger['ok']} assets={c['assets']} "
            f"unknown_license={c['unknown_license']} needs_credit={c['needs_credit']}"
        )
        for h in ledger["hard"]:
            print(f"  HARD {h}")
        print(f"  {ledger['honesty']}")
    return 0 if ledger["ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
