"""Step 9c-3: the Settings tab (flickrsync/settingstab.py and its routes), through real services and real HTTP."""
import sys
import unittest
from pathlib import Path
from unittest import mock

import support  # noqa: F401  (makes the repository importable)

from test_backuptab import TabData
from test_services import NOW

from flickrsync import autostart as auto
from flickrsync import config, settingstab


class SettingsData(TabData):
    def setUp(self):
        super().setUp()
        home = self.tmp / "fake-home"
        home.mkdir(exist_ok=True)
        # never the real start-at-login entry of the person running the tests
        self.svc.autostart = auto.Autostart(self.data, platform="win32", env={"APPDATA": str(home)}, home=home,
                                            interpreter=lambda: Path(sys.executable),
                                            runner=lambda argv, emit=None: 0)
        self.entry = self.svc.autostart.path_for(auto.WINDOWS)


class TestPage(SettingsData):
    def test_every_setting_has_a_value_and_a_shared_or_this_computer_tag(self):
        d = settingstab.page(self.svc, NOW)
        self.assertEqual(set(d["values"]), set(settingstab.EDITABLE))
        self.assertEqual(d["scopes"]["privacy"], "shared")
        self.assertEqual(d["scopes"]["speed_cap_kbs"], "local")
        self.assertEqual(d["scopes"]["name"], "local")
        self.assertEqual(d["values"]["parallel"], "auto")
        self.assertNotIn("tags", d["values"])  # tags belong to Upload once folders (decision #112)
        self.assertEqual(d["version"], self.svc.version)

    def test_the_upload_level_is_shown_only_while_something_uploads(self):
        self.assertIsNone(settingstab.page(self.svc, NOW)["parallel_now"])  # nothing is uploading
        up = mock.Mock()
        up.level_now.return_value = (3, 1139.6)
        self.svc.uploader = up
        self.assertEqual(settingstab.page(self.svc, NOW)["parallel_now"], {"level": 3, "per_hour": 1140})
        up.level_now.return_value = (2, None)
        self.assertEqual(settingstab.page(self.svc, NOW)["parallel_now"], {"level": 2, "per_hour": None})
        up.level_now.return_value = None
        self.assertIsNone(settingstab.page(self.svc, NOW)["parallel_now"])

    def test_where_other_apps_are_looked_for(self):
        folders = settingstab.page(self.svc, NOW)["app_folders"]
        self.assertEqual(folders["local"], str(self.svc.local_apps_root))
        self.assertEqual(folders["drive"], str(Path(self.svc.settings.get("drive_location")) / "CedarwoodApps"))

    def test_the_ranges_shown_agree_with_what_is_allowed(self):
        for key, (lo, hi) in settingstab.RANGES.items():
            spec = config.SPEC_BY_KEY[key]
            self.assertTrue(spec.check(lo) and spec.check(hi), key)
            self.assertFalse(spec.check(lo - 1) or spec.check(hi + 1), key)

    def test_the_backup_schedule_is_not_on_this_tab(self):
        self.assertFalse({"backup_hours", "backup_cap_mb", "backup_to_drive"} & set(settingstab.EDITABLE))

    def test_account_drive_and_package_sections(self):
        d = settingstab.page(self.svc, NOW)
        self.assertTrue(d["account"]["connected"])
        self.assertTrue(d["drive"]["reachable"])
        self.assertEqual(set(d["drive"]["subfolders"]), {"shared", "backups", "export", "drive-index"})
        self.assertEqual([x["what"] for x in d["drive"]["shares"]][:2], ["Upload history", "Upload claims"])
        self.assertEqual(d["package"]["state"], "none")
        self.assertFalse(d["package"]["available"])  # the library hasn't been read yet
        self.assertIn("library", d["package"]["why"])

    def test_the_page_itself_says_when_there_is_no_screen(self):
        self.svc.picker = mock.Mock(available=False)
        # both answers are patched: whether this machine has a screen differs (GitHub's Linux has none)
        with mock.patch.object(settingstab.pickfolder, "no_screen", return_value=False):
            self.assertFalse(settingstab.page(self.svc, NOW)["drive"]["no_screen"])
        with mock.patch.object(settingstab.pickfolder, "no_screen", return_value=True):
            self.assertTrue(settingstab.page(self.svc, NOW)["drive"]["no_screen"])

    def test_only_local_links_from_other_apps_are_shown(self):
        self.assertEqual(settingstab._safe_url("http://127.0.0.1:9000/x"), "http://127.0.0.1:9000/x")
        self.assertIsNone(settingstab._safe_url("http://example.org/x"))
        self.assertIsNone(settingstab._safe_url("javascript:alert(1)"))
        self.assertIsNone(settingstab._safe_url(None))

    def test_the_page_over_http(self):
        status, d = self.call("GET", "/api/settings")
        self.assertEqual((status, d["values"]["privacy"]), (200, "private"))


class TestSave(SettingsData):
    def test_changes_are_saved_to_the_file_and_shared_ones_are_marked_for_sharing(self):
        r = settingstab.save(self.svc, {"privacy": "friends", "speed_cap_kbs": 500,
                                        "name": "  Desk  ", "parallel": 3}, NOW)
        self.assertEqual(sorted(r["changed"]), ["name", "parallel", "privacy", "speed_cap_kbs"])
        again = config.Settings(self.svc.data, self.svc.settings.computer_id)
        self.assertEqual((again.get("privacy"), again.get("speed_cap_kbs"), again.get("name"),
                          again.get("parallel")), ("friends", 500, "Desk", 3))
        self.assertEqual(again.shared_value("privacy").t, NOW)

    def test_a_new_computer_name_reaches_the_uploader_without_a_rewire(self):
        up, claims, wired = self.svc.uploader, self.svc.claims, self.svc.uploader._rewires
        self.assertIsNotNone(up)
        self.assertNotEqual(up.name, "Desk")
        settingstab.save(self.svc, {"name": "Desk"}, NOW)
        self.assertEqual(up.name, "Desk")  # the tag on the next upload
        self.assertEqual((self.svc.claims, up._rewires), (claims, wired))  # claims were not settled again
        settingstab.save(self.svc, {"parallel": 2}, NOW)  # another setting leaves the name alone
        self.assertEqual(up.name, "Desk")

    def test_one_bad_value_saves_nothing(self):
        for bad in ({"privacy": "everyone"}, {"scan_min": 1}, {"scan_min": True}, {"tags": ["x"]},
                    {"name": ""}, {"parallel": 9}, {"claim_wait_min": "10"}):
            with self.assertRaises(settingstab.SettingsError, msg=bad):
                settingstab.save(self.svc, dict(bad, speed_cap_kbs=777), NOW)
        self.assertEqual(self.svc.settings.get("speed_cap_kbs"), 0)

    def test_only_this_tabs_settings_can_be_saved(self):
        for key in ("backup_hours", "max_photo_mb", "nonsense"):
            with self.assertRaises(settingstab.SettingsError):
                settingstab.save(self.svc, {key: 5}, NOW)
        with self.assertRaises(settingstab.SettingsError):
            settingstab.save(self.svc, {}, NOW)

    def test_the_google_drive_location_is_checked_made_ready_and_rewired(self):
        new = Path(self.data) / "other-drive"
        with self.assertRaises(settingstab.SettingsError):
            settingstab.save(self.svc, {"drive_location": str(new)}, NOW)  # not a folder
        new.mkdir()
        r = settingstab.save(self.svc, {"drive_location": str(new)}, NOW)
        self.assertEqual(r["changed"], ["drive_location"])
        for sub in ("shared", "backups", "export", "drive-index"):
            self.assertTrue((new / "FlickrSync" / sub).is_dir())
        self.assertEqual(self.svc.drive_folder, new / "FlickrSync")
        self.assertEqual(self.svc.shared, new / "FlickrSync" / "shared")

    def test_the_location_cannot_be_inside_the_code_folder(self):
        with self.assertRaises(settingstab.SettingsError):
            settingstab.save(self.svc, {"drive_location": str(config.CODE_DIR)}, NOW)

    def test_routes(self):
        self.assertEqual(self.call("POST", "/api/settings/save", {"values": {"upload_order": "newest"}})[0], 200)
        self.assertEqual(self.svc.settings.get("upload_order"), "newest")
        for body in ({}, {"values": []}, {"values": {"upload_order": "sideways"}}, {"values": {"nope": 1}},
                     {"values": {"upload_order": "oldest"}, "startup_kind": 5}):
            self.assertEqual(self.call("POST", "/api/settings/save", body)[0], 400, body)
        self.assertEqual(self.svc.settings.get("upload_order"), "newest")


class TestStartup(SettingsData):
    def test_it_is_turned_on_and_off_by_save_and_nothing_else_touches_it(self):
        self.assertFalse(self.entry.exists())
        settingstab.save(self.svc, {"speed_cap_kbs": 5}, NOW)
        self.assertFalse(self.entry.exists())
        r = settingstab.save(self.svc, {"start_at_login": True}, NOW)
        self.assertEqual(r["problems"], [])
        self.assertTrue(self.entry.exists())
        self.assertEqual(settingstab.page(self.svc, NOW)["startup"]["state"], auto.ON)
        self.assertTrue(self.svc.settings.get("start_at_login"))
        settingstab.save(self.svc, {"start_at_login": False}, NOW + 1)
        self.assertFalse(self.entry.exists())
        self.assertFalse(self.svc.settings.get("start_at_login"))

    def test_turning_it_off_that_fails_does_not_claim_it_is_off(self):
        settingstab.save(self.svc, {"start_at_login": True}, NOW)
        self.assertTrue(self.entry.exists())
        from unittest import mock
        with mock.patch.object(self.svc.autostart, "uninstall", return_value=auto.Result(False, "The file is in use.")):
            r = settingstab.save(self.svc, {"start_at_login": False}, NOW + 1)
        self.assertEqual(r["problems"], ["The file is in use."])
        self.assertTrue(self.entry.exists())
        self.assertTrue(self.svc.settings.get("start_at_login"))  # the entry is still there

    def test_a_file_that_is_not_ours_is_left_alone_and_reported(self):
        self.entry.parent.mkdir(parents=True, exist_ok=True)
        self.entry.write_text("someone else's file", encoding="utf-8")
        r = settingstab.save(self.svc, {"start_at_login": True}, NOW)
        self.assertTrue(r["problems"])
        self.assertEqual(self.entry.read_text(encoding="utf-8"), "someone else's file")
        self.assertFalse(self.svc.settings.get("start_at_login"))  # not claimed

    def test_fix_rewrites_an_out_of_date_entry(self):
        settingstab.save(self.svc, {"start_at_login": True}, NOW)
        self.svc.autostart.code_dir = Path(self.data)  # as if the FlickrSync folder had moved
        self.assertEqual(self.svc.autostart.status().state, auto.OUT_OF_DATE)
        self.svc.autostart.code_dir = config.CODE_DIR
        self.entry.write_bytes(self.entry.read_bytes() + b"\n' edited")
        self.assertEqual(self.svc.autostart.status().state, auto.OUT_OF_DATE)
        self.assertEqual(self.call("POST", "/api/settings/fix-startup")[0], 200)
        self.assertEqual(self.svc.autostart.status().state, auto.ON)


class TestDisconnect(SettingsData):
    def test_only_the_saved_login_is_removed_and_the_key_is_kept(self):
        before = config.load_login(self.svc.data)
        self.assertTrue(before.connected)
        self.assertTrue(settingstab.disconnect(self.svc))
        after = config.load_login(self.svc.data)
        self.assertEqual((after.api_key, after.api_secret), (before.api_key, before.api_secret))
        self.assertFalse(after.connected)
        self.assertIsNone(after.user_nsid)
        self.assertIsNone(self.svc.client)
        self.assertFalse(settingstab.page(self.svc, NOW)["account"]["connected"])

    def test_route(self):
        self.assertEqual(self.call("POST", "/api/settings/disconnect")[0], 200)
        self.assertEqual(self.call("POST", "/api/settings/disconnect")[0], 200)  # a key without a login is still removable
        (Path(self.data) / config.LOGIN_FILE).unlink()
        self.svc.rewire()
        self.assertEqual(self.call("POST", "/api/settings/disconnect")[0], 409)


class TestPackage(SettingsData):
    def test_a_package_is_not_made_before_the_library_is_read(self):
        status, body = self.call("POST", "/api/settings/make-package")
        self.assertEqual(status, 409)
        self.assertIn("library", body["error"])

    def test_make_and_remove(self):
        self.svc.catalog.set_meta("full_read_t", NOW)
        self.assertTrue(self.svc.catalog.ready)
        status, body = self.call("POST", "/api/settings/make-package")
        self.assertEqual((status, body["ok"]), (200, True))
        pkg = settingstab.page(self.svc, int(self.svc.clock()))["package"]
        self.assertEqual(pkg["state"], "ready")
        self.assertGreater(pkg["size"], 0)
        self.assertEqual(self.call("POST", "/api/settings/remove-package")[0], 200)
        self.assertEqual(settingstab.page(self.svc, int(self.svc.clock()))["package"]["state"], "none")
        self.assertEqual(self.call("POST", "/api/settings/remove-package")[0], 409)


if __name__ == "__main__":
    unittest.main()
