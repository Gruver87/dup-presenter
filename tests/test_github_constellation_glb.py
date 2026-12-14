"""Fail-closed checks for DUP Nexus GLB builder."""
from __future__ import annotations

import subprocess
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "scripts" / "build_github_constellation_glb.py"
OUT = ROOT / "public" / "models3d"


class TestGithubConstellationGlb(unittest.TestCase):
    def test_builder_writes_gltf_magic(self) -> None:
        try:
            import trimesh  # noqa: F401
        except ImportError as exc:
            raise unittest.SkipTest(
                "trimesh not installed — optional Nexus GLB tooling "
                "(pip install -r requirements-dev.txt)"
            ) from exc
        proc = subprocess.run(
            [sys.executable, str(SCRIPT)],
            cwd=str(ROOT),
            capture_output=True,
            text=True,
            check=False,
        )
        self.assertEqual(proc.returncode, 0, msg=proc.stdout + proc.stderr)
        for name in (
            "dup-github-constellation-closed.glb",
            "dup-github-constellation-open.glb",
        ):
            path = OUT / name
            self.assertTrue(path.is_file(), msg=f"missing {path}")
            self.assertGreater(path.stat().st_size, 8_192)
            with path.open("rb") as fh:
                self.assertEqual(fh.read(4), b"glTF")


if __name__ == "__main__":
    unittest.main()
