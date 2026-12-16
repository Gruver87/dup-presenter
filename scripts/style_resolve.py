"""Style precedence + resolved_deck artifact (free/CPU).

Precedence (documented + enforced):
  1. Explicit deck keys (already set) win
  2. brand_kit fills gaps (override_existing=False)
  3. director_preset fills remaining gaps
  4. optional mood STYLE hints are advisory only (lint elsewhere)

Writes ``work/<slug>/resolved_deck.json`` with provenance of which layer set each field.

Usage:
    python scripts/style_resolve.py decks/saas-product-demo.json
    python scripts/style_resolve.py decks/x.json --write
"""
from __future__ import annotations

import argparse
import copy
import json
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))

from brand_kits import BrandKitError, apply_brand_kit  # noqa: E402
from director_presets import DirectorPresetError, apply_director_preset  # noqa: E402

PRECEDENCE = ("explicit_deck", "brand_kit", "director_preset")
TRACKED = (
    "theme",
    "aspect",
    "caption_style",
    "transition_style",
    "transition_frames",
    "sfx_enabled",
    "sfx_volume",
    "brand",
    "burn_captions",
)
SCHEMA = "dup-presenter.resolved_deck.v1"


class StyleResolveError(ValueError):
    """Fail-closed style resolve error."""


def _snapshot(deck: dict[str, Any]) -> dict[str, Any]:
    return {k: copy.deepcopy(deck[k]) for k in TRACKED if k in deck}


def resolve_styles(deck: dict[str, Any]) -> dict[str, Any]:
    if not isinstance(deck, dict):
        raise StyleResolveError("deck must be object")
    work = copy.deepcopy(deck)
    layers: dict[str, str] = {k: "explicit_deck" for k in _snapshot(work)}
    before = _snapshot(work)

    bk = work.get("brand_kit")
    if bk is not None and str(bk).strip():
        try:
            work, _changes = apply_brand_kit(work, str(bk).strip(), override_existing=False)
        except BrandKitError as exc:
            raise StyleResolveError(str(exc)) from exc
        after = _snapshot(work)
        for k, v in after.items():
            if k not in before or before[k] != v:
                if k not in before:
                    layers[k] = "brand_kit"
        before = after

    dp = work.get("director_preset")
    if dp is not None and str(dp).strip():
        try:
            work = apply_director_preset(work, str(dp).strip(), override_existing=False)
        except DirectorPresetError as exc:
            raise StyleResolveError(str(exc)) from exc
        after = _snapshot(work)
        for k, v in after.items():
            if k not in before or before.get(k) != v:
                if layers.get(k) != "explicit_deck":
                    # only attribute if newly filled
                    if k not in layers or layers[k] == "brand_kit":
                        if k not in before or before.get(k) != v:
                            if k not in layers or before.get(k) != v:
                                layers[k] = "director_preset" if k not in layers or layers[k] != "explicit_deck" else layers[k]
        # Recompute layers carefully: explicit keys present in original deck stay explicit
        original = _snapshot(deck)
        for k in TRACKED:
            if k in original:
                layers[k] = "explicit_deck"
            elif k in work and layers.get(k) not in PRECEDENCE:
                layers[k] = "director_preset"

    # Final layer map from original vs final
    original = _snapshot(deck)
    final = _snapshot(work)
    layer_map: dict[str, str] = {}
    for k, v in final.items():
        if k in original and original[k] == v:
            layer_map[k] = "explicit_deck"
        elif bk and k in final:
            # probe: was it brand or preset?
            mid = copy.deepcopy(deck)
            if bk is not None and str(bk).strip():
                mid, _ = apply_brand_kit(mid, str(bk).strip(), override_existing=False)
            mid_snap = _snapshot(mid)
            if k in mid_snap and mid_snap[k] == v and k not in original:
                layer_map[k] = "brand_kit"
            else:
                layer_map[k] = "director_preset" if k not in original else "explicit_deck"
        else:
            layer_map[k] = "director_preset" if k not in original else "explicit_deck"

    slug = str(work.get("slug") or "deck")
    return {
        "schema": SCHEMA,
        "ready": False,
        "generated_utc": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "slug": slug,
        "precedence": list(PRECEDENCE),
        "layers": layer_map,
        "resolved": work,
        "style_fields": final,
        "honesty": "resolved_deck is style merge artifact — not Media QA, not PASS/soak",
    }


def write_resolved(deck_path: Path, *, out_dir: Path | None = None) -> dict[str, Any]:
    deck = json.loads(deck_path.read_text(encoding="utf-8"))
    report = resolve_styles(deck)
    slug = report["slug"]
    dest_dir = out_dir or (ROOT / "work" / slug)
    dest_dir.mkdir(parents=True, exist_ok=True)
    dest = dest_dir / "resolved_deck.json"
    dest.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    report["_path"] = str(dest)
    return report


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Resolve style precedence → resolved_deck")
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
            report = write_resolved(path)
        else:
            deck = json.loads(path.read_text(encoding="utf-8"))
            report = resolve_styles(deck)
    except (StyleResolveError, json.JSONDecodeError, OSError) as exc:
        print(f"FAIL: {exc}", file=sys.stderr)
        return 1
    if args.json or not args.write:
        slim = {k: report[k] for k in ("schema", "slug", "precedence", "layers", "style_fields", "honesty", "ready") if k in report}
        if args.write:
            slim["path"] = report.get("_path")
        print(json.dumps(slim, ensure_ascii=False, indent=2))
    else:
        print(f"style_resolve wrote {report.get('_path')} layers={len(report.get('layers') or {})}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
