"""Fail-closed MCP TDQS hygiene gate (Glama-oriented).

Checks tools/list definitions locally:
- non-empty description (not tautological vs name/title)
- minimum description length
- critical sibling tools include explicit when/when-not routing phrases

Exit 0 on pass; 1 on fail. Used by unittest and CI-friendly local runs.
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

SCRIPTS = Path(__file__).resolve().parent
if str(SCRIPTS) not in sys.path:
    sys.path.insert(0, str(SCRIPTS))

MIN_DESC_LEN = 120

# Tools Glama flagged as ambiguous — each description must mention the sibling names.
SIBLING_ROUTING: dict[str, tuple[str, ...]] = {
    "plan_video_pack": ("build_publish_pack", "run_batch_factory"),
    "build_publish_pack": ("plan_video_pack", "run_batch_factory"),
    "run_batch_factory": ("plan_video_pack", "build_publish_pack"),
    "deck_doctor": ("critique_deck", "audit_deck_claims"),
    "critique_deck": ("deck_doctor", "audit_deck_claims"),
    "cinema_oneshot": ("render_deck",),
    "skeleton_cinema_direct": ("render_deck", "cinema_oneshot"),
    "merge_videos": ("render_deck",),
    "translate_deck": ("run_batch_factory",),
    "export_blender_stage": ("render_deck",),
    "export_otio": ("render_deck",),
    "get_slide": ("preview_stills",),
    "import_office": ("import_markdown",),
    "transcript_cut": ("make_short_cutdown",),
    "screen_reframe": ("find_semantic_shorts",),
    "find_semantic_shorts": ("transcript_cut",),
    "write_provenance_sidecar": ("render_deck",),
}


class TdqsHygieneError(RuntimeError):
    """One or more TDQS hygiene checks failed."""


def check_tools(tools: list[dict]) -> list[str]:
    errors: list[str] = []
    names = {str(t.get("name") or "") for t in tools}
    if len(tools) != 45:
        errors.append(f"expected 45 tools, got {len(tools)}")
    for t in tools:
        name = str(t.get("name") or "")
        desc = str(t.get("description") or "").strip()
        title = str((t.get("annotations") or {}).get("title") or "").strip()
        if not desc:
            errors.append(f"{name}: empty description")
            continue
        low = desc.lower()
        if low == name.lower() or (title and low == title.lower()):
            errors.append(f"{name}: tautological description")
        if len(desc) < MIN_DESC_LEN:
            errors.append(f"{name}: description length {len(desc)} < {MIN_DESC_LEN}")
        for sib in SIBLING_ROUTING.get(name, ()):
            if sib not in names:
                errors.append(f"{name}: sibling {sib} missing from TOOLS")
            elif sib not in desc:
                errors.append(f"{name}: description must name sibling {sib!r} for disambiguation")
    return errors


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="MCP TDQS hygiene gate")
    ap.parse_args(argv)
    import mcp_server as m

    errs = check_tools(list(m.TOOLS))
    if errs:
        print("[tdqs-hygiene] FAIL", file=sys.stderr)
        for e in errs:
            print(f"  - {e}", file=sys.stderr)
        return 1
    print(f"[tdqs-hygiene] OK tools={len(m.TOOLS)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
