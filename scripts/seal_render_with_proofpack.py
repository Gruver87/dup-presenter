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
import json
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent

# Banned claim vocabulary — keep aligned with ProofPack honesty policy.
_FORBIDDEN_CLAIM_SNIPPETS = (
    "PASS",
    "authentic",
    "human-made",
    "mainnet-ready",
    "soak_pass",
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


def seal_one(exe: str, path: Path, *, dry_run: bool) -> dict:
    claims = [
        "kind=presenter-render-artifact",
        "claim_type=self-assertion",
        "evidence=local-seal-only",
        "sibling=dup-presenter",
    ]
    for c in claims:
        for bad in _FORBIDDEN_CLAIM_SNIPPETS:
            if bad.lower() in c.lower():
                raise SealRenderError(f"refuse: forbidden claim vocabulary in {c!r}")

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
        "MEDIA_QA_SEPARATE=Presenter Media QA is a separate gate — seal is not QA PASS",
        "--gap",
        "MARKETING_CLAIMS=deck/narration claims are not proven by this seal",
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
    except json.JSONDecodeError:
        payload = {"raw": (proc.stdout or "")[:1000]}
    return {"path": str(path), "seal": payload}


def scorecard(exe: str, pack_dir: Path) -> str:
    proc = _run_proofpack(exe, ["scorecard", str(pack_dir)])
    out = (proc.stdout or "").strip()
    if proc.returncode != 0:
        err = (proc.stderr or "").strip()
        return f"scorecard refuse rc={proc.returncode}: {err[:400]}\n{out[:400]}"
    return out


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(
        description=(
            "Optional ProofPack seal for Presenter out/ artifacts. "
            "Sibling tool — not Media QA, not PASS."
        )
    )
    p.add_argument("--slug", help="Deck slug → out/<slug>.mp4")
    p.add_argument("--mp4", type=Path, help="Explicit MP4 path")
    p.add_argument(
        "--also-qa",
        action="store_true",
        help="Also seal out/<slug>_qa.json (or sibling of --mp4)",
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
        results = []
        for path in targets:
            results.append(seal_one(exe, path, dry_run=bool(args.dry_run)))
            print(f"sealed: {path}")
            if args.dry_run:
                continue
            pack = path.parent / f"{path.name}.proofpack"
            if pack.is_dir() and not args.skip_scorecard:
                print(scorecard(exe, pack))
        print(json.dumps({"ok": True, "dry_run": bool(args.dry_run), "results": results}, indent=2))
        return 0
    except SealRenderError as exc:
        print(f"REFUSE: {exc}", file=sys.stderr)
        return 2
    except OSError as exc:
        print(f"REFUSE: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
