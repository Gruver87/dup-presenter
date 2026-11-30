"""Fail-closed tests for the narrow signed-media download exemption in secret_guard.

The exemption must accept ONLY: a scoped (cinema_api._download_file) GET to a CloudFront host with a
JWT-shaped signed-URL token and no real environment secret in the URL, and must refuse everything else.
"""
from __future__ import annotations

import sys
import urllib.request
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

import secret_guard  # noqa: E402
from secret_guard import SecretLeakError, inspect_outbound_request, signed_media_download_scope  # noqa: E402

SIGNED_URL = (
    "https://dnznrvs05pmza.cloudfront.net/outputs/task-123/output.mp4"
    "?Policy=abc&Signature=def&Key-Pair-Id=K1"
    "&token=eyJhbGciOiJIUzI1NiJ9.eyJzdWIiOiIxMjM0NTY3ODkwIn0.SflKxwRJSMeKKF2QT4fwpMeJf36POk6yJV"
)


@pytest.fixture(autouse=True)
def _no_env_secrets(monkeypatch):
    monkeypatch.setattr(secret_guard, "collect_secret_env", lambda: {})


def test_signed_cdn_download_allowed_inside_scope():
    with signed_media_download_scope():
        inspect_outbound_request(SIGNED_URL)  # must not raise


def test_signed_cdn_download_refused_outside_scope():
    with pytest.raises(SecretLeakError, match="jwt_token"):
        inspect_outbound_request(SIGNED_URL)


def test_non_cloudfront_host_refused_even_inside_scope():
    url = SIGNED_URL.replace("dnznrvs05pmza.cloudfront.net", "evil.example.com")
    with signed_media_download_scope():
        with pytest.raises(SecretLeakError):
            inspect_outbound_request(url)


def test_post_refused_inside_scope():
    req = urllib.request.Request(SIGNED_URL, data=b"{}", method="POST")
    with signed_media_download_scope():
        with pytest.raises(SecretLeakError):
            inspect_outbound_request(req)


def test_auth_header_refused_inside_scope():
    req = urllib.request.Request(SIGNED_URL, headers={"Authorization": "Bearer x"}, method="GET")
    with signed_media_download_scope():
        with pytest.raises(SecretLeakError):
            inspect_outbound_request(req)


def test_real_env_secret_in_url_refused_inside_scope(monkeypatch):
    real_secret = "RealRunwayKeyValue1234567890"
    monkeypatch.setattr(secret_guard, "collect_secret_env", lambda: {"RUNWAYML_API_SECRET": real_secret})
    url = SIGNED_URL + "&leak=" + real_secret
    with signed_media_download_scope():
        with pytest.raises(SecretLeakError):
            inspect_outbound_request(url)


def test_scope_resets_after_exit():
    with signed_media_download_scope():
        pass
    with pytest.raises(SecretLeakError):
        inspect_outbound_request(SIGNED_URL)
