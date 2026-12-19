"""Bake NEW Shadow Ring cinema plates from product cards + emblem crops (local ffmpeg).

Style: cyber-noir card hero + living emblem — NOT the old Runway HD chapter plates.
Output: public/cinema/shadow_ring/*.mp4
"""
from __future__ import annotations

import json
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
EMB = ROOT / "public" / "cinema" / "product_emblems"
CARDS = EMB
CROPS = EMB / "emblem_crops"
PREV = EMB / "capture" / "preview"
OUT = ROOT / "public" / "cinema" / "shadow_ring"
OUT.mkdir(parents=True, exist_ok=True)

# chapter_id -> (card_or_still, emblem_still)
PLATES: list[tuple[str, Path, Path | None]] = [
    ("sr0_prologue", CROPS / "dup-labs-hub.png", PREV / "contact_sheet.png"),
    ("sr1_experimental", CARDS / "card-dup-protocol-experimental.png", PREV / "dup-protocol-experimental.png"),
    ("sr2_skills_eval", CARDS / "card-dup-skills-eval.png", PREV / "dup-skills-eval.png"),
    ("sr3_evidence", CARDS / "card-dup-evidence-graph.png", PREV / "dup-evidence-graph.png"),
    ("sr4_security", CARDS / "card-dup-skill-security-scan.png", PREV / "dup-skill-security-scan.png"),
    ("sr5_agent_skills", CARDS / "card-dup-agent-skills.png", CROPS / "dup-agent-skills.png"),
    ("sr6_radar_news", CARDS / "card-dup-radar-news-mcp.png", PREV / "dup-radar-news-mcp.png"),
    ("sr7_content", CARDS / "card-dup-content-engine.png", CROPS / "dup-content-engine.png"),
    ("sr8_market_ping", CARDS / "card-dup-market-ping.png", CROPS / "dup-market-ping.png"),
    ("sr9_trading_archive", CROPS / "dup-market-radar.png", PREV / "dup-market-radar.png"),  # frozen archive stand-in
    ("sr10_finale", CROPS / "dup-labs-hub.png", PREV / "tripo_contact_sheet.png"),
]


def find_ffmpeg() -> Path:
    try:
        import imageio_ffmpeg

        p = Path(imageio_ffmpeg.get_ffmpeg_exe())
        if p.is_file():
            return p
    except (ImportError, RuntimeError, OSError):
        pass  # imageio-ffmpeg absent: try the known installs below
    for cand in (
        Path(r"C:\Users\vovun\AppData\Local\Microsoft\WinGet\Packages\Gyan.FFmpeg_Microsoft.Winget.Source_8wekyb3d8bbwe\ffmpeg-9.1-full_build\bin\ffmpeg.exe"),
        Path("ffmpeg"),
    ):
        if cand.name == "ffmpeg" or cand.is_file():
            return cand
    raise SystemExit("ffmpeg not found")


def bake_still(src: Path, dest: Path, *, mode: str, ff: Path, seconds: float = 12.0) -> None:
    """Ken Burns / push / drift — new motion language for Shadow Ring."""
    if not src.is_file():
        raise FileNotFoundError(src)
    # zoompan: different motion per mode
    if mode == "push":
        z = "min(zoom+0.0009,1.18)"
        x = "iw/2-(iw/zoom/2)"
        y = "ih/2-(ih/zoom/2)"
    elif mode == "drift":
        z = "1.08"
        x = "iw/2-(iw/zoom/2)+20*sin(on/40)"
        y = "ih/2-(ih/zoom/2)+12*cos(on/55)"
    else:  # orbit-ish diagonal
        z = "min(zoom+0.0007,1.15)"
        x = "iw/2-(iw/zoom/2)-15*sin(on/50)"
        y = "ih/2-(ih/zoom/2)+10*cos(on/45)"

    vf = (
        f"scale=1920:1080:force_original_aspect_ratio=increase,"
        f"crop=1920:1080,"
        f"zoompan=z='{z}':x='{x}':y='{y}':d={int(seconds * 30)}:s=1920x1080:fps=30,"
        f"eq=contrast=1.06:saturation=1.12:brightness=-0.02,"
        f"colorbalance=rs=0.02:bs=-0.04,"
        f"format=yuv420p"
    )
    cmd = [
        str(ff),
        "-y",
        "-loop",
        "1",
        "-i",
        str(src),
        "-vf",
        vf,
        "-t",
        str(seconds),
        "-c:v",
        "libx264",
        "-pix_fmt",
        "yuv420p",
        "-crf",
        "18",
        "-preset",
        "medium",
        "-an",
        str(dest),
    ]
    subprocess.run(cmd, check=True, capture_output=True)
    print("plate", dest.name, dest.stat().st_size)


def main() -> int:
    ff = find_ffmpeg()
    manifest: list[dict[str, str]] = []
    modes = ("push", "drift", "orbit")
    for i, (stem, a, b) in enumerate(PLATES):
        a_out = OUT / f"{stem}_a.mp4"
        bake_still(a, a_out, mode=modes[i % 3], ff=ff, seconds=12.0)
        entry = {"id": stem, "a": f"cinema/shadow_ring/{a_out.name}"}
        if b is not None and b.is_file():
            b_out = OUT / f"{stem}_b.mp4"
            bake_still(b, b_out, mode=modes[(i + 1) % 3], ff=ff, seconds=12.0)
            entry["b"] = f"cinema/shadow_ring/{b_out.name}"
        manifest.append(entry)
    (OUT / "manifest.json").write_text(json.dumps({"schema": "dup-shadow-ring-plates/1", "plates": manifest}, indent=2) + "\n", encoding="utf-8")
    print("DONE", OUT)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
