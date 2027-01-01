"""The real upgrade steps, run on a sample of every old database format (decision #301).

The samples are in ``tests/old_databases/``, written by ``tools/sample_database.py``. ``test_db.py`` checks the
mechanism (backup first, rollback, a newer database refused); this file checks the steps themselves.
"""
import re
import sqlite3
import tempfile
import unittest
from contextlib import closing
from pathlib import Path

import support
from flickrsync import db as D

SAMPLES = sorted((support.REPO / "tests" / "old_databases").glob("*.sql"))
VERSIONS = {"state": D.STATE_VERSION, "catalog": D.CATALOG_VERSION}


def which(sample):
    return sample.stem.split("-")[0]


def found_format(sample):
    return int(re.search(r"^PRAGMA user_version = (\d+);", sample.read_text("utf-8"), re.M)[1])


def build(sample, folder):
    """The sample as a database file in ``folder``, which is made."""
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / f"{which(sample)}.db"
    with closing(sqlite3.connect(path)) as con:
        con.executescript(sample.read_text("utf-8"))
    return path


def statements(path):
    """Every CREATE statement, without comments and spacing."""
    with closing(sqlite3.connect(path)) as con:
        return {name: re.sub(r"\s+", " ", re.sub(r"--[^\n]*", "", sql)).strip()
                for name, sql in con.execute("SELECT name, sql FROM sqlite_master WHERE sql IS NOT NULL")}


def structure(path):
    """What the database looks like to the app. A column added by an upgrade leaves other text in its CREATE TABLE than
    a new database has, so tables are compared by their columns, keys and kind, and the rest by its statement."""
    out = {}
    with closing(sqlite3.connect(path)) as con:
        for kind, name in con.execute("SELECT type, name FROM sqlite_master WHERE sql IS NOT NULL").fetchall():
            if kind == "table":
                out[name] = (con.execute(f"PRAGMA table_xinfo({name})").fetchall(),
                             con.execute(f"PRAGMA foreign_key_list({name})").fetchall(),
                             sorted((r[2], r[3], r[4], tuple(c[2] for c in con.execute(f"PRAGMA index_info({r[1]})")))
                                    for r in con.execute(f"PRAGMA index_list({name})").fetchall()),
                             con.execute(f"PRAGMA table_list({name})").fetchone()[3:])  # columns, WITHOUT ROWID, STRICT
    out.update((n, s) for n, s in statements(path).items() if n not in out)
    return out


def rows(path):
    out = {}
    with closing(sqlite3.connect(path)) as con:
        con.row_factory = sqlite3.Row
        for (table,) in con.execute("SELECT name FROM sqlite_master WHERE type = 'table'").fetchall():
            out[table] = [dict(r) for r in con.execute(f"SELECT * FROM {table}")]
    return out


def expected_rows(name, found, old, new):
    """What the upgraded rows must be: the old ones, with NULL in the columns that were added, and only the changes the
    upgrade steps make on purpose."""
    columns = {table: list(r[0]) for table, r in new.items() if r}
    out = {table: [{**dict.fromkeys(columns.get(table, r)), **r} for r in old.get(table, [])] for table in new}
    if name == "state" and found < 7:  # claims are read again from the other computers' files (decision #160)
        out["peer_claims"] = []
        out["state"] = [r for r in out["state"] if r["key"] != "peer_claim_positions"]
    if name == "catalog" and found < 2:  # asks for a full read of the library (decision #108)
        out["meta"].append({"key": "secrets_pending", "value": "1"})
    return out


class OldDatabaseTest(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.tmp = Path(self._tmp.name)
        D.Database(self.tmp / "new").close()

    def test_every_format_has_a_sample(self):
        for name, version in VERSIONS.items():
            have = {found_format(s) for s in SAMPLES if which(s) == name}
            self.assertEqual(have, set(range(1, version + 1)),
                             f"run: python tools/sample_database.py {name}")

    def test_the_current_format_has_not_changed(self):
        """A change to the structure needs a new format number, an upgrade step and a new sample."""
        for name, version in VERSIONS.items():
            with self.subTest(name):
                sample = build(support.REPO / "tests" / "old_databases" / f"{name}-{version}.sql", self.tmp / name)
                self.assertEqual(statements(self.tmp / "new" / f"{name}.db"), statements(sample),
                                 f"{name}.db changed: give it a new format number in flickrsync/db.py")

    def test_every_sample_upgrades(self):
        for sample in SAMPLES:
            name, found = which(sample), found_format(sample)
            with self.subTest(sample.name):
                folder = self.tmp / sample.stem
                path = build(sample, folder)
                old, asked = rows(path), []

                def backup(file, old_format, new_format):
                    with closing(sqlite3.connect(folder / file)) as con:
                        asked.append((file, old_format, new_format, con.execute("PRAGMA user_version").fetchone()[0]))

                d = D.Database(folder, before_migrate=backup)
                d.close()
                if found == VERSIONS[name]:
                    self.assertEqual((d.opened[name], asked), ("ok", []))
                else:
                    self.assertEqual(d.opened[name], "migrated")
                    self.assertEqual(asked, [(path.name, found, VERSIONS[name], found)])  # before anything changed
                self.assertEqual(structure(path), structure(self.tmp / "new" / path.name))
                new = rows(path)
                self.assertEqual(new, expected_rows(name, found, old, new))
                with closing(sqlite3.connect(path)) as con:
                    self.assertEqual(con.execute("PRAGMA user_version").fetchone()[0], VERSIONS[name])
                    self.assertEqual(con.execute("PRAGMA integrity_check").fetchone()[0], "ok")

    def test_both_databases_from_the_first_format(self):
        folder = self.tmp / "both"
        for name in VERSIONS:
            build(support.REPO / "tests" / "old_databases" / f"{name}-1.sql", folder)
        d = D.Database(folder, before_migrate=lambda *a: None)
        d.close()
        self.assertEqual(d.opened, {"state": "migrated", "catalog": "migrated"})


if __name__ == "__main__":
    unittest.main()
