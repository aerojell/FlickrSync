"""Step 9d-1: the Setup tab's data, the path choice, "Install for me" and the final check (decision #127)."""
import json
import os
import threading
import time
import unittest
from unittest import mock
from pathlib import Path

import support  # noqa: F401  (makes the repository importable)

from test_backuptab import TabData
from test_services import NOW
from test_setupcheck import peer

from flickrsync import drivecheck, ffmpegsetup, pickfolder, settingstab, setupcheck, setuptab, views


_FFMPEG = mock.patch.object(setupcheck, "ffmpeg_ready", return_value=True)  # the real file is 134 MB


def setUpModule():
    _FFMPEG.start()


def tearDownModule():
    _FFMPEG.stop()


class Page(TabData):
    def test_the_twelve_steps_and_the_side_lists(self):
        d = setuptab.page(self.svc, NOW)
        self.assertEqual([s["n"] for s in d["steps"]], list(range(1, 13)))
        self.assertEqual({s["n"] for s in d["steps"] if s["later"]}, set())
        self.assertEqual((d["path"], d["path_chosen"], d["total"]), ("first", False, 12))
        self.assertEqual([b["n"] for b in d["before"]], [1, 3, 4, 5, 6, 7, 8, 9, 12])
        self.assertTrue(d["python"]["ok"])
        self.assertFalse(d["complete"])
        self.assertEqual(d["done"], sum(1 for s in d["steps"] if s["state"] == "done"))
        for key in ("heic", "video", "name", "folders", "startup", "final"):
            self.assertIn(key, d)

    def test_the_route_and_the_tab_bar_number(self):
        status, d = self.call("GET", "/api/setup")
        self.assertEqual(status, 200)
        app = views.app_section(self.svc)
        self.assertEqual(app["setup"], {"done": d["done"], "total": 12, "complete": d["complete"]})

    def test_the_tab_bar_number_is_remembered_for_half_a_minute(self):
        first = setuptab.progress(self.svc, NOW)
        self.svc.settings.set("name", "Changed", NOW)  # one more step becomes done, but the number is kept
        self.assertEqual(setuptab.progress(self.svc, NOW + 5), first)

    def test_the_name_step_follows_the_computer_name(self):
        d = setuptab.page(self.svc, NOW)
        name = [s for s in d["steps"] if s["n"] == 6][0]
        self.assertEqual(name["state"], "done" if d["name"]["value"] else "needs_action")


class SeenByAnotherComputer(TabData):
    """Step 3, check 6 (decision #166)."""

    def setUp(self):
        super().setUp()
        self.svc.engine.stop()  # its heartbeat job would replace the computers each test pretends to see
        loc = Path(self.svc.data).parent / "echo-drive"
        loc.mkdir()
        setupcheck.create_folders(loc)
        self.svc.settings.set("drive_location", str(loc), NOW)
        self.svc.setup.path = setupcheck.ANOTHER
        self.svc.rewire()
        self.now = NOW
        self.svc.clock = lambda: self.now

    def laptop(self, seen_t, tokens=()):
        self.svc.peer_info = [peer("bbbbbb", "Laptop", seen_t, seen_tokens=list(tokens))]
        self.svc.peers_read_t = self.now  # just read

    def echo(self):
        test = setuptab.page(self.svc, self.now)["drive"]["test"]
        return next(c["state"] for c in test["checks"] if c["key"] == "echo")

    def press(self):
        setuptab.drive_test(self.svc, self.now)
        return self.svc.setup_echo.token

    def test_it_passes_when_the_token_comes_back_and_stays_passed(self):
        token = self.press()
        self.assertEqual(self.echo(), "waiting")
        self.assertIn("setup_token", self.svc.setup_echo.heartbeat_fields(self.now))
        self.now = NOW + 90
        self.laptop(NOW + 60, [token])
        self.assertEqual(self.echo(), "ok")
        self.assertIsNone(self.svc.setup_echo.token)  # withdrawn from the heartbeat
        self.now, self.svc.peer_info = NOW + 5000, []
        self.assertEqual(self.echo(), "ok")

    def test_a_running_computer_that_never_answers_fails_it_until_it_does(self):
        token = self.press()
        self.now = NOW + 700
        self.laptop(NOW + 690)
        self.assertEqual(self.echo(), "fail")
        self.laptop(NOW + 690, [token])
        self.assertEqual(self.echo(), "ok")

    def test_nobody_running_is_only_a_warning(self):
        self.press()
        self.now = NOW + 700
        self.laptop(NOW - 100)
        self.assertEqual(self.echo(), "warn")

    def test_old_readings_never_settle_it(self):
        self.press()
        self.now = NOW + 100
        self.laptop(NOW + 90)
        self.now = NOW + 5000  # slept, or the shared folder couldn't be read since
        self.assertEqual(self.echo(), "waiting")
        self.laptop(NOW + 4990)
        self.assertEqual(self.echo(), "fail")

    def test_after_a_failure_the_other_computer_going_quiet_changes_nothing(self):
        token = self.press()
        self.now = NOW + 700
        self.laptop(NOW + 690)
        self.assertEqual(self.echo(), "fail")
        self.now = NOW + 2000
        self.laptop(NOW + 690)  # switched off since
        self.assertEqual(self.echo(), "fail")
        self.svc.setup_echo.stop()  # and still after a restart
        self.assertEqual(self.echo(), "fail")
        self.assertIn("has not seen", str(self.svc.setup.drive_test))

    def test_a_button_pressed_while_it_is_being_judged_wins(self):
        self.press()
        self.now = NOW + 700
        self.laptop(NOW - 100)
        real = drivecheck.echo_check

        def meanwhile(*args, **kw):
            setuptab.set_offline(self.svc, False, self.now)
            return real(*args, **kw)

        with mock.patch.object(drivecheck, "echo_check", meanwhile):
            setuptab.page(self.svc, self.now)
        self.assertIsNone(self.svc.setup.drive_test)

    def test_changing_the_path_the_box_or_the_location_withdraws_the_token(self):
        other = Path(self.svc.data).parent / "other-drive"
        other.mkdir()
        setupcheck.create_folders(other)
        for change in (lambda: setuptab.set_offline(self.svc, False, NOW),
                       lambda: setuptab.set_drive_location(self.svc, str(other), False, NOW),
                       lambda: setuptab.set_path(self.svc, setupcheck.FIRST)):
            self.svc.setup.path = setupcheck.ANOTHER
            self.assertIsNotNone(self.press())
            change()
            self.assertIsNone(self.svc.setup_echo.token)

    def test_the_heartbeat_says_setup_only_while_the_token_is_live(self):
        def status(started, now):
            self.svc.setup_echo.start(started)
            self.now = now
            self.svc.jobs.heartbeat(now)
            mine = Path(self.svc.shared) / "computers" / (self.svc.me + ".json")
            return json.loads(mine.read_text(encoding="utf-8"))["status"]

        self.assertEqual(status(NOW, NOW + 100), "setup")
        self.assertNotEqual(status(NOW, NOW + 4000), "setup")  # an hour has passed

    def test_a_restart_during_the_wait_asks_for_another_test(self):
        self.press()
        self.svc.setup_echo.stop()  # what a new process starts with
        self.assertEqual(self.echo(), "fail")

    def test_the_first_computer_publishes_no_token(self):
        self.svc.setup.path = setupcheck.FIRST
        self.svc.peer_info = []
        self.assertIsNone(self.press())


class StartUploadNow(TabData):
    def others(self, *unfinished):
        return [setupcheck.Step(n, "k", f"T{n}", "needs_action" if n in unfinished else "done", "", True)
                for n in (1, 3)]

    def test_only_the_press_left_is_said_plainly(self):
        from flickrsync import services as S
        steps = self.others() + [setupcheck.Step(12, "start", "Start uploading", "needs_action")]
        self.svc._setup_gate = None
        with mock.patch.object(setuptab, "steps", return_value=steps), mock.patch.object(S, "REQUIRE_SETUP", True):
            self.svc._refresh_pauses()
        self.assertEqual(self.svc._pause_state["setup"], setuptab.READY_TO_START)

    def test_the_press_is_refused_while_a_step_is_missing(self):
        with mock.patch.object(setuptab, "steps", return_value=self.others(3)):
            status, r = self.call("POST", "/api/setup/start", {})
        self.assertIn("step 3", r["error"])
        self.assertIsNone(self.svc.setup.uploads_started)

    def test_the_press_is_saved_once(self):
        with mock.patch.object(setuptab, "steps", return_value=self.others()):
            setuptab.start_uploading(self.svc, NOW)
            setuptab.start_uploading(self.svc, NOW + 100)
        saved = setupcheck.SetupState.load(Path(self.svc.data))
        self.assertEqual(saved.uploads_started, {"t": NOW})

    def test_a_computer_that_has_uploaded_counts_as_started(self):
        from flickrsync.db import STATUS
        self.svc.setup.uploads_started = None
        with self.svc.db.transaction() as con:
            con.execute("INSERT INTO folders (id, path, mode, added_t) VALUES (900, 'x', 0, 1)")
            con.execute("INSERT INTO dirs (id, folder_id, path) VALUES (900, 900, '')")
            con.execute("INSERT INTO files (dir_id, name, size, mtime, status, status_t) VALUES (900, ?, 1, 1, ?, 1)", ("a.jpg", STATUS.UPLOADED))
        setuptab.page(self.svc, NOW)
        self.assertEqual(self.svc.setup.uploads_started, {"t": None})


class UploadsWaitForSetup(TabData):
    def reason(self):
        from flickrsync import services as S
        self.svc._setup_gate = None
        with mock.patch.object(S, "REQUIRE_SETUP", True):
            self.svc._refresh_pauses()
        return self.svc._pause_state.get("setup")

    def done(self, *unfinished):
        return [setupcheck.Step(n, "k", f"T{n}", "needs_action" if n in unfinished else "done", "", n not in (2, 9, 10))
                for n in range(1, 11)]

    def test_a_required_step_pauses_and_the_optional_ones_do_not(self):
        with mock.patch.object(setuptab, "steps", return_value=self.done(3, 6)):
            self.assertIn("step 3 (T3), 6 (T6)", self.reason())
        with mock.patch.object(setuptab, "steps", return_value=self.done(2, 9, 10)):
            self.assertIsNone(self.reason())

    def test_a_check_that_breaks_keeps_uploads_paused(self):
        with mock.patch.object(setuptab, "steps", side_effect=OSError("x")):
            self.assertIn("couldn't be checked", self.reason())

    def test_the_real_steps_hold_back_a_computer_that_never_tested_the_drive(self):
        self.assertIn("(Google Drive folders)", self.reason())

    def test_it_is_on_unless_a_test_turns_it_off(self):
        source = (Path(__file__).resolve().parent.parent / "flickrsync" / "services.py").read_text(encoding="utf-8")
        self.assertIn("\nREQUIRE_SETUP = True\n", source)


class PathChoice(TabData):
    def test_it_is_saved_and_only_two_values_are_taken(self):
        self.assertEqual(self.call("POST", "/api/setup/path", {"path": "another"})[0], 200)
        self.assertEqual(setuptab.page(self.svc, NOW)["path"], "another")
        saved = json.loads((Path(self.svc.data) / "setup.json").read_text(encoding="utf-8"))
        self.assertEqual(saved["path"], "another")
        for bad in ({}, {"path": ""}, {"path": "third"}, {"path": 5}, {"path": ["first"]}):
            self.assertEqual(self.call("POST", "/api/setup/path", bad)[0], 400, bad)
        self.assertEqual(setuptab.page(self.svc, NOW)["path"], "another")


class InstallForMe(TabData):
    """Safety rule 7: the button takes nothing from the request and runs the same fixed commands."""

    def fake_installer(self, fail_at=None):
        ran = []

        def runner(argv, emit):
            ran.append(list(argv))
            emit("running " + " ".join(str(a) for a in argv[:3]))
            if "venv" in argv:
                py = setupcheck.venv_python(Path(self.svc.data))
                py.parent.mkdir(parents=True, exist_ok=True)
                py.write_bytes(b"")
            return 1 if fail_at and fail_at in " ".join(str(a) for a in argv) else 0

        self.svc.heic_installer = setupcheck.HeicInstaller(Path(self.svc.data), python="PYTHON", runner=runner)
        return ran

    def wait(self):
        for _ in range(100):
            if not self.svc.heic_installer.running:
                return
            time.sleep(0.05)
        self.fail("the install did not finish")

    def test_the_request_body_is_ignored_and_the_commands_are_fixed(self):
        ran = self.fake_installer()
        status, body = self.call("POST", "/api/setup/heic-install", {"packages": ["evil"], "argv": ["rm", "-rf", "/"], "python": "x"})
        self.assertEqual((status, body["started"]), (200, True))
        self.wait()
        flat = [a for argv in ran for a in argv]
        for bad in ("evil", "rm", "-rf", "/", "x"):
            self.assertNotIn(bad, flat)
        self.assertEqual(ran[0][:3], ["PYTHON", "-m", "venv"])
        self.assertEqual(ran[1][1:], ["-m", "pip", "install", "--no-cache-dir", "pillow", "pillow-heif"])
        self.assertEqual(ran[2][1:], ["-c", "import PIL, pillow_heif"])
        self.assertEqual(len(ran), 3)

    def test_a_second_press_does_nothing_while_it_runs(self):
        gate = threading.Event()
        self.svc.heic_installer = setupcheck.HeicInstaller(
            Path(self.svc.data), python="PYTHON", runner=lambda argv, emit: 0 if gate.wait(5) else 1)
        self.assertTrue(self.call("POST", "/api/setup/heic-install", {})[1]["started"])
        self.assertFalse(self.call("POST", "/api/setup/heic-install", {})[1]["started"])
        gate.set()
        self.wait()

    def test_output_keeps_coming_after_the_buffer_is_full(self):
        inst = setupcheck.HeicInstaller(Path(self.svc.data))
        for i in range(250):
            inst._emit("line %d" % i)
        first = inst.status(0)
        self.assertEqual((first["total"], len(first["lines"]), first["lines"][0]), (250, 200, "line 50"))
        inst._emit("line 250")
        self.assertEqual(inst.status(first["total"])["lines"], ["line 250"])

    def test_the_page_polls_the_output(self):
        self.fake_installer()
        self.call("POST", "/api/setup/heic-install", {})
        self.wait()
        status, s = self.call("GET", "/api/setup/heic?since=0")
        self.assertEqual((status, s["running"], s["ok"]), (200, False, True))
        self.assertTrue(any("running" in line for line in s["lines"]))
        status, later = self.call("GET", "/api/setup/heic?since=%d" % s["total"])
        self.assertEqual(later["lines"], [])

    def test_a_failed_install_says_so_with_the_fix(self):
        self.fake_installer(fail_at="pip")
        self.call("POST", "/api/setup/heic-install", {})
        self.wait()
        s = self.call("GET", "/api/setup/heic")[1]
        self.assertEqual((s["ok"], s["step"]), (False, "pip"))
        self.assertIn("run.py --install-heic", s["hint"])

    def test_the_install_is_refused_inside_the_code_folder(self):
        from flickrsync import config
        inst = setupcheck.HeicInstaller(Path(config.CODE_DIR) / "somewhere", runner=lambda a, e: 0)
        res = inst.run()
        self.assertFalse(res.ok)
        self.assertFalse((Path(config.CODE_DIR) / "somewhere").exists())


class FinalCheck(TabData):
    def test_it_runs_without_a_login_and_keeps_its_result(self):
        status, r = self.call("POST", "/api/setup/final-check", {})
        self.assertEqual(status, 200)
        keys = {c["key"]: c for c in r["checks"]}
        self.assertEqual(keys["safety"]["state"], "ok")
        self.assertEqual(keys["login"]["state"], "fail")  # not connected to Flickr here
        self.assertFalse(r["ok"])
        self.assertIn("package", keys)  # the first-computer note
        saved = json.loads((Path(self.svc.data) / "setup.json").read_text(encoding="utf-8"))
        self.assertEqual(saved["final_check"]["t"], r["t"])
        d = setuptab.page(self.svc, NOW)
        self.assertEqual(d["final"]["t"], r["t"])
        self.assertEqual([s for s in d["steps"] if s["n"] == 11][0]["state"], "needs_action")

    def test_the_other_computer_path_has_no_first_computer_note(self):
        self.call("POST", "/api/setup/path", {"path": "another"})
        r = self.call("POST", "/api/setup/final-check", {})[1]
        self.assertNotIn("package", {c["key"] for c in r["checks"]})

    def test_nothing_is_uploaded_or_claimed(self):
        before = self.svc.db.con.execute("SELECT count(*) FROM files WHERE status > 0").fetchone()[0]
        self.call("POST", "/api/setup/final-check", {})
        after = self.svc.db.con.execute("SELECT count(*) FROM files WHERE status > 0").fetchone()[0]
        self.assertEqual(before, after)


class ImageServer(TabData):
    """The final check's image server item: one deleted photo must not look like an unreachable server."""

    def run_with(self, sizes):
        asked = []

        class Client:
            def head_size(self, url):
                asked.append(url)
                return sizes[len(asked) - 1] if len(asked) <= len(sizes) else None

        for i in range(8):
            self.svc.catalog.upsert({"id": 900000 + i, "server": "1", "originalsecret": "s", "originalformat": "jpg"}, NOW)
        self.svc.db.con.execute("UPDATE cat.photos SET server = '1', osecret = 's', format = 'jpg'")
        self.svc.client = Client()
        result = setuptab.final_check(self.svc, NOW)
        return {c["key"]: c for c in result["checks"]}["head"]["state"], len(asked)

    def test_a_deleted_photo_is_passed_over(self):
        self.assertEqual(self.run_with([None, 1234]), ("ok", 2))

    def test_no_answer_for_any_of_five_fails(self):
        self.assertEqual(self.run_with([]), ("fail", 5))


class StartAtLogin(TabData):
    def test_step_10_follows_the_start_up_entry_not_the_saved_setting(self):
        self.svc.settings.set("start_at_login", True, NOW)
        for state, want in (("out_of_date", "optional"), ("on", "done")):
            with mock.patch.object(settingstab, "_startup", return_value={"state": state}):
                got = {s.number: s.state for s in setuptab.steps(self.svc)}
            self.assertEqual(got[10], want, state)


class DownloadFfmpeg(TabData):
    """Safety rule 7 (decision #268): the button takes nothing from the request and downloads the one pinned build."""

    def fake_installer(self):
        opened = []

        class Src:
            def __enter__(self):
                return self

            def __exit__(self, *a):
                return False

            def read(self, n=-1):
                return b""

        self.svc.ffmpeg_installer = ffmpegsetup.FfmpegInstaller(
            Path(self.svc.data), opener=lambda url: opened.append(url) or Src(), version_runner=lambda a: "x")
        return opened

    def wait(self):
        for _ in range(100):
            if not self.svc.ffmpeg_installer.running:
                return
            time.sleep(0.05)
        self.fail("the download did not finish")

    def test_the_request_body_is_ignored_and_only_the_pinned_address_is_opened(self):
        opened = self.fake_installer()
        status, body = self.call("POST", "/api/setup/ffmpeg-download",
                                 {"url": "https://evil.example/ffmpeg.zip", "path": "C:\\x", "argv": ["calc"]})
        self.assertEqual((status, body["ok"]), (200, True))
        self.wait()
        self.assertEqual(opened, [ffmpegsetup.URL])

    def test_the_route_needs_the_dashboard_header_like_every_post(self):
        import http.client
        c = http.client.HTTPConnection("127.0.0.1", self.port, timeout=10)
        c.request("POST", "/api/setup/ffmpeg-download", body="{}", headers={"Host": f"127.0.0.1:{self.port}"})
        self.assertNotEqual(c.getresponse().status, 200)
        c.close()

    def test_status_and_the_page_show_the_download(self):
        self.fake_installer()
        self.call("POST", "/api/setup/ffmpeg-download", {})
        self.wait()
        status, st = self.call("GET", "/api/setup/ffmpeg?since=0")
        self.assertEqual(status, 200)
        self.assertEqual((st["running"], st["ok"], st["step"]), (False, False, "check"))  # an empty answer is refused
        video = setuptab.page(self.svc, NOW)["video"]
        self.assertEqual(video["size"], ffmpegsetup.ZIP_SIZE)
        self.assertIsNotNone(video["failed"])

    def test_a_missing_ffmpeg_makes_step_3_block_the_start_and_is_listed(self):
        with mock.patch.object(setupcheck, "ffmpeg_ready", return_value=False):
            d = setuptab.page(self.svc, NOW)
            self.assertEqual([s["state"] for s in d["steps"] if s["n"] == 3], ["needs_action"])
            self.assertEqual({b["n"]: b["done"] for b in d["before"]}[3], False)
            with self.assertRaises(setuptab.SetupError) as ctx:
                setuptab.start_uploading(self.svc, NOW)
            self.assertIn("3", str(ctx.exception))


class Drive(TabData):
    """Step 4: location, Create folders, the tick box, Test access."""

    def setUp(self):
        super().setUp()
        self.where = Path(self.svc.data).parent / "newdrive"
        self.where.mkdir()

    def post(self, what, body=None):
        return self.call("POST", "/api/setup/drive/" + what, body or {})

    def step3(self):
        return [s for s in setuptab.steps(self.svc) if s.number == 4][0].state

    def create(self):
        self.assertEqual(self.post("location", {"location": str(self.where), "create": True})[0], 200)

    def test_create_folders_makes_only_ours(self):
        self.create()
        self.assertEqual(sorted(p.name for p in self.where.iterdir()), ["FlickrSync"])
        self.assertEqual(sorted(p.name for p in (self.where / "FlickrSync").iterdir()), sorted(setupcheck.SUBFOLDERS))
        self.assertEqual(self.svc.settings.get("drive_location"), str(self.where))
        d = setuptab.page(self.svc, NOW)["drive"]
        self.assertTrue(d["exists"] and all(f["there"] for f in d["folders"]))

    def test_without_create_an_empty_location_is_refused_and_nothing_is_made(self):
        old = self.svc.settings.get("drive_location")
        status, body = self.post("location", {"location": str(self.where)})
        self.assertEqual(status, 400)
        self.assertIn("Create folders", body["error"])
        self.assertEqual(list(self.where.iterdir()), [])
        self.assertEqual(self.svc.settings.get("drive_location"), old)

    def test_choosing_the_flickrsync_folder_itself_does_not_nest_it(self):
        self.create()
        self.assertEqual(self.post("location", {"location": str(self.where / "FlickrSync")})[0], 200)
        self.assertEqual(self.svc.settings.get("drive_location"), str(self.where))
        self.assertFalse((self.where / "FlickrSync" / "FlickrSync").exists())

    def test_bad_requests(self):
        for body in ({}, {"location": ""}, {"location": 7}, {"location": str(self.where / "nope"), "create": True}):
            self.assertEqual(self.post("location", body)[0], 400, body)
        self.assertEqual(self.post("offline", {"on": "yes"})[0], 400)

    def test_the_test_needs_the_box_where_it_cannot_be_checked(self):
        self.create()
        with mock.patch.object(setupcheck.sys, "platform", "win32"), \
                mock.patch.dict(os.environ, {"APPDATA": str(self.where)}), \
                mock.patch.object(drivecheck, "drive_roots", return_value=[self.where]):
            self.assertEqual(self.post("test")[0], 200)
            self.assertEqual(self.step3(), "needs_action")
            self.assertEqual(self.post("offline", {"on": True})[0], 200)
            self.assertIsNone(setuptab.page(self.svc, NOW)["drive"]["test"])  # an old answer isn't kept
            self.post("test")
            self.assertEqual(self.step3(), "done")  # still inside: the page's Autostart was made while "win32" was patched
        self.assertEqual(list((self.where / "FlickrSync" / "shared").glob("~flickrsync-test*")), [])

    def test_a_result_for_another_location_or_path_is_not_shown(self):
        self.create()
        self.post("test")
        self.assertIsNotNone(setuptab.page(self.svc, NOW)["drive"]["test"])
        self.call("POST", "/api/setup/path", {"path": "another"})
        self.assertIsNone(setuptab.page(self.svc, NOW)["drive"]["test"])

    def test_with_no_other_computers_found_adding_another_is_kept(self):
        self.create()
        self.call("POST", "/api/setup/path", {"path": "another"})
        with mock.patch.object(setuptab, "_peers", return_value=[]):
            self.post("test")
        d = setuptab.page(self.svc, NOW)
        self.assertEqual(d["path"], "another")
        others = [c for c in d["drive"]["test"]["checks"] if c["key"] == "others"][0]
        self.assertEqual(others["state"], "warn")

    def test_a_shared_folder_that_appears_later_is_used_at_once(self):
        self.create()
        self.svc.shared = None  # it wasn't there when FlickrSync last looked
        self.post("test")
        self.assertEqual(self.svc.shared, self.where / "FlickrSync" / "shared")

    def test_a_write_error_says_why(self):
        self.create()
        with mock.patch.object(setuptab, "drive_test", side_effect=PermissionError(13, "Access is denied")):
            status, body = self.post("test")
        self.assertEqual(status, 400)
        self.assertIn("Access is denied", body["error"])

    def test_the_linux_wording(self):
        self.create()
        res = setupcheck.run_drive_test(self.where, NOW, path="first", platform="linux", roots=[])
        text = " ".join(c.detail for c in res.checks)
        self.assertIn("sync tool", text)
        self.assertNotIn("Available offline", text)


class WordsThePageLooksFor(unittest.TestCase):
    """The page matches two sentences the app writes (decision #203). If one is reworded, change both places."""

    def read(self, name):
        return (Path(__file__).resolve().parents[1] / "flickrsync" / name).read_text(encoding="utf-8")

    def test_the_setup_tab_hides_the_unfinished_setup_banner(self):
        words = "Setup isn't finished"
        self.assertIn('state.tab === "Setup" && String(app.pause).startsWith("%s")' % words, self.read("ui/header.js"))
        self.assertIn('reason = "%s: step ' % words, self.read("services.py"))

    def test_step_3_does_not_repeat_click_test_access(self):
        self.assertIn('s.detail !== "Click Test access."', self.read("ui/setup.js"))
        self.assertIn('NEEDS, "Click Test access.")', self.read("setupcheck.py"))

    def test_the_offline_box_can_be_ticked_before_test_access(self):
        js = self.read("ui/setup.js")
        self.assertIn('disabled: !!driveBusy || !shown,\n', js)
        self.assertIn('if (unsaved) start("box", [location(false), tick]);', js)


class NoScreen(unittest.TestCase):
    def test_only_linux_without_a_display_has_no_screen(self):
        self.assertTrue(pickfolder.no_screen("linux", {}))
        self.assertFalse(pickfolder.no_screen("linux", {"DISPLAY": ":0"}))
        self.assertFalse(pickfolder.no_screen("linux", {"WAYLAND_DISPLAY": "wayland-0"}))
        self.assertFalse(pickfolder.no_screen("win32", {}))
        self.assertFalse(pickfolder.no_screen("darwin", {}))


if __name__ == "__main__":
    unittest.main()
