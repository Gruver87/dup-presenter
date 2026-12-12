"""Optional ProofPack bridge — soft dep, no merge with Media QA."""

from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

import seal_render_with_proofpack as bridge  # noqa: E402


def test_resolve_mp4_and_qa(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setattr(bridge, "ROOT", tmp_path)
    out = tmp_path / "out"
    out.mkdir()
    mp4 = out / "demo.mp4"
    qa = out / "demo_qa.json"
    mp4.write_bytes(b"fake")
    qa.write_text("{}", encoding="utf-8")
    targets = bridge.resolve_targets(slug="demo", mp4=None, also_qa=True, also_deck=None)
    assert mp4 in targets
    assert qa in targets


def test_missing_artifact_refuses(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setattr(bridge, "ROOT", tmp_path)
    (tmp_path / "out").mkdir()
    with pytest.raises(bridge.SealRenderError, match="missing"):
        bridge.resolve_targets(slug="nope", mp4=None, also_qa=False, also_deck=None)


def test_main_refuses_without_proofpack(monkeypatch: pytest.MonkeyPatch, tmp_path: Path):
    monkeypatch.setattr(bridge, "ROOT", tmp_path)
    out = tmp_path / "out"
    out.mkdir()
    (out / "x.mp4").write_bytes(b"x")
    monkeypatch.setattr(bridge, "_find_proofpack", lambda: (_ for _ in ()).throw(
        bridge.SealRenderError("refuse: proofpack not on PATH")
    ))
    rc = bridge.main(["--slug", "x"])
    assert rc == 2


def test_docs_exist():
    assert (ROOT / "docs" / "PROOFPACK_BRIDGE.md").is_file()


def test_require_qa_honesty_refuses_hard_fails(tmp_path: Path):
    mp4 = tmp_path / "x.mp4"
    qa = tmp_path / "x_qa.json"
    mp4.write_bytes(b"fake-bytes")
    qa.write_text(
        json.dumps({"ok": True, "hard_fails": 3, "sha256": "dead"}),
        encoding="utf-8",
    )
    with pytest.raises(bridge.SealRenderError, match="hard_fails"):
        bridge.require_qa_honesty(qa, mp4)


def test_require_qa_honesty_refuses_sha_mismatch(tmp_path: Path):
    mp4 = tmp_path / "x.mp4"
    qa = tmp_path / "x_qa.json"
    mp4.write_bytes(b"fake-bytes")
    real = bridge._sha256_file(mp4)
    qa.write_text(
        json.dumps({"ok": True, "hard_fails": 0, "sha256": "0" * 64}),
        encoding="utf-8",
    )
    with pytest.raises(bridge.SealRenderError, match="sha256"):
        bridge.require_qa_honesty(qa, mp4)
    qa.write_text(
        json.dumps({"ok": True, "hard_fails": 0, "sha256": real}),
        encoding="utf-8",
    )
    data = bridge.require_qa_honesty(qa, mp4)
    assert data["ok"] is True


def test_forbidden_vocab_scans_real_text():
    with pytest.raises(bridge.SealRenderError, match="forbidden"):
        bridge._assert_no_forbidden("qa", "Media QA PASS on this file")
