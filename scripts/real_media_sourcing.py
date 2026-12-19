"""Smart Real-Media sourcing (optional --real-media) — orchestrator, fail-closed.

Does NOT reimplement HTTP/licence/probe: reuses stock_media + archive_sources + visual_sourcing.
V1 LLM selection ranks **metadata** (DeepSeek JSON), not vision/base64 thumbs.

Usage:
  python scripts/real_media_sourcing.py --deck decks/foo.json --source all --count 24
  # or called from build_deck --real-media
"""
from __future__ import annotations

import argparse
import copy
import hashlib
import json
import os
import re
import sys
import urllib.error
import urllib.request
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))

from archive_sources import (  # noqa: E402
    ArchiveSourceError,
    search_nasa,
    search_openverse,
    search_wikimedia,
)
from secret_guard import EgressApprovalRequired, install_egress_guard  # noqa: E402
from stock_media import StockMediaError, search_stock_items, validate_query  # noqa: E402
from visual_sourcing import (  # noqa: E402
    PUBLIC_VISUAL_DIR,
    VisualSourcingError,
    _dims_ok,
    fetch_candidate,
    write_attribution,
)

install_egress_guard()

CACHE_DIR = ROOT / "work" / "real_media_cache"
OUT_DIR = ROOT / "out"
ELIGIBLE_TYPES = frozenset({"cinema_clip", "broll_cinematic"})
STOCK_SOURCES = frozenset({"pexels", "pixabay"})
ARCHIVE_SOURCES = frozenset({"wikimedia", "openverse", "nasa"})
ALL_SOURCES = frozenset({"pexels", "pixabay", "wikimedia", "openverse", "nasa", "all"})
STOCK_LICENSES = frozenset({"Pexels License", "Pixabay License"})
DEFAULT_COUNT = 24
MAX_COUNT = 24
SELECT_TOP = 3
LLM_TIMEOUT_SEC = 90

LlmFn = Callable[[str, str], dict[str, Any]]


class RealMediaError(RuntimeError):
    """Fail-closed real-media sourcing error."""


def _utc_now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def _cache_key(prompt: str, source: str, kind: str, aspect: str) -> str:
    raw = f"{prompt.strip().lower()}|{source}|{kind}|{aspect}"
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


def _load_cache(key: str) -> dict[str, Any] | None:
    path = CACHE_DIR / f"{key}.json"
    if not path.is_file():
        return None
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return None
    return data if isinstance(data, dict) else None


def _save_cache(key: str, payload: dict[str, Any]) -> None:
    CACHE_DIR.mkdir(parents=True, exist_ok=True)
    path = CACHE_DIR / f"{key}.json"
    path.write_text(json.dumps(payload, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


def resolve_sources(source: str) -> list[str]:
    src = (source or "all").strip().lower()
    if src not in ALL_SOURCES:
        raise RealMediaError(f"source must be one of {sorted(ALL_SOURCES)}, got {source!r}")
    if src == "all":
        return ["pexels", "pixabay", "wikimedia", "openverse", "nasa"]
    return [src]


def _normalize_stock(item: dict[str, Any]) -> dict[str, Any]:
    return {
        "source": item.get("source") or "",
        "source_id": str(item.get("source_id") or ""),
        "kind": item.get("kind") or "image",
        "title": str(item.get("title") or "")[:300],
        "description": "",
        "keywords": [],
        "creator": str(item.get("creator") or "Unknown")[:200],
        "license": item.get("license") or "",
        "license_url": "",
        "page_url": item.get("source_url") or item.get("page_url") or "",
        "asset_url": item.get("asset_url") or "",
        "thumb_url": item.get("thumb_url") or "",
        "width": int(item.get("width") or 0) or None,
        "height": int(item.get("height") or 0) or None,
        "duration_sec": None,
    }


def search_candidates(
    prompt: str,
    *,
    source: str = "all",
    kind: str = "any",
    count: int = DEFAULT_COUNT,
    aspect: str = "16:9",
) -> list[dict[str, Any]]:
    """Search stock + archives; return metadata candidates (no full download yet)."""
    q = validate_query(prompt)
    lim = max(1, min(MAX_COUNT, int(count)))
    want = "video" if kind == "video" else ("image" if kind == "image" else "any")
    sources = resolve_sources(source)
    per = max(3, lim // max(1, len(sources)))
    pool: list[dict[str, Any]] = []
    errors: list[str] = []

    for src in sources:
        try:
            if src in STOCK_SOURCES:
                k = "video" if want == "video" else "image"
                if want == "any":
                    # Prefer video for cinema; also pull images.
                    for sub_k in ("video", "image"):
                        items = search_stock_items(src, q, kind=sub_k, limit=max(2, per // 2))
                        pool.extend(_normalize_stock(i) for i in items)
                else:
                    items = search_stock_items(src, q, kind=k, limit=per)
                    pool.extend(_normalize_stock(i) for i in items)
            elif src == "wikimedia":
                search_kind = "video" if want == "video" else "image"
                if want == "any":
                    pool.extend(search_wikimedia(q, "image", per))
                    pool.extend(search_wikimedia(q, "video", max(2, per // 2)))
                else:
                    pool.extend(search_wikimedia(q, search_kind, per))
            elif src == "openverse":
                # Openverse is image-oriented in this codebase.
                if want != "video":
                    pool.extend(search_openverse(q, "image", per))
            elif src == "nasa":
                if want == "any":
                    pool.extend(search_nasa(q, "image", per))
                    pool.extend(search_nasa(q, "video", max(2, per // 2)))
                else:
                    pool.extend(search_nasa(q, want, per))
        except (StockMediaError, ArchiveSourceError, EgressApprovalRequired) as exc:
            errors.append(f"{src}: {exc}")

    filtered = [c for c in pool if _passes_visual_contract(c, want_kind=want, aspect=aspect)]
    # Dedupe by source+id
    seen: set[tuple[str, str]] = set()
    unique: list[dict[str, Any]] = []
    for c in filtered:
        key = (str(c.get("source")), str(c.get("source_id")))
        if key in seen or not key[0] or not key[1]:
            continue
        seen.add(key)
        unique.append(c)

    if not unique:
        detail = "; ".join(errors[:6]) if errors else "no candidates passed VISUAL_CONTRACT filters"
        raise RealMediaError(f"real-media search empty for {q!r}: {detail}")
    return unique[:lim]


def _passes_visual_contract(cand: dict[str, Any], *, want_kind: str, aspect: str) -> bool:
    kind = cand.get("kind")
    if kind not in ("image", "video"):
        return False
    if want_kind != "any" and kind != want_kind:
        return False
    src = cand.get("source")
    lic = cand.get("license")
    if src in STOCK_SOURCES:
        if lic not in STOCK_LICENSES:
            return False
    else:
        # archive_sources already licence-gates; still refuse missing licence
        if not lic:
            return False
    if not cand.get("asset_url"):
        return False
    reason = _dims_ok(
        kind,
        cand.get("width"),
        cand.get("height"),
        target_aspect=aspect,
        cinema_profile=True,
    )
    # Unknown dims: allow through; probe after download will fail-closed.
    if reason is not None:
        return False
    return True


def _default_llm_call(system_prompt: str, user_prompt: str) -> dict[str, Any]:
    from idea_engine import IdeaEngineError, _extract_json_object

    api_key = (
        os.environ.get("DEEPSEEK_API_KEY")
        or os.environ.get("DUP_LLM_API_KEY")
        or os.environ.get("OPENAI_API_KEY")
        or ""
    ).strip()
    if not api_key:
        raise RealMediaError(
            "real-media LLM ranking requires DEEPSEEK_API_KEY (or DUP_LLM_API_KEY / OPENAI_API_KEY)"
        )
    is_openai = bool(os.environ.get("OPENAI_API_KEY") and not (
        os.environ.get("DEEPSEEK_API_KEY") or os.environ.get("DUP_LLM_API_KEY")
    ))
    base = (
        os.environ.get("DUP_LLM_BASE_URL")
        or os.environ.get("DEEPSEEK_BASE_URL")
        or ("https://api.openai.com/v1" if is_openai else "https://api.deepseek.com/v1")
    ).rstrip("/")
    model = (
        os.environ.get("DUP_LLM_MODEL")
        or os.environ.get("DEEPSEEK_MODEL")
        or ("gpt-4o-mini" if is_openai else "deepseek-chat")
    )
    payload = {
        "model": model,
        "max_tokens": 1024,
        "response_format": {"type": "json_object"},
        "messages": [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": user_prompt},
        ],
    }
    req = urllib.request.Request(
        f"{base}/chat/completions",
        data=json.dumps(payload).encode("utf-8"),
        headers={
            "Content-Type": "application/json",
            "Authorization": f"Bearer {api_key}",
        },
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=LLM_TIMEOUT_SEC) as resp:
            data = json.loads(resp.read().decode("utf-8"))
    except EgressApprovalRequired:
        raise
    except (urllib.error.URLError, urllib.error.HTTPError, TimeoutError, json.JSONDecodeError) as exc:
        raise RealMediaError(f"real-media LLM request failed: {type(exc).__name__}: {exc}") from exc
    choices = data.get("choices") or []
    content = ((choices[0].get("message") or {}).get("content")) if choices else ""
    try:
        return _extract_json_object(content)
    except IdeaEngineError as exc:
        raise RealMediaError(f"real-media LLM returned invalid JSON: {exc}") from exc


def select_top_indices(
    prompt: str,
    candidates: list[dict[str, Any]],
    *,
    top_n: int = SELECT_TOP,
    llm_fn: LlmFn | None = None,
) -> tuple[list[int], str]:
    """Ask LLM to pick top_n indices from candidate metadata. Fail-closed on bad JSON."""
    if not candidates:
        raise RealMediaError("select_top_indices: empty candidates")
    n = min(top_n, len(candidates))
    catalog = []
    for i, c in enumerate(candidates):
        catalog.append(
            {
                "index": i,
                "source": c.get("source"),
                "kind": c.get("kind"),
                "title": c.get("title"),
                "creator": c.get("creator"),
                "license": c.get("license"),
                "width": c.get("width"),
                "height": c.get("height"),
                "page_url": c.get("page_url"),
            }
        )
    system = (
        "You select the best real-world photo/video assets for a cinema slide. "
        "Prefer photorealistic, high-resolution, on-topic items. "
        "Return ONLY a JSON object: {\"selected\": [int,...], \"reason\": \"...\"}. "
        f"selected must contain exactly {n} distinct indices from the catalog."
    )
    user = (
        f"Query: {prompt}\n"
        f"Pick exactly {n} indices.\n"
        f"Catalog:\n{json.dumps(catalog, ensure_ascii=False)}"
    )
    fn = llm_fn or _default_llm_call
    try:
        parsed = fn(system, user)
    except EgressApprovalRequired as exc:
        raise RealMediaError(str(exc)) from exc
    selected = parsed.get("selected")
    reason = str(parsed.get("reason") or "").strip()
    if not isinstance(selected, list) or len(selected) != n:
        raise RealMediaError(
            f"real-media LLM must return selected list of length {n}, got {selected!r}"
        )
    idxs: list[int] = []
    for raw in selected:
        if not isinstance(raw, int) or isinstance(raw, bool):
            raise RealMediaError(f"real-media LLM selected index must be int, got {raw!r}")
        if raw < 0 or raw >= len(candidates):
            raise RealMediaError(f"real-media LLM index out of range: {raw}")
        if raw in idxs:
            raise RealMediaError(f"real-media LLM returned duplicate index: {raw}")
        idxs.append(raw)
    return idxs, reason or "ok"


def fetch_selected(
    slug: str,
    slide_id: str,
    candidates: list[dict[str, Any]],
    indices: list[int],
) -> list[dict[str, Any]]:
    """Download+probe selected candidates into public/visual/<slug>/; try next on failure."""
    if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_-]{0,63}", slug):
        raise RealMediaError(f"invalid slug: {slug!r}")
    assets: list[dict[str, Any]] = []
    errors: list[str] = []
    for rank, idx in enumerate(indices):
        cand = candidates[idx]
        try:
            # Archive resolve for nasa/archive_org; stock already has asset_url.
            asset = fetch_candidate(f"{slide_id}_{rank}", slug, cand)
            assets.append(asset)
        except (VisualSourcingError, ArchiveSourceError, RealMediaError) as exc:
            errors.append(f"idx={idx} {cand.get('source')}/{cand.get('source_id')}: {exc}")
    if not assets:
        raise RealMediaError(
            f"real-media download failed for slide {slide_id}: " + "; ".join(errors[:5])
        )
    return assets


def _kind_for_slide(slide: dict[str, Any]) -> str:
    st = slide.get("type")
    if st == "broll_cinematic":
        return "image"
    # cinema_clip prefers any (video preferred by search order)
    return "any"


def _query_for_slide(slide: dict[str, Any]) -> str | None:
    q = slide.get("background_query")
    if q is None or not str(q).strip():
        return None
    return str(q).strip()


def apply_real_media_to_deck(
    deck: dict[str, Any],
    *,
    source: str = "all",
    count: int = DEFAULT_COUNT,
    llm_fn: LlmFn | None = None,
    use_cache: bool = True,
    write_deck_credits: bool = True,
    consensus: bool = False,
    consensus_models: list[str] | None = None,
) -> dict[str, Any]:
    """Mutate a copy of deck: fill cinema.src / broll.image from real media. Fail-closed."""
    out = copy.deepcopy(deck)
    slug = str(out.get("slug") or "").strip()
    if not slug:
        raise RealMediaError("deck.slug is required for real-media")
    aspect = str(out.get("aspect") or "16:9")
    slides = out.get("slides")
    if not isinstance(slides, list) or not slides:
        raise RealMediaError("deck.slides must be a non-empty list")

    plan_scenes: list[dict[str, Any]] = []
    wired: list[str] = []
    for slide in slides:
        if not isinstance(slide, dict):
            continue
        if slide.get("type") not in ELIGIBLE_TYPES:
            continue
        query = _query_for_slide(slide)
        if not query:
            # Already has media? skip. Missing both query and media → fail later at validate.
            continue
        sid = str(slide.get("id") or "")
        if not sid:
            raise RealMediaError("slide missing id for real-media")
        kind = _kind_for_slide(slide)
        # Consensus ranks differ from single-LLM cache keys.
        cache_key = _cache_key(
            query + ("|consensus" if consensus else ""), source, kind, aspect
        )
        cached = _load_cache(cache_key) if use_cache else None
        if cached and isinstance(cached.get("candidates"), list) and cached.get("selected"):
            candidates = cached["candidates"]
            indices = [int(x) for x in cached["selected"]]
            reason = str(cached.get("reason") or "cache")
        else:
            candidates = search_candidates(
                query, source=source, kind=kind, count=count, aspect=aspect
            )
            if consensus:
                from multi_agent import MultiAgentError, consensus_select_from_metadata

                try:
                    cons = consensus_select_from_metadata(
                        query,
                        candidates,
                        models=consensus_models,
                        slug=slug,
                    )
                except MultiAgentError as exc:
                    raise RealMediaError(str(exc)) from exc
                indices = [int(x) for x in cons["selected"]]
                ballot_txt = "; ".join(
                    f"{b['model']}->{b['top_3']}" for b in (cons.get("ballots") or [])
                )
                reason = (
                    f"consensus:{cons.get('method')} inter={cons.get('intersection')} "
                    f"selected={indices} | {ballot_txt}"
                )
                print(f"[real-media][consensus] slide={sid} {reason}", file=sys.stderr)
            else:
                indices, reason = select_top_indices(query, candidates, llm_fn=llm_fn)
            if use_cache:
                _save_cache(
                    cache_key,
                    {
                        "prompt": query,
                        "source": source,
                        "kind": kind,
                        "aspect": aspect,
                        "consensus": bool(consensus),
                        "candidates": candidates,
                        "selected": indices,
                        "reason": reason,
                        "updated_at": _utc_now(),
                    },
                )

        assets = fetch_selected(slug, sid, candidates, indices)
        primary = assets[0]
        if slide["type"] == "cinema_clip":
            cinema = slide.get("cinema")
            if not isinstance(cinema, dict):
                cinema = {}
                slide["cinema"] = cinema
            if cinema.get("shots") is not None:
                raise RealMediaError(
                    f"slide {sid}: cinema.shots already set; refusing real-media override"
                )
            cinema["src"] = primary["file"]
            slide.pop("background_query", None)
        else:
            if primary["kind"] != "image":
                # try next fetched asset that is image
                img = next((a for a in assets if a.get("kind") == "image"), None)
                if img is None:
                    raise RealMediaError(f"slide {sid}: broll_cinematic needs an image asset")
                primary = img
            broll = slide.get("broll")
            if not isinstance(broll, dict):
                broll = {}
                slide["broll"] = broll
            broll["image"] = primary["file"]
            slide.pop("background_query", None)

        plan_scenes.append(
            {
                "id": sid,
                "status": "fetched",
                "asset": primary,
                "alternates": assets[1:],
                "reason": reason,
            }
        )
        wired.append(sid)

    if not wired:
        raise RealMediaError(
            "real-media: no eligible slides with background_query "
            "(need cinema_clip / broll_cinematic)"
        )

    # Attribution
    fake_plan = {"slug": slug, "title": out.get("brand") or slug, "scenes": plan_scenes}
    lines = []
    for scene in plan_scenes:
        a = scene["asset"]
        lines.append(
            f"- {scene['id']} [{a['kind']}] {a.get('creator')} — \"{a.get('title')}\" — "
            f"{a.get('license')} — source: {a.get('page_url')}"
        )
    if write_deck_credits:
        credits = list(out.get("credits_lines") or [])
        for line in lines:
            if line not in credits:
                credits.append(line)
        out["credits_lines"] = credits
        OUT_DIR.mkdir(parents=True, exist_ok=True)
        (OUT_DIR / f"{slug}_visual_credits.txt").write_text(
            f"Visual credits — {slug}\n\n" + "\n".join(lines) + "\n",
            encoding="utf-8",
        )
        try:
            write_attribution(fake_plan)
        except KeyError as exc:
            print(f"[credits] licence-URL credits skipped (asset lacks {exc}); short credits file kept", file=sys.stderr)

    out.setdefault("render", {})
    if isinstance(out["render"], dict):
        out["render"]["real_media"] = True
        if consensus:
            out["render"]["real_media_consensus"] = True

    return {
        "deck": out,
        "wired": wired,
        "scenes": plan_scenes,
        "public_dir": str(PUBLIC_VISUAL_DIR / slug),
        "consensus": bool(consensus),
    }


def main(argv: list[str] | None = None) -> int:
    from build_deck import DeckValidationError, validate_deck

    ap = argparse.ArgumentParser(description="Smart Real-Media sourcing for cinema/broll slides")
    ap.add_argument("--deck", required=True, help="Path to deck JSON")
    ap.add_argument("--source", default="all", help="pexels|pixabay|wikimedia|openverse|nasa|all")
    ap.add_argument("--count", type=int, default=DEFAULT_COUNT)
    ap.add_argument("--write", action="store_true", help="Write updated deck back to --deck")
    ap.add_argument("--out", default="", help="Optional output deck path")
    ap.add_argument("--no-cache", action="store_true")
    ap.add_argument(
        "--consensus",
        action="store_true",
        help="Multi-agent metadata rank (MULTI_AGENT_MODELS); fail-closed if survivors < 2",
    )
    args = ap.parse_args(argv)
    path = Path(args.deck)
    if not path.is_absolute():
        path = ROOT / path
    if not path.is_file():
        print(f"[real-media] FAIL: deck not found: {path}", file=sys.stderr)
        return 2
    try:
        deck = json.loads(path.read_text(encoding="utf-8"))
        result = apply_real_media_to_deck(
            deck,
            source=args.source,
            count=args.count,
            use_cache=not args.no_cache,
            consensus=bool(args.consensus),
        )
        validate_deck(result["deck"], check_assets=True)
    except (
        RealMediaError,
        StockMediaError,
        VisualSourcingError,
        DeckValidationError,
        EgressApprovalRequired,
    ) as exc:
        print(f"[real-media] FAIL: {exc}", file=sys.stderr)
        return 1
    out_path = Path(args.out) if args.out else (path if args.write else None)
    if out_path is not None:
        if not out_path.is_absolute():
            out_path = ROOT / out_path
        out_path.parent.mkdir(parents=True, exist_ok=True)
        out_path.write_text(
            json.dumps(result["deck"], ensure_ascii=False, indent=2) + "\n",
            encoding="utf-8",
        )
        print(f"[real-media] wrote {out_path}")
    print(f"[real-media] wired={result['wired']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
