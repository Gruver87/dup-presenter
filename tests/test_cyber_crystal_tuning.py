"""Fail-closed: cyber_crystal tuning constants stay SwiftShader-safe (no white wash)."""
from __future__ import annotations

import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
TS = ROOT / "src" / "composition" / "premiumGlbMaterials.ts"


class CyberCrystalTuningTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.src = TS.read_text(encoding="utf-8")

    def _const(self, name: str) -> str:
        m = re.search(rf"{re.escape(name)}:\s*([^,\n]+)", self.src)
        self.assertIsNotNone(m, msg=f"missing {name} in CYBER_CRYSTAL_TUNING")
        assert m is not None
        return m.group(1).strip()

    def test_tuning_block_present(self) -> None:
        self.assertIn("CYBER_CRYSTAL_TUNING", self.src)

    def test_bloom_is_delicate(self) -> None:
        strength = float(self._const("bloomStrength"))
        threshold = float(self._const("bloomThreshold"))
        radius = float(self._const("bloomRadius"))
        self.assertLessEqual(strength, 0.25)
        self.assertGreaterEqual(threshold, 0.85)
        self.assertLessEqual(radius, 0.45)

    def test_env_intensity_low(self) -> None:
        env = float(self._const("environmentIntensity"))
        map_i = float(self._const("envMapIntensity"))
        self.assertLessEqual(env, 0.55)
        self.assertLessEqual(map_i, 0.55)

    def test_exposure_sub_one(self) -> None:
        exp = float(self._const("toneMappingExposure"))
        self.assertLessEqual(exp, 1.0)

    def test_core_emissive_controlled(self) -> None:
        core_e = float(self._const("coreEmissiveIntensity"))
        self.assertLessEqual(core_e, 0.7)

    def test_cosmic_background_colors(self) -> None:
        self.assertIn("#020617", self.src)
        self.assertIn("#09152b", self.src)

    def test_edge_highlight_present(self) -> None:
        self.assertIn("EdgesGeometry", self.src)
        self.assertIn("#38bdf8", self.src)


if __name__ == "__main__":
    unittest.main()
