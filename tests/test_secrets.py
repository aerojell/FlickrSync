"""Photo secrets (decision #108): the catalog's new column, its migration, snapshots from before it, and the re-read."""
import sqlite3
import tempfile
import unittest
from pathlib import Path

import support  # noqa: F401  (makes the repository importable)
from flickrcommon import exchange as X
from flickrsync import catalog as K
from flickrsync import db as D
from flickrsync import flickr

from test_catalog import Base, FakeLibrary, item, raw


class SecretLibrary(FakeLibrary):
    """A library whose answers carry each photo's ordinary secret, like Flickr's."""

    def call(self, method, params=None, **kw):
        out = super().call(method, params, **kw)
        for p in out["photos"]["photo"]:
            p["secret"] = f"s{int(p['id']):09x}"
        return out


class TestSecret(Base):
    def test_parse_item_keeps_the_secret(self):
        got = flickr.parse_item(dict(raw(item(1)), secret="abc123def4"))
        self.assertEqual(got["secret"], "abc123def4")
        self.assertEqual(flickr.parse_item(raw(item(1)))["secret"], "")

    def test_a_secret_is_stored_kept_and_learned_later(self):
        parsed = flickr.parse_item(raw(item(1)))
        self.cat.upsert(dict(parsed, secret=""), self.now)
        get = lambda: self.db.con.execute("SELECT secret FROM cat.photos WHERE id = 1").fetchone()[0]
        self.assertIsNone(get())
        before = self.cat.changed_t
        self.cat.upsert(dict(parsed, secret="0123456789"), self.now + 5)
        self.assertEqual(get(), "0123456789")
        self.assertEqual(self.cat.changed_t, self.now + 5)  # a newly learned secret makes a new snapshot worth writing
        self.assertNotEqual(before, self.cat.changed_t)
        self.cat.upsert(dict(parsed, secret=""), self.now + 9)  # a listing without one never forgets it
        self.assertEqual(get(), "0123456789")
        self.assertEqual(self.cat.changed_t, self.now + 5)

    def test_a_snapshot_from_before_v1_7_has_no_secret_and_takes_none_away(self):
        old = sqlite3.connect(":memory:")
        old.executescript("CREATE TABLE photos (id INTEGER PRIMARY KEY, media INTEGER NOT NULL, taken INTEGER, "
                          "taken_gran INTEGER, uploaded INTEGER NOT NULL, width INTEGER, height INTEGER, format TEXT, "
                          "title TEXT, server TEXT, osecret TEXT, sha1 BLOB, by TEXT);"
                          "INSERT INTO photos VALUES (7,0,1,0,2,3,4,'jpg','t','srv','o',NULL,NULL);")
        rows = list(X.iter_rows(old, "photos", X.PHOTO_COLUMNS))
        self.assertEqual(len(rows[0]), len(X.PHOTO_COLUMNS))
        self.assertIsNone(rows[0][13])
        cols = ",".join(X.PHOTO_COLUMNS)
        marks = ",".join("?" * len(X.PHOTO_COLUMNS))
        self.assertEqual(self.cat._merge_photo(rows[0], self.now, cols, marks), 1)  # new here
        self.db.con.execute("UPDATE cat.photos SET secret = 'known12345' WHERE id = 7")
        changed = rows[0][:8] + ("a new title",) + rows[0][9:]
        self.cat._merge_photo(changed, self.now, cols, marks)
        self.assertEqual(self.db.con.execute("SELECT title, secret FROM cat.photos WHERE id = 7").fetchone(),
                         ("a new title", "known12345"))

    def test_a_new_snapshot_brings_the_secret(self):
        self.cat.upsert(dict(flickr.parse_item(raw(item(1))), secret=""), self.now)
        other = sqlite3.connect(":memory:")
        other.executescript(X.SNAPSHOT_SCHEMA)
        other.execute("INSERT INTO photos VALUES (1,0,1577934245,0,1600001000,4000,3000,'jpg','',  's','o',NULL,NULL,'fresh12345')")
        row = next(iter(X.iter_rows(other, "photos", X.PHOTO_COLUMNS)))
        cols = ",".join(X.PHOTO_COLUMNS)
        self.cat._merge_photo(row, self.now, cols, ",".join("?" * len(X.PHOTO_COLUMNS)))
        self.assertEqual(self.db.con.execute("SELECT secret FROM cat.photos WHERE id = 1").fetchone()[0], "fresh12345")


class TestMigration(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)  # runs last, after the database is closed
        self.folder = Path(tmp.name) / "data"

    def test_an_older_catalog_gets_the_column_and_asks_for_a_full_read(self):
        d = D.Database(self.folder)
        d.con.execute("INSERT INTO cat.photos (id, media, uploaded) VALUES (1, 0, 5)")
        d.close()
        con = sqlite3.connect(self.folder / D.CATALOG_FILE)
        try:
            con.execute("ALTER TABLE photos DROP COLUMN secret")
        except sqlite3.OperationalError:
            con.close()
            self.skipTest("this SQLite can't drop a column")
        con.execute("DELETE FROM meta WHERE key = 'secrets_pending'")
        con.execute("PRAGMA user_version = 1")
        con.commit()
        con.close()
        seen = []
        d = D.Database(self.folder, before_migrate=lambda which, old, new: seen.append((which, old, new)))
        self.addCleanup(d.close)
        self.assertEqual(seen, [(D.CATALOG_FILE, 1, D.CATALOG_VERSION)])
        self.assertEqual(d.opened["catalog"], "migrated")
        self.assertEqual(d.con.execute("SELECT id, secret FROM cat.photos").fetchall(), [(1, None)])
        self.assertTrue(K.Catalog(d).secrets_pending)

    def test_a_new_catalog_does_not_ask_for_one(self):
        d = D.Database(self.folder)
        self.addCleanup(d.close)
        self.assertFalse(K.Catalog(d).secrets_pending)


class TestFullRead(Base):
    def test_a_full_read_fills_the_secrets_and_clears_the_request(self):
        self.cat.set_meta("secrets_pending", 1)
        lib = SecretLibrary([item(1), item(2)])
        self.cat.read_all(lib, self.now)
        self.assertFalse(self.cat.secrets_pending)
        self.assertEqual(self.db.con.execute("SELECT secret FROM cat.photos WHERE id = 2").fetchone()[0], "s000000002")

    def test_a_read_that_was_not_plausible_leaves_the_request(self):
        self.cat.read_all(SecretLibrary([item(n) for n in range(1, 6)]), self.now)
        self.cat.set_meta("secrets_pending", 1)
        K.SUSPICIOUS_MIN = 0
        self.addCleanup(setattr, K, "SUSPICIOUS_MIN", 50)
        res = self.cat.read_all(SecretLibrary([item(1)]), self.now + 10)  # nearly everything "disappeared"
        self.assertTrue(res.suspicious)
        self.assertTrue(self.cat.secrets_pending)


if __name__ == "__main__":
    unittest.main()
