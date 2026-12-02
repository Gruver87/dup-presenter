"""Structural security & fail-closed gate tests for .github/workflows/publish-pypi.yml."""

from __future__ import annotations

import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
WORKFLOW = ROOT / ".github" / "workflows" / "publish-pypi.yml"


class TestPublishPypiWorkflow(unittest.TestCase):
    def setUp(self) -> None:
        self.text = WORKFLOW.read_text(encoding="utf-8")

    def test_tag_push_trigger_without_release_race(self) -> None:
        """Publish on version tag push only — do not also listen to release:published (double upload race)."""
        self.assertRegex(self.text, r"(?m)^\s+tags:\s*$")
        self.assertIn('"v*.*.*"', self.text)
        self.assertNotIn("types: [published]", self.text)
        self.assertNotRegex(
            self.text,
            r"(?m)^\s+release:\s*$",
            "Do not combine release: [published] with push tags — causes duplicate parallel PyPI uploads",
        )

    def test_least_privilege_oidc_only_in_publish_job(self) -> None:
        """id-token: write must live only inside publish-pypi with environment: pypi."""
        matches = list(re.finditer(r"^\s+id-token:\s*write\b", self.text, re.M))
        self.assertEqual(
            len(matches),
            1,
            "id-token: write directive must appear exactly once (only in publish-pypi job)",
        )
        build_idx = self.text.index("build-and-verify:")
        pub_idx = self.text.index("publish-pypi:")
        token_idx = matches[0].start()
        self.assertGreater(pub_idx, build_idx)
        self.assertGreater(token_idx, pub_idx)
        self.assertIn("name: pypi", self.text[pub_idx:])
        self.assertIn("pypa/gh-action-pypi-publish@release/v1", self.text[pub_idx:])

    def test_publish_gated_on_tag_push_not_dispatch(self) -> None:
        """Manual workflow_dispatch must stay dry-run and never upload to PyPI."""
        pub_block = self.text[self.text.index("publish-pypi:") :]
        self.assertIn(
            "if: github.event_name == 'push' && startsWith(github.ref, 'refs/tags/v')",
            pub_block,
        )

    def test_no_long_lived_pypi_secrets_referenced(self) -> None:
        self.assertNotIn("PYPI_API_TOKEN", self.text)
        self.assertNotIn("TWINE_PASSWORD", self.text)


if __name__ == "__main__":
    unittest.main()
