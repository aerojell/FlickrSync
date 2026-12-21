"""flickrsync.setupcheck: the ten steps, the fixed HEIC install, the Google Drive test, the health and final checks."""
import os
import sys
import tempfile
import threading
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

import support  # noqa: F401
from flickrsync import config
from flickrsync import drivecheck
from flickrsync import setupcheck as SC
from flickrsync import shared as S
from flickrsync.setupcheck import (ANOTHER, DONE, FAIL, FIRST, NEEDS, NOT_RUN, OK, OPTIONAL, RUNNING, SKIPPED, WAITING,
                                   WARN, Check, Facts, SetupState)

NOW = 1_800_000_000


class Tmp(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self._tmp.name)
        self.data = self.dir / "data"
        self.data.mkdir()
        self.addCleanup(self._tmp.cleanup)


def peer(cid, name="Laptop", t=NOW - 30, nsid="12345678@N00", **kw):
    rec = {"v": 1, "id": cid, "name": name, "last_seen_t": t, "status": "running", "app_version": "0.1.0"}
    if nsid:
        rec["account_nsid"] = nsid
    rec.update(kw)
    return S.parse_peer(rec)


# ------------------------------------------------------------------------------------------- setup.json


class StateTest(Tmp):
    def test_round_trip_and_junk(self):
        st = SetupState(FIRST, {"t": 1, "ok": True}, None, {"t": 2, "failed": [3]})
        self.assertTrue(st.save(self.data))
        self.assertFalse(st.save(self.data))  # unchanged: not rewritten
        back = SetupState.load(self.data)
        self.assertEqual((back.path, back.drive_test, back.final_check, back.health), (FIRST, {"t": 1, "ok": True}, None,
                                                                                      {"t": 2, "failed": [3]}))
        (self.data / SC.SETUP_FILE).write_text('{"v":1,"path":"sideways","drive_test":[1],"health":"x"}')
        junk = SetupState.load(self.data)
        self.assertEqual((junk.path, junk.drive_test, junk.health), (None, None, None))
        (self.data / SC.SETUP_FILE).write_text("not json")
        self.assertIsNone(SetupState.load(self.data).path)

    def test_missing_file_is_a_fresh_state(self):
        self.assertEqual(SetupState.load(self.data), SetupState())


# ------------------------------------------------------------------------------------------- the ten steps


def ready_facts(**kw):
    f = Facts(python=(3, 14, 1), python_path="/usr/bin/python3", heic="ready", drive_location="G:\\My Drive",
              drive_test={"ok": True, "state": "ok", "detail": "All checks passed."}, drive_folder_exists=True,
              api_key=True, connected=True, account_nsid="1@N00", name="Desk", library_ready=True, folders=2,
              start_at_login=True, final_ok=True, path=FIRST, started=True)
    for k, v in kw.items():
        setattr(f, k, v)
    return f


class StepsTest(unittest.TestCase):
    def states(self, **kw):
        return {s.number: s.state for s in SC.evaluate(ready_facts(**kw))}

    def test_everything_done(self):
        steps = SC.evaluate(ready_facts())
        self.assertEqual([s.state for s in steps], [DONE] * 12)
        self.assertTrue(SC.setup_complete(steps))
        self.assertEqual(SC.header(steps), "Setup finished")

    def test_a_fresh_computer_needs_the_required_steps_and_the_optional_ones_dont_block(self):
        fresh = Facts(python=(3, 14, 0), python_path="py", heic="missing")
        steps = SC.evaluate(fresh)
        got = {s.number: s.state for s in steps}
        # the default for ffmpeg in Facts is "ready"; a fresh computer without it needs step 3
        self.assertEqual(got, {1: DONE, 2: OPTIONAL, 3: DONE, 4: NEEDS, 5: NEEDS, 6: NEEDS, 7: NEEDS, 8: NEEDS,
                               9: NEEDS, 10: OPTIONAL, 11: NOT_RUN, 12: NOT_RUN})
        self.assertFalse(SC.setup_complete(steps))
        self.assertEqual(SC.header(steps), "Setup not finished")
        optional_only = ready_facts(heic="missing", start_at_login=False, final_ok=None)
        self.assertTrue(SC.setup_complete(SC.evaluate(optional_only)))  # steps 2, 10 and 11 never block

    def test_each_required_step_blocks_when_not_done(self):
        for kw, step in ((dict(python=(3, 9, 0)), 1), (dict(ffmpeg="missing"), 3), (dict(drive_location=None), 4),
                         (dict(drive_test=None), 4), (dict(drive_folder_exists=False), 4), (dict(api_key=False), 5),
                         (dict(key_mismatch=["bbbbbb"]), 5), (dict(connected=False), 6), (dict(name=None), 7),
                         (dict(name_clash=True), 7), (dict(library_ready=False), 8), (dict(folders=0), 9)):
            with self.subTest(step=step, kw=kw):
                steps = SC.evaluate(ready_facts(**kw))
                self.assertNotEqual(steps[step - 1].state, DONE)
                self.assertFalse(SC.setup_complete(steps))

    def test_in_progress_states(self):
        self.assertEqual(self.states(installing=True)[2], RUNNING)
        self.assertEqual(self.states(library_ready=False, library_reading=True)[8], RUNNING)
        self.assertEqual(self.states(drive_test={"state": WAITING, "ok": False, "detail": "waiting"})[4], RUNNING)
        self.assertEqual(self.states(ffmpeg="missing", ffmpeg_installing=True)[3], RUNNING)

    def test_video_support_is_step_3_and_required(self):
        steps = SC.evaluate(ready_facts(ffmpeg="missing"))
        self.assertEqual((steps[2].number, steps[2].key, steps[2].state, steps[2].required), (3, "video", NEEDS, True))
        self.assertIn("Download ffmpeg", steps[2].detail)
        self.assertFalse(SC.setup_complete(steps))
        done = SC.evaluate(ready_facts())
        self.assertEqual((done[2].state, SC.START_STEP, done[11].key), (DONE, 12, "start"))

    def test_a_failed_drive_test_shows_why(self):
        steps = SC.evaluate(ready_facts(drive_test={"ok": False, "state": FAIL, "detail": "Same Flickr account: differs"}))
        self.assertEqual(steps[3].state, NEEDS)
        self.assertIn("differs", steps[3].detail)

    def test_heic_installed_but_not_in_use_asks_for_a_restart(self):
        steps = SC.evaluate(ready_facts(heic="restart"))
        self.assertEqual(steps[1].state, NEEDS)
        self.assertIn("Restart", steps[1].detail)
        self.assertTrue(SC.setup_complete(steps))  # still optional

    def test_wording_follows_the_path(self):
        first = SC.evaluate(ready_facts(path=FIRST, api_key=False, library_ready=False))
        another = SC.evaluate(ready_facts(path=ANOTHER, api_key=False, library_ready=False))
        self.assertIn("Create the app", first[4].detail)
        self.assertIn("Copy the key", another[4].detail)
        self.assertIn("whole library", first[7].detail)
        self.assertIn("shared folder", another[7].detail)

    def test_python_help_for_each_system(self):
        self.assertIn("winget", SC.python_help("win32"))
        self.assertIn("brew", SC.python_help("darwin"))
        self.assertIn("apt", SC.python_help("linux"))

    def test_the_steps_serialise(self):
        self.assertEqual(SC.evaluate(ready_facts())[0].to_json()["key"], "python")


class GatherTest(Tmp):
    def test_facts_come_from_the_real_objects(self):
        settings = {"drive_location": str(self.dir), "name": "Desk", "start_at_login": True}
        (self.dir / SC.FOLDER_NAME).mkdir()
        db = SimpleNamespace(con=SimpleNamespace(execute=lambda sql: SimpleNamespace(fetchone=lambda: (3,))))
        login = config.Login("k", "s", "t", "ts", "1@N00")
        findings = SimpleNamespace(key_mismatch=["bbbbbb"], duplicate_names=["aaaaaa"])
        f = SC.gather(data_dir=self.data, settings=SimpleNamespace(get=settings.get), login=login,
                      state=SetupState(FIRST, {"ok": True}, {"ok": False}), db=db, catalog=SimpleNamespace(ready=True),
                      findings=findings, me="aaaaaa", find_spec=lambda name: object(), version_info=(3, 14, 0))
        self.assertEqual((f.python, f.heic, f.drive_folder_exists, f.folders), ((3, 14, 0), "ready", True, 3))
        self.assertEqual((f.api_key, f.connected, f.account_nsid, f.name, f.name_clash), (True, True, "1@N00", "Desk", True))
        self.assertEqual((f.library_ready, f.start_at_login, f.final_ok, f.key_mismatch), (True, True, False, ("bbbbbb",)))

    def test_nothing_connected(self):
        f = SC.gather(data_dir=self.data, settings=SimpleNamespace(get={}.get), login=None, state=SetupState(),
                      find_spec=lambda name: None)
        self.assertEqual((f.api_key, f.connected, f.heic, f.drive_folder_exists, f.folders, f.final_ok),
                         (False, False, "missing", False, 0, None))


class PathTest(unittest.TestCase):
    def test_other_computers_mean_adding_another(self):
        st = SetupState(FIRST)
        path, note = SC.choose_path(st, 2)
        self.assertEqual((path, st.path), (ANOTHER, ANOTHER))
        self.assertIn("Adding another computer", note)

    def test_none_means_first_and_a_matching_choice_says_nothing(self):
        st = SetupState(FIRST)
        self.assertEqual(SC.choose_path(st, 0), (FIRST, None))
        st = SetupState(None)
        self.assertEqual(SC.choose_path(st, 1), (ANOTHER, None))  # nothing chosen yet: nothing to correct

    def test_adding_another_is_kept_when_none_are_found_yet(self):
        st = SetupState(ANOTHER)
        self.assertEqual(SC.choose_path(st, 0), (ANOTHER, None))
        self.assertEqual(st.path, ANOTHER)


# ------------------------------------------------------------------------------------------- HEIC


class HeicTest(Tmp):
    def fake_site(self, both=True):
        site = self.data / "venv" / "Lib" / "site-packages"
        (site / "PIL").mkdir(parents=True)
        if both:
            (site / "pillow_heif").mkdir()
        return site

    def test_importable_is_found_without_importing(self):
        seen = []
        self.assertTrue(SC.heic_importable(lambda n: seen.append(n) or object()))
        self.assertEqual(seen, ["PIL", "pillow_heif"])
        self.assertFalse(SC.heic_importable(lambda n: None if n == "pillow_heif" else object()))
        self.assertFalse(SC.heic_importable(mock.Mock(side_effect=ValueError)))

    def test_status_ready_restart_missing(self):
        none = lambda n: None  # noqa: E731
        self.assertEqual(SC.heic_status(self.data, none), "missing")
        self.fake_site(both=False)
        self.assertEqual(SC.heic_status(self.data, none), "missing")  # only one of the two
        (self.data / "venv" / "Lib" / "site-packages" / "pillow_heif").mkdir()
        self.assertEqual(SC.heic_status(self.data, none), "restart")
        self.assertEqual(SC.heic_status(self.data, lambda n: object()), "ready")

    def test_linux_style_site_packages_are_found_too(self):
        site = self.data / "venv" / "lib" / "python3.12" / "site-packages"
        (site / "PIL").mkdir(parents=True)
        (site / "pillow_heif").mkdir()
        self.assertTrue(SC.venv_has_packages(self.data))


class InstallerTest(Tmp):
    def installer(self, fail_at=None, output=(), **kw):
        self.calls = []
        vpy = SC.venv_python(self.data)

        def runner(argv, emit):
            self.calls.append(list(argv))
            for line in output:
                emit(line)
            which = "venv" if argv[1:3] == ["-m", "venv"] else "pip" if argv[1:3] == ["-m", "pip"] else "check"
            if which == "venv" and fail_at != "venv":
                vpy.parent.mkdir(parents=True, exist_ok=True)
                vpy.write_text("")
            return 1 if fail_at == which else 0
        return SC.HeicInstaller(self.data, python="/sys/python", runner=runner, **kw)

    def test_exactly_the_fixed_commands_run(self):
        inst = self.installer()
        res = inst.run()
        self.assertTrue(res.ok)
        vpy = str(SC.venv_python(self.data))
        self.assertEqual(self.calls, [
            ["/sys/python", "-m", "venv", str(self.data / "venv")],
            [vpy, "-m", "pip", "install", "--no-cache-dir", "pillow", "pillow-heif"],
            [vpy, "-c", "import PIL, pillow_heif"]])

    def test_an_existing_environment_is_reused(self):
        vpy = SC.venv_python(self.data)
        vpy.parent.mkdir(parents=True)
        vpy.write_text("")
        inst = self.installer()
        self.assertTrue(inst.run().ok)
        self.assertEqual(len(self.calls), 2)
        self.assertEqual(self.calls[0][1:3], ["-m", "pip"])

    def test_it_takes_no_input(self):
        import inspect
        self.assertEqual(list(inspect.signature(SC.HeicInstaller.start).parameters), ["self"])
        self.assertEqual(list(inspect.signature(SC.HeicInstaller.run).parameters), ["self"])

    def test_venv_failure_gives_the_ubuntu_hint(self):
        inst = self.installer(fail_at="venv", output=["The virtual environment was not created successfully because ensurepip is not available."])
        res = inst.run()
        self.assertFalse(res.ok)
        self.assertEqual(res.step, "venv")
        self.assertIn("python3-venv", res.hint)
        self.assertIn("--install-heic", res.hint)
        self.assertEqual(len(self.calls), 1)

    def test_pip_failure_without_network_says_so(self):
        vpy = SC.venv_python(self.data)
        vpy.parent.mkdir(parents=True)
        vpy.write_text("")
        inst = self.installer(fail_at="pip", output=["ERROR: Could not find a version that satisfies the requirement pillow"])
        res = inst.run()
        self.assertEqual(res.step, "pip")
        self.assertIn("internet", res.hint)

    def test_the_environment_is_never_made_in_the_code_folder(self):
        inst = SC.HeicInstaller(config.CODE_DIR / "nowhere", python="p", runner=lambda a, e: self.fail("ran a command"))
        res = inst.run()
        self.assertFalse(res.ok)
        self.assertIn("code folder", res.hint)

    def test_runs_on_a_thread_and_only_one_at_a_time(self):
        gate, started = threading.Event(), threading.Event()
        vpy = SC.venv_python(self.data)
        vpy.parent.mkdir(parents=True)
        vpy.write_text("")

        def runner(argv, emit):
            emit("working")
            started.set()
            gate.wait(5)
            return 0
        inst = SC.HeicInstaller(self.data, python="p", runner=runner)
        self.assertTrue(inst.start())
        self.assertTrue(started.wait(5))
        self.assertFalse(inst.start())  # already running
        mid = inst.status()
        self.assertTrue(mid["running"])
        self.assertIsNone(mid["ok"])
        self.assertIn("working", mid["lines"])
        gate.set()
        inst._thread.join(5)
        end = inst.status()
        self.assertEqual((end["running"], end["ok"]), (False, True))
        self.assertEqual(inst.status(since=end["total"])["lines"], [])

    def test_output_is_bounded(self):
        vpy = SC.venv_python(self.data)
        vpy.parent.mkdir(parents=True)
        vpy.write_text("")
        inst = self.installer(output=[f"line {i}" for i in range(1000)])
        res = inst.run()
        self.assertLessEqual(len(inst.status()["lines"]), SC.HeicInstaller.OUTPUT_LINES)
        self.assertLessEqual(len(res.output), 40)

    def test_the_real_runner_streams_a_command(self):
        got = []
        import sys
        code = SC.run_command([sys.executable, "-c", "print('hello'); print('there')"], got.append)
        self.assertEqual((code, got), (0, ["hello", "there"]))


# ------------------------------------------------------------------------------------------- Google Drive


class RootsTest(Tmp):
    def test_windows_finds_the_drive_by_its_label(self):
        labels = {"G:\\": "Google Drive", "E:\\": "Backup"}
        dirs = {"G:\\", "E:\\", "G:\\My Drive"}
        got = SC.drive_roots("win32", isdir=lambda p: p in dirs, label_of=lambda r: labels.get(r, ""))
        self.assertEqual(got, [Path("G:\\My Drive")])

    def test_windows_finds_a_drive_labelled_with_the_account_address(self):
        # the label Drive for desktop really gives: the address, " - Google Drive", cut at 32 characters
        label = "someone@example.com - Google..."
        labels = {"G:\\": label, "H:\\": label, "E:\\": "Backup - Google photos"}
        dirs = {"G:\\", "H:\\", "E:\\", "G:\\My Drive", "H:\\My Drive"}
        got = SC.drive_roots("win32", isdir=lambda p: p in dirs, label_of=lambda r: labels.get(r, ""))
        self.assertEqual(got, [Path("G:\\My Drive"), Path("H:\\My Drive")])  # two accounts, two places; E: has no My Drive

    def test_windows_finds_a_drive_whose_long_address_cut_the_label_short(self):
        # the real label of a long address: cut at 32 characters, so only "- Goo..." is left
        real = "someone.lon@example.com - Goo..."
        self.assertEqual(len(real), 32)
        labels = {"G:\\": real, "H:\\": "short@x.com - Google Drive", "E:\\": "Backup - Photos...",
                  "F:\\": "Holiday - Google Photos", "D:\\": "a - Go..."}
        dirs = {f"{c}:\\" for c in "GHEFD"} | {f"{c}:\\My Drive" for c in "GHEFD"}
        got = SC.drive_roots("win32", isdir=lambda p: p in dirs, label_of=lambda r: labels.get(r, ""))
        # D: also matches (a prefix of "google drive"); E: and F: don't, though they have a My Drive folder
        self.assertEqual(got, [Path("D:\\My Drive"), Path("G:\\My Drive"), Path("H:\\My Drive")])
        # the real label alone, without a My Drive folder, is not offered
        got = SC.drive_roots("win32", isdir=lambda p: p == "G:\\", label_of=lambda r: real)
        self.assertEqual(got, [])

    def test_windows_without_a_my_drive_folder_uses_the_root(self):
        got = SC.drive_roots("win32", isdir=lambda p: p == "H:\\", label_of=lambda r: "Google Drive (H)")
        self.assertEqual(got, [Path("H:\\")])

    def test_macos_cloudstorage(self):
        base = self.dir / "Library" / "CloudStorage" / "GoogleDrive-me@example.com" / "My Drive"
        base.mkdir(parents=True)
        (self.dir / "Library" / "CloudStorage" / "OneDrive-Other").mkdir()
        self.assertEqual(SC.drive_roots("darwin", home=self.dir), [base])

    def test_linux_guesses_nothing(self):
        self.assertEqual(SC.drive_roots("linux"), [])


class CreateFoldersTest(Tmp):
    def test_makes_only_the_five_folders_and_is_repeatable(self):
        made = SC.create_folders(self.dir)
        self.assertEqual(len(made), 5)
        self.assertEqual(sorted(p.name for p in (self.dir / "FlickrSync").iterdir()), sorted(SC.SUBFOLDERS))
        self.assertEqual(SC.create_folders(self.dir), [])
        self.assertEqual(sorted(p.name for p in self.dir.iterdir()), ["FlickrSync", "data"])

    def test_the_location_must_exist_and_be_outside_the_code(self):
        with self.assertRaises(config.ConfigError):
            SC.create_folders(self.dir / "missing")
        with self.assertRaises(config.ConfigError):
            SC.create_folders(config.CODE_DIR)
        self.assertFalse((config.CODE_DIR / "FlickrSync" / "shared").exists())  # (the code folder has a flickrsync package)


class CloudStateTest(Tmp):
    def test_local_files_and_empty_folders(self):
        self.assertEqual(SC.cloud_state(self.dir / "data"), "unknown")  # empty
        (self.data / "a.json").write_text("x")
        # Windows and macOS say whether a file is a placeholder; other systems don't, so it stays "unknown"
        self.assertEqual(SC.cloud_state(self.data), "local" if sys.platform in ("win32", "darwin") else "unknown")
        self.assertEqual(SC.cloud_state(self.dir / "missing"), "unknown")

    def test_placeholders_count_as_cloud(self):
        def entry(attrs):
            return SimpleNamespace(path="x", is_dir=lambda follow_symlinks=False: False,
                                   stat=lambda follow_symlinks=False: SimpleNamespace(st_file_attributes=attrs))

        class Scan:
            def __init__(self, entries):
                self.entries = entries

            def __enter__(self):
                return iter(self.entries)

            def __exit__(self, *a):
                return False
        with mock.patch.object(SC.os, "scandir", return_value=Scan([entry(0x400000), entry(0x1000)])):
            self.assertEqual(SC.cloud_state(self.data), "cloud")
        with mock.patch.object(SC.os, "scandir", return_value=Scan([entry(0x20), entry(0x20)])):
            self.assertEqual(SC.cloud_state(self.data), "local")


class DriveTestBase(Tmp):
    def setUp(self):
        super().setUp()
        self.loc = self.dir / "drive"
        self.loc.mkdir()
        SC.create_folders(self.loc)
        self.kw = dict(path=FIRST, me="aaaaaa", running=lambda name: True, roots=[], cloud=lambda p: "unknown",
                       offline_ack=True)

    def run_test(self, **over):
        kw = dict(self.kw)
        kw.update(over)
        return SC.run_drive_test(kw.pop("location", self.loc), NOW, **kw)

    def state(self, res, key):
        return next(c.state for c in res.checks if c.key == key)


class DriveTestTest(DriveTestBase):
    def test_first_computer_passes_and_leaves_no_file_behind(self):
        before = sorted(str(p) for p in self.loc.rglob("*"))
        res = self.run_test()
        self.assertTrue(res.ok, res.detail())
        self.assertEqual([c.key for c in res.checks],
                         ["running", "folder", "storage", "write", "others", "echo", "account"])
        self.assertEqual(self.state(res, "echo"), SKIPPED)
        self.assertEqual(self.state(res, "account"), SKIPPED)  # not connected yet
        self.assertEqual(sorted(str(p) for p in self.loc.rglob("*")), before)

    def test_google_drive_not_running_fails_but_an_unknown_system_only_warns(self):
        res = self.run_test(running=lambda n: False, platform="win32")
        self.assertEqual(self.state(res, "running"), FAIL)
        self.assertFalse(res.ok)
        res = self.run_test(running=lambda n: None, platform="linux")
        self.assertEqual(self.state(res, "running"), WARN)
        self.assertTrue(res.ok)
        res = self.run_test(running=lambda n: False, platform="win32", roots=[Path("G:\\My Drive")])
        self.assertEqual(self.state(res, "running"), OK)  # the drive is mounted

    def test_missing_location_or_folder(self):
        res = self.run_test(location=None)
        self.assertEqual(self.state(res, "folder"), FAIL)
        self.assertEqual(len(res.checks), 2)  # stops there
        res = self.run_test(location=self.dir / "nowhere")
        self.assertEqual(self.state(res, "folder"), FAIL)
        self.assertIn("Create folders", res.detail())

    def test_a_missing_subfolder_is_made(self):
        (self.loc / "FlickrSync" / "export").rmdir()
        res = self.run_test()
        self.assertTrue(res.ok)
        self.assertTrue((self.loc / "FlickrSync" / "export").is_dir())
        self.assertIn("export", next(c.detail for c in res.checks if c.key == "folder"))

    def test_on_macos_shared_online_only_blocks_and_others_offline_only_warn(self):
        res = self.run_test(platform="darwin", cloud=lambda p: "cloud" if p.name == "shared" else "unknown")
        self.assertEqual(self.state(res, "storage"), FAIL)
        self.assertIn("Available offline", res.detail())
        res = self.run_test(platform="darwin", cloud=lambda p: "local")
        self.assertEqual(self.state(res, "storage"), WARN)
        self.assertTrue(res.ok)  # a warning is not a blocker
        res = self.run_test(platform="darwin", cloud=lambda p: "cloud" if p.name != "shared" else "local")
        self.assertEqual(self.state(res, "storage"), OK)

    def test_on_windows_the_file_attributes_are_not_trusted_and_the_users_tick_decides(self):
        # Drive for desktop on Windows marks nothing: even "cloud" answers are ignored
        for answer in ("cloud", "local", "unknown"):
            res = self.run_test(platform="win32", offline_ack=False, cloud=lambda p, a=answer: a)
            self.assertEqual(self.state(res, "storage"), FAIL, answer)
            self.assertIn("tick the box under instruction 3", res.detail())
            res = self.run_test(platform="win32", offline_ack=True, cloud=lambda p, a=answer: a)
            self.assertEqual(self.state(res, "storage"), OK, answer)
            self.assertTrue(res.ok)

    def test_linux_asks_for_the_tick_too(self):
        self.assertFalse(self.run_test(platform="linux", offline_ack=False).ok)
        self.assertTrue(self.run_test(platform="linux", offline_ack=True).ok)

    def test_the_confirmation_is_remembered_for_that_location_only(self):
        st = SC.SetupState()
        self.assertFalse(st.shared_offline_confirmed(str(self.loc)))
        st.confirm_shared_offline(NOW, str(self.loc))
        self.assertTrue(st.shared_offline_confirmed(str(self.loc)))
        self.assertFalse(st.shared_offline_confirmed(str(self.loc / "other")))
        self.assertFalse(st.shared_offline_confirmed(None))
        st.save(self.dir)
        again = SC.SetupState.load(self.dir)
        self.assertTrue(again.shared_offline_confirmed(str(self.loc)))
        self.assertEqual(again.offline_ack["t"], NOW)

    def test_a_folder_that_cant_be_written_fails(self):
        real = Path.write_bytes

        def fail(self, data):
            if self.parent.name == "backups":
                raise PermissionError(13, "Access is denied")
            return real(self, data)
        with mock.patch.object(Path, "write_bytes", fail):
            res = self.run_test()
        self.assertEqual(self.state(res, "write"), FAIL)
        self.assertIn("backups", res.detail())

    def test_other_computers_are_listed_with_their_age(self):
        res = self.run_test(peers=[peer("bbbbbb", "Laptop", NOW - 300), peer("aaaaaa", "Me")])
        detail = next(c.detail for c in res.checks if c.key == "others")
        self.assertEqual(detail, "Laptop (5 min ago)")

    def test_another_computer_waits_for_the_echo(self):
        peers = [peer("bbbbbb")]
        waiting = self.run_test(path=ANOTHER, peers=peers, my_nsid="12345678@N00")
        self.assertEqual(waiting.state, WAITING)
        self.assertFalse(waiting.ok)
        self.assertIn("10 minutes", waiting.detail())

    def test_the_echo_waits_ten_minutes_then_fails_only_for_a_running_computer(self):
        def judge(after, last_seen, **kw):
            p = peer("bbbbbb", "Laptop", last_seen)
            return drivecheck.echo_check("tok", NOW, NOW + after, [p], "aaaaaa", **kw)

        self.assertEqual(judge(599, NOW + 590).state, WAITING)
        late = judge(600, NOW + 590)
        self.assertEqual(late.state, FAIL)
        self.assertIn("Laptop", late.detail)
        self.assertEqual(judge(600, NOW - 60).state, WARN)  # silent for 11 minutes: not running
        self.assertEqual(judge(600, NOW + 590, forgotten={"bbbbbb"}).state, WARN)
        self.assertEqual(judge(600, NOW + 590, confirmed=True).state, OK)

    def test_no_other_computers_found_on_the_another_path_is_a_warning(self):
        res = self.run_test(path=ANOTHER)
        self.assertEqual(self.state(res, "others"), WARN)

    def test_a_different_flickr_account_fails(self):
        res = self.run_test(peers=[peer("bbbbbb", nsid="99999999@N00")], my_nsid="12345678@N00")
        self.assertEqual(self.state(res, "account"), FAIL)
        ok = self.run_test(peers=[peer("bbbbbb")], my_nsid="12345678@N00")
        self.assertEqual(self.state(ok, "account"), OK)
        lone = self.run_test(my_nsid="12345678@N00")
        self.assertEqual(self.state(lone, "account"), OK)

    def test_the_result_serialises_with_a_summary(self):
        js = self.run_test().to_json()
        self.assertTrue(js["ok"])
        self.assertEqual(js["state"], OK)
        self.assertEqual(len(js["checks"]), 7)
        bad = self.run_test(location=None).to_json()
        self.assertFalse(bad["ok"])
        self.assertIn("Choose a location", bad["detail"])


class EchoRoundTripTest(DriveTestBase):
    """Two computers sharing a folder, through the real heartbeat files."""

    def test_the_token_goes_round_and_leaves_no_trace(self):
        shared = self.loc / "FlickrSync" / "shared"
        mine, theirs = S.Heartbeats(shared, "aaaaaa", "m-a", "0.1.0"), S.Heartbeats(shared, "bbbbbb", "m-b", "0.1.0")
        echo_a, echo_b = S.SetupEcho("aaaaaa"), S.SetupEcho("bbbbbb")

        def beat(hb, echo, t, status="running"):
            hb.write(t, "PC", status, None, 0, False, 1000, "12345678@N00", force=True,
                     extra=echo.heartbeat_fields(t))
            peers, _ = hb.read(t)
            return echo.observe(peers, t)

        t = NOW
        echo_a.start(t)
        self.assertEqual(beat(mine, echo_a, t, "setup"), "waiting")
        self.assertEqual(beat(theirs, echo_b, t + 5), "idle")  # b sees a's token...
        self.assertEqual(beat(theirs, echo_b, t + 70), "idle")  # ...and echoes it in its next heartbeat
        self.assertEqual(beat(mine, echo_a, t + 80, "setup"), "seen")
        res = self.run_test(path=ANOTHER, peers=mine.read(t + 80)[0], echo=drivecheck.echo_check(echo_a.token, NOW, t + 80, mine.read(t + 80)[0], "aaaaaa"),
                            my_nsid="12345678@N00")
        self.assertTrue(res.ok, res.detail())
        # leaving Setup withdraws the token, and the echo disappears from b's file at its next beat
        echo_a.stop()
        beat(mine, echo_a, t + 90)
        beat(theirs, echo_b, t + 150)
        beat(theirs, echo_b, t + 210)
        rec = (shared / "computers" / "bbbbbb.json").read_text()
        self.assertNotIn("seen_tokens", rec)
        self.assertNotIn("setup_token", (shared / "computers" / "aaaaaa.json").read_text())


# ------------------------------------------------------------------------------------------- health and final


class HealthTest(DriveTestBase):
    def setUp(self):
        super().setUp()
        p = mock.patch.object(SC, "ffmpeg_ready", return_value=True)  # the real file is 134 MB
        p.start()
        self.addCleanup(p.stop)

    def test_a_missing_ffmpeg_reopens_step_3(self):
        with mock.patch.object(SC, "ffmpeg_ready", return_value=False):
            self.assertEqual(SC.health_check(self.data, SetupState(), NOW, drive_location=str(self.loc),
                                             find_spec=lambda n: object()), [3])

    def test_due_once_a_day(self):
        st = SetupState()
        self.assertTrue(SC.health_due(st, NOW))
        st.health = {"t": NOW}
        self.assertFalse(SC.health_due(st, NOW + 86399))
        self.assertTrue(SC.health_due(st, NOW + 86400))
        self.assertTrue(SC.health_due(st, NOW - 7200))  # the clock moved back

    def test_all_well(self):
        st = SetupState()
        self.assertEqual(SC.health_check(self.data, st, NOW, drive_location=str(self.loc),
                                         find_spec=lambda n: object()), [])
        self.assertEqual(st.health, {"t": NOW, "failed": []})

    def test_failures_reopen_their_steps_and_nothing_is_written_to_drive(self):
        before = sorted(str(p) for p in self.loc.rglob("*"))
        st = SetupState()
        failed = SC.health_check(self.data, st, NOW, drive_location=str(self.loc / "gone"), version_info=(3, 9, 7))
        self.assertEqual(failed, [1, 4])
        (self.loc / "FlickrSync" / "export").rmdir()
        self.assertEqual(SC.health_check(self.data, st, NOW, drive_location=str(self.loc)), [4])
        self.assertEqual(SC.health_check(self.data, st, NOW, drive_location=None), [4])
        (self.loc / "FlickrSync" / "export").mkdir()
        self.assertEqual(sorted(str(p) for p in self.loc.rglob("*")), before)

    def test_a_broken_environment_reopens_heic(self):
        (self.data / "venv").mkdir()  # an environment with nothing in it
        self.assertEqual(SC.health_check(self.data, SetupState(), NOW, drive_location=str(self.loc)), [2])


class SelfTestTest(unittest.TestCase):
    def test_passes_on_the_real_allowlist(self):
        ok, text = SC.allowlist_selftest()
        self.assertTrue(ok, text)

    def test_fails_if_the_allowlist_grows_or_the_permission_changes(self):
        with mock.patch.object(SC.flickr, "ALLOWED", SC.flickr.ALLOWED | {"x.y.z"}):
            self.assertFalse(SC.allowlist_selftest()[0])
        with mock.patch.object(SC.flickr, "PERMISSION", "delete"):
            self.assertFalse(SC.allowlist_selftest()[0])


class FinalCheckTest(unittest.TestCase):
    def kw(self, **over):
        item = SimpleNamespace(path="C:\\p\\a.jpg", what="Would be claimed, then uploaded", would_upload=True)
        kw = dict(first_computer=True, login_check=lambda: "Connected as Desk", budget_status=lambda: "120 of 1250 used",
                  head_check=lambda: True, drive_checks=lambda: [Check("a", "A", OK)], free_memory=lambda: 4 << 30,
                  dry_run=lambda: [item], selftest=lambda: (True, "fine"))
        kw.update(over)
        return kw

    def states(self, res):
        return {c.key: c.state for c in res.checks}

    def test_the_number_waiting_is_kept_with_the_sample(self):
        res = SC.final_check(NOW, **self.kw(waiting=lambda: 1240))
        self.assertEqual(res.to_json()["waiting"], 1240)
        self.assertIsNone(SC.final_check(NOW, **self.kw()).to_json()["waiting"])

    def test_everything_passes_and_the_dry_run_is_listed(self):
        res = SC.final_check(NOW, **self.kw())
        self.assertTrue(res.ok)
        self.assertEqual(set(self.states(res).values()), {OK})
        self.assertEqual(res.dry_run, [{"path": "C:\\p\\a.jpg", "what": "Would be claimed, then uploaded", "would_upload": True}])
        self.assertIn("package", res.checks[-1].key)
        self.assertTrue(res.to_json()["ok"])

    def test_the_note_is_for_the_first_computer_only(self):
        self.assertNotIn("package", [c.key for c in SC.final_check(NOW, **self.kw(first_computer=False)).checks])

    def test_one_failing_check_does_not_stop_the_others(self):
        def boom():
            raise RuntimeError("no network")
        res = SC.final_check(NOW, **self.kw(login_check=boom, head_check=lambda: False))
        got = self.states(res)
        self.assertEqual((got["login"], got["head"], got["budget"], got["dry_run"]), (FAIL, FAIL, OK, OK))
        self.assertFalse(res.ok)
        self.assertIn("no network", next(c.detail for c in res.checks if c.key == "login"))

    def test_safety_failure_fails_the_check(self):
        res = SC.final_check(NOW, **self.kw(selftest=lambda: (False, "The allowlist has changed.")))
        self.assertEqual(self.states(res)["safety"], FAIL)

    def test_drive_failures_are_reported(self):
        res = SC.final_check(NOW, **self.kw(drive_checks=lambda: [Check("w", "Can write", FAIL, "denied")]))
        self.assertEqual(self.states(res)["drive"], FAIL)
        self.assertIn("denied", next(c.detail for c in res.checks if c.key == "drive"))

    def test_memory_and_empty_cases_are_not_failures(self):
        res = SC.final_check(NOW, **self.kw(free_memory=lambda: 50 << 20, head_check=lambda: None, dry_run=lambda: []))
        got = self.states(res)
        self.assertEqual((got["memory"], got["head"], got["dry_run"]), (WARN, SKIPPED, SKIPPED))
        self.assertTrue(res.ok)
        self.assertEqual(self.states(SC.final_check(NOW, **self.kw(free_memory=lambda: None)))["memory"], WARN)

    def test_nothing_in_setup_starts_a_thread(self):
        before = threading.active_count()
        SC.final_check(NOW, **self.kw())
        SC.evaluate(ready_facts())
        self.assertEqual(threading.active_count(), before)


if __name__ == "__main__":
    unittest.main()
