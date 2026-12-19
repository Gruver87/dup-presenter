"""Former silent `except: pass` sites now fail closed or report what went wrong."""

from __future__ import annotations

import contextlib
import io
import sys
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))

import build_deck  # noqa: E402
import console_post_routes  # noqa: E402
import music_library  # noqa: E402
import publish_pack  # noqa: E402


class MusicCreditsTests(unittest.TestCase):
    def _broken(self, *_a, **_k):
        raise music_library.MusicLibraryError("Malformed music catalog: catalog.json")

    def test_unreadable_catalog_with_music_refuses(self) -> None:
        resolved = {"slides": [], "music_file": "music/track.mp3"}
        with mock.patch.object(publish_pack, "music_credit_lines", side_effect=self._broken):
            with self.assertRaises(RuntimeError) as ctx:
                build_deck.collect_credits_lines("no-such-slug-credits", resolved)
        self.assertIn("attribution", str(ctx.exception))

    def test_unreadable_catalog_with_music_cue_refuses(self) -> None:
        resolved = {"slides": [{"id": "s1", "music_cue": {"track": "x.mp3"}}]}
        with mock.patch.object(publish_pack, "music_credit_lines", side_effect=self._broken):
            with self.assertRaises(RuntimeError):
                build_deck.collect_credits_lines("no-such-slug-credits", resolved)

    def test_unreadable_catalog_without_music_is_not_blocking(self) -> None:
        resolved = {"slides": [{"id": "s1"}], "credits_lines": ["- photo by A — CC BY 4.0"]}
        with mock.patch.object(publish_pack, "music_credit_lines", side_effect=self._broken):
            lines = build_deck.collect_credits_lines("no-such-slug-credits", resolved)
        self.assertEqual(lines, ["- photo by A — CC BY 4.0"])

    def test_music_lines_are_merged_and_deduplicated(self) -> None:
        resolved = {"slides": [], "credits_lines": ["- a"]}
        with mock.patch.object(publish_pack, "music_credit_lines", return_value=["- a", "- music by B — CC BY"]):
            lines = build_deck.collect_credits_lines("no-such-slug-credits", resolved)
        self.assertEqual(lines, ["- a", "- music by B — CC BY"])


class InternetSyncLoggingTests(unittest.TestCase):
    def _run(self, srv) -> str:
        err = io.StringIO()
        with contextlib.redirect_stderr(err):
            console_post_routes._sync_internet_logged(srv)
        return err.getvalue()

    def test_returned_errors_are_logged(self) -> None:
        srv = mock.Mock(INTERNET_ENABLED=True)
        srv._sync_internet_approvals.return_value = ["api.example: grant refused"]
        self.assertIn("api.example: grant refused", self._run(srv))

    def test_exception_is_logged_not_raised(self) -> None:
        srv = mock.Mock(INTERNET_ENABLED=True)
        srv._sync_internet_approvals.side_effect = OSError("grant store locked")
        self.assertIn("OSError: grant store locked", self._run(srv))

    def test_clean_sync_is_quiet(self) -> None:
        srv = mock.Mock(INTERNET_ENABLED=False)
        srv._sync_internet_approvals.return_value = []
        self.assertEqual(self._run(srv), "")


if __name__ == "__main__":
    unittest.main()
