"""Unit tests for build_deck.run_cmd cross-platform shell=False invariant."""

from __future__ import annotations

import subprocess
import sys
import unittest
from pathlib import Path
from unittest import mock

SCRIPTS_DIR = Path(__file__).resolve().parents[1] / "scripts"
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

import build_deck  # noqa: E402


class RunCmdTests(unittest.TestCase):
    def test_resolves_executable_and_runs_without_shell(self) -> None:
        fake_res = subprocess.CompletedProcess(args=["/usr/bin/npx", "tsc", "--noEmit"], returncode=0)
        with (
            mock.patch.object(build_deck.shutil, "which", return_value="/usr/bin/npx") as m_which,
            mock.patch.object(build_deck.subprocess, "run", return_value=fake_res) as m_run,
        ):
            build_deck.run_cmd(["npx", "tsc", "--noEmit"])
        m_which.assert_called_once_with("npx")
        m_run.assert_called_once_with(
            ["/usr/bin/npx", "tsc", "--noEmit"],
            cwd=str(build_deck.ROOT),
            shell=False,
        )

    def test_missing_executable_fails_closed_without_spawning(self) -> None:
        with (
            mock.patch.object(build_deck.shutil, "which", return_value=None),
            mock.patch.object(build_deck.subprocess, "run") as m_run,
        ):
            with self.assertRaises(RuntimeError) as ctx:
                build_deck.run_cmd(["nonexistent-tool", "--version"])
        self.assertIn("not found on PATH", str(ctx.exception))
        m_run.assert_not_called()

    def test_empty_args_rejected(self) -> None:
        with self.assertRaises(ValueError):
            build_deck.run_cmd([])

    def test_nonzero_exit_raises_runtime_error(self) -> None:
        fake_res = subprocess.CompletedProcess(args=["/usr/bin/npx", "tsc"], returncode=2)
        with (
            mock.patch.object(build_deck.shutil, "which", return_value="/usr/bin/npx"),
            mock.patch.object(build_deck.subprocess, "run", return_value=fake_res),
        ):
            with self.assertRaises(RuntimeError) as ctx:
                build_deck.run_cmd(["npx", "tsc"])
        self.assertIn("exit=2", str(ctx.exception))


if __name__ == "__main__":
    unittest.main()
