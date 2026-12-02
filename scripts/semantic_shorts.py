"""Semantic short-window finder (transcript + energy hybrid, fail-closed).

Energy-only viral windows live in ``reframe_viral.find_viral_windows``.
This module scores candidate windows with optional caption/transcript keyword
density so Shorts pick denser claim/CTA regions — still a **proxy**, not LLM understanding.
"""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

from reframe_viral import (
    CLIP_MAX_SEC,
    CLIP_MIN_SEC,
    ReframeError,
    best_windows,
    decode_mono_pcm,
    rms_envelope,
    _require_landscape_16x9,
)
from visual_qa_frames import VisualQAError, probe_video_meta

ROOT = Path(__file__).resolve().parent.parent
_WORD_RE = re.compile(r"[a-zA-Zа-яА-ЯёЁ0-9]{3,}")

# Lightweight CTA / claim cues (EN+RU). Not a taxonomy — boost only.
DEFAULT_KEYWORDS = frozenset(
    {
        "because",
        "result",
        "proof",
        "ship",
        "launch",
        "demo",
        "feature",
        "save",
        "faster",
        "ready",
        "try",
        "now",
        "сегодня",
        "потому",
        "результат",
        "доказа",
        "запуск",
        "демо",
        "быстрее",
        "готово",
        "попробуй",
    }
)


class SemanticShortsError(ReframeError):
    """Semantic short selection refused."""


def _load_caption_words(captions_path: Path | None, captions: list[dict[str, Any]] | None) -> list[dict[str, Any]]:
    data = captions
    if data is None and captions_path is not None:
        if not captions_path.is_file():
            raise SemanticShortsError(f"captions not found: {captions_path}")
        raw = json.loads(captions_path.read_text(encoding="utf-8"))
        if isinstance(raw, dict) and isinstance(raw.get("captions"), list):
            data = raw["captions"]
        elif isinstance(raw, list):
            data = raw
        else:
            raise SemanticShortsError("captions JSON must be a list or {captions:[...]}")
    if not data:
        raise SemanticShortsError("semantic mode requires captions/transcript; energy-only → reframe_viral")
    words: list[dict[str, Any]] = []
    for cue in data:
        if not isinstance(cue, dict):
            continue
        ws = cue.get("words")
        if isinstance(ws, list) and ws:
            for w in ws:
                if not isinstance(w, dict):
                    continue
                tok = str(w.get("w") or w.get("word") or "").strip()
                if not tok:
                    continue
                try:
                    s = float(w.get("start", w.get("start_sec", cue.get("start_sec", 0))))
                    e = float(w.get("end", w.get("end_sec", cue.get("end_sec", s))))
                except (TypeError, ValueError) as exc:
                    raise SemanticShortsError(f"bad word timing: {exc}") from exc
                words.append({"w": tok.lower(), "start": s, "end": e})
        else:
            try:
                s = float(cue["start_sec"])
                e = float(cue["end_sec"])
            except (KeyError, TypeError, ValueError) as exc:
                raise SemanticShortsError(f"cue missing timings: {exc}") from exc
            for tok in _WORD_RE.findall(str(cue.get("text") or "").lower()):
                words.append({"w": tok, "start": s, "end": e})
    if not words:
        raise SemanticShortsError("no words extracted from captions")
    return words


def _keyword_density(words: list[dict[str, Any]], start: float, end: float, keywords: frozenset[str]) -> float:
    in_win = [w for w in words if w["end"] > start and w["start"] < end]
    if not in_win:
        return 0.0
    hits = 0
    for w in in_win:
        tok = w["w"]
        if tok in keywords or any(k in tok for k in keywords if len(k) >= 4):
            hits += 1
    return hits / max(1, len(in_win))


def find_semantic_windows(
    src: Path | str,
    *,
    captions_path: Path | str | None = None,
    captions: list[dict[str, Any]] | None = None,
    clip_sec: float = 45.0,
    top_n: int = 3,
    keywords: frozenset[str] | None = None,
    energy_weight: float = 0.55,
    keyword_weight: float = 0.45,
) -> dict[str, Any]:
    """Hybrid energy + keyword-density windows. Refuses without captions."""
    if not (CLIP_MIN_SEC <= clip_sec <= CLIP_MAX_SEC):
        raise SemanticShortsError(f"clip length must be in [{CLIP_MIN_SEC}, {CLIP_MAX_SEC}]")
    if not (0.0 < energy_weight < 1.0) or not (0.0 < keyword_weight < 1.0):
        raise SemanticShortsError("weights must be in (0,1)")
    if abs(energy_weight + keyword_weight - 1.0) > 0.02:
        raise SemanticShortsError("energy_weight + keyword_weight must ≈ 1.0")
    p = Path(src)
    if not p.is_file():
        raise SemanticShortsError(f"source not found: {p}")
    try:
        meta = probe_video_meta(p)
    except VisualQAError as exc:
        raise SemanticShortsError(str(exc)) from exc
    _require_landscape_16x9(meta)
    words = _load_caption_words(Path(captions_path) if captions_path else None, captions)
    kw = keywords or DEFAULT_KEYWORDS
    env = rms_envelope(decode_mono_pcm(p))
    # Over-generate energy candidates then re-rank with keywords
    cand_n = max(top_n * 4, 8)
    energy_wins = best_windows(env, clip_sec=clip_sec, top_n=cand_n)
    e_max = max(float(w["energy"]) for w in energy_wins) or 1.0
    scored: list[dict[str, Any]] = []
    for w in energy_wins:
        dens = _keyword_density(words, float(w["start"]), float(w["end"]), kw)
        e_norm = float(w["energy"]) / e_max
        score = energy_weight * e_norm + keyword_weight * dens
        scored.append(
            {
                **w,
                "keyword_density": round(dens, 4),
                "score": round(score, 5),
            }
        )
    scored.sort(key=lambda x: (-float(x["score"]), float(x["start"])))
    # Non-overlap filter already applied in best_windows for energy set; keep top_n by hybrid score
    picked: list[dict[str, Any]] = []
    for item in scored:
        if any(not (item["end"] <= p["start"] or item["start"] >= p["end"]) for p in picked):
            continue
        picked.append(item)
        if len(picked) >= top_n:
            break
    if not picked:
        raise SemanticShortsError("no semantic window could be selected")
    return {
        "ok": True,
        "source": str(p),
        "duration": meta["duration"],
        "width": meta["width"],
        "height": meta["height"],
        "method": "rms_energy_plus_keyword_density",
        "energy_weight": energy_weight,
        "keyword_weight": keyword_weight,
        "honesty": "hybrid proxy; not LLM semantic understanding",
        "windows": picked,
    }
