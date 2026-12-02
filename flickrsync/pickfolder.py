"""The Browse button's folder window (PLAN.md -> *Folders and drives*, decisions #104 and #105).

The dashboard has no path text box, so **Browse** is the only way to choose a folder. It asks the computer's own
folder dialog (``tkinter``, standard library) for a folder and gets back its path as text. Nothing is listed, read,
created or changed by it (safety rule 4); the path then goes through the usual folder checks.

The dialog runs in a **child process** (``folderwindow.py``, run with ``python -I`` so it imports nothing from
FlickrSync and reads no ``PYTHON*`` settings) so ``tkinter`` is never loaded into the main process (memory stays flat)
and the dialog has its own main thread (macOS needs that). One dialog at a time; a dialog nobody answers is closed
after :data:`TIMEOUT_S`.

FlickrSync never installs ``python3-tk``: it is a system package, and "Install for me" is limited to FlickrSync's own
environment (safety rule 7).
"""
from __future__ import annotations

import importlib.util
import os
import subprocess
import sys
import threading
from pathlib import Path
from typing import Any, Callable, Mapping, Optional, Tuple

from flickrsync import config, log

_LOG = log.get("pickfolder")

TIMEOUT_S = 300  #: a dialog nobody answers is closed after this long
MAX_PATH = 1024
FIX = "sudo apt install python3-tk"  #: the fix shown on Ubuntu and Debian

#: the answers of :meth:`Picker.choose`: (kind, value)
PATH, CANCELLED, TIMED_OUT, BUSY, UNAVAILABLE, FAILED = "path", "cancelled", "timed_out", "busy", "unavailable", "failed"
EXIT_NO_TK = 2  #: the child could not use tkinter (the same number as ``folderwindow.EXIT_NO_TK``)
CHILD = Path(__file__).resolve().with_name("folderwindow.py")
Answer = Tuple[str, str]
Runner = Callable[[], Tuple[int, str]]  #: runs the dialog; returns (exit code, what it printed)


def available(platform: Optional[str] = None, environ: Optional[Mapping[str, str]] = None,
              find_spec: Callable[[str], Any] = importlib.util.find_spec) -> bool:
    """Can a folder window be shown here? ``tkinter`` must be there and, on Linux, a screen must be set."""
    platform = platform if platform is not None else sys.platform
    environ = os.environ if environ is None else environ
    try:
        if find_spec("tkinter") is None or find_spec("_tkinter") is None:
            return False
    except (ImportError, ValueError):
        return False
    if platform.startswith("linux"):
        return bool(environ.get("DISPLAY") or environ.get("WAYLAND_DISPLAY"))
    return True


def no_screen(platform: Optional[str] = None, environ: Optional[Mapping[str, str]] = None) -> bool:
    """Linux with no desktop session: installing ``python3-tk`` wouldn't help, so the note says something else."""
    platform = platform if platform is not None else sys.platform
    environ = os.environ if environ is None else environ
    return platform.startswith("linux") and not (environ.get("DISPLAY") or environ.get("WAYLAND_DISPLAY"))


def _run_child() -> Tuple[int, str]:
    flags = getattr(subprocess, "CREATE_NO_WINDOW", 0) if os.name == "nt" else 0
    done = subprocess.run([sys.executable, "-I", str(CHILD)], stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                          stdin=subprocess.DEVNULL, timeout=TIMEOUT_S, cwd=str(config.CODE_DIR),
                          creationflags=flags)  # a timeout kills the child
    return done.returncode, done.stdout.decode("utf-8", errors="replace")


class Picker:
    """Opens the folder window for the dashboard. ``runner`` and ``check`` are replaced in tests."""

    def __init__(self, runner: Runner = _run_child, check: Callable[[], bool] = available):
        self._runner = runner
        self._check = check
        self._open = threading.Lock()  # held while a dialog is showing
        self._available: Optional[bool] = None

    @property
    def available(self) -> bool:
        """The check's result, kept for the session; :meth:`recheck` runs it again."""
        if self._available is None:
            self._available = bool(self._check())
        return self._available

    def recheck(self) -> bool:
        self._available = bool(self._check())
        return self._available

    def choose(self) -> Answer:
        """Show the window and wait. ``(PATH, path)``, ``(CANCELLED, "")``, ``(TIMED_OUT, "")`` when nobody
        answered, ``(BUSY, "")`` when one is already showing, ``(UNAVAILABLE, "")`` (also when the window itself
        found it can't use ``tkinter``: the note is shown from then on), or ``(FAILED, why)``."""
        if not self.available:
            return UNAVAILABLE, ""
        if not self._open.acquire(blocking=False):
            return BUSY, ""
        try:
            try:
                code, out = self._runner()
            except subprocess.TimeoutExpired:
                return TIMED_OUT, ""
            except OSError as exc:
                _LOG.warning("the folder window could not be started: %s", exc)
                return FAILED, str(exc)
        finally:
            self._open.release()
        if code == EXIT_NO_TK:  # the check passed but the real import or screen failed: say so from now on
            self._available = False
            return UNAVAILABLE, ""
        if code != 0:
            _LOG.warning("the folder window ended with code %s", code)
            return FAILED, "The folder window closed unexpectedly"
        lines = [ln for ln in out.splitlines() if ln.strip()]
        if not lines:
            return CANCELLED, ""
        path = lines[-1].strip()
        if len(path) > MAX_PATH or not os.path.isabs(path):
            return FAILED, "The folder window gave an answer that isn't a folder path"
        return PATH, os.path.normpath(path)

