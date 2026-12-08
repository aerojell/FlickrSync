"""The Backups tab: what to show, and the few things it can do (PLAN.md -> *Build order* 9c-2, decision #110).

:func:`page` only reads. The actions are small: **Back up now**, the schedule setting and the Google Drive copy
switch, **Check now** for Google Drive space, **Open backups folder**, and **Restore**. A restore never happens inside
the running app (Windows can't replace an open database): the request is written to ``restore-request.json`` and
FlickrSync restarts itself; the restore is done at the start of the next run, before the databases are opened
(:func:`apply_pending_restore`, called from ``__main__``).

Nothing here calls Flickr. Local photo files are not touched.
"""
from __future__ import annotations

import os
import shutil
import subprocess
import sys
import threading
import time
from pathlib import Path
from typing import Any, Dict, List, Optional

from cedarwoodcommon import files
from flickrsync import backup as B
from flickrsync import config, drivebackup, footprint, log, recovery, takeover

_LOG = log.get("backuptab")

REQUEST_FILE = takeover.REQUEST_FILE
REQUEST_MAX_AGE_S = 120  #: an old request (the restart never happened) is thrown away, not carried out later
SAMPLE_ROWS = 500  #: rows read per table to estimate its size
SIZES_TTL_S = 60  #: database and folder sizes are measured at most this often
INTERVALS = (1, 3, 4, 6, 12, 24)
MANAGE_URL = "https://one.google.com/storage"  #: "Manage Google storage" (a link the user clicks; nothing is sent)

_REASON_TEXT = {"scheduled": "Scheduled", "shutdown": "On shutdown", "update": "Before an update",
                "import": "Before an import", "restore": "Before a restore", "manual": "Back up now"}

# which tables make up each line of the "by table" list (tables not named fall into the last line)
_STATE_GROUPS = (("File index", ("files", "dirs", "folders")), ("Skip archive", ("skip_archive",)))
_CATALOG_GROUPS = (("Flickr library", ("photos", "tombstones", "aliases", "meta")),)

_cache_lock = threading.Lock()


# ------------------------------------------------------------------------------------------------------ sizes


def _table_weights(con: Any, schema: str) -> Dict[str, int]:
    """About how many bytes each table's data takes (text and blobs by length, numbers by a typical size). The
    real per-table page counts need SQLite's ``dbstat``, which Python's build doesn't have, so these are scaled to
    the file's real size afterwards and shown as "about"."""
    out: Dict[str, int] = {}
    tables = [r[0] for r in con.execute(f"SELECT name FROM {schema}.sqlite_master WHERE type = 'table'")]
    for t in tables:
        cols = [r[1] for r in con.execute(f"PRAGMA {schema}.table_info({t})")]
        if not cols:
            continue
        parts = " + ".join(
            f"CASE typeof(\"{c}\") WHEN 'integer' THEN 4 WHEN 'real' THEN 8 WHEN 'null' THEN 0 ELSE length(\"{c}\") END"
            for c in cols)
        # a sample of the first rows, scaled by the row count: never a read of every row (the file index has millions)
        sample, n = con.execute(f"SELECT COALESCE(SUM({parts}), 0), COUNT(*) FROM "
                                f"(SELECT * FROM {schema}.\"{t}\" LIMIT {SAMPLE_ROWS})").fetchone()
        rows = int(con.execute(f"SELECT COUNT(*) FROM {schema}.\"{t}\"").fetchone()[0]) if n >= SAMPLE_ROWS else int(n)
        out[t] = int((int(sample) / n if n else 0) * rows) + 8 * rows
    return out


def _database(con: Any, schema: str, path: Path, groups: tuple, rest: Optional[str], budget: int) -> Dict[str, Any]:
    size = path.stat().st_size if path.exists() else 0
    page = int(con.execute(f"PRAGMA {schema}.page_size").fetchone()[0])
    free = int(con.execute(f"PRAGMA {schema}.freelist_count").fetchone()[0]) * page
    used = max(0, size - free)
    weights = _table_weights(con, schema)
    named = {t for _label, tables in groups for t in tables}
    lines = [[label, sum(weights.get(t, 0) for t in tables)] for label, tables in groups]
    if rest:
        lines.append([rest, sum(w for t, w in weights.items() if t not in named)])
    total_w = sum(w for _l, w in lines) or 1
    return {"name": path.name, "bytes": size, "budget": budget, "free": free,
            "free_percent": round(100 * free / size) if size else 0,
            "tables": [{"label": label, "bytes": int(used * w / total_w)} for label, w in lines if w]}


def sizes(services: Any, now: int) -> Dict[str, Any]:
    """The databases by table, and the data folder by kind. Measured at most once a minute."""
    with _cache_lock:
        hit = getattr(services, "_backup_sizes", None)
        if hit is not None and 0 <= now - hit[0] < SIZES_TTL_S:
            return hit[1]
    con = services.db.con
    data = Path(services.data)
    loc = footprint.local(data)
    rows = dict(loc["rows"])
    dbs = (rows.get("state.db", 0) + rows.get("catalog.db", 0) + rows.get("Write-ahead logs", 0))
    backups = rows.get("Local backups", 0)
    logs = rows.get("Log files", 0)
    heic = rows.get("HEIC support (venv)", 0)
    out = {
        "state": _database(con, "main", data / "state.db", _STATE_GROUPS, "Statistics, review, other",
                         footprint.STATE_LIMIT),
        "catalog": _database(con, "cat", data / "catalog.db", _CATALOG_GROUPS, None, footprint.CATALOG_LIMIT),
        "local": {"total": loc["total"], "backups": backups, "databases": dbs, "heic": heic, "logs": logs,
                  "backups_cap": int(services.settings.get("backup_cap_mb")) * (1 << 20),
                  "other": max(0, loc["total"] - backups - dbs - heic - logs), "limit": footprint.LOCAL_LIMIT},
    }
    with _cache_lock:
        services._backup_sizes = (now, out)
    return out


# ------------------------------------------------------------------------------------------------------ page


def _kind(info: B.BackupInfo) -> str:
    text = _REASON_TEXT.get(info.reason, info.reason.capitalize() or "Backup")
    return text + (" · includes the library list" if info.has_catalog else "")


def _backup_rows(services: Any) -> List[Dict[str, Any]]:
    rows = [{"name": i.name, "t": i.t, "kind": _kind(i), "where": "This computer", "size": i.size, "check": "verified",
             "restorable": True} for i in services.backups.backups()]
    drive = services.drive_backups
    if drive is not None:
        for c in drive.own_copies():
            rows.append({"name": c.name, "t": c.t, "kind": "Weekly copy", "where": "Google Drive", "size": c.size,
                         "check": "", "restorable": False})
    rows.sort(key=lambda r: r["t"], reverse=True)
    return rows


def _recovery(services: Any) -> Dict[str, Any]:
    rec = services.recovery
    pending = rec.pending if rec is not None else []
    report = rec.report if rec is not None else None
    banner = rec.banner() if rec is not None else None
    return {"banner": banner, "notes": rec.notes() if rec is not None else [], "pending": pending,
            "last": report.t if report is not None and report.action != "none" else None,
            "checked_t": getattr(services, "started_t", None)}


def page(services: Any, now: int) -> Dict[str, Any]:
    """Everything the Backups tab shows."""
    st = services.backups.status(now)
    s = services.settings.get
    drive = services.drive_backups
    space = services.drive_space
    return {
        "status": st,
        "interval": int(s("backup_hours")),
        "intervals": list(INTERVALS),
        "retention": {"recent": B.KEEP_RECENT, "daily": B.KEEP_DAILY, "weekly": B.KEEP_WEEKLY,
                      "with_catalog": B.KEEP_WITH_CATALOG, "protect": B.PROTECT_NEWEST,
                      "cap_mb": int(s("backup_cap_mb"))},
        "to_drive": bool(s("backup_to_drive")),
        "drive_copy": drive.status(now) if drive is not None else None,
        "drive_location": str(drive.drive) if drive is not None and drive.drive is not None else None,
        "list": _backup_rows(services),
        "sizes": sizes(services, now),
        "space": dict(space.card(now), manage_url=MANAGE_URL, checking=_checking(services)) if space is not None and space.drive is not None else None,
        "recovery": _recovery(services),
        "restore_pending": request_pending(Path(services.data)),
    }


# ---------------------------------------------------------------------------------------------------- actions


def back_up_now(services: Any, now: int) -> Dict[str, Any]:
    res = services.backups.backup(now, "manual")
    return {"status": res.status, "why": res.why}


def set_schedule(services: Any, now: int, *, hours: Optional[int] = None, to_drive: Optional[bool] = None) -> bool:
    """Change the interval and/or the Google Drive copy switch. Raises ``ValueError`` for a value the setting
    doesn't allow. Both are shared settings, so the other computers pick them up."""
    changed = False
    if hours is not None:
        changed |= services.settings.set("backup_hours", hours, now)
    if to_drive is not None:
        changed |= services.settings.set("backup_to_drive", to_drive, now)
    if changed:
        services.settings.save()
        services.engine.make_due("shared-settings")
    return changed


def _checking(services: Any) -> bool:
    t = getattr(services, "_space_thread", None)
    return t is not None and t.is_alive()


def check_space(services: Any, now: int) -> Optional[Dict[str, Any]]:
    space = services.drive_space
    if space is None or space.drive is None:
        return None
    with _cache_lock:  # one measurement at a time; the page picks the result up on its next reload
        t = getattr(services, "_space_thread", None)
        if t is None or not t.is_alive():
            t = threading.Thread(target=_measure_space, args=(services, now), name="drive-space-check", daemon=True)
            services._space_thread = t
            t.start()
    return dict(space.card(now), manage_url=MANAGE_URL, checking=True)


def _measure_space(services: Any, now: int) -> None:
    try:
        nxt = services.drive_backups._next_size() if services.drive_backups is not None else 0
        services.drive_space.check(now, nxt)
    except Exception:  # a slow or missing Drive folder must not take the app down
        _LOG.exception("the Google Drive space check failed")


def open_folder(services: Any) -> bool:
    """Show the backups folder in the computer's file manager. The folder is FlickrSync's own; nothing from the
    request is used."""
    folder = Path(services.backups.folder)
    folder.mkdir(parents=True, exist_ok=True)
    try:
        if sys.platform.startswith("win"):
            os.startfile(str(folder))  # type: ignore[attr-defined]
        elif sys.platform == "darwin":
            subprocess.Popen(["open", str(folder)], stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                             stderr=subprocess.DEVNULL)
        else:
            subprocess.Popen(["xdg-open", str(folder)], stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                             stderr=subprocess.DEVNULL)
    except (OSError, AttributeError) as exc:
        _LOG.info("could not open the backups folder: %s", exc)
        return False
    return True


# ---------------------------------------------------------------------------------------------------- restore


def request_pending(data: Path) -> Optional[str]:
    obj, status = files.read_json(Path(data) / REQUEST_FILE)
    return obj.get("backup") if status == files.JSON_OK and isinstance(obj, dict) else None


def request_restore(services: Any, name: str, now: int) -> Optional[str]:
    """Ask for a restore of one of this computer's backups. Returns an error text, or ``None`` when FlickrSync is
    now closing to do it (it starts again by itself)."""
    if not any(i.name == name for i in services.backups.backups()):
        return "That backup isn't in the list any more."
    if request_pending(Path(services.data)):
        return "A restore is already on its way."
    files.atomic_write_json(Path(services.data) / REQUEST_FILE, {"v": 1, "backup": name, "t": int(now)})
    services.restore_requested = name  # views.py reads this, not the file, on every poll
    services.restart_ready.set()  # the same orderly close as a memory restart; __main__ starts the new copy
    return None


def cancel_request(data: Path) -> None:
    """Throw a restore request away (the app closed without starting again, so nobody is waiting for it)."""
    for name in (REQUEST_FILE, takeover.STAGED_FILE):
        try:
            os.unlink(Path(data) / name)
        except OSError:
            pass


def apply_pending_restore(data: Path, now: int, relaunched: bool = False) -> Optional[str]:
    """:func:`_apply`, then drop the copy a take-over downloaded: it is used once or not at all."""
    try:
        return _apply(data, now, relaunched)
    finally:
        try:
            os.unlink(Path(data) / takeover.STAGED_FILE)
        except OSError:
            pass
        for left in Path(data).glob("~takeover-*"):  # FlickrSync closed while a copy was being checked
            shutil.rmtree(left, ignore_errors=True)


def _apply(data: Path, now: int, relaunched: bool) -> Optional[str]:
    """At the start of a run, before the databases are opened: carry out a restore the dashboard asked for.
    Returns a line for the log, or ``None`` if nothing was asked. The request is removed first, so a restore that
    fails can't loop. It is carried out only by the copy FlickrSync started for it (``--after-restart``), never by a
    start the user made by hand later."""
    path = Path(data) / REQUEST_FILE
    obj, status = files.read_json(path)
    if status == files.JSON_MISSING:
        return None
    try:
        os.unlink(path)
    except OSError:
        pass
    if not relaunched:
        return "a restore request left over from an earlier run was ignored"
    if status != files.JSON_OK or not isinstance(obj, dict):
        return "an unreadable restore request was ignored"
    name, t = obj.get("backup"), obj.get("t")
    if not isinstance(name, str) or not isinstance(t, int) or abs(now - t) > REQUEST_MAX_AGE_S:
        return "an old restore request was ignored"
    try:
        if "takeover" in obj:
            return f"restored {name}: this computer now carries on as {takeover.apply(Path(data), obj, now)}"
        recovery.restore_backup(Path(data), name, now)
    except Exception as exc:  # whatever went wrong (a damaged zip, a database error): note it and start normally
        rec = recovery.Recovery(Path(data))
        rec.report = rec.report or recovery.Report(t=int(now))
        rec.report.notes.append(f"The restore of {name} didn't work: {exc}")
        rec.report.dismissed = False
        rec._save()
        if "takeover" in obj:
            takeover.note_failure(Path(data), str(exc), now)
        _LOG.error("restore of %s failed: %s", name, exc)
        return f"the restore of {name} failed: {exc}"
    return f"restored {name}"
