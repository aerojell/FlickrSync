"""Step 9d-4d: a rebuilt computer carries on as the one it was, from its Google Drive copy (decisions #166, #173).
Two simulated computers share one temporary Google Drive folder."""
import json
import unittest
from unittest import mock

import support  # noqa: F401  (makes the repository importable)

from test_backuptab import TabData
from test_services import NOW

from cedarwoodcommon import files
from flickrcommon import exchange
from flickrsync import backup, backuptab, config, db, drivebackup, recovery, setupcheck, setuptab, shared, takeover
from flickrsync.db import STATUS

OLD = "01dc01"
DAY = 86400
T_COPY = NOW - 7 * DAY


class Rebuilt(TabData):
    """This install is brand new (its own ID, three folders); OLD-DESKTOP left a copy in Google Drive a week ago."""

    def setUp(self):
        super().setUp()
        self.settings.save()  # as Setup does when the location is chosen
        self.me = self.svc.me
        self.drive = self.svc.drive_folder
        self.shared_dir = self.svc.shared
        self.make_old()
        self.beat(OLD, T_COPY, "OLD-DESKTOP")

    def make_old(self):
        data = self.tmp / "old-data"
        database = db.Database(data)
        try:
            config.save_identity(data, config.Identity(OLD, "the-old-machine", T_COPY - DAY))
            s = config.Settings(data, OLD)
            s.set("drive_location", "D:/old/drive", T_COPY)
            s.set("speed_cap_kbs", 500, T_COPY)
            s.set("start_at_login", True, T_COPY)
            s.save()
            with database.transaction() as con:
                folder = con.execute("INSERT INTO folders (path, vol, mode, added_t, scan_t) VALUES "
                                     "('C:/old-photos', NULL, 0, 1, 5)").lastrowid
                d = con.execute("INSERT INTO dirs (folder_id, path, mtime) VALUES (?, '', 1)", (folder,)).lastrowid
                con.execute("INSERT INTO files (dir_id, name, size, mtime, status, status_t) VALUES (?, 'a.jpg', 1, 1, ?, 1)",
                            (d, STATUS.UPLOADED))
            local = backup.Backups(data, OLD, s.get)
            try:
                res = drivebackup.DriveBackups(local, self.drive, s.get).run_scheduled(T_COPY, lambda since=None: True)
                self.assertEqual(res.status, "backed_up", res.why)
            finally:
                local.close()
        finally:
            database.close()

    def beat(self, computer, seen, name):
        files.atomic_write_json(exchange.heartbeat_file(self.shared_dir, computer),
                                {"v": 1, "computer": computer, "name": name, "last_seen_t": seen, "status": "idle",
                                 "version": "1", "machine": "the-old-machine"})

    def ask(self):
        takeover.request(self.svc, OLD, NOW)

    def restart(self):
        """Close this copy and do what the next start does before opening the databases."""
        self.svc.stop()
        self.svc.close()
        self.svc = None
        self.backups.close()
        self.database.close()
        return backuptab.apply_pending_restore(self.data, NOW + 5, relaunched=True)

    def identity(self):
        return files.read_json(self.data / config.IDENTITY_FILE)[0]


class Listing(Rebuilt):
    def test_step_7_lists_the_other_computer_and_the_folders_that_would_go(self):
        got = setuptab.page(self.svc, NOW)["restore"]
        self.assertEqual(got["folders"], 3)
        self.assertEqual(got["computers"], [{"id": OLD, "name": "OLD-DESKTOP", "backup_t": got["computers"][0]["backup_t"],
                                             "seen_t": T_COPY, "free": True}])

    def test_a_computer_seen_today_cannot_be_taken_over(self):
        self.beat(OLD, NOW - DAY + 60, "OLD-DESKTOP")
        self.assertFalse(takeover.offer(self.svc, NOW)["computers"][0]["free"])
        with self.assertRaisesRegex(takeover.TakeoverError, "24 hours"):
            self.ask()
        self.assertFalse((self.data / takeover.STAGED_FILE).exists())

    def test_a_heartbeat_that_cannot_be_read_counts_as_in_use(self):
        exchange.heartbeat_file(self.shared_dir, OLD).write_text("{", "utf-8")
        self.assertFalse(takeover.offer(self.svc, NOW)["computers"][0]["free"])

    def test_nothing_is_offered_after_start_upload_now(self):
        self.svc.setup.uploads_started = {"t": NOW}
        self.assertIsNone(takeover.offer(self.svc, NOW))
        with self.assertRaisesRegex(takeover.TakeoverError, "has started"):
            self.ask()

    def test_this_computers_own_copy_is_not_listed(self):
        mine = self.drive / "backups" / self.me
        mine.mkdir(parents=True, exist_ok=True)  # the running app may have written its weekly copy
        (mine / f"flickrsync-drive-{self.me}-20261201-0300.zip").write_bytes(b"x")
        self.assertEqual([c["id"] for c in takeover.offer(self.svc, NOW)["computers"]], [OLD])


class Asking(Rebuilt):
    def test_the_copy_is_downloaded_checked_and_the_app_closes(self):
        status, body = self.call("POST", "/api/setup/restore", {"computer": OLD})
        self.assertEqual(status, 200, body)
        self.assertTrue((self.data / takeover.STAGED_FILE).is_file())
        self.assertTrue(self.svc.restart_ready.is_set())

    def test_a_damaged_copy_is_reported_and_nothing_closes(self):
        for p in (self.drive / "backups" / OLD).iterdir():
            p.write_bytes(b"not a zip")
        status, body = self.call("POST", "/api/setup/restore", {"computer": OLD})
        self.assertEqual(status, 400)
        self.assertIn("passes its checks", body["error"])
        self.assertFalse((self.data / takeover.STAGED_FILE).exists())
        self.assertFalse((self.data / takeover.REQUEST_FILE).exists())
        self.assertFalse(self.svc.restart_ready.is_set())

    def test_an_unknown_computer_is_refused(self):
        for computer in ("ffffff", "../x", None, 5):
            self.assertEqual(self.call("POST", "/api/setup/restore", {"computer": computer})[0], 400, computer)

    def test_closing_for_good_drops_the_download(self):
        self.ask()
        backuptab.cancel_request(self.data)
        self.assertFalse((self.data / takeover.STAGED_FILE).exists())


class FromTheReview(Rebuilt):
    def test_a_slow_download_is_not_taken_for_an_old_request(self):
        real = takeover.shutil.copyfile

        def slow(*args):
            self.now = NOW + 600
            return real(*args)

        with mock.patch.object(takeover.shutil, "copyfile", slow):
            self.ask()
        self.svc.stop()
        self.svc.close()
        self.svc = None
        self.backups.close()
        self.database.close()
        self.assertIn("carries on", backuptab.apply_pending_restore(self.data, NOW + 605, relaunched=True))

    def test_a_computer_that_has_uploaded_is_never_offered_it(self):
        folder = self.svc.db.con.execute("SELECT id FROM folders LIMIT 1").fetchone()[0]
        d = self.svc.db.con.execute("INSERT INTO dirs (folder_id, path) VALUES (?, '')", (folder,)).lastrowid
        self.svc.db.con.execute("INSERT INTO files (dir_id, name, size, mtime, status, status_t) VALUES (?, 'u', 1, 1, ?, 1)",
                                (d, STATUS.UPLOADED))
        self.svc.setup.ask_to_start_again()  # what switching accounts leaves behind
        self.assertIsNone(takeover.offer(self.svc, NOW))
        with self.assertRaisesRegex(takeover.TakeoverError, "has started"):
            self.ask()

    def test_an_upload_known_only_from_the_history_counts_too(self):
        path = exchange.ledger_file(self.shared_dir, self.me, NOW)
        files.append_jsonl(path, [{"v": 1, "t": NOW, "e": "done"}])
        self.assertIsNone(takeover.offer(self.svc, NOW))

    def test_a_restored_computer_cannot_take_over_a_second_one(self):
        self.svc.setup.restored_as = {"t": NOW, "name": "X"}
        with self.assertRaisesRegex(takeover.TakeoverError, "already been restored"):
            self.ask()

    def test_start_upload_now_during_the_download_stops_it(self):
        real = takeover.shutil.copyfile

        def press(*args):
            self.svc.setup.uploads_started = {"t": NOW}
            return real(*args)

        with mock.patch.object(takeover.shutil, "copyfile", press):
            with self.assertRaisesRegex(takeover.TakeoverError, "has started"):
                self.ask()
        self.assertFalse((self.data / takeover.STAGED_FILE).exists())
        self.assertFalse((self.data / takeover.REQUEST_FILE).exists())

    def test_start_upload_now_before_the_restart_changes_nothing_and_step_7_says_so(self):
        self.ask()
        self.svc.setup.uploads_started = {"t": NOW}
        self.svc.setup.save(self.data)
        self.svc.stop()
        self.svc.close()
        self.svc = None
        self.backups.close()
        self.database.close()
        self.assertIn("failed", backuptab.apply_pending_restore(self.data, NOW + 5, relaunched=True))
        self.assertEqual(self.identity()["computer_id"], self.me)
        self.assertIn("has started", setupcheck.SetupState.load(self.data).restore_failed["why"])

    def test_a_damaged_newest_copy_gives_way_to_an_older_one(self):
        (self.drive / "backups" / OLD / f"flickrsync-drive-{OLD}-20991231-0000.zip").write_bytes(b"damaged")
        self.ask()
        self.assertNotIn("2099", files.read_json(self.data / takeover.REQUEST_FILE)[0]["backup"])

    def test_a_copy_holding_another_identity_is_refused(self):
        other = self.drive / "backups" / "bbbbbb"
        other.mkdir(parents=True)
        for p in (self.drive / "backups" / OLD).iterdir():
            (other / p.name.replace(OLD, "bbbbbb")).write_bytes(p.read_bytes())
        with self.assertRaisesRegex(takeover.TakeoverError, "passes its checks"):
            takeover.request(self.svc, "bbbbbb", NOW)

    def test_the_other_apps_files_are_read_again(self):
        data = self.tmp / "x.db"
        con = takeover.sqlite3.connect(str(data))
        con.execute("CREATE TABLE state (key TEXT PRIMARY KEY, value TEXT)")
        con.execute("INSERT INTO state VALUES ('otherapps_positions', '{}'), ('localapps_positions', '{}')")
        con.commit()
        con.close()
        takeover._reread_other_apps(data)
        con = takeover.sqlite3.connect(str(data))
        self.assertEqual([r[0] for r in con.execute("SELECT key FROM state")], ["localapps_positions"])
        con.close()


class Restoring(Rebuilt):
    def setUp(self):
        super().setUp()
        self.temp_files = [exchange.heartbeat_file(self.shared_dir, self.me),
                           self.shared_dir / "drives" / f"{self.me}.jsonl",
                           self.shared_dir / "claims" / self.me / "2026-12-08.jsonl",
                           exchange.snapshot_file(self.shared_dir, self.me),
                           self.drive / "drive-index" / "V1" / f"{self.me}.fsdb.gz",
                           self.drive / "backups" / self.me / f"flickrsync-drive-{self.me}-20261201-0300.zip",
                           self.data / "backups" / f"flickrsync-backup-{self.me}-20261201-0300.zip"]
        self.kept = [self.shared_dir / "ledger" / self.me / "2026-12.jsonl",
                     self.shared_dir / "decisions" / f"{self.me}.jsonl"]

    def run_restore(self):
        self.ask()
        self.svc.stop()  # whatever the running copy wrote on its way out is there before the files are made
        for p in self.temp_files + self.kept:
            p.parent.mkdir(parents=True, exist_ok=True)
            if not p.exists():
                p.write_bytes(b"")
        return self.restart()

    def test_this_computer_becomes_the_old_one_on_this_machine(self):
        key = (self.data / config.LOGIN_FILE).read_bytes()
        said = self.run_restore()
        self.assertIn("carries on as OLD-DESKTOP", said)
        ident = self.identity()
        self.assertEqual((ident["computer_id"], ident["machine"]), (OLD, config.machine_fingerprint()))
        self.assertFalse(config.load_identity(self.data, NOW).moved)
        s = config.Settings(self.data, OLD)
        self.assertEqual((s.get("drive_location"), s.get("start_at_login"), s.get("speed_cap_kbs"), s.get("name")),
                         (str(self.gdrive), False, 500, "OLD-DESKTOP"))
        self.assertEqual((self.data / config.LOGIN_FILE).read_bytes(), key)
        database = db.Database(self.data)
        try:
            self.assertEqual([r[0] for r in database.con.execute("SELECT path FROM folders")], ["C:/old-photos"])
        finally:
            database.close()
        self.assertFalse((self.data / takeover.STAGED_FILE).exists())

    def test_uploads_still_wait_for_start_upload_now(self):
        self.run_restore()
        state = setupcheck.SetupState.load(self.data)
        self.assertFalse(state.started)
        self.assertIsNotNone(state.uploads_started)  # or the restored uploads would count as a press
        self.assertEqual(state.restored_as["name"], "OLD-DESKTOP")

    def test_the_catch_up_is_left_to_do(self):
        self.run_restore()
        rec = recovery.Recovery(self.data)
        self.assertEqual((rec.pending, rec.report.takeover), (["replay", "rescan"], "OLD-DESKTOP"))
        self.assertIn("carries on as OLD-DESKTOP", rec.banner())
        self.assertIn("Start upload now", rec.banner())

    def test_what_the_new_install_wrote_goes_except_history_and_choices(self):
        self.run_restore()
        for p in self.temp_files + [exchange.heartbeat_file(self.shared_dir, OLD)]:
            self.assertFalse(p.exists(), p)
        for p in self.kept:
            self.assertTrue(p.exists(), p)
        self.assertTrue(list((self.drive / "backups" / OLD).iterdir()))

    def test_a_copied_folders_id_keeps_its_shared_files(self):
        obj, _ = files.read_json(self.data / config.IDENTITY_FILE)
        obj["machine"] = "another-machine"
        files.atomic_write_json(self.data / config.IDENTITY_FILE, obj)
        self.run_restore()
        self.assertEqual(self.identity()["computer_id"], OLD)
        for p in self.temp_files[:-1]:  # the last one is in this computer's own data folder
            self.assertTrue(p.exists(), p)
        self.assertFalse(self.temp_files[-1].exists())

    def test_a_forgotten_computer_comes_back(self):
        exchange.DecisionWriter(self.shared_dir, "bbbbbb").append(
            [exchange.Decision(NOW + 900, "forget_computer", "bbbbbb", forget=OLD)])  # a clock that runs ahead
        self.run_restore()
        database = db.Database(self.data)
        try:
            shared.Decisions(database, self.shared_dir, OLD).poll(NOW + 10)
            self.assertNotIn(OLD, shared.forgotten_computers(database))
        finally:
            database.close()

    def test_a_computer_that_came_back_meanwhile_changes_nothing(self):
        self.ask()
        self.beat(OLD, NOW, "OLD-DESKTOP")
        said = self.restart()
        self.assertIn("failed", said)
        self.assertEqual(self.identity()["computer_id"], self.me)
        self.assertTrue(exchange.heartbeat_file(self.shared_dir, OLD).exists())
        self.assertFalse((self.data / takeover.STAGED_FILE).exists())
        self.assertIn("didn't work", " ".join(recovery.Recovery(self.data).notes()))

    def test_a_swap_that_fails_leaves_this_computer_as_it_was(self):
        self.ask()
        with mock.patch.object(recovery, "_place", side_effect=OSError("disk full")):
            self.assertIn("failed", self.restart())
        self.assertEqual(self.identity()["computer_id"], self.me)
        self.assertEqual(recovery.Recovery(self.data).pending, [])
        self.assertTrue((self.data / "state.db").exists())
        self.assertFalse(setupcheck.SetupState.load(self.data).started)


if __name__ == "__main__":
    unittest.main()
