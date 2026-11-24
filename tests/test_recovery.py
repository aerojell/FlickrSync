"""flickrsync.recovery: start-up recovery, ledger replay, manual restore (decision #80)."""
import json
import os
import shutil
import sqlite3
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import support  # noqa: F401
from cedarwoodcommon import files as F
from flickrcommon import exchange
from flickrsync import backup as B
from flickrsync import catalog as K
from flickrsync import config as C
from flickrsync import db as D
from flickrsync import recovery as R
from flickrsync import snapshots as SN
from flickrsync.db import STATUS

T0 = 1_800_000_000
HOUR, DAY = 3600, 86400
ME = "aaaaaa"
NSID = "12345678@N00"
SHA = bytes(range(20))


def sha(n):
    return bytes([n]) * 20


class Base(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.data = self.root / "data"
        self.shared = self.root / "FlickrSync" / "shared"
        self.db = D.Database(self.data)
        self.closed = False
        self.addCleanup(self.close)
        C.save_identity(self.data, C.Identity(ME, "machine", T0 - 1000))
        s = C.Settings(self.data, ME)
        s.set("privacy", "public", T0 - 500)
        s.save()
        C.save_login(self.data, C.Login("key", "secret", "tok", "toksecret", NSID))
        self.cfg = {"backup_hours": 4, "backup_cap_mb": 2048}
        self.b = B.Backups(self.data, ME, self.cfg.__getitem__)
        self.addCleanup(self.b.close)

    def close(self):
        self.b.close()  # its watching connection would hold state.db open
        if not self.closed:
            self.closed = True
            self.db.close()

    def reopen(self):
        self.db = D.Database(self.data)
        self.closed = False
        return self.db

    # ---- data

    def add_file(self, rel, size=100, status=STATUS.PENDING, root="C:/photos", sha1=None):
        head, _, name = rel.rpartition("/")
        with self.db.transaction() as con:
            row = con.execute("SELECT id FROM folders WHERE path = ?", (root,)).fetchone()
            fid = row[0] if row else con.execute(
                "INSERT INTO folders (path, vol, mode, added_t, scan_t) VALUES (?, 'V1', 0, 1, 5)", (root,)).lastrowid
            con.execute("INSERT OR IGNORE INTO dirs (folder_id, path, mtime) VALUES (?, ?, 1)", (fid, head))
            did = con.execute("SELECT id FROM dirs WHERE folder_id = ? AND path = ?", (fid, head)).fetchone()[0]
            return con.execute("INSERT INTO files (dir_id, name, size, mtime, status, status_t, sha1) "
                               "VALUES (?, ?, ?, 1, ?, 1, ?)", (did, name, size, status, sha1)).lastrowid

    def file(self, fid):
        return self.db.con.execute("SELECT status, flickr_id, how, reason, sha1 FROM files WHERE id = ?",
                                   (fid,)).fetchone()

    def mark(self, key, value="1"):
        self.db.set_state(key, value)

    def has_mark(self, key):
        return self.db.get_state(key) is not None

    def backup(self, now, reason="manual", **kw):
        res = self.b.backup(now, reason, **kw)
        self.assertEqual(res.status, "backed_up", res.why)
        return res.name

    def line(self, e, t, rel, sha1=SHA, size=100, root="C:/photos", **kw):
        return exchange.LedgerLine(t=t, e=e, sha1=sha1, computer=ME, kind="photo", size=size, root=root, vol="V1",
                                   path=rel, **kw)

    def ledger(self, *lines):
        exchange.LedgerWriter(self.shared, ME).append(lines)

    def damage(self, name, content=b"this is not a database at all" * 50):
        (self.data / name).write_bytes(content)

    def start(self, now=T0 + DAY, **kw):
        self.close()
        self.b.close()
        kw.setdefault("shared", self.shared)
        return R.startup(self.data, now, **kw)

    def damaged_sets(self):
        d = self.data / "damaged"
        return sorted(p.name for p in d.iterdir()) if d.exists() else []


class CheckTest(Base):
    def test_a_first_run_has_nothing_to_recover(self):
        empty = self.root / "empty"
        empty.mkdir()
        h = R.check(empty)
        self.assertTrue(h.fresh)
        rec = R.startup(empty, T0)
        self.assertIsNone(rec.report)
        self.assertEqual(rec.pending, [])
        self.assertFalse((empty / "damaged").exists())

    def test_healthy_files_are_left_alone(self):
        self.backup(T0)
        rec = self.start()
        self.assertIsNone(rec.report)
        self.assertIsNone(rec.pause_reason())
        self.assertIsNone(rec.banner())
        self.assertEqual(self.damaged_sets(), [])
        self.assertFalse((self.data / R.RECOVERY_FILE).exists())

    def test_each_kind_of_damage_is_found(self):
        self.close()
        self.damage("state.db")
        self.damage("catalog.db", b"")
        (self.data / "settings.json").write_text("{broken")
        (self.data / "identity.json").write_text('{"v":1,"computer_id":"zz"}')
        os.unlink(self.data / "login.json")
        h = R.check(self.data)
        self.assertEqual([h.status(n) for n in ("state.db", "catalog.db", "settings.json", "identity.json")],
                         [R.DAMAGED] * 4)
        self.assertEqual(h.status("login.json"), R.MISSING)
        self.assertEqual(sorted(R._wanted(h)), ["catalog.db", "identity.json", "settings.json", "state.db"])  # no login

    def test_a_database_from_a_newer_version_is_not_damage(self):
        self.close()
        con = sqlite3.connect(self.data / "state.db")
        con.execute(f"PRAGMA user_version = {D.STATE_VERSION + 1}")
        con.close()
        h = R.check(self.data)
        self.assertEqual(h.status("state.db"), R.NEWER)
        self.assertEqual(h.blocked(), ["state.db"])
        rec = R.startup(self.data, T0)
        self.assertEqual(self.damaged_sets(), [])
        self.assertTrue((self.data / "state.db").exists())
        self.assertTrue(any("state.db" in n for n in rec.notes()))

    def test_a_json_file_from_a_newer_version_is_left_alone(self):
        F.atomic_write_json(self.data / "settings.json", {"v": 2})
        self.assertEqual(R.check(self.data).status("settings.json"), R.NEWER)
        self.assertNotIn("settings.json", R._wanted(R.check(self.data)))


class StartupTest(Base):
    def test_damaged_state_is_set_aside_and_the_backup_restored(self):
        self.add_file("a.jpg")
        self.backup(T0)
        self.add_file("b.jpg")  # after the backup: not in it
        self.close()
        self.damage("state.db")
        (self.data / "state.db-wal").write_bytes(b"stale wal")
        (self.data / "state.db-shm").write_bytes(b"stale shm")
        rec = self.start()
        r = rec.report
        self.assertEqual((r.action, r.restored_from.startswith("flickrsync-backup-aaaaaa-"), r.restored_t),
                         ("restored", True, T0))
        self.assertEqual(r.restored, ["state.db"])
        self.assertEqual(r.catalog, "ok")
        self.assertEqual(r.replay_since, T0)
        self.assertEqual(rec.pending, ["replay", "rescan"])
        self.assertEqual(rec.pause_reason(), "Recovering from a backup")
        # the damaged files are kept, with their sidecars; nothing stale is left next to the new one
        (aside,) = self.damaged_sets()
        self.assertEqual(r.set_aside, f"damaged/{aside}")
        self.assertIn("state.db", os.listdir(self.data / "damaged" / aside))
        self.assertFalse((self.data / "state.db-wal").exists())  # nothing stale next to the restored file
        self.assertFalse((self.data / "state.db-shm").exists())
        db = self.reopen()
        self.assertEqual(db.con.execute("SELECT count(*) FROM files").fetchone()[0], 1)
        self.assertEqual(db.con.execute("PRAGMA quick_check").fetchone()[0], "ok")
        self.assertIn("Recovered from the backup taken", rec.banner())
        self.assertIn(r.set_aside, rec.banner())
        # what is left to do survives a restart
        again = R.Recovery(self.data)
        self.assertEqual(again.pending, ["replay", "rescan"])

    def test_a_backup_that_fails_its_checks_is_passed_over(self):
        self.add_file("a.jpg")
        older = self.backup(T0)
        self.add_file("b.jpg")
        newer = self.backup(T0 + 5 * HOUR)
        zpath = self.data / "backups" / newer
        zpath.write_bytes(zpath.read_bytes()[:-200])  # cut short
        self.close()
        self.damage("state.db")
        rec = self.start()
        self.assertEqual(rec.report.restored_from, older)
        self.assertEqual(self.reopen().con.execute("SELECT count(*) FROM files").fetchone()[0], 1)

    def test_a_backup_from_a_newer_version_is_not_restored(self):
        self.add_file("a.jpg")
        older = self.backup(T0)
        self.db.con.execute(f"PRAGMA user_version = {D.STATE_VERSION + 1}")
        self.backup(T0 + 5 * HOUR)
        self.close()
        self.damage("state.db")
        rec = self.start()
        self.assertEqual(rec.report.restored_from, older)

    def test_with_no_backup_it_starts_again_from_what_the_ledger_knows(self):
        self.add_file("a.jpg")
        self.close()
        self.damage("state.db")
        rec = self.start()
        r = rec.report
        self.assertEqual((r.action, r.restored_from, r.replay_since), ("fresh", "", 0))
        self.assertEqual(self.damaged_sets() and len(self.damaged_sets()), 1)
        self.assertFalse((self.data / "state.db").exists())  # the Database makes a new one
        self.assertEqual(self.reopen().con.execute("SELECT count(*) FROM files").fetchone()[0], 0)
        self.assertIn("no usable backup", rec.banner())

    def test_settings_come_back_from_the_last_good_copy_not_the_backup(self):
        self.add_file("a.jpg")
        self.backup(T0)
        self.add_file("b.jpg")  # the database must not go back to the backup
        s = C.Settings(self.data, ME)
        s.set("privacy", "friends", T0 + 100)
        s.save()
        self.close()
        (self.data / "settings.json").write_text("{broken")
        rec = self.start()
        r = rec.report
        self.assertTrue(r.from_last_good)
        self.assertEqual((r.action, r.restored, rec.pending), ("files", [], []))
        self.assertEqual(C.Settings(self.data, ME).get("privacy"), "friends")
        self.assertEqual(self.reopen().con.execute("SELECT count(*) FROM files").fetchone()[0], 2)
        kept = self.data / "damaged" / self.damaged_sets()[0] / "settings.json"
        self.assertEqual(kept.read_text(), "{broken")

    def test_settings_come_back_from_the_backup_when_there_is_no_last_good_copy(self):
        self.backup(T0)
        self.close()
        os.unlink(self.data / C.LAST_GOOD_FILE)
        (self.data / "settings.json").write_text("{broken")
        rec = self.start()
        self.assertEqual((rec.report.restored, rec.report.from_last_good), (["settings.json"], False))
        self.assertEqual(C.Settings(self.data, ME).get("privacy"), "public")

    def test_missing_identity_is_restored_but_a_missing_login_is_not(self):
        self.backup(T0)
        self.close()
        os.unlink(self.data / "identity.json")
        os.unlink(self.data / "login.json")  # the user disconnected: no token comes back
        rec = self.start()
        self.assertEqual(rec.report.restored, ["identity.json"])
        self.assertFalse((self.data / "login.json").exists())
        self.assertEqual(C.load_identity(self.data, T0).computer_id, ME)

    def test_a_damaged_login_is_restored(self):
        self.backup(T0)
        self.close()
        (self.data / "login.json").write_text("{broken")
        rec = self.start()
        self.assertEqual(rec.report.restored, ["login.json"])
        self.assertEqual(C.load_login(self.data).token, "tok")

    def test_the_computer_id_is_found_from_the_backups_when_identity_is_damaged(self):
        self.backup(T0)
        self.close()
        (self.data / "identity.json").write_text("{broken")
        self.assertEqual(R._own_id(self.data), ME)
        rec = self.start()
        self.assertEqual(rec.report.restored, ["identity.json"])

    def test_a_file_nothing_has_a_copy_of_is_reported(self):
        self.close()
        (self.data / "identity.json").write_text("{broken")
        rec = self.start()
        self.assertTrue(any("identity.json" in n for n in rec.notes()))

    def test_a_missing_settings_file_with_no_copy_anywhere_is_only_the_defaults(self):
        self.close()
        os.unlink(self.data / "settings.json")
        os.unlink(self.data / C.LAST_GOOD_FILE)
        rec = self.start()
        self.assertIsNone(rec.report)
        self.assertEqual(self.damaged_sets(), [])

    def test_a_failed_move_changes_nothing(self):
        self.backup(T0)
        self.close()
        self.damage("state.db")
        (self.data / "settings.json").write_text("{broken")
        real = F._replace
        calls = []

        def flaky(src, dst):
            calls.append(src)
            if len(calls) == 2:
                raise PermissionError("in use")
            return real(src, dst)
        with mock.patch.object(R.files, "_replace", flaky):
            with self.assertRaises(R.RecoveryError):
                R.startup(self.data, T0 + DAY, shared=self.shared)
        self.assertEqual((self.data / "state.db").read_bytes()[:12], b"this is not ")
        self.assertEqual((self.data / "settings.json").read_text(), "{broken")
        self.assertFalse((self.data / R.RECOVERY_FILE).exists())

    def test_leftovers_of_recovery_are_removed(self):
        self.backup(T0)
        self.close()
        self.damage("state.db")
        self.start()
        self.assertEqual([p.name for p in self.data.iterdir() if p.name.startswith("~")], [])


class TransientErrorTest(Base):
    def test_a_disk_error_means_unreadable_not_damaged(self):
        from unittest import mock
        path = self.data / "some.db"
        path.write_bytes(b"x")
        for text in ("disk I/O error", "unable to open database file", "attempt to write a readonly database"):
            with mock.patch.object(R.sqlite3, "connect", side_effect=sqlite3.OperationalError(text)):
                status, _ = R._check_db(path, 5)
            self.assertEqual(status, R.UNREADABLE, text)

    def test_a_file_that_isnt_a_database_is_still_damaged(self):
        path = self.data / "some.db"
        path.write_bytes(b"this is not a database" * 100)
        self.assertEqual(R._check_db(path, 5)[0], R.DAMAGED)


class CatalogTest(Base):
    def snapshot(self):
        cat = K.Catalog(self.db)
        cat.upsert({"id": 7, "uploaded": 1007, "taken": "2020-01-01 10:00:00", "title": "IMG_7", "server": "s",
                    "osecret": "o", "format": "jpg", "width": 4000, "height": 3000}, T0)
        cat.set_meta("full_read_t", T0 - 100)
        cat.set_meta("watermark_t", 2000)
        snaps = SN.SharedSnapshots(self.shared, ME, self.root / "work", cat)
        self.assertIsNotNone(snaps.write(NSID, T0))
        return snaps

    def test_a_damaged_catalog_comes_from_the_shared_snapshot(self):
        self.snapshot()
        self.backup(T0 + HOUR)
        self.close()
        self.damage("catalog.db")
        rec = self.start()
        self.assertEqual(rec.report.catalog, "snapshot")
        self.assertEqual((rec.report.action, rec.pending), ("files", ["catalog"]))
        db = self.reopen()
        cat = K.Catalog(db)
        self.assertEqual(db.con.execute("SELECT count(*) FROM cat.photos").fetchone()[0], 0)  # not yet
        snaps = SN.SharedSnapshots(self.shared, ME, self.root / "work2", cat)
        rec.catch_up(db, shared=self.shared, me=ME, now=T0 + DAY, snapshots=snaps, account_nsid=NSID)
        self.assertEqual(db.con.execute("SELECT id FROM cat.photos").fetchall(), [(7,)])  # our own snapshot counts
        self.assertEqual(rec.pending, [])
        self.assertIsNotNone(db.get_state(SN.IMPORTED_KEY))
        self.assertEqual(cat.changed_t, 0)

    def test_without_a_snapshot_the_catalog_comes_from_a_backup_that_has_one(self):
        self.db.con.execute("INSERT INTO cat.meta (key, value) VALUES ('marker', 'from-backup')")
        self.backup(T0, with_catalog=True)
        self.backup(T0 + 5 * HOUR, with_catalog=False)
        self.close()
        self.damage("catalog.db")
        rec = self.start()
        self.assertEqual((rec.report.catalog, rec.pending), ("backup", []))
        db = self.reopen()
        self.assertEqual(db.con.execute("SELECT value FROM cat.meta WHERE key = 'marker'").fetchone()[0],
                         "from-backup")

    def test_with_neither_the_library_is_read_from_flickr_again(self):
        self.backup(T0, with_catalog=False)
        self.close()
        self.damage("catalog.db")
        rec = self.start()
        self.assertEqual((rec.report.catalog, rec.pending), ("rebuild", []))
        self.assertIn("read from Flickr again", rec.banner())
        self.assertEqual(K.Catalog(self.reopen()).ready, False)

    def test_a_snapshot_that_cant_be_imported_falls_back_to_flickr(self):
        self.snapshot()
        self.close()
        self.damage("catalog.db")
        rec = self.start()
        self.assertEqual(rec.report.catalog, "snapshot")
        db = self.reopen()
        rec.catch_up(db, shared=self.shared, me=ME, now=T0 + DAY, snapshots=None, account_nsid=NSID)
        self.assertEqual((rec.report.catalog, rec.pending), ("rebuild", []))


class ReplayTest(Base):
    def test_an_unplugged_drive_doesnt_hold_recovery_up(self):
        self.add_file("a.jpg", status=STATUS.QUEUED)
        self.backup(T0)
        self.close()
        self.damage("state.db")
        rec = self.start()
        db = self.reopen()
        rec.catch_up(db, shared=self.shared, me=ME, now=T0 + DAY)
        self.assertFalse(rec.finish(db, shared=self.shared, me=ME, now=T0 + DAY))  # its folder is still to scan
        self.assertTrue(R.rescan_pending(db))
        self.assertFalse(R.rescan_pending(db, online_folders=set()))  # but its drive isn't plugged in
        self.assertTrue(rec.finish(db, shared=self.shared, me=ME, now=T0 + DAY, online_folders=set()))
        self.assertEqual(rec.pending, [])

    def test_uploads_after_the_backup_are_not_done_again(self):
        a = self.add_file("2020/a.jpg", status=STATUS.QUEUED)
        b = self.add_file("2020/b.jpg", status=STATUS.CLAIMED)
        c = self.add_file("c.jpg", status=STATUS.PENDING)
        d = self.add_file("d.jpg", status=STATUS.PENDING)
        before = self.add_file("old.jpg", status=STATUS.QUEUED)
        self.ledger(
            self.line("done", T0 - 5 * DAY, "old.jpg", id=1),  # long before the backup
            self.line("start", T0 + 10, "2020/a.jpg"), self.line("done", T0 + 20, "2020/a.jpg", id=111),
            self.line("start", T0 + 30, "2020/b.jpg", sha1=sha(2)), self.line("done", T0 + 40, "2020/b.jpg", id=222,
                                                                          sha1=sha(2)),
            self.line("match", T0 + 50, "c.jpg", sha1=sha(3), id=333, how="exact"),
            self.line("start", T0 + 60, "d.jpg", sha1=sha(4)),  # no end: a crash
        )
        res = R.replay_ledger(self.db, self.shared, ME, T0, T0 + DAY)
        self.assertEqual((res.done, res.matched, res.interrupted, res.not_found, res.changed), (2, 1, 1, 0, 0))
        self.assertEqual(self.file(a)[:2], (STATUS.UPLOADED, 111))
        self.assertEqual(self.file(b)[:2], (STATUS.UPLOADED, 222))
        s = self.file(c)
        self.assertEqual((s[0], s[1], s[2], s[3]), (STATUS.SKIPPED, 333, D.HOW.code("exact"), D.REASON.ON_FLICKR))
        s = self.file(d)
        self.assertEqual((s[0], s[4]), (STATUS.UPLOADING, sha(4)))  # recover_interrupted takes it from here
        self.assertEqual(self.file(before)[0], STATUS.QUEUED)  # older than the backup: not replayed

    def test_replaying_twice_changes_nothing_more(self):
        self.add_file("a.jpg")
        self.add_file("b.jpg")
        self.ledger(self.line("done", T0 + 1, "a.jpg", id=5), self.line("start", T0 + 2, "b.jpg", sha1=sha(9)))
        first = R.replay_ledger(self.db, self.shared, ME, T0, T0)
        second = R.replay_ledger(self.db, self.shared, ME, T0, T0)
        self.assertEqual((first.done, first.interrupted), (1, 1))
        self.assertEqual((second.done, second.interrupted), (0, 0))

    def test_a_file_that_changed_size_is_left_to_be_checked_again(self):
        f = self.add_file("a.jpg", size=999)
        self.ledger(self.line("done", T0 + 1, "a.jpg", id=5, size=100))
        res = R.replay_ledger(self.db, self.shared, ME, T0, T0)
        self.assertEqual((res.done, res.changed), (0, 1))
        self.assertEqual(self.file(f)[0], STATUS.PENDING)

    def test_a_file_not_in_the_index_yet_is_counted_and_found_after_the_scan(self):
        self.ledger(self.line("done", T0 + 1, "new/x.jpg", id=5))
        self.assertEqual(R.replay_ledger(self.db, self.shared, ME, T0, T0).not_found, 1)
        f = self.add_file("new/x.jpg")  # the rescan found it
        self.assertEqual(R.replay_ledger(self.db, self.shared, ME, T0, T0).done, 1)
        self.assertEqual(self.file(f)[0], STATUS.UPLOADED)

    def test_a_failed_upload_ends_its_start_line(self):
        f = self.add_file("a.jpg", status=STATUS.QUEUED)
        self.ledger(self.line("start", T0 + 1, "a.jpg"), self.line("fail", T0 + 2, "a.jpg", err="network"))
        res = R.replay_ledger(self.db, self.shared, ME, T0, T0)
        self.assertEqual(res.interrupted, 0)
        self.assertEqual(self.file(f)[0], STATUS.QUEUED)

    def test_review_and_problem_files_are_settled_by_an_upload(self):
        r = self.add_file("r.jpg", status=STATUS.REVIEW)
        p = self.add_file("p.jpg", status=STATUS.PROBLEM)
        with self.db.transaction() as con:
            con.execute("INSERT INTO review (file_id, t, why, cands) VALUES (?, 1, 1, ?)", (r, D.pack_ids([1])))
        self.ledger(self.line("done", T0 + 1, "r.jpg", id=1), self.line("done", T0 + 2, "p.jpg", id=2))
        R.replay_ledger(self.db, self.shared, ME, T0, T0)
        self.assertEqual((self.file(r)[0], self.file(p)[0]), (STATUS.UPLOADED, STATUS.UPLOADED))
        self.assertEqual(self.db.con.execute("SELECT count(*) FROM review").fetchone()[0], 0)

    def test_skipped_and_other_computers_lines_are_not_applied(self):
        s = self.add_file("s.jpg", status=STATUS.SKIPPED)
        self.add_file("o.jpg")
        mine = self.line("done", T0 + 1, "s.jpg", id=5)
        theirs = exchange.LedgerLine(t=T0 + 1, e="done", sha1=SHA, computer="bbbbbb", kind="photo", size=100,
                                     root="C:/photos", vol="V1", path="o.jpg", id=9)
        self.ledger(mine)
        exchange.LedgerWriter(self.shared, "bbbbbb").append([theirs])
        res = R.replay_ledger(self.db, self.shared, ME, T0, T0)
        self.assertEqual(res.applied, 0)
        self.assertEqual(self.file(s)[0], STATUS.SKIPPED)

    def test_a_long_history_is_read_in_chunks(self):
        for i in range(R.REPLAY_CHUNK + 20):
            self.add_file(f"f{i}.jpg")
        self.ledger(*[self.line("done", T0 + i, f"f{i}.jpg", id=i + 1) for i in range(R.REPLAY_CHUNK + 20)])
        res = R.replay_ledger(self.db, self.shared, ME, 0, T0)
        self.assertEqual(res.done, R.REPLAY_CHUNK + 20)

    def test_only_the_months_since_the_backup_are_read(self):
        old = T0 - 90 * DAY
        self.add_file("a.jpg")
        self.ledger(self.line("done", old, "a.jpg", id=1))
        self.assertEqual(len(R.own_ledger_paths(self.shared, ME, T0)), 0)
        self.assertEqual(len(R.own_ledger_paths(self.shared, ME, 0)), 1)

    def test_catch_up_and_finish_follow_the_rescan(self):
        a = self.add_file("a.jpg", status=STATUS.QUEUED)
        self.backup(T0)
        self.add_file("x.jpg")
        self.close()
        self.damage("state.db")
        self.ledger(self.line("done", T0 + 10, "a.jpg", id=5), self.line("done", T0 + 20, "late.jpg", id=6))
        rec = self.start()
        db = self.reopen()
        self.assertEqual(rec.pending, ["replay", "rescan"])
        rec.catch_up(db, shared=self.shared, me=ME, now=T0 + DAY)
        self.assertEqual((rec.report.replayed, rec.report.rescan_requested), (1, True))
        self.assertEqual(self.file(a)[0], STATUS.UPLOADED)
        self.assertTrue(R.rescan_pending(db))  # every folder is to be scanned in full
        self.assertFalse(rec.finish(db, shared=self.shared, me=ME, now=T0 + DAY))
        rec.catch_up(db, shared=self.shared, me=ME, now=T0 + DAY)  # again: must not reset the scans
        with db.transaction() as con:
            con.execute("UPDATE folders SET scan_t = ?", (T0 + DAY,))  # the engine finished the scans...
        late = self.add_file("late.jpg")  # ...and found a file the backup had never seen
        self.assertTrue(rec.finish(db, shared=self.shared, me=ME, now=T0 + DAY + 60))
        self.assertEqual(self.file(late)[0], STATUS.UPLOADED)
        self.assertEqual((rec.pending, rec.pause_reason(), rec.report.replayed), ([], None, 2))
        self.assertIn("2 uploads replayed from the ledger", rec.banner())
        rec.dismiss()
        self.assertIsNone(rec.banner())
        self.assertFalse((self.data / R.RECOVERY_FILE).exists())

    def test_the_ledger_being_unreachable_does_not_end_recovery(self):
        self.backup(T0)
        self.close()
        self.damage("state.db")
        rec = self.start()
        db = self.reopen()
        with mock.patch.object(R, "replay_ledger", side_effect=OSError("offline")):
            rec.catch_up(db, shared=self.shared, me=ME, now=T0 + DAY)
            with db.transaction() as con:
                con.execute("UPDATE folders SET scan_t = 5")
            self.assertFalse(rec.finish(db, shared=self.shared, me=ME, now=T0 + DAY))
        self.assertIn("replay", rec.pending)


class DamagedFolderTest(Base):
    def test_old_sets_are_removed_but_the_newest_is_kept(self):
        for stamp in ("20250101-000000", "20250201-000000", "20260101-000000-2"):
            (self.data / "damaged" / stamp).mkdir(parents=True)
            (self.data / "damaged" / stamp / "state.db").write_bytes(b"x")
        (self.data / "damaged" / "notes").mkdir()  # not ours: untouched
        now = R._stamp  # noqa: F841
        t = 1_780_000_000  # mid 2026
        removed = R.prune_damaged(self.data, t)
        self.assertEqual(sorted(removed), ["20250101-000000", "20250201-000000"])
        self.assertEqual(self.damaged_sets(), ["20260101-000000-2", "notes"])

    def test_the_newest_set_is_kept_even_when_it_is_old(self):
        (self.data / "damaged" / "20200101-000000").mkdir(parents=True)
        self.assertEqual(R.prune_damaged(self.data, 1_900_000_000), [])
        self.assertEqual(self.damaged_sets(), ["20200101-000000"])

    def test_each_recovery_makes_its_own_set(self):
        self.backup(T0)
        self.close()
        self.damage("state.db")
        R.startup(self.data, T0 + DAY, shared=self.shared)
        D.Database(self.data).close()
        self.damage("state.db")
        R.startup(self.data, T0 + DAY, shared=self.shared)  # the same second
        self.assertEqual(len(self.damaged_sets()), 2)


class ManualRestoreTest(Base):
    def test_restore_the_latest_backup(self):
        self.add_file("a.jpg")
        name = self.backup(T0)
        self.add_file("b.jpg")
        s = C.Settings(self.data, ME)
        s.set("privacy", "friends", T0 + 100)
        s.save()
        self.close()
        self.b.close()
        rec = R.restore_backup(self.data, "latest", T0 + DAY, shared=self.shared)
        r = rec.report
        self.assertEqual((r.action, r.manual, r.restored_from, r.pending), ("restored", True, name,
                                                                          ["replay", "rescan"]))
        self.assertEqual(sorted(r.restored), ["catalog.db", "settings.json", "state.db"])  # login, identity stay
        self.assertEqual(self.reopen().con.execute("SELECT count(*) FROM files").fetchone()[0], 1)
        self.assertEqual(C.Settings(self.data, ME).get("privacy"), "public")
        self.assertTrue(rec.banner().startswith("Restored from the backup"))
        # the files that were there are kept, and a backup of them was made first
        (aside,) = self.damaged_sets()
        self.assertIn("state.db", os.listdir(self.data / "damaged" / aside))
        reasons = [i.reason for i in B.Backups(self.data, ME, self.cfg.__getitem__).backups()]
        self.assertIn("restore", reasons)

    def test_restore_a_named_backup(self):
        self.add_file("a.jpg")
        older = self.backup(T0)
        self.add_file("b.jpg")
        self.backup(T0 + 5 * HOUR)
        self.close()
        self.b.close()
        rec = R.restore_backup(self.data, older, T0 + DAY, shared=self.shared)
        self.assertEqual(rec.report.restored_from, older)
        self.assertEqual(self.reopen().con.execute("SELECT count(*) FROM files").fetchone()[0], 1)

    def test_an_unknown_backup_or_none_at_all_is_refused(self):
        self.close()
        with self.assertRaises(R.RecoveryError):
            R.restore_backup(self.data, "latest", T0)
        self.reopen()
        self.backup(T0)
        self.close()
        self.b.close()
        with self.assertRaises(R.RecoveryError):
            R.restore_backup(self.data, "flickrsync-backup-aaaaaa-19990101-0000.zip", T0)
        self.assertTrue((self.data / "state.db").exists())

    def test_nothing_changes_when_the_files_are_in_use(self):
        self.add_file("a.jpg")
        self.backup(T0)
        self.add_file("b.jpg")
        self.close()
        self.b.close()
        real = F._replace
        calls = []

        def flaky(src, dst):
            if "damaged" in str(dst):  # not the manifest and zip renames of the backup made first
                calls.append(1)
                if len(calls) == 3:
                    raise PermissionError("in use")
            return real(src, dst)
        with mock.patch.object(R.files, "_replace", flaky):
            with self.assertRaises(R.RecoveryError):
                R.restore_backup(self.data, "latest", T0 + DAY, shared=self.shared)
        self.assertEqual(self.reopen().con.execute("SELECT count(*) FROM files").fetchone()[0], 2)

    def test_the_cli_refuses_while_flickrsync_is_running(self):
        self.backup(T0)
        self.close()
        self.b.close()
        with C.InstanceLock(self.data) as lock:
            self.assertTrue(lock.acquire() or True)
            with self.assertRaises(R.RecoveryError):
                R.restore_cli(self.data, "latest", T0 + DAY)

    def test_the_cli_restores_when_nothing_runs(self):
        self.add_file("a.jpg")
        self.backup(T0)
        self.add_file("b.jpg")
        self.close()
        self.b.close()
        text = R.restore_cli(self.data, "latest", T0 + DAY)
        self.assertIn("Restored from the backup", text)
        self.assertEqual(self.reopen().con.execute("SELECT count(*) FROM files").fetchone()[0], 1)

    def test_listing_restorable_backups(self):
        self.backup(T0)
        self.backup(T0 + 5 * HOUR)
        self.assertEqual(len(R.list_restorable(self.data)), 2)


if __name__ == "__main__":
    unittest.main()
