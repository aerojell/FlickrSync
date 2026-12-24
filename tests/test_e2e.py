"""Step 8e: the whole app with the fake Flickr: start, scan, match, claim, upload, shut down, start again and
upload nothing twice. Real engine threads; the clock runs 600 times faster than the wall clock, so the 2-minute
claim wait takes a fifth of a second."""
import argparse
import dataclasses
import os
import time
import unittest
from unittest import mock

import support  # noqa: F401  (makes the repository importable)
from flickrcommon import exchange
from flickrsync import __main__ as M
from flickrsync import backup, config, db, scanner, setupcheck, setuptab
from flickrsync import services as S
from flickrsync.db import STATUS
from test_jobs import Library, item
from test_matcher import OLD, photo
from test_services import NSID

SPEED = 600
T0 = 1_800_000_000

#: The Setup steps of 1.0.0, by key. The test below marks these done; a step added later is left to its real check.
RELEASED_STEPS = ("python", "heic", "drive", "api_key", "connect", "name", "library", "folders", "autostart", "final")


class Computer:
    """One start of FlickrSync on a data folder, with a fast clock."""

    def __init__(self, test, lib, **services):
        self.test, self.lib = test, lib
        t0 = time.time()
        self.clock = lambda: T0 + (time.time() - t0) * SPEED
        ident = config.load_identity(test.data, T0)
        self.settings = config.Settings(test.data, ident.computer_id)
        self.settings.set("drive_location", str(test.gdrive), T0)
        self.settings.set("claim_wait_min", 2, T0)
        config.save_login(test.data, config.Login("key", "secret", "tok", "toksecret", NSID))
        self.backups = backup.Backups(test.data, ident.computer_id, self.settings.get)
        self.database = db.Database(test.data)
        ctx = M.Context(test.data, T0, ident, self.settings, self.database, self.backups, None, argparse.Namespace())
        self.svc = S.RealServices(ctx, clock=self.clock, client_factory=lambda login, **k: lib,
                                  local_apps_root=test.tmp / "local-apps", on_power=lambda: True, **services)

    def wait(self, condition, seconds=20):
        end = time.time() + seconds
        while time.time() < end:
            if condition():
                return True
            self.svc.engine.wake()
            time.sleep(0.05)
        return condition()

    def status(self, name):
        row = self.database.con.execute("SELECT status FROM files WHERE name = ?", (name,)).fetchone()
        return row[0] if row else None

    def shut_down(self):
        """The order ``__main__`` uses."""
        s = self.svc
        s.stop()
        s.flush()
        s.shutdown_backup()
        s.close()
        self.backups.close()
        self.database.close()


class EndToEnd(unittest.TestCase):
    def setUp(self):
        import shutil
        import tempfile
        from pathlib import Path
        self.tmp = Path(tempfile.mkdtemp(prefix="fs-e2e-"))
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.data = self.tmp / "data"
        self.data.mkdir()
        self.gdrive = self.tmp / "gdrive"
        (self.gdrive / "FlickrSync" / "shared").mkdir(parents=True)
        self.photos = self.tmp / "photos"
        self.photos.mkdir()
        self.lib = Library([item(1)])
        self.live = []
        self.addCleanup(self.close_all)

    def close_all(self):
        for c in self.live:
            try:
                c.shut_down()
            except Exception:
                pass

    def start(self):
        c = Computer(self, self.lib)
        self.live.append(c)
        c.svc.start()
        return c

    def make(self, name, scan):
        p = self.photos / name
        p.write_bytes(photo(scan=scan))
        os.utime(p, (OLD, OLD))
        self.bump = getattr(self, "bump", 0) + 1  # a quick rescan compares the folder's time: make each change visible
        os.utime(self.photos, (OLD + self.bump, OLD + self.bump))
        return p

    def test_photos_upload_on_a_computer_without_ffmpeg(self):
        """Decision #271: updating must not stop a computer that was already uploading."""
        unfinished = {"drive"}
        real = setuptab.steps

        def steps(svc, *args, **kw):
            return [dataclasses.replace(s, state=setupcheck.NEEDS if s.key in unfinished else setupcheck.DONE)
                    if s.key in RELEASED_STEPS else s for s in real(svc, *args, **kw)]

        self.make("a.jpg", b"first" * 40)
        with mock.patch.object(S, "REQUIRE_SETUP", True), mock.patch.object(setuptab, "steps", steps):
            c = self.start()
            c.svc.setup.uploads_started = {"t": None}
            scanner.add_folder(c.database, str(self.photos), db.MODE.WATCHED, T0)
            self.assertFalse(c.wait(lambda: self.lib.uploads, seconds=2), "a missing required step holds uploads")
            self.assertFalse((self.data / "ffmpeg").exists())
            unfinished.clear()
            c.svc._setup_gate = None
            c.svc._refresh_pauses()
            self.assertTrue(c.wait(lambda: c.status("a.jpg") == STATUS.UPLOADED), c.svc.engine.pause_reason())

    def test_start_upload_shut_down_start_again_and_nothing_is_uploaded_twice(self):
        self.make("a.jpg", b"first" * 40)
        self.make("b.jpg", b"second" * 40)
        first = self.start()
        scanner.add_folder(first.database, str(self.photos), db.MODE.WATCHED, T0)
        self.assertTrue(first.wait(lambda: first.status("a.jpg") == STATUS.UPLOADED
                                   and first.status("b.jpg") == STATUS.UPLOADED), "both photos upload")
        self.assertEqual(len(self.lib.uploads), 2)
        self.assertEqual(first.svc.engine.problems(), {})
        first.shut_down()
        self.live.remove(first)

        # the ledger holds what was done, and a backup was made at shutdown
        shared = self.gdrive / "FlickrSync" / "shared"
        ledger = list((shared / "ledger").rglob("*.jsonl"))
        self.assertTrue(ledger)
        self.assertTrue(first.backups.backups() or list((self.data / "backups").glob("*.zip")))

        # started again: the same files are scanned again and nothing is sent; a new one is
        second = self.start()
        self.assertTrue(second.wait(lambda: second.svc.catalog.ready))
        self.make("c.jpg", b"third" * 40)
        self.assertTrue(second.wait(lambda: second.status("c.jpg") == STATUS.UPLOADED), "a new photo still uploads")
        self.assertEqual(sorted(name for name, _data in self.lib.uploads), ["a.jpg", "b.jpg", "c.jpg"])
        self.assertEqual(second.status("a.jpg"), STATUS.UPLOADED)
        self.assertEqual(second.svc.engine.problems(), {})

    def test_a_copy_of_an_uploaded_file_is_a_local_copy_not_a_second_upload(self):
        self.make("a.jpg", b"same" * 40)
        c = self.start()
        scanner.add_folder(c.database, str(self.photos), db.MODE.WATCHED, T0)
        self.assertTrue(c.wait(lambda: c.status("a.jpg") == STATUS.UPLOADED))
        (self.photos / "copy.jpg").write_bytes((self.photos / "a.jpg").read_bytes())
        os.utime(self.photos / "copy.jpg", (OLD, OLD))
        os.utime(self.photos, (OLD + 99, OLD + 99))
        self.assertTrue(c.wait(lambda: c.status("copy.jpg") == STATUS.SKIPPED))
        self.assertEqual(len(self.lib.uploads), 1)

    def test_a_paused_computer_uploads_nothing_and_resumes(self):
        self.make("a.jpg", b"pause" * 40)
        c = self.start()
        c.svc.engine.set_pause("test", "paused by the test")
        scanner.add_folder(c.database, str(self.photos), db.MODE.WATCHED, T0)
        self.assertTrue(c.wait(lambda: c.status("a.jpg") == STATUS.QUEUED))
        time.sleep(0.5)
        c.svc.engine.wake()
        self.assertEqual(self.lib.uploads, [])
        c.svc.engine.set_pause("test", None)
        self.assertTrue(c.wait(lambda: c.status("a.jpg") == STATUS.UPLOADED))

    def test_the_heartbeat_and_snapshot_reach_the_shared_folder(self):
        c = self.start()
        shared = self.gdrive / "FlickrSync" / "shared"
        self.assertTrue(c.wait(lambda: exchange.heartbeat_file(shared, c.svc.me).exists()))
        self.assertTrue(c.wait(lambda: exchange.snapshot_file(shared, c.svc.me).exists()), "a snapshot is written")


if __name__ == "__main__":
    unittest.main()
