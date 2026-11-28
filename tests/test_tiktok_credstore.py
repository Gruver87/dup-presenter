"""TikTok credentials in Credential Manager: persist, read priority, verified migration.

Credential Manager is replaced by an in-memory fake so these tests never touch the real store.
"""

from __future__ import annotations

import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

import credstore  # noqa: E402
import tiktok_uploader as tu  # noqa: E402


class _FakeStore:
    def __init__(self) -> None:
        self.data: dict[str, str] = {}

    def get(self, name: str) -> str | None:
        return self.data.get(name)

    def set(self, name: str, value: str) -> None:
        self.data[name] = value


class TikTokCredstoreTests(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self._tmp.name)
        self.secrets_env = self.dir / "tiktok_keys.env"
        self.store = _FakeStore()
        self._patches = [
            mock.patch.object(tu, "SECRETS_ENV", self.secrets_env),
            mock.patch.object(tu, "LOCAL_ENV", self.dir / "missing_local.env"),
            mock.patch.object(tu, "SIBLING_ENV", self.dir / "missing_sibling.env"),
            mock.patch.object(tu, "_load_windows_user_tiktok_env", return_value={}),
            mock.patch.dict(os.environ, {}, clear=False),
        ]
        for p in self._patches:
            p.start()

    def tearDown(self) -> None:
        for p in reversed(self._patches):
            p.stop()
        self._tmp.cleanup()

    def _store_on(self):
        return mock.patch.multiple(
            credstore,
            available=mock.Mock(return_value=True),
            get_secret=mock.Mock(side_effect=self.store.get),
            set_secret=mock.Mock(side_effect=self.store.set),
        )

    def test_persist_writes_to_credstore_and_leaves_file_untouched(self) -> None:
        self.secrets_env.write_text("TIKTOK_REFRESH_TOKEN=old\n", encoding="utf-8")
        with self._store_on():
            where = tu._persist_tiktok_tokens({"TIKTOK_ACCESS_TOKEN": "A1", "TIKTOK_REFRESH_TOKEN": "R1"})
        self.assertEqual(where, ["credential_manager"])
        self.assertEqual(self.store.data, {"TIKTOK_ACCESS_TOKEN": "A1", "TIKTOK_REFRESH_TOKEN": "R1"})
        self.assertEqual(self.secrets_env.read_text(encoding="utf-8"), "TIKTOK_REFRESH_TOKEN=old\n")

    def test_persist_falls_back_to_file_when_store_unavailable(self) -> None:
        self.secrets_env.write_text("TIKTOK_CLIENT_KEY=ck\n", encoding="utf-8")
        with mock.patch.object(credstore, "available", return_value=False):
            where = tu._persist_tiktok_tokens({"TIKTOK_ACCESS_TOKEN": "A2"})
        self.assertEqual(where, [str(self.secrets_env)])
        self.assertIn("TIKTOK_ACCESS_TOKEN=A2", self.secrets_env.read_text(encoding="utf-8"))

    def test_credstore_value_overrides_file_copy(self) -> None:
        self.secrets_env.write_text("TIKTOK_ACCESS_TOKEN=from_file\n", encoding="utf-8")
        self.store.data["TIKTOK_ACCESS_TOKEN"] = "from_store"
        with self._store_on():
            info = tu.load_tiktok_env()
        self.assertEqual(os.environ["TIKTOK_ACCESS_TOKEN"], "from_store")
        self.assertIn("credential_manager", info["sources"])
        self.assertTrue(info["credential_manager"])

    def test_store_read_error_is_raised_not_swallowed(self) -> None:
        def boom(name: str) -> str:
            raise credstore.CredStoreError("CredReadW failed (test)")

        with mock.patch.multiple(
            credstore, available=mock.Mock(return_value=True), get_secret=mock.Mock(side_effect=boom)
        ):
            with self.assertRaises(credstore.CredStoreError):
                tu.load_tiktok_env()

    def test_migration_moves_values_and_removes_file_after_verification(self) -> None:
        self.secrets_env.write_text(
            "TIKTOK_CLIENT_KEY=ck\nTIKTOK_CLIENT_SECRET=cs\n", encoding="utf-8"
        )
        with self._store_on():
            res = tu.migrate_secrets_file_to_credstore(remove_file=True)
        self.assertTrue(res["ok"])
        self.assertEqual(res["migrated"], ["TIKTOK_CLIENT_KEY", "TIKTOK_CLIENT_SECRET"])
        self.assertTrue(res["file_removed"])
        self.assertFalse(self.secrets_env.exists())
        self.assertEqual(self.store.data["TIKTOK_CLIENT_SECRET"], "cs")

    def test_migration_keeps_file_when_read_back_mismatches(self) -> None:
        self.secrets_env.write_text("TIKTOK_CLIENT_KEY=ck\n", encoding="utf-8")

        def corrupt_set(name: str, value: str) -> None:
            self.store.data[name] = value + "X"  # simulate a store that did not keep the value

        with mock.patch.multiple(
            credstore,
            available=mock.Mock(return_value=True),
            get_secret=mock.Mock(side_effect=self.store.get),
            set_secret=mock.Mock(side_effect=corrupt_set),
        ):
            res = tu.migrate_secrets_file_to_credstore(remove_file=True)
        self.assertFalse(res["ok"])
        self.assertEqual(res["mismatched"], ["TIKTOK_CLIENT_KEY"])
        self.assertTrue(self.secrets_env.exists(), "file must survive a failed verification")

    def test_migration_refuses_when_store_unavailable(self) -> None:
        self.secrets_env.write_text("TIKTOK_CLIENT_KEY=ck\n", encoding="utf-8")
        with mock.patch.object(credstore, "available", return_value=False):
            with self.assertRaises(RuntimeError):
                tu.migrate_secrets_file_to_credstore(remove_file=True)
        self.assertTrue(self.secrets_env.exists())


if __name__ == "__main__":
    unittest.main()
