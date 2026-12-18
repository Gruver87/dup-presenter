"""Smart Image Studio task router — pick the best available path for a natural-language job.

Flow: Idea Engine intent → capability probe → score matrix → one execute path.
Honest ``paid_better`` when free is weaker (Fal / Grok Imagine). Never auto-calls
Cursor GenerateImage / Imagine (opt-in only). ready=false always; not PASS / soak.
"""

from __future__ import annotations

import os
import re
import urllib.request
from pathlib import Path
from typing import Any

from image_studio_ops import (
    build_any_generate_brief,
    job_to_task_kind,
    normalize_studio_job,
    resolve_studio_job,
)

ROOT = Path(__file__).resolve().parent.parent

TASK_KINDS = frozenset(
    {"local_edit", "restyle", "rebuild", "fantasy_2d", "model_3d"}
)

_FANTASY_HINT = re.compile(
    r"(?i)("
    r"fantasy|фэнтез|фэнтэз|насыщенн|epic|дракон|доспех|меч\s+и\s+маги|"
    r"richer|более\s+дета|детализац|cinematic\s+still|wow\s+art"
    r")"
)
_MODEL_3D_HINT = re.compile(
    r"(?i)("
    r"\bglb\b|\bgltf\b|\bmesh\b|3d\s*model|трёхмер|трехмер|blender|"
    r"сделай\s+модель|image.?to.?3d|tripo|объёмн"
    r")"
)
# Kept for tests / older call sites. See docs/IMAGE_STUDIO.md + image_studio_ops.
_FROM_SOURCE_HINT = re.compile(
    r"(?i)("
    r"из\s+(него|неё|этого|этой)|исходн|этого\s+изображ|эту\s+картин|"
    r"from\s+this|this\s+image|based\s+on\s+this|переделай\s+(это|её|его)|"
    r"сделай\s+из\s+(него|этого)|same\s+layout|тот\s+же\s+layout|ту\s+же\s+композ"
    r")"
)
_UI_REDESIGN_HINT = re.compile(
    r"(?i)("
    r"console|dashboard|дашборд|интерфейс|\bui\b|консол|saas|"
    r"редизайн|restyle|layout-safe|скин\b|skin\s+only|"
    r"дизайн\s+(консол|дашборд|интерфейс|ui)"
    r")"
)


class TaskRouterError(RuntimeError):
    """Fail-closed smart router error."""


def probe_capabilities(*, comfy_timeout_sec: float = 1.2) -> dict[str, Any]:
    """Inventory of local/cloud paths — presence only, not PASS."""
    comfy: dict[str, Any] = {"available": False, "reason": "probe_skipped"}
    try:
        from comfyui_adapter import probe_comfyui

        comfy = probe_comfyui(timeout_sec=comfy_timeout_sec)
    except Exception as exc:  # noqa: BLE001
        comfy = {"available": False, "reason": f"{type(exc).__name__}: {exc}"}

    blender: dict[str, Any] = {"available": False}
    try:
        from blender_stage_export import probe_blender

        blender = probe_blender()
    except Exception as exc:  # noqa: BLE001
        blender = {"available": False, "error": f"{type(exc).__name__}: {exc}"}

    tripo = bool((os.environ.get("TRIPO_API_KEY") or "").strip())
    fal = bool((os.environ.get("FAL_KEY") or "").strip())
    openai = bool((os.environ.get("OPENAI_API_KEY") or "").strip())
    poly = bool(
        (
            os.environ.get("POLLINATIONS_API_KEY")
            or os.environ.get("POLLINATIONS_KEY")
            or ""
        ).strip()
    )
    hf = bool(
        (
            os.environ.get("HF_TOKEN")
            or os.environ.get("HUGGINGFACE_HUB_TOKEN")
            or os.environ.get("HUGGINGFACE_TOKEN")
            or ""
        ).strip()
    )
    deepseek = bool(
        (os.environ.get("DUP_LLM_API_KEY") or os.environ.get("DEEPSEEK_API_KEY") or "").strip()
    )
    ollama_online = False
    ollama_models: list[str] = []
    try:
        with urllib.request.urlopen("http://127.0.0.1:11434/api/tags", timeout=1.5) as resp:
            import json

            tags = json.loads(resp.read().decode("utf-8"))
            ollama_models = [str(m.get("name") or "") for m in (tags.get("models") or [])]
            ollama_online = True
    except Exception:
        ollama_online = False

    studio3d = "tripo3d" if tripo else ("fal" if fal else None)

    return {
        "ok": True,
        "ready": False,
        "comfyui": comfy,
        "blender": blender,
        "keys": {
            "FAL_KEY": fal,
            "OPENAI_API_KEY": openai,
            "POLLINATIONS_API_KEY": poly,
            "HF_TOKEN": hf,
            "TRIPO_API_KEY": tripo,
            "DUP_LLM_OR_DEEPSEEK": deepseek,
        },
        "ollama_online": ollama_online,
        "ollama_models": ollama_models[:12],
        "studio3d_provider": studio3d,
        "imagine_opt_in_only": True,
        "honesty": "Capability probe only — not PASS / soak. Imagine never auto-runs.",
    }


def _source_is_glb(source: Path | None) -> bool:
    if source is None:
        return False
    return source.suffix.lower() in {".glb", ".gltf"}


def _is_new_scene_intent(instruction: str) -> bool:
    """True when auto job would be generate (fresh plate)."""
    return resolve_studio_job(instruction, source=None, studio_job="auto") == "generate" and bool(
        re.search(
            r"(?i)нарисуй|сгенерируй|generate|создай|открытк|постер|плакат|иллюстрац|с\s+нуля",
            instruction or "",
        )
    )


def _must_keep_source_pixels(instruction: str, source: Path | None) -> bool:
    """True when upload must be edited/restyled (not replaced by T2I)."""
    job = resolve_studio_job(instruction, source=source, studio_job="auto")
    return job in {"edit", "ui_redesign", "compose", "upscale"}


def classify_task_kind(
    instruction: str,
    *,
    source: Path | None = None,
    resolved: dict[str, Any] | None = None,
    studio_job: str | None = None,
) -> str:
    """Map studio job (+ optional refine) to a router task_kind. Job-first."""
    text = " ".join((instruction or "").split())
    if _source_is_glb(source) or _MODEL_3D_HINT.search(text):
        return "model_3d"
    job = resolve_studio_job(text, source=source, studio_job=studio_job)
    if job == "upscale":
        return "local_edit"
    kind = job_to_task_kind(job, text)
    # Legacy refine hint only when auto left us on edit and LLM said rebuild without source.
    if normalize_studio_job(studio_job) == "auto" and kind == "local_edit":
        mode = str((resolved or {}).get("mode") or "").strip().lower()
        if mode == "rebuild" and (source is None or not source.is_file()):
            return "rebuild"
    return kind


def _candidate(
    path_id: str,
    *,
    score: float,
    available: bool,
    paid: bool,
    why: str,
) -> dict[str, Any]:
    return {
        "id": path_id,
        "score": round(float(score), 2),
        "available": bool(available),
        "paid": bool(paid),
        "why": why,
    }


def plan_task(
    instruction: str,
    *,
    source: Path | None = None,
    allow_paid: bool = True,
    use_llm: bool = True,
    caps: dict[str, Any] | None = None,
    ui_preset: str | None = None,
    ui_intensity: str | None = None,
    studio_job: str | None = None,
    preferred_provider: str | None = None,
) -> dict[str, Any]:
    """Score paths and pick the best *available* one. Does not execute."""
    text = " ".join((instruction or "").split())
    if len(text) < 3:
        raise TaskRouterError("напиши задачу обычным языком")

    caps = caps if isinstance(caps, dict) else probe_capabilities()
    pref = str(preferred_provider or "").strip().lower() or None
    if pref in {"free", "local_free", "comfyui", "comfy"}:
        allow_paid = False
    job = resolve_studio_job(text, source=source, studio_job=studio_job)
    # Generate: ignore leftover uploads (Canva Magic Media / Ideogram Generate).
    effective_source = None if job == "generate" else source
    resolved: dict[str, Any] = {}
    try:
        from art_studio import refine_edit_instruction

        resolved = refine_edit_instruction(text, use_llm=use_llm)
    except Exception as exc:  # noqa: BLE001
        resolved = {
            "mode": "local_edit",
            "keep_identity": True,
            "edit_prompt": text,
            "t2i_prompt": "",
            "source": "heuristic",
            "user_instruction": text,
            "llm_note": f"{type(exc).__name__}: {exc}"[:200],
        }

    kind = classify_task_kind(
        text, source=effective_source, resolved=resolved, studio_job=job
    )
    resolved = dict(resolved)
    resolved["studio_job"] = job

    if kind != "model_3d" and (job == "generate" or kind == "rebuild"):
        use_ui_brief = bool(
            ui_preset
            and (
                job == "ui_redesign"
                or _UI_REDESIGN_HINT.search(text)
            )
        )
        if use_ui_brief:
            try:
                from art_studio import build_prompt_only_ui_brief

                brief = build_prompt_only_ui_brief(text, preset=ui_preset)
            except Exception:
                brief = build_any_generate_brief(text)
        else:
            brief = build_any_generate_brief(text)
        resolved["mode"] = "rebuild"
        resolved["keep_identity"] = False
        resolved["t2i_prompt"] = brief
        resolved["edit_prompt"] = brief
        kind = "rebuild"
        if job == "generate":
            effective_source = None

    if kind != "model_3d" and job == "ui_redesign" and (
        effective_source is None or not effective_source.is_file()
    ):
        # UI redesign without upload → generate a dashboard plate with preset brief.
        try:
            from art_studio import build_prompt_only_ui_brief

            brief = build_prompt_only_ui_brief(text, preset=ui_preset)
        except Exception:
            brief = build_any_generate_brief(text)
        resolved["mode"] = "rebuild"
        resolved["keep_identity"] = False
        resolved["t2i_prompt"] = brief
        resolved["edit_prompt"] = brief
        kind = "rebuild"

    source = effective_source
    has_src = source is not None and source.is_file()

    if ui_preset:
        resolved["ui_preset"] = str(ui_preset).strip().lower()
    if ui_intensity:
        resolved["ui_intensity"] = str(ui_intensity).strip().lower()

    comfy_ok = bool((caps.get("comfyui") or {}).get("available"))
    blender_ok = bool((caps.get("blender") or {}).get("available"))
    keys = caps.get("keys") or {}
    fal_ok = bool(keys.get("FAL_KEY"))
    openai_ok = bool(keys.get("OPENAI_API_KEY"))
    poly_ok = True  # free T2I/edit attempt always listed; may 401 without key
    hf_ok = True
    studio3d = caps.get("studio3d_provider")

    candidates: list[dict[str, Any]] = []

    if kind == "model_3d":
        candidates.append(
            _candidate(
                "studio3d",
                score=9.0 if studio3d else 0.0,
                available=bool(studio3d),
                paid=True,
                why=f"Image-to-3D via {studio3d}" if studio3d else "Нужен TRIPO_API_KEY или FAL_KEY",
            )
        )
        candidates.append(
            _candidate(
                "blender",
                score=8.5 if blender_ok else 0.0,
                available=blender_ok,
                paid=False,
                why="Локальный Blender EEVEE/Cycles (cinema_stage / still)"
                if blender_ok
                else "Blender не найден на PATH",
            )
        )
        candidates.append(
            _candidate(
                "imagine_recommend",
                score=9.5,
                available=False,
                paid=True,
                why="Grok Imagine — только с явным ОК пользователя (не автозапуск)",
            )
        )
    elif kind == "fantasy_2d":
        has_src = source is not None and source.is_file()
        candidates.append(
            _candidate(
                "comfyui_restyle",
                score=9.2 if comfy_ok else 0.0,
                available=comfy_ok and has_src,
                paid=False,
                why="ComfyUI img2img по загруженному кадру"
                if comfy_ok
                else "ComfyUI :8188 offline",
            )
        )
        candidates.append(
            _candidate(
                "fal_edit",
                score=9.0 if fal_ok else 0.0,
                available=fal_ok and allow_paid and has_src,
                paid=True,
                why="Fal Kontext edit того же кадра" if fal_ok else "FAL_KEY отсутствует",
            )
        )
        candidates.append(
            _candidate(
                "pollinations_edit",
                score=7.4,
                available=has_src,
                paid=False,
                why="Free edit того же изображения (не T2I с нуля)",
            )
        )
        candidates.append(
            _candidate(
                "openai_edit",
                score=8.2 if openai_ok else 0.0,
                available=openai_ok and allow_paid and has_src,
                paid=True,
                why="OpenAI images/edits" if openai_ok else "OPENAI_API_KEY отсутствует",
            )
        )
        # T2I only when there is NO source still to preserve.
        candidates.append(
            _candidate(
                "pollinations_t2i",
                score=6.0 if not has_src else 0.0,
                available=poly_ok and not has_src,
                paid=False,
                why="T2I только без исходника; с исходником запрещён",
            )
        )
        candidates.append(
            _candidate(
                "imagine_recommend",
                score=9.6,
                available=False,
                paid=True,
                why="Grok Imagine — только явный ОК",
            )
        )
    elif kind == "rebuild":
        # Full new scene only when user did not upload a still to restyle.
        has_src = source is not None and source.is_file()
        if has_src and _must_keep_source_pixels(text, source):
            # Safety: should have been classified restyle; still prefer edit.
            candidates.append(
                _candidate(
                    "fal_edit",
                    score=9.0 if fal_ok else 0.0,
                    available=fal_ok and allow_paid,
                    paid=True,
                    why="Есть исходник — edit, не T2I",
                )
            )
            candidates.append(
                _candidate(
                    "pollinations_edit",
                    score=7.8,
                    available=True,
                    paid=False,
                    why="Edit загруженного кадра",
                )
            )
        else:
            candidates.append(
                _candidate(
                    "comfyui_t2i",
                    score=8.8 if comfy_ok else 0.0,
                    available=comfy_ok,
                    paid=False,
                    why="ComfyUI T2I (новый кадр)" if comfy_ok else "ComfyUI offline",
                )
            )
            candidates.append(
                _candidate(
                    "pollinations_t2i",
                    score=7.5,
                    available=True,
                    paid=False,
                    why="Rebuild → T2I без исходника",
                )
            )
            candidates.append(
                _candidate(
                    "fal_edit",
                    score=6.0 if fal_ok else 0.0,
                    available=fal_ok and allow_paid and has_src,
                    paid=True,
                    why="Fal edit только если есть исходник",
                )
            )
    elif kind == "restyle":
        # ALWAYS img2img / edit of the uploaded still — never pollinations_t2i.
        # (No-source restyle already converted to rebuild above.)
        if not has_src:
            raise TaskRouterError(
                "Для restyle нужен исходник. Без картинки выбери режим «Только текст» "
                "или опиши дашборд — пойдёт T2I rebuild."
            )
        candidates.append(
            _candidate(
                "comfyui_restyle",
                score=9.0 if comfy_ok else 0.0,
                available=comfy_ok,
                paid=False,
                why="ComfyUI img2img — полный редизайн UI" if comfy_ok else "ComfyUI offline",
            )
        )
        # UI restyle: free Pollinations Kontext often returns mush — prefer Fal when allowed.
        ui_like = bool(
            re.search(
                r"(?i)console|dashboard|дашборд|ui|интерфейс|скрин|screenshot|studio",
                text + " " + str(source),
            )
        )
        fal_score = 9.4 if (fal_ok and ui_like) else (8.8 if fal_ok else 0.0)
        candidates.append(
            _candidate(
                "fal_edit",
                score=fal_score,
                available=fal_ok and allow_paid,
                paid=True,
                why="Fal Kontext: restyle этого скрина (лучше для UI)"
                if fal_ok
                else "FAL_KEY отсутствует",
            )
        )
        candidates.append(
            _candidate(
                "openai_edit",
                score=8.3 if openai_ok else 0.0,
                available=openai_ok and allow_paid,
                paid=True,
                why="OpenAI edits этого кадра" if openai_ok else "OPENAI_API_KEY отсутствует",
            )
        )
        candidates.append(
            _candidate(
                "pollinations_edit",
                score=6.2 if ui_like else 7.6,
                available=True,
                paid=False,
                why="Free Pollinations edit (на UI часто слабый — лучше Fal)",
            )
        )
        candidates.append(
            _candidate(
                "hf_edit",
                score=6.5,
                available=True,
                paid=False,
                why="HF edit того же кадра",
            )
        )
    else:  # local_edit
        has_src = source is not None and source.is_file()
        candidates.append(
            _candidate(
                "comfyui_restyle",
                score=9.1 if comfy_ok else 0.0,
                available=comfy_ok and has_src,
                paid=False,
                why="ComfyUI локальный img2img (без watermark)"
                if comfy_ok
                else "ComfyUI :8188 offline",
            )
        )
        candidates.append(
            _candidate(
                "pollinations_edit",
                score=7.2,
                available=True,
                paid=False,
                why="Free Pollinations edit (может быть логотип)",
            )
        )
        candidates.append(
            _candidate(
                "hf_edit",
                score=6.8 if hf_ok else 6.0,
                available=True,
                paid=False,
                why="HF Inference edit",
            )
        )
        candidates.append(
            _candidate(
                "openai_edit",
                score=8.0 if openai_ok else 0.0,
                available=openai_ok and allow_paid,
                paid=True,
                why="OpenAI edits" if openai_ok else "OPENAI_API_KEY отсутствует",
            )
        )
        candidates.append(
            _candidate(
                "fal_edit",
                score=8.5 if fal_ok else 0.0,
                available=fal_ok and allow_paid,
                paid=True,
                why="Fal Kontext edit" if fal_ok else "FAL_KEY отсутствует",
            )
        )

    available = [c for c in candidates if c["available"] and c["score"] > 0]
    # Prefer higher score; if tie, prefer free (paid=False first)
    available.sort(key=lambda c: (-c["score"], c["paid"]))

    preferred = str(preferred_provider or "").strip().lower()
    if preferred in {"comfyui", "comfy"}:
        comfy_only = [c for c in available if str(c["id"]).startswith("comfyui")]
        if not comfy_only:
            raise TaskRouterError(
                "Выбран ComfyUI, но он offline (127.0.0.1:8188). "
                "Запусти scripts/start_comfyui.ps1 или выбери auto/free."
            )
        available = comfy_only
    elif preferred in {"free", "local_free"}:
        available = [c for c in available if not c["paid"]]
        # Prefer Comfy over Pollinations watermark when both free.
        available.sort(
            key=lambda c: (
                0 if str(c["id"]).startswith("comfyui") else 1,
                -c["score"],
            )
        )

    chosen = available[0] if available else None
    why_not = [
        {"id": c["id"], "reason": c["why"]}
        for c in candidates
        if not c["available"] or c["score"] <= 0
    ]

    paid_better: dict[str, Any] | None = None
    paid_opts = [c for c in candidates if c["paid"] and c["score"] >= 8.5]
    if chosen and (not chosen["paid"]) and paid_opts:
        best_paid = max(paid_opts, key=lambda c: c["score"])
        if best_paid["score"] > chosen["score"] + 0.3:
            paid_better = {
                "recommended": best_paid["id"],
                "score": best_paid["score"],
                "message": (
                    f"Лучше качество обычно на платном: {best_paid['id']} "
                    f"({best_paid['why']}). Grok Imagine — только с явным ОК."
                ),
            }
        elif best_paid["id"] == "imagine_recommend":
            paid_better = {
                "recommended": "imagine_recommend",
                "score": best_paid["score"],
                "message": best_paid["why"],
            }
    # Always surface Imagine note for fantasy when free chosen
    if kind in {"fantasy_2d", "model_3d"} and chosen and not chosen["paid"]:
        if paid_better is None:
            paid_better = {
                "recommended": "fal_edit" if fal_ok else "imagine_recommend",
                "score": 9.0,
                "message": (
                    "Для насыщенного fantasy / 3D free путь слабее. "
                    "Включи «платный fallback» (Fal) или явно попроси Imagine — автосжигания нет."
                ),
            }

    if chosen is None:
        raise TaskRouterError(
            "Нет доступного пути для задачи. "
            + "; ".join(f"{w['id']}: {w['reason']}" for w in why_not[:4])
        )

    return {
        "ok": True,
        "ready": False,
        "task_kind": kind,
        "instruction": text,
        "studio_job": job,
        "preferred_provider": pref,
        "ui_preset": (ui_preset or resolved.get("ui_preset") or "") or None,
        "ui_intensity": (ui_intensity or resolved.get("ui_intensity") or "") or None,
        "resolved": {
            "mode": resolved.get("mode"),
            "keep_identity": resolved.get("keep_identity"),
            "edit_prompt": resolved.get("edit_prompt"),
            "t2i_prompt": resolved.get("t2i_prompt"),
            "source": resolved.get("source"),
            "ui_preset": resolved.get("ui_preset"),
            "ui_intensity": resolved.get("ui_intensity"),
        },
        "chosen": chosen,
        "candidates": candidates,
        "why_not": why_not,
        "paid_better": paid_better,
        "allow_paid": bool(allow_paid),
        "capabilities": {
            "comfyui": bool(comfy_ok),
            "blender": bool(blender_ok),
            "fal": bool(fal_ok),
            "openai": bool(openai_ok),
            "studio3d": studio3d,
        },
        "honesty": (
            "Smart plan only until execute. Score is preference heuristic, not beauty contest. "
            "Not PASS / soak. Imagine never auto-runs."
        ),
    }


def execute_plan(
    plan: dict[str, Any],
    *,
    source: Path | None,
    slug: str = "smart",
    offline_only: bool = False,
    allow_paid: bool = True,
    style_ref: Path | None = None,
) -> dict[str, Any]:
    """Run the chosen path from ``plan_task``."""
    if not isinstance(plan, dict) or not plan.get("chosen"):
        raise TaskRouterError("plan missing chosen path — call plan_task first")
    chosen_id = str((plan.get("chosen") or {}).get("id") or "")
    kind = str(plan.get("task_kind") or "")
    instruction = str(plan.get("instruction") or "")
    resolved = plan.get("resolved") if isinstance(plan.get("resolved"), dict) else {}
    ui_preset = str(
        plan.get("ui_preset") or resolved.get("ui_preset") or ""
    ).strip() or None
    ui_intensity = str(
        plan.get("ui_intensity") or resolved.get("ui_intensity") or ""
    ).strip() or None

    if offline_only and chosen_id not in {"comfyui_restyle", "comfyui_t2i", "blender"}:
        raise TaskRouterError("offline_only: выбранный путь требует сеть — выключи offline или подними Comfy/Blender")

    result: dict[str, Any]

    if chosen_id in {"pollinations_t2i", "comfyui_t2i"} or (
        kind == "rebuild" and chosen_id.startswith("pollinations")
    ):
        from art_studio import generate_rebuild_t2i

        # Prefer T2I for rebuild / fantasy when chosen is t2i
        r = dict(resolved)
        r.setdefault("mode", "rebuild" if kind == "rebuild" else kind)
        r.setdefault("keep_identity", False)
        r.setdefault("edit_prompt", instruction)
        if kind == "fantasy_2d" and not r.get("t2i_prompt"):
            r["t2i_prompt"] = (
                f"{instruction}. Rich cinematic fantasy still, intricate detail, "
                "dramatic lighting, no watermark"
            )
        if chosen_id == "comfyui_t2i":
            result = _execute_comfy_image(
                prompt=str(r.get("t2i_prompt") or r.get("edit_prompt") or instruction),
                source=source,
                slug=slug,
                img2img=False,
            )
        else:
            result = generate_rebuild_t2i(r, slug=slug, offline_only=offline_only)

    elif chosen_id == "comfyui_restyle":
        if source is None or not source.is_file():
            raise TaskRouterError("comfyui_restyle нужен исходный файл картинки")
        prompt = str(resolved.get("edit_prompt") or instruction)
        if kind == "fantasy_2d":
            prompt = (
                f"{prompt}. Highly detailed fantasy cinematic art, rich materials, "
                "volumetric light, intricate ornament"
            )
        result = _execute_comfy_image(prompt=prompt, source=source, slug=slug, img2img=True)

    elif chosen_id in {"pollinations_edit", "hf_edit", "openai_edit", "fal_edit"}:
        if source is None or not source.is_file():
            raise TaskRouterError(f"{chosen_id} нужен исходный файл")
        from art_studio import (
            _attach_intent,
            edit_image_fal,
            edit_image_hf,
            edit_image_openai,
            edit_image_pollinations,
        )

        # Force img2img/edit of THIS still — never re-enter edit_image_auto T2I branch.
        edit_resolved = {
            "mode": "restyle" if kind in {"restyle", "fantasy_2d"} else "local_edit",
            "keep_identity": True,
            "edit_prompt": str(
                resolved.get("edit_prompt")
                or instruction
            ),
            "t2i_prompt": "",
            "source": "task_router",
            "user_instruction": instruction,
        }
        if kind == "fantasy_2d":
            edit_resolved["edit_prompt"] = (
                f"{edit_resolved['edit_prompt']}. Richer fantasy detail on THIS same subject/layout."
            )
        # UI console/dashboard: iterative Fal FULL redesign (new layout/widgets, not recolor).
        ui_like = bool(
            re.search(
                r"(?i)console|dashboard|дашборд|ui|интерфейс|скрин|screenshot|studio|консол",
                instruction + " " + str(source),
            )
        )
        if chosen_id == "fal_edit" and ui_like and kind in {"restyle", "fantasy_2d"}:
            from art_studio import restyle_ui_iterative_fal

            result = restyle_ui_iterative_fal(
                source,
                instruction,
                slug=slug,
                offline_only=offline_only,
                preset=ui_preset,
                intensity=ui_intensity or "full",
                style_ref=style_ref if style_ref and style_ref.is_file() else None,
            )
            result = _attach_intent(result, edit_resolved, instruction)
            result["path"] = result.get("path") or "ui_iterative_fal"
            result["is_paid"] = True
        else:
            fn = {
                "pollinations_edit": edit_image_pollinations,
                "hf_edit": edit_image_hf,
                "openai_edit": edit_image_openai,
                "fal_edit": edit_image_fal,
            }[chosen_id]
            result = fn(
                source,
                instruction,
                slug=slug,
                offline_only=offline_only,
                resolved=edit_resolved,
            )
            # Free Kontext often returns tiny mush for UI — escalate to iterative Fal.
            src_bytes = source.stat().st_size if source.is_file() else 0
            out_bytes = int(result.get("bytes") or 0)
            if (
                chosen_id in {"pollinations_edit", "hf_edit"}
                and allow_paid
                and not offline_only
                and src_bytes >= 120_000
                and 0 < out_bytes < max(90_000, int(src_bytes * 0.35))
                and (os.environ.get("FAL_KEY") or "").strip()
            ):
                try:
                    from art_studio import restyle_ui_iterative_fal

                    result = restyle_ui_iterative_fal(
                        source,
                        instruction,
                        slug=slug,
                        offline_only=offline_only,
                        preset=ui_preset,
                        intensity=ui_intensity or "full",
                        style_ref=style_ref if style_ref and style_ref.is_file() else None,
                    )
                    result["escalated_from"] = chosen_id
                    chosen_id = "fal_edit"
                except Exception as exc:  # noqa: BLE001
                    result["escalate_failed"] = f"{type(exc).__name__}: {exc}"[:240]
            result = _attach_intent(result, edit_resolved, instruction)
            result["path"] = result.get("path") or "img2img_edit"
            result["is_paid"] = chosen_id in {"openai_edit", "fal_edit"}

    elif chosen_id == "studio3d":
        if source is None or not source.is_file():
            raise TaskRouterError("studio3d нужен исходный PNG/JPG")
        from studio_3d import Studio3DError, generate_glb

        try:
            raw = source.read_bytes()
            model = generate_glb(raw, name=slug or "smart3d", provider="auto")
        except Studio3DError as exc:
            raise TaskRouterError(f"studio3d: {exc}") from exc
        result = {
            "ok": True,
            "ready": False,
            "file": model.get("path") or model.get("file"),
            "url": model.get("url"),
            "provider": model.get("provider") or "studio3d",
            "path": "model_3d",
            "model": model,
            "honesty": "Image-to-3D GLB — not PASS / soak.",
        }

    elif chosen_id == "blender":
        bl = (plan.get("capabilities") or {})
        if not bl.get("blender"):
            raise TaskRouterError(
                "Blender недоступен. Для 3D-still поставь Blender на PATH "
                "или используй studio3d (TRIPO/FAL)."
            )
        raise TaskRouterError(
            "Blender-путь для произвольного Image Studio кадра пока требует "
            "cinema_stage deck + export_blender_stage (MCP/console Actors). "
            "Для картинки→GLB выбран studio3d; для fantasy-still — Comfy/Fal/T2I. "
            "Не подменяем результат выдумкой."
        )

    elif chosen_id == "imagine_recommend":
        raise TaskRouterError(
            "Grok Imagine не автозапускается. Напиши явно «сделай через Grok Imagine» "
            "или включи платный Fal fallback."
        )
    else:
        raise TaskRouterError(f"unknown chosen path: {chosen_id}")

    result["smart"] = {
        "task_kind": kind,
        "chosen": plan.get("chosen"),
        "paid_better": plan.get("paid_better"),
        "candidates": plan.get("candidates"),
    }
    result.setdefault("ready", False)
    result.setdefault("ok", True)
    return result


def _execute_comfy_image(
    *,
    prompt: str,
    source: Path | None,
    slug: str,
    img2img: bool,
) -> dict[str, Any]:
    from art_restyler import ArtRestylerError, run_image
    from art_studio import UPLOADS, _posix_under_root, _safe_stem

    UPLOADS.mkdir(parents=True, exist_ok=True)
    import hashlib
    import time

    stamp = time.strftime("%Y%m%dT%H%M%S")
    digest = hashlib.sha256(prompt.encode("utf-8")).hexdigest()[:10]
    safe = _safe_stem(slug, "smart")
    out = UPLOADS / f"art_smart_comfy_{safe}_{stamp}_{digest}.png"
    try:
        if img2img:
            if source is None or not source.is_file():
                raise TaskRouterError("Comfy img2img needs source image")
            run_image(
                provider="comfyui",
                style=None,
                prompt=prompt,
                input_image=source,
                out=out,
                slug=safe,
                space=None,
                offline_only=False,
                width=1280,
                height=720,
                seed=None,
                strength=0.65,
            )
        else:
            # Comfy T2I via cinema_router workflow if restyle_comfy needs input —
            # art_restyler comfyui requires input; use pollinations fallback message
            # Prefer cinema_router default workflow when available.
            try:
                from cinema_router import CinemaRouterError, default_comfyui_t2i_workflow, route_generate

                wf = default_comfyui_t2i_workflow(prompt, width=1280, height=720)
                routed = route_generate(
                    "comfyui",
                    "image",
                    prompt=prompt,
                    out_path=out,
                    workflow=wf,
                )
                fpath = routed.get("path") or routed.get("file") or str(out)
                p = Path(fpath)
                if not p.is_absolute():
                    p = ROOT / p
                if p.is_file() and p.resolve() != out.resolve():
                    out.write_bytes(p.read_bytes())
                if not out.is_file():
                    raise TaskRouterError(f"Comfy T2I returned no file: {routed}")
            except (ImportError, TypeError, CinemaRouterError) as exc:
                raise TaskRouterError(
                    f"Comfy T2I недоступен ({exc}); router должен был выбрать pollinations_t2i"
                ) from exc
    except ArtRestylerError as exc:
        raise TaskRouterError(f"ComfyUI: {exc}") from exc

    if not out.is_file():
        raise TaskRouterError("ComfyUI не записал файл")
    rel = _posix_under_root(out)
    return {
        "ok": True,
        "ready": False,
        "file": rel,
        "url": "/" + rel,
        "provider": "comfyui",
        "path": "comfyui_img2img" if img2img else "comfyui_t2i",
        "honesty": "ComfyUI local path — not PASS / soak.",
    }


def run_smart(
    instruction: str,
    *,
    source: Path | None = None,
    slug: str = "smart",
    allow_paid: bool = True,
    offline_only: bool = False,
    plan_only: bool = False,
    use_llm: bool = True,
    ui_preset: str | None = None,
    ui_intensity: str | None = None,
    style_ref: Path | None = None,
    studio_job: str | None = None,
    preferred_provider: str | None = None,
) -> dict[str, Any]:
    """Plan (+ optional execute) in one call for /api/art/smart."""
    plan = plan_task(
        instruction,
        source=source,
        allow_paid=allow_paid,
        use_llm=use_llm,
        ui_preset=ui_preset,
        ui_intensity=ui_intensity,
        studio_job=studio_job,
        preferred_provider=preferred_provider,
    )
    if plan_only:
        return plan
    resolved_job = str(plan.get("studio_job") or resolve_studio_job(instruction, source=source, studio_job=studio_job))
    # Generate: never feed leftover uploads. Edit/UI/compose need the source.
    exec_source = None if resolved_job == "generate" else source
    if resolved_job == "upscale":
        # Upscale is handled by console /api/art/upscale; smart falls back to edit polish.
        pass
    executed = execute_plan(
        plan,
        source=exec_source,
        slug=slug,
        offline_only=offline_only,
        allow_paid=allow_paid,
        style_ref=style_ref,
    )
    executed["studio_job"] = resolved_job
    return executed
