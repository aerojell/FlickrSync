"""flickrsync.db: running totals kept by triggers, and idle/nightly housekeeping."""
import os
import random
import tempfile
import unittest
from pathlib import Path

import support  # noqa: F401
from flickrsync import db as D

S, R = D.STATUS, D.REASON
NOW = 1_763_740_800


class TmpDb(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.db = D.Database(Path(tmp.name) / "data")
        self.addCleanup(self.db.close)
        self.con = self.db.con
        for f in (1, 2):
            self.con.execute("INSERT INTO folders (id, path, mode, added_t) VALUES (?, ?, 0, 1)", (f, f"F{f}"))
            self.con.execute("INSERT INTO dirs (id, folder_id, path) VALUES (?, ?, '')", (f * 10, f))
            self.con.execute("INSERT INTO dirs (id, folder_id, path) VALUES (?, ?, 'sub')", (f * 10 + 1, f))

    def add(self, fid, dir_id=10, size=100, status=S.PENDING, reason=None, name=None):
        self.con.execute("INSERT INTO files (id, dir_id, name, size, mtime, status, status_t, reason) "
                         "VALUES (?,?,?,?,1,?,1,?)", (fid, dir_id, name or f"f{fid}.jpg", size, status, reason))

    def totals(self, folder=None):
        return D.folder_totals(self.db, folder)


class TotalsTest(TmpDb):
    def test_insert_update_delete_and_moves(self):
        self.add(1)
        self.add(2, size=50)
        self.add(3, dir_id=20, status=S.SKIPPED, reason=R.ON_FLICKR, size=7)
        self.assertEqual(self.totals(1), {(S.PENDING, 0): (2, 150)})
        self.assertEqual(self.totals(2), {(S.SKIPPED, R.ON_FLICKR): (1, 7)})

        self.con.execute("UPDATE files SET status = ?, reason = ? WHERE id = 1", (S.SKIPPED, R.TOO_LARGE))
        self.con.execute("UPDATE files SET size = 60 WHERE id = 2")
        self.con.execute("UPDATE files SET mtime = 99, taken = 5 WHERE id = 2")  # not counted: no change to totals
        self.assertEqual(self.totals(1), {(S.PENDING, 0): (1, 60), (S.SKIPPED, R.TOO_LARGE): (1, 100)})

        self.con.execute("UPDATE files SET dir_id = 21 WHERE id = 2")  # moved to the other folder
        self.con.execute("DELETE FROM files WHERE id = 3")
        self.assertEqual(self.totals(1), {(S.SKIPPED, R.TOO_LARGE): (1, 100)})
        self.assertEqual(self.totals(2), {(S.PENDING, 0): (1, 60)})
        self.assertEqual(self.totals(), {(S.SKIPPED, R.TOO_LARGE): (1, 100), (S.PENDING, 0): (1, 60)})
        self.assertTrue(D.rebuild_totals(self.db))

    def test_rolled_back_changes_leave_totals_alone(self):
        self.add(1)
        with self.assertRaises(RuntimeError):
            with self.db.transaction():
                self.add(2)
                self.con.execute("UPDATE files SET status = ? WHERE id = 1", (S.UPLOADED,))
                raise RuntimeError
        self.assertEqual(self.totals(), {(S.PENDING, 0): (1, 100)})

    def test_rebuild_finds_and_fixes_drift(self):
        self.add(1)
        self.add(2)
        self.con.execute("UPDATE totals SET n = 5")  # pretend something went wrong
        self.con.execute("INSERT INTO totals VALUES (9, 1, 0, 0, 0)")  # a row that reached zero
        self.assertFalse(D.rebuild_totals(self.db))
        self.assertEqual(self.totals(), {(S.PENDING, 0): (2, 200)})
        self.assertEqual(self.con.execute("SELECT count(*) FROM totals").fetchone()[0], 1)
        self.assertTrue(D.rebuild_totals(self.db))

    def test_random_changes_always_match_a_recount(self):
        r = random.Random(5)
        ids = []
        for step in range(3000):
            op = r.random()
            if op < 0.4 or not ids:
                fid = step + 1
                self.add(fid, dir_id=r.choice((10, 11, 20, 21)), size=r.randint(0, 1000), status=r.randrange(8))
                ids.append(fid)
            elif op < 0.8:
                st = r.randrange(8)
                self.con.execute("UPDATE files SET status = ?, reason = ?, size = ?, dir_id = ? WHERE id = ?",
                                 (st, r.randint(1, 10) if st == S.SKIPPED else None, r.randint(0, 1000),
                                  r.choice((10, 11, 20, 21)), r.choice(ids)))
            else:
                self.con.execute("DELETE FROM files WHERE id = ?", (ids.pop(r.randrange(len(ids))),))
        self.assertTrue(D.rebuild_totals(self.db))


class HousekeepingTest(TmpDb):
    def test_stats_roll_up_keeps_the_sums(self):
        rows = [(NOW - d * 86400 - 10, d % 2, 1000 + d, d % 4, 1, 1, 100 + d, 1, 0) for d in range(30)]
        self.con.executemany("INSERT INTO upload_stats VALUES (?,?,?,?,?,?,?,?,?)", rows)
        before = self.con.execute("SELECT count(*), sum(size), sum(upload_ms) FROM upload_stats WHERE t < ?",
                                  (NOW - 14 * 86400,)).fetchone()
        self.assertEqual(D.roll_up_stats(self.db, NOW, utc_offset=-5 * 3600), before[0])
        after = self.con.execute("SELECT sum(files), sum(bytes), sum(upload_ms), "
                                 "sum(uploaded + matched + skipped + errors) FROM upload_days").fetchone()
        self.assertEqual(after, (before[0], before[1], before[2], before[0]))
        self.assertEqual(self.con.execute("SELECT min(t) >= ? FROM upload_stats", (NOW - 14 * 86400,)).fetchone()[0], 1)
        # A second run on the same day adds nothing; an old daily row is dropped.
        self.assertEqual(D.roll_up_stats(self.db, NOW), 0)
        self.con.execute("INSERT INTO upload_days VALUES (?, 0, 1, 1, 1, 0, 0, 0, 1)", (NOW // 86400 - 400,))
        D.roll_up_stats(self.db, NOW)
        self.assertEqual(self.con.execute("SELECT count(*) FROM upload_days WHERE day < ?",
                                          (NOW // 86400 - 365,)).fetchone()[0], 0)

    def test_roll_up_merges_into_an_existing_day(self):
        old = NOW - 20 * 86400
        self.con.execute("INSERT INTO upload_stats VALUES (?, 0, 10, 0, 0, 0, 5, 0, 0)", (old,))
        D.roll_up_stats(self.db, NOW)
        self.con.execute("INSERT INTO upload_stats VALUES (?, 0, 20, 1, 0, 0, 7, 0, 0)", (old + 60,))
        D.roll_up_stats(self.db, NOW)
        self.assertEqual(self.con.execute("SELECT files, bytes, uploaded, matched, upload_ms FROM upload_days").fetchall(),
                         [(2, 30, 1, 1, 12)])

    def test_prune(self):
        hour = NOW // 3600
        self.con.executemany("INSERT INTO activity_hours (hour) VALUES (?)", [(hour - h,) for h in range(0, 24 * 100, 6)])
        self.con.executemany("INSERT INTO events (t, level, code) VALUES (?, 0, 1)", [(i,) for i in range(2500)])
        self.assertEqual(D.prune(self.db, NOW), {"activity_hours": 39, "events": 500})  # exactly 90 days old is kept
        self.assertEqual(self.con.execute("SELECT count(*), min(t) FROM events").fetchone(), (2000, 500))
        self.assertEqual(D.prune(self.db, NOW), {"activity_hours": 0, "events": 0})

    def test_free_space_compaction_and_wal(self):
        blob = b"x" * 4000
        self.con.executemany("INSERT INTO events (t, level, code, detail) VALUES (1, 0, 1, ?)",
                             [(blob.decode(),)] * 3000)
        D.checkpoint(self.db)
        self.con.execute("DELETE FROM events")
        D.checkpoint(self.db)
        self.assertGreater(D.free_fraction(self.db), D.COMPACT_FREE_FRACTION)
        self.assertEqual(D.compact_if_needed(self.db, idle=True, on_power=False), [])  # on battery: wait
        self.assertEqual(D.compact_if_needed(self.db, idle=False, on_power=True), [])  # busy: wait
        size = os.path.getsize(self.db.state_path)
        D.return_free_pages(self.db, 10)
        D.checkpoint(self.db)
        self.assertLess(os.path.getsize(self.db.state_path), size)  # some pages given back
        report = D.idle_housekeeping(self.db, on_power=True)
        self.assertEqual(self.con.execute("PRAGMA freelist_count").fetchone()[0], 0)
        self.assertLess(os.path.getsize(self.db.state_path), 200 * 1024)
        self.assertEqual(os.path.getsize(str(self.db.state_path) + "-wal"), 0)  # log truncated
        self.assertIsInstance(report["compacted"], list)

    def test_nightly(self):
        self.add(1)
        self.con.execute("UPDATE totals SET n = 7")
        report = D.nightly_housekeeping(self.db, NOW)
        self.assertEqual((report["totals_were_right"], report["stats_rolled_up"]), (False, 0))
        self.assertTrue(D.nightly_housekeeping(self.db, NOW)["totals_were_right"])


if __name__ == "__main__":
    unittest.main()
