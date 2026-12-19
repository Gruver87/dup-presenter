"""Tests for per-slug resolved deck storage (src/generated/resolved/<slug>.json)."""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))

import build_deck as bd  # noqa: E402
import export_otio as otio  # noqa: E402


class PerSlugResolvedTests(unittest.TestCase):
    def test_skip_tts_reuses_per_slug_even_after_other_deck_overwrites_shared(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            gen = Path(td) / "generated"
            shared = gen / "deck_resolved.json"
            per_dir = gen / "resolved"
            deck_a = {"slug": "deck-a", "theme": "neon_cyber", "aspect": "16:9", "slides": [{"id": "s1"}]}
            sha_a = hashlib.sha256(b"deck-a-bytes").hexdigest()
            sha_b = hashlib.sha256(b"deck-b-bytes").hexdigest()

            res_a = {"slug": "deck-a", "aspect": "16:9", "theme": "neon_cyber", "slides": [{"id": "s1", "duration_frames": 90}]}
            bd.bind_resolved_to_deck(res_a, sha_a, only_slide="")
            res_b = {"slug": "deck-b", "aspect": "16:9", "theme": "neon_cyber", "slides": [{"id": "s1", "duration_frames": 120}]}
            bd.bind_resolved_to_deck(res_b, sha_b, only_slide="")

            with mock.patch.object(bd, "RESOLVED_JSON", shared), \
                 mock.patch.object(bd, "RESOLVED_DIR", per_dir), \
                 mock.patch.object(bd, "write_subtitles"):
                bd._write_resolved_json(res_a)
                bd._write_resolved_json(res_b)
                # Shared fallback now holds deck-b, while per-slug still has deck-a.
                self.assertEqual(json.loads(shared.read_text(encoding="utf-8"))["slug"], "deck-b")
                self.assertTrue((per_dir / "deck-a.json").is_file())

                args = argparse.Namespace(only_slide="")
                reused = bd._resolve_from_previous(args, deck_a, sha_a)
                self.assertEqual(reused["slug"], "deck-a")
                self.assertEqual(reused["slides"][0]["duration_frames"], 90)

                # Changing deck-a still fails closed even with per-slug file present.
                with self.assertRaises(bd._BuildExit):
                    bd._resolve_from_previous(args, deck_a, hashlib.sha256(b"deck-a-edited").hexdigest())

    def test_otio_finds_per_slug_resolved_after_other_deck_build(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            gen = root / "generated"
            shared = gen / "deck_resolved.json"
            per_dir = gen / "resolved"
            per_dir.mkdir(parents=True)

            deck_a_path = root / "deck-a.json"
            deck_a = {"slug": "deck-a", "slides": [{"id": "s1"}]}
            deck_a_path.write_text(json.dumps(deck_a), encoding="utf-8")
            sha_a = hashlib.sha256(deck_a_path.read_bytes()).hexdigest()

            (per_dir / "deck-a.json").write_text(
                json.dumps({"slug": "deck-a", "source_deck_sha256": sha_a, "slides": [{"id": "s1", "duration_frames": 90}]}),
                encoding="utf-8",
            )
            shared.write_text(
                json.dumps({"slug": "deck-b", "source_deck_sha256": "other", "slides": [{"id": "s1", "duration_frames": 120}]}),
                encoding="utf-8",
            )

            with mock.patch.object(otio, "RESOLVED_JSON", shared):
                got = otio._load_matching_resolved(deck_a_path, deck_a, shared)
            self.assertIsNotNone(got)
            self.assertEqual(got["slug"], "deck-a")


if __name__ == "__main__":
    unittest.main()
