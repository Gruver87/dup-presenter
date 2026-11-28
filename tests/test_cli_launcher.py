"""`dup_presenter.cli` launcher: checkout lookup is fail-closed and matches the server.json contract."""

from __future__ import annotations

import json
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from dup_presenter import cli  # noqa: E402


class TestScriptsDirLookup(unittest.TestCase):
    def test_env_home_pointing_to_checkout_is_used(self) -> None:
        with mock.patch.dict(os.environ, {"DUP_PRESENTER_HOME": str(ROOT)}):
            self.assertEqual(cli._scripts_dir(), (ROOT / "scripts").resolve())

    def test_invalid_env_home_refuses_without_falling_through(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            # cwd has a valid scripts/ (the repo), but an explicit wrong env must still refuse.
            with mock.patch.dict(os.environ, {"DUP_PRESENTER_HOME": tmp}), mock.patch.object(
                Path, "cwd", return_value=ROOT
            ):
                with self.assertRaises(SystemExit) as ctx:
                    cli._scripts_dir()
        self.assertIn("is not a dup-presenter checkout", str(ctx.exception))

    def test_in_tree_install_finds_checkout_without_env(self) -> None:
        env = {k: v for k, v in os.environ.items() if k != "DUP_PRESENTER_HOME"}
        with mock.patch.dict(os.environ, env, clear=True):
            self.assertEqual(cli._scripts_dir(), ROOT / "scripts")

    def test_no_checkout_anywhere_refuses_with_clone_hint(self) -> None:
        env = {k: v for k, v in os.environ.items() if k != "DUP_PRESENTER_HOME"}
        with tempfile.TemporaryDirectory() as tmp:
            fake_pkg = Path(tmp) / "site-packages" / "dup_presenter" / "cli.py"
            with mock.patch.dict(os.environ, env, clear=True), mock.patch.object(
                cli, "__file__", str(fake_pkg)
            ), mock.patch.object(Path, "cwd", return_value=Path(tmp)):
                with self.assertRaises(SystemExit) as ctx:
                    cli._scripts_dir()
        msg = str(ctx.exception)
        self.assertIn("does not bundle", msg)
        self.assertIn("https://github.com/Gruver87/dup-presenter", msg)


class TestServerJsonLauncherContract(unittest.TestCase):
    def test_dup_presenter_home_is_required_for_pypi_package(self) -> None:
        manifest = json.loads((ROOT / "server.json").read_text(encoding="utf-8"))
        pypi = next(p for p in manifest["packages"] if p["registryType"] == "pypi")
        env = {e["name"]: e for e in pypi["environmentVariables"]}
        self.assertTrue(env["DUP_PRESENTER_HOME"]["isRequired"])
        self.assertFalse(env["DUP_PRESENTER_HOME"]["isSecret"])
        self.assertTrue(env["OPENAI_API_KEY"]["isSecret"])
        self.assertTrue(env["ELEVENLABS_API_KEY"]["isSecret"])


if __name__ == "__main__":
    unittest.main()
