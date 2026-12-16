"""Unified capability registry + drift check (free/CPU).

Single machine-readable catalog of types / themes / presets / moods / aspects.
CI: ``python scripts/capability_registry.py --check`` fails if schema enums or
HELP_GALLERY counts drift from live catalogs.

Usage:
    python scripts/capability_registry.py
    python scripts/capability_registry.py --write
    python scripts/capability_registry.py --check
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "config" / "capability_registry.json"
SCHEMA = ROOT / "schemas" / "deck.v1.schema.json"
GALLERY = ROOT / "docs" / "help_gallery_index.json"
PROMPTS = ROOT / "docs" / "prompts"
ASPECTS = ("16:9", "9:16")
REG_SCHEMA = "dup-presenter.capability_registry.v1"


def _parse_allowed_types() -> list[str]:
    text = (ROOT / "scripts" / "build_deck.py").read_text(encoding="utf-8")
    m = re.search(r"ALLOWED_TYPES\s*=\s*\{([^}]+)\}", text, re.S)
    if not m:
        return []
    return sorted(set(re.findall(r'"([a-z0-9_]+)"', m.group(1))))


def _parse_themes() -> list[dict[str, str]]:
    sys.path.insert(0, str(ROOT / "scripts"))
    from theme_catalog import THEME_CATALOG  # noqa: WPS433

    return list(THEME_CATALOG)


def _parse_presets() -> list[str]:
    sys.path.insert(0, str(ROOT / "scripts"))
    from director_presets import DIRECTOR_PRESETS  # noqa: WPS433

    return sorted(DIRECTOR_PRESETS.keys())


def _mood_packs() -> list[str]:
    if not PROMPTS.is_dir():
        return []
    return sorted(p.name for p in PROMPTS.iterdir() if p.is_dir() and not p.name.startswith("."))


def _mood_theme_hints() -> dict[str, list[str]]:
    """Parse ``theme` | `...`` rows from each mood STYLE.md (best-effort)."""
    out: dict[str, list[str]] = {}
    for mood in _mood_packs():
        style = PROMPTS / mood / "STYLE.md"
        if not style.is_file():
            continue
        text = style.read_text(encoding="utf-8")
        themes: list[str] = []
        for m in re.finditer(r"\|\s*`theme`\s*\|\s*`([^`]+)`", text):
            raw = m.group(1)
            # e.g. paper_warm (alt sunset_orange)
            for tok in re.findall(r"[a-z][a-z0-9_]+", raw):
                if tok not in ("alt", "theme"):
                    themes.append(tok)
        if themes:
            out[mood] = sorted(set(themes))
    return out


def build_registry() -> dict[str, Any]:
    types = _parse_allowed_types()
    themes = _parse_themes()
    theme_ids = [t["id"] for t in themes]
    presets = _parse_presets()
    moods = _mood_packs()
    mood_themes = _mood_theme_hints()
    # support_matrix: type×aspect = supported (all types claim both unless noted)
    matrix: list[dict[str, str]] = []
    for t in types:
        for a in ASPECTS:
            matrix.append({"type": t, "aspect": a, "tier": "supported"})
    for mid, ths in mood_themes.items():
        for th in ths:
            tier = "supported" if th in theme_ids else "refused"
            matrix.append({"mood": mid, "theme": th, "tier": tier})
    return {
        "schema": REG_SCHEMA,
        "generated_utc": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "ready": False,
        "counts": {
            "types": len(types),
            "themes": len(theme_ids),
            "presets": len(presets),
            "moods": len(moods),
            "aspects": len(ASPECTS),
        },
        "types": types,
        "themes": themes,
        "presets": presets,
        "moods": moods,
        "mood_theme_hints": mood_themes,
        "aspects": list(ASPECTS),
        "support_matrix": matrix,
        "honesty": "Registry mirrors live catalogs — not PASS/soak; refused mood×theme when STYLE names unknown theme",
    }


def write_registry(path: Path = OUT) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    reg = build_registry()
    path.write_text(json.dumps(reg, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return path


def check_drift() -> tuple[bool, list[str]]:
    hard: list[str] = []
    live = build_registry()
    if not SCHEMA.is_file():
        hard.append(f"missing {SCHEMA}")
    else:
        schema = json.loads(SCHEMA.read_text(encoding="utf-8"))
        props = schema.get("properties") or {}
        sch_types = set(((props.get("slides") or {}).get("items") or {}).get("properties", {}).get("type", {}).get("enum") or [])
        live_types = set(live["types"])
        if sch_types and sch_types != live_types:
            hard.append(
                f"deck.v1.schema type enum drift: schema={sorted(sch_types ^ live_types)[:8]}…"
            )
        sch_themes = set((props.get("theme") or {}).get("enum") or [])
        live_themes = {t["id"] for t in live["themes"]}
        if sch_themes and sch_themes != live_themes:
            hard.append(f"deck.v1.schema theme enum drift: {sorted(sch_themes ^ live_themes)[:8]}")
        sch_presets = set((props.get("director_preset") or {}).get("enum") or [])
        live_presets = set(live["presets"])
        if sch_presets and sch_presets != live_presets:
            hard.append(f"deck.v1.schema preset enum drift: {sorted(sch_presets ^ live_presets)}")
    if GALLERY.is_file():
        gal = json.loads(GALLERY.read_text(encoding="utf-8"))
        gc = gal.get("counts") or {}
        for key, live_key in (("allowed_types", "types"), ("themes", "themes"), ("director_presets", "presets"), ("mood_packs", "moods")):
            if gc.get(key) is not None and int(gc[key]) != int(live["counts"][live_key]):
                hard.append(f"HELP_GALLERY counts.{key}={gc[key]} vs registry {live['counts'][live_key]}")
    # Unknown mood×theme STYLE hints are soft (advisory docs) — hard only on catalog drift.
    refused = [r for r in live["support_matrix"] if r.get("tier") == "refused"]
    _ = refused  # surfaced in registry JSON; mood_lint owns hard STYLE checks
    if OUT.is_file():
        stored = json.loads(OUT.read_text(encoding="utf-8"))
        for key in ("types", "presets", "moods"):
            if stored.get(key) != live.get(key):
                hard.append(f"{OUT.name} drifted on {key} — re-run --write")
        st_ids = [t["id"] for t in stored.get("themes") or []]
        live_ids = [t["id"] for t in live["themes"]]
        if st_ids != live_ids:
            hard.append(f"{OUT.name} drifted on themes — re-run --write")
    else:
        hard.append(f"missing {OUT} — run --write")
    return len(hard) == 0, hard


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Capability registry + drift CI")
    parser.add_argument("--write", action="store_true")
    parser.add_argument("--check", action="store_true")
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args(argv)
    if args.write:
        path = write_registry()
        reg = build_registry()
        print(f"wrote {path} types={reg['counts']['types']} themes={reg['counts']['themes']}")
        return 0
    if args.check:
        ok, hard = check_drift()
        print(f"capability_registry check ok={ok} hard={len(hard)}")
        for h in hard:
            print(f"  HARD {h}")
        return 0 if ok else 1
    reg = build_registry()
    if args.json:
        print(json.dumps(reg, ensure_ascii=False, indent=2))
    else:
        c = reg["counts"]
        print(
            f"capability_registry types={c['types']} themes={c['themes']} "
            f"presets={c['presets']} moods={c['moods']} matrix={len(reg['support_matrix'])}"
        )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
