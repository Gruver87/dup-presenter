"""Fail-closed Image-to-3D (.glb) backend for DUP Presenter 3D Studio.

Supported external Image-to-3D providers (via environment variables):
  1. TRIPO_API_KEY -> Tripo3D OpenAPI v3 (https://openapi.tripo3d.ai/v3)
  2. FAL_KEY       -> Fal.ai TripoSR queue API (https://queue.fal.run/fal-ai/triposr)

Fail-closed policy:
  - If neither key is set, `generate_glb` raises Studio3DError immediately (no silent fallback).
  - TLS verification is always enabled.
  - All saved .glb files are validated for GLB magic header (`glTF`) and capped at 50 MB.
  - Local `.glb` uploads are also supported so existing 3D models can be inspected offline.
"""

from __future__ import annotations

import base64
import contextlib
import hashlib
import json
import os
import re
import socket
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent.parent
PUBLIC_DIR = ROOT / "public"
MODELS_DIR = PUBLIC_DIR / "models3d"

MAX_GLB_BYTES = 100 * 1024 * 1024  # 100 MB (Tripo PBR hero meshes)
MAX_IMG_BYTES = 20 * 1024 * 1024  # 20 MB source image
# Tripo OpenAPI v3 (v2 / api.tripo3d.ai returns 403 for new keys)
TRIPO_BASE = "https://openapi.tripo3d.ai/v3"
TRIPO_MODEL = "v3.1-20260211"
# Web/Remotion-friendly cap (Tripo H3.1 default can exceed 50–80 MB)
TRIPO_FACE_LIMIT = 120_000
FAL_TRIPOSR_URL = "https://queue.fal.run/fal-ai/triposr"
FAL_QUEUE_PREFIX = "https://queue.fal.run/"
POLL_TIMEOUT_SEC = 300.0
POLL_INTERVAL_SEC = 2.5


class Studio3DError(RuntimeError):
    """Raised when 3D generation or GLB validation fails (fail-closed)."""


def configured_provider() -> str | None:
    """Return 'tripo3d', 'fal', or None depending on environment variables."""
    if os.environ.get("TRIPO_API_KEY", "").strip():
        return "tripo3d"
    if os.environ.get("FAL_KEY", "").strip():
        return "fal"
    return None


def _safe_stem(name: str, fallback: str = "model") -> str:
    cleaned = re.sub(r"[^A-Za-z0-9_-]+", "-", str(name or "").strip()).strip("-_")[:48]
    return cleaned or fallback


def validate_glb_bytes(raw: bytes) -> None:
    """Fail-closed validation of GLB binary header (`glTF` magic + size cap)."""
    if not raw or len(raw) < 12:
        raise Studio3DError("Файл слишком мал и не является корректным .glb")
    if len(raw) > MAX_GLB_BYTES:
        mb = round(len(raw) / (1024 * 1024), 1)
        raise Studio3DError(f".glb превышает лимит {MAX_GLB_BYTES // (1024 * 1024)} МБ ({mb} МБ)")
    if raw[:4] != b"glTF":
        raise Studio3DError("Некорректный формат .glb (отсутствует заголовок glTF)")


def save_glb_bytes(raw: bytes, *, name: str = "model", source: str = "local-upload") -> dict[str, Any]:
    """Validate and save a .glb binary under public/models3d/."""
    validate_glb_bytes(raw)
    MODELS_DIR.mkdir(parents=True, exist_ok=True)
    digest = hashlib.sha256(raw).hexdigest()[:10]
    stem = _safe_stem(name)
    fname = f"{stem}_{digest}.glb"
    dest = MODELS_DIR / fname
    tmp = dest.with_suffix(".glb.tmp")
    tmp.write_bytes(raw)
    tmp.replace(dest)
    return {
        "file": f"models3d/{fname}",
        "name": fname,
        "bytes": len(raw),
        "source": source,
        "updated_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
    }


def list_models() -> list[dict[str, Any]]:
    """List saved .glb files in public/models3d/ newest first."""
    if not MODELS_DIR.is_dir():
        return []
    out: list[dict[str, Any]] = []
    for p in sorted(MODELS_DIR.glob("*.glb"), key=lambda x: x.stat().st_mtime, reverse=True):
        st = p.stat()
        out.append({
            "file": f"models3d/{p.name}",
            "name": p.name,
            "bytes": st.st_size,
            "mtime": int(st.st_mtime),
        })
    return out


# Tripo docs still cite cdn.tripo3d.ai, but that name is NXDOMAIN (2026-12). Live downloads
# use openapi-dl.data.tripo3d.com (CloudFront). Some resolvers also fail system DNS for Tripo CDN.
_TRIPO_DEAD_CDN_HOSTS = frozenset({"cdn.tripo3d.ai"})
_TRIPO_LIVE_CDN_HOST = "openapi-dl.data.tripo3d.com"


def _rewrite_stale_tripo_cdn_url(url: str) -> str:
    """Map dead Tripo CDN hostnames onto the live download host; keep path/query/fragment."""
    parsed = urllib.parse.urlparse(str(url))
    host = (parsed.hostname or "").lower().rstrip(".")
    if host not in _TRIPO_DEAD_CDN_HOSTS:
        return str(url)
    # Replace netloc only (preserve userinfo absence, path, query, fragment).
    rebuilt = parsed._replace(netloc=_TRIPO_LIVE_CDN_HOST)
    return urllib.parse.urlunparse(rebuilt)


def _resolve_ipv4_via_doh(host: str) -> str:
    """Resolve A record via Google DoH when system DNS cannot see Tripo CDN hosts."""
    clean = (host or "").strip().lower().rstrip(".")
    if not clean or "/" in clean or ":" in clean:
        raise Studio3DError(f"Некорректный хост для DoH: {host!r}")
    q = urllib.parse.quote(clean, safe="")
    req = urllib.request.Request(
        f"https://dns.google/resolve?name={q}&type=A",
        headers={"Accept": "application/dns-json", "User-Agent": "DUP-Presenter/1.3"},
        method="GET",
    )
    try:
        with urllib.request.urlopen(req, timeout=15) as resp:
            payload = json.loads(resp.read().decode("utf-8"))
    except (urllib.error.URLError, TimeoutError, OSError, json.JSONDecodeError) as exc:
        raise Studio3DError(f"DoH resolve failed for {clean}: {exc}") from exc
    for ans in payload.get("Answer") or []:
        if int(ans.get("type") or 0) != 1:
            continue
        ip = str(ans.get("data") or "").strip()
        if re.fullmatch(r"\d{1,3}(?:\.\d{1,3}){3}", ip):
            return ip
    raise Studio3DError(f"DoH returned no A record for {clean}")


@contextlib.contextmanager
def _pin_host_ipv4(host: str, ipv4: str):
    """Temporarily pin getaddrinfo(host) → ipv4 so urllib keeps the hostname (SNI/Host/egress)."""
    clean_host = host.lower().rstrip(".")
    original = socket.getaddrinfo

    def _patched(name: str, port: int | str | None, *args: Any, **kwargs: Any):  # noqa: ANN401
        if str(name).lower().rstrip(".") == clean_host:
            return [
                (
                    socket.AF_INET,
                    socket.SOCK_STREAM,
                    socket.IPPROTO_TCP,
                    "",
                    (ipv4, int(port or 0)),
                )
            ]
        return original(name, port, *args, **kwargs)

    socket.getaddrinfo = _patched  # type: ignore[assignment]
    try:
        yield
    finally:
        socket.getaddrinfo = original  # type: ignore[assignment]


def _download_glb_bytes(url: str) -> bytes:
    req = urllib.request.Request(url, headers={"User-Agent": "DUP-Presenter/1.3"})
    chunks: list[bytes] = []
    total = 0
    with urllib.request.urlopen(req, timeout=60) as resp:
        if not str(resp.geturl()).startswith("https://"):
            raise Studio3DError("Ссылка на .glb перенаправила на небезопасный адрес (не https://)")
        while True:
            ch = resp.read(256 * 1024)
            if not ch:
                break
            total += len(ch)
            if total > MAX_GLB_BYTES:
                raise Studio3DError("Скачанный .glb превышает лимит 50 МБ")
            chunks.append(ch)
    return b"".join(chunks)


def _download_glb(url: str) -> bytes:
    if not str(url).startswith("https://"):
        raise Studio3DError("3D API вернул небезопасную ссылку на .glb (ожидается https://)")
    target = _rewrite_stale_tripo_cdn_url(str(url))
    host = (urllib.parse.urlparse(target).hostname or "").lower().rstrip(".")
    try:
        return _download_glb_bytes(target)
    except Studio3DError:
        raise
    except (urllib.error.URLError, TimeoutError, OSError) as first_exc:
        # System DNS often fails for Tripo CDN even when the name is live on public resolvers.
        try:
            ipv4 = _resolve_ipv4_via_doh(host)
            with _pin_host_ipv4(host, ipv4):
                return _download_glb_bytes(target)
        except Studio3DError as doh_exc:
            raise Studio3DError(
                f"Не удалось скачать .glb (host={host}): {first_exc}; DoH fallback: {doh_exc}"
            ) from doh_exc
        except (urllib.error.URLError, TimeoutError, OSError) as second_exc:
            raise Studio3DError(
                f"Не удалось скачать .glb (host={host}, doh-pin={ipv4}): {second_exc}"
            ) from second_exc


def _generate_via_tripo3d(image_bytes: bytes, ext: str, api_key: str) -> bytes:
    """Tripo OpenAPI v3: POST /files → POST /generation/image-to-model → poll /tasks/{id}."""
    boundary = f"----DupPresenter{hashlib.md5(image_bytes[:64]).hexdigest()[:12]}"
    mime = {".png": "image/png", ".webp": "image/webp"}.get(ext, "image/jpeg")
    part_head = (
        f"--{boundary}\r\n"
        f'Content-Disposition: form-data; name="file"; filename="input{ext}"\r\n'
        f"Content-Type: {mime}\r\n\r\n"
    ).encode("utf-8")
    body = part_head + image_bytes + f"\r\n--{boundary}--\r\n".encode("utf-8")
    up_req = urllib.request.Request(
        f"{TRIPO_BASE}/files",
        data=body,
        headers={
            "Authorization": f"Bearer {api_key}",
            "Content-Type": f"multipart/form-data; boundary={boundary}",
        },
        method="POST",
    )
    try:
        with urllib.request.urlopen(up_req, timeout=60) as resp:
            up_data = json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        detail = exc.read().decode("utf-8", errors="replace")[:400]
        raise Studio3DError(f"Tripo3D upload HTTP {exc.code}: {detail}") from exc
    except (urllib.error.URLError, TimeoutError, OSError, json.JSONDecodeError) as exc:
        raise Studio3DError(f"Tripo3D upload failed: {exc}") from exc

    file_token = ((up_data.get("data") or {}).get("file_token")) or ""
    if not file_token:
        raise Studio3DError(f"Tripo3D upload returned no file_token: {up_data}")

    task_payload = {
        "input": file_token,
        "model": TRIPO_MODEL,
        "texture": True,
        "pbr": True,
        "texture_quality": "standard",
        "orientation": "align_image",
        "face_limit": TRIPO_FACE_LIMIT,
        "geometry_quality": "standard",
    }
    task_req = urllib.request.Request(
        f"{TRIPO_BASE}/generation/image-to-model",
        data=json.dumps(task_payload).encode("utf-8"),
        headers={"Authorization": f"Bearer {api_key}", "Content-Type": "application/json"},
        method="POST",
    )
    try:
        with urllib.request.urlopen(task_req, timeout=60) as resp:
            task_data = json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        detail = exc.read().decode("utf-8", errors="replace")[:400]
        raise Studio3DError(f"Tripo3D task HTTP {exc.code}: {detail}") from exc
    except (urllib.error.URLError, TimeoutError, OSError, json.JSONDecodeError) as exc:
        raise Studio3DError(f"Tripo3D task creation failed: {exc}") from exc

    task_id = ((task_data.get("data") or {}).get("task_id")) or ""
    if not task_id:
        raise Studio3DError(f"Tripo3D task creation returned no task_id: {task_data}")

    deadline = time.monotonic() + POLL_TIMEOUT_SEC
    while time.monotonic() < deadline:
        poll_req = urllib.request.Request(
            f"{TRIPO_BASE}/tasks/{task_id}",
            headers={"Authorization": f"Bearer {api_key}"},
            method="GET",
        )
        try:
            with urllib.request.urlopen(poll_req, timeout=30) as resp:
                st_data = json.loads(resp.read().decode("utf-8"))
        except urllib.error.HTTPError as exc:
            detail = exc.read().decode("utf-8", errors="replace")[:400]
            raise Studio3DError(f"Tripo3D poll HTTP {exc.code}: {detail}") from exc
        except (urllib.error.URLError, TimeoutError, OSError, json.JSONDecodeError) as exc:
            raise Studio3DError(f"Tripo3D poll failed: {exc}") from exc
        info = st_data.get("data") or {}
        status = str(info.get("status") or "").lower()
        if status == "success":
            out = info.get("output") or {}
            glb_url = (
                out.get("model_url")
                or out.get("pbr_model")
                or out.get("model")
                or ""
            )
            if not glb_url:
                raise Studio3DError(f"Tripo3D finished without model URL: {info}")
            return _download_glb(str(glb_url))
        if status in {"failed", "cancelled", "canceled", "unknown"}:
            raise Studio3DError(f"Tripo3D task failed (status={status}): {info}")
        time.sleep(POLL_INTERVAL_SEC)
    raise Studio3DError(f"Tripo3D task timed out after {int(POLL_TIMEOUT_SEC)}s")


def _generate_via_fal(image_bytes: bytes, ext: str, api_key: str) -> bytes:
    """Fal.ai TripoSR queue: submit data URI -> poll status_url -> download GLB."""
    mime = {".png": "image/png", ".webp": "image/webp"}.get(ext, "image/jpeg")
    data_uri = f"data:{mime};base64,{base64.b64encode(image_bytes).decode('ascii')}"
    req = urllib.request.Request(
        FAL_TRIPOSR_URL,
        data=json.dumps({"image_url": data_uri, "output_format": "glb"}).encode("utf-8"),
        headers={"Authorization": f"Key {api_key}", "Content-Type": "application/json"},
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=30) as resp:
            sub = json.loads(resp.read().decode("utf-8"))
    except (urllib.error.URLError, TimeoutError, OSError, json.JSONDecodeError) as exc:
        raise Studio3DError(f"Fal.ai submit failed: {exc}") from exc

    status_url = str(sub.get("status_url") or "")
    response_url = str(sub.get("response_url") or "")
    if not status_url or not response_url:
        raise Studio3DError(f"Fal.ai returned unexpected queue payload: {sub}")
    # The API key is sent to these URLs, so they must stay on the Fal queue host.
    for u in (status_url, response_url):
        if not u.startswith(FAL_QUEUE_PREFIX):
            raise Studio3DError(f"Fal.ai вернул ссылку вне {FAL_QUEUE_PREFIX}: {u!r}")

    deadline = time.monotonic() + POLL_TIMEOUT_SEC
    while time.monotonic() < deadline:
        st_req = urllib.request.Request(status_url, headers={"Authorization": f"Key {api_key}"})
        try:
            with urllib.request.urlopen(st_req, timeout=20) as resp:
                st = json.loads(resp.read().decode("utf-8"))
        except (urllib.error.URLError, TimeoutError, OSError, json.JSONDecodeError) as exc:
            raise Studio3DError(f"Fal.ai poll failed: {exc}") from exc
        if st.get("status") == "COMPLETED":
            res_req = urllib.request.Request(response_url, headers={"Authorization": f"Key {api_key}"})
            try:
                with urllib.request.urlopen(res_req, timeout=20) as resp:
                    out = json.loads(resp.read().decode("utf-8"))
            except (urllib.error.URLError, TimeoutError, OSError, json.JSONDecodeError) as exc:
                raise Studio3DError(f"Fal.ai result fetch failed: {exc}") from exc
            glb_url = ((out.get("model_mesh") or {}).get("url")) or out.get("glb_url") or ""
            if not glb_url:
                raise Studio3DError(f"Fal.ai finished without model URL: {out}")
            return _download_glb(str(glb_url))
        if st.get("status") in {"FAILED", "CANCELLED"}:
            raise Studio3DError(f"Fal.ai task failed: {st}")
        time.sleep(POLL_INTERVAL_SEC)
    raise Studio3DError(f"Fal.ai task timed out after {int(POLL_TIMEOUT_SEC)}s")


def generate_glb(image_bytes: bytes, *, name: str = "model", provider: str = "auto") -> dict[str, Any]:
    """Generate a .glb 3D model from a single image via Tripo3D or Fal.ai (fail-closed)."""
    from asset_store import sniff_media

    if not image_bytes:
        raise Studio3DError("Пустой файл изображения")
    if len(image_bytes) > MAX_IMG_BYTES:
        raise Studio3DError(f"Изображение превышает лимит {MAX_IMG_BYTES // (1024 * 1024)} МБ")
    sn = sniff_media(image_bytes[:32])
    if sn is None or sn[0] != "image":
        raise Studio3DError("Для Image-to-3D нужна картинка (JPG, PNG или WebP)")
    ext = sn[1]

    chosen = provider.strip().lower() if provider else "auto"
    if chosen == "auto":
        chosen = configured_provider() or ""
    if not chosen:
        raise Studio3DError(
            "3D API не настроен: задай TRIPO_API_KEY (Tripo3D) или FAL_KEY (Fal.ai) в переменных окружения (fail-closed)."
        )

    try:
        if chosen == "tripo3d":
            key = os.environ.get("TRIPO_API_KEY", "").strip()
            if not key:
                raise Studio3DError("TRIPO_API_KEY не задан")
            glb_bytes = _generate_via_tripo3d(image_bytes, ext, key)
        elif chosen == "fal":
            key = os.environ.get("FAL_KEY", "").strip()
            if not key:
                raise Studio3DError("FAL_KEY не задан")
            glb_bytes = _generate_via_fal(image_bytes, ext, key)
        else:
            raise Studio3DError(f"Неизвестный 3D-провайдер: {provider!r}")
    except Studio3DError:
        raise
    except Exception as exc:
        # secret_guard.EgressApprovalRequired and urllib errors must not crash the console thread.
        raise Studio3DError(str(exc)) from exc

    return save_glb_bytes(glb_bytes, name=name, source=chosen)


# ---------- Auto-rig (Tripo OpenAPI v3 /animations/rig + /animations/retarget) ----------
TRIPO_RIG_MODEL = "v3.0-20260909"
RIG_POLL_TIMEOUT_SEC = 600.0
ALLOWED_RIG_SPECS: frozenset[str] = frozenset({"mixamo", "vrm", "tripo"})


def _tripo_json(url: str, api_key: str, payload: dict[str, Any] | None = None, *, what: str) -> dict[str, Any]:
    data = json.dumps(payload).encode("utf-8") if payload is not None else None
    headers = {"Authorization": f"Bearer {api_key}"}
    if data is not None:
        headers["Content-Type"] = "application/json"
    req = urllib.request.Request(url, data=data, headers=headers, method="POST" if data is not None else "GET")
    try:
        with urllib.request.urlopen(req, timeout=60) as resp:
            return json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        detail = exc.read().decode("utf-8", errors="replace")[:400]
        raise Studio3DError(f"Tripo3D {what} HTTP {exc.code}: {detail}") from exc
    except (urllib.error.URLError, TimeoutError, OSError, json.JSONDecodeError) as exc:
        raise Studio3DError(f"Tripo3D {what} failed: {exc}") from exc


def _tripo_upload_model(glb_bytes: bytes, api_key: str) -> str:
    boundary = f"----DupPresenter{hashlib.md5(glb_bytes[:64]).hexdigest()[:12]}"
    part_head = (
        f"--{boundary}\r\n"
        'Content-Disposition: form-data; name="file"; filename="model.glb"\r\n'
        "Content-Type: model/gltf-binary\r\n\r\n"
    ).encode("utf-8")
    body = part_head + glb_bytes + f"\r\n--{boundary}--\r\n".encode("utf-8")
    req = urllib.request.Request(
        f"{TRIPO_BASE}/files",
        data=body,
        headers={"Authorization": f"Bearer {api_key}", "Content-Type": f"multipart/form-data; boundary={boundary}"},
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=180) as resp:
            up = json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        detail = exc.read().decode("utf-8", errors="replace")[:400]
        raise Studio3DError(f"Tripo3D upload HTTP {exc.code}: {detail}") from exc
    except (urllib.error.URLError, TimeoutError, OSError, json.JSONDecodeError) as exc:
        raise Studio3DError(f"Tripo3D upload failed: {exc}") from exc
    token = ((up.get("data") or {}).get("file_token")) or ""
    if not token:
        raise Studio3DError(f"Tripo3D upload returned no file_token: {up}")
    return str(token)


def _tripo_wait_model_url(task_id: str, api_key: str, *, what: str) -> str:
    deadline = time.monotonic() + RIG_POLL_TIMEOUT_SEC
    while time.monotonic() < deadline:
        st = _tripo_json(f"{TRIPO_BASE}/tasks/{task_id}", api_key, None, what=f"{what} poll")
        info = st.get("data") or {}
        status = str(info.get("status") or "").lower()
        if status == "success":
            out = info.get("output") or {}
            url = out.get("model_url") or out.get("model") or ""
            if not url:
                raise Studio3DError(f"Tripo3D {what} finished without model URL: {info}")
            return str(url)
        if status in {"failed", "cancelled", "canceled", "unknown", "banned", "expired"}:
            raise Studio3DError(f"Tripo3D {what} failed (status={status}): {info}")
        time.sleep(POLL_INTERVAL_SEC)
    raise Studio3DError(f"Tripo3D {what} timed out after {int(RIG_POLL_TIMEOUT_SEC)}s")


def rig_glb_via_tripo(
    model_rel: str,
    *,
    spec: str = "mixamo",
    with_idle: bool = True,
    name: str | None = None,
) -> dict[str, Any]:
    """Auto-rig a humanoid `models3d/*.glb` via Tripo v3 and save the rigged (optionally idle-animated) GLB.

    Costs Tripo credits (rig ≈25, idle retarget ≈10). Humanoid (biped) only. Fail-closed without TRIPO_API_KEY.
    """
    sp = str(spec or "mixamo").strip().lower()
    if sp not in ALLOWED_RIG_SPECS:
        raise Studio3DError(f"spec должен быть одним из {sorted(ALLOWED_RIG_SPECS)}, получено {spec!r}")
    rel = str(model_rel or "").strip().replace("\\", "/")
    if not rel.startswith("models3d/") or not rel.lower().endswith(".glb") or ".." in rel.split("/"):
        raise Studio3DError(f"Ожидается путь models3d/<имя>.glb, получено {model_rel!r}")
    src = (PUBLIC_DIR / rel).resolve()
    if MODELS_DIR.resolve() not in src.parents or not src.is_file():
        raise Studio3DError(f"Модель не найдена: {rel}")
    key = os.environ.get("TRIPO_API_KEY", "").strip()
    if not key:
        raise Studio3DError("Авто-риг не настроен: задай TRIPO_API_KEY (Tripo3D) в переменных окружения (fail-closed).")
    raw = src.read_bytes()
    validate_glb_bytes(raw)

    try:
        token = _tripo_upload_model(raw, key)
        rig_resp = _tripo_json(
            f"{TRIPO_BASE}/animations/rig",
            key,
            {"input": token, "model": TRIPO_RIG_MODEL, "rig_type": "biped", "spec": sp, "out_format": "glb"},
            what="rig",
        )
        rig_task = str(((rig_resp.get("data") or {}).get("task_id")) or "")
        if not rig_task:
            raise Studio3DError(f"Tripo3D rig returned no task_id: {rig_resp}")
        rig_url = _tripo_wait_model_url(rig_task, key, what="rig")
        out_bytes = _download_glb(rig_url)
        animated = False
        if with_idle:
            rt_resp = _tripo_json(
                f"{TRIPO_BASE}/animations/retarget",
                key,
                {"input": rig_task, "animation": "preset:idle", "out_format": "glb", "animate_in_place": True},
                what="retarget",
            )
            rt_task = str(((rt_resp.get("data") or {}).get("task_id")) or "")
            if not rt_task:
                raise Studio3DError(f"Tripo3D retarget returned no task_id: {rt_resp}")
            out_bytes = _download_glb(_tripo_wait_model_url(rt_task, key, what="retarget"))
            animated = True
    except Studio3DError:
        raise
    except Exception as exc:
        raise Studio3DError(str(exc)) from exc

    stem = name or f"{src.stem.rsplit('_', 1)[0]}_rig-{sp}"
    saved = save_glb_bytes(out_bytes, name=stem, source=f"tripo3d-rig:{sp}")
    saved["rig_spec"] = sp
    saved["animated_idle"] = animated
    saved["source_model"] = rel
    return saved


# ---------- Mixamo / any DCC FBX -> GLB (local headless Blender, free) ----------
MAX_FBX_BYTES = 150 * 1024 * 1024
_FBX_TO_GLB_SCRIPT = r"""
import bpy, sys
argv = sys.argv[sys.argv.index("--") + 1:]
src, dst = argv[0], argv[1]
bpy.ops.wm.read_factory_settings(use_empty=True)
bpy.ops.import_scene.fbx(filepath=src, automatic_bone_orientation=True)
if not any(o.type in {"MESH", "ARMATURE"} for o in bpy.context.scene.objects):
    raise SystemExit("FBX has no mesh or armature")
bpy.ops.export_scene.gltf(filepath=dst, export_format="GLB", export_animations=True, export_skins=True, export_morph=True)
print("[fbx2glb] ok", dst)
"""


_GLB_TO_FBX_SCRIPT = r"""
import bpy, sys
argv = sys.argv[sys.argv.index("--") + 1:]
src, dst = argv[0], argv[1]
bpy.ops.wm.read_factory_settings(use_empty=True)
bpy.ops.import_scene.gltf(filepath=src)
bpy.ops.export_scene.fbx(filepath=dst, path_mode="COPY", embed_textures=True, add_leaf_bones=False)
print("[glb2fbx] ok", dst)
"""


def _run_blender_convert(script_src: str, src_bytes: bytes, in_name: str, out_name: str, what: str) -> bytes:
    import subprocess
    import tempfile

    from blender_stage_export import find_blender_executable

    exe = find_blender_executable()
    if exe is None:
        raise Studio3DError(f"Blender не найден — {what} невозможна (задай DUP_BLENDER_BIN или установи Blender)")
    with tempfile.TemporaryDirectory(prefix="dup_conv_") as td:
        tdp = Path(td)
        src = tdp / in_name
        dst = tdp / out_name
        script = tdp / "convert.py"
        src.write_bytes(src_bytes)
        script.write_text(script_src, encoding="utf-8")
        try:
            proc = subprocess.run(
                [str(exe), "-b", "--factory-startup", "--python", str(script), "--", str(src), str(dst)],
                capture_output=True,
                text=True,
                timeout=300,
            )
        except subprocess.TimeoutExpired as exc:
            raise Studio3DError(f"Blender {what}: таймаут 300 с") from exc
        if proc.returncode != 0 or not dst.is_file():
            tail = (proc.stderr or proc.stdout or "")[-600:]
            raise Studio3DError(f"Blender {what} не удалась (code={proc.returncode}): {tail}")
        return dst.read_bytes()


def export_glb_as_fbx(model_rel: str) -> tuple[bytes, str]:
    """Convert `models3d/*.glb` to an FBX with embedded textures (Mixamo upload accepts FBX, not GLB)."""
    rel = str(model_rel or "").strip().replace("\\", "/")
    if not rel.startswith("models3d/") or not rel.lower().endswith(".glb") or ".." in rel.split("/"):
        raise Studio3DError(f"Ожидается путь models3d/<имя>.glb, получено {model_rel!r}")
    src = (PUBLIC_DIR / rel).resolve()
    if MODELS_DIR.resolve() not in src.parents or not src.is_file():
        raise Studio3DError(f"Модель не найдена: {rel}")
    fbx = _run_blender_convert(_GLB_TO_FBX_SCRIPT, src.read_bytes(), "in.glb", "out.fbx", "конвертация GLB→FBX")
    return fbx, f"{src.stem}.fbx"


def convert_fbx_to_glb(fbx_bytes: bytes, *, name: str = "model") -> dict[str, Any]:
    """Convert an FBX (e.g. downloaded from mixamo.com with skin) into a GLB under models3d/ via headless Blender."""
    if not fbx_bytes or len(fbx_bytes) < 32:
        raise Studio3DError("Пустой или слишком маленький .fbx")
    if len(fbx_bytes) > MAX_FBX_BYTES:
        raise Studio3DError(f".fbx превышает лимит {MAX_FBX_BYTES // (1024 * 1024)} МБ")
    if not (fbx_bytes.startswith(b"Kaydara FBX Binary") or b"FBXHeaderExtension" in fbx_bytes[:4096]):
        raise Studio3DError("Файл не похож на .fbx (нет заголовка Kaydara FBX)")
    glb = _run_blender_convert(_FBX_TO_GLB_SCRIPT, fbx_bytes, "in.fbx", "out.glb", "конвертация FBX→GLB")
    return save_glb_bytes(glb, name=name, source="fbx-import")
