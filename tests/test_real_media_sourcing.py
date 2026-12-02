"""Unit tests for Smart Real-Media sourcing (mocked network / LLM)."""
from __future__ import annotations

import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))

import real_media_sourcing as rms  # noqa: E402


def _cand(i: int, *, kind: str = "image") -> dict:
    return {
        "source": "pexels",
        "source_id": str(1000 + i),
        "kind": kind,
        "title": f"City skyline {i}",
        "description": "",
        "keywords": ["city", "skyline"],
        "creator": "Photographer",
        "license": "Pexels License",
        "license_url": "",
        "page_url": f"https://www.pexels.com/photo/{1000 + i}/",
        "asset_url": f"https://images.pexels.com/photos/{1000 + i}/a.jpg",
        "thumb_url": f"https://images.pexels.com/photos/{1000 + i}/t.jpg",
        "width": 1920,
        "height": 1080,
        "duration_sec": None,
    }


class TestRealMediaSourcing(unittest.TestCase):
    def test_fail_closed_without_llm_key(self) -> None:
        with mock.patch.dict("os.environ", {}, clear=True):
            with self.assertRaises(rms.RealMediaError) as ctx:
                rms._default_llm_call("sys", "user")
            self.assertIn("DEEPSEEK_API_KEY", str(ctx.exception))

    def test_select_top_indices_validates_json(self) -> None:
        cands = [_cand(i) for i in range(5)]

        def bad_llm(_s: str, _u: str) -> dict:
            return {"selected": [0, 1], "reason": "short"}  # need 3

        with self.assertRaises(rms.RealMediaError):
            rms.select_top_indices("city skyline", cands, llm_fn=bad_llm)

        def good_llm(_s: str, _u: str) -> dict:
            return {"selected": [2, 0, 4], "reason": "best match"}

        idxs, reason = rms.select_top_indices("city skyline", cands, llm_fn=good_llm)
        self.assertEqual(idxs, [2, 0, 4])
        self.assertEqual(reason, "best match")

    def test_passes_visual_contract_rejects_square(self) -> None:
        c = _cand(1)
        c["width"], c["height"] = 1080, 1080
        self.assertFalse(rms._passes_visual_contract(c, want_kind="image", aspect="16:9"))
        c["width"], c["height"] = 1920, 1080
        self.assertTrue(rms._passes_visual_contract(c, want_kind="image", aspect="16:9"))

    def test_apply_wires_cinema_and_credits(self) -> None:
        cands = [_cand(i) for i in range(6)]

        def llm(_s: str, _u: str) -> dict:
            return {"selected": [0, 1, 2], "reason": "ok"}

        fake_asset = {
            "file": "visual/test-rm/s1_aaaaaaaaaaaa.jpg",
            "kind": "image",
            "sha256": "a" * 64,
            "bytes": 12_000,
            "width": 1920,
            "height": 1080,
            "duration_sec": None,
            "source": "pexels",
            "source_id": "1000",
            "title": "City skyline 0",
            "creator": "Photographer",
            "license": "Pexels License",
            "license_url": "",
            "page_url": "https://www.pexels.com/photo/1000/",
            "asset_url": "https://images.pexels.com/photos/1000/a.jpg",
        }
        deck = {
            "slug": "test-rm",
            "lang": "en",
            "brand": "DUP LABS",
            "theme": "neon_cyber",
            "aspect": "16:9",
            "voice": {"engine": "edge_tts", "lang": "en", "speaker": "en-US-JennyNeural", "rate": "100%"},
            "slides": [
                {
                    "id": "s1",
                    "type": "cinema_clip",
                    "title": "City",
                    "voice_text": "A real city.",
                    "background_query": "city skyline",
                    "cinema": {"badge": "LIVE"},
                }
            ],
        }
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            with mock.patch.object(rms, "search_candidates", return_value=cands), mock.patch.object(
                rms, "fetch_selected", return_value=[fake_asset]
            ), mock.patch.object(rms, "CACHE_DIR", tmp_path / "cache"), mock.patch.object(
                rms, "OUT_DIR", tmp_path / "out"
            ), mock.patch.object(rms, "write_attribution", return_value=tmp_path / "x.txt"):
                result = rms.apply_real_media_to_deck(
                    deck, source="pexels", llm_fn=llm, use_cache=False
                )
            wired = result["deck"]
            self.assertEqual(wired["slides"][0]["cinema"]["src"], fake_asset["file"])
            self.assertNotIn("background_query", wired["slides"][0])
            self.assertTrue(wired["render"]["real_media"])
            self.assertTrue(any("City skyline" in line for line in wired["credits_lines"]))
            credits_file = tmp_path / "out" / "test-rm_visual_credits.txt"
            self.assertTrue(credits_file.is_file())

    def test_search_fail_closed_when_empty(self) -> None:
        with mock.patch.object(rms, "search_stock_items", return_value=[]), mock.patch.object(
            rms, "search_wikimedia", return_value=[]
        ), mock.patch.object(rms, "search_openverse", return_value=[]), mock.patch.object(
            rms, "search_nasa", return_value=[]
        ):
            with self.assertRaises(rms.RealMediaError) as ctx:
                rms.search_candidates("city skyline", source="all", count=6)
            self.assertIn("empty", str(ctx.exception).lower())


if __name__ == "__main__":
    unittest.main()
