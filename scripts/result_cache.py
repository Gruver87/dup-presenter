"""Content-addressed cache for heavy studio results (retouch, 3D turntables, voice-over).

Key = SHA-256 of (operation, params, SHA-256 of every input file, recipe version). Each entry lives in
``work/result_cache/<k[:2]>/<k>/`` with the output file and ``manifest.json``. A hit is served only when
the stored file still matches the SHA-256 recorded in the manifest; anything else is treated as a miss.
"""

from __future__ import annotations

import hashlib
import json
import shutil
import threading
import time
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent.parent
CACHE_ROOT = ROOT / "work" / "result_cache"
MAX_BYTES = 5 * 1024 ** 3
FORMAT = 1

_LOCK = threading.Lock()
_DIGESTS: dict[tuple[str, int, int], str] = {}


def file_sha256(path: Path) -> str:
    st = path.stat()
    memo = (str(path.resolve()), st.st_size, st.st_mtime_ns)
    hit = _DIGESTS.get(memo)
    if hit:
        return hit
    h = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(1024 * 1024), b""):
            h.update(chunk)
    digest = h.hexdigest()
    if len(_DIGESTS) > 4096:
        _DIGESTS.clear()
    _DIGESTS[memo] = digest
    return digest


def make_key(op: str, params: dict[str, Any], inputs: list[Path] | None = None) -> str:
    payload = {
        "format": FORMAT,
        "op": op,
        "params": params,
        "inputs": [file_sha256(p) for p in (inputs or [])],
    }
    raw = json.dumps(payload, sort_keys=True, ensure_ascii=False, separators=(",", ":"))
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


def _entry_dir(key: str) -> Path:
    if len(key) != 64 or any(c not in "0123456789abcdef" for c in key):
        raise ValueError("bad cache key")
    return CACHE_ROOT / key[:2] / key


def lookup(key: str) -> tuple[Path, dict[str, Any]] | None:
    d = _entry_dir(key)
    man_path = d / "manifest.json"
    if not man_path.is_file():
        return None
    try:
        man = json.loads(man_path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        shutil.rmtree(d, ignore_errors=True)
        return None
    out = d / str(man.get("out_file") or "")
    if man.get("status") != "done" or not out.is_file() or out.parent != d:
        shutil.rmtree(d, ignore_errors=True)
        return None
    if file_sha256(out) != man.get("out_sha256"):
        shutil.rmtree(d, ignore_errors=True)
        return None
    man["hits"] = int(man.get("hits") or 0) + 1
    man["last_hit"] = time.strftime("%Y-%m-%dT%H:%M:%S")
    try:
        man_path.write_text(json.dumps(man, ensure_ascii=False, indent=1), encoding="utf-8")
    except OSError:
        man["hits_write_failed"] = True
    return out, man


def store(key: str, src: Path, *, op: str, label: str, worker: str, extra: dict[str, Any] | None = None) -> dict[str, Any]:
    d = _entry_dir(key)
    with _LOCK:
        tmp = d.with_name(d.name + ".part")
        shutil.rmtree(tmp, ignore_errors=True)
        tmp.mkdir(parents=True, exist_ok=True)
        out = tmp / ("result" + src.suffix.lower())
        shutil.copyfile(src, out)
        man = {
            "key": key,
            "op": op,
            "label": label,
            "worker": worker,
            "status": "done",
            "out_file": out.name,
            "out_sha256": file_sha256(out),
            "bytes": out.stat().st_size,
            "created": time.strftime("%Y-%m-%dT%H:%M:%S"),
            "hits": 0,
            "extra": extra or {},
        }
        (tmp / "manifest.json").write_text(json.dumps(man, ensure_ascii=False, indent=1), encoding="utf-8")
        shutil.rmtree(d, ignore_errors=True)
        tmp.replace(d)
        _prune_locked()
    return man


def _entries() -> list[tuple[Path, int, float]]:
    rows: list[tuple[Path, int, float]] = []
    if not CACHE_ROOT.is_dir():
        return rows
    for man in CACHE_ROOT.glob("??/*/manifest.json"):
        d = man.parent
        if d.name.endswith(".part"):
            continue
        size = sum(f.stat().st_size for f in d.iterdir() if f.is_file())
        rows.append((d, size, man.stat().st_mtime))
    return rows


def _prune_locked() -> None:
    rows = _entries()
    total = sum(r[1] for r in rows)
    for d, size, _ in sorted(rows, key=lambda r: r[2]):
        if total <= MAX_BYTES:
            break
        shutil.rmtree(d, ignore_errors=True)
        total -= size


def stats() -> dict[str, Any]:
    rows = _entries()
    return {"entries": len(rows), "bytes": sum(r[1] for r in rows), "max_bytes": MAX_BYTES, "dir": "work/result_cache"}


def clear() -> dict[str, Any]:
    with _LOCK:
        n = len(_entries())
        shutil.rmtree(CACHE_ROOT, ignore_errors=True)
    return {"removed": n}
