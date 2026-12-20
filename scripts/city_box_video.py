"""Assemble the ~20s 'girl talks about our city and the box' video from rendered stills.

Uses the already-rendered Cinema Stage stills (mage solo + wide mage/city/blackbox),
the deck's synthesized Russian voice (public/voice/cinema-stage-city-box_cs1.wav) and
turn timings from src/generated/deck_resolved.json. Output: out/city-box-20s.mp4
(1280x720, burned captions, loudnorm -16 LUFS). Also registers the 3 shots as a
sequence named `city-box` in work/sequence/ for tab 07.
"""

from __future__ import annotations

import json
import subprocess
import sys
import wave
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SCRIPTS = ROOT / "scripts"
if str(SCRIPTS) not in sys.path:
    sys.path.insert(0, str(SCRIPTS))

from ken_burns import push_in, zoom_filter  # noqa: E402
from merge_videos import find_bin  # noqa: E402
import sequence_studio as seq  # noqa: E402

MAGE_STILL = ROOT / "work/blender/cinema-stage-mage_cs1/frame_45.png"
WIDE_STILL = ROOT / "work/blender/cinema-stage-city-box_cs1/frame_45.png"
RESOLVED = ROOT / "src/generated/deck_resolved.json"
VOICE = ROOT / "public/voice/cinema-stage-city-box_cs1.wav"
MAGE_MODEL = "models3d/art_compose_mage-compose_20261217T211444_5aa0b98117.glb"
WORK = ROOT / "work/sequence/city-box-video"
FPS = 30


def _wav_duration(path: Path) -> float:
    with wave.open(str(path), "rb") as w:
        return w.getnframes() / float(w.getframerate())


def _ass_time(sec: float) -> str:
    sec = max(0.0, float(sec))
    h = int(sec // 3600)
    m = int((sec % 3600) // 60)
    s = sec % 60
    return f"{h}:{m:02d}:{s:05.2f}"


def _run(cmd: list[str]) -> None:
    proc = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=600)
    if proc.returncode != 0:
        raise RuntimeError(f"ffmpeg failed ({cmd[0]}): {(proc.stderr or '')[-600:]}")


def main() -> dict:
    for p in (MAGE_STILL, WIDE_STILL, RESOLVED, VOICE):
        if not p.is_file():
            raise SystemExit(f"missing input: {p} (render the stills / synthesize the deck first)")
    deck = json.loads(RESOLVED.read_text(encoding="utf-8"))
    slide = next((s for s in deck.get("slides") or [] if s.get("id") == "cs1"), None)
    if slide is None:
        raise SystemExit(f"{RESOLVED.relative_to(ROOT).as_posix()} is from another deck (no slide cs1): "
                         "rebuild the cinema-stage-city-box deck first, then run this script")
    turns = (slide.get("cinema_stage") or {}).get("resolved_turns") or []
    if len(turns) < 4:
        raise SystemExit("resolved deck has no 4 turn timings — run prepare+synthesize first")
    voice_dur = _wav_duration(VOICE)
    total = voice_dur + 1.0
    cut1 = float(turns[1]["start_sec"])
    cut2 = float(turns[3]["start_sec"])
    durations = [cut1, cut2 - cut1, total - cut2]
    print(f"voice {voice_dur:.2f}s total {total:.2f}s segments {[round(d, 2) for d in durations]}")

    WORK.mkdir(parents=True, exist_ok=True)
    # Shot 3 still: tight crop on the mage from the solo still.
    from PIL import Image

    shot3 = WORK / "shot3_closeup.png"
    with Image.open(MAGE_STILL) as im:
        im.crop((385, 20, 1535, 667)).save(shot3)

    shots = [MAGE_STILL, WIDE_STILL, shot3]
    zooms = [(1.0, 1.12), (1.10, 1.0), (1.0, 1.15)]
    seg_files: list[Path] = []
    for i, (shot, dur, (z_from, z_to)) in enumerate(zip(shots, durations, zooms), start=1):
        n = max(1, int(round(dur * FPS)))
        vf = (
            "scale=1280:720,setsar=1,"
            + zoom_filter(push_in(z_from, z_to, n))
            + ",format=yuv420p,"
            f"fade=t=in:st=0:d=0.25,fade=t=out:st={max(0.0, dur - 0.25):.2f}:d=0.25"
        )
        seg = WORK / f"seg{i}.mp4"
        _run([
            find_bin("ffmpeg"), "-y", "-v", "error", "-loop", "1", "-framerate", str(FPS), "-i", str(shot),
            "-vf", vf, "-frames:v", str(n), "-c:v", "libx264", "-preset", "veryfast",
            "-pix_fmt", "yuv420p", str(seg),
        ])
        seg_files.append(seg)
        print(f"seg{i}: {shot.name} {dur:.2f}s")

    silent = WORK / "silent.mp4"
    concat_list = WORK / "concat.txt"
    concat_list.write_text("".join(f"file '{s.as_posix()}'\n" for s in seg_files), encoding="utf-8")
    _run([
        find_bin("ffmpeg"), "-y", "-v", "error", "-f", "concat", "-safe", "0",
        "-i", str(concat_list), "-c", "copy", str(silent),
    ])

    ass = WORK / "captions.ass"
    lines = [
        "[Script Info]",
        "ScriptType: v4.00+",
        "PlayResX: 1280",
        "PlayResY: 720",
        "",
        "[V4+ Styles]",
        "Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, "
        "Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, "
        "Alignment, MarginL, MarginR, MarginV, Encoding",
        "Style: Default,DejaVu Sans,42,&H00FFFFFF,&H0000FFFF,&H00000000,&H64000000,-1,0,0,0,100,100,0,0,1,2,1,2,20,20,34,1",
        "",
        "[Events]",
        "Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text",
    ]
    for t in turns:
        text = " ".join(str(t.get("text") or "").split())
        lines.append(
            f"Dialogue: 0,{_ass_time(float(t['start_sec']))},{_ass_time(float(t['end_sec']))},Default,,0,0,0,,{text}"
        )
    ass.write_text("\n".join(lines) + "\n", encoding="utf-8")

    out = ROOT / "out" / "city-box-20s.mp4"
    out.parent.mkdir(parents=True, exist_ok=True)
    ass_rel = ass.relative_to(ROOT).as_posix()
    _run([
        find_bin("ffmpeg"), "-y", "-v", "error",
        "-i", str(silent), "-i", str(VOICE),
        "-filter_complex",
        f"[0:v]subtitles='{ass_rel}'[v];[1:a]loudnorm=I=-16:TP=-1.5:LRA=11,apad[a]",
        "-map", "[v]", "-map", "[a]",
        "-c:v", "libx264", "-preset", "veryfast", "-pix_fmt", "yuv420p",
        "-c:a", "aac", "-b:a", "160k", "-t", f"{total:.3f}", str(out),
    ])
    print("OUT", out, out.stat().st_size)

    # Register the three shots as a tab-07 sequence (all shots feature the mage model).
    if seq.get_sequence("city-box") is None:
        for shot in (MAGE_STILL, WIDE_STILL, shot3):
            seq.add_frame("city-box", shot.name, shot.read_bytes(), title="Город и бокс")
        man = seq.get_sequence("city-box")
        for f in (man or {"frames": []})["frames"]:
            seq.set_frame_model("city-box", f["file"], MAGE_MODEL)
        print("sequence city-box registered:", seq.get_sequence("city-box"))
    return {"out": str(out), "bytes": out.stat().st_size, "duration": total}


if __name__ == "__main__":
    if len(sys.argv) > 1:
        print(__doc__)
        raise SystemExit(0 if sys.argv[1] in {"-h", "--help"} else 2)
    print(main())
