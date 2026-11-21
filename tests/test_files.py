"""cedarwoodcommon.files: atomic writes, append-only lines and the safe-reading rules."""
import gzip
import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import support  # noqa: F401  (makes the repository importable)
from cedarwoodcommon import files as F


class TempDirTest(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self._tmp.name)

    def tearDown(self):
        self._tmp.cleanup()

    def leftovers(self):
        return [p.name for p in self.dir.rglob("*") if p.is_file() and ".tmp" in p.name]


class NamesTest(unittest.TestCase):
    def test_ignored_names_follow_the_spec(self):
        for name in ["a [Conflict].jsonl", "c7f3a1 (1).json", "x.jsonl.tmp", "~lock.json", "~c.json.ab12.tmp"]:
            self.assertTrue(F.is_ignored_name(name), name)
        for name in ["c7f3a1.json", "2026-11.jsonl", "2026-07.jsonl.gz", "deleted-laptop-2026-11.jsonl"]:
            self.assertFalse(F.is_ignored_name(name), name)

    def test_logical_name(self):
        self.assertEqual(F.logical_name("2026-07.jsonl.gz"), "2026-07.jsonl")
        self.assertEqual(F.logical_name("2026-07.jsonl"), "2026-07.jsonl")


class AtomicWriteTest(TempDirTest):
    def test_writes_creates_parents_and_leaves_no_temp(self):
        p = self.dir / "a" / "b" / "c.json"
        F.atomic_write_json(p, {"v": 1, "name": "Café"})
        self.assertEqual(p.read_bytes(), '{"v":1,"name":"Café"}\n'.encode())
        self.assertEqual(self.leftovers(), [])

    def test_replaces_existing(self):
        p = self.dir / "c.json"
        F.atomic_write_json(p, {"v": 1, "n": 1})
        F.atomic_write_json(p, {"v": 1, "n": 2})
        self.assertEqual(json.loads(p.read_text("utf-8"))["n"], 2)

    def test_failure_keeps_old_file_and_removes_temp(self):
        p = self.dir / "c.json"
        F.atomic_write_json(p, {"v": 1, "n": 1})
        with self.assertRaises(RuntimeError):
            with F.atomic_writer(p) as f:
                f.write(b"half")
                raise RuntimeError("crash")
        self.assertEqual(json.loads(p.read_text("utf-8"))["n"], 1)
        self.assertEqual(self.leftovers(), [])

    def test_temp_names_are_ignored_by_readers(self):
        p = self.dir / "c.json"
        seen = []
        real_replace = os.replace

        def spy(src, dst):
            seen.append(Path(src).name)
            real_replace(src, dst)

        with mock.patch("cedarwoodcommon.files.os.replace", spy):
            F.atomic_write_json(p, {"v": 1})
        self.assertTrue(F.is_ignored_name(seen[0]))

    def test_replace_retries_while_target_is_briefly_locked(self):
        p = self.dir / "c.json"
        calls = {"n": 0}
        real_replace = os.replace

        def flaky(src, dst):
            calls["n"] += 1
            if calls["n"] < 3:
                raise PermissionError("in use")
            real_replace(src, dst)

        with mock.patch("cedarwoodcommon.files.os.replace", flaky), mock.patch("cedarwoodcommon.files.time.sleep"):
            F.atomic_write_json(p, {"v": 1})
        self.assertEqual(calls["n"], 3)
        self.assertTrue(p.exists())

    def test_write_if_changed(self):
        p = self.dir / "hb.json"
        self.assertTrue(F.write_json_if_changed(p, {"v": 1, "s": "running"}))
        before = p.stat().st_mtime_ns
        self.assertFalse(F.write_json_if_changed(p, {"v": 1, "s": "running"}))
        self.assertEqual(p.stat().st_mtime_ns, before)
        self.assertTrue(F.write_json_if_changed(p, {"v": 1, "s": "idle"}))

    def test_rejects_nan(self):
        with self.assertRaises(ValueError):
            F.atomic_write_json(self.dir / "x.json", {"v": 1, "n": float("nan")})


class AppendTest(TempDirTest):
    def test_appends_lines(self):
        p = self.dir / "l" / "2026-11.jsonl"
        F.append_jsonl(p, {"v": 1, "n": 1})
        F.append_jsonl(p, [{"v": 1, "n": 2}, {"v": 1, "n": 3}])
        self.assertEqual(p.read_bytes(), b'{"v":1,"n":1}\n{"v":1,"n":2}\n{"v":1,"n":3}\n')

    def test_requires_integer_v(self):
        p = self.dir / "x.jsonl"
        for bad in [{"n": 1}, {"v": "1"}, {"v": True}]:
            with self.assertRaises(ValueError):
                F.append_jsonl(p, bad)
        self.assertFalse(p.exists())

    def test_cut_short_line_is_isolated(self):
        p = self.dir / "x.jsonl"
        p.write_bytes(b'{"v":1,"n":1}\n{"v":1,"n":')  # crash mid-write
        F.append_jsonl(p, {"v": 1, "n": 2})
        stats = F.ReadStats()
        got = [r["n"] for r, _ in F.iter_jsonl(p, stats=stats)]
        self.assertEqual(got, [1, 2])
        self.assertEqual(stats.invalid, 1)

    def test_newlines_inside_values_stay_on_one_line(self):
        p = self.dir / "x.jsonl"
        F.append_jsonl(p, {"v": 1, "err": "line1\nline2"})
        self.assertEqual(p.read_bytes().count(b"\n"), 1)


class ReadTest(TempDirTest):
    def write(self, name, data: bytes) -> Path:
        p = self.dir / name
        p.write_bytes(data)
        return p

    def test_incremental_reading_with_partial_last_line(self):
        p = self.write("a.jsonl", b'{"v":1,"n":1}\n{"v":1,"n":2}\n{"v":1,"n"')
        cur = F.JsonlCursor()
        self.assertEqual([r["n"] for r in cur.read(p)], [1, 2])
        self.assertEqual(cur.offset, 28)
        self.assertEqual(cur.read_all(p), [])  # still partial
        with open(p, "ab") as f:
            f.write(b':3}\n{"v":1,"n":4}\n')
        self.assertEqual([r["n"] for r in cur.read(p)], [3, 4])
        self.assertEqual(cur.offset, p.stat().st_size)
        self.assertEqual(cur.stats.records, 4)

    def test_cursor_limit_and_resume(self):
        p = self.write("a.jsonl", b"".join(b'{"v":1,"n":%d}\n' % i for i in range(5)))
        cur = F.JsonlCursor()
        self.assertEqual([r["n"] for r in cur.read(p, limit=2)], [0, 1])
        resumed = F.JsonlCursor(cur.offset)
        self.assertEqual([r["n"] for r in resumed.read(p)], [2, 3, 4])

    def test_skips_and_counts_bad_lines(self):
        p = self.write("a.jsonl", b"\n".join([
            b'{"v":1,"n":1}',
            b"not json",
            b"[1,2]",
            b'{"n":"no v"}',
            b'{"v":true}',
            b'{"v":0}',
            b'{"v":2,"n":"future"}',
            b'\xff\xfe bad utf8',
            b'{"v":1,"n":2,"unknown":{"deep":[1]}}',
        ]) + b"\n")
        stats = F.ReadStats()
        got = [r["n"] for r, _ in F.iter_jsonl(p, stats=stats)]
        self.assertEqual(got, [1, 2])
        self.assertEqual((stats.records, stats.invalid, stats.newer), (2, 6, 1))

    def test_max_v_accepts_known_newer_versions(self):
        p = self.write("a.jsonl", b'{"v":2,"n":1}\n')
        self.assertEqual(len(list(F.iter_jsonl(p, max_v=2))), 1)

    def test_bom_and_crlf_tolerated(self):
        p = self.write("a.jsonl", b'\xef\xbb\xbf{"v":1,"n":1}\r\n{"v":1,"n":2}\r\n')
        self.assertEqual([r["n"] for r, _ in F.iter_jsonl(p)], [1, 2])

    def test_overlong_line_skipped_without_loading_it(self):
        long = b'{"v":1,"pad":"' + b"x" * 5000 + b'"}\n'
        p = self.write("a.jsonl", long + b'{"v":1,"n":2}\n')
        stats = F.ReadStats()
        got = [(r["n"], end) for r, end in F.iter_jsonl(p, stats=stats, max_line=1000)]
        self.assertEqual(got, [(2, p.stat().st_size)])
        self.assertEqual(stats.invalid, 1)

    def test_overlong_partial_line_waits(self):
        p = self.write("a.jsonl", b'{"v":1,"n":1}\n' + b"x" * 3000)
        cur = F.JsonlCursor()
        cur_lines = list(F.iter_jsonl(p, max_line=1000, stats=cur.stats))
        self.assertEqual(len(cur_lines), 1)
        self.assertEqual(cur_lines[0][1], 14)

    def test_missing_file_yields_nothing(self):
        self.assertEqual(list(F.iter_jsonl(self.dir / "nope.jsonl")), [])

    def test_locked_file_yields_nothing_and_keeps_position(self):
        p = self.write("a.jsonl", b'{"v":1,"n":1}\n')
        cur = F.JsonlCursor(0)
        with mock.patch("builtins.open", side_effect=PermissionError("locked")):
            self.assertEqual(cur.read_all(p), [])
        self.assertTrue(cur.stats.unreadable)
        self.assertEqual(cur.offset, 0)
        self.assertEqual(len(cur.read_all(p)), 1)

    def test_shrunk_file_restarts(self):
        p = self.write("a.jsonl", b'{"v":1,"n":1}\n')
        stats = F.ReadStats()
        got = list(F.iter_jsonl(p, 999, stats=stats))
        self.assertEqual(len(got), 1)
        self.assertTrue(stats.reset)

    def test_offset_carries_over_to_gzipped_month_file(self):
        p = self.write("2026-07.jsonl", b'{"v":1,"n":1}\n{"v":1,"n":2}\n')
        cur = F.JsonlCursor()
        cur.read_all(p, limit=1)
        with open(p, "ab") as f:
            f.write(b'{"v":1,"n":3}\n')
        gz = F.gzip_file(p)
        self.assertFalse(p.exists())
        self.assertEqual(gz.name, "2026-07.jsonl.gz")
        self.assertEqual([r["n"] for r in cur.read(gz)], [2, 3])
        self.assertEqual(self.leftovers(), [])

    def test_gzip_is_deterministic(self):
        a = self.write("a.jsonl", b'{"v":1}\n')
        b = self.write("b.jsonl", b'{"v":1}\n')
        self.assertEqual(F.gzip_file(a).read_bytes(), F.gzip_file(b).read_bytes())

    def test_truncated_gzip_is_reported_not_raised(self):
        data = gzip.compress(b"".join(b'{"v":1,"n":%d}\n' % i for i in range(2000)))
        p = self.write("2026-01.jsonl.gz", data[: len(data) // 2])
        stats = F.ReadStats()
        got = list(F.iter_jsonl(p, stats=stats))
        self.assertTrue(stats.damaged)
        self.assertLess(len(got), 2000)

    def test_gunzip(self):
        src = self.write("s.jsonl", b'{"v":1}\n')
        gz = F.gzip_file(src)
        F.gunzip_file(gz, self.dir / "out" / "s.jsonl")
        self.assertEqual((self.dir / "out" / "s.jsonl").read_bytes(), b'{"v":1}\n')


class ListFilesTest(TempDirTest):
    def test_skips_ignored_and_prefers_plain_over_gz(self):
        for name in ["2026-08.jsonl", "2026-07.jsonl", "2026-07.jsonl.gz", "2026-06.jsonl.gz",
                     "2026-08 [Conflict].jsonl", "2026-08 (1).jsonl", "~x.jsonl", "a.json", "notes.txt"]:
            (self.dir / name).write_bytes(b"")
        (self.dir / "sub.jsonl").mkdir()
        names = [p.name for p in F.list_files(self.dir)]
        self.assertEqual(names, ["2026-06.jsonl.gz", "2026-07.jsonl", "2026-08.jsonl"])
        self.assertEqual([p.name for p in F.list_files(self.dir, (".json",))], ["a.json"])

    def test_missing_dir(self):
        self.assertEqual(F.list_files(self.dir / "nope"), [])


class ReadJsonTest(TempDirTest):
    def test_statuses(self):
        ok = self.dir / "ok.json"
        ok.write_bytes(b'{"v":1,"a":1}\n')
        self.assertEqual(F.read_json(ok), ({"v": 1, "a": 1}, F.JSON_OK))
        self.assertEqual(F.read_json(self.dir / "missing.json"), (None, F.JSON_MISSING))
        for data in [b"", b"{", b"[]", b'{"a":1}', b'{"v":1}{"v":1}']:
            bad = self.dir / "bad.json"
            bad.write_bytes(data)
            self.assertEqual(F.read_json(bad)[1], F.JSON_INVALID, data)
        newer = self.dir / "newer.json"
        newer.write_bytes(b'{"v":2}')
        self.assertEqual(F.read_json(newer), (None, F.JSON_NEWER))
        self.assertEqual(F.read_json(self.dir)[1], F.JSON_INVALID)

    def test_locked_file_is_unreadable_not_an_error(self):
        p = self.dir / "hb.json"
        p.write_bytes(b'{"v":1}')
        with mock.patch("builtins.open", side_effect=PermissionError("locked")):
            self.assertEqual(F.read_json(p), (None, F.JSON_UNREADABLE))

    def test_too_large(self):
        p = self.dir / "big.json"
        p.write_bytes(b'{"v":1,"pad":"' + b"x" * 100 + b'"}')
        with mock.patch.object(F, "MAX_JSON_FILE_BYTES", 50):
            self.assertEqual(F.read_json(p)[1], F.JSON_INVALID)


class EncodingTest(unittest.TestCase):
    def test_taken_round_trip(self):
        for text, secs in [("1970-01-01 00:00:00", 0), ("2019-06-02 14:03:11", 1559484191),
                           ("1969-12-31 23:59:59", -1), ("1901-05-01 08:00:00", None), ("2099-12-31 23:59:59", None)]:
            n = F.taken_to_seconds(text)
            if secs is not None:
                self.assertEqual(n, secs)
            self.assertEqual(F.seconds_to_taken(n), text)

    def test_taken_rejects_other_forms(self):
        for bad in ["2019:06:02 14:03:11", "2019-06-02T14:03:11", "2019-06-02", "2019-13-01 00:00:00", " 2019-06-02 14:03:11"]:
            with self.assertRaises(ValueError):
                F.taken_to_seconds(bad)

    def test_sha1(self):
        h = "3f786850e387550fdab836ed7e6dc881de23001b"
        self.assertEqual(F.sha1_to_hex(F.hex_to_sha1(h)), h)
        for bad in [h.upper(), h[:-1], h + "0", "g" * 40]:
            with self.assertRaises(ValueError):
                F.hex_to_sha1(bad)
        with self.assertRaises(ValueError):
            F.sha1_to_hex(b"short")

    def test_utc_month(self):
        self.assertEqual(F.utc_month(1763740800), "2025-11")
        self.assertEqual(F.utc_month(0), "1970-01")


if __name__ == "__main__":
    unittest.main()
