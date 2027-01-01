"""Step 9c-2: the Backups tab (flickrsync/backuptab.py and its routes), through real services and real HTTP."""
import http.client
import json
import os
import types
import unittest
from unittest import mock

import support  # noqa: F401  (makes the repository importable)

from test_recovery import Base as RecoveryBase, T0, HOUR, DAY
from test_services import NOW
from test_views import Data

from flickrsync import backuptab, config, drivespace, footprint
from flickrsync import recovery as R

GB = 1 << 30


class TabData(Data):
    def setUp(self):
        super().setUp()
        self.svc.close()
        self.svc = self.build(serve=True, dashboard_ports=[0])
        self.svc.start()
        # The engine's own jobs (a backup, the shared settings) would use the same files while a test reads or deletes
        # them, which fails now and then on Windows (decision #307). The dashboard stays up; a test runs a job itself.
        self.assertTrue(self.svc.engine.stop(10))
        self.svc.engine._stop.clear()  # stopped, but a job run by hand isn't told to end early
        self.port = self.svc.dashboard.port
        self.con = self.svc.db.con

    def call(self, method, path, body=None):
        c = http.client.HTTPConnection("127.0.0.1", self.port, timeout=30)
        try:
            h = {"Host": f"127.0.0.1:{self.port}"}
            data = None
            if method == "POST":
                h.update({"X-FlickrSync-Dashboard": "1", "Content-Type": "application/json"})
                data = json.dumps(body or {})
            c.request(method, path, body=data, headers=h)
            r = c.getresponse()
            return r.status, json.loads(r.read() or b"{}")
        finally:
            c.close()


class TestPage(TabData):
    def test_a_new_computer_has_no_backup_yet_and_the_settings_are_shown(self):
        d = backuptab.page(self.svc, NOW)
        self.assertEqual(d["interval"], 4)
        self.assertEqual(d["intervals"], [1, 3, 4, 6, 12, 24])
        self.assertEqual((d["retention"]["recent"], d["retention"]["daily"], d["retention"]["weekly"]), (8, 7, 4))
        self.assertEqual(d["retention"]["cap_mb"], 2048)
        self.assertIsNone(d["restore_pending"])
        self.assertIsNone(d["recovery"]["banner"])
        self.assertEqual(d["recovery"]["pending"], [])

    def test_back_up_now_adds_a_verified_row_that_can_be_restored(self):
        self.assertEqual(backuptab.back_up_now(self.svc, NOW)["status"], "backed_up")
        d = backuptab.page(self.svc, NOW + 1)
        (row,) = [r for r in d["list"] if r["kind"].startswith("Back up now")]
        self.assertEqual((row["kind"].split(" ·")[0], row["where"], row["check"], row["restorable"]),
                         ("Back up now", "This computer", "verified", True))
        self.assertGreater(row["size"], 0)
        self.assertEqual(d["status"]["last"]["t"], NOW)
        self.assertGreaterEqual(d["status"]["count"], 1)

    def test_database_sizes_are_by_table_and_add_up_to_the_file(self):
        self.con.execute("INSERT INTO folders (path, vol, mode, added_t) VALUES ('/x', NULL, 0, 1)")
        s = backuptab.sizes(self.svc, NOW)
        self.assertIs(backuptab.sizes(self.svc, NOW + 5), s)  # remembered for a minute
        for key in ("state", "catalog"):
            db = s[key]
            self.assertGreater(db["bytes"], 0)
            self.assertLessEqual(sum(t["bytes"] for t in db["tables"]), db["bytes"])
        self.svc.db.con.execute("INSERT INTO cat.photos (id, media, uploaded) VALUES (1, 0, 1)")
        self.assertEqual([t["label"] for t in backuptab.sizes(self.svc, NOW + 999)["catalog"]["tables"]], ["Flickr library"])
        self.assertIn("File index", [t["label"] for t in s["state"]["tables"]])
        self.assertEqual((s["state"]["budget"], s["catalog"]["budget"]), (45 << 20, 35 << 20))  # the size-budget tests' limits
        local = s["local"]
        self.assertEqual(local["limit"], footprint.LOCAL_LIMIT)
        self.assertEqual(local["backups_cap"], 2048 << 20)  # the user's own "Local backups cap" setting
        self.assertGreaterEqual(local["total"], local["databases"])

    def test_sizes_are_measured_again_after_a_minute(self):
        first = backuptab.sizes(self.svc, NOW)
        self.assertIsNot(backuptab.sizes(self.svc, NOW + backuptab.SIZES_TTL_S + 1), first)


class TestSchedule(TabData):
    def test_the_interval_and_the_drive_switch_are_saved_as_shared_settings(self):
        self.assertTrue(backuptab.set_schedule(self.svc, NOW, hours=6, to_drive=False))
        self.assertEqual(self.svc.settings.get("backup_hours"), 6)
        self.assertFalse(self.svc.settings.get("backup_to_drive"))
        again = config.Settings(self.svc.data, self.svc.settings.computer_id)  # written to the file
        self.assertEqual(again.get("backup_hours"), 6)
        self.assertFalse(backuptab.set_schedule(self.svc, NOW + 1, hours=6))  # nothing changed

    def test_an_interval_that_is_not_offered_is_refused(self):
        for bad in (2, 0, 48):
            with self.assertRaises(ValueError):
                backuptab.set_schedule(self.svc, NOW, hours=bad)
        self.assertEqual(self.svc.settings.get("backup_hours"), 4)

    def test_routes(self):
        self.assertEqual(self.call("POST", "/api/backups/settings", {"hours": 12})[0], 200)
        self.assertEqual(self.svc.settings.get("backup_hours"), 12)
        for body in ({}, {"hours": 5}, {"hours": "6"}, {"hours": True}, {"to_drive": "yes"}):
            self.assertEqual(self.call("POST", "/api/backups/settings", body)[0], 400, body)
        status, data = self.call("GET", "/api/backups")
        self.assertEqual((status, data["interval"]), (200, 12))


class TestSpace(TabData):
    def test_check_now_measures_and_returns_the_card(self):
        usage = types.SimpleNamespace(total=100 * GB, used=96 * GB, free=4 * GB)
        self.svc.drive_space._usage = lambda p: usage
        self.assertTrue(backuptab.check_space(self.svc, NOW)["checking"])  # answers at once; the scan runs in the background
        self.svc._space_thread.join(10)
        card = backuptab.page(self.svc, NOW)["space"]
        self.assertEqual((card["level"], card["account"]["free"], card["checking"]), (drivespace.LOW, 4 * GB, False))
        status, body = self.call("POST", "/api/backups/space-check")
        self.assertEqual((status, body["known"]), (200, True))
        self.svc._space_thread.join(10)

    def test_a_failing_scan_is_logged_not_raised(self):
        def boom(p):
            raise OSError("drive gone")
        self.svc.drive_space._usage = boom
        backuptab.check_space(self.svc, NOW)
        self.svc._space_thread.join(10)
        self.assertFalse(backuptab._checking(self.svc))

    def test_without_google_drive_there_is_no_card(self):
        self.svc.drive_space.drive = None
        self.assertIsNone(backuptab.check_space(self.svc, NOW))
        self.assertIsNone(backuptab.page(self.svc, NOW)["space"])
        self.assertEqual(self.call("POST", "/api/backups/space-check")[0], 409)


class TestRequests(TabData):
    def newest_manual(self):
        return [r["name"] for r in backuptab.page(self.svc, NOW)["list"] if r["kind"].startswith("Back up now")][0]

    def test_a_restore_is_requested_by_name_and_closes_the_app_for_it(self):
        backuptab.back_up_now(self.svc, NOW)
        name = self.newest_manual()
        self.assertIsNotNone(backuptab.request_restore(self.svc, "flickrsync-backup-aaaaaa-19990101-0000.zip", NOW))
        self.assertFalse(self.svc.restart_ready.is_set())
        self.assertIsNone(backuptab.request_restore(self.svc, name, NOW))
        self.assertTrue(self.svc.restart_ready.is_set())
        self.assertEqual(backuptab.request_pending(self.svc.data), name)
        self.assertIn("already", backuptab.request_restore(self.svc, name, NOW + 1))
        self.assertEqual(backuptab.page(self.svc, NOW)["restore_pending"], name)

    def test_routes_check_their_input(self):
        for body in ({}, {"backup": ""}, {"backup": 5}, {"backup": "../../evil.zip"}):
            self.assertEqual(self.call("POST", "/api/backups/restore", body)[0], 400 if body.get("backup") in (None, "", 5) else 409, body)
        self.assertIsNone(backuptab.request_pending(self.svc.data))

    def test_back_up_now_and_open_folder_routes(self):
        self.assertEqual(self.call("POST", "/api/backups/now")[0], 200)
        with mock.patch.object(backuptab, "open_folder", return_value=True) as opened:
            self.assertEqual(self.call("POST", "/api/backups/open-folder", {"path": "C:\\Windows"})[0], 200)
        opened.assert_called_once_with(self.svc)  # nothing from the request is used
        with mock.patch.object(backuptab, "open_folder", return_value=False):
            self.assertEqual(self.call("POST", "/api/backups/open-folder")[0], 500)

    def test_open_folder_opens_only_the_backups_folder(self):
        with mock.patch.object(os, "startfile", create=True) as start, \
                mock.patch.object(backuptab.sys, "platform", "win32"):
            self.assertTrue(backuptab.open_folder(self.svc))
        start.assert_called_once_with(str(self.svc.backups.folder))

    def test_the_header_says_why_the_app_is_restarting(self):
        backuptab.back_up_now(self.svc, NOW)
        name = self.newest_manual()
        from flickrsync import views
        self.assertFalse(views.app_section(self.svc)["restoring"])
        backuptab.request_restore(self.svc, name, NOW)
        app = views.app_section(self.svc)
        self.assertTrue(app["restoring"] and app["restart_pending"])

    def test_the_recovery_notes_can_be_dismissed(self):
        rec = self.svc.recovery = R.Recovery(self.svc.data)
        rec.report = R.Report(t=NOW, action="files")
        rec._save()
        self.assertTrue(backuptab.page(self.svc, NOW)["recovery"]["banner"])
        self.assertEqual(self.call("POST", "/api/backups/dismiss-recovery")[0], 200)
        self.assertIsNone(backuptab.page(self.svc, NOW)["recovery"]["banner"])


class TestSampling(TabData):
    def test_a_big_table_is_sampled_not_read_whole(self):
        self.con.executemany("INSERT INTO folders (path, vol, mode, added_t) VALUES (?, NULL, 0, 1)",
                             [(f"/p{i}", ) for i in range(3000)])
        seen = []
        self.con.set_trace_callback(seen.append)
        try:
            weights = backuptab._table_weights(self.con, "main")
        finally:
            self.con.set_trace_callback(None)
        self.assertGreater(weights["folders"], 3000 * 8)
        self.assertTrue(all("LIMIT" in q or "COUNT(*) FROM main" in q or "PRAGMA" in q or "sqlite_master" in q for q in seen), seen)


class TestApplyRestore(RecoveryBase):
    """The restore itself, at the start of the next run (before the databases are opened)."""

    def request(self, name, t):
        from cedarwoodcommon import files
        files.atomic_write_json(self.data / backuptab.REQUEST_FILE, {"v": 1, "backup": name, "t": t})

    def test_the_requested_backup_is_put_back_and_the_request_is_removed(self):
        self.add_file("a.jpg")
        name = self.backup(T0)
        self.add_file("b.jpg")
        self.close()
        self.b.close()
        self.request(name, T0 + DAY)
        said = backuptab.apply_pending_restore(self.data, T0 + DAY, relaunched=True)
        self.assertEqual(said, f"restored {name}")
        self.assertFalse((self.data / backuptab.REQUEST_FILE).exists())
        self.assertEqual(self.reopen().con.execute("SELECT count(*) FROM files").fetchone()[0], 1)
        rec = R.Recovery(self.data)
        self.assertEqual((rec.report.action, rec.report.manual, rec.pending), ("restored", True, ["replay", "rescan"]))

    def test_nothing_happens_without_a_request(self):
        self.assertIsNone(backuptab.apply_pending_restore(self.data, T0))
        self.assertIsNone(R.Recovery(self.data).report)

    def test_an_old_request_is_ignored_not_carried_out_later(self):
        self.add_file("a.jpg")
        name = self.backup(T0)
        self.close()
        self.b.close()
        self.request(name, T0)
        self.assertIn("ignored", backuptab.apply_pending_restore(self.data, T0 + 5 * 60, relaunched=True))
        self.assertFalse((self.data / backuptab.REQUEST_FILE).exists())
        self.assertIsNone(R.Recovery(self.data).report)

    def test_a_restore_that_cannot_be_done_leaves_a_note_and_does_not_loop(self):
        self.request("flickrsync-backup-aaaaaa-19990101-0000.zip", T0)
        said = backuptab.apply_pending_restore(self.data, T0 + 5, relaunched=True)
        self.assertIn("failed", said)
        self.assertFalse((self.data / backuptab.REQUEST_FILE).exists())  # removed first
        rec = R.Recovery(self.data)
        self.assertIn("didn't work", rec.report.notes[0])
        self.assertIsNone(rec.banner())  # a note, not a recovery in progress
        self.assertEqual(rec.pending, [])

    def test_a_request_found_by_a_start_made_by_hand_is_removed_not_carried_out(self):
        self.add_file("a.jpg")
        name = self.backup(T0)
        self.add_file("b.jpg")
        self.close()
        self.b.close()
        self.request(name, T0)
        self.assertIn("ignored", backuptab.apply_pending_restore(self.data, T0 + 5))  # not started with --after-restart
        self.assertFalse((self.data / backuptab.REQUEST_FILE).exists())
        self.assertIsNone(R.Recovery(self.data).report)
        self.assertEqual(self.reopen().con.execute("SELECT count(*) FROM files").fetchone()[0], 2)

    def test_any_failure_while_restoring_is_a_note_not_a_crash(self):
        self.request("flickrsync-backup-aaaaaa-19990101-0000.zip", T0)
        with mock.patch.object(R, "restore_backup", side_effect=__import__("zipfile").BadZipFile("bad")):
            self.assertIn("failed", backuptab.apply_pending_restore(self.data, T0 + 5, relaunched=True))
        self.assertIn("didn't work", R.Recovery(self.data).report.notes[0])

    def test_cancelling_removes_the_request(self):
        self.request("x.zip", T0)
        backuptab.cancel_request(self.data)
        backuptab.cancel_request(self.data)  # nothing left: fine
        self.assertFalse((self.data / backuptab.REQUEST_FILE).exists())

    def test_an_unreadable_request_is_removed(self):
        (self.data / backuptab.REQUEST_FILE).write_text("not json", encoding="utf-8")
        self.assertIn("ignored", backuptab.apply_pending_restore(self.data, T0, relaunched=True))
        self.assertFalse((self.data / backuptab.REQUEST_FILE).exists())


if __name__ == "__main__":
    unittest.main()
