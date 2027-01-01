"""Step 8d-1: the real services' object graph and the plain methods (no engine jobs yet)."""
import argparse
import shutil
import tempfile
import unittest
from unittest import mock
from pathlib import Path

import support  # noqa: F401  (makes the repository importable)

from flickrsync import __main__ as M, views
from flickrsync import backup, config, db, flickr, jobs as jobs_mod, services as S, setupcheck, shared as shared_mod

NOW = 1_800_000_000
NSID = "12345678@N00"


class FakeClient:
    def __init__(self, login, **kw):
        self.login = login
        self.kw = kw

    def get_image(self, url):
        return 404, None

    def head_size(self, url):
        return None


class Base(unittest.TestCase):
    login = True
    drive = True
    make_shared = True

    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="fs-svc-"))
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.data = self.tmp / "data"
        self.data.mkdir()
        self.now = NOW
        ident = config.load_identity(self.data, NOW)
        self.settings = config.Settings(self.data, ident.computer_id)
        self.gdrive = self.tmp / "gdrive"
        self.backups = backup.Backups(self.data, ident.computer_id, self.settings.get)
        self.database = db.Database(self.data)
        self.ctx = M.Context(self.data, NOW, ident, self.settings, self.database, self.backups, None,
                             argparse.Namespace())
        self.svc = None
        self.addCleanup(self.cleanup)

    def cleanup_services(self):
        if self.svc is not None:
            self.svc.stop()
            self.svc.close()
            self.svc = None

    def cleanup(self):
        self.cleanup_services()
        self.backups.close()
        self.database.close()

    def configure(self):
        """Apply the flags a test set (``self.drive`` and so on) before it builds the services."""
        if self.drive:
            self.settings.set("drive_location", str(self.gdrive), NOW)
            if self.make_shared:
                (self.gdrive / "FlickrSync" / "shared").mkdir(parents=True, exist_ok=True)
        if self.login:
            config.save_login(self.data, config.Login("key", "secret", "tok", "toksecret", NSID))

    def build(self, **kw):
        self.configure()
        kw.setdefault("client_factory", FakeClient)
        kw.setdefault("local_apps_root", self.tmp / "local-apps")
        kw.setdefault("clock", lambda: self.now)
        self.svc = S.RealServices(self.ctx, **kw)
        return self.svc


class TestMovedFolder(Base):
    """A data folder from another machine (decision #213)."""

    def moved(self):
        self.ctx.identity = config.Identity(self.ctx.identity.computer_id, "another-machine", NOW, moved=True)
        config.save_identity(self.data, self.ctx.identity)
        return self.build()

    def test_it_is_paused_and_writes_nothing_to_google_drive(self):
        s = self.moved()
        before = sorted(p for p in self.gdrive.rglob("*"))
        self.assertIsNone(s.shared)
        self.assertIsNone(s.drive_folder)
        self.assertEqual(s.engine.pause_reason(), S.MOVED)
        self.assertEqual(views.status(s)["text"], "Paused: is this a new computer?")
        for group in ("shared", "catalog", "uploader"):
            s.engine.tick(group, NOW)
        self.assertEqual(sorted(p for p in self.gdrive.rglob("*")), before)

    def test_a_new_computer_gets_an_id_and_drops_the_old_claims(self):
        s = self.moved()
        old = s.me
        state = s.setup  # what the old machine had tested and confirmed
        state.path, state.drive_test, state.final_check = "first", {"ok": True}, {"ok": True}
        state.confirm_shared_offline(NOW, str(self.gdrive))
        s.settings.set("name", "Old PC", NOW)
        backups = self.data / "backups"
        backups.mkdir(exist_ok=True)
        (backups / f"flickrsync-backup-{old}-20261201-0000.zip").write_bytes(b"old")
        (backups / "flickrsync-backup-other1-20261201-0000.zip").write_bytes(b"other")
        with s.db.transaction() as con:
            con.execute("INSERT INTO own_claims (sha1, since, t) VALUES (?,?,?)", (b"x" * 20, NOW, NOW))
        self.assertTrue(s.answer_moved("new", NOW))
        now = config.load_identity(self.data, NOW)
        self.assertNotEqual(now.computer_id, old)
        self.assertFalse(now.moved)
        self.assertEqual(s.db.con.execute("SELECT COUNT(*) FROM own_claims").fetchone()[0], 0)
        self.assertFalse(s.setup.started)
        saved = setupcheck.SetupState.load(self.data)
        self.assertEqual((saved.path, saved.drive_test, saved.final_check, saved.offline_ack),
                         (setupcheck.ANOTHER, None, None, None))
        self.assertEqual(s.settings.get("name"), config.default_computer_name())
        self.assertEqual([p.name for p in backups.glob("*.zip")], ["flickrsync-backup-other1-20261201-0000.zip"])
        self.assertTrue(s.restart_ready.is_set())
        s.shutdown_backup()  # the restart closes first
        self.assertFalse(list(backups.glob(f"flickrsync-backup-{old}-*.zip")))
        self.assertFalse(s.answer_moved("same", NOW))  # answered once

    def test_the_same_computer_keeps_its_id(self):
        s = self.moved()
        self.assertTrue(s.answer_moved("same", NOW))
        now = config.load_identity(self.data, NOW)
        self.assertEqual((now.computer_id, now.moved), (s.me, False))

    def old_heartbeat(self, me):
        """This computer's heartbeat as the machine before the reinstall wrote it."""
        shared = self.gdrive / "FlickrSync" / "shared"
        shared.mkdir(parents=True, exist_ok=True)
        shared_mod.Heartbeats(shared, me, "another-machine", "1").write(NOW, "PC", "idle", None, 0, False, 0)

    def test_the_same_computer_is_not_taken_for_a_clone_after_the_restart(self):
        s = self.moved()
        me = s.me
        self.old_heartbeat(me)
        self.assertTrue(s.answer_moved("same", NOW))
        self.cleanup_services()
        self.ctx.identity = config.load_identity(self.data, NOW)
        s = self.build()
        s.jobs.heartbeat(NOW)
        self.assertNotEqual(s.engine.pause_reason(), jobs_mod.CLONE)
        self.assertFalse(s.findings.clone)
        self.assertIsNone(config.load_identity(self.data, NOW).was)  # accepted once, not after every restart
        self.old_heartbeat(me)  # the old machine writes again: it really is running
        self.cleanup_services()
        self.ctx.identity = config.load_identity(self.data, NOW)
        s = self.build()
        s.jobs.heartbeat(NOW + 30)
        self.assertTrue(s.findings.clone)

    def test_there_is_nothing_to_answer_on_an_ordinary_start(self):
        s = self.build()
        self.assertFalse(s.answer_moved("new", NOW))
        self.assertFalse(s.restart_ready.is_set())


class TestGraph(Base):
    def test_everything_is_built(self):
        s = self.build()
        for name in ("catalog", "matcher", "uploader", "claims", "ledger", "decisions", "peer_ledger", "heartbeats",
                     "settings_sync", "snapshots", "packages", "importer", "remote_apps", "local_apps",
                     "drive_space", "drive_backups", "engine", "activity", "estimator", "parallelism", "limiter"):
            self.assertIsNotNone(getattr(s, name), name)
        self.assertEqual(s.shared, self.gdrive / "FlickrSync" / "shared")
        self.assertIsNone(s.engine.pause_reason())
        self.assertIs(s.restart_ready, s.engine.restart_ready)
        self.assertIsInstance(s, M.Services)

    def test_client_gets_the_login_and_counts_calls(self):
        s = self.build()
        self.assertEqual(s.client.login.api_key, "key")
        self.assertIs(s.uploader.client, s.client)
        s.client.kw["on_call"]("flickr.people.getPhotos")
        s.client.kw["on_call"]("flickr.people.getPhotos")
        self.assertEqual(s.calls_hour(), 2)

    def test_the_real_client_is_limited_to_the_allowlist(self):
        s = self.build(client_factory=flickr.new_client)
        self.assertIsNotNone(s.client)
        self.assertEqual(set(flickr.ALLOWED), {"flickr.test.login", "flickr.people.getPhotos", flickr.UPLOAD})

    def test_each_start_writes_a_header_without_secrets(self):
        s = self.build()
        with self.assertLogs("flickrsync.services", "INFO") as logged:
            s._log_header()
        line = logged.output[0]
        for key in ("version=", "python=", "system=", f"computer={s.me}", "match_rule=", "state_format=9", "uncertain="):
            self.assertIn(key, line)
        for private in ("toksecret", "tok ", str(self.data)):
            self.assertNotIn(private, line)

    def test_no_login_pauses(self):
        self.login = False
        s = self.build()
        self.assertIsNone(s.client)
        self.assertEqual(s.engine.pause_reason(), S.NO_LOGIN)

    def test_login_later_rewires(self):
        self.login = False
        s = self.build()
        config.save_login(self.data, config.Login("key", "secret", "tok", "toksecret", NSID))
        s.rewire()
        self.assertIsNotNone(s.client)
        self.assertIs(s.uploader.client, s.client)
        self.assertIsNone(s.engine.pause_reason())

    def test_no_drive_location_pauses_and_builds_nothing_shared(self):
        self.drive = False
        s = self.build()
        self.assertEqual(s.engine.pause_reason(), S.NO_DRIVE)
        self.assertIsNone(s.uploader)
        self.assertIsNone(s.packages)
        self.assertIsNone(s.remote_apps)
        s.flush()  # nothing to flush, and no error

    def test_missing_shared_folder_pauses(self):
        self.make_shared = False
        s = self.build()
        self.assertEqual(s.engine.pause_reason(), S.NO_SHARED)
        self.assertIsNone(s.uploader)
        (self.gdrive / "FlickrSync" / "shared").mkdir(parents=True)
        s.rewire()
        self.assertIsNotNone(s.uploader)
        self.assertIsNone(s.engine.pause_reason())

    def test_newer_major_format_pauses_uploads(self):
        s = self.build()
        s.note_newer_format("snapshot")
        self.assertEqual(s.engine.pause_reason(), S.NEWER_FORMAT)
        self.assertEqual(s.guard.sources(), ["snapshot"])
        s.rewire()  # a rewire keeps it
        self.assertEqual(s.engine.pause_reason(), S.NEWER_FORMAT)

    def test_allowance_shrinks_with_use(self):
        s = self.build()
        self.assertGreater(s.allowance(NOW), 0)
        self.assertEqual(s.budget_wait(NOW), 0)
        for _ in range(3000):
            s.client.kw["on_call"]("x")
        self.assertEqual(s.budget_wait(NOW), S.BUDGET_WAIT_S)
        self.assertFalse(s.api_room(2))

    def test_matcher_hooks_have_nothing_to_say_without_the_shared_folder(self):
        self.drive = False
        s = self.build()
        self.assertIsNone(s._peer_check(None, 0))
        self.assertIsNone(s._decision_check(b"x" * 20))
        self.assertEqual(s._fetch_picture("https://x/y.jpg"), (404, None))  # the client is asked as usual

    def test_version_is_read(self):
        self.assertEqual(self.build().version, (support.REPO / "VERSION").read_text().strip())

    def test_build_function(self):
        self.configure()
        self.svc = S.build(self.ctx)
        self.assertIsInstance(self.svc, S.RealServices)


class TestLifecycle(Base):
    def test_start_stop_flush_backup_close_in_order(self):
        s = self.build()
        s.start()
        self.assertTrue(s.engine.running)
        s.stop()
        self.assertFalse(s.engine.running)
        s.flush()
        s.shutdown_backup()
        s.close()
        s.close()  # twice is fine
        self.assertTrue(self.backups.backups())

    def test_start_twice_is_an_error(self):
        s = self.build()
        s.start()
        with self.assertRaises(RuntimeError):
            s.start()

    def test_start_announces_and_cleans_our_leftovers(self):
        s = self.build()
        s.work.mkdir()
        (s.work / "old").mkdir()
        (s.work / "old" / "x").write_bytes(b"1")
        (s.work / "y").write_bytes(b"1")
        (self.data / "backups").mkdir(exist_ok=True)
        (self.data / "backups" / "~half").write_bytes(b"1")
        s.start()
        self.assertEqual(list(s.work.iterdir()), [])
        self.assertFalse((self.data / "backups" / "~half").exists())
        self.assertTrue((self.tmp / "local-apps" / "FlickrSync" / "app.json").is_file())

    def test_stop_before_start_is_fine(self):
        self.build().stop()

    def test_a_failing_recovery_does_not_stop_the_start(self):
        class Boom:
            pending = []

            def pause_reason(self):
                return None

            def catch_up(self, *a, **k):
                raise RuntimeError("boom")
        self.ctx.recovery = Boom()
        s = self.build()
        s.start()
        self.assertTrue(s.engine.running)

    def test_recovery_catch_up_gets_the_shared_folder_and_account(self):
        seen = {}

        class Rec:
            pending = []

            def pause_reason(self):
                return None

            def catch_up(self, database, **k):
                seen.update(k)
        self.ctx.recovery = Rec()
        s = self.build()
        s.start()
        self.assertEqual(seen["shared"], s.shared)
        self.assertEqual(seen["account_nsid"], NSID)
        self.assertIs(seen["snapshots"], s.snapshots)


class TestCommands(Base):
    def test_package_needs_a_read_library(self):
        self.assertIn("hasn't read", self.build().new_computer_package())

    def test_package_without_drive(self):
        self.drive = False
        self.assertEqual(self.build().new_computer_package(), S.NO_DRIVE)
        self.assertEqual(self.svc.import_package(None), S.NO_DRIVE)

    def test_package_without_login(self):
        self.login = False
        self.assertEqual(self.build().new_computer_package(), S.NO_LOGIN)
        self.assertEqual(self.svc.import_package(None), S.NO_LOGIN)

    def test_import_with_nothing_found(self):
        self.assertIn("No new-computer package", self.build().import_package(None))

    def test_import_of_a_bad_file_says_so(self):
        bad = self.tmp / "bad.zip"
        bad.write_bytes(b"not a zip")
        self.assertIn("could not be imported", self.build().import_package(str(bad)))


class TestResume(Base):
    def test_resume_works_while_the_google_drive_location_changes(self):
        s = self.build()
        s.set_user_pause(True)
        up = mock.Mock()
        with mock.patch.object(type(s), "uploader", mock.PropertyMock(side_effect=[up, None, None]), create=True):
            s.set_user_pause(False)
        up.ask_again.assert_called_once_with()
        self.assertFalse(s.user_paused)


class TestDashboard(Base):
    def get(self, url, path):
        import http.client
        from urllib.parse import urlsplit
        port = urlsplit(url).port
        c = http.client.HTTPConnection("127.0.0.1", port, timeout=5)
        c.request("GET", path)
        r = c.getresponse()
        body = r.read()
        c.close()
        return r.status, body

    def test_off_by_default_in_tests(self):
        s = self.build()
        s.start()
        self.assertIsNone(s.dashboard_url)
        self.assertIsNone(s.dashboard)

    def test_start_publishes_the_address_and_stop_closes_it(self):
        import json
        s = self.build(serve=True, dashboard_ports=[0])
        s.start()
        url = s.dashboard_url
        self.assertTrue(url and url.startswith("http://localhost:"))
        status, body = self.get(url, "/api/state")
        self.assertEqual(status, 200)
        app = json.loads(body)["sections"]["app"]
        self.assertEqual((app["computer"], app["running"], app["restart_pending"]), (s.computer_name, True, False))
        self.assertEqual(app["pause"], s.engine.pause_reason())
        s.stop()
        with self.assertRaises(OSError):
            self.get(url, "/")

    def test_a_dashboard_that_fails_to_start_leaves_nothing_bound(self):
        from unittest import mock
        s = self.build(serve=True, dashboard_ports=[0])
        with mock.patch.object(S.server_mod.Dashboard, "start", side_effect=RuntimeError("boom")):
            s.start()
        self.assertIsNone(s.dashboard)
        self.assertIsNone(s.dashboard_url)
        self.assertTrue(s.engine.running)

    def test_no_free_port_still_runs(self):
        import socket
        sock = socket.socket()
        self.addCleanup(sock.close)
        sock.bind(("127.0.0.1", 0))
        sock.listen()
        s = self.build(serve=True, dashboard_ports=[sock.getsockname()[1]])
        s.start()
        self.assertIsNone(s.dashboard_url)
        self.assertTrue(s.engine.running)


if __name__ == "__main__":
    unittest.main()
