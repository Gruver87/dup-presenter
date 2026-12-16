"""Generate docs/COOKBOOK.md from gallery + registry + mood index (free/CPU).

Usage:
    python scripts/build_cookbook.py --write
"""
from __future__ import annotations

import argparse
import json
import sys
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "docs" / "COOKBOOK.md"
sys.path.insert(0, str(ROOT / "scripts"))


def build() -> str:
    from help_gallery import build_index

    gallery = build_index()
    counts = gallery.get("counts") or {}
    reg_path = ROOT / "config" / "capability_registry.json"
    reg = json.loads(reg_path.read_text(encoding="utf-8")) if reg_path.is_file() else {}
    moods = list(gallery.get("mood_packs") or [])
    ts = datetime.now(timezone.utc).strftime("%Y-%m-%d")
    cinema_types = {
        "cinema_stage",
        "cinema_clip",
        "hero_3d",
        "model3d",
        "avatar_talking",
    }
    lines = [
        "# DUP Presenter Cookbook",
        "",
        f"_Generated {ts} UTC. Free/CPU DX. Not PASS/soak._",
        "",
        "## Quick paths",
        "",
        "1. Pick a mood under `docs/prompts/<mood>/` (STYLE + PROMPT).",
        "2. Scaffold: `python scripts/idea_engine.py --mood …` or copy a showcase deck.",
        "3. Gate: `python scripts/deck_doctor.py decks/….json`",
        "4. Build offline: `python scripts/build_deck.py decks/….json --offline-only`",
        "5. Media QA: `python scripts/media_qa.py --resolved src/generated/deck_resolved.json`",
        "",
        "## Slide types (from help gallery)",
        "",
        f"Count: **{counts.get('allowed_types', '?')}** · themes: "
        f"**{counts.get('themes', '?')}** · moods: **{len(moods)}**",
        "",
        "| Type | Remotion | Cinema-ish | Example decks |",
        "|------|----------|------------|---------------|",
    ]
    for row in gallery.get("slide_types") or []:
        if not isinstance(row, dict):
            continue
        tid = str(row.get("type") or "")
        cin = "yes" if tid in cinema_types else "—"
        examples = ", ".join(f"`{e}`" for e in (row.get("example_decks") or [])[:2]) or "—"
        lines.append(f"| `{tid}` | yes | {cin} | {examples} |")
    lines += [
        "",
        "## Mood packs",
        "",
        ", ".join(f"`{m}`" for m in moods) or "_(none)_",
        "",
        "## Capability registry",
        "",
        f"Schema: `{reg.get('schema', 'missing')}` · types: "
        f"**{len(reg.get('types') or [])}** · themes: **{len(reg.get('themes') or [])}**",
        "",
        "Refresh: `python scripts/capability_registry.py --write`",
        "",
        "## Related",
        "",
        "- `docs/HELP_GALLERY.md` / `docs/HELP_GALLERY_THUMBS.md`",
        "- `docs/PLATFORM_GAP_AUDIT.md`",
        "- `python scripts/deck_stats.py`",
        "",
    ]
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--write", action="store_true")
    args = parser.parse_args(argv)
    text = build()
    if args.write:
        OUT.parent.mkdir(parents=True, exist_ok=True)
        OUT.write_text(text, encoding="utf-8")
        print(f"wrote {OUT.relative_to(ROOT)}")
    else:
        print(text[:2000])
        print("… (pass --write)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
