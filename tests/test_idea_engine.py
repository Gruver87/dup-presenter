"""Unit & fail-closed tests for the built-in Idea Engine (Phase A)."""

from __future__ import annotations

import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))

from build_deck import validate_deck  # noqa: E402
from idea_engine import (  # noqa: E402
    GENRE_CATALOG,
    IdeaDeckExistsError,
    IdeaEngineError,
    assess_topic_complexity,
    auto_fix_deck,
    build_cinema_system_prompt,
    critique_deck,
    generate_ideas,
    idea_to_deck,
    slugify_topic,
    visual_research_brief,
    write_idea_deck,
)
from mcp_server import handle_tool_call  # noqa: E402


class IdeaEngineTests(unittest.TestCase):
    def test_template_ideas_cover_all_genres_and_convert_to_valid_decks(self) -> None:
        for lang in ("ru", "en"):
            res = generate_ideas("DUP Protocol", lang=lang, genre="all", count=7, mode="template")
            self.assertTrue(res["ok"])
            self.assertEqual(res["source"], "template")
            self.assertEqual(len(res["ideas"]), 7)
            seen_genres = {item["genre"] for item in res["ideas"]}
            self.assertEqual(seen_genres, {g["id"] for g in GENRE_CATALOG})

            for idea in res["ideas"]:
                deck = idea_to_deck(idea)
                validate_deck(deck)
                self.assertEqual(deck["lang"], lang)
                self.assertGreaterEqual(len(deck["slides"]), 3)

    def test_genre_filter_prioritizes_requested_genre(self) -> None:
        res = generate_ideas("Python vs Rust", lang="en", genre="versus_battle", count=3, mode="template")
        self.assertEqual(res["ideas"][0]["genre"], "versus_battle")

    def test_display_topic_from_markdown_brief(self) -> None:
        from idea_engine import _display_topic, idea_to_deck

        brief = "# Agent Video Factory short\n\n" + ("long body sentence. " * 40)
        self.assertEqual(_display_topic(brief), "Agent Video Factory short")
        res = generate_ideas(brief, lang="en", genre="short_60s", count=1, mode="template")
        deck = idea_to_deck(res["ideas"][0], brand="DUP LABS")
        quote = next(s for s in deck["slides"] if s.get("type") == "quote")
        self.assertLessEqual(len(str(quote.get("title") or "")), 220)

    def test_write_idea_deck_refuses_overwrite_by_default(self) -> None:
        res = generate_ideas("L1 Storage", lang="ru", genre="short_60s", count=1, mode="template")
        idea = res["ideas"][0]
        with tempfile.TemporaryDirectory() as tmp:
            tmp_dir = Path(tmp)
            deck, path = write_idea_deck(idea, tmp_dir, slug="l1-storage-short")
            self.assertTrue(path.is_file())
            self.assertEqual(deck["aspect"], "9:16")
            self.assertEqual(deck["caption_style"], "bold")

            with self.assertRaises(IdeaDeckExistsError):
                write_idea_deck(idea, tmp_dir, slug="l1-storage-short", overwrite=False)

            # Overwrite=True succeeds
            _, path2 = write_idea_deck(idea, tmp_dir, slug="l1-storage-short", overwrite=True)
            self.assertEqual(path, path2)

    def test_multi_agent_refused_in_template_mode(self) -> None:
        with self.assertRaises(IdeaEngineError) as ctx:
            generate_ideas("Valid Topic", mode="template", multi_agent=True)
        self.assertIn("multi-agent", str(ctx.exception).lower())

    def test_fail_closed_on_bad_input_and_unreachable_ollama(self) -> None:
        with self.assertRaises(IdeaEngineError):
            generate_ideas("a", mode="template")
        with self.assertRaises(IdeaEngineError):
            generate_ideas("Valid Topic", genre="nonexistent_genre", mode="template")
        with self.assertRaises(IdeaEngineError):
            generate_ideas("Valid Topic", count=99, mode="template")
        # Unreachable Ollama MUST fail closed, never silently return templates
        with self.assertRaises(IdeaEngineError):
            generate_ideas("Valid Topic", mode="ollama", host="http://127.0.0.1:1")

    def test_default_local_model_is_dup_presenter(self) -> None:
        from idea_engine import DEFAULT_OLLAMA_MODEL

        self.assertEqual(DEFAULT_OLLAMA_MODEL, "dup-presenter")

    def test_slugify_transliterates_cyrillic(self) -> None:
        self.assertEqual(slugify_topic("Как работает блокчейн!"), "kak-rabotaet-blokcheyn")

    def test_mcp_generate_ideas_tool(self) -> None:
        res = handle_tool_call("generate_ideas", {"topic": "Zero-Float Ledger", "lang": "en", "count": 3, "mode": "template"})
        self.assertTrue(res["ok"])
        self.assertEqual(len(res["ideas"]), 3)
        self.assertIn("assessment", res)
        self.assertIn("recommended_preset", res["assessment"])

    def test_assess_topic_complexity_auto_selects_tools_and_presets(self) -> None:
        deep = assess_topic_complexity("Архитектура L1 блокчейна Rust consensus libp2p", lang="ru")
        self.assertEqual(deep["complexity"], "deep")
        self.assertEqual(deep["recommended_preset"], "cinema_cosmos")
        self.assertIn("protocol_cosmos", deep["recommended_tools"])

        vs = assess_topic_complexity("Python vs Rust", genre="versus_battle", lang="en")
        self.assertEqual(vs["recommended_voice_mode"], "podcast")
        self.assertIn("versus_split", vs["recommended_tools"])

        short = assess_topic_complexity("Crypto tip", genre="short_60s", lang="en")
        self.assertEqual(short["recommended_preset"], "fast_shorts")
        self.assertIn("stat_burst", short["recommended_tools"])

    def test_critique_deck_flags_missing_visuals_duplicates_and_bad_short_captions(self) -> None:
        weak_deck = {
            "slug": "weak",
            "lang": "ru",
            "aspect": "9:16",
            "caption_style": "box",
            "slides": [
                {"id": "s1", "type": "kpi", "title": "A", "voice_text": "Раз два"},
                {"id": "s2", "type": "kpi", "title": "B", "voice_text": " ".join(["слово"] * 100)},
                {"id": "s3", "type": "quote", "title": "C", "voice_text": "Нормальный текст на восемь разных слов здесь."},
                {"id": "s4", "type": "timeline", "title": "D", "voice_text": "Ещё один нормальный текст для четвёртого слайда."},
            ],
        }
        report = critique_deck(weak_deck)
        self.assertTrue(report["ok"])
        self.assertLess(report["score"], 70)
        self.assertGreaterEqual(len(report["add"]), 2)      # no hook, no visual, no outro
        self.assertGreaterEqual(len(report["remove"]), 2)   # duplicate kpi + >95 words
        self.assertGreaterEqual(len(report["upgrade"]), 2)  # short voice + 9:16 box captions

    def test_auto_fix_deck_repairs_short_captions_preset_and_outro(self) -> None:
        deck = {
            "slug": "autofix-test",
            "lang": "en",
            "theme": "neon_cyber",
            "aspect": "9:16",
            "caption_style": "box",
            "voice": {"engine": "kokoro_v1", "lang": "en", "speaker": "am_michael"},
            "slides": [
                {
                    "id": "s1",
                    "tag": "HOOK",
                    "type": "stat_burst",
                    "title": "Fast Hook",
                    "voice_text": "One clear insight delivered in sixty seconds without fluff.",
                    "stat_burst": {"headline": "60 SEC", "caption": "Fast vertical breakdown"},
                }
            ],
        }
        fixed, changes = auto_fix_deck(deck)
        self.assertEqual(fixed["caption_style"], "bold")
        self.assertEqual(fixed["director_preset"], "fast_shorts")
        self.assertEqual(fixed["slides"][-1]["type"], "outro_3d")
        self.assertEqual(len(changes), 3)

    def test_cinema_director_rules_anti_reuse_and_visual_research(self) -> None:
        prompt = build_cinema_system_prompt(count=3, lang="ru", genre="tech_explainer")
        for needle in ("ANTI-REUSE", "PRE-PRODUCTION VISUAL RESEARCH", "3-ACT CINEMATIC DRAMATURGY", "music_cue", "back-to-back"):
            self.assertIn(needle, prompt)

        res = generate_ideas("Квантовый реактор верификации", lang="ru", genre="tech_explainer", count=2, mode="template")
        brief = res["preproduction_research"]
        self.assertTrue(brief["anti_reuse"])
        self.assertGreaterEqual(len(brief["suggested_queries"]), 3)
        self.assertIn("act_1", brief["dramaturgy"])
        self.assertIn("act_2", brief["dramaturgy"])
        self.assertIn("act_3", brief["dramaturgy"])
        self.assertEqual(brief["anti_reuse"], visual_research_brief("x", lang="en")["anti_reuse"])

        # Critique must flag recycled archive/legacy markers and missing 3-act music_cue arc
        reused_deck = {
            "slug": "reused-test",
            "lang": "ru",
            "music": {"enabled": True, "file": "bg.mp3"},
            "slides": [
                {"id": "s1", "type": "stat_burst", "title": "A", "voice_text": "Десять слов для нормального хука на первом слайде прямо сейчас."},
                {"id": "s2", "type": "cinema_clip", "title": "B", "cinema": {"src": "decks/archive/old_showreel.mp4"}, "voice_text": "Десять слов про сцену из старого архива для проверки правила."},
                {"id": "s3", "type": "chart_story", "title": "C", "voice_text": "Десять слов про развитие сюжета и кульминацию второго акта."},
                {"id": "s4", "type": "outro_3d", "title": "D", "voice_text": "Десять слов финального вывода и красивого завершения нашего фильма."},
            ],
        }
        report = critique_deck(reused_deck)
        self.assertTrue(any("Anti-Reuse" in tip for tip in report["remove"]))
        self.assertTrue(any("music_cue" in tip for tip in report["upgrade"]))


if __name__ == "__main__":
    unittest.main()
