"""scripts/bench_build.py: renders with --render and never reports a stale Media QA file as this run's result."""

from __future__ import annotations

import json
import os
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))

import bench_build  # noqa: E402

QA_PASS = {"ok": True, "hard_fails": 0, "duration_sec": 4.0, "bytes": 1000, "audio": {"integrated_lufs": -16.0}}


class BenchBuildTests(unittest.TestCase):
    def _run(self, *, write_qa: bool, stale: bool) -> tuple[dict, list[str]]:
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            (root / "out").mkdir()
            qa_path = root / "out" / "demo_draft_qa.json"
            if stale:
                qa_path.write_text(json.dumps(QA_PASS), encoding="utf-8")
                old = time.time() - 3600
                os.utime(qa_path, (old, old))
            seen: list[str] = []

            def fake_run(cmd, **_kw):
                seen.extend(cmd)
                if write_qa:
                    qa_path.write_text(json.dumps(QA_PASS), encoding="utf-8")
                return subprocess.CompletedProcess(cmd, 0, "", "")

            with mock.patch.object(bench_build, "ROOT", root), mock.patch.object(bench_build.subprocess, "run", fake_run):
                report = bench_build.run_benchmark(root / "demo.json", out_dir=root / "bench")
            return report, seen

    def test_passes_render_flag(self) -> None:
        _, cmd = self._run(write_qa=True, stale=False)
        self.assertIn("--render", cmd)
        self.assertIn("--draft", cmd)

    def test_fresh_qa_pass_is_ok(self) -> None:
        report, _ = self._run(write_qa=True, stale=False)
        self.assertTrue(report["ok"])
        self.assertEqual(report["qa"]["integrated_lufs"], -16.0)
        self.assertEqual(report["qa_error"], "")

    def test_stale_qa_report_is_not_this_run(self) -> None:
        report, _ = self._run(write_qa=False, stale=True)
        self.assertFalse(report["ok"])
        self.assertIsNone(report["qa"])
        self.assertIn("predates this run", report["qa_error"])

    def test_missing_qa_report_is_not_ok(self) -> None:
        report, _ = self._run(write_qa=False, stale=False)
        self.assertFalse(report["ok"])
        self.assertIn("no Media QA report", report["qa_error"])


if __name__ == "__main__":
    unittest.main()
