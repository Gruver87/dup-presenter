#!/usr/bin/env python3
"""Optional: seal Presenter render artifacts with DUP ProofPack (sibling tool).

Soft dependency — requires `proofpack` on PATH. Never merges MCP servers.
Never claims PASS / authentic / Media QA override.

  python scripts/seal_render_with_proofpack.py --slug my-deck
  python scripts/seal_render_with_proofpack.py --mp4 out/my-deck.mp4 --also-qa

Exit: 0 seals ok (residuals expected); 2 missing/refuse; 1 seal error.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent

# Banned claim vocabulary — scanned against real inputs (claims/gaps/QA text).
_FORBIDDEN_CLAIM_SNIPPETS = (
    "PASS",
    "authentic",
    "human-made",
    "mainnet-ready",
    "soak_pass",
    "soak passed",
)


class SealRenderError(Exception):
    pass


def _find_proofpack() -> str:
    exe = shutil.which("proofpack")
    if not exe:
        raise SealRenderError(
            "refuse: proofpack not on PATH — "
            "pip install dup-proofpack  OR  uvx --from dup-proofpack proofpack … "
            "(optional sibling; Media QA does not need it)"
        )
    return exe


def _run_proofpack(exe: str, args: list[str]) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [exe, *args],
        cwd=str(ROOT),
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        check=False,
    )


def _sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def _assert_no_forbidden(label: str, text: str) -> None:
    lower = text.lower()
    for bad in _FORBIDDEN_CLAIM_SNIPPETS:
        if bad.lower() in lower:
            raise SealRenderError(
                f"refuse: forbidden claim vocabulary {bad!r} in {label}"
            )


def resolve_targets(
    *,
    slug: str | None,
    mp4: Path | None,
    also_qa: bool,
    also_deck: Path | None,
) -> list[Path]:
    targets: list[Path] = []
    if mp4 is not None:
        targets.append(mp4 if mp4.is_absolute() else (ROOT / mp4))
    elif slug:
        targets.append(ROOT / "out" / f"{slug}.mp4")
    else:
        raise SealRenderError("refuse: provide --slug or --mp4")

    if also_qa:
        if slug:
            qa = ROOT / "out" / f"{slug}_qa.json"
        else:
            stem = targets[0].with_suffix("")
            qa = Path(str(stem) + "_qa.json")
        targets.append(qa)

    if also_deck is not None:
        deck = also_deck if also_deck.is_absolute() else (ROOT / also_deck)
        targets.append(deck)

    missing = [p for p in targets if not p.is_file()]
    if missing:
        raise SealRenderError(
            "refuse: missing artifact(s): " + ", ".join(str(p) for p in missing)
        )
    return targets


def require_qa_honesty(qa_path: Path, mp4_path: Path) -> dict:
    """Refuse sealing a failed / unbound Media QA report (H03)."""
    try:
        data = json.loads(qa_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise SealRenderError(f"refuse: cannot read QA JSON {qa_path}: {exc}") from exc
    if not isinstance(data, dict):
        raise SealRenderError(f"refuse: QA JSON must be an object: {qa_path}")
    _assert_no_forbidden(f"QA file {qa_path.name}", json.dumps(data, ensure_ascii=False))

    hard_fails = int(data.get("hard_fails") or 0)
    ok = data.get("ok")
    if ok is not True or hard_fails > 0:
        raise SealRenderError(
            f"refuse: Media QA not clean for seal (ok={ok!r}, hard_fails={hard_fails}). "
            "Fix the render / re-run Media QA before ProofPack seal. "
            "Seal ≠ Media QA PASS — and we will not seal a failing QA report."
        )

    qa_sha = str(data.get("sha256") or "").strip().lower()
    if qa_sha:
        mp4_sha = _sha256_file(mp4_path).lower()
        if qa_sha != mp4_sha:
            raise SealRenderError(
                f"refuse: QA sha256 {qa_sha[:12]}… ≠ MP4 sha256 {mp4_sha[:12]}… "
                "(QA report is not bound to this file)"
            )
    return data


def seal_one(exe: str, path: Path, *, dry_run: bool) -> dict:
    claims = [
        "kind=presenter-render-artifact",
        "claim_type=self-assertion",
        "evidence=local-seal-only",
        "sibling=dup-presenter",
    ]
    gaps = [
        "MEDIA_QA_SEPARATE=Presenter Media QA is a separate gate — seal is not QA integrity override",
        "MARKETING_CLAIMS=deck/narration claims are not proven by this seal",
    ]
    for c in claims:
        _assert_no_forbidden("claim", c)
    for g in gaps:
        _assert_no_forbidden("gap", g)

    cmd = [
        "seal",
        str(path),
        "--claim",
        claims[0],
        "--claim",
        claims[1],
        "--claim",
        claims[2],
        "--claim",
        claims[3],
        "--gap",
        gaps[0],
        "--gap",
        gaps[1],
        "--close",
        "--json",
    ]
    if dry_run:
        cmd.append("--dry-run")

    proc = _run_proofpack(exe, cmd)
    if proc.returncode != 0:
        err = (proc.stderr or proc.stdout or "").strip()
        raise SealRenderError(f"proofpack seal failed rc={proc.returncode}: {err[:500]}")
    try:
        payload = json.loads(proc.stdout or "{}")
    except json.JSONDecodeError as exc:
        raise SealRenderError(
            f"refuse: proofpack seal returned non-JSON stdout: {(proc.stdout or '')[:400]}"
        ) from exc
    return {"path": str(path), "seal": payload, "dry_run": bool(dry_run)}


MONTAGE_HONESTY = (
    "Печать ProofPack = SHA-256 отпечаток этого MP4 на момент сборки. Совпадение при проверке значит только, "
    "что файл побайтно тот же. Это не «подлинник», не авторство, не проверка качества и не PASS."
)


def _verify_pack(exe: str, pack: Path, content: Path) -> dict:
    proc = _run_proofpack(exe, ["verify", str(pack), "--content", str(content), "--json"])
    try:
        data = json.loads(proc.stdout or "{}")
    except json.JSONDecodeError as exc:
        raise SealRenderError(f"proofpack verify returned non-JSON: {(proc.stdout or proc.stderr or '')[:300]}") from exc
    rep = data.get("offline_report") or {}
    return {"bytes_match": rep.get("bytes_verdict") == "ok", "local_ok": bool(data.get("local_ok")),
            "bytes_verdict": str(rep.get("bytes_verdict") or "")}


def seal_montage(mp4: Path) -> dict:
    """Seal one 07 montage export. One pack per content hash (anti-rewrite), chained with --prev."""
    exe = _find_proofpack()
    if not mp4.is_file():
        raise SealRenderError(f"refuse: missing render {mp4}")
    sha = _sha256_file(mp4)
    packs = mp4.parent / "proofpacks"
    packs.mkdir(parents=True, exist_ok=True)
    pack = packs / f"{mp4.stem}-{sha[:12]}.proofpack"
    rel = lambda p: p.relative_to(ROOT).as_posix() if p.is_relative_to(ROOT) else str(p)  # noqa: E731
    if pack.is_dir():
        ver = _verify_pack(exe, pack, mp4)
        return {"ok": ver["bytes_match"], "already": True, "pack": rel(pack), "sha256": sha, "prev": None,
                "verify": ver, "honesty": MONTAGE_HONESTY}
    earlier = sorted((p for p in packs.glob(f"{mp4.stem}-*.proofpack") if p.is_dir()), key=lambda p: p.stat().st_mtime)
    prev = earlier[-1] if earlier else None
    claims = ["kind=presenter-montage-render", "claim_type=self-assertion", "evidence=local-seal-only", "sibling=dup-presenter"]
    gaps = ["MEDIA_QA_SEPARATE=Media QA is a separate gate — seal is not a quality check",
            "SOURCES_NOT_SEALED=project media inputs are not sealed, only the exported MP4"]
    cmd = ["seal", str(mp4), "-o", str(pack), "--close", "--json"]
    for c in claims:
        _assert_no_forbidden("claim", c)
        cmd += ["--claim", c]
    for g in gaps:
        _assert_no_forbidden("gap", g)
        cmd += ["--gap", g]
    if prev is not None:
        cmd += ["--prev", str(prev)]
    proc = _run_proofpack(exe, cmd)
    if proc.returncode != 0:
        raise SealRenderError(f"proofpack seal failed rc={proc.returncode}: {(proc.stderr or proc.stdout or '').strip()[:400]}")
    try:
        manifest = (json.loads(proc.stdout or "{}").get("manifest") or {})
    except json.JSONDecodeError:
        manifest = {}
    if not pack.is_dir():
        raise SealRenderError(f"refuse: expected pack dir missing after seal: {pack}")
    ver = _verify_pack(exe, pack, mp4)
    return {"ok": ver["bytes_match"], "already": False, "pack": rel(pack), "sha256": sha,
            "manifest_sha256": str(manifest.get("manifest_sha256") or ""), "prev": rel(prev) if prev else None,
            "verify": ver, "honesty": MONTAGE_HONESTY}


def verify_montage(mp4: Path) -> dict:
    """Check the current MP4 against its pack (same hash → same bytes)."""
    exe = _find_proofpack()
    if not mp4.is_file():
        raise SealRenderError(f"refuse: missing render {mp4}")
    sha = _sha256_file(mp4)
    pack = mp4.parent / "proofpacks" / f"{mp4.stem}-{sha[:12]}.proofpack"
    if not pack.is_dir():
        return {"ok": False, "sealed": False, "sha256": sha, "honesty": "Для этой версии файла печати нет (файл изменён или ещё не запечатан)."}
    ver = _verify_pack(exe, pack, mp4)
    return {"ok": ver["bytes_match"], "sealed": True, "sha256": sha, "pack": pack.relative_to(ROOT).as_posix()
            if pack.is_relative_to(ROOT) else str(pack), "verify": ver, "honesty": MONTAGE_HONESTY}


def scorecard(exe: str, pack_dir: Path) -> tuple[str, bool]:
    """Return (text, ok). ok=False when scorecard process refuses."""
    proc = _run_proofpack(exe, ["scorecard", str(pack_dir)])
    out = (proc.stdout or "").strip()
    if proc.returncode != 0:
        err = (proc.stderr or "").strip()
        return (
            f"scorecard refuse rc={proc.returncode}: {err[:400]}\n{out[:400]}",
            False,
        )
    return out, True


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(
        description=(
            "Optional ProofPack seal for Presenter out/ artifacts. "
            "Sibling tool — not Media QA."
        )
    )
    p.add_argument("--slug", help="Deck slug → out/<slug>.mp4")
    p.add_argument("--mp4", type=Path, help="Explicit MP4 path")
    p.add_argument(
        "--also-qa",
        action="store_true",
        help="Also seal out/<slug>_qa.json (requires ok=true, hard_fails=0, sha bind)",
    )
    p.add_argument(
        "--also-deck",
        type=Path,
        help="Also seal a deck JSON path",
    )
    p.add_argument(
        "--dry-run",
        action="store_true",
        help="proofpack seal --dry-run (no pack written)",
    )
    p.add_argument(
        "--skip-scorecard",
        action="store_true",
        help="Do not run scorecard after seal",
    )
    args = p.parse_args(argv)

    print(
        "NOTE: ProofPack seal ≠ Media QA PASS ≠ authentic. "
        "Residuals after seal are honesty, not a Presenter failure.",
        file=sys.stderr,
    )

    try:
        exe = _find_proofpack()
        targets = resolve_targets(
            slug=args.slug,
            mp4=args.mp4,
            also_qa=bool(args.also_qa),
            also_deck=args.also_deck,
        )
        mp4_path = next((t for t in targets if t.suffix.lower() == ".mp4"), None)
        if args.also_qa:
            qa_path = next((t for t in targets if t.name.endswith("_qa.json")), None)
            if mp4_path is None or qa_path is None:
                raise SealRenderError("refuse: --also-qa requires an MP4 and a *_qa.json")
            require_qa_honesty(qa_path, mp4_path)

        results = []
        scorecard_ok = True
        for path in targets:
            results.append(seal_one(exe, path, dry_run=bool(args.dry_run)))
            if args.dry_run:
                print(f"dry-run: would seal {path}")
                continue
            print(f"sealed: {path}")
            pack = path.parent / f"{path.name}.proofpack"
            if not pack.is_dir():
                raise SealRenderError(
                    f"refuse: expected pack dir missing after seal: {pack}"
                )
            if not args.skip_scorecard:
                text, ok = scorecard(exe, pack)
                print(text)
                if not ok:
                    scorecard_ok = False
        payload = {
            "ok": bool(scorecard_ok),
            "dry_run": bool(args.dry_run),
            "results": results,
            "honesty": "ProofPack seal of this render.",
        }
        print(json.dumps(payload, indent=2))
        return 0 if scorecard_ok else 2
    except SealRenderError as exc:
        print(f"REFUSE: {exc}", file=sys.stderr)
        return 2
    except OSError as exc:
        print(f"REFUSE: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
