"""Power modes for the console: where heavy work may run and when money may be spent.

* ``local``        — strictly offline: no network at all, light CPU profile for a laptop (Intel i5 / iGPU).
* ``free_cloud``   — network allowed for free services (Pollinations, Hugging Face, stock, cloud LLM text);
                      every paid media API host stays locked.
* ``paid_confirm`` — same as free_cloud, plus paid APIs unlock for ONE operation after the user confirms
                      a quote that shows the published price. Nothing is charged without that click.

Paid hosts are never part of the dashboard-managed egress list; they are granted only for a confirmed
quote (short TTL, limited uses) and revoked when the operation finishes.
Prices are copied from the providers' public pricing pages on ``PRICES_CHECKED``; when a provider does not
publish a price, ``usd`` is None and the UI says so instead of guessing.
"""

from __future__ import annotations

import json
import os
import secrets
import threading
import time
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent.parent
STATE_FILE = ROOT / "work" / "power_mode.json"

MODES = ("local", "free_cloud", "paid_confirm")
DEFAULT_MODE = "free_cloud"
MODE_LABELS = {
    "local": "Локально на ноутбуке",
    "free_cloud": "Бесплатная сеть",
    "paid_confirm": "Платно с подтверждением",
}

PRICES_CHECKED = "2026-12-18"

FAL_HOSTS = ("queue.fal.run", "fal.run", "rest.alpha.fal.ai", "v3.fal.media", "v3b.fal.media", "fal.media")
TRIPO_HOSTS = ("openapi.tripo3d.ai", "api.tripo3d.ai", "cdn.tripo3d.ai")
OPENAI_HOSTS = ("api.openai.com",)
RUNWAY_HOSTS = ("api.dev.runwayml.com",)
HEYGEN_HOSTS = ("api.heygen.com",)
ELEVEN_HOSTS = ("api.elevenlabs.io",)

PAID_HOSTS = frozenset(FAL_HOSTS + TRIPO_HOSTS + OPENAI_HOSTS + RUNWAY_HOSTS + HEYGEN_HOSTS + ELEVEN_HOSTS)

PRICE_BOOK: dict[str, dict[str, Any]] = {
    "fal_image_edit": {
        "label": "Fal FLUX.1 Kontext [pro] — правка картинки",
        "usd": 0.04,
        "unit": "за картинку",
        "source": "https://fal.ai/models/fal-ai/flux-pro/kontext",
        "hosts": FAL_HOSTS,
        "window_min": 15,
    },
    "fal_compose": {
        "label": "Fal FLUX.1 Kontext [pro] multi — сборка из нескольких картинок",
        "usd": None,
        "unit": "за картинку",
        "note": "Fal не публикует цену этой экспериментальной модели на её странице — сумму покажет счёт Fal.",
        "source": "https://fal.ai/models/fal-ai/flux-pro/kontext/multi",
        "hosts": FAL_HOSTS,
        "window_min": 15,
    },
    "tripo_image_to_3d": {
        "label": "Tripo H3.1 — картинка в 3D-модель со стандартной текстурой",
        "usd": 0.30,
        "unit": "за модель",
        "source": "https://developers.tripo3d.ai/en/pricing",
        "hosts": TRIPO_HOSTS,
        "window_min": 20,
    },
    "fal_image_to_3d": {
        "label": "Fal TripoSR — картинка в 3D-модель",
        "usd": None,
        "unit": "за модель",
        "note": "Страница модели fal-ai/triposr отвечает 404 — модель, вероятно, снята; цена неизвестна.",
        "source": "https://fal.ai/models/fal-ai/triposr",
        "hosts": FAL_HOSTS,
        "window_min": 20,
    },
    "tripo_rig": {
        "label": "Tripo — автоскелет (rig) гуманоида",
        "usd": 0.25,
        "unit": "за модель",
        "source": "https://developers.tripo3d.ai/en/pricing",
        "hosts": TRIPO_HOSTS,
        "window_min": 20,
    },
    "tripo_rig_idle": {
        "label": "Tripo — автоскелет + анимация ожидания (rig $0.25 + retarget $0.10)",
        "usd": 0.35,
        "unit": "за модель",
        "source": "https://developers.tripo3d.ai/en/pricing",
        "hosts": TRIPO_HOSTS,
        "window_min": 25,
    },
    "fal_video_wan": {
        "label": "Fal Wan 2.7 — оживление картинки в видео, 720p",
        "usd": 0.10,
        "unit": "за секунду видео",
        "source": "https://fal.ai/models/fal-ai/wan/v2.7/image-to-video",
        "hosts": FAL_HOSTS,
        "window_min": 60,
    },
    "fal_video_kling": {
        "label": "Fal Kling 2.1 Pro — оживление картинки в видео (5 с = $0.49, далее $0.098/с)",
        "usd": 0.098,
        "unit": "за секунду видео (минимум 5 с = $0.49)",
        "min_usd": 0.49,
        "source": "https://fal.ai/models/fal-ai/kling-video/v2.1/pro/image-to-video",
        "hosts": FAL_HOSTS,
        "window_min": 60,
    },
    "cloud_video_job": {
        "label": "Кино Oneshot — облачные видео-клипы (Fal/Runway)",
        "usd": None,
        "unit": "за прогон",
        "note": "Итог зависит от числа и длины клипов: Wan 2.7 $0.10/с (720p), Kling 2.1 Pro $0.49 за 5 с. "
                "Потолок задаёт поле budget.",
        "source": "https://fal.ai/models/fal-ai/wan/v2.7/image-to-video",
        "hosts": FAL_HOSTS + RUNWAY_HOSTS,
        "window_min": 90,
    },
    "openai_image_edit": {
        "label": "OpenAI gpt-image-1 — правка картинки",
        "usd": None,
        "unit": "за картинку",
        "dead": True,
        "note": "OpenAI отключил gpt-image-1 23.10.2026 — этот путь больше не работает.",
        "source": "https://developers.openai.com/api/docs/models/gpt-image-1",
        "hosts": OPENAI_HOSTS,
        "window_min": 10,
    },
}


class PowerModeError(RuntimeError):
    """User-facing error (Russian)."""


_LOCK = threading.Lock()
_QUOTES: dict[str, dict[str, Any]] = {}
_TOKENS: dict[str, dict[str, Any]] = {}
QUOTE_TTL_SEC = 600


def get_mode() -> str:
    try:
        data = json.loads(STATE_FILE.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return DEFAULT_MODE
    mode = str(data.get("mode") or "")
    return mode if mode in MODES else DEFAULT_MODE


def set_mode(mode: str) -> str:
    mode = str(mode or "").strip()
    if mode not in MODES:
        raise PowerModeError(f"Неизвестный режим {mode!r}. Можно: {', '.join(MODES)}")
    STATE_FILE.parent.mkdir(parents=True, exist_ok=True)
    tmp = STATE_FILE.with_suffix(".tmp")
    tmp.write_text(json.dumps({"mode": mode, "updated_at": time.strftime("%Y-%m-%dT%H:%M:%S")}) + "\n", encoding="utf-8")
    tmp.replace(STATE_FILE)
    if mode != "paid_confirm":
        with _LOCK:
            _QUOTES.clear()
            _TOKENS.clear()
    return mode


def internet_allowed(mode: str | None = None) -> bool:
    return (mode or get_mode()) != "local"


def is_paid_host(host: str) -> bool:
    return str(host or "").lower().rstrip(".") in PAID_HOSTS


def light_profile(mode: str | None = None) -> dict[str, Any]:
    """Resource caps: in local mode keep half the cores free so a thin laptop does not overheat."""
    cores = os.cpu_count() or 4
    if (mode or get_mode()) == "local":
        return {"ffmpeg_threads": max(2, cores // 2), "eevee_samples": 8, "x264_preset_high": "faster", "light": True}
    return {"ffmpeg_threads": 0, "eevee_samples": 16, "x264_preset_high": "medium", "light": False}


def price_list() -> list[dict[str, Any]]:
    out = []
    for key, p in PRICE_BOOK.items():
        out.append({
            "action": key, "label": p["label"], "usd": p["usd"], "unit": p["unit"],
            "min_usd": p.get("min_usd"), "note": p.get("note", ""), "dead": bool(p.get("dead")),
            "source": p["source"],
        })
    return out


def status() -> dict[str, Any]:
    mode = get_mode()
    return {
        "ok": True,
        "mode": mode,
        "label": MODE_LABELS[mode],
        "modes": [{"id": m, "label": MODE_LABELS[m]} for m in MODES],
        "internet": internet_allowed(mode),
        "paid_unlockable": mode == "paid_confirm",
        "profile": light_profile(mode),
        "prices": price_list(),
        "prices_checked": PRICES_CHECKED,
    }


def _purge_locked(now: float) -> None:
    for store in (_QUOTES, _TOKENS):
        for k in [k for k, v in store.items() if v["expires"] < now]:
            store.pop(k, None)


def quote(action: str, qty: float = 1.0) -> dict[str, Any]:
    """Price an operation. Only possible in paid_confirm mode. Returns a one-time quote id."""
    mode = get_mode()
    if mode != "paid_confirm":
        raise PowerModeError(
            f"Платные сервисы заблокированы: сейчас режим «{MODE_LABELS[mode]}». "
            "Переключи режим на «Платно с подтверждением», если бесплатное не справилось."
        )
    p = PRICE_BOOK.get(str(action or ""))
    if p is None:
        raise PowerModeError(f"Неизвестная платная операция {action!r}")
    if p.get("dead"):
        raise PowerModeError(p.get("note") or "Этот платный путь больше не работает")
    try:
        q = float(qty)
    except (TypeError, ValueError):
        q = 1.0
    q = max(1.0, min(q, 600.0))
    total = None
    if p["usd"] is not None:
        total = round(p["usd"] * q, 4)
        if p.get("min_usd") is not None:
            total = round(max(float(p["min_usd"]), total), 4)
    now = time.time()
    qid = secrets.token_urlsafe(12)
    entry = {
        "quote_id": qid, "action": action, "label": p["label"], "unit_usd": p["usd"], "unit": p["unit"],
        "qty": q, "total_usd": total, "note": p.get("note", ""), "source": p["source"],
        "checked": PRICES_CHECKED, "expires": now + QUOTE_TTL_SEC,
    }
    with _LOCK:
        _purge_locked(now)
        _QUOTES[qid] = entry
    return {k: v for k, v in entry.items() if k != "expires"} | {"expires_in": QUOTE_TTL_SEC}


def confirm(quote_id: str) -> dict[str, Any]:
    """User clicked «Оплатить» on a quote. Returns a single-use paid token + hosts to open."""
    if get_mode() != "paid_confirm":
        raise PowerModeError("Режим сменился — платное снова заблокировано")
    now = time.time()
    with _LOCK:
        _purge_locked(now)
        q = _QUOTES.pop(str(quote_id or ""), None)
        if q is None:
            raise PowerModeError("Подтверждение устарело — запроси цену ещё раз")
        p = PRICE_BOOK[q["action"]]
        token = secrets.token_urlsafe(16)
        _TOKENS[token] = {
            "action": q["action"], "total_usd": q["total_usd"],
            "expires": now + int(p["window_min"]) * 60, "approval_ids": [],
        }
    return {"paid_token": token, "action": q["action"], "hosts": list(p["hosts"]),
            "window_min": int(p["window_min"]), "total_usd": q["total_usd"]}


def attach_approvals(token: str, approval_ids: list[str]) -> None:
    with _LOCK:
        t = _TOKENS.get(token)
        if t is not None:
            t["approval_ids"] = list(approval_ids)


def consume(token: str | None, actions: str | tuple[str, ...]) -> dict[str, Any] | None:
    """Use a paid token once for one of ``actions``. None when missing/expired/wrong action or mode."""
    if not token or get_mode() != "paid_confirm":
        return None
    allowed = (actions,) if isinstance(actions, str) else tuple(actions)
    now = time.time()
    with _LOCK:
        _purge_locked(now)
        t = _TOKENS.get(str(token))
        if t is None or t["action"] not in allowed:
            return None
        return _TOKENS.pop(str(token))

