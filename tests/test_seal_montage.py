"""ProofPack seal for 07 montage exports: one pack per content hash, lineage, honest verify."""

from __future__ import annotations

import shutil
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

import seal_render_with_proofpack as spp  # noqa: E402


@unittest.skipUnless(shutil.which("proofpack"), "proofpack не установлен (pip install dup-proofpack)")
class SealMontageTest(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.base = Path(self._tmp.name)
        home = self.base / "home"
        home.mkdir()
        self._env = mock.patch.dict("os.environ", {"USERPROFILE": str(home), "HOME": str(home)})
        self._env.start()
        self.mp4 = self.base / "demo-montage.mp4"
        self.mp4.write_bytes(b"\x00\x00\x00\x18ftypmp42" + bytes(range(256)) * 40)

    def tearDown(self) -> None:
        self._env.stop()
        self._tmp.cleanup()

    def test_seal_reseal_new_version_and_tamper(self) -> None:
        first = spp.seal_montage(self.mp4)
        self.assertTrue(first["ok"])
        self.assertFalse(first["already"])
        self.assertIsNone(first["prev"])
        self.assertTrue(first["verify"]["bytes_match"])
        self.assertIn("не PASS", first["honesty"])
        self.assertTrue(Path(first["pack"]).is_dir())

        again = spp.seal_montage(self.mp4)
        self.assertTrue(again["already"])
        self.assertEqual(again["pack"], first["pack"])

        self.mp4.write_bytes(self.mp4.read_bytes() + b"v2")
        second = spp.seal_montage(self.mp4)
        self.assertFalse(second["already"])
        self.assertNotEqual(second["pack"], first["pack"])
        self.assertEqual(second["prev"], first["pack"])
        self.assertTrue(spp.verify_montage(self.mp4)["ok"])

        data = bytearray(self.mp4.read_bytes())
        data[100] ^= 1
        self.mp4.write_bytes(bytes(data))
        check = spp.verify_montage(self.mp4)
        self.assertFalse(check["ok"])
        self.assertFalse(check["sealed"])

    def test_missing_file_refuses(self) -> None:
        with self.assertRaises(spp.SealRenderError):
            spp.seal_montage(self.base / "nope.mp4")


if __name__ == "__main__":
    unittest.main()
