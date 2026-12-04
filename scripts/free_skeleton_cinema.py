"""Free Skeleton → Cinema orchestrator (no fal/Runway required).

Industrial offline path Presenter can run forever at $0:
  1) Ensure Blender beauty L0–L4 + control depth/normal/edge
  2) Ollama (or DeepSeek) art-direct → plan
  3) Patch silicon deck (grade/dolly/VO)
  4) Build depth control MP4 for local Wan VACE / ComfyUI
  5) Write Comfy handoff
  6) Optional: queue Comfy if loopback :8188 is up
  7) Remotion offline master (build_deck --offline-only --render)

Paid cloud I2V is explicitly OUT of this script (use skeleton_cinema_director --gen fal).

Usage:
  python scripts/free_skeleton_cinema.py
  python scripts/free_skeleton_cinema.py --skip-blender --skip-render
  python scripts/free_skeleton_cinema.py --try-comfy
"""
from __future__ import annotations

import argparse
import json
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SCRIPTS = ROOT / "scripts"
sys.path.insert(0, str(SCRIPTS))

LAYERS = ROOT / "public" / "cinema" / "silicon_inside" / "layers"
CONTROL = ROOT / "public" / "cinema" / "silicon_inside" / "control"
GEN = ROOT / "public" / "cinema" / "generated" / "skeleton_wrap"
DECK = ROOT / "decks" / "dup-presenter-silicon-inside.json"
BLENDER = Path(r"C:\Program Files\Blender Foundation\Blender 5.3\blender.exe")


class FreeCinemaError(RuntimeError):
    pass


def _run(cmd: list[str], *, cwd: Path | None = None) -> None:
    print("+", " ".join(str(c) for c in cmd))
    proc = subprocess.run(cmd, cwd=str(cwd or ROOT))
    if proc.returncode != 0:
        raise FreeCinemaError(f"command failed ({proc.returncode}): {cmd[0]}")


def ensure_beauty_layers(*, skip: bool) -> None:
    need = [LAYERS / f"L{i}_{n}.png" for i, n in enumerate(("skeleton", "pcb", "metal", "chips", "beauty"))]
    if skip or all(p.is_file() for p in need):
        print("beauty layers", "ok" if all(p.is_file() for p in need) else "MISSING")
        if not all(p.is_file() for p in need):
            raise FreeCinemaError("missing L0–L4; run blender_silicon_layer_passes.py")
        return
    if not BLENDER.is_file():
        raise FreeCinemaError(f"Blender not found: {BLENDER}")
    _run([str(BLENDER), "--background", "--python", str(SCRIPTS / "blender_silicon_layer_passes.py")])


def ensure_control_passes(*, skip: bool) -> None:
    need = [CONTROL / n for n in ("depth.png", "normal.png", "edge.png")]
    if skip or all(p.is_file() for p in need):
        print("control passes", "ok" if all(p.is_file() for p in need) else "MISSING")
        if not all(p.is_file() for p in need):
            raise FreeCinemaError("missing control; run blender_silicon_control_passes.py")
        return
    if not BLENDER.is_file():
        raise FreeCinemaError(f"Blender not found: {BLENDER}")
    _run([str(BLENDER), "--background", "--python", str(SCRIPTS / "blender_silicon_control_passes.py")])


def resolve_ffmpeg() -> str:
    """Prefer PATH, else Remotion compositor ffmpeg (Presenter always vendors it)."""
    which = shutil.which("ffmpeg")
    if which:
        return which
    remotion = (
        ROOT
        / "node_modules"
        / "@remotion"
        / "compositor-win32-x64-msvc"
        / "ffmpeg.exe"
    )
    if remotion.is_file():
        return str(remotion)
    raise FreeCinemaError(
        "ffmpeg not found (PATH or node_modules/@remotion/compositor-win32-x64-msvc)"
    )


def build_depth_control_mp4(*, seconds: float = 5.0, fps: int = 16) -> Path:
    """Still depth → looping control MP4 (Wan VACE / Comfy Load Video expects video)."""
    GEN.mkdir(parents=True, exist_ok=True)
    src = CONTROL / "depth.png"
    out = GEN / "control_depth_16fps.mp4"
    if not src.is_file():
        raise FreeCinemaError(f"missing {src}")
    ffmpeg = resolve_ffmpeg()
    frames = max(1, int(round(seconds * fps)))
    # Remotion compositor ffmpeg: limited filters (scale yes, fps filter NO).
    # Drive rate via -r; even dimensions via scale only.
    _run(
        [
            ffmpeg,
            "-y",
            "-loop",
            "1",
            "-framerate",
            str(fps),
            "-i",
            str(src),
            "-c:v",
            "libx264",
            "-t",
            str(seconds),
            "-r",
            str(fps),
            "-pix_fmt",
            "yuv420p",
            "-vf",
            "scale=trunc(iw/2)*2:trunc(ih/2)*2",
            "-an",
            str(out),
        ]
    )
    meta = {
        "schema": "dup-free-control-mp4/1",
        "source": "public/cinema/silicon_inside/control/depth.png",
        "out": str(out.relative_to(ROOT)).replace("\\", "/"),
        "fps": fps,
        "seconds": seconds,
        "frames_approx": frames,
        "use": "ComfyUI Wan VACE → Load Video (control_video)",
    }
    (GEN / "control_depth_meta.json").write_text(json.dumps(meta, indent=2) + "\n", encoding="utf-8")
    print("control mp4", out, out.stat().st_size)
    return out


def art_direct_and_patch(*, llm: str) -> dict:
    import skeleton_cinema_director as scd

    plan = scd.art_direct(llm)
    n = scd.apply_plan_to_deck(plan)
    plan["deck_patched_slides"] = n
    hp = scd.write_comfy_handoff(plan)
    plan["comfy_handoff"] = str(hp)
    scd.OUT_PLAN.parent.mkdir(parents=True, exist_ok=True)
    # Attach free control mp4 path into plan
    plan["free_control_mp4"] = "public/cinema/generated/skeleton_wrap/control_depth_16fps.mp4"
    scd.OUT_PLAN.write_text(json.dumps(plan, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print("plan", scd.OUT_PLAN, "patched", n)
    return plan


def try_comfy_probe() -> dict:
    from comfyui_adapter import probe_comfyui

    st = probe_comfyui()
    print("comfy", st.get("available"), st.get("reason"), st.get("url"))
    return st


def remotion_offline_render() -> None:
    _run(
        [
            sys.executable,
            str(SCRIPTS / "build_deck.py"),
            str(DECK),
            "--offline-only",
            "--render",
            "--overwrite",
        ]
    )


def write_operator_readme(plan: dict) -> Path:
    path = GEN / "FREE_PATH_README.md"
    title = plan.get("title_ru") or "silicon-inside"
    shots = plan.get("shots") or []
    prompt = ""
    for s in shots:
        if str(s.get("plate", "")).startswith("L4"):
            prompt = str(s.get("i2v_prompt_en") or "")
            break
    if not prompt and shots:
        prompt = str(shots[-1].get("i2v_prompt_en") or "")
    path.write_text(
        f"""# Free Skeleton → Cinema (no fal)

Title: {title}

## Already on disk
- Beauty: `public/cinema/silicon_inside/layers/L0…L4`
- Control: `public/cinema/silicon_inside/control/{{depth,normal,edge}}.png`
- Control video: `public/cinema/generated/skeleton_wrap/control_depth_16fps.mp4`
- Plan: `work/skeleton_cinema_plan.json`
- Handoff: `work/comfy_vace_handoff.json`
- Remotion master: `out/dup-presenter-silicon-inside.mp4` (after this orchestrator render)

## Local Wan VACE (optional, $0 GPU)
1. Install/update [ComfyUI](https://github.com/comfyanonymous/ComfyUI) on this machine
2. Download **Wan2.1 VACE 1.3B** (lighter) or 14B + VAE + umT5 into `ComfyUI/models/…`
   - https://huggingface.co/Comfy-Org/Wan-2.1
3. Open template **Wan2.1 VACE Control Video** (Comfy template library)
4. Wire:
   - start/reference ← `layers/L4_beauty.png`
   - control_video ← `generated/skeleton_wrap/control_depth_16fps.mp4`
   - positive ← `{prompt}`
5. Run → save MP4 into `public/cinema/generated/`

## Why this beats pure text-to-video
Depth comes from **Blender geometry** (exact View Z), not an estimator — same idea as Mickmumpitz AI Renderer / blender-wan-6gb.

## Paid path (optional later)
`python scripts/skeleton_cinema_director.py --from-plan --gen fal --tier previs`
""",
        encoding="utf-8",
    )
    print("readme", path)
    return path


def main() -> int:
    ap = argparse.ArgumentParser(description="Free skeleton→cinema orchestrator ($0)")
    ap.add_argument("--llm", default="ollama", choices=("auto", "ollama", "deepseek", "cloud"))
    ap.add_argument("--skip-blender", action="store_true", help="Reuse existing L0–L4 + control PNGs")
    ap.add_argument("--skip-render", action="store_true", help="Skip Remotion offline master")
    ap.add_argument("--skip-llm", action="store_true", help="Reuse existing plan; still rebuild control mp4")
    ap.add_argument("--try-comfy", action="store_true", help="Probe local ComfyUI (no silent fake queue)")
    ap.add_argument("--seconds", type=float, default=5.0, help="Control MP4 length")
    args = ap.parse_args()

    ensure_beauty_layers(skip=args.skip_blender)
    ensure_control_passes(skip=args.skip_blender)
    build_depth_control_mp4(seconds=args.seconds)
    # Stock neon glow overlays (iStock/Magnific look) from Blender edge — free, no Wan
    neon = SCRIPTS / "bake_neon_glow_overlays.py"
    if neon.is_file():
        _run([sys.executable, str(neon)])

    if args.skip_llm:
        import skeleton_cinema_director as scd

        if not scd.OUT_PLAN.is_file():
            raise FreeCinemaError("no plan; omit --skip-llm")
        plan = json.loads(scd.OUT_PLAN.read_text(encoding="utf-8"))
        scd.write_comfy_handoff(plan)
        print("reused plan", scd.OUT_PLAN)
    else:
        plan = art_direct_and_patch(llm=args.llm)

    write_operator_readme(plan)

    if args.try_comfy:
        st = try_comfy_probe()
        if not st.get("available"):
            print("comfy offline — handoff JSON is enough; start ComfyUI later")

    if not args.skip_render:
        remotion_offline_render()

    print("DONE free skeleton cinema")
    print("master → out/dup-presenter-silicon-inside.mp4")
    print("guide  → public/cinema/generated/skeleton_wrap/FREE_PATH_README.md")
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except FreeCinemaError as e:
        print("[ERROR]", e, file=sys.stderr)
        raise SystemExit(2)
