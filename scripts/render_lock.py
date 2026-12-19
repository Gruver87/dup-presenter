"""Render lock / manifest — byte-level replay binding for a finished master.

Writes ``out/<slug>.render_lock.json`` next to the MP4 after Media QA.
``verify_render_lock`` checks deck SHA + MP4 SHA match the lock (replay without
re-spend). Hash match = byte reproduction of *this* render — not PASS / soak /
authenticity.

Usage:
    python scripts/render_lock.py write --mp4 out/x.mp4 --deck decks/x.json --qa out/x_qa.json
    python scripts/render_lock.py verify --mp4 out/x.mp4
"""
from __future__ import annotations

import argparse
import hashlib
import json
import sys
import time
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent.parent
SCHEMA = "dup-presenter.render_lock.v1"


class RenderLockError(ValueError):
    """Fail-closed render lock error."""


def sha256_file(path: Path, *, chunk: int = 1024 * 1024) -> str:
    if not path.is_file():
        raise RenderLockError(f"file not found: {path}")
    h = hashlib.sha256()
    with path.open("rb") as fh:
        while True:
            block = fh.read(chunk)
            if not block:
                break
            h.update(block)
    return h.hexdigest()


def lock_path_for(mp4: Path | str) -> Path:
    p = Path(mp4)
    return p.with_suffix(".render_lock.json") if p.suffix.lower() == ".mp4" else Path(str(p) + ".render_lock.json")


def _package_version() -> str:
    pkg = ROOT / "package.json"
    if not pkg.is_file():
        return "unknown"
    try:
        data = json.loads(pkg.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return "unknown"
    return str(data.get("version") or "unknown")


def _presenter_version() -> str:
    try:
        sys.path.insert(0, str(ROOT))
        from dup_presenter import __version__  # type: ignore

        return str(__version__)
    except Exception:  # noqa: BLE001
        return _package_version()


def collect_referenced_assets(resolved: dict[str, Any] | None) -> list[dict[str, str]]:
    """Best-effort list of public/ relative paths mentioned in resolved slides."""
    if not isinstance(resolved, dict):
        return []
    public = ROOT / "public"
    found: list[dict[str, str]] = []
    seen: set[str] = set()

    def _maybe(rel: str) -> None:
        cleaned = str(rel or "").strip().replace("\\", "/")
        if not cleaned or cleaned.startswith("/") or ".." in cleaned.split("/"):
            return
        if cleaned in seen:
            return
        full = public / cleaned
        if not full.is_file():
            return
        seen.add(cleaned)
        try:
            digest = sha256_file(full)
        except RenderLockError:
            return
        found.append({"path": cleaned, "sha256": digest})

    for slide in resolved.get("slides") or []:
        if not isinstance(slide, dict):
            continue
        blob = json.dumps(slide, ensure_ascii=False)
        # Cheap path scrape for common extensions under public/
        for token in blob.replace('"', " ").replace("'", " ").split():
            t = token.strip(",[]{}")
            if any(t.lower().endswith(ext) for ext in (".mp4", ".webm", ".png", ".jpg", ".jpeg", ".webp", ".glb", ".vrm")):
                if "/" in t:
                    _maybe(t)
    return found


def _style_fingerprint(
    *,
    deck_path: Path | None,
    resolved: dict[str, Any] | None,
    style_fp: str | None,
) -> dict[str, Any]:
    """Bind style fingerprint into lock when resolvable (free/CPU)."""
    if style_fp:
        return {"style_fp": style_fp, "source": "explicit"}
    # Prefer style_resolve report written as work/<slug>/resolved_deck.json shape
    if isinstance(resolved, dict) and resolved.get("style_fp"):
        return {"style_fp": str(resolved["style_fp"]), "source": "resolved"}
    if isinstance(resolved, dict) and resolved.get("schema") == "dup-presenter.resolved_deck.v1":
        try:
            sys.path.insert(0, str(ROOT / "scripts"))
            from scene_cache import style_fingerprint  # noqa: WPS433

            return {"style_fp": style_fingerprint(resolved), "source": "resolved_deck"}
        except (ImportError, KeyError, TypeError, ValueError):
            pass  # fingerprint from the deck file below
    if deck_path is not None and deck_path.is_file():
        try:
            sys.path.insert(0, str(ROOT / "scripts"))
            from scene_cache import style_fingerprint  # noqa: WPS433
            from style_resolve import resolve_styles  # noqa: WPS433

            deck = json.loads(deck_path.read_text(encoding="utf-8"))
            report = resolve_styles(deck)
            return {"style_fp": style_fingerprint(report), "source": "deck"}
        except Exception:  # noqa: BLE001
            return {"style_fp": None, "source": "unavailable"}
    return {"style_fp": None, "source": "unavailable"}


def build_lock(
    *,
    mp4: Path,
    deck_path: Path | None,
    deck_sha256: str | None,
    slug: str,
    qa_report: dict[str, Any] | None = None,
    resolved: dict[str, Any] | None = None,
    draft: bool = False,
    style_fp: str | None = None,
) -> dict[str, Any]:
    if not mp4.is_file():
        raise RenderLockError(f"mp4 not found: {mp4}")
    media_sha = sha256_file(mp4)
    deck_info: dict[str, Any] = {"slug": slug}
    if deck_path is not None:
        deck_info["path"] = str(deck_path.as_posix() if deck_path.is_absolute() else deck_path).replace("\\", "/")
        if deck_path.is_file() and not deck_sha256:
            deck_sha256 = sha256_file(deck_path)
    if deck_sha256:
        deck_info["sha256"] = deck_sha256
    elif isinstance(resolved, dict) and resolved.get("source_deck_sha256"):
        deck_info["sha256"] = str(resolved["source_deck_sha256"])

    qa_block: dict[str, Any] = {}
    if isinstance(qa_report, dict):
        qa_block = {
            "ok": bool(qa_report.get("ok")),
            "hard_fails": int(qa_report.get("hard_fails") or 0),
            "reason_codes": list(qa_report.get("reason_codes") or []),
            "schema": qa_report.get("schema") or "dup-presenter.qa.v1",
        }

    style_block = _style_fingerprint(deck_path=deck_path, resolved=resolved, style_fp=style_fp)

    return {
        "schema": SCHEMA,
        "ready": False,
        "draft": bool(draft),
        "created_unix": int(time.time()),
        "deck": deck_info,
        "style": style_block,
        "versions": {
            "dup_presenter": _presenter_version(),
            "package_json": _package_version(),
        },
        "media": {
            "mp4": mp4.name,
            "bytes": mp4.stat().st_size,
            "sha256": media_sha,
            "qa": qa_block,
        },
        "assets": collect_referenced_assets(resolved),
        "replay": {
            "verify": "python scripts/render_lock.py verify --mp4 <mp4>",
            "honesty": (
                "Hash match = byte reproduction of this render artifact. "
                "Byte reproduction of this render."
            ),
        },
        "note": (
            "Incremental scene re-render is not claimed; lock enables full-file replay verify only. "
            "style.style_fp binds precedence fingerprint when available."
        ),
    }


def write_render_lock(
    mp4: Path | str,
    *,
    deck_path: Path | str | None = None,
    deck_sha256: str | None = None,
    slug: str | None = None,
    qa_report: dict[str, Any] | None = None,
    resolved: dict[str, Any] | None = None,
    draft: bool = False,
    style_fp: str | None = None,
) -> dict[str, Any]:
    mp4_p = Path(mp4)
    deck_p = Path(deck_path) if deck_path else None
    slug_v = slug or (resolved or {}).get("slug") or mp4_p.stem
    if draft:
        # Drafts must not overwrite a master lock.
        out = mp4_p.with_name(mp4_p.stem + ".draft.render_lock.json")
    else:
        out = lock_path_for(mp4_p)
    payload = build_lock(
        mp4=mp4_p,
        deck_path=deck_p,
        deck_sha256=deck_sha256,
        slug=str(slug_v),
        qa_report=qa_report,
        resolved=resolved if isinstance(resolved, dict) else None,
        draft=draft,
        style_fp=style_fp,
    )
    out.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    payload["_lock_path"] = str(out)
    return payload


def verify_render_lock(
    mp4: Path | str,
    *,
    deck_path: Path | str | None = None,
    require_qa_ok: bool = True,
) -> dict[str, Any]:
    mp4_p = Path(mp4)
    lock_p = lock_path_for(mp4_p)
    if not mp4_p.is_file():
        raise RenderLockError(f"mp4 not found: {mp4_p}")
    if not lock_p.is_file():
        raise RenderLockError(f"render lock missing: {lock_p.name}")
    try:
        data = json.loads(lock_p.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        raise RenderLockError(f"lock JSON invalid: {exc}") from exc
    if data.get("schema") != SCHEMA:
        raise RenderLockError(f"unexpected lock schema {data.get('schema')!r}")

    expected_mp4 = str((data.get("media") or {}).get("sha256") or "")
    actual_mp4 = sha256_file(mp4_p)
    mp4_match = bool(expected_mp4) and expected_mp4 == actual_mp4

    deck_match: bool | None = None
    expected_deck = str((data.get("deck") or {}).get("sha256") or "")
    deck_p = Path(deck_path) if deck_path else None
    if not deck_p:
        rel = str((data.get("deck") or {}).get("path") or "")
        if rel:
            cand = ROOT / rel if not Path(rel).is_absolute() else Path(rel)
            if cand.is_file():
                deck_p = cand
    if expected_deck and deck_p and deck_p.is_file():
        deck_match = sha256_file(deck_p) == expected_deck
    elif expected_deck:
        deck_match = False

    qa = (data.get("media") or {}).get("qa") or {}
    qa_ok = bool(qa.get("ok")) and int(qa.get("hard_fails") or 0) == 0
    if require_qa_ok and not qa_ok:
        raise RenderLockError(
            f"lock records Media QA not ok (hard_fails={qa.get('hard_fails')}); refuse green replay"
        )

    ok = mp4_match and (deck_match is not False)
    return {
        "ok": ok,
        "ready": False,
        "lock": str(lock_p),
        "mp4_match": mp4_match,
        "deck_match": deck_match,
        "expected_mp4_sha256": expected_mp4,
        "actual_mp4_sha256": actual_mp4,
        "expected_deck_sha256": expected_deck or None,
        "qa_ok_in_lock": qa_ok,
        "honesty": (data.get("replay") or {}).get("honesty"),
        "note": "ok=true means byte reproduction vs lock",
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Write/verify render lock manifests")
    sub = parser.add_subparsers(dest="cmd", required=True)

    w = sub.add_parser("write", help="Write out/<slug>.render_lock.json")
    w.add_argument("--mp4", required=True, type=Path)
    w.add_argument("--deck", type=Path, default=None)
    w.add_argument("--qa", type=Path, default=None, help="Optional *_qa.json")
    w.add_argument("--slug", default=None)
    w.add_argument("--draft", action="store_true")

    v = sub.add_parser("verify", help="Verify MP4 (+ optional deck) against lock")
    v.add_argument("--mp4", required=True, type=Path)
    v.add_argument("--deck", type=Path, default=None)
    v.add_argument("--allow-qa-fail", action="store_true")

    args = parser.parse_args(argv)
    try:
        if args.cmd == "write":
            qa = None
            if args.qa and args.qa.is_file():
                qa = json.loads(args.qa.read_text(encoding="utf-8"))
            res = write_render_lock(
                args.mp4,
                deck_path=args.deck,
                slug=args.slug,
                qa_report=qa,
                draft=args.draft,
            )
            print(json.dumps({"ok": True, "lock": res.get("_lock_path"), "sha256": res["media"]["sha256"]}, indent=2))
            return 0
        res = verify_render_lock(
            args.mp4,
            deck_path=args.deck,
            require_qa_ok=not args.allow_qa_fail,
        )
        print(json.dumps(res, ensure_ascii=False, indent=2))
        return 0 if res["ok"] else 1
    except RenderLockError as exc:
        print(f"FAIL: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
