"""A rebuilt computer carries on as the one it was, from that computer's weekly copy in Google Drive
(PLAN.md -> *Backups and recovery* -> *Recovering on a new or rebuilt computer*, decisions #166, #173).

Offered only before **Start upload now**, and only for a computer silent for 24 hours. :func:`request` downloads and
checks the copy while the app still runs, so a bad one is reported on the page; :func:`apply` does the swap at the next
start, before the databases are opened, and checks both rules again. This computer keeps its Google Drive location, key,
login, library list and start-at-login choice; its folders, name and identity come from the copy. What the install did
under its own temporary ID is taken away again, except its upload history and Review choices.

Nothing here talks to Flickr. Standard library only.
"""
from __future__ import annotations

import contextlib
import json
import os
import secrets
import shutil
import sqlite3
import threading
from pathlib import Path
from typing import Any, Dict, List, Mapping, Optional

from cedarwoodcommon import files
from flickrcommon import exchange
from flickrsync import backup as B
from flickrsync import config, drivebackup, drives, log as _log, otherapps, recovery, setupcheck
from flickrsync import shared as shared_mod
from flickrsync.db import MODE, STATE_FILE, STATUS

log = _log.get("takeover")

REQUEST_FILE = "restore-request.json"  #: shared with the Backups tab's Restore, so only one can be waiting
STAGED_FILE = "takeover.zip"  #: the downloaded copy, in the data folder until the next start
MAX_ROWS = 20
KEPT_SETTINGS = ("drive_location", "start_at_login")  #: this computer's own, whatever the copy says
_lock = threading.Lock()  # two presses of the button must not download into one file


class TakeoverError(Exception):
    """Can't be done; the text is shown to the user."""


def candidates(drive: Path, shared: Path, me: str, now: int) -> List[Dict[str, Any]]:
    """The other computers with a copy in Google Drive, newest copy first. Names and sizes only: nothing is
    downloaded to list them."""
    out: List[Dict[str, Any]] = []
    for cid, copy_t, _count in drivebackup.computers(drive):
        if cid == me or not config.valid_id(cid):
            continue
        beat, _ = files.read_json(exchange.heartbeat_file(shared, cid))
        name = beat.get("name") if beat else None
        silent = drivebackup.silent_for(shared, cid, now)
        out.append({"id": cid, "name": name[:64] if isinstance(name, str) and name else "Computer " + cid,
                    "backup_t": copy_t, "seen_t": None if silent is None else now - silent,
                    "free": drivebackup.takeover_allowed(shared, cid, now)})
    return out[:MAX_ROWS]


def has_uploaded(con: sqlite3.Connection, shared: Path, me: str) -> bool:
    """Has this install ever uploaded anything? Start upload now alone doesn't say: switching accounts asks for it
    again, and a computer with a history must never be tidied away as a new install."""
    if con.execute(f"SELECT 1 FROM files WHERE status = {STATUS.UPLOADED} LIMIT 1").fetchone():
        return True
    for path in recovery.own_ledger_paths(shared, me, 0):  # a removed folder takes its rows with it
        for rec, _end in files.iter_jsonl(path):
            if rec.get("e") == "done":
                return True
    return False


def _refusal(setup: setupcheck.SetupState, con: sqlite3.Connection, shared: Path, me: str) -> Optional[str]:
    """Why this install may not carry on as another computer, or ``None``."""
    if setup.restored_as:
        return "this computer has already been restored"
    if setup.started or has_uploaded(con, shared, me):
        return "uploading has started on this computer, so it can't carry on as another one"
    return None


def _sentence(text: str) -> str:
    return text[0].upper() + text[1:] + "."


def offer(services: Any, now: int) -> Optional[Dict[str, Any]]:
    """What step 7 shows, or ``None`` for no box."""
    if services.shared is None or _refusal(services.setup, services.db.con, services.shared, services.me):
        return None
    found = candidates(services.drive_folder, services.shared, services.me, now)
    if not found:
        return None
    folders = services.db.con.execute(f"SELECT count(*) FROM folders WHERE mode != {MODE.REQUESTED}").fetchone()[0]
    return {"computers": found, "folders": folders}


def _check_copy(zip_path: Path, copy_t: int, scratch: Path, extract: Path, computer: str) -> bool:
    """Unpack ``zip_path`` into ``extract`` if it is a usable copy of ``computer``."""
    info = B.BackupInfo(zip_path.name, zip_path, copy_t, 0, "", False, "drive")
    got = recovery._usable(info, scratch, extract, {STATE_FILE})
    if got is None or not {config.SETTINGS_FILE, config.IDENTITY_FILE} <= set(got.members):
        return False
    ident, _ = files.read_json(extract / config.IDENTITY_FILE)
    return bool(ident) and recovery._identity_ok(ident) and ident["computer_id"] == computer


def request(services: Any, computer: Any, now: int) -> None:
    """**Restore and restart**: get the copy, check it, and close FlickrSync so the next start can use it."""
    data = Path(services.data)
    with _lock:
        if services.shared is None:
            raise TakeoverError("The Google Drive folder can't be reached right now.")

        def check_again() -> None:
            why = _refusal(services.setup, services.db.con, services.shared, services.me)
            if why:
                raise TakeoverError(_sentence(why))
            if (data / REQUEST_FILE).exists():
                raise TakeoverError("A restore is already on its way.")

        check_again()
        found = next((c for c in candidates(services.drive_folder, services.shared, services.me, now)
                      if c["id"] == computer), None)
        if found is None:
            raise TakeoverError("That backup isn't in the list any more.")
        if not found["free"]:
            raise TakeoverError(f"{found['name']} is in use. A computer can be taken over only after 24 hours of silence.")
        staged, used = data / STAGED_FILE, None
        scratch = data / f"~takeover-{secrets.token_hex(4)}"
        try:
            scratch.mkdir(parents=True, exist_ok=True)
            for copy in drivebackup.copies(services.drive_folder, computer):  # newest first
                shutil.copyfile(copy.path, staged)  # this downloads an online-only file
                if _check_copy(staged, copy.t, scratch, scratch / f"x-{copy.name}", computer):
                    used = copy
                    break
        except OSError as exc:
            _unlink(staged)
            raise TakeoverError(f"The backup couldn't be copied from Google Drive: {exc}") from exc
        finally:
            shutil.rmtree(scratch, ignore_errors=True)
        if used is None:
            _unlink(staged)
            raise TakeoverError(f"No backup of {found['name']} passes its checks, or they are from a newer FlickrSync.")
        try:
            check_again()  # the download may have taken a while
        except TakeoverError:
            _unlink(staged)
            raise
        services.setup.restore_failed = None
        services.setup.save(data)
        # stamped now, not when the button was pressed: the next start ignores an old request
        files.atomic_write_json(data / REQUEST_FILE, {"v": 1, "t": int(services.clock()), "takeover": computer,
                                                      "name": found["name"], "backup": used.name, "backup_t": used.t})
    services.restore_requested = used.name
    services.restart_ready.set()


def _unlink(path: Path) -> None:
    with contextlib.suppress(OSError):
        os.unlink(path)


def apply(data: Path, req: Mapping[str, Any], now: int) -> str:
    """At the start of a run, before the databases are opened. Returns the name of the computer this one now is.
    Raises :class:`TakeoverError` (or ``recovery.RecoveryError``) with nothing changed."""
    data = Path(data)
    computer, name, copy_name, copy_t = (req.get(k) for k in ("takeover", "name", "backup", "backup_t"))
    if not (config.valid_id(computer) and isinstance(name, str) and isinstance(copy_name, str)
            and isinstance(copy_t, int)):
        raise TakeoverError("the request can't be read")
    state = setupcheck.SetupState.load(data)
    mine_ident, _ = files.read_json(data / config.IDENTITY_FILE)
    settings, _ = files.read_json(data / config.SETTINGS_FILE)
    local = settings.get(config.LOCAL) if settings else None
    if not (mine_ident and recovery._identity_ok(mine_ident) and isinstance(local, dict)
            and local.get("drive_location")):
        raise TakeoverError("this computer's settings can't be read")
    mine = mine_ident["computer_id"]
    drive = Path(local["drive_location"]) / setupcheck.FOLDER_NAME
    shared = shared_mod.shared_folder(drive)
    if not shared.is_dir():
        raise TakeoverError("the Google Drive folder can't be reached")
    if computer == mine or not drivebackup.takeover_allowed(shared, computer, now):
        raise TakeoverError(f"{name} has been seen in the last 24 hours")
    con = sqlite3.connect(str(data / STATE_FILE), timeout=30)
    try:
        why = _refusal(state, con, shared, mine)
    finally:
        con.close()
    if why:
        raise TakeoverError(why)

    scratch = data / f"~takeover-{secrets.token_hex(4)}"
    extract = scratch / "x"
    try:
        scratch.mkdir(parents=True, exist_ok=True)
        if not _check_copy(data / STAGED_FILE, copy_t, scratch, extract, computer):
            raise TakeoverError("the downloaded backup didn't pass its checks")
        _merge_settings(extract / config.SETTINGS_FILE, local, name)
        _reread_other_apps(extract / STATE_FILE)
        ident = json.loads((extract / config.IDENTITY_FILE).read_text("utf-8"))
        ident["machine"] = config.machine_fingerprint()  # or clone protection would pause uploads
        files.atomic_write_json(extract / config.IDENTITY_FILE, ident)

        # First: the restored database holds uploads, which must not count as a press of Start upload now.
        state.ask_to_start_again()
        state.save(data)
        rec = recovery.Recovery(data)
        before = rec.report
        rec.report = recovery.Report(
            t=int(now), action="restored", restored_from=copy_name, restored_t=copy_t, from_drive=True, manual=True,
            replay_since=copy_t, pending=["replay", "rescan"], takeover=name)
        rec._save()  # before the swap, so a crash in between can't forget the replay
        names = [STATE_FILE, config.SETTINGS_FILE, config.IDENTITY_FILE]
        try:
            aside = recovery._set_aside(data, names, now)
            try:
                recovery._place(data, extract, names)
            except BaseException:
                recovery._put_back(data, aside, names)
                raise
        except BaseException:
            rec.report = before
            rec._save()
            raise
        rec.report.restored, rec.report.set_aside = names, aside
        rec._save()
    finally:
        shutil.rmtree(scratch, ignore_errors=True)

    with contextlib.suppress(OSError):  # the last good settings are now these
        restored, _ = files.read_json(data / config.SETTINGS_FILE)
        if restored:
            files.atomic_write_json(data / config.LAST_GOOD_FILE, restored)
    state.restore_failed = None
    state.restored_as = {"t": int(now), "name": name}
    state.save(data)
    # a copied data folder's ID may belong to a computer that is still running: leave its shared files alone
    _tidy(data, drive, shared, mine, computer, now, own=mine_ident["machine"] == config.machine_fingerprint())
    return name


def note_failure(data: Path, why: str, now: int) -> None:
    """A take-over that didn't work at the start is told in step 7, where it was asked for."""
    state = setupcheck.SetupState.load(data)
    state.restore_failed = {"t": int(now), "why": why[:300]}
    state.save(data)


def _merge_settings(path: Path, local: Mapping[str, Any], name: str) -> None:
    settings = json.loads(path.read_text("utf-8"))
    theirs = settings.get(config.LOCAL)
    theirs = dict(theirs) if isinstance(theirs, dict) else {}
    for key in KEPT_SETTINGS:
        theirs.pop(key, None)
        if key in local:
            theirs[key] = local[key]
    if not theirs.get("name") and config.SPEC_BY_KEY["name"].check(name):
        theirs["name"] = name  # it went by its machine's name, which this one may not share
    settings[config.LOCAL] = theirs
    files.atomic_write_json(path, settings)


def _reread_other_apps(state_db: Path) -> None:
    """How far the other apps' files were read is in ``state.db``; what they said is in this computer's
    ``catalog.db``. Start again, or their earlier deletions could be missed."""
    con = sqlite3.connect(str(state_db), timeout=30)
    try:
        con.execute("DELETE FROM state WHERE key = ?", (otherapps.POSITIONS_KEY,))
        con.commit()
    finally:
        con.close()


def _tidy(data: Path, drive: Path, shared: Path, mine: str, computer: str, now: int, own: bool = True) -> None:
    """Best effort. Only files of the two IDs that are now this computer's own (safety rule 9). With ``own`` false,
    ``mine`` came from another machine, so nothing of it in Google Drive is removed."""
    try:
        _unforget(shared, mine, computer, now)
    except OSError as exc:
        log.warning("%s couldn't be taken off the forgotten list: %s", computer, exc)
    _unlink(exchange.heartbeat_file(shared, computer))  # it names the old machine; ours is written at once
    if own:
        _unlink(exchange.heartbeat_file(shared, mine))
        _unlink(shared / drives.DRIVES_DIR / f"{mine}.jsonl")
        _unlink(exchange.snapshot_file(shared, mine))
        shutil.rmtree(shared / shared_mod.CLAIMS_DIR / mine, ignore_errors=True)
        with contextlib.suppress(OSError):
            for vol in os.scandir(drive / drives.INDEX_DIR):
                _unlink(Path(vol.path) / f"{mine}.fsdb.gz")
        for copy in drivebackup.copies(drive, mine):
            _unlink(copy.path)
        with contextlib.suppress(OSError):
            os.rmdir(drive / drivebackup.DRIVE_BACKUPS / mine)
    folder = data / B.BACKUP_DIR
    with contextlib.suppress(OSError):
        for p in list(folder.iterdir()):
            m = B.NAME_RE.match(p.name)
            if m and m.group(1) == mine:
                _unlink(p)
    _unlink(folder / B.MANIFEST)  # it is rebuilt from the files, and held the other ID's Drive-copy times


def _unforget(shared: Path, mine: str, computer: str, now: int) -> None:
    """If the newest choice about ``computer`` was to forget it, write the Undo: it is in use again."""
    newest = None  # (time, writer, forgotten)
    for _key, d in exchange.DecisionReader(shared).read(exchange.decision_paths(shared), 10 ** 9):
        target = d.forget if d.e == "forget_computer" else d.restore if d.e == "restore_computer" else None
        if target == computer and (newest is None or (d.t, d.computer) >= newest[:2]):
            newest = (d.t, d.computer, d.e == "forget_computer")
    if newest is not None and newest[2]:
        exchange.DecisionWriter(shared, mine).append(
            [exchange.Decision(max(int(now), newest[0] + 1), "restore_computer", mine, restore=computer)])
