"""DUP Presenter render farm (W7-C): a durable SQLite render queue drained by N local workers.

Invariants (fail-closed):
- A job is claimed by exactly one worker: the claim is one ``BEGIN IMMEDIATE`` transaction.
- At most one running job per deck. A deck render writes ``out/<slug>*`` and ``work/<slug>``; two concurrent
  renders of the same deck would clash, so the claim refuses while a sibling job of that deck is running.
- A worker holds a lease renewed by heartbeat while its render runs. A lease that expires (worker crashed,
  machine slept) is reclaimed: the job is re-queued, or failed once ``attempts`` reaches ``max_attempts``.
- A worker that loses its lease (someone else reclaimed the job) kills its render instead of racing it.
- Success requires the expected MP4 to exist and be non-empty. Exit code 0 alone is not success.
- Enqueue accepts only whitelisted flags, a deck file under ``decks/`` and a valid slug. No shell, no free-form args.
- Cancel is cooperative: the worker that owns a running job terminates the whole render process tree.

Scope (honest): the queue is one SQLite file on one host. Workers are threads and/or processes on that host.
Cross-host farms (shared DB, remote workers, artifact upload) are NOT implemented here.

CLI::

    python scripts/render_farm.py enqueue decks/dup-protocol.json --draft
    python scripts/render_farm.py worker --workers 2
    python scripts/render_farm.py status
    python scripts/render_farm.py cancel <job_id>
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import sqlite3
import subprocess
import sys
import threading
import time
import uuid
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Callable

ROOT = Path(__file__).resolve().parent.parent
SCRIPTS = Path(__file__).resolve().parent
DECKS_DIR = ROOT / "decks"
OUT_DIR = ROOT / "out"
DEFAULT_DB = ROOT / "work" / "render_farm" / "queue.sqlite3"
LOG_DIR_NAME = "logs"

STATUSES = frozenset({"queued", "running", "succeeded", "failed", "cancelled"})
TERMINAL = frozenset({"succeeded", "failed", "cancelled"})
DEFAULT_LEASE_SEC = 900.0
DEFAULT_MAX_ATTEMPTS = 2
DEFAULT_TIMEOUT_SEC = 4 * 3600.0
DEFAULT_POLL_SEC = 2.0
MAX_SLOT_LOG_BYTES = 50 * 1024 * 1024

_SLUG_RE = re.compile(r"^[a-z0-9][a-z0-9_-]{0,80}$")
_SLIDE_RE = re.compile(r"^[A-Za-z0-9_-]{1,32}$")
_DECK_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_.-]{0,120}\.json$")

# whitelisted flags: name -> kind ("bool" | "slide" | "crf")
ALLOWED_FLAGS: dict[str, str] = {
    "draft": "bool",
    "overwrite": "bool",
    "no_qa": "bool",
    "skip_tts": "bool",
    "only_slide": "slide",
    "crf": "crf",
}
_FLAG_TOKEN = {"draft": "--draft", "overwrite": "--overwrite", "no_qa": "--no-qa", "skip_tts": "--skip-tts"}


class FarmError(RuntimeError):
    """Typed farm error: refused enqueue, unknown job, invalid transition."""


@dataclass(frozen=True)
class JobRow:
    id: str
    deck: str
    slug: str
    flags: dict[str, Any]
    status: str
    attempts: int
    max_attempts: int
    worker_id: str | None
    lease_expires: float | None
    cancel_requested: bool
    created: float
    started: float | None
    finished: float | None
    exit_code: int | None
    output: str | None
    output_sha256: str | None
    error: str | None


def validate_flags(raw: dict[str, Any]) -> dict[str, Any]:
    """Accept only whitelisted flags with typed values. Anything else is refused."""
    unknown = sorted(set(raw) - set(ALLOWED_FLAGS))
    if unknown:
        raise FarmError(f"render flag(s) not allowed: {unknown}")
    out: dict[str, Any] = {}
    for name, value in raw.items():
        kind = ALLOWED_FLAGS[name]
        if kind == "bool":
            if value is None or value is False:
                continue
            if value is not True:
                raise FarmError(f"flag {name} must be a boolean")
            out[name] = True
        elif kind == "slide":
            if not isinstance(value, str) or not _SLIDE_RE.match(value):
                raise FarmError("only_slide must be a slide id matching [A-Za-z0-9_-]{1,32}")
            out[name] = value
        elif kind == "crf":
            if isinstance(value, bool) or not isinstance(value, int) or not (0 <= value <= 51):
                raise FarmError("crf must be an integer in 0..51")
            out[name] = value
    return out


def resolve_deck(deck_arg: str, decks_dir: Path) -> tuple[str, str]:
    """Return (deck file name, slug) for a deck under decks_dir. Refuses traversal and malformed JSON."""
    if not isinstance(deck_arg, str) or "/" in deck_arg or "\\" in deck_arg or ".." in deck_arg:
        raise FarmError(f"deck must be a plain file name under decks/: {deck_arg!r}")
    name = deck_arg
    if not _DECK_RE.match(name):
        raise FarmError(f"deck must be a plain file name under decks/: {deck_arg!r}")
    path = (decks_dir / name).resolve()
    if path.parent != decks_dir.resolve() or not path.is_file():
        raise FarmError(f"deck not found under decks/: {name}")
    try:
        deck = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        raise FarmError(f"deck is not valid JSON: {name}: {exc}") from exc
    slug = str(deck.get("slug") or path.stem) if isinstance(deck, dict) else ""
    if not _SLUG_RE.match(slug):
        raise FarmError(f"deck slug must match [a-z0-9][a-z0-9_-]{{0,80}}: {slug!r}")
    return name, slug


def expected_output(slug: str, flags: dict[str, Any], out_dir: Path) -> Path:
    """Mirror build_deck naming: --only-slide appends the slide id to the slug; --draft never overwrites the master."""
    if flags.get("only_slide"):
        slug = f"{slug}_{flags['only_slide']}"
    return out_dir / (f"{slug}_draft.mp4" if flags.get("draft") else f"{slug}.mp4")


def default_command(job: JobRow, decks_dir: Path) -> list[str]:
    cmd = [sys.executable, str(SCRIPTS / "build_deck.py"), str(decks_dir / job.deck), "--render"]
    for name in ("draft", "overwrite", "no_qa", "skip_tts"):
        if job.flags.get(name):
            cmd.append(_FLAG_TOKEN[name])
    if job.flags.get("only_slide"):
        cmd += ["--only-slide", str(job.flags["only_slide"])]
    if "crf" in job.flags:
        cmd += ["--crf", str(int(job.flags["crf"]))]
    return cmd


def _kill_tree(proc: subprocess.Popen[Any]) -> None:
    if proc.poll() is not None:
        return
    if os.name == "nt":
        subprocess.run(["taskkill", "/PID", str(proc.pid), "/T", "/F"], capture_output=True, text=True, timeout=30, check=False)
    else:
        proc.kill()
    try:
        proc.wait(timeout=30)
    except subprocess.TimeoutExpired:
        pass


def _sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


class RenderFarm:
    """Durable queue + worker loop. All paths are injectable so tests never touch the real out/ or decks/."""

    def __init__(
        self,
        db_path: Path = DEFAULT_DB,
        *,
        decks_dir: Path = DECKS_DIR,
        out_dir: Path = OUT_DIR,
        command_builder: Callable[[JobRow, Path], list[str]] | None = None,
        lease_sec: float = DEFAULT_LEASE_SEC,
        timeout_sec: float = DEFAULT_TIMEOUT_SEC,
        tick_sec: float = 1.0,
    ) -> None:
        self.db_path = Path(db_path)
        self.decks_dir = Path(decks_dir)
        self.out_dir = Path(out_dir)
        self.command_builder = command_builder or (lambda job, _out: default_command(job, self.decks_dir))
        self.lease_sec = float(lease_sec)
        self.timeout_sec = float(timeout_sec)
        self.tick_sec = float(tick_sec)
        self.log_dir = self.db_path.parent / LOG_DIR_NAME
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self.log_dir.mkdir(parents=True, exist_ok=True)
        self._init_db()

    # ------------------------------------------------------------------ storage
    def _connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(str(self.db_path), timeout=30, isolation_level=None)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA busy_timeout=30000")
        conn.execute("PRAGMA journal_mode=WAL")
        return conn

    def _init_db(self) -> None:
        conn = self._connect()
        try:
            conn.executescript(
                """
                CREATE TABLE IF NOT EXISTS jobs (
                    id TEXT PRIMARY KEY,
                    deck TEXT NOT NULL,
                    slug TEXT NOT NULL,
                    flags TEXT NOT NULL,
                    status TEXT NOT NULL,
                    attempts INTEGER NOT NULL DEFAULT 0,
                    max_attempts INTEGER NOT NULL,
                    worker_id TEXT,
                    lease_expires REAL,
                    cancel_requested INTEGER NOT NULL DEFAULT 0,
                    created REAL NOT NULL,
                    started REAL,
                    finished REAL,
                    exit_code INTEGER,
                    output TEXT,
                    output_sha256 TEXT,
                    error TEXT
                );
                CREATE INDEX IF NOT EXISTS jobs_status_created ON jobs(status, created);
                """
            )
        finally:
            conn.close()

    @staticmethod
    def _row(r: sqlite3.Row) -> JobRow:
        return JobRow(
            id=r["id"],
            deck=r["deck"],
            slug=r["slug"],
            flags=json.loads(r["flags"]),
            status=r["status"],
            attempts=int(r["attempts"]),
            max_attempts=int(r["max_attempts"]),
            worker_id=r["worker_id"],
            lease_expires=r["lease_expires"],
            cancel_requested=bool(r["cancel_requested"]),
            created=float(r["created"]),
            started=r["started"],
            finished=r["finished"],
            exit_code=r["exit_code"],
            output=r["output"],
            output_sha256=r["output_sha256"],
            error=r["error"],
        )

    # ------------------------------------------------------------------ API
    def enqueue(self, deck_arg: str, flags: dict[str, Any] | None = None, *, max_attempts: int = DEFAULT_MAX_ATTEMPTS) -> str:
        if not (1 <= int(max_attempts) <= 5):
            raise FarmError("max_attempts must be 1..5")
        deck, slug = resolve_deck(deck_arg, self.decks_dir)
        clean = validate_flags(dict(flags or {}))
        job_id = uuid.uuid4().hex[:16]
        conn = self._connect()
        try:
            conn.execute(
                "INSERT INTO jobs (id, deck, slug, flags, status, max_attempts, created) VALUES (?,?,?,?,?,?,?)",
                (job_id, deck, slug, json.dumps(clean, sort_keys=True), "queued", int(max_attempts), time.time()),
            )
        finally:
            conn.close()
        return job_id

    def get(self, job_id: str) -> JobRow:
        conn = self._connect()
        try:
            r = conn.execute("SELECT * FROM jobs WHERE id=?", (job_id,)).fetchone()
        finally:
            conn.close()
        if r is None:
            raise FarmError(f"unknown job: {job_id}")
        return self._row(r)

    def list_jobs(self, status: str | None = None, limit: int = 200) -> list[JobRow]:
        if status is not None and status not in STATUSES:
            raise FarmError(f"unknown status filter: {status}")
        conn = self._connect()
        try:
            if status:
                rows = conn.execute("SELECT * FROM jobs WHERE status=? ORDER BY created LIMIT ?", (status, int(limit))).fetchall()
            else:
                rows = conn.execute("SELECT * FROM jobs ORDER BY created DESC LIMIT ?", (int(limit),)).fetchall()
        finally:
            conn.close()
        return [self._row(r) for r in rows]

    def cancel(self, job_id: str) -> str:
        conn = self._connect()
        try:
            conn.execute("BEGIN IMMEDIATE")
            try:
                r = conn.execute("SELECT status FROM jobs WHERE id=?", (job_id,)).fetchone()
                if r is None:
                    raise FarmError(f"unknown job: {job_id}")
                st = r["status"]
                if st in TERMINAL:
                    raise FarmError(f"cannot cancel job {job_id}: already {st}")
                if st == "queued":
                    conn.execute("UPDATE jobs SET status='cancelled', finished=?, error='cancelled before start' WHERE id=?", (time.time(), job_id))
                    new = "cancelled"
                else:
                    conn.execute("UPDATE jobs SET cancel_requested=1 WHERE id=?", (job_id,))
                    new = "cancel_requested"
                conn.execute("COMMIT")
            except Exception:
                conn.execute("ROLLBACK")
                raise
        finally:
            conn.close()
        return new

    # ------------------------------------------------------------------ queue mechanics
    def _reclaim_expired(self, conn: sqlite3.Connection, now: float) -> int:
        cur = conn.execute(
            """
            UPDATE jobs SET
                status = CASE WHEN cancel_requested=1 THEN 'cancelled'
                              WHEN attempts >= max_attempts THEN 'failed' ELSE 'queued' END,
                finished = CASE WHEN cancel_requested=1 OR attempts >= max_attempts THEN ? ELSE NULL END,
                worker_id = NULL,
                lease_expires = NULL,
                error = 'lease expired: worker lost before finishing'
            WHERE status='running' AND lease_expires < ?
            """,
            (now, now),
        )
        return int(cur.rowcount)

    def _claim(self, conn: sqlite3.Connection, worker_id: str) -> JobRow | None:
        conn.execute("BEGIN IMMEDIATE")
        try:
            self._reclaim_expired(conn, time.time())
            row = conn.execute(
                """
                SELECT j.* FROM jobs j
                WHERE j.status='queued'
                  AND NOT EXISTS (SELECT 1 FROM jobs r WHERE r.status='running' AND r.deck=j.deck)
                ORDER BY j.created LIMIT 1
                """
            ).fetchone()
            if row is None:
                conn.execute("COMMIT")
                return None
            now = time.time()
            cur = conn.execute(
                """
                UPDATE jobs SET status='running', worker_id=?, attempts=attempts+1,
                    lease_expires=?, started=?, finished=NULL, exit_code=NULL, error=NULL
                WHERE id=? AND status='queued'
                """,
                (worker_id, now + self.lease_sec, now, row["id"]),
            )
            if cur.rowcount != 1:  # fail-closed: never hand out a job we did not flip ourselves
                conn.execute("ROLLBACK")
                return None
            claimed = conn.execute("SELECT * FROM jobs WHERE id=?", (row["id"],)).fetchone()
            conn.execute("COMMIT")
            return self._row(claimed)
        except Exception:
            conn.execute("ROLLBACK")
            raise

    def _renew(self, conn: sqlite3.Connection, job_id: str, worker_id: str) -> bool:
        cur = conn.execute(
            "UPDATE jobs SET lease_expires=? WHERE id=? AND worker_id=? AND status='running'",
            (time.time() + self.lease_sec, job_id, worker_id),
        )
        return cur.rowcount == 1

    def _poll_cancel(self, conn: sqlite3.Connection, job_id: str) -> bool:
        r = conn.execute("SELECT cancel_requested FROM jobs WHERE id=?", (job_id,)).fetchone()
        return r is not None and bool(r["cancel_requested"])

    def _finish(self, conn: sqlite3.Connection, job: JobRow, worker_id: str, *, outcome: str, exit_code: int | None, output: Path | None, error: str | None) -> None:
        now = time.time()
        if outcome == "succeeded" and output is not None:
            sha = _sha256(output)
            # worker_id is kept after finish as an audit trail; ownership is defined by status='running'
            conn.execute(
                "UPDATE jobs SET status='succeeded', finished=?, exit_code=?, output=?, output_sha256=?, lease_expires=NULL, error=NULL WHERE id=? AND worker_id=? AND status='running'",
                (now, exit_code, str(output), sha, job.id, worker_id),
            )
            return
        if outcome == "cancelled":
            conn.execute(
                "UPDATE jobs SET status='cancelled', finished=?, exit_code=?, error='cancelled while running', lease_expires=NULL WHERE id=? AND worker_id=? AND status='running'",
                (now, exit_code, job.id, worker_id),
            )
            return
        # failure: retry while attempts remain, otherwise terminal failure
        retry = job.attempts < job.max_attempts
        conn.execute(
            """
            UPDATE jobs SET status=?, finished=?, exit_code=?, error=?, lease_expires=NULL
            WHERE id=? AND worker_id=? AND status='running'
            """,
            ("queued" if retry else "failed", None if retry else now, exit_code, (error or "render failed")[:2000], job.id, worker_id),
        )

    def _run_render(self, conn: sqlite3.Connection, job: JobRow, worker_id: str) -> tuple[str, int | None, Path | None, str | None]:
        expected = expected_output(job.slug, job.flags, self.out_dir)
        expected.parent.mkdir(parents=True, exist_ok=True)
        cmd = self.command_builder(job, expected)
        log_path = self.log_dir / f"{job.id}.log"
        env = os.environ.copy()
        env["PYTHONIOENCODING"] = "utf-8"
        # concurrent Remotion bundles race on the shared webpack/rspack cache: always bundle uncached in the farm
        env["DUP_REMOTION_CACHE"] = "0"
        started = time.monotonic()
        with log_path.open("ab") as log:
            log.write(f"\n[farm] job={job.id} attempt={job.attempts} worker={worker_id} cmd={cmd}\n".encode("utf-8"))
            log.flush()
            proc = subprocess.Popen(cmd, cwd=str(ROOT), stdout=log, stderr=subprocess.STDOUT, env=env)
            last_renew = time.monotonic()
            while True:
                try:
                    rc = proc.wait(timeout=self.tick_sec)
                    break
                except subprocess.TimeoutExpired:
                    pass
                if self._poll_cancel(conn, job.id):
                    _kill_tree(proc)
                    return "cancelled", proc.returncode, None, "cancelled"
                if time.monotonic() - started > self.timeout_sec:
                    _kill_tree(proc)
                    return "failed", None, None, f"render timeout after {self.timeout_sec:.0f}s"
                if time.monotonic() - last_renew >= self.lease_sec / 3.0:
                    if not self._renew(conn, job.id, worker_id):
                        _kill_tree(proc)  # lease lost: someone else owns this job now
                        return "lost", None, None, "lease lost while rendering"
                    last_renew = time.monotonic()
        if rc != 0:
            return "failed", rc, None, f"render exited with code {rc}"
        if not expected.is_file() or expected.stat().st_size == 0:
            return "failed", rc, None, f"render exited 0 but output is missing or empty: {expected.name}"
        return "succeeded", rc, expected, None

    def run_one(self, worker_id: str) -> JobRow | None:
        """Claim and process one job. Returns the job row after processing, or None if the queue had nothing claimable."""
        conn = self._connect()
        try:
            job = self._claim(conn, worker_id)
            if job is None:
                return None
            outcome, rc, output, error = self._run_render(conn, job, worker_id)
            if outcome == "lost":
                return self.get(job.id)  # the reclaiming worker owns the row now; do not touch it
            self._finish(conn, job, worker_id, outcome=outcome, exit_code=rc, output=output, error=error)
        finally:
            conn.close()
        return self.get(job.id)

    def run_workers(self, n: int, *, once: bool = False, poll_sec: float = DEFAULT_POLL_SEC, stop: threading.Event | None = None) -> dict[str, int]:
        """Run n worker threads. Each drains the shared queue; once=True stops when nothing is claimable."""
        if not (1 <= int(n) <= 16):
            raise FarmError("workers must be 1..16")
        stop_evt = stop or threading.Event()
        counts: dict[str, int] = {}
        lock = threading.Lock()

        def _loop(idx: int) -> None:
            worker_id = f"{os.getpid()}-{idx}-{uuid.uuid4().hex[:6]}"
            while not stop_evt.is_set():
                job = self.run_one(worker_id)
                if job is None:
                    if once:
                        return
                    stop_evt.wait(poll_sec)
                    continue
                with lock:
                    counts[job.status] = counts.get(job.status, 0) + 1

        threads = [threading.Thread(target=_loop, args=(i,), daemon=True) for i in range(int(n))]
        for t in threads:
            t.start()
        for t in threads:
            t.join()
        return counts


# ---------------------------------------------------------------------- CLI

def _parse_flags(ns: argparse.Namespace) -> dict[str, Any]:
    flags: dict[str, Any] = {}
    if ns.draft:
        flags["draft"] = True
    if ns.overwrite:
        flags["overwrite"] = True
    if ns.no_qa:
        flags["no_qa"] = True
    if ns.skip_tts:
        flags["skip_tts"] = True
    if ns.only_slide:
        flags["only_slide"] = ns.only_slide
    if ns.crf is not None:
        flags["crf"] = ns.crf
    return flags


def _fmt(job: JobRow) -> str:
    return f"{job.id}  {job.status:<10} attempts={job.attempts}/{job.max_attempts}  deck={job.deck}  out={job.output or '-'}  err={job.error or '-'}"


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="DUP Presenter render farm (local SQLite queue + workers)")
    parser.add_argument("--db", default=os.environ.get("DUP_RENDER_FARM_DB") or str(DEFAULT_DB))
    sub = parser.add_subparsers(dest="cmd", required=True)

    pe = sub.add_parser("enqueue", help="queue a deck render")
    pe.add_argument("deck", help="deck file name under decks/ (e.g. dup-protocol.json)")
    pe.add_argument("--draft", action="store_true")
    pe.add_argument("--overwrite", action="store_true")
    pe.add_argument("--no-qa", action="store_true")
    pe.add_argument("--skip-tts", action="store_true")
    pe.add_argument("--only-slide", default="")
    pe.add_argument("--crf", type=int, default=None)
    pe.add_argument("--max-attempts", type=int, default=DEFAULT_MAX_ATTEMPTS)

    pw = sub.add_parser("worker", help="run worker threads over the shared queue")
    pw.add_argument("--workers", type=int, default=1)
    pw.add_argument("--once", action="store_true", help="exit when nothing is claimable")
    pw.add_argument("--lease-sec", type=float, default=DEFAULT_LEASE_SEC)
    pw.add_argument("--timeout-sec", type=float, default=DEFAULT_TIMEOUT_SEC)
    pw.add_argument("--poll-sec", type=float, default=DEFAULT_POLL_SEC)

    ps = sub.add_parser("status", help="list jobs")
    ps.add_argument("--status", default="")
    ps.add_argument("--json", action="store_true")

    pc = sub.add_parser("cancel", help="cancel a queued or running job")
    pc.add_argument("job_id")

    ns = parser.parse_args(argv)
    try:
        if ns.cmd == "enqueue":
            farm = RenderFarm(Path(ns.db))
            job_id = farm.enqueue(ns.deck, _parse_flags(ns), max_attempts=ns.max_attempts)
            print(job_id)
            return 0
        if ns.cmd == "worker":
            farm = RenderFarm(Path(ns.db), lease_sec=ns.lease_sec, timeout_sec=ns.timeout_sec)
            counts = farm.run_workers(ns.workers, once=ns.once, poll_sec=ns.poll_sec)
            print("[farm] finished " + json.dumps(counts, sort_keys=True))
            return 0
        if ns.cmd == "status":
            farm = RenderFarm(Path(ns.db))
            jobs = farm.list_jobs(ns.status or None)
            if ns.json:
                print(json.dumps([j.__dict__ for j in jobs], ensure_ascii=False, indent=2, default=str))
            else:
                for j in jobs:
                    print(_fmt(j))
            return 0
        if ns.cmd == "cancel":
            farm = RenderFarm(Path(ns.db))
            print(farm.cancel(ns.job_id))
            return 0
    except FarmError as exc:
        print(f"[farm] ERROR: {exc}", file=sys.stderr)
        return 2
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
