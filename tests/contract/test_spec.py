"""Contract tests for spec/v1: the schemas, the sample files and the spec text agree.

Each sample is read with cedarwoodcommon.files exactly as an app would read it,
and every record a reader keeps must pass its schema.
"""
import copy
import json
import re
import sqlite3
import tempfile
import unittest
from pathlib import Path

import support
from support import REPO, SAMPLES, SCHEMAS, SPEC
from cedarwoodcommon import files as F
import schemacheck


def manifest():
    return json.loads((SAMPLES / "MANIFEST.json").read_text("utf-8"))["files"]


REGISTRY = schemacheck.Registry(SCHEMAS)
KNOWN_E = {
    "ledger-line.schema.json": {"start", "done", "fail", "match"},
}
MONTH_IN_NAME = re.compile(r"(?:^|-)(\d{4}-\d{2})\.jsonl(?:\.gz)?$")


def schema_ref(name: str) -> str:
    return name if "#" in name else name + "#"


class SpecTextTest(unittest.TestCase):
    def test_spec_copy_matches_docs(self):
        for name in ("FOR-OTHER-APPS.md", "FOR-OTHER-APPS-LOCAL.md"):
            self.assertEqual(
                (SPEC / name).read_bytes().replace(b"\r\n", b"\n"),
                (REPO / "docs" / name).read_bytes().replace(b"\r\n", b"\n"),
                f"spec/v1/{name} must be an exact copy of docs/{name}",
            )

    def test_sql_schemas_match_spec_text(self):
        def statements(text):
            text = re.sub(r"--[^\n]*", "", text)
            return {re.sub(r"\s+", " ", s).strip() for s in text.split(";") if "CREATE" in s or "user_version" in s}

        spec_sql = "\n".join(re.findall(r"```sql\n(.*?)```", "".join((SPEC / n).read_text("utf-8") for n in ("FOR-OTHER-APPS.md", "FOR-OTHER-APPS-LOCAL.md")), re.S))
        in_spec = statements(spec_sql) | {"PRAGMA user_version = 1"}
        for f in ["snapshot.sql", "fingerprints.sql", "drive-index.sql"]:
            for stmt in statements((SCHEMAS / f).read_text("utf-8")):
                self.assertIn(stmt, in_spec, f"{f}: statement not in the spec text")


class SchemaFilesTest(unittest.TestCase):
    def test_registry_loaded_every_schema(self):
        on_disk = {p.name for p in SCHEMAS.glob("*.schema.json")}
        self.assertEqual(set(REGISTRY.docs), on_disk)

    def test_every_schema_has_a_sample(self):
        used = {m["schema"].split("#")[0] for m in manifest() if "schema" in m}
        on_disk = {p.name for p in SCHEMAS.iterdir() if p.name != "common.schema.json"}
        self.assertEqual(on_disk - used, set())
        api_defs = {m["schema"].split("/")[-1] for m in manifest() if m.get("schema", "").startswith("api.schema.json#")}
        messages = {k for k in REGISTRY.docs["api.schema.json"]["$defs"]
                    if k not in {"permission", "permissions", "file_state", "file_result"}}
        self.assertEqual(messages - api_defs, set())

    def test_checker_refuses_unknown_keywords(self):
        with tempfile.TemporaryDirectory() as d:
            Path(d, "x.schema.json").write_text('{"$id":"x.schema.json","format":"date-time"}', "utf-8")
            with self.assertRaises(schemacheck.SchemaError):
                schemacheck.Registry(Path(d))


class SamplesTest(unittest.TestCase):
    def test_manifest_lists_every_sample(self):
        on_disk = {p.relative_to(SAMPLES).as_posix() for p in SAMPLES.rglob("*") if p.is_file()} - {"MANIFEST.json"}
        self.assertEqual(on_disk, {m["path"] for m in manifest()})

    def test_samples_are_utf8_without_bom_or_crlf(self):
        for m in manifest():
            data = (SAMPLES / m["path"]).read_bytes()
            self.assertFalse(data.startswith(b"\xef\xbb\xbf"), m["path"])
            self.assertNotIn(b"\r", data, m["path"])
            data.decode("utf-8")

    def test_json_samples(self):
        for m in [m for m in manifest() if m["kind"] == "json"]:
            with self.subTest(m["path"]):
                path = SAMPLES / m["path"]
                if m["path"].startswith("api/"):
                    obj = json.loads(path.read_text("utf-8"))  # API bodies carry no "v"
                else:
                    obj, status = F.read_json(path)
                    self.assertEqual(status, F.JSON_OK)
                self.assertEqual(REGISTRY.errors(obj, schema_ref(m["schema"])), [])

    def test_jsonl_samples(self):
        for m in [m for m in manifest() if m["kind"] == "jsonl"]:
            with self.subTest(m["path"]):
                path = SAMPLES / m["path"]
                stats = F.ReadStats()
                records = [r for r, _ in F.iter_jsonl(path, stats=stats)]
                self.assertEqual((stats.records, stats.invalid, stats.newer), (m["records"], m["invalid"], m["newer"]))
                self.assertEqual(not path.read_bytes().endswith(b"\n"), m["partial_tail"])
                failing = [r for r in records if REGISTRY.errors(r, schema_ref(m["schema"]))]
                self.assertEqual(len(failing), m["ignored_e"], [REGISTRY.errors(r, schema_ref(m["schema"])) for r in failing])
                known = KNOWN_E.get(m["schema"])
                for r in failing:
                    self.assertIsNotNone(known, "only lines with an unknown e may fail their schema")
                    self.assertNotIn(r.get("e"), known)

    def test_month_files_hold_that_months_lines(self):
        for m in [m for m in manifest() if m["kind"] == "jsonl"]:
            month = MONTH_IN_NAME.search(Path(m["path"]).name)
            if not month:
                continue
            with self.subTest(m["path"]):
                for r, _ in F.iter_jsonl(SAMPLES / m["path"]):
                    self.assertEqual(F.utc_month(r["t"]), month.group(1))

    def test_ignored_samples_are_skipped_by_readers(self):
        for m in [m for m in manifest() if m["kind"] == "ignored"]:
            with self.subTest(m["path"]):
                path = SAMPLES / m["path"]
                self.assertTrue(F.is_ignored_name(path.name))
                suffix = ".jsonl" if path.name.endswith(".jsonl") else ".json"
                self.assertNotIn(path, F.list_files(path.parent, (suffix,)))

    def test_sqlite_samples(self):
        for m in [m for m in manifest() if m["kind"] == "sql"]:
            with self.subTest(m["path"]):
                con = sqlite3.connect(":memory:")
                try:
                    con.executescript((SCHEMAS / m["schema"]).read_text("utf-8"))
                    con.executescript((SAMPLES / m["path"]).read_text("utf-8"))
                    self.assertEqual(con.execute("PRAGMA user_version").fetchone()[0], 1)
                    for table, n in m["counts"].items():
                        self.assertEqual(con.execute(f"SELECT count(*) FROM {table}").fetchone()[0], n, table)
                    tables = {r[0] for r in con.execute("SELECT name FROM sqlite_master WHERE type='table'")}
                    for table in tables & {"photos", "tombstones", "files"}:
                        cols = [r[1] for r in con.execute(f"PRAGMA table_info({table})")]
                        if "sha1" in cols:
                            bad = con.execute(f"SELECT count(*) FROM {table} WHERE sha1 IS NOT NULL AND length(sha1) != 20")
                            self.assertEqual(bad.fetchone()[0], 0)
                finally:
                    con.close()


class CheckerCatchesBreakageTest(unittest.TestCase):
    """The contract tests are only worth something if broken files fail them."""

    def first_record(self, rel):
        return next(F.iter_jsonl(SAMPLES / rel))[0]

    def assertInvalid(self, obj, ref):
        self.assertNotEqual(REGISTRY.errors(obj, ref), [], obj)

    def test_missing_required_fields(self):
        for m in [m for m in manifest() if m["kind"] in ("json", "jsonl")]:
            path = SAMPLES / m["path"]
            obj = self.first_record(m["path"]) if m["kind"] == "jsonl" else json.loads(path.read_text("utf-8"))
            schema, _ = REGISTRY.resolve(schema_ref(m["schema"]), "")
            for field in schema.get("required", []):
                broken = copy.deepcopy(obj)
                del broken[field]
                with self.subTest(m["path"], field=field):
                    self.assertInvalid(broken, schema_ref(m["schema"]))

    def test_conditional_and_type_rules(self):
        ledger = self.first_record("FlickrSync/shared/ledger/c7f3a1/2025-11.jsonl")
        done = dict(ledger, e="done")
        self.assertInvalid(done, "ledger-line.schema.json#")  # done needs id
        self.assertInvalid(dict(done, id=53201876543), "ledger-line.schema.json#")  # IDs are strings
        self.assertInvalid(dict(ledger, e="match", id="1"), "ledger-line.schema.json#")  # match needs how
        self.assertInvalid(dict(ledger, e="fail"), "ledger-line.schema.json#")  # fail needs err
        self.assertInvalid(dict(ledger, sha1=ledger["sha1"].upper()), "ledger-line.schema.json#")
        self.assertInvalid(dict(ledger, path="2024\\Fall\\x.jpg"), "ledger-line.schema.json#")
        self.assertInvalid(dict(ledger, size=True), "ledger-line.schema.json#")
        self.assertInvalid(dict(ledger, v=2), "ledger-line.schema.json#")

        decision = {"v": 1, "t": 1, "e": "same", "computer": "c7f3a1", "sha1": ledger["sha1"]}
        self.assertInvalid(decision, "decision-line.schema.json#")
        forget = {"v": 1, "t": 1, "e": "forget_computer", "computer": "c7f3a1"}
        self.assertInvalid(forget, "decision-line.schema.json#")  # v1.4: the hidden computer is in 'forget'
        self.assertEqual(REGISTRY.errors(dict(forget, forget="a0b1c2"), "decision-line.schema.json#"), [])
        for state in ["pending", "denied", "expired"]:
            self.assertEqual(REGISTRY.errors({"state": state}, "api.schema.json#/$defs/pair_poll_response"), [])
        self.assertInvalid({"state": "maybe"}, "api.schema.json#/$defs/pair_poll_response")

        app = json.loads((SAMPLES / "CedarwoodApps/FlickrOrganizer/app.json").read_text("utf-8"))
        del app["account_nsid"]
        self.assertInvalid(app, "app.schema.json#")
        self.assertInvalid(dict(app, app="Flickr Organizer"), "app.schema.json#")

        edited = {"v": 1, "t": 1, "id": "1", "field": "taken", "old": "2024:10:03 09:12:44", "new": "2024-10-03 15:12:44"}
        self.assertInvalid(edited, "edited-line.schema.json#")

        self.assertInvalid({"v": 1, "app": "X", "updated_t": 1, "busy_vols": "5A1B"}, "status.schema.json#")
        self.assertInvalid({"results": [{"i": 0, "state": "on_flickr"}]}, "api.schema.json#/$defs/lookup_response")
        self.assertInvalid({"results": [{"i": 0, "state": "skipped", "reason": "bored"}]}, "api.schema.json#/$defs/lookup_response")
        # v1.5: a skipped possible match names its candidates
        self.assertInvalid({"results": [{"i": 0, "state": "skipped", "reason": "possible_match"}]},
                           "api.schema.json#/$defs/lookup_response")
        self.assertInvalid({"results": [{"i": 0, "state": "skipped", "reason": "possible_match", "flickr_ids": []}]},
                           "api.schema.json#/$defs/lookup_response")
        self.assertInvalid({"state": "approved"}, "api.schema.json#/$defs/pair_poll_response")
        self.assertInvalid({"cursor": "c_1"}, "api.schema.json#/$defs/changes_response")
        fr = {"vol": "V", "path": "a.jpg", "size": 1, "mtime": 1}
        self.assertInvalid({"files": [fr] * 1001}, "api.schema.json#/$defs/lookup_request")
        self.assertEqual(REGISTRY.errors({"files": [fr] * 1000}, "api.schema.json#/$defs/lookup_request"), [])
        self.assertInvalid({"files": [fr] * 5001}, "api.schema.json#/$defs/uploads_request")


if __name__ == "__main__":
    unittest.main()
