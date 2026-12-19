"""W7-D: `render_mode` ("2d" default | "3d") on chart_story and animated_chart is validated fail-closed.

The 3D renderer itself (src/composition/chart3d.tsx) is covered by `npm run lint` (tsc) and by the live Remotion
still renders recorded in the release evidence; this file pins the deck contract.
"""

from __future__ import annotations

import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))

import build_deck  # noqa: E402
from deck_validation import _validate_render_mode  # noqa: E402


def _wrap(slide: dict) -> dict:
    return {"slug": "chart3d-test", "lang": "en", "theme": "quantum_ledger", "aspect": "16:9", "slides": [slide]}


def _chart_story(render_mode=None, kind="bar") -> dict:
    chart = {
        "kind": kind,
        "unit": "ms",
        "series": [
            {"label": "A", "value": 3},
            {"label": "B", "value": 5},
            {"label": "C", "value": 2},
        ],
    }
    if render_mode is not None:
        chart["render_mode"] = render_mode
    return {"id": "c1", "type": "chart_story", "title": "Latency", "voice_text": "Latency fell sharply.", "chart": chart}


def _animated(render_mode=None) -> dict:
    ac = {
        "kind": "area",
        "x_labels": ["v1", "v2", "v3"],
        "series": [{"name": "S", "values": [1, 2, 3]}],
        "highlight_index": 2,
    }
    if render_mode is not None:
        ac["render_mode"] = render_mode
    return {"id": "a1", "type": "animated_chart", "title": "Growth", "voice_text": "Growth continued.", "animated_chart": ac}


class TestChartRenderModeContract(unittest.TestCase):
    def test_default_and_explicit_2d_and_3d_are_accepted(self) -> None:
        for mode in (None, "2d", "3d"):
            with self.subTest(mode=mode, slide="chart_story"):
                build_deck.validate_deck(_wrap(_chart_story(mode)), check_assets=False)
            with self.subTest(mode=mode, slide="animated_chart"):
                build_deck.validate_deck(_wrap(_animated(mode)), check_assets=False)

    def test_unknown_render_modes_are_refused(self) -> None:
        for bad in ("3D", "webgl", "", 3, True, ["3d"]):
            with self.subTest(bad=bad, slide="chart_story"), self.assertRaises(build_deck.DeckValidationError):
                build_deck.validate_deck(_wrap(_chart_story(bad)), check_assets=False)
            with self.subTest(bad=bad, slide="animated_chart"), self.assertRaises(build_deck.DeckValidationError):
                build_deck.validate_deck(_wrap(_animated(bad)), check_assets=False)

    def test_3d_mode_does_not_relax_other_chart_validation(self) -> None:
        bad = _chart_story("3d")
        bad["chart"]["series"][0]["value"] = -1  # negative values stay refused in 3D too
        with self.assertRaises(build_deck.DeckValidationError):
            build_deck.validate_deck(_wrap(bad), check_assets=False)

    def test_helper_refuses_bad_values_with_slide_context(self) -> None:
        _validate_render_mode(None, "x")
        _validate_render_mode("2d", "x")
        with self.assertRaises(build_deck.DeckValidationError) as cm:
            _validate_render_mode("hologram", "Slide s9: chart")
        self.assertIn("Slide s9: chart.render_mode", str(cm.exception))


if __name__ == "__main__":
    unittest.main()
