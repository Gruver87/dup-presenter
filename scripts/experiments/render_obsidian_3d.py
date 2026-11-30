"""Render obsidian-monolith WebGL2 scenes (reference aesthetic) to 1920x1080 MP4 at 30 fps.

Scenes come from scripts/obsidian_monoliths_3d.html:
  - metrics_obsidian : 4 obsidian monoliths with real counts (34 / 26 / 12 / 10)
  - six_station      : 6 DUP engine stations ignite in sequence on a mirror floor
Frames are rendered deterministically via window.__renderFrame and encoded with FFmpeg.
"""
from __future__ import annotations

import functools
import http.server
import socketserver
import subprocess
import threading
import time
from pathlib import Path

from playwright.sync_api import sync_playwright

REPO = Path(__file__).resolve().parents[1]
TMP_DIR = REPO / "work" / "obsidian_3d_tmp"
OUT_DIR = REPO / "public" / "cinema"
FFMPEG = Path(
    r"C:\Users\vovun\AppData\Local\Programs\Python\Python313\Lib\site-packages\imageio_ffmpeg\binaries\ffmpeg-win-x86_64-v7.1.exe"
)
FPS = 30
DURATION_SEC = 10.0


class _Quiet(http.server.SimpleHTTPRequestHandler):
    def log_message(self, format: str, *args) -> None:  # noqa: A002
        return


def _serve(root: Path) -> tuple[socketserver.TCPServer, int]:
    handler = functools.partial(_Quiet, directory=str(root))
    httpd = socketserver.TCPServer(("127.0.0.1", 0), handler)
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    return httpd, httpd.server_address[1]


def render_scene(scene_name: str, out_mp4: Path, *, port: int) -> None:
    total = int(FPS * DURATION_SEC)
    frames_dir = TMP_DIR / f"frames_{scene_name}"
    frames_dir.mkdir(parents=True, exist_ok=True)
    for old in frames_dir.glob("*.png"):
        old.unlink()
    for old in frames_dir.glob("*.jpg"):
        old.unlink()
    t0 = time.time()
    print(f"[RENDER] {scene_name}: {total} frames @ {FPS}fps")
    with sync_playwright() as p:
        browser = p.chromium.launch(
            headless=True,
            args=["--use-gl=angle", "--use-angle=swiftshader", "--enable-webgl", "--ignore-gpu-blocklist", "--no-sandbox"],
        )
        page = browser.new_page(viewport={"width": 1920, "height": 1080})
        errors: list[str] = []
        page.on("pageerror", lambda err: errors.append(str(err)))
        page.goto(f"http://127.0.0.1:{port}/scripts/obsidian_monoliths_3d.html?scene={scene_name}", wait_until="networkidle")
        page.wait_for_function("window.__isReady === true", timeout=30000)
        for idx in range(total):
            page.evaluate("([i, n]) => window.__renderFrame(i, n)", [idx, total])
            page.screenshot(path=str(frames_dir / f"f_{idx:04d}.png"), type="png")
            if idx % 60 == 0 or idx == total - 1:
                print(f"  {scene_name}: frame {idx + 1}/{total} ({time.time() - t0:.1f}s)")
        browser.close()
    if errors:
        raise RuntimeError(f"Page errors during {scene_name}: {errors[:3]}")
    out_mp4.parent.mkdir(parents=True, exist_ok=True)
    subprocess.run(
        [
            str(FFMPEG), "-y", "-framerate", str(FPS), "-i", str(frames_dir / "f_%04d.png"),
            "-c:v", "libx264", "-preset", "medium", "-crf", "14", "-pix_fmt", "yuv420p",
            "-movflags", "+faststart", str(out_mp4),
        ],
        check=True,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    print(f"[DONE] {out_mp4.name} ({out_mp4.stat().st_size / (1024 * 1024):.2f} MB) in {time.time() - t0:.1f}s")


def main(scenes: list[str] | None = None) -> int:
    httpd, port = _serve(REPO)
    try:
        for name, out in (
            ("metrics_obsidian", "obsidian_metrics.mp4"),
            ("six_station", "obsidian_six_station.mp4"),
            ("console_obsidian", "obsidian_console_portal.mp4"),
        ):
            if scenes and name not in scenes:
                continue
            render_scene(name, OUT_DIR / out, port=port)
    finally:
        httpd.shutdown()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
