#!/usr/bin/env python3
"""Neural restyle / animate of raw 3D stills into director-cut plates & clips.

Modes:
  --mode image   3D still or prompt → public/uploads/art_<slug>.png
  --mode video   art PNG → public/uploads/clip_<slug>.mp4 (HF Space I2V)

Providers:
  pollinations  free prompt→image (image.pollinations.ai), no API key
  hf_space      Gradio client to a public Hugging Face Space (optional package)
  comfyui       local loopback via comfyui_bridge.py (CPU OK)

Fail-closed: --offline-only refuses pollinations / hf_space (comfyui allowed).

Examples:
  python scripts/art_restyler.py --mode image --style neon_nexus --provider pollinations --slug nexus
  python scripts/art_restyler.py --mode image --style cyber_clockwork --provider pollinations --out public/uploads/art_clock.png
  python scripts/art_restyler.py --mode video --provider hf_space --input public/uploads/art_nexus.png --space OWNER/SPACE --slug nexus
"""
from __future__ import annotations

import argparse
import hashlib
import json
import re
import shutil
import subprocess
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent.parent
SCRIPTS = ROOT / "scripts"
UPLOADS = ROOT / "public" / "uploads"
sys.path.insert(0, str(SCRIPTS))

from secret_guard import SecretLeakError, install_egress_guard  # noqa: E402

install_egress_guard()

POLLINATIONS_BASE = "https://image.pollinations.ai/prompt"
MIN_IMAGE_BYTES = 20_480
MIN_VIDEO_BYTES = 40_960
DEFAULT_WIDTH = 1920
DEFAULT_HEIGHT = 1080

STYLE_PRESETS: dict[str, str] = {
    "cyber_clockwork": (
        "Hyper-detailed futuristic mechanical glass sphere, intricate golden and bronze "
        "clockwork gears, optical camera lenses, iridescent refracting crystal shards, "
        "glowing volumetric ribbons, dark cosmic background, 8k octane cinema render, "
        "dramatic rim lighting"
    ),
    "crystal_lotus": (
        "Bioluminescent futuristic crystal lotus flower floating over glowing cyan circuit "
        "architecture, intricate faceted sapphire glass petals, radiant energy core beam, "
        "volumetric light, dark deep space, 8k cinema VFX"
    ),
    "neon_nexus": (
        "Hyper-detailed director-cut product emblem: polished chrome crescent cage blades "
        "forming an open spherical armature, nested gold gear rings, one vivid neon purple "
        "orbit ring, white-hot cyan star core with lens-flare spikes, iridescent sapphire "
        "glass shards, dark cosmic void with thin orbital arcs and cyan bokeh, 8k octane "
        "cinema VFX, dramatic rim lighting, no UI text, no watermark"
    ),
    "dashboard_neon": (
        "Cinematic restyle of a product dashboard UI screenshot: keep layout readable, "
        "premium dark neon teal and cyan HUD, glass panels, subtle glow charts, "
        "sharp typography preserved as silhouettes, 8k UI mock cinema plate, no watermark"
    ),
    "product_card_wow": (
        "Movie-poster product brand card plate, dark cinematic left third for title space, "
        "spectacular hero object on the right, volumetric light, ultra sharp, "
        "no watermark, no brand logos of other companies"
    ),
    "ui_glass": (
        "Frosted glass SaaS interface restyle, soft depth, muted indigo-teal accents, "
        "clean cards and charts, photoreal materials, keep composition of source UI, "
        "8k product marketing still"
    ),
    "dark_saas": (
        "Dark modern SaaS marketing screenshot restyle, charcoal panels, crisp white text "
        "blocks as shapes, emerald accent highlights, soft shadows, professional "
        "landing-page aesthetic, ultra sharp"
    ),
}

VIDEO_MOTION_PROMPT = (
    "slow cinematic orbit, glowing energy particles, rotating gears and iridescent light "
    "reflections, smooth 24fps, premium VFX"
)


class ArtRestylerError(RuntimeError):
    """Fail-closed restyle error (never invent a substitute plate)."""


def log(msg: str) -> None:
    print(f"[art-restyler] {msg}", flush=True)


def resolve_prompt(*, style: str | None, prompt: str | None) -> str:
    style_key = (style or "").strip().lower()
    custom = " ".join((prompt or "").split()).strip()
    if style_key and style_key in STYLE_PRESETS:
        base = STYLE_PRESETS[style_key]
        return f"{base}. {custom}".strip() if custom else base
    if custom:
        return custom
    if style_key:
        raise ArtRestylerError(
            f"Unknown style {style_key!r}; use one of {sorted(STYLE_PRESETS)} or pass --prompt"
        )
    raise ArtRestylerError("Provide --style (cyber_clockwork|crystal_lotus|neon_nexus) or --prompt")


# Fail-closed path roots (resolved). Write stays under uploads/out only.
_READ_ROOTS = (
    UPLOADS.resolve(),
    (ROOT / "out").resolve(),
    (ROOT / "public" / "models3d").resolve(),
    (ROOT / "public" / "cinema").resolve(),
)
_WRITE_ROOTS = (
    UPLOADS.resolve(),
    (ROOT / "out").resolve(),
)


def _is_under(path: Path, root: Path) -> bool:
    try:
        path.resolve().relative_to(root.resolve())
        return True
    except ValueError:
        return False


def resolve_path(raw: str | None, *, purpose: str = "read") -> Path | None:
    """Resolve a path under allowed roots. purpose=read|write. Raises ArtRestylerError on escape."""
    if not raw:
        return None
    purpose_l = (purpose or "read").strip().lower()
    if purpose_l not in {"read", "write"}:
        raise ArtRestylerError(f"resolve_path purpose must be read|write, got {purpose!r}")
    path = Path(raw)
    if not path.is_absolute():
        path = (ROOT / path).resolve()
    else:
        path = path.resolve()
    roots = _WRITE_ROOTS if purpose_l == "write" else _READ_ROOTS
    if not any(_is_under(path, root) for root in roots):
        # out/ may be a junction (e.g. D:\DUP_Media\out) — never require relative_to(ROOT).
        labels = []
        for r in roots:
            try:
                labels.append(str(r.relative_to(ROOT)).replace("\\", "/"))
            except ValueError:
                labels.append(str(r).replace("\\", "/"))
        raise ArtRestylerError(f"path refused ({purpose_l}): must be under {', '.join(labels)}")
    return path


def slugify(raw: str) -> str:
    s = "".join(c if c.isalnum() or c in "-_" else "_" for c in (raw or "").strip())
    s = s.strip("._") or "art"
    if ".." in s or "/" in s or "\\" in s:
        raise ArtRestylerError(f"invalid slug {raw!r}")
    return s[:64]


def validate_hf_space(space: str | None) -> str | None:
    if space is None:
        return None
    text = str(space).strip()
    if not text:
        return None
    if not re.fullmatch(r"[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+", text):
        raise ArtRestylerError(
            f"invalid HF Space {space!r}; expected OWNER/SPACE (letters, digits, _.-)"
        )
    return text


def clamp_image_dims(width: int, height: int) -> tuple[int, int]:
    w, h = int(width), int(height)
    if w < 64 or h < 64 or w > 4096 or h > 4096:
        raise ArtRestylerError(f"width/height out of range (64..4096): got {w}x{h}")
    return w, h


def deterministic_seed(*parts: str) -> int:
    digest = hashlib.sha256(":".join(parts).encode("utf-8")).hexdigest()
    return int(digest[:8], 16) % 2_147_483_647


def pollinations_url(
    prompt: str,
    *,
    width: int,
    height: int,
    seed: int,
    model: str | None = "flux",
) -> str:
    q = urllib.parse.quote(prompt.strip() or "abstract neon", safe="")
    # flux follows subject prompts better than the default; nologo needs key on some tiers.
    model_q = f"&model={urllib.parse.quote(str(model))}" if model else ""
    return (
        f"{POLLINATIONS_BASE}/{q}"
        f"?width={int(width)}&height={int(height)}&seed={int(seed)}"
        f"&nologo=true&enhance=true{model_q}"
    )


def _download_url(url: str, dest: Path, *, min_bytes: int, timeout: float = 90.0, attempts: int = 3) -> Path:
    dest.parent.mkdir(parents=True, exist_ok=True)
    last_err = "unknown"
    for attempt in range(attempts):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": "dup-presenter-art-restyler/1.0"})
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                body = resp.read()
            if len(body) < min_bytes:
                last_err = f"payload too small ({len(body)} B < {min_bytes})"
                time.sleep(1.0 + attempt)
                continue
            dest.write_bytes(body)
            return dest
        except SecretLeakError:
            raise
        except urllib.error.HTTPError as exc:
            if exc.code in {401, 402, 403, 429}:
                raise ArtRestylerError(
                    f"pollinations/HTTP {exc.code}: {exc.reason}. "
                    "Quota or rate limit — retry later or use --provider comfyui / hf_space."
                ) from exc
            last_err = f"HTTPError: {exc.code} {exc.reason}"
            time.sleep(1.5 * (attempt + 1))
        except (urllib.error.URLError, OSError, TimeoutError) as exc:
            last_err = f"{type(exc).__name__}: {exc}"
            time.sleep(1.5 * (attempt + 1))
    raise ArtRestylerError(f"download failed: {last_err}")


def restyle_pollinations(
    prompt: str,
    out: Path,
    *,
    width: int = DEFAULT_WIDTH,
    height: int = DEFAULT_HEIGHT,
    seed: int | None = None,
    model: str | None = "flux",
    randomize_seed: bool = False,
) -> Path:
    if seed is not None:
        seed_i = int(seed)
    elif randomize_seed:
        seed_i = int(time.time() * 1000) % 2_147_483_647
    else:
        seed_i = int(deterministic_seed(prompt, str(out)))
    url = pollinations_url(prompt, width=width, height=height, seed=seed_i, model=model)
    log(f"pollinations seed={seed_i} model={model or 'default'}")
    try:
        return _download_url(url, out, min_bytes=MIN_IMAGE_BYTES)
    except SecretLeakError as exc:
        raise ArtRestylerError(
            f"{exc}. Grant egress: python scripts/egress_approve.py --host image.pollinations.ai"
        ) from exc


def restyle_comfyui(
    *,
    input_image: Path,
    prompt: str,
    out: Path,
    slug: str,
) -> Path:
    if not input_image.is_file():
        raise ArtRestylerError(f"comfyui requires --input image; missing {input_image}")
    cmd = [
        sys.executable,
        str(SCRIPTS / "comfyui_bridge.py"),
        "--image",
        str(input_image),
        "--prompt",
        prompt,
        "--slug",
        slug,
    ]
    proc = subprocess.run(cmd, cwd=str(ROOT), capture_output=True, text=True)
    if proc.returncode != 0:
        blob = ((proc.stdout or "") + "\n" + (proc.stderr or "")).strip()
        raise ArtRestylerError(blob or f"comfyui_bridge exited {proc.returncode}")
    # Bridge writes public/uploads/comfy_<slug>.png — copy/rename to requested out
    src = UPLOADS / f"comfy_{slug}.png"
    if not src.is_file():
        # last non-empty stdout line may be relative path
        for line in reversed((proc.stdout or "").splitlines()):
            line = line.strip()
            if line.endswith(".png"):
                cand = ROOT / line if not Path(line).is_absolute() else Path(line)
                if cand.is_file():
                    src = cand
                    break
    if not src.is_file():
        raise ArtRestylerError("comfyui_bridge finished but output PNG not found")
    out.parent.mkdir(parents=True, exist_ok=True)
    if src.resolve() != out.resolve():
        shutil.copy2(src, out)
    return out


def _require_gradio_client():
    try:
        from gradio_client import Client  # type: ignore

        return Client
    except ImportError as exc:
        raise ArtRestylerError(
            "gradio_client is not installed. Optional install: "
            "python -m pip install gradio_client  "
            "(kept optional so light environments stay lean)"
        ) from exc


def _gradio_file(path: Path):
    try:
        from gradio_client import handle_file  # type: ignore

        return handle_file(str(path))
    except Exception:
        return str(path)


def _extract_media_path(result: Any, *, suffixes: tuple[str, ...]) -> Path | None:
    """Best-effort unwrap Gradio predict() payloads into a local media Path."""
    suf = tuple(s.lower() for s in suffixes)

    def _ok(p: Path) -> bool:
        return p.is_file() and p.suffix.lower() in suf

    if isinstance(result, (str, Path)):
        cand = Path(result)
        return cand if _ok(cand) else None
    if isinstance(result, dict):
        # Gradio Video payloads often look like {"video": "/tmp/....mp4", "subtitles": None}
        for key in ("video", "path", "name", "url"):
            if key in result and isinstance(result[key], (str, Path)):
                cand = Path(str(result[key]).split("?")[0])
                if _ok(cand):
                    return cand
        for v in result.values():
            found = _extract_media_path(v, suffixes=suffixes)
            if found:
                return found
        return None
    if isinstance(result, (list, tuple)):
        for item in result:
            found = _extract_media_path(item, suffixes=suffixes)
            if found:
                return found
    return None


def restyle_hf_space_image(
    *,
    prompt: str,
    out: Path,
    space: str,
    input_image: Path | None,
    strength: float = 0.55,
) -> Path:
    space = (space or "").strip()
    if not space:
        raise ArtRestylerError(
            "hf_space requires --space OWNER/SPACE (public Hugging Face Space for img2img / T2I)"
        )
    Client = _require_gradio_client()
    log(f"hf_space connect {space}")
    try:
        client = Client(space)
    except Exception as exc:  # noqa: BLE001
        raise ArtRestylerError(
            f"HF Space {space!r} unavailable or ZeroGPU quota exhausted: {exc}. "
            "Retry later, pick another --space, or use --provider pollinations / comfyui."
        ) from exc

    # Best-effort API call shapes — Spaces differ; try common img2img signatures.
    errors: list[str] = []
    candidates: list[tuple[str, tuple[Any, ...], dict[str, Any]]] = []
    strength = max(0.05, min(1.0, float(strength)))
    if input_image and input_image.is_file():
        img_ref = _gradio_file(input_image)
        # FLUX Redux (composition-preserving variations — no prompt)
        candidates.append(("/infer", (img_ref, 42, False, 1024, 1024, 3.5, 28), {}))
        # FLUX.1-schnell img2img
        candidates.append(("/process_images", (img_ref, prompt, strength, 42, 8), {}))
        # Common Gradio img2img: (image, prompt) or (image, prompt, guidance, steps, seed, strength)
        candidates.append(("/generate", (img_ref, prompt), {}))
        candidates.append(("/predict", (img_ref, prompt), {}))
        candidates.append(("predict", (img_ref, prompt), {}))
        candidates.append(("/predict", (img_ref, prompt, 7.5, 28, 42, strength), {}))
        candidates.append(("predict", (img_ref, prompt, 7.5, 28, 42, strength), {}))
        candidates.append(("predict", (), {"image": img_ref, "prompt": prompt}))
        candidates.append(("predict", (), {"init_image": img_ref, "prompt": prompt}))
        candidates.append(("/infer", (img_ref, prompt, 7.5, 28, 42, strength), {}))
    candidates.append(("/predict", (prompt,), {}))
    candidates.append(("predict", (prompt,), {}))
    candidates.append(("predict", (), {"prompt": prompt}))

    result: Any = None
    for api_name, args, kwargs in candidates:
        try:
            if api_name.startswith("/"):
                result = client.predict(*args, api_name=api_name, **kwargs)
            else:
                result = client.predict(*args, **kwargs)
            break
        except Exception as exc:  # noqa: BLE001
            errors.append(f"{api_name}: {exc}")
            result = None
    if result is None:
        raise ArtRestylerError(
            "HF Space predict failed for all tried signatures. "
            f"Last errors: {' | '.join(errors[-3:])}. "
            "Pass a Space with a simple (prompt) or (image, prompt) API, or use pollinations."
        )

    path_out = _extract_media_path(result, suffixes=(".png", ".jpg", ".jpeg", ".webp"))
    if path_out is None and isinstance(result, (str, Path)):
        # Some Spaces return a bare path string even if suffix is unusual.
        cand = Path(str(result))
        if cand.is_file():
            path_out = cand
    if path_out is None:
        raise ArtRestylerError(f"HF Space returned no image file: {type(result).__name__}")
    out.parent.mkdir(parents=True, exist_ok=True)
    if path_out.suffix.lower() in {".webp", ".jpg", ".jpeg"} and out.suffix.lower() == ".png":
        try:
            from PIL import Image

            Image.open(path_out).convert("RGB").save(out, "PNG")
        except Exception:
            shutil.copy2(path_out, out)
    else:
        shutil.copy2(path_out, out)
    if out.stat().st_size < MIN_IMAGE_BYTES:
        raise ArtRestylerError(f"HF Space image too small ({out.stat().st_size} B)")
    return out


def animate_hf_space_video(
    *,
    input_image: Path,
    out: Path,
    space: str,
    prompt: str | None = None,
) -> Path:
    if not input_image.is_file():
        raise ArtRestylerError(f"video mode requires --input PNG; missing {input_image}")
    space = (space or "").strip()
    if not space:
        raise ArtRestylerError(
            "video + hf_space requires --space OWNER/SPACE (Wan / LTX-Video Gradio Space). "
            "If the Space is busy, use the still in a broll_cinematic slide (local Ken Burns) instead."
        )
    Client = _require_gradio_client()
    motion = (prompt or VIDEO_MOTION_PROMPT).strip()
    log(f"hf_space I2V {space}")
    try:
        client = Client(space)
    except Exception as exc:  # noqa: BLE001
        raise ArtRestylerError(
            f"I2V Space {space!r} unavailable: {exc}. "
            "Fail-closed — use broll_cinematic with the static art plate (local Ken Burns) instead of inventing a clip."
        ) from exc

    img_ref = _gradio_file(input_image)
    # Prompt must often be >= ~50 chars for LTX-style Spaces.
    if len(motion) < 50:
        motion = f"{motion}. Cinematic lighting, detailed reflections, premium VFX plate."
    neg = "worst quality, inconsistent motion, blurry, jittery, distorted"
    errors: list[str] = []
    result: Any = None
    for api_name, args, kwargs in (
        # LTX distilled (preferred when --space is Lightricks/ltx-video-distilled)
        (
            # LTX distilled ZeroGPU (2026-12): height=512 width=704 duration≈2s
            "/image_to_video",
            (
                motion,
                neg,
                img_ref,
                None,
                512,
                704,
                "image-to-video",
                2,
                9,
                42,
                False,
                1.0,
                True,
            ),
            {},
        ),
        # multimodalart SVD: /video(image, seed, randomize_seed, motion_bucket_id, fps_id)
        ("/video", (img_ref, 42, False, 120, 8), {}),
        ("/predict", (img_ref, motion), {}),
        ("predict", (img_ref, motion), {}),
        ("predict", (), {"image": img_ref, "prompt": motion}),
        ("predict", (motion, img_ref), {}),
        ("/i2v", (img_ref, motion), {}),
        ("predict", (motion, img_ref, True, -1), {}),  # Wan-like: prompt, image, watermark, seed
    ):
        try:
            if api_name.startswith("/"):
                result = client.predict(*args, api_name=api_name, **kwargs)
            else:
                result = client.predict(*args, **kwargs)
            break
        except Exception as exc:  # noqa: BLE001
            errors.append(f"{api_name}: {exc}")
            result = None
    if result is None:
        raise ArtRestylerError(
            "I2V Space predict failed. "
            f"{' | '.join(errors[-3:])}. "
            "Use broll_cinematic with the art PNG instead."
        )

    path_out = _extract_media_path(result, suffixes=(".mp4", ".webm", ".mov"))
    if path_out is None:
        raise ArtRestylerError("I2V Space returned no video file")
    out.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(path_out, out)
    if out.stat().st_size < MIN_VIDEO_BYTES:
        raise ArtRestylerError(f"video too small ({out.stat().st_size} B)")
    _ffprobe_ok(out)
    return out


def _ffprobe_ok(path: Path) -> None:
    ffprobe = shutil.which("ffprobe")
    if not ffprobe:
        # imageio-ffmpeg sometimes ships ffmpeg only — try sibling
        try:
            import imageio_ffmpeg

            ffmpeg = imageio_ffmpeg.get_ffmpeg_exe()
            cand = Path(ffmpeg).with_name("ffprobe.exe" if sys.platform == "win32" else "ffprobe")
            if cand.is_file():
                ffprobe = str(cand)
        except Exception:
            ffprobe = None
    if not ffprobe:
        log("ffprobe not found — skipping stream check (file size already validated)")
        return
    proc = subprocess.run(
        [ffprobe, "-v", "error", "-show_entries", "stream=codec_type", "-of", "json", str(path)],
        capture_output=True,
        text=True,
    )
    if proc.returncode != 0:
        raise ArtRestylerError(f"ffprobe refused {path.name}: {proc.stderr.strip()}")
    try:
        data = json.loads(proc.stdout or "{}")
    except json.JSONDecodeError as exc:
        raise ArtRestylerError(f"ffprobe JSON parse failed: {exc}") from exc
    types = {str(s.get("codec_type")) for s in (data.get("streams") or []) if isinstance(s, dict)}
    if "video" not in types:
        raise ArtRestylerError(f"{path.name} has no video stream (ffprobe)")


def run_image(
    *,
    provider: str,
    style: str | None,
    prompt: str | None,
    input_image: Path | None,
    out: Path,
    slug: str,
    space: str | None,
    offline_only: bool,
    width: int,
    height: int,
    seed: int | None,
    strength: float = 0.55,
) -> Path:
    provider = provider.strip().lower()
    if offline_only and provider in {"pollinations", "hf_space"}:
        raise ArtRestylerError(
            f"--offline-only refuses network provider {provider!r}. "
            "Use --provider comfyui (local) or disable offline-only."
        )
    text = resolve_prompt(style=style, prompt=prompt)
    if provider == "pollinations":
        return restyle_pollinations(text, out, width=width, height=height, seed=seed)
    if provider == "comfyui":
        if input_image is None:
            raise ArtRestylerError("comfyui provider requires --input (reference still)")
        return restyle_comfyui(input_image=input_image, prompt=text, out=out, slug=slug)
    if provider == "hf_space":
        return restyle_hf_space_image(
            prompt=text,
            out=out,
            space=space or "",
            input_image=input_image,
            strength=strength,
        )
    raise ArtRestylerError(f"Unknown provider {provider!r}; use pollinations|hf_space|comfyui")


def run_video(
    *,
    provider: str,
    input_image: Path,
    out: Path,
    space: str | None,
    prompt: str | None,
    offline_only: bool,
) -> Path:
    provider = provider.strip().lower()
    if offline_only:
        raise ArtRestylerError(
            "--offline-only refuses --mode video (needs HF Space network). "
            "Use the art PNG in a broll_cinematic slide for local Ken Burns instead."
        )
    if provider != "hf_space":
        raise ArtRestylerError("video mode currently supports --provider hf_space only")
    return animate_hf_space_video(input_image=input_image, out=out, space=space or "", prompt=prompt)


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--mode", choices=("image", "video"), default="image")
    p.add_argument("--provider", choices=("pollinations", "hf_space", "comfyui"), default="pollinations")
    p.add_argument("--style", choices=tuple(STYLE_PRESETS.keys()), default=None)
    p.add_argument("--prompt", default=None)
    p.add_argument("--input", default=None, help="Reference still (required for comfyui / video)")
    p.add_argument("--out", default=None, help="Output path (default public/uploads/art_<slug>.png)")
    p.add_argument("--slug", default="nexus")
    p.add_argument("--space", default=None, help="HF Space id OWNER/SPACE")
    p.add_argument("--offline-only", action="store_true")
    p.add_argument("--width", type=int, default=DEFAULT_WIDTH)
    p.add_argument("--height", type=int, default=DEFAULT_HEIGHT)
    p.add_argument("--seed", type=int, default=None)
    p.add_argument(
        "--strength",
        type=float,
        default=0.55,
        help="Img2Img denoise strength for Spaces that support it (0.35–0.65 keeps composition)",
    )
    return p.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    try:
        slug = slugify(args.slug)
        inp = resolve_path(args.input, purpose="read")
        space = validate_hf_space(args.space)
        width, height = clamp_image_dims(int(args.width), int(args.height))
    except ArtRestylerError as exc:
        print(f"[art-restyler] FAIL: {exc}", file=sys.stderr)
        return 2

    if args.mode == "image":
        try:
            out = resolve_path(args.out, purpose="write") or (UPLOADS / f"art_{slug}.png")
            path = run_image(
                provider=args.provider,
                style=args.style,
                prompt=args.prompt,
                input_image=inp,
                out=out,
                slug=slug,
                space=space,
                offline_only=bool(args.offline_only),
                width=width,
                height=height,
                seed=args.seed,
                strength=float(args.strength),
            )
        except ArtRestylerError as exc:
            print(f"[art-restyler] FAIL: {exc}", file=sys.stderr)
            return 2
        rel = path.relative_to(ROOT).as_posix() if path.is_relative_to(ROOT) else str(path)
        log(f"OK -> {rel}")
        print(rel)
        return 0

    # video
    if inp is None:
        print("[art-restyler] FAIL: --mode video requires --input art PNG", file=sys.stderr)
        return 2
    try:
        out = resolve_path(args.out, purpose="write") or (UPLOADS / f"clip_{slug}.mp4")
    except ArtRestylerError as exc:
        print(f"[art-restyler] FAIL: {exc}", file=sys.stderr)
        return 2
    assert out is not None
    try:
        path = run_video(
            provider=args.provider,
            input_image=inp,
            out=out,
            space=args.space,
            prompt=args.prompt,
            offline_only=bool(args.offline_only),
        )
    except ArtRestylerError as exc:
        print(f"[art-restyler] FAIL: {exc}", file=sys.stderr)
        return 2
    rel = path.relative_to(ROOT).as_posix() if path.is_relative_to(ROOT) else str(path)
    log(f"OK -> {rel}")
    print(rel)
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except KeyboardInterrupt:
        raise SystemExit(130) from None
