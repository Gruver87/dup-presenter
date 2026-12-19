"""cinema_stage props validation + Mixamo/Tripo rig input guards (no network, no Blender)."""

from __future__ import annotations

import os
import sys
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
SCRIPTS = ROOT / "scripts"
if str(SCRIPTS) not in sys.path:
    sys.path.insert(0, str(SCRIPTS))

import build_deck  # noqa: E402
from deck_constants import MAX_STAGE_PROPS  # noqa: E402
from deck_validation import _resolve_cinema_props  # noqa: E402
import studio_3d  # noqa: E402


class CinemaPropsTests(unittest.TestCase):
    def test_none_is_empty(self) -> None:
        self.assertEqual(_resolve_cinema_props(None, "cs1", check_assets=False), [])

    def test_defaults_and_values(self) -> None:
        out = _resolve_cinema_props(
            [{"model": "models3d/table.glb", "x": 1.5, "height": 0.8, "yaw_deg": -90}],
            "cs1",
            check_assets=False,
        )
        self.assertEqual(len(out), 1)
        p = out[0]
        self.assertEqual(p["id"], "prop_0")
        self.assertEqual(p["model"], "models3d/table.glb")
        self.assertEqual((p["x"], p["y"], p["z"], p["height"], p["yaw_deg"]), (1.5, 0.0, 0.0, 0.8, -90.0))

    def test_rejects_unsafe_path(self) -> None:
        for bad in ("../secret.glb", "models3d/../x.glb", "C:/x.glb", "uploads/x.glb", "models3d/x.png"):
            with self.assertRaises(build_deck.DeckValidationError, msg=bad):
                _resolve_cinema_props([{"model": bad}], "cs1", check_assets=False)

    def test_rejects_out_of_range(self) -> None:
        with self.assertRaises(build_deck.DeckValidationError):
            _resolve_cinema_props([{"model": "models3d/a.glb", "height": 0}], "cs1", check_assets=False)
        with self.assertRaises(build_deck.DeckValidationError):
            _resolve_cinema_props([{"model": "models3d/a.glb", "x": 99}], "cs1", check_assets=False)

    def test_rejects_too_many_and_duplicates(self) -> None:
        many = [{"model": "models3d/a.glb", "id": f"p{i}"} for i in range(MAX_STAGE_PROPS + 1)]
        with self.assertRaises(build_deck.DeckValidationError):
            _resolve_cinema_props(many, "cs1", check_assets=False)
        dup = [{"model": "models3d/a.glb", "id": "same"}, {"model": "models3d/b.glb", "id": "same"}]
        with self.assertRaises(build_deck.DeckValidationError):
            _resolve_cinema_props(dup, "cs1", check_assets=False)

    def test_missing_asset_fails_closed(self) -> None:
        with self.assertRaises(build_deck.DeckValidationError):
            _resolve_cinema_props(
                [{"model": "models3d/__definitely_missing__.glb"}], "cs1", check_assets=True
            )


class RigAndFbxGuardTests(unittest.TestCase):
    def test_rig_requires_key(self) -> None:
        models = list((ROOT / "public" / "models3d").glob("*.glb"))
        if not models:
            self.skipTest("no models3d/*.glb on disk")
        rel = f"models3d/{models[0].name}"
        with mock.patch.dict(os.environ, {"TRIPO_API_KEY": ""}):
            with self.assertRaises(studio_3d.Studio3DError) as ctx:
                studio_3d.rig_glb_via_tripo(rel)
        self.assertIn("не настроен", str(ctx.exception))

    def test_rig_rejects_bad_spec_and_path(self) -> None:
        with self.assertRaises(studio_3d.Studio3DError):
            studio_3d.rig_glb_via_tripo("models3d/x.glb", spec="unreal")
        with self.assertRaises(studio_3d.Studio3DError):
            studio_3d.rig_glb_via_tripo("../x.glb")

    def test_fbx_header_check(self) -> None:
        with self.assertRaises(studio_3d.Studio3DError):
            studio_3d.convert_fbx_to_glb(b"not an fbx at all, just some bytes padding" * 4)

    def test_export_fbx_rejects_bad_path(self) -> None:
        with self.assertRaises(studio_3d.Studio3DError):
            studio_3d.export_glb_as_fbx("uploads/x.glb")


if __name__ == "__main__":
    unittest.main()
