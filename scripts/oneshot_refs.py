"""Character / product reference packs for Cinema Oneshot.

Stores identity stills under ``assets/oneshot_refs/``. Honest labeling only:
adapters today do not claim Kling-style multi-ref identity lock. Refs are
available for operator keyframes / future adapter wiring.
"""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent.parent
REFS_ROOT = ROOT / "assets" / "oneshot_refs"
MANIFEST = REFS_ROOT / "manifest.json"
_ID_RE = re.compile(r"^[a-z][a-z0-9_-]{1,63}$")


class OneshotRefsError(ValueError):
    """Reference pack missing or dishonest."""


def load_ref_pack(pack_id: str) -> dict[str, Any]:
    """Load a named pack from the curated manifest. Fail-closed if files missing."""
    pid = str(pack_id or "").strip().lower()
    if not _ID_RE.match(pid):
        raise OneshotRefsError(f"ref_pack id must match {_ID_RE.pattern}, got {pack_id!r}")
    if not MANIFEST.is_file():
        raise OneshotRefsError(f"missing refs manifest: {MANIFEST}")
    try:
        data = json.loads(MANIFEST.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        raise OneshotRefsError(f"refs manifest unreadable: {exc}") from exc
    packs = {str(p.get("id") or "").lower(): p for p in (data.get("packs") or []) if isinstance(p, dict)}
    pack = packs.get(pid)
    if not pack:
        raise OneshotRefsError(f"unknown ref_pack {pack_id!r}; known={sorted(packs)}")
    files: list[dict[str, Any]] = []
    missing: list[str] = []
    for ent in pack.get("files") or []:
        rel = str(ent.get("file") or "").replace("\\", "/")
        path = ROOT / rel
        if not path.is_file():
            missing.append(rel)
            continue
        files.append(
            {
                "role": str(ent.get("role") or "ref"),
                "file": rel,
                "bytes": path.stat().st_size,
            }
        )
    if missing:
        raise OneshotRefsError(
            f"ref_pack {pid} missing files on disk: {missing}; "
            "place stills under assets/oneshot_refs/files/ (gitignored)"
        )
    if not files:
        raise OneshotRefsError(f"ref_pack {pid} has no usable files")
    from vendor_schema import is_verified_live

    lock_ok = is_verified_live("multi_ref_identity_lock")
    honesty = str(
        pack.get("honesty")
        or (
            "Identity stills on disk; multi-ref API lock VERIFIED"
            if lock_ok
            else "Identity stills on disk only — multi-ref API lock not claimed (verified_live=false)"
        )
    )
    return {
        "id": pid,
        "title": str(pack.get("title") or pid),
        "kind": str(pack.get("kind") or "character"),
        "files": files,
        "identity_lock": bool(lock_ok),
        "honesty": honesty,
    }


def require_identity_lock(*, action: str = "multi-ref identity lock") -> None:
    """Refuse paths that claim identity lock without live evidence."""
    from vendor_schema import require_verified_live

    require_verified_live("multi_ref_identity_lock", action=action)


def list_ref_packs() -> list[dict[str, Any]]:
    if not MANIFEST.is_file():
        return []
    try:
        data = json.loads(MANIFEST.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return []
    out: list[dict[str, Any]] = []
    for p in data.get("packs") or []:
        if not isinstance(p, dict):
            continue
        pid = str(p.get("id") or "")
        files = p.get("files") or []
        present = sum(1 for f in files if (ROOT / str(f.get("file") or "")).is_file())
        out.append(
            {
                "id": pid,
                "title": p.get("title"),
                "kind": p.get("kind"),
                "files_listed": len(files),
                "files_present": present,
                "ready": present == len(files) and present > 0,
            }
        )
    return out
