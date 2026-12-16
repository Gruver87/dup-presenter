"""Export / refresh agent skill recipe from capability_registry (free/CPU).

Does not invent new MCP tools. Refreshes skills/dup-presenter/SKILL.md sections
from live registry counts. Network: agents read the skill file / MCP resources.

Usage:
    python scripts/skill_export.py
    python scripts/skill_export.py --write
"""
from __future__ import annotations

import argparse
import json
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SKILL = ROOT / "skills" / "dup-presenter" / "SKILL.md"
REG = ROOT / "config" / "capability_registry.json"
OUT_RECIPES = ROOT / "docs" / "skill_recipes.json"


def build_recipes() -> dict:
    reg = json.loads(REG.read_text(encoding="utf-8")) if REG.is_file() else {}
    recipes = [
        {
            "id": "offline-render",
            "steps": [
                "python scripts/deck_doctor.py decks/<deck>.json",
                "python scripts/build_deck.py decks/<deck>.json --offline-only --render",
                "python scripts/media_qa.py --resolved src/generated/deck_resolved.json",
            ],
            "note": "Local Silero/Kokoro path; egress not required",
        },
        {
            "id": "explain-and-fix",
            "steps": [
                "python scripts/explain.py --deck decks/<deck>.json",
                "python scripts/layout_qa.py decks/<deck>.json",
                "python scripts/deck_diff.py decks/<a>.json decks/<b>.json",
            ],
            "note": "DX loop — not Media QA",
        },
        {
            "id": "publish-pack",
            "steps": [
                "python scripts/present_pack.py decks/<deck>.json --write",
                "python scripts/present_pack.py decks/<deck>.json --pdf --write",
                "python scripts/publish_youtube.py --resolved src/generated/deck_resolved.json",
            ],
            "note": "After a successful master; ready=false always",
        },
        {
            "id": "mcp-core-happy-path",
            "steps": [
                "list_decks",
                "deck_doctor",
                "render_deck dry_run=true",
                "render_deck",
                "render_status",
                "run_media_qa",
                "build_publish_pack",
            ],
            "note": "MCP --profile core; poll render_status",
        },
    ]
    return {
        "schema": "dup-presenter.skill_recipes.v1",
        "ready": False,
        "generated_utc": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "registry_counts": reg.get("counts") or {},
        "recipes": recipes,
        "honesty": "Recipes are operator aids — not PASS/soak",
    }


def refresh_skill_footer(recipes: dict) -> str:
    lines = [
        "",
        "## Auto recipes (skill_export)",
        "",
        f"_Generated {recipes.get('generated_utc')} — refresh: `python scripts/skill_export.py --write`_",
        "",
    ]
    for r in recipes.get("recipes") or []:
        lines.append(f"### `{r['id']}`")
        lines.append("")
        lines.append(r.get("note") or "")
        lines.append("")
        for step in r.get("steps") or []:
            lines.append(f"1. `{step}`")
        lines.append("")
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--write", action="store_true")
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args(argv)
    recipes = build_recipes()
    if args.write:
        OUT_RECIPES.parent.mkdir(parents=True, exist_ok=True)
        OUT_RECIPES.write_text(json.dumps(recipes, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        if SKILL.is_file():
            text = SKILL.read_text(encoding="utf-8")
            marker = "## Auto recipes (skill_export)"
            if marker in text:
                text = text.split(marker)[0].rstrip() + "\n"
            text = text.rstrip() + "\n" + refresh_skill_footer(recipes)
            SKILL.write_text(text, encoding="utf-8")
            print(f"wrote {OUT_RECIPES.relative_to(ROOT)} + refreshed {SKILL.relative_to(ROOT)}")
        else:
            print(f"wrote {OUT_RECIPES.relative_to(ROOT)} (SKILL.md missing)")
    if args.json:
        print(json.dumps(recipes, ensure_ascii=False, indent=2))
    else:
        print(f"skill_export recipes={len(recipes['recipes'])} registry={recipes['registry_counts']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
