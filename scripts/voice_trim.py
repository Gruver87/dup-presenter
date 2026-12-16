"""VO trim before ASR align — cut filler/stutter vs script; never cut ASR mistranscribes.

Talkcraft-style pre-pass for Presenter. Plan deletions against an intended script,
then feed ``edited_text`` into ``transcript_cut`` (subsequence or asr_realign).

Honesty:
  - Filler/stutter heuristics only (EN/RU short lists).
  - Tokens that fuzzy-match a nearby script word are treated as ASR errors → keep.
  - Does not invent Descript-grade polish.

Usage:
    python scripts/voice_trim.py --script "Hello world" --words words.json --json
    python scripts/voice_trim.py --script "..." --captions caps.json --dry-run
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))

SCHEMA = "dup-presenter.voice_trim.v1"
_WORD_RE = re.compile(r"\S+")

# Normalized filler tokens (punctuation stripped, lowercased).
FILLERS = frozenset(
    {
        # EN
        "um",
        "uh",
        "er",
        "ah",
        "hmm",
        "mm",
        "like",
        "youknow",
        "basically",
        "literally",
        "actually",
        # RU
        "э",
        "ээ",
        "эм",
        "мм",
        "ну",
        "типа",
        "какбы",
        "этосамое",
        "короче",
    }
)


class VoiceTrimError(ValueError):
    """Fail-closed VO trim error."""


def _tokenize(text: str) -> list[str]:
    return _WORD_RE.findall(str(text or "").strip())


def _norm(tok: str) -> str:
    return re.sub(r"[^\w]+", "", tok, flags=re.UNICODE).lower()


def _edit_distance(a: str, b: str) -> int:
    if a == b:
        return 0
    if not a:
        return len(b)
    if not b:
        return len(a)
    prev = list(range(len(b) + 1))
    for i, ca in enumerate(a, 1):
        cur = [i]
        for j, cb in enumerate(b, 1):
            ins = cur[j - 1] + 1
            delete = prev[j] + 1
            sub = prev[j - 1] + (0 if ca == cb else 1)
            cur.append(min(ins, delete, sub))
        prev = cur
    return prev[-1]


def _fuzzy_near_script(token_norm: str, script_norms: list[str], *, window: int, at: int) -> bool:
    """True when token looks like an ASR mistranscribe of a nearby script word."""
    if not token_norm or not script_norms:
        return False
    # Map ASR index roughly onto script index by ratio.
    if len(script_norms) == 1:
        candidates = script_norms
    else:
        approx = int(round(at * (len(script_norms) - 1) / max(1, window - 1))) if window > 1 else 0
        lo = max(0, approx - 2)
        hi = min(len(script_norms), approx + 3)
        candidates = script_norms[lo:hi]
    for sn in candidates:
        if not sn:
            continue
        if token_norm == sn:
            return True
        maxlen = max(len(token_norm), len(sn))
        if maxlen <= 3:
            if _edit_distance(token_norm, sn) <= 1:
                return True
        elif _edit_distance(token_norm, sn) <= max(1, maxlen // 4):
            return True
    return False


def normalize_words(raw: list[dict[str, Any]] | list[str]) -> list[dict[str, Any]]:
    """Accept [{w,start,end}] or bare strings; fail-closed on empty."""
    out: list[dict[str, Any]] = []
    for i, item in enumerate(raw or []):
        if isinstance(item, str):
            tok = item.strip()
            if not tok:
                continue
            out.append({"w": tok, "start": float(i), "end": float(i) + 0.2, "i": len(out)})
            continue
        if not isinstance(item, dict):
            raise VoiceTrimError(f"word[{i}] must be object or string")
        tok = str(item.get("w") or item.get("word") or "").strip()
        if not tok:
            continue
        try:
            s = float(item.get("start", item.get("start_sec", len(out) * 0.2)))
            e = float(item.get("end", item.get("end_sec", s + 0.2)))
        except (TypeError, ValueError) as exc:
            raise VoiceTrimError(f"bad timing on word[{i}]: {exc}") from exc
        out.append({"w": tok, "start": s, "end": max(e, s + 0.04), "i": len(out)})
    if not out:
        raise VoiceTrimError("no words to trim")
    return out


def plan_voice_trim(
    script: str,
    words: list[dict[str, Any]] | list[str],
    *,
    extra_fillers: list[str] | None = None,
) -> dict[str, Any]:
    """Plan keep/cut vs intended script. Never cut fuzzy ASR mistranscribes."""
    script_toks = _tokenize(script)
    if not script_toks:
        raise VoiceTrimError("script is empty")
    script_norms = [_norm(t) for t in script_toks]
    if any(not n for n in script_norms):
        raise VoiceTrimError("script tokens normalize to empty")

    asr = normalize_words(words)
    fillers = set(FILLERS)
    for f in extra_fillers or []:
        n = _norm(str(f))
        if n:
            fillers.add(n)

    # Greedy subsequence: mark ASR indices that match script in order.
    matched: set[int] = set()
    j = 0
    for i, w in enumerate(asr):
        nw = _norm(str(w["w"]))
        if j < len(script_norms) and nw == script_norms[j]:
            matched.add(i)
            j += 1

    cut: list[dict[str, Any]] = []
    keep_idx: list[int] = []
    for i, w in enumerate(asr):
        nw = _norm(str(w["w"]))
        if i in matched:
            keep_idx.append(i)
            continue
        # Stutter: duplicate of previous kept token and not needed by remaining script
        if keep_idx:
            prev_n = _norm(str(asr[keep_idx[-1]]["w"]))
            if nw == prev_n and nw not in script_norms[j : j + 2]:
                # Still protect fuzzy-only? exact duplicate stutter is cuttable
                cut.append(
                    {
                        "i": i,
                        "w": w["w"],
                        "start": w["start"],
                        "end": w["end"],
                        "reason": "stutter",
                    }
                )
                continue
        # Filler not in script
        if nw in fillers and nw not in script_norms:
            cut.append(
                {
                    "i": i,
                    "w": w["w"],
                    "start": w["start"],
                    "end": w["end"],
                    "reason": "filler",
                }
            )
            continue
        # Unmatched but looks like ASR error of nearby script word → KEEP
        if _fuzzy_near_script(nw, script_norms, window=len(asr), at=i):
            keep_idx.append(i)
            continue
        # Unknown extra: keep (fail-closed — do not invent cuts)
        keep_idx.append(i)

    kept_words = [str(asr[i]["w"]) for i in keep_idx]
    edited_text = " ".join(kept_words)
    return {
        "schema": SCHEMA,
        "ok": True,
        "ready": False,
        "edited_text": edited_text,
        "kept_count": len(keep_idx),
        "cut_count": len(cut),
        "cuts": cut,
        "script_matched": j,
        "script_tokens": len(script_norms),
        "asr_tokens": len(asr),
        "honesty": (
            "Filler/stutter trim vs script only; fuzzy ASR mistranscribes kept; "
            "not Descript-grade polish. Feed edited_text to transcript_cut."
        ),
        "next": {
            "cli": (
                "python scripts/transcript_cut.py --mode subsequence "
                '--edited-text "<edited_text>" --captions <caps.json> --src <wav> --dest <out>'
            )
        },
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="VO trim: filler/stutter vs script; never cut ASR mistranscribes"
    )
    parser.add_argument("--script", required=True, help="Intended VO script")
    parser.add_argument("--words", type=Path, help="JSON list of {w,start,end} or strings")
    parser.add_argument("--captions", type=Path, help="Captions JSON (uses word timings)")
    parser.add_argument("--extra-filler", action="append", default=[], help="Extra filler token")
    parser.add_argument("--json", action="store_true")
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Alias for plan-only (always plan-only; no ffmpeg here)",
    )
    args = parser.parse_args(argv)

    def _load_json(path: Path) -> Any:
        if not path.is_file():
            raise VoiceTrimError(f"file not found: {path}")
        raw = path.read_bytes()
        for enc in ("utf-8-sig", "utf-8", "utf-16"):
            try:
                return json.loads(raw.decode(enc))
            except (UnicodeDecodeError, json.JSONDecodeError):
                continue
        raise VoiceTrimError(f"cannot decode JSON: {path}")

    words: list[Any]
    if args.words:
        try:
            payload = _load_json(args.words)
        except VoiceTrimError as exc:
            print(f"FAIL: {exc}", file=sys.stderr)
            return 2
        if isinstance(payload, dict) and "words" in payload:
            words = payload["words"]
        elif isinstance(payload, list):
            words = payload
        else:
            print("FAIL: --words must be a list or {words:[...]}", file=sys.stderr)
            return 2
    elif args.captions:
        from transcript_cut import extract_words_from_captions

        try:
            caps = _load_json(args.captions)
        except VoiceTrimError as exc:
            print(f"FAIL: {exc}", file=sys.stderr)
            return 2
        if isinstance(caps, dict) and "captions" in caps:
            caps = caps["captions"]
        words = extract_words_from_captions(caps)
    else:
        print("FAIL: provide --words or --captions", file=sys.stderr)
        return 2

    try:
        report = plan_voice_trim(args.script, words, extra_fillers=list(args.extra_filler or []))
    except VoiceTrimError as exc:
        print(f"FAIL: {exc}", file=sys.stderr)
        return 1

    if args.json or args.dry_run:
        print(json.dumps(report, ensure_ascii=False, indent=2))
    else:
        print(f"voice_trim ok cuts={report['cut_count']} kept={report['kept_count']}")
        print(report["edited_text"])
        for c in report["cuts"]:
            print(f"  cut [{c['reason']}] {c['w']!r} @{c['start']:.2f}-{c['end']:.2f}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
