"""flickrsync.pickfolder: the Browse button's folder window (decisions #104 and #105). The dialog itself is faked."""
import io
import os
import subprocess
import sys
import threading
import types
import unittest
from unittest import mock

import support  # noqa: F401  (makes the repository importable)

from flickrsync import folderwindow as W
from flickrsync import pickfolder as P

ABS = os.path.abspath(os.sep + "photos")


def spec_for(*names):
    return lambda name: object() if name in names else None


class TestAvailable(unittest.TestCase):
    def test_windows_and_macos_need_tkinter_only(self):
        for platform in ("win32", "darwin"):
            self.assertTrue(P.available(platform, {}, spec_for("tkinter", "_tkinter")))
            self.assertFalse(P.available(platform, {}, spec_for("tkinter")))
            self.assertFalse(P.available(platform, {}, spec_for()))

    def test_linux_needs_a_screen_as_well(self):
        both = spec_for("tkinter", "_tkinter")
        self.assertFalse(P.available("linux", {}, both))
        self.assertTrue(P.available("linux", {"DISPLAY": ":0"}, both))
        self.assertTrue(P.available("linux", {"WAYLAND_DISPLAY": "wayland-0"}, both))
        self.assertFalse(P.available("linux", {"DISPLAY": ":0"}, spec_for()))  # no python3-tk

    def test_a_broken_import_system_means_not_available(self):
        def boom(name):
            raise ImportError(name)
        self.assertFalse(P.available("win32", {}, boom))


class TestPicker(unittest.TestCase):
    def picker(self, out="", code=0, ok=True):
        return P.Picker(runner=lambda: (code, out), check=lambda: ok)

    def test_a_chosen_folder_comes_back_normalised(self):
        got = self.picker(ABS + "\n").choose()
        self.assertEqual(got, (P.PATH, os.path.normpath(ABS)))

    def test_cancelling_gives_nothing(self):
        self.assertEqual(self.picker("").choose(), (P.CANCELLED, ""))
        self.assertEqual(self.picker("\n  \n").choose(), (P.CANCELLED, ""))

    def test_not_available(self):
        self.assertEqual(self.picker(ABS, ok=False).choose(), (P.UNAVAILABLE, ""))

    def test_a_dialog_that_failed_or_answered_nonsense(self):
        self.assertEqual(self.picker("", code=1).choose()[0], P.FAILED)
        self.assertEqual(self.picker("relative/folder").choose()[0], P.FAILED)
        self.assertEqual(self.picker(ABS + "x" * 2000).choose()[0], P.FAILED)

    def test_a_dialog_nobody_answered_is_told_apart_from_cancel(self):
        def slow():
            raise subprocess.TimeoutExpired("x", 1)
        self.assertEqual(P.Picker(runner=slow, check=lambda: True).choose(), (P.TIMED_OUT, ""))

    def test_a_window_that_cannot_use_tkinter_turns_the_note_on(self):
        picker = P.Picker(runner=lambda: (P.EXIT_NO_TK, ""), check=lambda: True)
        self.assertTrue(picker.available)  # the quick check passed
        self.assertEqual(picker.choose(), (P.UNAVAILABLE, ""))
        self.assertFalse(picker.available)  # from now on the note is shown, until Check again says otherwise
        self.assertEqual(P.EXIT_NO_TK, W.EXIT_NO_TK)

    def test_the_child_is_a_standalone_script_run_isolated(self):
        seen = {}

        def fake_run(argv, **kw):
            seen.update(argv=argv, kw=kw)
            return types.SimpleNamespace(returncode=0, stdout=ABS.encode())

        with mock.patch.object(subprocess, "run", fake_run):
            self.assertEqual(P._run_child(), (0, ABS))
        self.assertEqual(seen["argv"], [sys.executable, "-I", str(P.CHILD)])
        self.assertTrue(P.CHILD.is_file())
        self.assertNotIn("env", seen["kw"])  # no PYTHONPATH of ours is passed in
        text = P.CHILD.read_text(encoding="utf-8")
        self.assertNotIn("flickrsync", text.replace("FlickrSync", ""))  # it imports nothing from the app

    def test_a_child_that_cannot_start(self):
        def bad():
            raise OSError("no python")
        self.assertEqual(P.Picker(runner=bad, check=lambda: True).choose(), (P.FAILED, "no python"))

    def test_one_dialog_at_a_time(self):
        started, release = threading.Event(), threading.Event()

        def runner():
            started.set()
            release.wait(5)
            return 0, ABS

        picker = P.Picker(runner=runner, check=lambda: True)
        first = []
        t = threading.Thread(target=lambda: first.append(picker.choose()))
        t.start()
        self.assertTrue(started.wait(5))
        self.assertEqual(picker.choose(), (P.BUSY, ""))
        release.set()
        t.join(5)
        self.assertEqual(first[0][0], P.PATH)
        self.assertEqual(picker.choose()[0], P.PATH)  # free again

    def test_the_check_is_kept_until_asked_again(self):
        answers = iter([False, True, True])
        picker = P.Picker(runner=lambda: (0, ABS), check=lambda: next(answers))
        self.assertFalse(picker.available)
        self.assertFalse(picker.available)  # not asked again
        self.assertTrue(picker.recheck())
        self.assertTrue(picker.available)


class TestChildProcess(unittest.TestCase):
    """``main()`` with a made-up ``tkinter``: it prints the folder, or nothing when cancelled."""

    def run_main(self, answer):
        calls = []

        class Root:
            def withdraw(self): calls.append("withdraw")
            def attributes(self, *a): calls.append(a)
            def update(self): pass
            def destroy(self): calls.append("destroy")

        tk = types.ModuleType("tkinter")
        tk.Tk = Root
        fd = types.ModuleType("tkinter.filedialog")
        fd.askdirectory = lambda **kw: calls.append(kw) or answer
        tk.filedialog = fd
        out = io.TextIOWrapper(io.BytesIO(), encoding="utf-8")
        with mock.patch.dict(sys.modules, {"tkinter": tk, "tkinter.filedialog": fd}), \
                mock.patch.object(sys, "stdout", out):
            code = W.main()
            out.flush()
            text = out.buffer.getvalue().decode("utf-8")
        return code, text, calls

    def test_prints_the_chosen_folder_and_closes_the_window(self):
        code, text, calls = self.run_main("D:/Camera Uploads")
        self.assertEqual((code, text.strip()), (0, os.path.normpath("D:/Camera Uploads")))
        self.assertIn("destroy", calls)
        self.assertTrue(any(isinstance(c, dict) and c.get("mustexist") for c in calls))

    def test_cancel_prints_nothing(self):
        for answer in ("", ()):
            code, text, _ = self.run_main(answer)
            self.assertEqual((code, text), (0, ""))

    def test_no_tkinter_is_exit_code_2(self):
        with mock.patch.dict(sys.modules, {"tkinter": None}):
            self.assertEqual(W.main(), W.EXIT_NO_TK)

    def test_no_screen_is_exit_code_2_as_well(self):
        class TclError(Exception):
            pass

        tk = types.ModuleType("tkinter")
        tk.TclError = TclError
        tk.Tk = lambda: (_ for _ in ()).throw(TclError("no display"))
        fd = types.ModuleType("tkinter.filedialog")
        tk.filedialog = fd
        with mock.patch.dict(sys.modules, {"tkinter": tk, "tkinter.filedialog": fd}):
            self.assertEqual(W.main(), W.EXIT_NO_TK)


if __name__ == "__main__":
    unittest.main()
