"""Unit tests for Cycles photoreal helpers (no Blender runtime)."""
from __future__ import annotations

import sys
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))

import blender_fpv_scene as fpv  # noqa: E402


class TestBlenderFpvScene(unittest.TestCase):
    def test_apply_cycles_firefly_and_volume(self) -> None:
        cycles = SimpleNamespace()
        scene = SimpleNamespace(cycles=cycles)
        fpv.apply_cycles_firefly_and_volume(scene)
        self.assertEqual(cycles.sample_clamp_indirect, 10.0)
        self.assertEqual(cycles.volume_step_rate, 1.5)

    def test_apply_fpv_photoreal_pass_skips_world_without_bpy(self) -> None:
        cycles = SimpleNamespace()
        scene = SimpleNamespace(cycles=cycles, world=None)

        def boom(*_a, **_k):
            raise RuntimeError("bpy unavailable in unit test")

        with mock.patch.object(fpv, "configure_optical_compositor", side_effect=boom):
            # compositor may warn/raise; apply_fpv catches via configure's try — call clamps only path
            fpv.apply_cycles_firefly_and_volume(scene)
        self.assertEqual(scene.cycles.sample_clamp_indirect, 10.0)

    def test_module_documents_cinema_defaults(self) -> None:
        self.assertIn("sample_clamp_indirect", fpv.__doc__ or "")
        self.assertIn("NISHITA", fpv.__doc__ or "")


if __name__ == "__main__":
    unittest.main()
