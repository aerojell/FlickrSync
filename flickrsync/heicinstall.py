"""HEIC support (PLAN.md -> *Setup tab*, *HEIC conversion*): whether it is there, and the fixed "Install for me".

The only things written are FlickrSync's own Python environment (``<data folder>/venv``) and the two packages in it
(safety rule 7). The install takes no input. :mod:`setupcheck` re-exports the public names.

Standard library only; Python 3.10+.
"""
from __future__ import annotations

import importlib.util
import os
import subprocess
import sys
import threading
from collections import deque
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Callable, Deque, List, Optional, Sequence

from flickrsync import config

HEIC_PACKAGES = ("pillow", "pillow-heif")
HEIC_MODULES = ("PIL", "pillow_heif")


def heic_importable(find_spec: Callable[[str], Any] = importlib.util.find_spec) -> bool:
    """Can this process import the HEIC modules? Looked up without importing them."""
    try:
        return all(find_spec(m) is not None for m in HEIC_MODULES)
    except (ImportError, ValueError):
        return False


def venv_dir(data_dir: Path) -> Path:
    return Path(data_dir) / "venv"


def venv_python(data_dir: Path) -> Path:
    v = venv_dir(data_dir)
    return v / "Scripts" / "python.exe" if os.name == "nt" else v / "bin" / "python"


def venv_has_packages(data_dir: Path) -> bool:
    """Are both packages in FlickrSync's environment? Looked up by folder, without starting Python."""
    v = venv_dir(data_dir)
    sites = [v / "Lib" / "site-packages", *sorted(v.glob("lib/python*/site-packages"))]
    return any((s / "PIL").is_dir() and (s / "pillow_heif").is_dir() for s in sites)


def heic_status(data_dir: Path, find_spec: Callable[[str], Any] = importlib.util.find_spec) -> str:
    if heic_importable(find_spec):
        return "ready"
    return "restart" if venv_has_packages(data_dir) else "missing"


Runner = Callable[[Sequence[str], Callable[[str], None]], int]


def run_command(argv: Sequence[str], emit: Callable[[str], None]) -> int:
    """Run one fixed command with no shell, sending each output line to ``emit``. Returns its exit code."""
    flags = getattr(subprocess, "CREATE_NO_WINDOW", 0) if os.name == "nt" else 0
    env = dict(os.environ, PIP_DISABLE_PIP_VERSION_CHECK="1", PYTHONIOENCODING="utf-8")
    with subprocess.Popen(list(argv), stdout=subprocess.PIPE, stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL,
                          text=True, encoding="utf-8", errors="replace", env=env, creationflags=flags) as proc:
        assert proc.stdout is not None
        for line in proc.stdout:
            emit(line.rstrip("\r\n"))
        return proc.wait()


@dataclass
class InstallResult:
    ok: bool
    step: str = ""  #: which command failed: ``venv``, ``pip`` or ``check``
    hint: str = ""
    output: List[str] = field(default_factory=list)


def manual_command(platform: Optional[str] = None) -> str:
    return ("py run.py --install-heic" if (platform or sys.platform).startswith("win")
            else "python3 run.py --install-heic")


class HeicInstaller:
    """"Install for me": exactly two fixed commands, then one check, and no input of any kind.

    1. ``<python> -m venv <data folder>/venv`` if the environment isn't there;
    2. ``<venv python> -m pip install --no-cache-dir pillow pillow-heif``;
    3. ``<venv python> -c "import PIL, pillow_heif"`` to confirm.

    The environment is only ever created inside the data folder (never in the code folder), and nothing is
    installed system-wide. ``start`` runs it on a thread (the dashboard polls ``status``); ``run`` is the same
    thing in the caller's thread (``run.py --install-heic``).
    """

    OUTPUT_LINES = 200

    def __init__(self, data_dir: Path, *, python: str = sys.executable, runner: Runner = run_command):
        self.data = Path(data_dir)
        self._python = python
        self._runner = runner
        self._lock = threading.Lock()
        self._lines: Deque[str] = deque(maxlen=self.OUTPUT_LINES)
        self._thread: Optional[threading.Thread] = None
        self._emitted = 0  # lines ever sent in this run, including those the bounded buffer has dropped
        self.result: Optional[InstallResult] = None

    @property
    def running(self) -> bool:
        return self._thread is not None and self._thread.is_alive()

    def start(self) -> bool:
        """Begin on a thread. Takes no arguments; returns False if it is already running."""
        with self._lock:
            if self.running:
                return False
            self._lines.clear()
            self._emitted = 0
            self.result = None
            self._thread = threading.Thread(target=self.run, name="heic-install", daemon=True)
            self._thread.start()
            return True

    def status(self, since: int = 0) -> dict:
        """What the page shows: whether it is running, the output lines from ``since`` on, and the result."""
        with self._lock:
            lines = list(self._lines)
            total = self._emitted
            res = self.result
        return {"running": self.running, "lines": lines[max(0, since - (total - len(lines))):], "total": total,
                "ok": None if res is None else res.ok,
                "step": None if res is None else res.step, "hint": None if res is None else res.hint}

    def _emit(self, line: str) -> None:
        with self._lock:
            self._lines.append(line[:500])
            self._emitted += 1

    def run(self) -> InstallResult:
        result = self._run()
        with self._lock:
            self.result = result
            result.output = list(self._lines)[-40:]
        return result

    def _run(self) -> InstallResult:
        venv = venv_dir(self.data)
        try:
            venv.resolve().relative_to(config.CODE_DIR.resolve())
        except ValueError:
            pass
        else:
            return InstallResult(False, "venv", "The data folder is inside the code folder; it was refused.")
        vpy = venv_python(self.data)
        if not vpy.exists():
            self._emit("Creating FlickrSync's own Python environment…")
            if self._runner([self._python, "-m", "venv", str(venv)], self._emit) != 0 or not vpy.exists():
                return InstallResult(False, "venv", self._hint("venv"))
        self._emit("Installing pillow and pillow-heif…")
        if self._runner([str(vpy), "-m", "pip", "install", "--no-cache-dir", *HEIC_PACKAGES], self._emit) != 0:
            return InstallResult(False, "pip", self._hint("pip"))
        if self._runner([str(vpy), "-c", "import PIL, pillow_heif"], self._emit) != 0:
            return InstallResult(False, "check", "The packages installed but can't be imported. Try the manual command.")
        self._emit("Done. Restart FlickrSync with its start-up file to use HEIC support.")
        return InstallResult(True)

    def _hint(self, step: str) -> str:
        text = "\n".join(self._lines).lower()
        manual = f"Or run it yourself: {manual_command()}"
        if step == "venv" and ("ensurepip" in text or "no module named venv" in text or "python3-venv" in text):
            return "On Ubuntu or Debian install the venv package first: sudo apt install python3-venv. " + manual
        if step == "pip" and any(w in text for w in ("could not find a version", "no matching distribution",
                                                    "connection", "network", "timed out", "name resolution")):
            return "pip couldn't download the packages. Check the internet connection and try again. " + manual
        return "The install failed; the output above says why. " + manual
