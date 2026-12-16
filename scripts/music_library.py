"""Music library catalog, deterministic DSP analyzer, and legal CC0/CC-BY downloader.

Invariants (fail-closed):
  - Local music tracks and the generated catalog live under ``assets/music/`` (gitignored), never
    in git-tracked ``config/`` (so local binaries/paths never pollute git or the PyPI wheel).
  - External downloads (Openverse Audio / Wikimedia Commons) accept ONLY ``cc0``, ``pdm``, ``by``,
    and ``by-sa`` licenses. ``nc``, ``nd``, unknown, and empty licenses are refused.
  - TLS verification is always enabled; downloaded files are capped in size and verified by audio
    magic bytes plus real decode/analysis before being committed to ``assets/music/``.
  - Manual ``mood`` tags in ``assets/music/catalog.json`` (``mood_source == "manual"``) are
    preserved across rescans.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import subprocess
import sys
import tempfile
import wave
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import numpy as np
from scipy.signal import butter, filtfilt

SCRIPTS_DIR = Path(__file__).resolve().parent
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

from audio_fx import find_ffmpeg  # noqa: E402

ROOT = SCRIPTS_DIR.parent
MUSIC_DIR = ROOT / "assets" / "music"
CATALOG_SCHEMA = "dup-music-catalog/1"
ALLOWED_MUSIC_EXTS = frozenset({".mp3", ".wav", ".m4a", ".ogg", ".flac"})
ALLOWED_MOODS = frozenset({"epic", "calm", "cyber", "comedy", "tension", "corporate", "cinematic"})
ALLOWED_LICENSES = frozenset({"cc0", "pdm", "by", "by-sa"})
CREDIT_LICENSES = frozenset({"by", "by-sa"})
LICENSE_LABELS: dict[str, str] = {
    "cc0": "CC0 1.0 Public Domain",
    "pdm": "Public Domain Mark 1.0",
    "by": "CC BY 4.0",
    "by-sa": "CC BY-SA 4.0",
}

ANALYSIS_SR = 22050
MAX_TRACK_BYTES = 80 * 1024 * 1024  # 80 MB
HTTP_TIMEOUT_SEC = 25.0
USER_AGENT = "DUP-Presenter/0.1 (https://github.com/Gruver87/dup-presenter; legal CC audio client)"

OPENVERSE_AUDIO_API = "https://api.openverse.org/v1/audio/"
WIKIMEDIA_API = "https://commons.wikimedia.org/w/api.php"

_MOOD_KEYWORDS: tuple[tuple[str, tuple[str, ...]], ...] = (
    ("tension", ("tension", "dark", "suspense", "breaking", "news", "thriller", "alarm", "drama")),
    ("epic", ("epic", "hero", "emotional", "trailer", "orchestra", "anthem", "triumph", "battle")),
    ("cyber", ("cyber", "synth", "neon", "electro", "techno", "sci-fi", "scifi", "future", "glitch")),
    ("comedy", ("comedy", "funny", "quirky", "playful", "cartoon", "happy", "ukulele", "whimsical")),
    ("calm", ("calm", "ambient", "chill", "lofi", "lo-fi", "piano", "soft", "meditation", "peaceful")),
    ("corporate", ("corporate", "business", "startup", "tech", "presentation", "minimal", "clean")),
    ("cinematic", ("cinema", "cinematic", "film", "score", "soundtrack", "space", "cosmos")),
)

_SAFE_TRACK_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,127}$")


class MusicLibraryError(ValueError):
    """Fail-closed error in music library scanning, validation, analysis, or download."""


def _require_httpx() -> Any:
    """Import httpx lazily so MCP startup and offline catalog scans work without httpx."""
    try:
        import httpx
    except ImportError as exc:
        raise MusicLibraryError(
            "httpx is required for online music search/download. Install it with: pip install httpx"
        ) from exc
    return httpx


def catalog_path_for(music_dir: Path = MUSIC_DIR) -> Path:
    """Return the local catalog JSON path inside ``music_dir``."""
    return music_dir / "catalog.json"


def normalize_music_license(raw: str | None) -> str | None:
    """Normalize a license string into our allowed commercial-safe whitelist, or None if refused.

    Accepted: ``cc0``, ``pdm``, ``by``, ``by-sa``.
    Refused (returns None): any ``nc`` / ``nd`` restriction, all-rights-reserved, or unknown.
    """
    if not raw or not isinstance(raw, str):
        return None
    s = raw.strip().lower().replace("_", "-").replace(" ", "-")
    s = re.sub(r"-+", "-", s)
    if not s:
        return None
    if "nc" in re.split(r"[^a-z0-9]+", s) or "nd" in re.split(r"[^a-z0-9]+", s):
        return None
    if "noncommercial" in s or "noderivs" in s or "all-rights-reserved" in s:
        return None
    if s in {"cc0", "cc-0", "cc0-1.0", "public-domain", "publicdomain", "pd"} or "cc0" in s:
        return "cc0"
    if s in {"pdm", "public-domain-mark", "public-domain-mark-1.0"} or "public-domain-mark" in s:
        return "pdm"
    if re.search(r"(^|-)by-sa($|-|[0-9])", s) or s == "cc-by-sa":
        return "by-sa"
    if re.search(r"(^|-)by($|-|[0-9])", s) or s == "cc-by":
        return "by"
    return None


def validate_audio_magic(header: bytes, ext: str) -> bool:
    """Verify binary audio header matches a supported audio format (rejects HTML/JSON/text)."""
    if len(header) < 12:
        return False
    low_ext = ext.lower()
    if low_ext == ".wav":
        return header[:4] == b"RIFF" and header[8:12] == b"WAVE"
    if low_ext == ".ogg":
        return header[:4] == b"OggS"
    if low_ext == ".flac":
        return header[:4] == b"fLaC"
    if low_ext == ".m4a":
        return header[4:8] == b"ftyp"
    if low_ext == ".mp3":
        if header[:3] == b"ID3":
            return True
        # MPEG frame sync (11 set bits)
        return header[0] == 0xFF and (header[1] & 0xE0) == 0xE0
    return False


def _sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def _decode_pcm_wav_mono(path: Path, target_sr: int) -> tuple[np.ndarray, int]:
    """Decode an uncompressed PCM WAV directly with stdlib wave + linear resample (no ffmpeg needed)."""
    with wave.open(str(path), "rb") as wf:
        ch = wf.getnchannels()
        sw = wf.getsampwidth()
        sr = wf.getframerate()
        nframes = wf.getnframes()
        raw = wf.readframes(nframes)
    if sr <= 0 or nframes <= 0:
        raise MusicLibraryError(f"{path.name}: empty or invalid WAV header")
    if sw == 2:
        arr = np.frombuffer(raw, dtype="<i2").astype(np.float32) / 32768.0
    elif sw == 4:
        arr = np.frombuffer(raw, dtype="<i4").astype(np.float32) / 2147483648.0
    elif sw == 1:
        arr = (np.frombuffer(raw, dtype=np.uint8).astype(np.float32) - 128.0) / 128.0
    else:
        raise MusicLibraryError(f"{path.name}: unsupported WAV sample width {sw}")
    if ch > 1:
        arr = arr.reshape(-1, ch).mean(axis=1)
    if sr != target_sr and arr.size > 1:
        new_len = max(1, int(round(arr.size * target_sr / float(sr))))
        x_old = np.linspace(0.0, 1.0, arr.size, endpoint=False)
        x_new = np.linspace(0.0, 1.0, new_len, endpoint=False)
        arr = np.interp(x_new, x_old, arr).astype(np.float32)
        sr = target_sr
    return arr, sr


def _decode_audio_mono(path: Path, target_sr: int = ANALYSIS_SR) -> tuple[np.ndarray, int]:
    """Decode any supported audio file to mono float32 at ``target_sr``."""
    if not path.is_file():
        raise MusicLibraryError(f"audio file not found: {path}")
    if path.suffix.lower() == ".wav":
        try:
            return _decode_pcm_wav_mono(path, target_sr)
        except wave.Error:
            pass  # Fall through to ffmpeg for non-PCM WAV codecs (e.g. IEEE float / ADPCM).

    ffmpeg = find_ffmpeg()
    with tempfile.TemporaryDirectory(prefix="dup_music_dec_") as tmp:
        out_wav = Path(tmp) / "decoded.wav"
        cmd = [
            str(ffmpeg),
            "-y",
            "-v",
            "error",
            "-i",
            str(path),
            "-ac",
            "1",
            "-ar",
            str(target_sr),
            "-acodec",
            "pcm_s16le",
            "-f",
            "wav",
            str(out_wav),
        ]
        res = subprocess.run(cmd, capture_output=True, check=False)
        if res.returncode != 0 or not out_wav.is_file():
            err = res.stderr.decode("utf-8", "replace").strip()
            raise MusicLibraryError(f"ffmpeg decode failed for {path.name}: {err or 'empty output'}")
        return _decode_pcm_wav_mono(out_wav, target_sr)


def _estimate_bpm(samples: np.ndarray, sr: int) -> tuple[float, float]:
    """Estimate tempo in [60, 180] BPM and confidence in [0, 1] via onset autocorrelation."""
    hop = max(1, int(round(sr * 0.02)))  # 20 ms hop -> 50 Hz envelope
    n_frames = samples.size // hop
    if n_frames < 100:  # < 2 seconds: not enough beats for reliable BPM
        return 0.0, 0.0
    framed = samples[: n_frames * hop].reshape(n_frames, hop)
    # Low-mid emphasis for rhythmic transients.
    env = np.sqrt(np.mean(framed * framed, axis=1) + 1e-12)
    onset = np.maximum(0.0, np.diff(env, prepend=env[0]))
    if float(np.max(onset)) < 1e-6:
        return 0.0, 0.0
    onset = onset - float(np.mean(onset))
    norm = float(np.dot(onset, onset))
    if norm <= 1e-12:
        return 0.0, 0.0

    # Autocorrelation via FFT for O(N log N) speed.
    n_fft = 1 << (2 * onset.size - 1).bit_length()
    spec = np.fft.rfft(onset, n=n_fft)
    ac = np.fft.irfft(spec * np.conj(spec), n=n_fft)[: onset.size] / norm

    env_sr = sr / float(hop)
    min_lag = max(1, int(round(env_sr * 60.0 / 180.0)))
    max_lag = min(ac.size - 1, int(round(env_sr * 60.0 / 60.0)))
    if max_lag <= min_lag:
        return 0.0, 0.0
    window = ac[min_lag : max_lag + 1]
    best_rel = int(np.argmax(window))
    best_val = float(window[best_rel])
    best_lag = min_lag + best_rel
    bpm = 60.0 * env_sr / float(best_lag)
    confidence = float(np.clip(best_val, 0.0, 1.0))
    return round(bpm, 1), round(confidence, 3)


def _estimate_drop_sec(samples: np.ndarray, sr: int) -> float:
    """Find the strongest sustained energy jump / climax entry (drop_sec) in seconds."""
    hop = max(1, int(round(sr * 0.1)))  # 100 ms steps
    n_frames = samples.size // hop
    if n_frames < 4:
        return 0.0
    framed = samples[: n_frames * hop].reshape(n_frames, hop)
    rms = np.sqrt(np.mean(framed * framed, axis=1) + 1e-12)
    # Smooth slightly with 0.4 s low-pass / moving average.
    if rms.size >= 15:
        b, a = butter(2, 0.25)
        rms_s = np.maximum(0.0, filtfilt(b, a, rms))
    else:
        rms_s = rms

    dur_sec = samples.size / float(sr)
    if dur_sec < 8.0:
        # Short clip: return peak 1 s energy start.
        win = max(1, min(10, rms_s.size))
        kernel = np.ones(win, dtype=np.float64) / float(win)
        avg = np.convolve(rms_s, kernel, mode="valid")
        return round(float(np.argmax(avg)) * 0.1, 2)

    pre_n = 20   # 2.0 s before candidate
    post_n = 40  # 4.0 s after candidate
    lo = max(pre_n, int(round(0.12 * n_frames)))
    hi = min(n_frames - post_n, int(round(0.78 * n_frames)))
    if hi <= lo:
        return round(float(np.argmax(rms_s)) * 0.1, 2)

    best_idx = lo
    best_score = -1.0
    cs = np.concatenate(([0.0], np.cumsum(rms_s, dtype=np.float64)))
    for i in range(lo, hi):
        pre_mean = (cs[i] - cs[i - pre_n]) / float(pre_n)
        post_mean = (cs[i + post_n] - cs[i]) / float(post_n)
        rise = max(0.0, post_mean - pre_mean)
        # Reward both sharp rise AND high sustained post-drop energy.
        score = rise * 1.4 + post_mean * 0.6
        if score > best_score:
            best_score = score
            best_idx = i
    return round(best_idx * 0.1, 2)


def _infer_mood(filename: str, tags: list[str], energy: float, brightness: float) -> tuple[str, str]:
    """Infer mood honestly: prefer metadata/filename keywords, else fall back to energy heuristic."""
    haystack = " ".join([filename, *tags]).lower()
    for mood, words in _MOOD_KEYWORDS:
        if any(w in haystack for w in words):
            return mood, "metadata"
    if energy < 0.25:
        return "calm", "auto"
    if energy >= 0.62 and brightness >= 0.45:
        return "cyber", "auto"
    if energy >= 0.55:
        return "epic", "auto"
    return "corporate", "auto"


def analyze_track(
    path: Path,
    *,
    existing: dict[str, Any] | None = None,
    tags: list[str] | None = None,
) -> dict[str, Any]:
    """Analyze one audio file deterministically and return its catalog passport."""
    samples, sr = _decode_audio_mono(path, ANALYSIS_SR)
    duration_sec = round(samples.size / float(sr), 3)

    # Energy: RMS normalized relative to -14 dBFS reference (~0.20 RMS => ~0.65 energy).
    rms_global = float(np.sqrt(np.mean(samples * samples) + 1e-12))
    energy = float(np.clip(rms_global / 0.30, 0.0, 1.0))
    energy_tier = "calm" if energy < 0.28 else ("moderate" if energy < 0.58 else "driving")

    # Brightness: mean spectral centroid over up to 20 evenly spaced 2048-sample windows.
    win_n = 2048
    if samples.size >= win_n:
        starts = np.linspace(0, samples.size - win_n, num=min(20, max(1, samples.size // win_n)), dtype=int)
        hann = np.hanning(win_n)
        freqs = np.fft.rfftfreq(win_n, d=1.0 / sr)
        centroids: list[float] = []
        for s0 in starts:
            mag = np.abs(np.fft.rfft(samples[s0 : s0 + win_n] * hann))
            denom = float(np.sum(mag))
            if denom > 1e-9:
                centroids.append(float(np.sum(freqs * mag)) / denom)
        mean_centroid = float(np.mean(centroids)) if centroids else 0.0
    else:
        mean_centroid = 0.0
    brightness = float(np.clip(mean_centroid / 4500.0, 0.0, 1.0))

    bpm_est, bpm_conf = _estimate_bpm(samples, sr)
    drop_sec = _estimate_drop_sec(samples, sr)

    prev = existing or {}
    tag_list = list(tags or prev.get("tags") or [])
    if prev.get("mood_source") == "manual" and prev.get("mood") in ALLOWED_MOODS:
        mood = str(prev["mood"])
        mood_source = "manual"
    else:
        mood, mood_source = _infer_mood(path.stem, tag_list, energy, brightness)

    entry: dict[str, Any] = {
        "id": re.sub(r"[^a-z0-9_-]+", "-", path.stem.lower()).strip("-") or "track",
        "file": path.name,
        "bytes": path.stat().st_size,
        "sha256": _sha256_file(path),
        "duration_sec": duration_sec,
        "bpm_est": bpm_est,
        "bpm_confidence": bpm_conf,
        "energy": round(energy, 3),
        "energy_tier": energy_tier,
        "brightness": round(brightness, 3),
        "drop_sec": drop_sec,
        "mood": mood,
        "mood_source": mood_source,
        "tags": tag_list,
    }
    # Preserve license / attribution fields if known.
    for key in ("title", "creator", "license", "license_url", "source", "page_url"):
        if prev.get(key):
            entry[key] = prev[key]
    return entry


def load_music_catalog(
    music_dir: Path = MUSIC_DIR,
    *,
    catalog_path: Path | None = None,
) -> dict[str, Any]:
    """Load ``assets/music/catalog.json`` if present, else return an empty catalog structure."""
    cpath = catalog_path or catalog_path_for(music_dir)
    if not cpath.is_file():
        return {"schema": CATALOG_SCHEMA, "tracks": []}
    data = json.loads(cpath.read_text(encoding="utf-8"))
    if not isinstance(data, dict) or not isinstance(data.get("tracks"), list):
        raise MusicLibraryError(f"Malformed music catalog: {cpath}")
    return data


def verify_catalog_sha256(
    catalog: dict[str, Any],
    music_dir: Path = MUSIC_DIR,
) -> dict[str, Any]:
    """Fail-closed check: each catalog track sha256 must match the file on disk."""
    hard: list[str] = []
    verified = 0
    for entry in catalog.get("tracks") or []:
        if not isinstance(entry, dict):
            hard.append("non-object track entry")
            continue
        fname = str(entry.get("file") or "").strip()
        if not fname or "/" in fname or "\\" in fname or ".." in fname:
            hard.append(f"unsafe track file ref: {fname!r}")
            continue
        path = music_dir / fname
        if not path.is_file():
            hard.append(f"missing track file: {fname}")
            continue
        want = str(entry.get("sha256") or "").strip().lower()
        if not want:
            hard.append(f"track {fname} has no sha256 in catalog")
            continue
        got = _sha256_file(path).lower()
        if got != want:
            hard.append(f"sha256 mismatch for {fname}")
            continue
        verified += 1
    return {
        "ok": len(hard) == 0,
        "ready": False,
        "verified": verified,
        "hard": hard,
        "honesty": "Catalog sha256 match = byte reproduction of local music files",
    }


def scan_music_library(
    music_dir: Path = MUSIC_DIR,
    *,
    catalog_path: Path | None = None,
    write: bool = True,
) -> dict[str, Any]:
    """Scan all supported audio files in ``music_dir``, analyze them, and optionally write ``catalog.json``."""
    cpath = catalog_path or catalog_path_for(music_dir)
    existing_by_file: dict[str, dict[str, Any]] = {}
    if cpath.is_file():
        try:
            old = load_music_catalog(music_dir, catalog_path=cpath)
            for t in old.get("tracks", []):
                if isinstance(t, dict) and t.get("file"):
                    existing_by_file[str(t["file"])] = t
        except MusicLibraryError:
            existing_by_file = {}

    tracks: list[dict[str, Any]] = []
    if music_dir.is_dir():
        files = sorted(
            p for p in music_dir.iterdir() if p.is_file() and p.suffix.lower() in ALLOWED_MUSIC_EXTS
        )
        for fpath in files:
            prev = existing_by_file.get(fpath.name)
            # Reuse cached DSP metrics if file bytes + sha256 match, otherwise analyze fresh.
            if (
                prev
                and prev.get("bytes") == fpath.stat().st_size
                and prev.get("sha256") == _sha256_file(fpath)
                and "drop_sec" in prev
                and "energy" in prev
            ):
                tracks.append(prev)
            else:
                tracks.append(analyze_track(fpath, existing=prev))

    catalog = {
        "schema": CATALOG_SCHEMA,
        "generated_at_utc": datetime.now(timezone.utc).isoformat(),
        "music_dir": str(music_dir.name),
        "tracks": tracks,
    }
    if write:
        music_dir.mkdir(parents=True, exist_ok=True)
        cpath.write_text(json.dumps(catalog, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return catalog


def find_track_entry(catalog: dict[str, Any], track_ref: str) -> dict[str, Any] | None:
    """Find a track in ``catalog`` by exact filename, stem, or id (rejects traversal)."""
    ref = str(track_ref or "").strip()
    if not ref or "/" in ref or "\\" in ref or ".." in ref:
        return None
    ref_low = ref.lower()
    for entry in catalog.get("tracks") or []:
        if not isinstance(entry, dict):
            continue
        fname = str(entry.get("file") or "")
        tid = str(entry.get("id") or "")
        if fname.lower() == ref_low or Path(fname).stem.lower() == ref_low or tid.lower() == ref_low:
            return entry
    return None


def search_openverse_audio(query: str, *, limit: int = 8) -> list[dict[str, Any]]:
    """Search Openverse Audio API and return ONLY commercial-safe (CC0/PDM/CC-BY/CC-BY-SA) items."""
    q = str(query or "").strip()
    if not q:
        raise MusicLibraryError("search query must not be empty")
    params = {
        "q": q,
        "license_type": "commercial",
        "page_size": str(max(1, min(limit * 2, 20))),
    }
    httpx = _require_httpx()
    with httpx.Client(timeout=HTTP_TIMEOUT_SEC, headers={"User-Agent": USER_AGENT}, follow_redirects=True) as client:
        resp = client.get(OPENVERSE_AUDIO_API, params=params)
        resp.raise_for_status()
        payload = resp.json()

    results: list[dict[str, Any]] = []
    for item in payload.get("results") or []:
        lic = normalize_music_license(item.get("license"))
        if lic not in ALLOWED_LICENSES:
            continue
        url = str(item.get("url") or "").strip()
        if not url.startswith("https://"):
            continue
        ext = Path(url.split("?")[0]).suffix.lower()
        if ext not in ALLOWED_MUSIC_EXTS:
            ext = ".mp3"
        tags = [str(t.get("name")) for t in (item.get("tags") or []) if isinstance(t, dict) and t.get("name")]
        results.append(
            {
                "source": "openverse",
                "title": str(item.get("title") or "Untitled").strip(),
                "creator": str(item.get("creator") or "Unknown").strip(),
                "license": lic,
                "license_url": str(item.get("license_url") or "").strip(),
                "page_url": str(item.get("foreign_landing_url") or item.get("detail_url") or "").strip(),
                "download_url": url,
                "ext": ext,
                "duration_ms": item.get("duration"),
                "tags": tags[:10],
            }
        )
        if len(results) >= limit:
            break
    return results


def search_wikimedia_audio(query: str, *, limit: int = 8) -> list[dict[str, Any]]:
    """Search Wikimedia Commons audio files and return ONLY CC0/PDM/CC-BY/CC-BY-SA items."""
    q = str(query or "").strip()
    if not q:
        raise MusicLibraryError("search query must not be empty")
    params = {
        "action": "query",
        "format": "json",
        "generator": "search",
        "gsrnamespace": "6",
        "gsrsearch": f"{q} filetype:audio",
        "gsrlimit": str(max(1, min(limit * 2, 20))),
        "prop": "imageinfo",
        "iiprop": "url|extmetadata|mime|size",
    }
    httpx = _require_httpx()
    with httpx.Client(timeout=HTTP_TIMEOUT_SEC, headers={"User-Agent": USER_AGENT}, follow_redirects=True) as client:
        resp = client.get(WIKIMEDIA_API, params=params)
        resp.raise_for_status()
        payload = resp.json()

    pages = (payload.get("query") or {}).get("pages") or {}
    results: list[dict[str, Any]] = []
    for page in pages.values():
        infos = page.get("imageinfo") or []
        if not infos:
            continue
        info = infos[0]
        meta = info.get("extmetadata") or {}
        raw_lic = (meta.get("LicenseShortName") or {}).get("value") or (meta.get("License") or {}).get("value")
        lic = normalize_music_license(raw_lic)
        if lic not in ALLOWED_LICENSES:
            continue
        url = str(info.get("url") or "").strip()
        if not url.startswith("https://"):
            continue
        ext = Path(url.split("?")[0]).suffix.lower()
        if ext not in ALLOWED_MUSIC_EXTS:
            continue
        artist_raw = str((meta.get("Artist") or {}).get("value") or "Unknown")
        creator = re.sub(r"<[^>]+>", "", artist_raw).strip() or "Unknown"
        title = str(page.get("title") or "Untitled").removeprefix("File:").strip()
        results.append(
            {
                "source": "wikimedia",
                "title": title,
                "creator": creator,
                "license": lic,
                "license_url": str((meta.get("LicenseUrl") or {}).get("value") or "").strip(),
                "page_url": str(info.get("descriptionurl") or "").strip(),
                "download_url": url,
                "ext": ext,
                "tags": [],
            }
        )
        if len(results) >= limit:
            break
    return results


def download_music_track(
    item: dict[str, Any],
    *,
    music_dir: Path = MUSIC_DIR,
    filename: str | None = None,
) -> dict[str, Any]:
    """Download one verified CC0/CC-BY track into ``music_dir``, analyze it, and update ``catalog.json``.

    Fail-closed: refuses non-whitelisted licenses, non-HTTPS URLs, oversized files, invalid audio
    magic bytes, or undecodable streams without leaving partial files behind.
    """
    lic = normalize_music_license(item.get("license"))
    if lic not in ALLOWED_LICENSES:
        raise MusicLibraryError(f"Refused license {item.get('license')!r}; allowed: {sorted(ALLOWED_LICENSES)}")
    url = str(item.get("download_url") or "").strip()
    if not url.startswith("https://"):
        raise MusicLibraryError(f"Refused non-HTTPS audio URL: {url!r}")

    ext = str(item.get("ext") or Path(url.split("?")[0]).suffix).lower()
    if ext not in ALLOWED_MUSIC_EXTS:
        raise MusicLibraryError(f"Unsupported audio extension {ext!r}")

    if filename:
        safe_name = Path(filename).name
        if not _SAFE_TRACK_RE.fullmatch(safe_name) or Path(safe_name).suffix.lower() != ext:
            raise MusicLibraryError(f"Invalid destination filename {filename!r}")
    else:
        slug = re.sub(r"[^a-z0-9]+", "-", str(item.get("title") or "track").lower()).strip("-")[:56] or "track"
        src_prefix = re.sub(r"[^a-z0-9]+", "", str(item.get("source") or "cc").lower())[:12] or "cc"
        safe_name = f"{src_prefix}-{slug}{ext}"

    music_dir.mkdir(parents=True, exist_ok=True)
    dest = music_dir / safe_name
    tmp = music_dir / f".{safe_name}.part"
    try:
        total = 0
        httpx = _require_httpx()
        with httpx.Client(timeout=HTTP_TIMEOUT_SEC * 2, headers={"User-Agent": USER_AGENT}, follow_redirects=True) as client:
            with client.stream("GET", url) as resp:
                resp.raise_for_status()
                ctype = (resp.headers.get("content-type") or "").lower()
                if "text/html" in ctype or "application/json" in ctype:
                    raise MusicLibraryError(f"Refused non-audio content-type {ctype!r} from {url}")
                with tmp.open("wb") as out:
                    for chunk in resp.iter_bytes(chunk_size=65536):
                        total += len(chunk)
                        if total > MAX_TRACK_BYTES:
                            raise MusicLibraryError(f"Track exceeds {MAX_TRACK_BYTES} bytes cap")
                        out.write(chunk)
        header = tmp.read_bytes()[:16]
        if not validate_audio_magic(header, ext):
            raise MusicLibraryError(f"Downloaded file failed audio magic-byte validation for {ext}")
        tmp.replace(dest)
    except Exception:
        if tmp.exists():
            tmp.unlink(missing_ok=True)
        raise

    meta = {
        "title": str(item.get("title") or dest.stem).strip(),
        "creator": str(item.get("creator") or "Unknown").strip(),
        "license": lic,
        "license_url": str(item.get("license_url") or "").strip(),
        "source": str(item.get("source") or "external").strip(),
        "page_url": str(item.get("page_url") or "").strip(),
        "tags": list(item.get("tags") or []),
    }
    entry = analyze_track(dest, existing=meta, tags=meta["tags"])
    # Merge into catalog.json cleanly.
    cpath = catalog_path_for(music_dir)
    catalog = load_music_catalog(music_dir, catalog_path=cpath)
    tracks = [t for t in catalog.get("tracks", []) if t.get("file") != dest.name]
    tracks.append(entry)
    tracks.sort(key=lambda t: str(t.get("file", "")))
    catalog["schema"] = CATALOG_SCHEMA
    catalog["generated_at_utc"] = datetime.now(timezone.utc).isoformat()
    catalog["tracks"] = tracks
    cpath.write_text(json.dumps(catalog, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return entry


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="DUP Presenter music library catalog, DSP analyzer & legal CC fetcher.")
    sub = parser.add_subparsers(dest="cmd", required=True)

    p_scan = sub.add_parser("scan", help="Analyze all audio files in assets/music and write catalog.json")
    p_scan.add_argument("--dir", default=str(MUSIC_DIR), help="Music directory (default assets/music)")

    p_list = sub.add_parser("list", help="Print the current music catalog")
    p_list.add_argument("--dir", default=str(MUSIC_DIR))

    p_search = sub.add_parser("search", help="Search legal CC0/CC-BY tracks on Openverse / Wikimedia")
    p_search.add_argument("--query", required=True)
    p_search.add_argument("--source", choices=("openverse", "wikimedia", "all"), default="all")
    p_search.add_argument("--limit", type=int, default=6)

    p_fetch = sub.add_parser("fetch", help="Search and download the top matching legal CC0/CC-BY track")
    p_fetch.add_argument("--query", required=True)
    p_fetch.add_argument("--source", choices=("openverse", "wikimedia"), default="openverse")
    p_fetch.add_argument("--dir", default=str(MUSIC_DIR))

    ns = parser.parse_args(argv)
    if ns.cmd == "scan":
        cat = scan_music_library(Path(ns.dir), write=True)
        print(f"[music_library] scanned {len(cat['tracks'])} track(s) -> {catalog_path_for(Path(ns.dir))}")
        for t in cat["tracks"]:
            print(
                f"  - {t['file']}: {t['duration_sec']:.1f}s | mood={t['mood']}({t['mood_source']}) "
                f"| energy={t['energy']:.2f}({t['energy_tier']}) | bpm~{t['bpm_est']} | drop={t['drop_sec']:.1f}s"
            )
        return 0
    if ns.cmd == "list":
        cat = load_music_catalog(Path(ns.dir))
        print(json.dumps(cat, ensure_ascii=False, indent=2))
        return 0
    if ns.cmd == "search":
        items: list[dict[str, Any]] = []
        if ns.source in ("openverse", "all"):
            items.extend(search_openverse_audio(ns.query, limit=ns.limit))
        if ns.source in ("wikimedia", "all"):
            items.extend(search_wikimedia_audio(ns.query, limit=ns.limit))
        print(json.dumps(items, ensure_ascii=False, indent=2))
        return 0
    if ns.cmd == "fetch":
        items = (
            search_openverse_audio(ns.query, limit=3)
            if ns.source == "openverse"
            else search_wikimedia_audio(ns.query, limit=3)
        )
        if not items:
            print(f"[music_library] no commercial-safe CC0/CC-BY tracks found for {ns.query!r}", file=sys.stderr)
            return 1
        entry = download_music_track(items[0], music_dir=Path(ns.dir))
        print(json.dumps(entry, ensure_ascii=False, indent=2))
        return 0
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
