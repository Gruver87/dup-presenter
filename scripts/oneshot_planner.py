"""Free-form Cinema Oneshot beat planner (template vs planned).

``plan_source``:
- ``template`` — fixed alpine cabin/meteor/tsunami (legacy default; topic appended to location).
- ``script`` — operator-supplied JSON beats (fail-closed schema).
- ``llm`` — optional cloud/local LLM JSON plan (fails closed without keys / under offline_only).

Honesty: report always labels ``plan_source`` and never claims free-form when template was used.
"""

from __future__ import annotations

import json
import re
from dataclasses import asdict
from typing import Any

# Late import shape kept identical to cinema_oneshot.OneshotBeat
ALLOWED_DURATIONS = frozenset({5, 10})
MIN_TOTAL = 10
MAX_TOTAL = 40


class OneshotPlannerError(ValueError):
    """Planner refused invalid or dishonest plan input."""


_BEAT_ID_RE = re.compile(r"^[a-z][a-z0-9_]{0,31}$")


def _validate_beat_dicts(raw: list[dict[str, Any]], *, total_sec: int) -> list[dict[str, Any]]:
    if not raw:
        raise OneshotPlannerError("plan requires at least one beat")
    out: list[dict[str, Any]] = []
    summed = 0
    for i, b in enumerate(raw):
        if not isinstance(b, dict):
            raise OneshotPlannerError(f"beat[{i}] must be an object")
        bid = str(b.get("id") or f"b{i + 1}").strip().lower()
        if not _BEAT_ID_RE.match(bid):
            raise OneshotPlannerError(f"beat id {bid!r} must match {_BEAT_ID_RE.pattern}")
        try:
            dur = int(b.get("duration_sec") or 0)
        except (TypeError, ValueError) as exc:
            raise OneshotPlannerError(f"beat {bid}: duration_sec must be int") from exc
        if dur not in ALLOWED_DURATIONS and not (len(raw) == 1 and MIN_TOTAL <= dur <= MAX_TOTAL and dur % 5 == 0):
            raise OneshotPlannerError(
                f"beat {bid}: duration_sec must be 5|10 (stitched) or single long_take 10..40 multiple of 5"
            )
        start = str(b.get("start_prompt") or "").strip()
        end = str(b.get("end_prompt") or "").strip()
        motion = str(b.get("motion_prompt") or "").strip()
        mid = str(b.get("mid_prompt") or "").strip() or None
        if len(start) < 12 or len(end) < 12 or len(motion) < 12:
            raise OneshotPlannerError(f"beat {bid}: start/end/motion prompts must be ≥12 chars")
        summed += dur
        out.append(
            {
                "id": bid,
                "duration_sec": dur,
                "start_prompt": start,
                "mid_prompt": mid,
                "end_prompt": end,
                "motion_prompt": motion,
            }
        )
    if summed != int(total_sec):
        raise OneshotPlannerError(f"beat durations sum to {summed}s but total_sec={total_sec}")
    return out


def plan_from_script(
    script: list[dict[str, Any]] | str,
    *,
    total_sec: int,
) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    """Parse operator script JSON into beat dicts + honesty meta."""
    if isinstance(script, str):
        try:
            parsed = json.loads(script)
        except json.JSONDecodeError as exc:
            raise OneshotPlannerError(f"script JSON invalid: {exc}") from exc
        if isinstance(parsed, dict) and "beats" in parsed:
            raw = parsed["beats"]
        elif isinstance(parsed, list):
            raw = parsed
        else:
            raise OneshotPlannerError("script JSON must be a beat list or {beats:[...]}")
    else:
        raw = list(script)
    if not isinstance(raw, list):
        raise OneshotPlannerError("script beats must be a list")
    beats = _validate_beat_dicts([b for b in raw if isinstance(b, dict)], total_sec=total_sec)
    meta = {
        "plan_source": "script",
        "plan_label": "planned",
        "honesty": "Operator-supplied beat script; not the fixed disaster template.",
    }
    return beats, meta


def plan_from_llm(
    topic: str,
    *,
    total_sec: int,
    mode: str = "stitched",
    offline_only: bool = False,
) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    """Ask configured cloud/local LLM for a beat JSON plan. Fail-closed."""
    if offline_only:
        raise OneshotPlannerError("plan_source=llm refused under offline_only")
    clean = " ".join(str(topic or "").split()).strip()
    if len(clean) < 8:
        raise OneshotPlannerError("topic must be at least 8 characters for llm plan")

    from idea_engine import IdeaEngineError, call_llm_json

    use_mode = str(mode or "stitched").strip().lower()
    system = (
        "You are a cinema previs planner for DUP Presenter. "
        "Return ONLY JSON: {\"beats\":[{\"id\",\"duration_sec\",\"start_prompt\",\"mid_prompt\","
        "\"end_prompt\",\"motion_prompt\"}]}. "
        "Photoreal live-action prompts, no text/logos/people unless topic requires. "
        f"Sum of duration_sec MUST equal {int(total_sec)}. "
        f"Mode={use_mode}: stitched uses 5 or 10s beats; long_take uses exactly one beat."
    )
    user = f"Topic: {clean}\nTotal seconds: {int(total_sec)}\nMode: {use_mode}"
    try:
        # Prefer cloud keys when present; else local ollama — fail-closed inside call_llm_json.
        import os

        if os.environ.get("DEEPSEEK_API_KEY") or os.environ.get("DUP_LLM_API_KEY") or os.environ.get("OPENAI_API_KEY"):
            provider = "cloud"
        else:
            provider = "ollama"
        data = call_llm_json(provider, system, user)
    except IdeaEngineError as exc:
        raise OneshotPlannerError(f"llm plan failed: {exc}") from exc
    except Exception as exc:  # noqa: BLE001
        raise OneshotPlannerError(f"llm plan unavailable: {type(exc).__name__}: {exc}") from exc

    if not isinstance(data, dict):
        raise OneshotPlannerError("llm plan did not return a JSON object")
    beats = _validate_beat_dicts(list(data.get("beats") or []), total_sec=total_sec)
    meta = {
        "plan_source": "llm",
        "plan_label": "planned",
        "honesty": "LLM-planned beats; verify prompts before hero spend.",
    }
    return beats, meta


def resolve_plan(
    topic: str,
    *,
    total_sec: int,
    mode: str = "stitched",
    provider: str = "auto",
    plan_source: str = "template",
    script: list[dict[str, Any]] | str | None = None,
    offline_only: bool = False,
) -> tuple[list[Any], dict[str, Any]]:
    """Return (OneshotBeat list, plan_meta). Template path delegates to cinema_oneshot.plan_beats."""
    src = str(plan_source or "template").strip().lower()
    if src == "template":
        from cinema_oneshot import OneshotBeat, plan_beats

        beats = plan_beats(topic, total_sec, mode=mode, provider=provider)
        meta = {
            "plan_source": "template",
            "plan_label": "template",
            "honesty": (
                "Fixed alpine-cabin/meteor/tsunami template; topic is appended to location text only."
            ),
            "beats": [asdict(b) for b in beats],
        }
        return beats, meta

    if src == "script":
        if script is None:
            raise OneshotPlannerError("plan_source=script requires script beats JSON")
        from cinema_oneshot import OneshotBeat

        raw, meta = plan_from_script(script, total_sec=total_sec)
        beats = [OneshotBeat(**b) for b in raw]
        meta["beats"] = raw
        return beats, meta

    if src == "llm":
        from cinema_oneshot import OneshotBeat

        raw, meta = plan_from_llm(topic, total_sec=total_sec, mode=mode, offline_only=offline_only)
        beats = [OneshotBeat(**b) for b in raw]
        meta["beats"] = raw
        return beats, meta

    raise OneshotPlannerError(f"plan_source must be template|script|llm, got {plan_source!r}")
