"""Fail-closed / dry-run checks for nexus_comfy_pilot (no full CPU sample)."""
from __future__ import annotations

import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "scripts" / "nexus_comfy_pilot.py"
DEPTH = ROOT / "public" / "uploads" / "nexus_depth.png"
HERO = ROOT / "public" / "uploads" / "art_nexus_hero.png"


class NexusComfyPilotHostTests(unittest.TestCase):
    def test_missing_depth_fails_closed(self) -> None:
        proc = subprocess.run(
            [
                sys.executable,
                str(SCRIPT),
                "--depth",
                str(ROOT / "public" / "uploads" / "no_such_depth.png"),
                "--hero",
                str(HERO),
                "--dry-run",
            ],
            cwd=str(ROOT),
            capture_output=True,
            text=True,
        )
        self.assertNotEqual(proc.returncode, 0)
        blob = (proc.stdout or "") + (proc.stderr or "")
        self.assertIn("FAIL", blob)
        self.assertIn("missing depth", blob.lower())

    def test_bad_steps_fails_closed(self) -> None:
        if not DEPTH.is_file() or not HERO.is_file():
            self.skipTest("pilot assets not on disk")
        proc = subprocess.run(
            [
                sys.executable,
                str(SCRIPT),
                "--depth",
                str(DEPTH),
                "--hero",
                str(HERO),
                "--steps",
                "0",
                "--dry-run",
            ],
            cwd=str(ROOT),
            capture_output=True,
            text=True,
        )
        self.assertNotEqual(proc.returncode, 0)
        blob = (proc.stdout or "") + (proc.stderr or "")
        self.assertIn("FAIL", blob)
        self.assertIn("steps", blob.lower())

    def test_dry_run_ok_when_comfy_up(self) -> None:
        if not DEPTH.is_file() or not HERO.is_file():
            self.skipTest("pilot assets not on disk")
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / "out.png"
            proc = subprocess.run(
                [
                    sys.executable,
                    str(SCRIPT),
                    "--depth",
                    str(DEPTH),
                    "--hero",
                    str(HERO),
                    "--out",
                    str(out),
                    "--dry-run",
                ],
                cwd=str(ROOT),
                capture_output=True,
                text=True,
            )
        blob = (proc.stdout or "") + (proc.stderr or "")
        if proc.returncode != 0 and "ComfyUI down" in blob:
            self.skipTest("ComfyUI not running")
        self.assertEqual(proc.returncode, 0, blob)
        self.assertIn("dry-run OK", blob)


if __name__ == "__main__":
    unittest.main()
