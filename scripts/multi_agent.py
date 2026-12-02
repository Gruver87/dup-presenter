"""Optional Multi-Agent Consensus orchestrator for DUP Presenter.

Fan-out to N LLM providers (deepseek / openai / ollama) via idea_engine.call_llm_json,
require >=2 survivors, then judge (text) or script-arbiter (metadata image rank).

V1: text + metadata only — no vision / base64 thumbs.
Standard CLI without --multi-agent / --consensus is unchanged.
"""
from __future__ import annotations

import json
import os
import sys
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))

from idea_engine import (  # noqa: E402
    DEFAULT_OLLAMA_HOST,
    IdeaEngineError,
    call_llm_json,
)
from secret_guard import install_egress_guard  # noqa: E402

install_egress_guard()

OUT_DIR = ROOT / "out"
ALLOWED_PROVIDERS = frozenset({"deepseek", "openai", "ollama"})
MIN_SURVIVORS = 2
DEFAULT_MODELS = ("deepseek", "openai", "ollama")
DEFAULT_JUDGE = "deepseek"
SELECT_TOP = 3

ProviderFn = Callable[[str, str, str], dict[str, Any]]
JudgeFn = Callable[[str, str, str], dict[str, Any]]


class MultiAgentError(RuntimeError):
    """Fail-closed multi-agent consensus error."""


def _utc_now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def parse_models_env(raw: str | None = None) -> list[str]:
    text = (raw if raw is not None else os.environ.get("MULTI_AGENT_MODELS", "")).strip()
    if not text:
        return list(DEFAULT_MODELS)
    out: list[str] = []
    for part in text.split(","):
        name = part.strip().lower()
        if not name:
            continue
        if name not in ALLOWED_PROVIDERS:
            raise MultiAgentError(
                f"Unknown multi-agent model {name!r}; allowed: {sorted(ALLOWED_PROVIDERS)}"
            )
        if name not in out:
            out.append(name)
    if not out:
        raise MultiAgentError("MULTI_AGENT_MODELS resolved to an empty list")
    return out


def parse_judge_env(raw: str | None = None) -> str:
    name = (raw if raw is not None else os.environ.get("MULTI_AGENT_JUDGE", "")).strip().lower()
    if not name:
        return DEFAULT_JUDGE
    if name not in ALLOWED_PROVIDERS:
        raise MultiAgentError(
            f"Unknown MULTI_AGENT_JUDGE {name!r}; allowed: {sorted(ALLOWED_PROVIDERS)}"
        )
    return name


def append_multi_agent_log(slug: str, event: dict[str, Any]) -> Path:
    """Append one JSONL event to out/<slug>_multi_agent.jsonl (no secrets)."""
    clean = str(slug or "").strip() or "multi-agent"
    if not all(ch.isalnum() or ch in "-_" for ch in clean):
        raise MultiAgentError(f"invalid slug for multi-agent log: {slug!r}")
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    path = OUT_DIR / f"{clean}_multi_agent.jsonl"
    payload = {"timestamp": _utc_now(), **event}
    # Never persist obvious secret-looking fields.
    for banned in ("api_key", "authorization", "password", "token"):
        payload.pop(banned, None)
    with path.open("a", encoding="utf-8") as fh:
        fh.write(json.dumps(payload, ensure_ascii=False) + "\n")
    return path


def _default_provider_call(
    provider: str,
    system_prompt: str,
    user_prompt: str,
    *,
    model: str = "",
    host: str = DEFAULT_OLLAMA_HOST,
) -> dict[str, Any]:
    try:
        return call_llm_json(provider, system_prompt, user_prompt, model=model, host=host)
    except IdeaEngineError as exc:
        raise MultiAgentError(f"{provider}: {exc}") from exc


def _run_providers(
    providers: list[str],
    system_prompt: str,
    user_prompt: str,
    *,
    provider_fn: ProviderFn | None,
    model: str,
    host: str,
    action: str,
    slug: str,
) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    if len(providers) < MIN_SURVIVORS:
        raise MultiAgentError(
            f"need at least {MIN_SURVIVORS} providers for consensus, got {providers!r}"
        )

    def _one(name: str) -> dict[str, Any]:
        if provider_fn is not None:
            return provider_fn(name, system_prompt, user_prompt)
        return _default_provider_call(name, system_prompt, user_prompt, model=model, host=host)

    survivors: list[dict[str, Any]] = []
    failures: list[dict[str, Any]] = []
    with ThreadPoolExecutor(max_workers=max(1, len(providers))) as pool:
        futs = {pool.submit(_one, name): name for name in providers}
        for fut in as_completed(futs):
            name = futs[fut]
            try:
                result = fut.result()
                if not isinstance(result, dict):
                    raise MultiAgentError(f"{name} returned non-object JSON")
                survivors.append({"model": name, "result": result})
                append_multi_agent_log(
                    slug,
                    {"model": name, "action": action, "ok": True, "result_keys": sorted(result.keys())},
                )
            except Exception as exc:  # noqa: BLE001 — isolate one provider failure
                failures.append({"model": name, "error": f"{type(exc).__name__}: {exc}"})
                append_multi_agent_log(
                    slug,
                    {
                        "model": name,
                        "action": action,
                        "ok": False,
                        "error": f"{type(exc).__name__}: {exc}",
                    },
                )

    if len(survivors) < MIN_SURVIVORS:
        detail = "; ".join(f"{f['model']}: {f['error']}" for f in failures) or "no detail"
        if not survivors:
            raise MultiAgentError(f"all multi-agent models failed: {detail}")
        raise MultiAgentError(
            f"insufficient survivors for consensus (need >={MIN_SURVIVORS}, got {len(survivors)}): {detail}"
        )
    # Stable order follows the requested provider list (not completion race).
    order = {name: i for i, name in enumerate(providers)}
    survivors.sort(key=lambda s: order.get(s["model"], 10_000))
    return survivors, failures


def consensus_generate(
    system_prompt: str,
    user_prompt: str,
    *,
    models: list[str] | None = None,
    judge_model: str | None = None,
    slug: str = "multi-agent",
    model: str = "",
    host: str = DEFAULT_OLLAMA_HOST,
    provider_fn: ProviderFn | None = None,
    judge_fn: JudgeFn | None = None,
) -> dict[str, Any]:
    """Fan-out generate → judge picks best_index. Fail-closed if survivors < 2."""
    providers = list(models) if models is not None else parse_models_env()
    for p in providers:
        if p not in ALLOWED_PROVIDERS:
            raise MultiAgentError(f"unknown provider {p!r}")
    judge = (judge_model if judge_model is not None else parse_judge_env()).strip().lower()
    if judge not in ALLOWED_PROVIDERS:
        raise MultiAgentError(f"unknown judge {judge!r}")

    survivors, failures = _run_providers(
        providers,
        system_prompt,
        user_prompt,
        provider_fn=provider_fn,
        model=model,
        host=host,
        action="generate",
        slug=slug,
    )

    proposals = [{"index": i, "model": s["model"], "payload": s["result"]} for i, s in enumerate(survivors)]
    judge_system = (
        "You are the consensus judge for DUP Presenter. "
        "Given N JSON proposals from different models, pick the single best. "
        'Return ONLY JSON: {"best_index": int, "reason": str}.'
    )
    judge_user = (
        f"Proposals ({len(proposals)}):\n"
        + json.dumps(
            [{"index": p["index"], "model": p["model"], "payload": p["payload"]} for p in proposals],
            ensure_ascii=False,
        )
    )

    def _judge_call() -> dict[str, Any]:
        if judge_fn is not None:
            return judge_fn(judge, judge_system, judge_user)
        return _default_provider_call(judge, judge_system, judge_user, model=model, host=host)

    try:
        verdict = _judge_call()
    except Exception as exc:
        append_multi_agent_log(
            slug,
            {"model": judge, "action": "judge", "ok": False, "error": f"{type(exc).__name__}: {exc}"},
        )
        raise MultiAgentError(f"judge {judge} failed: {exc}") from exc

    best_raw = verdict.get("best_index")
    reason = str(verdict.get("reason") or "").strip()
    if not isinstance(best_raw, int) or isinstance(best_raw, bool):
        raise MultiAgentError(f"judge must return int best_index, got {best_raw!r}")
    if best_raw < 0 or best_raw >= len(proposals):
        raise MultiAgentError(f"judge best_index out of range: {best_raw}")

    append_multi_agent_log(
        slug,
        {
            "model": judge,
            "action": "judge",
            "ok": True,
            "best_index": best_raw,
            "reason": reason[:500],
            "survivor_models": [p["model"] for p in proposals],
        },
    )

    chosen = proposals[best_raw]
    return {
        "ok": True,
        "selected": chosen["payload"],
        "best_index": best_raw,
        "best_model": chosen["model"],
        "reason": reason or "ok",
        "judge_model": judge,
        "proposals": proposals,
        "failures": failures,
        "survivor_count": len(survivors),
    }


def _normalize_top3(raw: Any, n_cand: int, *, model: str) -> list[int]:
    if not isinstance(raw, list) or len(raw) < 1:
        raise MultiAgentError(f"{model}: top_3 must be a non-empty list")
    idxs: list[int] = []
    for item in raw[:SELECT_TOP]:
        if not isinstance(item, int) or isinstance(item, bool):
            raise MultiAgentError(f"{model}: top_3 indices must be int, got {item!r}")
        if item < 0 or item >= n_cand:
            raise MultiAgentError(f"{model}: top_3 index out of range: {item}")
        if item not in idxs:
            idxs.append(item)
    if len(idxs) < 1:
        raise MultiAgentError(f"{model}: top_3 empty after dedupe")
    return idxs


def aggregate_image_votes(
    ballots: list[dict[str, Any]],
    *,
    n_candidates: int,
    top_n: int = SELECT_TOP,
) -> dict[str, Any]:
    """Script arbiter: intersection of top_3, else average rank-score fill to top_n."""
    if len(ballots) < MIN_SURVIVORS:
        raise MultiAgentError(f"aggregate needs >={MIN_SURVIVORS} ballots, got {len(ballots)}")
    sets = [set(b["top_3"]) for b in ballots]
    inter = set.intersection(*sets) if sets else set()

    # Rank scores: position 0 → top_n points, etc.
    scores: dict[int, float] = {i: 0.0 for i in range(n_candidates)}
    for b in ballots:
        for rank, idx in enumerate(b["top_3"]):
            scores[idx] = scores.get(idx, 0.0) + float(top_n - rank)
        # Optional explicit scores from model
        raw_scores = b.get("scores")
        if isinstance(raw_scores, dict):
            for k, v in raw_scores.items():
                try:
                    ik = int(k)
                    fv = float(v)
                except (TypeError, ValueError):
                    continue
                if 0 <= ik < n_candidates:
                    scores[ik] = scores.get(ik, 0.0) + fv

    ordered_by_score = sorted(scores.keys(), key=lambda i: (-scores[i], i))
    if inter:
        selected = sorted(inter, key=lambda i: (-scores.get(i, 0.0), i))
        method = "intersection"
    else:
        selected = [i for i in ordered_by_score if scores[i] > 0][:top_n]
        method = "avg_score"

    if len(selected) < min(top_n, n_candidates):
        for i in ordered_by_score:
            if i not in selected:
                selected.append(i)
            if len(selected) >= top_n:
                break

    if len(selected) < 1:
        raise MultiAgentError("image consensus produced empty selection")
    return {
        "selected": selected[:top_n],
        "method": method,
        "intersection": sorted(inter),
        "scores": {str(k): v for k, v in scores.items() if v},
        "ballots": [{"model": b["model"], "top_3": b["top_3"]} for b in ballots],
    }


def consensus_select_from_metadata(
    prompt: str,
    candidates: list[dict[str, Any]],
    *,
    models: list[str] | None = None,
    slug: str = "multi-agent",
    top_n: int = SELECT_TOP,
    model: str = "",
    host: str = DEFAULT_OLLAMA_HOST,
    provider_fn: ProviderFn | None = None,
) -> dict[str, Any]:
    """Multi-model metadata rank → intersection / avg-score top_n. No vision in v1."""
    if not candidates:
        raise MultiAgentError("consensus_select_from_metadata: empty candidates")
    providers = list(models) if models is not None else parse_models_env()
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
        "You rank real-world photo/video assets for a cinema slide using METADATA only "
        "(no images attached). Prefer photorealistic, high-resolution, on-topic items. "
        f'Return ONLY JSON: {{"top_3": [int,...], "scores": {{"0": number, ...}}}}. '
        f"top_3 must list up to {n} distinct catalog indices, best first."
    )
    user = f"Query: {prompt}\nCatalog:\n{json.dumps(catalog, ensure_ascii=False)}"

    survivors, failures = _run_providers(
        providers,
        system,
        user,
        provider_fn=provider_fn,
        model=model,
        host=host,
        action="rank_images",
        slug=slug,
    )

    ballots: list[dict[str, Any]] = []
    for s in survivors:
        name = s["model"]
        top = _normalize_top3(s["result"].get("top_3") or s["result"].get("selected"), len(candidates), model=name)
        ballots.append({"model": name, "top_3": top, "scores": s["result"].get("scores")})

    agg = aggregate_image_votes(ballots, n_candidates=len(candidates), top_n=n)
    append_multi_agent_log(
        slug,
        {
            "model": "arbiter",
            "action": "image_consensus",
            "ok": True,
            "method": agg["method"],
            "selected": agg["selected"],
            "intersection": agg["intersection"],
            "ballots": agg["ballots"],
            "failures": failures,
        },
    )
    return {
        "ok": True,
        "selected": agg["selected"],
        "method": agg["method"],
        "intersection": agg["intersection"],
        "scores": agg["scores"],
        "ballots": agg["ballots"],
        "failures": failures,
        "survivor_count": len(survivors),
    }
