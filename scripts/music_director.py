"""Per-slide cinematic music direction & deterministic score pre-mixer.

Architecture (pre-mix score WAV before Remotion):
  - ``build_deck.py`` computes exact slide timings (``start_sec``, ``duration_sec``, ``total_seconds``)
    after TTS generation and ``TransitionSeries`` overlap.
  - When any slide declares ``music_cue``, ``render_music_score()`` renders ONE deterministic
    48 kHz stereo score WAV (``public/music/<slug>_score.wav``) with smooth raised-cosine ``mute``
    dips, ``boost`` gain ramps, and equal-power crossfaded ``switch`` transitions (supporting exact
    ``start_offset_sec`` or ``"drop"`` resolved from ``assets/music/catalog.json`` / DSP analysis).
  - Remotion plays that single pre-mixed score through its existing frame-accurate speech ducking
    bus (no multi-decoder clicks in headless Chromium), and ffmpeg still masters the final MP4 to
    the deck's loudness profile (-16 LUFS broadcast / -14 LUFS streaming).

Invariants (fail-closed):
  - Unknown ``action``, missing ``track`` on ``switch``, path traversal in ``track``, out-of-range
    ``fade_sec`` / ``gain_db``, or non-existent audio files raise ``MusicDirectorError``.
  - Output score WAV is strictly peak-guarded (never clips: peak <= 0.98) and SHA-256 bound.
"""

from __future__ import annotations

import hashlib
import math
import subprocess
import sys
import tempfile
import wave
from pathlib import Path
from typing import Any

import numpy as np

SCRIPTS_DIR = Path(__file__).resolve().parent
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

from audio_fx import SR as SCORE_SR, find_ffmpeg  # noqa: E402
from music_library import (  # noqa: E402
    ALLOWED_MUSIC_EXTS,
    MUSIC_DIR,
    MusicLibraryError,
    analyze_track,
    find_track_entry,
    load_music_catalog,
)

MUSIC_CUE_ACTIONS = frozenset({"continue", "mute", "boost", "switch"})
MIN_FADE_SEC = 0.2
MAX_FADE_SEC = 3.0
DEFAULT_FADE_SEC = 0.8
MIN_GAIN_DB = -12.0
MAX_GAIN_DB = 6.0
DEFAULT_BOOST_DB = 3.5
LOOP_XFADE_SEC = 0.5
PEAK_CEILING = 0.96


class MusicDirectorError(ValueError):
    """Fail-closed validation or rendering error in Music Director."""


def _is_number(val: Any) -> bool:
    return isinstance(val, (int, float)) and not isinstance(val, bool) and math.isfinite(float(val))


def resolve_track_path(
    track_ref: str,
    *,
    music_dir: Path = MUSIC_DIR,
    catalog: dict[str, Any] | None = None,
) -> Path:
    """Resolve a plain filename or catalog track id inside ``music_dir`` (refuses traversal)."""
    ref = str(track_ref or "").strip()
    if not ref or "/" in ref or "\\" in ref or ".." in ref or Path(ref).name != ref:
        raise MusicDirectorError(f"music_cue.track must be a plain filename or catalog id, got {track_ref!r}")
    direct = music_dir / ref
    if direct.is_file() and direct.suffix.lower() in ALLOWED_MUSIC_EXTS:
        return direct
    cat = catalog if catalog is not None else load_music_catalog(music_dir)
    entry = find_track_entry(cat, ref)
    if entry and entry.get("file"):
        cand = music_dir / Path(str(entry["file"])).name
        if cand.is_file() and cand.suffix.lower() in ALLOWED_MUSIC_EXTS:
            return cand
    raise MusicDirectorError(f"music_cue.track {track_ref!r} not found in {music_dir}")


def validate_music_cue(
    raw: Any,
    where: str,
    *,
    music_dir: Path | None = None,
    check_files: bool = False,
) -> dict[str, Any]:
    """Validate one slide's ``music_cue`` object fail-closed and return a normalized copy."""
    if not isinstance(raw, dict):
        raise MusicDirectorError(f"{where}: music_cue must be an object")

    allowed_keys = {"action", "track", "start_offset_sec", "fade_sec", "gain_db"}
    unknown = set(raw) - allowed_keys
    if unknown:
        raise MusicDirectorError(f"{where}: music_cue has unknown field(s): {sorted(unknown)}")

    action = raw.get("action")
    if not isinstance(action, str) or action not in MUSIC_CUE_ACTIONS:
        raise MusicDirectorError(
            f"{where}: music_cue.action must be one of {sorted(MUSIC_CUE_ACTIONS)}, got {action!r}"
        )

    track = raw.get("track")
    if action == "switch":
        if not isinstance(track, str) or not track.strip():
            raise MusicDirectorError(f"{where}: music_cue action='switch' requires a non-empty 'track'")
        if "/" in track or "\\" in track or ".." in track or Path(track).name != track:
            raise MusicDirectorError(f"{where}: music_cue.track must be a plain filename or id, got {track!r}")
        if check_files and music_dir is not None:
            resolve_track_path(track, music_dir=music_dir)
    elif track is not None:
        raise MusicDirectorError(f"{where}: music_cue.track is only valid with action='switch' (got action={action!r})")

    start_offset = raw.get("start_offset_sec")
    if start_offset is not None:
        if action != "switch":
            raise MusicDirectorError(
                f"{where}: music_cue.start_offset_sec is only valid with action='switch' (got action={action!r})"
            )
        if start_offset != "drop":
            if not _is_number(start_offset) or float(start_offset) < 0.0:
                raise MusicDirectorError(
                    f"{where}: music_cue.start_offset_sec must be 'drop' or a number >= 0, got {start_offset!r}"
                )

    fade_raw = raw.get("fade_sec", DEFAULT_FADE_SEC)
    if not _is_number(fade_raw) or not (MIN_FADE_SEC <= float(fade_raw) <= MAX_FADE_SEC):
        raise MusicDirectorError(
            f"{where}: music_cue.fade_sec must be in [{MIN_FADE_SEC}, {MAX_FADE_SEC}], got {fade_raw!r}"
        )

    gain_raw = raw.get("gain_db")
    if action == "mute":
        if gain_raw is not None:
            raise MusicDirectorError(f"{where}: music_cue.gain_db is not allowed with action='mute'")
        gain_db = 0.0
    elif gain_raw is None:
        gain_db = DEFAULT_BOOST_DB if action == "boost" else 0.0
    else:
        if not _is_number(gain_raw) or not (MIN_GAIN_DB <= float(gain_raw) <= MAX_GAIN_DB):
            raise MusicDirectorError(
                f"{where}: music_cue.gain_db must be in [{MIN_GAIN_DB}, {MAX_GAIN_DB}], got {gain_raw!r}"
            )
        gain_db = float(gain_raw)

    return {
        "action": action,
        "track": str(track).strip() if track is not None else None,
        "start_offset_sec": "drop" if start_offset == "drop" else (float(start_offset) if start_offset is not None else 0.0),
        "fade_sec": float(fade_raw),
        "gain_db": gain_db,
    }


def _decode_stereo_f32(path: Path, target_sr: int = SCORE_SR) -> np.ndarray:
    """Decode an audio file into a (N, 2) float32 stereo array at ``target_sr``."""
    if not path.is_file():
        raise MusicDirectorError(f"audio file not found: {path}")
    if path.suffix.lower() == ".wav":
        try:
            with wave.open(str(path), "rb") as wf:
                ch = wf.getnchannels()
                sw = wf.getsampwidth()
                sr = wf.getframerate()
                nframes = wf.getnframes()
                raw = wf.readframes(nframes)
            if sr > 0 and nframes > 0 and sw in (1, 2, 4):
                if sw == 2:
                    arr = np.frombuffer(raw, dtype="<i2").astype(np.float32) / 32768.0
                elif sw == 4:
                    arr = np.frombuffer(raw, dtype="<i4").astype(np.float32) / 2147483648.0
                else:
                    arr = (np.frombuffer(raw, dtype=np.uint8).astype(np.float32) - 128.0) / 128.0
                if ch == 1:
                    stereo = np.stack([arr, arr], axis=1)
                elif ch == 2:
                    stereo = arr.reshape(-1, 2)
                else:
                    mono = arr.reshape(-1, ch).mean(axis=1)
                    stereo = np.stack([mono, mono], axis=1)
                if sr != target_sr and stereo.shape[0] > 1:
                    new_len = max(1, int(round(stereo.shape[0] * target_sr / float(sr))))
                    x_old = np.linspace(0.0, 1.0, stereo.shape[0], endpoint=False)
                    x_new = np.linspace(0.0, 1.0, new_len, endpoint=False)
                    left = np.interp(x_new, x_old, stereo[:, 0]).astype(np.float32)
                    right = np.interp(x_new, x_old, stereo[:, 1]).astype(np.float32)
                    stereo = np.stack([left, right], axis=1)
                return stereo
        except wave.Error:
            pass

    ffmpeg = find_ffmpeg()
    with tempfile.TemporaryDirectory(prefix="dup_score_dec_") as tmp:
        out_wav = Path(tmp) / "decoded.wav"
        cmd = [
            str(ffmpeg),
            "-y",
            "-v",
            "error",
            "-i",
            str(path),
            "-ac",
            "2",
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
            raise MusicDirectorError(f"ffmpeg stereo decode failed for {path.name}: {err or 'empty output'}")
        with wave.open(str(out_wav), "rb") as wf:
            raw = wf.readframes(wf.getnframes())
        arr = np.frombuffer(raw, dtype="<i2").astype(np.float32) / 32768.0
        if arr.size < 2:
            raise MusicDirectorError(f"{path.name}: decoded empty audio")
        return arr[: (arr.size // 2) * 2].reshape(-1, 2).copy()


def _slice_looped(audio: np.ndarray, start_sample: int, length: int, sr: int = SCORE_SR) -> np.ndarray:
    """Extract ``length`` stereo samples from ``audio`` starting at ``start_sample``, looping seamlessly."""
    n = audio.shape[0]
    if n <= 0 or length <= 0:
        return np.zeros((max(0, length), 2), dtype=np.float32)
    pos = start_sample % n
    if pos + length <= n:
        return audio[pos : pos + length].copy()

    out = np.zeros((length, 2), dtype=np.float32)
    xfade = min(int(round(LOOP_XFADE_SEC * sr)), n // 4)
    written = 0
    while written < length:
        avail = n - pos
        take = min(avail, length - written)
        chunk = audio[pos : pos + take]
        if written > 0 and xfade > 0 and take >= xfade:
            # Blend boundary softly with previous tail to prevent loop seam clicks.
            t = np.linspace(0.0, 0.5 * math.pi, xfade, dtype=np.float32)[:, None]
            fade_in = np.sin(t)
            fade_out = np.cos(t)
            out[written - xfade : written] = (
                out[written - xfade : written] * fade_out + chunk[:xfade] * fade_in
            )
            rem = take - xfade
            if rem > 0:
                copy_n = min(rem, length - written)
                out[written : written + copy_n] = chunk[xfade : xfade + copy_n]
                written += copy_n
            pos = (pos + take) % n
            continue
        out[written : written + take] = chunk
        written += take
        pos = (pos + take) % n
    return out


def _resolve_drop_offset(path: Path, catalog: dict[str, Any]) -> float:
    entry = find_track_entry(catalog, path.name)
    if entry and _is_number(entry.get("drop_sec")):
        return max(0.0, float(entry["drop_sec"]))
    try:
        info = analyze_track(path)
        return max(0.0, float(info.get("drop_sec", 0.0)))
    except MusicLibraryError as exc:
        raise MusicDirectorError(f"Cannot resolve 'drop' offset for {path.name}: {exc}") from exc


def _write_wav_stereo_16(path: Path, audio: np.ndarray, sr: int = SCORE_SR) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    clipped = np.clip(audio, -1.0, 1.0)
    pcm = (clipped * 32767.0).astype("<i2")
    with wave.open(str(path), "wb") as wf:
        wf.setnchannels(2)
        wf.setsampwidth(2)
        wf.setframerate(sr)
        wf.writeframes(pcm.tobytes())


def render_music_score(
    slides: list[dict[str, Any]],
    total_sec: float,
    default_track: Path,
    dest_wav: Path,
    *,
    music_dir: Path = MUSIC_DIR,
    catalog: dict[str, Any] | None = None,
    sr: int = SCORE_SR,
    speech_windows_global: list[tuple[float, float]] | None = None,
    spectral_carve_db: float | None = None,
) -> dict[str, Any]:
    """Render a deterministic, peak-safe 48 kHz stereo music score following per-slide ``music_cue``s.

    When ``spectral_carve_db`` is given together with ``speech_windows_global`` (absolute seconds on the
    deck timeline), the 1-4 kHz vocal presence band is carved out of the score during those windows
    (``spectral_carve_music``), so dialogue sits in its own spectral pocket. Carve is applied after the
    cue/gain pass and before the peak guard.

    Returns an audit dictionary with ``score_file``, ``sha256``, ``tracks_used``, ``cues_applied``,
    ``peak`` and ``spectral_carve_db``.
    """
    if total_sec <= 0.0:
        raise MusicDirectorError(f"total_sec must be > 0, got {total_sec}")
    if not default_track.is_file():
        raise MusicDirectorError(f"default music track not found: {default_track}")
    if spectral_carve_db is not None and speech_windows_global is None:
        raise MusicDirectorError("spectral_carve_db requires speech_windows_global (fail-closed)")

    cat = catalog if catalog is not None else load_music_catalog(music_dir)
    total_samples = max(1, int(round(total_sec * sr)))
    decoded_cache: dict[Path, np.ndarray] = {}

    def _get_audio(p: Path) -> np.ndarray:
        if p not in decoded_cache:
            decoded_cache[p] = _decode_stereo_f32(p, target_sr=sr)
        return decoded_cache[p]

    # Build chronological slide windows.
    windows: list[tuple[int, int, dict[str, Any], dict[str, Any]]] = []
    for idx, sl in enumerate(slides):
        start_s = max(0.0, float(sl.get("start_sec", 0.0)))
        if idx + 1 < len(slides) and slides[idx + 1].get("start_sec") is not None:
            end_s = max(start_s, float(slides[idx + 1]["start_sec"]))
        else:
            end_s = total_sec
        s0 = min(total_samples, int(round(start_s * sr)))
        s1 = min(total_samples, max(s0, int(round(end_s * sr))))
        raw_cue = sl.get("music_cue")
        cue = (
            validate_music_cue(raw_cue, f"Slide {sl.get('id', idx)}", music_dir=music_dir, check_files=True)
            if raw_cue is not None
            else {"action": "continue", "track": None, "start_offset_sec": 0.0, "fade_sec": DEFAULT_FADE_SEC, "gain_db": 0.0}
        )
        windows.append((s0, s1, sl, cue))

    if windows and windows[-1][1] < total_samples:
        s0, _, sl, cue = windows[-1]
        windows[-1] = (s0, total_samples, sl, cue)

    score = np.zeros((total_samples, 2), dtype=np.float32)
    cur_track = default_track
    cur_cursor = 0
    cur_gain = 1.0
    tracks_used: list[str] = [default_track.name]
    cues_applied: list[dict[str, Any]] = []

    for idx, (s0, s1, sl, cue) in enumerate(windows):
        seg_len = s1 - s0
        if seg_len <= 0:
            continue
        action = cue["action"]
        fade_samples = min(int(round(cue["fade_sec"] * sr)), max(1, seg_len // 2))
        target_gain = 0.0 if action == "mute" else float(10.0 ** (cue["gain_db"] / 20.0))

        if action == "switch":
            new_track = resolve_track_path(str(cue["track"]), music_dir=music_dir, catalog=cat)
            if new_track.name not in tracks_used:
                tracks_used.append(new_track.name)
            offset_sec = (
                _resolve_drop_offset(new_track, cat)
                if cue["start_offset_sec"] == "drop"
                else float(cue["start_offset_sec"])
            )
            new_audio = _get_audio(new_track)
            new_cursor = int(round(offset_sec * sr)) % new_audio.shape[0]
            new_seg = _slice_looped(new_audio, new_cursor, seg_len, sr) * target_gain

            if idx > 0 and cur_gain > 1e-4 and fade_samples > 1:
                # Equal-power crossfade from old track into new track at the start of the slide.
                old_audio = _get_audio(cur_track)
                old_tail = _slice_looped(old_audio, cur_cursor, fade_samples, sr) * cur_gain
                t = np.linspace(0.0, 0.5 * math.pi, fade_samples, dtype=np.float32)[:, None]
                new_seg[:fade_samples] = old_tail * np.cos(t) + new_seg[:fade_samples] * np.sin(t)
            elif idx > 0 and cur_gain <= 1e-4 and fade_samples > 1:
                # Coming out of a mute: smooth raised-cosine fade in.
                t = np.linspace(0.0, math.pi, fade_samples, dtype=np.float32)[:, None]
                new_seg[:fade_samples] *= 0.5 * (1.0 - np.cos(t))

            score[s0:s1] = new_seg
            cur_track = new_track
            cur_cursor = (new_cursor + seg_len) % new_audio.shape[0]
            cur_gain = target_gain
            cues_applied.append(
                {
                    "slide": sl.get("id"),
                    "action": "switch",
                    "track": new_track.name,
                    "start_offset_sec": round(offset_sec, 2),
                    "fade_sec": cue["fade_sec"],
                    "gain_db": cue["gain_db"],
                }
            )
        else:
            audio = _get_audio(cur_track)
            seg = _slice_looped(audio, cur_cursor, seg_len, sr)
            if abs(target_gain - cur_gain) > 1e-4 and fade_samples > 1:
                # Smooth raised-cosine gain transition over fade_samples.
                t = np.linspace(0.0, math.pi, fade_samples, dtype=np.float32)[:, None]
                ramp = cur_gain + (target_gain - cur_gain) * 0.5 * (1.0 - np.cos(t))
                seg[:fade_samples] *= ramp
                if seg_len > fade_samples:
                    seg[fade_samples:] *= target_gain
            else:
                seg *= target_gain
            score[s0:s1] = seg
            cur_cursor = (cur_cursor + seg_len) % audio.shape[0]
            cur_gain = target_gain
            if sl.get("music_cue") is not None:
                cues_applied.append(
                    {
                        "slide": sl.get("id"),
                        "action": action,
                        "fade_sec": cue["fade_sec"],
                        "gain_db": cue["gain_db"],
                    }
                )

    if spectral_carve_db is not None and speech_windows_global:
        score = spectral_carve_music(
            score,
            speech_windows_global,
            sr=sr,
            carve_db=float(spectral_carve_db),
        )

    # Peak safety: uniform headroom scaling if boost pushed any sample above PEAK_CEILING (no hard clip).
    peak = float(np.max(np.abs(score))) if score.size else 0.0
    if peak > PEAK_CEILING:
        score *= PEAK_CEILING / peak
        peak = float(np.max(np.abs(score)))

    _write_wav_stereo_16(dest_wav, score, sr=sr)
    sha = hashlib.sha256(dest_wav.read_bytes()).hexdigest()
    return {
        "score_file": dest_wav.name,
        "sha256": sha,
        "duration_sec": round(total_samples / float(sr), 3),
        "tracks_used": tracks_used,
        "cues_applied": cues_applied,
        "peak": round(peak, 4),
        "spectral_carve_db": float(spectral_carve_db) if spectral_carve_db is not None else None,
    }


def _speech_activity_envelope(
    n_samples: int,
    speech_windows: list[tuple[float, float]] | list[list[float]],
    *,
    sr: int = SCORE_SR,
    attack_sec: float = 0.08,
    release_sec: float = 0.22,
) -> np.ndarray:
    """Build a smooth ``[0.0, 1.0]`` speech-activity envelope with raised-cosine ramps."""
    env = np.zeros(n_samples, dtype=np.float32)
    if not speech_windows or n_samples <= 0:
        return env
    atk = max(1, int(round(max(0.005, attack_sec) * sr)))
    rel = max(1, int(round(max(0.005, release_sec) * sr)))
    for win in speech_windows:
        if len(win) < 2:
            continue
        t0, t1 = float(win[0]), float(win[1])
        if t1 <= t0:
            continue
        i0 = max(0, int(round(t0 * sr)))
        i1 = min(n_samples, int(round(t1 * sr)))
        if i1 <= i0:
            continue
        env[i0:i1] = 1.0
        # Smooth pre-attack ramp before i0
        a0 = max(0, i0 - atk)
        if i0 > a0:
            ramp = 0.5 * (1.0 - np.cos(np.linspace(0.0, math.pi, i0 - a0, dtype=np.float32)))
            env[a0:i0] = np.maximum(env[a0:i0], ramp)
        # Smooth release tail after i1
        r1 = min(n_samples, i1 + rel)
        if r1 > i1:
            ramp = 0.5 * (1.0 + np.cos(np.linspace(0.0, math.pi, r1 - i1, dtype=np.float32)))
            env[i1:r1] = np.maximum(env[i1:r1], ramp)
    return env


def spectral_carve_music(
    music: np.ndarray,
    speech_windows: list[tuple[float, float]] | list[list[float]],
    *,
    sr: int = SCORE_SR,
    carve_db: float = -6.5,
    low_hz: float = 1000.0,
    high_hz: float = 4000.0,
    attack_sec: float = 0.08,
    release_sec: float = 0.22,
) -> np.ndarray:
    """Carve ONLY the vocal presence band (1–4 kHz) out of ``music`` during speech windows.

    Preserves sub-bass weight (<1 kHz) and airy shimmer (>4 kHz) so music stays cinematic while
    dialogue sits clearly in the center pocket (OpenDubStage pattern).
    """
    if music.ndim != 2 or music.shape[1] != 2:
        raise MusicDirectorError(f"spectral_carve_music expects stereo (N, 2) array, got shape {music.shape}")
    if not (-24.0 <= carve_db <= 0.0):
        raise MusicDirectorError(f"carve_db must be in [-24.0, 0.0], got {carve_db}")
    if not (200.0 <= low_hz < high_hz <= sr * 0.45):
        raise MusicDirectorError(f"Invalid presence band [{low_hz}, {high_hz}] Hz for sr={sr}")

    n = music.shape[0]
    if n < 64 or not speech_windows or abs(carve_db) < 1e-3:
        return music.astype(np.float32, copy=True)

    from scipy.signal import butter, sosfiltfilt

    sos = butter(4, [low_hz, high_hz], btype="bandpass", fs=sr, output="sos")
    presence = np.empty_like(music, dtype=np.float32)
    for ch in range(2):
        presence[:, ch] = sosfiltfilt(sos, music[:, ch].astype(np.float64)).astype(np.float32)

    env = _speech_activity_envelope(n, speech_windows, sr=sr, attack_sec=attack_sec, release_sec=release_sec)[:, None]
    target_gain = float(10.0 ** (carve_db / 20.0))
    # Remove (1 - target_gain) * env fraction of the presence band only
    carved = music.astype(np.float32) - presence * ((1.0 - target_gain) * env)
    return carved.astype(np.float32)


def mix_four_stem_cinema(
    *,
    duration_sec: float,
    voice: np.ndarray | None = None,
    music: np.ndarray | None = None,
    ambience: np.ndarray | None = None,
    foley_cues: list[dict[str, Any]] | None = None,
    speech_windows: list[tuple[float, float]] | list[list[float]] | None = None,
    sr: int = SCORE_SR,
    ambience_gain_db: float = -18.0,
    music_gain_db: float = -9.5,
    carve_db: float = -6.5,
    dest_wav: Path | None = None,
) -> dict[str, Any]:
    """Mix 4 cinema stems (Voice + Continuous Ambience + Spectrally-Carved Music + Action Foley).

    Returns peak-guarded stereo float32 mix (plus writes ``dest_wav`` if provided) and per-stem
    RMS telemetry. Fail-closed on invalid gains or sample-rate/shape errors.
    """
    if not _is_number(duration_sec) or float(duration_sec) <= 0.0:
        raise MusicDirectorError(f"duration_sec must be > 0, got {duration_sec!r}")
    total_samples = max(1, int(round(float(duration_sec) * sr)))

    def _to_stereo(arr: np.ndarray | None) -> np.ndarray:
        if arr is None or arr.size == 0:
            return np.zeros((total_samples, 2), dtype=np.float32)
        a = np.asarray(arr, dtype=np.float32)
        if a.ndim == 1:
            a = np.column_stack([a, a])
        if a.ndim != 2 or a.shape[1] != 2:
            raise MusicDirectorError(f"Stem must be 1D mono or (N, 2) stereo, got {a.shape}")
        out = np.zeros((total_samples, 2), dtype=np.float32)
        copy_n = min(total_samples, a.shape[0])
        out[:copy_n] = a[:copy_n]
        return out

    # Stem 1: Dialogue (anchor)
    stem_voice = _to_stereo(voice)

    # Stem 2: Continuous atmospheric room-tone/drone bed (never dead air)
    if ambience is not None and ambience.size > 0:
        amb_raw = np.asarray(ambience, dtype=np.float32)
        if amb_raw.ndim == 1:
            amb_raw = np.column_stack([amb_raw, amb_raw])
        stem_amb = _slice_looped(amb_raw, 0, total_samples, sr) * float(10.0 ** (ambience_gain_db / 20.0))
    else:
        stem_amb = np.zeros((total_samples, 2), dtype=np.float32)

    # Stem 3: Music with 1–4 kHz spectral carve during active speech windows
    if music is not None and music.size > 0:
        mus_raw = np.asarray(music, dtype=np.float32)
        if mus_raw.ndim == 1:
            mus_raw = np.column_stack([mus_raw, mus_raw])
        mus_full = _slice_looped(mus_raw, 0, total_samples, sr) * float(10.0 ** (music_gain_db / 20.0))
        stem_music = spectral_carve_music(mus_full, speech_windows or [], sr=sr, carve_db=carve_db)
    else:
        stem_music = np.zeros((total_samples, 2), dtype=np.float32)

    # Stem 4: Action-frame Foley cues with 5ms anti-click micro-fades
    stem_foley = np.zeros((total_samples, 2), dtype=np.float32)
    placed_foley = 0
    fade_n = max(1, int(round(0.005 * sr)))
    for idx, cue in enumerate(foley_cues or []):
        if not isinstance(cue, dict):
            raise MusicDirectorError(f"foley_cues[{idx}] must be an object")
        at_sec = float(cue.get("at_sec", 0.0))
        if at_sec < 0.0:
            raise MusicDirectorError(f"foley_cues[{idx}].at_sec must be >= 0, got {at_sec}")
        gain_db = float(cue.get("gain_db", -6.0))
        if cue.get("samples") is not None:
            raw_f = np.asarray(cue["samples"], dtype=np.float32)
            if raw_f.ndim == 1:
                raw_f = np.column_stack([raw_f, raw_f])
        elif cue.get("path"):
            raw_f = _decode_stereo_f32(Path(cue["path"]), target_sr=sr)
        else:
            raise MusicDirectorError(f"foley_cues[{idx}] requires 'samples' or 'path'")
        if raw_f.shape[0] == 0:
            continue
        f_gain = float(10.0 ** (gain_db / 20.0))
        clip = raw_f.copy() * f_gain
        fn = min(fade_n, clip.shape[0] // 2)
        if fn > 1:
            ramp = np.linspace(0.0, 1.0, fn, dtype=np.float32)[:, None]
            clip[:fn] *= ramp
            clip[-fn:] *= ramp[::-1]
        i0 = int(round(at_sec * sr))
        if i0 >= total_samples:
            continue
        i1 = min(total_samples, i0 + clip.shape[0])
        stem_foley[i0:i1] += clip[: i1 - i0]
        placed_foley += 1

    mix = stem_voice + stem_amb + stem_music + stem_foley
    peak = float(np.max(np.abs(mix))) if mix.size else 0.0
    if peak > PEAK_CEILING:
        mix *= PEAK_CEILING / peak
        peak = float(np.max(np.abs(mix)))

    def _rms_db(arr: np.ndarray) -> float:
        rms = float(np.sqrt(np.mean(arr * arr))) if arr.size else 0.0
        return round(20.0 * math.log10(max(rms, 1e-7)), 2)

    out_info: dict[str, Any] = {
        "duration_sec": round(total_samples / float(sr), 3),
        "sr": sr,
        "peak": round(peak, 4),
        "foley_placed": placed_foley,
        "stem_rms_db": {
            "voice": _rms_db(stem_voice),
            "ambience": _rms_db(stem_amb),
            "music": _rms_db(stem_music),
            "foley": _rms_db(stem_foley),
            "mix": _rms_db(mix),
        },
        "mix": mix.astype(np.float32),
    }
    if dest_wav is not None:
        _write_wav_stereo_16(dest_wav, mix, sr=sr)
        out_info["dest_wav"] = str(dest_wav)
        out_info["sha256"] = hashlib.sha256(dest_wav.read_bytes()).hexdigest()
    return out_info
