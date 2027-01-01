"""Console GET dispatcher: route table completeness and pattern-route selection."""

from __future__ import annotations

import json
import os
import sys
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))

import console_get_files  # noqa: E402
import console_get_routes  # noqa: E402

EXACT = {
    "/api/live", "/api/health", "/api/product/status", "/api/scratch", "/api/studio/status", "/api/state", "/api/internet", "/api/power", "/api/env/check", "/api/env/doctor",
    "/api/avatar/lab", "/api/vendor/schema", "/api/cinema/budget", "/api/brands", "/api/pronunciation",
    "/api/actors/catalog", "/api/3d/models", "/api/3d/export-fbx",
    "/api/deck", "/api/storyboard", "/api/preview/resolved", "/api/sequence",
    "/api/qa/videos", "/api/reframe/windows", "/api/qa/flags", "/api/qa/frames", "/api/qa/frame-full",
    "/api/qa/compare", "/api/qa/contact-sheet",
    "/api/media/catalog", "/api/media/hub", "/api/music/hub", "/api/polyhaven/search", "/api/polyhaven/local",
    "/api/music/catalog", "/api/assets/inspect", "/api/assets/search",
    "/api/art/gallery", "/api/art/styles", "/api/art/ui-presets", "/api/art/studio", "/api/art/status",
    "/api/tl/projects", "/api/tl/project", "/api/tl/job", "/api/tl/recipes", "/api/tl/workers", "/api/tl/jobs",
    "/api/tl/models",
}

PATTERN_CASES = {
    "/qa-frame/my-slug/frame_01.jpg": "_get_qa_frame",
    "/qa-frame/my-slug/full_00001500.jpg": "_get_qa_frame",
    "/storyboard/my-slug/r0.jpg": "_get_storyboard_frame",
    "/video/my-slug.mp4": "_get_video",
    "/out/my-slug.srt": "_get_out_asset",
    "/work/timeline/proj/media/a.png": "_get_timeline_media",
    "/work/sequence/proj/frame_01.png": "_get_sequence_file",
    "/voice/my-slug/s1.wav": "_get_voice_wav",
    "/work/blender/job/frame_01.png": "_get_blender_file",
    "/public/visual/a.png": "_get_public_media",
}


def _pattern_handler(path: str) -> str | None:
    hits = [fn.__name__ for matches, fn in console_get_files.PATTERN_ROUTES if matches(path)]
    if len(hits) > 1:
        raise AssertionError(f"{path} matches several pattern routes: {hits}")
    return hits[0] if hits else None


class _FakeHandler:
    def __init__(self) -> None:
        self.sent: list[tuple[int, dict]] = []

    def _json(self, status: int, payload: dict) -> None:
        self.sent.append((status, payload))


class GetRouteTableTests(unittest.TestCase):
    def test_exact_table_is_complete(self) -> None:
        self.assertEqual(set(console_get_routes._EXACT_GET_ROUTES), EXACT)

    def test_pattern_routes_pick_one_handler(self) -> None:
        for path, name in PATTERN_CASES.items():
            with self.subTest(path=path):
                self.assertEqual(_pattern_handler(path), name)

    def test_near_misses_fall_through(self) -> None:
        for path in ("/qa-frame/x/frame_1.jpg", "/storyboard/x/r0.png", "/video/x.webm", "/voice/x/s1.mp3", "/api/nope"):
            with self.subTest(path=path):
                self.assertIsNone(_pattern_handler(path))
                self.assertNotIn(path, console_get_routes._EXACT_GET_ROUTES)

    def test_exact_paths_never_hit_patterns(self) -> None:
        for path in EXACT:
            self.assertIsNone(_pattern_handler(path), path)

    def test_unknown_path_answers_404(self) -> None:
        h = _FakeHandler()
        console_get_routes.dispatch_get(h, SimpleNamespace(path="/api/nope", query=""), {}, None)
        self.assertEqual(h.sent, [(404, {"ok": False, "error": "Not found"})])

    def test_env_check_route_reports_without_values(self) -> None:
        h = _FakeHandler()
        calls = []
        ctx = SimpleNamespace(load_user_env_into_os=lambda: calls.append(1))
        env = {"DUP_IDEA_TIMEOUT_SEC": "VALUE-NOT-ECHOED", "FAL_KEY": "abcdef123456"}
        with mock.patch.dict(os.environ, env, clear=True):
            console_get_routes._EXACT_GET_ROUTES["/api/env/check"](ctx, h, SimpleNamespace(path="/api/env/check", query=""), {}, None)
        self.assertEqual(calls, [1])
        status, payload = h.sent[0]
        self.assertEqual(status, 200)
        self.assertFalse(payload["ok"])
        self.assertEqual([i["name"] for i in payload["issues"]], ["DUP_IDEA_TIMEOUT_SEC"])
        self.assertNotIn("VALUE-NOT-ECHOED", json.dumps(payload))
        self.assertNotIn("abcdef123456", json.dumps(payload))

    def test_duplicate_routes_are_rejected(self) -> None:
        def handler(*_a):
            return None

        with self.assertRaisesRegex(RuntimeError, "duplicate GET routes"):
            console_get_routes._merge({"/a": handler}, {"/a": handler})


if __name__ == "__main__":
    unittest.main()
