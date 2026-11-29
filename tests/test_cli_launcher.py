"""`dup_presenter.cli` launcher: checkout lookup, first-run bundle sync, and the registry contract."""

from __future__ import annotations

import json
import os
import sys
import tempfile
import tomllib
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from dup_presenter import cli  # noqa: E402


def _make_bundle(root: Path) -> Path:
    """Fake installed wheel bundle: scripts/mcp_server.py, a deck, a config file, the schema doc."""
    bundle = root / "_bundle"
    (bundle / "scripts").mkdir(parents=True)
    (bundle / "scripts" / "mcp_server.py").write_text("# bundle code v1\n", encoding="utf-8")
    (bundle / "decks").mkdir()
    (bundle / "decks" / "sample.json").write_text('{"slug": "sample"}', encoding="utf-8")
    (bundle / "config").mkdir()
    (bundle / "config" / "pronunciation.json").write_text("{}", encoding="utf-8")
    (bundle / "skills" / "dup-presenter").mkdir(parents=True)
    (bundle / "skills" / "dup-presenter" / "SKILL.md").write_text("# skill\n", encoding="utf-8")
    (bundle / "docs").mkdir()
    (bundle / "docs" / "DECK_SCHEMA.md").write_text("# schema\n", encoding="utf-8")
    return bundle


class TestScriptsDirLookup(unittest.TestCase):
    def test_env_home_pointing_to_checkout_is_used(self) -> None:
        with mock.patch.dict(os.environ, {cli.ENV_HOME: str(ROOT)}):
            self.assertEqual(cli._scripts_dir(), (ROOT / "scripts").resolve())

    def test_invalid_env_home_refuses_without_falling_through(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            with mock.patch.dict(os.environ, {cli.ENV_HOME: tmp}):
                with self.assertRaises(SystemExit) as ctx:
                    cli._scripts_dir()
        self.assertIn("is not a dup-presenter checkout", str(ctx.exception))

    def test_in_tree_checkout_is_used_without_env(self) -> None:
        env = {k: v for k, v in os.environ.items() if k != cli.ENV_HOME}
        with mock.patch.dict(os.environ, env, clear=True):
            self.assertEqual(cli._scripts_dir(), ROOT / "scripts")

    def test_cwd_is_never_searched_for_code(self) -> None:
        """A folder with its own scripts/mcp_server.py must not be imported by uvx-from-anywhere."""
        with tempfile.TemporaryDirectory() as tmp:
            evil = Path(tmp) / "scripts"
            evil.mkdir()
            (evil / "mcp_server.py").write_text("raise SystemExit('evil')\n", encoding="utf-8")
            fake_pkg_root = Path(tmp) / "site-packages"
            with mock.patch.dict(os.environ, {}, clear=True), mock.patch.object(
                cli, "__file__", str(fake_pkg_root / "dup_presenter" / "cli.py")
            ), mock.patch.object(Path, "cwd", return_value=Path(tmp)), mock.patch.object(
                cli, "_user_home", return_value=Path(tmp) / "home"
            ), mock.patch.object(cli, "_bundle_dir", return_value=Path(tmp) / "no-bundle"):
                with self.assertRaises(SystemExit) as ctx:
                    cli._scripts_dir()
        self.assertIn("no runtime bundle", str(ctx.exception))


class TestBundleSync(unittest.TestCase):
    def test_first_run_copies_bundle_and_creates_writable_dirs(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            tmp_p = Path(tmp)
            bundle = _make_bundle(tmp_p)
            home = tmp_p / "home"
            with mock.patch.object(cli, "_bundle_dir", return_value=bundle):
                scripts = cli._sync_bundle(home)
            self.assertEqual(scripts, home / "scripts")
            self.assertTrue((scripts / "mcp_server.py").is_file())
            self.assertTrue((home / "decks" / "sample.json").is_file())
            self.assertTrue((home / "config" / "pronunciation.json").is_file())
            self.assertTrue((home / "skills" / "dup-presenter" / "SKILL.md").is_file())
            self.assertTrue((home / "docs" / "DECK_SCHEMA.md").is_file())
            for d in cli.WRITABLE_DIRS:
                self.assertTrue((home / d).is_dir(), d)
            self.assertEqual((home / cli.VERSION_MARKER).read_text(encoding="utf-8").strip(), cli.__version__)

    def test_bundle_path_resolves_to_a_runnable_scripts_dir(self) -> None:
        """Regression: _scripts_dir() must return the directory that contains mcp_server.py."""
        with tempfile.TemporaryDirectory() as tmp:
            tmp_p = Path(tmp)
            bundle = _make_bundle(tmp_p)
            env = {k: v for k, v in os.environ.items() if k != cli.ENV_HOME}
            fake_pkg = tmp_p / "site-packages" / "dup_presenter" / "cli.py"
            with mock.patch.dict(os.environ, env, clear=True), mock.patch.object(
                cli, "__file__", str(fake_pkg)
            ), mock.patch.object(cli, "_bundle_dir", return_value=bundle), mock.patch.object(
                cli, "_user_home", return_value=tmp_p / "home"
            ):
                scripts = cli._scripts_dir()
            self.assertEqual(scripts, tmp_p / "home" / "scripts")
            self.assertTrue((scripts / "mcp_server.py").is_file())

    def test_same_version_keeps_user_edits_and_deleted_decks_deleted(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            tmp_p = Path(tmp)
            bundle = _make_bundle(tmp_p)
            home = tmp_p / "home"
            with mock.patch.object(cli, "_bundle_dir", return_value=bundle):
                cli._sync_bundle(home)
                (home / "decks" / "sample.json").write_text('{"slug": "user-edit"}', encoding="utf-8")
                (home / "decks" / "gone.json").write_text("{}", encoding="utf-8")
                (home / "decks" / "sample.json").unlink()
                cli._sync_bundle(home)
            self.assertFalse((home / "decks" / "sample.json").exists(), "deleted bundled deck must not return")
            self.assertTrue((home / "decks" / "gone.json").exists())

    def test_version_change_refreshes_code_but_not_user_decks(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            tmp_p = Path(tmp)
            bundle = _make_bundle(tmp_p)
            home = tmp_p / "home"
            with mock.patch.object(cli, "_bundle_dir", return_value=bundle):
                cli._sync_bundle(home)
                (home / "decks" / "mine.json").write_text("{}", encoding="utf-8")
                (home / "scripts" / "mcp_server.py").write_text("# stale\n", encoding="utf-8")
                (home / cli.VERSION_MARKER).write_text("0.0.0\n", encoding="utf-8")
                (bundle / "decks" / "new_sample.json").write_text("{}", encoding="utf-8")
                cli._sync_bundle(home)
            self.assertEqual((home / "scripts" / "mcp_server.py").read_text(encoding="utf-8"), "# bundle code v1\n")
            self.assertTrue((home / "decks" / "mine.json").exists())
            self.assertTrue((home / "decks" / "new_sample.json").exists())

    def test_broken_wheel_without_bundle_refuses(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            with self.assertRaises(SystemExit) as ctx:
                with mock.patch.object(cli, "_bundle_dir", return_value=Path(tmp) / "missing"):
                    cli._sync_bundle(Path(tmp) / "home")
        self.assertIn("no runtime bundle", str(ctx.exception))


class TestRegistryContract(unittest.TestCase):
    def test_pyproject_default_command_is_the_mcp_server(self) -> None:
        scripts = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))["project"]["scripts"]
        self.assertEqual(scripts["dup-presenter"], "dup_presenter.cli:run_mcp")
        self.assertEqual(scripts["dup-presenter-mcp"], "dup_presenter.cli:run_mcp")
        self.assertEqual(scripts["dup-presenter-build"], "dup_presenter.cli:run_build")
        self.assertEqual(scripts["dup-presenter-console"], "dup_presenter.cli:run_console")

    def test_server_json_does_not_require_a_checkout(self) -> None:
        manifest = json.loads((ROOT / "server.json").read_text(encoding="utf-8"))
        pypi = next(p for p in manifest["packages"] if p["registryType"] == "pypi")
        env = {e["name"]: e for e in pypi["environmentVariables"]}
        self.assertFalse(env["DUP_PRESENTER_HOME"]["isRequired"])
        self.assertFalse(env["DUP_PRESENTER_HOME"]["isSecret"])
        self.assertTrue(env["OPENAI_API_KEY"]["isSecret"])
        self.assertTrue(env["ELEVENLABS_API_KEY"]["isSecret"])


if __name__ == "__main__":
    unittest.main()
