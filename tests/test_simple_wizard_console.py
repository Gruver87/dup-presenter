from __future__ import annotations

import http.client
import json
import sys
import threading
import unittest
from pathlib import Path
from http.server import ThreadingHTTPServer

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))

import console_server  # noqa: E402


class SimpleWizardConsoleSmokeTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.server = ThreadingHTTPServer(("127.0.0.1", 0), console_server.ConsoleHandler)
        cls.port = cls.server.server_address[1]
        cls.thread = threading.Thread(target=cls.server.serve_forever, daemon=True)
        cls.thread.start()

    @classmethod
    def tearDownClass(cls) -> None:
        cls.server.shutdown()
        cls.server.server_close()
        cls.thread.join(timeout=3)

    def request(self, method: str, path: str, body: dict | None = None):
        conn = http.client.HTTPConnection("127.0.0.1", self.port, timeout=20)
        try:
            payload = json.dumps(body).encode("utf-8") if body is not None else None
            headers = {"Content-Type": "application/json"} if body is not None else {}
            conn.request(method, path, body=payload, headers=headers)
            response = conn.getresponse()
            raw = response.read()
            return response.status, response.getheader("Content-Type", ""), raw
        finally:
            conn.close()

    def test_default_page_contains_simple_wizard_and_pro_switch(self) -> None:
        status, content_type, raw = self.request("GET", "/")
        html = raw.decode("utf-8")
        self.assertEqual(status, 200)
        self.assertIn("text/html", content_type)
        self.assertIn('class="simple-mode"', html)
        self.assertIn('id="wizardStep1"', html)
        self.assertIn('id="wizardStep2"', html)
        self.assertIn('id="wizardStep3"', html)
        self.assertIn('id="wizardBuildDetail"', html)
        self.assertIn('id="wizardSourceMsg"', html)
        self.assertIn('id="wizardEnvStatus"', html)
        self.assertIn('id="wizardEnvBtn"', html)
        self.assertIn('id="studioStatusBar"', html)
        self.assertIn('id="wizardCreateNewBtn"', html)
        self.assertIn('id="wizardPresetBtn"', html)
        self.assertIn("ru-quickstart", html)
        self.assertIn('data-help-goto="help"', html)
        self.assertIn("Pro / Engineer", html)
        power_js = (ROOT / "scripts" / "console_static" / "power_ui.js").read_text(encoding="utf-8")
        self.assertIn("applyInternet", power_js)
        self.assertIn("internet_state", power_js)
        app_js = (ROOT / "scripts" / "console_static" / "console_app.js").read_text(encoding="utf-8")
        self.assertIn("rememberCurrentSlug", app_js)
        self.assertNotIn('["dup-presenter"]', app_js)

    def test_env_doctor_reports_required_nodes(self) -> None:
        status, content_type, raw = self.request("GET", "/api/env/doctor?smoke=0")
        payload = json.loads(raw)
        self.assertEqual(status, 200)
        self.assertIn("application/json", content_type)
        self.assertFalse(payload["ready"])
        ids = [node["id"] for node in payload["nodes"]]
        self.assertEqual(ids[:5], ["ollama_model", "node_remotion", "ffmpeg", "tts", "playwright"])
        self.assertIn("faster_whisper", ids)

    def test_composition_has_no_gray_solid_overlay(self) -> None:
        source = (ROOT / "src" / "Composition.tsx").read_text(encoding="utf-8")
        self.assertNotIn('color="gray"', source)
        self.assertNotIn("<Solid", source)

    def test_local_planner_prefers_installed_qwen_when_dup_presenter_missing(self) -> None:
        from env_doctor import pick_local_planner

        picked = pick_local_planner(["qwen2.5:14b", "qwen2.5:7b"])
        self.assertTrue(picked["ok"])
        self.assertEqual(picked["mode"], "ollama")
        self.assertEqual(picked["model"], "qwen2.5:7b")

    def test_wizard_reuses_existing_topic_deck(self) -> None:
        from director_engine import ARCHETYPES
        from idea_engine import slugify_topic

        topic = "Короткий ролик про локальную студию DUP Presenter"
        slug = slugify_topic(f"{topic}-{ARCHETYPES['storytelling']['genre']}")
        deck_path = ROOT / "decks" / f"{slug}.json"
        if not deck_path.is_file():
            self.skipTest("existing wizard deck is not on disk")
        status, _, raw = self.request(
            "POST",
            "/api/wizard/draft",
            {"topic": topic, "archetype": "storytelling", "aspect": "16:9", "lang": "ru", "speaker": "eugene"},
        )
        payload = json.loads(raw)
        self.assertEqual(status, 200)
        self.assertTrue(payload["ok"])
        self.assertTrue(payload["reused"])
        self.assertEqual(payload["slug"], slug)
        self.assertEqual(payload["source"], "existing")

    def test_wizard_api_rejects_unknown_archtype(self) -> None:
        status, content_type, raw = self.request("POST", "/api/wizard/draft", {"topic": "demo", "archetype": "unknown"})
        self.assertEqual(status, 400)
        self.assertIn("application/json", content_type)
        self.assertFalse(json.loads(raw)["ok"])

    def test_wizard_render_refuses_missing_deck(self) -> None:
        status, _, raw = self.request("POST", "/api/wizard/render", {"slug": "wizard-missing-test"})
        self.assertEqual(status, 404)
        self.assertFalse(json.loads(raw)["ok"])

    def test_qa_uses_this_slug_resolved_deck(self) -> None:
        from console_context import CTX
        from console_routes_deck import _resolved_for_qa

        slug = "korotkiy-rolik-pro-lokalnuyu-studiyu-dup-presenter-cas"
        resolved_path = ROOT / "src" / "generated" / "resolved" / f"{slug}.json"
        if not resolved_path.is_file():
            self.skipTest("per-slug resolved deck is not on disk")
        resolved = _resolved_for_qa(CTX, slug)
        self.assertIsNotNone(resolved)
        self.assertEqual(resolved["slug"], slug)
        self.assertEqual(resolved["width"], 1920)
        self.assertEqual(resolved["height"], 1080)
        self.assertGreater(float(resolved["total_seconds"]), 4.0)
        foreign = _resolved_for_qa(CTX, "live-synth")
        if foreign is not None:
            self.assertEqual(foreign["slug"], "live-synth")


if __name__ == "__main__":
    unittest.main()
