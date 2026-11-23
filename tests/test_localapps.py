"""flickrsync.otherapps.LocalApps: moved, deleted-local, fingerprints and drive turns."""
import json
import os
import sqlite3
import tempfile
import unittest
from pathlib import Path

import support
from cedarwoodcommon import apps, volumes
from flickrsync import db as D
from flickrsync import otherapps as O
from flickrsync import scanner as S

ST, RE = D.STATUS, D.REASON
NOW = 1_800_000_000
MTIME = 1_700_000_000
VOL = "5A1B-3C2D"


class Base(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.tmp = Path(self._tmp.name).resolve()
        self.drive = self.tmp / "drive"  # the volume's root
        self.lib = self.drive / "Library"
        self.lib.mkdir(parents=True)
        self.db = D.Database(self.tmp / "data")
        self.addCleanup(self.db.close)
        self.con = self.db.con
        self.local = self.tmp / "CedarwoodApps-local"
        self.vols = lambda path: volumes.VolumeInfo(VOL, "Archive", "NTFS", True, str(self.drive))
        self.apps = O.LocalApps(self.db, self.local, self.vols)
        self.addCleanup(self.apps.close)
        self.folder = S.add_folder(self.db, str(self.lib), D.MODE.WATCHED, NOW)

    def make(self, rel, data=b"x" * 10, mtime=MTIME):
        p = self.drive.joinpath(*rel.split("/"))
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_bytes(data)
        os.utime(p, (mtime, mtime))
        return p

    def scan(self):
        S.scan_folder(self.db, self.folder, full=True, now=NOW + 10_000)

    def app(self, name="LocalPhotoApp", **extra):
        folder = self.local / name
        folder.mkdir(parents=True, exist_ok=True)
        obj = {"v": 1, "app": name, "version": "0.3.0", "updated_t": NOW, "scope": "local"}
        obj.update(extra)
        (folder / "app.json").write_text(json.dumps(obj))
        return folder

    def lines(self, folder, name, *recs, raw=()):
        with open(folder / name, "ab") as f:
            for r in recs:
                f.write(json.dumps(r).encode() + b"\n")
            for r in raw:
                f.write(r)

    def row(self, name):
        return self.con.execute(
            "SELECT f.id, d.path, f.status, f.reason, f.flickr_id, f.size, f.mtime FROM files f "
            "JOIN dirs d ON d.id = f.dir_id WHERE f.name = ?", (name,)).fetchall()

    def settle(self, name, status=ST.SKIPPED, reason=RE.ON_FLICKR, flickr_id=77):
        self.con.execute("UPDATE files SET status = ?, reason = ?, flickr_id = ? WHERE name = ?",
                         (status, reason, flickr_id, name))

    def move_line(self, src, dst, size=10, mtime=MTIME, **kw):
        d = {"v": 1, "t": NOW, "vol": VOL, "from": src, "to": dst, "size": size, "mtime": mtime}
        d.update(kw)
        return d

    def count(self, table="files"):
        return self.con.execute(f"SELECT count(*) FROM {table}").fetchone()[0]


class MovedTest(Base):
    def test_a_moved_file_keeps_its_record_without_being_looked_at_again(self):
        self.make("Library/2023/a.jpg")
        self.scan()
        self.settle("a.jpg")
        (fid, sub, *_), = self.row("a.jpg")
        self.assertEqual(sub, "2023")
        new = self.make("Library/2024/Hawaii/a.jpg")
        (self.drive / "Library" / "2023" / "a.jpg").unlink()
        f = self.app()
        self.lines(f, "moved.jsonl", self.move_line("Library/2023/a.jpg", "Library/2024/Hawaii/a.jpg"))
        (report,) = self.apps.poll(NOW)
        self.assertEqual((report.name, report.moved, report.problem), ("LocalPhotoApp", 1, None))
        (nid, nsub, status, reason, flickr_id, *_), = self.row("a.jpg")
        self.assertEqual((nid, nsub, status, reason, flickr_id), (fid, "2024/Hawaii", ST.SKIPPED, RE.ON_FLICKR, 77))
        self.assertTrue(new.exists())
        self.assertEqual(self.count(), 1)

    def test_the_scanner_may_have_seen_the_new_path_first(self):
        self.make("Library/2023/a.jpg")
        self.scan()
        self.settle("a.jpg")
        self.make("Library/2024/a.jpg")  # the new copy
        (self.drive / "Library" / "2023" / "a.jpg").unlink()
        self.scan()  # now the index has the old row gone? the full scan retired it and made a new pending one
        self.assertEqual([r[2] for r in self.row("a.jpg")], [ST.PENDING])
        # the scan retired the old record, so there's nothing to carry: the move is simply not applied
        f = self.app()
        self.lines(f, "moved.jsonl", self.move_line("Library/2023/a.jpg", "Library/2024/a.jpg"))
        (report,) = self.apps.poll(NOW)
        self.assertEqual(report.moved, 0)
        self.assertEqual([r[2] for r in self.row("a.jpg")], [ST.PENDING])

    def test_a_pending_row_at_the_new_path_is_replaced_by_the_moved_record(self):
        self.make("Library/2023/a.jpg")
        self.scan()
        self.settle("a.jpg")
        self.make("Library/2024/a.jpg")  # both paths exist when the scanner runs
        self.scan()
        self.assertEqual(self.count(), 2)
        f = self.app()
        self.lines(f, "moved.jsonl", self.move_line("Library/2023/a.jpg", "Library/2024/a.jpg"))
        self.apps.poll(NOW)
        rows = self.row("a.jpg")
        self.assertEqual([(r[1], r[2]) for r in rows], [("2024", ST.SKIPPED)])

    def test_a_changed_file_is_not_carried_over(self):
        self.make("Library/2023/a.jpg")
        self.scan()
        self.settle("a.jpg")
        self.make("Library/2024/a.jpg", b"y" * 99)  # the file at the new path isn't the one that was moved
        f = self.app()
        self.lines(f, "moved.jsonl", self.move_line("Library/2023/a.jpg", "Library/2024/a.jpg"))
        (report,) = self.apps.poll(NOW)
        self.assertEqual(report.moved, 0)
        self.assertEqual([r[1] for r in self.row("a.jpg")], ["2023"])

    def test_a_line_that_disagrees_with_our_record_is_ignored(self):
        self.make("Library/2023/a.jpg")
        self.scan()
        self.make("Library/2024/a.jpg", mtime=MTIME + 5)
        f = self.app()
        self.lines(f, "moved.jsonl", self.move_line("Library/2023/a.jpg", "Library/2024/a.jpg", mtime=MTIME + 5))
        self.assertEqual(self.apps.poll(NOW)[0].moved, 0)  # our row has the old mtime

    def test_moves_outside_or_from_outside_our_folders_do_nothing(self):
        self.make("Library/2023/a.jpg")
        self.scan()
        self.make("Elsewhere/a.jpg")
        f = self.app()
        self.lines(f, "moved.jsonl", self.move_line("Library/2023/a.jpg", "Elsewhere/a.jpg"),
                   self.move_line("Elsewhere/b.jpg", "Library/b.jpg"))
        self.assertEqual(self.apps.poll(NOW)[0].moved, 0)
        self.assertEqual([r[1] for r in self.row("a.jpg")], ["2023"])

    def test_totals_follow_a_moved_file_between_folders(self):
        other = self.drive / "Other"
        other.mkdir()
        folder2 = S.add_folder(self.db, str(other), D.MODE.WATCHED, NOW)
        self.make("Library/a.jpg")
        self.scan()
        self.settle("a.jpg")
        self.make("Other/a.jpg")
        f = self.app()
        self.lines(f, "moved.jsonl", self.move_line("Library/a.jpg", "Other/a.jpg"))
        self.apps.poll(NOW)
        self.assertEqual(sum(n for n, _ in D.folder_totals(self.db, folder2).values()), 1)
        self.assertEqual(sum(n for n, _ in D.folder_totals(self.db, self.folder).values()), 0)

    def test_moves_into_a_completed_upload_once_folder_are_noted_until_rescanned(self):
        other = self.drive / "Once"
        other.mkdir()
        folder2 = S.add_folder(self.db, str(other), D.MODE.ONCE, NOW)
        self.con.execute("UPDATE folders SET completed_t = ? WHERE id = ?", (NOW, folder2))
        self.make("Library/a.jpg")
        self.scan()
        self.make("Once/a.jpg")
        f = self.app()
        self.lines(f, "moved.jsonl", self.move_line("Library/a.jpg", "Once/a.jpg"))
        self.apps.poll(NOW)
        self.assertEqual(self.apps.added_since_completion(), {folder2: 1})
        self.apps.clear_added(folder2)
        self.assertEqual(self.apps.added_since_completion(), {})

    def test_lines_are_applied_once(self):
        self.make("Library/2023/a.jpg")
        self.scan()
        self.make("Library/2024/a.jpg")
        f = self.app()
        self.lines(f, "moved.jsonl", self.move_line("Library/2023/a.jpg", "Library/2024/a.jpg"))
        self.apps.poll(NOW)
        self.assertFalse(self.apps.due(NOW + 10))
        self.assertEqual(self.apps.poll(NOW + O.LOCAL_POLL_INTERVAL)[0].moved, 1)  # not counted twice

    def test_paths_with_dots_or_backslashes_are_refused(self):
        self.make("Library/2023/a.jpg")
        self.scan()
        f = self.app()
        self.lines(f, "moved.jsonl", self.move_line("Library/2023/a.jpg", "Library/../x/a.jpg"),
                   self.move_line("Library\\2023\\a.jpg", "Library/a.jpg"))
        report = self.apps.poll(NOW)[0]
        self.assertEqual((report.moved, report.bad_lines), (0, 2))


class DeletedLocalTest(Base):
    def test_a_deleted_file_leaves_the_queue_quietly(self):
        self.make("Library/a.jpg")
        self.make("Library/b.jpg")
        self.scan()
        self.settle("a.jpg")  # skipped: its log entry goes to the archive
        (self.drive / "Library" / "a.jpg").unlink()
        (self.drive / "Library" / "b.jpg").unlink()
        f = self.app()
        self.lines(f, "deleted-local.jsonl", {"v": 1, "t": NOW, "vol": VOL, "path": "Library/a.jpg", "reason": "duplicate"},
                   {"v": 1, "t": NOW, "vol": VOL, "path": "Library/b.jpg"})
        (report,) = self.apps.poll(NOW)
        self.assertEqual(report.removed, 2)
        self.assertEqual(self.count(), 0)
        self.assertEqual(self.count("skip_archive"), 1)
        events = self.con.execute("SELECT level, code, detail FROM events ORDER BY id").fetchall()
        self.assertEqual([(e[0], e[1]) for e in events], [(D.LEVEL.INFO, D.EVENT.REMOVED_BY_APP)] * 2)
        self.assertIn("LocalPhotoApp: Library/a.jpg", events[0][2])

    def test_a_file_that_is_still_there_stays(self):
        self.make("Library/a.jpg")
        self.scan()
        f = self.app()
        self.lines(f, "deleted-local.jsonl", {"v": 1, "t": NOW, "vol": VOL, "path": "Library/a.jpg"})
        self.assertEqual(self.apps.poll(NOW)[0].removed, 0)
        self.assertEqual(self.count(), 1)

    def test_a_file_we_never_indexed_is_ignored(self):
        f = self.app()
        self.lines(f, "deleted-local.jsonl", {"v": 1, "t": NOW, "vol": VOL, "path": "Library/never.jpg"},
                   {"v": 1, "t": NOW, "vol": "OTHER-VOL", "path": "Library/a.jpg"})
        self.assertEqual(self.apps.poll(NOW)[0].removed, 0)

    def test_nothing_of_the_other_apps_is_changed(self):
        self.make("Library/a.jpg")
        self.scan()
        (self.drive / "Library" / "a.jpg").unlink()
        f = self.app()
        self.lines(f, "deleted-local.jsonl", {"v": 1, "t": NOW, "vol": VOL, "path": "Library/a.jpg"})
        before = {p: p.read_bytes() for p in f.iterdir()}
        self.apps.poll(NOW)
        self.assertEqual({p: p.read_bytes() for p in f.iterdir()}, before)


class FingerprintTest(Base):
    def make_db(self, folder, rows, version=1):
        con = sqlite3.connect(folder / "fingerprints.db")
        con.executescript((support.SCHEMAS / "fingerprints.sql").read_text("utf-8")
                          .replace("user_version = 1", f"user_version = {version}"))
        con.executemany("INSERT INTO files VALUES (?,?,?,?,?,?)", rows)
        con.commit()
        con.close()

    def test_a_fingerprint_is_used_only_for_the_exact_same_file(self):
        f = self.app()
        self.make_db(f, [(VOL, "Library/a.jpg", 10, MTIME, b"\x11" * 20, 1)])
        self.apps.poll(NOW)
        self.assertEqual(self.apps.fingerprint(VOL, "Library/a.jpg", 10, MTIME), b"\x11" * 20)
        self.assertIsNone(self.apps.fingerprint(VOL, "Library/a.jpg", 11, MTIME))
        self.assertIsNone(self.apps.fingerprint(VOL, "Library/a.jpg", 10, MTIME + 1))
        self.assertIsNone(self.apps.fingerprint(VOL, "Library/other.jpg", 10, MTIME))

    def test_no_database_or_a_newer_one_just_means_not_known(self):
        self.app("NoDb")
        f = self.app("Newer")
        self.make_db(f, [(VOL, "Library/a.jpg", 10, MTIME, b"\x11" * 20, 1)], version=2)
        self.apps.poll(NOW)
        self.assertIsNone(self.apps.fingerprint(VOL, "Library/a.jpg", 10, MTIME))

    def test_an_app_that_goes_away_is_forgotten_and_its_file_released(self):
        f = self.app()
        self.make_db(f, [(VOL, "Library/a.jpg", 10, MTIME, b"\x11" * 20, 1)])
        self.apps.poll(NOW)
        self.apps.fingerprint(VOL, "Library/a.jpg", 10, MTIME)
        if os.name == "nt":  # an open file can't be deleted on Windows: that's why it is released
            with self.assertRaises(PermissionError):
                os.unlink(f / "fingerprints.db")
        self.apps.release()  # the engine does this when hashing pauses: the other app can then delete or replace it
        for p in list(f.iterdir()):
            p.unlink()
        f.rmdir()
        self.apps.poll(NOW, force=True)
        self.assertIsNone(self.apps.fingerprint(VOL, "Library/a.jpg", 10, MTIME))
        self.assertEqual(self.apps._fp, {})


class AppsAndTurnsTest(Base):
    def test_an_app_without_app_json_is_reported_and_not_read(self):
        self.make("Library/a.jpg")
        self.scan()
        (self.drive / "Library" / "a.jpg").unlink()
        folder = self.local / "Mystery"
        folder.mkdir(parents=True)
        self.lines(folder, "deleted-local.jsonl", {"v": 1, "t": NOW, "vol": VOL, "path": "Library/a.jpg"})
        (report,) = self.apps.poll(NOW)
        self.assertEqual((report.name, report.problem), ("Mystery", "no usable app.json"))
        self.assertEqual(self.count(), 1)

    def test_an_unplugged_drive_changes_nothing(self):
        self.make("Library/a.jpg")
        self.scan()
        unplugged = O.LocalApps(self.db, self.local, lambda path: None)
        f = self.app()
        self.lines(f, "deleted-local.jsonl", {"v": 1, "t": NOW, "vol": VOL, "path": "Library/a.jpg"})
        (self.drive / "Library" / "a.jpg").unlink()
        self.assertEqual(unplugged.poll(NOW)[0].removed, 0)
        self.assertEqual(self.count(), 1)

    def test_drive_turns_wait_for_a_busy_app_then_go_ahead(self):
        f = self.app()
        apps.StatusPublisher(f, "LocalPhotoApp").publish(NOW, busy_vols=[VOL])
        self.assertEqual(self.apps.turns.may_start(VOL, NOW), (False, ["LocalPhotoApp"]))
        self.assertEqual(self.apps.turns.may_start("OTHER", NOW), (True, []))
        later = NOW + apps.DRIVE_TURN_MAX_WAIT
        (f / "status.json").write_text(json.dumps({"v": 1, "app": "LocalPhotoApp", "updated_t": later,
                                                   "busy_vols": [VOL], "heavy": False}))
        self.assertEqual(self.apps.turns.may_start(VOL, later), (True, ["LocalPhotoApp"]))


if __name__ == "__main__":
    unittest.main()
