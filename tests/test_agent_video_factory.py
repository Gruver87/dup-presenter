"""Agent Video Factory — planner overlay (no render / no Cred Manager changes)."""

from __future__ import annotations

import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SCRIPTS = ROOT / "scripts"
if str(SCRIPTS) not in sys.path:
    sys.path.insert(0, str(SCRIPTS))

import agent_video_factory as avf  # noqa: E402


class TestAgentVideoFactory(unittest.TestCase):
    def test_profiles_cover_expected_keys(self) -> None:
        self.assertEqual(
            set(avf.PROFILES),
            {"product", "pitch", "changelog", "short", "lesson"},
        )

    def test_unknown_profile_fails_closed(self) -> None:
        with self.assertRaises(avf.AgentVideoFactoryError):
            avf.plan_agent_video("x", profile="not-a-profile")

    def test_dry_run_plan_has_mcp_steps_and_no_write(self) -> None:
        res = avf.plan_agent_video(
            "DUP Labs product explainer for agents",
            profile="product",
            lang="en",
            mode="template",
            write=False,
        )
        self.assertTrue(res["ok"])
        self.assertEqual(res["schema"], "dup-agent-video-factory/1")
        self.assertFalse(res["written"])
        self.assertIn("mcp_steps", res)
        self.assertGreaterEqual(len(res["mcp_steps"]), 6)
        tools = [s["tool"] for s in res["mcp_steps"]]
        self.assertIn("run_media_qa", tools)
        self.assertIn("Media QA", res["honesty"])
        self.assertIsNotNone(res.get("stop_reason"))

    def test_cli_dry_run_json(self) -> None:
        code = avf.main(["Quiet SaaS launch demo", "--profile", "pitch"])
        # doctor_ok → 0; schema errors → 1; factory error → 2
        self.assertIn(code, (0, 1))

    def test_skill_rule_and_guide_exist(self) -> None:
        self.assertTrue((ROOT / "skills/dup-presenter/rules/agent-video-factory.md").is_file())
        self.assertTrue((ROOT / "docs/guides/AGENT_VIDEO_FACTORY.md").is_file())
        skill = (ROOT / "skills/dup-presenter/SKILL.md").read_text(encoding="utf-8")
        self.assertIn("Agent Video Factory", skill)
        self.assertIn("agent-video-factory.md", skill)


if __name__ == "__main__":
    unittest.main()
