"""Wave 4C tests: fail-closed schema validation for bento_grid, device_showcase, and animated_chart."""

from __future__ import annotations

import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
SCRIPTS = ROOT / "scripts"
for p in (str(ROOT), str(SCRIPTS)):
    if p not in sys.path:
        sys.path.insert(0, p)

import build_deck  # noqa: E402
from deck_constants import ALLOWED_TYPES  # noqa: E402


def _wrap_slide(slide: dict) -> dict:
    return {
        "slug": "wave4c-test",
        "lang": "en",
        "theme": "quantum_ledger",
        "aspect": "16:9",
        "slides": [slide],
    }


class TestWave4CShowcaseSlidesValidation(unittest.TestCase):
    def test_allowed_types_includes_all_three_showcase_templates(self) -> None:
        self.assertTrue({"bento_grid", "device_showcase", "animated_chart"}.issubset(ALLOWED_TYPES))
        self.assertIn("universe_inside_3d", ALLOWED_TYPES)
        self.assertEqual(len(ALLOWED_TYPES), 30)

    def test_bento_grid_valid_and_fail_closed_cases(self) -> None:
        valid = {
            "id": "b1",
            "type": "bento_grid",
            "title": "Platform Highlights",
            "voice_text": "Three pillars of deterministic video engineering.",
            "bento": {
                "columns": 3,
                "cards": [
                    {"title": "MCP Tools", "value": "30", "badge": "API", "span": 2},
                    {"title": "Templates", "value": "25", "subtitle": "Including 3D & Bento"},
                    {"title": "Brand Kits", "value": "3", "subtitle": "Reusable JSON profiles"},
                ],
                "footnote": "Verified on CI",
            },
        }
        build_deck.validate_deck(_wrap_slide(valid), check_assets=False)

        # Too few cards -> fail closed
        bad_few = dict(valid, bento={"cards": [{"title": "Only one"}]})
        with self.assertRaises(build_deck.DeckValidationError):
            build_deck.validate_deck(_wrap_slide(bad_few), check_assets=False)

        # Bad columns -> fail closed
        bad_cols = dict(valid, bento={"columns": 4, "cards": [{"title": "A"}, {"title": "B"}]})
        with self.assertRaises(build_deck.DeckValidationError):
            build_deck.validate_deck(_wrap_slide(bad_cols), check_assets=False)

        # Bad span -> fail closed
        bad_span = dict(valid, bento={"cards": [{"title": "A", "span": 3}, {"title": "B"}]})
        with self.assertRaises(build_deck.DeckValidationError):
            build_deck.validate_deck(_wrap_slide(bad_span), check_assets=False)

    def test_device_showcase_valid_and_fail_closed_cases(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            pub = Path(tmp) / "public"
            (pub / "screens").mkdir(parents=True)
            (pub / "screens" / "app.png").write_bytes(b"\x89PNG\r\n\x1a\n")

            valid = {
                "id": "d1",
                "type": "device_showcase",
                "title": "Console Preview",
                "voice_text": "Live browser studio inside a 3D frame.",
                "device": {
                    "kind": "laptop",
                    "media_src": "screens/app.png",
                    "url_bar": "http://127.0.0.1:8790",
                    "tilt_deg": 12,
                    "callouts": [{"label": "Live Remotion Player", "value": "60fps"}],
                },
            }
            with mock.patch.object(build_deck, "PUBLIC_DIR", pub):
                build_deck.validate_deck(_wrap_slide(valid), check_assets=True)

                # Missing asset fails closed when check_assets=True
                missing = dict(valid, device={**valid["device"], "media_src": "screens/missing.png"})
                with self.assertRaises(build_deck.DeckValidationError):
                    build_deck.validate_deck(_wrap_slide(missing), check_assets=True)

            # Path traversal fails closed
            trav = dict(valid, device={**valid["device"], "media_src": "../secrets.png"})
            with self.assertRaises(build_deck.DeckValidationError):
                build_deck.validate_deck(_wrap_slide(trav), check_assets=False)

            # Unsupported extension fails closed
            bad_ext = dict(valid, device={**valid["device"], "media_src": "screens/evil.svg"})
            with self.assertRaises(build_deck.DeckValidationError):
                build_deck.validate_deck(_wrap_slide(bad_ext), check_assets=False)

            # Out-of-range tilt fails closed
            bad_tilt = dict(valid, device={**valid["device"], "tilt_deg": 45})
            with self.assertRaises(build_deck.DeckValidationError):
                build_deck.validate_deck(_wrap_slide(bad_tilt), check_assets=False)

    def test_animated_chart_valid_and_fail_closed_cases(self) -> None:
        valid_area = {
            "id": "a1",
            "type": "animated_chart",
            "title": "MCP Capability Growth",
            "voice_text": "Tooling and test coverage grew steadily across releases.",
            "animated_chart": {
                "kind": "area",
                "x_labels": ["v0.1.9", "v0.1.10", "v0.1.11", "v0.1.12"],
                "series": [
                    {"name": "MCP Tools", "values": [21, 21, 27, 30]},
                    {"name": "Slide Types", "values": [22, 22, 22, 25]},
                ],
                "unit": "",
                "highlight_index": 3,
                "highlight_label": "Wave 4B + 4C",
            },
        }
        build_deck.validate_deck(_wrap_slide(valid_area), check_assets=False)

        valid_bar = dict(valid_area, animated_chart={**valid_area["animated_chart"], "kind": "grouped_bar"})
        build_deck.validate_deck(_wrap_slide(valid_bar), check_assets=False)

        # Length mismatch between series.values and x_labels fails closed
        bad_len = dict(
            valid_area,
            animated_chart={
                **valid_area["animated_chart"],
                "series": [{"name": "Broken", "values": [1, 2]}],
            },
        )
        with self.assertRaises(build_deck.DeckValidationError):
            build_deck.validate_deck(_wrap_slide(bad_len), check_assets=False)

        # highlight_index out of range fails closed
        bad_hi = dict(valid_area, animated_chart={**valid_area["animated_chart"], "highlight_index": 9})
        with self.assertRaises(build_deck.DeckValidationError):
            build_deck.validate_deck(_wrap_slide(bad_hi), check_assets=False)


if __name__ == "__main__":
    unittest.main()
