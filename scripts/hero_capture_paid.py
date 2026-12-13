"""Paid Image-to-3D from product CARD emblems (Tripo3D / Fal).

Source priority: emblem_crops/*.png (card object) → capture crop → fail.

Usage:
  python scripts/hero_capture_paid.py --bake
  python scripts/hero_capture_paid.py --bake --ids dup-labs-hub
  python scripts/hero_capture_paid.py --validate
  python scripts/hero_capture_paid.py --resync-manifest
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import shutil
import sys
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))

from hero_capture_catalog import CHAPTER_IDS  # noqa: E402
from secret_guard import EgressApprovalRequired, install_egress_guard  # noqa: E402
from studio_3d import (  # noqa: E402
    Studio3DError,
    configured_provider,
    generate_glb,
    validate_glb_bytes,
)

install_egress_guard()

EMBLEM_CROPS = ROOT / "public" / "cinema" / "product_emblems" / "emblem_crops"
CAPTURE_DIR = ROOT / "public" / "cinema" / "product_emblems" / "capture"
MANIFEST = CAPTURE_DIR / "capture_manifest.json"
MIN_GLB_BYTES = 8_192
QUALITY = "tripo_card_emblem_v1"

# Hub (u0/u9/u10 center) — required for universe_inside_3d constellation
HUB_IDS: tuple[str, ...] = ("dup-labs-hub",)

# Outer constellation cards (satellites) — also Tripo from emblem_crops
OUTER_IDS: tuple[str, ...] = (
    "dup-agent-skills",
    "dup-content-engine",
    "dup-market-ping",
    "dup-radar-news-mcp",
    "dup-skill-security-scan",
    "dup-skills-eval",
    "dup-faultline",
)
ALL_IDS: tuple[str, ...] = tuple(dict.fromkeys([*HUB_IDS, *CHAPTER_IDS, *OUTER_IDS]))


class HeroCapturePaidError(RuntimeError):
    """Fail-closed paid capture error."""


def log(msg: str) -> None:
    print(f"[hero-capture-paid] {msg}", flush=True)


def ensure_tripo_env_from_user() -> None:
    """If process lacks TRIPO_API_KEY, pull from Windows User env (never logs the value)."""
    if os.environ.get("TRIPO_API_KEY", "").strip():
        return
    if sys.platform != "win32":
        return
    try:
        import winreg
    except ImportError:
        return
    try:
        key = winreg.OpenKey(winreg.HKEY_CURRENT_USER, "Environment")
        value, _ = winreg.QueryValueEx(key, "TRIPO_API_KEY")
    except OSError:
        return
    value = (value or "").strip()
    if value:
        os.environ["TRIPO_API_KEY"] = value
        log("loaded TRIPO_API_KEY from Windows User environment")


def resolve_source(emblem_id: str) -> Path:
    emblem = EMBLEM_CROPS / f"{emblem_id}.png"
    if emblem.is_file():
        return emblem
    crop = CAPTURE_DIR / f"{emblem_id}_crop.png"
    if crop.is_file():
        return crop
    raise HeroCapturePaidError(f"missing emblem image for {emblem_id} (need emblem_crops/{emblem_id}.png)")


def glb_path(emblem_id: str) -> Path:
    return CAPTURE_DIR / f"{emblem_id}.glb"


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def disk_entry(emblem_id: str, *, provider: str | None = None, source_image: str | None = None) -> dict:
    path = glb_path(emblem_id)
    if not path.is_file():
        raise HeroCapturePaidError(f"missing capture GLB: {path}")
    raw = path.read_bytes()
    validate_glb_bytes(raw)
    if len(raw) < MIN_GLB_BYTES:
        raise HeroCapturePaidError(f"GLB too small ({len(raw)} B): {path.name}")
    digest = hashlib.sha256(raw).hexdigest()
    src = source_image
    if src is None:
        try:
            src = str(resolve_source(emblem_id).relative_to(ROOT)).replace("\\", "/")
        except HeroCapturePaidError:
            src = None
    entry: dict = {
        "id": emblem_id,
        "glb": f"cinema/product_emblems/capture/{emblem_id}.glb",
        "bytes": len(raw),
        "sha256": digest,
        "quality": QUALITY,
        "updated_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
    }
    if src:
        entry["source_image"] = src
    if provider:
        entry["provider"] = provider
    return entry


def validate_capture(emblem_id: str) -> int:
    """Validate GLB magic/size on disk only (no manifest)."""
    return int(disk_entry(emblem_id)["bytes"])


def _manifest_by_id(data: dict) -> dict[str, dict]:
    by_id: dict[str, dict] = {}
    for e in data.get("emblems") or []:
        if isinstance(e, dict) and e.get("id"):
            by_id[str(e["id"])] = e
    return by_id


def bake_one(emblem_id: str) -> dict:
    provider = configured_provider()
    if not provider:
        raise HeroCapturePaidError("no 3D provider: set TRIPO_API_KEY or FAL_KEY (fail-closed)")
    src = resolve_source(emblem_id)
    log(f"{emblem_id}: source={src.relative_to(ROOT)} provider={provider}")
    try:
        meta = generate_glb(src.read_bytes(), name=f"card-{emblem_id}", provider="auto")
    except EgressApprovalRequired as exc:
        raise HeroCapturePaidError(str(exc)) from exc
    except Studio3DError as exc:
        raise HeroCapturePaidError(f"{emblem_id}: {exc}") from exc

    models_rel = str(meta.get("file") or "")
    models_path = ROOT / "public" / models_rel.replace("\\", "/")
    if not models_path.is_file():
        raise HeroCapturePaidError(f"{emblem_id}: generate_glb did not write {models_rel}")

    CAPTURE_DIR.mkdir(parents=True, exist_ok=True)
    dest = glb_path(emblem_id)
    shutil.copy2(models_path, dest)
    entry = disk_entry(
        emblem_id,
        provider=str(meta.get("source") or provider),
        source_image=str(src.relative_to(ROOT)).replace("\\", "/"),
    )
    entry["models3d"] = models_rel
    log(f"{emblem_id}: OK {entry['bytes']} B sha={entry['sha256'][:12]}…")
    return entry


def write_manifest(entries: list[dict], *, merge: bool = True) -> None:
    by_id: dict[str, dict] = {}
    if merge and MANIFEST.is_file():
        try:
            prev = json.loads(MANIFEST.read_text(encoding="utf-8"))
            by_id.update(_manifest_by_id(prev))
        except Exception as exc:  # noqa: BLE001
            log(f"warn: merge skip: {exc}")
    for e in entries:
        by_id[str(e["id"])] = e
    ordered = [by_id[i] for i in ALL_IDS if i in by_id]
    for k, v in by_id.items():
        if k not in ALL_IDS:
            ordered.append(v)
    payload = {
        "quality": QUALITY,
        "local_only": False,
        "provider": configured_provider() or "tripo3d",
        "emblems": ordered,
        "count": len(ordered),
        "updated_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
    }
    CAPTURE_DIR.mkdir(parents=True, exist_ok=True)
    MANIFEST.write_text(json.dumps(payload, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    log(f"manifest -> {MANIFEST.relative_to(ROOT)}")


def cmd_bake(ids: list[str]) -> None:
    ensure_tripo_env_from_user()
    if not configured_provider():
        raise HeroCapturePaidError(
            "TRIPO_API_KEY / FAL_KEY missing in THIS process. "
            "Run .\\scripts\\set_tripo_key.ps1 then open a new shell."
        )
    entries = [bake_one(eid) for eid in ids]
    write_manifest(entries)
    for eid in ids:
        cmd_validate([eid])
    log("BAKE OK (tripo card emblem → GLB)")


def cmd_validate(ids: list[str]) -> None:
    """Fail-closed: every id must have tripo_card_emblem_v1 + sha256/bytes matching disk."""
    if not MANIFEST.is_file():
        raise HeroCapturePaidError(f"missing manifest: {MANIFEST}")
    data = json.loads(MANIFEST.read_text(encoding="utf-8"))
    if data.get("quality") != QUALITY:
        raise HeroCapturePaidError(f"manifest quality={data.get('quality')!r}; expected {QUALITY}")
    by_id = _manifest_by_id(data)
    for eid in ids:
        path = glb_path(eid)
        if not path.is_file():
            raise HeroCapturePaidError(f"missing capture GLB on disk: {path}")
        raw = path.read_bytes()
        validate_glb_bytes(raw)
        if len(raw) < MIN_GLB_BYTES:
            raise HeroCapturePaidError(f"GLB too small ({len(raw)} B): {path.name}")
        digest = hashlib.sha256(raw).hexdigest()
        entry = by_id.get(eid)
        if entry is None:
            raise HeroCapturePaidError(
                f"{eid}: not in capture_manifest.json (stale/missing — run --resync-manifest or --bake)"
            )
        mq = entry.get("quality")
        if mq != QUALITY:
            raise HeroCapturePaidError(
                f"{eid}: manifest quality={mq!r}; expected {QUALITY} "
                f"(stale Runway/local label — run --resync-manifest after Tripo bake)"
            )
        m_bytes = entry.get("bytes")
        m_sha = entry.get("sha256")
        if not isinstance(m_bytes, int) or m_bytes != len(raw):
            raise HeroCapturePaidError(
                f"{eid}: manifest bytes={m_bytes!r} != disk {len(raw)} (dishonest manifest)"
            )
        if not isinstance(m_sha, str) or m_sha.lower() != digest:
            raise HeroCapturePaidError(
                f"{eid}: manifest sha256 mismatch (dishonest manifest; disk={digest[:12]}…)"
            )
        log(f"validate {eid}: {len(raw)} B sha={digest[:12]}… OK")
    log("VALIDATE OK")


def cmd_resync_manifest(ids: list[str]) -> None:
    """Rebuild honest sha/bytes/quality from GLBs already on disk (no network)."""
    entries: list[dict] = []
    for eid in ids:
        if not glb_path(eid).is_file():
            log(f"skip {eid}: no GLB on disk")
            continue
        entries.append(disk_entry(eid, provider="tripo3d"))
        log(f"resync {eid}: {entries[-1]['bytes']} B")
    if not entries:
        raise HeroCapturePaidError("resync: no capture GLBs found for requested ids")
    write_manifest(entries, merge=True)
    cmd_validate([e["id"] for e in entries])
    log("RESYNC OK")


def main() -> int:
    ap = argparse.ArgumentParser(description="Tripo/Fal card-emblem → GLB")
    ap.add_argument("--bake", action="store_true")
    ap.add_argument("--validate", action="store_true")
    ap.add_argument("--resync-manifest", action="store_true")
    ap.add_argument("--ids", nargs="+", help="Subset of emblem ids")
    args = ap.parse_args()
    if not args.bake and not args.validate and not args.resync_manifest:
        args.bake = True
    ids = list(args.ids) if args.ids else list(ALL_IDS)
    try:
        if args.resync_manifest:
            cmd_resync_manifest(ids)
        if args.bake:
            cmd_bake(ids)
        if args.validate and not args.bake and not args.resync_manifest:
            cmd_validate(ids)
    except HeroCapturePaidError as exc:
        log(f"FAIL: {exc}")
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
