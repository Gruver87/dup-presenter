"""Scene-hash cache plan (foundation for incremental re-render; free/CPU).

Computes per-slide content hashes bound to style fingerprint. Writes
``work/<slug>/scene_cache_plan.json`` listing which slides are dirty vs last plan.

Honesty: this is a **plan / fingerprint DAG**, not a claim that Remotion skips
unchanged scenes in production yet. Full master still uses render_lock semantics.

Usage:
    python scripts/scene_cache.py decks/saas-product-demo.json
    python scripts/scene_cache.py decks/x.json --write
"""
from __future__ import annotations

import argparse
import hashlib
import json
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))

from style_resolve import StyleResolveError, resolve_styles  # noqa: E402

SCHEMA = "dup-presenter.scene_cache_plan.v1"


def _sha(obj: Any) -> str:
    blob = json.dumps(obj, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode("utf-8")
    return hashlib.sha256(blob).hexdigest()


def style_fingerprint(resolved_report: dict[str, Any]) -> str:
    return _sha(
        {
            "style_fields": resolved_report.get("style_fields"),
            "layers": resolved_report.get("layers"),
            "brand_kit": (resolved_report.get("resolved") or {}).get("brand_kit"),
            "director_preset": (resolved_report.get("resolved") or {}).get("director_preset"),
        }
    )


def slide_hash(slide: dict[str, Any], *, style_fp: str) -> str:
    return _sha({"style_fp": style_fp, "slide": slide})


def build_plan(deck: dict[str, Any], *, previous: dict[str, Any] | None = None) -> dict[str, Any]:
    report = resolve_styles(deck)
    style_fp = style_fingerprint(report)
    resolved = report["resolved"]
    slides = resolved.get("slides") or []
    prev_slides = {}
    if previous and isinstance(previous.get("slides"), dict):
        prev_slides = previous["slides"]
    elif previous and isinstance(previous.get("slides"), list):
        prev_slides = {s["id"]: s for s in previous["slides"] if isinstance(s, dict) and s.get("id")}

    rows: list[dict[str, Any]] = []
    dirty: list[str] = []
    for idx, slide in enumerate(slides):
        if not isinstance(slide, dict):
            continue
        sid = str(slide.get("id") or f"s{idx}")
        h = slide_hash(slide, style_fp=style_fp)
        prev_h = None
        if sid in prev_slides:
            prev_h = prev_slides[sid].get("hash") if isinstance(prev_slides[sid], dict) else None
        is_dirty = prev_h != h
        if is_dirty:
            dirty.append(sid)
        rows.append(
            {
                "id": sid,
                "index": idx,
                "type": slide.get("type"),
                "hash": h,
                "dirty": is_dirty,
                "prev_hash": prev_h,
            }
        )
    return {
        "schema": SCHEMA,
        "ready": False,
        "generated_utc": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "slug": resolved.get("slug"),
        "style_fp": style_fp,
        "slides": rows,
        "dirty_ids": dirty,
        "dirty_count": len(dirty),
        "total": len(rows),
        "tts_cache": {
            "key_fields": ["normalized_text", "voice_id", "engine", "engine_version"],
            "status": "partial",
            "note": "TTS adapters already hash text+voice; scene plan does not yet invalidate audio by style_fp",
        },
        "proxy_render": {
            "status": "not_implemented",
            "note": "Low-res Remotion proxy pass is a planned same-renderer path — not claimed here",
        },
        "honesty": (
            "Fingerprint plan only — does not skip Remotion scene renders yet. "
            "Not PASS/soak. render_lock remains full-file replay authority."
        ),
    }


def plan_path_for(slug: str) -> Path:
    return ROOT / "work" / str(slug) / "scene_cache_plan.json"


def write_plan(deck_path: Path) -> dict[str, Any]:
    deck = json.loads(deck_path.read_text(encoding="utf-8"))
    slug = str(deck.get("slug") or deck_path.stem)
    prev = None
    pp = plan_path_for(slug)
    if pp.is_file():
        try:
            prev = json.loads(pp.read_text(encoding="utf-8"))
        except json.JSONDecodeError:
            prev = None
    plan = build_plan(deck, previous=prev)
    pp.parent.mkdir(parents=True, exist_ok=True)
    # Store as id→hash map friendly for next compare
    store = {
        **plan,
        "slides": {r["id"]: {"hash": r["hash"], "type": r["type"], "index": r["index"]} for r in plan["slides"]},
        "slides_list": plan["slides"],
    }
    pp.write_text(json.dumps(store, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    plan["_path"] = str(pp)
    return plan


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Scene-hash cache plan (incremental foundation)")
    parser.add_argument("deck", type=Path)
    parser.add_argument("--write", action="store_true")
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args(argv)
    path = args.deck if args.deck.is_absolute() else ROOT / args.deck
    if not path.is_file():
        print(f"FAIL: {path}", file=sys.stderr)
        return 2
    try:
        if args.write:
            plan = write_plan(path)
        else:
            deck = json.loads(path.read_text(encoding="utf-8"))
            slug = str(deck.get("slug") or path.stem)
            prev = None
            pp = plan_path_for(slug)
            if pp.is_file():
                prev = json.loads(pp.read_text(encoding="utf-8"))
            plan = build_plan(deck, previous=prev)
    except (StyleResolveError, OSError, json.JSONDecodeError) as exc:
        print(f"FAIL: {exc}", file=sys.stderr)
        return 1
    if args.json:
        print(json.dumps({k: plan[k] for k in plan if not k.startswith("_")}, ensure_ascii=False, indent=2))
    else:
        print(
            f"scene_cache dirty={plan['dirty_count']}/{plan['total']} "
            f"slug={plan.get('slug')} style_fp={str(plan.get('style_fp'))[:12]}…"
        )
        if plan.get("_path"):
            print(f"  wrote {plan['_path']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
