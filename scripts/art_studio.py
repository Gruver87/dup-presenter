"""Image Studio helpers: upload, gallery, allowlisted URL import, instruction edit (fail-closed)."""

from __future__ import annotations

import base64
import hashlib
import json
import os
import re
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent.parent
UPLOADS = ROOT / "public" / "uploads"
MAX_ART_BYTES = 25 * 1024 * 1024
ALLOWED_IMPORT_HOSTS = frozenset(
    {
        "images.pexels.com",
        "www.pexels.com",
        "cdn.pixabay.com",
        "pixabay.com",
        "image.pollinations.ai",
        "i.imgur.com",
        "upload.wikimedia.org",
    }
)
_SAFE_NAME = re.compile(r"[^a-zA-Z0-9._-]+")
FAL_KONTEXT = "fal-ai/flux-pro/kontext"
FAL_KONTEXT_MULTI = "fal-ai/flux-pro/kontext/multi"
FAL_QUEUE = "https://queue.fal.run"
MAX_COMPOSE_IMAGES = 4  # Fal Kontext multi: 2–4 refs


class ArtStudioError(RuntimeError):
    """Fail-closed Image Studio error."""


def _safe_stem(raw: str, fallback: str = "shot") -> str:
    s = _SAFE_NAME.sub("-", (raw or "").strip())[:48].strip("-._")
    return s or fallback


def save_art_upload(raw: bytes, *, filename: str = "", slug: str = "shot") -> dict[str, Any]:
    if not raw or len(raw) < 64:
        raise ArtStudioError("empty image upload")
    if len(raw) > MAX_ART_BYTES:
        raise ArtStudioError(f"image exceeds {MAX_ART_BYTES // (1024 * 1024)} MB limit")
    # Basic magic sniff
    head = raw[:16]
    ext = ".png"
    if head.startswith(b"\xff\xd8\xff"):
        ext = ".jpg"
    elif head.startswith(b"RIFF") and b"WEBP" in raw[:32]:
        ext = ".webp"
    elif head.startswith(b"\x89PNG"):
        ext = ".png"
    else:
        # allow gif
        if head.startswith(b"GIF8"):
            ext = ".gif"
        else:
            name = (filename or "").lower()
            if name.endswith((".jpg", ".jpeg")):
                ext = ".jpg"
            elif name.endswith(".webp"):
                ext = ".webp"
            elif name.endswith(".gif"):
                ext = ".gif"
            elif not name.endswith(".png"):
                raise ArtStudioError("unsupported image type (use png/jpg/webp)")

    UPLOADS.mkdir(parents=True, exist_ok=True)
    stem = _safe_stem(Path(filename).stem if filename else slug, "shot")
    ts = time.strftime("%Y%m%dT%H%M%S")
    digest = hashlib.sha256(raw).hexdigest()[:10]
    out = UPLOADS / f"art_src_{stem}_{ts}_{digest}{ext}"
    out.write_bytes(raw)
    rel = out.relative_to(ROOT).as_posix()
    return {
        "ok": True,
        "file": rel,
        "url": "/" + rel,
        "bytes": len(raw),
        "sha256_10": digest,
        "honesty": "Upload stored locally — not PASS.",
    }


def list_art_gallery(*, limit: int = 40) -> dict[str, Any]:
    UPLOADS.mkdir(parents=True, exist_ok=True)
    files = []
    for p in sorted(UPLOADS.iterdir(), key=lambda x: x.stat().st_mtime, reverse=True):
        if not p.is_file():
            continue
        if p.suffix.lower() not in {".png", ".jpg", ".jpeg", ".webp", ".gif"}:
            continue
        if not (p.name.startswith("art_") or p.name.startswith("comfy_") or p.name.startswith("brand_")):
            # still include generic recent images under uploads for studio
            if not p.name.lower().endswith((".png", ".jpg", ".jpeg", ".webp")):
                continue
        files.append(
            {
                "name": p.name,
                "file": p.relative_to(ROOT).as_posix(),
                "url": "/" + p.relative_to(ROOT).as_posix(),
                "bytes": p.stat().st_size,
                "mtime": int(p.stat().st_mtime),
            }
        )
        if len(files) >= max(1, min(int(limit), 100)):
            break
    return {"ok": True, "count": len(files), "items": files, "ready": False}


def import_image_url(url: str, *, slug: str = "web", offline_only: bool = False) -> dict[str, Any]:
    if offline_only:
        raise ArtStudioError("offline_only refuses URL import — turn Internet ON in sidebar")
    raw_url = (url or "").strip()
    if not raw_url.startswith("https://"):
        raise ArtStudioError("URL must be https (http/file/data refused)")
    parsed = urllib.parse.urlsplit(raw_url)
    host = (parsed.hostname or "").lower()
    if host not in ALLOWED_IMPORT_HOSTS:
        raise ArtStudioError(
            f"host {host!r} not in allowlist {sorted(ALLOWED_IMPORT_HOSTS)}; "
            "use Pexels/Pixabay/Pollinations CDN links"
        )
    req = urllib.request.Request(
        raw_url,
        headers={"User-Agent": "dup-presenter-art-studio/1.0", "Accept": "image/*,*/*"},
        method="GET",
    )
    try:
        with urllib.request.urlopen(req, timeout=60) as resp:
            data = resp.read(MAX_ART_BYTES + 1)
            ctype = (resp.headers.get("Content-Type") or "").split(";")[0].strip().lower()
    except (urllib.error.URLError, TimeoutError, OSError) as exc:
        raise ArtStudioError(f"download failed: {exc}") from exc
    if len(data) > MAX_ART_BYTES:
        raise ArtStudioError("downloaded image too large")
    if ctype and not ctype.startswith("image/") and "octet-stream" not in ctype:
        # still try magic sniff in save_art_upload
        pass
    name = Path(parsed.path).name or f"{slug}.jpg"
    return save_art_upload(data, filename=name, slug=slug)


def _data_uri(path: Path) -> str:
    raw = path.read_bytes()
    if len(raw) > MAX_ART_BYTES:
        raise ArtStudioError(f"source exceeds {MAX_ART_BYTES // (1024 * 1024)} MB")
    ext = path.suffix.lower()
    mime = "image/png" if ext == ".png" else ("image/webp" if ext == ".webp" else "image/jpeg")
    return f"data:{mime};base64,{base64.b64encode(raw).decode('ascii')}"


def _fal_http_json(method: str, url: str, *, headers: dict[str, str], payload: dict | None = None) -> dict[str, Any]:
    data = None if payload is None else json.dumps(payload).encode("utf-8")
    req = urllib.request.Request(url, data=data, headers=headers, method=method)
    try:
        with urllib.request.urlopen(req, timeout=120) as resp:
            return json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        detail = exc.read().decode("utf-8", errors="replace")[:500]
        raise ArtStudioError(f"Fal HTTP {exc.code}: {detail}") from exc
    except (urllib.error.URLError, TimeoutError, OSError, json.JSONDecodeError) as exc:
        raise ArtStudioError(f"Fal request failed: {exc}") from exc


def build_edit_prompt(instruction: str) -> str:
    """Keep character; apply user edit. English instruction works best for Kontext."""
    text = " ".join((instruction or "").split())
    if len(text) < 3:
        raise ArtStudioError("напиши что изменить (например: меч в руках, тёмный фон)")
    return (
        "Edit this exact image. Keep the same character, face, pose, framing and art style. "
        f"Apply only this change: {text}. "
        "Do not replace the subject with a different object or logo."
    )


def build_compose_prompt(instruction: str, *, labels: list[str] | None = None) -> str:
    """Multi-ref compose: name objects, not 'first/second image' (Kontext matches by content)."""
    text = " ".join((instruction or "").split())
    if len(text) < 3:
        raise ArtStudioError(
            "опиши сборку: например «девушка в шляпе, меч в руке, кольцо на пальце»"
        )
    names = [(_SAFE_NAME.sub("-", (x or "").strip())[:40].strip("-._") or f"ref{i + 1}") for i, x in enumerate(labels or [])]
    named = ""
    if names:
        named = " Reference roles (match by look, not array order): " + "; ".join(
            f"{n}" for n in names
        ) + "."
    return (
        "Compose ONE coherent photoreal/cinematic still from the given reference images. "
        "Keep the main character's face, identity and body proportions from the character reference. "
        "Place each accessory/object from its reference onto that same person naturally "
        "(correct scale, lighting, contact shadows, no collage seams, no smear mashup). "
        f"User intent: {text}.{named} "
        "Single unified scene — not a split collage or blended ghosting."
    )


def _fal_auth_headers() -> dict[str, str]:
    key = (os.environ.get("FAL_KEY") or "").strip()
    if not key:
        raise ArtStudioError("FAL_KEY missing — нужен для Fal Kontext")
    return {
        "Authorization": f"Key {key}",
        "Content-Type": "application/json",
        "Accept": "application/json",
        "User-Agent": "dup-presenter-art-studio/1.0",
    }


def _fal_queue_and_download(
    endpoint: str,
    payload: dict[str, Any],
    *,
    poll_timeout_sec: float = 180.0,
) -> bytes:
    headers = _fal_auth_headers()
    queued = _fal_http_json("POST", f"{FAL_QUEUE}/{endpoint}", headers=headers, payload=payload)
    status_url = str(queued.get("status_url") or "")
    response_url = str(queued.get("response_url") or "")
    if not status_url.startswith(f"{FAL_QUEUE}/") or not response_url.startswith(f"{FAL_QUEUE}/"):
        raise ArtStudioError(f"Fal returned untrusted poll URLs: {list(queued.keys())}")
    deadline = time.monotonic() + max(30.0, float(poll_timeout_sec))
    final: dict[str, Any] | None = None
    while time.monotonic() < deadline:
        st = _fal_http_json("GET", status_url, headers=headers)
        state = str(st.get("status") or "").upper()
        if state == "COMPLETED":
            final = _fal_http_json("GET", response_url, headers=headers)
            break
        if state in {"FAILED", "CANCELLED", "CANCELED"}:
            raise ArtStudioError(f"Fal job failed: {st.get('error') or state}")
        time.sleep(1.5)
    if final is None:
        raise ArtStudioError(f"Fal timed out after {poll_timeout_sec:.0f}s")

    images = final.get("images") or ((final.get("data") or {}).get("images") if isinstance(final.get("data"), dict) else None) or []
    url = ""
    if isinstance(images, list) and images:
        first = images[0]
        if isinstance(first, dict):
            url = str(first.get("url") or "")
        elif isinstance(first, str):
            url = first
    if not url:
        url = str(final.get("image") or final.get("url") or "")
    if not url.startswith("https://"):
        raise ArtStudioError(f"Fal completed without https image url: {list(final.keys())}")

    req = urllib.request.Request(url, headers={"User-Agent": "dup-presenter-art-studio/1.0"}, method="GET")
    try:
        with urllib.request.urlopen(req, timeout=120) as resp:
            body = resp.read(MAX_ART_BYTES + 1)
    except (urllib.error.URLError, TimeoutError, OSError) as exc:
        raise ArtStudioError(f"download Fal image failed: {exc}") from exc
    if len(body) > MAX_ART_BYTES or len(body) < 64:
        raise ArtStudioError("Fal image size invalid")
    return body


def edit_image_fal(
    src: Path,
    instruction: str,
    *,
    slug: str = "edit",
    offline_only: bool = False,
    poll_timeout_sec: float = 180.0,
) -> dict[str, Any]:
    """Instruction edit via Fal FLUX Kontext — uses the source pixels (not a fresh T2I)."""
    if offline_only:
        raise ArtStudioError("offline_only refuses Fal edit — turn Internet ON")
    if not src.is_file():
        raise ArtStudioError(f"source missing: {src}")
    prompt = build_edit_prompt(instruction)
    body = _fal_queue_and_download(
        FAL_KONTEXT,
        {
            "prompt": prompt,
            "image_url": _data_uri(src),
            "output_format": "png",
            "num_images": 1,
        },
        poll_timeout_sec=poll_timeout_sec,
    )
    res = _write_edit_png(body, slug=slug, provider="fal")
    res["model"] = FAL_KONTEXT
    res["instruction"] = instruction.strip()
    res["honesty"] = "Instruction edit via Fal Kontext — not PASS / soak. Paid Fal call."
    return res


def compose_images_fal(
    paths: list[Path],
    instruction: str,
    *,
    labels: list[str] | None = None,
    slug: str = "compose",
    offline_only: bool = False,
    poll_timeout_sec: float = 180.0,
) -> dict[str, Any]:
    """Multi-reference compose via Fal Kontext /multi — character + props → one coherent still."""
    if offline_only:
        raise ArtStudioError("offline_only refuses compose — turn Internet ON")
    clean: list[Path] = []
    for p in paths:
        if p is None:
            continue
        path = Path(p)
        if not path.is_file():
            raise ArtStudioError(f"compose source missing: {path}")
        clean.append(path)
    if len(clean) < 2:
        raise ArtStudioError("нужно минимум 2 картинки: персонаж + хотя бы один референс (меч/шляпа/…)")
    if len(clean) > MAX_COMPOSE_IMAGES:
        raise ArtStudioError(f"максимум {MAX_COMPOSE_IMAGES} картинки за раз (Fal Kontext multi)")
    prompt = build_compose_prompt(instruction, labels=labels)
    body = _fal_queue_and_download(
        FAL_KONTEXT_MULTI,
        {
            "prompt": prompt,
            "image_urls": [_data_uri(p) for p in clean],
            "output_format": "png",
            "num_images": 1,
            "enhance_prompt": False,
            "guidance_scale": 3.5,
        },
        poll_timeout_sec=poll_timeout_sec,
    )
    res = _write_edit_png(body, slug=slug, provider="fal-multi")
    # Prefer art_compose_* naming for gallery clarity
    src_written = ROOT / res["file"]
    if src_written.is_file():
        stem = _safe_stem(slug, "compose")
        ts = time.strftime("%Y%m%dT%H%M%S")
        digest = hashlib.sha256(body).hexdigest()[:10]
        renamed = UPLOADS / f"art_compose_{stem}_{ts}_{digest}.png"
        renamed.write_bytes(body)
        try:
            src_written.unlink(missing_ok=True)
        except OSError:
            pass
        rel = renamed.relative_to(ROOT).as_posix()
        res["file"] = rel
        res["url"] = "/" + rel
    res["model"] = FAL_KONTEXT_MULTI
    res["instruction"] = instruction.strip()
    res["refs"] = [p.name for p in clean]
    res["labels"] = list(labels or [])
    res["honesty"] = (
        "Multi-ref compose via Fal Kontext /multi — coherent scene, not collage smear. "
        "Paid Fal call; not PASS / soak."
    )
    return res


def _write_edit_png(body: bytes, *, slug: str, provider: str) -> dict[str, Any]:
    if len(body) > MAX_ART_BYTES or len(body) < 64:
        raise ArtStudioError("edited image size invalid")
    UPLOADS.mkdir(parents=True, exist_ok=True)
    stem = _safe_stem(slug, "edit")
    ts = time.strftime("%Y%m%dT%H%M%S")
    digest = hashlib.sha256(body).hexdigest()[:10]
    out = UPLOADS / f"art_edit_{stem}_{ts}_{digest}.png"
    out.write_bytes(body)
    rel = out.relative_to(ROOT).as_posix()
    return {
        "ok": True,
        "file": rel,
        "url": "/" + rel,
        "provider": provider,
        "bytes": len(body),
        "ready": False,
    }


def _multipart_image_body(
    *,
    raw: bytes,
    filename: str,
    mime: str,
    fields: dict[str, str],
    image_field: str = "image",
) -> tuple[bytes, str]:
    boundary = f"----DupArt{hashlib.md5(raw[:64] + os.urandom(4)).hexdigest()[:12]}"
    chunks: list[bytes] = []
    for name, value in fields.items():
        chunks.append(
            (
                f"--{boundary}\r\n"
                f'Content-Disposition: form-data; name="{name}"\r\n\r\n'
                f"{value}\r\n"
            ).encode("utf-8")
        )
    chunks.append(
        (
            f"--{boundary}\r\n"
            f'Content-Disposition: form-data; name="{image_field}"; filename="{filename}"\r\n'
            f"Content-Type: {mime}\r\n\r\n"
        ).encode("utf-8")
    )
    chunks.append(raw)
    chunks.append(f"\r\n--{boundary}--\r\n".encode("utf-8"))
    return b"".join(chunks), boundary


def _parse_edit_response_bytes(payload: bytes, ctype: str) -> bytes:
    ctype_l = (ctype or "").lower()
    if "application/json" in ctype_l:
        data = json.loads(payload.decode("utf-8", errors="replace"))
        arr = data.get("data") if isinstance(data, dict) else None
        if isinstance(arr, list) and arr:
            item = arr[0] if isinstance(arr[0], dict) else {}
            b64 = str(item.get("b64_json") or "")
            if b64:
                return base64.b64decode(b64)
            img_url = str(item.get("url") or "")
            if img_url.startswith("https://"):
                req2 = urllib.request.Request(
                    img_url,
                    headers={"User-Agent": "dup-presenter-art-studio/1.0"},
                    method="GET",
                )
                with urllib.request.urlopen(req2, timeout=120) as resp2:
                    return resp2.read(MAX_ART_BYTES + 1)
        # HF / generic: {"image": "data:image/png;base64,..."} or path url
        if isinstance(data, dict):
            for key in ("image", "output", "result"):
                val = data.get(key)
                if isinstance(val, str) and val.startswith("data:image") and "," in val:
                    return base64.b64decode(val.split(",", 1)[1])
                if isinstance(val, str) and val.startswith("https://"):
                    with urllib.request.urlopen(
                        urllib.request.Request(val, headers={"User-Agent": "dup-presenter-art-studio/1.0"}),
                        timeout=120,
                    ) as resp2:
                        return resp2.read(MAX_ART_BYTES + 1)
            if isinstance(data.get("images"), list) and data["images"]:
                first = data["images"][0]
                if isinstance(first, str) and first.startswith("data:image") and "," in first:
                    return base64.b64decode(first.split(",", 1)[1])
        raise ArtStudioError(f"JSON without image: {list(data)[:8] if isinstance(data, dict) else type(data)}")
    if payload[:8].startswith(b"\x89PNG") or payload[:3] == b"\xff\xd8\xff" or b"WEBP" in payload[:16]:
        return payload
    raise ArtStudioError(f"unexpected content-type {ctype!r} size={len(payload)}")


def edit_image_pollinations(
    src: Path,
    instruction: str,
    *,
    slug: str = "edit",
    offline_only: bool = False,
) -> dict[str, Any]:
    """Free Pollinations image edit (multipart). Prefer /prompt/{p} + image — not GET T2I."""
    if offline_only:
        raise ArtStudioError("offline_only refuses Pollinations edit — turn Internet ON")
    if not src.is_file():
        raise ArtStudioError(f"source missing: {src}")
    prompt = build_edit_prompt(instruction)
    raw = src.read_bytes()
    if len(raw) > MAX_ART_BYTES:
        raise ArtStudioError("source too large")
    filename = src.name or "source.png"
    mime = "image/png" if src.suffix.lower() == ".png" else "image/jpeg"
    body_edits, boundary_edits = _multipart_image_body(
        raw=raw,
        filename=filename,
        mime=mime,
        fields={"prompt": prompt, "model": "kontext"},
    )
    body_prompt, boundary_prompt = _multipart_image_body(
        raw=raw,
        filename=filename,
        mime=mime,
        fields={"model": "kontext"},
    )
    encoded = urllib.parse.quote(prompt[:900], safe="")
    # Free paths: prompt-URL multipart (DeepSeek), then OpenAI-compatible edits hosts.
    attempts: list[tuple[str, bytes, str]] = [
        (f"https://image.pollinations.ai/prompt/{encoded}", body_prompt, boundary_prompt),
        (f"https://gen.pollinations.ai/prompt/{encoded}", body_prompt, boundary_prompt),
        ("https://image.pollinations.ai/v1/images/edits", body_edits, boundary_edits),
        ("https://gen.pollinations.ai/v1/images/edits", body_edits, boundary_edits),
    ]
    poly_key = (
        os.environ.get("POLLINATIONS_API_KEY")
        or os.environ.get("POLLINATIONS_KEY")
        or ""
    ).strip()
    last_err = "unknown"
    for url, body, boundary in attempts:
        headers = {
            "Content-Type": f"multipart/form-data; boundary={boundary}",
            "Accept": "image/*,application/json",
            "User-Agent": "dup-presenter-art-studio/1.0",
        }
        if poly_key:
            headers["Authorization"] = f"Bearer {poly_key}"
        req = urllib.request.Request(
            url,
            data=body,
            headers=headers,
            method="POST",
        )
        try:
            with urllib.request.urlopen(req, timeout=180) as resp:
                ctype = (resp.headers.get("Content-Type") or "").lower()
                payload = resp.read(MAX_ART_BYTES + 1)
            out_bytes = _parse_edit_response_bytes(payload, ctype)
            res = _write_edit_png(out_bytes, slug=slug, provider="pollinations")
            res["model"] = "kontext"
            res["instruction"] = instruction.strip()
            res["endpoint"] = url.split("?", 1)[0][:120]
            res["honesty"] = "Free Pollinations edit — not PASS / soak."
            return res
        except ArtStudioError as exc:
            last_err = f"{url}: {exc}"
        except urllib.error.HTTPError as exc:
            last_err = f"{url} HTTP {exc.code}: {exc.read().decode('utf-8', errors='replace')[:240]}"
        except (urllib.error.URLError, TimeoutError, OSError, json.JSONDecodeError, ValueError) as exc:
            last_err = f"{url}: {type(exc).__name__}: {exc}"
    raise ArtStudioError(f"Pollinations edit failed: {last_err}")


def edit_image_hf(
    src: Path,
    instruction: str,
    *,
    slug: str = "edit",
    offline_only: bool = False,
) -> dict[str, Any]:
    """Free-tier Hugging Face Inference img2img / instruct edit (HF_TOKEN optional but preferred)."""
    if offline_only:
        raise ArtStudioError("offline_only refuses HF edit — turn Internet ON")
    if not src.is_file():
        raise ArtStudioError(f"source missing: {src}")
    token = (
        os.environ.get("HF_TOKEN")
        or os.environ.get("HUGGINGFACE_HUB_TOKEN")
        or os.environ.get("HUGGINGFACE_TOKEN")
        or ""
    ).strip()
    prompt = build_edit_prompt(instruction)
    raw = src.read_bytes()
    if len(raw) > MAX_ART_BYTES:
        raise ArtStudioError("source too large")
    # InstructPix2Pix-style + FLUX kontext-dev mirrors (best-effort free tier).
    models = (
        "timbrooks/instruct-pix2pix",
        "black-forest-labs/FLUX.1-Kontext-dev",
    )
    last_err = "unknown"
    for model in models:
        url = f"https://api-inference.huggingface.co/models/{model}"
        payload = json.dumps(
            {
                "inputs": {
                    "image": f"data:image/png;base64,{base64.b64encode(raw).decode('ascii')}",
                    "prompt": prompt,
                },
                "parameters": {"guidance_scale": 7.0, "num_inference_steps": 20},
            }
        ).encode("utf-8")
        headers = {
            "Content-Type": "application/json",
            "Accept": "image/*,application/json",
            "User-Agent": "dup-presenter-art-studio/1.0",
        }
        if token:
            headers["Authorization"] = f"Bearer {token}"
        req = urllib.request.Request(url, data=payload, headers=headers, method="POST")
        try:
            with urllib.request.urlopen(req, timeout=180) as resp:
                ctype = (resp.headers.get("Content-Type") or "").lower()
                body = resp.read(MAX_ART_BYTES + 1)
            out_bytes = _parse_edit_response_bytes(body, ctype)
            res = _write_edit_png(out_bytes, slug=slug, provider="hf")
            res["model"] = model
            res["instruction"] = instruction.strip()
            res["honesty"] = "HF Inference free-tier edit — rate-limited; not PASS / soak."
            return res
        except ArtStudioError as exc:
            last_err = f"{model}: {exc}"
        except urllib.error.HTTPError as exc:
            last_err = f"{model} HTTP {exc.code}: {exc.read().decode('utf-8', errors='replace')[:240]}"
        except (urllib.error.URLError, TimeoutError, OSError, json.JSONDecodeError, ValueError) as exc:
            last_err = f"{model}: {type(exc).__name__}: {exc}"
    raise ArtStudioError(f"HF edit failed: {last_err}")


def edit_image_openai(
    src: Path,
    instruction: str,
    *,
    slug: str = "edit",
    offline_only: bool = False,
) -> dict[str, Any]:
    """OpenAI Images Edits API (key required; may be billed)."""
    if offline_only:
        raise ArtStudioError("offline_only refuses OpenAI edit — turn Internet ON")
    if not src.is_file():
        raise ArtStudioError(f"source missing: {src}")
    key = (os.environ.get("OPENAI_API_KEY") or "").strip()
    if not key:
        raise ArtStudioError("OPENAI_API_KEY missing")
    prompt = build_edit_prompt(instruction)
    raw = src.read_bytes()
    boundary = f"----DupOai{hashlib.md5(raw[:64]).hexdigest()[:12]}"
    mime = "image/png" if src.suffix.lower() == ".png" else "image/jpeg"
    parts: list[bytes] = []
    for name, value in (("prompt", prompt), ("model", "gpt-image-1"), ("n", "1"), ("size", "1024x1024")):
        parts.append(
            (
                f"--{boundary}\r\n"
                f'Content-Disposition: form-data; name="{name}"\r\n\r\n'
                f"{value}\r\n"
            ).encode("utf-8")
        )
    parts.append(
        (
            f"--{boundary}\r\n"
            f'Content-Disposition: form-data; name="image"; filename="{src.name}"\r\n'
            f"Content-Type: {mime}\r\n\r\n"
        ).encode("utf-8")
    )
    parts.append(raw)
    parts.append(f"\r\n--{boundary}--\r\n".encode("utf-8"))
    req = urllib.request.Request(
        "https://api.openai.com/v1/images/edits",
        data=b"".join(parts),
        headers={
            "Authorization": f"Bearer {key}",
            "Content-Type": f"multipart/form-data; boundary={boundary}",
            "User-Agent": "dup-presenter-art-studio/1.0",
        },
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=180) as resp:
            data = json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        raise ArtStudioError(f"OpenAI edit HTTP {exc.code}: {exc.read().decode('utf-8', errors='replace')[:400]}") from exc
    except (urllib.error.URLError, TimeoutError, OSError, json.JSONDecodeError) as exc:
        raise ArtStudioError(f"OpenAI edit failed: {exc}") from exc
    arr = data.get("data") if isinstance(data, dict) else None
    if not isinstance(arr, list) or not arr:
        raise ArtStudioError("OpenAI edit returned no data")
    item = arr[0] if isinstance(arr[0], dict) else {}
    b64 = str(item.get("b64_json") or "")
    if b64:
        out_bytes = base64.b64decode(b64)
    else:
        img_url = str(item.get("url") or "")
        if not img_url.startswith("https://"):
            raise ArtStudioError("OpenAI edit missing b64/url")
        with urllib.request.urlopen(
            urllib.request.Request(img_url, headers={"User-Agent": "dup-presenter-art-studio/1.0"}),
            timeout=120,
        ) as resp:
            out_bytes = resp.read(MAX_ART_BYTES + 1)
    res = _write_edit_png(out_bytes, slug=slug, provider="openai")
    res["model"] = "gpt-image-1"
    res["instruction"] = instruction.strip()
    res["honesty"] = "OpenAI images/edits — may be billed; not PASS / soak."
    return res


def edit_image_auto(
    src: Path,
    instruction: str,
    *,
    slug: str = "edit",
    provider: str = "auto",
    offline_only: bool = False,
    allow_paid: bool = True,
) -> dict[str, Any]:
    """Free-first edit chain: pollinations → hf → (optional) openai → fal.

    ``allow_paid=False`` or provider ``free`` never calls OpenAI/Fal.
    Explicit ``openai``/``fal`` always paid (caller chose them).
    """
    want = (provider or "auto").strip().lower()
    if want in {"fal", "kontext"}:
        res = edit_image_fal(src, instruction, slug=slug, offline_only=offline_only)
        res["is_paid"] = True
        return res
    if want in {"openai", "oai"}:
        res = edit_image_openai(src, instruction, slug=slug, offline_only=offline_only)
        res["is_paid"] = True
        return res
    if want in {"hf", "huggingface", "hugging_face"}:
        res = edit_image_hf(src, instruction, slug=slug, offline_only=offline_only)
        res["is_paid"] = False
        return res
    if want in {"pollinations", "poly"}:
        res = edit_image_pollinations(src, instruction, slug=slug, offline_only=offline_only)
        res["is_paid"] = False
        return res

    free_only = want in {"free"} or not allow_paid
    errors: list[str] = []
    free_chain = (
        ("pollinations", edit_image_pollinations, False),
        ("hf", edit_image_hf, False),
    )
    paid_chain = (
        ("openai", edit_image_openai, True),
        ("fal", edit_image_fal, True),
    )
    chain = free_chain if free_only else free_chain + paid_chain
    for name, fn, paid in chain:
        try:
            res = fn(src, instruction, slug=slug, offline_only=offline_only)
            res["tried"] = [e.split(":", 1)[0] for e in errors] + [name]
            res["chain"] = "free" if free_only else "auto"
            res["is_paid"] = bool(paid)
            return res
        except ArtStudioError as exc:
            errors.append(f"{name}: {exc}")
            continue
    if free_only:
        raise ArtStudioError(
            "Бесплатные провайдеры отказали: "
            + " | ".join(errors[:3])
            + " · включи «платный fallback» или выбери openai/fal / POLLINATIONS_API_KEY"
        )
    raise ArtStudioError("Все провайдеры правки отказали: " + " | ".join(errors[:4]))


def _posix_under_root(path: Path, root: Path | None = None) -> str:
    """Relative posix path; tolerates Windows short (RUNNER~1) vs long path forms."""
    base = (root or ROOT).resolve()
    full = path.resolve()
    try:
        return full.relative_to(base).as_posix()
    except ValueError:
        rel = os.path.relpath(str(full), str(base))
        if rel.startswith(".."):
            raise ArtStudioError(f"path escapes root: {path}") from None
        return Path(rel).as_posix().replace("\\", "/")


def _safe_uploads_path(rel: str) -> Path:
    raw = (rel or "").strip().replace("\\", "/").lstrip("/")
    if not raw or ".." in raw.split("/") or raw.startswith(("http:", "https:")):
        raise ArtStudioError("invalid path")
    # Only public/uploads/*
    if not raw.startswith("public/uploads/"):
        # allow bare filename
        if "/" in raw or "\\" in raw:
            raise ArtStudioError("path must be under public/uploads/")
        raw = f"public/uploads/{raw}"
    path = (ROOT / raw).resolve()
    uploads = UPLOADS.resolve()
    try:
        path.relative_to(uploads)
    except ValueError:
        up = os.path.normcase(str(uploads)).rstrip("\\/")
        full = os.path.normcase(str(path))
        if not (full == up or full.startswith(up + os.sep) or full.startswith(up + "/")):
            raise ArtStudioError("path escapes public/uploads/") from None
    return path


def save_art_named(rel: str, *, name: str = "") -> dict[str, Any]:
    """Copy an uploads image to art_saved_<name>_*.ext (durable alias)."""
    src = _safe_uploads_path(rel)
    if not src.is_file():
        raise ArtStudioError(f"file not found: {rel}")
    stem = _safe_stem(name or src.stem, "saved")
    ts = time.strftime("%Y%m%dT%H%M%S")
    out = UPLOADS / f"art_saved_{stem}_{ts}{src.suffix.lower() or '.png'}"
    out.write_bytes(src.read_bytes())
    r = _posix_under_root(out)
    return {"ok": True, "file": r, "url": "/" + r, "bytes": out.stat().st_size, "ready": False}


def delete_art_file(rel: str) -> dict[str, Any]:
    """Delete one file under public/uploads (art_* / comfy_* / brand_* only)."""
    path = _safe_uploads_path(rel)
    if not path.is_file():
        raise ArtStudioError(f"file not found: {rel}")
    name = path.name.lower()
    if not (
        name.startswith("art_")
        or name.startswith("comfy_")
        or name.startswith("brand_")
    ):
        raise ArtStudioError("delete only art_/comfy_/brand_ uploads (safety)")
    deleted = _posix_under_root(path)
    path.unlink()
    return {"ok": True, "deleted": deleted, "ready": False}
