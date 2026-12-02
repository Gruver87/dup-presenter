"""Unit tests for optional Multi-Agent Consensus (mocked providers)."""
from __future__ import annotations

import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))

import multi_agent as ma  # noqa: E402


class TestMultiAgentConsensus(unittest.TestCase):
    def test_consensus_generate_judge_picks_expected(self) -> None:
        payloads = {
            "deepseek": {"ideas": [{"title": "A", "hook": "ha"}]},
            "openai": {"ideas": [{"title": "B", "hook": "hb"}]},
            "ollama": {"ideas": [{"title": "B", "hook": "hb2"}]},
        }

        def provider_fn(name: str, _s: str, _u: str) -> dict:
            return payloads[name]

        def judge_fn(_name: str, _s: str, _u: str) -> dict:
            return {"best_index": 1, "reason": "openai proposal clearest"}

        with tempfile.TemporaryDirectory() as tmp:
            with mock.patch.object(ma, "OUT_DIR", Path(tmp)):
                result = ma.consensus_generate(
                    "sys",
                    "user",
                    models=["deepseek", "openai", "ollama"],
                    judge_model="deepseek",
                    slug="t-gen",
                    provider_fn=provider_fn,
                    judge_fn=judge_fn,
                )
            self.assertEqual(result["best_index"], 1)
            self.assertEqual(result["best_model"], "openai")
            self.assertEqual(result["selected"]["ideas"][0]["title"], "B")
            self.assertEqual(result["survivor_count"], 3)
            log = Path(tmp) / "t-gen_multi_agent.jsonl"
            self.assertTrue(log.is_file())
            self.assertGreaterEqual(len(log.read_text(encoding="utf-8").strip().splitlines()), 4)

    def test_consensus_select_intersection(self) -> None:
        cands = [
            {"title": f"c{i}", "source": "pexels", "width": 1920, "height": 1080}
            for i in range(6)
        ]

        def provider_fn(name: str, _s: str, _u: str) -> dict:
            # Intersection of {1, 4}
            ballots = {
                "deepseek": {"top_3": [1, 4, 0]},
                "openai": {"top_3": [4, 1, 2]},
                "ollama": {"top_3": [1, 5, 4]},
            }
            return ballots[name]

        with tempfile.TemporaryDirectory() as tmp:
            with mock.patch.object(ma, "OUT_DIR", Path(tmp)):
                result = ma.consensus_select_from_metadata(
                    "city skyline",
                    cands,
                    models=["deepseek", "openai", "ollama"],
                    slug="t-img",
                    provider_fn=provider_fn,
                )
            self.assertEqual(result["method"], "intersection")
            self.assertEqual(set(result["intersection"]), {1, 4})
            # Intersection first, then fill to top_n by score.
            self.assertEqual(len(result["selected"]), 3)
            self.assertEqual(set(result["selected"][:2]), {1, 4})
            self.assertTrue(set(result["intersection"]).issubset(set(result["selected"])))

    def test_one_model_fails_consensus_continues(self) -> None:
        def provider_fn(name: str, _s: str, _u: str) -> dict:
            if name == "ollama":
                raise RuntimeError("ollama down")
            return {"ideas": [{"title": name, "hook": "h"}]}

        def judge_fn(_n: str, _s: str, _u: str) -> dict:
            return {"best_index": 0, "reason": "first"}

        with tempfile.TemporaryDirectory() as tmp:
            with mock.patch.object(ma, "OUT_DIR", Path(tmp)):
                result = ma.consensus_generate(
                    "sys",
                    "user",
                    models=["deepseek", "openai", "ollama"],
                    judge_model="deepseek",
                    slug="t-partial",
                    provider_fn=provider_fn,
                    judge_fn=judge_fn,
                )
            self.assertEqual(result["survivor_count"], 2)
            self.assertEqual(len(result["failures"]), 1)
            self.assertEqual(result["failures"][0]["model"], "ollama")

    def test_all_models_fail_raises(self) -> None:
        def provider_fn(name: str, _s: str, _u: str) -> dict:
            raise RuntimeError(f"{name} boom")

        with tempfile.TemporaryDirectory() as tmp:
            with mock.patch.object(ma, "OUT_DIR", Path(tmp)):
                with self.assertRaises(ma.MultiAgentError) as ctx:
                    ma.consensus_generate(
                        "sys",
                        "user",
                        models=["deepseek", "openai"],
                        judge_model="deepseek",
                        slug="t-all-fail",
                        provider_fn=provider_fn,
                        judge_fn=lambda *_a: {"best_index": 0, "reason": "x"},
                    )
            self.assertIn("all multi-agent models failed", str(ctx.exception).lower())

    def test_insufficient_survivors_raises(self) -> None:
        def provider_fn(name: str, _s: str, _u: str) -> dict:
            if name != "deepseek":
                raise RuntimeError("down")
            return {"ideas": [{"title": "only", "hook": "h"}]}

        with tempfile.TemporaryDirectory() as tmp:
            with mock.patch.object(ma, "OUT_DIR", Path(tmp)):
                with self.assertRaises(ma.MultiAgentError) as ctx:
                    ma.consensus_generate(
                        "sys",
                        "user",
                        models=["deepseek", "openai", "ollama"],
                        judge_model="deepseek",
                        slug="t-one",
                        provider_fn=provider_fn,
                        judge_fn=lambda *_a: {"best_index": 0, "reason": "x"},
                    )
            self.assertIn("insufficient survivors", str(ctx.exception).lower())

    def test_aggregate_avg_score_when_no_intersection(self) -> None:
        ballots = [
            {"model": "a", "top_3": [0, 1, 2]},
            {"model": "b", "top_3": [3, 4, 5]},
        ]
        agg = ma.aggregate_image_votes(ballots, n_candidates=6, top_n=3)
        self.assertEqual(agg["method"], "avg_score")
        self.assertEqual(len(agg["selected"]), 3)


if __name__ == "__main__":
    unittest.main()
