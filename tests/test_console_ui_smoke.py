"""Browser smoke for the local console UI: every tab opens without a JavaScript error or a 5xx answer.

Starts the real console handler on a free loopback port and drives headless Chromium through all
tabs (01..08) in RU and EN. POST/PUT/DELETE are answered with a mock (nothing is rendered or written)
and any request that leaves 127.0.0.1 is aborted, so the smoke is offline. GET requests go to the
real server. Skipped only when Playwright's Chromium is not installed in this environment.
"""

from __future__ import annotations

import json
import re
import sys
import threading
import unittest
from pathlib import Path
from urllib.parse import urlparse

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))

import console_server  # noqa: E402

UI_HTML = ROOT / "scripts" / "console_ui.html"
LANG_KEY = "dup_presenter_ui_lang"
NAV_FIRST = {"ru": "01 · Новый ролик", "en": "01 · New Video"}
MOCK_BODY = json.dumps({"ok": True, "mocked": True, "items": [], "jobs": [], "warnings": [], "errors": []})


def _tabs() -> list[str]:
    html = UI_HTML.read_text(encoding="utf-8")
    return re.findall(r'<button[^>]*\sdata-tab="([a-z0-9]+)"', html)


class ConsoleUiSmokeTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        try:
            from playwright.sync_api import sync_playwright
        except ImportError as exc:
            raise unittest.SkipTest(f"playwright not installed: {exc}")
        cls.httpd = console_server._DupConsoleServer(("127.0.0.1", 0), console_server.ConsoleHandler)
        cls.port = cls.httpd.server_address[1]
        threading.Thread(target=cls.httpd.serve_forever, daemon=True).start()
        cls.pw = sync_playwright().start()
        try:
            cls.browser = cls.pw.chromium.launch(headless=True)
        except Exception as exc:
            cls.pw.stop()
            cls.httpd.shutdown()
            cls.httpd.server_close()
            if "Executable doesn't exist" in str(exc):
                raise unittest.SkipTest(f"Playwright Chromium not installed: {exc}")
            raise

    @classmethod
    def tearDownClass(cls) -> None:
        cls.browser.close()
        cls.pw.stop()
        cls.httpd.shutdown()
        cls.httpd.server_close()

    def test_tab_list_matches_sections(self) -> None:
        html = UI_HTML.read_text(encoding="utf-8")
        tabs = _tabs()
        self.assertGreaterEqual(len(tabs), 8)
        for tab in tabs:
            self.assertIn(f'id="tab-{tab}"', html, f"tab button {tab!r} has no section")

    def _walk(self, lang: str) -> dict:
        page_errors: list[str] = []
        console_errors: list[str] = []
        server_errors: list[str] = []
        blocked: list[str] = []
        context = self.browser.new_context(viewport={"width": 1600, "height": 1000})
        context.add_init_script(f"localStorage.setItem('{LANG_KEY}', '{lang}');")
        page = context.new_page()

        def on_route(route) -> None:
            req = route.request
            host = urlparse(req.url).hostname or ""
            if host not in {"127.0.0.1", "localhost"}:
                blocked.append(req.url)
                route.abort()
                return
            if req.method != "GET":
                route.fulfill(status=200, content_type="application/json", body=MOCK_BODY)
                return
            route.continue_()

        page.route("**/*", on_route)
        page.on("pageerror", lambda exc: page_errors.append(str(exc)))
        page.on("console", lambda msg: console_errors.append(msg.text) if msg.type == "error" else None)
        page.on("response", lambda r: server_errors.append(f"{r.status} {r.url}") if r.status >= 500 else None)
        try:
            page.goto(f"http://127.0.0.1:{self.port}/", wait_until="load")
            page.wait_for_timeout(800)
            page.click("#proModeBtn")
            page.wait_for_timeout(300)
            ui_lang = page.evaluate("document.documentElement.lang")
            nav_first = page.locator('[data-tab="new"]').inner_text().strip()
            opened = []
            for tab in _tabs():
                page.click(f'[data-tab="{tab}"]')
                page.wait_for_timeout(500)
                visible = page.locator(f"#tab-{tab}").is_visible()
                opened.append((tab, visible))
        finally:
            context.close()
        # Missing optional resources (404 for a not-yet-built preview) are logged by Chromium as console
        # errors with this prefix; they are judged by status above (only 5xx fails), not here.
        js_errors = [m for m in console_errors if not m.startswith("Failed to load resource")]
        return {"page_errors": page_errors, "js_errors": js_errors, "server_errors": server_errors,
                "opened": opened, "blocked": blocked, "ui_lang": ui_lang, "nav_first": nav_first}

    def test_every_tab_opens_without_errors(self) -> None:
        for lang in ("ru", "en"):
            with self.subTest(lang=lang):
                res = self._walk(lang)
                self.assertEqual(res["ui_lang"], lang)
                self.assertEqual(res["nav_first"], NAV_FIRST[lang])
                hidden = [t for t, vis in res["opened"] if not vis]
                self.assertEqual(hidden, [], f"tabs did not become visible: {hidden}")
                self.assertEqual(res["page_errors"], [], f"uncaught JS errors: {res['page_errors']}")
                self.assertEqual(res["js_errors"], [], f"console errors: {res['js_errors']}")
                self.assertEqual(res["server_errors"], [], f"5xx answers: {res['server_errors']}")


if __name__ == "__main__":
    unittest.main()
