"""scripts/llm_client.py: one chat-completions call, typed errors, egress-guard refusals pass through."""

from __future__ import annotations

import io
import json
import sys
import unittest
import urllib.error
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))

import llm_client as lc  # noqa: E402
from secret_guard import EgressApprovalRequired  # noqa: E402

KEY = "TEST_PLACEHOLDER_NOT_A_KEY"
MSGS = [{"role": "user", "content": "hi"}]


class _Resp(io.BytesIO):
    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False


def _ok(content="hello", finish="stop"):
    body = {"model": "m-1", "choices": [{"message": {"content": content}, "finish_reason": finish}]}
    return _Resp(json.dumps(body).encode("utf-8"))


class ChatCompletionTests(unittest.TestCase):
    def _call(self, side_effect, **kw):
        with mock.patch.object(lc.urllib.request, "urlopen", side_effect=side_effect) as op:
            args = {"base_url": "https://api.example.com/v1/", "api_key": KEY, "model": "m", "messages": MSGS,
                    "timeout": 5.0, **kw}
            return lc.chat_completion(**args), op

    def test_success_builds_request_and_returns_first_choice(self) -> None:
        res, op = self._call(lambda req, timeout: _ok(), temperature=0.1, max_tokens=50, json_object=True,
                             user_agent="UA/1")
        self.assertEqual((res.content, res.finish_reason, res.model), ("hello", "stop", "m-1"))
        req = op.call_args.args[0]
        self.assertEqual(req.full_url, "https://api.example.com/v1/chat/completions")
        self.assertEqual(req.get_method(), "POST")
        self.assertEqual(req.get_header("Authorization"), f"Bearer {KEY}")
        self.assertEqual(req.get_header("User-agent"), "UA/1")
        body = json.loads(req.data)
        self.assertEqual(body["response_format"], {"type": "json_object"})
        self.assertEqual((body["temperature"], body["max_tokens"]), (0.1, 50))
        self.assertEqual(op.call_args.kwargs["timeout"], 5.0)

    def test_optional_fields_are_omitted(self) -> None:
        _, op = self._call(lambda req, timeout: _ok())
        body = json.loads(op.call_args.args[0].data)
        self.assertEqual(set(body), {"model", "messages"})

    def _err(self, exc):
        def raise_(req, timeout):
            raise exc
        with self.assertRaises(lc.LLMError) as ctx:
            self._call(raise_)
        return ctx.exception

    def test_http_error(self) -> None:
        err = self._err(urllib.error.HTTPError("u", 401, "Unauthorized", {}, io.BytesIO(b"secret body")))
        self.assertEqual((err.kind, err.status, str(err)), ("http", 401, "HTTP 401"))

    def test_network_errors(self) -> None:
        self.assertEqual(self._err(urllib.error.URLError("dns")).kind, "network")
        self.assertEqual(self._err(TimeoutError()).kind, "network")
        self.assertEqual(self._err(ConnectionResetError()).kind, "network")

    def test_bad_bodies(self) -> None:
        with self.assertRaises(lc.LLMError) as ctx:
            self._call(lambda req, timeout: _Resp(b"<html>"))
        self.assertEqual(ctx.exception.kind, "invalid_json")
        with self.assertRaises(lc.LLMError) as ctx:
            self._call(lambda req, timeout: _Resp(b'{"choices": []}'))
        self.assertEqual(ctx.exception.kind, "no_choices")

    def test_missing_content_is_empty_string(self) -> None:
        res, _ = self._call(lambda req, timeout: _Resp(b'{"choices": [{"message": {}}]}'))
        self.assertEqual(res.content, "")

    def test_egress_guard_refusal_passes_through_unchanged(self) -> None:
        def refuse(req, timeout):
            raise EgressApprovalRequired("approval needed for api.example.com")
        with self.assertRaises(EgressApprovalRequired):
            self._call(refuse)

    def test_key_never_in_error_text(self) -> None:
        for exc in (urllib.error.URLError(f"bad {KEY}"), TimeoutError(KEY)):
            self.assertNotIn(KEY, str(self._err(exc)))

    def test_plain_http_only_for_loopback(self) -> None:
        with self.assertRaises(lc.LLMError) as ctx:
            self._call(lambda req, timeout: _ok(), base_url="http://api.example.com/v1")
        self.assertEqual(ctx.exception.kind, "config")
        res, _ = self._call(lambda req, timeout: _ok(), base_url="http://127.0.0.1:11434/v1")
        self.assertEqual(res.content, "hello")

    def test_missing_key_refused_before_network(self) -> None:
        with mock.patch.object(lc.urllib.request, "urlopen") as op:
            with self.assertRaises(lc.LLMError) as ctx:
                lc.chat_completion(base_url="https://x.example/v1", api_key="", model="m", messages=MSGS, timeout=1)
        self.assertEqual(ctx.exception.kind, "config")
        op.assert_not_called()


class StripFencesTests(unittest.TestCase):
    def test_fences(self) -> None:
        self.assertEqual(lc.strip_code_fences('```json\n{"a": 1}\n```'), '{"a": 1}')
        self.assertEqual(lc.strip_code_fences('```\n{"a": 1}\n```'), '{"a": 1}')
        self.assertEqual(lc.strip_code_fences(' {"a": 1} '), '{"a": 1}')


if __name__ == "__main__":
    unittest.main()
