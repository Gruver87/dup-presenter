"""Headless Chromium visual check for the console live preview (@remotion/player).

Starts the production console server class on an ephemeral 127.0.0.1 port, opens the console in
Playwright Chromium, switches to the merge tab, clicks #livePreviewBtn, verifies the Player mounts
with non-zero dimensions, and writes a PNG screenshot to work/console_live_preview.png. Fails on
uncaught page errors, console errors, or any HTTP response >= 400 from the console server.
"""

from __future__ import annotations

import sys
import threading
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT / "scripts") not in sys.path:
    sys.path.insert(0, str(ROOT / "scripts"))

import console_assets  # noqa: E402
import console_server  # noqa: E402


def main() -> int:
    if not console_assets.PLAYER_BUNDLE.is_file():
        print(f"[preview-check] FAIL: {console_assets.PLAYER_BUNDLE} missing ({console_assets.PLAYER_BUILD_HINT})", file=sys.stderr)
        return 2
    resolved = ROOT / "src" / "generated" / "deck_resolved.json"
    if not resolved.is_file():
        print("[preview-check] FAIL: src/generated/deck_resolved.json missing; run build_deck.py first", file=sys.stderr)
        return 2

    from playwright.sync_api import sync_playwright

    httpd = console_server._DupConsoleServer(("127.0.0.1", 0), console_server.ConsoleHandler)
    port = httpd.server_address[1]
    origin = f"http://127.0.0.1:{port}/"
    thread = threading.Thread(target=httpd.serve_forever, daemon=True)
    thread.start()

    page_errors: list[str] = []
    console_errors: list[str] = []
    http_errors: list[str] = []
    out = ROOT / "work" / "console_live_preview.png"
    out.parent.mkdir(parents=True, exist_ok=True)
    try:
        with sync_playwright() as p:
            browser = p.chromium.launch(headless=True)
            page = browser.new_page(viewport={"width": 1440, "height": 960})
            page.on("pageerror", lambda e: page_errors.append(str(e)))
            page.on("console", lambda m: console_errors.append(m.text) if m.type == "error" else None)
            page.on(
                "response",
                lambda r: http_errors.append(f"{r.status} {r.url}") if r.status >= 400 and r.url.startswith(origin) else None,
            )
            page.goto(origin, wait_until="networkidle", timeout=30000)
            page.locator("[data-tab='merge']").click()
            page.wait_for_timeout(400)
            page.locator("#livePreviewBtn").click()
            page.wait_for_function(
                """() => {
                    const h = document.getElementById('livePreviewHost');
                    return h && h.getBoundingClientRect().height > 200 && h.innerText.trim().length > 20;
                }""",
                timeout=25000,
            )
            page.wait_for_timeout(1200)
            panel = page.locator("#livePreviewPanel")
            panel.scroll_into_view_if_needed()
            panel.screenshot(path=str(out))
            box = page.locator("#livePreviewHost").bounding_box()
            msg = page.locator("#livePreviewMsg").inner_text().strip()
            browser.close()
    finally:
        httpd.shutdown()
        httpd.server_close()

    if page_errors:
        print(f"[preview-check] FAIL: page errors: {page_errors}", file=sys.stderr)
        return 1
    if http_errors:
        print(f"[preview-check] FAIL: console server returned errors: {http_errors[:10]}", file=sys.stderr)
        return 1
    if console_errors:
        print(f"[preview-check] FAIL: console errors: {console_errors[:5]}", file=sys.stderr)
        return 1
    if msg:
        print(f"[preview-check] FAIL: unexpected preview message: {msg!r}", file=sys.stderr)
        return 1
    if not box or box["width"] < 400 or box["height"] < 200:
        print(f"[preview-check] FAIL: preview box too small: {box}", file=sys.stderr)
        return 1
    print(
        f"[preview-check] PASS: {out} ({out.stat().st_size} bytes), box={int(box['width'])}x{int(box['height'])}, "
        "page_errors=0, console_errors=0, http_errors=0"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
