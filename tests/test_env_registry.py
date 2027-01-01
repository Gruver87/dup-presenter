"""Environment registry: completeness against shipped code, validators, and value-free reports."""

from __future__ import annotations

import json
import os
import re
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))

import env_registry as er  # noqa: E402

# String literals shaped like env names that are not environment variables.
NOT_ENV = {
    "DUP_LLM_OR_DEEPSEEK",  # task_router capability label
    "DUP_EGRESS_APPROVALS_HMAC_KEY",  # Credential Manager entry only, never read from env
    "DEMO_KEY",  # api.data.gov public demo key value
    "NO_TOKEN",  # worker_mesh status value
}

_NAME = r"[\"']([A-Z][A-Z0-9_]{2,})[\"']"
_DIRECT_READS = [
    re.compile(r"os\.environ\.get\(\s*" + _NAME),
    re.compile(r"os\.getenv\(\s*" + _NAME),
    re.compile(r"os\.environ\[\s*" + _NAME),
    re.compile(r"os\.environ\.setdefault\(\s*" + _NAME),
    re.compile(_NAME + r"\s+in\s+os\.environ"),
    re.compile(r"process\.env\.([A-Z][A-Z0-9_]{2,})"),
]
_ENV_LIKE_LITERAL = re.compile(
    r"[\"'](DUP_[A-Z0-9_]{3,}|[A-Z][A-Z0-9]*_(?:API_KEY|API_SECRET|TOKEN|KEY|SECRET|BASE_URL|MODEL|HOST|URL))[\"']"
)


def _git_tracked() -> set[str]:
    """CI checks out committed files only. Untracked WIP must not change this gate."""
    proc = subprocess.run(
        ["git", "-C", str(ROOT), "ls-files", "-z", "--", "scripts", "dup_presenter"],
        check=True,
        capture_output=True,
    )
    return {rel for rel in proc.stdout.decode("utf-8").split("\0") if rel}


def _shipped_sources() -> list[Path]:
    tracked = _git_tracked()
    out = []
    for p in sorted((ROOT / "scripts").rglob("*")):
        rel = p.relative_to(ROOT).as_posix()
        if p.suffix not in {".py", ".mjs"} or rel.startswith(("scripts/_", "scripts/experiments/")):
            continue
        if rel not in tracked:
            continue
        out.append(p)
    out.extend(
        p for p in sorted((ROOT / "dup_presenter").rglob("*.py"))
        if p.relative_to(ROOT).as_posix() in tracked
    )
    return [p for p in out if p.name != "env_registry.py"]


def _scan() -> tuple[set[str], set[str], str]:
    direct: set[str] = set()
    literal: set[str] = set()
    blob = []
    for p in _shipped_sources():
        text = p.read_text(encoding="utf-8", errors="ignore")
        blob.append(text)
        for pat in _DIRECT_READS:
            direct.update(m.group(1) for m in pat.finditer(text))
        literal.update(m.group(1) for m in _ENV_LIKE_LITERAL.finditer(text))
    return direct, literal, "\n".join(blob)


class RegistryCompletenessTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.direct, cls.literal, cls.blob = _scan()

    def test_every_directly_read_variable_is_registered(self) -> None:
        missing = sorted(self.direct - set(er.BY_NAME) - NOT_ENV - {"NODE_ENV"})
        self.assertEqual(missing, [], "add these to scripts/env_registry.py REGISTRY")

    def test_every_env_like_literal_is_registered_or_explained(self) -> None:
        missing = sorted(self.literal - set(er.BY_NAME) - NOT_ENV)
        self.assertEqual(missing, [], "register these or add them to NOT_ENV with a reason")

    def test_every_registered_name_is_still_used(self) -> None:
        stale = sorted(n for n in er.BY_NAME if not re.search(rf"[\"'.]{n}\b", self.blob))
        self.assertEqual(stale, [], "remove these from the registry or restore their use")

    def test_registry_is_well_formed(self) -> None:
        self.assertEqual(len(er.BY_NAME), len(er.REGISTRY), "duplicate names")
        for var in er.REGISTRY:
            with self.subTest(name=var.name):
                self.assertIn(var.kind, er.KINDS)
                self.assertIn(var.on_invalid, {"refuse", "ignore"})
                self.assertTrue(var.purpose)
                if var.kind in {"choice", "csv_choice"}:
                    self.assertTrue(var.choices)


class ValidatorTests(unittest.TestCase):
    def _issues(self, env: dict[str, str]) -> dict[str, list[dict]]:
        out: dict[str, list[dict]] = {}
        for i in er.check_environment(env)["issues"]:
            out.setdefault(i["name"], []).append(i)
        return out

    def test_clean_environment_has_no_issues(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            exe = Path(td) / "blender.exe"
            exe.write_bytes(b"")
            env = {
                "DUP_LLM_API_KEY": "sk-abcdef1234567890",
                "DUP_LLM_BASE_URL": "https://api.deepseek.com",
                "OLLAMA_HOST": "http://127.0.0.1:11434",
                "DUP_IDEA_TIMEOUT_SEC": "120",
                "DUP_CINEMA_DAILY_CREDITS": "unlimited",
                "DUP_HW_ACCEL": "QSV",
                "DUP_REMOTION_CONCURRENCY": "4",
                "DUP_BLENDER_BIN": str(exe),
                "DUP_WORKSPACE_ROOTS": td,
                "MULTI_AGENT_MODELS": "deepseek, ollama",
                "DUP_ALLOWED_DOMAINS": "example.org,cdn.example.com",
                "DUP_CONSOLE_BIND": "127.0.0.1",
                "DUP_OPEN_READ": "0",
                "TIKTOK_PRIVACY_LEVEL": "SELF_ONLY",
                "LOCALAPPDATA": "anything",
            }
            report = er.check_environment(env)
        self.assertEqual(report["issues"], [])
        self.assertTrue(report["ok"])

    def test_values_the_code_refuses_are_errors(self) -> None:
        issues = self._issues({
            "DUP_IDEA_TIMEOUT_SEC": "0",
            "DUP_LLM_BASE_URL": "http://api.deepseek.com",
            "DUP_COMFYUI_URL": "127.0.0.1:8188",
            "DUP_CINEMA_DAILY_CREDITS": "-5",
            "MULTI_AGENT_JUDGE": "grok",
            "MULTI_AGENT_MODELS": "deepseek,claude",
            "DUP_BLENDER_BIN": str(ROOT / "no-such-blender.exe"),
            "DUP_CONSOLE_BIND": "not-an-ip",
        })
        for name in ("DUP_IDEA_TIMEOUT_SEC", "DUP_LLM_BASE_URL", "DUP_COMFYUI_URL", "DUP_CINEMA_DAILY_CREDITS",
                     "MULTI_AGENT_JUDGE", "MULTI_AGENT_MODELS", "DUP_BLENDER_BIN", "DUP_CONSOLE_BIND"):
            with self.subTest(name=name):
                self.assertEqual(issues[name][0]["severity"], "error")

    def test_values_the_code_ignores_are_warnings_that_say_so(self) -> None:
        issues = self._issues({"DUP_HW_ACCEL": "nvenc", "WORKER_ALLOW_CPU": "true", "DUP_REMOTION_CONCURRENCY": "lots"})
        for name in ("DUP_HW_ACCEL", "WORKER_ALLOW_CPU", "DUP_REMOTION_CONCURRENCY"):
            with self.subTest(name=name):
                self.assertEqual(issues[name][0]["severity"], "warning")
                self.assertIn("ignores", issues[name][0]["effect"])
        self.assertIn("treated as off", issues["WORKER_ALLOW_CPU"][0]["problem"])

    def test_secret_paste_mistakes_are_caught(self) -> None:
        issues = self._issues({
            "FAL_KEY": '"abc123def456"',
            "TRIPO_API_KEY": "abc 123",
            "PEXELS_API_KEY": "your_key_here",
            "SERPER_API_KEY": "TEST_PLACEHOLDER_NOT_A_KEY",
        })
        self.assertIn("quotes", issues["FAL_KEY"][0]["problem"])
        self.assertIn("whitespace", issues["TRIPO_API_KEY"][0]["problem"])
        self.assertIn("placeholder", issues["PEXELS_API_KEY"][0]["problem"])
        self.assertIn("placeholder", issues["SERPER_API_KEY"][0]["problem"])

    def test_unknown_dup_name_gets_a_typo_hint(self) -> None:
        issues = self._issues({"DUP_LLM_APIKEY": "x"})
        self.assertIn("did you mean DUP_LLM_API_KEY?", issues["DUP_LLM_APIKEY"][0]["problem"])

    def test_cross_checks(self) -> None:
        issues = self._issues({"DUP_CONSOLE_BIND": "0.0.0.0", "DUP_WORKER_TOKEN": "tok-123456", "DUP_SPACE_USE_HF_TOKEN": "1"})
        self.assertIn("ALLOW_LAN", issues["DUP_CONSOLE_BIND"][0]["problem"])
        self.assertIn("DUP_WORKER_URL", issues["DUP_WORKER_TOKEN"][0]["problem"])
        self.assertIn("HF_TOKEN", issues["DUP_SPACE_USE_HF_TOKEN"][0]["problem"])
        lan_ok = self._issues({"DUP_CONSOLE_BIND": "0.0.0.0", "DUP_CONSOLE_ALLOW_LAN": "1"})
        self.assertNotIn("DUP_CONSOLE_BIND", lan_ok)


class ReportPrivacyTests(unittest.TestCase):
    def test_report_never_contains_values(self) -> None:
        env = {
            "DUP_LLM_API_KEY": '"SECRETVALUE-QQQ-1"',
            "HF_TOKEN": "SECRETVALUE-QQQ-2 x",
            "DUP_LLM_BASE_URL": "ftp://SECRETVALUE-QQQ-3.example",
            "DUP_ALLOWED_DOMAINS": "https://SECRETVALUE-QQQ-4.example/path",
            "DUP_CONSOLE_BIND": "SECRETVALUE-QQQ-5",
            "DUP_IDEA_TIMEOUT_SEC": "SECRETVALUE-QQQ-6",
        }
        report = er.check_environment(env)
        text = json.dumps(report) + er.format_report(report, show_all=True)
        self.assertGreaterEqual(report["errors"], 4)
        self.assertNotIn("SECRETVALUE", text)


class CliTests(unittest.TestCase):
    def _run(self, extra: dict[str, str]) -> subprocess.CompletedProcess:
        env = {k: v for k, v in os.environ.items() if not k.startswith("DUP_") and k not in er.BY_NAME}
        env.update({k: os.environ[k] for k in ("SYSTEMROOT", "PATH") if k in os.environ})
        env.update(extra)
        return subprocess.run([sys.executable, str(ROOT / "scripts" / "env_registry.py")], env=env,
                              capture_output=True, text=True, timeout=60, check=False)

    def test_exit_codes(self) -> None:
        clean = self._run({})
        self.assertEqual(clean.returncode, 0, clean.stdout + clean.stderr)
        bad = self._run({"DUP_IDEA_TIMEOUT_SEC": "abc"})
        self.assertEqual(bad.returncode, 1)
        self.assertIn("[error] DUP_IDEA_TIMEOUT_SEC", bad.stdout)
        self.assertNotIn("abc", bad.stdout.replace("DUP_", ""))


if __name__ == "__main__":
    unittest.main()
