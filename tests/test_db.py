"""flickrsync.db: creation, settings, codes, versions and migrations."""
import sqlite3
import tempfile
import threading
import unittest
from pathlib import Path

import support
from flickrcommon import exchange as X
from flickrsync import db as D


class TmpTest(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)  # runs after the databases opened later are closed
        self.dir = Path(self._tmp.name) / "data"

    def open(self, **kw):
        d = D.Database(self.dir, **kw)
        self.addCleanup(d.close)
        return d


class CreateTest(TmpTest):
    def test_create_then_reopen(self):
        d = self.open()
        self.assertEqual(d.opened, {"state": "created", "catalog": "created"})
        con = d.con
        for schema in ("main", "cat"):
            self.assertEqual(con.execute(f"PRAGMA {schema}.auto_vacuum").fetchone()[0], 2)  # incremental
            self.assertEqual(con.execute(f"PRAGMA {schema}.journal_mode").fetchone()[0], "wal")
            self.assertEqual(con.execute(f"PRAGMA {schema}.application_id").fetchone()[0], D.APPLICATION_ID)
            self.assertEqual(con.execute(f"PRAGMA {schema}.journal_size_limit").fetchone()[0], D.JOURNAL_LIMIT)
        self.assertEqual(con.execute("PRAGMA main.user_version").fetchone()[0], D.STATE_VERSION)
        d.close()
        self.assertEqual(self.open().opened, {"state": "ok", "catalog": "ok"})

    def test_tables_are_where_they_belong(self):
        con = self.open().con
        main = {r[0] for r in con.execute("SELECT name FROM main.sqlite_master WHERE type='table'")}
        cat = {r[0] for r in con.execute("SELECT name FROM cat.sqlite_master WHERE type='table'")}
        self.assertEqual(main, {"folders", "dirs", "files", "review", "skip_archive", "events", "state",
                                "upload_stats", "upload_days", "activity_hours", "api_apps", "totals", "peer_ledger", "decisions",
                                "head_sizes", "peer_claims", "own_claims", "api_requests", "api_request_files",
                            "match_notes"})
        self.assertEqual(cat, {"meta", "photos", "tombstones", "aliases"})

    def test_catalog_has_the_snapshot_layout(self):
        con = self.open().con
        spec = sqlite3.connect(":memory:")
        self.addCleanup(spec.close)
        spec.executescript((support.SCHEMAS / "snapshot.sql").read_text("utf-8"))
        for table in ("meta", "photos", "tombstones", "aliases"):
            self.assertEqual(list(con.execute(f"PRAGMA cat.table_info({table})")),
                             list(spec.execute(f"PRAGMA table_info({table})")), table)
        self.assertEqual(X.PHOTO_COLUMNS, tuple(r[1] for r in con.execute("PRAGMA cat.table_info(photos)")))

    def test_api_apps_table_works_with_localapi(self):
        from cedarwoodcommon import localapi
        d = self.open()
        paired = localapi.PairedApps(d.con)  # its CREATE ... IF NOT EXISTS finds the table already there
        paired.save("LocalPhotoApp", "Local", "1", "tok", 1, 5)
        self.assertEqual([a.app for a in paired.list()], ["LocalPhotoApp"])

    def test_state_values_and_transactions(self):
        d = self.open()
        self.assertEqual(d.get_state("x", 7), 7)
        d.set_state("x", 1)
        d.set_state("x", b"\x01")
        self.assertEqual(d.get_state("x"), b"\x01")
        with self.assertRaises(RuntimeError):
            with d.transaction():
                d.set_state("y", 1)
                raise RuntimeError
        self.assertIsNone(d.get_state("y"))

    def test_one_connection_per_thread(self):
        d = self.open()
        seen = []

        def work():
            seen.append(d.connect())
            d.set_state("from_thread", 1)

        t = threading.Thread(target=work)
        t.start()
        t.join()
        self.assertIsNot(seen[0], d.connect())
        self.assertEqual(d.get_state("from_thread"), 1)
        self.assertEqual(seen[0].execute("PRAGMA cat.journal_size_limit").fetchone()[0], D.JOURNAL_LIMIT)

    def test_sizes(self):
        sizes = self.open().table_sizes()
        self.assertTrue(any(k.startswith("main.") for k in sizes))
        self.assertTrue(any(k.startswith("cat.") for k in sizes))


class NotInGoogleDriveTest(TmpTest):
    def test_refused(self):
        drive = Path(self._tmp.name) / "drive"
        with self.assertRaises(D.InGoogleDrive):
            D.Database(drive / "FlickrSync" / "data", drive_location=str(drive))
        for name in ["My Drive", "GoogleDrive-someone", "Google Drive"]:
            with self.subTest(name):
                with self.assertRaises(D.InGoogleDrive):
                    D.Database(Path(self._tmp.name) / name / "data")
        self.assertFalse((drive / "FlickrSync").exists())  # nothing was created there


class VersionTest(TmpTest):
    def test_newer_database_refused(self):
        self.open().close()
        con = sqlite3.connect(self.dir / D.STATE_FILE)
        con.execute("PRAGMA user_version = 99")
        con.close()
        with self.assertRaises(D.NewerDatabase) as cm:
            D.Database(self.dir)
        self.assertEqual((cm.exception.which, cm.exception.found), (D.STATE_FILE, 99))

    def test_foreign_database_refused(self):
        self.dir.mkdir(parents=True)
        con = sqlite3.connect(self.dir / D.CATALOG_FILE)
        con.execute("CREATE TABLE something (x)")
        con.close()
        with self.assertRaises(D.DatabaseError):
            D.Database(self.dir)

    def test_forward_migration_needs_a_backup_first(self):
        self.open().close()
        calls = []

        def add_column(con, schema):
            calls.append(("migrate", schema))
            con.execute(f"ALTER TABLE {schema}.folders ADD COLUMN note TEXT")

        migrations = {"state": {D.STATE_VERSION + 1: add_column}}
        with self.assertRaises(D.DatabaseError):  # no backup hook: refused
            D.Database(self.dir, migrations=migrations, state_version=D.STATE_VERSION + 1)
        d = self.open(migrations=migrations, state_version=D.STATE_VERSION + 1,
                      before_migrate=lambda which, old, new: calls.append(("backup", which, old, new)))
        self.assertEqual(calls, [("backup", D.STATE_FILE, D.STATE_VERSION, D.STATE_VERSION + 1), ("migrate", "main")])
        self.assertEqual(d.opened["state"], "migrated")
        d.con.execute("INSERT INTO folders (path, mode, added_t, note) VALUES ('x', 0, 1, 'n')")
        d.close()
        with self.assertRaises(D.NewerDatabase):  # the older version refuses it now
            D.Database(self.dir)

    def test_failed_migration_rolls_back(self):
        self.open().close()

        def broken(con, schema):
            con.execute(f"ALTER TABLE {schema}.folders ADD COLUMN note TEXT")
            raise ValueError("boom")

        with self.assertRaises(ValueError):
            D.Database(self.dir, migrations={"state": {D.STATE_VERSION + 1: broken}},
                       state_version=D.STATE_VERSION + 1, before_migrate=lambda *a: None)
        d = self.open()  # still the old version, and unchanged
        self.assertNotIn("note", [r[1] for r in d.con.execute("PRAGMA table_info(folders)")])

    def test_missing_migration(self):
        self.open().close()
        with self.assertRaises(D.DatabaseError):
            D.Database(self.dir, state_version=D.STATE_VERSION + 1, migrations={}, before_migrate=lambda *a: None)

    def test_a_format_1_database_gains_the_peer_ledger_and_decisions(self):
        """A state.db made before step 4 is migrated forward, after a backup."""
        self.open().close()
        con = sqlite3.connect(self.dir / D.STATE_FILE)
        con.execute("DROP TABLE peer_ledger")
        con.execute("DROP TABLE decisions")
        con.execute("DROP TABLE head_sizes")
        con.execute("DROP TABLE peer_claims")
        con.execute("DROP TABLE own_claims")
        con.execute("DROP TRIGGER files_requests_delete")
        con.execute("DROP TABLE api_requests")
        con.execute("DROP TABLE api_request_files")
        con.execute("DROP TRIGGER files_match_notes_delete")
        con.execute("DROP TABLE match_notes")
        con.execute("DROP INDEX files_uploaded")
        for column in ("tags", "tags_t", "tags_news"):
            con.execute(f"ALTER TABLE folders DROP COLUMN {column}")
        con.execute("PRAGMA user_version = 1")
        con.close()
        calls = []
        d = self.open(before_migrate=lambda which, old, new: calls.append((which, old, new)))
        self.assertEqual(calls, [(D.STATE_FILE, 1, D.STATE_VERSION)])
        self.assertEqual(d.opened["state"], "migrated")
        d.con.execute("INSERT INTO peer_ledger VALUES (x'00', 1, 5, 'bbbbbb', 1)")
        d.con.execute("INSERT INTO decisions VALUES (x'00', 1, 5, 1, 'bbbbbb')")
        self.assertEqual(d.con.execute("PRAGMA main.user_version").fetchone()[0], D.STATE_VERSION)
        self.assertIn("peer_ledger_open", [r[0] for r in d.con.execute("SELECT name FROM main.sqlite_master")])
        cols = [r[1] for r in d.con.execute("PRAGMA main.table_info(folders)")]
        self.assertEqual(cols[-3:], ["tags", "tags_t", "tags_news"])  # format 6 (decision #112)
        self.assertIn("files_uploaded", [r[0] for r in d.con.execute("SELECT name FROM main.sqlite_master")])
        d.con.execute("INSERT INTO head_sizes VALUES (7, 1234, 5)")
        d.con.execute("INSERT INTO peer_claims VALUES (x'00', 'aaaaaa', 5, 6, 0)")
        d.con.execute("INSERT INTO own_claims VALUES (x'00', 5, 6)")
        d.con.execute("INSERT INTO api_requests (app, t, note, n) VALUES ('a', 5, NULL, 1)")  # format 8 (decision #180)
        d.con.execute("INSERT INTO api_request_files (request_id, i, file_id) VALUES (1, 0, NULL)")
        d.con.execute("INSERT INTO match_notes VALUES (1, 5, 0, 7, 100, 80, 5, 1234, 2, 1, 2)")  # format 9 (decision #227)

    def test_nested_transactions_join_the_outer_one(self):
        d = self.open()
        with self.assertRaises(RuntimeError):
            with d.transaction() as con:
                con.execute("INSERT INTO state VALUES ('a', '1')")
                with d.transaction():
                    con.execute("INSERT INTO state VALUES ('b', '2')")
                raise RuntimeError("after the inner one finished")
        self.assertEqual(d.con.execute("SELECT count(*) FROM state WHERE key IN ('a', 'b')").fetchone()[0], 0)
        with d.transaction():
            with d.transaction() as con:
                con.execute("INSERT INTO state VALUES ('a', '1')")
            with d.transaction() as con:
                con.execute("INSERT INTO state VALUES ('b', '2')")
        self.assertEqual(d.con.execute("SELECT count(*) FROM state WHERE key IN ('a', 'b')").fetchone()[0], 2)
        d.con.execute("BEGIN IMMEDIATE")  # the depth was reset: a plain transaction still works
        d.con.execute("ROLLBACK")


class CodesTest(unittest.TestCase):
    def test_codes(self):
        self.assertEqual(D.STATUS.SKIPPED, 7)
        self.assertEqual(D.STATUS.label(D.STATUS.REVIEW), "In Review")
        self.assertEqual(D.REASON.label(None), "")
        self.assertLessEqual(max(c for _, c in D.STATUS if c <= D.WORKING_MAX), D.WORKING_MAX)
        for name in X.MATCH_HOW:
            D.HOW.code(name)  # every ledger "how" has a code
        self.assertEqual(D.KIND.code("video"), X.media_code("video"))
        with self.assertRaises(ValueError):
            D.Codes(a=(1, "x"), b=(1, "y"))

    def test_pack_ids(self):
        ids = (40112233445, 1, (1 << 63) - 1)
        self.assertEqual(D.unpack_ids(D.pack_ids(ids)), ids)
        self.assertEqual(len(D.pack_ids(ids)), 24)


if __name__ == "__main__":
    unittest.main()
