"""Local backups of this computer's databases and settings (PLAN.md -> *Backups and recovery*, decisions #78, #79).

One zip per backup in ``<data folder>/backups/``: ``state.db`` (copied with SQLite's online backup, so it is
consistent while the app keeps writing), ``catalog.db`` in the first backup of each day, the settings, identity
and login files, and ``backup.json`` (what is inside, with the row counts). A backup is written under a temporary
name, reopened and checked (``integrity_check`` and the row counts), and only then renamed; a backup that fails
the check is deleted and tried once more. ``manifest.json`` next to the backups holds each backup's SHA-256 and
the status the Backups tab shows.

This module only decides *what* to back up and *when*; it never touches the shared folder or Google Drive (the
Drive copy is :mod:`flickrsync.drivebackup`). It writes only inside ``backups/``. Standard library only.
"""
from __future__ import annotations

import hashlib
import json
import os
import re
import secrets
import shutil
import sqlite3
import threading
import time
import zipfile
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable, Dict, Iterable, List, Optional, Set

from cedarwoodcommon import files
from flickrsync import log as _log

log = _log.get("backup")

BACKUP_DIR = "backups"
MANIFEST = "manifest.json"
INNER = "backup.json"
STATE_DB, CATALOG_DB = "state.db", "catalog.db"
SETTINGS, IDENTITY, LOGIN = "settings.json", "identity.json", "login.json"
JSON_MEMBERS = (SETTINGS, IDENTITY, LOGIN)
NAME_RE = re.compile(r"^flickrsync-backup-([A-Za-z0-9_-]+)-(\d{8}-\d{4})\.zip$")

KEEP_RECENT, KEEP_DAILY, KEEP_WEEKLY = 8, 7, 4
KEEP_WITH_CATALOG = 2  #: only this many of the newest backups keep ``catalog.db``
PROTECT_NEWEST = 2  #: the newest verified backups are never removed
OVERDUE_S = 6 * 3600  #: on battery a backup waits, unless the last good one is older than this
RETRY_AFTER_FAIL_S = 15 * 60
PROBLEM_AFTER = 2  #: failed backups in a row that become a Problem
TEST_RESTORE_EVERY_S = 7 * 86400
DAY = 86400

#: Why a backup is made. The first four are never skipped for power; ``scheduled`` and ``shutdown`` are skipped
#: when nothing changed.
REASONS = ("scheduled", "shutdown", "update", "import", "restore", "manual")
_ALWAYS = ("update", "import", "restore", "manual")


class BackupError(Exception):
    """A backup file failed its check, or couldn't be made."""


@dataclass
class BackupInfo:
    name: str
    path: Path
    t: int  #: when it was made (UTC seconds)
    size: int
    sha256: str
    has_catalog: bool
    reason: str = ""


@dataclass
class Result:
    status: str  #: "backed_up", "skipped", "held" or "failed"
    why: str = ""
    name: str = ""


@dataclass
class Verified:
    inner: dict
    members: List[str] = field(default_factory=list)


# ----------------------------------------------------------------------------------------------- small helpers

def _stamp(t: int) -> str:
    return datetime.fromtimestamp(t, timezone.utc).strftime("%Y%m%d-%H%M")


def _stamp_to_t(text: str) -> int:
    return int(datetime.strptime(text, "%Y%m%d-%H%M").replace(tzinfo=timezone.utc).timestamp())


def _sha256(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def _unlink(path: Path) -> None:
    try:
        os.unlink(path)
    except FileNotFoundError:
        pass
    except OSError as exc:
        log.warning("couldn't remove %s: %s", path.name, exc)


def remove_local(data: Path, computer: str) -> None:
    """Delete the local backups named for an ID this computer no longer uses. Best effort."""
    try:
        found = list((Path(data) / BACKUP_DIR).iterdir())
    except OSError:
        return
    for p in found:
        m = NAME_RE.match(p.name)
        if m and m.group(1) == computer:
            _unlink(p)
    _unlink(Path(data) / BACKUP_DIR / MANIFEST)  # rebuilt from the files; it held the old ID's Drive-copy times


def table_counts(path: Path) -> Dict[str, int]:
    """Row count of every table in a database file."""
    con = sqlite3.connect(str(path), timeout=30)
    try:
        names = [r[0] for r in con.execute(
            "SELECT name FROM sqlite_master WHERE type = 'table' AND name NOT LIKE 'sqlite_%' ORDER BY name")]
        return {n: con.execute(f'SELECT COUNT(*) FROM "{n}"').fetchone()[0] for n in names}
    finally:
        con.close()


def _pragma(path: Path, name: str) -> Any:
    con = sqlite3.connect(str(path), timeout=30)
    try:
        return con.execute(f"PRAGMA {name}").fetchone()[0]
    finally:
        con.close()


def copy_database(src: Path, dst: Path) -> None:
    """Copy a live SQLite database with the online backup API. In WAL mode this is one consistent snapshot that
    doesn't hold writers up. ``dst`` is a new file."""
    s = sqlite3.connect(str(src), timeout=30)
    try:
        d = sqlite3.connect(str(dst))
        try:
            s.backup(d)
        finally:
            d.close()
    finally:
        s.close()


def verify_zip(path: Path, work: Path, *, expect_sha256: Optional[str] = None, extract_to: Optional[Path] = None
               ) -> Verified:
    """Open a backup and check everything: the zip's own checksums, ``integrity_check`` of each database, the row
    counts against ``backup.json``, and that each JSON file parses. Raises :class:`BackupError`. ``work`` is a
    scratch folder (made and removed here); with ``extract_to`` the members are kept there for a restore."""
    if expect_sha256 is not None and _sha256(path) != expect_sha256:
        raise BackupError("checksum does not match the manifest")
    target = Path(extract_to) if extract_to is not None else Path(work) / f"~verify-{secrets.token_hex(4)}"
    target.mkdir(parents=True, exist_ok=True)
    try:
        try:
            with zipfile.ZipFile(path) as z:
                bad = z.testzip()
                if bad:
                    raise BackupError(f"{bad} is damaged inside the zip")
                names = z.namelist()
                if INNER not in names:
                    raise BackupError("backup.json is missing")
                inner = json.loads(z.read(INNER).decode("utf-8"))
                if not isinstance(inner, dict) or inner.get("v") != 1:
                    raise BackupError("backup.json is not a version 1 file")
                for name in names:
                    if name != os.path.basename(name) or name.startswith("."):
                        raise BackupError(f"unexpected name in the zip: {name!r}")
                    with z.open(name) as src, open(target / name, "wb") as dst:
                        shutil.copyfileobj(src, dst, 1 << 20)
        except (zipfile.BadZipFile, OSError, ValueError) as exc:
            raise BackupError(f"can't read the zip: {exc}") from None
        tables = inner.get("tables", {})
        for name in names:
            if name in (STATE_DB, CATALOG_DB):
                try:
                    result = _pragma(target / name, "integrity_check")
                    counts = table_counts(target / name)
                except sqlite3.Error as exc:
                    raise BackupError(f"{name} can't be opened: {exc}") from None
                if result != "ok":
                    raise BackupError(f"{name} failed integrity_check")
                if counts != tables.get(name):
                    raise BackupError(f"{name} row counts differ from backup.json")
            elif name in JSON_MEMBERS:
                try:
                    json.loads((target / name).read_bytes().decode("utf-8"))
                except ValueError:
                    raise BackupError(f"{name} is not valid JSON") from None
        for name in tables:
            if name not in names:
                raise BackupError(f"{name} is listed in backup.json but missing")
        return Verified(inner, [n for n in names if n != INNER])
    finally:
        if extract_to is None:
            shutil.rmtree(target, ignore_errors=True)


def rewrite_without(src: Path, dst: Path, drop: tuple, extra_inner: Optional[dict] = None) -> None:
    """Write a copy of the backup zip ``src`` to the new file ``dst`` without the members in ``drop`` (and without
    their entries in ``backup.json``). ``extra_inner`` is merged into ``backup.json``. Not checked here: the caller
    runs :func:`verify_zip` on the result."""
    with zipfile.ZipFile(src) as zin, zipfile.ZipFile(dst, "x", zipfile.ZIP_DEFLATED, compresslevel=6) as zout:
        for item in zin.infolist():
            if item.filename in drop:
                continue
            data = zin.read(item.filename)
            if item.filename == INNER:
                inner = json.loads(data.decode("utf-8"))
                for name in drop:
                    inner.get("tables", {}).pop(name, None)
                    inner.get("formats", {}).pop(name, None)
                if extra_inner:
                    inner.update(extra_inner)
                data = json.dumps(inner, sort_keys=True, separators=(",", ":")).encode("utf-8")
            zout.writestr(item.filename, data)


# ------------------------------------------------------------------------------------------------ the service

class Backups:
    """Makes, checks, thins and tests the backups of one computer.

    ``settings`` answers ``backup_hours`` and ``backup_cap_mb``. ``clock`` and ``utc_offset`` (seconds, for the
    "daily" and "weekly" groups) are passed in so tests don't wait. One lock keeps two backups from overlapping.
    """

    def __init__(self, data_dir: Path, computer_id: str, settings: Callable[[str], Any], *,
                 clock: Callable[[], float] = time.time, utc_offset: Callable[[], int] = lambda: 0,
                 on_event: Optional[Callable[[int, int, str], None]] = None):
        self.data = Path(data_dir)
        self.computer = computer_id
        self._get = settings
        self._clock = clock
        self._utc_offset = utc_offset
        self._on_event = on_event
        self.folder = self.data / BACKUP_DIR
        self._lock = threading.Lock()
        self._pinned: Set[str] = set()  # see :meth:`pin`
        self._watch: Optional[sqlite3.Connection] = None  #: long-lived, read-only: sees other connections' commits
        self._sig: Optional[tuple] = None  #: what changed-ness was measured against at the last good backup

    # ---- manifest

    def _manifest(self) -> dict:
        data, status = files.read_json(self.folder / MANIFEST)
        if status == "ok" and isinstance(data, dict) and isinstance(data.get("backups"), dict):
            return data
        return {"v": 1, "backups": {}, "failures": 0}

    def _save_manifest(self, m: dict) -> None:
        self.folder.mkdir(parents=True, exist_ok=True)
        files.atomic_write_json(self.folder / MANIFEST, m)

    def _day(self, t: int) -> int:
        return (int(t) + self._utc_offset()) // DAY

    def backups(self) -> List[BackupInfo]:
        """The checked backups, newest first. A backup file the manifest doesn't know is checked and added; one
        that fails is left alone (it is not ours to delete) and not listed."""
        if not self.folder.is_dir():
            return []
        m = self._manifest()
        entries = m["backups"]
        out, changed = [], False
        present = {}
        for p in self.folder.iterdir():
            mt = NAME_RE.match(p.name)
            if mt and mt.group(1) == self.computer and p.is_file():
                present[p.name] = p
        for name in [n for n in entries if n not in present]:
            del entries[name]  # removed by hand
            changed = True
        for name, p in present.items():
            if name not in entries:
                try:
                    v = verify_zip(p, self.folder)
                except BackupError as exc:
                    log.warning("backup %s is not usable: %s", name, exc)
                    continue
                entries[name] = {"sha256": _sha256(p), "catalog": CATALOG_DB in v.members,
                                 "reason": str(v.inner.get("reason", "")), "t": int(v.inner.get("t", 0))}
                changed = True
        if changed:
            self._save_manifest(m)
        for name, e in entries.items():
            p = present[name]
            out.append(BackupInfo(name, p, int(e.get("t") or _stamp_to_t(NAME_RE.match(name).group(2))),
                                  p.stat().st_size, e["sha256"], bool(e.get("catalog")), str(e.get("reason", ""))))
        out.sort(key=lambda i: (i.t, i.name), reverse=True)
        return out

    # ---- notes kept for other services (the Google Drive copy keeps its own state here)

    def extra(self, key: str) -> Any:
        with self._lock:
            return self._manifest().get(key)

    def set_extra(self, key: str, value: Any) -> None:
        with self._lock:
            m = self._manifest()
            m[key] = value
            self._save_manifest(m)

    # ---- changed since the last backup?

    def _signature(self) -> tuple:
        if self._watch is None:
            path = self.data / STATE_DB
            if not path.exists():
                return ("none",)
            self._watch = sqlite3.connect(str(path), timeout=30, check_same_thread=False)
        dv = self._watch.execute("PRAGMA data_version").fetchone()[0]
        stamps = []
        for name in (SETTINGS, IDENTITY):
            try:
                stamps.append(os.stat(self.data / name).st_mtime_ns)
            except OSError:
                stamps.append(0)
        return (dv, *stamps)

    def changed(self) -> bool:
        """Has anything a backup holds changed since the last good one? ``PRAGMA data_version`` changes whenever any
        *other* connection commits, so one long-lived connection here sees every thread's writes. After a restart
        nothing is known, so the first backup is always made."""
        return self._sig is None or self._signature() != self._sig

    def close(self) -> None:
        with self._lock:
            if self._watch is not None:
                self._watch.close()
                self._watch = None

    # ---- when

    def last_good(self) -> Optional[BackupInfo]:
        got = self.backups()
        return got[0] if got else None

    def due(self, now: int) -> bool:
        m = self._manifest()
        retry = m.get("retry_at")
        if isinstance(retry, int) and now < retry:
            return False
        last = self.last_good()
        if last is None:
            return True
        age = now - last.t
        return age >= int(self._get("backup_hours")) * 3600 or age < -3600  # or the clock went back

    def next_due(self) -> Optional[int]:
        """When the next scheduled backup is due (``None`` if the first is due now)."""
        retry = self._manifest().get("retry_at")
        last = self.last_good()
        base = last.t + int(self._get("backup_hours")) * 3600 if last else None
        if isinstance(retry, int):
            return max(base or 0, retry)
        return base

    def run_scheduled(self, now: int, power_ok: Callable[[Optional[int]], bool]) -> Result:
        """The 4-hourly job. ``power_ok(since)`` is the engine's ``heavy_ok``: true on power, or on battery once
        ``since`` is old enough. Nothing is done when nothing changed, so an idle computer does no backup work."""
        if not self.due(now):
            return Result("skipped", "not due")
        last = self.last_good()
        if not power_ok(last.t if last else 0):  # no backup at all counts as overdue
            return Result("held", "waiting for power")
        return self.backup(now, "scheduled")

    # ---- making one

    def backup(self, now: int, reason: str = "manual", *, with_catalog: Optional[bool] = None) -> Result:
        if reason not in REASONS:
            raise ValueError(f"unknown reason {reason!r}")
        with self._lock:
            if reason not in _ALWAYS and not self.changed():
                self._note(now, "skipped, no changes")
                return Result("skipped", "no changes")
            sig = self._signature() if (self.data / STATE_DB).exists() else ("none",)
            last_error = ""
            for attempt in range(2):
                try:
                    name = self._make(now, reason, with_catalog)
                except (BackupError, OSError, sqlite3.Error) as exc:
                    last_error = str(exc)
                    log.warning("backup attempt %d failed: %s", attempt + 1, exc)
                    continue
                self._sig = sig
                m = self._manifest()
                m["failures"] = 0
                m.pop("retry_at", None)
                m["last"] = {"t": int(now), "reason": reason, "name": name}
                self._save_manifest(m)
                self._after(now)
                return Result("backed_up", reason, name)
            m = self._manifest()
            m["failures"] = int(m.get("failures", 0)) + 1
            m["retry_at"] = int(now) + RETRY_AFTER_FAIL_S
            m["last_error"] = last_error[:200]
            self._save_manifest(m)
            self._note(now, f"backup failed: {last_error}"[:200], level=2)
            return Result("failed", last_error)

    def _note(self, now: int, text: str, level: int = 0) -> None:
        log.info("%s", text)
        if self._on_event is not None:
            try:
                self._on_event(int(now), level, text)
            except Exception:
                pass

    def _make(self, now: int, reason: str, with_catalog: Optional[bool]) -> str:
        """One attempt: copy, zip, check, rename. Everything temporary is removed whatever happens."""
        self.folder.mkdir(parents=True, exist_ok=True)
        work = self.folder / f"~work-{secrets.token_hex(4)}"
        work.mkdir()
        stamp_t = int(now)
        name = f"flickrsync-backup-{self.computer}-{_stamp(stamp_t)}.zip"
        while (self.folder / name).exists():  # names have minute resolution; never replace a backup
            stamp_t += 60
            name = f"flickrsync-backup-{self.computer}-{_stamp(stamp_t)}.zip"
        tmp_zip = self.folder / f"~{name}.{secrets.token_hex(4)}.tmp"
        try:
            members: Dict[str, Path] = {}
            tables: Dict[str, Dict[str, int]] = {}
            formats: Dict[str, Dict[str, int]] = {}
            if with_catalog is None:
                today = self._day(now)
                with_catalog = not any(i.has_catalog and self._day(i.t) == today for i in self.backups())
            for db in (STATE_DB, CATALOG_DB) if with_catalog else (STATE_DB,):
                src = self.data / db
                if not src.exists():
                    continue
                dst = work / db
                copy_database(src, dst)
                tables[db] = table_counts(dst)
                formats[db] = {"user_version": _pragma(dst, "user_version"),
                               "application_id": _pragma(dst, "application_id")}
                members[db] = dst
            for name_ in JSON_MEMBERS:
                if (self.data / name_).exists():
                    members[name_] = self.data / name_
            inner = {"v": 1, "computer": self.computer, "t": int(now), "reason": reason,
                     "tables": tables, "formats": formats}
            with zipfile.ZipFile(tmp_zip, "x", zipfile.ZIP_DEFLATED, compresslevel=6) as z:
                z.writestr(INNER, json.dumps(inner, sort_keys=True, separators=(",", ":")))
                for member, path in members.items():
                    z.write(path, member)
            with open(tmp_zip, "r+b") as f:
                os.fsync(f.fileno())
            verify_zip(tmp_zip, work)
            sha = _sha256(tmp_zip)
            files._replace(tmp_zip, self.folder / name)
            m = self._manifest()
            m["backups"][name] = {"sha256": sha, "catalog": CATALOG_DB in members, "reason": reason, "t": int(now)}
            self._save_manifest(m)
            return name
        finally:
            shutil.rmtree(work, ignore_errors=True)
            _unlink(tmp_zip)

    def before_migrate(self, which: str, found: int, version: int) -> None:
        """The callback :class:`flickrsync.db.Database` calls before a migration. Works on the files, because a
        database that needs migrating can't be opened yet. A failure stops the migration."""
        now = int(self._clock())
        res = self.backup(now, "update", with_catalog=True)
        if res.status != "backed_up":
            raise BackupError(f"no backup could be made before migrating {which} from format {found} to "
                              f"{version}: {res.why}")

    # ---- thinning

    def _after(self, now: int) -> None:
        try:
            self.apply_retention(now)
            self.slim()
        except Exception as exc:  # thinning must never undo a good backup
            log.warning("retention failed: %s", exc)

    def pin(self, names: Iterable[str]) -> None:
        """Backups that retention must leave alone for now (a restore is about to use them). ``pin(())`` clears."""
        self._pinned = set(names)

    def apply_retention(self, now: int) -> List[str]:
        """8 recent, 7 daily, 4 weekly; the two newest are never removed; then the size cap. Returns the names
        removed. Only our own files named like backups are touched."""
        infos = self.backups()
        keep = {i.name for i in infos[:max(KEEP_RECENT, PROTECT_NEWEST)]} | self._pinned
        seen_days, seen_weeks = [], []
        for i in infos:
            d = self._day(i.t)
            if d not in seen_days:
                seen_days.append(d)
                if len(seen_days) <= KEEP_DAILY:
                    keep.add(i.name)
            w = d // 7
            if w not in seen_weeks:
                seen_weeks.append(w)
                if len(seen_weeks) <= KEEP_WEEKLY:
                    keep.add(i.name)
        gone = [i for i in infos if i.name not in keep]
        cap = int(self._get("backup_cap_mb")) * 1024 * 1024
        left = [i for i in infos if i.name in keep]
        total = sum(i.size for i in left)
        protected = {i.name for i in infos[:PROTECT_NEWEST]} | self._pinned
        for i in reversed(left):  # oldest first
            if total <= cap:
                break
            if i.name not in protected:
                gone.append(i)
                total -= i.size
        removed = []
        if gone:
            m = self._manifest()
            for i in gone:
                _unlink(i.path)
                m["backups"].pop(i.name, None)
                removed.append(i.name)
            self._save_manifest(m)
        return removed

    def slim(self) -> List[str]:
        """Rewrite backups beyond the newest two that hold ``catalog.db`` without it."""
        slimmed = []
        for info in [i for i in self.backups() if i.has_catalog][KEEP_WITH_CATALOG:]:
            self._slim_one(info)
            slimmed.append(info.name)
        return slimmed

    def _slim_one(self, info: BackupInfo) -> None:
        tmp = self.folder / f"~{info.name}.{secrets.token_hex(4)}.tmp"
        try:
            rewrite_without(info.path, tmp, (CATALOG_DB,))
            verify_zip(tmp, self.folder)
            sha = _sha256(tmp)
            files._replace(tmp, info.path)
            m = self._manifest()
            if info.name in m["backups"]:
                m["backups"][info.name].update(sha256=sha, catalog=False)
                self._save_manifest(m)
        except (BackupError, OSError, ValueError, zipfile.BadZipFile) as exc:
            log.warning("couldn't slim %s: %s", info.name, exc)
        finally:
            _unlink(tmp)

    # ---- test restore

    def test_due(self, now: int) -> bool:
        t = self._manifest().get("test_restore", {}).get("t")
        return not isinstance(t, int) or now - t >= TEST_RESTORE_EVERY_S or now < t - 3600

    def test_restore(self, now: int) -> bool:
        """Restore the newest backup into a scratch folder, check it, and throw it away. The result is kept for
        the Backups tab. Returns True if it passed."""
        info = self.last_good()
        if info is None:
            return False
        try:
            verify_zip(info.path, self.folder, expect_sha256=info.sha256)
            ok, why = True, ""
        except BackupError as exc:
            ok, why = False, str(exc)[:200]
            self._note(now, f"test restore failed: {why}", level=2)
        with self._lock:
            m = self._manifest()
            m["test_restore"] = {"t": int(now), "ok": ok, "backup": info.name, "why": why}
            self._save_manifest(m)
        return ok

    # ---- what the dashboard shows

    def problem(self) -> Optional[str]:
        m = self._manifest()
        if int(m.get("failures", 0)) >= PROBLEM_AFTER:
            return f"The last {m['failures']} backups failed: {m.get('last_error', 'unknown error')}"
        tr = m.get("test_restore")
        if isinstance(tr, dict) and tr.get("ok") is False:
            return f"The test restore of {tr.get('backup', 'the newest backup')} failed: {tr.get('why', '')}"
        return None

    def status(self, now: int) -> dict:
        m = self._manifest()
        infos = self.backups()
        return {"last": {"t": infos[0].t, "name": infos[0].name, "verified": True} if infos else None,
                "next": self.next_due(), "count": len(infos), "bytes": sum(i.size for i in infos),
                "failures": int(m.get("failures", 0)), "test_restore": m.get("test_restore"),
                "problem": self.problem()}

    # ---- clean-up of our own leftovers

    def clean_temp(self) -> int:
        """Remove what an interrupted backup left behind (``~`` names in ``backups/``). Call at start-up, before
        any backup runs."""
        n = 0
        if self.folder.is_dir():
            for p in self.folder.iterdir():
                if p.name.startswith("~"):
                    if p.is_dir():
                        shutil.rmtree(p, ignore_errors=True)
                    else:
                        _unlink(p)
                    n += 1
        return n
