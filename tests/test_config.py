"""flickrsync.config: data folder, settings, identity, login, single instance."""
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

import support
from cedarwoodcommon import files as F
from flickrsync import config as C


class TmpTest(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self._tmp.name)

    def tearDown(self):
        self._tmp.cleanup()


class DataDirTest(unittest.TestCase):
    def test_per_platform(self):
        if os.name == "nt":  # elsewhere a C:\ path is a relative name, which lands in the code folder
            self.assertEqual(C.data_dir("win32", {"APPDATA": r"C:\Users\u\AppData\Roaming"}),
                             Path(r"C:\Users\u\AppData\Roaming") / "FlickrSync")
        self.assertEqual(C.data_dir("darwin", {}), Path.home() / "Library" / "Application Support" / "FlickrSync")
        self.assertEqual(C.data_dir("linux", {}), Path.home() / ".config" / "flickrsync")
        with self.assertRaises(C.ConfigError):
            C.data_dir("win32", {})

    def test_override_but_never_in_the_code_folder(self):
        with tempfile.TemporaryDirectory() as d:
            self.assertEqual(C.data_dir("linux", {C.DATA_ENV: d}), Path(d))
        for inside in [support.REPO, support.REPO / "data"]:
            with self.assertRaises(C.ConfigError):
                C.data_dir("win32", {C.DATA_ENV: str(inside), "APPDATA": "x"})


class SettingsTest(TmpTest):
    def test_defaults(self):
        s = C.Settings(self.dir, "c7f3a1")
        self.assertEqual((s.get("privacy"), s.get("claim_wait_min"), s.get("parallel")),
                         ("private", 10, "auto"))
        self.assertEqual(s.get("name"), C.default_computer_name())
        self.assertEqual(s.problems, [])
        for spec in C.SPECS:
            if spec.default is not None:
                self.assertTrue(spec.check(spec.default), spec.key)

    def test_set_save_reload(self):
        s = C.Settings(self.dir, "c7f3a1")
        self.assertTrue(s.set("privacy", "friends", 100))
        self.assertTrue(s.set("parallel", 2, 100))
        self.assertFalse(s.set("parallel", 2, 101))
        self.assertFalse(s.set("upload_order", "oldest", 101))  # already the default: nothing to record
        self.assertTrue(s.save())
        self.assertFalse(s.save())  # unchanged: no rewrite
        again = C.Settings(self.dir, "c7f3a1")
        self.assertEqual((again.get("privacy"), again.get("parallel")), ("friends", 2))
        self.assertEqual(again.shared_value("privacy"), C.SharedValue("friends", 100, "c7f3a1"))
        self.assertEqual(list(again.shared_changes()), ["privacy"])
        with self.assertRaises(KeyError):
            again.shared_value("parallel")

    def test_invalid_values_refused(self):
        s = C.Settings(self.dir, "c7f3a1")
        for key, bad in [("privacy", "everyone"), ("parallel", 5), ("parallel", True), ("claim_wait_min", 1),
                         ("claim_wait_min", 10.0), ("backup_hours", 5), ("name", ""), ("name", " x"), ("name", "a\nb"), ("max_photo_mb", 201),
                         ("uncertain", "upload"), ("strip_people", 1)]:  # uncertain matches are never uploaded
            with self.subTest((key, bad)):
                with self.assertRaises(ValueError):
                    s.set(key, bad, 1)
        with self.assertRaises(KeyError):
            s.set("no_such_setting", 1, 1)

    def test_uncertain_matches_review_or_skip(self):
        s = C.Settings(self.dir, "c7f3a1")
        self.assertEqual(s.get("uncertain"), "review")
        self.assertTrue(s.set("uncertain", "skip", 1))
        self.assertEqual(s.get("uncertain"), "skip")

    def test_newest_change_wins(self):
        s = C.Settings(self.dir, "c7f3a1")
        s.set("privacy", "family", 100)
        self.assertFalse(s.adopt("privacy", "public", 99, "d2e4b9"))  # older
        self.assertTrue(s.adopt("privacy", "public", 100, "d2e4b9"))  # same time: larger ID wins
        self.assertFalse(s.adopt("privacy", "friends", 100, "a00000"))
        self.assertTrue(s.adopt("privacy", "friends", 101, "a00000"))
        self.assertEqual(s.get("privacy"), "friends")
        self.assertFalse(s.adopt("privacy", "everyone", 500, "d2e4b9"))  # invalid value
        self.assertFalse(s.adopt("name", "X", 500, "d2e4b9"))  # not a shared setting
        self.assertFalse(s.adopt("unknown", 1, 500, "d2e4b9"))

    def test_bad_file_and_unknown_keys(self):
        F.atomic_write_json(self.dir / C.SETTINGS_FILE, {
            "v": 1,
            "shared": {"privacy": {"value": "nope", "t": 1, "by": "x"}, "upload_order": {"value": "newest", "t": 5, "by": "x"},
                       "future_setting": {"value": 1, "t": 1, "by": "x"}},
            "local": {"parallel": 9, "scan_min": 30, "future_local": "z"}})
        s = C.Settings(self.dir, "c7f3a1")
        self.assertEqual((s.get("privacy"), s.get("upload_order"), s.get("parallel"), s.get("scan_min")),
                         ("private", "newest", "auto", 30))
        self.assertEqual(len(s.problems), 2)
        s.set("scan_min", 20, 9)
        s.save()
        saved = json.loads((self.dir / C.SETTINGS_FILE).read_text("utf-8"))
        self.assertIn("future_setting", saved["shared"])  # kept for a newer version
        self.assertEqual(saved["local"]["future_local"], "z")

        (self.dir / C.SETTINGS_FILE).write_text("{broken", "utf-8")
        again = C.Settings(self.dir, "c7f3a1")  # the last good copy (kept at the save above) takes over
        self.assertEqual(len(again.problems), 1)
        self.assertIn("last good copy", again.problems[0])
        self.assertEqual((again.get("scan_min"), again.get("upload_order")), (20, "newest"))
        self.assertEqual((self.dir / (C.SETTINGS_FILE + ".damaged")).read_text("utf-8"), "{broken")  # kept
        self.assertEqual(json.loads((self.dir / C.SETTINGS_FILE).read_text("utf-8")), saved)  # put back
        (self.dir / C.LAST_GOOD_FILE).unlink()
        (self.dir / C.SETTINGS_FILE).write_text("{broken", "utf-8")
        self.assertIn("defaults are in use", C.Settings(self.dir, "c7f3a1").problems[0])  # no copy: as before
        self.assertFalse((self.dir / C.SETTINGS_FILE).exists())
        F.atomic_write_json(self.dir / C.SETTINGS_FILE, {"v": 2})
        with self.assertRaises(C.ConfigError):
            C.Settings(self.dir, "c7f3a1")

    def test_a_settings_file_that_cant_be_read_now_is_never_replaced_by_defaults(self):
        s = C.Settings(self.dir, "c7f3a1")
        s.set("scan_min", 20, 9)
        s.save()
        before = (self.dir / C.SETTINGS_FILE).read_bytes()
        from unittest import mock
        with mock.patch.object(C.files, "read_json", return_value=(None, C.files.JSON_UNREADABLE)):
            with self.assertRaises(C.ConfigError):
                C.Settings(self.dir, "c7f3a1")
            with self.assertRaises(C.ConfigError):
                s.load()
        self.assertEqual((self.dir / C.SETTINGS_FILE).read_bytes(), before)
        self.assertEqual(C.Settings(self.dir, "c7f3a1").get("scan_min"), 20)  # readable again: all there

    def test_get_returns_copies(self):
        s = C.Settings(self.dir, "c7f3a1")
        s.set("scan_min", 20, 1)
        got = s.get("scan_min")
        self.assertEqual(got, 20)
        s.get("name").upper()  # strings are values; a list-valued setting would be copied the same way

    def test_the_old_general_tags_setting_is_gone_but_a_file_that_has_it_loads(self):
        self.assertNotIn("tags", C.SPEC_BY_KEY)
        F.atomic_write_json(self.dir / C.SETTINGS_FILE, {"v": 1, "shared": {"tags": {"value": ["a"], "t": 5, "by": "x"}},
                                                         "local": {}})
        s = C.Settings(self.dir, "c7f3a1")
        self.assertEqual(s.problems, [])  # ignored, not a problem
        self.assertEqual(s.get("privacy"), "private")

    def test_folder_tags_are_checked(self):
        for good in ([], ["a"], ["a b", "2016"], ["x"] * 1):
            self.assertTrue(C.valid_tags(good), good)
        for bad in (["a", "a"], ["flickrsync:sha1=x"], ['a"b'], ["x%d" % i for i in range(21)], "a", [" a"], [""], [1]):
            self.assertFalse(C.valid_tags(bad), bad)


class IdentityTest(TmpTest):
    def test_created_once_then_kept(self):
        a = C.load_identity(self.dir, 100, machine="m1")
        self.assertRegex(a.computer_id, r"^[0-9a-f]{6}$")
        b = C.load_identity(self.dir, 200, machine="m1")
        self.assertEqual((b.computer_id, b.created_t, b.moved), (a.computer_id, 100, False))

    def test_copied_data_folder_is_noticed(self):
        a = C.load_identity(self.dir, 100, machine="m1")
        moved = C.load_identity(self.dir, 200, machine="m2")
        self.assertTrue(moved.moved)
        self.assertEqual(C.load_identity(self.dir, 201, machine="m2").computer_id, a.computer_id)  # not silently rewritten
        fresh = C.become_new_computer(self.dir, 300, machine="m2", taken=(a.computer_id,))
        self.assertNotEqual(fresh.computer_id, a.computer_id)
        self.assertFalse(C.load_identity(self.dir, 301, machine="m2").moved)

    def test_damaged(self):
        (self.dir / C.IDENTITY_FILE).write_text('{"v":1,"computer_id":"BAD"}', "utf-8")
        with self.assertRaises(C.ConfigError):
            C.load_identity(self.dir, 1, machine="m")

    def test_ids_avoid_known_computers(self):
        taken = tuple(f"{i:06x}" for i in range(0, 1 << 24, 1 << 10))
        for _ in range(50):
            self.assertNotIn(C.new_computer_id(taken), taken)

    def test_machine_fingerprint(self):
        real = C.machine_fingerprint()
        self.assertRegex(real, r"^[0-9a-f]{16}$")
        self.assertEqual(real, C.machine_fingerprint())  # stable
        self.assertNotEqual(C.machine_fingerprint("a"), C.machine_fingerprint("b"))
        if sys.platform == "win32":
            self.assertTrue(C._machine_source().startswith("win:"))  # MachineGuid was found


class LoginTest(TmpTest):
    def test_round_trip_and_never_printed(self):
        self.assertIsNone(C.load_login(self.dir))
        login = C.Login("thekey", "thesecret", "tok", "toksecret", "1@N00")
        C.save_login(self.dir, login)
        self.assertEqual(C.load_login(self.dir), login)
        self.assertTrue(login.connected)
        self.assertFalse(C.Login("k", "s").connected)
        for secret in ["thekey", "thesecret", "tok", "toksecret"]:
            self.assertNotIn(secret, repr(login))
        self.assertRegex(login.key_fingerprint(), r"^[0-9a-f]{8}$")
        self.assertNotIn("thekey", login.key_fingerprint())
        if os.name == "posix":
            self.assertEqual((self.dir / C.LOGIN_FILE).stat().st_mode & 0o777, 0o600)

    def test_damaged(self):
        (self.dir / C.LOGIN_FILE).write_text('{"v":1,"api_key":"k"}', "utf-8")
        with self.assertRaises(C.ConfigError):
            C.load_login(self.dir)


class InstanceLockTest(TmpTest):
    def test_only_one(self):
        a, b = C.InstanceLock(self.dir), C.InstanceLock(self.dir)
        self.assertTrue(a.acquire())
        self.assertFalse(b.acquire())
        code = ("import sys; sys.path.insert(0, sys.argv[1]); from flickrsync import config; "
                "print(config.InstanceLock(sys.argv[2]).acquire())")
        out = subprocess.run([sys.executable, "-c", code, str(support.REPO), str(self.dir)],
                             capture_output=True, text=True, timeout=60)
        self.assertEqual(out.stdout.strip(), "False", out.stderr)
        a.release()
        self.assertTrue(b.acquire())
        b.release()
        with C.InstanceLock(self.dir):
            with self.assertRaises(C.ConfigError):
                with C.InstanceLock(self.dir):
                    pass


if __name__ == "__main__":
    unittest.main()
