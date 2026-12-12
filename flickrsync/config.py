"""Settings, the per-user data folder, this computer's identity, the Flickr
login, and the single-instance lock.

Files in the data folder (each replaced in one step, never appended):

* ``settings.json``: every setting, marked *shared* (the same on every
  computer; each records when and where it last changed, so the newest change
  wins) or *this computer*.
* ``settings.last-good.json``: a copy of the settings as last saved, so a damaged ``settings.json`` is
  replaced even between backups (PLAN.md -> *Backups and recovery*).
* ``identity.json``: the computer ID and a fingerprint of this machine. If the
  data folder is copied to another machine, the fingerprint no longer matches.
* ``login.json``: the Flickr API key and secret and the login token. Never
  copied to Google Drive, never shown again once saved, never logged.
* ``flickrsync.lock``: held open while FlickrSync runs, so it can't run twice.

Standard library only; Python 3.14+.
"""
from __future__ import annotations

import contextlib
import hashlib
import os
import re
import secrets
import socket
import subprocess
import sys
import uuid
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Callable, Dict, List, Mapping, Optional, Tuple

from cedarwoodcommon import files
from flickrsync import people

SETTINGS_FILE = "settings.json"
LAST_GOOD_FILE = "settings.last-good.json"
IDENTITY_FILE = "identity.json"
LOGIN_FILE = "login.json"
LOCK_FILE = "flickrsync.lock"
DATA_ENV = "FLICKRSYNC_DATA"

#: The repository folder (code). Nothing the app writes may go in it.
CODE_DIR = Path(__file__).resolve().parent.parent

SHARED, LOCAL = "shared", "local"


# --------------------------------------------------------------------------- data folder


class ConfigError(Exception):
    pass


def is_within(inner: Path, outer: Path) -> bool:
    """Is ``inner`` the folder ``outer`` or somewhere in it? Compares the folders themselves, not the text, so a path
    typed in other capitals on a disk that ignores them, or reached through a link, still counts."""
    resolved = Path(inner).resolve()
    for candidate in (resolved, *resolved.parents):
        try:
            if os.path.samefile(candidate, outer):
                return True
        except OSError:  # one of the two isn't there
            pass
    return False


def storable_path(path: str) -> bool:
    """Can this path be written down? A Linux file name that isn't valid UTF-8 can't."""
    try:
        path.encode("utf-8")
    except UnicodeEncodeError:
        return False
    return True


def data_dir(platform: Optional[str] = None, env: Optional[Mapping[str, str]] = None) -> Path:
    """The per-user data folder (not created here).

    ``%APPDATA%\\FlickrSync``, ``~/Library/Application Support/FlickrSync`` or
    ``~/.config/flickrsync``. ``FLICKRSYNC_DATA`` overrides it (used by tests).
    It may never be inside the code folder.
    """
    platform = platform or sys.platform
    env = os.environ if env is None else env
    if env.get(DATA_ENV):
        path = Path(env[DATA_ENV]).expanduser()
    elif platform == "win32":
        base = env.get("APPDATA")
        if not base:
            raise ConfigError("APPDATA isn't set")
        path = Path(base) / "FlickrSync"
    elif platform == "darwin":
        path = Path.home() / "Library" / "Application Support" / "FlickrSync"
    else:
        path = Path.home() / ".config" / "flickrsync"
    resolved = path.resolve()
    if resolved == CODE_DIR or CODE_DIR in resolved.parents:
        raise ConfigError(f"the data folder can't be inside the code folder ({CODE_DIR})")
    return path


# --------------------------------------------------------------------------- settings


@dataclass(frozen=True)
class Spec:
    key: str
    scope: str  #: SHARED or LOCAL
    default: Any
    check: Callable[[Any], bool]
    label: str


def _int_in(lo: int, hi: int) -> Callable[[Any], bool]:
    return lambda v: isinstance(v, int) and not isinstance(v, bool) and lo <= v <= hi


def _one_of(*values: Any) -> Callable[[Any], bool]:
    return lambda v: any(v == x and type(v) is type(x) for x in values)


def _bool(v: Any) -> bool:
    return isinstance(v, bool)


_TAG_RE = re.compile(r"^[^\x00-\x1f\"]{1,64}$")


def valid_tags(v: Any) -> bool:
    """The tags of an upload-once folder (decision #112): at most 20, each 1-64 characters, no quotes or
    control characters, and none of FlickrSync's own hidden tags."""
    # every item is checked to be a string before the set is built: a list or dict inside would make ``set`` raise
    return (isinstance(v, list) and len(v) <= 20
            and all(isinstance(t, str) and _TAG_RE.match(t) and t.strip() == t
                    and not t.lower().startswith("flickrsync:") for t in v)
            and len(set(v)) == len(v))


def _sealed_names(v: Any) -> bool:
    """The locked "Names to remove" list (``people.py``): never readable text."""
    return isinstance(v, str) and (v == "" or (v.startswith(people.PREFIX) and len(v) <= people.MAX_SEALED))


def _name(v: Any) -> bool:
    return isinstance(v, str) and 0 < len(v) <= 64 and v.strip() == v and not any(ord(c) < 32 for c in v)


def _optional_path(v: Any) -> bool:
    return v is None or (isinstance(v, str) and 0 < len(v) <= 1024 and "\x00" not in v)


def default_computer_name() -> str:
    name = (socket.gethostname() or "").split(".")[0].strip()[:64]
    return name or "Computer"


#: Every setting. Shared ones must be the same on every computer (PLAN.md ->
#: *Regular sharing between computers*); the others depend on the hardware.
SPECS: Tuple[Spec, ...] = (
    Spec("privacy", SHARED, "private", _one_of("private", "friends", "family", "friends_family", "public"),
         "Privacy for new uploads"),
    Spec("upload_order", SHARED, "oldest", _one_of("oldest", "newest"), "Upload order"),
    Spec("upload_photos", SHARED, True, _bool, "Upload photos"),
    Spec("upload_videos", SHARED, True, _bool, "Upload videos"),
    Spec("max_photo_mb", SHARED, 200, _int_in(1, 200), "Largest photo to upload (MB)"),
    Spec("max_video_mb", SHARED, 1024, _int_in(1, 1024), "Largest video to upload (MB)"),
    Spec("uncertain", SHARED, "review", _one_of("review", "skip"),
         "Uncertain matches: hold in Review, or skip as a possible match"),
    Spec("strip_people", SHARED, True, _bool, "Remove people tags from uploads"),
    Spec("remove_names", SHARED, "", _sealed_names, "Names to remove"),
    Spec("claim_wait_min", SHARED, 10, _int_in(2, 120), "Claim wait (minutes)"),
    Spec("reread_days", SHARED, 7, _int_in(1, 30), "Full library re-read (days)"),
    Spec("backup_hours", SHARED, 4, _one_of(1, 3, 4, 6, 12, 24), "Back up every (hours)"),
    Spec("backup_cap_mb", SHARED, 2048, _int_in(200, 100_000), "Local backups cap (MB)"),
    Spec("backup_to_drive", SHARED, True, _bool, "Weekly backup copy to Google Drive"),
    Spec("name", LOCAL, None, _name, "This computer's name"),
    Spec("drive_location", LOCAL, None, _optional_path, "Google Drive location"),
    Spec("speed_cap_kbs", LOCAL, 0, _int_in(0, 10_000_000), "Upload speed cap (KB/s, 0 = none)"),
    Spec("parallel", LOCAL, "auto", _one_of("auto", 1, 2, 3, 4), "Uploads at the same time"),
    Spec("scan_min", LOCAL, 15, _int_in(5, 240), "Quick rescan every (minutes)"),
    Spec("external_rescan_min", LOCAL, 360, _one_of(15, 360), "Rescan external drives every (minutes)"),
    Spec("start_at_login", LOCAL, False, _bool, "Start at login"),
)
SPEC_BY_KEY: Dict[str, Spec] = {s.key: s for s in SPECS}


@dataclass(frozen=True)
class SharedValue:
    value: Any
    t: int  #: when it was changed (0 = never: the default)
    by: str  #: computer ID that changed it ("" for the default)


def newer(a: Tuple[int, str], b: Tuple[int, str]) -> bool:
    """Is change ``a`` (time, computer ID) newer than ``b``? Later time wins;
    on equal times the larger computer ID wins, so every computer agrees."""
    return a > b


class Settings:
    """``settings.json``: load, read, change, adopt other computers' changes, save.

    Values that are missing or invalid in the file fall back to their default
    and are listed in ``problems``. Unknown keys (from a newer version) are
    kept untouched, so going back a version doesn't lose them.
    """

    def __init__(self, folder: Path, computer_id: str):
        self.path = Path(folder) / SETTINGS_FILE
        self.good_path = Path(folder) / LAST_GOOD_FILE
        self.computer_id = computer_id
        self._shared: Dict[str, SharedValue] = {}
        self._local: Dict[str, Any] = {}
        self._unknown: Dict[str, Dict[str, Any]] = {SHARED: {}, LOCAL: {}}
        self.problems: List[str] = []
        self.load()

    def load(self) -> None:
        obj, status = files.read_json(self.path)
        self.problems = []
        if obj is None and status != files.JSON_MISSING:
            if status == files.JSON_NEWER:
                raise ConfigError("settings.json is from a newer FlickrSync; update this copy first")
            if status == files.JSON_UNREADABLE:  # locked for a moment (antivirus, Google Drive): never guess
                raise ConfigError("settings.json can't be read right now (another program may have it open); "
                                  "try again in a moment")
            # damaged: keep the file for the user and start from defaults, so a later save can't destroy it
            kept = self.path.with_name(self.path.name + ".damaged")
            try:
                os.replace(self.path, kept)
            except OSError as exc:
                raise ConfigError(f"settings.json is damaged and couldn't be set aside: {exc}") from exc
            good, good_status = files.read_json(self.good_path)
            if good is not None:  # the copy kept at the last save: put it back as the settings
                obj = good
                with contextlib.suppress(OSError):
                    files.atomic_write_json(self.path, good)
                self.problems.append(f"settings.json was damaged; it was kept as {kept.name} and the last good "
                                     "copy is in use")
            else:
                self.problems.append(f"settings.json was damaged; it was kept as {kept.name} and defaults are in use")
        obj = obj or {}
        shared = obj.get(SHARED) if isinstance(obj.get(SHARED), dict) else {}
        local = obj.get(LOCAL) if isinstance(obj.get(LOCAL), dict) else {}
        self._shared, self._local = {}, {}
        self._unknown = {SHARED: {}, LOCAL: {}}
        for s in SPECS:
            if s.scope == SHARED:
                rec = shared.get(s.key)
                if rec is None:
                    continue
                t, by = rec.get("t") if isinstance(rec, dict) else None, rec.get("by") if isinstance(rec, dict) else None
                value = rec.get("value") if isinstance(rec, dict) else None
                if isinstance(t, int) and not isinstance(t, bool) and t >= 0 and isinstance(by, str) and s.check(value):
                    self._shared[s.key] = SharedValue(value, t, by)
                else:
                    self.problems.append(f"setting {s.key!r} was invalid; using the default")
            elif s.key in local:
                if s.check(local[s.key]):
                    self._local[s.key] = local[s.key]
                else:
                    self.problems.append(f"setting {s.key!r} was invalid; using the default")
        for scope, given in ((SHARED, shared), (LOCAL, local)):
            for k, v in given.items():
                if k not in SPEC_BY_KEY:
                    self._unknown[scope][k] = v

    def get(self, key: str) -> Any:
        s = SPEC_BY_KEY[key]
        if s.scope == SHARED:
            sv = self._shared.get(key)
            value = sv.value if sv else s.default
        else:
            value = self._local.get(key, s.default)
        if key == "name" and value is None:
            return default_computer_name()
        return list(value) if isinstance(value, list) else value

    def shared_value(self, key: str) -> SharedValue:
        s = SPEC_BY_KEY[key]
        if s.scope != SHARED:
            raise KeyError(key)
        return self._shared.get(key) or SharedValue(s.default, 0, "")

    def shared_changes(self) -> Dict[str, SharedValue]:
        """Shared settings changed from their default, for ``settings/<id>.json``."""
        return dict(self._shared)

    def set(self, key: str, value: Any, now: int) -> bool:
        """Change a setting made on this computer. Returns True if it changed.
        Raises ValueError for an invalid value. Call :meth:`save` afterwards."""
        s = SPEC_BY_KEY.get(key)
        if s is None:
            raise KeyError(key)
        if not s.check(value):
            raise ValueError(f"invalid value for {key}: {value!r}")
        if self.get(key) == value:
            return False
        if s.scope == SHARED:
            self._shared[key] = SharedValue(value, now, self.computer_id)
        else:
            self._local[key] = value
        return True

    def adopt(self, key: str, value: Any, t: int, by: str) -> bool:
        """Take another computer's change if it's newer than ours (most recent
        change wins). Invalid or unknown values are ignored. Returns True if adopted."""
        s = SPEC_BY_KEY.get(key)
        if s is None or s.scope != SHARED or not s.check(value) or not isinstance(t, int) or not isinstance(by, str):
            return False
        cur = self.shared_value(key)
        if not newer((t, by), (cur.t, cur.by)):
            return False
        self._shared[key] = SharedValue(value, t, by)
        return True

    def to_json(self) -> dict:
        shared = {k: {"value": v.value, "t": v.t, "by": v.by} for k, v in sorted(self._shared.items())}
        shared.update(self._unknown[SHARED])
        local = dict(sorted(self._local.items()))
        local.update(self._unknown[LOCAL])
        return {"v": 1, SHARED: shared, LOCAL: local}

    def save(self) -> bool:
        """Write the file if anything changed. Returns True if it wrote. The last-good copy is kept in step; a
        failure to write it never fails the save."""
        obj = self.to_json()
        wrote = files.write_json_if_changed(self.path, obj)
        with contextlib.suppress(OSError):
            files.write_json_if_changed(self.good_path, obj)
        return wrote


# --------------------------------------------------------------------------- identity


_ID_RE = re.compile(r"^[0-9a-f]{6}$")


def valid_id(value: object) -> bool:
    """Is it a computer ID?"""
    return isinstance(value, str) and _ID_RE.match(value) is not None


def new_computer_id(taken: Tuple[str, ...] = ()) -> str:
    """A random 6-hex-character ID not already used by a known computer."""
    for _ in range(1000):
        cid = secrets.token_hex(3)
        if cid not in taken:
            return cid
    raise ConfigError("couldn't find a free computer ID")


def _machine_source(platform: Optional[str] = None) -> str:
    """A value that identifies this machine and survives restarts. Only its
    hash is ever stored."""
    platform = platform or sys.platform
    try:
        if platform == "win32":
            import winreg

            with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\Microsoft\Cryptography", 0,
                                winreg.KEY_READ | winreg.KEY_WOW64_64KEY) as k:
                return "win:" + str(winreg.QueryValueEx(k, "MachineGuid")[0])
        if platform == "darwin":
            out = subprocess.run(["ioreg", "-rd1", "-c", "IOPlatformExpertDevice"], capture_output=True,
                                 text=True, timeout=10).stdout
            m = re.search(r'"IOPlatformUUID"\s*=\s*"([^"]+)"', out)
            if m:
                return "mac:" + m.group(1)
        else:
            for p in ("/etc/machine-id", "/var/lib/dbus/machine-id"):
                try:
                    text = Path(p).read_text("ascii").strip()
                except OSError:
                    continue
                if text:
                    return "linux:" + text
    except (OSError, subprocess.SubprocessError, ImportError):
        pass
    return f"fallback:{uuid.getnode():012x}:{socket.gethostname()}"


def machine_fingerprint(source: Optional[str] = None) -> str:
    """A short one-way hash of this machine's ID (16 hex characters)."""
    raw = source if source is not None else _machine_source()
    return hashlib.sha256(("flickrsync-machine:" + raw).encode("utf-8")).hexdigest()[:16]


@dataclass(frozen=True)
class Identity:
    computer_id: str
    machine: str  #: fingerprint of the machine this data folder was created on
    created_t: int
    moved: bool = False  #: the data folder is now on a different machine (copied or restored)
    was: Optional[str] = None  #: the machine before "It's the same computer": its last heartbeat is ours (#216)


def load_identity(folder: Path, now: int, machine: Optional[str] = None,
                  taken: Tuple[str, ...] = ()) -> Identity:
    """This computer's identity, created on first run.

    If ``identity.json`` was made on another machine, ``moved`` is True: the
    caller pauses uploads and offers to make this a new computer (clone
    protection). The file is never rewritten silently in that case.
    """
    machine = machine or machine_fingerprint()
    path = Path(folder) / IDENTITY_FILE
    obj, status = files.read_json(path)
    if obj is not None:
        cid, mach, created = obj.get("computer_id"), obj.get("machine"), obj.get("created_t")
        if isinstance(cid, str) and _ID_RE.match(cid) and isinstance(mach, str) and isinstance(created, int):
            was = obj.get("was")
            return Identity(cid, mach, created, moved=(mach != machine), was=was if isinstance(was, str) else None)
        raise ConfigError("identity.json is damaged; restore a backup or make this a new computer")
    if status == files.JSON_NEWER:
        raise ConfigError("identity.json is from a newer FlickrSync; update this copy first")
    if status != files.JSON_MISSING:
        raise ConfigError(f"identity.json can't be read ({status})")
    ident = Identity(new_computer_id(taken), machine, now)
    save_identity(folder, ident)
    return ident


def save_identity(folder: Path, ident: Identity) -> None:
    rec = {"v": 1, "computer_id": ident.computer_id, "machine": ident.machine, "created_t": ident.created_t}
    if ident.was:
        rec["was"] = ident.was
    files.atomic_write_json(Path(folder) / IDENTITY_FILE, rec)


def become_new_computer(folder: Path, now: int, machine: Optional[str] = None,
                        taken: Tuple[str, ...] = ()) -> Identity:
    """After a copied data folder: a fresh ID for this machine."""
    ident = Identity(new_computer_id(taken), machine or machine_fingerprint(), now)
    save_identity(folder, ident)
    return ident


# --------------------------------------------------------------------------- Flickr login


@dataclass(frozen=True)
class Login:
    api_key: str = field(repr=False)
    api_secret: str = field(repr=False)
    token: Optional[str] = field(default=None, repr=False)
    token_secret: Optional[str] = field(default=None, repr=False)
    user_nsid: Optional[str] = None
    user_name: Optional[str] = None  #: the account's display name, for the Setup tab

    @property
    def connected(self) -> bool:
        return bool(self.token and self.token_secret)

    def key_fingerprint(self) -> str:
        """A short hash of the API key for heartbeats, so computers using
        different keys are noticed. The key can't be recovered from it."""
        return hashlib.sha256(("flickrsync-key:" + self.api_key).encode("utf-8")).hexdigest()[:8]


def load_login(folder: Path) -> Optional[Login]:
    obj, status = files.read_json(Path(folder) / LOGIN_FILE)
    if obj is None:
        if status in (files.JSON_MISSING,):
            return None
        raise ConfigError(f"login.json can't be read ({status}); connect to Flickr again in Setup")
    key, secret = obj.get("api_key"), obj.get("api_secret")
    if not (isinstance(key, str) and key and isinstance(secret, str) and secret):
        raise ConfigError("login.json is incomplete; enter the API key again in Setup")
    def opt(k: str) -> Optional[str]:
        v = obj.get(k)
        return v if isinstance(v, str) and v else None
    return Login(key, secret, opt("token"), opt("token_secret"), opt("user_nsid"), opt("user_name"))


def save_login(folder: Path, login: Login) -> None:
    """Replace ``login.json``. On macOS and Linux only the user may read it;
    on Windows the per-user profile folder already restricts it."""
    rec = {"v": 1, "api_key": login.api_key, "api_secret": login.api_secret}
    for k in ("token", "token_secret", "user_nsid", "user_name"):
        if getattr(login, k):
            rec[k] = getattr(login, k)
    path = Path(folder) / LOGIN_FILE
    with files.atomic_writer(path) as f:
        if os.name == "posix":
            os.fchmod(f.fileno(), 0o600)
        f.write(files.dumps_json(rec) + b"\n")


# --------------------------------------------------------------------------- single instance


class InstanceLock:
    """An exclusive lock on ``flickrsync.lock``, held while FlickrSync runs.

    The operating system releases it if the process dies, so a crash never
    leaves a stale lock behind.
    """

    def __init__(self, folder: Path):
        self.path = Path(folder) / LOCK_FILE
        self._f = None

    @property
    def held(self) -> bool:
        return self._f is not None

    def acquire(self) -> bool:
        if self._f is not None:
            return True
        self.path.parent.mkdir(parents=True, exist_ok=True)
        f = open(self.path, "a+b")
        try:
            if os.name == "nt":
                import msvcrt

                f.seek(0)
                msvcrt.locking(f.fileno(), msvcrt.LK_NBLCK, 1)
            else:
                import fcntl

                fcntl.flock(f.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError:
            f.close()
            return False
        self._f = f
        return True

    def release(self) -> None:
        if self._f is None:
            return
        try:
            if os.name == "nt":
                import msvcrt

                self._f.seek(0)
                try:
                    msvcrt.locking(self._f.fileno(), msvcrt.LK_UNLCK, 1)
                except OSError:
                    pass
        finally:
            self._f.close()
            self._f = None

    def __enter__(self) -> "InstanceLock":
        if not self.acquire():
            raise ConfigError("FlickrSync is already running on this computer")
        return self

    def __exit__(self, *exc: object) -> None:
        self.release()
