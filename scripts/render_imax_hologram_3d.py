"""Render custom WebGL2 Three.js Glass-Bloom 3D IMAX clips (1920x1080 @ 30fps) via Playwright + FFmpeg.

Replaces flat 2D charts/cards with refracting 3D crystal monoliths, golden astrolabes,
and a concave IMAX Studio Console portal with real UnrealBloomPass + RoomEnvironment.
"""
from __future__ import annotations

import functools
import http.server
import socketserver
import subprocess
import sys
import threading
import time
from pathlib import Path

from playwright.sync_api import sync_playwright

REPO = Path(__file__).resolve().parents[1]
TMP_DIR = REPO / "work" / "imax_3d_tmp"
OUT_DIR = REPO / "public" / "cinema"
FFMPEG = Path(
    r"C:\Users\vovun\AppData\Local\Programs\Python\Python313\Lib\site-packages\imageio_ffmpeg\binaries\ffmpeg-win-x86_64-v7.1.exe"
)


class _QuietHandler(http.server.SimpleHTTPRequestHandler):
    def log_message(self, format: str, *args) -> None:  # noqa: A002
        return


def _start_static_server(root: Path) -> tuple[socketserver.TCPServer, int]:
    handler = functools.partial(_QuietHandler, directory=str(root))
    httpd = socketserver.TCPServer(("127.0.0.1", 0), handler)
    port = httpd.server_address[1]
    thread = threading.Thread(target=httpd.serve_forever, daemon=True)
    thread.start()
    return httpd, port


def _extract_console_frame() -> None:
    """Extract a crisp 1920x1080 frame from the live Playwright Studio Console recording."""
    TMP_DIR.mkdir(parents=True, exist_ok=True)
    src = REPO / "public" / "ui_recordings" / "showreel-console-clip.mp4"
    dst = TMP_DIR / "console_frame.jpg"
    if not src.exists():
        raise FileNotFoundError(f"Missing live console clip: {src}")
    subprocess.run(
        [
            str(FFMPEG),
            "-y",
            "-ss",
            "4.0",
            "-i",
            str(src),
            "-frames:v",
            "1",
            "-q:v",
            "2",
            str(dst),
        ],
        check=True,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    print(f"[OK] Extracted crisp Studio Console frame -> {dst}")


def render_scene(
    scene_name: str,
    out_mp4: Path,
    *,
    port: int,
    fps: int = 24,
    duration_sec: float = 10.0,
) -> None:
    total_frames = int(fps * duration_sec)
    frames_dir = TMP_DIR / f"frames_{scene_name}"
    frames_dir.mkdir(parents=True, exist_ok=True)
    for old in frames_dir.glob("*.jpg"):
        old.unlink()

    t0 = time.time()
    print(f"[RENDER] {scene_name}: {total_frames} frames @ {fps}fps (1920x1080 WebGL2 Glass-Bloom)...")

    with sync_playwright() as p:
        browser = p.chromium.launch(
            headless=True,
            args=[
                "--use-gl=angle",
                "--use-angle=swiftshader",
                "--enable-webgl",
                "--ignore-gpu-blocklist",
                "--no-sandbox",
            ],
        )
        page = browser.new_page(viewport={"width": 1920, "height": 1080})
        errors: list[str] = []
        page.on("pageerror", lambda err: errors.append(str(err)))
        page.on("console", lambda msg: errors.append(msg.text) if msg.type == "error" else None)

        url = f"http://127.0.0.1:{port}/scripts/hologram_studio_3d.html?scene={scene_name}"
        page.goto(url, wait_until="networkidle")
        page.wait_for_function("window.__isReady === true", timeout=30000)

        for idx in range(total_frames):
            page.evaluate("([i, n]) => window.__renderFrame(i, n)", [idx, total_frames])
            out_img = frames_dir / f"f_{idx:04d}.jpg"
            page.screenshot(path=str(out_img), type="jpeg", quality=93)
            if idx % 60 == 0 or idx == total_frames - 1:
                elapsed = time.time() - t0
                print(f"  {scene_name}: frame {idx + 1}/{total_frames} ({elapsed:.1f}s)")

        browser.close()

    if errors:
        print(f"[WARN] Console/page errors during {scene_name}: {errors[:5]}")

    out_mp4.parent.mkdir(parents=True, exist_ok=True)
    subprocess.run(
        [
            str(FFMPEG),
            "-y",
            "-framerate",
            str(fps),
            "-i",
            str(frames_dir / "f_%04d.jpg"),
            "-c:v",
            "libx264",
            "-preset",
            "medium",
            "-crf",
            "16",
            "-pix_fmt",
            "yuv420p",
            "-movflags",
            "+faststart",
            str(out_mp4),
        ],
        check=True,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    mb = out_mp4.stat().st_size / (1024 * 1024)
    print(f"[DONE] {out_mp4.name} ({mb:.2f} MB) in {time.time() - t0:.1f}s")


def main() -> int:
    _extract_console_frame()
    httpd, port = _start_static_server(REPO)
    try:
        render_scene("metrics_holo", OUT_DIR / "imax_metrics_holo.mp4", port=port)
        render_scene("console_portal", OUT_DIR / "imax_console_portal.mp4", port=port)
    finally:
        httpd.shutdown()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
