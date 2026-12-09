"""Start-up recovery and manual restore (PLAN.md -> *Backups and recovery*, decision #80).

Two phases, because the databases can't be repaired while they are open:

1. **Files** (:func:`startup`, before :class:`~flickrsync.db.Database` is opened). Each file this computer keeps is
   checked: ``state.db`` and ``catalog.db`` with ``PRAGMA quick_check``, the JSON files by parsing. A damaged or
   missing file is **moved** to ``damaged/<time>/`` (never deleted; kept 30 days, the newest set always) and
   replaced: ``settings.json`` from its last-good copy, everything else from the newest local backup that passes
   verification. The catalog comes from the newest shared snapshot, or else from a backup that holds one, or else
   it is read from Flickr again.
2. **Catching up** (:meth:`Recovery.catch_up` and :meth:`Recovery.finish`, once the database is open). The
   catalog snapshot is imported, every folder is marked for a full rescan, and this computer's own ledger in the
   shared folder is replayed from the backup's time, so uploads made after the backup are not done again. A
   ``start`` line with no ``done`` leaves the file *Uploading*, and :meth:`Uploader.recover_interrupted` checks
   Flickr for it. The ledger is replayed a second time after the rescan, for files the backup had never seen.

Nothing here talks to Flickr, and nothing outside the data folder is written (the ledger is only read). What is
left to do survives a restart in ``recovery.json``, and uploads wait while it is not empty. Standard library only.
"""
from __future__ import annotations

import contextlib
import json
import os
import re
import secrets
import shutil
import sqlite3
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable, Collection, Dict, List, Optional, Set, Tuple

from cedarwoodcommon import files
from flickrcommon import exchange
from flickrsync import backup as B
from flickrsync import config
from flickrsync import drivebackup
from flickrsync import log as _log
from flickrsync.db import (APPLICATION_ID, CATALOG_FILE, CATALOG_VERSION, HOW, MODE, STATE_FILE, STATE_VERSION, STATUS,
                           REASON, Database)

log = _log.get("recovery")

DAMAGED_DIR = "damaged"
RECOVERY_FILE = "recovery.json"
KEEP_DAMAGED_S = 30 * 86400
REPLAY_SLACK_S = 60  #: ledger lines this much older than the backup are replayed too (harmless: it is idempotent)
REPLAY_CHUNK = 500  #: lines applied in one transaction
STAMP_RE = re.compile(r"^(\d{8}-\d{6})(?:-\d+)?$")

OK, MISSING, DAMAGED, NEWER, UNREADABLE = "ok", "missing", "damaged", "newer", "unreadable"

STEPS = ("catalog", "replay", "rescan")  #: what the engine's start-up still has to do after a restore

#: The members checked, in the order they are restored. ``login.json`` is restored only when it is damaged:
#: a missing one means the user is not connected, and a restore must not bring back a token they removed.
_DBS = {STATE_FILE: STATE_VERSION, CATALOG_FILE: CATALOG_VERSION}
_JSON = (config.SETTINGS_FILE, config.IDENTITY_FILE, config.LOGIN_FILE)
_RESTORE_WHEN_MISSING = {STATE_FILE, CATALOG_FILE, config.SETTINGS_FILE, config.IDENTITY_FILE}
_SIDECARS = ("-wal", "-shm", "-journal")
_REPLAYABLE = (STATUS.PENDING, STATUS.QUEUED, STATUS.CLAIMED, STATUS.UPLOADING, STATUS.PROBLEM, STATUS.REVIEW)
_NOT_YET_UPLOADING = (STATUS.PENDING, STATUS.QUEUED, STATUS.CLAIMED)


class RecoveryError(Exception):
    """A restore couldn't be done; nothing was changed."""


# ----------------------------------------------------------------------------------------------- what is wrong

@dataclass
class Health:
    members: Dict[str, Tuple[str, str]] = field(default_factory=dict)  #: name -> (status, detail)
    fresh: bool = False  #: nothing of ours exists yet: a first run

    def status(self, name: str) -> str:
        return self.members.get(name, (MISSING, ""))[0]

    def blocked(self) -> List[str]:
        """Files that are not damaged but can't be used: from a newer version, or held open right now."""
        return [n for n, (s, _) in self.members.items() if s in (NEWER, UNREADABLE)]


def _check_db(path: Path, known_version: int) -> Tuple[str, str]:
    if not path.exists():
        return MISSING, ""
    try:
        con = sqlite3.connect(str(path), timeout=5)
        try:
            tables = con.execute("SELECT count(*) FROM sqlite_master").fetchone()[0]
            if tables == 0:
                return DAMAGED, "the file is empty"
            if con.execute("PRAGMA application_id").fetchone()[0] != APPLICATION_ID:
                return DAMAGED, "not a FlickrSync database"
            if con.execute("PRAGMA user_version").fetchone()[0] > known_version:
                return NEWER, "from a newer FlickrSync"
            result = con.execute("PRAGMA quick_check").fetchone()[0]
            return (OK, "") if result == "ok" else (DAMAGED, str(result)[:120])
        finally:
            con.close()
    except sqlite3.OperationalError as exc:
        # "disk I/O error", "unable to open", "readonly" and "locked" say nothing about the file's contents.
        return UNREADABLE, str(exc)[:120] or "in use by another program"
    except sqlite3.DatabaseError as exc:
        return DAMAGED, str(exc)[:120]


def _identity_ok(obj: dict) -> bool:
    cid, mach, created = obj.get("computer_id"), obj.get("machine"), obj.get("created_t")
    return (isinstance(cid, str) and re.match(r"^[0-9a-f]{6}$", cid) is not None and isinstance(mach, str)
            and isinstance(created, int))


def _check_json(path: Path, name: str) -> Tuple[str, str]:
    obj, status = files.read_json(path)
    if status == files.JSON_MISSING:
        return MISSING, ""
    if status == files.JSON_NEWER:
        return NEWER, "from a newer FlickrSync"
    if status == files.JSON_UNREADABLE:
        return UNREADABLE, "in use by another program"
    if obj is None:
        return DAMAGED, "can't be parsed"
    if name == config.IDENTITY_FILE and not _identity_ok(obj):
        return DAMAGED, "incomplete"
    return OK, ""


def check(data: Path) -> Health:
    """Look at every file without changing anything."""
    data = Path(data)
    h = Health()
    for name, version in _DBS.items():
        h.members[name] = _check_db(data / name, version)
    for name in _JSON:
        h.members[name] = _check_json(data / name, name)
    h.fresh = not any((data / n).exists() for n in (*_DBS, *_JSON))
    return h


def _wanted(h: Health) -> Dict[str, str]:
    """The files to replace, with the reason. Newer and in-use files are never touched."""
    out = {}
    if h.fresh:
        return out
    for name, (status, detail) in h.members.items():
        if status == DAMAGED or (status == MISSING and name in _RESTORE_WHEN_MISSING):
            out[name] = status if not detail else f"{status}: {detail}"
    return out


# ----------------------------------------------------------------------------------------------- the report

@dataclass
class Report:
    t: int = 0
    action: str = "none"  #: "none", "restored" (state.db from a backup), "files" (others) or "fresh" (no backup)
    restored_from: str = ""  #: the backup's file name
    restored_t: int = 0  #: when that backup was made
    restored: List[str] = field(default_factory=list)  #: files put back from the backup
    from_drive: bool = False  #: the backup was the Google Drive copy (no local backup could be used)
    reconnect: bool = False  #: the Flickr login isn't there: Setup asks the user to connect again
    from_last_good: bool = False  #: settings.json came from its last-good copy
    set_aside: str = ""  #: ``damaged/<time>``, relative to the data folder
    reasons: Dict[str, str] = field(default_factory=dict)
    catalog: str = "ok"  #: "ok", "snapshot", "backup" or "rebuild" (read from Flickr again)
    replay_since: Optional[int] = None  #: replay this computer's ledger from here; None: nothing to replay
    pending: List[str] = field(default_factory=list)  #: STEPS still to do
    replayed: int = 0  #: uploads and matches put back from the ledger
    interrupted: int = 0  #: uploads that began and didn't finish; the uploader checks Flickr for them
    notes: List[str] = field(default_factory=list)
    rescan_requested: bool = False
    dismissed: bool = False
    manual: bool = False
    takeover: str = ""  #: the computer this one now carries on as (:mod:`flickrsync.takeover`)

    def to_json(self) -> dict:
        d = dict(self.__dict__)
        d["v"] = 1
        return d

    @classmethod
    def from_json(cls, d: dict) -> "Report":
        r = cls()
        for k in r.__dict__:
            if k in d:
                setattr(r, k, d[k])
        return r


def _clock_text(t: int) -> str:
    return datetime.fromtimestamp(t).strftime("%I:%M %p").lstrip("0")


def banner_text(r: Report) -> Optional[str]:
    """The line the dashboard shows, e.g. "Recovered from the backup taken 2:00 PM; 23 uploads replayed from the
    ledger"."""
    if r.action == "none":
        return None
    if r.action == "restored":
        what = "Restored" if r.manual else "Recovered"
        day = datetime.fromtimestamp(r.restored_t).strftime("%d %b")
        source = "the Google Drive copy" if r.from_drive else "the backup"
        parts = [f"{what} from {source} taken {_clock_text(r.restored_t)} on {day}"]
        if r.takeover:
            parts.append(f"this computer now carries on as {r.takeover}")
        if r.reconnect:
            parts.append("connect Flickr again in Setup")
    elif r.action == "files":
        parts = ["Damaged files were set aside and replaced"]
    else:
        parts = ["A damaged file was set aside and no usable backup was found, so this computer starts from "
                 "what the shared folder and Flickr know"]
    if r.from_last_good:
        parts.append("settings put back from the last good copy")
    if r.replay_since is not None and (r.replayed or "replay" not in r.pending):
        parts.append(f"{r.replayed} upload{'s' if r.replayed != 1 else ''} replayed from the ledger")
    if r.interrupted:
        parts.append(f"{r.interrupted} interrupted upload{'s' if r.interrupted != 1 else ''} will be checked "
                     "on Flickr")
    if r.catalog == "rebuild":
        parts.append("the library list is being read from Flickr again")
    elif r.catalog == "snapshot":
        parts.append("the library list came from the shared snapshot")
    if r.takeover:
        parts.append("press Start upload now on Setup when you're ready")
    elif r.pending:
        parts.append("uploads resume when this is finished")
    text = "; ".join(parts) + "."
    if r.set_aside:
        text += f" The {'files that were here' if r.manual else 'damaged files'} are in {r.set_aside}."
    return text


# ----------------------------------------------------------------------------------------------- moving files

def _stamp(now: int) -> str:
    return datetime.fromtimestamp(now, timezone.utc).strftime("%Y%m%d-%H%M%S")


def _with_sidecars(name: str) -> List[str]:
    return [name, *(name + s for s in _SIDECARS)] if name in _DBS else [name]


def _set_aside(data: Path, names: List[str], now: int) -> str:
    """Move these files (and a database's ``-wal`` and ``-shm``) into ``damaged/<time>/``. All or nothing: if one
    can't be moved, those already moved go back and :class:`RecoveryError` is raised."""
    dest = data / DAMAGED_DIR / _stamp(now)
    n = 1
    while dest.exists():
        n += 1
        dest = data / DAMAGED_DIR / f"{_stamp(now)}-{n}"
    moved: List[Tuple[Path, Path]] = []
    try:
        for name in names:
            for member in _with_sidecars(name):
                src = data / member
                if src.exists():
                    dest.mkdir(parents=True, exist_ok=True)
                    files._replace(src, dest / member)
                    moved.append((src, dest / member))
    except OSError as exc:
        for src, dst in reversed(moved):
            with contextlib.suppress(OSError):
                os.replace(dst, src)
        raise RecoveryError(f"files couldn't be set aside ({exc}); is FlickrSync running?") from exc
    return f"{DAMAGED_DIR}/{dest.name}" if moved else ""


def _put_back(data: Path, aside: str, names: List[str]) -> None:
    """Undo :func:`_set_aside` after a failed restore (best effort)."""
    if not aside:
        return
    src_dir = data / aside
    for name in names:
        for member in _with_sidecars(name):
            with contextlib.suppress(OSError):
                if (src_dir / member).exists():
                    os.replace(src_dir / member, data / member)


def prune_damaged(data: Path, now: int) -> List[str]:
    """Remove sets in ``damaged/`` older than 30 days, except the newest. Only folders named like ours."""
    root = Path(data) / DAMAGED_DIR
    sets = []
    try:
        for e in os.scandir(root):
            m = STAMP_RE.match(e.name)
            if m and e.is_dir():
                t = int(datetime.strptime(m.group(1), "%Y%m%d-%H%M%S").replace(tzinfo=timezone.utc).timestamp())
                sets.append((t, e.name, e.path))
    except FileNotFoundError:
        return []
    sets.sort(reverse=True)
    removed = []
    for t, name, path in sets[1:]:
        if now - t > KEEP_DAMAGED_S:
            shutil.rmtree(path, ignore_errors=True)
            removed.append(name)
    return removed


def _place(data: Path, extracted: Path, names: List[str]) -> None:
    """Move restored files from the scratch folder into the data folder. The target is gone (set aside), so a
    database never meets a stale ``-wal``."""
    for name in names:
        for member in _with_sidecars(name):  # a leftover sidecar of a file that was absent would corrupt the new one
            if member != name:
                with contextlib.suppress(OSError):
                    os.unlink(data / member)
        files._replace(extracted / name, data / name)


# ----------------------------------------------------------------------------------------------- choosing a backup

def _own_id(data: Path) -> Optional[str]:
    obj, status = files.read_json(Path(data) / config.IDENTITY_FILE)
    if obj is not None and _identity_ok(obj):
        return obj["computer_id"]
    ids: Dict[str, int] = {}
    with contextlib.suppress(OSError):
        for p in (Path(data) / B.BACKUP_DIR).iterdir():
            m = B.NAME_RE.match(p.name)
            if m:
                ids[m.group(1)] = ids.get(m.group(1), 0) + 1
    return max(ids, key=ids.get) if ids else None


def _backups(data: Path, computer_id: Optional[str]) -> Optional[B.Backups]:
    cid = computer_id or _own_id(data)
    if cid is None:
        return None
    return B.Backups(data, cid, {"backup_hours": 4, "backup_cap_mb": 2048}.__getitem__)


def _usable(info: B.BackupInfo, scratch: Path, extract: Path, need: Set[str]) -> Optional[B.Verified]:
    """Verify one backup and extract it. ``None`` if it can't be used (and why is logged)."""
    try:
        v = B.verify_zip(info.path, scratch, expect_sha256=info.sha256 or None, extract_to=extract)
    except B.BackupError as exc:
        log.warning("backup %s can't be used: %s", info.name, exc)
        shutil.rmtree(extract, ignore_errors=True)
        return None
    for db, version in _DBS.items():
        found = v.inner.get("formats", {}).get(db, {}).get("user_version", 0)
        if isinstance(found, int) and found > version:
            log.warning("backup %s is from a newer FlickrSync (%s format %d)", info.name, db, found)
            shutil.rmtree(extract, ignore_errors=True)
            return None
    if STATE_FILE in need and STATE_FILE not in v.members:
        shutil.rmtree(extract, ignore_errors=True)
        return None
    return v


def _snapshot_available(shared: Optional[Path], nsid: Optional[str], workdir: Path) -> bool:
    if shared is None or not nsid:
        return False
    try:
        path, _ = exchange.newest_snapshot(exchange.snapshot_paths(shared), workdir / "read", nsid)
    except (exchange.SnapshotError, OSError, sqlite3.Error):
        return False
    return path is not None


def _nsid(data: Path) -> Optional[str]:
    obj, _ = files.read_json(Path(data) / config.LOGIN_FILE)
    value = obj.get("user_nsid") if obj else None
    return value if isinstance(value, str) and value else None


# ----------------------------------------------------------------------------------------------- phase 1: files

def startup(data_dir: Path, now: int, *, shared: Optional[Path] = None, computer_id: Optional[str] = None,
            drive_folder: Optional[Path] = None) -> "Recovery":
    """Check the data folder and repair what is damaged. Call before the :class:`Database` is opened. Returns the
    :class:`Recovery` that carries what is left to do (it is empty when nothing was wrong). Raises
    :class:`RecoveryError` only if a damaged file couldn't be moved; nothing is changed then. ``drive_folder`` is
    the ``FlickrSync`` folder in Google Drive: when no local backup can be used, this computer's newest Drive copy
    is (it holds no Flickr login, so the user connects again)."""
    data = Path(data_dir)
    rec = Recovery(data)
    prune_damaged(data, now)
    health = check(data)
    wanted = _wanted(health)
    report = Report(t=int(now))
    report.notes = [f"{n} can't be used: {why}" for n, (s, why) in health.members.items() if s in (NEWER, UNREADABLE)]
    if not wanted:
        if report.notes:
            rec.report = report
            rec._save()
        return rec

    report.reasons = dict(wanted)
    todo = set(wanted)
    backups = _backups(data, computer_id)
    infos = backups.backups() if backups is not None else []

    # 1. settings.json: the copy kept at the last save is newer than any backup
    good = None
    if config.SETTINGS_FILE in todo:
        obj, status = files.read_json(data / config.LAST_GOOD_FILE)
        if obj is not None:
            good = obj

    names = sorted(todo)
    report.set_aside = _set_aside(data, names, now)
    scratch = data / f"~recovery-{secrets.token_hex(4)}"
    try:
        scratch.mkdir(parents=True, exist_ok=True)
        try:
            if good is not None:
                files.atomic_write_json(data / config.SETTINGS_FILE, good)
                report.from_last_good = True
                todo.discard(config.SETTINGS_FILE)
            core = {n for n in todo if n != CATALOG_FILE}
            for info in infos if core else []:
                extract = scratch / f"x-{info.name}"
                v = _usable(info, scratch, extract, core)
                if v is None:
                    continue
                got = [n for n in sorted(core) if n in v.members]
                if not got:
                    shutil.rmtree(extract, ignore_errors=True)
                    continue
                _place(data, extract, got)
                report.restored = got
                report.restored_from, report.restored_t = info.name, info.t
                todo -= set(got)
                break
            left = {n for n in todo if n != CATALOG_FILE}
            cid = backups.computer if backups is not None else computer_id
            if left and drive_folder is not None and cid:  # no usable local backup: the Google Drive copy
                for copy in drivebackup.copies(drive_folder, cid):
                    extract = scratch / f"d-{copy.name}"
                    v = _usable(drivebackup.as_backup(copy), scratch, extract, left)
                    if v is None:
                        continue
                    got = [n for n in sorted(left) if n in v.members]
                    if not got:
                        shutil.rmtree(extract, ignore_errors=True)
                        continue
                    _place(data, extract, got)
                    report.restored = got
                    report.restored_from, report.restored_t = copy.name, copy.t
                    report.from_drive = True
                    todo -= set(got)
                    break
                report.reconnect = report.from_drive and not (data / config.LOGIN_FILE).exists()
            # the catalog: the shared snapshot, else a backup that holds one, else Flickr
            if CATALOG_FILE in wanted:
                report.catalog = "rebuild"
                if _snapshot_available(shared, _nsid(data), scratch):
                    report.catalog = "snapshot"
                else:
                    for info in infos:
                        if not info.has_catalog:
                            continue
                        extract = scratch / f"c-{info.name}"
                        v = _usable(info, scratch, extract, set())
                        if v is not None and CATALOG_FILE in v.members:
                            _place(data, extract, [CATALOG_FILE])
                            report.catalog = "backup"
                            break
        except BaseException:
            _put_back(data, report.set_aside, names)
            raise
    except OSError as exc:
        raise RecoveryError(f"the files couldn't be restored ({exc})") from exc
    finally:
        shutil.rmtree(scratch, ignore_errors=True)

    acted = bool(report.restored or report.from_last_good or report.set_aside or report.catalog != "ok")
    if not acted:  # e.g. no settings file yet, and nothing to put there: that is only the defaults
        if report.notes:
            rec.report = report
            rec._save()
        return rec
    state_new = STATE_FILE in wanted
    if state_new:
        got_state = STATE_FILE in report.restored
        report.action = "restored" if got_state else "fresh"
        # a restored database is older than the ledger; a new one knows nothing at all
        report.replay_since = report.restored_t if got_state else 0
        if report.catalog == "snapshot":
            report.pending.append("catalog")
        report.pending += ["replay", "rescan"]
    else:
        report.action = "files"
        if report.catalog == "snapshot":
            report.pending.append("catalog")
    for n in sorted(todo):
        if n != CATALOG_FILE:
            report.notes.append(f"{n} was {wanted[n].split(':')[0]} and no copy of it was found")
    rec.report = report
    rec._save()
    log.info("recovery: %s", banner_text(report))
    return rec


# ----------------------------------------------------------------------------------------------- phase 2: catching up

@dataclass
class ReplayResult:
    done: int = 0  #: ``done`` lines applied: files marked uploaded
    matched: int = 0  #: ``match`` lines applied: files marked as already on Flickr
    interrupted: int = 0  #: ``start`` lines with no end: files left *Uploading*
    not_found: int = 0  #: lines whose file isn't in the index (yet)
    changed: int = 0  #: lines whose file has a different size now: left to be checked again

    @property
    def applied(self) -> int:
        return self.done + self.matched


_FIND = ("SELECT f.id, f.size, f.status, f.sha1 FROM files f JOIN dirs d ON d.id = f.dir_id "
         "JOIN folders o ON o.id = d.folder_id WHERE o.path = ? AND d.path = ? AND f.name = ?")


def _split(rel: str) -> Tuple[str, str]:
    head, _, name = rel.rpartition("/")
    return head, name


def own_ledger_paths(shared: Path, me: str, since: int) -> List[Path]:
    """This computer's ledger month files from the month of ``since`` on, oldest first."""
    first = files.utc_month(max(0, since))
    out = []
    for p in files.list_files(exchange.ledger_folder(shared, me)):
        if re.match(r"^\d{4}-\d{2}\.jsonl(\.gz)?$", p.name) and files.logical_name(p.name)[:7] >= first:
            out.append(p)
    return out


def replay_ledger(db: Database, shared: Path, me: str, since: int, now: int) -> ReplayResult:
    """Put this computer's own ledger lines from ``since`` back into the file index. Idempotent: a file already
    marked uploaded is left alone, and a file whose size has changed is not touched (it will be checked again).
    Lines are read as a stream, so memory stays flat however long the history is."""
    result = ReplayResult()
    open_starts: Dict[Tuple[str, str], exchange.LedgerLine] = {}
    floor = max(0, since - REPLAY_SLACK_S)
    batch: List[exchange.LedgerLine] = []

    def lookup(con: sqlite3.Connection, line: exchange.LedgerLine):
        head, name = _split(line.path)
        return con.execute(_FIND, (line.root, head, name)).fetchone()

    def apply(lines: List[exchange.LedgerLine]) -> None:
        with db.transaction() as con:
            for line in lines:
                row = lookup(con, line)
                if row is None:
                    result.not_found += 1
                    continue
                fid, size, status, _sha1 = row
                if size != line.size:
                    result.changed += 1
                    continue
                if status not in _REPLAYABLE:
                    continue
                if line.e == "done":
                    con.execute("UPDATE files SET status = ?, status_t = ?, reason = NULL, how = NULL, flickr_id = ?, "
                                "peer = NULL, dup_id = NULL WHERE id = ?", (STATUS.UPLOADED, line.t, line.id, fid))
                    result.done += 1
                else:  # match
                    con.execute("UPDATE files SET status = ?, status_t = ?, reason = ?, how = ?, flickr_id = ?, "
                                "peer = NULL, dup_id = NULL WHERE id = ? AND status != ?",
                                (STATUS.SKIPPED, line.t, REASON.ON_FLICKR, HOW.code(line.how), line.id, fid,
                                 STATUS.UPLOADING))
                    result.matched += 1
                con.execute("DELETE FROM review WHERE file_id = ?", (fid,))

    for path in own_ledger_paths(shared, me, since):
        for rec, _end in files.iter_jsonl(path):
            line = exchange.parse_ledger(rec)
            if line is None or line.computer != me or line.t < floor:
                continue
            key = (line.root, line.path)
            if line.e == "start":
                open_starts[key] = line
                continue
            open_starts.pop(key, None)  # done, fail and match all end an upload that started
            if line.e in ("done", "match"):
                batch.append(line)
                if len(batch) >= REPLAY_CHUNK:
                    apply(batch)
                    batch = []
    if batch:
        apply(batch)

    if open_starts:
        with db.transaction() as con:
            for line in open_starts.values():
                row = lookup(con, line)
                if row is None:
                    result.not_found += 1
                    continue
                fid, size, status, sha1 = row
                if size != line.size:
                    result.changed += 1
                    continue
                if status not in _NOT_YET_UPLOADING or (sha1 is not None and sha1 != line.sha1):
                    continue
                con.execute("UPDATE files SET status = ?, status_t = ?, sha1 = ? WHERE id = ?",
                            (STATUS.UPLOADING, line.t, line.sha1, fid))
                result.interrupted += 1
    return result


def request_full_rescan(db: Database) -> int:
    """Every folder is scanned in full next time (an unfinished scan counts as a first one). Returns the folders."""
    with db.transaction() as con:
        return con.execute("UPDATE folders SET scan_t = NULL WHERE mode != ?", (MODE.REQUESTED,)).rowcount


def rescan_pending(db: Database, online_folders: Optional[Collection[int]] = None) -> bool:
    """Is a folder still waiting for its full scan? A folder that can't be scanned now (``online_folders`` is the
    ids that can; ``None`` means all) doesn't count: it is scanned in full whenever its drive comes back."""
    rows = db.con.execute("SELECT id FROM folders WHERE scan_t IS NULL AND mode != ?", (MODE.REQUESTED,)).fetchall()
    return any(online_folders is None or row[0] in online_folders for row in rows)


class Recovery:
    """What is left to do after a restore, kept in ``recovery.json`` so a restart doesn't forget it."""

    def __init__(self, data_dir: Path):
        self.path = Path(data_dir) / RECOVERY_FILE
        self.report: Optional[Report] = None
        obj, status = files.read_json(self.path)
        if obj is not None:
            self.report = Report.from_json(obj)

    # ---- state

    def _save(self) -> None:
        if self.report is None:
            with contextlib.suppress(FileNotFoundError):
                os.unlink(self.path)
        else:
            files.write_json_if_changed(self.path, self.report.to_json())

    @property
    def pending(self) -> List[str]:
        return list(self.report.pending) if self.report else []

    def pause_reason(self) -> Optional[str]:
        """Uploads wait while this is not ``None`` (the engine's pause hook)."""
        return "Recovering from a backup" if self.pending else None

    def banner(self) -> Optional[str]:
        r = self.report
        if r is None or r.dismissed:
            return None
        return banner_text(r)

    def notes(self) -> List[str]:
        return list(self.report.notes) if self.report else []

    def dismiss(self) -> None:
        """The user closed the banner. The report is dropped once nothing is pending."""
        if self.report is None:
            return
        self.report.dismissed = True
        if not self.report.pending:
            self.report = None
        self._save()

    def _step_done(self, step: str) -> None:
        if self.report is not None and step in self.report.pending:
            self.report.pending.remove(step)

    # ---- phase 2

    def catch_up(self, db: Database, *, shared: Optional[Path], me: str, now: int,
                 snapshots: Any = None, account_nsid: Optional[str] = None) -> Report:
        """Right after the database is open: import the snapshot, replay the ledger and mark every folder for a
        full rescan. ``snapshots`` is a :class:`flickrsync.snapshots.SharedSnapshots`; it is needed only when the
        catalog is to come from one. Safe to call again: a step already done is skipped."""
        r = self.report
        if r is None or not r.pending:
            return r or Report()
        if "catalog" in r.pending:
            self._import_snapshot(db, r, snapshots, account_nsid, now)
            self._step_done("catalog")
        if "replay" in r.pending and shared is not None and r.replay_since is not None:
            try:
                res = replay_ledger(db, shared, me, r.replay_since, now)
                r.replayed += res.applied  # rows already put back are not counted twice
                r.interrupted += res.interrupted
            except OSError as exc:  # the shared folder isn't reachable now; the second pass tries again
                log.info("the ledger couldn't be read yet (%s)", exc)
        if "rescan" in r.pending and not r.rescan_requested:
            request_full_rescan(db)
            r.rescan_requested = True
        self._save()
        return r

    def _import_snapshot(self, db: Database, r: Report, snapshots: Any, nsid: Optional[str], now: int) -> None:
        """Our own snapshot counts here: after losing the catalog it is the best source there is."""
        if snapshots is None or not nsid:
            r.catalog = "rebuild"
            return
        from flickrsync import snapshots as _snap
        try:
            path, meta = snapshots.newest(nsid)
            if path is None:
                r.catalog = "rebuild"
                return
            before = snapshots.catalog.changed_t
            with exchange.open_snapshot(path, snapshots.workdir / "read") as con:
                snapshots.catalog.import_snapshot(con, now, account=nsid)
            snapshots.catalog.set_meta("changed_t", before)  # what a snapshot holds is already shared
            db.set_state(_snap.IMPORTED_KEY, f"{meta.get('written_t')}:{meta.get('written_by')}")
        except (exchange.SnapshotError, OSError, sqlite3.Error) as exc:
            log.warning("the snapshot couldn't be imported (%s); the library list is read from Flickr", exc)
            r.catalog = "rebuild"

    def finish(self, db: Database, *, shared: Optional[Path], me: str, now: int,
               online_folders: Optional[Collection[int]] = None) -> bool:
        """Call now and then (the engine's tick). When every folder has been scanned again, the ledger is replayed
        once more, for files the backup had never seen, and recovery is complete. Returns True when nothing is
        pending. Folders not in ``online_folders`` (an unplugged drive) don't hold recovery up; ``None`` means all."""
        r = self.report
        if r is None or not r.pending:
            return True
        if "catalog" in r.pending or ("rescan" in r.pending and (not r.rescan_requested or rescan_pending(db, online_folders))):
            return False
        if "replay" in r.pending and shared is not None and r.replay_since is not None:
            try:
                res = replay_ledger(db, shared, me, r.replay_since, now)
            except OSError as exc:
                log.info("the ledger couldn't be read yet (%s)", exc)
                return False
            r.replayed += res.applied  # rows already put back are not counted twice
            r.interrupted += res.interrupted
        r.pending = []
        self._save()
        return True


# ----------------------------------------------------------------------------------------------- manual restore

def list_restorable(data_dir: Path, computer_id: Optional[str] = None) -> List[B.BackupInfo]:
    backups = _backups(Path(data_dir), computer_id)
    return backups.backups() if backups is not None else []


def restore_backup(data_dir: Path, which: str, now: int, *, shared: Optional[Path] = None,
                   computer_id: Optional[str] = None, backups: Optional[B.Backups] = None) -> Recovery:
    """Restore a chosen backup (``"latest"`` or a backup's file name). The caller has stopped the engine and closed
    the database and its own :class:`~flickrsync.backup.Backups` (Windows can't move an open file; then nothing is
    changed and :class:`RecoveryError` is raised). The current files are kept in ``damaged/``. Restores
    ``state.db``, ``catalog.db`` if the backup holds one, and ``settings.json``; ``identity.json`` and
    ``login.json`` are kept as they are unless damaged. Then :meth:`Recovery.catch_up` does the rest."""
    data = Path(data_dir)
    own = backups or _backups(data, computer_id)
    if own is None:
        raise RecoveryError("there are no backups on this computer")
    infos = own.backups()
    if which == "latest":
        candidates = infos
    else:
        candidates = [i for i in infos if i.name == os.path.basename(which)]
    if not candidates:
        raise RecoveryError("that backup isn't in the list" if which != "latest" else "there are no backups")

    health = check(data)
    if health.status(STATE_FILE) == OK and health.status(CATALOG_FILE) == OK:  # worth keeping what is there
        own.pin(c.name for c in candidates[:3])  # the safety backup's retention must not delete what we restore
        try:
            res = own.backup(now, "restore", with_catalog=True)
            if res.status == "failed":
                log.warning("no backup of the current files could be made first: %s", res.why)
        except (OSError, sqlite3.Error, B.BackupError) as exc:
            log.warning("no backup of the current files could be made first: %s", exc)
        finally:
            own.pin(())
    own.close()  # its watching connection would hold state.db open

    scratch = data / f"~restore-{secrets.token_hex(4)}"
    scratch.mkdir(parents=True, exist_ok=True)
    try:
        info = v = extract = None
        for cand in candidates:
            ex = scratch / "x"
            v = _usable(cand, scratch, ex, {STATE_FILE})
            if v is not None:
                info, extract = cand, ex
                break
        if info is None or extract is None or v is None:
            raise RecoveryError("no backup that passes its checks could be used")
        names = [n for n in (STATE_FILE, CATALOG_FILE, config.SETTINGS_FILE) if n in v.members]
        for n in (config.IDENTITY_FILE, config.LOGIN_FILE):
            status = health.status(n)
            if n in v.members and (status == DAMAGED or (n == config.IDENTITY_FILE and status == MISSING)):
                names.append(n)
        aside = _set_aside(data, names, now)
        try:
            _place(data, extract, names)
        except BaseException:
            _put_back(data, aside, names)
            raise
    finally:
        shutil.rmtree(scratch, ignore_errors=True)

    report = Report(t=int(now), action="restored", restored_from=info.name, restored_t=info.t, restored=names,
                    set_aside=aside, replay_since=info.t,
                    pending=["replay", "rescan"], manual=True)
    rec = Recovery(data)
    rec.report = report
    rec._save()
    return rec


def restore_cli(data_dir: Path, which: str, now: int) -> str:
    """``run.py --restore latest`` or ``--restore <file>``: only when FlickrSync isn't running. Returns what to
    tell the user. The ledger is replayed when FlickrSync next starts."""
    lock = config.InstanceLock(Path(data_dir))
    if not lock.acquire():
        raise RecoveryError("FlickrSync is running; close it first, or restore from the Backups tab")
    try:
        rec = restore_backup(data_dir, which, now)
    finally:
        lock.release()
    return rec.banner() or "Restored."
