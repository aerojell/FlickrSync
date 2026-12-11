"""Start at login (PLAN.md -> *Running in the background*; decision #90).

One small entry per system that starts FlickrSync in the background when the user signs in:

* Windows: ``FlickrSync.vbs`` in the Startup folder (starts ``pythonw``, no console window);
* macOS: a LaunchAgent ``com.flickrsync.agent.plist``;
* Linux with a desktop: ``~/.config/autostart/flickrsync.desktop``;
* Linux without one: a systemd *user* service ``flickrsync.service``.

Each entry runs ``<python> <code folder>/run.py --from-login`` (the interpreter directly, so no console window
flashes). It takes effect at the **next** sign-in: turning it on starts nothing, because FlickrSync is already
running. Turning it off leaves the running app alone.

Every file written here has a marker line with the code folder and interpreter it was made for. A file at our path
without the marker is somebody else's and is never overwritten or removed. An entry is *out of date* when its
folder or interpreter is gone or isn't what FlickrSync would use now; ``install`` rewrites it.

Only the entry itself is written (safety rule 4), plus ``autostart.json`` in the data folder, which records that the
app has started from the entry. The only commands run are fixed ``systemctl --user`` calls on Linux; nothing from a
caller ends up in a command line. Every outside effect (the platform, the folders, the environment, the interpreter,
the command runner) is passed in, so the tests touch none of them.

Standard library only; Python 3.14+.
"""
from __future__ import annotations

import json
import os
import plistlib
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path, PureWindowsPath
from typing import Callable, List, Mapping, Optional, Sequence, Tuple

from cedarwoodcommon import files
from flickrsync import config, setupcheck

WINDOWS, MACOS, DESKTOP, SYSTEMD = "windows", "macos", "linux-desktop", "linux-systemd"
KINDS = (WINDOWS, MACOS, DESKTOP, SYSTEMD)
MARKER = "FlickrSync autostart v1"
FROM_LOGIN = "--from-login"
STATE_FILE = "autostart.json"
LABEL = "com.flickrsync.agent"
UNIT = "flickrsync.service"

OFF, ON, OUT_OF_DATE, BLOCKED, UNSUPPORTED = "off", "on", "out_of_date", "blocked", "unsupported"

Runner = Callable[[Sequence[str]], Tuple[int, str]]


@dataclass(frozen=True)
class Status:
    state: str  #: one of OFF, ON, OUT_OF_DATE, BLOCKED, UNSUPPORTED
    kind: Optional[str] = None  #: the entry found (or the one that would be made)
    path: Optional[Path] = None
    reason: str = ""  #: plain words for OUT_OF_DATE and BLOCKED
    started_from_login: bool = False  #: the app has started from the entry since it was installed


@dataclass(frozen=True)
class Result:
    ok: bool
    message: str
    kind: Optional[str] = None
    path: Optional[Path] = None
    started_now: bool = False


# ------------------------------------------------------------------------------------------ the file texts


def _marker_json(code: str, python: str) -> str:
    # no "-" so it can sit inside an XML comment; ASCII only so any file encoding keeps it
    return json.dumps({"code": code, "python": python}).replace("-", "\\u002d")


def _vbs_quote(text: str) -> str:
    return '"' + text.replace('"', '""') + '"'


def _desktop_arg(text: str) -> str:
    """One argument of a ``.desktop`` Exec line: quoted, with the characters the format reserves escaped."""
    arg = text.replace("\\", "\\\\").replace('"', '\\"').replace("`", "\\`").replace("$", "\\$")
    return '"' + arg.replace("\\", "\\\\").replace("%", "%%") + '"'


def _unit_arg(text: str) -> str:
    """One argument of a systemd ``ExecStart``: quoted, with ``\\``, ``"``, ``%`` and ``$`` escaped."""
    arg = text.replace("\\", "\\\\").replace('"', '\\"').replace("%", "%%").replace("$", "$$")
    return '"' + arg + '"'


def run_script(code_dir: str) -> str:
    return str(Path(code_dir) / "run.py")


def render(kind: str, code_dir: str, python: str) -> bytes:
    """The exact bytes of the entry for this system, folder and interpreter."""
    script = str(PureWindowsPath(code_dir) / "run.py") if kind == WINDOWS else run_script(code_dir)
    mark = MARKER + " " + _marker_json(code_dir, python)
    if kind == WINDOWS:
        lines = ["' " + mark,
                 'Set shell = CreateObject("WScript.Shell")',
                 "shell.Run " + _vbs_quote(_vbs_quote(python) + " " + _vbs_quote(script) + " " + FROM_LOGIN)
                 + ", 0, False"]
        # UTF-16 with a byte order mark, so a user name with any letters works
        return b"\xff\xfe" + ("\r\n".join(lines) + "\r\n").encode("utf-16-le")
    if kind == MACOS:
        body = plistlib.dumps({
            "Label": LABEL,
            "ProgramArguments": [python, script, FROM_LOGIN],
            "RunAtLoad": True,
            "ProcessType": "Background",
            "LowPriorityIO": True,
            "Nice": 10,
        }).decode("utf-8")
        head, _, tail = body.partition("<plist")
        doc = head + "<!-- " + mark + " -->\n<plist" + tail
        return doc.encode("utf-8")
    if kind == DESKTOP:
        exec_line = "nice -n 10 " + " ".join(_desktop_arg(a) for a in (python, script, FROM_LOGIN))
        return ("# " + mark + "\n[Desktop Entry]\nType=Application\nName=FlickrSync\n"
                "Comment=Uploads photos and videos to Flickr\nExec=" + exec_line + "\nTerminal=false\n"
                "X-GNOME-Autostart-enabled=true\n").encode("utf-8")
    if kind == SYSTEMD:
        exec_line = " ".join(_unit_arg(a) for a in (python, script, FROM_LOGIN))
        return ("# " + mark + "\n[Unit]\nDescription=FlickrSync: uploads photos and videos to Flickr\n"
                "After=network-online.target\n\n[Service]\nType=simple\nExecStart=" + exec_line + "\n"
                "Nice=10\nIOSchedulingClass=idle\nRestart=on-failure\n\n[Install]\nWantedBy=default.target\n"
                ).encode("utf-8")
    raise ValueError(f"unknown entry kind {kind!r}")


def read_marker(data: bytes) -> Optional[Tuple[str, str]]:
    """``(code folder, interpreter)`` from our marker line, or None if the file isn't ours."""
    if data[:2] in (b"\xff\xfe", b"\xfe\xff"):
        text = data.decode("utf-16", "replace")
    else:
        text = data.decode("utf-8", "replace")
    for line in text.splitlines():
        at = line.find(MARKER)
        if at < 0:
            continue
        raw = line[at + len(MARKER):].strip()
        if raw.endswith("-->"):
            raw = raw[:-3].strip()
        try:
            info = json.loads(raw)
        except ValueError:
            return None
        if isinstance(info, dict) and isinstance(info.get("code"), str) and isinstance(info.get("python"), str):
            return info["code"], info["python"]
        return None
    return None


# ------------------------------------------------------------------------------------------ the outside world


def default_runner(args: Sequence[str]) -> Tuple[int, str]:
    """Run one fixed command with no shell; ``(exit code, output)``, ``127`` if it can't be run."""
    try:
        done = subprocess.run(list(args), capture_output=True, text=True, timeout=30, check=False)
    except (OSError, subprocess.SubprocessError) as exc:
        return 127, str(exc)
    return done.returncode, (done.stdout + done.stderr).strip()


def default_interpreter(data_dir: Path, platform: Optional[str] = None) -> Path:
    """What the entry should start: FlickrSync's own environment when HEIC support is installed there, else the
    Python running now. On Windows, ``pythonw`` (no console window) when it is next to it."""
    plat = platform or sys.platform
    py = Path(sys.executable)
    if setupcheck.venv_has_packages(data_dir):
        venv_py = setupcheck.venv_python(data_dir)
        if venv_py.is_file():
            py = venv_py
    if plat == "win32" and py.name.lower() == "python.exe":
        windowless = py.with_name("pythonw.exe")
        if windowless.is_file():
            return windowless
    return py


def default_kind(platform: str, env: Mapping[str, str]) -> Optional[str]:
    if platform == "win32":
        return WINDOWS
    if platform == "darwin":
        return MACOS
    if platform.startswith("linux"):
        has_desktop = bool(env.get("DISPLAY") or env.get("WAYLAND_DISPLAY") or env.get("XDG_CURRENT_DESKTOP")
                           or env.get("XDG_SESSION_TYPE") in ("x11", "wayland"))
        return DESKTOP if has_desktop else SYSTEMD
    return None


def _same(a: str, b: str) -> bool:
    return os.path.normcase(os.path.abspath(a)) == os.path.normcase(os.path.abspath(b))


class Autostart:
    """The start-at-login entry of one user on one system."""

    def __init__(self, data_dir: Path, *, platform: Optional[str] = None, env: Optional[Mapping[str, str]] = None,
                 home: Optional[Path] = None, code_dir: Optional[Path] = None,
                 interpreter: Optional[Callable[[], Path]] = None, runner: Runner = default_runner):
        self.data_dir = Path(data_dir)
        self.platform = platform or sys.platform
        self.env = os.environ if env is None else env
        self.home = Path(home) if home is not None else Path.home()
        self.code_dir = Path(code_dir) if code_dir is not None else config.CODE_DIR
        self._interpreter = interpreter or (lambda: default_interpreter(self.data_dir, self.platform))
        self._run = runner

    # ---------------------------------------------------------------- where things are

    def kinds(self) -> List[str]:
        """The entry kinds this system can have (Linux has two)."""
        if self.platform == "win32":
            return [WINDOWS]
        if self.platform == "darwin":
            return [MACOS]
        if self.platform.startswith("linux"):
            return [DESKTOP, SYSTEMD]
        return []

    def default_kind(self) -> Optional[str]:
        return default_kind(self.platform, self.env)

    def path_for(self, kind: str) -> Path:
        if kind == WINDOWS:
            base = self.env.get("APPDATA")
            if not base:
                raise config.ConfigError("APPDATA isn't set")
            return Path(base) / "Microsoft" / "Windows" / "Start Menu" / "Programs" / "Startup" / "FlickrSync.vbs"
        if kind == MACOS:
            return self.home / "Library" / "LaunchAgents" / (LABEL + ".plist")
        cfg = Path(self.env["XDG_CONFIG_HOME"]) if self.env.get("XDG_CONFIG_HOME") else self.home / ".config"
        if kind == DESKTOP:
            return cfg / "autostart" / "flickrsync.desktop"
        if kind == SYSTEMD:
            return cfg / "systemd" / "user" / UNIT
        raise ValueError(f"unknown entry kind {kind!r}")

    def _state_path(self) -> Path:
        return self.data_dir / STATE_FILE

    # ---------------------------------------------------------------- status

    def status(self) -> Status:
        kinds = self.kinds()
        if not kinds:
            return Status(UNSUPPORTED, reason="Start at login isn't available on this system.")
        found: List[Tuple[str, Path, bytes]] = []
        for kind in kinds:
            path = self.path_for(kind)
            data = self._read(path)
            if data is not None:
                if read_marker(data) is None:
                    return Status(BLOCKED, kind, path,
                                  "Another file is already at this place, so FlickrSync left it alone.")
                found.append((kind, path, data))
        if not found:
            return Status(OFF, self.default_kind())
        started = self._started()
        if len(found) > 1:
            return Status(OUT_OF_DATE, found[0][0], found[0][1],
                          "Both a desktop entry and a background service are installed.", started)
        kind, path, data = found[0]
        reason = self._why_out_of_date(kind, data)
        if reason:
            return Status(OUT_OF_DATE, kind, path, reason, started)
        return Status(ON, kind, path, "", started)

    def _why_out_of_date(self, kind: str, data: bytes) -> str:
        marker = read_marker(data)
        assert marker is not None
        code, python = marker
        if not _same(code, str(self.code_dir)) or not (Path(code) / "run.py").is_file():
            return "The FlickrSync folder has moved."
        if not Path(python).is_file():
            return "The Python it starts is missing."
        if not _same(python, str(self._interpreter())):
            return "FlickrSync now uses a different Python (for example after HEIC support was installed)."
        if data != render(kind, code, python):
            return "The entry was edited or comes from another version of FlickrSync."
        return ""

    @staticmethod
    def _read(path: Path) -> Optional[bytes]:
        try:
            return path.read_bytes()
        except FileNotFoundError:
            return None
        except OSError:
            return b""  # something is there that can't be read: treated as not ours

    def _started(self) -> bool:
        try:
            info = json.loads(self._state_path().read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return False
        return isinstance(info, dict) and bool(info.get("started_from_login"))

    def record_login_start(self, now: int) -> None:
        """Called by ``run.py --from-login`` once it is up, so the dashboard can say plain "On"."""
        files.atomic_write_json(self._state_path(), {"v": 1, "started_from_login": True, "t": int(now)})

    # ---------------------------------------------------------------- install and uninstall

    def install(self, kind: Optional[str] = None, *, start_now: bool = False) -> Result:
        """Write the entry (or rewrite an out-of-date one). Starts nothing, except a Linux background service when
        ``start_now`` is asked for (the caller says so only when FlickrSync isn't already running)."""
        kinds = self.kinds()
        if not kinds:
            return Result(False, "Start at login isn't available on this system.")
        kind = kind or self.default_kind()
        if kind not in kinds:
            raise ValueError(f"{kind!r} isn't an entry kind for this system")
        python = self._interpreter()
        if not Path(python).is_file():
            return Result(False, "FlickrSync can't find the Python it should start.", kind)
        if not (self.code_dir / "run.py").is_file():
            return Result(False, "FlickrSync can't find its own start-up file (run.py).", kind)
        path = self.path_for(kind)
        existing = self._read(path)
        if existing is not None and read_marker(existing) is None:
            return Result(False, "Another file is already at this place, so FlickrSync left it alone.", kind, path)
        data = render(kind, str(self.code_dir), str(python))
        path.parent.mkdir(parents=True, exist_ok=True)
        files.atomic_write_bytes(path, data)
        self._forget_login_start()
        notes: List[str] = []
        started = False
        if kind == SYSTEMD:
            notes += self._systemd_enable(start_now)
            started = start_now and not notes
        for other in kinds:
            if other != kind:
                self._remove_ours(other, notes)
        message = "On. FlickrSync will start automatically at your next " + (
            "sign-in." if kind == WINDOWS else "log-in.")
        if started:
            message = "On, and the background service has been started."
        return Result(True, " ".join([message] + notes), kind, path, started)

    def uninstall(self) -> Result:
        """Remove every entry of ours; foreign files are left. The running app is not stopped."""
        kinds = self.kinds()
        if not kinds:
            return Result(False, "Start at login isn't available on this system.")
        notes: List[str] = []
        removed = False
        blocked: Optional[Path] = None
        for kind in kinds:
            path = self.path_for(kind)
            data = self._read(path)
            if data is None:
                continue
            if read_marker(data) is None:
                blocked = path
                continue
            self._remove_ours(kind, notes)
            removed = True
        self._forget_login_start()
        if blocked is not None and not removed:
            return Result(False, "Another file is at this place, so FlickrSync left it alone.", None, blocked)
        message = "Off. FlickrSync won't start at sign-in. It keeps running until you close it."
        return Result(True, " ".join([message] + notes))

    # ---------------------------------------------------------------- helpers

    def _remove_ours(self, kind: str, notes: List[str]) -> None:
        path = self.path_for(kind)
        data = self._read(path)
        if data is None or read_marker(data) is None:
            return
        if kind == SYSTEMD:
            self._systemd("disable", UNIT, notes=notes)  # not "--now": the running app stays up
        try:
            path.unlink()
        except FileNotFoundError:
            pass
        except OSError as exc:
            notes.append(f"The entry couldn't be removed ({exc.strerror or exc}).")
            return
        if kind == SYSTEMD:
            self._systemd("daemon-reload", notes=notes)

    def _systemd_enable(self, start_now: bool) -> List[str]:
        notes: List[str] = []
        if not self._systemd("daemon-reload", notes=notes):
            return notes
        self._systemd("enable", *(("--now",) if start_now else ()), UNIT, notes=notes)
        return notes

    def _systemd(self, *args: str, notes: List[str]) -> bool:
        code, out = self._run(["systemctl", "--user", *args])
        if code == 0:
            return True
        notes.append("systemd said: " + (out.splitlines()[0] if out else f"exit {code}") + ".")
        return False

    def _forget_login_start(self) -> None:
        try:
            self._state_path().unlink()
        except FileNotFoundError:
            pass
        except OSError:
            pass
