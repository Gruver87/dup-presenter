"""System, deck inspection, timeline, Ollama, and job runner helpers (split from console_server.py)."""

from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import sys
import threading
import time
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent.parent
SCRIPTS = Path(__file__).resolve().parent
DECKS_DIR = ROOT / "decks"
OUT_DIR = ROOT / "out"
WORK_DIR = ROOT / "work"

if str(SCRIPTS) not in sys.path:
    sys.path.insert(0, str(SCRIPTS))

from asset_store import PUBLIC_DIR as ASSETS_PUBLIC_DIR  # noqa: E402
from deck_constants import (  # noqa: E402
    ALLOWED_SPEAKERS,
    ASPECT_DIMS,
)
from cinema_api import cinema_api_status  # noqa: E402
from credstore import PROVIDER_KEY_NAMES, get_secret  # noqa: E402
from studio_3d import configured_provider as studio_3d_provider  # noqa: E402
from tiktok_uploader import EXIT_PENDING as TIKTOK_EXIT_PENDING, refresh_access_token as tiktok_refresh, tiktok_status  # noqa: E402
from web_search import configured_provider as web_search_provider  # noqa: E402

from theme_catalog import THEME_CATALOG  # noqa: E402
from tts_engines import KOKORO_VOICE_CATALOG  # noqa: E402

VOICE_CATALOG = {
    "ru": [
        {"id": "eugene", "label": "Eugene — мужской (офлайн, этот компьютер)"},
        {"id": "xenia", "label": "Xenia — женский (офлайн)"},
        {"id": "aidar", "label": "Aidar — мужской (офлайн)"},
        {"id": "baya", "label": "Baya — женский (офлайн)"},
        {"id": "kseniya", "label": "Kseniya — женский (офлайн)"},
        {"id": "dmitry", "label": "Dmitry — мужской (онлайн; если сети нет, будет Eugene)"},
        {"id": "svetlana", "label": "Svetlana — женский (онлайн; если сети нет, будет Eugene)"},
    ],
    "en": [
        *[{"id": v["id"], "label": f"Kokoro · {v['label']}"} for v in KOKORO_VOICE_CATALOG],
        {"id": "en_1", "label": "Silero v3 · en_1 — Male (запасной)"},
        {"id": "en_0", "label": "Silero v3 · en_0 — Female (запасной)"},
        {"id": "en_5", "label": "Silero v3 · en_5 — Male (deep, запасной)"},
        {"id": "en_2", "label": "Silero v3 · en_2 — Female (soft, запасной)"},
    ],
}

SLUG_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_-]{0,63}$")


def _load_user_env_into_os() -> None:
    """On Windows, fill missing provider keys without relaunch: Credential Manager first, then User registry env."""
    if os.name != "nt":
        return
    for name in PROVIDER_KEY_NAMES:
        if not os.environ.get(name):
            stored = get_secret(name)
            if stored:
                os.environ[name] = stored
    try:
        import winreg
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, "Environment") as key:
            for name in PROVIDER_KEY_NAMES:
                if not os.environ.get(name):
                    try:
                        val, _ = winreg.QueryValueEx(key, name)
                        if val:
                            os.environ[name] = str(val)
                    except FileNotFoundError:
                        pass
    except OSError:
        pass


def _valid_slug(slug: str) -> str:
    s = (slug or "").strip()
    if not SLUG_RE.match(s):
        raise ValueError("Slug must be 1..64 Latin letters, digits, '_' or '-'")
    return s


class JobRunner:
    """Single-slot background runner for deck build / plan / feedback commands."""

    def __init__(self, on_before_start: Any = None) -> None:
        self._on_before_start = on_before_start
        self._lock = threading.Lock()
        self.status = "idle"  # idle | running | ok | error
        self.step = ""
        self.slug = ""
        self.started_at = 0.0
        self.finished_at = 0.0
        self.exit_code: int | None = None
        self.lines: list[str] = []

    def snapshot(self) -> dict[str, Any]:
        with self._lock:
            return {
                "status": self.status,
                "step": self.step,
                "slug": self.slug,
                "started_at": self.started_at,
                "finished_at": self.finished_at,
                "exit_code": self.exit_code,
                "log": "\n".join(self.lines[-200:]),
            }

    def start(self, step: str, slug: str, cmd: list[str]) -> bool:
        with self._lock:
            if self.status == "running":
                return False
            self.status = "running"
            self.step = step
            self.slug = slug
            self.started_at = time.time()
            self.finished_at = 0.0
            self.exit_code = None
            self.lines = [f"[{step}] starting..."]

        if self._on_before_start is not None:
            for err in self._on_before_start():
                with self._lock:
                    self.lines.append(f"[internet] approval: {err}")
        t = threading.Thread(target=self._run, args=(cmd,), daemon=True)
        t.start()
        return True

    def _run(self, cmd: list[str]) -> None:
        _load_user_env_into_os()
        env = os.environ.copy()
        env["PYTHONIOENCODING"] = "utf-8"
        try:
            proc = subprocess.Popen(
                cmd,
                cwd=str(ROOT),
                stdout=subprocess.PIPE,
                stderr=subprocess.STDOUT,
                text=True,
                encoding="utf-8",
                errors="replace",
                env=env,
            )
            assert proc.stdout is not None
            for line in proc.stdout:
                with self._lock:
                    self.lines.append(line.rstrip())
                    if len(self.lines) > 1000:
                        self.lines = self.lines[-600:]
            rc = proc.wait()
            with self._lock:
                self.exit_code = rc
                if rc == 0:
                    self.status = "ok"
                elif rc == TIKTOK_EXIT_PENDING and self.step.startswith("tiktok"):
                    # TikTok accepted the upload but has not confirmed it yet: not an error, re-check later.
                    self.status = "pending"
                else:
                    self.status = "error"
                self.finished_at = time.time()
                self.lines.append(f"[done] exit_code={rc}")
        except Exception as exc:  # noqa: BLE001
            with self._lock:
                self.exit_code = 1
                self.status = "error"
                self.finished_at = time.time()
                self.lines.append(f"[error] {exc}")



def list_videos() -> list[dict[str, Any]]:
    items: list[dict[str, Any]] = []
    if not OUT_DIR.is_dir():
        return items
    for p in sorted(OUT_DIR.glob("*.mp4")):
        if p.name.startswith("."):
            continue
        slug = p.stem
        if not SLUG_RE.match(slug):
            continue
        items.append({
            "slug": slug,
            "file": p.name,
            "mb": round(p.stat().st_size / 1_048_576, 2),
            "mtime": int(p.stat().st_mtime),
            "has_srt": (OUT_DIR / f"{slug}.srt").is_file(),
            "has_vtt": (OUT_DIR / f"{slug}.vtt").is_file(),
            "has_thumb": (OUT_DIR / f"{slug}_thumb.png").is_file(),
        })
    return items


def list_decks() -> list[dict[str, Any]]:
    items: list[dict[str, Any]] = []
    if not DECKS_DIR.is_dir():
        return items
    for p in sorted(DECKS_DIR.glob("*.json")):
        slug = p.stem
        try:
            data = json.loads(p.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            continue
        mp4 = OUT_DIR / f"{slug}.mp4"
        versions_dir = WORK_DIR / slug / "versions"
        versions = sorted(v.stem for v in versions_dir.glob("v*.json")) if versions_dir.is_dir() else []
        items.append({
            "slug": slug,
            "brand": data.get("brand", ""),
            "slides_count": len(data.get("slides") or []),
            "speaker": (data.get("voice") or {}).get("speaker", "dmitry"),
            "has_mp4": mp4.is_file(),
            "mp4_mb": round(mp4.stat().st_size / 1_048_576, 2) if mp4.is_file() else 0.0,
            "mp4_mtime": int(mp4.stat().st_mtime) if mp4.is_file() else 0,
            "versions_count": len(versions),
        })
    return items


def _wav_waveform(wav_path: Path, bins: int = 24) -> tuple[float, list[float]]:
    """Compute (duration_sec, normalized_peak_bars[bins]) from a local 16-bit PCM WAV."""
    import wave
    import numpy as np

    try:
        with wave.open(str(wav_path), "rb") as wf:
            fr = wf.getframerate() or 24000
            n_frames = wf.getnframes()
            ch = wf.getnchannels() or 1
            sw = wf.getsampwidth()
            raw = wf.readframes(n_frames)
        dur = round(n_frames / float(fr), 2) if n_frames > 0 else 0.0
        if not raw or sw != 2:
            return dur, [0.25] * bins
        arr = np.frombuffer(raw, dtype=np.int16).astype(np.float32)
        if ch > 1:
            arr = arr.reshape(-1, ch).mean(axis=1)
        arr = np.abs(arr)
        peak = float(arr.max()) if arr.size else 0.0
        if peak <= 0.0 or arr.size < bins:
            return dur, [0.15] * bins
        chunks = np.array_split(arr, bins)
        bars = [round(max(0.08, float(c.max()) / peak), 2) for c in chunks]
        return dur, bars
    except Exception:
        return 0.0, []


def build_timeline(slug: str, deck: dict[str, Any]) -> list[dict[str, Any]]:
    """Build per-slide timeline blocks with real voice WAV duration + waveform when available."""
    voice_dir = ASSETS_PUBLIC_DIR / "voice"
    items: list[dict[str, Any]] = []
    running = 0.0
    for idx, s in enumerate(deck.get("slides") or []):
        sid = str(s.get("id") or f"s{idx + 1}")
        wav = voice_dir / f"{slug}_{sid}.wav"
        has_audio = wav.is_file()
        peaks: list[float] = []
        if has_audio:
            dur, peaks = _wav_waveform(wav, bins=24)
            if dur <= 0.0:
                dur = 4.0
        else:
            text = str(s.get("voice_text") or "")
            words = len(text.split())
            dur = max(3.5, round(words / 2.3 + 1.2, 1))
        items.append({
            "index": idx,
            "id": sid,
            "type": str(s.get("type") or ""),
            "title": str(s.get("title") or sid),
            "start_sec": round(running, 2),
            "duration_sec": dur,
            "has_audio": has_audio,
            "audio_url": f"/voice/{slug}/{sid}.wav?t={int(wav.stat().st_mtime)}" if has_audio else "",
            "peaks": peaks,
        })
        running += dur
    return items


def read_deck_detail(slug: str) -> dict[str, Any]:
    slug = _valid_slug(slug)
    deck_path = DECKS_DIR / f"{slug}.json"
    if not deck_path.is_file():
        raise FileNotFoundError(f"Deck not found: {slug}")
    deck = json.loads(deck_path.read_text(encoding="utf-8"))
    hist_path = WORK_DIR / slug / "history.jsonl"
    history: list[dict[str, Any]] = []
    if hist_path.is_file():
        for ln in hist_path.read_text(encoding="utf-8").splitlines():
            ln = ln.strip()
            if ln:
                try:
                    history.append(json.loads(ln))
                except json.JSONDecodeError:
                    pass
    mp4 = OUT_DIR / f"{slug}.mp4"
    draft_mp4 = OUT_DIR / f"{slug}_draft.mp4"
    srt = OUT_DIR / f"{slug}.srt"
    vtt = OUT_DIR / f"{slug}.vtt"
    thumb = OUT_DIR / f"{slug}_thumb.png"
    cover = OUT_DIR / f"{slug}_cover.png"
    post_copy = OUT_DIR / f"{slug}_post_copy.md"
    chapters = OUT_DIR / f"{slug}_chapters.txt"
    metadata = OUT_DIR / f"{slug}_metadata.json"
    qa_path = OUT_DIR / f"{slug}_qa.json"
    credits = OUT_DIR / f"{slug}_visual_credits.txt"
    qa_summary: dict[str, Any] | None = None
    if qa_path.is_file():
        try:
            qr = json.loads(qa_path.read_text(encoding="utf-8"))
            # media_qa writes loudness under "audio" (integrated_lufs / true_peak_dbtp).
            audio_qa = qr.get("audio") or {}
            qa_summary = {
                "ok": bool(qr.get("ok")),
                "lufs": audio_qa.get("integrated_lufs"),
                "true_peak_db": audio_qa.get("true_peak_dbtp"),
            }
        except (OSError, json.JSONDecodeError):
            qa_summary = None
    return {
        "ok": True,
        "slug": slug,
        "deck": deck,
        "history": history,
        "has_mp4": mp4.is_file(),
        "mp4_mtime": int(mp4.stat().st_mtime) if mp4.is_file() else 0,
        "has_draft": draft_mp4.is_file(),
        "draft_mtime": int(draft_mp4.stat().st_mtime) if draft_mp4.is_file() else 0,
        "has_srt": srt.is_file(),
        "has_vtt": vtt.is_file(),
        "has_thumb": thumb.is_file(),
        "thumb_mtime": int(thumb.stat().st_mtime) if thumb.is_file() else 0,
        "has_cover": cover.is_file(),
        "cover_mtime": int(cover.stat().st_mtime) if cover.is_file() else 0,
        "has_post_copy": post_copy.is_file(),
        "has_chapters": chapters.is_file(),
        "has_metadata": metadata.is_file(),
        "has_qa": qa_path.is_file(),
        "qa_summary": qa_summary,
        "has_credits": credits.is_file(),
        "timeline": build_timeline(slug, deck),
    }


OLLAMA_TAGS_URL = "http://127.0.0.1:11434/api/tags"


def _find_ollama_exe() -> str | None:
    """Locate ollama executable in PATH or standard Windows install folder."""
    found = shutil.which("ollama")
    if found:
        return found
    if os.name == "nt":
        local_app = os.environ.get("LOCALAPPDATA", "")
        if local_app:
            candidate = Path(local_app) / "Programs" / "Ollama" / "ollama.exe"
            if candidate.is_file():
                return str(candidate)
    return None


def _probe_ollama(timeout: float = 2.0) -> tuple[bool, list[str]]:
    """Return (online, installed_model_names) from local Ollama daemon."""
    try:
        with urllib.request.urlopen(OLLAMA_TAGS_URL, timeout=timeout) as resp:
            data = json.loads(resp.read().decode("utf-8"))
        names = [m["name"] for m in data.get("models") or [] if m.get("name")]
        return True, names
    except (urllib.error.URLError, TimeoutError, OSError, json.JSONDecodeError):
        return False, []


def ensure_ollama_running(wait_sec: float = 8.0) -> dict[str, Any]:
    """Start local `ollama serve` in background if installed and currently offline."""
    online, models = _probe_ollama(timeout=1.5)
    if online:
        return {"online": True, "started": False, "installed": True, "models": models}
    exe = _find_ollama_exe()
    if not exe:
        return {"online": False, "started": False, "installed": False, "models": []}
    creationflags = 0
    if os.name == "nt":
        creationflags = (
            getattr(subprocess, "CREATE_NO_WINDOW", 0)
            | getattr(subprocess, "DETACHED_PROCESS", 0)
        )
    try:
        subprocess.Popen(
            [exe, "serve"],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            stdin=subprocess.DEVNULL,
            creationflags=creationflags,
        )
    except OSError:
        return {"online": False, "started": False, "installed": True, "models": []}

    deadline = time.time() + wait_sec
    while time.time() < deadline:
        time.sleep(0.5)
        online, models = _probe_ollama(timeout=1.2)
        if online:
            return {"online": True, "started": True, "installed": True, "models": models}
    return {"online": False, "started": True, "installed": True, "models": []}


def system_status(ollama_online: bool | None = None, ollama_models: list[str] | None = None) -> dict[str, Any]:
    """Honest on-disk and local-daemon health snapshot for all Presenter components."""
    _load_user_env_into_os()
    if ollama_online is None or ollama_models is None:
        ollama_online, ollama_models = _probe_ollama(timeout=1.5)
    has_key = bool(os.environ.get("DUP_LLM_API_KEY"))
    silero_dir = ROOT / "models" / "silero"
    ffmpeg_ok = (ROOT / "node_modules" / "@remotion" / "compositor-win32-x64-msvc" / "ffmpeg.exe").is_file() or bool(shutil.which("ffmpeg"))
    remotion_ok = (ROOT / "node_modules" / ".bin" / "remotion.cmd").is_file() or (ROOT / "node_modules" / ".bin" / "remotion").is_file()
    return {
        "cloud_configured": has_key,
        "cloud_model": os.environ.get("DUP_LLM_MODEL", "") if has_key else "",
        "ollama_installed": bool(_find_ollama_exe()),
        "ollama_online": ollama_online,
        "ollama_models": ollama_models,
        "silero_ru_ready": (silero_dir / "v5_ru.pt").is_file(),
        "silero_en_ready": (silero_dir / "v3_en.pt").is_file(),
        "ffmpeg_ready": ffmpeg_ok,
        "remotion_ready": remotion_ok,
        "git_ready": bool(shutil.which("git")),
        "tiktok": tiktok_status(),
        "web_search_provider": web_search_provider(),
        "studio_3d_provider": studio_3d_provider(),
        "cinema_api": cinema_api_status(),
    }


def bootstrap_environment(start_ollama: bool = True) -> dict[str, Any]:
    """Auto-load env, auto-start Ollama if installed & offline, auto-refresh TikTok if possible."""
    _load_user_env_into_os()
    tt = tiktok_status()
    if tt.get("can_auto_refresh") and not tt.get("access_token_set"):
        tiktok_refresh(persist=True)
    if start_ollama:
        ol = ensure_ollama_running(wait_sec=8.0)
        return system_status(ollama_online=ol["online"], ollama_models=ol["models"])
    return system_status()


def provider_info() -> dict[str, Any]:
    _load_user_env_into_os()
    has_key = bool(os.environ.get("DUP_LLM_API_KEY"))
    env_model = os.environ.get("DUP_LLM_MODEL", "") if has_key else ""
    cloud_models = ["deepseek-chat", "deepseek-reasoner", "gpt-4o", "gpt-4o-mini", "qwen/qwen-2.5-72b-instruct"]
    if env_model and env_model not in cloud_models:
        cloud_models.insert(0, env_model)
    elif env_model:
        cloud_models.remove(env_model)
        cloud_models.insert(0, env_model)
    ollama_online, live_models = _probe_ollama(timeout=1.5)
    from env_doctor import pick_local_planner

    planner = pick_local_planner(live_models if ollama_online else [])
    preferred = str(planner.get("model") or "")
    ollama_models = list(live_models)
    if preferred and preferred in ollama_models:
        ollama_models = [preferred] + [name for name in ollama_models if name != preferred]
    sys_info = system_status(ollama_online=ollama_online, ollama_models=live_models)
    return {
        # Local by default: deck text stays on this computer unless the user explicitly picks the cloud provider.
        "default_provider": "ollama",
        "cloud_configured": has_key,
        "cloud_model": env_model,
        "cloud_models": cloud_models,
        "ollama_online": ollama_online,
        "ollama_model": preferred,
        "ollama_models": ollama_models,
        "system": sys_info,
        "voices": VOICE_CATALOG,
        "themes": THEME_CATALOG,
        "aspects": list(ASPECT_DIMS.keys()),
        "speakers": sorted(ALLOWED_SPEAKERS),
    }

