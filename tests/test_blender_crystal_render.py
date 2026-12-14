"""Fail-closed checks for blender_crystal_render host wrapper (no Blender required)."""
from __future__ import annotations

import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "scripts" / "blender_crystal_render.py"


class BlenderCrystalRenderHostTests(unittest.TestCase):
    def test_missing_glb_fails_closed(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / "x.png"
            proc = subprocess.run(
                [
                    sys.executable,
                    str(SCRIPT),
                    "--glb",
                    str(Path(tmp) / "absent.glb"),
                    "--out",
                    str(out),
                ],
                cwd=str(ROOT),
                capture_output=True,
                text=True,
            )
        self.assertNotEqual(proc.returncode, 0)
        blob = (proc.stdout or "") + (proc.stderr or "")
        self.assertIn("FAIL", blob)
        self.assertIn("not found", blob.lower())

    def test_non_glb_extension_fails_closed(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            fake = Path(tmp) / "mesh.obj"
            fake.write_text("o x\n", encoding="utf-8")
            out = Path(tmp) / "x.png"
            proc = subprocess.run(
                [sys.executable, str(SCRIPT), "--glb", str(fake), "--out", str(out)],
                cwd=str(ROOT),
                capture_output=True,
                text=True,
            )
        self.assertNotEqual(proc.returncode, 0)
        blob = (proc.stdout or "") + (proc.stderr or "")
        self.assertIn("expected .glb", blob.lower())


if __name__ == "__main__":
    unittest.main()
