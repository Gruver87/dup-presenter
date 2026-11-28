"""Revisions of decks whose slides depend on repository facts are refused when facts.json is missing."""

from __future__ import annotations

import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

import plan_deck  # noqa: E402


class FactsBoundRevisionTests(unittest.TestCase):
    def test_detects_slides_that_need_repository_facts(self) -> None:
        deck = {"slides": [{"type": "hero_3d"}, {"type": "kpi"}, {"type": "code_split"}, {"type": "bullets"}]}
        self.assertEqual(plan_deck.facts_bound_slide_types(deck), ["code_split", "kpi"])

    def test_text_only_deck_is_not_bound(self) -> None:
        deck = {"slides": [{"type": "hero_3d"}, {"type": "timeline"}, {"type": "outro_3d"}]}
        self.assertEqual(plan_deck.facts_bound_slide_types(deck), [])

    def _run_main_with_deck(self, deck: dict, ask_mock: mock.Mock) -> Exception | None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "decks").mkdir()
            (root / "decks" / "s.json").write_text(json.dumps(deck), encoding="utf-8")
            argv = ["plan_deck.py", "--slug", "s", "--feedback", "make it shorter"]
            with mock.patch.object(plan_deck, "ROOT", root), \
                    mock.patch.object(plan_deck, "ask_plan", ask_mock), \
                    mock.patch.object(sys, "argv", argv):
                try:
                    plan_deck.main()
                except Exception as exc:  # noqa: BLE001 - we inspect the exception type below
                    return exc
        return None

    def test_revision_with_kpi_slide_is_refused_without_facts(self) -> None:
        ask = mock.Mock(side_effect=AssertionError("planner must not run"))
        deck = {"slides": [{"id": "s1", "type": "hero_3d"}, {"id": "s2", "type": "kpi", "kpis": []}]}
        exc = self._run_main_with_deck(deck, ask)
        self.assertIsInstance(exc, plan_deck.PlanError)
        self.assertIn("kpi", str(exc))
        ask.assert_not_called()

    def test_text_only_revision_is_not_refused_by_the_facts_gate(self) -> None:
        class _PlannerReached(Exception):
            pass

        ask = mock.Mock(side_effect=_PlannerReached())
        deck = {"slides": [{"id": "s1", "type": "hero_3d"}, {"id": "s2", "type": "timeline"}]}
        exc = self._run_main_with_deck(deck, ask)
        # A text-only deck passes the facts gate and reaches the planner (the deck itself is the previous plan).
        self.assertIsInstance(exc, _PlannerReached)
        ask.assert_called_once()


if __name__ == "__main__":
    unittest.main()
