"""flickrsync.autostart: the start-at-login entry on Windows, macOS and Linux (decision #90)."""
import os
import plistlib
import shutil
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path

import support  # noqa: F401
from flickrsync import autostart as A
from flickrsync import setupcheck


class Runner:
    """Records the commands and answers them."""

    def __init__(self, code=0, out=""):
        self.calls = []
        self.code, self.out = code, out

    def __call__(self, args):
        self.calls.append(list(args))
        return self.code, self.out


class Base(unittest.TestCase):
    CODE_NAME = "code"

    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.dir = Path(self._tmp.name)
        self.home = self.dir / "home"
        self.appdata = self.dir / "appdata"
        self.data = self.dir / "data"
        self.code = self.dir / self.CODE_NAME
        for d in (self.home, self.appdata, self.data, self.code):
            d.mkdir()
        (self.code / "run.py").write_text("print('hi')\n")
        self.python = self.dir / "py" / "python3"
        self.python.parent.mkdir()
        self.python.write_text("")
        self.runner = Runner()
        self.current = self.python

    def make(self, platform, **kw):
        env = {"APPDATA": str(self.appdata)}
        env.update(kw.pop("env", {}))
        return A.Autostart(self.data, platform=platform, env=env, home=self.home, code_dir=self.code,
                           interpreter=lambda: self.current, runner=self.runner, **kw)

    def tree(self):
        return {str(p.relative_to(self.dir)) for p in self.dir.rglob("*") if p.is_file()}


NASTY = 'we "ird" & <b> $HOME %d `x` \\ é'


class Texts(unittest.TestCase):
    def test_windows_script_quotes_every_path_for_vbscript(self):
        data = A.render(A.WINDOWS, 'C:\\My "code" & more\\é', 'C:\\Py thon\\pythonw.exe')
        self.assertEqual(data[:2], b"\xff\xfe")
        text = data.decode("utf-16")
        self.assertIn('shell.Run """C:\\Py thon\\pythonw.exe"" ""C:\\My """"code"""" & more\\é\\run.py"" --from-login", 0, False', text)
        self.assertIn("\r\n", text)
        self.assertEqual(A.read_marker(data), ('C:\\My "code" & more\\é', 'C:\\Py thon\\pythonw.exe'))

    def test_macos_plist_is_valid_and_has_the_background_settings(self):
        data = A.render(A.MACOS, "/Users/me/" + NASTY, "/usr/bin/python3")
        info = plistlib.loads(data)
        self.assertEqual(info["Label"], "com.flickrsync.agent")
        self.assertEqual(info["ProgramArguments"],
                         ["/usr/bin/python3", str(Path("/Users/me/" + NASTY) / "run.py"), "--from-login"])
        self.assertEqual((info["RunAtLoad"], info["ProcessType"], info["LowPriorityIO"], info["Nice"]),
                         (True, "Background", True, 10))
        self.assertNotIn("KeepAlive", info)
        self.assertEqual(A.read_marker(data), ("/Users/me/" + NASTY, "/usr/bin/python3"))

    def test_marker_never_holds_double_hyphens_so_it_fits_in_an_xml_comment(self):
        data = A.render(A.MACOS, "/Users/me/a--b", "/usr/bin/python3")
        comment = data.decode().split("<!--")[1].split("-->")[0]
        self.assertNotIn("--", comment)
        plistlib.loads(data)

    def test_desktop_entry_is_niced_and_escapes_the_exec_line(self):
        data = A.render(A.DESKTOP, "/home/me/" + NASTY, "/usr/bin/python3")
        text = data.decode()
        exec_line = [l for l in text.splitlines() if l.startswith("Exec=")][0]
        self.assertTrue(exec_line.startswith('Exec=nice -n 10 "/usr/bin/python3" "'))
        self.assertTrue(exec_line.endswith('run.py" "--from-login"'))
        self.assertIn("%%d", exec_line)  # a percent sign is doubled
        self.assertIn('\\\\"', exec_line)  # a quote: backslash (escaped twice) then the quote
        self.assertIn("\\\\$HOME", exec_line)
        self.assertIn("Terminal=false", text)
        self.assertEqual(A.read_marker(data), ("/home/me/" + NASTY, "/usr/bin/python3"))

    def test_systemd_unit_is_low_priority_and_restarts_on_failure(self):
        data = A.render(A.SYSTEMD, "/home/me/" + NASTY, "/usr/bin/python3")
        text = data.decode()
        for line in ("Nice=10", "IOSchedulingClass=idle", "Restart=on-failure", "WantedBy=default.target"):
            self.assertIn(line, text)
        exec_line = [l for l in text.splitlines() if l.startswith("ExecStart=")][0]
        self.assertIn("%%d", exec_line)
        self.assertIn("$$HOME", exec_line)
        self.assertIn('\\"ird\\"', exec_line)
        self.assertTrue(exec_line.endswith('"--from-login"'))

    def test_a_file_without_the_marker_isnt_ours(self):
        for data in (b"", b"[Desktop Entry]\nExec=something\n", "' FlickrSync autostart v1 not json".encode(),
                     b"# FlickrSync autostart v1 [1, 2]"):
            self.assertIsNone(A.read_marker(data), data)

    def test_unknown_kind_is_refused(self):
        with self.assertRaises(ValueError):
            A.render("amiga", "/a", "/b")


class Status(Base):
    def test_off_until_installed_then_on_without_starting_anything(self):
        auto = self.make("win32")
        self.assertEqual(auto.status().state, A.OFF)
        res = auto.install()
        self.assertTrue(res.ok, res.message)
        self.assertIn("next sign-in", res.message)
        self.assertFalse(res.started_now)
        st = auto.status()
        self.assertEqual((st.state, st.kind, st.started_from_login), (A.ON, A.WINDOWS, False))
        self.assertEqual(self.runner.calls, [])  # no command at all on Windows

    def test_the_chip_changes_after_the_app_starts_from_the_entry(self):
        auto = self.make("win32")
        auto.install()
        auto.record_login_start(1_800_000_000)
        self.assertTrue(auto.status().started_from_login)
        auto.install()  # turning it on again starts the wait over
        self.assertFalse(auto.status().started_from_login)
        auto.record_login_start(1_800_000_001)
        auto.uninstall()
        self.assertFalse(auto.status().started_from_login)

    def test_out_of_date_reasons_and_fix(self):
        auto = self.make("win32")
        auto.install()
        # the interpreter FlickrSync would use now is another one (HEIC support installed)
        other = self.dir / "py" / "venvpython"
        other.write_text("")
        self.current = other
        st = auto.status()
        self.assertEqual(st.state, A.OUT_OF_DATE)
        self.assertIn("different Python", st.reason)
        self.assertTrue(auto.install().ok)
        self.assertEqual(auto.status().state, A.ON)
        # the old interpreter disappears
        self.current = self.python
        other.unlink()
        auto.install()
        self.assertEqual(auto.status().state, A.ON)
        self.python.unlink()
        self.assertIn("missing", auto.status().reason)
        self.python.write_text("")
        # the folder moved: the entry names a folder that is gone, and this copy is elsewhere
        moved = self.dir / "moved"
        shutil.copytree(self.code, moved)
        shutil.rmtree(self.code)
        auto2 = A.Autostart(self.data, platform="win32", env={"APPDATA": str(self.appdata)}, home=self.home,
                            code_dir=moved, interpreter=lambda: self.current, runner=self.runner)
        st = auto2.status()
        self.assertEqual(st.state, A.OUT_OF_DATE)
        self.assertIn("moved", st.reason)
        self.assertTrue(auto2.install().ok)
        self.assertEqual(auto2.status().state, A.ON)

    def test_an_entry_for_another_clone_is_out_of_date_even_if_that_folder_exists(self):
        auto = self.make("win32")
        auto.install()
        other = self.dir / "other-clone"
        shutil.copytree(self.code, other)
        auto2 = A.Autostart(self.data, platform="win32", env={"APPDATA": str(self.appdata)}, home=self.home,
                            code_dir=other, interpreter=lambda: self.current, runner=self.runner)
        self.assertIn("moved", auto2.status().reason)

    def test_an_edited_entry_is_out_of_date(self):
        auto = self.make("darwin")
        auto.install()
        path = auto.path_for(A.MACOS)
        path.write_bytes(path.read_bytes().replace(b"<true/>", b"<false/>", 1))
        st = auto.status()
        self.assertEqual(st.state, A.OUT_OF_DATE)
        self.assertIn("edited", st.reason)

    def test_unsupported_system(self):
        auto = self.make("freebsd14")
        self.assertEqual(auto.status().state, A.UNSUPPORTED)
        res = auto.install()
        self.assertFalse(res.ok)
        self.assertFalse(auto.uninstall().ok)
        self.assertEqual(self.tree(), {str(Path("code") / "run.py"), str(Path("py") / "python3")})


class ForeignFiles(Base):
    def test_a_foreign_file_is_never_overwritten_or_removed(self):
        auto = self.make("win32")
        path = auto.path_for(A.WINDOWS)
        path.parent.mkdir(parents=True)
        path.write_bytes(b"MsgBox 'mine'\r\n")
        st = auto.status()
        self.assertEqual((st.state, st.path), (A.BLOCKED, path))
        res = auto.install()
        self.assertFalse(res.ok)
        self.assertIn("another file", res.message.lower())
        res = auto.uninstall()
        self.assertFalse(res.ok)
        self.assertEqual(path.read_bytes(), b"MsgBox 'mine'\r\n")

    def test_a_foreign_file_of_the_other_linux_kind_is_left_when_switching(self):
        auto = self.make("linux", env={"DISPLAY": ":0"})
        other = auto.path_for(A.SYSTEMD)
        other.parent.mkdir(parents=True)
        other.write_text("[Unit]\nDescription=mine\n")
        self.assertTrue(auto.install(A.DESKTOP).ok)
        self.assertEqual(other.read_text(), "[Unit]\nDescription=mine\n")
        self.assertEqual(self.runner.calls, [])  # nothing of ours to disable


class Linux(Base):
    def test_the_kind_follows_the_session(self):
        self.assertEqual(self.make("linux", env={"DISPLAY": ":0"}).default_kind(), A.DESKTOP)
        self.assertEqual(self.make("linux", env={"WAYLAND_DISPLAY": "wayland-0"}).default_kind(), A.DESKTOP)
        self.assertEqual(self.make("linux", env={"XDG_SESSION_TYPE": "tty"}).default_kind(), A.SYSTEMD)
        self.assertEqual(self.make("linux").default_kind(), A.SYSTEMD)
        self.assertEqual(self.make("darwin").default_kind(), A.MACOS)

    def test_the_wrong_kind_for_the_system_is_refused(self):
        with self.assertRaises(ValueError):
            self.make("win32").install(A.SYSTEMD)
        with self.assertRaises(ValueError):
            self.make("linux").install(A.MACOS)

    def test_desktop_entry_goes_in_the_autostart_folder_and_runs_no_command(self):
        auto = self.make("linux", env={"DISPLAY": ":0"})
        res = auto.install()
        self.assertTrue(res.ok)
        self.assertEqual(res.path, self.home / ".config" / "autostart" / "flickrsync.desktop")
        self.assertEqual(self.runner.calls, [])
        self.assertEqual(auto.status().state, A.ON)

    def test_xdg_config_home_is_respected(self):
        auto = self.make("linux", env={"DISPLAY": ":0", "XDG_CONFIG_HOME": str(self.dir / "xdg")})
        self.assertEqual(auto.install().path, self.dir / "xdg" / "autostart" / "flickrsync.desktop")

    def test_service_is_enabled_but_not_started_while_the_app_runs(self):
        auto = self.make("linux")
        res = auto.install()
        self.assertTrue(res.ok)
        self.assertFalse(res.started_now)
        self.assertEqual(self.runner.calls, [["systemctl", "--user", "daemon-reload"],
                                             ["systemctl", "--user", "enable", "flickrsync.service"]])
        self.assertEqual(res.path, self.home / ".config" / "systemd" / "user" / "flickrsync.service")

    def test_service_starts_now_only_when_asked(self):
        auto = self.make("linux")
        res = auto.install(start_now=True)
        self.assertTrue(res.started_now)
        self.assertEqual(self.runner.calls[-1], ["systemctl", "--user", "enable", "--now", "flickrsync.service"])

    def test_a_failing_systemctl_is_reported_but_the_file_is_right(self):
        self.runner.code, self.runner.out = 1, "Failed to connect to bus: No medium found"
        auto = self.make("linux")
        res = auto.install(start_now=True)
        self.assertTrue(res.ok)
        self.assertFalse(res.started_now)
        self.assertIn("Failed to connect to bus", res.message)
        self.assertEqual(auto.status().state, A.ON)

    def test_switching_kind_removes_ours_so_it_cannot_start_twice(self):
        auto = self.make("linux")
        auto.install(A.SYSTEMD)
        self.runner.calls.clear()
        res = auto.install(A.DESKTOP)
        self.assertTrue(res.ok)
        self.assertFalse(auto.path_for(A.SYSTEMD).exists())
        self.assertTrue(auto.path_for(A.DESKTOP).exists())
        self.assertEqual(self.runner.calls, [["systemctl", "--user", "disable", "flickrsync.service"],
                                             ["systemctl", "--user", "daemon-reload"]])  # never "--now"
        self.assertEqual(auto.status().state, A.ON)

    def test_both_entries_at_once_is_out_of_date(self):
        auto = self.make("linux")
        auto.install(A.SYSTEMD)
        path = auto.path_for(A.DESKTOP)
        path.parent.mkdir(parents=True)
        path.write_bytes(A.render(A.DESKTOP, str(self.code), str(self.python)))
        st = auto.status()
        self.assertEqual(st.state, A.OUT_OF_DATE)
        self.assertIn("Both", st.reason)
        self.assertTrue(auto.install(A.DESKTOP).ok)
        self.assertEqual(auto.status().kind, A.DESKTOP)

    def test_uninstall_disables_without_stopping_the_running_app(self):
        auto = self.make("linux")
        auto.install(A.SYSTEMD)
        self.runner.calls.clear()
        res = auto.uninstall()
        self.assertTrue(res.ok)
        self.assertIn("keeps running", res.message)
        self.assertEqual(self.runner.calls, [["systemctl", "--user", "disable", "flickrsync.service"],
                                             ["systemctl", "--user", "daemon-reload"]])
        self.assertEqual(auto.status().state, A.OFF)


class Mac(Base):
    def test_agent_is_written_and_nothing_is_loaded_or_unloaded(self):
        auto = self.make("darwin")
        res = auto.install()
        self.assertTrue(res.ok)
        self.assertIn("next log-in", res.message)
        self.assertEqual(res.path, self.home / "Library" / "LaunchAgents" / "com.flickrsync.agent.plist")
        self.assertEqual(auto.status().state, A.ON)
        auto.uninstall()
        self.assertEqual(auto.status().state, A.OFF)
        self.assertEqual(self.runner.calls, [])  # the loaded job (if any) keeps running; it just won't load again


class Safety(Base):
    def test_install_and_uninstall_touch_only_the_entry_and_its_own_state_file(self):
        before = self.tree()
        auto = self.make("win32")
        auto.install()
        auto.record_login_start(1)
        new = self.tree() - before
        entry = str(auto.path_for(A.WINDOWS).relative_to(self.dir))
        self.assertEqual(new, {entry, str(Path("data") / "autostart.json")})
        auto.uninstall()
        self.assertEqual(self.tree(), before)

    def test_install_twice_and_uninstall_twice_are_harmless(self):
        auto = self.make("win32")
        auto.install()
        first = auto.path_for(A.WINDOWS).read_bytes()
        self.assertTrue(auto.install().ok)
        self.assertEqual(auto.path_for(A.WINDOWS).read_bytes(), first)
        self.assertTrue(auto.uninstall().ok)
        self.assertTrue(auto.uninstall().ok)

    def test_it_refuses_when_there_is_no_python_or_no_run_py(self):
        auto = self.make("win32")
        self.python.unlink()
        self.assertFalse(auto.install().ok)
        self.python.write_text("")
        (self.code / "run.py").unlink()
        self.assertFalse(auto.install().ok)
        self.assertEqual(auto.status().state, A.OFF)

    def test_commands_are_fixed_lists_with_no_shell_input(self):
        auto = self.make("linux")
        auto.install(A.SYSTEMD, start_now=True)
        auto.uninstall()
        for call in self.runner.calls:
            self.assertEqual(call[:2], ["systemctl", "--user"])
            self.assertIn(call[2], ("daemon-reload", "enable", "disable"))

    def test_the_default_runner_reports_a_missing_command(self):
        code, out = A.default_runner(["flickrsync-no-such-command-xyz"])
        self.assertEqual(code, 127)
        self.assertTrue(out)


class Interpreter(Base):
    def test_the_environments_python_is_used_when_heic_is_installed(self):
        plain = Path(sys.executable)
        self.assertEqual(A.default_interpreter(self.data, "linux"), plain)
        site = setupcheck.venv_dir(self.data) / "Lib" / "site-packages"
        (site / "PIL").mkdir(parents=True)
        (site / "pillow_heif").mkdir()
        venv_py = setupcheck.venv_python(self.data)
        self.assertEqual(A.default_interpreter(self.data, "linux"), plain)  # packages, but no interpreter yet
        venv_py.parent.mkdir(parents=True, exist_ok=True)
        venv_py.write_text("")
        self.assertEqual(A.default_interpreter(self.data, "linux"), venv_py)

    def test_windows_prefers_pythonw_when_it_is_there(self):
        site = setupcheck.venv_dir(self.data) / "Lib" / "site-packages"
        (site / "PIL").mkdir(parents=True)
        (site / "pillow_heif").mkdir()
        venv_py = setupcheck.venv_python(self.data)
        venv_py.parent.mkdir(parents=True, exist_ok=True)
        venv_py.with_name("python.exe").write_text("")
        if venv_py.name != "python.exe":
            self.skipTest("the environment's interpreter isn't named python.exe on this system")
        self.assertEqual(A.default_interpreter(self.data, "win32").name, "python.exe")
        venv_py.with_name("pythonw.exe").write_text("")
        self.assertEqual(A.default_interpreter(self.data, "win32").name, "pythonw.exe")


@unittest.skipUnless(os.name == "nt" and shutil.which("wscript"), "needs Windows Script Host")
class RealWindowsScript(unittest.TestCase):
    """The written .vbs really starts the program, with spaces and accents in the folder name."""

    def test_the_script_starts_run_py_with_the_login_flag(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp = Path(tmp)
            code = tmp / "FlickrSync é folder"
            code.mkdir()
            out = tmp / "ran.txt"
            (code / "run.py").write_text(
                "import sys\nopen(sys.argv[2], 'w', encoding='utf-8').write(' '.join(sys.argv[1:2]))\n")
            # the script passes only --from-login, so the test program reads the output path from the environment
            (code / "run.py").write_text(
                "import os, sys\nopen(os.environ['FLICKRSYNC_TEST_OUT'], 'w', encoding='utf-8').write(sys.argv[1])\n")
            data = A.render(A.WINDOWS, str(code), sys.executable)
            vbs = tmp / "FlickrSync.vbs"
            vbs.write_bytes(data)
            env = dict(os.environ, FLICKRSYNC_TEST_OUT=str(out))
            subprocess.run(["wscript", "//nologo", str(vbs)], env=env, check=True, timeout=30)
            for _ in range(100):
                if out.exists() and out.read_text(encoding="utf-8"):
                    break
                time.sleep(0.1)
            self.assertEqual(out.read_text(encoding="utf-8"), "--from-login")


if __name__ == "__main__":
    unittest.main()
