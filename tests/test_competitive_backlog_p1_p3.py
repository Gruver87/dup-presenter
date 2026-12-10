"""Unit tests for competitive backlog P1–P3 modules (offline, fail-closed)."""

from __future__ import annotations

import json
import sys
import tempfile
import unittest
import zipfile
from pathlib import Path
from xml.etree.ElementTree import Element, SubElement, tostring

ROOT = Path(__file__).resolve().parents[1]
SCRIPTS = ROOT / "scripts"
if str(SCRIPTS) not in sys.path:
    sys.path.insert(0, str(SCRIPTS))

from brand_kits import BrandKitError, apply_brand_kit, enforce_brand_kit_or_raise  # noqa: E402
from c2pa_sidecar import C2PASidecarError, verify_provenance_sidecar, write_provenance_sidecar  # noqa: E402
from office_deck import OfficeDeckError, deck_from_pptx  # noqa: E402
from transcript_cut import TranscriptCutError, extract_words_from_captions, plan_keep_intervals  # noqa: E402


def _walk_strings(obj: object):
    if isinstance(obj, str):
        yield obj
    elif isinstance(obj, dict):
        for v in obj.values():
            yield from _walk_strings(v)
    elif isinstance(obj, list):
        for v in obj:
            yield from _walk_strings(v)


def _minimal_pptx(path: Path, texts: list[list[str]]) -> None:
    """Write a tiny PPTX with one slide per texts[i] text runs."""
    ns = "http://schemas.openxmlformats.org/drawingml/2006/main"
    content_types = (
        '<?xml version="1.0" encoding="UTF-8"?>'
        '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'
        '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>'
        '<Default Extension="xml" ContentType="application/xml"/>'
        '<Override PartName="/ppt/presentation.xml" '
        'ContentType="application/vnd.openxmlformats-officedocument.presentationml.presentation.main+xml"/>'
        + "".join(
            f'<Override PartName="/ppt/slides/slide{i}.xml" '
            'ContentType="application/vnd.openxmlformats-officedocument.presentationml.slide+xml"/>'
            for i in range(1, len(texts) + 1)
        )
        + "</Types>"
    )
    with zipfile.ZipFile(path, "w") as z:
        z.writestr("[Content_Types].xml", content_types)
        z.writestr(
            "ppt/presentation.xml",
            '<?xml version="1.0"?><p:presentation xmlns:p="http://schemas.openxmlformats.org/presentationml/2006/main"/>',
        )
        for i, blocks in enumerate(texts, start=1):
            sld = Element("p:sld", {"xmlns:p": "http://schemas.openxmlformats.org/presentationml/2006/main", "xmlns:a": ns})
            for t in blocks:
                el = SubElement(sld, f"{{{ns}}}t")
                el.text = t
            z.writestr(f"ppt/slides/slide{i}.xml", tostring(sld, encoding="unicode"))


class OfficeDeckTests(unittest.TestCase):
    def test_pptx_to_deck(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            pptx = Path(td) / "demo-talk.pptx"
            _minimal_pptx(pptx, [["Hello Product", "Ship faster with review"], ["Second", "Body copy here"]])
            deck = deck_from_pptx(pptx, slug="demo-talk")
            self.assertEqual(deck["slug"], "demo-talk")
            self.assertGreaterEqual(len(deck["slides"]), 3)  # 2 heroes + outro
            self.assertEqual(deck["slides"][0]["type"], "hero_3d")

    def test_refuse_empty(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            pptx = Path(td) / "empty.pptx"
            _minimal_pptx(pptx, [[]])
            with self.assertRaises(OfficeDeckError):
                deck_from_pptx(pptx)


class TranscriptCutTests(unittest.TestCase):
    def test_plan_deletions(self) -> None:
        captions = [
            {
                "start_sec": 0.0,
                "end_sec": 2.0,
                "words": [
                    {"w": "Hello", "start": 0.0, "end": 0.4},
                    {"w": "world", "start": 0.4, "end": 0.8},
                    {"w": "and", "start": 0.8, "end": 1.0},
                    {"w": "friends", "start": 1.0, "end": 1.5},
                ],
            }
        ]
        words = extract_words_from_captions(captions)
        intervals = plan_keep_intervals(words, "Hello friends")
        self.assertEqual(len(intervals), 2)
        self.assertLess(intervals[0][1], intervals[1][0])

    def test_refuse_reorder(self) -> None:
        captions = [
            {
                "start_sec": 0.0,
                "end_sec": 1.0,
                "words": [
                    {"w": "one", "start": 0.0, "end": 0.3},
                    {"w": "two", "start": 0.3, "end": 0.6},
                ],
            }
        ]
        words = extract_words_from_captions(captions)
        with self.assertRaises(TranscriptCutError):
            plan_keep_intervals(words, "two one")


class BrandEnforceTests(unittest.TestCase):
    def test_enforce_lock(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            bdir = Path(td)
            kit = {
                "id": "lock-kit",
                "name": "Lock Kit",
                "brand": "LOCKED",
                "theme": "corporate_blue",
                "aspect": "16:9",
                "caption_style": "box",
                "burn_captions": True,
                "enforce": True,
            }
            (bdir / "lock-kit.json").write_text(json.dumps(kit), encoding="utf-8")
            deck = {
                "slug": "x",
                "lang": "en",
                "brand": "OTHER",
                "theme": "corporate_blue",
                "aspect": "16:9",
                "caption_style": "box",
                "burn_captions": True,
                "brand_kit": "lock-kit",
                "voice": {"engine": "kokoro_v1", "lang": "en", "speaker": "am_michael", "rate": "100%"},
                "slides": [
                    {
                        "id": "s1",
                        "tag": "01",
                        "type": "hero_3d",
                        "title": "T",
                        "subtitle": "S",
                        "voice_text": "Hello world narration here.",
                        "cube_faces": ["A", "B", "C", "D", "E", "F"],
                    }
                ],
            }
            with self.assertRaises(BrandKitError):
                enforce_brand_kit_or_raise(deck, brands_dir=bdir)
            fixed, _ = apply_brand_kit(deck, "lock-kit", override_existing=True, brands_dir=bdir)
            enforce_brand_kit_or_raise(fixed, brands_dir=bdir)


class C2PASidecarTests(unittest.TestCase):
    def test_write_and_verify(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            media = Path(td) / "clip.mp4"
            media.write_bytes(b"\x00" * 512)
            res = write_provenance_sidecar(media, claims=["lab render"], overwrite=False)
            self.assertTrue(res["ok"])
            self.assertFalse(res["c2pa_binary_embedded"])
            v = verify_provenance_sidecar(media)
            self.assertTrue(v["match"])
            media.write_bytes(b"\x01" * 512)
            v2 = verify_provenance_sidecar(media)
            self.assertFalse(v2["match"])
            with self.assertRaises(C2PASidecarError):
                write_provenance_sidecar(media, overwrite=False)


class TranslateLangSurfaceTests(unittest.TestCase):
    def test_supported_langs(self) -> None:
        from translate_deck import SUPPORTED_TARGET_LANGS, VOICE_FOR_LANG

        for lang in ("de", "es", "fr", "pt", "zh"):
            self.assertIn(lang, SUPPORTED_TARGET_LANGS)
            self.assertEqual(VOICE_FOR_LANG[lang]["lang"], lang)


class AvatarLabTests(unittest.TestCase):
    def test_status_honest(self) -> None:
        from avatar_lab import avatar_lab_status

        st = avatar_lab_status()
        self.assertTrue(st["ok"])
        self.assertFalse(st["default"])
        self.assertIn("budget_honesty", st)
        self.assertEqual(st["budget_honesty"]["credits_per_sec"], 15)
        self.assertIn("last_receipt", st)
        # verified_live follows on-disk evidence pack only (may be true after Phase 2 lab).
        pack = ROOT / "docs" / "evidence" / "vendor_schema" / "heygen_status_endpoint.json"
        if pack.is_file():
            live = bool(json.loads(pack.read_text(encoding="utf-8")).get("verified_live"))
            self.assertEqual(st["verified_live"], live)
        blob = json.dumps(st)
        # Never leak live secret material (env var name HEYGEN_API_KEY is OK in honesty text).
        self.assertNotRegex(blob, r"(?i)(\"sk-[a-z0-9]{8,}\"|heygen[_-]?api[_-]?key\"\s*:\s*\"[^\"]{8,}\")")
        self.assertFalse(any(isinstance(v, str) and v.startswith("sk-") for v in _walk_strings(st)))


if __name__ == "__main__":
    unittest.main()
