"""Generate Help Gallery from live catalogs + decks corpus (free/CPU, no paid).

Writes:
  docs/HELP_GALLERY.md
  docs/help_gallery_index.json

Usage:
    python scripts/help_gallery.py
    python scripts/help_gallery.py --check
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

from deck_constants import ALLOWED_TYPES  # noqa: E402
from corpus_lint import lint_corpus  # noqa: E402
from director_presets import DIRECTOR_PRESETS  # noqa: E402
from mcp_server import CORE_TOOL_NAMES, TOOLS  # noqa: E402
from theme_catalog import THEME_CATALOG, THEME_IDS  # noqa: E402

OUT_MD = ROOT / "docs" / "HELP_GALLERY.md"
OUT_JSON = ROOT / "docs" / "help_gallery_index.json"
PROMPTS = ROOT / "docs" / "prompts"
SHOT_RECIPES_DIR = ROOT / "config" / "shot_recipes"
SHOT_RECIPES_INDEX = SHOT_RECIPES_DIR / "index.json"


def _mood_packs() -> list[str]:
    if not PROMPTS.is_dir():
        return []
    return sorted(p.name for p in PROMPTS.iterdir() if p.is_dir() and not p.name.startswith("."))


def _shot_recipes() -> dict[str, Any]:
    if not SHOT_RECIPES_INDEX.is_file():
        return {"schema": "dup-presenter.shot_recipes.v1", "ready": False, "recipes": []}
    try:
        data = json.loads(SHOT_RECIPES_INDEX.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return {"schema": "dup-presenter.shot_recipes.v1", "ready": False, "recipes": []}
    if not isinstance(data, dict):
        return {"schema": "dup-presenter.shot_recipes.v1", "ready": False, "recipes": []}
    data["ready"] = False
    return data


def _example_decks_by_type(corpus: dict[str, Any]) -> dict[str, list[str]]:
    by_type: dict[str, list[str]] = {t: [] for t in sorted(ALLOWED_TYPES)}
    for r in corpus.get("results") or []:
        if not r.get("ok"):
            continue
        fname = str(r.get("file") or "")
        for t in r.get("types") or []:
            if t in by_type and fname and fname not in by_type[t]:
                if len(by_type[t]) < 3:
                    by_type[t].append(fname)
    return by_type


def build_index() -> dict[str, Any]:
    corpus = lint_corpus()
    examples = _example_decks_by_type(corpus)
    core = sorted(CORE_TOOL_NAMES)
    full = sorted(t["name"] for t in TOOLS)
    full_only = sorted(set(full) - set(core))
    moods = _mood_packs()
    shot_recipes = _shot_recipes()
    shot_n = len(shot_recipes.get("recipes") or [])
    return {
        "schema": "dup-presenter.help_gallery.v1",
        "generated_utc": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "version_note": "Index is regenerated from disk catalogs",
        "counts": {
            "allowed_types": len(ALLOWED_TYPES),
            "themes": len(THEME_IDS),
            "director_presets": len(DIRECTOR_PRESETS),
            "mood_packs": len(moods),
            "shot_recipes": shot_n,
            "decks": corpus["decks"],
            "mcp_core": len(core),
            "mcp_full": len(full),
        },
        "slide_types": [
            {"type": t, "example_decks": examples.get(t, [])}
            for t in sorted(ALLOWED_TYPES)
        ],
        "themes": THEME_CATALOG,
        "director_presets": sorted(DIRECTOR_PRESETS.keys()),
        "mood_packs": moods,
        "shot_recipes": shot_recipes,
        "mcp": {
            "core": core,
            "full_only": full_only,
            "full": full,
            "profile_hint": "Default agent surface is --profile core (18). Full catalog: --profile full (49).",
        },
        "corpus": {
            "ok": corpus["ok"],
            "hard_fail_files": corpus["hard_fail_files"],
            "coverage": corpus["coverage"],
        },
        "honesty": {
            "ready": False,
            "c2pa_binary_embed": False,
            "c2pa_path": "JSON sidecar via write_provenance_sidecar / scripts/c2pa_sidecar.py; embed_c2pa_binary always refuses",
            "media_qa": "hard_fails=0 is integrity only — ",
            "non_goals": [
                "HyperFrames dual renderer",
                "global deck.camera / city FPV",
                "CapCut clone / template marketplace",
                "multi-agent as default",
                "unpaid Imagine without ask",
            ],
        },
        "asr_realign": {
            "mcp": "transcript_cut mode=asr_realign (faster-whisper)",
            "cli": "python scripts/transcript_cut.py --mode asr_realign --src <media> --dest <out> --edited-text \"...\"",
            "honesty": "lab-grade phonetic path — not Descript-grade polish claim",
        },
        "voice_trim": {
            "cli": "python scripts/voice_trim.py --script \"...\" --captions <caps.json> --json",
            "next": "Feed edited_text to transcript_cut (subsequence|asr_realign)",
            "honesty": "Filler/stutter vs script only; never cut fuzzy ASR mistranscribes",
        },
        "contact_sheet_review": {
            "cli": "python scripts/contact_sheet_review.py init --slug <slug>",
            "schema": "schemas/contact_sheet_review.v1.schema.json",
            "honesty": "Operator pins on Visual QA stills — not Media QA PASS",
        },
    }


def render_markdown(index: dict[str, Any]) -> str:
    c = index["counts"]
    lines: list[str] = [
        "# DUP Presenter — Help Gallery",
        "",
        f"_Generated `{index['generated_utc']}` from live catalogs._",
        "",
        "## Snapshot",
        "",
        "| Surface | Count |",
        "|---------|------:|",
        f"| Slide types | {c['allowed_types']} |",
        f"| Themes | {c['themes']} |",
        f"| Director presets | {c['director_presets']} |",
        f"| Mood packs | {c['mood_packs']} |",
        f"| Shot recipes | {c.get('shot_recipes', 0)} |",
        f"| Decks in corpus | {c['decks']} |",
        f"| MCP core / full | {c['mcp_core']} / {c['mcp_full']} |",
        "",
        "## Product notes",
        "",
        f"- Binary C2PA embed: **refused** — {index['honesty']['c2pa_path']}",
        f"- Media QA: {index['honesty']['media_qa']}",
        "- Non-goals: " + "; ".join(index["honesty"]["non_goals"]),
        "",
        "## MCP profiles",
        "",
        index["mcp"]["profile_hint"],
        "",
        "### Core (default)",
        "",
        ", ".join(f"`{n}`" for n in index["mcp"]["core"]),
        "",
        "### Full-only",
        "",
        ", ".join(f"`{n}`" for n in index["mcp"]["full_only"]),
        "",
        "See also [MCP_TOOL_MAP.md](MCP_TOOL_MAP.md).",
        "",
        "## Shot recipes",
        "",
        "Markdown cards mapped to existing slide types (no new ALLOWED_TYPES):",
        "",
        "| Id | Slide type | Demo deck | Energy |",
        "|----|------------|-----------|--------|",
    ]
    for r in (index.get("shot_recipes") or {}).get("recipes") or []:
        lines.append(
            f"| `{r.get('id')}` | `{r.get('slide_type')}` | "
            f"`{r.get('demo_deck')}` | {r.get('energy')} |"
        )
    lines.extend(
        [
            "",
            "Path: [`config/shot_recipes/index.json`](../config/shot_recipes/index.json).",
            "",
            "## VO trim + contact-sheet review",
            "",
            f"- VO trim: `{index.get('voice_trim', {}).get('cli', '')}`",
            f"  — {index.get('voice_trim', {}).get('honesty', '')}",
            f"- Contact-sheet: `{index.get('contact_sheet_review', {}).get('cli', '')}`",
            "  — schema [`contact_sheet_review.v1.schema.json`](../schemas/contact_sheet_review.v1.schema.json)",
            "",
            "## Slide types → example decks",
            "",
            "| Type | Example decks |",
            "|------|---------------|",
        ]
    )
    for row in index["slide_types"]:
        ex = ", ".join(f"`{d}`" for d in row["example_decks"]) or "_(none in corpus)_"
        lines.append(f"| `{row['type']}` | {ex} |")
    lines.extend(
        [
            "",
            "## Themes",
            "",
            "| Id | Label | Mode |",
            "|----|-------|------|",
        ]
    )
    for t in index["themes"]:
        lines.append(f"| `{t['id']}` | {t['label']} | {t['mode']} |")
    lines.extend(
        [
            "",
            "## Director presets",
            "",
            ", ".join(f"`{p}`" for p in index["director_presets"]),
            "",
            "## Mood packs",
            "",
            ", ".join(f"`{m}`" for m in index["mood_packs"]) or "_(none)_",
            "",
            "Details: [prompts/README.md](prompts/README.md).",
            "",
            "## Corpus lint",
            "",
            f"- Structural ok: `{index['corpus']['ok']}`",
            f"- Hard-fail files: `{index['corpus']['hard_fail_files']}`",
            "- Uncovered types: "
            + (
                ", ".join(f"`{t}`" for t in index["corpus"]["coverage"]["types_missing"])
                or "_(none)_"
            ),
            "",
            "Run: `python scripts/corpus_lint.py`",
            "",
            "## ASR realign",
            "",
            f"- MCP: `{index['asr_realign']['mcp']}`",
            f"- CLI: `{index['asr_realign']['cli']}`",
            f"- Honesty: {index['asr_realign']['honesty']}",
            "",
            "## Machine schema",
            "",
            "- JSON Schema: [`schemas/deck.v1.schema.json`](../schemas/deck.v1.schema.json)",
            "- Human guide: [DECK_SCHEMA.md](DECK_SCHEMA.md)",
            "- Export/check: `python scripts/export_deck_schema.py [--check]`",
            "",
            "## Asset catalog + provenance (reuse-first)",
            "",
            "```powershell",
            "python scripts/asset_catalog.py",
            "python scripts/provenance_ledger.py",
            "python scripts/provenance_ledger.py --credits",
            "python scripts/provenance_ledger.py --commercial-refuse",
            "```",
            "",
            "Policy: local catalog → free archives → paid Imagine only with explicit ask + APPROVE.",
            "",
            "## Render lock (replay)",
            "",
            "Master render writes `out/<slug>.render_lock.json` (deck SHA + MP4 SHA + QA).",
            "",
            "```powershell",
            "python scripts/render_lock.py verify --mp4 out/<slug>.mp4",
            "```",
            "",
            "Hash match = byte reproduction. Incremental scene re-render is not claimed.",
            "",
            "## Golden corpus",
            "",
            "Structural set: [`config/golden_corpus.json`](../config/golden_corpus.json) "
            "(showcase decks cover `animated_chart` / `before_after`).",
            "",
            "## MCP contract + readability + NLE",
            "",
            "```powershell",
            "python scripts/mcp_contract.py audit",
            "python scripts/readability_qa.py decks/saas-product-demo.json",
            "python scripts/nle_preview.py inspect --deck decks/saas-product-demo.json",
            "```",
            "",
            "NLE boundary: [NLE_PREVIEW.md](NLE_PREVIEW.md) (CapCut clone = non-goal).",
            "Paid oneshot: prefer `estimate_only=true` then real run; optional `idempotency_key`.",
            "",
        ]
    )
    return "\n".join(lines)


def write_gallery() -> tuple[Path, Path, dict[str, Any]]:
    index = build_index()
    OUT_MD.parent.mkdir(parents=True, exist_ok=True)
    OUT_JSON.write_text(json.dumps(index, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    OUT_MD.write_text(render_markdown(index), encoding="utf-8")
    return OUT_MD, OUT_JSON, index


def check_gallery() -> tuple[bool, str]:
    if not OUT_MD.is_file() or not OUT_JSON.is_file():
        return False, "HELP_GALLERY.md or help_gallery_index.json missing — run help_gallery.py"
    try:
        stored = json.loads(OUT_JSON.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        return False, f"index JSON invalid: {exc}"
    # Stable fields must match live catalogs (ignore generated_utc churn for --check of counts)
    live = build_index()
    for key in ("counts", "mcp", "honesty"):
        if stored.get(key) != live.get(key):
            return False, f"gallery index drifted on {key!r} — re-run help_gallery.py"
    live_types = [r["type"] for r in live["slide_types"]]
    stored_types = [r["type"] for r in stored.get("slide_types") or []]
    if live_types != stored_types:
        return False, "slide_types list drifted — re-run help_gallery.py"
    return True, "ok"


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Generate Help Gallery docs")
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args(argv)
    if args.check:
        ok, msg = check_gallery()
        print(msg)
        return 0 if ok else 1
    md, js, index = write_gallery()
    print(
        f"wrote {md.name} + {js.name} "
        f"types={index['counts']['allowed_types']} decks={index['counts']['decks']} "
        f"mcp={index['counts']['mcp_core']}/{index['counts']['mcp_full']}"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
