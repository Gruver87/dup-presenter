from __future__ import annotations

import io
import json
import os
import sys
import tempfile
import unittest
import urllib.error
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

import skeleton_cinema_director as scd  # noqa: E402

FAKE_ENV = {
    "DUP_LLM_API_KEY": "TEST_PLACEHOLDER_NOT_A_KEY",
    "DUP_LLM_BASE_URL": "https://api.deepseek.com",
    "DUP_LLM_MODEL": "deepseek-chat",
}
CLEAR_KEYS = ("DUP_LLM_API_KEY", "DEEPSEEK_API_KEY", "OPENAI_API_KEY")


class _Resp(io.BytesIO):
    def __enter__(self):
        return self

    def __exit__(self, *exc):
        self.close()
        return False


def _chat_body(content: str) -> _Resp:
    payload = {"model": "deepseek-chat", "choices": [{"message": {"content": content}, "finish_reason": "stop"}]}
    return _Resp(json.dumps(payload).encode("utf-8"))


def _plan(n: int = 5) -> dict:
    return {"title_ru": "T", "shots": [{"plate": "L4_beauty.png", "vo_ru": f"v{i}"} for i in range(n)]}


class ChatDeepseekTests(unittest.TestCase):
    def test_success_sends_system_and_prompt(self):
        seen: dict = {}

        def fake_urlopen(req, timeout=None):
            seen["url"] = req.full_url
            seen["timeout"] = timeout
            seen["body"] = json.loads(req.data.decode("utf-8"))
            return _chat_body('{"shots": []}')

        with mock.patch.dict(os.environ, FAKE_ENV), mock.patch("llm_client.urllib.request.urlopen", fake_urlopen):
            content, model = scd.chat_deepseek("PROMPT-X")
        self.assertEqual(content, '{"shots": []}')
        self.assertEqual(model, "deepseek-chat")
        self.assertTrue(seen["url"].endswith("/chat/completions"))
        self.assertEqual(seen["timeout"], 120)
        self.assertEqual(seen["body"]["max_tokens"], 3500)
        self.assertEqual(seen["body"]["messages"][0], {"role": "system", "content": scd.SYSTEM})
        self.assertEqual(seen["body"]["messages"][1]["content"], "PROMPT-X")

    def test_missing_key_is_director_error(self):
        env = {k: v for k, v in os.environ.items() if k not in CLEAR_KEYS}
        with mock.patch.dict(os.environ, env, clear=True):
            with self.assertRaisesRegex(scd.DirectorError, "missing DUP_LLM_API_KEY"):
                scd.chat_deepseek("p")

    def test_http_error_is_director_error(self):
        err = urllib.error.HTTPError("https://api.deepseek.com/chat/completions", 401, "no", {}, io.BytesIO(b""))
        with mock.patch.dict(os.environ, FAKE_ENV), mock.patch("llm_client.urllib.request.urlopen", side_effect=err):
            with self.assertRaisesRegex(scd.DirectorError, "HTTP 401") as ctx:
                scd.chat_deepseek("p")
        self.assertNotIn("TEST_PLACEHOLDER_NOT_A_KEY", str(ctx.exception))

    def test_empty_content_is_director_error(self):
        with mock.patch.dict(os.environ, FAKE_ENV), mock.patch(
            "llm_client.urllib.request.urlopen", return_value=_chat_body("   ")
        ):
            with self.assertRaisesRegex(scd.DirectorError, "empty content"):
                scd.chat_deepseek("p")


class ArtDirectTests(unittest.TestCase):
    def setUp(self):
        ok_plates = [{"file": "L4_beauty.png", "path": "x", "bytes": 1, "ok": True}]
        patches = [
            mock.patch.object(scd, "_plates", return_value=ok_plates),
            mock.patch.object(scd, "_control_pack", return_value={"ready": True, "passes": []}),
            mock.patch.object(scd, "resolve_plate_name", side_effect=lambda raw, **_: str(raw)),
        ]
        for p in patches:
            p.start()
            self.addCleanup(p.stop)

    def test_auto_falls_back_to_cloud_when_ollama_offline(self):
        fenced = "```json\n" + json.dumps(_plan()) + "\n```"
        with mock.patch.object(scd, "chat_ollama", side_effect=scd.DirectorError("offline")), mock.patch.object(
            scd, "chat_deepseek", return_value=(fenced, "deepseek-chat")
        ), mock.patch("builtins.print"):
            plan = scd.art_direct("auto")
        self.assertEqual(plan["llm_backend"], "deepseek")
        self.assertEqual(plan["llm_model"], "deepseek-chat")
        self.assertEqual(plan["schema"], "dup-skeleton-cinema/2")
        self.assertEqual(len(plan["shots"]), 5)

    def test_cloud_error_is_not_swallowed(self):
        with mock.patch.object(scd, "chat_deepseek", side_effect=scd.DirectorError("cloud LLM request failed: HTTP 500")):
            with self.assertRaisesRegex(scd.DirectorError, "HTTP 500"):
                scd.art_direct("deepseek")

    def test_too_few_shots_rejected(self):
        with mock.patch.object(scd, "chat_deepseek", return_value=(json.dumps(_plan(3)), "m")):
            with self.assertRaisesRegex(scd.DirectorError, "5 shots"):
                scd.art_direct("deepseek")

    def test_non_json_rejected(self):
        with mock.patch.object(scd, "chat_deepseek", return_value=("not json", "m")):
            with self.assertRaisesRegex(scd.DirectorError, "JSON parse failed"):
                scd.art_direct("cloud")

    def test_unknown_backend_rejected(self):
        with self.assertRaisesRegex(scd.DirectorError, "unknown --llm"):
            scd.art_direct("grok")


class ResolvePlateTests(unittest.TestCase):
    def test_enum_and_fallback(self):
        with tempfile.TemporaryDirectory() as td:
            layers = Path(td)
            (layers / "L2_metal.png").write_bytes(b"x")
            with mock.patch.object(scd, "LAYERS_DIR", layers):
                self.assertEqual(scd.resolve_plate_name("L0|L2_metal.png"), "L2_metal.png")
                self.assertEqual(scd.resolve_plate_name("nonsense"), "L2_metal.png")
            with mock.patch.object(scd, "LAYERS_DIR", layers / "empty"):
                with self.assertRaises(scd.DirectorError):
                    scd.resolve_plate_name("L4_beauty.png")


if __name__ == "__main__":
    unittest.main()
