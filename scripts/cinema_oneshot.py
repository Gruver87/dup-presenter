"""Cinema Oneshot — continuous mini-blockbuster pipeline (product feature).

Story topic → start/mid/end keyframes → FLF / long_take / Runway chain I2V →
1080p master → single-slide cinema_clip deck → optional --hq render.

Industry pattern (Pikaframes / Kling-Luma-Veo FLF): lock end state as pixels, not
prompt hope. Luma mid-keyframes when supports_mid_keyframes. long_take = one
continuous FLF clip (no 5/10 stitch). Runway gen4_turbo has no last-frame;
continuity_mode=chain_first_frame is labeled honestly. Optional --keep-native-audio
+ LUFS. Hero destruction refuses Runway-only chain.

Usage:
  python scripts/cinema_oneshot.py --topic "mountain lake cabin meteor wave destroys house" \\
      --slug meteor-oneshot --duration 20 --tier previs --budget 200
  python scripts/cinema_oneshot.py --topic "..." --slug meteor-oneshot --mode long_take \\
      --provider luma --budget 400 --keep-native-audio
  python scripts/cinema_oneshot.py --topic "..." --slug meteor-oneshot --tier hero \\
      --budget 500 --approve-all --render --hq
"""
from __future__ import annotations

import argparse
import json
import re
import subprocess
import sys
import time
from dataclasses import asdict, dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))

from audio_fx import find_ffmpeg  # noqa: E402
from cinema_api import budget_status, configured_provider as runway_configured  # noqa: E402
from cinema_router import (  # noqa: E402
    CLOUD_ADAPTER_SPECS,
    CinemaRouterError,
    route_generate,
    router_status,
)  # CLOUD_ADAPTER_SPECS used for long_take max_take_sec
from secret_guard import install_egress_guard  # noqa: E402
from vendor_schema import is_verified_live  # noqa: E402

install_egress_guard()

PUBLIC_CINEMA = ROOT / "public" / "cinema"
DECKS_DIR = ROOT / "decks"
OUT_DIR = ROOT / "out"
WORK_DIR = ROOT / "work" / "cinema_oneshot"

FLF_PROVIDERS = ("fal", "kling", "luma", "veo")
SLUG_RE = re.compile(r"^[a-z0-9][a-z0-9_-]{1,62}$")
ALLOWED_DURATIONS = frozenset({5, 10})
ALLOWED_MODES = frozenset({"stitched", "long_take"})
DEFAULT_TOTAL_SEC = 20
MIN_TOTAL_SEC = 10
MAX_TOTAL_SEC = 40
MAX_LONG_TAKE_SEC = 30
# Stem match (inflections): destroyed/crushing/exploded/уничтожен must still trip hero guard.
DESTRUCTION_RE = re.compile(
    r"(destroy\w*|destruction|crush\w*|tsunami|meteor\w*|explo\w*|collaps\w*|wave\s+hits?|"
    r"снест\w*|разруш\w*|уничтож\w*|взрыв\w*|цунами|метеор\w*|обвал\w*)",
    re.I,
)
# Oneshot beat planner is a fixed alpine-cabin disaster template; topic is appended for continuity only.
ONESHOT_STORY_TEMPLATE = "disaster_cabin_meteor_tsunami"
ONESHOT_STORY_HONESTY = (
    "story beats use fixed alpine-cabin/meteor/tsunami template; "
    "topic is appended to prompts, not a free-form planner"
)

class CinemaOneshotError(RuntimeError):
    """Fail-closed oneshot orchestration error."""


@dataclass(frozen=True)
class OneshotBeat:
    """One continuous beat with locked start/end states (optional mid keyframe)."""

    id: str
    duration_sec: int
    start_prompt: str
    end_prompt: str
    motion_prompt: str
    mid_prompt: str | None = None


GenerateFn = Callable[..., dict[str, Any]]


def _utc_now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def validate_slug(slug: str) -> str:
    clean = str(slug or "").strip().lower()
    if not SLUG_RE.match(clean):
        raise CinemaOneshotError(
            f"slug must match {SLUG_RE.pattern}, got {slug!r}"
        )
    return clean


def _provider_has_key(name: str) -> bool:
    import os

    if name == "runway":
        return bool(runway_configured())
    spec = CLOUD_ADAPTER_SPECS.get(name)
    if not spec:
        return False
    return bool(os.environ.get(str(spec["env_var"]), "").strip())


def pick_auto_provider(*, prefer_flf: bool = True) -> tuple[str, str]:
    """Return (provider, continuity_mode). Prefer FLF cloud when keyed."""
    if prefer_flf:
        for cand in FLF_PROVIDERS:
            if _provider_has_key(cand):
                return cand, "flf"
    if _provider_has_key("runway"):
        return "runway", "chain_first_frame"
    for cand in FLF_PROVIDERS:
        if _provider_has_key(cand):
            return cand, "flf"
    raise CinemaOneshotError(
        "No oneshot video provider ready: set FAL_KEY / KLING_API_KEY / LUMA_API_KEY / "
        "VEO_API_KEY (FLF recommended) or RUNWAYML_API_SECRET (chain_first_frame)"
    )


def resolve_continuity_mode(provider: str) -> str:
    prov = str(provider or "").strip().lower()
    if prov in FLF_PROVIDERS:
        return "flf"
    if prov == "runway":
        return "chain_first_frame"
    raise CinemaOneshotError(
        f"Unsupported oneshot provider {provider!r}; "
        f"use auto|runway|{'|'.join(FLF_PROVIDERS)}"
    )


def topic_implies_destruction(topic: str) -> bool:
    """Heuristic: hero destruction/continuity claims need FLF, not Runway chain."""
    return bool(DESTRUCTION_RE.search(str(topic or "")))


def assert_provider_ok_for_job(
    *,
    topic: str,
    provider: str,
    continuity_mode: str,
    tier: str,
    mode: str,
) -> None:
    """Fail-closed: hero destruction / long_take cannot claim fidelity on Runway-only chain."""
    cont = continuity_mode.strip().lower()
    use_tier = tier.strip().lower()
    use_mode = mode.strip().lower()
    if use_mode == "long_take" and cont != "flf":
        raise CinemaOneshotError(
            "long_take mode requires an FLF provider (fal/kling/luma/veo); "
            "Runway chain_first_frame is refused"
        )
    if use_tier == "hero" and topic_implies_destruction(topic) and cont != "flf":
        raise CinemaOneshotError(
            "hero tier with destruction/continuity topic refuses Runway-only chain_first_frame; "
            "set FAL_KEY / KLING_API_KEY / LUMA_API_KEY / VEO_API_KEY (FLF) or use --tier previs"
        )
    if provider == "runway" and use_tier == "hero" and topic_implies_destruction(topic):
        raise CinemaOneshotError(
            "provider=runway cannot deliver FLF destruction for hero; use fal|kling|luma|veo"
        )


def _disaster_loc(clean: str) -> str:
    return (
        "Photoreal live-action wide shot of alpine turquoise lake, pine shore, "
        "one wooden cabin on the right foreground, snow mountains, natural daylight, "
        f"IMAX look, no people, no text, no logos. Topic: {clean}"
    )


def _provider_max_take_sec(provider: str) -> int | None:
    """Return provider single-clip max seconds when known; None for runway/auto/unknown."""
    prov = str(provider or "").strip().lower()
    if prov in CLOUD_ADAPTER_SPECS:
        return int(CLOUD_ADAPTER_SPECS[prov].get("max_take_sec") or 10)
    return None


def plan_beats(
    topic: str,
    total_sec: int = DEFAULT_TOTAL_SEC,
    *,
    mode: str = "stitched",
    provider: str = "auto",
) -> list[OneshotBeat]:
    """Deterministic beat plan. ``long_take`` = one continuous FLF clip; else 5/10s stitch.

    Story prompts are the fixed ``ONESHOT_STORY_TEMPLATE`` (cabin/meteor/tsunami); ``topic`` is
    appended into location text only — not a free-form screenplay planner.
    """
    clean = " ".join(str(topic or "").split()).strip()
    if len(clean) < 8:
        raise CinemaOneshotError("topic must be at least 8 characters")
    use_mode = str(mode or "stitched").strip().lower()
    if use_mode not in ALLOWED_MODES:
        raise CinemaOneshotError(f"mode must be stitched|long_take, got {mode!r}")
    total = int(total_sec)
    if total < MIN_TOTAL_SEC or total > MAX_TOTAL_SEC:
        raise CinemaOneshotError(
            f"duration must be {MIN_TOTAL_SEC}..{MAX_TOTAL_SEC} seconds, got {total}"
        )
    if total % 5 != 0:
        raise CinemaOneshotError(f"duration must be a multiple of 5 seconds, got {total}")

    loc = _disaster_loc(clean)
    prov = str(provider or "auto").strip().lower()
    max_take = _provider_max_take_sec(prov)

    if use_mode == "long_take":
        if total > MAX_LONG_TAKE_SEC:
            raise CinemaOneshotError(f"long_take max is {MAX_LONG_TAKE_SEC}s, got {total}")
        if max_take is not None and total > max_take:
            raise CinemaOneshotError(
                f"long_take {total}s exceeds provider {prov!r} max_take_sec={max_take}"
            )
        return [
            OneshotBeat(
                id="b1",
                duration_sec=total,
                start_prompt=f"{loc}. Calm establish; cabin intact.",
                mid_prompt=(
                    f"{loc}. SAME framing. Meteor has impacted the lake; tall plume; cabin still standing."
                ),
                end_prompt=(
                    f"{loc}. SAME framing. Tsunami has crushed the cabin; only timber debris remains."
                ),
                motion_prompt=(
                    "One continuous take, no cuts. Meteor impacts lake, wave rises, cabin destroyed. "
                    "Photoreal disaster, no text, no logos"
                ),
            )
        ]

    # Chunk size must respect provider max_take (Veo=8 → only 5s stitches; never plan 10s then spend).
    chunk_cap = 10 if max_take is None else min(10, int(max_take))
    if chunk_cap < 5:
        raise CinemaOneshotError(
            f"provider {prov!r} max_take_sec={max_take} cannot stitch 5s beats"
        )
    allowed_chunks = [d for d in sorted(ALLOWED_DURATIONS) if d <= chunk_cap]
    if not allowed_chunks:
        raise CinemaOneshotError(
            f"provider {prov!r} max_take_sec={max_take} has no legal stitch duration in {sorted(ALLOWED_DURATIONS)}"
        )
    # Prefer largest legal chunk; remainder as smaller. Force at least 2 beats for continuity.
    big = max(allowed_chunks)
    durations = [big] * (total // big)
    rem = total % big
    if rem:
        if rem not in allowed_chunks:
            raise CinemaOneshotError(
                f"cannot partition {total}s into chunks {allowed_chunks} for provider {prov!r} "
                f"(max_take_sec={max_take})"
            )
        durations.append(rem)
    if len(durations) == 1:
        # Split a single legal chunk into two 5s when possible.
        if big >= 10 and 5 in allowed_chunks:
            durations = [5, 5]
        else:
            raise CinemaOneshotError(
                f"need >=2 stitched beats for continuity; {total}s / max_chunk={big} yields one beat"
            )
    while len(durations) > 4:
        if durations[0] == 5 and durations[1] == 5 and 10 in allowed_chunks:
            durations = [10, *durations[2:]]
        else:
            raise CinemaOneshotError(
                f"cannot fit {total}s into 2..4 beats of {allowed_chunks} for provider {prov!r}"
            )
    if not (2 <= len(durations) <= 4):
        raise CinemaOneshotError(f"need 2..4 beats, got {durations}")
    if sum(durations) != total:
        raise CinemaOneshotError(f"beat sum {sum(durations)} != total {total}")
    if max_take is not None and any(d > max_take for d in durations):
        raise CinemaOneshotError(
            f"stitched beat duration exceeds provider {prov!r} max_take_sec={max_take}: {durations}"
        )

    # (start, mid|None, end, motion)
    specs: list[tuple[str, str | None, str, str]] = [
        (
            f"{loc}. Calm establish of the lake and the single wooden cabin.",
            f"{loc}. SAME framing. Meteor mid-fall toward the lake; cabin intact.",
            f"{loc}. SAME framing. A fiery meteor has just slammed into the lake near the cabin; "
            f"huge white water explosion plume. Cabin still standing.",
            "Continuous single take. Slow push-in. Meteor streaks from sky and impacts the lake "
            "with a violent splash. Same cabin and mountains. Photoreal, no cuts, no text",
        ),
        (
            f"{loc}. SAME framing after meteor impact; tall splash plume over the lake.",
            f"{loc}. SAME framing. Wall of water mid-surge toward the cabin; cabin still intact.",
            f"{loc}. SAME framing. Gigantic tsunami wave CRUSHES the single right-shore cabin: "
            f"roof ripped off, walls explode into timber debris, house collapsing underwater. "
            f"No second cabin.",
            "Continuous single take. Wave rises from the impact and completely destroys the cabin; "
            "debris washes away; cabin gone by the end. Photoreal disaster, no cuts, no text",
        ),
    ]
    if len(durations) >= 3:
        specs.insert(
            1,
            (
                f"{loc}. SAME framing. Meteor water plume expanding toward shore.",
                None,
                f"{loc}. SAME framing. Solid wall of water surging toward the cabin, about to hit. "
                f"Cabin still intact.",
                "Continuous single take. Shockwave and wall of water race toward the cabin. "
                "Photoreal, no cuts, no text",
            ),
        )
    if len(durations) >= 4:
        specs.append(
            (
                f"{loc}. Aftermath: cabin wreckage in flood water.",
                None,
                f"{loc}. Flood settles; only timber debris remains where the cabin was.",
                "Continuous single take. Water drains; wreckage floats; cabin gone. Photoreal, no cuts",
            )
        )

    beats: list[OneshotBeat] = []
    for i, dur in enumerate(durations):
        start_p, mid_p, end_p, motion_p = specs[min(i, len(specs) - 1)]
        if dur not in ALLOWED_DURATIONS:
            raise CinemaOneshotError(f"beat duration {dur} invalid")
        beats.append(
            OneshotBeat(
                id=f"b{i + 1}",
                duration_sec=dur,
                start_prompt=start_p,
                mid_prompt=mid_p,
                end_prompt=end_p,
                motion_prompt=motion_p,
            )
        )
    return beats


def estimate_oneshot_credits(
    beats: list[OneshotBeat],
    *,
    provider: str,
    tier: str,
    image_credits_each: int = 5,
) -> int:
    """Conservative credit estimate (images + video)."""
    from cinema_router import PROVIDER_CREDITS_PER_SEC

    prov = provider.strip().lower()
    use_tier = tier.strip().lower()
    if prov not in PROVIDER_CREDITS_PER_SEC and prov != "runway":
        raise CinemaOneshotError(f"cannot estimate credits for provider {provider!r}")
    table = PROVIDER_CREDITS_PER_SEC.get(prov) or PROVIDER_CREDITS_PER_SEC["runway"]
    per_sec = int(table.get(use_tier) or table.get("previs") or 5)
    video = sum(per_sec * b.duration_sec for b in beats)
    # start + end always; mid when beat.mid_prompt is set
    n_imgs = sum(3 if b.mid_prompt else 2 for b in beats)
    images = image_credits_each * n_imgs
    return video + images


def enforce_budget_limit(budget: int | None, estimated: int) -> int:
    """Fail-closed credit gate: --budget is mandatory and must cover the estimate."""
    if budget is None:
        raise CinemaOneshotError(
            "--budget is required (credit limit for this run); refuse silent unlimited spend"
        )
    try:
        lim = int(budget)
    except (TypeError, ValueError) as exc:
        raise CinemaOneshotError(f"--budget must be an integer credit limit, got {budget!r}") from exc
    if lim < 1:
        raise CinemaOneshotError(f"--budget must be >= 1, got {lim}")
    if lim < int(estimated):
        raise CinemaOneshotError(
            f"budget {lim} credits is below estimated generation cost {estimated} "
            "(fail-closed; raise --budget, shorten --duration, or use --tier previs)"
        )
    daily = budget_status()
    remaining = daily.get("remaining_credits")
    if remaining is not None and int(remaining) < int(estimated):
        raise CinemaOneshotError(
            f"estimated {estimated} credits needed but only {remaining} remain today "
            f"(cap={daily.get('cap_credits')})"
        )
    return lim


def _ffmpeg() -> str:
    try:
        return str(find_ffmpeg())
    except Exception as exc:  # noqa: BLE001 — surface as oneshot error
        raise CinemaOneshotError(f"ffmpeg required for oneshot assemble: {exc}") from exc


def extract_last_frame(video: Path, out_jpg: Path) -> Path:
    """Grab near-final frame for chain continuity."""
    if not video.is_file():
        raise CinemaOneshotError(f"video not found: {video}")
    out_jpg.parent.mkdir(parents=True, exist_ok=True)
    cmd = [
        _ffmpeg(),
        "-y",
        "-sseof",
        "-0.08",
        "-i",
        str(video),
        "-frames:v",
        "1",
        "-q:v",
        "2",
        str(out_jpg),
    ]
    r = subprocess.run(cmd, capture_output=True, text=True)
    if r.returncode != 0 or not out_jpg.is_file() or out_jpg.stat().st_size < 500:
        raise CinemaOneshotError(f"failed to extract last frame from {video.name}: {r.stderr[-300:]}")
    return out_jpg


def probe_has_audio(mp4: Path) -> bool:
    """True when ffprobe finds at least one audio stream."""
    from audio_fx import find_ffprobe

    if not mp4.is_file():
        return False
    r = subprocess.run(
        [
            str(find_ffprobe()),
            "-v",
            "error",
            "-select_streams",
            "a",
            "-show_entries",
            "stream=index",
            "-of",
            "csv=p=0",
            str(mp4),
        ],
        capture_output=True,
        text=True,
    )
    return r.returncode == 0 and bool(r.stdout.strip())


def assemble_master(
    clips: list[Path],
    out_mp4: Path,
    *,
    keep_native_audio: bool = False,
) -> Path:
    """Concat clips and force 1920x1080 @ 30fps broadcast H.264 (optional native audio + LUFS)."""
    if not clips:
        raise CinemaOneshotError("assemble_master requires at least one clip")
    for c in clips:
        if not c.is_file():
            raise CinemaOneshotError(f"missing clip: {c}")
    out_mp4.parent.mkdir(parents=True, exist_ok=True)
    # Keep concat list under work/, not public/cinema (avoid littering publish tree).
    work = WORK_DIR / "_assemble" / out_mp4.stem
    work.mkdir(parents=True, exist_ok=True)
    lst = work / "concat.txt"
    lst.write_text(
        "\n".join(f"file '{c.resolve().as_posix()}'" for c in clips) + "\n",
        encoding="utf-8",
    )
    want_audio = bool(keep_native_audio) and all(probe_has_audio(c) for c in clips)
    from broadcast_encode import broadcast_video_args  # noqa: E402 — hot path only

    v_args = broadcast_video_args(
        crf=14,
        maxrate="14M",
        bufsize="28M",
        preset="slow",
        sharpen_cas=None,
        target_width=1920,
        target_height=1080,
        h264_level="4.1",
    )
    # Replace scale-only vf from broadcast args with cover+setsar so aspect stays 1:1.
    vf = "scale=1920:1080:flags=lanczos:force_original_aspect_ratio=decrease,pad=1920:1080:(ow-iw)/2:(oh-ih)/2,setsar=1,fps=30,format=yuv420p"
    patched: list[str] = []
    i = 0
    while i < len(v_args):
        if v_args[i] == "-vf" and i + 1 < len(v_args):
            patched.extend(["-vf", vf])
            i += 2
            continue
        patched.append(v_args[i])
        i += 1
    if "-vf" not in patched:
        patched.extend(["-vf", vf])
    cmd = [
        _ffmpeg(),
        "-y",
        "-f",
        "concat",
        "-safe",
        "0",
        "-i",
        str(lst),
        *patched,
        "-movflags",
        "+faststart",
    ]
    if want_audio:
        cmd.extend(["-c:a", "aac", "-b:a", "320k", "-ar", "48000", "-ac", "2"])
    else:
        cmd.append("-an")
    cmd.append(str(out_mp4))
    r = subprocess.run(cmd, capture_output=True, text=True)
    if r.returncode != 0 or not out_mp4.is_file() or out_mp4.stat().st_size < 10_000:
        raise CinemaOneshotError(f"assemble_master failed: {r.stderr[-500:]}")
    lst.unlink(missing_ok=True)
    if want_audio:
        from audio_fx import normalize_mp4_loudness

        try:
            # In-place EBU R128 loudnorm (fail-closed).
            normalize_mp4_loudness(out_mp4)
        except Exception as exc:  # noqa: BLE001 — surface as oneshot fail-closed
            raise CinemaOneshotError(f"native-audio loudnorm failed: {exc}") from exc
        if not out_mp4.is_file() or out_mp4.stat().st_size < 10_000:
            raise CinemaOneshotError("loudnorm produced no master mp4")
    return out_mp4


def write_oneshot_deck(
    slug: str,
    master_rel: str,
    *,
    topic: str,
    voice_text: str | None = None,
    duration_sec: float,
    lang: str = "ru",
    keep_native_audio: bool = False,
) -> Path:
    """Write a one-slide cinema_clip deck pointing at the master MP4."""
    clean = validate_slug(slug)
    if not master_rel.replace("\\", "/").startswith("cinema/"):
        raise CinemaOneshotError(f"master_rel must be under cinema/, got {master_rel!r}")
    master_path = ROOT / "public" / master_rel.replace("\\", "/")
    if not master_path.is_file():
        raise CinemaOneshotError(f"master mp4 missing: {master_path}")
    dur = max(5.0, min(120.0, float(duration_sec)))
    vo = (voice_text or "").strip()
    if not vo:
        vo = (
            f"{topic.strip()}. Один непрерывный кадр."
            if lang.startswith("ru")
            else f"{topic.strip()}. One continuous shot."
        )
    deck = {
        "slug": clean,
        "lang": "ru" if lang.startswith("ru") else "en",
        "brand": "DUP LABS",
        "theme": "cosmic_radar",
        "aspect": "16:9",
        "fps": 30,
        "width": 1920,
        "height": 1080,
        "burn_captions": False,
        "transition_style": "fade",
        "transition_frames": 0,
        "sfx_enabled": True,
        "sfx_volume": 0.4,
        "director_preset": "cinema_cosmos",
        "render": {"quality": "high"},
        "music": {
            "enabled": True,
            "file": "atlasaudio-epic-emotional-640150.mp3",
            "volume": 0.16,
            "duck_db": -9.0,
            "drop_sec": max(3.0, dur * 0.45),
        },
        "background": {"enabled": False, "provider": "pixabay"},
        "voice": {
            "engine": "silero_v5_ru" if lang.startswith("ru") else "kokoro",
            "lang": "ru" if lang.startswith("ru") else "en",
            "speaker": "aidar" if lang.startswith("ru") else "am_michael",
            "fallback_speaker": "eugene" if lang.startswith("ru") else "af_bella",
            "rate": "96%",
            "ambient_volume": 0.03,
            "mode": "single",
        },
        "credits_lines": [
            "Cinema Oneshot · continuous mini-blockbuster (product pipeline)",
            f"Story template: {ONESHOT_STORY_TEMPLATE}",
            f"Topic: {topic.strip()[:200]}",
        ],
        "slides": [
            {
                "id": "shot1",
                "type": "cinema_clip",
                "title": "Oneshot",
                "voice_text": vo[:500],
                "min_duration_sec": round(dur, 2),
                "cinema": {
                    "letterbox": True,
                    "grade": "cinema_warm",
                    "zoom": 1.0,
                    "loop": False,
                    "src": master_rel.replace("\\", "/"),
                    "playback_rate": 1.0,
                    "audio_volume": 0.35 if keep_native_audio else 0.0,
                },
                "sfx": [
                    {"name": "whoosh", "at_sec": 0.35, "volume": 0.22},
                    {"name": "impact", "at_sec": min(dur * 0.45, dur - 1.0), "volume": 0.55},
                    {"name": "impact", "at_sec": min(dur * 0.72, dur - 0.5), "volume": 0.5},
                ],
            }
        ],
    }
    from build_deck import DeckValidationError, validate_deck  # noqa: E402 — local to avoid cycle at import

    try:
        validate_deck(deck, check_assets=False)
    except DeckValidationError as exc:
        raise CinemaOneshotError(f"oneshot deck failed validation: {exc}") from exc
    DECKS_DIR.mkdir(parents=True, exist_ok=True)
    path = DECKS_DIR / f"{clean}.json"
    path.write_text(json.dumps(deck, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    return path


def generate_keyframe_pair(
    beat: OneshotBeat,
    *,
    work_dir: Path,
    image_provider: str = "runway",
    route_fn: GenerateFn | None = None,
    start_image: Path | None = None,
    with_mid: bool = False,
) -> tuple[Path, Path, Path | None, list[dict[str, Any]]]:
    """T2I start (unless provided) + optional mid + constrained T2I end."""
    gen = route_fn or route_generate
    work_dir.mkdir(parents=True, exist_ok=True)
    start_path = work_dir / f"{beat.id}_start.png"
    mid_path: Path | None = work_dir / f"{beat.id}_mid.png" if with_mid else None
    end_path = work_dir / f"{beat.id}_end.png"
    receipts: list[dict[str, Any]] = []

    if start_image is not None:
        if not start_image.is_file():
            raise CinemaOneshotError(f"start_image missing: {start_image}")
        start_path = start_image
        receipts.append({"beat": beat.id, "kind": "start_keyframe", "path": str(start_path), "reused": True})
    else:
        start_res = gen(
            image_provider,
            "image",
            prompt=beat.start_prompt,
            out_path=start_path,
            ratio="1280:720",
            tier="previs",
        )
        receipts.append(
            {
                "beat": beat.id,
                "kind": "start_keyframe",
                **{k: start_res.get(k) for k in ("ok", "provider", "path", "credits", "task_id")},
            }
        )
        if not start_path.is_file():
            raise CinemaOneshotError(f"start keyframe missing after generate: {start_path}")

    if with_mid and mid_path is not None:
        mid_prompt = (
            (beat.mid_prompt or beat.start_prompt).strip()
            + f". CRITICAL continuity: same camera/lens/lighting as start for beat {beat.id}. "
            "Mid-action only. Photoreal, no text, no logos."
        )
        mid_res = gen(
            image_provider,
            "image",
            prompt=mid_prompt,
            out_path=mid_path,
            ratio="1280:720",
            tier="previs",
        )
        receipts.append(
            {
                "beat": beat.id,
                "kind": "mid_keyframe",
                **{k: mid_res.get(k) for k in ("ok", "provider", "path", "credits", "task_id")},
            }
        )
        if not mid_path.is_file():
            raise CinemaOneshotError(f"mid keyframe missing after generate: {mid_path}")

    end_prompt = (
        f"{beat.end_prompt}. CRITICAL continuity: same camera framing, lens, lighting direction, "
        f"color grade, and location as the start frame for beat {beat.id}. "
        f"ONLY change the end-state action described. Photoreal, no text, no logos."
    )
    end_res = gen(
        image_provider,
        "image",
        prompt=end_prompt,
        out_path=end_path,
        ratio="1280:720",
        tier="previs",
    )
    receipts.append(
        {
            "beat": beat.id,
            "kind": "end_keyframe",
            **{k: end_res.get(k) for k in ("ok", "provider", "path", "credits", "task_id")},
        }
    )
    if not end_path.is_file():
        raise CinemaOneshotError(f"end keyframe missing after generate: {end_path}")
    return start_path, end_path, mid_path, receipts


def _schema_allows_flf(provider: str) -> bool:
    spec = CLOUD_ADAPTER_SPECS.get(str(provider or "").strip().lower()) or {}
    feat = str(spec.get("flf_evidence_feature") or "")
    return (not feat) or is_verified_live(feat)


def _schema_allows_mid(provider: str) -> bool:
    spec = CLOUD_ADAPTER_SPECS.get(str(provider or "").strip().lower()) or {}
    feat = str(spec.get("mid_evidence_feature") or "")
    return (not feat) or is_verified_live(feat)


def generate_beat_clip(
    beat: OneshotBeat,
    *,
    start_image: Path,
    end_image: Path | None,
    out_mp4: Path,
    provider: str,
    continuity_mode: str,
    tier: str = "previs",
    route_fn: GenerateFn | None = None,
    mid_image: Path | None = None,
) -> dict[str, Any]:
    """I2V for one beat. FLF/long_take pass end (+ optional mid); chain refuses end to runway.

    When vendor FLF/mid schema is unverified, soft-degrades to start-only (or start+end without mid)
    and labels the receipt — never silent FLF claim.
    """
    gen = route_fn or route_generate
    mode = continuity_mode.strip().lower()
    schema_notes: list[str] = []
    use_end = end_image
    use_mid = mid_image
    if mode in ("flf", "long_take"):
        # Caller must supply end_image; soft-omit only when schema is unverified.
        if use_end is None or not use_end.is_file():
            raise CinemaOneshotError(f"{mode} requires end_image for beat {beat.id}")
        if not _schema_allows_flf(provider):
            schema_notes.append(f"flf_omitted_unverified_schema:{provider}")
            use_end = None
        if use_mid is not None and not _schema_allows_mid(provider):
            schema_notes.append(f"mid_omitted_unverified_schema:{provider}")
            use_mid = None
        if mode == "long_take" and use_end is None:
            raise CinemaOneshotError(
                f"long_take on {provider!r} needs verified FLF schema "
                f"(docs/evidence/vendor_schema); refuse start-only long_take claim"
            )
    mid_paths = [use_mid] if use_mid is not None and use_mid.is_file() else None
    ratio = "1920:1080" if tier == "hero" else "1280:720"
    if mode in ("flf", "long_take") and use_end is not None:
        res = gen(
            provider,
            "video",
            prompt=beat.motion_prompt,
            out_path=out_mp4,
            image_path=start_image,
            end_image_path=use_end,
            mid_image_paths=mid_paths,
            duration=beat.duration_sec,
            ratio=ratio,
            tier=tier,
        )
        res = {
            **res,
            "continuity_mode": mode,
            "first_last_frame": True,
            "mid_keyframes": bool(mid_paths),
            "long_take": mode == "long_take",
            "schema_notes": schema_notes,
        }
    elif mode == "flf" and use_end is None:
        # Soft-degraded: FLF requested but vendor schema unverified.
        schema_notes.append("continuity_soft_degraded_to_chain_first_frame")
        res = gen(
            provider,
            "video",
            prompt=beat.motion_prompt,
            out_path=out_mp4,
            image_path=start_image,
            end_image_path=None,
            duration=beat.duration_sec,
            ratio=ratio,
            tier=tier,
        )
        res = {
            **res,
            "continuity_mode": "chain_first_frame",
            "requested_continuity_mode": "flf",
            "first_last_frame": False,
            "schema_notes": schema_notes,
        }
    elif mode == "chain_first_frame":
        res = gen(
            provider,
            "video",
            prompt=beat.motion_prompt,
            out_path=out_mp4,
            image_path=start_image,
            end_image_path=None,
            duration=beat.duration_sec,
            ratio="1280:720" if provider == "runway" else ratio,
            tier=tier if provider != "runway" else "previs",
        )
        res = {
            **res,
            "continuity_mode": "chain_first_frame",
            "first_last_frame": False,
            "schema_notes": schema_notes,
        }
    else:
        raise CinemaOneshotError(f"unknown continuity_mode {continuity_mode!r}")
    if not out_mp4.is_file():
        raise CinemaOneshotError(f"beat clip missing after generate: {out_mp4}")
    return res


def probe_master_duration_sec(mp4: Path) -> float:
    from audio_fx import find_ffprobe

    ffprobe = find_ffprobe()
    r = subprocess.run(
        [
            str(ffprobe),
            "-v",
            "error",
            "-show_entries",
            "format=duration",
            "-of",
            "default=noprint_wrappers=1:nokey=1",
            str(mp4),
        ],
        capture_output=True,
        text=True,
    )
    if r.returncode != 0:
        raise CinemaOneshotError(f"ffprobe failed: {r.stderr[:200]}")
    try:
        return float(r.stdout.strip())
    except ValueError as exc:
        raise CinemaOneshotError(f"unreadable duration: {r.stdout!r}") from exc


def run_oneshot(
    topic: str,
    *,
    slug: str,
    duration_sec: int = DEFAULT_TOTAL_SEC,
    provider: str = "auto",
    tier: str = "previs",
    mode: str = "stitched",
    keep_native_audio: bool = False,
    approve_all: bool = False,
    offline_only: bool = False,
    render: bool = False,
    hq: bool = False,
    lang: str = "ru",
    voice_text: str | None = None,
    budget: int | None = None,
    route_fn: GenerateFn | None = None,
    skip_generate: bool = False,
    plan_source: str = "llm",
    plan_script: list[dict[str, Any]] | str | None = None,
    ref_pack: str | None = None,
    claim_identity_lock: bool = False,
    estimate_only: bool = False,
) -> dict[str, Any]:
    """Full oneshot job. skip_generate is test-only (assemble/deck from existing clips).

    ``budget`` is mandatory (CLI ``--budget`` / API ``budget``). Under-budget or missing
    provider keys fail closed — never silent synthetic media.

    ``plan_source``: ``llm`` (default free-form) | ``script`` | ``template`` (opt-in disaster).
    ``ref_pack``: optional id under ``assets/oneshot_refs/`` (identity stills; honesty-labeled).
    ``claim_identity_lock``: refuse unless ``multi_ref_identity_lock`` verified_live.
    ``estimate_only``: plan + credit estimate + budget gate, then return without cloud spend.
    """
    if offline_only:
        raise CinemaOneshotError("--offline-only forbids Cinema Oneshot cloud generation")
    # Budget gate first: refuse missing --budget before provider/key discovery.
    if budget is None:
        raise CinemaOneshotError(
            "--budget is required (credit limit for this run); refuse silent unlimited spend"
        )
    # hq implies render (CLI already OR'd; REST/MCP must not diverge).
    if hq:
        render = True
    clean_slug = validate_slug(slug)
    use_tier = str(tier or "previs").strip().lower()
    if use_tier not in {"previs", "hero"}:
        raise CinemaOneshotError(f"tier must be previs|hero, got {tier!r}")
    if use_tier == "hero" and not approve_all:
        raise CinemaOneshotError("hero tier requires --approve-all (explicit 1080p spend gate)")
    use_mode = str(mode or "stitched").strip().lower()
    if use_mode not in ALLOWED_MODES:
        raise CinemaOneshotError(f"mode must be stitched|long_take, got {mode!r}")

    prov_in = str(provider or "auto").strip().lower()
    if prov_in == "auto":
        prov, continuity = pick_auto_provider(prefer_flf=True)
    else:
        prov = prov_in
        continuity = resolve_continuity_mode(prov)
        if not _provider_has_key(prov) and route_fn is None:
            raise CinemaOneshotError(
                f"provider {prov!r} is not configured (missing API key); "
                "Cinema Oneshot refuses synthetic fallback"
            )

    assert_provider_ok_for_job(
        topic=topic,
        provider=prov,
        continuity_mode=continuity,
        tier=use_tier,
        mode=use_mode,
    )

    # long_take uses FLF semantics on a single continuous clip
    video_continuity = "long_take" if use_mode == "long_take" else continuity

    from oneshot_planner import OneshotPlannerError, resolve_plan
    from oneshot_refs import load_ref_pack

    try:
        beats, plan_meta = resolve_plan(
            topic,
            total_sec=duration_sec,
            mode=use_mode,
            provider=prov,
            plan_source=plan_source,
            script=plan_script,
            offline_only=False,  # cloud oneshot already refused offline_only above
        )
    except OneshotPlannerError as exc:
        raise CinemaOneshotError(str(exc)) from exc

    ref_meta: dict[str, Any] | None = None
    if ref_pack:
        try:
            from oneshot_refs import require_identity_lock

            ref_meta = load_ref_pack(ref_pack)
            if claim_identity_lock:
                require_identity_lock(action="oneshot multi-ref identity lock")
                ref_meta = {**ref_meta, "identity_lock_enforced": True}
        except Exception as exc:  # noqa: BLE001 — surface as oneshot error
            raise CinemaOneshotError(f"ref_pack: {exc}") from exc
    elif claim_identity_lock:
        raise CinemaOneshotError("claim_identity_lock requires ref_pack")
    est = estimate_oneshot_credits(beats, provider=prov if prov != "runway" else "runway", tier=use_tier)
    budget_limit = enforce_budget_limit(budget, est)
    budget_snap = budget_status()
    if estimate_only:
        return {
            "ok": True,
            "estimate_only": True,
            "ready": False,
            "slug": clean_slug,
            "provider": prov,
            "tier": use_tier,
            "mode": use_mode,
            "beats": len(beats),
            "estimated_credits": est,
            "credits_are_estimates": True,
            "budget": budget_limit,
            "budget_remaining_today": budget_snap.get("remaining_credits"),
            "plan_source": plan_meta.get("plan_source") if isinstance(plan_meta, dict) else plan_source,
            "spent": False,
            "honesty": "estimate_only — no cloud generation, not PASS/soak",
        }

    work = WORK_DIR / clean_slug
    work.mkdir(parents=True, exist_ok=True)
    out_cinema = PUBLIC_CINEMA / clean_slug
    out_cinema.mkdir(parents=True, exist_ok=True)

    image_provider = "runway" if _provider_has_key("runway") else ("comfyui" if router_status()["providers"]["comfyui"]["reachable"] else prov)
    if image_provider in FLF_PROVIDERS:
        # FLF providers are video-oriented in router; prefer runway/comfy for stills
        if _provider_has_key("runway"):
            image_provider = "runway"
        elif router_status()["providers"]["comfyui"]["reachable"]:
            image_provider = "comfyui"
        else:
            raise CinemaOneshotError(
                "FLF video provider is ready but no image provider (RUNWAYML_API_SECRET or local ComfyUI) for keyframes"
            )

    supports_mid = bool(
        CLOUD_ADAPTER_SPECS.get(prov, {}).get("supports_mid_keyframes")
    )
    receipts: list[dict[str, Any]] = []
    clips: list[Path] = []
    bridge: Path | None = None

    if skip_generate:
        # Test/assemble path: reuse work/<beat>_clip.mp4 already on disk (never invent media).
        for beat in beats:
            clip_path = work / f"{beat.id}_clip.mp4"
            if not clip_path.is_file() or clip_path.stat().st_size < 10_000:
                raise CinemaOneshotError(
                    f"skip_generate requires existing clip at {clip_path}; refuse empty assemble"
                )
            clips.append(clip_path)
    else:
        for beat in beats:
            # Only emit mid still when the video provider can consume it (Luma today).
            emit_mid = bool(beat.mid_prompt) and supports_mid
            start_img, end_img, mid_img, kf_receipts = generate_keyframe_pair(
                beat,
                work_dir=work,
                image_provider=image_provider,
                route_fn=route_fn,
                start_image=bridge,
                with_mid=emit_mid,
            )
            receipts.extend(kf_receipts)

            clip_path = work / f"{beat.id}_clip.mp4"
            print(
                f"[oneshot] beat {beat.id} video ({video_continuity}, {beat.duration_sec}s"
                f"{', mid' if mid_img else ''})...",
                flush=True,
            )
            vres = generate_beat_clip(
                beat,
                start_image=start_img,
                end_image=end_img if video_continuity in ("flf", "long_take") else None,
                out_mp4=clip_path,
                provider=prov,
                continuity_mode=video_continuity,
                tier=use_tier,
                route_fn=route_fn,
                mid_image=mid_img if supports_mid else None,
            )
            receipts.append(
                {
                    "beat": beat.id,
                    "kind": "video",
                    **{
                        k: vres.get(k)
                        for k in (
                            "ok",
                            "provider",
                            "path",
                            "credits",
                            "continuity_mode",
                            "requested_continuity_mode",
                            "first_last_frame",
                            "mid_keyframes",
                            "long_take",
                            "task_id",
                            "model",
                            "schema_notes",
                        )
                    },
                }
            )
            clips.append(clip_path)
            if use_mode == "stitched":
                bridge = extract_last_frame(clip_path, work / f"{beat.id}_bridge.jpg")

    master_rel = f"cinema/{clean_slug}/oneshot_master.mp4"
    master_path = ROOT / "public" / master_rel
    print("[oneshot] assemble 1080p master...", flush=True)
    assemble_master(clips, master_path, keep_native_audio=keep_native_audio)
    master_dur = probe_master_duration_sec(master_path)
    native_audio_kept = bool(keep_native_audio) and probe_has_audio(master_path)

    deck_path = write_oneshot_deck(
        clean_slug,
        master_rel,
        topic=topic,
        voice_text=voice_text,
        duration_sec=master_dur,
        lang=lang,
        keep_native_audio=native_audio_kept,
    )

    plan_label = str((plan_meta or {}).get("plan_label") or "template")
    if plan_label == "template":
        honesty_bits = [ONESHOT_STORY_HONESTY]
    else:
        honesty_bits = [str((plan_meta or {}).get("honesty") or f"plan_source={plan_label}")]
    if video_continuity == "long_take":
        honesty_bits.append("long_take single continuous FLF clip (no stitch)")
    elif continuity == "flf":
        honesty_bits.append(
            "FLF continuity (provider last-frame when supported; end keyframe is separate T2I, not pixel-conditioned)"
        )
    else:
        honesty_bits.append(
            "chain_first_frame (Runway gen4_turbo has no last-frame; destruction fidelity lower than FLF)"
        )
    if supports_mid:
        honesty_bits.append(f"mid-keyframes enabled for {prov}")
    if keep_native_audio:
        honesty_bits.append(
            "native audio kept + LUFS" if native_audio_kept else "native audio requested but absent on clips"
        )
    if ref_meta:
        honesty_bits.append(
            f"ref_pack={ref_meta.get('id')}: {ref_meta.get('honesty') or 'identity stills labeled; multi-ref lock not claimed'}"
        )
    honesty_bits.append("c2pa: not_embedded (receipt JSON only; no Content Credentials binary)")

    flf_delivered = any(bool(r.get("first_last_frame")) for r in receipts if r.get("kind") == "video")
    report = {
        "ok": True,
        "schema": "dup-cinema-oneshot/1",
        "slug": clean_slug,
        "topic": topic,
        "story_template": ONESHOT_STORY_TEMPLATE if plan_label == "template" else None,
        "plan_source": str((plan_meta or {}).get("plan_source") or "template"),
        "plan_label": plan_label,
        "ref_pack": ref_meta,
        "provider": prov,
        "image_provider": image_provider,
        "mode": use_mode,
        "continuity_mode": video_continuity,
        "first_last_frame": flf_delivered,
        "first_last_frame_requested": video_continuity in ("flf", "long_take"),
        "supports_mid_keyframes": supports_mid,
        "keep_native_audio": keep_native_audio,
        "native_audio_kept": native_audio_kept,
        "tier": use_tier,
        "beats": [asdict(b) for b in beats],
        "estimated_credits": est,
        "credits_are_estimates": True,
        "budget_limit": budget_limit,
        "budget": budget_snap,
        "master": master_rel,
        "master_bytes": master_path.stat().st_size,
        "master_duration_sec": round(master_dur, 3),
        "c2pa": "not_embedded",
        "deck": str(deck_path.relative_to(ROOT)).replace("\\", "/"),
        "receipts": receipts,
        "updated_at": _utc_now(),
        "honesty": "; ".join(honesty_bits),
    }
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    report_path = OUT_DIR / f"{clean_slug}_oneshot_report.json"
    report_path.write_text(json.dumps(report, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    report["report"] = str(report_path.relative_to(ROOT)).replace("\\", "/")

    if render:
        cmd = [
            sys.executable,
            str(ROOT / "scripts" / "build_deck.py"),
            str(deck_path),
            "--render",
            "--overwrite",
            "--triage-shots",
        ]
        if hq:
            cmd.append("--hq")
        print("[oneshot] build_deck render...", flush=True)
        r = subprocess.run(cmd, cwd=str(ROOT))
        if r.returncode != 0:
            raise CinemaOneshotError(f"build_deck render failed with exit {r.returncode}")
        report["rendered_mp4"] = f"out/{clean_slug}.mp4"
        report_path.write_text(json.dumps(report, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")

    return report


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Cinema Oneshot — continuous mini-blockbuster pipeline")
    parser.add_argument("--topic", required=True, help="Story topic / brief")
    parser.add_argument("--slug", required=True, help="Output slug (deck + public/cinema/<slug>/)")
    parser.add_argument("--duration", type=int, default=DEFAULT_TOTAL_SEC, help="Target length 10..40s")
    parser.add_argument(
        "--budget",
        type=int,
        required=True,
        help="Mandatory credit limit for this run; fail-closed when below estimate",
    )
    parser.add_argument("--provider", default="auto", help="auto|runway|fal|kling|luma|veo")
    parser.add_argument("--tier", default="previs", choices=["previs", "hero"])
    parser.add_argument(
        "--mode",
        default="stitched",
        choices=sorted(ALLOWED_MODES),
        help="stitched (5/10s beats) | long_take (one continuous FLF clip)",
    )
    parser.add_argument(
        "--keep-native-audio",
        action="store_true",
        help="Keep provider native audio through assemble + LUFS (fail-closed if loudnorm fails)",
    )
    parser.add_argument("--approve-all", action="store_true", help="Required for --tier hero")
    parser.add_argument("--offline-only", action="store_true", help="Privacy Lock: refuse cloud")
    parser.add_argument("--render", action="store_true", help="Also run build_deck --render")
    parser.add_argument("--hq", action="store_true", help="Pass --hq to build_deck (implies --render)")
    parser.add_argument("--lang", default="ru", choices=["ru", "en"])
    parser.add_argument("--voice-text", default="", help="Optional VO override")
    parser.add_argument(
        "--plan-source",
        default="llm",
        choices=["template", "script", "llm"],
        help="llm (default free-form) | script (JSON beats) | template (fixed disaster, opt-in)",
    )
    parser.add_argument(
        "--plan-script",
        default="",
        help="Path to JSON beats file when --plan-source=script",
    )
    parser.add_argument(
        "--ref-pack",
        default="",
        help="Optional assets/oneshot_refs pack id (identity stills; lock not claimed)",
    )
    parser.add_argument(
        "--claim-identity-lock",
        action="store_true",
        help="Refuse unless multi_ref_identity_lock verified_live (requires --ref-pack)",
    )
    args = parser.parse_args(argv)

    try:
        t0 = time.time()
        script_payload: list | str | None = None
        if args.plan_source == "script":
            if not args.plan_script:
                raise CinemaOneshotError("--plan-source=script requires --plan-script PATH")
            script_path = Path(args.plan_script)
            if not script_path.is_file():
                raise CinemaOneshotError(f"--plan-script not found: {script_path}")
            script_payload = script_path.read_text(encoding="utf-8")
        report = run_oneshot(
            args.topic,
            slug=args.slug,
            duration_sec=args.duration,
            provider=args.provider,
            tier=args.tier,
            mode=args.mode,
            keep_native_audio=bool(args.keep_native_audio),
            approve_all=bool(args.approve_all),
            offline_only=bool(args.offline_only),
            render=bool(args.render or args.hq),
            hq=bool(args.hq),
            lang=args.lang,
            voice_text=args.voice_text or None,
            budget=int(args.budget),
            plan_source=str(args.plan_source),
            plan_script=script_payload,
            ref_pack=str(args.ref_pack or "").strip() or None,
            claim_identity_lock=bool(args.claim_identity_lock),
        )
        report["elapsed_sec"] = round(time.time() - t0, 1)
        keys = (
            "ok",
            "slug",
            "mode",
            "continuity_mode",
            "first_last_frame",
            "supports_mid_keyframes",
            "native_audio_kept",
            "master",
            "deck",
            "report",
            "honesty",
            "elapsed_sec",
        )
        print(json.dumps({k: report[k] for k in keys if k in report}, ensure_ascii=False, indent=2))
        return 0
    except (CinemaOneshotError, CinemaRouterError) as exc:
        print(f"[oneshot] FAIL: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
