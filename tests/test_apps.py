"""cedarwoodcommon.apps: app.json, status.json, taking turns on drives, the local exchange."""
import os
import sqlite3
import tempfile
import unittest
from pathlib import Path

import support
from cedarwoodcommon import apps as A
from cedarwoodcommon import files as F

SAMPLE_LOCAL = support.SAMPLES / "CedarwoodApps-local"


class TempDirTest(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self._tmp.name)

    def tearDown(self):
        self._tmp.cleanup()


class LocationTest(unittest.TestCase):
    def test_local_exchange_root_per_system(self):
        win = A.local_exchange_root("win32", {"LOCALAPPDATA": r"C:\Users\you\AppData\Local"})
        self.assertEqual(win.name, "CedarwoodApps-local")
        self.assertIn("AppData", str(win))
        self.assertTrue(str(A.local_exchange_root("darwin", {})).endswith(os.path.join("Library", "Application Support", "CedarwoodApps-local")))
        self.assertTrue(str(A.local_exchange_root("linux", {"XDG_DATA_HOME": "/elsewhere"})).endswith(os.path.join(".local", "share", "CedarwoodApps-local")))

    def test_app_names(self):
        for ok in ["FlickrSync", "Local-Photo-App2"]:
            self.assertTrue(A.valid_app_name(ok))
        for bad in ["", "Flickr Sync", "a/b", "..", "app_1", "Café"]:
            self.assertFalse(A.valid_app_name(bad))


class AppJsonTest(TempDirTest):
    def test_write_and_discover(self):
        A.write_app_json(self.dir / "FlickrSync", "FlickrSync", "0.1.0", 100, writes=["status"], local=True)
        A.write_app_json(self.dir / "Organizer", "Organizer", "0.2.0", 100, account_nsid="1@N00", writes=["deleted"])
        (self.dir / "Spoof").mkdir()
        F.atomic_write_json(self.dir / "Spoof" / "app.json", {"v": 1, "app": "Organizer", "version": "9", "updated_t": 1})
        (self.dir / "NoAppJson").mkdir()
        (self.dir / "bad name").mkdir()
        (self.dir / "x [Conflict]").mkdir()
        (self.dir / "file.txt").write_text("x")
        found = {a.name: a for a in A.discover_apps(self.dir, exclude=("FlickrSync",))}
        self.assertEqual(set(found), {"Organizer", "Spoof", "NoAppJson"})
        self.assertEqual(found["Organizer"].app_json["version"], "0.2.0")
        self.assertEqual(found["Spoof"].status, "mismatch")
        self.assertIsNone(found["Spoof"].app_json)
        self.assertEqual(found["NoAppJson"].status, F.JSON_MISSING)

    def test_write_refuses_wrong_folder_or_missing_account(self):
        with self.assertRaises(ValueError):
            A.write_app_json(self.dir / "Other", "FlickrSync", "1", 1, local=True)
        with self.assertRaises(ValueError):
            A.write_app_json(self.dir / "Org", "Org", "1", 1)  # Google Drive app.json needs the account
        with self.assertRaises(ValueError):
            A.write_app_json(self.dir / "a b", "a b", "1", 1, local=True)

    def test_discover_reads_the_samples(self):
        names = [a.name for a in A.discover_apps(SAMPLE_LOCAL)]
        self.assertEqual(names, ["FlickrSync", "LocalPhotoApp"])

    def test_missing_root(self):
        self.assertEqual(A.discover_apps(self.dir / "none"), [])


class StatusTest(TempDirTest):
    def setUp(self):
        super().setUp()
        self.pub = A.StatusPublisher(self.dir / "FlickrSync", "FlickrSync", api_port=8765)
        self.path = self.dir / "FlickrSync" / "status.json"

    def test_first_publish_writes(self):
        self.assertTrue(self.pub.publish(1000))
        obj, _ = F.read_json(self.path)
        self.assertEqual(obj, {"v": 1, "app": "FlickrSync", "updated_t": 1000, "busy_vols": [], "heavy": False, "api_port": 8765})

    def test_idle_and_unchanged_never_rewrites(self):
        self.pub.publish(1000)
        for t in (1030, 1100, 5000, 90000):
            self.assertFalse(self.pub.publish(t))

    def test_changes_written_at_most_once_a_minute(self):
        self.pub.publish(1000)
        self.assertFalse(self.pub.publish(1010, busy_vols=["V1"]))  # too soon: deferred
        self.assertTrue(self.pub.publish(1060, busy_vols=["V1"]))
        self.assertEqual(F.read_json(self.path)[0]["busy_vols"], ["V1"])

    def test_busy_refreshes_every_minute(self):
        self.pub.publish(1000, busy_vols=["V1"])
        self.assertFalse(self.pub.publish(1030, busy_vols=["V1"]))
        self.assertTrue(self.pub.publish(1061, busy_vols=["V1"]))
        self.assertTrue(self.pub.publish(1122, busy_vols=["V1"], heavy=True))
        self.assertEqual(F.read_json(self.path)[0]["updated_t"], 1122)

    def test_read_status_freshness(self):
        self.pub.publish(1000, busy_vols=["V1", "V1", "V2"], heavy=True)
        st = A.read_status(self.path, 1100)
        self.assertEqual((st.busy_vols, st.heavy, st.fresh), (("V1", "V2"), True, True))
        stale = A.read_status(self.path, 1000 + A.STATUS_FRESH_SECONDS)
        self.assertEqual((stale.busy_vols, stale.heavy, stale.fresh), ((), False, False))
        self.assertIsNone(A.read_status(self.dir / "missing.json", 1))

    def test_read_status_sample(self):
        st = A.read_status(SAMPLE_LOCAL / "LocalPhotoApp" / "status.json", 1763741300 + 30)
        self.assertEqual(st.busy_vols, ("5A1B-3C2D",))


class DriveTurnsTest(TempDirTest):
    def busy(self, app, vols, t):
        A.StatusPublisher(self.dir / app, app).publish(t, busy_vols=vols)

    def test_waits_then_goes_ahead_after_30_minutes(self):
        turns = A.DriveTurns(self.dir, "FlickrSync")
        self.assertEqual(turns.may_start("V1", 0), (True, []))
        self.busy("LocalPhotoApp", ["V1"], 1000)
        self.assertEqual(turns.may_start("V1", 1010), (False, ["LocalPhotoApp"]))
        self.assertEqual(turns.may_start("V2", 1010), (True, []))
        for t in range(1060, 1010 + 1800, 60):  # the other app keeps refreshing its status
            self.busy("LocalPhotoApp", ["V1"], t)
            self.assertFalse(turns.may_start("V1", t)[0])
        self.busy("LocalPhotoApp", ["V1"], 2800)
        self.assertEqual(turns.may_start("V1", 2810), (True, ["LocalPhotoApp"]))

    def test_crashed_app_counts_as_idle(self):
        self.busy("LocalPhotoApp", ["V1"], 1000)
        turns = A.DriveTurns(self.dir, "FlickrSync")
        self.assertEqual(turns.may_start("V1", 1000 + 121), (True, []))

    def test_own_status_ignored(self):
        self.busy("FlickrSync", ["V1"], 1000)
        self.assertEqual(A.DriveTurns(self.dir, "FlickrSync").may_start("V1", 1001), (True, []))

    def test_wait_restarts_after_drive_is_free(self):
        turns = A.DriveTurns(self.dir, "FlickrSync")
        self.busy("LocalPhotoApp", ["V1"], 1000)
        self.assertFalse(turns.may_start("V1", 1000)[0])
        A.StatusPublisher(self.dir / "LocalPhotoApp", "LocalPhotoApp").publish(1500)  # idle now
        self.assertTrue(turns.may_start("V1", 1500)[0])
        self.busy("LocalPhotoApp", ["V1"], 1600)
        self.assertFalse(turns.may_start("V1", 1610)[0])  # a new 30-minute wait starts here
        self.busy("LocalPhotoApp", ["V1"], 3300)
        self.assertFalse(turns.may_start("V1", 3300)[0])  # 1,690 s after 1610: still waiting


class ExchangeTest(TempDirTest):
    def test_stream_files(self):
        for name in ["moved.jsonl", "moved-2025-10.jsonl.gz", "moved-2025-11.jsonl", "moved-laptop.jsonl",
                     "moved [Conflict].jsonl", "deleted-local.jsonl", "moved.json", "removed.jsonl"]:
            (self.dir / name).write_bytes(b"")
        self.assertEqual([p.name for p in A.stream_files(self.dir, "moved")],
                         ["moved-2025-10.jsonl.gz", "moved-2025-11.jsonl", "moved.jsonl"])
        self.assertEqual([p.name for p in A.stream_files(self.dir, "moved", instances=True)],
                         ["moved-2025-10.jsonl.gz", "moved-2025-11.jsonl", "moved.jsonl", "moved-laptop.jsonl"])
        self.assertEqual([p.name for p in A.stream_files(self.dir, "deleted-local")], ["deleted-local.jsonl"])

    def test_parse_samples(self):
        moved = [A.parse_moved(r) for r in F.JsonlCursor().read(SAMPLE_LOCAL / "LocalPhotoApp" / "moved.jsonl")]
        self.assertEqual(len(moved), 2)
        self.assertEqual(moved[0].to_vol, "5A1B-3C2D")  # defaults to vol
        self.assertEqual(moved[1].to_vol, "9C2E-11F0")
        self.assertEqual(len(moved[0].sha1), 20)
        self.assertIsNone(moved[1].sha1)
        deleted = [A.parse_deleted_local(r) for r in F.JsonlCursor().read(SAMPLE_LOCAL / "LocalPhotoApp" / "deleted-local.jsonl")]
        self.assertEqual([d.reason for d in deleted], ["duplicate", None])

    def test_parse_rejects_bad_lines(self):
        good = {"v": 1, "t": 1, "vol": "V", "from": "a/b.jpg", "to": "c/b.jpg", "size": 5, "mtime": 9}
        self.assertIsNotNone(A.parse_moved(good))
        for key, bad in [("size", "5"), ("size", -1), ("mtime", True), ("vol", ""), ("from", "/abs.jpg"),
                         ("to", "a\\b.jpg"), ("to", "a/../../b.jpg"), ("from", "a//b.jpg")]:
            self.assertIsNone(A.parse_moved(dict(good, **{key: bad})), (key, bad))
        self.assertIsNone(A.parse_moved({k: v for k, v in good.items() if k != "to"}))
        self.assertIsNone(A.parse_moved(dict(good, sha1="XYZ")).sha1)
        self.assertIsNone(A.parse_deleted_local({"v": 1, "t": 1, "vol": "V"}))


class FingerprintTest(TempDirTest):
    def make_db(self, version=1):
        path = self.dir / "fingerprints.db"
        con = sqlite3.connect(path)
        con.executescript((support.SCHEMAS / "fingerprints.sql").read_text("utf-8").replace("user_version = 1", f"user_version = {version}"))
        con.executescript((support.SAMPLES / "sql" / "fingerprints-data.sql").read_text("utf-8"))
        con.execute("INSERT INTO files VALUES ('V','short.jpg',1,1,X'00',1)")
        con.commit()
        con.close()
        return path

    def test_exact_match_only(self):
        with A.FingerprintLookup(self.make_db()) as fp:
            hit = fp.lookup("5A1B-3C2D", "Library/2023/2023-06 Hawaii/DSC_7702.JPG", 6100422, 1688400000)
            self.assertEqual(len(hit), 20)
            self.assertIsNone(fp.lookup("5A1B-3C2D", "Library/2023/2023-06 Hawaii/DSC_7702.JPG", 6100423, 1688400000))
            self.assertIsNone(fp.lookup("5A1B-3C2D", "Library/2023/2023-06 Hawaii/DSC_7702.JPG", 6100422, 1688400001))
            self.assertIsNone(fp.lookup("other", "Library/2023/2023-06 Hawaii/DSC_7702.JPG", 6100422, 1688400000))
            self.assertIsNone(fp.lookup("V", "short.jpg", 1, 1))  # not a 20-byte fingerprint

    def test_never_writes(self):
        path = self.make_db()
        before = path.read_bytes()
        with A.FingerprintLookup(path) as fp:
            fp.lookup("V", "x", 1, 1)
            with self.assertRaises(sqlite3.OperationalError):
                fp._con.execute("DELETE FROM files")
        self.assertEqual(path.read_bytes(), before)

    def test_newer_format_missing_or_damaged_mean_unknown(self):
        with A.FingerprintLookup(self.make_db(version=2)) as fp:
            self.assertIsNone(fp.lookup("5A1B-3C2D", "Library/2023/2023-06 Hawaii/DSC_7702.JPG", 6100422, 1688400000))
        with A.FingerprintLookup(self.dir / "none.db") as fp:
            self.assertIsNone(fp.lookup("V", "a", 1, 1))
        junk = self.dir / "junk.db"
        junk.write_bytes(b"not a database" * 100)
        with A.FingerprintLookup(junk) as fp:
            self.assertIsNone(fp.lookup("V", "a", 1, 1))


if __name__ == "__main__":
    unittest.main()
