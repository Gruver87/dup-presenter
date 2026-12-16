"""Named SFX library (Stage 5): deck cues can reference effects by ``name`` instead of a file path.

Every effect is synthesized locally and deterministically (fixed RNG seed, no third-party audio, so
there is no licence to track). Files live in ``public/sfx/library/`` with a manifest that records
sha256 and duration. A cue ``{"name": "impact", "at_sec": 0.4}`` is resolved to
``{"src": "sfx/library/impact.wav", ...}`` before validation and rendering.

Fail-closed: unknown names are refused; a cue must have exactly one of ``src`` or ``name``.
"""

from __future__ import annotations

import hashlib
import json
import sys
from pathlib import Path
from typing import Any, Callable

import numpy as np

from audio_fx import SR, _synth_ui_pop, _synth_whoosh, _write_wav_mono

ROOT = Path(__file__).resolve().parent.parent
LIBRARY_DIR = ROOT / "public" / "sfx" / "library"
MANIFEST_PATH = LIBRARY_DIR / "manifest.json"
LOCK_PATH = ROOT / "config" / "sfx_library.lock.json"
MANIFEST_SCHEMA = "dup-sfx-library/1"
LOCK_SCHEMA = "dup-presenter.sfx_library.lock.v1"
LIBRARY_REL_PREFIX = "sfx/library"
RNG_SEED = 20260401  # fixed: the same library bytes on every machine


class SfxLibraryError(ValueError):
    """Unknown library name or malformed cue (fail-closed)."""


class SfxLockError(SfxLibraryError):
    """Whitelist / sha256 lock mismatch (fail-closed)."""


def _fade(x: np.ndarray, sr: int, fade_in: float = 0.004, fade_out: float = 0.012) -> np.ndarray:
    n = x.shape[0]
    t = np.arange(n) / sr
    env = np.minimum(1.0, t / max(fade_in, 1e-6)) * np.minimum(1.0, (n / sr - t) / max(fade_out, 1e-6))
    return x * np.clip(env, 0.0, 1.0)


def _normalize(x: np.ndarray, peak: float) -> np.ndarray:
    m = float(np.max(np.abs(x))) if x.size else 0.0
    if m <= 0.0:
        raise SfxLibraryError("synthesized an empty/silent effect")
    return (x / m) * peak


def _synth_impact(sr: int, duration: float = 0.9) -> np.ndarray:
    n = int(sr * duration)
    t = np.arange(n) / sr
    freq = 38.0 + 55.0 * np.exp(-t * 4.0)  # pitch drop: the "thud" of a heavy hit
    body = np.sin(2.0 * np.pi * np.cumsum(freq) / sr) * np.exp(-t * 4.0)
    rng = np.random.default_rng(RNG_SEED)
    click = rng.standard_normal(n) * np.exp(-t * 220.0) * 0.6
    return _fade(_normalize(body + click, 0.85), sr)


def _synth_tick(sr: int, duration: float = 0.03) -> np.ndarray:
    n = int(sr * duration)
    t = np.arange(n) / sr
    rng = np.random.default_rng(RNG_SEED + 1)
    tone = np.sin(2.0 * np.pi * 1800.0 * t) * np.exp(-t * 160.0)
    noise = rng.standard_normal(n) * np.exp(-t * 400.0) * 0.3
    return _fade(_normalize(tone + noise, 0.6), sr)


def _synth_riser(sr: int, duration: float = 1.6) -> np.ndarray:
    n = int(sr * duration)
    t = np.arange(n) / sr
    u = t / duration
    freq = 180.0 * (1800.0 / 180.0) ** u  # exponential sweep 180 Hz -> 1.8 kHz
    tone = np.sin(2.0 * np.pi * np.cumsum(freq) / sr)
    rng = np.random.default_rng(RNG_SEED + 2)
    air = rng.standard_normal(n) * 0.15 * (u ** 2)
    return _fade(_normalize((tone * (u ** 2) * 0.6) + air, 0.6), sr)


def _synth_ding(sr: int, duration: float = 1.4) -> np.ndarray:
    n = int(sr * duration)
    t = np.arange(n) / sr
    bell = np.sin(2.0 * np.pi * 880.0 * t) * np.exp(-t * 3.0)
    partial = 0.5 * np.sin(2.0 * np.pi * 1760.0 * t) * np.exp(-t * 5.0)
    return _fade(_normalize(bell + partial, 0.6), sr)


def _synth_click(sr: int, duration: float = 0.04) -> np.ndarray:
    n = int(sr * duration)
    t = np.arange(n) / sr
    rng = np.random.default_rng(RNG_SEED + 3)
    body = np.sin(2.0 * np.pi * 2400.0 * t) * np.exp(-t * 220.0)
    snap = rng.standard_normal(n) * np.exp(-t * 350.0) * 0.45
    return _fade(_normalize(body + snap, 0.65), sr, fade_in=0.001, fade_out=0.008)


def _synth_terminal(sr: int, duration: float = 0.34) -> np.ndarray:
    n = int(sr * duration)
    out = np.zeros(n, dtype=np.float64)
    rng = np.random.default_rng(RNG_SEED + 4)
    # 4 crisp mechanical keystrokes spaced unevenly like real terminal typing.
    offsets = (0.005, 0.085, 0.16, 0.245)
    freqs = (2100.0, 2450.0, 1950.0, 2600.0)
    key_n = int(sr * 0.032)
    tk = np.arange(key_n) / sr
    for off, freq in zip(offsets, freqs):
        i0 = int(sr * off)
        i1 = min(n, i0 + key_n)
        ln = i1 - i0
        if ln <= 0:
            continue
        pulse = (
            np.sin(2.0 * np.pi * freq * tk[:ln]) * np.exp(-tk[:ln] * 190.0)
            + rng.standard_normal(ln) * np.exp(-tk[:ln] * 320.0) * 0.55
        )
        out[i0:i1] += pulse
    return _fade(_normalize(out, 0.65), sr, fade_in=0.002, fade_out=0.015)


def _synth_error(sr: int, duration: float = 0.36) -> np.ndarray:
    n = int(sr * duration)
    t = np.arange(n) / sr
    # Two-step descending dissonant buzz (warning / fail-closed alert).
    half = n // 2
    out = np.zeros(n, dtype=np.float64)
    t1 = t[:half]
    out[:half] = (
        np.sin(2.0 * np.pi * 240.0 * t1)
        + 0.45 * np.sin(2.0 * np.pi * 255.0 * t1)
        + 0.25 * np.sin(2.0 * np.pi * 480.0 * t1)
    ) * np.exp(-t1 * 8.0)
    t2 = t[half:] - t[half]
    out[half:] = (
        np.sin(2.0 * np.pi * 175.0 * t2)
        + 0.45 * np.sin(2.0 * np.pi * 188.0 * t2)
        + 0.25 * np.sin(2.0 * np.pi * 350.0 * t2)
    ) * np.exp(-t2 * 7.0)
    return _fade(_normalize(out, 0.72), sr, fade_in=0.004, fade_out=0.02)


def _synth_success(sr: int, duration: float = 0.95) -> np.ndarray:
    n = int(sr * duration)
    t = np.arange(n) / sr
    # Bright major triad chime (C5 -> E5 -> G5 arpeggiated entry).
    notes = ((0.0, 523.25), (0.06, 659.25), (0.12, 783.99))
    out = np.zeros(n, dtype=np.float64)
    for start, freq in notes:
        mask = t >= start
        dt = t[mask] - start
        env = np.minimum(1.0, dt / 0.008) * np.exp(-dt * 3.6)
        out[mask] += (np.sin(2.0 * np.pi * freq * dt) + 0.35 * np.sin(2.0 * np.pi * 2.0 * freq * dt)) * env
    return _fade(_normalize(out, 0.65), sr, fade_in=0.004, fade_out=0.04)


# name -> (synthesizer(sr) -> samples, description)
LIBRARY: dict[str, tuple[Callable[[int], np.ndarray], str]] = {
    "whoosh": (_synth_whoosh, "transition whoosh (same as the built-in transition sound)"),
    "pop": (_synth_ui_pop, "soft UI pop (same as the built-in pop sound)"),
    "impact": (_synth_impact, "low thud with a short transient for hard cuts and reveals"),
    "tick": (_synth_tick, "short high tick for counters, bullets and list steps"),
    "riser": (_synth_riser, "rising sweep that leads into a reveal (use before the slide ends)"),
    "ding": (_synth_ding, "bell chime for a finished point or a KPI reveal"),
    "click": (_synth_click, "crisp UI / button click accent"),
    "terminal": (_synth_terminal, "short mechanical terminal keystroke burst for code/CLI slides"),
    "error": (_synth_error, "two-tone fail-closed warning buzz for alert/error moments"),
    "success": (_synth_success, "bright major triad chord for passing gates or victory moments"),
}
LIBRARY_NAMES: frozenset[str] = frozenset(LIBRARY)


def library_src(name: str) -> str:
    """Public-relative path of a library effect. Refuses unknown names."""
    if not isinstance(name, str) or name not in LIBRARY:
        raise SfxLibraryError(f"unknown SFX name {name!r}; library: {sorted(LIBRARY_NAMES)}")
    return f"{LIBRARY_REL_PREFIX}/{name}.wav"


def ensure_library_sfx(name: str, public_dir: Path | None = None) -> str:
    """Ensure a single named SFX WAV exists under ``public/sfx/library/`` and return its relative path."""
    rel = library_src(name)
    target = (Path(public_dir) if public_dir is not None else (ROOT / "public")) / rel
    if not target.is_file():
        ensure_library()
    return rel


def ensure_library(sr: int = SR) -> dict[str, Any]:
    """(Re)generate every library effect and write the manifest. Deterministic: same bytes each run."""
    LIBRARY_DIR.mkdir(parents=True, exist_ok=True)
    items: list[dict[str, Any]] = []
    for name in sorted(LIBRARY):
        synth, description = LIBRARY[name]
        samples = synth(sr)
        path = LIBRARY_DIR / f"{name}.wav"
        _write_wav_mono(path, samples, sr)
        items.append({
            "name": name,
            "src": library_src(name),
            "description": description,
            "duration_sec": round(samples.shape[0] / float(sr), 4),
            "sha256": hashlib.sha256(path.read_bytes()).hexdigest(),
            "origin": "procedural (project-generated, no third-party audio)",
        })
    manifest = {"schema": MANIFEST_SCHEMA, "sample_rate": sr, "items": items}
    MANIFEST_PATH.write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return manifest


def build_lock(sr: int = SR) -> dict[str, Any]:
    """Build a whitelist + sha256 lock from a fresh ensure_library() run."""
    manifest = ensure_library(sr=sr)
    effects = {
        str(item["name"]): {
            "sha256": str(item["sha256"]),
            "duration_sec": item["duration_sec"],
            "src": str(item["src"]),
        }
        for item in manifest.get("items") or []
        if isinstance(item, dict) and item.get("name") in LIBRARY_NAMES
    }
    if set(effects) != set(LIBRARY_NAMES):
        raise SfxLockError(
            f"lock incomplete: got {sorted(effects)} expected {sorted(LIBRARY_NAMES)}"
        )
    return {
        "schema": LOCK_SCHEMA,
        "ready": False,
        "sample_rate": int(manifest.get("sample_rate") or sr),
        "whitelist": sorted(LIBRARY_NAMES),
        "effects": effects,
        "honesty": "Procedural SFX only — hash match = byte reproduction, not third-party license claim",
    }


def write_lock(path: Path | None = None, *, sr: int = SR) -> dict[str, Any]:
    """Write ``config/sfx_library.lock.json`` (or ``path``) from current synthesis."""
    lock = build_lock(sr=sr)
    out = Path(path) if path is not None else LOCK_PATH
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(lock, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return lock


def load_lock(path: Path | None = None) -> dict[str, Any]:
    lock_path = Path(path) if path is not None else LOCK_PATH
    if not lock_path.is_file():
        raise SfxLockError(f"SFX lock missing: {lock_path}")
    try:
        data = json.loads(lock_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise SfxLockError(f"unreadable SFX lock: {exc}") from exc
    if not isinstance(data, dict) or data.get("schema") != LOCK_SCHEMA:
        raise SfxLockError(f"SFX lock schema mismatch: {lock_path}")
    return data


def verify_library_lock(
    *,
    lock_path: Path | None = None,
    library_dir: Path | None = None,
    ensure_if_missing: bool = False,
) -> dict[str, Any]:
    """Fail-closed: whitelist names only + on-disk WAV sha256 must match the lock."""
    lib_dir = Path(library_dir) if library_dir is not None else LIBRARY_DIR
    if ensure_if_missing and not any(lib_dir.glob("*.wav")):
        ensure_library()
    lock = load_lock(lock_path)
    expected = lock.get("effects") or {}
    if not isinstance(expected, dict) or not expected:
        raise SfxLockError("SFX lock has no effects")
    whitelist = set(lock.get("whitelist") or []) or set(expected)
    if whitelist != set(LIBRARY_NAMES):
        raise SfxLockError(
            f"lock whitelist drifted from LIBRARY_NAMES: "
            f"lock={sorted(whitelist)} code={sorted(LIBRARY_NAMES)}"
        )

    hard: list[str] = []
    soft: list[str] = []
    verified = 0
    for name in sorted(LIBRARY_NAMES):
        meta = expected.get(name)
        if not isinstance(meta, dict) or not meta.get("sha256"):
            hard.append(f"missing lock entry for {name!r}")
            continue
        wav = lib_dir / f"{name}.wav"
        if not wav.is_file():
            hard.append(f"missing WAV for locked effect {name!r}")
            continue
        digest = hashlib.sha256(wav.read_bytes()).hexdigest()
        want = str(meta["sha256"])
        if digest != want:
            hard.append(f"sha256 mismatch for {name!r}: disk≠lock")
            continue
        verified += 1

    # Extra WAVs may be referenced via src= path cues; warn only (name-cue whitelist is hard).
    for wav in sorted(lib_dir.glob("*.wav")):
        stem = wav.stem
        if stem not in LIBRARY_NAMES:
            soft.append(f"non-whitelist SFX file present (src-path only): {wav.name}")

    ok = len(hard) == 0
    return {
        "ok": ok,
        "ready": False,
        "schema": LOCK_SCHEMA,
        "verified": verified,
        "hard": hard,
        "soft": soft,
        "whitelist": sorted(LIBRARY_NAMES),
        "honesty": "Hash match = byte reproduction of procedural SFX; not a license audit",
    }


def resolve_deck_sfx(deck: dict[str, Any], *, verify_lock: bool = True) -> dict[str, Any]:
    """Resolve every ``name`` cue into a ``src`` path (generates the library once if needed). Mutates ``deck``."""
    names_used: set[str] = set()
    for slide in deck.get("slides") or []:
        for cue in slide.get("sfx") or []:
            if isinstance(cue, dict) and cue.get("name") is not None:
                names_used.add(str(cue["name"]))
    if names_used:
        ensure_library()
        if verify_lock and LOCK_PATH.is_file():
            report = verify_library_lock(ensure_if_missing=False)
            if not report["ok"]:
                raise SfxLockError("; ".join(report["hard"][:5]) or "SFX lock failed")
    for slide in deck.get("slides") or []:
        for cue in slide.get("sfx") or []:
            if isinstance(cue, dict) and cue.get("name") is not None:
                if cue.get("src") is not None:
                    raise SfxLibraryError("sfx cue must have exactly one of src or name, not both")
                # Replace the name with the resolved path so the validated deck carries one source only.
                cue["src"] = library_src(cue.pop("name"))
    return deck


def main(argv: list[str] | None = None) -> int:
    import argparse

    parser = argparse.ArgumentParser(description="Named SFX library — ensure / lock / verify")
    sub = parser.add_subparsers(dest="cmd", required=True)
    sub.add_parser("ensure", help="Regenerate public/sfx/library WAVs + manifest")
    p_lock = sub.add_parser("lock", help="Write config/sfx_library.lock.json from synthesis")
    p_lock.add_argument("--out", type=Path, default=None)
    p_verify = sub.add_parser("verify", help="Verify whitelist + sha256 lock vs disk")
    p_verify.add_argument("--lock", type=Path, default=None)
    p_verify.add_argument("--json", action="store_true")
    args = parser.parse_args(argv)

    if args.cmd == "ensure":
        man = ensure_library()
        print(f"sfx ensure items={len(man.get('items') or [])} → {MANIFEST_PATH}")
        return 0
    if args.cmd == "lock":
        lock = write_lock(args.out)
        print(f"sfx lock wrote {args.out or LOCK_PATH} effects={len(lock['effects'])}")
        return 0
    if args.cmd == "verify":
        try:
            report = verify_library_lock(lock_path=args.lock, ensure_if_missing=True)
        except SfxLockError as exc:
            print(f"FAIL: {exc}", file=sys.stderr)
            return 1
        if args.json:
            print(json.dumps(report, ensure_ascii=False, indent=2))
        else:
            print(
                f"sfx_lock ok={report['ok']} verified={report['verified']} "
                f"hard={len(report['hard'])}"
            )
            for h in report["hard"]:
                print(f"  HARD {h}")
        return 0 if report["ok"] else 1
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
