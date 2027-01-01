"""Read-only data for the dashboard, one function per section (PLAN.md -> *Build order* 9, decision #100).

Nothing here changes anything, calls Flickr or touches a file; it only reads what the services already know, so it is
tested without HTTP. Each function returns small, JSON-able data (times are Unix seconds; the page words them).

Sections of ``/api/state``: ``app``, ``overview`` and ``folders`` are cheap (counters and a few rows) and are read on
every poll. The lists (recent uploads, problems, activity) are read at most every :data:`LISTS_TTL_S` seconds. The
skip log is not a section: it is paged through :func:`skipped_page` and :func:`skipped_csv`.
"""
from __future__ import annotations

import dataclasses
import json
import os
import threading
import time
from typing import Any, Dict, Iterator, List, Optional, Tuple

from cedarwoodcommon import memory
from flickrsync import backuptab
from flickrsync import drivespace
from flickrsync import pickfolder
from flickrsync import review as review_mod
from flickrsync import db as db_mod
from flickrsync import scanner as scanner_mod
from flickrsync import settingstab
from flickrsync import setuptab
from flickrsync import shared
from flickrsync import stats
from flickrsync import waitreason
from flickrsync.db import EVENT, HOW, LEVEL, MODE, REASON, STATUS, WHY, WORKING_MAX

LISTS_TTL_S = 15
RECENT_N = 10
PROBLEMS_N = 20
ACTIVITY_N = 25
PAGE_SIZE = 50
MAX_OFFSET = 10_000  #: paging stops here; filters, search and the CSV reach the rest
CSV_CHUNK = 1000
FLICKR_WAIT_REASONS = (REASON.ON_FLICKR, REASON.BY_OTHER)  # shown as "already on Flickr"
SKIP_REASON_ORDER = [REASON.ON_FLICKR, REASON.BY_OTHER, REASON.CLAIMED_BY_OTHER, REASON.LOCAL_COPY, REASON.MARKED_SAME,
                     REASON.POSSIBLE_MATCH, REASON.DELETED, REASON.UNSUPPORTED, REASON.TOO_LARGE, REASON.EMPTY,
                     REASON.TYPE_OFF]


# ------------------------------------------------------------------------------------------------------- app


def app_section(services: Any) -> Dict[str, Any]:
    """What the page header and the banners need: who this is and whether uploads are paused, and why."""
    engine = services.engine
    return {
        "version": services.version,
        "computer": services.computer_name,
        "running": bool(engine.running),
        "pause": engine.pause_reason(),
        "start_waits": engine.pause_reason() == setuptab.READY_TO_START,  # said by the status bar, not as a warning
        "user_paused": services.user_paused,
        "moved": getattr(services, "moved", False),
        "restart_pending": services.restart_ready.is_set(),
        "restoring": services.restart_ready.is_set() and bool(getattr(services, "restore_requested", None)),
        "setup": setuptab.progress(services, int(services.clock())),  # the tab bar's "7/10"
        "ending": getattr(services, "ending", None),  # "restart" or "quit" after the buttons in Settings were pressed
        "nsid": services.nsid,
        "no_screen": pickfolder.no_screen(),  # then installing python3-tk would not help (decision #129)
        "picker": services.picker.available,  # can Browse show the computer's folder window? (decisions #104, #105)
    }


RESOURCE_EVERY_S = 5  #: memory and CPU are measured at most this often (decision #189)


class ProcessLoad:
    """FlickrSync's own CPU use, as a whole percent of the whole computer (like Task Manager), averaged between
    two measurements at least :data:`RESOURCE_EVERY_S` apart. Nothing is stored; a few numbers live in memory."""

    def __init__(self, clock=time.monotonic, cpu=time.process_time, cores: Optional[int] = None):
        self._clock, self._cpu = clock, cpu
        self._cores = max(1, cores or os.cpu_count() or 1)
        self._lock = threading.Lock()
        self._last = (clock(), cpu())
        self._pct: Optional[int] = None

    def percent(self) -> Optional[int]:
        with self._lock:
            wall, cpu = self._clock(), self._cpu()
            span = wall - self._last[0]
            if span >= RESOURCE_EVERY_S:
                self._pct = max(0, min(100, round(100 * (cpu - self._last[1]) / span / self._cores)))
                self._last = (wall, cpu)
            return self._pct


def resources_section(services: Any) -> Dict[str, Any]:
    """What the page header shows beside the computer's name: memory in whole MB, and the CPU percent."""
    load = getattr(services, "load", None)
    if load is None:
        load = services.load = ProcessLoad()
    used = memory.used_bytes()
    return {"memory_mb": None if used is None else round(used / (1 << 20)), "cpu_pct": load.percent()}


def drive_space_note(services: Any, now: float) -> Optional[Dict[str, Any]]:
    """The Computers card's Google Drive space link: only when the level is not OK (the Backups tab has the rest)."""
    space = getattr(services, "drive_space", None)
    if space is None:
        return None
    card = space.card(int(now))
    if card["level"] == drivespace.OK:
        return None
    return {"level": card["level"], "free": card["account"]["free"]}


def status(services: Any) -> Dict[str, str]:
    """The status bar: one of setup, reading, paused, running (PLAN.md -> *Dashboard*)."""
    if getattr(services, "moved", False):
        return {"kind": "paused", "text": "Paused: is this a new computer?"}
    if services.client is None or services.drive_folder is None:
        return {"kind": "setup", "text": "Setup not finished"}
    if not services.catalog.ready:
        return {"kind": "reading", "text": "Reading your Flickr library"}
    reason = services.engine.pause_reason()
    if reason == setuptab.READY_TO_START:
        wait = waitreason.before_start(services)
        return {"kind": "setup", "text": reason if wait is None else f"Not started \u00b7 {wait}"}
    if reason:
        stale = services.stale_name
        if stale is not None and reason == services.stale_reason(stale):  # a long reason: the pill is short
            return {"kind": "paused", "text": f"Paused: waiting for {stale}\u2019s files"}
        return {"kind": "paused", "text": f"Paused: {reason}"}
    block = waitreason.blocked(services)
    if block is not None:
        return {"kind": "paused", "text": f"Paused: {block}"}
    n = services.engine.busy_workers()
    if n:
        return {"kind": "running", "text": f"Running · uploading {waitreason.files(n)}"}
    return {"kind": "running", "text": f"Running · {waitreason.reason(services)}"}  # why nothing uploads (decision #302)


# ---------------------------------------------------------------------------------------------------- overview


def totals(services: Any) -> Dict[str, int]:
    """The six totals, from the running counters (no counting query)."""
    t = db_mod.folder_totals(services.db)
    out = dict(uploaded=0, on_flickr=0, skipped=0, review=0, waiting=0, problems=0)
    for (st, reason), (n, _b) in t.items():
        if st == STATUS.UPLOADED:
            out["uploaded"] += n
        elif st == STATUS.SKIPPED:
            out["on_flickr" if reason in FLICKR_WAIT_REASONS else "skipped"] += n
        elif st == STATUS.REVIEW:
            out["review"] += n
        elif st == STATUS.PROBLEM:
            out["problems"] += n
        else:
            out["waiting"] += n
    return out


def estimate_section(est: Optional[stats.Estimate], review_n: int = 0) -> Optional[Dict[str, Any]]:
    """``review_n`` is the live total: the estimate's own count can be 5 minutes old (decision #302)."""
    if est is None:
        return None
    d = dataclasses.asdict(est)
    d["review_n"], d["short"] = review_n, est.short
    del d["folder_s"]  # the Folders section carries it, folder by folder
    if est.range_s is not None:
        d["range_s"] = list(est.range_s)
    return d


def own_finish(est: Optional[stats.Estimate]) -> Dict[str, Any]:
    """This computer's finish on its card: a date only with enough history and an hour or more of uploading left;
    else the uploading time left, or only the files left (decision #302)."""
    out: Dict[str, Any] = {"finish_t": None, "upload_s": None, "left_n": None}
    if est is None:
        return out
    if est.short:
        out["upload_s"] = round(est.active_s)
    elif est.state == stats.READY:
        out["finish_t"] = est.finish_t
    elif est.state == stats.ESTIMATING:
        out["left_n"] = est.left_n
    return out


def computers(services: Any, now: int, kind: Optional[str] = None) -> List[Dict[str, Any]]:
    """``kind``: this computer's :func:`status`, if it is known. This computer first, then the others from their last heartbeats (newest seen first)."""
    me = services.me
    own = {"id": me, "name": services.computer_name, "me": True, "online": True, "version": services.version,
           "status": kind or status(services)["kind"], "last_seen_t": None, "calls_hour": services.calls_hour(now),
           "allowance": services.allowance(now, True),
           **own_finish(services.estimate),
           "parallel_now": settingstab.parallel_now(services, now)}  # only this computer knows its level
    rows = [own]
    gone = shared.forgotten_computers(services.db)
    for p in sorted(services.peer_info, key=lambda p: -p.hb.last_seen_t):
        if p.id == me or p.id in gone:
            continue
        rows.append({"id": p.id, "name": p.hb.name, "me": False, "online": p.hb.online(now),
                     "version": p.hb.app_version, "status": p.hb.status, "last_seen_t": p.hb.last_seen_t,
                     "calls_hour": p.calls_hour, "allowance": p.allowance, "finish_t": p.finish_t})
    return rows


def overview_section(services: Any, now: int) -> Dict[str, Any]:
    cat = services.catalog
    ready = bool(cat.ready)
    folders = folders_section(services)
    wanted = [f for f in folders if f["state"] in ("offline", "uploading", "scanning")]
    counts = totals(services)
    review = [f["mode"] for f in folders if f["review"]]  # any folder holding files for Review, whatever its state; counted, not named
    state = status(services)
    return {
        "status": state,
        "totals": counts,
        "library": {"ready": ready, "photos": cat.counts()["photos"] if ready else 0,
                    "changed_t": cat.changed_t if ready else 0, "full_read_t": cat.full_read_t if ready else 0},
        "estimate": estimate_section(services.estimate, counts["review"]),
        "computers": computers(services, now, state["kind"]),
        "shared": {"reachable": services.shared is not None, "path": str(services.shared) if services.shared else None,
                   "synced_t": services.peers_read_t if services.shared is not None and services.peers_fresh else None},
        "folders_summary": {"watched": sum(1 for f in folders if f["mode"] == "watched"),
                            "once": sum(1 for f in folders if f["mode"] == "once"),
                            "attention": [{"path": f["path"], "state": f["state"], "percent": f["percent"]}
                                          for f in wanted][:6],
                            "more": max(0, len(wanted) - 6),
                            "review": {"once": review.count("once"), "watched": review.count("watched")}},
        "findings": findings(services),
    }


def findings(services: Any) -> Dict[str, Any]:
    f = services.findings
    if f is None:
        return {}
    return {"clone": f.clone, "key_mismatch": len(f.key_mismatch), "duplicate_names": len(f.duplicate_names),
            "crowded": f.crowded}


# ---------------------------------------------------------------------------------------------------- folders


def folders_section(services: Any) -> List[Dict[str, Any]]:
    db = services.db
    offline = services.jobs.offline if services.jobs is not None else set()
    rows = db.con.execute(
        "SELECT id, path, mode, added_t, scan_t, completed_t, rescan_t, rescan_new, tags, tags_news FROM folders "
        "WHERE mode != ? ORDER BY mode, path", (MODE.REQUESTED,)
    ).fetchall()
    now = int(services.clock())
    jobs = services.jobs
    per: Dict[int, Dict[Tuple[int, int], int]] = {}
    for fid, st, reason, n in db.con.execute("SELECT folder_id, status, reason, sum(n) FROM totals GROUP BY 1,2,3"):
        per.setdefault(fid, {})[(st, reason)] = n
    out = []
    for fid, path, mode, added_t, scan_t, completed_t, rescan_t, rescan_new, tags_raw, news_raw in rows:
        c = per.get(fid, {})
        uploaded = sum(n for (st, _r), n in c.items() if st == STATUS.UPLOADED)
        on_flickr = sum(n for (st, r), n in c.items() if st == STATUS.SKIPPED and r in FLICKR_WAIT_REASONS)
        skipped = sum(n for (st, r), n in c.items() if st == STATUS.SKIPPED) - on_flickr
        review = sum(n for (st, _r), n in c.items() if st == STATUS.REVIEW)
        problems = sum(n for (st, _r), n in c.items() if st == STATUS.PROBLEM)
        waiting = sum(n for (st, _r), n in c.items() if st < STATUS.PROBLEM)
        total = uploaded + on_flickr + skipped + review + problems + waiting
        done = uploaded + on_flickr + skipped
        if fid in offline:
            state = "offline"
        elif scan_t is None:
            state = "scanning"
        elif mode == MODE.WATCHED:
            state = "online"
        elif waiting or problems:
            state = "uploading"
        elif review:
            state = "review"
        else:
            state = "completed"
        est = services.estimate
        left_s = est.folder_s.get(fid) if est is not None and state == "uploading" else None
        if left_s is not None and est.short:
            left_s *= est.duty or 1.0  # uploading time only, as the estimate card says it then (decision #302)
        out.append({"id": fid, "path": path, "mode": "watched" if mode == MODE.WATCHED else "once", "state": state,
                    "left_s": None if left_s is None else round(left_s),
                    "files": total, "uploaded": uploaded, "on_flickr": on_flickr, "skipped": skipped,
                    "review": review, "problems": problems, "waiting": waiting,
                    "percent": round(100 * done / total) if total else 0, "scan_t": scan_t,
                    "completed_t": completed_t, "rescan_t": rescan_t, "rescan_new": rescan_new,
                    "tags": scanner_mod.folder_tags(tags_raw) if mode == MODE.ONCE else [],
                    "tags_shared": bool(mode == MODE.ONCE and jobs is not None and jobs.tags_are_shared(fid)),
                    "tags_news": _tags_news(scanner_mod.folder_tags(tags_raw), news_raw, now),
                    "moved": _moved(db.get_state(f"moved:{fid}"), now),
                    "blocked": jobs.blocked.get(fid) if jobs is not None else None})
    return out


def _moved(raw: Optional[str], now: int) -> Optional[Dict[str, Any]]:
    """*Moved from J: to K:* (decision #239): where the folder was and is, and when; ``None`` after seven days."""
    try:
        v = json.loads(raw) if raw else None
        if isinstance(v, dict) and now - int(v["t"]) < scanner_mod.MOVED_DAYS * 86400:
            return {"from": str(v["from"]), "to": str(v["to"]), "t": int(v["t"])}
    except (ValueError, KeyError, TypeError):
        pass
    return None


def _tags_news(tags: List[str], raw: Optional[str], now: int) -> Optional[Dict[str, Any]]:
    """What another computer did to a folder's tags, for the marks on the Folders tab: the tags it added, the ones it
    removed (still shown, struck through), who and when. ``None`` when nothing is marked or the marks are old."""
    news = scanner_mod.read_news(raw)
    if news is None or now - news["t"] >= scanner_mod.TAGS_NEWS_DAYS * 86400:
        return None
    seen = news["seen"]
    added = [t for t in tags if t not in seen]
    removed = [t for t in seen if t not in tags]
    if not added and not removed:
        return None
    return {"by": news.get("by") or "another computer", "t": news["t"], "added": added, "removed": removed}


# ------------------------------------------------------------------------------------------------------ lists


def _flickr_url(nsid: Optional[str], flickr_id: Optional[int]) -> Optional[str]:
    if not flickr_id:
        return None
    return f"https://www.flickr.com/photos/{nsid or 'me'}/{int(flickr_id)}"


_HEIC = (".heic", ".heif")
_STILLS = (".heic", ".heif", ".jpg", ".jpeg")


def _upload_note(con: Any, dir_id: int, name: str) -> str:
    """A short note for a recent upload (decision #187). HEIC is always converted to JPEG at upload (PLAN.md), so it
    is said by the name. A ``.mov`` is called a Live Photo clip only when a still with the same name is beside it in
    the same folder (how a Live Photo pair looks on disk), which can be wrong for a video that shares a photo's name."""
    stem, dot, ext = name.rpartition(".")
    ext = dot + ext.lower()
    if ext in _HEIC:
        return "converted to JPEG"
    if ext == ".mov" and stem:
        wanted = [stem.lower() + e for e in _STILLS]
        if con.execute("SELECT 1 FROM files WHERE dir_id = ? AND lower(name) IN (%s) LIMIT 1" % ",".join("?" * len(wanted)),
                       [dir_id] + wanted).fetchone():
            return "Live Photo clip"
    return ""


def recent_uploads(services: Any) -> List[Dict[str, Any]]:
    con = services.db.con
    out = []
    for fid, name, folder, when, flickr_id, dir_id in con.execute(
            "SELECT f.id, f.name, fo.path, f.status_t, f.flickr_id, f.dir_id FROM files f JOIN dirs d ON d.id = f.dir_id "
            "JOIN folders fo ON fo.id = d.folder_id WHERE f.status = ? ORDER BY f.status_t DESC LIMIT ?",
            (STATUS.UPLOADED, RECENT_N)).fetchall():
        out.append({"id": fid, "name": name, "folder": folder, "t": when, "url": _flickr_url(services.nsid, flickr_id),
                    "note": _upload_note(con, dir_id, name)})
    return out


def problem_list(services: Any) -> Dict[str, Any]:
    con = services.db.con
    files = []
    for fid, name, folder, when, reason in con.execute(
            "SELECT f.id, f.name, fo.path, f.status_t, f.reason FROM files f JOIN dirs d ON d.id = f.dir_id "
            "JOIN folders fo ON fo.id = d.folder_id WHERE f.status = ? ORDER BY f.status_t DESC LIMIT ?",
            (STATUS.PROBLEM, PROBLEMS_N)):
        row = con.execute("SELECT detail FROM events WHERE file_id = ? ORDER BY id DESC LIMIT 1", (fid,)).fetchone()
        files.append({"id": fid, "name": name, "folder": folder, "t": when, "message": (row[0] if row else None) or "",
                      "interrupted": reason == REASON.INTERRUPTED})
    jobs = [{"name": k, "message": v} for k, v in services.engine.problems().items()]
    return {"files": files, "jobs": jobs}


def activity(services: Any) -> List[Dict[str, Any]]:
    out = []
    for t, level, code, detail in services.db.con.execute(
            "SELECT t, level, code, detail FROM events ORDER BY id DESC LIMIT ?", (ACTIVITY_N,)):
        label = EVENT.label(code) or "Event"
        out.append({"t": t, "level": LEVEL.label(level).lower(), "text": f"{label}: {detail}" if detail else label})
    return out


class ListsCache:
    """The three lists and the Drive-space note, read at most every ``ttl`` seconds however many tabs ask."""

    def __init__(self, ttl: float = LISTS_TTL_S):
        self.ttl = ttl
        self._lock = threading.Lock()
        self._at: Optional[float] = None
        self._value: Dict[str, Any] = {}

    def get(self, services: Any, now: float) -> Dict[str, Any]:
        with self._lock:
            if self._at is None or now - self._at >= self.ttl:
                self._value = {"recent": recent_uploads(services), "problems": problem_list(services),
                               "activity": activity(services), "space": drive_space_note(services, now)}
                self._at = now
            return self._value

    def expire(self) -> None:
        with self._lock:
            self._at = None


# ------------------------------------------------------------------------------------------------ skipped


_SKIP_UNION = (
    "SELECT f.id AS id, d.folder_id AS folder_id, CASE WHEN d.path = '' THEN f.name ELSE d.path || '/' || f.name END "
    "AS path, f.reason AS reason, f.how AS how, f.flickr_id AS flickr_id, f.peer AS peer, f.status_t AS t, "
    "f.size AS size, f.dup_id AS dup_id FROM files f JOIN dirs d ON d.id = f.dir_id WHERE f.status = %d AND f.reason IS NOT NULL "
    "UNION ALL SELECT -a.id, a.folder_id, a.path, a.reason, a.how, a.flickr_id, a.peer, a.t, a.size, NULL FROM skip_archive a"
) % STATUS.SKIPPED


def _skip_where(reason: Optional[int], folder: Optional[int], search: str) -> Tuple[str, list]:
    parts, args = [], []
    if reason:
        parts.append("s.reason = ?")
        args.append(reason)
    if folder:
        parts.append("s.folder_id = ?")
        args.append(folder)
    if search:
        like = "%" + search.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_") + "%"
        parts.append("(s.path LIKE ? ESCAPE '\\' OR fo.path LIKE ? ESCAPE '\\')")
        args += [like, like]
    return (" WHERE " + " AND ".join(parts)) if parts else "", args


_SKIP_FROM = f"FROM ({_SKIP_UNION}) s LEFT JOIN folders fo ON fo.id = s.folder_id"
_SKIP_COLS = "s.id, s.folder_id, s.path, s.reason, s.how, s.flickr_id, s.peer, s.t, s.size, s.dup_id"


def skip_counts(services: Any, folder: Optional[int] = None) -> Dict[int, int]:
    """Entries per reason, from the running counters and the archive (no scan of the file index)."""
    con = services.db.con
    counts: Dict[int, int] = {}
    q = "SELECT reason, sum(n) FROM totals WHERE status = ?" + (" AND folder_id = ?" if folder else "") + " GROUP BY 1"
    for reason, n in con.execute(q, (STATUS.SKIPPED,) + ((folder,) if folder else ())):
        if reason:
            counts[reason] = counts.get(reason, 0) + n
    q = "SELECT reason, count(*) FROM skip_archive" + (" WHERE folder_id = ?" if folder else "") + " GROUP BY 1"
    for reason, n in con.execute(q, (folder,) if folder else ()):
        counts[reason] = counts.get(reason, 0) + n
    return counts


#: How a match was found, in plain words (the Skipped tab's Detail and the CSV).
_HOW_TEXT = {HOW.exact: "Same file FlickrSync uploaded", HOW.strong: "Matched by date taken, dimensions and name",
             HOW.size: "Confirmed by identical file size", HOW.heic: "Matched by date taken + dimensions (HEIC)",
             HOW.video: "Matched by name + date (video)", HOW.review: "You chose it in Review"}
_WHY_TEXT = {WHY.SEVERAL: "Several photos on Flickr look like it",
             WHY.UNCONFIRMED: "Something on Flickr looks like it, but it couldn't be confirmed",
             WHY.TOMBSTONE: "It looks like something that was deleted from Flickr",
             WHY.TOO_MANY: "Too many on Flickr share its name or date to check them all"}


def _computer(services: Any, peer: Optional[str]) -> str:
    return next((p.hb.name for p in services.peer_info if p.id == peer), None) or "Another computer"


def _day(t: int, now: float) -> str:
    when = time.localtime(t)
    text = f"{time.strftime('%b', when)} {when.tm_mday}"
    return text if when.tm_year == time.localtime(now).tm_year else f"{text}, {when.tm_year}"


def _size_text(n: int) -> str:
    unit, name = (1 << 30, "GB") if n >= 1 << 30 else (1 << 20, "MB")
    tenths = -(-n * 10 // unit)  # rounded up, so a file just over a limit never reads as the limit itself
    return f"{tenths // 10}.{tenths % 10} {name}" if tenths % 10 else f"{tenths // 10} {name}"


def _full_path(services: Any, file_id: Optional[int]) -> str:
    row = services.db.con.execute(
        "SELECT o.path, d.path, f.name FROM files f JOIN dirs d ON d.id = f.dir_id JOIN folders o ON o.id = d.folder_id "
        "WHERE f.id = ?", (file_id,)).fetchone() if file_id else None
    return os.path.join(row[0], *[part for part in row[1].split("/") if part], row[2]) if row else ""


def _detail(services: Any, file_id: int, name: str, reason: int, how: Optional[int], flickr_id: Optional[int],
            peer: Optional[str], size: Optional[int], dup_id: Optional[int]) -> str:
    """The Detail column, built only from what is stored. A file that has left the disk may have less."""
    con = services.db.con
    ext = os.path.splitext(name)[1].lower()
    if reason == REASON.ON_FLICKR:
        return _HOW_TEXT.get(how, "")
    if reason == REASON.BY_OTHER:
        return _computer(services, peer) + " uploaded it"
    if reason == REASON.CLAIMED_BY_OTHER:
        return _computer(services, peer) + " is expected to upload it"
    if reason == REASON.LOCAL_COPY:
        other = _full_path(services, dup_id)
        return "Same as " + other if other else ""
    if reason == REASON.MARKED_SAME:
        row = con.execute("SELECT d.computer FROM files f JOIN decisions d ON d.sha1 = f.sha1 WHERE f.id = ?",
                          (file_id,)).fetchone()
        who = "You" if row is None or row[0] == services.me else _computer(services, row[0])
        got = con.execute("SELECT title FROM cat.photos WHERE id = ?", (flickr_id,)).fetchone()
        return f"{who} chose Flickr photo {got[0]}" if got and got[0] else f"{who} chose a Flickr photo"
    if reason == REASON.UNSUPPORTED:
        if ext in scanner_mod.RAW_EXTENSIONS:
            return f"RAW ({ext.upper()}): Flickr does not accept RAW files"
        return "Its contents aren't a photo or video Flickr accepts"
    if reason == REASON.TOO_LARGE and size:
        limits = scanner_mod.Limits.from_settings(services.settings)
        video = ext in scanner_mod.VIDEO_EXTENSIONS
        return (f"{_size_text(size)}, over the {_size_text(limits.video if video else limits.photo)} "
                f"{'video' if video else 'photo'} limit")
    if reason == REASON.EMPTY:
        return "0 bytes"
    if reason == REASON.TYPE_OFF:
        return ("Videos" if ext in scanner_mod.VIDEO_EXTENSIONS else "Photos") + " are turned off in Settings"
    if reason == REASON.DELETED:
        row = con.execute("SELECT deleted_t, source FROM cat.tombstones WHERE id = ?", (flickr_id,)).fetchone()
        gone = ""
        if row:
            day, source = _day(row[0], services.clock()), row[1] or ""
            gone = (f"Deleted by {source[4:]} on {day}" if source.startswith("app:")
                    else f"Found missing from Flickr on {day}") + " \u00b7 "
        return gone + ("never uploaded again unless you choose to" if gone else
                       "Never uploaded again unless you choose to")
    if reason == REASON.POSSIBLE_MATCH:
        row = con.execute("SELECT why FROM review WHERE file_id = ?", (file_id,)).fetchone()
        return _WHY_TEXT.get(row[0], "") if row else ""
    return ""


def _rows(services: Any, rows: List[tuple], folders: Dict[int, str]) -> List[Dict[str, Any]]:
    out = []
    for file_id, folder_id, path, reason, how, flickr_id, peer, t, size, dup_id in rows:
        name = path.rsplit("/", 1)[-1]
        folder, sub = folders.get(folder_id, ""), path[:-len(name)].rstrip("/").replace("/", os.sep)
        action = None  # only for a file still on disk (an archived entry has a negative id)
        if file_id > 0 and reason in review_mod.SKIP_DECIDABLE:
            action = "again" if reason == REASON.DELETED else "anyway"
        out.append({"id": file_id, "name": name, "folder": folder, "sub": sub,
                    "where": os.path.join(folder, sub) if sub else folder,
                    "reason": reason, "reason_text": REASON.label(reason),
                    "detail": _detail(services, file_id, name, reason, how, flickr_id, peer, size, dup_id),
                    "url": _flickr_url(services.nsid, flickr_id), "action": action, "t": t})
    return out


def _folder_names(services: Any) -> Dict[int, str]:
    return {fid: path for fid, path in services.db.con.execute("SELECT id, path FROM folders")}


def skipped_page(services: Any, *, reason: Optional[int] = None, folder: Optional[int] = None, search: str = "",
                 page: int = 1) -> Dict[str, Any]:
    """One page of the skip log, newest first. Paging stops at :data:`MAX_OFFSET` rows; narrow the filter or
    download the CSV to see further."""
    search = search.strip()[:100]
    page = max(1, page)
    offset = (page - 1) * PAGE_SIZE
    counts = skip_counts(services, folder)
    all_total = sum(counts.values())
    if search:
        where, args = _skip_where(reason, folder, search)
        total = services.db.con.execute(f"SELECT count(*) {_SKIP_FROM}{where}", args).fetchone()[0]
    else:
        total = counts.get(reason, 0) if reason else all_total
    capped = offset >= MAX_OFFSET
    rows: List[tuple] = []
    if not capped:
        where, args = _skip_where(reason, folder, search)
        rows = services.db.con.execute(
            f"SELECT {_SKIP_COLS} {_SKIP_FROM}{where} "
            "ORDER BY s.t DESC, s.id DESC LIMIT ? OFFSET ?", args + [PAGE_SIZE, offset]).fetchall()
    reasons = [{"reason": r, "text": REASON.label(r), "count": counts[r]} for r in SKIP_REASON_ORDER if counts.get(r)]
    return {"total": total, "all": all_total, "page": page, "page_size": PAGE_SIZE, "max_rows": MAX_OFFSET,
            "capped": capped, "reasons": reasons, "rows": _rows(services, rows, _folder_names(services)),
            "folders": [{"id": fid, "path": p} for fid, p in sorted(_folder_names(services).items(), key=lambda x: x[1])]}


#: Written last if the export stops with an error, so a cut-short file can't be taken for a whole one.
CSV_FAILURE_TAIL = "\r\n*** EXPORT INCOMPLETE: FlickrSync stopped part-way. Export again. ***\r\n".encode("utf-8")


def csv_safe(cell: Any) -> str:
    """A cell for a spreadsheet: text that starts like a formula (``=``, ``+``, ``-``, ``@``, tab or return) gets a
    leading ``'`` so Excel and others show it as text instead of running it (file names are not ours to trust)."""
    text = "" if cell is None else str(cell)
    return "'" + text if text[:1] in ("=", "+", "-", "@", "\t", "\r") else text


def skipped_csv(services: Any, *, reason: Optional[int] = None, folder: Optional[int] = None, search: str = ""
                ) -> Iterator[bytes]:
    """The skip log as CSV in pieces of ``CSV_CHUNK`` rows (never the whole log in memory)."""
    import csv
    import io
    import time

    def fmt(t: Optional[int]) -> str:
        return time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(t)) if t else ""

    def encode(rows: List[List[str]]) -> bytes:
        buf = io.StringIO()
        csv.writer(buf, lineterminator="\r\n").writerows([[csv_safe(c) for c in row] for row in rows])
        return buf.getvalue().encode("utf-8")

    yield b"\xef\xbb\xbf" + encode([["File", "Folder", "Subfolder", "Reason", "Detail", "On Flickr", "When"]])
    folders = _folder_names(services)
    where, args = _skip_where(reason, folder, search.strip()[:100])
    last: Optional[Tuple[int, int]] = None
    while True:  # keyset paging: stable and cheap however long the log is (``t`` is NOT NULL in both tables)
        extra = ""
        a = list(args)
        if last is not None:
            extra = (" AND " if where else " WHERE ") + "(s.t < ? OR (s.t = ? AND s.id < ?))"
            a += [last[0], last[0], last[1]]
        rows = services.db.con.execute(
            f"SELECT {_SKIP_COLS} {_SKIP_FROM}{where}{extra} "
            "ORDER BY s.t DESC, s.id DESC LIMIT ?", a + [CSV_CHUNK]).fetchall()
        if not rows:
            return
        out = []
        for r in _rows(services, rows, folders):
            out.append([r["name"], r["folder"], r["sub"], r["reason_text"], r["detail"], r["url"] or "", fmt(r["t"])])
        yield encode(out)
        last = (rows[-1][7], rows[-1][0])


# --------------------------------------------------------------------------------------------------- all


def lists_cache(services: Any) -> ListsCache:
    cache = getattr(services, "lists", None)
    if cache is None:
        cache = services.lists = ListsCache()
    return cache



def all_sections(services: Any, now: Optional[float] = None) -> Dict[str, Any]:
    t = services.clock() if now is None else now
    return {"app": app_section(services), "resources": resources_section(services), "overview": overview_section(services, int(t)),
            "folders": folders_section(services), "requests": services.local_api.requests.section(),
            "drives": services.suggestions.rows, "lists": lists_cache(services).get(services, t)}
