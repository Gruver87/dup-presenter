"""Qwen OpenAI-compatible routing and host binding. Keys in tests are placeholders."""

from __future__ import annotations

import os
import sys
import tempfile
import unittest
import urllib.request
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))

import idea_engine  # noqa: E402
import secret_guard  # noqa: E402

QWEN_HOST = "token-plan.ap-southeast-1.maas.aliyuncs.com"
PLACEHOLDER = "TEST_PLACEHOLDER_NOT_A_KEY"
TEST_MAC_KEY = b"\x11" * 32
_KEY_PATCH = mock.patch.object(secret_guard, "_approval_mac_key", lambda create: TEST_MAC_KEY)


def setUpModule() -> None:
    _KEY_PATCH.start()


def tearDownModule() -> None:
    _KEY_PATCH.stop()


class QwenRouteTests(unittest.TestCase):
    def test_openai_provider_uses_openai_base_url_not_deepseek(self) -> None:
        seen: dict[str, str] = {}

        def fake_chat(label, base_url, api_key, model, system_prompt, user_prompt, max_tokens):
            seen["base"] = base_url
            seen["model"] = model
            seen["key_set"] = "yes" if api_key == PLACEHOLDER else "no"
            return '{"ok": true}'

        env = {
            "OPENAI_API_KEY": PLACEHOLDER,
            "OPENAI_BASE_URL": f"https://{QWEN_HOST}/compatible-mode/v1",
            "OPENAI_MODEL": "qwen4-max",
            "DUP_LLM_BASE_URL": "https://api.deepseek.com/v1",
            "DUP_LLM_MODEL": "deepseek-chat",
            "DUP_LLM_API_KEY": "TEST_PLACEHOLDER_DEEPSEEK_KEY",
        }
        with mock.patch.dict(os.environ, env, clear=False), mock.patch.object(
            idea_engine, "_cloud_chat_content", side_effect=fake_chat
        ):
            out = idea_engine.call_llm_json("openai", "sys", "user")
        self.assertEqual(out, {"ok": True})
        self.assertEqual(seen["base"], f"https://{QWEN_HOST}/compatible-mode/v1")
        self.assertEqual(seen["model"], "qwen4-max")
        self.assertEqual(seen["key_set"], "yes")

    def test_openai_key_may_reach_configured_qwen_host(self) -> None:
        td = tempfile.TemporaryDirectory()
        self.addCleanup(td.cleanup)
        env = {
            "OPENAI_API_KEY": PLACEHOLDER,
            "OPENAI_BASE_URL": f"https://{QWEN_HOST}/compatible-mode/v1",
        }
        with mock.patch.object(secret_guard, "APPROVALS_FILE", Path(td.name) / "egress.json"), mock.patch.dict(
            os.environ, env, clear=False
        ):
            secret_guard.grant_egress_approval(QWEN_HOST, ttl_min=5, uses=2, confirm_text=f"APPROVE {QWEN_HOST}")
            req = urllib.request.Request(
                f"https://{QWEN_HOST}/compatible-mode/v1/chat/completions",
                data=b"{}",
                headers={"Authorization": f"Bearer {PLACEHOLDER}"},
                method="POST",
            )
            secret_guard.inspect_outbound_request(req)

    def test_openai_key_still_refused_on_deepseek_host(self) -> None:
        td = tempfile.TemporaryDirectory()
        self.addCleanup(td.cleanup)
        env = {
            "OPENAI_API_KEY": PLACEHOLDER,
            "OPENAI_BASE_URL": f"https://{QWEN_HOST}/compatible-mode/v1",
            "DUP_LLM_API_KEY": "TEST_PLACEHOLDER_DEEPSEEK_KEY",
            "DUP_LLM_BASE_URL": "https://api.deepseek.com/v1",
        }
        with mock.patch.object(secret_guard, "APPROVALS_FILE", Path(td.name) / "egress.json"), mock.patch.dict(
            os.environ, env, clear=False
        ):
            secret_guard.grant_egress_approval(
                "api.deepseek.com", ttl_min=5, uses=2, confirm_text="APPROVE api.deepseek.com"
            )
            req = urllib.request.Request(
                "https://api.deepseek.com/v1/chat/completions",
                data=b"{}",
                headers={"Authorization": f"Bearer {PLACEHOLDER}"},
                method="POST",
            )
            with self.assertRaises(secret_guard.SecretLeakError):
                secret_guard.inspect_outbound_request(req)


if __name__ == "__main__":
    unittest.main()
