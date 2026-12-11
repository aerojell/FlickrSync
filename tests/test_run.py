"""Step 8c: the single-instance lock, the command line, the start-up and shutdown order, and the start-up files."""
import io
import os
import shutil
import subprocess
import sys
import tempfile
import threading
import unittest
from pathlib import Path
from unittest import mock

import support  # noqa: F401  (makes the repository importable)
from support import REPO

from flickrsync import __main__ as M
from flickrsync import config, db, recovery, setupcheck
from flickrsync import services as services_mod
from flickrsync.autostart import Result as AutoResult
from flickrsync.instance import INSTANCE_FILE, Instance
from flickrsync.setupcheck import InstallResult


class FakeServices(M.Services):
    def __init__(self, log, url="http://localhost:8765/", fail=()):
        self.log = log
        self.dashboard_url = url
        self.restart_ready = threading.Event()
        self.fail = set(fail)

    def _do(self, name):
        self.log.append(name)
        if name in self.fail:
            raise RuntimeError(name)

    def start(self): self._do("start")
    def stop(self): self._do("stop")
    def flush(self): self._do("flush")
    def shutdown_backup(self): self._do("shutdown_backup")
    def close(self): self._do("close")

    def import_package(self, source):
        self.log.append(("import", source))
        return "imported"

    def new_computer_package(self):
        self.log.append("package")
        return "package made"


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="fs-run-"))
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.data = self.tmp / "data"
        self.log = []
        self.out = []
        self.browser = []
        self.relaunched = []
        self.services = FakeServices(self.log)

    def hooks(self, **kw):
        defaults = dict(
            factory=self._factory, open_browser=self.browser.append, relaunch=self.relaunched.append,
            lower_priority=lambda: self.log.append("priority"), install_signals=lambda stop: None,
            out=self.out.append, env={"FLICKRSYNC_DATA": str(self.data)},
            wait=lambda services, stop: self.log.append("run"), sleep=lambda s: None)
        defaults.update(kw)
        return M.Hooks(**defaults)

    def _factory(self, ctx):
        self.log.append("factory")
        self.ctx = ctx
        return self.services

    def run_main(self, *argv, **kw):
        return M.main(list(argv), self.hooks(**kw))

    @property
    def said(self):
        return "\n".join(self.out)


class TestInstance(Base):
    def test_second_instance_cannot_take_the_lock(self):
        a, b = Instance(self.data), Instance(self.data)
        self.assertTrue(a.acquire())
        self.assertFalse(b.acquire())
        a.release()
        self.assertTrue(b.acquire())
        b.release()

    def test_running_reports_what_the_holder_published(self):
        a = Instance(self.data, pid=4242)
        a.acquire()
        a.publish("http://localhost:8765/")
        info = Instance(self.data).running()
        self.assertEqual(info["dashboard_url"], "http://localhost:8765/")
        self.assertEqual(info["pid"], 4242)
        a.release()
        self.assertIsNone(Instance(self.data).running())
        self.assertFalse((self.data / INSTANCE_FILE).exists())

    def test_running_is_empty_while_the_holder_is_still_starting(self):
        a = Instance(self.data)
        a.acquire()
        self.assertEqual(Instance(self.data).running(), {})
        a.release()

    def test_a_stale_instance_file_is_ignored_and_replaced(self):
        self.data.mkdir(parents=True)
        (self.data / INSTANCE_FILE).write_text('{"v": 1, "pid": 1, "dashboard_url": "http://localhost:1/"}')
        self.assertIsNone(Instance(self.data).running())  # nobody holds the lock
        a = Instance(self.data)
        self.assertTrue(a.acquire())
        self.assertFalse((self.data / INSTANCE_FILE).exists())
        a.release()

    def test_a_killed_process_releases_the_lock(self):
        code = ("import sys,time; sys.path.insert(0, sys.argv[1]);"
                "from flickrsync.instance import Instance;"
                "i = Instance(sys.argv[2]); assert i.acquire(); print('held', flush=True); time.sleep(60)")
        self.data.mkdir(parents=True)
        child = subprocess.Popen([sys.executable, "-I", "-c", code, str(REPO), str(self.data)],
                                 stdout=subprocess.PIPE, text=True)
        self.addCleanup(child.stdout.close)
        self.addCleanup(child.kill)
        self.assertEqual(child.stdout.readline().strip(), "held")
        mine = Instance(self.data)
        self.assertFalse(mine.acquire())
        child.kill()
        child.wait(10)
        self.assertTrue(mine.acquire())
        mine.release()

    def test_acquire_waits_for_the_lock(self):
        a, b = Instance(self.data), Instance(self.data)
        a.acquire()
        sleeps = []

        def sleep(s):
            sleeps.append(s)
            a.release()  # the old copy lets go during the wait

        b._sleep = sleep
        self.assertTrue(b.acquire(wait_s=5))
        self.assertEqual(len(sleeps), 1)
        b.release()

    def test_acquire_gives_up_after_the_wait(self):
        a, b = Instance(self.data), Instance(self.data)
        a.acquire()
        now = [0.0]
        b._clock = lambda: now[0]
        b._sleep = lambda s: now.__setitem__(0, now[0] + 10)
        self.assertFalse(b.acquire(wait_s=30))
        a.release()


class TestFlags(Base):
    def test_version(self):
        self.assertEqual(self.run_main("--version"), 0)
        self.assertRegex(self.said, r"^FlickrSync \d+\.\d+\.\d+")
        self.assertFalse(self.data.exists())  # touches nothing

    def test_help_and_bad_flag(self):
        with mock.patch("sys.stderr", new_callable=io.StringIO):
            with self.assertRaises(SystemExit) as cm:
                self.run_main("--no-such-flag")
        self.assertEqual(cm.exception.code, 2)
        with mock.patch("sys.stderr", new_callable=io.StringIO):
            with self.assertRaises(SystemExit):
                self.run_main("--systemd")  # only with --install-autostart

    def test_every_documented_flag_parses(self):
        for argv in (["--from-login"], ["--no-browser"], ["--debug"], ["--after-restart"], ["--restore", "latest"],
                     ["--import"], ["--import", "x.fsdb.gz"], ["--install-heic"], ["--footprint"], ["--backup-now"],
                     ["--new-computer-package"], ["--install-autostart"], ["--install-autostart", "--systemd"],
                     ["--uninstall-autostart"], ["--version"], ["--add-folder", "x"], ["--add-folder", "x", "--once"],
                     ["--add-folder", "x", "--once", "--tags", "a, b"], ["--drive-location", "x"],
                     ["--drive-location", "x", "--create"]):
            M.parse(argv)

    def test_restore_calls_recovery_and_prints_the_banner(self):
        with mock.patch.object(M.recovery, "restore_cli", return_value="Restored from x.") as rc:
            self.assertEqual(self.run_main("--restore", "latest"), 0)
        self.assertEqual(rc.call_args[0][1], "latest")
        self.assertIn("Restored from x.", self.said)

    def test_restore_refuses_while_running(self):
        held = Instance(self.data)
        held.acquire()
        self.addCleanup(held.release)
        self.assertEqual(self.run_main("--restore", "latest"), 1)
        self.assertIn("close it first", self.said)

    def test_install_heic_refuses_while_running_and_runs_when_closed(self):
        held = Instance(self.data)
        held.acquire()
        with mock.patch.object(M.setupcheck, "HeicInstaller") as inst:
            self.assertEqual(self.run_main("--install-heic"), 1)
            inst.assert_not_called()
        self.assertIn("close it first", self.said)
        held.release()
        ok = InstallResult(ok=True, output=["done"])
        with mock.patch.object(M.setupcheck, "HeicInstaller") as inst:
            inst.return_value.run.return_value = ok
            self.assertEqual(self.run_main("--install-heic"), 0)
        self.assertIn("done", self.said)

    def test_install_heic_holds_the_lock_while_it_runs(self):
        seen = []

        def run():
            seen.append(Instance(self.data).running() is not None)
            return InstallResult(ok=False, step="pip", hint="try again")

        with mock.patch.object(M.setupcheck, "HeicInstaller") as inst:
            inst.return_value.run.side_effect = run
            self.assertEqual(self.run_main("--install-heic"), 1)
        self.assertEqual(seen, [True])
        self.assertIn("try again", self.said)
        self.assertIsNone(Instance(self.data).running())

    def test_import_refuses_while_running(self):
        held = Instance(self.data)
        held.acquire()
        self.addCleanup(held.release)
        self.assertEqual(self.run_main("--import"), 1)
        self.assertNotIn("factory", self.log)

    def test_import_goes_through_the_services(self):
        self.assertEqual(self.run_main("--import", "pkg.fsdb.gz"), 0)
        self.assertIn(("import", "pkg.fsdb.gz"), self.log)
        self.assertEqual(self.run_main("--import"), 0)
        self.assertIn(("import", None), self.log)
        self.assertIn("imported", self.said)
        self.assertIsNone(Instance(self.data).running())  # the lock is let go

    def test_the_other_commands_run_beside_the_app(self):
        held = Instance(self.data)
        held.acquire()
        self.addCleanup(held.release)
        self.assertEqual(self.run_main("--footprint"), 0)
        self.assertIn("On this computer", self.said)
        self.assertEqual(self.run_main("--backup-now"), 0)

    def test_new_computer_package_refuses_beside_the_app_and_runs_when_closed(self):
        held = Instance(self.data)
        held.acquire()
        self.assertEqual(self.run_main("--new-computer-package"), 1)  # it could migrate the live databases
        self.assertNotIn("factory", self.log)
        held.release()
        self.assertEqual(self.run_main("--new-computer-package"), 0)
        self.assertIn("package", self.log)
        self.assertIn("package made", self.said)

    def test_only_one_command_at_a_time(self):
        for argv in (["--import", "--restore", "latest"], ["--footprint", "--install-autostart"]):
            with mock.patch("sys.stderr", new_callable=io.StringIO) as err:
                with self.assertRaises(SystemExit):
                    self.run_main(*argv)
            self.assertIn("one command at a time", err.getvalue())

    def test_new_computer_package_does_not_repair_files(self):
        with mock.patch.object(M.recovery, "startup") as st:
            self.run_main("--new-computer-package")
        st.assert_not_called()

    def test_install_and_uninstall_autostart(self):
        with mock.patch.object(M.autostart_mod, "Autostart") as cls:
            cls.return_value.install.return_value = AutoResult(True, "On from your next sign-in")
            cls.return_value.uninstall.return_value = AutoResult(False, "can't")
            self.assertEqual(self.run_main("--install-autostart"), 0)
            self.assertEqual(cls.return_value.install.call_args[0][0], None)
            self.assertEqual(self.run_main("--uninstall-autostart"), 1)
        self.assertIn("next sign-in", self.said)

    def test_systemd_starts_the_service_only_when_no_copy_runs(self):
        with mock.patch.object(M.autostart_mod, "Autostart") as cls:
            cls.return_value.install.return_value = AutoResult(True, "ok")
            self.run_main("--install-autostart", "--systemd")
            self.assertTrue(cls.return_value.install.call_args.kwargs["start_now"])
            self.assertEqual(cls.return_value.install.call_args[0][0], M.autostart_mod.SYSTEMD)
            held = Instance(self.data)
            held.acquire()
            try:
                self.run_main("--install-autostart", "--systemd")
            finally:
                held.release()
            self.assertFalse(cls.return_value.install.call_args.kwargs["start_now"])


class TestFolderCommands(Base):
    """``--add-folder`` and ``--drive-location`` (decisions #130, #174), with the real services."""

    def setUp(self):
        super().setUp()
        self.photos = self.tmp / "photos"
        self.photos.mkdir()
        self.drive = self.tmp / "drive"
        self.drive.mkdir()

    def real(self, ctx):
        return services_mod.RealServices(ctx, local_apps_root=self.tmp / "local-apps", serve=False)

    def command(self, *argv):
        self.out.clear()
        return self.run_main(*argv, factory=self.real)

    def folders(self):
        database = db.Database(self.data)
        try:
            return [tuple(r) for r in database.con.execute("SELECT path, mode, tags FROM folders ORDER BY id")]
        finally:
            database.close()

    def location(self):
        ident = config.load_identity(self.data, 0)
        return config.Settings(self.data, ident.computer_id).get("drive_location")

    def test_add_a_watched_folder_and_refuse_it_twice(self):
        self.assertEqual(self.command("--add-folder", str(self.photos)), 0)
        self.assertIn("watched folder", self.said)
        self.assertEqual(self.folders(), [(str(self.photos), db.MODE.WATCHED, None)])
        self.assertEqual(self.command("--add-folder", str(self.photos)), 1)
        self.assertIn("already added", self.said)
        self.assertIsNone(Instance(self.data).running())  # the lock is let go

    def test_add_once_with_tags(self):
        self.assertEqual(self.command("--add-folder", str(self.photos), "--once", "--tags", " holiday, 2019,,holiday "), 0)
        self.assertEqual(self.folders(), [(str(self.photos), db.MODE.ONCE, '["holiday", "2019"]')])
        self.assertIn("holiday, 2019", self.said)

    def test_a_bad_folder_or_tag_adds_nothing(self):
        for argv in (["--add-folder", str(self.tmp / "missing")], ["--add-folder", "  "],
                     ["--add-folder", str(self.photos), "--once", "--tags", 'a "quoted" tag']):
            self.assertEqual(self.command(*argv), 1, argv)
        self.assertEqual(self.folders(), [])

    def test_flickrsyncs_own_folders_are_refused(self):
        (self.data / "work").mkdir(parents=True)
        for path in (self.data, self.data / "work", REPO / "docs"):
            self.assertEqual(self.command("--add-folder", str(path)), 1, path)
            self.assertIn("own code or data folder", self.said)
        self.assertEqual(self.folders(), [])

    def test_own_folders_are_refused_in_other_capitals(self):
        work = self.data / "work"
        work.mkdir(parents=True)
        typed = str(work).upper()
        if not os.path.isdir(typed):
            self.skipTest("this disk tells capitals apart")
        self.assertEqual(self.command("--add-folder", typed), 1)
        self.assertIn("own code or data folder", self.said)

    def test_a_name_that_is_not_utf8_is_refused_in_words(self):
        self.assertEqual(self.command("--add-folder", str(self.photos / ("Andr" + chr(0xDCE9)))), 1)
        self.assertIn("isn't valid UTF-8", self.said)
        self.said.encode("utf-8")  # and the message itself can be printed
        self.assertEqual(self.folders(), [])

    def test_another_computer_does_not_make_the_folders(self):
        self.data.mkdir(parents=True)
        state = setupcheck.SetupState.load(self.data)
        state.path = setupcheck.ANOTHER
        state.save(self.data)
        self.assertEqual(self.command("--drive-location", str(self.drive), "--create"), 1)
        self.assertIn("Leave out --create", self.said)
        self.assertFalse((self.drive / "FlickrSync").exists())

    def test_a_bad_saved_location_can_be_put_right(self):
        self.assertEqual(self.command("--add-folder", str(self.photos)), 0)  # makes the data folder
        ident = config.load_identity(self.data, 0)
        settings = config.Settings(self.data, ident.computer_id)
        settings.set("drive_location", str(self.tmp), 1)  # holds the data folder: saved before it was refused
        settings.save()
        self.assertEqual(self.command("--add-folder", str(self.drive)), 1)  # nothing else can open the databases
        setupcheck.create_folders(self.drive)
        self.assertEqual(self.command("--drive-location", str(self.drive)), 0, self.said)
        self.assertEqual(self.location(), str(self.drive))
        self.assertIn("uploaded twice", self.said)

    def test_refused_while_flickrsync_runs(self):
        held = Instance(self.data)
        held.acquire()
        self.addCleanup(held.release)
        for argv in (["--add-folder", str(self.photos)], ["--drive-location", str(self.drive), "--create"]):
            self.assertEqual(self.command(*argv), 1)
            self.assertIn("close it first", self.said)
        self.assertFalse((self.drive / "FlickrSync").exists())

    def test_the_flags_need_their_command(self):
        for argv in (["--once"], ["--add-folder", "x", "--tags", "a"], ["--create"]):
            with mock.patch("sys.stderr", new_callable=io.StringIO):
                with self.assertRaises(SystemExit):
                    self.run_main(*argv)

    def test_a_location_without_the_folder_needs_create(self):
        self.assertEqual(self.command("--drive-location", str(self.drive)), 1)
        self.assertIn("--create", self.said)
        self.assertFalse((self.drive / "FlickrSync").exists())
        self.assertEqual(self.command("--drive-location", str(self.drive), "--create"), 0)
        for name in setupcheck.SUBFOLDERS:
            self.assertTrue((self.drive / "FlickrSync" / name).is_dir(), name)
        self.assertEqual(self.location(), str(self.drive))

    def test_a_second_computer_uses_the_folder_that_is_there(self):
        setupcheck.create_folders(self.drive)
        # naming the FlickrSync folder itself means the location around it
        self.assertEqual(self.command("--drive-location", str(self.drive / "FlickrSync")), 0)
        self.assertEqual(self.location(), str(self.drive))
        self.assertFalse((self.drive / "FlickrSync" / "FlickrSync").exists())
        other = self.tmp / "other drive"
        other.mkdir()
        setupcheck.create_folders(other)
        self.assertEqual(self.command("--drive-location", str(other)), 0)
        self.assertIn(f"It was {self.drive}", self.said)

    def test_a_location_holding_flickrsyncs_data_is_refused(self):
        self.assertEqual(self.command("--drive-location", str(self.tmp), "--create"), 1)
        self.assertIn("data folder is inside", self.said)
        self.assertFalse((self.tmp / "FlickrSync").exists())
        self.assertIsNone(self.location())


class TestRun(Base):
    def test_start_up_and_shutdown_order(self):
        order = []
        self.services.start = lambda: order.append("start")
        for name in ("stop", "flush", "shutdown_backup", "close"):
            setattr(self.services, name, (lambda n: lambda: order.append(n))(name))
        with mock.patch.object(M.recovery, "startup", wraps=recovery.startup) as st, \
                mock.patch.object(M.backup.Backups, "close", autospec=True,
                                  side_effect=lambda self_: order.append("backups.close")), \
                mock.patch.object(M.db.Database, "close", autospec=True,
                                  side_effect=lambda self_: order.append("database.close")):
            self.assertEqual(self.run_main(), 0)
        self.assertEqual(self.log, ["priority", "factory", "run"])
        self.assertEqual(order, ["start", "stop", "flush", "shutdown_backup", "close", "backups.close",
                                 "database.close"])
        st.assert_called_once()
        self.assertIsNone(Instance(self.data).running())  # the lock is let go
        self.assertEqual(self.relaunched, [])

    def test_recovery_runs_before_the_database_opens_and_hands_over_before_migrate(self):
        order = []
        real_db = db.Database

        def database(folder, **kw):
            order.append("database")
            self.assertTrue(callable(kw["before_migrate"]))
            self.assertEqual(kw["before_migrate"].__name__, "before_migrate")
            return real_db(folder, **kw)

        with mock.patch.object(M.recovery, "startup", side_effect=lambda *a, **k: order.append("recovery")), \
                mock.patch.object(M.db, "Database", side_effect=database):
            self.run_main()
        self.assertEqual(order, ["recovery", "database"])

    def test_the_lock_is_held_and_the_address_published_while_running(self):
        seen = {}

        def wait(services, stop):
            seen["info"] = Instance(self.data).running()

        self.run_main(wait=wait)
        self.assertEqual(seen["info"]["dashboard_url"], "http://localhost:8765/")

    def test_browser_opens_only_on_a_manual_start(self):
        self.run_main()
        self.assertEqual(self.browser, ["http://localhost:8765/"])
        for flag in ("--from-login", "--no-browser"):
            self.browser.clear()
            self.run_main(flag)
            self.assertEqual(self.browser, [], flag)
        self.run_main("--after-restart")
        self.assertEqual(self.browser, [])

    def test_from_login_records_the_start(self):
        with mock.patch.object(M.autostart_mod, "Autostart") as cls:
            self.run_main("--from-login")
        cls.return_value.record_login_start.assert_called_once()
        with mock.patch.object(M.autostart_mod, "Autostart") as cls:
            self.run_main()
        cls.return_value.record_login_start.assert_not_called()

    def test_a_second_launch_opens_the_running_dashboard_and_exits_zero(self):
        first = Instance(self.data)
        first.acquire()
        first.publish("http://localhost:8766/")
        self.addCleanup(first.release)
        self.assertEqual(self.run_main(), 0)
        self.assertEqual(self.browser, ["http://localhost:8766/"])
        self.assertNotIn("factory", self.log)
        self.assertIn("already running", self.said)
        self.browser.clear()
        self.assertEqual(self.run_main("--from-login"), 0)  # a service's restart must not loop, nor open a browser
        self.assertEqual(self.run_main("--no-browser"), 0)
        self.assertEqual(self.browser, [])

    def test_a_probe_holding_the_lock_for_an_instant_does_not_stop_a_real_launch(self):
        probe = Instance(self.data)
        probe.acquire()
        self.hooks_sleeps = []

        def sleep(s):
            self.hooks_sleeps.append(s)
            probe.release()  # the probe lets go during the launch's retry

        self.assertEqual(self.run_main(sleep=sleep), 0)
        self.assertIn("factory", self.log)

    def test_the_other_copy_ending_between_the_two_checks_still_starts(self):
        real = Instance.running
        calls = []

        def running(inst):
            calls.append(1)
            return None  # the holder has just gone

        first = Instance(self.data)
        first.acquire()
        now = [0.0]

        def clock():
            now[0] += 1.0  # run past the short retry at once
            return now[0]

        def sleep(s):
            pass

        orig_acquire = Instance.acquire
        state = {"n": 0}

        def acquire(inst, wait_s=0.0):
            state["n"] += 1
            if state["n"] == 2:
                first.release()
            return orig_acquire(inst, wait_s)

        with mock.patch.object(Instance, "running", running), mock.patch.object(Instance, "acquire", acquire):
            self.assertEqual(self.run_main(clock=clock, sleep=sleep), 0)
        self.assertEqual(calls, [1])
        self.assertIn("factory", self.log)
        self.assertNotIn("already running", self.said)

    def test_signals_are_caught_before_the_services_start(self):
        order = []
        self.services.start = lambda: order.append("start")
        self.run_main(install_signals=lambda stop: order.append("signals"))
        self.assertEqual(order[:2], ["signals", "start"])

    def test_a_stop_during_start_up_skips_the_wait_but_still_shuts_down(self):
        waited = []

        def install(stop):
            stop.set()

        self.run_main(install_signals=install, wait=lambda s, st: waited.append(1))
        self.assertEqual(waited, [])
        self.assertIn("close", self.log)

    def test_a_failed_relaunch_is_reported_not_raised(self):
        def wait(services, stop):
            services.restart_ready.set()

        def relaunch(extra):
            raise OSError("blocked")

        self.assertEqual(self.run_main(wait=wait, relaunch=relaunch), 0)
        self.assertIn("could not start again", self.said)

    def test_a_second_launch_while_the_first_is_still_starting(self):
        first = Instance(self.data)
        first.acquire()
        self.addCleanup(first.release)
        self.assertEqual(self.run_main(), 0)
        self.assertEqual(self.browser, [])

    def test_restart_ready_releases_the_lock_then_relaunches(self):
        seen = []

        def wait(services, stop):
            services.restart_ready.set()

        def relaunch(extra):
            seen.append((Instance(self.data).running(), list(extra)))

        self.run_main("--debug", wait=wait, relaunch=relaunch)
        self.assertEqual(seen, [(None, ["--debug"])])  # the lock was already free

    def test_a_stop_request_never_relaunches(self):
        def wait(services, stop):
            services.restart_ready.set()
            stop.set()

        self.run_main(wait=wait)
        self.assertEqual(self.relaunched, [])

    def test_quit_wins_over_a_restart_that_was_also_pending(self):
        def wait(services, stop):
            services.restart_ready.set()
            services.quit_ready = threading.Event()
            services.quit_ready.set()

        self.run_main(wait=wait)
        self.assertEqual(self.relaunched, [])

    def test_after_restart_waits_for_the_lock(self):
        old = Instance(self.data)
        old.acquire()
        sleeps = []
        hooks = self.hooks(sleep=lambda s: (sleeps.append(s), old.release()))
        self.assertEqual(M.main(["--after-restart"], hooks), 0)
        self.assertEqual(len(sleeps), 1)
        self.assertIn("factory", self.log)
        self.assertEqual(self.browser, [])

    def test_after_restart_gives_up_quietly(self):
        old = Instance(self.data)
        old.acquire()
        self.addCleanup(old.release)
        now = [0.0]
        hooks = self.hooks(clock=lambda: now[0], sleep=lambda s: now.__setitem__(0, now[0] + 20))
        self.assertEqual(M.main(["--after-restart"], hooks), 0)
        self.assertNotIn("factory", self.log)

    def test_a_failing_shutdown_step_does_not_skip_the_rest(self):
        self.services.fail = {"stop", "flush"}
        self.assertEqual(self.run_main(), 0)
        self.assertEqual([x for x in self.log if x in ("stop", "flush", "shutdown_backup", "close")],
                         ["stop", "flush", "shutdown_backup", "close"])
        self.assertIsNone(Instance(self.data).running())

    def test_a_failure_while_starting_still_shuts_down_and_lets_go(self):
        self.services.fail = {"start"}
        with self.assertRaises(RuntimeError):
            self.run_main()
        self.assertIn("close", self.log)
        self.assertIsNone(Instance(self.data).running())

    def test_a_newer_database_stops_with_the_restore_hint(self):
        err = db.NewerDatabase("state.db", 9, 5)
        with mock.patch.object(M.db, "Database", side_effect=err):
            self.assertEqual(self.run_main(), 1)
        self.assertIn("--restore latest", self.said)
        self.assertNotIn("factory", self.log)
        self.assertIsNone(Instance(self.data).running())

    def test_missing_services_say_so_plainly(self):
        with mock.patch.object(M.importlib, "import_module", side_effect=ImportError("no")):
            self.assertEqual(self.run_main(factory=M.default_factory), 1)
        self.assertIn("aren't built yet", self.said)

    def test_the_context_has_what_services_need(self):
        self.run_main()
        c = self.ctx
        self.assertEqual(c.data, self.data)
        self.assertEqual(c.settings.computer_id, c.identity.computer_id)
        self.assertIs(c.backups.computer, c.identity.computer_id)

    def test_nothing_is_written_into_the_code_folder(self):
        before = sorted(p.name for p in REPO.iterdir())
        self.run_main("--footprint")
        self.assertEqual(sorted(p.name for p in REPO.iterdir()), before)


class TestStartFiles(unittest.TestCase):
    def read(self, name):
        return (REPO / name).read_bytes()

    def test_the_files_exist_with_the_right_endings(self):
        cmd = self.read("Start FlickrSync.cmd")
        self.assertIn(b"\r\n", cmd)
        self.assertNotIn(b"\n", cmd.replace(b"\r\n", b""))
        for name in ("start-flickrsync.sh", "Start FlickrSync.command"):
            data = self.read(name)
            self.assertTrue(data.startswith(b"#!/bin/sh\n"), name)
            self.assertNotIn(b"\r", data, name)

    def test_the_files_are_plain_ascii(self):
        for name in ("Start FlickrSync.cmd", "start-flickrsync.sh", "Start FlickrSync.command"):
            self.read(name).decode("ascii")

    def test_they_check_python_3_14_and_never_create_the_environment(self):
        for name in ("Start FlickrSync.cmd", "start-flickrsync.sh"):
            text = self.read(name).decode()
            self.assertIn("(3, 14)", text, name)
            self.assertIn("FLICKRSYNC_DATA", text, name)
            self.assertIn("venv", text, name)
            self.assertNotIn("-m venv", text, name)
            self.assertNotIn("pip", text.replace("pip install", "").lower().replace("run.py --install-heic", ""), name)
        cmd = self.read("Start FlickrSync.cmd").decode()
        self.assertEqual(cmd.count("winget install"), 2)  # the printed hint and the one fixed command
        self.assertIn('/i "%ANSWER%"=="y"', cmd)  # only after the user types y
        self.assertLess(cmd.index('call :try "py"'), cmd.index('call :try "python"'))

    def test_the_wrapper_passes_arguments_on(self):
        self.assertIn('"$@"', self.read("start-flickrsync.sh").decode())
        self.assertIn("%*", self.read("Start FlickrSync.cmd").decode())
        self.assertIn('"$@"', self.read("Start FlickrSync.command").decode())

    def _copy_to_odd_folder(self, tmp: Path) -> Path:
        odd = tmp / "Flickr Sync \u00e9t\u00e9 \u00fc"
        shutil.copytree(REPO, odd, ignore=shutil.ignore_patterns(".git", "__pycache__", "docs", "tests"))
        return odd

    @unittest.skipUnless(os.name == "nt", "the .cmd file is for Windows")
    def test_real_run_of_the_cmd_file(self):
        with tempfile.TemporaryDirectory() as tmp:
            odd = self._copy_to_odd_folder(Path(tmp))
            env = dict(os.environ, FLICKRSYNC_DATA=str(Path(tmp) / "data"))
            r = subprocess.run(["cmd.exe", "/c", "call", str(odd / "Start FlickrSync.cmd"), "--version"],
                               capture_output=True, text=True, env=env, stdin=subprocess.DEVNULL, timeout=60)
            self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
            self.assertIn("FlickrSync", r.stdout)

    @unittest.skipUnless(os.name == "nt", "the .cmd file is for Windows")
    def test_cmd_file_without_python_prints_the_steps(self):
        with tempfile.TemporaryDirectory() as tmp:
            odd = self._copy_to_odd_folder(Path(tmp))
            env = dict(os.environ, FLICKRSYNC_DATA=str(Path(tmp) / "data"),
                       PATH=os.environ.get("SystemRoot", r"C:\Windows") + r"\System32")
            r = subprocess.run(["cmd.exe", "/c", "call", str(odd / "Start FlickrSync.cmd")],
                               capture_output=True, text=True, env=env, stdin=subprocess.DEVNULL, timeout=60)
            self.assertEqual(r.returncode, 1)
            self.assertIn("needs Python 3.14", r.stdout)
            self.assertIn("winget install Python.Python.3.14", r.stdout)

    def test_real_run_of_the_sh_files(self):
        sh = shutil.which("sh")
        if not sh:
            self.skipTest("no sh")
        with tempfile.TemporaryDirectory() as tmp:
            odd = self._copy_to_odd_folder(Path(tmp))
            env = dict(os.environ, FLICKRSYNC_DATA=str(Path(tmp) / "data"),  # this Python first: an older one may be on PATH
                       PATH=os.path.dirname(sys.executable) + os.pathsep + os.environ.get("PATH", ""))
            for name in ("start-flickrsync.sh", "Start FlickrSync.command"):
                r = subprocess.run([sh, name, "--version"], cwd=odd, capture_output=True, text=True, env=env,
                                   stdin=subprocess.DEVNULL, timeout=60)
                self.assertEqual(r.returncode, 0, (name, r.stdout, r.stderr))
                self.assertIn("FlickrSync", r.stdout)

    def test_real_run_py(self):
        r = subprocess.run([sys.executable, "-I", str(REPO / "run.py"), "--version"], capture_output=True, text=True,
                           timeout=60)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(r.stdout.strip(), "FlickrSync " + (REPO / "VERSION").read_text().strip())


class RestartInterpreter(unittest.TestCase):
    """A restart picks up HEIC support installed while FlickrSync was running (decision #159)."""

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.data = Path(tmp.name)
        self.venv_py = setupcheck.venv_python(self.data)

    def install(self):
        site = (self.data / "venv" / "Lib" / "site-packages" if os.name == "nt"
                else self.data / "venv" / "lib" / "python3" / "site-packages")
        for name in ("PIL", "pillow_heif"):
            (site / name).mkdir(parents=True)
        self.venv_py.parent.mkdir(parents=True, exist_ok=True)
        self.venv_py.write_bytes(b"")

    def choose(self, **run):
        with mock.patch.object(M.subprocess, "run", **run):
            return M.restart_interpreter(self.data)

    def test_without_the_packages_it_is_the_python_running_now(self):
        self.assertEqual(self.choose(side_effect=AssertionError("not asked")), sys.executable)

    def test_once_installed_it_is_flickrsyncs_own(self):
        self.install()
        self.assertEqual(self.choose(return_value=mock.Mock(returncode=0)), str(self.venv_py))

    def test_an_environment_that_does_not_work_is_not_used(self):
        self.install()
        self.assertEqual(self.choose(return_value=mock.Mock(returncode=1)), sys.executable)
        self.assertEqual(self.choose(side_effect=OSError("no base Python")), sys.executable)

    def test_relaunch_starts_with_it(self):
        with mock.patch.object(M, "restart_interpreter", return_value="the-venv-python"), \
                mock.patch.object(M.subprocess, "Popen") as popen:
            M.relaunch(["--debug"])
        cmd = popen.call_args[0][0]
        self.assertEqual((cmd[0], cmd[2:]), ("the-venv-python", ["--after-restart", "--debug"]))


if __name__ == "__main__":
    unittest.main()
