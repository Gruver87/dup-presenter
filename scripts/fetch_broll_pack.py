"""Fetch curated local B-roll pack entries listed in assets/broll_pack/manifest.json.

Fail-closed:
- Empty download_url for mixkit → skip with warning (operator must pin Free URL).
- Coverr entries need COVERR_API_KEY + egress.
- Never invent binaries; never commit API keys.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SCRIPTS = Path(__file__).resolve().parent
MANIFEST = ROOT / "assets" / "broll_pack" / "manifest.json"
FILES_DIR = ROOT / "assets" / "broll_pack" / "files"

if str(SCRIPTS) not in sys.path:
    sys.path.insert(0, str(SCRIPTS))


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Fetch curated offline B-roll pack")
    ap.add_argument("--dry-run", action="store_true", help="List actions only")
    ap.add_argument("--offline-only", action="store_true", help="Refuse Coverr/network fetches")
    args = ap.parse_args(argv)

    if not MANIFEST.is_file():
        print(f"[broll_pack] FAIL: missing {MANIFEST}", file=sys.stderr)
        return 1
    data = json.loads(MANIFEST.read_text(encoding="utf-8"))
    items = data.get("items") or []
    FILES_DIR.mkdir(parents=True, exist_ok=True)
    ok = 0
    skipped = 0
    for it in items:
        dest = ROOT / str(it.get("file") or "")
        if dest.is_file() and dest.stat().st_size > 50_000:
            print(f"[broll_pack] cached {it.get('id')}: {dest.relative_to(ROOT)}")
            ok += 1
            continue
        source = str(it.get("source") or "").lower()
        if source == "mixkit":
            url = str(it.get("download_url") or "").strip()
            if not url.startswith("https://"):
                print(f"[broll_pack] SKIP {it.get('id')}: pin download_url from Mixkit Free page")
                skipped += 1
                continue
            if args.offline_only:
                print(f"[broll_pack] SKIP {it.get('id')}: offline_only")
                skipped += 1
                continue
            if args.dry_run:
                print(f"[broll_pack] would download mixkit → {dest}")
                continue
            import httpx

            dest.parent.mkdir(parents=True, exist_ok=True)
            with httpx.Client(timeout=120.0, follow_redirects=True) as client:
                r = client.get(url)
                r.raise_for_status()
                dest.write_bytes(r.content)
            print(f"[broll_pack] OK mixkit {it.get('id')} ({dest.stat().st_size} bytes)")
            ok += 1
        elif source == "coverr":
            if args.offline_only:
                print(f"[broll_pack] SKIP {it.get('id')}: offline_only blocks Coverr")
                skipped += 1
                continue
            q = str(it.get("coverr_query") or "").strip()
            if not q:
                print(f"[broll_pack] SKIP {it.get('id')}: missing coverr_query")
                skipped += 1
                continue
            if args.dry_run:
                print(f"[broll_pack] would Coverr-search {q!r} → {dest}")
                continue
            from coverr_adapter import CoverrAdapterError, download_video, search_videos

            try:
                hits = search_videos(q, limit=3)
                if not hits:
                    raise CoverrAdapterError(f"no hits for {q!r}")
                cached = download_video(hits[0])
                dest.parent.mkdir(parents=True, exist_ok=True)
                dest.write_bytes(cached.read_bytes())
            except CoverrAdapterError as exc:
                print(f"[broll_pack] FAIL {it.get('id')}: {exc}", file=sys.stderr)
                skipped += 1
                continue
            print(f"[broll_pack] OK coverr {it.get('id')} ({dest.stat().st_size} bytes)")
            ok += 1
        else:
            print(f"[broll_pack] SKIP {it.get('id')}: unknown source {source!r}")
            skipped += 1
    print(json.dumps({"ok": True, "downloaded_or_cached": ok, "skipped": skipped}, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
