"""Reuse-first asset catalog from on-disk manifests (free/CPU).

Scans ``work/*/assets_meta.json`` and ``public/uploads/**`` to list local assets
with licence metadata when present. Prefer catalog hits before free archives /
paid Imagine.

Usage:
    python scripts/asset_catalog.py
    python scripts/asset_catalog.py --json
    python scripts/asset_catalog.py --require-license   # hard-fail unknown in commercial profile
"""
from __future__ import annotations

import argparse
import hashlib
import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent.parent
WORK = ROOT / "work"
UPLOADS = ROOT / "public" / "uploads"
OUT_DEFAULT = WORK / "asset_catalog_index.json"

# Mirror asset_store.ALLOWED_META_LICENCES / UNLICENSED without importing (keeps CLI light).
KNOWN_LICENCES = frozenset({"", "own", "cc0", "pdm", "by", "by-sa", "nasa-media", "unknown"})
UNLICENSED = frozenset({"", "unknown"})
MEDIA_EXTS = frozenset({".jpg", ".jpeg", ".png", ".webp", ".mp4", ".webm", ".mov", ".glb", ".vrm"})


def _sha256(path: Path, *, limit: int | None = 2_000_000) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        remaining = limit if limit is not None else None
        while True:
            chunk = fh.read(1024 * 1024 if remaining is None else min(1024 * 1024, remaining))
            if not chunk:
                break
            h.update(chunk)
            if remaining is not None:
                remaining -= len(chunk)
                if remaining <= 0:
                    break
    return h.hexdigest()


def _entries_from_meta(meta_path: Path) -> list[dict[str, Any]]:
    try:
        data = json.loads(meta_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return []
    items: list[dict[str, Any]] = []
    # Common shapes: {assets: [...]} or flat list or dict keyed by path
    raw = data.get("assets") if isinstance(data, dict) else data
    if isinstance(data, dict) and not isinstance(raw, (list, dict)):
        # maybe map of path -> meta
        raw = data
    if isinstance(raw, list):
        for it in raw:
            if isinstance(it, dict):
                items.append(it)
    elif isinstance(raw, dict):
        for key, val in raw.items():
            if key in {"schema", "slug", "updated", "created"}:
                continue
            if isinstance(val, dict):
                row = dict(val)
                row.setdefault("path", key)
                items.append(row)
            elif isinstance(val, str):
                items.append({"path": key, "licence": val})
    out: list[dict[str, Any]] = []
    for it in items:
        rel = str(it.get("path") or it.get("rel") or it.get("file") or "").replace("\\", "/")
        if not rel:
            continue
        lic = str(it.get("licence") or it.get("license") or "unknown").strip().lower()
        out.append(
            {
                "path": rel,
                "licence": lic if lic in KNOWN_LICENCES else "unknown",
                "source": it.get("source") or it.get("url") or "",
                "creator": it.get("creator") or it.get("author") or "",
                "slug": meta_path.parent.name,
                "meta": str(meta_path.relative_to(ROOT)).replace("\\", "/"),
            }
        )
    return out


def _scan_uploads() -> list[dict[str, Any]]:
    if not UPLOADS.is_dir():
        return []
    rows: list[dict[str, Any]] = []
    for path in sorted(UPLOADS.rglob("*")):
        if not path.is_file() or path.suffix.lower() not in MEDIA_EXTS:
            continue
        rel = path.relative_to(ROOT / "public").as_posix()
        rows.append(
            {
                "path": rel,
                "licence": "unknown",
                "source": "public/uploads",
                "creator": "",
                "slug": path.parent.name,
                "meta": "",
                "bytes": path.stat().st_size,
                "sha256_prefix": _sha256(path)[:16],
            }
        )
    return rows


def build_catalog(*, require_license: bool = False) -> dict[str, Any]:
    from_meta: list[dict[str, Any]] = []
    if WORK.is_dir():
        for meta in sorted(WORK.glob("*/assets_meta.json")):
            from_meta.extend(_entries_from_meta(meta))
    uploads = _scan_uploads()
    # Dedup by path — meta wins over bare upload scan
    by_path: dict[str, dict[str, Any]] = {}
    for row in uploads:
        by_path[row["path"]] = row
    for row in from_meta:
        prev = by_path.get(row["path"], {})
        merged = {**prev, **row}
        by_path[row["path"]] = merged
    assets = sorted(by_path.values(), key=lambda r: r["path"])
    unknown = [a for a in assets if a.get("licence") in UNLICENSED]
    by_hash: dict[str, list[str]] = {}
    for a in assets:
        key = str(a.get("sha256_prefix") or "")
        if key:
            by_hash.setdefault(key, []).append(a["path"])
    duplicates = {k: v for k, v in by_hash.items() if len(v) > 1}
    ok = True
    hard: list[str] = []
    if require_license and unknown:
        ok = False
        hard.append(f"{len(unknown)} asset(s) with unknown/empty licence (commercial refuse)")
    return {
        "schema": "dup-presenter.asset_catalog.v1",
        "generated_utc": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "ok": ok,
        "hard": hard,
        "policy": "reuse-first: catalog → free archives → paid Imagine only with ask + APPROVE",
        "counts": {
            "assets": len(assets),
            "with_meta": sum(1 for a in assets if a.get("meta")),
            "unknown_licence": len(unknown),
            "duplicate_groups": len(duplicates),
        },
        "assets": assets,
        "duplicates": duplicates,
        "note": "Index only — not Media QA, not PASS/soak, not authenticity claim",
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Reuse-first local asset catalog")
    parser.add_argument("--json", action="store_true")
    parser.add_argument("--write", type=Path, default=None, help="Write index JSON (default docs/asset_catalog_index.json when set without path via --write-default)")
    parser.add_argument("--write-default", action="store_true")
    parser.add_argument("--require-license", action="store_true")
    args = parser.parse_args(argv)
    report = build_catalog(require_license=args.require_license)
    out_path = args.write
    if args.write_default:
        out_path = OUT_DEFAULT
    if out_path is not None:
        out_path.parent.mkdir(parents=True, exist_ok=True)
        # Slim file for docs: drop full asset list if huge? Keep full — operator needs it.
        out_path.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        print(f"wrote {out_path}")
    if args.json:
        print(json.dumps(report, ensure_ascii=False, indent=2))
    else:
        c = report["counts"]
        print(
            f"asset_catalog ok={report['ok']} assets={c['assets']} "
            f"unknown_licence={c['unknown_licence']} duplicate_groups={c['duplicate_groups']}"
        )
        for h in report["hard"]:
            print(f"  HARD {h}")
        print(f"  policy: {report['policy']}")
    return 0 if report["ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
