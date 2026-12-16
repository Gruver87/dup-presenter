"""Generate light vs cosmos gallery thumb differentiation (free/CPU, no Imagine).

Writes ``docs/HELP_GALLERY_THUMBS.md`` — SVG swatches from theme mode/catalog,
grouped light vs dark/cosmos. Not photographic thumbs; honest DX aid.

Usage:
    python scripts/gallery_thumbs.py
    python scripts/gallery_thumbs.py --check
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "docs" / "HELP_GALLERY_THUMBS.md"
sys.path.insert(0, str(ROOT / "scripts"))

from theme_catalog import THEME_CATALOG  # noqa: E402

# Cosmic / neon cluster for visual differentiation in the gallery.
COSMOS_IDS = frozenset(
    {
        "neon_cyber",
        "cosmic_radar",
        "quantum_ledger",
        "aurora_purple",
        "cyber_magenta",
        "deep_ocean",
        "neural_desk",
    }
)

# Approximate brand colors for SVG (not Remotion parity — gallery only).
SWATCH = {
    "neon_cyber": ("#020617", "#22d3ee"),
    "cosmic_radar": ("#0b1224", "#38bdf8"),
    "quantum_ledger": ("#030712", "#a78bfa"),
    "aurora_purple": ("#1e1b4b", "#c084fc"),
    "cyber_magenta": ("#111827", "#f472b6"),
    "deep_ocean": ("#0c1a2e", "#38bdf8"),
    "neural_desk": ("#0f172a", "#67e8f9"),
    "terminal_green": ("#052e16", "#4ade80"),
    "sunset_orange": ("#1c1917", "#fb923c"),
    "mono_graphite": ("#18181b", "#a1a1aa"),
    "minimal_light": ("#f8fafc", "#334155"),
    "paper_warm": ("#faf6f1", "#92400e"),
    "corporate_blue": ("#f1f5f9", "#1d4ed8"),
}


def _svg(tid: str, bg: str, fg: str) -> str:
    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" width="160" height="90" role="img" '
        f'aria-label="{tid}">'
        f'<rect width="160" height="90" fill="{bg}"/>'
        f'<rect x="8" y="8" width="144" height="74" fill="none" stroke="{fg}" stroke-width="2" rx="6"/>'
        f'<text x="80" y="52" text-anchor="middle" fill="{fg}" font-family="ui-monospace,monospace" '
        f'font-size="11">{tid}</text></svg>'
    )


def render_markdown() -> str:
    light = [t for t in THEME_CATALOG if t.get("mode") == "light"]
    cosmos = [t for t in THEME_CATALOG if t["id"] in COSMOS_IDS]
    other_dark = [t for t in THEME_CATALOG if t.get("mode") == "dark" and t["id"] not in COSMOS_IDS]
    lines = [
        "# Help Gallery thumbs — light vs cosmos",
        "",
        "_Generated SVG swatches from `theme_catalog` (not Remotion stills, not Imagine). "
        "`ready=false`. Not PASS/soak._",
        "",
        "Regenerate: `python scripts/gallery_thumbs.py`",
        "",
        "## Light corridor",
        "",
    ]
    for t in light:
        bg, fg = SWATCH.get(t["id"], ("#f8fafc", "#334155"))
        lines.append(f"### `{t['id']}` — {t['label']}")
        lines.append("")
        lines.append(_svg(t["id"], bg, fg))
        lines.append("")
    lines.extend(["## Cosmos / neon corridor", ""])
    for t in cosmos:
        bg, fg = SWATCH.get(t["id"], ("#020617", "#22d3ee"))
        lines.append(f"### `{t['id']}` — {t['label']}")
        lines.append("")
        lines.append(_svg(t["id"], bg, fg))
        lines.append("")
    lines.extend(["## Other dark", ""])
    for t in other_dark:
        bg, fg = SWATCH.get(t["id"], ("#111827", "#94a3b8"))
        lines.append(f"### `{t['id']}` — {t['label']}")
        lines.append("")
        lines.append(_svg(t["id"], bg, fg))
        lines.append("")
    return "\n".join(lines)


def write() -> Path:
    OUT.write_text(render_markdown(), encoding="utf-8")
    return OUT


def check() -> tuple[bool, str]:
    if not OUT.is_file():
        return False, "HELP_GALLERY_THUMBS.md missing"
    text = OUT.read_text(encoding="utf-8")
    for tid in ("corporate_blue", "quantum_ledger", "paper_warm", "neon_cyber"):
        if tid not in text:
            return False, f"missing theme {tid}"
    if "Light corridor" not in text or "Cosmos" not in text:
        return False, "missing light/cosmos sections"
    return True, "ok"


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args(argv)
    if args.check:
        ok, msg = check()
        print(msg)
        return 0 if ok else 1
    path = write()
    print(f"wrote {path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
