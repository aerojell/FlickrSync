"""The Google Drive side of Setup (PLAN.md -> *Setup tab*): where Google Drive is mounted, the ``FlickrSync``
folder with its four subfolders, and the seven-check Drive test.

Nothing here runs by itself, and every outside effect is passed in, so the tests need none of them. The only things
written are the ``FlickrSync`` folder with its subfolders, when the user asks for it, and one small test file per
subfolder during the Drive test, removed again at once.

:class:`Check` and the check states live here because the final check in :mod:`setupcheck` uses them too.
:mod:`setupcheck` re-exports the public names. Standard library only; Python 3.14+.
"""
from __future__ import annotations

import ntpath
import os
import secrets
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Callable, Collection, List, Optional, Sequence

from cedarwoodcommon import volumes
from flickrsync import config, shared

FOLDER_NAME = "FlickrSync"
SHARED_DIR, BACKUPS_DIR, EXPORT_DIR, INDEX_DIR = "shared", "backups", "export", "drive-index"
SUBFOLDERS = (SHARED_DIR, BACKUPS_DIR, EXPORT_DIR, INDEX_DIR)

# A check's state.
OK, WARN, FAIL, SKIPPED, WAITING = "ok", "warn", "fail", "skipped", "waiting"
ECHO_TITLE = "Seen by another computer"
ECHO_WAIT_S = 600  #: how long "Seen by another computer" waits before it judges

FIRST, ANOTHER = "first", "another"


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


def _address_label(label: str) -> bool:
    """True for ``<address> - Google Drive`` as Drive for desktop labels a volume: the whole label is cut at 32
    characters with "..." at the end, so a long address leaves only ``- Goo...`` (checked on a real computer, 11 Dec).
    ``label`` is lower case. What follows the last " - " must be the start of "google drive" (one letter is enough)."""
    head, sep, tail = label.rpartition(" - ")
    if not sep or not head:
        return False
    tail = tail[:-3] if tail.endswith("...") else tail
    return bool(tail) and "google drive".startswith(tail)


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
            if label.startswith("google drive") or (_address_label(label) and isdir(mine)):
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


def account_check(peers: Sequence[Any], me: str, mine: Optional[str], now: int,
                  forgotten: Collection[str] = frozenset()) -> Check:
    """Check 7, from the heartbeats given. The Setup tab asks again each time it is shown, so a stored test never goes
    on saying what is no longer true (decision #153)."""
    theirs = shared.accounts_in_use(peers, me, int(now), forgotten)
    if mine is None:
        state, detail = SKIPPED, "Connect Flickr (step 5) and test again."
    elif any(t != mine for t in theirs):
        state, detail = FAIL, "Another computer uses a different Flickr account. Uploads are blocked until that is fixed."
    else:
        state, detail = OK, "Matches the other computers." if theirs else "No other computer to compare with."
    return Check("account", "Same Flickr account", state, detail)


def run_drive_test(location: Optional[Path], now: int, *, path: str, peers: Sequence[Any] = (), me: str = "",
                   my_nsid: Optional[str] = None, echo: Optional[Check] = None, platform: Optional[str] = None,
                   running: Callable[[str], Optional[bool]] = process_running,
                   roots: Optional[Sequence[Path]] = None, cloud: Callable[[Path], str] = cloud_state,
                   token: Callable[[], str] = lambda: secrets.token_hex(8),
                   offline_ack: bool = False, forgotten: Collection[str] = frozenset()) -> DriveTestResult:
    """The seven checks of Setup step 3. ``peers`` are the heartbeats read from ``shared/computers``,
    ``echo`` is :func:`echo_check`'s answer (only used on the *another* path); ``offline_ack`` is the user's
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
    others = [p for p in peers if p.id != me and p.id not in forgotten]
    if others:
        add("others", "Other computers found", OK,
            ", ".join(f"{p.hb.name} ({_age(now - p.hb.last_seen_t)})" for p in others))
    else:
        add("others", "Other computers found", OK if path == FIRST else WARN,
            "None yet: this is the first computer." if path == FIRST else "None found yet. Is Google Drive signed in to the same account and synced?")

    # 6. seen by another computer
    if path == ANOTHER:
        checks.append(echo or echo_check(None, now, now, peers, me, forgotten))
    else:
        add("echo", "Seen by another computer", SKIPPED, "Not needed on the first computer.")

    checks.append(account_check(peers, me, my_nsid, now, forgotten))  # 7. same Flickr account
    return DriveTestResult(int(now), checks, path)


def echo_check(token: Optional[str], started: int, now: int, peers: Sequence[Any] = (), me: str = "",
               forgotten=frozenset(), confirmed: bool = False) -> Check:
    """Check 6 (decision #166): has another computer seen this one's test token? Waits :data:`ECHO_WAIT_S`; after
    that it fails only if another computer is running and still hasn't seen it, else it is only a warning."""
    def made(state: str, detail: str) -> Check:
        return Check("echo", ECHO_TITLE, state, detail)

    others = [p for p in peers if p.id != me and p.id not in forgotten]
    seen = [p.hb.name for p in others if token and token in p.seen_tokens]
    if confirmed or seen:
        return made(OK, (f"{', '.join(seen)} saw this computer. " if seen else "") + "Sync works both ways.")
    if now - started < ECHO_WAIT_S:
        return made(WAITING, "Waiting for another computer that is running FlickrSync to see this one "
                             "(usually a few minutes, at most 10 minutes).")
    online = [p.hb.name for p in others if p.hb.online(now)]
    if online:
        return made(FAIL, f"{', '.join(online)}: running, but has not seen this computer. Check that Google Drive is "
                          "syncing on both, then press Test access again.")
    return made(WARN, "No other computer is running, so this couldn't be checked. Press Test access again when one is.")


def _age(seconds: int) -> str:
    s = max(0, int(seconds))
    if s < 90:
        return "just now"
    if s < 5400:
        return f"{s // 60} min ago"
    if s < 172800:
        return f"{s // 3600} h ago"
    return f"{s // 86400} days ago"
