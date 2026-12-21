"""The Setup tab's checks (PLAN.md -> *Setup tab*): what each of the ten steps looks like, the fixed "Install for
me", the Google Drive test, the path choice, the daily health check and the final check.

Nothing here runs by itself. Every check runs when the Setup tab asks for it, when a button is clicked, or from the
once-a-day health check, and every outside effect (processes, the file system, Flickr, the clock) is passed in, so
the tests need none of them. The only thing written here is ``setup.json`` in the data folder (the chosen path, the
last Drive test, the last final check, the last health check).

The Drive test and the folder creation are in :mod:`drivecheck`, "Install for me" is in :mod:`heicinstall`, and their
public names are re-exported here.

Standard library only; Python 3.14+.
"""
from __future__ import annotations

import importlib.util
import os
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional, Sequence, Tuple

from cedarwoodcommon import files
from flickrsync import config, flickr
from flickrsync.db import MODE
from flickrsync.drivecheck import (ANOTHER, BACKUPS_DIR, EXPORT_DIR, FAIL, FIRST, FOLDER_NAME, INDEX_DIR, OK,  # noqa: F401
                                   SHARED_DIR, SKIPPED, SUBFOLDERS, WAITING, WARN, Check, DriveTestResult, cloud_state,
                                   create_folders, drive_roots, process_running, run_drive_test)
from flickrsync.ffmpegsetup import ffmpeg_ready
from flickrsync.heicinstall import (HEIC_MODULES, HEIC_PACKAGES, HeicInstaller, InstallResult, Runner,  # noqa: F401
                                    heic_importable, heic_status, manual_command, run_command, venv_dir,
                                    venv_has_packages, venv_python)

SETUP_FILE = "setup.json"
START_STEP = 12  #: **Start upload now** (decision #143)
MIN_PYTHON = (3, 14)
HEALTH_EVERY_S = 86400
ECHO_WAIT_S = 600  #: how long the "seen by another computer" check waits
MIN_FREE_MEMORY = 200 << 20  #: for HEIC conversion (final check)

# A step's state.
DONE, NEEDS, RUNNING, OPTIONAL, NOT_RUN = "done", "needs_action", "in_progress", "optional", "not_run"

REQUIRED_STEPS = (1, 3, 4, 5, 6, 7, 8, 9)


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
    restored_as: Optional[dict] = None  #: ``{"t": ..., "name": ...}``: this install took over another computer
    restore_failed: Optional[dict] = None  #: ``{"t": ..., "why": ...}``: the last try, shown in step 8

    @property
    def started(self) -> bool:
        """Is Start upload now in force? A record without ``t`` says it has to be pressed again."""
        return self.uploads_started is not None and "t" in self.uploads_started

    def ask_to_start_again(self) -> None:
        """After switching accounts. Not ``None``: that would let earlier uploads count as a press again."""
        self.uploads_started = {"again": True}

    def become_new_computer(self) -> None:
        """A copied data folder was said to be a new computer (decision #216): nothing tested or confirmed on the old
        machine counts here, and it joins as an added computer."""
        self.path = ANOTHER
        self.drive_test = self.final_check = self.health = self.offline_ack = None
        self.restored_as = self.restore_failed = None
        self.ask_to_start_again()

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
                   dic("offline_ack"), dic("uploads_started"), dic("restored_as"),
                   dic("restore_failed"))

    def save(self, data_dir: Path) -> bool:
        rec: Dict[str, Any] = {"v": 1}
        for key in ("path", "drive_test", "final_check", "health", "offline_ack", "uploads_started", "restored_as", "restore_failed"):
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
    ffmpeg: str = "ready"  #: ``ready`` or ``missing`` (the default keeps older tests simple; ``gather`` always sets it)
    ffmpeg_installing: bool = False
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
    """The twelve steps and their states."""
    steps: List[Step] = []

    def add(n: int, key: str, title: str, state: str, detail: str = "", required: bool = True) -> None:
        steps.append(Step(n, key, title, state, detail, required))

    ver = ".".join(str(x) for x in f.python)
    if f.python[:2] >= MIN_PYTHON:
        add(1, "python", "Python", DONE, f"Python {ver} at {f.python_path}")
    else:
        add(1, "python", "Python", NEEDS, f"Python {ver} is too old: 3.14 or newer is needed. {python_help()}")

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

    if f.ffmpeg_installing:
        add(3, "video", "Video support", RUNNING, "Downloading ffmpeg…")
    elif f.ffmpeg == "ready":
        add(3, "video", "Video support", DONE, "ffmpeg is installed")
    else:
        add(3, "video", "Video support", NEEDS,
            "ffmpeg isn't installed here: uploads wait until it is. Click Download ffmpeg.")

    test = f.drive_test or {}
    if not f.drive_location:
        add(4, "drive", "Google Drive folders", NEEDS, "Choose a location in Google Drive.")
    elif not f.drive_folder_exists:
        add(4, "drive", "Google Drive folders", NEEDS,
            "The FlickrSync folder isn't there yet: click Create folders" +
            (" (or wait for Google Drive to sync it)." if f.path == ANOTHER else "."))
    elif not test:
        add(4, "drive", "Google Drive folders", NEEDS, "Click Test access.")
    elif test.get("state") == WAITING:
        add(4, "drive", "Google Drive folders", RUNNING, test.get("detail", "Waiting for another computer to see this one…"))
    elif test.get("ok"):
        add(4, "drive", "Google Drive folders", DONE, test.get("detail", "Passed"))
    else:
        add(4, "drive", "Google Drive folders", NEEDS, test.get("detail", "The Google Drive test failed."))

    if not f.api_key:
        add(5, "api_key", "Flickr API key", NEEDS,
            "Create the app on Flickr (non-commercial key named FlickrSync) and paste the key and secret."
            if f.path != ANOTHER else "Copy the key and secret from Flickr's \"your apps\" page.")
    elif f.key_mismatch:
        add(5, "api_key", "Flickr API key", NEEDS,
            "Different from the key on " + ", ".join(f.key_mismatch) + ". Use the same key on every computer.")
    else:
        add(5, "api_key", "Flickr API key", DONE, "Saved")

    if f.connected and f.account_nsid:
        add(6, "connect", "Connect your Flickr account", DONE, "Connected with upload-only access")
    else:
        add(6, "connect", "Connect your Flickr account", NEEDS, "Connect FlickrSync to your Flickr account.")

    if not f.name:
        add(7, "name", "Name this computer", NEEDS, "Give this computer a name.")
    elif f.name_clash:
        add(7, "name", "Name this computer", NEEDS, f"Another computer is also called {f.name}. Pick a different name.")
    else:
        add(7, "name", "Name this computer", DONE, f.name)

    if f.library_ready:
        add(8, "library", "Read your Flickr library", DONE, "The library list is ready")
    elif f.library_reading:
        add(8, "library", "Read your Flickr library", RUNNING, "Reading your Flickr library…")
    else:
        add(8, "library", "Read your Flickr library", NEEDS,
            "Read the whole library from Flickr." if f.path != ANOTHER else
            "Takes the library list from the shared folder, or reads Flickr, once your account is connected.")

    if f.folders > 0:
        add(9, "folders", "Choose folders", DONE, f"{f.folders} folder{'s' if f.folders != 1 else ''}")
    else:
        add(9, "folders", "Choose folders", NEEDS, "Add at least one folder on the Folders tab.")

    add(10, "autostart", "Start at login", DONE if f.start_at_login else OPTIONAL,
        "On" if f.start_at_login else "Off", required=False)

    if f.final_ok is True:
        add(11, "final", "Final check", DONE, "Passed", required=False)
    elif f.final_ok is False:
        add(11, "final", "Final check", NEEDS, "Something needs attention. See the result.", required=False)
    else:
        add(11, "final", "Final check", NOT_RUN, "Recommended: a dry run that uploads nothing.", required=False)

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
           installing: bool = False, ffmpeg_installing: bool = False, find_spec: Callable[[str], Any] = importlib.util.find_spec,
           version_info: Sequence[int] = tuple(sys.version_info[:3]), executable: str = sys.executable) -> Facts:
    """Read the facts from the real objects. ``findings`` is what ``shared.Heartbeats.read`` returned."""
    loc = settings.get("drive_location")
    folder_ok = bool(loc) and (Path(loc) / FOLDER_NAME).is_dir()
    folders = 0
    if db is not None:
        folders = int(db.con.execute(f"SELECT count(*) FROM folders WHERE mode != {MODE.REQUESTED}").fetchone()[0])
    return Facts(
        python=(int(version_info[0]), int(version_info[1]), int(version_info[2]) if len(version_info) > 2 else 0),
        python_path=executable,
        heic=heic_status(data_dir, find_spec),
        installing=installing,
        ffmpeg="ready" if ffmpeg_ready(data_dir) else "missing",
        ffmpeg_installing=ffmpeg_installing,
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
        started=state.started,
        path=state.path)


# ------------------------------------------------------------------------------------------- which path


def choose_path(state: SetupState, other_computers: int) -> Tuple[str, Optional[str]]:
    """After step 4: other computers' heartbeats mean *Adding another computer*. None mean *First computer*, unless
    the user chose *Adding another computer*: Google Drive may simply not have brought their files over yet.
    Returns the path and a sentence to show when it differs from what was chosen (``None`` if it doesn't)."""
    path = ANOTHER if other_computers > 0 or state.path == ANOTHER else FIRST
    note = None
    if state.path is not None and state.path != path:
        note = "Other computers were found in the shared folder, so this is Adding another computer."
    state.path = path
    return path, note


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
    if not ffmpeg_ready(data_dir):
        failed.append(3)
    root = Path(drive_location) / FOLDER_NAME if drive_location else None
    if root is None or not all((root / s).is_dir() and os.access(root / s, os.W_OK) for s in SUBFOLDERS):
        failed.append(4)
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
    waiting: Optional[int] = None  #: files waiting when the dry run took its sample (0: it sampled handled files)

    @property
    def ok(self) -> bool:
        return not any(c.state == FAIL for c in self.checks)

    def to_json(self) -> dict:
        return {"t": self.t, "ok": self.ok, "checks": [c.to_json() for c in self.checks], "dry_run": self.dry_run,
                "waiting": self.waiting}


def final_check(now: int, *, first_computer: bool, login_check: Callable[[], str],
                budget_status: Callable[[], str], head_check: Callable[[], Optional[bool]],
                drive_checks: Callable[[], Sequence[Check]], free_memory: Callable[[], Optional[int]],
                dry_run: Callable[[], Sequence[Any]], waiting: Callable[[], Optional[int]] = lambda: None,
                selftest: Callable[[], Tuple[bool, str]] = allowlist_selftest) -> FinalResult:
    """Step 11. Uploads nothing and writes no claim. Each item is independent: one failing doesn't stop the rest."""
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
    total: List[Optional[int]] = [None]

    def dry() -> Tuple[str, str]:
        total[0] = waiting()
        got = list(dry_run())
        items.extend({"path": i.path, "what": i.what, "would_upload": bool(i.would_upload)} for i in got)
        if not got:
            return SKIPPED, "No local files to try yet (add folders first, and read the library)."
        return OK, f"{len(got)} file{'s' if len(got) != 1 else ''} tried; nothing was written or uploaded."
    guard("dry_run", "Dry-run match", dry)

    if first_computer:
        checks.append(Check("package", "Adding your next computer", OK,
                            "When you add your next computer there is nothing to prepare: it takes your library list from the shared folder by itself."))
    return FinalResult(int(now), checks, items, total[0])
