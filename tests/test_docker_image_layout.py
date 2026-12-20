"""Guard: the Docker image must contain the dup_presenter engine package.

scripts/ shims (engine_bridge.alias) import dup_presenter.engine.* from the tree
next to scripts/. The image used to copy only scripts/, so the GHCR smoke test
failed with ModuleNotFoundError from v0.1.60 to v0.1.64 — unit CI never builds
the image, so this layout assertion keeps the failure visible on every push.
"""

from __future__ import annotations

import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


class TestDockerImageLayout(unittest.TestCase):
    def test_dockerfile_copies_engine_package_next_to_scripts(self) -> None:
        dockerfile = (ROOT / "Dockerfile").read_text(encoding="utf-8")
        self.assertRegex(
            dockerfile,
            re.compile(r"^COPY dup_presenter/ /app/dup_presenter/$", re.MULTILINE),
        )
        self.assertRegex(
            dockerfile,
            re.compile(r"^COPY scripts/ /app/scripts/$", re.MULTILINE),
        )


if __name__ == "__main__":
    unittest.main()
