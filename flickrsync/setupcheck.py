"""The Setup tab's checks (PLAN.md -> *Setup tab*): what each of the ten steps looks like, the fixed "Install for
me", the Google Drive test, the path choice, the daily health check and the final check.

Nothing here runs by itself. Every check runs when the Setup tab asks for it, when a button is clicked, or from the
once-a-day health check, and every outside effect (processes, the file system, Flickr, the clock) is passed in, so
the tests need none of them. The only things written are:

* ``setup.json`` in the data folder (the chosen path, the last Drive test, the last final check, the last health check);
* the ``FlickrSync`` folder with its four subfolders in the Google Drive location, when the user asks for it;
* one small test file per Drive subfolder during the Drive test, removed again at once;
* FlickrSync's own Python environment (``<data folder>/venv``) and the two packages in it (safety rule 7).

Standard library only; Python 3.10+.
"""
from __future__ import annotations

import importlib.util
import ntpath
import os
import secrets
import subprocess
import sys
import threading
from collections import deque
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Callable, Deque, Dict, Iterable, List, Mapping, Optional, Sequence, Tuple

from cedarwoodcommon import files, volumes
from flickrsync import config, flickr

SETUP_FILE = "setup.json"
START_STEP = 11  #: **Start upload now** (decision #143)
MIN_PYTHON = (3, 10)
FOLDER_NAME = "FlickrSync"
SHARED_DIR, BACKUPS_DIR, EXPORT_DIR, INDEX_DIR = "shared", "backups", "export", "drive-index"
SUBFOLDERS = (SHARED_DIR, BACKUPS_DIR, EXPORT_DIR, INDEX_DIR)
HEALTH_EVERY_S = 86400
ECHO_WAIT_S = 600  #: how long the "seen by another computer" check waits
MIN_FREE_MEMORY = 200 << 20  #: for HEIC conversion (final check)
HEIC_PACKAGES = ("pillow", "pillow-heif")
HEIC_MODULES = ("PIL", "pillow_heif")

# A step's state.
DONE, NEEDS, RUNNING, OPTIONAL, NOT_RUN = "done", "needs_action", "in_progress", "optional", "not_run"
# A check's state.
OK, WARN, FAIL, SKIPPED, WAITING = "ok", "warn", "fail", "skipped", "waiting"

FIRST, ANOTHER = "first", "another"

REQUIRED_STEPS = (1, 3, 4, 5, 6, 7, 8)


# ------------------------------------------------------------------------------------------- setup.json


@dataclass
class SetupState:
    """What Setup remembers between visits (``setup.json``, under 5 KB, replaced in one step)."""

    path: Optional[str] = None  #: ``first`` or ``another``
    drive_test: Optional[dict] = None
    final_check: Optional[dict] = None
    health: Optional[dict] = None  #: ``{"t": ..., "failed": [step numbers]}``
    offline_ack: Optional[dict] = None  #: ``{"t": ..., "location": ...}``: the user said ``shared`` is Available offline
    uploads_started: Optional[dict] = None  #: ``{"t": ...}``: Start upload now was pressed (``t`` None: had uploaded)

    def shared_offline_confirmed(self, location: Optional[str]) -> bool:
        """Did the user confirm it for this Google Drive location? A different location asks again."""
        ack = self.offline_ack or {}
        return bool(location) and ack.get("location") == str(location) and isinstance(ack.get("t"), int)

    def confirm_shared_offline(self, now: int, location: str) -> None:
        self.offline_ack = {"t": int(now), "location": str(location)}

    @classmethod
    def load(cls, data_dir: Path) -> "SetupState":
        obj, _ = files.read_json(Path(data_dir) / SETUP_FILE)
        if not isinstance(obj, dict):
            return cls()

        def dic(key: str) -> Optional[dict]:
            v = obj.get(key)
            return v if isinstance(v, dict) else None
        path = obj.get("path")
        return cls(path if path in (FIRST, ANOTHER) else None, dic("drive_test"), dic("final_check"), dic("health"),
                   dic("offline_ack"), dic("uploads_started"))

    def save(self, data_dir: Path) -> bool:
        rec: Dict[str, Any] = {"v": 1}
        for key in ("path", "drive_test", "final_check", "health", "offline_ack", "uploads_started"):
            if getattr(self, key) is not None:
                rec[key] = getattr(self, key)
        return files.write_json_if_changed(Path(data_dir) / SETUP_FILE, rec)


# ------------------------------------------------------------------------------------------- the ten steps


@dataclass(frozen=True)
class Step:
    number: int
    key: str
    title: str
    state: str
    detail: str = ""
    required: bool = True

    def to_json(self) -> dict:
        return {"n": self.number, "key": self.key, "title": self.title, "state": self.state, "detail": self.detail,
                "required": self.required}


@dataclass
class Facts:
    """Everything the ten steps are judged from, gathered by the caller (see :func:`gather`)."""

    python: Tuple[int, int, int] = (0, 0, 0)
    python_path: str = ""
    heic: str = "missing"  #: ``ready``, ``restart`` (installed in the environment, not used by this process) or ``missing``
    installing: bool = False
    drive_location: Optional[str] = None
    drive_test: Optional[dict] = None
    drive_folder_exists: bool = False
    api_key: bool = False
    key_mismatch: Sequence[str] = ()
    connected: bool = False
    account_nsid: Optional[str] = None
    name: Optional[str] = None
    name_clash: bool = False
    library_ready: bool = False
    library_reading: bool = False
    folders: int = 0
    start_at_login: bool = False
    final_ok: Optional[bool] = None
    started: bool = False
    path: Optional[str] = None


def python_help(platform: Optional[str] = None) -> str:
    plat = platform or sys.platform
    if plat.startswith("win"):
        return ("In PowerShell run: winget install Python.Python.3.14. Or download the installer from python.org "
                "and tick \"Add python.exe to PATH\".")
    if plat == "darwin":
        return "Use the installer from python.org, or run: brew install python"
    return "On Ubuntu or Debian run: sudo apt install python3 python3-venv"


def evaluate(f: Facts) -> List[Step]:
    """The eleven steps and their states."""
    steps: List[Step] = []

    def add(n: int, key: str, title: str, state: str, detail: str = "", required: bool = True) -> None:
        steps.append(Step(n, key, title, state, detail, required))

    ver = ".".join(str(x) for x in f.python)
    if f.python[:2] >= MIN_PYTHON:
        add(1, "python", "Python", DONE, f"Python {ver} at {f.python_path}")
    else:
        add(1, "python", "Python", NEEDS, f"Python {ver} is too old: 3.10 or newer is needed. {python_help()}")

    if f.installing:
        add(2, "heic", "HEIC support", RUNNING, "Installing…", required=False)
    elif f.heic == "ready":
        add(2, "heic", "HEIC support", DONE, "Installed", required=False)
    elif f.heic == "restart":
        add(2, "heic", "HEIC support", NEEDS, "Installed. Restart FlickrSync with its start-up file to use it.",
            required=False)
    else:
        add(2, "heic", "HEIC support", OPTIONAL,
            "Not installed: HEIC files wait under Problems. Click Install for me.", required=False)

    test = f.drive_test or {}
    if not f.drive_location:
        add(3, "drive", "Google Drive folders", NEEDS, "Choose a location in Google Drive.")
    elif not f.drive_folder_exists:
        add(3, "drive", "Google Drive folders", NEEDS,
            "The FlickrSync folder isn't there yet: click Create folders" +
            (" (or wait for Google Drive to sync it)." if f.path == ANOTHER else "."))
    elif not test:
        add(3, "drive", "Google Drive folders", NEEDS, "Click Test access.")
    elif test.get("state") == WAITING:
        add(3, "drive", "Google Drive folders", RUNNING, test.get("detail", "Waiting for another computer to see this one…"))
    elif test.get("ok"):
        add(3, "drive", "Google Drive folders", DONE, test.get("detail", "Passed"))
    else:
        add(3, "drive", "Google Drive folders", NEEDS, test.get("detail", "The Google Drive test failed."))

    if not f.api_key:
        add(4, "api_key", "Flickr API key", NEEDS,
            "Create the app on Flickr (non-commercial key named FlickrSync) and paste the key and secret."
            if f.path != ANOTHER else "Copy the key and secret from Flickr's \"your apps\" page.")
    elif f.key_mismatch:
        add(4, "api_key", "Flickr API key", NEEDS,
            "Different from the key on " + ", ".join(f.key_mismatch) + ". Use the same key on every computer.")
    else:
        add(4, "api_key", "Flickr API key", DONE, "Saved")

    if f.connected and f.account_nsid:
        add(5, "connect", "Connect your Flickr account", DONE, "Connected with upload-only access")
    else:
        add(5, "connect", "Connect your Flickr account", NEEDS, "Connect FlickrSync to your Flickr account.")

    if not f.name:
        add(6, "name", "Name this computer", NEEDS, "Give this computer a name.")
    elif f.name_clash:
        add(6, "name", "Name this computer", NEEDS, f"Another computer is also called {f.name}. Pick a different name.")
    else:
        add(6, "name", "Name this computer", DONE, f.name)

    if f.library_ready:
        add(7, "library", "Read your Flickr library", DONE, "The library list is ready")
    elif f.library_reading:
        add(7, "library", "Read your Flickr library", RUNNING, "Reading your Flickr library…")
    else:
        add(7, "library", "Read your Flickr library", NEEDS,
            "Read the whole library from Flickr." if f.path != ANOTHER else
            "Start from another computer's new-computer package, build from the shared folder, or read the full library.")

    if f.folders > 0:
        add(8, "folders", "Choose folders", DONE, f"{f.folders} folder{'s' if f.folders != 1 else ''}")
    else:
        add(8, "folders", "Choose folders", NEEDS, "Add at least one folder on the Folders tab.")

    add(9, "autostart", "Start at login", DONE if f.start_at_login else OPTIONAL,
        "On" if f.start_at_login else "Off", required=False)

    if f.final_ok is True:
        add(10, "final", "Final check", DONE, "Passed", required=False)
    elif f.final_ok is False:
        add(10, "final", "Final check", NEEDS, "Something needs attention. See the result.", required=False)
    else:
        add(10, "final", "Final check", NOT_RUN, "Recommended: a dry run that uploads nothing.", required=False)

    if f.started:
        add(START_STEP, "start", "Start uploading", DONE, "Uploading has started")
    else:
        ready = all(s.state == DONE for s in steps if s.required)
        add(START_STEP, "start", "Start uploading", NEEDS if ready else NOT_RUN,
            "Press Start upload now." if ready else "Finish the required steps first.")
    return steps


def setup_complete(steps: Sequence[Step]) -> bool:
    """All required steps pass, the press of **Start upload now** included."""
    return all(s.state == DONE for s in steps if s.required)


def header(steps: Sequence[Step]) -> str:
    return "Setup finished" if setup_complete(steps) else "Setup not finished"


def gather(*, data_dir: Path, settings: Any, login: Optional[config.Login], state: SetupState, db: Any = None,
           catalog: Any = None, findings: Any = None, me: str = "", library_reading: bool = False,
           installing: bool = False, find_spec: Callable[[str], Any] = importlib.util.find_spec,
           version_info: Sequence[int] = tuple(sys.version_info[:3]), executable: str = sys.executable) -> Facts:
    """Read the facts from the real objects. ``findings`` is what ``shared.Heartbeats.read`` returned."""
    loc = settings.get("drive_location")
    folder_ok = bool(loc) and (Path(loc) / FOLDER_NAME).is_dir()
    folders = 0
    if db is not None:
        folders = int(db.con.execute("SELECT count(*) FROM folders").fetchone()[0])
    return Facts(
        python=(int(version_info[0]), int(version_info[1]), int(version_info[2]) if len(version_info) > 2 else 0),
        python_path=executable,
        heic=heic_status(data_dir, find_spec),
        installing=installing,
        drive_location=str(loc) if loc else None,
        drive_test=state.drive_test,
        drive_folder_exists=folder_ok,
        api_key=login is not None,
        key_mismatch=tuple(getattr(findings, "key_mismatch", ()) or ()),
        connected=bool(login and login.connected),
        account_nsid=login.user_nsid if login else None,
        name=settings.get("name"),
        name_clash=me in (getattr(findings, "duplicate_names", ()) or ()),
        library_ready=bool(catalog is not None and catalog.ready),
        library_reading=library_reading,
        folders=folders,
        start_at_login=bool(settings.get("start_at_login")),
        final_ok=None if not state.final_check else bool(state.final_check.get("ok")),
        started=state.uploads_started is not None,
        path=state.path)


# ------------------------------------------------------------------------------------------- which path


def choose_path(state: SetupState, other_computers: int) -> Tuple[str, Optional[str]]:
    """After step 3: other computers' heartbeats mean *Adding another computer*. None mean *First computer*, unless
    the user chose *Adding another computer*: Google Drive may simply not have brought their files over yet.
    Returns the path and a sentence to show when it differs from what was chosen (``None`` if it doesn't)."""
    path = ANOTHER if other_computers > 0 or state.path == ANOTHER else FIRST
    note = None
    if state.path is not None and state.path != path:
        note = "Other computers were found in the shared folder, so this is Adding another computer."
    state.path = path
    return path, note


# ------------------------------------------------------------------------------------------- HEIC support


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


# ------------------------------------------------------------------------------------------- Google Drive


@dataclass(frozen=True)
class Check:
    key: str
    title: str
    state: str
    detail: str = ""

    def to_json(self) -> dict:
        return {"key": self.key, "title": self.title, "state": self.state, "detail": self.detail}


_DRIVE_PROCESS = {"win32": "GoogleDriveFS.exe", "darwin": "Google Drive"}


def process_running(name: str, *, run: Callable[..., Any] = subprocess.run) -> Optional[bool]:
    """Is a program with this name running? ``None`` if that can't be told."""
    try:
        if os.name == "nt":
            out = run(["tasklist", "/FI", f"IMAGENAME eq {name}", "/NH", "/FO", "CSV"], capture_output=True, text=True,
                      timeout=15, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
            return name.lower() in (out.stdout or "").lower()
        return run(["pgrep", "-x", name], capture_output=True, timeout=15).returncode == 0
    except (OSError, subprocess.SubprocessError):
        return None


def _volume_label(root: str) -> str:
    info = volumes.volume_for_path(root)
    return info.label if info else ""


def drive_roots(platform: Optional[str] = None, *, isdir: Callable[[str], bool] = os.path.isdir,
                label_of: Callable[[str], str] = _volume_label, home: Optional[Path] = None,
                letters: str = "DEFGHIJKLMNOPQRSTUVWXYZ") -> List[Path]:
    """Where Google Drive for desktop is mounted: the places to offer as the "Google Drive location".

    Windows: a drive whose label starts with "Google Drive", or (as Drive for desktop labels it, checked on a real
    computer) is the account's address followed by " - Google Drive", cut at 32 characters. The second form must hold a
    ``My Drive`` folder. Two signed-in accounts give two places. The label holds the address, so it is never stored
    or shown anywhere but this computer's Setup page. Note that asking a drive for its label can wake a sleeping
    external drive; this runs only while Setup is open. macOS: the
    ``~/Library/CloudStorage/GoogleDrive-*`` folders. Linux has no official client, so nothing is guessed."""
    plat = platform or sys.platform
    out: List[Path] = []
    if plat.startswith("win"):
        for letter in letters:
            root = f"{letter}:\\"
            if not isdir(root):
                continue
            label = label_of(root).lower()
            mine = ntpath.join(root, "My Drive")
            if label.startswith("google drive") or (" - google" in label and isdir(mine)):
                out.append(Path(mine if isdir(mine) else root))
    elif plat == "darwin":
        base = (home or Path.home()) / "Library" / "CloudStorage"
        try:
            for p in sorted(base.glob("GoogleDrive-*")):
                mine = p / "My Drive"
                out.append(mine if mine.is_dir() else p)
        except OSError:
            pass
    return out


def create_folders(location: Path) -> List[str]:
    """Make ``FlickrSync`` and its four subfolders in the chosen location (which must already exist) and nothing
    else. Returns what was created. Refuses a location inside the code folder."""
    loc = Path(location)
    if not loc.is_dir():
        raise config.ConfigError(f"{loc} isn't a folder")
    try:
        (loc / FOLDER_NAME).resolve().relative_to(config.CODE_DIR.resolve())
    except ValueError:
        pass
    else:
        raise config.ConfigError("the Google Drive location can't be inside the FlickrSync code folder")
    made: List[str] = []
    for rel in ("", *SUBFOLDERS):
        p = loc / FOLDER_NAME / rel if rel else loc / FOLDER_NAME
        if not p.is_dir():
            p.mkdir(parents=False, exist_ok=True)
            made.append(str(p))
    return made


_WIN_CLOUD = 0x400000 | 0x40000 | 0x1000  # RECALL_ON_DATA_ACCESS, RECALL_ON_OPEN, OFFLINE
_MAC_DATALESS = 0x40000000  # SF_DATALESS


def cloud_state(folder: Path, *, limit: int = 20) -> str:
    """``cloud`` if the files in ``folder`` are online-only placeholders, ``local`` if they are on this computer, or
    ``unknown`` (an empty folder, or a system that doesn't say). Looks at up to ``limit`` files; reads nothing."""
    seen = 0
    cloud = local = 0
    stack = [Path(folder)]
    try:
        while stack and seen < limit:
            with os.scandir(stack.pop()) as it:
                for entry in it:
                    if entry.is_dir(follow_symlinks=False):
                        stack.append(Path(entry.path))
                        continue
                    st = entry.stat(follow_symlinks=False)
                    attrs = getattr(st, "st_file_attributes", None)
                    flags = getattr(st, "st_flags", None)
                    if attrs is not None:
                        is_cloud = bool(attrs & _WIN_CLOUD)
                    elif flags is not None and sys.platform == "darwin":
                        is_cloud = bool(flags & _MAC_DATALESS)
                    else:
                        return "unknown"
                    cloud, local, seen = cloud + is_cloud, local + (not is_cloud), seen + 1
                    if seen >= limit:
                        break
    except OSError:
        return "unknown"
    if cloud and not local:
        return "cloud"
    if local and not cloud:
        return "local"
    return "unknown" if not seen else ("cloud" if cloud > local else "local")


@dataclass
class DriveTestResult:
    t: int
    checks: List[Check]
    path: str

    @property
    def state(self) -> str:
        if any(c.state == FAIL for c in self.checks):
            return FAIL
        if any(c.state == WAITING for c in self.checks):
            return WAITING
        return OK

    @property
    def ok(self) -> bool:
        return self.state == OK

    def detail(self) -> str:
        bad = [c for c in self.checks if c.state in (FAIL, WAITING)]
        if not bad:
            return "All checks passed."
        return " ".join(f"{c.title}: {c.detail}" for c in bad)

    def to_json(self) -> dict:
        return {"t": self.t, "path": self.path, "ok": self.ok, "state": self.state, "detail": self.detail(),
                "checks": [c.to_json() for c in self.checks]}


def run_drive_test(location: Optional[Path], now: int, *, path: str, peers: Sequence[Any] = (), me: str = "",
                   my_nsid: Optional[str] = None, echo_state: str = "idle", platform: Optional[str] = None,
                   running: Callable[[str], Optional[bool]] = process_running,
                   roots: Optional[Sequence[Path]] = None, cloud: Callable[[Path], str] = cloud_state,
                   token: Callable[[], str] = lambda: secrets.token_hex(8),
                   offline_ack: bool = False) -> DriveTestResult:
    """The seven checks of Setup step 3. ``peers`` are the heartbeats read from ``shared/computers``,
    ``echo_state`` is ``SetupEcho.observe``'s answer (only used on the *another* path); ``offline_ack`` is the user's
    confirmation that ``shared`` is Available offline (``SetupState.shared_offline_confirmed``)."""
    plat = platform or sys.platform
    checks: List[Check] = []

    def add(key: str, title: str, state: str, detail: str = "") -> None:
        checks.append(Check(key, title, state, detail))

    # 1. Google Drive for desktop is running and signed in
    name = _DRIVE_PROCESS.get("win32" if plat.startswith("win") else plat)
    up = running(name) if name else None
    found = list(roots) if roots is not None else drive_roots(plat)
    if up or found:
        add("running", "Google Drive is running", OK, "Found at " + str(found[0]) if found else "The program is running.")
    elif name is None:
        add("running", "Google Drive is running", WARN, "FlickrSync can't tell on this system; the folder check decides.")
    else:
        add("running", "Google Drive is running", FAIL, "Install Google Drive for desktop and sign in.")
    linux = plat.startswith("linux")  # no official client: the user brings their own sync tool (decision #130)

    # 2. the folder is there, with its subfolders
    root = Path(location) / FOLDER_NAME if location else None
    if root is None or not root.is_dir():
        add("folder", "FlickrSync folder found", FAIL,
            "Choose a location first." if root is None else f"{root} isn't there. Click Create folders.")
        return DriveTestResult(int(now), checks, path)
    missing = [s for s in SUBFOLDERS if not (root / s).is_dir()]
    for s in missing:
        (root / s).mkdir(exist_ok=True)
    add("folder", "FlickrSync folder found", OK, str(root) + (f" (made {', '.join(missing)})" if missing else ""))

    # 3. stored the right way. Windows and Linux give no sign (checked on a real Drive: online-only files carry the
    # same attributes as offline ones), so ``shared`` needs the user's confirmation there; macOS can be asked.
    notes: List[str] = []
    state = OK
    trusted = plat == "darwin"
    shared_state = cloud(root / SHARED_DIR) if trusted else "unknown"
    if shared_state == "cloud":
        state = FAIL
        notes.append("The shared folder is online-only. Right-click it in Google Drive and choose Available offline.")
    elif shared_state == "unknown":
        if offline_ack:
            notes.append("You confirmed that shared is kept on this computer." if linux
                         else "You confirmed that shared is Available offline.")
        elif linux:
            state = FAIL
            notes.append("Make sure your sync tool keeps the shared folder on this computer, then tick the box under "
                         "instruction 3.")
        else:
            state = FAIL
            notes.append("Set shared to Available offline (right-click the folder, Offline access, Available "
                         "offline), then tick the box under instruction 3.")
    for s in (BACKUPS_DIR, EXPORT_DIR, INDEX_DIR):
        if trusted and cloud(root / s) == "local":
            state = WARN if state == OK else state
            notes.append(f"The {s} folder is kept offline. Choose Online only in Google Drive to save space.")
    if not trusted and not linux and state == OK:
        notes.append("Set backups, export and drive-index to Online only to save space (not checked here).")
    add("storage", "Offline settings", state, " ".join(notes) if notes else "As expected.")

    # 4. can write and remove a file in each
    problems: List[str] = []
    for s in SUBFOLDERS:
        probe = root / s / f"~flickrsync-test-{token()}.tmp"
        body = token().encode()
        try:
            probe.write_bytes(body)
            same = probe.read_bytes() == body
            probe.unlink()
            if not same:
                problems.append(f"{s}: what was read back differs")
        except OSError as exc:
            problems.append(f"{s}: {exc.strerror or exc}")
            try:
                probe.unlink()
            except OSError:
                pass
    add("write", "Can write and remove a file", FAIL if problems else OK, "; ".join(problems) or "All four folders.")

    # 5. other computers
    others = [p for p in peers if p.id != me]
    if others:
        add("others", "Other computers found", OK,
            ", ".join(f"{p.hb.name} ({_age(now - p.hb.last_seen_t)})" for p in others))
    else:
        add("others", "Other computers found", OK if path == FIRST else WARN,
            "None yet: this is the first computer." if path == FIRST else "None found yet. Is Google Drive signed in to the same account and synced?")

    # 6. seen by another computer
    if path == ANOTHER:
        if echo_state == "later":
            add("echo", "Seen by another computer", WARN, "Not checked yet: this check is built in a later part.")
        elif echo_state == "seen":
            add("echo", "Seen by another computer", OK, "Sync works both ways.")
        elif echo_state == "expired":
            add("echo", "Seen by another computer", FAIL, "No other computer saw this one in time. Check Google Drive on both.")
        else:
            add("echo", "Seen by another computer", WAITING, "Waiting for another computer that is running FlickrSync (up to 10 minutes).")
    else:
        add("echo", "Seen by another computer", SKIPPED, "Not needed on the first computer.")

    # 7. same Flickr account
    mine = my_nsid
    theirs = sorted({p.hb.account_nsid for p in others if p.hb.account_nsid})
    if mine is None:
        add("account", "Same Flickr account", SKIPPED, "Connect Flickr (step 5) and test again.")
    elif any(t != mine for t in theirs):
        add("account", "Same Flickr account", FAIL, "Another computer uses a different Flickr account. Uploads are blocked until that is fixed.")
    else:
        add("account", "Same Flickr account", OK, "Matches the other computers." if theirs else "No other computer to compare with.")
    return DriveTestResult(int(now), checks, path)


def _age(seconds: int) -> str:
    s = max(0, int(seconds))
    if s < 90:
        return "just now"
    if s < 5400:
        return f"{s // 60} min ago"
    if s < 172800:
        return f"{s // 3600} h ago"
    return f"{s // 86400} days ago"


# ------------------------------------------------------------------------------------------- health and final


def health_due(state: SetupState, now: int) -> bool:
    t = (state.health or {}).get("t")
    return not isinstance(t, int) or now - t >= HEALTH_EVERY_S or now < t - 3600


def health_check(data_dir: Path, state: SetupState, now: int, *, drive_location: Optional[str],
                 find_spec: Callable[[str], Any] = importlib.util.find_spec,
                 version_info: Sequence[int] = tuple(sys.version_info[:3])) -> List[int]:
    """The once-a-day check after setup is complete: Python, HEIC importable (only if it was ever installed here),
    and the FlickrSync folder present and writable. Writes nothing in Google Drive. Returns the steps that failed;
    they reopen on the Setup tab."""
    failed: List[int] = []
    if tuple(version_info[:2]) < MIN_PYTHON:
        failed.append(1)
    venv = venv_dir(data_dir)
    broken = venv.is_dir() and not (venv_python(data_dir).exists() and venv_has_packages(data_dir))
    inside = Path(sys.prefix).resolve() == venv.resolve() if venv.is_dir() else False
    if broken or (inside and not heic_importable(find_spec)):
        failed.append(2)
    root = Path(drive_location) / FOLDER_NAME if drive_location else None
    if root is None or not all((root / s).is_dir() and os.access(root / s, os.W_OK) for s in SUBFOLDERS):
        failed.append(3)
    state.health = {"t": int(now), "failed": failed}
    return failed


def allowlist_selftest() -> Tuple[bool, str]:
    """The build's safety check, run on the live code: the client may call only the login test, the library
    listing and the upload endpoint, asks for ``write`` permission, and refuses anything else before sending."""
    from flickrcommon import flickrclient as fc
    if flickr.ALLOWED != frozenset({flickr.TEST_LOGIN, flickr.GET_PHOTOS, fc.UPLOAD}):
        return False, "The allowlist has changed."
    if flickr.PERMISSION != "write":
        return False, "The permission asked for is not write."
    client = flickr.new_client(config.Login("selftest-key", "selftest-secret"))
    try:
        client.call("selftest.method.refused")
    except fc.NotAllowed:
        return True, "Only the login test, the library listing and uploads are allowed; anything else is refused."
    except Exception as exc:  # anything but a refusal before sending is a failure
        return False, f"A method outside the allowlist wasn't refused cleanly: {type(exc).__name__}"
    return False, "A method outside the allowlist wasn't refused."


@dataclass
class FinalResult:
    t: int
    checks: List[Check]
    dry_run: List[dict]

    @property
    def ok(self) -> bool:
        return not any(c.state == FAIL for c in self.checks)

    def to_json(self) -> dict:
        return {"t": self.t, "ok": self.ok, "checks": [c.to_json() for c in self.checks], "dry_run": self.dry_run}


def final_check(now: int, *, first_computer: bool, login_check: Callable[[], str],
                budget_status: Callable[[], str], head_check: Callable[[], Optional[bool]],
                drive_checks: Callable[[], Sequence[Check]], free_memory: Callable[[], Optional[int]],
                dry_run: Callable[[], Sequence[Any]],
                selftest: Callable[[], Tuple[bool, str]] = allowlist_selftest) -> FinalResult:
    """Step 10. Uploads nothing and writes no claim. Each item is independent: one failing doesn't stop the rest."""
    checks: List[Check] = []

    def guard(key: str, title: str, fn: Callable[[], Tuple[str, str]]) -> None:
        try:
            state, detail = fn()
        except Exception as exc:  # a check that can't run is a failed check, not a crash
            state, detail = FAIL, f"{type(exc).__name__}: {exc}"[:200]
        checks.append(Check(key, title, state, detail))

    guard("safety", "Safety allowlist self-test", lambda: (lambda r: (OK if r[0] else FAIL, r[1]))(selftest()))
    guard("login", "Flickr login", lambda: (OK, login_check()))
    guard("budget", "Flickr API budget", lambda: (OK, budget_status()))

    def head() -> Tuple[str, str]:
        got = head_check()
        if got is None:
            return SKIPPED, "No library item to check yet."
        return (OK, "The image server answered.") if got else (FAIL, "The Flickr image server didn't answer.")
    guard("head", "Flickr image server is reachable", head)

    def drive() -> Tuple[str, str]:
        got = list(drive_checks())
        bad = [c for c in got if c.state == FAIL]
        return (FAIL, "; ".join(f"{c.title}: {c.detail}" for c in bad)) if bad else (OK, "Checks 1 to 5 of the Google Drive test pass.")
    guard("drive", "Shared folder", drive)

    def memory() -> Tuple[str, str]:
        free = free_memory()
        if free is None:
            return WARN, "Free memory can't be read on this system."
        mb = free // (1 << 20)
        return (OK, f"{mb} MB free.") if free >= MIN_FREE_MEMORY else (WARN, f"{mb} MB free; HEIC conversion wants 200 MB.")
    guard("memory", "Free memory for HEIC conversion", memory)

    items: List[dict] = []

    def dry() -> Tuple[str, str]:
        got = list(dry_run())
        items.extend({"path": i.path, "what": i.what, "would_upload": bool(i.would_upload)} for i in got)
        if not got:
            return SKIPPED, "No local files to try yet (add folders first, and read the library)."
        return OK, f"{len(got)} file{'s' if len(got) != 1 else ''} tried; nothing was written or uploaded."
    guard("dry_run", "Dry-run match", dry)

    if first_computer:
        checks.append(Check("package", "Adding your next computer", OK,
                            "When you add another computer, create a one-time new-computer package on the Settings tab."))
    return FinalResult(int(now), checks, items)
