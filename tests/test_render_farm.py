"""W7-C render farm tests. Real queue, real subprocesses, real threads; the render itself is a fake command.

Covers: enqueue refusals (flags, paths, slugs), exclusive claims, one running job per deck, success only with a
real non-empty output, retry/fail bounds, lease expiry reclaim, heartbeat renewal, lease-loss kill, cancel (queued
and running), timeout, and N concurrent workers draining the queue without double claims or same-deck overlap.
"""

from __future__ import annotations

import hashlib
import json
import sqlite3
import sys
import tempfile
import threading
import time
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))

import render_farm as rf  # noqa: E402

RENDER_CODE = (
    "import sys,time,pathlib\n"
    "sleep_s, mode, size = float(sys.argv[2]), sys.argv[3], int(sys.argv[4])\n"
    "time.sleep(sleep_s)\n"
    "p = pathlib.Path(sys.argv[1])\n"
    "if mode == 'ok':\n"
    "    p.write_bytes(b'x' * size)\n"
    "elif mode == 'empty':\n"
    "    pass\n"
    "elif mode == 'exit3':\n"
    "    sys.exit(3)\n"
)


def fake_builder(sleep_s: float = 0.0, mode: str = "ok", size: int = 2048, per_deck: dict | None = None):
    def _build(job: rf.JobRow, out: Path) -> list[str]:
        s, m = sleep_s, mode
        if per_deck and job.deck in per_deck:
            s, m = per_deck[job.deck]
        return [sys.executable, "-c", RENDER_CODE, str(out), str(s), m, str(size)]

    return _build


class FarmTestCase(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.base = Path(self._tmp.name)
        self.decks = self.base / "decks"
        self.out = self.base / "out"
        self.decks.mkdir()
        self.out.mkdir()
        for name, slug in (("deck-a.json", "deck-a"), ("deck-b.json", "deck-b"), ("deck-c.json", "deck-c")):
            (self.decks / name).write_text(json.dumps({"slug": slug, "slides": []}), encoding="utf-8")

    def tearDown(self) -> None:
        self._tmp.cleanup()

    def farm(self, builder=None, **kw) -> rf.RenderFarm:
        kw.setdefault("tick_sec", 0.1)
        return rf.RenderFarm(
            self.base / "queue.sqlite3",
            decks_dir=self.decks,
            out_dir=self.out,
            command_builder=builder or fake_builder(),
            **kw,
        )

    def raw(self, sql: str, args: tuple = ()) -> None:
        conn = sqlite3.connect(str(self.base / "queue.sqlite3"), isolation_level=None)
        try:
            conn.execute(sql, args)
        finally:
            conn.close()


class TestEnqueueValidation(FarmTestCase):
    def test_valid_enqueue_is_queued_and_flags_normalised(self) -> None:
        f = self.farm()
        jid = f.enqueue("deck-a.json", {"draft": True, "no_qa": False, "crf": 23, "only_slide": "s5"})
        job = f.get(jid)
        self.assertEqual(job.status, "queued")
        self.assertEqual(job.slug, "deck-a")
        self.assertEqual(job.flags, {"draft": True, "crf": 23, "only_slide": "s5"})

    def test_unknown_flag_refused(self) -> None:
        with self.assertRaises(rf.FarmError):
            self.farm().enqueue("deck-a.json", {"exec": "rm -rf /"})

    def test_traversal_and_nested_paths_refused(self) -> None:
        f = self.farm()
        for bad in ("../deck-a.json", "..\\deck-a.json", "sub/deck-a.json", "C:/x.json", "deck-a.txt"):
            with self.subTest(bad=bad), self.assertRaises(rf.FarmError):
                f.enqueue(bad)

    def test_missing_deck_refused(self) -> None:
        with self.assertRaises(rf.FarmError):
            self.farm().enqueue("nope.json")

    def test_bad_slide_crf_and_bool_types_refused(self) -> None:
        f = self.farm()
        for flags in ({"only_slide": "s 1;rm"}, {"crf": 99}, {"crf": True}, {"draft": "yes"}):
            with self.subTest(flags=flags), self.assertRaises(rf.FarmError):
                f.enqueue("deck-a.json", flags)

    def test_bad_slug_and_bad_json_refused(self) -> None:
        (self.decks / "deck-bad.json").write_text(json.dumps({"slug": "Bad Slug!"}), encoding="utf-8")
        (self.decks / "deck-junk.json").write_text("{not json", encoding="utf-8")
        f = self.farm()
        with self.assertRaises(rf.FarmError):
            f.enqueue("deck-bad.json")
        with self.assertRaises(rf.FarmError):
            f.enqueue("deck-junk.json")

    def test_max_attempts_bounded(self) -> None:
        with self.assertRaises(rf.FarmError):
            self.farm().enqueue("deck-a.json", max_attempts=0)


class TestOutputNaming(FarmTestCase):
    def test_expected_output_mirrors_build_deck_naming(self) -> None:
        out = self.out
        self.assertEqual(rf.expected_output("deck-a", {}, out), out / "deck-a.mp4")
        self.assertEqual(rf.expected_output("deck-a", {"draft": True}, out), out / "deck-a_draft.mp4")
        # --only-slide appends the slide id to the slug (observed live: dup-tiktok-01-protocol_tt01_main_draft.mp4)
        self.assertEqual(rf.expected_output("deck-a", {"only_slide": "s5"}, out), out / "deck-a_s5.mp4")
        self.assertEqual(
            rf.expected_output("deck-a", {"only_slide": "s5", "draft": True}, out), out / "deck-a_s5_draft.mp4"
        )

    def test_farm_disables_shared_remotion_cache_for_children(self) -> None:
        code = (
            "import os,sys,pathlib\n"
            "ok = os.environ.get('DUP_REMOTION_CACHE') == '0'\n"
            "pathlib.Path(sys.argv[1]).write_bytes(b'x' * 8 if ok else b'')\n"
        )
        f = self.farm(lambda job, out: [sys.executable, "-c", code, str(out)])
        f.enqueue("deck-a.json", max_attempts=1)
        job = f.run_one("w1")
        assert job is not None
        self.assertEqual(job.status, "succeeded", job.error)


class TestClaimAndSuccess(FarmTestCase):
    def test_claim_is_exclusive_and_one_running_job_per_deck(self) -> None:
        f = self.farm()
        a1 = f.enqueue("deck-a.json")
        a2 = f.enqueue("deck-a.json")
        b1 = f.enqueue("deck-b.json")
        conn = f._connect()
        try:
            first = f._claim(conn, "w1")
            second = f._claim(conn, "w2")
            third = f._claim(conn, "w3")
        finally:
            conn.close()
        self.assertEqual(first.id, a1)
        self.assertEqual(second.id, b1)  # a2 is blocked by a1 running for the same deck
        self.assertIsNone(third)  # nothing else claimable: a2 blocked, b1 already running
        self.assertEqual(f.get(a2).status, "queued")

    def test_success_requires_output_and_records_sha(self) -> None:
        f = self.farm(fake_builder(size=4096))
        jid = f.enqueue("deck-a.json")
        job = f.run_one("w1")
        assert job is not None
        self.assertEqual(job.status, "succeeded")
        out = self.out / "deck-a.mp4"
        self.assertTrue(out.is_file())
        self.assertEqual(job.output_sha256, hashlib.sha256(out.read_bytes()).hexdigest())
        self.assertEqual(job.attempts, 1)
        self.assertEqual(f.get(jid).status, "succeeded")

    def test_draft_writes_draft_name_never_master(self) -> None:
        f = self.farm()
        f.enqueue("deck-a.json", {"draft": True})
        job = f.run_one("w1")
        assert job is not None
        self.assertEqual(job.status, "succeeded")
        self.assertTrue((self.out / "deck-a_draft.mp4").is_file())
        self.assertFalse((self.out / "deck-a.mp4").exists())

    def test_exit_zero_without_output_retries_then_fails(self) -> None:
        f = self.farm(fake_builder(mode="empty"))
        jid = f.enqueue("deck-a.json", max_attempts=2)
        first = f.run_one("w1")
        assert first is not None
        self.assertEqual(first.status, "queued")
        self.assertEqual(first.attempts, 1)
        second = f.run_one("w1")
        assert second is not None
        self.assertEqual(second.status, "failed")
        self.assertEqual(second.attempts, 2)
        self.assertIn("missing or empty", second.error or "")
        self.assertEqual(f.get(jid).status, "failed")

    def test_nonzero_exit_fails_immediately_at_max_attempts_one(self) -> None:
        f = self.farm(fake_builder(mode="exit3"))
        f.enqueue("deck-a.json", max_attempts=1)
        job = f.run_one("w1")
        assert job is not None
        self.assertEqual(job.status, "failed")
        self.assertIn("exited with code 3", job.error or "")
        self.assertEqual(job.exit_code, 3)

    def test_empty_queue_returns_none(self) -> None:
        self.assertIsNone(self.farm().run_one("w1"))


class TestLeasesAndCancel(FarmTestCase):
    def test_expired_lease_is_reclaimed_and_completes(self) -> None:
        f = self.farm()
        jid = f.enqueue("deck-a.json", max_attempts=2)
        self.raw(
            "UPDATE jobs SET status='running', worker_id='dead-worker', attempts=1, lease_expires=? WHERE id=?",
            (time.time() - 5, jid),
        )
        job = f.run_one("w2")
        assert job is not None
        self.assertEqual(job.status, "succeeded")
        self.assertEqual(job.attempts, 2)
        self.assertEqual(job.worker_id, "w2")  # audit: the worker that finished the job

    def test_expired_lease_at_max_attempts_fails_closed(self) -> None:
        f = self.farm()
        jid = f.enqueue("deck-a.json", max_attempts=2)
        self.raw(
            "UPDATE jobs SET status='running', worker_id='dead-worker', attempts=2, lease_expires=? WHERE id=?",
            (time.time() - 5, jid),
        )
        self.assertIsNone(f.run_one("w2"))  # nothing claimable any more
        job = f.get(jid)
        self.assertEqual(job.status, "failed")
        self.assertIn("lease expired", job.error or "")

    def test_heartbeat_keeps_a_long_render_leased(self) -> None:
        f = self.farm(fake_builder(sleep_s=2.5), lease_sec=1.0)
        jid = f.enqueue("deck-a.json")
        job = f.run_one("w1")
        assert job is not None
        self.assertEqual(job.status, "succeeded")
        self.assertEqual(job.attempts, 1)  # never reclaimed mid-render
        self.assertEqual(f.get(jid).status, "succeeded")

    def test_lease_loss_kills_render_instead_of_racing(self) -> None:
        f = self.farm(fake_builder(sleep_s=20.0), lease_sec=0.9)
        jid = f.enqueue("deck-a.json")
        result: dict = {}
        t = threading.Thread(target=lambda: result.setdefault("job", f.run_one("w1")))
        started = time.monotonic()
        t.start()
        time.sleep(1.0)
        self.raw("UPDATE jobs SET worker_id='someone-else' WHERE id=?", (jid,))  # simulate reclaim by another owner
        t.join(timeout=15)
        self.assertFalse(t.is_alive(), "worker must stop rendering once it loses the lease")
        self.assertLess(time.monotonic() - started, 15)
        job = f.get(jid)
        self.assertEqual(job.worker_id, "someone-else")  # the new owner's row is untouched
        self.assertEqual(job.status, "running")

    def test_cancel_queued_job(self) -> None:
        f = self.farm()
        jid = f.enqueue("deck-a.json")
        self.assertEqual(f.cancel(jid), "cancelled")
        self.assertEqual(f.get(jid).status, "cancelled")
        self.assertIsNone(f.run_one("w1"))
        with self.assertRaises(rf.FarmError):
            f.cancel(jid)  # terminal jobs cannot be cancelled again

    def test_cancel_running_job_terminates_the_render(self) -> None:
        f = self.farm(fake_builder(sleep_s=30.0), tick_sec=0.1)
        jid = f.enqueue("deck-a.json")
        t = threading.Thread(target=lambda: f.run_one("w1"))
        t.start()
        time.sleep(1.0)
        self.assertEqual(f.cancel(jid), "cancel_requested")
        started = time.monotonic()
        t.join(timeout=20)
        self.assertFalse(t.is_alive())
        self.assertLess(time.monotonic() - started, 15)
        self.assertEqual(f.get(jid).status, "cancelled")

    def test_timeout_is_a_failure_with_retry(self) -> None:
        f = self.farm(fake_builder(sleep_s=10.0), timeout_sec=0.5, tick_sec=0.1)
        jid = f.enqueue("deck-a.json", max_attempts=2)
        job = f.run_one("w1")
        assert job is not None
        self.assertEqual(job.status, "queued")
        self.assertIn("timeout", job.error or "")
        self.assertEqual(f.get(jid).attempts, 1)

    def test_unknown_job_and_bad_status_filter(self) -> None:
        f = self.farm()
        with self.assertRaises(rf.FarmError):
            f.get("nope")
        with self.assertRaises(rf.FarmError):
            f.list_jobs("bogus")


class TestConcurrentWorkers(FarmTestCase):
    def test_three_workers_drain_six_jobs_without_double_claim_or_same_deck_overlap(self) -> None:
        f = self.farm(fake_builder(sleep_s=0.4), tick_sec=0.05)
        ids = []
        for deck in ("deck-a.json", "deck-a.json", "deck-b.json", "deck-b.json", "deck-c.json", "deck-c.json"):
            ids.append(f.enqueue(deck))
        stop = threading.Event()
        runner = threading.Thread(target=lambda: f.run_workers(3, poll_sec=0.05, stop=stop))
        runner.start()
        deadline = time.monotonic() + 90
        try:
            while time.monotonic() < deadline:
                done = [f.get(i) for i in ids]
                if all(j.status in rf.TERMINAL for j in done):
                    break
                time.sleep(0.1)
        finally:
            stop.set()
            runner.join(timeout=30)
        jobs = [f.get(i) for i in ids]
        self.assertTrue(all(j.status == "succeeded" for j in jobs), [j.status for j in jobs])
        self.assertTrue(all(j.attempts == 1 for j in jobs), [j.attempts for j in jobs])
        self.assertGreaterEqual(len({j.worker_id for j in jobs}), 2, "work must actually be spread across workers")
        for deck in ("deck-a", "deck-b", "deck-c"):
            same = sorted((j for j in jobs if j.slug == deck), key=lambda j: j.started or 0)
            for prev, nxt in zip(same, same[1:]):
                self.assertGreaterEqual(nxt.started or 0, (prev.finished or 0) - 0.05, f"{deck} overlapped")


class TestCli(FarmTestCase):
    def test_status_json_on_empty_db(self) -> None:
        import contextlib
        import io

        db = self.base / "cli.sqlite3"
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            code = rf.main(["--db", str(db), "status", "--json"])
        self.assertEqual(code, 0)
        self.assertEqual(json.loads(buf.getvalue()), [])


if __name__ == "__main__":
    unittest.main()
