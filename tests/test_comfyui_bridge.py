"""Fail-closed host checks for comfyui_bridge (no live ComfyUI required)."""
from __future__ import annotations

import re
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "scripts" / "comfyui_bridge.py"


class ComfyuiBridgeHostTests(unittest.TestCase):
    def test_missing_image_fails_closed(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            proc = subprocess.run(
                [
                    sys.executable,
                    str(SCRIPT),
                    "--image",
                    str(Path(tmp) / "missing.png"),
                    "--prompt",
                    "test crystal",
                    "--slug",
                    "unit",
                ],
                cwd=str(ROOT),
                capture_output=True,
                text=True,
            )
        self.assertNotEqual(proc.returncode, 0)
        blob = (proc.stdout or "") + (proc.stderr or "")
        self.assertIn("FAIL", blob)
        self.assertIn("not found", blob.lower())

    def test_unreachable_comfy_fails_closed(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            img = Path(tmp) / "ref.png"
            # Minimal valid 1x1 PNG
            img.write_bytes(
                bytes.fromhex(
                    "89504e470d0a1a0a0000000d49484452000000010000000108060000001f15c489"
                    "0000000a49444154789c63000100000500010d0a2db40000000049454e44ae426082"
                )
            )
            proc = subprocess.run(
                [
                    sys.executable,
                    str(SCRIPT),
                    "--image",
                    str(img),
                    "--prompt",
                    "premium cyber crystal",
                    "--slug",
                    "unit",
                    "--url",
                    "http://127.0.0.1:9",
                ],
                cwd=str(ROOT),
                capture_output=True,
                text=True,
            )
        self.assertNotEqual(proc.returncode, 0)
        blob = (proc.stdout or "") + (proc.stderr or "")
        self.assertIn("FAIL", blob)
        self.assertRegex(blob, r"ComfyUI|unreachable|8188|OpenVINO", re.I)


if __name__ == "__main__":
    unittest.main()
