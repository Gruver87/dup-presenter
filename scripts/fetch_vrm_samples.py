"""Fetch pinned, real VRM sample models for live import tests (fail-closed).

Why this exists: real VRM files are binary, and their licenses differ per upstream repo. We do NOT commit
them. Instead each sample is pinned to an upstream commit SHA and a SHA-256 digest. A download whose
digest does not match is rejected and removed; nothing is silently accepted.

Only MIT-licensed upstream samples are listed. Samples without a detectable license are excluded on purpose.

Usage:
    python scripts/fetch_vrm_samples.py                 # downloads into .cache/vrm_samples
    python scripts/fetch_vrm_samples.py --dest <dir>
"""

from __future__ import annotations

import argparse
import hashlib
import os
import sys
import urllib.request
from dataclasses import dataclass
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DEFAULT_DEST = ROOT / ".cache" / "vrm_samples"
DOWNLOAD_TIMEOUT_S = 180
MAX_SAMPLE_BYTES = 50 * 1024 * 1024  # same ceiling as actor_catalog.MAX_GLB_BYTES


class VrmSampleFetchError(RuntimeError):
    """Raised when a pinned sample cannot be downloaded or fails its digest check."""


@dataclass(frozen=True)
class VrmSample:
    file_name: str
    expected_vrm_version: str
    repo: str
    commit: str
    path_in_repo: str
    sha256: str
    license_spdx: str

    @property
    def url(self) -> str:
        return f"https://raw.githubusercontent.com/{self.repo}/{self.commit}/{self.path_in_repo}"


SAMPLES: tuple[VrmSample, ...] = (
    VrmSample(
        file_name="VRM1_Constraint_Twist_Sample.vrm",
        expected_vrm_version="1.0",
        repo="pixiv/three-vrm",
        commit="5a3242b66124386c32b085c6693d9059040e72e5",
        path_in_repo="packages/three-vrm/examples/models/VRM1_Constraint_Twist_Sample.vrm",
        sha256="12c2b97e95e700783a6a550dc0eee2d7880aeedccef9ae67bc4c5a2f0f2631a2",
        license_spdx="MIT",
    ),
    VrmSample(
        file_name="AliciaSolid_vrm-0.51.vrm",
        expected_vrm_version="0.x",
        repo="vrm-c/UniVRM",
        commit="b989972883d3f638ff112449eccfd90f55638843",
        path_in_repo="Tests/Models/Alicia_vrm-0.51/AliciaSolid_vrm-0.51.vrm",
        sha256="237bb02efadf8c13a114af91dd8e860173081457dee87017e51011c448d05dc2",
        license_spdx="MIT",
    ),
    VrmSample(
        file_name="EmissionMigration_v0.107.0.vrm",
        expected_vrm_version="0.x",
        repo="vrm-c/UniVRM",
        commit="763d0b516bfef4b33e73f8e84ab52bb79ff78c2a",
        path_in_repo="Tests/Models/Materials/EmissionMigration_v0.107.0.vrm",
        sha256="6c0b6e3ee314ad2c2b45d1b7dfa2e79f0e1403cbd013bd2729ba3e3b44374054",
        license_spdx="MIT",
    ),
)


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def fetch_sample(sample: VrmSample, dest_dir: Path) -> Path:
    """Download one pinned sample into `dest_dir`. Returns the verified file path.

    An existing file whose digest matches is reused. A mismatching existing file is deleted and re-fetched.
    """
    dest_dir.mkdir(parents=True, exist_ok=True)
    target = dest_dir / sample.file_name
    if target.is_file() and sha256_file(target) == sample.sha256:
        return target
    if target.exists():
        target.unlink()

    tmp = target.with_suffix(target.suffix + ".part")
    try:
        with urllib.request.urlopen(sample.url, timeout=DOWNLOAD_TIMEOUT_S) as resp:  # TLS verified by default
            status = getattr(resp, "status", 200)
            if status != 200:
                raise VrmSampleFetchError(f"{sample.file_name}: HTTP {status} from {sample.url}")
            declared = int(resp.headers.get("Content-Length") or 0)
            if declared and declared > MAX_SAMPLE_BYTES:
                raise VrmSampleFetchError(f"{sample.file_name}: declared {declared} bytes exceeds limit")
            written = 0
            with tmp.open("wb") as out:
                while True:
                    chunk = resp.read(1024 * 1024)
                    if not chunk:
                        break
                    written += len(chunk)
                    if written > MAX_SAMPLE_BYTES:
                        raise VrmSampleFetchError(f"{sample.file_name}: download exceeds {MAX_SAMPLE_BYTES} bytes")
                    out.write(chunk)
        digest = sha256_file(tmp)
        if digest != sample.sha256:
            raise VrmSampleFetchError(
                f"{sample.file_name}: SHA-256 mismatch (expected {sample.sha256}, got {digest}); refusing file"
            )
        tmp.replace(target)
        return target
    except (OSError, ValueError) as exc:
        raise VrmSampleFetchError(f"{sample.file_name}: download failed: {exc}") from exc
    finally:
        if tmp.exists():
            tmp.unlink()


def fetch_all(dest_dir: Path = DEFAULT_DEST) -> dict[str, Path]:
    return {s.file_name: fetch_sample(s, dest_dir) for s in SAMPLES}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Fetch pinned real VRM samples (SHA-256 verified).")
    parser.add_argument("--dest", default=str(DEFAULT_DEST), help="Destination directory")
    args = parser.parse_args(argv)
    try:
        paths = fetch_all(Path(args.dest))
    except VrmSampleFetchError as exc:
        print(f"FAIL: {exc}", file=sys.stderr)
        return 1
    for name, p in paths.items():
        print(f"OK {name} {os.path.getsize(p)} bytes {p}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
