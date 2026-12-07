"""flickrcommon.exchange against spec/v1: what it writes passes the schemas,
its snapshot tables are exactly the spec's, and it reads every sample file as
MANIFEST.json says a correct reader must."""
import hashlib
import json
import sqlite3
import tempfile
import unittest
from pathlib import Path

import support
from support import SAMPLES, SCHEMAS
from cedarwoodcommon import apps as A
from flickrcommon import exchange as X
import schemacheck

REGISTRY = schemacheck.Registry(SCHEMAS)
MANIFEST = {f["path"]: f for f in json.loads((SAMPLES / "MANIFEST.json").read_text("utf-8"))["files"]}
SHARED = SAMPLES / "FlickrSync" / "shared"
SHA = hashlib.sha1(b"x").digest()


class WritersTest(unittest.TestCase):
    def assertValid(self, obj, ref):
        self.assertEqual(REGISTRY.errors(obj, ref), [], obj)

    def test_ledger_lines(self):
        common = dict(t=1763740100, sha1=SHA, computer="c7f3a1", kind="photo", size=1, root="E:\\Photos Archive",
                      vol="5A1B-3C2D", path="2025/Café Ørsted/IMG_1.JPG")
        for line in [X.LedgerLine(e="start", conv="heic-jpeg", **common), X.LedgerLine(e="done", id=1, **common),
                     X.LedgerLine(e="fail", err="", **common)] + \
                [X.LedgerLine(e="match", id=2, how=h, **common) for h in X.MATCH_HOW]:
            self.assertValid(line.to_json(), "ledger-line.schema.json#")

    def test_decision_lines(self):
        for d in [X.Decision(1, "same", "c7f3a1", SHA, 3), X.Decision(1, "upload", "c7f3a1", SHA),
                  X.Decision(1, "upload_again", "c7f3a1", SHA, 3), X.Decision(1, "forget_computer", "c7f3a1",
                                                                             forget="a0b1c2"),
                  X.Decision(1, "restore_computer", "c7f3a1", restore="a0b1c2")]:
            self.assertValid(d.to_json(), "decision-line.schema.json#")

    def test_heartbeat(self):
        for nsid, status in [("12345678@N00", "running"), (None, "setup")]:
            hb = X.Heartbeat("c7f3a1", "LAPTOP", 1763740800, status, "0.1.0", nsid)
            self.assertValid(hb.contract_fields(), "heartbeat.schema.json#")


def columns(con, table):
    return [tuple(r[1:]) for r in con.execute(f"PRAGMA table_info({table})")]


class SnapshotContractTest(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self._tmp.name)

    def tearDown(self):
        self._tmp.cleanup()

    def test_tables_match_the_spec_and_sample_rows_load(self):
        dest = self.dir / "c7f3a1-latest.fsdb.gz"
        meta = {"account_nsid": "12345678@N00", "written_by": "c7f3a1", "written_t": 1, "watermark_t": 1,
                "full_read_t": 1}
        X.write_snapshot(dest, meta, [], workdir=self.dir / "w")
        spec = sqlite3.connect(":memory:")
        self.addCleanup(spec.close)
        spec.executescript((SCHEMAS / "snapshot.sql").read_text("utf-8"))
        with X.open_snapshot(dest, self.dir / "r") as con:
            self.assertEqual(con.execute("PRAGMA user_version").fetchone(),
                             spec.execute("PRAGMA user_version").fetchone())
            for table in ("meta", "photos", "tombstones", "aliases"):
                self.assertEqual(columns(con, table), columns(spec, table), table)

        # The sample rows, written through exchange, read back with the manifest's counts.
        sample = sqlite3.connect(":memory:")
        self.addCleanup(sample.close)
        sample.executescript((SCHEMAS / "snapshot.sql").read_text("utf-8"))
        sample.executescript((SAMPLES / "sql" / "snapshot-data.sql").read_text("utf-8"))
        smeta = dict(sample.execute("SELECT key, value FROM meta"))
        smeta.pop("format_minor")
        X.write_snapshot(dest, smeta, X.iter_rows(sample, "photos", X.PHOTO_COLUMNS),
                         X.iter_rows(sample, "tombstones", X.TOMBSTONE_COLUMNS),
                         X.iter_rows(sample, "aliases", X.ALIAS_COLUMNS), workdir=self.dir / "w")
        want = MANIFEST["sql/snapshot-data.sql"]["counts"]
        with X.open_snapshot(dest, self.dir / "r") as con:
            for table, n in want.items():
                self.assertEqual(con.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0], n, table)
            url_row = con.execute("SELECT server, id, osecret, format FROM photos WHERE id=40112233445").fetchone()
            self.assertEqual(X.original_url(*url_row),
                             "https://live.staticflickr.com/4567/40112233445_0f0e0d0c0b_o.jpg")


class SampleReadingTest(unittest.TestCase):
    def check_stats(self, reader, manifest_path):
        m = MANIFEST[manifest_path]
        self.assertEqual((reader.stats.records, reader.stats.invalid, reader.stats.newer),
                         (m["records"], m["invalid"], m["newer"]))
        self.assertEqual(reader.skipped, m["ignored_e"])

    def test_ledger(self):
        r = X.LedgerReader(SHARED)
        got = [v for _, v in r.read(X.ledger_paths(SHARED))]
        self.check_stats(r, "FlickrSync/shared/ledger/c7f3a1/2025-11.jsonl")
        self.assertEqual(list(r.positions), ["c7f3a1/2025-11.jsonl"])  # the [Conflict] copy is never read
        self.assertEqual([v.e for v in got], ["start", "done", "match", "match", "fail", "done"])
        self.assertEqual(got[-1].path, "2025/Café Ørsted/MVI_0042.MOV")
        self.assertEqual((got[2].id, got[2].how), (40112233445, "size"))

    def test_decisions(self):
        r = X.DecisionReader(SHARED)
        got = [v for _, v in r.read(X.decision_paths(SHARED))]
        self.assertEqual([d.e for d in got], ["same", "upload", "upload_again", "forget_computer", "restore_computer"])
        self.assertEqual((got[-2].computer, got[-2].forget), ("c7f3a1", "a0b1c2"))
        self.assertEqual((got[-1].computer, got[-1].restore), ("c7f3a1", "a0b1c2"))
        self.assertEqual(r.skipped, 1)  # FlickrSync-internal value

    def test_heartbeats(self):
        good, problems = X.read_heartbeats(SHARED)
        self.assertEqual(sorted(h.id for h in good), ["c7f3a1", "d2e4b9"])
        self.assertEqual(problems, [])
        self.assertIsNone({h.id: h for h in good}["d2e4b9"].account_nsid)

    def test_other_apps_files(self):
        folder = SAMPLES / "CedarwoodApps" / "FlickrOrganizer"
        r = X.FolderReader(folder, X.parse_deleted)
        deleted = [v for _, v in r.read(A.stream_files(folder, "deleted", instances=True))]
        self.check_stats(r, "CedarwoodApps/FlickrOrganizer/deleted.jsonl")
        self.assertEqual([d.id for d in deleted], [40990011223, 40990011225, 40990011226])
        self.assertEqual((deleted[0].w, deleted[0].kept), (4032, 40990011224))
        self.assertEqual(deleted[2].title, "Nytår 🎆")

        r = X.FolderReader(folder, X.parse_edited)
        edited = [v for _, v in r.read(A.stream_files(folder, "edited", instances=True))]
        self.check_stats(r, "CedarwoodApps/FlickrOrganizer/edited-laptop-2025-11.jsonl")
        self.assertEqual([(e.field, e.new) for e in edited][1], ("title", "Fall colours"))


if __name__ == "__main__":
    unittest.main()
