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


_REBUILD_HINT = re.compile(
    r"(?i)("
    r"dashboard|дашборд|интерфейс|\bui\b|\bsaas\b|product\s*card|glassmorphism|"
    r"пересобр\w*|пересбор\w*|переделай|переделать|rebuild|redesign|from\s+scratch|"
    r"сделай\s+(из\s+этого\s+)?(дашборд|интерфейс|ui)|"
    r"transform\s+(this\s+)?(into|to)|turn\s+(this\s+)?into|"
    r"открытк|postcard|greeting\s*card|новогодн|new\s*year|нарисуй|сгенерируй|"
    r"создай\s+(красив\w*\s+)?(картин|открыт|постер|иллюстрац)|"
    r"плакат|постер|иллюстрац|обложк"
    r")"
)
_RESTYLE_HINT = re.compile(
    r"(?i)("
    r"современн\w*\s+стил|modern\s+style|restyle|в\s+стиле|cyberpunk|neon|"
    r"пересобери\s+стил|новый\s+стил|art\s+style"
    r")"
)
_KEEP_HINT = re.compile(
    r"(?i)("
    r"оставь\s+(ту\s+же|того\s+же|лицо|девушк)|same\s+(face|person|character|girl)|"
    r"keep\s+(the\s+)?(same\s+)?(face|person|character)|ту\s+же\s+девушк"
    r")"
)


def _heuristic_edit_intent(instruction: str) -> dict[str, Any]:
    """Offline intent guess when Idea Engine LLM is unavailable."""
    text = " ".join((instruction or "").split())
    keep = bool(_KEEP_HINT.search(text))
    rebuild = bool(_REBUILD_HINT.search(text)) and not keep
    restyle = (not rebuild) and bool(_RESTYLE_HINT.search(text)) and not keep
    if rebuild:
        mode = "rebuild"
        keep_identity = False
        edit_prompt = text
        # Generic brief for ANY subject; UI words get a dashboard boost inside the helper.
        t2i_prompt = build_generate_scene_brief(text)
    elif restyle:
        mode = "restyle"
        keep_identity = True
        edit_prompt = (
            f"More modern visual style of THIS same image: {text}. "
            "Keep layout/structure; do not replace with a different scene."
        )
        t2i_prompt = ""
    else:
        mode = "local_edit"
        keep_identity = True
        edit_prompt = text
        t2i_prompt = ""
    return {
        "mode": mode,
        "keep_identity": keep_identity,
        "edit_prompt": edit_prompt,
        "t2i_prompt": t2i_prompt,
        "source": "heuristic",
        "user_instruction": text,
    }


def refine_edit_instruction(instruction: str, *, use_llm: bool = True) -> dict[str, Any]:
    """Turn natural RU/EN intent into an English edit brief (Idea Engine / heuristic).

    Fail-soft: if LLM is down, returns heuristic — never invents PASS.
    """
    text = " ".join((instruction or "").split())
    if len(text) < 3:
        raise ArtStudioError(
            "напиши что хочешь обычным языком (например: «сделай современный тёмный дашборд SaaS»)"
        )
    fallback = _heuristic_edit_intent(text)
    if not use_llm:
        return fallback

    system = (
        "You are the DUP Presenter Idea Engine for Image Studio. "
        "User writes naturally (RU/EN). Reply with ONE JSON object only:\n"
        '{"mode":"local_edit"|"restyle"|"rebuild","keep_identity":true|false,'
        '"edit_prompt":"English visual brief","t2i_prompt":"English full scene for text-to-image"}\n'
        "Rules:\n"
        "- local_edit: small prop/background/clothing; keep same face/pose. "
        "t2i_prompt may be empty.\n"
        "- restyle: change art style/mood; keep subject unless asked otherwise.\n"
        "- rebuild: user wants a DIFFERENT scene (dashboard, SaaS UI, product mock, room). "
        "keep_identity MUST be false. "
        "t2i_prompt MUST be a complete text-to-image scene: layout, panels, charts, colors, "
        "camera — NO portrait of a person, NO 'keep the woman', NO face. "
        "edit_prompt is a short label of the same goal.\n"
        "Never invent third-party brand logos. English only in edit_prompt/t2i_prompt."
    )
    user = f"User intent:\n{text}\n\nReturn JSON only."

    try:
        from idea_engine import IdeaEngineError, call_llm_json  # local scripts/
    except ImportError:
        return fallback

    # DeepSeek first (cloud Idea Engine), then local Qwen via Ollama, then OpenAI.
    modes_try: list[str] = []
    if os.environ.get("DUP_LLM_API_KEY") or os.environ.get("DEEPSEEK_API_KEY"):
        modes_try.append("deepseek")
    modes_try.append("ollama")
    if os.environ.get("OPENAI_API_KEY"):
        modes_try.append("openai")

    last_err = ""
    for mode in modes_try:
        try:
            raw = call_llm_json(mode, system, user, max_tokens=400)
        except IdeaEngineError as exc:
            last_err = str(exc)
            continue
        except Exception as exc:  # noqa: BLE001 — fail-soft to heuristic
            last_err = f"{type(exc).__name__}: {exc}"
            continue
        if not isinstance(raw, dict):
            continue
        edit_prompt = " ".join(str(raw.get("edit_prompt") or "").split())
        out_mode = str(raw.get("mode") or "").strip().lower()
        if out_mode not in {"local_edit", "restyle", "rebuild"}:
            continue
        if len(edit_prompt) < 8:
            continue
        keep_identity = bool(raw.get("keep_identity"))
        t2i_prompt = " ".join(str(raw.get("t2i_prompt") or "").split())
        if out_mode == "rebuild":
            keep_identity = False
            if len(t2i_prompt) < 24:
                t2i_prompt = (
                    f"{edit_prompt}. Modern dark SaaS product dashboard UI screenshot, "
                    "left sidebar navigation, top bar, KPI cards, line and bar charts, "
                    "glass panels, teal accents, sharp typography, 16:9, no people, no portrait, "
                    "no watermark"
                )
        if _KEEP_HINT.search(text):
            keep_identity = True
            if out_mode == "rebuild":
                out_mode = "restyle"
        return {
            "mode": out_mode,
            "keep_identity": keep_identity,
            "edit_prompt": edit_prompt[:1200],
            "t2i_prompt": t2i_prompt[:1600],
            "source": f"llm:{mode}",
            "user_instruction": text,
            "llm_note": last_err[:200] if last_err else "",
        }
    fallback["llm_note"] = last_err[:300] if last_err else "llm unavailable"
    return fallback


def build_edit_prompt(
    instruction: str,
    *,
    resolved: dict[str, Any] | None = None,
) -> str:
    """Build Kontext/Pollinations edit prompt from user intent (not always «keep face»)."""
    r = resolved if isinstance(resolved, dict) else refine_edit_instruction(instruction, use_llm=False)
    text = " ".join(str(r.get("edit_prompt") or instruction or "").split())
    if len(text) < 3:
        raise ArtStudioError(
            "напиши что хочешь обычным языком (например: «сделай современный тёмный дашборд SaaS»)"
        )
    mode = str(r.get("mode") or "local_edit")
    keep = bool(r.get("keep_identity", True))
    if mode == "rebuild" or not keep:
        return (
            "Transform this image to match the user goal. "
            "You MAY replace the subject, composition, and art style when required "
            "(portrait → modern dark SaaS dashboard / product UI is allowed). "
            f"Goal: {text}. "
            "One coherent still that satisfies the goal — do not ignore it to keep an unrelated portrait."
        )
    if mode == "restyle":
        # UI iterative steps already name the target palette — do NOT re-inject teal/dark
        # (that matched FORKCAST and made Before≈After).
        src_tag = str(r.get("source") or "")
        if src_tag == "ui_iterative":
            return (
                "FULL UI REDESIGN of the PROVIDED product console screenshot. "
                "You MUST invent a completely new dashboard design system: new layout grid, "
                "new card shapes, new navigation chrome, new chart/widget types, new spacing "
                "and typography hierarchy — not a recolor of the same wireframe. "
                "Keep only the product identity (brand name / key labels / same kind of metrics). "
                "Do NOT output a portrait, room, or unrelated non-UI scene. "
                f"Design brief: {text}."
            )
        return (
            "Image edit of the PROVIDED screenshot only. "
            "If it is a product UI/console: allow a full redesign of layout and components "
            "when the Style goal asks for a new design — not only a color swap. "
            "Do not invent a portrait, portal, or unrelated non-UI scene. "
            f"Style goal: {text}."
        )
    return (
        "Edit this exact image. Keep the same character, face, pose and framing. "
        f"Apply only this change: {text}. "
        "Do not replace the subject with a different person or unrelated scene."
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
    resolved: dict[str, Any] | None = None,
    guidance_scale: float = 3.5,
) -> dict[str, Any]:
    """Instruction edit via Fal FLUX Kontext — uses the source pixels (not a fresh T2I)."""
    if offline_only:
        raise ArtStudioError("offline_only refuses Fal edit — turn Internet ON")
    if not src.is_file():
        raise ArtStudioError(f"source missing: {src}")
    prompt = build_edit_prompt(instruction, resolved=resolved)
    gs = max(1.0, min(8.0, float(guidance_scale)))
    body = _fal_queue_and_download(
        FAL_KONTEXT,
        {
            "prompt": prompt,
            "image_url": _data_uri(src),
            "output_format": "png",
            "num_images": 1,
            "guidance_scale": gs,
        },
        poll_timeout_sec=poll_timeout_sec,
    )
    res = _write_edit_png(body, slug=slug, provider="fal")
    res["model"] = FAL_KONTEXT
    res["guidance_scale"] = gs
    res["instruction"] = instruction.strip()
    res["honesty"] = "Instruction edit via Fal Kontext — not PASS / soak. Paid Fal call."
    return res


# Moodboard-class design systems (InstructDesign / Design-System Restyler pattern).
# ``full`` = new layout+widgets; ``skin`` = layout-safe token restyle only.
_UI_THEME_STEPS: dict[str, tuple[str, ...]] = {
    "kpi_enterprise": (
        "Completely redesign this console as a modern enterprise analytics dashboard: "
        "left icon rail, top KPI strip with large bold numbers + sparkline chips, "
        "main area as a card grid (not the original table-heavy wireframe), soft gray "
        "sidebar, white workspace, indigo accents. Keep product brand name only.",
        "Replace dense tables with KPI cards, donut/area charts and a compact ranking list. "
        "New navigation chrome, new card radii and shadows — different composition from the source.",
        "Polish as a Behance/Dribbble SaaS shot: airy whitespace, clear hierarchy, "
        "premium enterprise look. Must NOT look like a recolor of the original layout.",
    ),
    "cyber_command": (
        "Completely redesign as a dark cyber operations command center: translucent glass "
        "panels, neon orange/cyan data viz, geographic/heatmap widgets, multi-layer line "
        "charts, dense HUD chrome. New layout — not the original two-column console.",
        "Rebuild widgets: radial gauges, stacked charts, glowing metric tiles. "
        "Different grid and panel sizes from the source screenshot.",
        "Cinematic HUD polish; keep brand name readable. Must look like a new product UI.",
    ),
    "soft_peach": (
        "Completely redesign as a soft creative dashboard: peach/cream background, "
        "large rounded white cards, playful pastels, big typography, airy spacing. "
        "New card collage layout — discard the original terminal-table structure.",
        "Use rounded KPI pills, soft area charts, friendly chips. New nav and sidebar.",
        "Magazine-clean polish; keep brand name. Must not resemble the source wireframe.",
    ),
    "glass_violet": (
        "Completely redesign as a violet glassmorphism analytics UI: deep purple gradients, "
        "frosted floating cards, glowing magenta accents, modern chart widgets. "
        "New asymmetric layout — not a recolor of the original panels.",
        "Rebuild with floating KPI glass cards, smooth area charts, slim violet nav.",
        "High-end glass polish; keep brand name. Must look like a different product design.",
    ),
    "neo_brutal": (
        "Completely redesign as neo-brutalist product UI: hard black borders, flat primary "
        "colors, chunky type, offset shadows, poster-like cards. New grid — not the source layout.",
        "Rebuild with bold metric blocks, thick dividers, high-contrast tables/cards.",
        "Sharp brutalist polish; keep brand name. Must be visually unrelated to the old chrome.",
    ),
    "nord_minimal": (
        "Completely redesign as a Nord-inspired minimal analytics UI: pale ice backgrounds, "
        "frost-blue accents, flat cards, restrained charts, lots of whitespace. New layout.",
        "Rebuild with slim sidebar, large KPI numerals, thin line charts. Not the source chrome.",
        "Quiet nordic polish; keep brand name. Must look like a different product.",
    ),
}

_UI_SKIN_STEPS: dict[str, tuple[str, ...]] = {
    "kpi_enterprise": (
        "Keep EXACT layout/geometry of this UI. Recolor to light enterprise: off-white "
        "surfaces, slate text, indigo accents (#4F46E5). No moving panels.",
        "Same positions: softer card shadows and indigo primary buttons only. Layout locked.",
        "Polish contrast on the locked layout; do not invent new widgets.",
    ),
    "cyber_command": (
        "Keep EXACT layout. Recolor to dark cyber HUD with orange/cyan neon accents. No moves.",
        "Same geometry: glass surfaces and neon hairlines only. Layout locked.",
        "Polish glow on locked chrome; no new widgets.",
    ),
    "soft_peach": (
        "Keep EXACT layout. Recolor to peach/cream soft UI with pastel chips. No moves.",
        "Same geometry: rounded softer buttons only. Layout locked.",
        "Polish warmth on locked layout; no new widgets.",
    ),
    "glass_violet": (
        "Keep EXACT layout. Recolor to deep violet glass with magenta accents. No moves.",
        "Same geometry: frosted panels only. Layout locked.",
        "Polish violet glow on locked layout; no new widgets.",
    ),
    "neo_brutal": (
        "Keep EXACT layout. Apply neo-brutal flat colors, thick borders, offset shadows. No moves.",
        "Same geometry: chunkier type weight only. Layout locked.",
        "Polish high contrast on locked layout; no new widgets.",
    ),
    "nord_minimal": (
        "Keep EXACT layout. Recolor to Nord ice gray + frost-blue accents. No moves.",
        "Same geometry: flat nordic chips only. Layout locked.",
        "Polish quiet contrast on locked layout; no new widgets.",
    ),
}

_UI_THEME_ALIASES: tuple[tuple[str, str], ...] = (
    (r"cyber|command|hud|ops\b|неон|neon|оранж", "cyber_command"),
    (r"peach|cream|pastel|мягк|креатив|soft", "soft_peach"),
    (r"violet|purple|glass|фиолет|стекл|magenta", "glass_violet"),
    (r"brutal|брутал|poster|flat\s+bold", "neo_brutal"),
    (r"nord|ice|мороз|минимал", "nord_minimal"),
    (r"enterprise|kpi|analytics|светл|light|indigo|saas|современ", "kpi_enterprise"),
)

UI_DESIGN_PRESETS: tuple[dict[str, str], ...] = (
    {
        "id": "kpi_enterprise",
        "title_ru": "Enterprise KPI",
        "title_en": "Enterprise KPI",
        "hint": "Светлый SaaS: icon rail, KPI-карточки, графики",
    },
    {
        "id": "cyber_command",
        "title_ru": "Cyber Command",
        "title_en": "Cyber Command",
        "hint": "Тёмный HUD: неон, gauges, heatmap",
    },
    {
        "id": "soft_peach",
        "title_ru": "Soft Peach",
        "title_en": "Soft Peach",
        "hint": "Кремовый креатив: крупные карточки",
    },
    {
        "id": "glass_violet",
        "title_ru": "Glass Violet",
        "title_en": "Glass Violet",
        "hint": "Фиолетовый glassmorphism",
    },
    {
        "id": "neo_brutal",
        "title_ru": "Neo Brutal",
        "title_en": "Neo Brutal",
        "hint": "Жёсткие бордеры, плоский постер",
    },
    {
        "id": "nord_minimal",
        "title_ru": "Nord Minimal",
        "title_en": "Nord Minimal",
        "hint": "Холодный минимализм Nord",
    },
)

_UI_T2I_BRIEFS: dict[str, str] = {
    "kpi_enterprise": (
        "Photoreal modern enterprise SaaS analytics dashboard UI screenshot, "
        "left icon rail, top KPI cards with sparklines, donut and area charts, "
        "white workspace, indigo accents, clean typography, no people, no watermark"
    ),
    "cyber_command": (
        "Photoreal dark cyber operations command-center dashboard UI screenshot, "
        "glass HUD panels, neon orange cyan charts, radial gauges, heatmap, "
        "dense data chrome, no people, no watermark"
    ),
    "soft_peach": (
        "Photoreal soft creative analytics dashboard UI screenshot, peach cream background, "
        "large rounded white cards, pastel chips, airy spacing, big type, no people, no watermark"
    ),
    "glass_violet": (
        "Photoreal violet glassmorphism analytics dashboard UI screenshot, "
        "frosted floating cards, magenta accents, modern charts, no people, no watermark"
    ),
    "neo_brutal": (
        "Photoreal neo-brutalist product dashboard UI screenshot, hard black borders, "
        "flat primary colors, chunky type, offset shadows, no people, no watermark"
    ),
    "nord_minimal": (
        "Photoreal Nord minimal analytics dashboard UI screenshot, pale ice gray, "
        "frost-blue accents, flat cards, thin charts, no people, no watermark"
    ),
}


def list_ui_design_presets() -> dict[str, Any]:
    """Catalog for Image Studio chips — not PASS."""
    return {
        "ok": True,
        "ready": False,
        "presets": [dict(p) for p in UI_DESIGN_PRESETS],
        "intensities": [
            {"id": "full", "title_ru": "Полный редизайн", "hint": "Новый layout и виджеты"},
            {"id": "skin", "title_ru": "Только скин", "hint": "Тот же layout, новые цвета/материалы"},
        ],
        "modes": [
            {
                "id": "from_image",
                "title_ru": "С картинкой",
                "hint": "Загрузи скрин → redesign/restyle (Fal/Comfy img2img)",
            },
            {
                "id": "prompt_only",
                "title_ru": "Только текст",
                "hint": "Без исходника → новый UI кадр (T2I)",
            },
        ],
        "honesty": "Presets are prompt packs — not PASS / soak.",
    }


def pick_ui_restyle_theme(instruction: str, *, preset: str | None = None) -> str:
    """Choose design system. Explicit preset wins; vague «modern» → kpi_enterprise."""
    forced = (preset or "").strip().lower()
    if forced in _UI_THEME_STEPS:
        return forced
    text = " ".join((instruction or "").lower().split())
    for pattern, theme in _UI_THEME_ALIASES:
        if re.search(pattern, text, flags=re.IGNORECASE):
            return theme
    return "kpi_enterprise"


def normalize_ui_intensity(raw: str | None) -> str:
    text = (raw or "").strip().lower()
    if text in {"skin", "token", "layout_safe", "layout-safe", "recolor", "скин"}:
        return "skin"
    return "full"


def ui_restyle_steps(
    instruction: str,
    *,
    max_steps: int = 3,
    preset: str | None = None,
    intensity: str | None = None,
) -> list[str]:
    theme = pick_ui_restyle_theme(instruction, preset=preset)
    level = normalize_ui_intensity(intensity)
    pack_map = _UI_SKIN_STEPS if level == "skin" else _UI_THEME_STEPS
    pack = pack_map.get(theme) or pack_map.get("kpi_enterprise") or _UI_THEME_STEPS["kpi_enterprise"]
    steps = list(pack[: max(1, min(3, int(max_steps)))])
    user = " ".join((instruction or "").split())
    if user:
        if level == "skin":
            steps[-1] = (
                f"{steps[-1]} User goal: {user[:400]}. "
                "Layout stays identical — change visual tokens only."
            )
        else:
            steps[-1] = (
                f"{steps[-1]} User goal: {user[:400]}. "
                "FULL redesign required — new layout and widgets, not a color swap."
            )
    return steps


def build_prompt_only_ui_brief(instruction: str, *, preset: str | None = None) -> str:
    """T2I brief when user wants a dashboard/UI with no uploaded source."""
    theme = pick_ui_restyle_theme(instruction, preset=preset)
    base = _UI_T2I_BRIEFS.get(theme) or _UI_T2I_BRIEFS["kpi_enterprise"]
    user = " ".join((instruction or "").split())
    if user:
        return f"{user}. {base}"
    return base


def build_generate_scene_brief(instruction: str) -> str:
    """T2I brief for any fresh plate — delegates to global studio brief builder."""
    try:
        from image_studio_ops import build_any_generate_brief

        return build_any_generate_brief(instruction)
    except Exception:
        user = " ".join((instruction or "").split()) or "cinematic still"
        return (
            f"{user}. High-quality cinematic still, coherent composition, "
            "sharp detail, dramatic lighting, no watermark"
        )


def restyle_ui_iterative_fal(
    src: Path,
    instruction: str,
    *,
    slug: str = "uirestyle",
    offline_only: bool = False,
    poll_timeout_sec: float = 180.0,
    max_steps: int = 3,
    preset: str | None = None,
    intensity: str | None = None,
    style_ref: Path | None = None,
) -> dict[str, Any]:
    """Multi-step Fal Kontext UI path (full redesign or layout-safe skin).

    Optional ``style_ref`` uses Kontext multi first (moodboard → apply style), then polish steps.
    """
    if offline_only:
        raise ArtStudioError("offline_only refuses Fal UI restyle — turn Internet ON")
    if not src.is_file():
        raise ArtStudioError(f"source missing: {src}")
    user = " ".join((instruction or "").split())
    theme = pick_ui_restyle_theme(user, preset=preset)
    level = normalize_ui_intensity(intensity)
    steps = ui_restyle_steps(
        user, max_steps=max_steps, preset=theme, intensity=level
    )
    current = src
    intermediate: list[str] = []
    last: dict[str, Any] = {}
    guidance = 5.5 if level == "skin" else 7.0

    if style_ref is not None and style_ref.is_file():
        style_prompt = (
            "Image 1 is the product console to redesign. Image 2 is a style moodboard. "
            "Rebuild image 1 as a polished product dashboard that borrows palette, materials, "
            "card language and typography mood from image 2. "
            f"{'Keep layout of image 1 locked; transfer tokens only.' if level == 'skin' else 'New layout and widgets allowed; keep brand name from image 1.'} "
            f"User goal: {user[:300] or theme}."
        )
        last = compose_images_fal(
            [src, style_ref],
            style_prompt,
            labels=["console", "moodboard"],
            slug=f"{slug}_mood",
            offline_only=False,
            poll_timeout_sec=poll_timeout_sec,
        )
        intermediate.append(str(last.get("file") or ""))
        out_rel = str(last.get("file") or "")
        nxt = ROOT / out_rel if out_rel else None
        if nxt is None or not nxt.is_file():
            raise ArtStudioError("UI style_ref compose produced no file")
        current = nxt
        # One polish step is enough after multi-ref.
        steps = steps[-1:]

    for i, step in enumerate(steps, start=1):
        resolved = {
            "mode": "restyle",
            "keep_identity": True,
            "edit_prompt": step,
            "t2i_prompt": "",
            "source": "ui_iterative",
            "user_instruction": user or step,
            "ui_theme": theme,
            "ui_intensity": level,
        }
        last = edit_image_fal(
            current,
            step,
            slug=f"{slug}_s{i}",
            offline_only=False,
            poll_timeout_sec=poll_timeout_sec,
            resolved=resolved,
            guidance_scale=guidance,
        )
        intermediate.append(str(last.get("file") or ""))
        out_rel = str(last.get("file") or "")
        nxt = ROOT / out_rel if out_rel else None
        if nxt is None or not nxt.is_file():
            raise ArtStudioError(f"UI restyle step {i} produced no file")
        current = nxt
    last["steps"] = intermediate
    last["path"] = "ui_iterative_fal"
    last["provider"] = "fal"
    last["is_paid"] = True
    last["instruction"] = user
    last["ui_theme"] = theme
    last["ui_intensity"] = level
    last["honesty"] = (
        f"Iterative Fal Kontext UI {level} theme={theme}"
        f"{' +style_ref' if style_ref else ''}. Paid. Not PASS / soak."
    )
    return last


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
    resolved: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Free Pollinations image edit (multipart). Prefer /prompt/{p} + image — not GET T2I."""
    if offline_only:
        raise ArtStudioError("offline_only refuses Pollinations edit — turn Internet ON")
    if not src.is_file():
        raise ArtStudioError(f"source missing: {src}")
    prompt = build_edit_prompt(instruction, resolved=resolved)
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
    resolved: dict[str, Any] | None = None,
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
    prompt = build_edit_prompt(instruction, resolved=resolved)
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
    resolved: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """OpenAI Images Edits API (key required; may be billed)."""
    if offline_only:
        raise ArtStudioError("offline_only refuses OpenAI edit — turn Internet ON")
    if not src.is_file():
        raise ArtStudioError(f"source missing: {src}")
    key = (os.environ.get("OPENAI_API_KEY") or "").strip()
    if not key:
        raise ArtStudioError("OPENAI_API_KEY missing")
    prompt = build_edit_prompt(instruction, resolved=resolved)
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


def _attach_intent(res: dict[str, Any], resolved: dict[str, Any], instruction: str) -> dict[str, Any]:
    res["instruction"] = instruction.strip()
    res["edit_mode"] = resolved.get("mode")
    res["keep_identity"] = bool(resolved.get("keep_identity"))
    res["refined_prompt"] = str(resolved.get("edit_prompt") or "")[:1200]
    if resolved.get("t2i_prompt"):
        res["t2i_prompt"] = str(resolved.get("t2i_prompt") or "")[:1600]
    res["intent_source"] = str(resolved.get("source") or "heuristic")
    if resolved.get("llm_note"):
        res["intent_llm_note"] = str(resolved.get("llm_note"))[:300]
    return res


def build_t2i_prompt(resolved: dict[str, Any]) -> str:
    """Full text-to-image brief for rebuild (Kontext identity-edit cannot satisfy this)."""
    t2i = " ".join(str(resolved.get("t2i_prompt") or "").split())
    if len(t2i) >= 24:
        return t2i[:1600]
    brief = " ".join(str(resolved.get("edit_prompt") or resolved.get("user_instruction") or "").split())
    return (
        f"{brief}. Modern dark SaaS dashboard UI, sidebar, KPI cards, charts, "
        "teal accents, 16:9, no people, no portrait, no watermark"
    )[:1600]


def generate_rebuild_t2i(
    resolved: dict[str, Any],
    *,
    slug: str = "rebuild",
    offline_only: bool = False,
    width: int = 1280,
    height: int = 720,
) -> dict[str, Any]:
    """Text-to-image path for rebuild intents — does NOT feed the portrait into Kontext.

    FLUX Kontext (and Pollinations kontext edits) are identity-preserving by design;
    a portrait→dashboard task must be generated as a new scene (industry practice).
    """
    if offline_only:
        raise ArtStudioError("offline_only refuses rebuild T2I — включи Интернет ON")
    prompt = build_t2i_prompt(resolved)
    try:
        from art_restyler import ArtRestylerError, restyle_pollinations
    except ImportError as exc:
        raise ArtStudioError(f"art_restyler unavailable for rebuild T2I: {exc}") from exc

    UPLOADS.mkdir(parents=True, exist_ok=True)
    stamp = time.strftime("%Y%m%dT%H%M%S")
    digest = hashlib.sha256(prompt.encode("utf-8")).hexdigest()[:10]
    safe = _SAFE_NAME.sub("-", (slug or "rebuild").strip())[:40].strip("-._") or "rebuild"
    out = UPLOADS / f"art_rebuild_{safe}_{stamp}_{digest}.png"
    # Fresh random seed every generate — deterministic seeds stuck users on portrait bias.
    try:
        restyle_pollinations(
            prompt, out, width=width, height=height, model="flux", randomize_seed=True
        )
    except ArtRestylerError as exc:
        raise ArtStudioError(f"rebuild T2I (pollinations) failed: {exc}") from exc
    if not out.is_file() or out.stat().st_size < 64:
        raise ArtStudioError("rebuild T2I wrote empty file")
    rel = _posix_under_root(out)
    return {
        "ok": True,
        "ready": False,
        "file": rel,
        "url": "/" + rel,
        "provider": "pollinations_t2i",
        "path": "t2i",
        "is_paid": False,
        "width": width,
        "height": height,
        "t2i_prompt": prompt[:800],
        "honesty": (
            "Rebuild T2I (English-led brief, flux, random seed). "
            "Not locked to a leftover portrait. Not PASS / soak."
        ),
    }


def edit_image_comfy(
    src: Path | None,
    instruction: str,
    *,
    slug: str = "edit",
    offline_only: bool = False,
    resolved: dict[str, Any] | None = None,
    img2img: bool | None = None,
) -> dict[str, Any]:
    """Local ComfyUI path — no Pollinations watermark. Works offline on loopback."""
    del offline_only  # local loopback; internet toggle irrelevant
    text = " ".join((instruction or "").split())
    r = resolved if isinstance(resolved, dict) else {}
    prompt = str(r.get("edit_prompt") or r.get("t2i_prompt") or text)
    use_img2img = bool(img2img) if img2img is not None else (src is not None and Path(src).is_file())
    if use_img2img and (src is None or not Path(src).is_file()):
        raise ArtStudioError("comfyui img2img нужен исходный PNG")
    try:
        from comfyui_adapter import probe_comfyui

        probe = probe_comfyui(timeout_sec=1.5)
    except Exception as exc:  # noqa: BLE001
        raise ArtStudioError(f"ComfyUI probe failed: {exc}") from exc
    if not probe.get("available"):
        raise ArtStudioError(
            "ComfyUI offline (127.0.0.1:8188). Запусти scripts/start_comfyui.ps1"
        )
    UPLOADS.mkdir(parents=True, exist_ok=True)
    stamp = time.strftime("%Y%m%dT%H%M%S")
    digest = hashlib.sha256(prompt.encode("utf-8")).hexdigest()[:10]
    safe = _safe_stem(slug, "comfy")
    out = UPLOADS / f"art_edit_comfy_{safe}_{stamp}_{digest}.png"
    try:
        if use_img2img:
            from art_restyler import run_image

            run_image(
                provider="comfyui",
                style=None,
                prompt=prompt,
                input_image=Path(src),
                out=out,
                slug=safe,
                space=None,
                offline_only=False,
                width=1280,
                height=720,
                seed=None,
                strength=0.65,
            )
            path_id = "comfyui_img2img"
        else:
            from cinema_router import default_comfyui_t2i_workflow, route_generate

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
                raise ArtStudioError(f"Comfy T2I returned no file: {routed}")
            path_id = "comfyui_t2i"
    except ArtStudioError:
        raise
    except Exception as exc:  # noqa: BLE001
        raise ArtStudioError(f"ComfyUI: {type(exc).__name__}: {exc}") from exc
    if not out.is_file():
        raise ArtStudioError("ComfyUI не записал PNG")
    rel = _posix_under_root(out)
    return {
        "ok": True,
        "ready": False,
        "file": rel,
        "url": "/" + rel,
        "provider": "comfyui",
        "path": path_id,
        "is_paid": False,
        "instruction": text,
        "honesty": "ComfyUI local — no Pollinations watermark. Not PASS / soak.",
    }


def edit_image_auto(
    src: Path,
    instruction: str,
    *,
    slug: str = "edit",
    provider: str = "auto",
    offline_only: bool = False,
    allow_paid: bool = True,
    refine: bool = True,
) -> dict[str, Any]:
    """Free-first edit chain: ComfyUI → pollinations → hf → (optional) openai → fal.

    ``allow_paid=False`` or provider ``free`` never calls OpenAI/Fal.
    Explicit ``openai``/``fal`` always paid (caller chose them).
    ``comfyui`` is local and watermark-free.
    Natural-language intent is refined once (Idea Engine: DeepSeek → Ollama Qwen).
    ``mode=rebuild`` uses T2I (new scene) — Kontext edit cannot drop a portrait for a dashboard.
    """
    resolved = refine_edit_instruction(instruction, use_llm=bool(refine))
    want = (provider or "auto").strip().lower()
    # Explicit Comfy: local T2I or img2img — never Pollinations.
    if want in {"comfyui", "comfy"}:
        rebuild = str(resolved.get("mode")) == "rebuild" or not bool(
            resolved.get("keep_identity", True)
        )
        res = edit_image_comfy(
            src if src and Path(src).is_file() else None,
            instruction,
            slug=slug,
            offline_only=False,
            resolved=resolved,
            img2img=not rebuild,
        )
        return _attach_intent(res, resolved, instruction)
    # Rebuild / no-identity goals: do not call Kontext edit with the portrait as input.
    if str(resolved.get("mode")) == "rebuild" or not bool(resolved.get("keep_identity", True)):
        # Prefer local Comfy T2I when online (no watermark).
        try:
            res = edit_image_comfy(
                None,
                instruction,
                slug=slug,
                resolved=resolved,
                img2img=False,
            )
            return _attach_intent(res, resolved, instruction)
        except ArtStudioError as comfy_exc:
            try:
                res = generate_rebuild_t2i(resolved, slug=slug, offline_only=offline_only)
                res["comfy_fallback"] = str(comfy_exc)[:200]
                return _attach_intent(res, resolved, instruction)
            except ArtStudioError as t2i_exc:
                resolved = dict(resolved)
                resolved["t2i_fallback_error"] = str(t2i_exc)[:300]
    if want in {"fal", "kontext"}:
        res = edit_image_fal(
            src, instruction, slug=slug, offline_only=offline_only, resolved=resolved
        )
        res["is_paid"] = True
        return _attach_intent(res, resolved, instruction)
    if want in {"openai", "oai"}:
        res = edit_image_openai(
            src, instruction, slug=slug, offline_only=offline_only, resolved=resolved
        )
        res["is_paid"] = True
        return _attach_intent(res, resolved, instruction)
    if want in {"hf", "huggingface", "hugging_face"}:
        res = edit_image_hf(
            src, instruction, slug=slug, offline_only=offline_only, resolved=resolved
        )
        res["is_paid"] = False
        return _attach_intent(res, resolved, instruction)
    if want in {"pollinations", "poly"}:
        res = edit_image_pollinations(
            src, instruction, slug=slug, offline_only=offline_only, resolved=resolved
        )
        res["is_paid"] = False
        return _attach_intent(res, resolved, instruction)

    free_only = want in {"free"} or not allow_paid
    errors: list[str] = []

    def _try_comfy() -> dict[str, Any]:
        return edit_image_comfy(
            src if src and Path(src).is_file() else None,
            instruction,
            slug=slug,
            resolved=resolved,
            img2img=True,
        )

    free_chain: list[tuple[str, Any, bool]] = [
        ("comfyui", _try_comfy, False),
        ("pollinations", edit_image_pollinations, False),
        ("hf", edit_image_hf, False),
    ]
    paid_chain: list[tuple[str, Any, bool]] = [
        ("openai", edit_image_openai, True),
        ("fal", edit_image_fal, True),
    ]
    chain = free_chain if free_only else free_chain + paid_chain
    for name, fn, paid in chain:
        try:
            if name == "comfyui":
                res = fn()
            else:
                res = fn(
                    src, instruction, slug=slug, offline_only=offline_only, resolved=resolved
                )
            res["tried"] = [e.split(":", 1)[0] for e in errors] + [name]
            res["chain"] = "free" if free_only else "auto"
            res["is_paid"] = bool(paid)
            return _attach_intent(res, resolved, instruction)
        except ArtStudioError as exc:
            errors.append(f"{name}: {exc}")
            continue
    if free_only:
        raise ArtStudioError(
            "Бесплатные провайдеры отказали: "
            + " | ".join(errors[:3])
            + " · подними ComfyUI (start_comfyui.ps1) или включи платный fallback"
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
