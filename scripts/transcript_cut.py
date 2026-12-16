"""Transcript word-delete → media cut (Descript-like v1, offline, fail-closed).

Given original word timings and an edited transcript that is a **subsequence** of
those words (deletions / keep-order only — not arbitrary reorder), build keep
intervals and cut audio or video with ffmpeg.

Honesty: default mode is sequence-match deletion. Optional ``mode=asr_realign``
re-extracts word timings via faster-whisper when installed (phonetic path).

CLI:
    python scripts/transcript_cut.py --mode subsequence --src in.wav --dest out.wav \\
        --edited-text "kept words" --captions captions.json
    python scripts/transcript_cut.py --mode asr_realign --src in.mp4 --dest out.mp4 \\
        --edited-text "kept words" --kind video
"""

from __future__ import annotations

import argparse
import json
import re
import subprocess
import sys
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent.parent

_WORD_RE = re.compile(r"\S+")


class TranscriptCutError(ValueError):
    """Fail-closed transcript cut error."""


def _tokenize(text: str) -> list[str]:
    return _WORD_RE.findall(str(text or "").strip())


def _norm(tok: str) -> str:
    return re.sub(r"[^\w]+", "", tok, flags=re.UNICODE).lower()


def extract_words_from_captions(captions: list[dict[str, Any]]) -> list[dict[str, Any]]:
    words: list[dict[str, Any]] = []
    for cue in captions or []:
        ws = cue.get("words")
        if isinstance(ws, list) and ws:
            for w in ws:
                if not isinstance(w, dict):
                    continue
                token = str(w.get("w") or w.get("word") or "").strip()
                if not token:
                    continue
                try:
                    s = float(w.get("start", w.get("start_sec", 0)))
                    e = float(w.get("end", w.get("end_sec", s)))
                except (TypeError, ValueError) as exc:
                    raise TranscriptCutError(f"bad word timing: {exc}") from exc
                words.append({"w": token, "start": s, "end": max(e, s + 0.04)})
        else:
            # Whole cue as one blob if no word timings
            try:
                s = float(cue["start_sec"])
                e = float(cue["end_sec"])
            except (KeyError, TypeError, ValueError) as exc:
                raise TranscriptCutError(f"cue missing timings: {exc}") from exc
            for tok in _tokenize(str(cue.get("text") or "")):
                words.append({"w": tok, "start": s, "end": e})
    if not words:
        raise TranscriptCutError("no words available from captions")
    return words


def plan_keep_intervals(
    original_words: list[dict[str, Any]],
    edited_text: str,
    *,
    pad_sec: float = 0.02,
    merge_gap_sec: float = 0.08,
) -> list[tuple[float, float]]:
    """Return merged ``(start, end)`` intervals to keep after deletions."""
    edited = _tokenize(edited_text)
    if not edited:
        raise TranscriptCutError("edited transcript is empty")
    if not original_words:
        raise TranscriptCutError("original_words is empty")

    orig_norm = [_norm(str(w.get("w") or "")) for w in original_words]
    edit_norm = [_norm(t) for t in edited]
    if any(not t for t in edit_norm):
        raise TranscriptCutError("edited tokens normalize to empty")

    # Greedy subsequence match
    keep_idx: list[int] = []
    j = 0
    for i, ow in enumerate(orig_norm):
        if j < len(edit_norm) and ow == edit_norm[j]:
            keep_idx.append(i)
            j += 1
    if j != len(edit_norm):
        raise TranscriptCutError(
            f"edited transcript is not a keep-order subsequence of original words "
            f"(matched {j}/{len(edit_norm)}); reorder/insert not supported in v1"
        )
    if not keep_idx:
        raise TranscriptCutError("no words kept")

    raw: list[tuple[float, float]] = []
    for i in keep_idx:
        w = original_words[i]
        s = max(0.0, float(w["start"]) - pad_sec)
        e = float(w["end"]) + pad_sec
        if e <= s:
            raise TranscriptCutError(f"invalid interval for word {w.get('w')!r}")
        raw.append((s, e))
    raw.sort()
    merged: list[tuple[float, float]] = [raw[0]]
    for s, e in raw[1:]:
        ps, pe = merged[-1]
        if s <= pe + merge_gap_sec:
            merged[-1] = (ps, max(pe, e))
        else:
            merged.append((s, e))
    return [(round(s, 3), round(e, 3)) for s, e in merged]


def cut_media(
    src: Path | str,
    dest: Path | str,
    intervals: list[tuple[float, float]],
    *,
    kind: str = "audio",
) -> dict[str, Any]:
    """Cut ``src`` to ``dest`` keeping only ``intervals`` via ffmpeg."""
    from audio_fx import find_ffmpeg

    src_p = Path(src)
    dest_p = Path(dest)
    if not src_p.is_file():
        raise TranscriptCutError(f"source missing: {src_p}")
    if not intervals:
        raise TranscriptCutError("intervals empty")
    kind_l = str(kind).lower().strip()
    if kind_l not in {"audio", "video"}:
        raise TranscriptCutError("kind must be audio|video")

    ffmpeg = find_ffmpeg()
    dest_p.parent.mkdir(parents=True, exist_ok=True)
    tmp = dest_p.with_suffix(dest_p.suffix + ".part")

    # filter_complex: atrim/atrim+concat or trim+concat
    parts: list[str] = []
    labels: list[str] = []
    for i, (s, e) in enumerate(intervals):
        dur = e - s
        if dur <= 0.02:
            continue
        if kind_l == "audio":
            parts.append(f"[0:a]atrim=start={s}:end={e},asetpts=PTS-STARTPTS[a{i}]")
            labels.append(f"[a{i}]")
        else:
            parts.append(
                f"[0:v]trim=start={s}:end={e},setpts=PTS-STARTPTS[v{i}];"
                f"[0:a]atrim=start={s}:end={e},asetpts=PTS-STARTPTS[a{i}]"
            )
            labels.append(f"[v{i}][a{i}]")
    if not labels:
        raise TranscriptCutError("no usable intervals after filtering")

    n = len(labels)
    if kind_l == "audio":
        fc = ";".join(parts) + f";{''.join(labels)}concat=n={n}:v=0:a=1[outa]"
        cmd = [
            str(ffmpeg), "-y", "-i", str(src_p),
            "-filter_complex", fc, "-map", "[outa]",
            "-c:a", "aac", "-b:a", "192k", str(tmp),
        ]
    else:
        fc = ";".join(parts) + f";{''.join(labels)}concat=n={n}:v=1:a=1[outv][outa]"
        cmd = [
            str(ffmpeg), "-y", "-i", str(src_p),
            "-filter_complex", fc, "-map", "[outv]", "-map", "[outa]",
            "-c:v", "libx264", "-preset", "veryfast", "-crf", "20",
            "-c:a", "aac", "-b:a", "192k", str(tmp),
        ]
    r = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace")
    if r.returncode != 0 or not tmp.is_file() or tmp.stat().st_size < 256:
        err = (r.stderr or r.stdout or "")[-800:]
        tmp.unlink(missing_ok=True)
        raise TranscriptCutError(f"ffmpeg cut failed: {err}")
    tmp.replace(dest_p)
    kept = sum(e - s for s, e in intervals)
    return {
        "ok": True,
        "out": str(dest_p),
        "intervals": [{"start": s, "end": e} for s, e in intervals],
        "kept_sec": round(kept, 3),
        "kind": kind_l,
        "honesty": "subsequence deletion cut; not Descript-grade phonetic realign",
    }


def asr_words_from_media(
    src: Path | str,
    *,
    model_size: str = "base",
    language: str | None = None,
) -> list[dict[str, Any]]:
    """Extract word timings via faster-whisper (fail-closed if missing)."""
    src_p = Path(src)
    if not src_p.is_file():
        raise TranscriptCutError(f"source missing: {src_p}")
    try:
        from faster_whisper import WhisperModel  # type: ignore
    except ImportError as exc:
        raise TranscriptCutError(
            "asr_realign requires faster-whisper; install with: "
            "python -m pip install faster-whisper"
        ) from exc
    model = WhisperModel(str(model_size or "base"))
    segments, _info = model.transcribe(
        str(src_p),
        language=language,
        word_timestamps=True,
        vad_filter=True,
    )
    words: list[dict[str, Any]] = []
    for seg in segments:
        for w in seg.words or []:
            tok = str(getattr(w, "word", "") or "").strip()
            if not tok:
                continue
            start = float(getattr(w, "start", 0.0) or 0.0)
            end = float(getattr(w, "end", start) or start)
            words.append({"w": tok, "start": start, "end": max(end, start + 0.04)})
    if not words:
        raise TranscriptCutError("ASR produced zero words")
    return words


def cut_from_captions(
    captions: list[dict[str, Any]] | None,
    edited_text: str,
    src: Path | str,
    dest: Path | str,
    *,
    kind: str = "audio",
    mode: str = "subsequence",
    asr_model: str = "base",
    asr_language: str | None = None,
) -> dict[str, Any]:
    """Cut media using caption subsequence or ASR phonetic realign."""
    mode_l = str(mode or "subsequence").strip().lower()
    if mode_l == "subsequence":
        if not isinstance(captions, list):
            raise TranscriptCutError("subsequence mode requires captions list")
        words = extract_words_from_captions(captions)
        honesty = "subsequence deletion cut; not Descript-grade phonetic realign"
    elif mode_l == "asr_realign":
        words = asr_words_from_media(src, model_size=asr_model, language=asr_language)
        honesty = "ASR phonetic realign via faster-whisper word timestamps (lab-grade)"
    else:
        raise TranscriptCutError("mode must be subsequence|asr_realign")
    intervals = plan_keep_intervals(words, edited_text)
    res = cut_media(src, dest, intervals, kind=kind)
    res["mode"] = mode_l
    res["honesty"] = honesty
    return res


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Transcript cut: subsequence or ASR realign (lab-grade, not Descript polish claim)"
    )
    parser.add_argument("--mode", choices=("subsequence", "asr_realign"), default="subsequence")
    parser.add_argument("--src", required=True, help="Source media path")
    parser.add_argument("--dest", required=True, help="Output media path")
    parser.add_argument("--edited-text", required=True, help="Keep-order edited transcript")
    parser.add_argument("--kind", choices=("audio", "video"), default="audio")
    parser.add_argument("--captions", type=Path, help="Captions JSON (required for subsequence)")
    parser.add_argument("--asr-model", default="base")
    parser.add_argument("--asr-language", default=None)
    parser.add_argument("--dry-run", action="store_true", help="Plan keep intervals only; no ffmpeg write")
    args = parser.parse_args(argv)

    captions = None
    if args.mode == "subsequence":
        if not args.captions or not args.captions.is_file():
            print("subsequence mode requires --captions JSON file", file=sys.stderr)
            return 2
        captions = json.loads(args.captions.read_text(encoding="utf-8"))
        if isinstance(captions, dict) and "captions" in captions:
            captions = captions["captions"]

    if args.dry_run:
        if args.mode == "asr_realign":
            words = asr_words_from_media(args.src, model_size=args.asr_model, language=args.asr_language)
            honesty = "ASR phonetic realign via faster-whisper word timestamps (lab-grade)"
        else:
            words = extract_words_from_captions(captions or [])
            honesty = "subsequence deletion cut; not Descript-grade phonetic realign"
        intervals = plan_keep_intervals(words, args.edited_text)
        print(
            json.dumps(
                {
                    "ok": True,
                    "dry_run": True,
                    "mode": args.mode,
                    "honesty": honesty,
                    "keep_intervals": intervals,
                    "words": len(words),
                },
                ensure_ascii=False,
                indent=2,
            )
        )
        return 0

    try:
        res = cut_from_captions(
            captions,
            args.edited_text,
            args.src,
            args.dest,
            kind=args.kind,
            mode=args.mode,
            asr_model=args.asr_model,
            asr_language=args.asr_language,
        )
    except TranscriptCutError as exc:
        print(f"FAIL: {exc}", file=sys.stderr)
        return 1
    print(json.dumps(res, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
