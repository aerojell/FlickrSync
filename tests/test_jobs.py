"""Step 8d-2: the engine's jobs, run one tick at a time with an injected clock."""
import os
import time
import unittest
from unittest import mock

import support  # noqa: F401  (makes the repository importable)
from cedarwoodcommon import files
from flickrcommon import exchange
from flickrsync import db as D
from flickrsync import jobs as J
from flickrsync import views
from flickrsync import shared as shared_mod
from flickrsync import scanner, shared, stats
from flickrsync.db import STATUS
from test_catalog import FakeLibrary
from test_matcher import OLD, photo
from test_services import NOW, Base

CLAIM_WAIT = 600  # the default claim wait (10 minutes)


class Library(FakeLibrary):
    """A fake Flickr: the library listing plus an upload that hands out IDs."""

    def __init__(self, items):
        super().__init__(items)
        self.kw = {}
        self.uploads = []
        self.next_id = 9000

    def head_size(self, url):
        return None

    def upload(self, fileobj, size, filename, params, *, content_type="", on_progress=None):
        self.uploads.append((filename, fileobj.read(size)))
        self.next_id += 1
        return self.next_id


def item(i, uploaded=100):
    return {"id": i, "uploaded": uploaded, "taken": "2020-01-02 03:04:05", "title": f"t{i}", "format": "jpg",
            "server": "s", "osecret": "o"}


class JobsBase(Base):
    items = ()

    def build(self, **kw):
        self.lib = Library(self.items)
        kw.setdefault("client_factory", lambda login, **k: self.lib)
        kw.setdefault("on_power", lambda: True)
        svc = super().build(**kw)
        self.engine = svc.engine
        self.photos = self.tmp / "photos"
        self.photos.mkdir(exist_ok=True)
        return svc

    def tick(self, group, at=None):
        return self.engine.tick(group, self.now if at is None else at)

    def later(self, group, at):
        """Run a group after a long gap. The engine staggers jobs that fell due during a gap (decision #77), so
        they start a few seconds apart: tick once to start the stagger and again a minute on. Returns the time."""
        self.tick(group, at)
        self.tick(group, at + 60)
        return at + 60

    def add_folder(self, mode=D.MODE.WATCHED):
        return scanner.add_folder(self.database, str(self.photos), mode, self.now)

    def make(self, name, data=None, scan=None):
        p = self.photos / name
        p.write_bytes(data or photo(scan=scan or name.encode() * 20))
        os.utime(p, (OLD, OLD))
        self.dir_bump = getattr(self, "dir_bump", 0) + 1
        os.utime(self.photos, (OLD + self.dir_bump, OLD + self.dir_bump))  # a folder's time is what a quick rescan compares
        return p

    def status(self, name):
        row = self.database.con.execute("SELECT status FROM files WHERE name = ?", (name,)).fetchone()
        return row[0] if row else None


class TestTable(JobsBase):
    def test_every_job_is_in_its_group(self):
        s = self.build()
        want = {
            "watcher": {"scan", "scan-full"},
            "catalog": {"library-first", "library-refresh", "library-reread", "snapshot-import", "snapshot-write",
                        "other-apps", "backup", "drive-backup", "drive-space", "drives"},
            "shared": {"memory", "heartbeat", "ledgers", "shared-settings", "flush-ledger", "estimate", "activity", "pause-check", "known-drives"},
            "uploader": {"check", "review-hash", "match-hash", "claim", "recover", "recovery", "housekeeping", "idle-housekeeping"},
        }
        for group, names in want.items():
            self.assertEqual({j.name for j in s.engine.jobs(group)}, names, group)

    def test_the_heavy_and_pausable_flags(self):
        s = self.build()
        heavy = {j.name for j in s.engine.jobs() if j.heavy}
        self.assertEqual(heavy, {"scan-full", "library-reread", "snapshot-write", "backup", "drive-backup", "check",
                                 "review-hash", "match-hash", "housekeeping"})
        self.assertEqual({j.name for j in s.engine.jobs() if j.pausable}, set())  # "claim" checks for itself

    def test_the_upload_workers_run_the_services_step(self):
        s = self.build()
        s.start()
        self.assertTrue(any(t.name.startswith("flickrsync-upload-") for t in s.engine._threads))


class TestCopiedComputer(JobsBase):
    def test_no_claim_lines_are_written_while_another_copy_uses_our_id(self):
        s = self.build()
        s.jobs._pauses["clone"] = "copied"
        with mock.patch.object(s.uploader, "keep_claims") as keep:
            s.jobs.claim(self.now)
        keep.assert_not_called()


class TestMatchHash(JobsBase):
    """Decision #211: the job that fingerprints matched files calls the uploader, and only when it may."""

    def test_the_job_calls_the_uploader_unless_paused_or_copied(self):
        s = self.build()
        with mock.patch.object(s.uploader, "hash_matches", return_value=0) as hashed:
            s.jobs.match_hash(self.now)
            hashed.assert_called_once()
            hashed.reset_mock()
            s.jobs._pauses["clone"] = "copied"
            s.jobs.match_hash(self.now)
            hashed.assert_not_called()
            del s.jobs._pauses["clone"]
            with mock.patch.object(s.engine, "pause_reason", return_value="Paused"):
                s.jobs.match_hash(self.now)
            hashed.assert_not_called()

    def test_a_full_batch_asks_to_run_again(self):
        s = self.build()
        with mock.patch.object(s.uploader, "hash_matches", return_value=20):
            self.assertIs(s.jobs.match_hash(self.now), J.AGAIN)


class TestStoppedSync(JobsBase):
    def test_uploads_pause_with_a_short_status_and_a_banner_until_the_computer_is_forgotten(self):
        s = self.build()
        self.tick("catalog")
        shared_mod.Heartbeats(s.shared, "bbbbbb", "machine-b", "1.0").write(
            self.now - 7200, "LAPTOP", "running", None, 0, True, 100)
        s.catalog.upsert({**item(7, uploaded=self.now - 3600),
                          "machine_tags": f"flickrsync:sha1={'11' * 20} flickrsync:by=laptop"}, self.now)
        s._unheard = None  # the library list is looked at once a minute
        s._refresh_pauses()
        reason = s.engine.pause_reason()
        self.assertEqual(reason, s.stale_reason("LAPTOP"))
        self.assertIn("forget it in Settings", reason)
        self.assertEqual(views.status(s), {"kind": "paused", "text": "Paused: waiting for LAPTOP’s files"})
        s.decisions.forget("bbbbbb", self.now)
        s._refresh_pauses()
        self.assertIsNone(s.engine.pause_reason())


class TestScan(JobsBase):
    def test_a_new_folder_is_scanned_and_found_files_wait(self):
        self.build()
        self.add_folder()
        self.make("a.jpg")
        self.assertIn("scan", self.tick("watcher"))
        self.assertEqual(self.status("a.jpg"), STATUS.PENDING)

    def test_quick_rescan_every_scan_min_but_upload_once_only_once(self):
        s = self.build()
        watched = self.add_folder()
        self.make("a.jpg")
        self.tick("watcher")
        self.make("b.jpg")
        self.tick("watcher", NOW + 60)  # too soon
        self.assertIsNone(self.status("b.jpg"))
        self.later("watcher", NOW + 16 * 60)
        self.assertEqual(self.status("b.jpg"), STATUS.PENDING)
        scanner.set_folder_mode(self.database, watched, D.MODE.ONCE)
        self.make("c.jpg")
        self.later("watcher", NOW + 60 * 60)
        self.assertIsNone(self.status("c.jpg"))

    def test_a_missing_drive_is_not_tried_every_tick_and_is_read_in_full_when_it_returns(self):
        s = self.build()
        fid = self.add_folder()
        self.make("a.jpg")
        self.tick("watcher")
        real = scanner.scan_folder
        with mock.patch.object(scanner, "scan_folder", wraps=real) as scan:
            with mock.patch("os.path.isdir", return_value=True):
                pass
            gone = self.tmp / "away"
            self.photos.rename(gone)
            t = self.later("watcher", NOW + 16 * 60)
            self.assertIn(fid, s.jobs.offline)
            n = scan.call_count
            self.tick("watcher", t + 40)
            self.assertEqual(scan.call_count, n)  # not again before the interval
            gone.rename(self.photos)
            t = self.later("watcher", t + 17 * 60)
            self.assertNotIn(fid, s.jobs.offline)
            self.assertNotIn(fid, s.jobs.pending_full)  # the full scan has already been done
            self.assertTrue(any(c.kwargs.get("full") for c in scan.call_args_list[n:]))

    def test_a_size_limit_change_is_applied(self):
        s = self.build()
        self.add_folder()
        self.make("a.jpg")
        self.tick("watcher")
        self.settings.set("upload_photos", False, NOW + 5)
        with mock.patch.object(scanner, "apply_size_limits", wraps=scanner.apply_size_limits) as apply:
            self.later("watcher", NOW + 16 * 60)
        apply.assert_called_once()


class TestCatalog(JobsBase):
    items = [item(1), item(2), item(3, uploaded=200)]

    def test_the_first_read_makes_matching_possible(self):
        s = self.build()
        self.assertFalse(s.catalog.ready)
        ran = self.tick("catalog")
        self.assertIn("library-first", ran)
        self.assertTrue(s.catalog.ready)
        self.assertEqual(s.catalog.counts()["photos"], 3)

    def test_refresh_only_after_five_minutes_and_gets_new_items(self):
        s = self.build()
        self.tick("catalog")
        self.lib.items[4] = item(4, uploaded=NOW + 10)
        self.tick("catalog", NOW + 60)
        self.assertEqual(s.catalog.counts()["photos"], 3)
        self.later("catalog", NOW + 301)
        self.assertEqual(s.catalog.counts()["photos"], 4)

    def test_the_weekly_reread_claims_waits_then_reads(self):
        s = self.build()
        self.tick("catalog")
        week = 7 * 86400
        late = NOW + week + 10
        self.lib.items[5] = item(5, uploaded=late - 5)
        t = self.later("catalog", late)  # claims
        self.assertEqual(s.catalog.full_read_t, NOW)  # not read again yet
        self.assertIsNotNone(s.jobs._claim_t)
        t = self.later("catalog", t + CLAIM_WAIT + 1)  # the wait is over: this computer is alone, so it wins
        self.assertGreater(s.catalog.full_read_t, late)
        self.assertEqual(s.catalog.counts()["photos"], 4)

    def test_an_upgraded_catalog_is_read_again_at_once_for_the_secrets(self):
        s = self.build()
        self.tick("catalog")
        self.assertIsNone(s.jobs._claim_t)
        s.catalog.set_meta("secrets_pending", 1)  # what the catalog's migration leaves behind (decision #108)
        late = NOW + 600
        t = self.later("catalog", late)  # a read only minutes ago, yet the re-read claims
        self.assertIsNotNone(s.jobs._claim_t)
        self.later("catalog", t + CLAIM_WAIT + 1)
        self.assertGreater(s.catalog.full_read_t, NOW)
        self.assertFalse(s.catalog.secrets_pending)

    def test_a_failed_read_for_the_secrets_is_not_retried_every_tick(self):
        s = self.build()
        self.tick("catalog")
        s.catalog.set_meta("secrets_pending", 1)
        t = self.later("catalog", NOW + 600)  # claims
        with mock.patch.object(s.catalog, "read_all", return_value=mock.Mock(complete=False, suspicious=False)) as read:
            t = self.later("catalog", t + CLAIM_WAIT + 1)
            self.later("catalog", t + 60)
            self.later("catalog", t + 120)
        self.assertEqual(read.call_count, 1)  # the hold after a failed read applies to this re-read too
        self.assertTrue(s.catalog.secrets_pending)

    def test_an_unwon_claim_waits_for_the_other_computers_snapshot(self):
        s = self.build()
        self.tick("catalog")
        late = NOW + 7 * 86400 + 10
        t = self.later("catalog", late)
        other = s.claims.folder("bbbbbb")
        other.mkdir(parents=True, exist_ok=True)
        key = shared.CATALOG_REREAD
        files.append_jsonl(other / "1970-01-01.jsonl", {"v": 1, "computer": "bbbbbb", "t": late - 5, "key": key})
        with mock.patch.object(s.claims, "resolve", return_value={key: "bbbbbb"}):
            self.later("catalog", t + CLAIM_WAIT + 1)
        self.assertLess(s.catalog.full_read_t, late)
        self.assertGreater(s.jobs._hold_until, late)

    def test_a_newer_snapshot_format_pauses_uploads(self):
        s = self.build()
        with mock.patch.object(s.snapshots, "import_newest", side_effect=exchange.SnapshotError("new", newer=True)):
            self.tick("catalog")
        self.assertEqual(s.engine.pause_reason(), s.guard.reason())

    def test_a_missing_login_reads_nothing(self):
        self.login = False
        s = self.build(client_factory=lambda login, **k: None)
        self.assertNotIn("library-first", self.tick("catalog"))

    def test_the_snapshot_is_written_once_the_library_is_read(self):
        s = self.build()
        self.tick("catalog")
        s.engine.make_due("snapshot-write")
        self.tick("catalog", NOW + 1)
        self.assertTrue(exchange.snapshot_file(s.shared, s.me).exists())

    def test_the_allowance_gate_waits_and_stops(self):
        s = self.build()
        for _ in range(3000):
            s._on_call("x")
        s.engine._stop.set()
        with self.assertRaises(Exception):
            s.jobs.gate()


class TestShared(JobsBase):
    def test_the_heartbeat_is_written_and_peers_are_read(self):
        s = self.build()
        self.assertFalse(s.peers_fresh)
        self.tick("shared")
        self.assertTrue(exchange.heartbeat_file(s.shared, s.me).exists())
        self.assertTrue(s.peers_fresh)
        self.assertIsNotNone(s.findings)

    def test_a_clone_seen_before_our_write_stays_paused(self):
        s = self.build()
        other = shared.Heartbeats(s.shared, s.me, "another-machine", "1")
        other.write(NOW, "COPY", "running", None, 0, False, 0)
        self.tick("shared")  # reads it, then writes over it
        self.assertEqual(s.engine.pause_reason(), J.CLONE)
        self.tick("shared", NOW + 600)  # only our own file is there now
        self.assertEqual(s.engine.pause_reason(), J.CLONE)
        self.assertTrue(s.findings.clone)

    def test_a_clone_stays_paused_until_a_restart(self):
        s = self.build()
        found = shared.Findings(clone=True)
        with mock.patch.object(s.heartbeats, "read", return_value=([], found)):
            self.tick("shared")
        self.assertEqual(s.engine.pause_reason(), J.CLONE)
        with mock.patch.object(s.heartbeats, "read", return_value=([], shared.Findings())):
            self.tick("shared", NOW + 60)
        self.assertEqual(s.engine.pause_reason(), J.CLONE)

    def test_an_unwritable_shared_folder_pauses(self):
        s = self.build()
        with mock.patch.object(s.heartbeats, "write", side_effect=OSError("down")):
            self.tick("shared")
        self.assertEqual(s.engine.pause_reason(), J.UNREACHABLE)
        self.tick("shared", NOW + 60)
        self.assertIsNone(s.engine.pause_reason())

    def test_estimate_activity_and_flush_run(self):
        s = self.build()
        ran = self.tick("shared")
        for name in ("estimate", "activity", "flush-ledger", "ledgers", "shared-settings"):
            self.assertIn(name, ran)
        self.assertIsNotNone(s.estimate)

    def test_the_memory_job_is_still_there(self):
        s = self.build()
        self.assertIn("memory", [j.name for j in s.engine.jobs("shared")])


class TestUploader(JobsBase):
    items = [item(1)]

    def settle_in(self):
        """Read the library, then scan, check and claim one photo, and let the claim settle."""
        s = self.build()
        self.add_folder()
        self.make("a.jpg")
        self.tick("catalog")
        self.tick("watcher")
        self.assertIn("check", self.tick("uploader"))  # the same tick also claims what was just queued
        return s

    def test_a_new_photo_is_checked_claimed_settled_and_uploaded(self):
        s = self.settle_in()
        self.assertEqual(self.status("a.jpg"), STATUS.CLAIMED)
        t = self.later("uploader", NOW + CLAIM_WAIT + 1)
        res = s.upload_step(t)
        self.assertEqual(res.kind, "uploaded")
        self.assertEqual(self.status("a.jpg"), STATUS.UPLOADED)
        self.assertEqual(len(self.lib.uploads), 1)
        s.flush()
        lines = [rec for f in files.list_files(exchange.ledger_folder(s.shared, s.me), (".jsonl",))
                 for rec, _ in files.iter_jsonl(f)]
        self.assertTrue(lines)

    def test_uploads_stopped_by_flickr_are_told_and_counted_as_paused(self):
        s = self.settle_in()
        for block, told, counted in ((None, "running", stats.SHARED), ("full", "paused", stats.PAUSED)):
            s.uploader.block = block
            with mock.patch.object(s.heartbeats, "write") as write, mock.patch.object(s.activity, "tick") as tick:
                s.jobs.heartbeat(NOW)
                s.jobs.activity(NOW)
            self.assertEqual((write.call_args.args[2], tick.call_args.args[1]), (told, counted))

    def test_a_paused_computer_claims_nothing(self):
        s = self.build()
        self.add_folder()
        self.make("a.jpg")
        self.tick("catalog")
        self.tick("watcher")
        s.engine.set_pause("test", "paused for the test")
        ran = self.tick("uploader")
        self.assertIn("check", ran)
        self.assertEqual(self.status("a.jpg"), STATUS.QUEUED)

    def test_nothing_is_checked_before_the_library_is_read(self):
        s = self.build()
        self.add_folder()
        self.make("a.jpg")
        self.tick("watcher")
        self.assertNotIn("check", self.tick("uploader"))
        self.assertEqual(self.status("a.jpg"), STATUS.PENDING)

    def test_heavy_jobs_wait_on_battery(self):
        s = self.build(on_power=lambda: False)
        self.add_folder()
        self.make("a.jpg")
        self.tick("catalog")
        self.tick("watcher")
        self.assertNotIn("check", self.tick("uploader"))
        self.assertEqual(self.status("a.jpg"), STATUS.PENDING)

    def test_no_shared_folder_means_no_claims_and_an_idle_step(self):
        self.make_shared = False
        s = self.build()
        self.assertEqual(s.upload_step(NOW).kind, "idle")
        self.assertNotIn("claim", self.tick("uploader"))

    def test_housekeeping_runs_once_a_day(self):
        s = self.build()
        self.assertIn("housekeeping", self.tick("uploader"))
        first = self.database.get_state(J.HOUSEKEEPING_KEY)
        self.assertEqual(first, str(NOW))
        with mock.patch.object(J.db_mod, "nightly_housekeeping") as nightly:
            self.later("uploader", NOW + 2 * 3600)
            nightly.assert_not_called()
            self.later("uploader", NOW + 23 * 3600)
            nightly.assert_called_once()


class TestLive(JobsBase):
    def test_the_real_threads_run_the_jobs_without_a_problem(self):
        s = self.build()
        self.add_folder()
        self.make("a.jpg")
        s.start()
        deadline = time.time() + 5
        while time.time() < deadline and not s.catalog.ready:
            time.sleep(0.05)
        s.stop()
        self.assertEqual(s.engine.problems(), {})


if __name__ == "__main__":
    unittest.main()
