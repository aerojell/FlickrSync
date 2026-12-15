"""Size budget and query plans at today's scale (PLAN.md -> *Database design and
footprint* -> *Checking it*): state.db under 45 MB, catalog.db under 35 MB,
and the queries the app depends on use their indexes."""
import os
import re
import tempfile
import time
import unittest
from pathlib import Path

import support  # noqa: F401
import dbfill
from flickrsync import db as D

STATE_BUDGET = 45 << 20
CATALOG_BUDGET = 35 << 20
W, SK = D.WORKING_MAX, D.STATUS.SKIPPED

#: (query, index it must use). None means "any index, but no full table scan".
QUERIES = [
    ("SELECT id FROM cat.photos WHERE taken = 1", "photos_taken"),
    ("SELECT id FROM cat.photos WHERE taken BETWEEN 1 AND 100000", "photos_taken"),
    ("SELECT id FROM cat.photos WHERE title = 'IMG_0001' COLLATE NOCASE", "photos_title"),
    ("SELECT id FROM cat.photos WHERE sha1 = x'00'", "photos_sha1"),
    ("SELECT id FROM cat.tombstones WHERE taken = 1", "tombstones_taken"),
    ("SELECT id FROM cat.tombstones WHERE title = 'x' COLLATE NOCASE", "tombstones_title"),
    ("SELECT id FROM cat.tombstones WHERE sha1 = x'00'", "tombstones_sha1"),
    ("SELECT id FROM cat.aliases WHERE taken = 1", "aliases_taken"),
    ("SELECT id FROM cat.aliases WHERE title = 'x' COLLATE NOCASE", "aliases_title"),
    ("SELECT taken, title FROM cat.aliases WHERE id = 1", "aliases_id"),
    ("SELECT * FROM cat.photos WHERE id = 1", None),
    ("SELECT id, mtime FROM dirs WHERE folder_id = 1 AND path = ''", None),
    ("SELECT id, path, mtime FROM dirs WHERE folder_id = 1", None),
    ("SELECT id, size, mtime FROM files WHERE dir_id = 1", None),
    ("SELECT id FROM files WHERE dir_id = 1 AND name = 'IMG_0001.JPG'", None),
    (f"SELECT id FROM files WHERE status <= {W} AND status = 1 ORDER BY taken LIMIT 100", "files_work"),
    (f"SELECT id FROM files WHERE status <= {W} AND status = 4", "files_work"),
    ("SELECT id FROM files WHERE sha1 = x'00'", "files_sha1"),
    (f"SELECT id FROM files WHERE status = {D.STATUS.UPLOADED} AND taken = 1 AND id != 2", "files_uploaded"),
    (f"SELECT id FROM files WHERE status = {SK} AND reason = 1 ORDER BY status_t DESC LIMIT 50", "files_skipped"),
    (f"SELECT reason, count(*) FROM files WHERE status = {SK} GROUP BY reason", "files_skipped"),
    ("SELECT id FROM skip_archive WHERE reason = 1 ORDER BY t DESC LIMIT 50", "skip_archive_reason"),
    ("SELECT f.name, d.path FROM files f JOIN dirs d ON d.id = f.dir_id WHERE f.id = 1", None),
    ("SELECT * FROM review WHERE file_id = 1", None),
    ("SELECT e, flickr_id, computer FROM peer_ledger WHERE sha1 = x'00'", None),
    ("DELETE FROM peer_ledger WHERE e < 2 AND e = 0 AND t < 1", "peer_ledger_open"),
]

_TABLE_SCAN = re.compile(r"\bSCAN (\w+\.)?\w+( AS \w+)?$")


def plan(con, sql):
    return [row[3] for row in con.execute("EXPLAIN QUERY PLAN " + sql)]


@unittest.skipIf(os.environ.get("FLICKRSYNC_SKIP_BUDGET"), "budget test turned off")
class BudgetTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls._tmp = tempfile.TemporaryDirectory()
        cls.db = D.Database(Path(cls._tmp.name) / "data")
        start = time.perf_counter()
        try:
            dbfill.fill(cls.db)
            con = cls.db.con
            for schema in ("main", "cat"):
                con.execute(f"VACUUM {schema}")
                con.execute(f"PRAGMA {schema}.wal_checkpoint(TRUNCATE)")
        except BaseException:
            cls.tearDownClass()
            raise
        cls.fill_seconds = time.perf_counter() - start

    @classmethod
    def tearDownClass(cls):
        cls.db.close()
        cls._tmp.cleanup()

    def test_row_counts(self):
        con = self.db.con
        for table, key in [("cat.photos", "catalog"), ("files", "files"), ("dirs", "dirs"),
                           ("skip_archive", "skip_archive"), ("peer_ledger", "peer_ledger"), ("head_sizes", "head_sizes"), ("match_notes", "match_notes"),
                           ("peer_claims", "peer_claims")]:
            self.assertEqual(con.execute(f"SELECT count(*) FROM {table}").fetchone()[0], dbfill.SCALE[key], table)
        skipped = con.execute(f"SELECT count(*) FROM files WHERE status = {SK}").fetchone()[0] + dbfill.SCALE["skip_archive"]
        self.assertGreater(skipped, 180_000)  # about 190k skip entries in all

    def test_running_totals_match_a_recount(self):
        self.assertTrue(D.rebuild_totals(self.db))
        totals = D.folder_totals(self.db)
        self.assertEqual(sum(n for n, _ in totals.values()), dbfill.SCALE["files"])

    def test_size_budget(self):
        state = os.path.getsize(self.db.state_path)
        catalog = os.path.getsize(self.db.catalog_path)
        report = f"state.db {state / 2**20:.1f} MB, catalog.db {catalog / 2**20:.1f} MB"
        self.assertLess(state, STATE_BUDGET, report)
        self.assertLess(catalog, CATALOG_BUDGET, report)
        print(f"\n  size budget: {report} (filled in {self.fill_seconds:.1f} s)", end=" ")

    def test_scan_detector_works(self):
        con = self.db.con
        for sql in ["SELECT * FROM files WHERE size = 1", "SELECT * FROM cat.photos WHERE width = 1",
                    "SELECT * FROM files f WHERE f.mtime = 1"]:
            self.assertTrue(any(_TABLE_SCAN.search(s) for s in plan(con, sql)), plan(con, sql))
        self.assertTrue(any("TEMP B-TREE" in s for s in plan(con, "SELECT id FROM files ORDER BY size")))

    def test_queries_use_indexes(self):
        con = self.db.con
        for sql, index in QUERIES:
            with self.subTest(sql):
                steps = plan(con, sql)
                for step in steps:
                    self.assertIsNone(_TABLE_SCAN.search(step), f"full table scan: {steps}")
                    self.assertNotIn("USE TEMP B-TREE FOR ORDER BY", step, steps)
                if index:
                    self.assertTrue(any(index in s for s in steps), f"{index} not used: {steps}")


if __name__ == "__main__":
    unittest.main()
