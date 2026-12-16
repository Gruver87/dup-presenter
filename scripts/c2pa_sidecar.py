"""C2PA-style provenance **sidecar** (JSON), fail-closed and honest.

Does **not** embed Content Credentials into the MP4 binary (that remains open).
Writes ``<media>.provenance.json`` next to the file with SHA-256, tool chain, and
operator-supplied claims. Receipts already say ``c2pa: not_embedded`` — this makes
the sidecar explicit and auditable.
"""

from __future__ import annotations

import hashlib
import json
import time
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent.parent
SIDECAR_SUFFIX = ".provenance.json"
MAX_CLAIMS = 32
MAX_CLAIM_CHARS = 500


class C2PASidecarError(ValueError):
    """Fail-closed provenance sidecar error."""


def sha256_file(path: Path, *, chunk: int = 1024 * 1024) -> str:
    if not path.is_file():
        raise C2PASidecarError(f"media not found: {path}")
    h = hashlib.sha256()
    with path.open("rb") as fh:
        while True:
            block = fh.read(chunk)
            if not block:
                break
            h.update(block)
    return h.hexdigest()


def sidecar_path_for(media: Path | str) -> Path:
    """``foo.mp4`` → ``foo.mp4.provenance.json``."""
    return Path(str(Path(media)) + SIDECAR_SUFFIX)


def write_provenance_sidecar(
    media: Path | str,
    *,
    tool: str = "dup-presenter",
    action: str = "render",
    claims: list[str] | None = None,
    extra: dict[str, Any] | None = None,
    overwrite: bool = False,
    dry_run: bool = False,
) -> dict[str, Any]:
    """Write ``<media>.provenance.json`` bound to the file SHA-256."""
    media_p = Path(media)
    if not media_p.is_file():
        raise C2PASidecarError(f"media not found: {media_p}")
    out = Path(str(media_p) + ".provenance.json")
    if out.is_file() and not overwrite and not dry_run:
        raise C2PASidecarError(f"sidecar exists: {out.name}; pass overwrite=true")
    claim_list = list(claims or [])
    if len(claim_list) > MAX_CLAIMS:
        raise C2PASidecarError(f"too many claims (max {MAX_CLAIMS})")
    for c in claim_list:
        if not isinstance(c, str) or not c.strip():
            raise C2PASidecarError("claims must be non-empty strings")
        if len(c) > MAX_CLAIM_CHARS:
            raise C2PASidecarError(f"claim exceeds {MAX_CLAIM_CHARS} chars")
    digest = sha256_file(media_p)
    payload: dict[str, Any] = {
        "schema": "dup-presenter.provenance.v1",
        "c2pa_binary_embedded": False,
        "honesty": "JSON sidecar only; Content Credentials binary embed is not claimed",
        "created_unix": int(time.time()),
        "media": {
            "path": media_p.name,
            "bytes": media_p.stat().st_size,
            "sha256": digest,
        },
        "tool": str(tool),
        "action": str(action),
        "claims": [c.strip() for c in claim_list],
    }
    if extra:
        if not isinstance(extra, dict):
            raise C2PASidecarError("extra must be an object")
        # Refuse secrets-looking keys
        banned = {"api_key", "token", "password", "secret", "authorization"}
        for k in extra:
            if str(k).lower() in banned or "secret" in str(k).lower() or "key" in str(k).lower():
                raise C2PASidecarError(f"refusing sensitive extra key: {k!r}")
        payload["extra"] = extra
    if dry_run:
        return {
            "ok": True,
            "dry_run": True,
            "written": False,
            "sidecar": str(out),
            "sha256": digest,
            "c2pa_binary_embedded": False,
            "payload": payload,
        }
    out.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return {
        "ok": True,
        "dry_run": False,
        "written": True,
        "sidecar": str(out),
        "sha256": digest,
        "c2pa_binary_embedded": False,
    }


def embed_c2pa_binary(
    media: Path | str,
    *,
    claims: list[str] | None = None,
) -> dict[str, Any]:
    """Attempt binary Content Credentials embed — fail-closed honesty path.

    This build does **not** ship a verified c2pa-python / c2patool integration.
    Always refuses with an explicit message; sidecar remains the supported path.
    """
    media_p = Path(media)
    if not media_p.is_file():
        raise C2PASidecarError(f"media not found: {media_p}")
    _ = claims  # reserved for future signer manifest
    raise C2PASidecarError(
        "binary C2PA / Content Credentials embed is not productized in this build; "
        "use write_provenance_sidecar (<media>.provenance.json). "
        "Do not claim c2pa_binary_embedded=true"
    )


def verify_provenance_sidecar(media: Path | str) -> dict[str, Any]:
    """Verify sidecar exists and SHA-256 matches current media bytes."""
    media_p = Path(media)
    side = Path(str(media_p) + ".provenance.json")
    if not media_p.is_file():
        raise C2PASidecarError(f"media not found: {media_p}")
    if not side.is_file():
        raise C2PASidecarError(f"sidecar missing: {side.name}")
    try:
        data = json.loads(side.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        raise C2PASidecarError(f"sidecar JSON invalid: {exc}") from exc
    expected = str((data.get("media") or {}).get("sha256") or "")
    if not expected or len(expected) != 64:
        raise C2PASidecarError("sidecar missing media.sha256")
    actual = sha256_file(media_p)
    match = actual == expected
    return {
        "ok": match,
        "match": match,
        "sidecar": str(side),
        "expected_sha256": expected,
        "actual_sha256": actual,
        "c2pa_binary_embedded": bool(data.get("c2pa_binary_embedded", False)),
        "honesty": data.get("honesty"),
    }
