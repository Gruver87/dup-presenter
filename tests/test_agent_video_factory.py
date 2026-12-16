"""Agent Video Factory — planner overlay (no render / no Cred Manager changes)."""

from __future__ import annotations

import io
import sys
import unittest
from contextlib import redirect_stdout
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
        for meta in avf.PROFILES.values():
            self.assertTrue((ROOT / "config" / "brands" / f"{meta['default_brand_kit']}.json").is_file())
            self.assertTrue((ROOT / "docs" / "guides" / "factory_briefs" / meta["sample_brief"]).is_file())

    def test_list_factory_briefs(self) -> None:
        rows = avf.list_factory_briefs()
        self.assertEqual(len(rows), 5)
        self.assertTrue(all(r["brief"] for r in rows))

    def test_unknown_profile_fails_closed(self) -> None:
        with self.assertRaises(avf.AgentVideoFactoryError):
            avf.plan_agent_video("x", profile="not-a-profile")

    def test_unknown_brand_kit_fails_closed(self) -> None:
        with self.assertRaises(avf.AgentVideoFactoryError):
            avf.plan_agent_video("x", profile="product", brand_kit="no-such-kit")

    def test_dry_run_plan_includes_brand_kit_step(self) -> None:
        res = avf.plan_agent_video(
            "DUP Labs product explainer for agents",
            profile="product",
            lang="en",
            mode="template",
            write=False,
        )
        self.assertTrue(res["ok"])
        self.assertEqual(res["brand_kit"], "dup-labs")
        tools = [s["tool"] for s in res["mcp_steps"]]
        self.assertEqual(tools[1], "apply_brand_kit")
        self.assertIn("run_media_qa", tools)
        self.assertGreaterEqual(len(res["mcp_steps"]), 8)
        self.assertFalse(res["written"])
        self.assertIn("draft_from_prompt", res["factory_ran"])
        self.assertIn("preview_stills", res["agent_next"])
        self.assertIn("run_media_qa", res["agent_next"])
        self.assertEqual(res["mcp_steps"][2]["status"], "done")
        self.assertEqual(res["mcp_steps"][3]["executor"], "agent_mcp")
        cli_tools = [c["tool"] for c in res["agent_cli"]]
        self.assertIn("render_deck", cli_tools)
        self.assertIn("run_media_qa", cli_tools)

    def test_use_sample_brief(self) -> None:
        res = avf.plan_agent_video(
            "",
            profile="short",
            use_sample_brief=True,
            write=False,
        )
        self.assertTrue(res["ok"])
        self.assertTrue(str(res.get("brief_path") or "").endswith("short.md"))
        self.assertEqual(res["brand_kit"], "saas-clean")
        quote_titles = [
            str(s.get("title") or "")
            for s in (res.get("deck") or {}).get("slides") or []
            if s.get("type") == "quote"
        ]
        self.assertTrue(all(1 <= len(t) <= 220 for t in quote_titles))

    def test_all_sample_briefs_plan(self) -> None:
        for name in avf.PROFILES:
            with self.subTest(profile=name):
                res = avf.plan_agent_video(
                    "",
                    profile=name,
                    use_sample_brief=True,
                    write=False,
                )
                self.assertTrue(res["ok"], msg=name)
                self.assertEqual(res["mcp_steps"][1]["tool"], "apply_brand_kit")

    def test_write_applies_brand_kit(self) -> None:
        import json

        slug = "zz-factory-brand-write-smoke"
        deck_file = ROOT / "decks" / f"{slug}.json"
        try:
            res = avf.plan_agent_video(
                "Factory brand write smoke",
                profile="product",
                lang="en",
                mode="template",
                slug=slug,
                write=True,
                overwrite=True,
            )
            self.assertTrue(res["written"])
            self.assertTrue(res["brand_applied"])
            self.assertEqual(res["mcp_steps"][1]["status"], "done")
            self.assertTrue(res["doctor_ok"])
            self.assertTrue(deck_file.is_file())
            data = json.loads(deck_file.read_text(encoding="utf-8"))
            self.assertEqual(data.get("brand_kit"), "dup-labs")
            self.assertEqual(res["mcp_steps"][2]["status"], "done")
            self.assertIn("deck_doctor", res["factory_ran"])
            self.assertIn("render_deck", res["agent_next"])
            manifest = ROOT / "out" / "factory" / slug / "plan.json"
            self.assertTrue(manifest.is_file())
            self.assertTrue(str(res.get("manifest_path") or "").endswith("plan.json"))
            man = json.loads(manifest.read_text(encoding="utf-8"))
            self.assertIn("Factory planner artifact", man.get("manifest_note", ""))
        finally:
            if deck_file.is_file():
                deck_file.unlink()

    def test_preview_stills_mocked(self) -> None:
        from unittest import mock

        slug = "zz-factory-preview-smoke"
        deck_file = ROOT / "decks" / f"{slug}.json"
        stills = ROOT / "out" / f"{slug}_s1_stills"
        try:
            with mock.patch.object(avf, "_run_preview_stills") as preview:
                preview.return_value = {
                    "stills_dir": f"out/{slug}_s1_stills",
                    "pngs": ["s1.png"],
                    "slide_id": "s1",
                }
                res = avf.plan_agent_video(
                    "Factory preview smoke",
                    profile="product",
                    slug=slug,
                    write=True,
                    overwrite=True,
                    preview_stills=True,
                )
            self.assertEqual(res["mcp_steps"][3]["status"], "done")
            self.assertEqual(res["mcp_steps"][3]["executor"], "factory")
            self.assertIn("preview_stills", res["factory_ran"])
            self.assertNotIn("preview_stills", res["agent_next"])
            self.assertIn("render_deck", res["agent_next"])
            preview.assert_called_once()
        finally:
            if deck_file.is_file():
                deck_file.unlink()
            if stills.is_dir():
                for p in stills.glob("*"):
                    p.unlink()
                stills.rmdir()

    def test_preview_stills_requires_write(self) -> None:
        with self.assertRaises(avf.AgentVideoFactoryError):
            avf.plan_agent_video("x", profile="product", preview_stills=True, write=False)

    def test_render_draft_mocked(self) -> None:
        from unittest import mock

        slug = "zz-factory-render-draft-smoke"
        deck_file = ROOT / "decks" / f"{slug}.json"
        try:
            with mock.patch.object(avf, "_start_render_draft") as start:
                start.return_value = {
                    "started": True,
                    "pid": 4242,
                    "slug": slug,
                    "draft": True,
                    "skip_tts": True,
                    "log": f"out/{slug}_draft_build.log",
                    "mp4": f"out/{slug}_draft.mp4",
                    "poll": f"python scripts/agent_video_factory.py --render-status {slug}",
                    "note": "Background draft render started.",
                }
                res = avf.plan_agent_video(
                    "Factory render draft smoke",
                    profile="product",
                    slug=slug,
                    write=True,
                    overwrite=True,
                    render_draft=True,
                )
            self.assertEqual(res["mcp_steps"][4]["status"], "started")
            self.assertEqual(res["mcp_steps"][4]["executor"], "factory")
            self.assertIn("render_deck", res["factory_ran"])
            self.assertIn("run_media_qa", res["agent_next"])
            self.assertTrue(res["render_draft"]["started"])
            self.assertIn("run_media_qa", res["stop_reason"] or "")
            start.assert_called_once()
        finally:
            if deck_file.is_file():
                deck_file.unlink()

    def test_render_status_not_started(self) -> None:
        st = avf.render_draft_status("zz-factory-status-missing")
        self.assertEqual(st["status"], "not_started")
        code = avf.main(["--render-status", "zz-factory-status-missing"])
        self.assertEqual(code, 1)

    def test_render_draft_requires_write(self) -> None:
        with self.assertRaises(avf.AgentVideoFactoryError):
            avf.plan_agent_video("x", profile="product", render_draft=True, write=False)

    def test_media_qa_refuses_before_finished(self) -> None:
        with self.assertRaises(avf.AgentVideoFactoryError) as ctx:
            avf.run_factory_media_qa("zz-factory-qa-missing")
        self.assertIn("not finished", str(ctx.exception).lower())

    def test_media_qa_pass_mocked(self) -> None:
        from unittest import mock

        slug = "zz-factory-qa-pass"
        mp4 = ROOT / "out" / f"{slug}_draft.mp4"
        mp4.parent.mkdir(parents=True, exist_ok=True)
        mp4.write_bytes(b"\x00" * 12_000)
        try:
            with mock.patch.object(avf, "render_draft_status") as st, mock.patch.object(
                avf, "run_media_qa"
            ) as qa:
                st.return_value = {
                    "status": "finished",
                    "exit_code": 0,
                    "mp4_exists": True,
                }
                qa.return_value = {"ok": True, "hard_fails": 0, "checks": []}
                res = avf.run_factory_media_qa(slug)
                self.assertTrue(res["ok"])
                self.assertEqual(res["hard_fails"], 0)
                self.assertIn("Media QA passed", res["honesty"])
                with mock.patch.object(avf, "run_factory_media_qa", return_value=res):
                    code = avf.main(["--media-qa", slug])
                self.assertEqual(code, 0)
        finally:
            mp4.unlink(missing_ok=True)
            report = ROOT / "out" / "factory" / slug / "media_qa.json"
            report.unlink(missing_ok=True)

    def test_write_pptx_export(self) -> None:
        slug = "zz-factory-pptx-smoke"
        deck_file = ROOT / "decks" / f"{slug}.json"
        pptx_file = ROOT / "out" / "factory" / slug / f"{slug}.pptx"
        try:
            res = avf.plan_agent_video(
                "Factory pptx smoke",
                profile="product",
                slug=slug,
                write=True,
                overwrite=True,
                pptx=True,
            )
            self.assertTrue(res["doctor_ok"])
            self.assertTrue(str(res.get("pptx_path") or "").endswith(".pptx"))
            self.assertTrue(pptx_file.is_file())
            self.assertIn("export_pptx", res["factory_ran"])
        finally:
            if deck_file.is_file():
                deck_file.unlink()

    def test_write_skip_brand_kit(self) -> None:
        import json

        slug = "zz-factory-skip-brand-smoke"
        deck_file = ROOT / "decks" / f"{slug}.json"
        try:
            res = avf.plan_agent_video(
                "Factory skip brand smoke",
                profile="product",
                slug=slug,
                write=True,
                overwrite=True,
                skip_brand_kit=True,
            )
            self.assertTrue(res["written"])
            self.assertFalse(res["brand_applied"])
            self.assertEqual(res["mcp_steps"][1]["status"], "skipped")
            data = json.loads(deck_file.read_text(encoding="utf-8"))
            self.assertNotEqual(data.get("brand_kit"), "dup-labs")
        finally:
            if deck_file.is_file():
                deck_file.unlink()

    def test_cli_list_briefs_and_dry_run(self) -> None:
        buf = io.StringIO()
        with redirect_stdout(buf):
            code = avf.main(["--list-briefs"])
        self.assertEqual(code, 0)
        self.assertIn("factory_briefs", buf.getvalue())
        buf2 = io.StringIO()
        with redirect_stdout(buf2):
            code2 = avf.main(["Quiet SaaS launch demo", "--profile", "pitch"])
        self.assertIn(code2, (0, 1))

    def test_skill_rule_and_guide_exist(self) -> None:
        self.assertTrue((ROOT / "skills/dup-presenter/rules/agent-video-factory.md").is_file())
        self.assertTrue((ROOT / "docs/guides/AGENT_VIDEO_FACTORY.md").is_file())
        skill = (ROOT / "skills/dup-presenter/SKILL.md").read_text(encoding="utf-8")
        self.assertIn("Agent Video Factory", skill)
        self.assertIn("agent-video-factory.md", skill)
        self.assertIn("factory_briefs", skill)


if __name__ == "__main__":
    unittest.main()
