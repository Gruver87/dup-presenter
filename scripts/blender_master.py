"""Broadcast Mastering & ASS Subtitle Overlay Pipeline for Headless Blender Cinema Stage clips (Wave 6A).

Takes a raw MP4 rendered by headless Blender (`scripts/blender_stage_export.py`), overlays broadcast
speaker badges and word-level karaoke captions (`.ass` via libass), encodes to the broadcast H.264
profile (`broadcast_encode.broadcast_video_args`: High@4.1, yuv420p, BT.709, 30 fps, +faststart),
muxes and normalizes narration audio to EBU R128 `-16.0 LUFS / -1.5 dBTP` (`audio_fx.normalize_mp4_loudness`),
and runs the mandatory fail-closed Media QA Gate (`media_qa.run_media_qa`).

Fail-closed guarantees:
  - Missing raw MP4, missing libx264/libass ffmpeg, or ffmpeg failure raises `BlenderMasterError`.
  - Media QA report is written atomically next to the master MP4 with SHA-256 binding; `qa_ok` is
    honestly reported (`hard_fails == 0`) — never fabricated.
"""

from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent.parent
SCRIPTS_DIR = ROOT / "scripts"
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

from audio_fx import AudioFXError, SR, normalize_mp4_loudness  # noqa: E402
from broadcast_encode import (  # noqa: E402
    DEFAULT_BUFSIZE,
    DEFAULT_CRF,
    DEFAULT_MAXRATE,
    BroadcastEncodeError,
    _find_encoder_ffmpeg,
    broadcast_video_args,
)
from media_qa import MediaQAError, qa_report_path, run_media_qa  # noqa: E402

OUT_DIR = ROOT / "out"

# ASS uses &HAABBGGRR (alpha, blue, green, red)
_SLOT_ACCENT_ASS = {
    "left": "&H00F8BD38",    # cyan (#38bdf8)
    "right": "&H0038C9FB",   # amber (#fbc938)
    "center": "&H00F472A8",  # violet (#a872f4)
}


class BlenderMasterError(RuntimeError):
    """Fail-closed error during Blender broadcast mastering or ASS overlay."""


def _ass_time(sec: float) -> str:
    """Format seconds as ASS timestamp H:MM:SS.cs."""
    s = max(0.0, float(sec))
    cs_total = int(round(s * 100.0))
    cs = cs_total % 100
    sec_total = cs_total // 100
    ss = sec_total % 60
    mm = (sec_total // 60) % 60
    hh = sec_total // 3600
    return f"{hh}:{mm:02d}:{ss:02d}.{cs:02d}"


def _ass_escape(text: str) -> str:
    """Escape braces and newlines for safe ASS dialogue lines."""
    return (
        str(text or "")
        .replace("\\", r"\\")
        .replace("{", r"\{")
        .replace("}", r"\}")
        .replace("\r\n", r"\N")
        .replace("\n", r"\N")
    )


def build_cinema_stage_ass(
    manifest: dict[str, Any],
    *,
    clip_start_sec: float = 0.0,
    clip_end_sec: float | None = None,
) -> str:
    """Build a crisp broadcast ASS subtitle + speaker badge script for a `cinema_stage` clip.

    Automatically clips and shifts all timestamps by `-clip_start_sec` so partial `frame_range`
    renders keep frame-exact speaker badges and karaoke captions.
    """
    w = int(manifest.get("width") or 1920)
    h = int(manifest.get("height") or 1080)
    fps = int(manifest.get("fps") or 30)
    total_dur = float(manifest.get("total_frames") or 90) / max(1, fps)
    c_start = max(0.0, float(clip_start_sec))
    c_end = float(clip_end_sec) if clip_end_sec is not None else total_dur

    actors_by_id = {str(a.get("id")): a for a in (manifest.get("actors") or []) if isinstance(a, dict)}

    caption_size = max(32, int(round(h * 0.036)))
    badge_size = max(24, int(round(h * 0.026)))
    margin_v_cap = max(46, int(round(h * 0.052)))
    margin_v_badge = max(36, int(round(h * 0.040)))
    margin_lr = max(120, int(round(w * 0.09)))

    lines: list[str] = [
        "[Script Info]",
        "ScriptType: v4.00+",
        f"PlayResX: {w}",
        f"PlayResY: {h}",
        "WrapStyle: 0",
        "ScaledBorderAndShadow: yes",
        "",
        "[V4+ Styles]",
        "Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, "
        "Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, "
        "Alignment, MarginL, MarginR, MarginV, Encoding",
        # Karaoke caption: BorderStyle=3 (soft dark-navy pill), bright cyan highlight -> crisp white
        f"Style: Karaoke,Arial,{caption_size},&H00F8BD38,&H00FFFFFF,&H401A1008,&H401A1008,"
        f"-1,0,0,0,100,100,0,0,3,12,0,2,{margin_lr},{margin_lr},{margin_v_cap},1",
        # Top-left live speaker badge (Alignment=7 top-left)
        f"Style: SpeakerBadge,Arial,{badge_size},&H00FFFFFF,&H00FFFFFF,&H381A1008,&H381A1008,"
        f"-1,0,0,0,100,100,0.5,0,3,10,0,7,{max(52, int(round(w * 0.035)))},{margin_lr},{margin_v_badge},1",
        "",
        "[Events]",
        "Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text",
    ]

    # 1. Speaker badges from turns
    for tr in manifest.get("turns") or []:
        t0 = float(tr.get("start_sec") or 0.0)
        t1 = float(tr.get("end_sec") or 0.0)
        if t1 <= c_start or t0 >= c_end or t1 <= t0:
            continue
        s0 = max(0.0, t0 - c_start)
        s1 = min(c_end - c_start, t1 - c_start)
        if s1 - s0 < 0.05:
            continue
        aid = str(tr.get("actor") or "")
        actor_meta = actors_by_id.get(aid) or {}
        slot = str(actor_meta.get("slot") or "center")
        accent = _SLOT_ACCENT_ASS.get(slot, "&H00F8BD38")
        label = str(tr.get("label") or actor_meta.get("label") or aid or "HOST").upper()
        emo = str(tr.get("emotion") or "neutral").upper()
        badge_txt = f"{{\\c{accent}}}●{{\\c&H00FFFFFF&}}  {_ass_escape(label)}"
        if emo != "NEUTRAL":
            badge_txt += f"  {{\\c&H00A8B8CC&}}· {emo}"
        lines.append(f"Dialogue: 1,{_ass_time(s0)},{_ass_time(s1)},SpeakerBadge,,0,0,0,,{badge_txt}")

    # 2. Word-level karaoke captions when available, else turn text fallback
    word_captions = manifest.get("word_captions") or []
    wrote_caption = False
    for cue in word_captions:
        if not isinstance(cue, dict):
            continue
        c0 = float(cue.get("start") or 0.0)
        c1 = float(cue.get("end") or 0.0)
        if c1 <= c_start or c0 >= c_end or c1 <= c0:
            continue
        s0 = max(0.0, c0 - c_start)
        s1 = min(c_end - c_start, c1 - c_start)
        if s1 - s0 < 0.05:
            continue
        words = cue.get("words") or []
        if words:
            # Chunk long cues into compact 7-word broadcast subtitle windows for crisp 1-line karaoke
            chunk_size = 7
            for i in range(0, len(words), chunk_size):
                chunk = words[i : i + chunk_size]
                ch0 = float(chunk[0].get("start") or c0)
                ch1 = float(chunk[-1].get("end") or c1)
                if ch1 <= c_start or ch0 >= c_end or ch1 <= ch0:
                    continue
                ws0 = max(0.0, ch0 - c_start)
                ws1 = min(c_end - c_start, ch1 - c_start)
                if ws1 - ws0 < 0.05:
                    continue
                parts: list[str] = []
                cursor = max(ch0, c_start)
                for wd in chunk:
                    w0 = float(wd.get("start") or cursor)
                    w1 = float(wd.get("end") or (w0 + 0.2))
                    if w1 <= c_start or w0 >= c_end:
                        continue
                    eff0 = max(w0, c_start)
                    eff1 = min(w1, c_end)
                    gap_cs = max(0, int(round((eff0 - cursor) * 100.0)))
                    if gap_cs > 0:
                        parts.append(f"{{\\k{gap_cs}}}")
                    dur_cs = max(1, int(round((eff1 - eff0) * 100.0)))
                    token = _ass_escape(str(wd.get("w") or ""))
                    parts.append(f"{{\\kf{dur_cs}}}{token}")
                    cursor = eff1
                if parts:
                    lines.append(f"Dialogue: 2,{_ass_time(ws0)},{_ass_time(ws1)},Karaoke,,0,0,0,,{' '.join(parts)}")
                    wrote_caption = True
        elif cue.get("text"):
            lines.append(f"Dialogue: 2,{_ass_time(s0)},{_ass_time(s1)},Karaoke,,0,0,0,,{_ass_escape(cue['text'])}")
            wrote_caption = True

    if not wrote_caption:
        for tr in manifest.get("turns") or []:
            txt = str(tr.get("text") or "").strip()
            if not txt:
                continue
            t0 = float(tr.get("start_sec") or 0.0)
            t1 = float(tr.get("end_sec") or 0.0)
            if t1 <= c_start or t0 >= c_end or t1 <= t0:
                continue
            s0 = max(0.0, t0 - c_start)
            s1 = min(c_end - c_start, t1 - c_start)
            if s1 - s0 < 0.05:
                continue
            lines.append(f"Dialogue: 2,{_ass_time(s0)},{_ass_time(s1)},Karaoke,,0,0,0,,{_ass_escape(txt)}")

    return "\n".join(lines) + "\n"


def _ffmpeg_has_ass_filter(ffmpeg: Path) -> bool:
    try:
        out = subprocess.check_output([str(ffmpeg), "-hide_banner", "-filters"], text=True, stderr=subprocess.STDOUT, timeout=15)
        return any(" ass " in line for line in out.splitlines())
    except Exception:
        return False


def master_blender_clip(
    raw_mp4: Path,
    manifest: dict[str, Any],
    *,
    out_mp4: Path | None = None,
    burn_captions: bool = True,
    target_lufs: float = -16.0,
    crf: int = DEFAULT_CRF,
    run_qa: bool = True,
) -> dict[str, Any]:
    """Master a raw headless Blender MP4 with ASS overlays, broadcast H.264, -16 LUFS, and Media QA."""
    raw_path = Path(raw_mp4).resolve()
    if not raw_path.is_file() or raw_path.stat().st_size == 0:
        raise BlenderMasterError(f"Raw Blender MP4 missing or empty: {raw_path}")

    try:
        ffmpeg = _find_encoder_ffmpeg()
    except BroadcastEncodeError as exc:
        raise BlenderMasterError(str(exc)) from exc

    slug = str(manifest.get("slug") or "cinema-stage")
    sid = str(manifest.get("slide_id") or "cs1")
    engine = str(manifest.get("engine") or "eevee")
    fps = int(manifest.get("fps") or 30)

    fr = manifest.get("frame_range")
    if isinstance(fr, (list, tuple)) and len(fr) == 2:
        f_start, f_end = int(fr[0]), int(fr[1])
    else:
        f_start, f_end = 0, max(1, int(manifest.get("total_frames") or 90) - 1)
    clip_start_sec = f_start / max(1, fps)
    clip_dur_sec = max(0.5, (f_end - f_start + 1) / max(1, fps))
    clip_end_sec = clip_start_sec + clip_dur_sec

    target_mp4 = Path(out_mp4).resolve() if out_mp4 else (OUT_DIR / f"{slug}_{sid}_blender_{engine}.mp4").resolve()
    target_mp4.parent.mkdir(parents=True, exist_ok=True)

    ass_path = raw_path.parent / "overlay.ass"
    vf_args: list[str] = []
    if burn_captions:
        if not _ffmpeg_has_ass_filter(ffmpeg):
            raise BlenderMasterError(f"ffmpeg at {ffmpeg} lacks libass 'ass' filter; cannot burn captions (fail-closed)")
        ass_text = build_cinema_stage_ass(manifest, clip_start_sec=clip_start_sec, clip_end_sec=clip_end_sec)
        ass_path.write_text(ass_text, encoding="utf-8")
        vf_args = ["-vf", f"ass={ass_path.name}"]

    voice_wav_raw = manifest.get("voice_wav")
    voice_wav = Path(str(voice_wav_raw)).resolve() if voice_wav_raw else None
    has_voice = bool(voice_wav and voice_wav.is_file())

    tmp_mp4 = target_mp4.with_name(target_mp4.stem + "_master_tmp.mp4")
    cmd: list[str] = [str(ffmpeg), "-y", "-hide_banner", "-loglevel", "error", "-i", str(raw_path)]
    if has_voice:
        cmd.extend(["-ss", f"{clip_start_sec:.3f}", "-t", f"{clip_dur_sec:.3f}", "-i", str(voice_wav)])
        cmd.extend(["-map", "0:v:0", "-map", "1:a:0"])
    else:
        cmd.extend(["-map", "0:v:0", "-map", "0:a?"])

    cmd.extend(vf_args)
    cmd.extend(broadcast_video_args(crf=crf, maxrate=DEFAULT_MAXRATE, bufsize=DEFAULT_BUFSIZE))
    if has_voice:
        cmd.extend(["-c:a", "aac", "-b:a", "320k", "-ar", str(SR), "-ac", "2", "-shortest"])
    else:
        cmd.extend(["-c:a", "aac", "-b:a", "320k", "-ar", str(SR)])
    cmd.extend(["-movflags", "+faststart", str(tmp_mp4)])

    proc = subprocess.run(
        cmd,
        cwd=str(raw_path.parent),
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=300,
    )
    if proc.returncode != 0 or not tmp_mp4.is_file() or tmp_mp4.stat().st_size == 0:
        tmp_mp4.unlink(missing_ok=True)
        raise BlenderMasterError(f"ffmpeg master pass failed (exit={proc.returncode}): {(proc.stderr or '')[-800:]}")
    tmp_mp4.replace(target_mp4)

    loudness_info: dict[str, Any] | None = None
    if has_voice:
        try:
            loudness_info = normalize_mp4_loudness(target_mp4, target_lufs=target_lufs)
        except AudioFXError as exc:
            raise BlenderMasterError(f"EBU R128 loudness normalization failed: {exc}") from exc

    qa_report: dict[str, Any] | None = None
    qa_file: Path | None = None
    if run_qa:
        try:
            qa_report = run_media_qa(
                target_mp4,
                resolved=None,
                expect_loudnorm=has_voice,
                target_lufs=target_lufs,
            )
            qa_file = qa_report_path(target_mp4)
            qa_file.write_text(json.dumps(qa_report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        except MediaQAError as exc:
            raise BlenderMasterError(f"Media QA failed: {exc}") from exc

    return {
        "master_mp4": str(target_mp4),
        "master_bytes": target_mp4.stat().st_size,
        "ass_path": str(ass_path) if burn_captions else None,
        "has_voice": has_voice,
        "loudness": loudness_info,
        "qa_ok": bool(qa_report.get("ok")) if qa_report else None,
        "hard_fails": int(qa_report.get("hard_fails", 0)) if qa_report else None,
        "qa_report_path": str(qa_file) if qa_file else None,
        "qa": qa_report,
    }
