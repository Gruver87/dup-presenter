"""Fail-closed host checks for nexus_depth_parallax (no long bake required)."""
from __future__ import annotations

import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "scripts" / "nexus_depth_parallax.py"


class NexusDepthParallaxHostTests(unittest.TestCase):
    def test_missing_plate_fails_closed(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            depth = Path(tmp) / "depth.png"
            depth.write_bytes(
                bytes.fromhex(
                    "89504e470d0a1a0a0000000d49484452000000010000000108060000001f15c489"
                    "0000000a49444154789c63000100000500010d0a2db40000000049454e44ae426082"
                )
            )
            out = Path(tmp) / "out.mp4"
            proc = subprocess.run(
                [
                    sys.executable,
                    str(SCRIPT),
                    "--plate",
                    str(Path(tmp) / "missing.png"),
                    "--depth",
                    str(depth),
                    "--out",
                    str(out),
                    "--seconds",
                    "0.5",
                ],
                cwd=str(ROOT),
                capture_output=True,
                text=True,
            )
        self.assertNotEqual(proc.returncode, 0)
        blob = (proc.stdout or "") + (proc.stderr or "")
        self.assertIn("FAIL", blob)
        self.assertIn("missing plate", blob.lower())

    def test_missing_depth_fails_closed(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            plate = Path(tmp) / "plate.png"
            plate.write_bytes(
                bytes.fromhex(
                    "89504e470d0a1a0a0000000d49484452000000010000000108060000001f15c489"
                    "0000000a49444154789c63000100000500010d0a2db40000000049454e44ae426082"
                )
            )
            out = Path(tmp) / "out.mp4"
            proc = subprocess.run(
                [
                    sys.executable,
                    str(SCRIPT),
                    "--plate",
                    str(plate),
                    "--depth",
                    str(Path(tmp) / "missing_depth.png"),
                    "--out",
                    str(out),
                    "--seconds",
                    "0.5",
                ],
                cwd=str(ROOT),
                capture_output=True,
                text=True,
            )
        self.assertNotEqual(proc.returncode, 0)
        blob = (proc.stdout or "") + (proc.stderr or "")
        self.assertIn("FAIL", blob)
        self.assertIn("missing depth", blob.lower())

    def test_nonpositive_seconds_fails_closed(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            plate = Path(tmp) / "plate.png"
            depth = Path(tmp) / "depth.png"
            tiny = bytes.fromhex(
                "89504e470d0a1a0a0000000d49484452000000010000000108060000001f15c489"
                "0000000a49444154789c63000100000500010d0a2db40000000049454e44ae426082"
            )
            plate.write_bytes(tiny)
            depth.write_bytes(tiny)
            proc = subprocess.run(
                [
                    sys.executable,
                    str(SCRIPT),
                    "--plate",
                    str(plate),
                    "--depth",
                    str(depth),
                    "--out",
                    str(Path(tmp) / "out.mp4"),
                    "--seconds",
                    "0",
                ],
                cwd=str(ROOT),
                capture_output=True,
                text=True,
            )
        self.assertNotEqual(proc.returncode, 0)
        blob = (proc.stdout or "") + (proc.stderr or "")
        self.assertIn("FAIL", blob)
        self.assertIn("seconds", blob.lower())


if __name__ == "__main__":
    unittest.main()
