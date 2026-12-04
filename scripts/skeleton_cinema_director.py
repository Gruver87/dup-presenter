"""Skeleton → Cinema director for DUP Presenter.

Brains (fail-closed):
  - Ollama (local qwen2.5:*) art-direct
  - DeepSeek / DUP_LLM_* cloud art-direct
  - cinema_router (ComfyUI / fal / runway / kling / luma / veo) for optional I2V

Does NOT invent PASS. Offline Remotion wrap remains the free master path.
Optional --gen spends budgeted cloud/local I2V from Blender plates.

Usage:
  python scripts/skeleton_cinema_director.py --llm auto
  python scripts/skeleton_cinema_director.py --llm ollama --gen fal --tier previs
"""
from __future__ import annotations

import argparse
import json
import os
import sys
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
SCRIPTS = ROOT / "scripts"
sys.path.insert(0, str(SCRIPTS))

LAYERS_DIR = ROOT / "public" / "cinema" / "silicon_inside" / "layers"
OUT_PLAN = ROOT / "work" / "skeleton_cinema_plan.json"
OUT_HANDOFF = ROOT / "work" / "comfy_vace_handoff.json"
OUT_GEN = ROOT / "public" / "cinema" / "generated" / "skeleton_wrap"
CONTROL_DIR = ROOT / "public" / "cinema" / "silicon_inside" / "control"
DECK_SILICON = ROOT / "decks" / "dup-presenter-silicon-inside.json"
DEFAULT_OLLAMA = os.environ.get("OLLAMA_HOST", "http://127.0.0.1:11434").rstrip("/")

SYSTEM = (
    "You are a cinema director for DUP Presenter (industrial product video). "
    "Return ONLY a JSON object. No markdown. "
    "Follow Runway Gen-3 Image→Video + Kling Professional rules: "
    "(1) i2v_prompt_en = MOTION + light + camera ONLY (dolly/orbit/rack-focus/trace pulses) — "
    "never brochure copy like 'showcasing beauty/complexity/functionality'; "
    "(2) exactly ONE primary camera_move per shot; "
    "(3) intensity low|medium for professional look; "
    "(4) plate field MUST be exactly one filename like L4_beauty.png — never enums with |; "
    "(5) end_plate null unless FLF; "
    "(6) remotion_directives.grade one of teal_orange|warm_fab|neutral|neon_cyan; "
    "(7) BAD: 'presenting the completed PCB'; GOOD: 'slow push-in, cyan pulses along traces'."
)

USER_TEMPLATE = """
We wrap a PCB skeleton into cinematic silicon-inside shots (Blender plates already exist).

Plates on disk:
{plates}

Deck metaphor: Presenter stages as chips (BOOT→IDEA→JSON→DOCTOR→TTS→REMOTION→QA→MP4).
Language: Russian VO short lines + English I2V prompts.

Return JSON:
{{
  "title_ru": str,
  "logline_ru": str,
  "principles": ["one_camera_move", "motion_only_prompt", "first_frame_locked", "replace_wrap"],
  "llm_backend": str,
  "shots": [
    {{
      "id": "s1",
      "plate": "L0_skeleton.png|L1_pcb.png|L2_metal.png|L3_chips.png|L4_beauty.png",
      "end_plate": "optional later plate or null",
      "camera_move": "slow dolly in|static|soft truck left|...",
      "i2v_prompt_en": "motion-only English prompt ≤400 chars",
      "negative_en": "short negative",
      "vo_ru": "≤18 words",
      "duration_sec": 5,
      "intensity": "low|medium"
    }}
  ],
  "remotion_directives": {{
    "dolly_strength": 0.0-1.0,
    "mask_softness": 0.0-1.0,
    "grade": "teal_orange|neutral|warm_fab",
    "notes_ru": str
  }},
  "provider_hint": "comfyui|fal|runway|kling|none"
}}

Need exactly 5 shots, one per plate L0→L4, progressive materialization.
provider_hint: prefer comfyui if local, else fal for previs, else none.
""".strip()


class DirectorError(RuntimeError):
    pass


def _plates() -> list[dict[str, Any]]:
    rows = []
    for name in (
        "L0_skeleton.png",
        "L1_pcb.png",
        "L2_metal.png",
        "L3_chips.png",
        "L4_beauty.png",
    ):
        p = LAYERS_DIR / name
        rows.append(
            {
                "file": name,
                "path": str(p.relative_to(ROOT)).replace("\\", "/"),
                "bytes": p.stat().st_size if p.is_file() else 0,
                "ok": p.is_file(),
            }
        )
    return rows


def _strip_json(text: str) -> str:
    t = text.strip()
    if t.startswith("```"):
        t = t.split("\n", 1)[1]
        t = t.rsplit("```", 1)[0].strip()
        if t.lower().startswith("json"):
            t = t[4:].strip()
    return t


def ollama_models(host: str = DEFAULT_OLLAMA) -> list[str]:
    try:
        with urllib.request.urlopen(f"{host}/api/tags", timeout=3) as resp:
            data = json.loads(resp.read().decode("utf-8"))
        return [m.get("name", "") for m in data.get("models") or [] if m.get("name")]
    except Exception:
        return []


def chat_ollama(prompt: str, model: str | None = None) -> tuple[str, str]:
    models = ollama_models()
    if not models:
        raise DirectorError("Ollama offline or no models (expected 127.0.0.1:11434)")
    pick = model or ""
    if not pick:
        # Prefer faster 7b for director JSON; 14b often exceeds default timeouts on CPU.
        for pref in ("qwen2.5:7b", "qwen2.5:14b", "qwen2.5", "llama3.2", "mistral"):
            hit = next((m for m in models if pref in m or m.startswith(pref)), None)
            if hit:
                pick = hit
                break
        pick = pick or models[0]
    body = {
        "model": pick,
        "stream": False,
        "format": "json",
        "options": {"temperature": 0.7},
        "messages": [
            {"role": "system", "content": SYSTEM},
            {"role": "user", "content": prompt},
        ],
    }
    req = urllib.request.Request(
        f"{DEFAULT_OLLAMA}/api/chat",
        data=json.dumps(body).encode("utf-8"),
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=300) as resp:
            raw = json.loads(resp.read().decode("utf-8"))
    except TimeoutError as e:
        raise DirectorError(f"Ollama timed out on {pick}") from e
    except urllib.error.URLError as e:
        raise DirectorError(f"Ollama URL error: {e}") from e
    content = (raw.get("message") or {}).get("content") or ""
    if not content.strip():
        raise DirectorError("Ollama returned empty content")
    return content, pick


def chat_deepseek(prompt: str) -> tuple[str, str]:
    from cloud_llm import cloud_llm_config

    cfg = cloud_llm_config()
    if not cfg:
        raise DirectorError("missing DUP_LLM_API_KEY / DEEPSEEK_API_KEY / OPENAI_API_KEY")
    key, base, model = cfg
    body = {
        "model": model,
        "messages": [
            {"role": "system", "content": SYSTEM},
            {"role": "user", "content": prompt},
        ],
        "temperature": 0.75,
        "max_tokens": 3500,
    }
    req = urllib.request.Request(
        base + "/chat/completions",
        data=json.dumps(body).encode("utf-8"),
        headers={"Authorization": f"Bearer {key}", "Content-Type": "application/json"},
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=120) as resp:
        raw = json.loads(resp.read().decode("utf-8"))
    content = raw["choices"][0]["message"]["content"]
    return content, model


def _control_pack() -> dict[str, Any]:
    rows = []
    for name in ("depth.png", "normal.png", "edge.png"):
        p = CONTROL_DIR / name
        rows.append(
            {
                "file": name,
                "path": str(p.relative_to(ROOT)).replace("\\", "/"),
                "bytes": p.stat().st_size if p.is_file() else 0,
                "ok": p.is_file(),
            }
        )
    return {
        "dir": "public/cinema/silicon_inside/control",
        "passes": rows,
        "ready": all(r["ok"] for r in rows),
        "industry": "Wan VACE / ComfyUI AI-Renderer: depth=control_video, L4=start frame",
    }


def write_comfy_handoff(plan: dict[str, Any]) -> Path:
    """JSON handoff for local ComfyUI Wan VACE (operator loads workflow; we don't invent Comfy)."""
    shot = None
    for s in plan.get("shots") or []:
        if resolve_plate_name(s.get("plate")).startswith("L4"):
            shot = s
            break
    shot = shot or (plan.get("shots") or [{}])[-1]
    prompt = str((shot or {}).get("i2v_prompt_en") or "").strip()
    control_mp4 = ROOT / "public" / "cinema" / "generated" / "skeleton_wrap" / "control_depth_16fps.mp4"
    handoff = {
        "schema": "dup-comfy-vace-handoff/2",
        "status": "ready_for_operator" if _control_pack()["ready"] else "missing_control_passes",
        "comfyui_url": os.environ.get("DUP_COMFYUI_URL", "http://127.0.0.1:8188"),
        "cost": "$0 local GPU when ComfyUI+Wan VACE weights installed",
        "inputs": {
            "start_image": "public/cinema/silicon_inside/layers/L4_beauty.png",
            "control_depth": "public/cinema/silicon_inside/control/depth.png",
            "control_depth_video": (
                str(control_mp4.relative_to(ROOT)).replace("\\", "/")
                if control_mp4.is_file()
                else None
            ),
            "control_normal": "public/cinema/silicon_inside/control/normal.png",
            "control_edge": "public/cinema/silicon_inside/control/edge.png",
            "positive_prompt_en": prompt,
            "negative_prompt_en": str((shot or {}).get("negative_en") or "morphing, warp, text overlay, logo"),
            "camera_move": (shot or {}).get("camera_move"),
            "duration_sec": int((shot or {}).get("duration_sec") or 5),
            "recommended_size": "832x480 (VACE 1.3B) or 1280x720 (VACE 14B)",
        },
        "howto": [
            "FREE path: python scripts/free_skeleton_cinema.py --skip-blender",
            "Start ComfyUI on loopback :8188",
            "Load template Wan2.1 VACE Control Video (Comfy template library)",
            "Wire control_depth_video (16fps mp4) → control_video; L4_beauty.png → start/reference",
            "Paste positive_prompt_en; run; save MP4 into public/cinema/generated/",
            "Weights: https://huggingface.co/Comfy-Org/Wan-2.1 (VACE 1.3B ~7GB lighter)",
        ],
        "workflow_stub": "workflows/comfy_wan_vace_control_stub.json",
        "probe": "python scripts/comfy_vace_probe.py --handoff",
        "refs": [
            "https://docs.comfy.org/tutorials/video/wan/vace",
            "docs/SKELETON_CINEMA_STACK.md",
        ],
    }
    OUT_HANDOFF.parent.mkdir(parents=True, exist_ok=True)
    OUT_HANDOFF.write_text(json.dumps(handoff, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return OUT_HANDOFF


def apply_plan_to_deck(plan: dict[str, Any], deck_path: Path = DECK_SILICON) -> int:
    """Patch silicon deck VO + cinema_grade / dolly / mask from director plan."""
    if not deck_path.is_file():
        raise DirectorError(f"deck missing: {deck_path}")
    deck = json.loads(deck_path.read_text(encoding="utf-8"))
    shots = plan.get("shots") or []
    directives = plan.get("remotion_directives") or {}
    grade = str(directives.get("grade") or "teal_orange")
    if grade not in {"teal_orange", "warm_fab", "neutral"}:
        grade = "teal_orange"
    dolly = float(directives.get("dolly_strength") or 0.7)
    soft = float(directives.get("mask_softness") or 0.45)
    n = 0
    slides = [s for s in (deck.get("slides") or []) if s.get("type") == "silicon_inside_3d"]
    for i, slide in enumerate(slides):
        silicon = slide.setdefault("silicon", {})
        silicon["cinema_grade"] = grade
        silicon["dolly_strength"] = max(0.0, min(1.0, dolly))
        silicon["mask_softness"] = max(0.15, min(1.0, soft))
        silicon["hud_title"] = "CINEMA WRAP · LLM DIRECTOR"
        if i < len(shots):
            vo = str(shots[i].get("vo_ru") or "").strip()
            if vo:
                slide["voiceover"] = vo
                # keep title if empty
                if not slide.get("title") and vo:
                    slide["title"] = vo
        n += 1
    if plan.get("title_ru"):
        deck["title"] = plan["title_ru"]
    deck_path.write_text(json.dumps(deck, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return n


def art_direct(llm: str) -> dict[str, Any]:
    plates = _plates()
    missing = [p["file"] for p in plates if not p["ok"]]
    if missing:
        raise DirectorError(f"missing Blender plates: {missing}; run blender_silicon_layer_passes.py")
    controls = _control_pack()
    prompt = USER_TEMPLATE.format(plates=json.dumps({"beauty": plates, "control": controls}, ensure_ascii=False, indent=2))
    mode = (llm or "auto").strip().lower()
    backend_used = mode
    text = ""
    model_name = ""
    if mode == "auto":
        try:
            text, model_name = chat_ollama(prompt)
            backend_used = "ollama"
        except (DirectorError, TimeoutError, urllib.error.URLError) as e:
            print("ollama skip:", e)
            text, model_name = chat_deepseek(prompt)
            backend_used = "deepseek"
    elif mode == "ollama":
        text, model_name = chat_ollama(prompt)
        backend_used = "ollama"
    elif mode in {"deepseek", "cloud"}:
        text, model_name = chat_deepseek(prompt)
        backend_used = "deepseek"
    else:
        raise DirectorError(f"unknown --llm {llm!r}; use auto|ollama|deepseek")

    try:
        plan = json.loads(_strip_json(text))
    except json.JSONDecodeError as e:
        raise DirectorError(f"LLM JSON parse failed: {e}") from e
    if not isinstance(plan.get("shots"), list) or len(plan["shots"]) < 5:
        raise DirectorError("LLM plan must include ≥5 shots")
    plan["llm_backend"] = backend_used
    plan["llm_model"] = model_name
    plan["plates"] = plates
    plan["control"] = controls
    # Normalize plate names after LLM
    for s in plan.get("shots") or []:
        if isinstance(s, dict) and "plate" in s:
            try:
                s["plate"] = resolve_plate_name(s.get("plate"))
            except DirectorError:
                pass
    plan["schema"] = "dup-skeleton-cinema/2"
    return plan


def resolve_plate_name(raw: Any, *, prefer: str = "L4_beauty.png") -> str:
    """LLM sometimes returns 'L0|L1|…' enums — map to a real file on disk."""
    text = str(raw or "").strip()
    parts = [p.strip() for p in text.replace(",", "|").split("|") if p.strip()]
    for cand in parts:
        name = Path(cand).name
        if (LAYERS_DIR / name).is_file():
            return name
    if (LAYERS_DIR / prefer).is_file():
        return prefer
    for name in (
        "L4_beauty.png",
        "L3_chips.png",
        "L2_metal.png",
        "L1_pcb.png",
        "L0_skeleton.png",
    ):
        if (LAYERS_DIR / name).is_file():
            return name
    raise DirectorError(f"no Blender plates under {LAYERS_DIR}")


def maybe_generate(plan: dict[str, Any], provider: str, tier: str) -> dict[str, Any]:
    """Optional I2V from L4 (or first shot plate) via cinema_router — fail-closed."""
    from cinema_router import CinemaRouterError, route_generate, router_status

    status = router_status()
    OUT_GEN.mkdir(parents=True, exist_ok=True)
    shot = None
    for s in plan.get("shots") or []:
        plate_guess = resolve_plate_name(s.get("plate"), prefer="L4_beauty.png")
        if plate_guess.startswith("L4"):
            shot = dict(s)
            shot["plate"] = plate_guess
            break
    if shot is None:
        last = (plan.get("shots") or [None])[-1]
        if not last:
            raise DirectorError("no shots to generate")
        shot = dict(last)
        shot["plate"] = resolve_plate_name(shot.get("plate"), prefer="L4_beauty.png")
    plate_name = resolve_plate_name(shot.get("plate"), prefer="L4_beauty.png")
    image_path = LAYERS_DIR / plate_name
    if not image_path.is_file():
        raise DirectorError(f"plate missing for gen: {image_path}")
    end_raw = shot.get("end_plate")
    end_path = None
    if end_raw and str(end_raw).lower() not in {"null", "none", ""}:
        try:
            end_path = LAYERS_DIR / resolve_plate_name(end_raw, prefer=str(end_raw))
            if not end_path.is_file():
                end_path = None
        except DirectorError:
            end_path = None
    out_mp4 = OUT_GEN / f"i2v_{Path(plate_name).stem}_{provider}_{tier}.mp4"
    prompt = str(shot.get("i2v_prompt_en") or "").strip()
    if not prompt:
        raise DirectorError("shot missing i2v_prompt_en")
    try:
        result = route_generate(
            provider,
            "video",
            prompt=prompt,
            out_path=out_mp4,
            ratio="1920:1080" if tier == "hero" else "1280:720",
            duration=int(shot.get("duration_sec") or 5),
            image_path=image_path,
            end_image_path=end_path,
            tier=tier,
        )
    except CinemaRouterError as e:
        return {
            "ok": False,
            "error": str(e),
            "router": status,
            "honesty": "generation refused fail-closed; Remotion offline wrap still valid",
        }
    except Exception as e:  # egress / network
        return {
            "ok": False,
            "error": f"{type(e).__name__}: {e}",
            "router": status,
            "honesty": "egress/provider failure — no synthetic substitute",
        }
    return {"ok": True, "result": result, "out": str(out_mp4), "router_default": status.get("default_provider")}


def main() -> int:
    ap = argparse.ArgumentParser(description="Skeleton→Cinema director (Ollama/DeepSeek + cinema_router)")
    ap.add_argument("--llm", default="auto", choices=("auto", "ollama", "deepseek", "cloud"))
    ap.add_argument(
        "--from-plan",
        action="store_true",
        help="Skip LLM; reuse work/skeleton_cinema_plan.json (fast path for --gen)",
    )
    ap.add_argument("--gen", default="", help="Optional I2V provider: fal|runway|kling|luma|veo|comfyui|auto")
    ap.add_argument("--tier", default="previs", choices=("previs", "hero"))
    ap.add_argument("--apply-deck", action="store_true", help="Patch silicon deck VO + cinema_grade from plan")
    ap.add_argument("--handoff-comfy", action="store_true", help="Write Wan VACE ComfyUI handoff JSON")
    ap.add_argument("--out", type=Path, default=OUT_PLAN)
    args = ap.parse_args()

    print("plates", sum(1 for p in _plates() if p["ok"]), "/ 5")
    ctrl = _control_pack()
    print("control", "ready" if ctrl["ready"] else "MISSING — run blender_silicon_control_passes.py")
    print("ollama", ollama_models()[:6] or "offline")
    try:
        from cinema_router import router_status

        st = router_status()
        print(
            "router default=",
            st.get("default_provider"),
            "| fal=",
            st["providers"].get("fal", {}).get("configured"),
            "| runway=",
            st["providers"].get("runway", {}).get("configured"),
            "| comfy=",
            st["providers"].get("comfyui", {}).get("reachable"),
        )
    except Exception as e:
        print("router status skip:", e)

    if args.from_plan:
        if not args.out.is_file() and not OUT_PLAN.is_file():
            raise DirectorError("no plan on disk; run without --from-plan first")
        src = args.out if args.out.is_file() else OUT_PLAN
        plan = json.loads(src.read_text(encoding="utf-8"))
        if not isinstance(plan.get("shots"), list):
            raise DirectorError(f"invalid plan (no shots): {src}")
        print("from-plan", src)
    else:
        plan = art_direct(args.llm)
    plan["generation"] = None
    if args.gen.strip():
        print("gen", args.gen, "tier", args.tier)
        plan["generation"] = maybe_generate(plan, args.gen.strip().lower(), args.tier)

    if args.apply_deck:
        n = apply_plan_to_deck(plan)
        plan["deck_patched_slides"] = n
        print("apply-deck", n, "slides ->", DECK_SILICON)

    if args.handoff_comfy or ctrl["ready"]:
        hp = write_comfy_handoff(plan)
        plan["comfy_handoff"] = str(hp.relative_to(ROOT)).replace("\\", "/")
        print("comfy handoff", hp)

    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(plan, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print("wrote", args.out)
    print("title", plan.get("title_ru"))
    print("shots", len(plan.get("shots") or []))
    print("backend", plan.get("llm_backend"), plan.get("llm_model"))
    if plan.get("generation"):
        g = plan["generation"]
        print("gen_ok", g.get("ok"), g.get("out") or g.get("error"))
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except DirectorError as e:
        print("[ERROR]", e, file=sys.stderr)
        raise SystemExit(2)
    except urllib.error.URLError as e:
        print("[ERROR] network", e, file=sys.stderr)
        raise SystemExit(2)
