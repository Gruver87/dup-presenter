"""Import a Ready Player Me / Avaturn / Mixamo .vrm|.glb into the Actor Library.

Usage::

  python scripts/import_rpm_actor.py path\\to\\avatar.vrm --id rpm-host --label "RPM Host"

Does not call cloud APIs. Writes under public/actors/ + config/actor_catalog.json.
See docs/AVATAR_VRM_IMPORT.md.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))

from actor_catalog import ActorCatalogError, import_glb_to_catalog  # noqa: E402


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description="Import RPM/Avaturn/Mixamo GLB|VRM into Actor Library")
    p.add_argument("src", type=Path, help="Path to .vrm or .glb file")
    p.add_argument("--id", default="", help="Catalog id (default: file stem)")
    p.add_argument("--label", default="", help="Display label")
    p.add_argument("--voice-en", default="af_bella")
    p.add_argument("--voice-ru", default="dmitry")
    args = p.parse_args(argv)

    src: Path = args.src
    if not src.is_file():
        print(f"FAIL: file not found: {src}", file=sys.stderr)
        return 2
    suffix = src.suffix.lower()
    if suffix not in (".glb", ".vrm"):
        print("FAIL: expected .glb or .vrm", file=sys.stderr)
        return 2

    raw = src.read_bytes()
    item_id = (args.id or src.stem).strip()
    label = (args.label or src.stem).strip()
    try:
        entry = import_glb_to_catalog(
            raw,
            kind="actor",
            item_id=item_id,
            label=label,
            source=f"rpm-import:{src.name}",
            default_voice_en=args.voice_en,
            default_voice_ru=args.voice_ru,
            filename_hint=src.name,
        )
    except ActorCatalogError as exc:
        print(f"FAIL: {exc}", file=sys.stderr)
        return 1

    print(
        json.dumps(
            {
                "ok": True,
                "id": entry.get("id"),
                "label": entry.get("label"),
                "file": entry.get("file"),
                "tier": entry.get("tier"),
                "capabilities": entry.get("capabilities"),
                "vrm_version": entry.get("vrm_version"),
                "docs": "docs/AVATAR_VRM_IMPORT.md",
            },
            indent=2,
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
