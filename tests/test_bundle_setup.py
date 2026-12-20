"""Bundle selection rules in ``setup.py`` (what the wheel's ``_bundle/`` may contain).

These run ``setup.py`` as a module with ``setuptools.setup`` stubbed, then exercise the helpers against
a throw-away git checkout, so the real repository is never read or modified.
"""

from __future__ import annotations

import importlib.util
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

REPO = Path(__file__).resolve().parents[1]


def _load_setup_module():
    spec = importlib.util.spec_from_file_location("dup_setup_under_test", REPO / "setup.py")
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    with mock.patch("setuptools.setup"):
        spec.loader.exec_module(module)
    return module


@unittest.skipUnless(shutil.which("git"), "git is required to exercise the checkout bundle rules")
class BundleEntriesTests(unittest.TestCase):
    def setUp(self) -> None:
        self.setup_mod = _load_setup_module()
        self.tmp = Path(tempfile.mkdtemp(prefix="dup_bundle_"))
        self.addCleanup(shutil.rmtree, self.tmp, ignore_errors=True)
        self._git("init", "-q")
        self._write(".gitignore", "scripts/ignored_local.py\nconfig/local_*.json\n")
        self._write("scripts/tracked.py", "x = 1\n")
        self._write("scripts/new_module.py", "y = 2\n")  # untracked, not ignored: must ship
        self._write("scripts/ignored_local.py", "z = 3\n")  # ignored: must not ship
        self._write("decks/tracked.json", "{}\n")
        self._write("decks/draft_local.json", "{}\n")  # untracked deck: must not ship
        self._write("config/local_keys.json", "{}\n")  # ignored config: must not ship
        self._write("config/actor.json", "{}\n")
        self._write("scripts/_run_some_audit.py", "a = 1\n")  # tracked maintainer tool: must not ship
        self._write("scripts/experiments/render_x.py", "b = 1\n")  # tracked experiment: must not ship
        self._write("scripts/run_fast_tests_helper.py", "c = 1\n")  # underscore inside the name: ships
        self._git(
            "add", ".gitignore", "scripts/tracked.py", "decks/tracked.json", "config/actor.json",
            "scripts/_run_some_audit.py", "scripts/experiments/render_x.py", "scripts/run_fast_tests_helper.py",
        )
        self.setup_mod.ROOT = self.tmp

    def _git(self, *args: str) -> None:
        subprocess.run(["git", "-C", str(self.tmp), *args], check=True, capture_output=True)

    def _write(self, rel: str, text: str) -> None:
        path = self.tmp / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")

    def test_untracked_code_ships_but_untracked_data_and_ignored_files_do_not(self) -> None:
        entries = self.setup_mod._bundle_entries()
        self.assertIsNotNone(entries)
        self.assertIn("scripts/tracked.py", entries)
        self.assertIn("scripts/new_module.py", entries)
        self.assertIn("decks/tracked.json", entries)
        self.assertIn("config/actor.json", entries)
        self.assertNotIn("scripts/ignored_local.py", entries)
        self.assertNotIn("decks/draft_local.json", entries)
        self.assertNotIn("config/local_keys.json", entries)

    def test_copy_writes_only_listed_entries_into_bundle(self) -> None:
        dest = self.tmp / "_build" / "dup_presenter" / "_bundle"
        for rel in self.setup_mod._bundle_entries():
            self.setup_mod._copy_entry(rel, dest)
        self.assertTrue((dest / "scripts" / "new_module.py").is_file())
        self.assertFalse((dest / "decks" / "draft_local.json").exists())
        self.assertFalse((dest / "scripts" / "ignored_local.py").exists())

    def test_maintainer_tools_and_experiments_do_not_ship(self) -> None:
        entries = self.setup_mod._bundle_entries()
        self.assertNotIn("scripts/_run_some_audit.py", entries)
        self.assertNotIn("scripts/experiments/render_x.py", entries)
        self.assertIn("scripts/run_fast_tests_helper.py", entries)
        dest = self.tmp / "_build2"
        for rel in ("scripts/_run_some_audit.py", "scripts/experiments/render_x.py", "scripts/run_fast_tests_helper.py"):
            self.setup_mod._copy_entry(rel, dest)
        self.assertFalse((dest / "scripts" / "_run_some_audit.py").exists())
        self.assertFalse((dest / "scripts" / "experiments").exists())
        self.assertTrue((dest / "scripts" / "run_fast_tests_helper.py").is_file())


class SdistFilterTests(unittest.TestCase):
    def setUp(self) -> None:
        self.setup_mod = _load_setup_module()
        self.allowed = frozenset(
            {
                "scripts/tracked.py",
                "scripts/new_module.py",
                "decks/tracked.json",
                "config/actor.json",
                "scripts/console_static/player.js",  # generated: must be excluded even when listed
            }
        )

    def test_untracked_and_ignored_bundle_scope_files_are_left_out_of_sdist(self) -> None:
        keeps = self.setup_mod.sdist_keeps
        self.assertFalse(keeps("decks/draft_local.json", self.allowed))
        self.assertFalse(keeps("scripts/ignored_local.py", self.allowed))
        self.assertFalse(keeps("config/local_keys.json", self.allowed))
        self.assertFalse(keeps("scripts/__pycache__/x.pyc", self.allowed))

    def test_checkout_bundle_files_and_out_of_scope_files_stay_in_sdist(self) -> None:
        keeps = self.setup_mod.sdist_keeps
        self.assertTrue(keeps("decks/tracked.json", self.allowed))
        self.assertTrue(keeps("scripts/new_module.py", self.allowed))
        self.assertTrue(keeps("README.md", self.allowed))
        self.assertTrue(keeps("dup_presenter/cli.py", self.allowed))

    def test_generated_player_bundle_is_never_in_sdist(self) -> None:
        self.assertFalse(self.setup_mod.sdist_keeps("scripts/console_static/player.js", self.allowed))


class SecretGuardTests(unittest.TestCase):
    def setUp(self) -> None:
        self.setup_mod = _load_setup_module()

    def test_key_material_and_secret_data_files_are_refused(self) -> None:
        for rel in (
            "config/.env",
            "config/.env.production",
            "scripts/tls/server.pem",
            "scripts/tls/server.key",
            "config/api_secrets.json",
            "config/credentials.txt",
        ):
            self.assertTrue(self.setup_mod._is_secret_like(rel), rel)

    def test_ordinary_code_with_secret_in_its_name_is_allowed(self) -> None:
        for rel in ("scripts/secret_guard.py", "scripts/render_quality.py", "config/actor_catalog.json"):
            self.assertFalse(self.setup_mod._is_secret_like(rel), rel)

    def test_copy_refuses_secret_like_file(self) -> None:
        tmp = Path(tempfile.mkdtemp(prefix="dup_secret_"))
        self.addCleanup(shutil.rmtree, tmp, ignore_errors=True)
        (tmp / "config").mkdir()
        (tmp / "config" / ".env").write_text("TOKEN=abc\n", encoding="utf-8")
        self.setup_mod.ROOT = tmp
        with self.assertRaises(SystemExit) as ctx:
            self.setup_mod._copy_entry("config/.env", tmp / "dest")
        self.assertIn("secret-like", str(ctx.exception))
        self.assertFalse((tmp / "dest").exists())


if __name__ == "__main__":
    sys.exit(unittest.main())
