"""Fail-closed capture manifest gate (sha/bytes/quality vs disk)."""
from __future__ import annotations

import hashlib
import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))

import hero_capture_paid as hcp  # noqa: E402


def _minimal_glb(n: int = 9000) -> bytes:
    # GLB magic + padded junk — studio validate_glb_bytes checks magic only
    return b"glTF" + b"\x02\x00\x00\x00" + b"\x00" * (n - 8)


class TestHeroCapturePaidGate(unittest.TestCase):
    def test_validate_rejects_stale_quality(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            cap = Path(tmp) / "capture"
            cap.mkdir()
            glb = cap / "dup-protocol.glb"
            raw = _minimal_glb()
            glb.write_bytes(raw)
            digest = hashlib.sha256(raw).hexdigest()
            man = {
                "quality": "tripo_card_emblem_v1",
                "emblems": [
                    {
                        "id": "dup-protocol",
                        "bytes": len(raw),
                        "sha256": digest,
                        "quality": "runway_film_medal_v1",
                    }
                ],
            }
            (cap / "capture_manifest.json").write_text(json.dumps(man), encoding="utf-8")
            with mock.patch.object(hcp, "CAPTURE_DIR", cap), mock.patch.object(
                hcp, "MANIFEST", cap / "capture_manifest.json"
            ), mock.patch.object(hcp, "validate_glb_bytes", lambda _b: None):
                with self.assertRaises(hcp.HeroCapturePaidError) as ctx:
                    hcp.cmd_validate(["dup-protocol"])
                self.assertIn("quality", str(ctx.exception).lower())

    def test_validate_rejects_sha_mismatch(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            cap = Path(tmp) / "capture"
            cap.mkdir()
            glb = cap / "dup-protocol.glb"
            raw = _minimal_glb()
            glb.write_bytes(raw)
            man = {
                "quality": "tripo_card_emblem_v1",
                "emblems": [
                    {
                        "id": "dup-protocol",
                        "bytes": len(raw),
                        "sha256": "0" * 64,
                        "quality": "tripo_card_emblem_v1",
                    }
                ],
            }
            (cap / "capture_manifest.json").write_text(json.dumps(man), encoding="utf-8")
            with mock.patch.object(hcp, "CAPTURE_DIR", cap), mock.patch.object(
                hcp, "MANIFEST", cap / "capture_manifest.json"
            ), mock.patch.object(hcp, "validate_glb_bytes", lambda _b: None):
                with self.assertRaises(hcp.HeroCapturePaidError) as ctx:
                    hcp.cmd_validate(["dup-protocol"])
                self.assertIn("sha256", str(ctx.exception).lower())

    def test_hub_in_all_ids(self) -> None:
        self.assertIn("dup-labs-hub", hcp.ALL_IDS)
        self.assertIn("dup-labs-hub", hcp.HUB_IDS)

    def test_faultline_outer_id(self) -> None:
        self.assertIn("dup-faultline", hcp.OUTER_IDS)
        self.assertIn("dup-faultline", hcp.ALL_IDS)


if __name__ == "__main__":
    unittest.main()
