"""flickrcommon.exchange: FlickrSync's published formats and other apps' files."""
import gzip
import hashlib
import os
import sqlite3
import tempfile
import unittest
from pathlib import Path

import support  # noqa: F401
from cedarwoodcommon import files as F
from flickrcommon import exchange as X

SHA = hashlib.sha1(b"photo").digest()
NOV = 1763740100  # 2025-11-21 UTC
DEC = 1764547200  # 2025-12-01 00:00 UTC


def line(e="done", t=NOV, computer="c7f3a1", **kw):
    base = dict(t=t, e=e, sha1=SHA, computer=computer, kind="photo", size=10, root="C:\\Pics", vol="9C2E-11F0",
                path="2024/a.jpg", id=53201876543 if e in ("done", "match") else None,
                how="strong" if e == "match" else None, err="boom" if e == "fail" else None)
    base.update(kw)
    return X.LedgerLine(**base)


class TmpTest(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self._tmp.name)
        self.shared = self.dir / "FlickrSync" / "shared"

    def tearDown(self):
        self._tmp.cleanup()


class IdsTest(unittest.TestCase):
    def test_ids(self):
        self.assertEqual(X.id_to_int("53201876543"), 53201876543)
        for bad in ["0", "", "12a", " 1", "1" * 20, 5, None, "-1"]:
            self.assertIsNone(X.id_to_int(bad), bad)
        self.assertEqual(X.media_code("video"), 1)
        self.assertEqual(X.original_url("4567", 40112233445, "0f0e0d0c0b", "jpg"),
                         "https://live.staticflickr.com/4567/40112233445_0f0e0d0c0b_o.jpg")


class LedgerTest(TmpTest):
    def test_round_trip_and_month_files(self):
        w = X.LedgerWriter(self.shared, "c7f3a1")
        lines = [line("start", conv="heic-jpeg"), line("done"), line("match", t=DEC, how="size"),
                 line("fail", t=DEC + 5)]
        w.append(lines)
        names = sorted(p.name for p in (self.shared / "ledger" / "c7f3a1").iterdir())
        self.assertEqual(names, ["2025-11.jsonl", "2025-12.jsonl"])
        r = X.LedgerReader(self.shared)
        self.assertEqual([v for _, v in r.read(X.ledger_paths(self.shared))], lines)

    def test_invalid_lines_are_refused_when_writing(self):
        for bad in [line("match", how=None), line("done", id=None), line("fail", err=None), line("nope"),
                    line(kind="audio"), line(path="/abs"), line(path="a\\b"), line(computer="bad id")]:
            with self.subTest(bad):
                with self.assertRaises(ValueError):
                    bad.to_json()
        with self.assertRaises(ValueError):
            X.LedgerWriter(self.shared, "c7f3a1").append([line(computer="other1")])

    def test_parse_refusals(self):
        good = line().to_json()
        self.assertIsNotNone(X.parse_ledger(good))
        for change in [{"t": -1}, {"t": True}, {"sha1": "ABC"}, {"id": 5}, {"id": "x"}, {"how": "guess"},
                       {"err": 5}, {"size": "10"}, {"root": ""}, {"e": "x_future"}]:
            with self.subTest(change):
                self.assertIsNone(X.parse_ledger(dict(good, **change)))

    def test_lines_must_match_their_folder(self):
        folder = self.shared / "ledger" / "c7f3a1"
        F.append_jsonl(folder / "2025-11.jsonl", [line().to_json(), line(computer="d2e4b9").to_json()])
        r = X.LedgerReader(self.shared)
        self.assertEqual(len(list(r.read(X.ledger_paths(self.shared)))), 1)
        self.assertEqual(r.skipped, 1)

    def test_paths_skip_own_and_odd_names(self):
        for comp in ["c7f3a1", "d2e4b9", "bad name", "x [Conflict]"]:
            F.append_jsonl(self.shared / "ledger" / comp / "2025-11.jsonl", {"v": 1})
        F.append_jsonl(self.shared / "ledger" / "d2e4b9" / "notes.jsonl", {"v": 1})
        got = [p.relative_to(self.shared / "ledger").as_posix() for p in X.ledger_paths(self.shared, ["c7f3a1"])]
        self.assertEqual(got, ["d2e4b9/2025-11.jsonl"])

    def test_incremental_across_gzip_and_partial_lines(self):
        w = X.LedgerWriter(self.shared, "c7f3a1")
        w.append([line("start"), line("done")])
        path = X.ledger_file(self.shared, "c7f3a1", NOV)
        with open(path, "ab") as f:
            f.write(b'{"v":1,"t":17637')  # still syncing
        r = X.LedgerReader(self.shared)
        self.assertEqual(len(list(r.read(X.ledger_paths(self.shared)))), 2)
        saved = dict(r.positions)
        self.assertEqual(list(saved), ["c7f3a1/2025-11.jsonl"])

        # The owner finishes the line and later gzips the month file; a restarted reader carries on.
        with open(path, "rb+") as f:
            data = f.read()
            f.seek(data.rfind(b"\n") + 1)
            f.truncate()
        w.append([line("start", t=NOV + 50)])
        F.gzip_file(path)
        w.append([line("done", t=DEC)])
        r2 = X.LedgerReader(self.shared, saved)
        got = [v for _, v in r2.read(X.ledger_paths(self.shared))]
        self.assertEqual([(v.e, v.t) for v in got], [("start", NOV + 50), ("done", DEC)])
        self.assertFalse(r2.stats.reset)

    def test_limit(self):
        X.LedgerWriter(self.shared, "c7f3a1").append([line("start", t=NOV + i) for i in range(10)])
        r = X.LedgerReader(self.shared)
        first = list(r.read(X.ledger_paths(self.shared), limit=4))
        rest = list(r.read(X.ledger_paths(self.shared)))
        self.assertEqual((len(first), len(rest)), (4, 6))


class DecisionTest(TmpTest):
    def test_round_trip_and_refusals(self):
        ds = [X.Decision(1, "same", "c7f3a1", SHA, 40112233445), X.Decision(2, "upload", "c7f3a1", SHA),
              X.Decision(3, "upload_again", "c7f3a1", SHA, 40990011223),
              X.Decision(4, "forget_computer", "c7f3a1", forget="a0b1c2")]
        X.DecisionWriter(self.shared, "c7f3a1").append(ds)
        r = X.DecisionReader(self.shared)
        self.assertEqual([v for _, v in r.read(X.decision_paths(self.shared))], ds)
        for bad in [X.Decision(1, "same", "c7f3a1", SHA), X.Decision(1, "upload", "c7f3a1"),
                    X.Decision(1, "forget_computer", "c7f3a1"), X.Decision(1, "internal", "c7f3a1"),
                    X.Decision(1, "upload", "c7f3a1", SHA, forget="x")]:
            with self.subTest(bad):
                with self.assertRaises(ValueError):
                    bad.to_json()
        with self.assertRaises(ValueError):
            X.DecisionWriter(self.shared, "c7f3a1").append([X.Decision(1, "upload", "d2e4b9", SHA)])

    def test_writer_must_match_file(self):
        F.append_jsonl(self.shared / "decisions" / "c7f3a1.jsonl",
                       [X.Decision(1, "upload", "d2e4b9", SHA).to_json()])
        r = X.DecisionReader(self.shared)
        self.assertEqual(list(r.read(X.decision_paths(self.shared))), [])
        self.assertEqual(r.skipped, 1)


class HeartbeatTest(TmpTest):
    def test_contract_fields_and_reading(self):
        hb = X.Heartbeat("c7f3a1", "LAPTOP", 1000, "running", "0.1.0", "12345678@N00")
        rec = dict(hb.contract_fields(), api_calls=12)
        F.atomic_write_json(X.heartbeat_file(self.shared, "c7f3a1"), rec)
        F.atomic_write_json(X.heartbeat_file(self.shared, "d2e4b9"), dict(rec))  # ID doesn't match name
        F.atomic_write_json(X.heartbeat_file(self.shared, "e1"), {"v": 2})
        good, problems = X.read_heartbeats(self.shared)
        self.assertEqual(good, [hb])
        self.assertEqual(sorted(problems), [("d2e4b9.json", "mismatch"), ("e1.json", "newer")])
        self.assertTrue(hb.online(1599))
        self.assertFalse(hb.online(1600))
        with self.assertRaises(ValueError):
            X.Heartbeat("c7f3a1", "L", 1, "busy", "1").contract_fields()


class OtherAppsTest(unittest.TestCase):
    def test_deleted_lines(self):
        d = X.parse_deleted({"v": 1, "t": 5, "id": "7", "media": "film", "taken": "2019-13-01 00:00:00", "w": -1,
                             "format": "JPG", "title": "", "kept": "x", "sha1": "nope"})
        self.assertEqual(d, X.DeletedItem(5, 7, title=""))  # bad optional fields dropped, not fatal
        for bad in [{"v": 1, "id": "7"}, {"v": 1, "t": 5}, {"v": 1, "t": 5, "id": 7}]:
            self.assertIsNone(X.parse_deleted(bad))

    def test_edited_lines(self):
        e = X.parse_edited({"v": 1, "t": 5, "id": "7", "field": "taken", "old": "2024-10-03 09:12:44",
                            "new": "2024-10-03 15:12:44"})
        self.assertEqual(e.new - e.old, 6 * 3600)
        self.assertEqual(X.parse_edited({"v": 1, "t": 5, "id": "7", "field": "title", "old": "", "new": "x"}).old, "")
        for change in [{"field": "tags"}, {"old": "yesterday"}, {"new": None}]:
            rec = dict({"v": 1, "t": 5, "id": "7", "field": "taken", "old": "2024-10-03 09:12:44",
                        "new": "2024-10-03 15:12:44"}, **change)
            self.assertIsNone(X.parse_edited(rec), change)


META = {"account_nsid": "12345678@N00", "written_by": "c7f3a1", "written_t": 1763740800,
        "watermark_t": 1763740109, "full_read_t": 1763136000}


def photo_rows(n):
    for i in range(1, n + 1):
        yield (i, 0, 1_500_000_000 + i, 0, 1_600_000_000 + i, 4032, 3024, "jpg", f"IMG_{i}", "65535", "abc",
               SHA if i == 1 else None, "LAPTOP" if i == 1 else None, "0123456789")


class SnapshotTest(TmpTest):
    def write(self, name="c7f3a1", meta=None, n=5000):
        dest = X.snapshot_file(self.shared, name)
        counts = X.write_snapshot(dest, dict(META, **(meta or {})), photo_rows(n),
                                  [(9, 1, "app:FlickrOrganizer", 0, 1, 2, 3, "jpg", "t", 100, None)],
                                  [(1, 1_400_000_000, "Old title", 1)], workdir=self.dir / "work")
        return dest, counts

    def test_write_and_read(self):
        dest, counts = self.write()
        self.assertEqual(counts, {"photos": 5000, "tombstones": 1, "aliases": 1})
        self.assertEqual(os.listdir(self.dir / "work"), [])  # build copy removed
        self.assertEqual(os.listdir(dest.parent), [dest.name])  # no temp file left in Drive
        with X.open_snapshot(dest, self.dir / "read") as con:
            meta = X.snapshot_meta(con)
            self.assertEqual((meta["written_t"], meta["format_minor"]), ("1763740800", str(X.SNAPSHOT_FORMAT_MINOR)))
            rows = list(X.iter_rows(con, "photos", ("id", "sha1"), page=700))
            self.assertEqual(len(rows), 5000)
            self.assertEqual(rows[0], (1, SHA))
            with self.assertRaises(sqlite3.OperationalError):
                con.execute("DELETE FROM photos")  # read-only
        self.assertEqual(os.listdir(self.dir / "read"), [])  # local copy removed

    def test_a_corrupt_compressed_stream_is_a_damaged_snapshot_not_a_crash(self):
        good = gzip.compress(bytes(range(256)) * 400)  # a valid header, then corrupt data
        bad = self.dir / "corrupt.fsdb.gz"
        bad.write_bytes(good[:20] + bytes(b ^ 0xFF for b in good[20:60]) + good[60:])
        with self.assertRaises(X.SnapshotError):
            with X.open_snapshot(bad, self.dir / "read"):
                pass
        self.assertEqual(os.listdir(self.dir / "read"), [])

    def test_refusals(self):
        with self.assertRaises(ValueError):
            X.write_snapshot(self.dir / "x.gz", {"written_t": 1}, [], workdir=self.dir)
        with self.assertRaises(ValueError):
            X.write_snapshot(self.dir / "x.gz", META, [(1, 2)], workdir=self.dir)
        bad = self.dir / "bad.fsdb.gz"
        bad.write_bytes(gzip.compress(b"not sqlite" * 100))
        with self.assertRaises(X.SnapshotError) as cm:
            with X.open_snapshot(bad, self.dir / "read"):
                pass
        self.assertFalse(cm.exception.newer)
        bad.write_bytes(b"\x1f\x8b\x08garbage")
        with self.assertRaises(X.SnapshotError):
            with X.open_snapshot(bad, self.dir / "read"):
                pass
        con = sqlite3.connect(":memory:")
        self.addCleanup(con.close)
        with self.assertRaises(ValueError):
            next(X.iter_rows(con, "sqlite_master", ("name",)))

    def newer_snapshot(self, name):
        db = self.dir / "newer.db"
        con = sqlite3.connect(db)
        con.executescript(X.SNAPSHOT_SCHEMA + "PRAGMA user_version = 2;")
        con.close()
        dest = X.snapshot_file(self.shared, name)
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_bytes(gzip.compress(db.read_bytes()))
        return dest

    def test_newer_major_format(self):
        dest = self.newer_snapshot("e5f6a7")
        with self.assertRaises(X.SnapshotError) as cm:
            with X.open_snapshot(dest, self.dir / "read"):
                pass
        self.assertTrue(cm.exception.newer)
        with self.assertRaises(X.SnapshotError):
            X.newest_snapshot([dest], self.dir / "read")

    def test_newest(self):
        a, _ = self.write("c7f3a1", {"written_t": 100}, n=3)
        b, _ = self.write("d2e4b9", {"written_t": 200}, n=3)
        c, _ = self.write("e5f6a7", {"written_t": 300, "account_nsid": "999@N01"}, n=3)
        damaged = X.snapshot_file(self.shared, "f0f0f0")
        damaged.write_bytes(b"junk")
        (damaged.parent / "a1 (1)-latest.fsdb.gz").write_bytes(b"junk")
        paths = X.snapshot_paths(self.shared)
        self.assertEqual([p.name for p in paths], [a.name, b.name, c.name, damaged.name])
        best, meta = X.newest_snapshot(paths, self.dir / "read", account_nsid="12345678@N00")
        self.assertEqual((best, meta["written_by"]), (b, "c7f3a1"))
        self.assertEqual(X.newest_snapshot(paths, self.dir / "read")[0], c)
        self.assertEqual(X.newest_snapshot([], self.dir / "read"), (None, {}))


if __name__ == "__main__":
    unittest.main()
