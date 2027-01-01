"""The engine's jobs: which module's method runs when (PLAN.md -> *Engine scheduling*, build step 8d-2, decision #93).

``Jobs(services).install()`` adds every job to ``services.engine``, in the four groups:

* **watcher**: quick scans and first scans (``scan``), full scans (``scan-full``, heavy).
* **catalog**: the first library read, the 5-minute refresh, the weekly re-read (heavy, one computer, by claim),
  snapshots, the other apps' folders, backups, the weekly Drive copy and the Drive-space check.
* **shared**: heartbeat and the other computers' heartbeats, ledgers, claims, shared settings, the 10-second ledger
  flush, the time estimate and the activity clock.
* **uploader**: matching and hashing, hashing files in Review, claiming and settling, recovering interrupted
  uploads, housekeeping. The upload workers run :meth:`RealServices.upload_step`.

Nothing here decides a pause reason (8d-3); a job that should not run while uploads are paused is ``pausable``.
Every job reads what it needs from the services *when it runs*, so ``RealServices.rewire()`` can replace the
objects without the jobs noticing. Nothing here calls Flickr except through ``services.client``, whose allowlist is
fixed, and every API call is counted for the hourly budget.
"""
from __future__ import annotations

import json
import os
import sqlite3
import threading
import time
from pathlib import Path
from typing import Dict, List, Optional, Set

from cedarwoodcommon import power, volumes
from flickrcommon import exchange
from flickrsync import budget, log, scanner, stats
from flickrsync import catalog as catalog_mod
from flickrsync import db as db_mod
from flickrsync import drives as drives_mod
from flickrsync import shared as shared_mod
from flickrsync import snapshots as snapshots_mod
from flickrsync import suggestions
from flickrsync.db import MODE, REASON, STATUS, WORKING_MAX
from flickrsync.engine import AGAIN, Job, hash_review

_LOG = log.get("jobs")
MB = 1024 * 1024

# --- how often each job looks (seconds); every job also has its own "is it due" test, so these are cheap checks
SCAN_EVERY = 30
WATCHDOG_EVERY = 60.0
LONG_JOB_S = 300  #: a job that has run this long is written to the log once, with where it is
FIRST_SCAN_WAIT_S = 120  #: a folder waiting this long for its first scan is written to the log once
WATCH_ONCE_S = 60  #: an upload-once folder with files waiting has its drive looked at this often (decision #237)
FULL_SCAN_EVERY = 300
FULL_SCAN_AFTER_S = 6 * 3600  #: a watched folder is read in full this often (and when its drive comes back)
LIBRARY_EVERY = 60
REREAD_EVERY = 120
REREAD_HOLD_S = 3600  #: after losing the claim, or a read that did not finish, wait this long
SNAPSHOT_IMPORT_EVERY = 900
SNAPSHOT_WRITE_EVERY = 3600
APPS_EVERY = 60
BACKUP_EVERY = 600
DRIVE_BACKUP_EVERY = 3600
DRIVE_SPACE_EVERY = 6 * 3600
DRIVES_EVERY = 600
KNOWN_DRIVES_EVERY = 15
PAUSES_EVERY = 15
RECOVERY_EVERY = 30
HEARTBEAT_EVERY = 30
LEDGERS_EVERY = 60
CLAIM_CLEAN_EVERY = 600
SETTINGS_EVERY = 120
FLUSH_EVERY = 10
ESTIMATE_EVERY = 300
ACTIVITY_EVERY = 30
CHECK_EVERY = 10
CHECK_LIMIT = 200
REVIEW_HASH_EVERY = 60
MATCH_HASH_EVERY = 120  #: fingerprinting files that matched Flickr (decision #211)
CLAIM_EVERY = 10
RECOVER_EVERY = 120
HOUSEKEEPING_EVERY = 3600
IDLE_HOUSEKEEPING_EVERY = 1800
HOUSEKEEPING_KEY = "housekeeping_t"
HOUSEKEEPING_GAP_S = 22 * 3600
UNREACHABLE = "The shared Google Drive folder can't be written to right now."
CLONE = "Another computer is using this computer's ID (a copied FlickrSync data folder). Close one of them, then restart this one."
SECONDS_PER_DAY = 86400


class Jobs:
    def __init__(self, services) -> None:
        self.svc = services
        self.engine = services.engine
        self.db = services.db
        self.settings = services.settings
        self.catalog = services.catalog
        self.offline: Set[int] = set()  #: folders whose last scan found the drive missing
        self.rescan_requests: Set[int] = set()  #: upload-once folders the user asked to rescan (the scan job does it)
        self.full_requests: Set[int] = set()  #: ... and the ones that asked for **Full rescan** (every subfolder is listed)
        self._rescan_lock = threading.Lock()  #: the dashboard thread adds requests, the scan job removes them
        self.pending_full: Set[int] = set()  #: folders whose drive came back: scanned in full soon
        self._tried: Dict[int, float] = {}  #: folder -> when we last tried to scan it (a missing drive isn't retried each tick)
        self._last_full: Dict[int, float] = {}  #: folder -> when it was last read in full (this run)
        self._limits: Optional[tuple] = None
        self._uncertain: Optional[str] = None
        self._claim_t: Optional[int] = None  #: when we claimed the weekly re-read
        self._hold_until = 0  #: no weekly re-read attempt before this time
        self.library_error: Optional[str] = None  #: why the first library read last failed (Setup step 7)
        self._decisions_changed = True
        self._last_clean = 0
        self._pauses: Dict[str, Optional[str]] = {}
        self._cloned = False  #: another machine used our ID since FlickrSync started
        self.unplugged: Set[str] = set()  #: volume IDs whose drive has just gone: their file list is written once more
        self._prefilled: Set[int] = set()  #: folders whose shared file list has been looked at this run
        self._drive_cache: Dict[int, tuple] = {}  #: folder -> (volume ID, label, path from the volume root) while online
        self._long_logged: Set[str] = set()  #: jobs already logged as running long (until they end)
        self._wait_logged: Set[int] = set()  #: folders already logged as waiting for a first scan
        self._looked: Dict[int, float] = {}  #: upload-once folder -> when its drive was last looked at (one number each)
        self._root_ids: Dict[str, Optional[str]] = {}  #: drive root -> its volume ID (None: two drives share one ID); read once for each root
        self.blocked: Dict[int, str] = {}  #: folder -> the path its drive is at now, when another folder already has it

    # ------------------------------------------------------------------------------------------------ install

    def install(self) -> None:
        e = self.engine.add
        svc = self.svc
        ready_lib = lambda: svc.client is not None and self.catalog.ready  # noqa: E731
        shared_ok = lambda: svc.shared is not None  # noqa: E731
        lib_ready = lambda: self.catalog.ready  # noqa: E731

        e("watcher", Job("scan", self.scan, SCAN_EVERY))
        e("watcher", Job("scan-full", self.scan_full, FULL_SCAN_EVERY, heavy=True))

        e("catalog", Job("library-first", self.library_first, LIBRARY_EVERY,
                         ready=lambda: svc.client is not None and not self.catalog.ready))
        e("catalog", Job("library-refresh", self.library_refresh, LIBRARY_EVERY, ready=ready_lib))
        e("catalog", Job("library-reread", self.library_reread, REREAD_EVERY, ready=ready_lib, heavy=True))
        e("catalog", Job("snapshot-import", self.snapshot_import, SNAPSHOT_IMPORT_EVERY,
                         ready=lambda: svc.snapshots is not None and bool(svc.nsid)))
        e("catalog", Job("snapshot-write", self.snapshot_write, SNAPSHOT_WRITE_EVERY, heavy=True,
                         ready=lambda: svc.snapshots is not None and bool(svc.nsid) and self.catalog.ready))
        e("catalog", Job("other-apps", self.other_apps, APPS_EVERY, ready=lib_ready))
        e("catalog", Job("backup", self.backup, BACKUP_EVERY, heavy=True))
        e("catalog", Job("drive-backup", self.drive_backup, DRIVE_BACKUP_EVERY, heavy=True,
                         ready=lambda: svc.drive_folder is not None))
        e("catalog", Job("drives", self.drives, DRIVES_EVERY,
                         ready=lambda: svc.shared is not None and svc.drive_folder is not None))
        e("catalog", Job("drive-space", self.drive_space, DRIVE_SPACE_EVERY,
                         ready=lambda: svc.drive_folder is not None))

        e("shared", Job("heartbeat", self.heartbeat, HEARTBEAT_EVERY, ready=shared_ok))
        e("shared", Job("ledgers", self.ledgers, LEDGERS_EVERY, ready=shared_ok))
        e("shared", Job("shared-settings", self.shared_settings, SETTINGS_EVERY, ready=shared_ok))
        e("shared", Job("flush-ledger", self.flush_ledger, FLUSH_EVERY))
        e("shared", Job("pause-check", self.pause_check, PAUSES_EVERY))
        self.engine.watchdog = self.watchdog  # a thread of its own, so a stuck job anywhere cannot stop it
        self.engine.watchdog_every = WATCHDOG_EVERY
        e("shared", Job("estimate", self.estimate, ESTIMATE_EVERY))
        e("shared", Job("activity", self.activity, ACTIVITY_EVERY))
        e("shared", Job("known-drives", self.known_drives, KNOWN_DRIVES_EVERY, ready=shared_ok))

        e("uploader", Job("check", self.check, CHECK_EVERY, ready=lib_ready, heavy=True))
        e("uploader", Job("review-hash", self.review_hash, REVIEW_HASH_EVERY, ready=lib_ready, heavy=True))
        e("uploader", Job("match-hash", self.match_hash, MATCH_HASH_EVERY, ready=lib_ready, heavy=True))
        e("uploader", Job("claim", self.claim, CLAIM_EVERY,  # while paused it still releases claims (#160)
                          ready=lambda: svc.uploader is not None and self.catalog.ready))
        e("uploader", Job("recover", self.recover, RECOVER_EVERY,
                          ready=lambda: svc.uploader is not None and svc.client is not None and self.catalog.ready))
        e("uploader", Job("recovery", self.recovery, RECOVERY_EVERY,
                          ready=lambda: svc.recovery is not None and bool(svc.recovery.pending)))
        e("uploader", Job("housekeeping", self.housekeeping, HOUSEKEEPING_EVERY, heavy=True))
        e("uploader", Job("idle-housekeeping", self.idle_housekeeping, IDLE_HOUSEKEEPING_EVERY))

    # ---------------------------------------------------------------------------------------------- helpers

    def _pause(self, key: str, reason: Optional[str]) -> None:
        """Set or clear one pause reason, waking the engine only when it changes."""
        if self._pauses.get(key) != reason:
            self._pauses[key] = reason
            self.engine.set_pause(key, reason)

    def stopping(self) -> bool:
        return self.engine.stopping

    def gate(self) -> None:
        """Called before each Flickr page of a library read: wait while this computer's hourly allowance is used up."""
        svc = self.svc
        while True:
            now = int(svc.clock())
            if budget.calls_left(svc.allowance(now), svc.calls_hour(now)) > 0:
                return
            if self.engine.sleep(1.0):
                raise catalog_mod.Stopped()

    def forget_folder(self, fid: int) -> None:
        """A folder was removed. Its number may be used again by the next one."""
        self.offline.discard(fid)
        self._prefilled.discard(fid)
        self._drive_cache.pop(fid, None)
        self._looked.pop(fid, None)
        self.blocked.pop(fid, None)
        self.pending_full.discard(fid)
        self.db.con.execute("DELETE FROM state WHERE key = ?", (f"moved:{fid}",))

    def online_folders(self) -> List[int]:
        return [r[0] for r in self.db.con.execute("SELECT id FROM folders") if r[0] not in self.offline]

    def _has_work(self) -> bool:
        return self.db.con.execute(
            "SELECT 1 FROM files WHERE status <= ? LIMIT 1", (WORKING_MAX,)).fetchone() is not None

    def _blocked(self) -> bool:
        """Flickr stopped the uploads (login, upload limit)."""
        up = self.svc.uploader
        return up is not None and up.block is not None

    def _count(self, status: int) -> int:
        return self.db.con.execute("SELECT count(*) FROM files WHERE status = ?", (status,)).fetchone()[0]

    def limits(self) -> scanner.Limits:
        get = self.settings.get
        return scanner.Limits(photo=int(get("max_photo_mb")) * MB, video=int(get("max_video_mb")) * MB,
                              photos=bool(get("upload_photos")), videos=bool(get("upload_videos")))

    # ------------------------------------------------------------------------------------------------ watcher

    def _interval(self, path: str) -> float:
        minutes = self.settings.get("external_rescan_min") if self.svc.is_removable(path) \
            else self.settings.get("scan_min")
        return float(minutes) * 60

    def request_rescan(self, fid: int, full: bool = False) -> None:
        """"Rescan for new files" (only subfolders whose time changed are listed) or **Full rescan** (all of them) on an
        upload-once folder: done by the next run of the scan job."""
        with self._rescan_lock:
            self.rescan_requests.add(fid)
            if full:
                self.full_requests.add(fid)
        self._tried.pop(fid, None)  # the first try is at once; an offline drive is then tried at the usual interval
        self._looked.pop(fid, None)  # an offline drive is looked at once, on any letter
        self.engine.make_due("scan")

    def _scan(self, fid: int, now: int, *, full: bool, rescan: bool = False) -> Optional[scanner.ScanResult]:
        self._tried[fid] = now
        first = self.db.con.execute("SELECT scan_t FROM folders WHERE id = ?", (fid,)).fetchone()
        loud = full or rescan or first is None or first[0] is None  # a quick rescan of a watched folder is not logged
        t0 = time.monotonic()
        if loud:
            _LOG.info("scan of folder %s starts (%s)", fid, "rescan" if rescan else "full" if full else "first")
        self._prefill(fid, now)
        res = scanner.scan_folder(self.db, fid, full=full, now=now, limits=self.limits(), rescan=rescan,
                                  should_stop=self.stopping)
        if loud or time.monotonic() - t0 > 10:
            _LOG.info("scan of folder %s ends: %s, %d new, %d changed, %d removed, %d folders listed, %.1f s", fid,
                      res.status, res.new, res.changed, res.removed, res.dirs_listed, time.monotonic() - t0)
        was_offline = fid in self.offline
        if res.status == "offline":
            if not was_offline:
                self._mark_offline(fid)
        elif res.status == "ok":
            if was_offline:
                self.offline.discard(fid)
                self.pending_full.add(fid)  # a drive that came back is read in full
                self.engine.make_due("estimate")
                self.engine.make_due("scan-full")
            if res.full:
                self._last_full[fid] = now
            prefilled = self.db.con.execute("DELETE FROM state WHERE key = ?", (f"prefill:{fid}",)).rowcount
            if res.new or res.changed or res.removed or prefilled:
                self.engine.wake("uploader")
        return res

    def _mark_offline(self, fid: int) -> None:
        self.offline.add(fid)
        vol = self.db.con.execute("SELECT vol FROM folders WHERE id = ?", (fid,)).fetchone()
        if vol and vol[0] and fid in self._drive_cache:
            self.unplugged.add(vol[0])
        self.engine.make_due("estimate")
        self.engine.make_due("drives")

    def recheck_drives(self) -> None:
        """"Resume uploads": every upload-once drive is looked at again at once."""
        self._looked.clear()
        self.engine.make_due("scan")

    def _waiting(self, fid: int) -> bool:
        return self.db.con.execute(
            "SELECT 1 FROM files f JOIN dirs d ON d.id = f.dir_id WHERE d.folder_id = ? AND f.status <= ? LIMIT 1",
            (fid, WORKING_MAX)).fetchone() is not None

    def _drive_here(self, path: str, vol: Optional[str], check_id: bool) -> bool:
        """Does the folder's drive answer? Reads only the root of the drive, never a file list. A drive back at the old
        letter must also be the same drive (another one may have taken the letter)."""
        try:
            if not os.path.isdir(path):
                return False
        except OSError:
            return False
        if check_id and vol:
            info = volumes.volume_for_path(path)
            if info is not None and info.id and info.id != vol:
                return False
        return True

    def _mount_of(self, vol: str, cache: Dict[str, Optional[str]]) -> Optional[str]:
        """The root of the connected drive with this volume ID, or None (also when two drives share the ID). The roots
        are listed without reading from any drive; a root's ID is read once, when it first appears, so a drive that is
        asleep is not woken every minute. The answer is built once for each pass of the scan job."""
        if "" not in cache:
            roots = volumes.mount_roots()
            for gone in [r for r in self._root_ids if r not in roots]:
                del self._root_ids[gone]
            for root in roots:
                if root not in self._root_ids:
                    info = volumes.volume_for_path(root)
                    self._root_ids[root] = info.id if info is not None and info.id else ""
            seen: Dict[str, Optional[str]] = {}
            for root, vid in self._root_ids.items():
                if vid:
                    seen[vid] = None if vid in seen else root
            cache.update(seen)
            cache[""] = None  # built: not looked up again this pass
        return cache.get(vol)

    @staticmethod
    def _root_of(path: str) -> str:
        """The drive root a path starts with ('J:\\'); a drive mounted under a folder is not followed."""
        return Path(path).anchor

    def _follow(self, fid: int, path: str, vol: Optional[str], cache: Dict[str, Optional[str]], now: int) -> bool:
        """A folder whose drive is now under another letter follows it (decision #239, reversing #196). Only the folder's
        own path changes: its files are stored relative to it. Nothing is changed if another folder has the new path."""
        if not vol:
            return False
        old_root = self._root_of(path)
        new_root = self._mount_of(vol, cache)
        if not old_root or not new_root or os.path.normcase(new_root) == os.path.normcase(old_root):
            return False
        new_path = os.path.join(new_root, path[len(old_root):]) if path[len(old_root):] else new_root
        try:
            if not os.path.isdir(new_path):
                return False
        except OSError:
            return False
        try:
            with drives_mod.WRITE_LOCK:
                nc = os.path.normcase
                if any(scanner._inside(nc(new_path), nc(r[0])) or scanner._inside(nc(r[0]), nc(new_path))
                       for r in self.db.con.execute("SELECT path FROM folders WHERE id != ?", (fid,))):
                    raise sqlite3.IntegrityError("already added, or nested")
                if self.db.con.execute("UPDATE folders SET path = ? WHERE id = ?", (new_path, fid)).rowcount != 1:
                    return False  # removed meanwhile
                self.db.set_state(f"moved:{fid}", json.dumps({"from": path, "to": new_path, "t": now}))
        except sqlite3.IntegrityError:
            self.blocked[fid] = new_path
            return False
        self.blocked.pop(fid, None)
        self._drive_cache.pop(fid, None)
        _LOG.info("folder %s follows its drive %s to a new place", fid, vol)
        self.engine.make_due("drives")
        self.engine.make_due("known-drives")
        return True

    def _watch_once(self, fid: int, path: str, vol: Optional[str], now: int, cache: Dict[str, Optional[str]],
                    *, rescan: bool = False) -> None:
        """An upload-once folder with files waiting: its drive is looked at about once a minute, so it shows Offline soon
        after it is unplugged and goes online (with a full read) soon after it is back, on any letter. Nothing is
        looked at while nothing waits, so an idle drive can sleep (decision #237)."""
        if now - self._looked.get(fid, 0) < WATCH_ONCE_S:
            return
        was_offline = fid in self.offline
        if not was_offline and not self._waiting(fid):
            return
        self._looked[fid] = now
        here = self._drive_here(path, vol, True)  # also an online folder: another disk may have taken the letter
        if not here and self._follow(fid, path, vol, cache, now):
            here = True
            path = self.db.con.execute("SELECT path FROM folders WHERE id = ?", (fid,)).fetchone()[0]
        if here:
            self.blocked.pop(fid, None)
            if was_offline:
                self._scan(fid, now, full=True, rescan=rescan)  # goes online, uploads resume, the folder is read in full
                self.pending_full.discard(fid)
        elif not was_offline:
            self._mark_offline(fid)

    def _prefill(self, fid: int, now: int) -> None:
        """Before the first scan of a folder on an external drive, take the file list another computer made of it, so
        only what differs is read. Any trouble with the list just means a normal scan."""
        svc = self.svc
        row = self.db.con.execute("SELECT path, vol, scan_t FROM folders WHERE id = ?", (fid,)).fetchone()
        if row is None or row[2] is not None or not row[1] or svc.drive_folder is None or fid in self._prefilled:
            return
        path, vol, _scan_t = row
        info = svc.volume_for(path)
        if info is None or not info.removable or info.id != vol:
            return
        try:
            subdirs, found, unreadable, _errors = scanner._list_dir(path)
            if not (subdirs or found or unreadable):
                return  # listed files in a folder with none would make the scan take the drive for unplugged
            indexes = drives_mod.DriveIndexes(svc.drive_folder, svc.me, svc.work)
            newest = indexes.newest(vol)
            if newest is None:
                return
            self._prefilled.add(fid)
            self.db.set_state(f"prefill:{fid}", "1")  # not matched until the scan has checked sizes and times
            with indexes.open(newest) as con:
                drives_mod.prefill(self.db, fid, volumes.path_on_volume(path, info.mount), con, now, self.limits())
        except (OSError, ValueError, sqlite3.Error) as exc:
            _LOG.info("the shared file list of drive %s is not used: %s", vol, exc)

    def known_drives(self, now: int):
        self.svc.suggestions.refresh(now)

    def _sync_limits(self, now: int) -> None:
        key = tuple(self.limits().__dict__.values())
        if self._limits is not None and key != self._limits:
            scanner.apply_size_limits(self.db, self.limits(), now)
            self.engine.wake("uploader")
        self._limits = key

    def scan(self, now: int):
        """First scans and quick rescans. An upload-once folder is scanned only the first time."""
        self._sync_limits(now)
        cache: Dict[str, Optional[str]] = {}
        for fid, path, mode, scan_t, vol in self.db.con.execute(
                "SELECT id, path, mode, scan_t, vol FROM folders ORDER BY id").fetchall():
            if self.stopping():
                break
            if mode == MODE.REQUESTED:  # files other apps asked for: nothing lists the drive (decision #180)
                self._requested_online(fid, path)
                continue
            with self._rescan_lock:
                requested = fid in self.rescan_requests
            if requested:
                if mode != MODE.ONCE:
                    self._drop_rescan(fid)
                elif fid in self.offline:
                    # the button only checks the drive (on any letter); the rescan follows if the drive is there
                    self._watch_once(fid, path, vol, now, cache, rescan=True)
                    if fid in self.offline:
                        continue  # the request is kept
                    self._drop_rescan(fid)
                    continue  # the full read of a drive that came back is the rescan
                elif now - self._tried.get(fid, 0) >= self._interval(path) or fid not in self._tried:
                    # a quick rescan lists the subfolders whose time changed; Full rescan lists every one
                    res = self._scan(fid, now, full=fid in self.full_requests, rescan=True)
                    if res is not None and res.status == "ok":  # an offline drive or a stopped scan keeps the request
                        self._drop_rescan(fid)
                    continue
                else:
                    continue
            if scan_t is not None and mode == MODE.ONCE:
                self._watch_once(fid, path, vol, now, cache)
                continue
            last = max(scan_t or 0, self._tried.get(fid, 0))  # a drive that isn't there is not tried every tick
            if last and now - last < self._interval(path):
                continue
            self._scan(fid, now, full=False)
        self.mark_completed(now)

    def _requested_online(self, fid: int, path: str) -> None:
        """The hidden folder of requested files is never scanned, so its drive is looked at here, and only while some of
        its files are waiting (a drive with nothing to do is left to sleep): it is offline while the drive isn't there."""
        waiting = self.db.con.execute(
            "SELECT 1 FROM files f JOIN dirs d ON d.id = f.dir_id WHERE d.folder_id = ? AND f.status <= ? LIMIT 1",
            (fid, WORKING_MAX)).fetchone()
        here = True if waiting is None else os.path.isdir(path)
        if here and fid in self.offline:
            self.offline.discard(fid)
            self.engine.make_due("estimate")
            self.engine.wake("uploader")
        elif not here and fid not in self.offline:
            self.offline.add(fid)
            self.engine.make_due("estimate")

    def _drop_rescan(self, fid: int) -> None:
        with self._rescan_lock:
            self.rescan_requests.discard(fid)
            self.full_requests.discard(fid)

    def mark_completed(self, now: int) -> None:
        """An upload-once folder that has been scanned and has nothing left to do or to review is *Completed*; the
        date is kept (the Folders tab shows it, and the known-drives list shares it). A file left to another computer
        is not done yet: it may come back (decision #160)."""
        self.db.con.execute(
            "UPDATE folders SET completed_t = ? WHERE mode = ? AND completed_t IS NULL AND scan_t IS NOT NULL "
            "AND NOT EXISTS (SELECT 1 FROM files f JOIN dirs d ON d.id = f.dir_id WHERE d.folder_id = folders.id "
            "AND (f.status <= ? OR f.status = ? OR (f.status = ? AND f.reason = ?)))",
            (now, MODE.ONCE, WORKING_MAX, STATUS.REVIEW, STATUS.SKIPPED, REASON.CLAIMED_BY_OTHER))

    def scan_full(self, now: int):
        """Full rescans of watched folders every 6 hours, and of a folder whose drive has just come back."""
        for fid, path, mode, scan_t in self.db.con.execute("SELECT id, path, mode, scan_t FROM folders ORDER BY id").fetchall():
            if self.stopping():
                break
            if mode != MODE.WATCHED or scan_t is None or fid in self.offline:
                continue
            last = self._last_full.setdefault(fid, float(now))  # not at every start-up: a drive may be asleep
            if fid in self.pending_full or now - last >= FULL_SCAN_AFTER_S:
                self.pending_full.discard(fid)
                self._scan(fid, now, full=True)

    # ------------------------------------------------------------------------------------------------ catalog

    def library_first(self, now: int):
        """No library list yet: take the newest snapshot if there is one, else read the whole library."""
        svc = self.svc
        if svc.snapshots is not None and svc.nsid:
            self._import_snapshot(now)
        self.library_error = None
        generation, client = self.catalog.generation, svc.client  # in this order (Catalog.abandon)
        if self.catalog.ready or client is None:
            return
        try:
            res = self.catalog.read_all(client, now, gate=self.gate, stop=self.stopping,
                                        generation=generation, account=svc.nsid)
        except catalog_mod.Stopped:
            return None if self.stopping() else AGAIN  # another login: don't wait for the next turn
        except Exception as exc:  # the engine backs off and logs it; Setup step 7 says why
            from flickrsync import setupflickr
            self.library_error = setupflickr.read_failure(exc)
            raise
        if res.complete:
            self.engine.make_due("snapshot-write")
            self.engine.wake("uploader")

    def library_refresh(self, now: int):
        generation, client = self.catalog.generation, self.svc.client
        if not self.catalog.refresh_due(now) or client is None:
            return
        try:
            self.catalog.refresh(client, now, gate=self.gate, stop=self.stopping,
                                 generation=generation, account=self.svc.nsid)
        except catalog_mod.Stopped:
            return
        self.engine.wake("uploader")

    def library_reread(self, now: int):
        """The weekly full read. One computer does it: the earliest claim of ``catalog-reread`` wins, and the
        others import the snapshot it writes."""
        svc = self.svc
        interval = int(self.settings.get("reread_days")) * SECONDS_PER_DAY

        def current() -> bool:  # read lately, and every photo's secret is known (decision #108)
            return now - self.catalog.full_read_t < interval and not self.catalog.secrets_pending

        if current():
            self._claim_t = None
            return
        if now < self._hold_until or svc.client is None:
            return
        if svc.snapshots is not None and svc.nsid:
            self._import_snapshot(now)  # another computer may have done it already
            if current():
                return
        claims = svc.claims
        if claims is not None:
            if self._claim_t is None:
                claims.claim([shared_mod.CATALOG_REREAD], now)
                self._claim_t = now
                return
            if now - self._claim_t < int(self.settings.get("claim_wait_min")) * 60:
                return
            won = claims.resolve({shared_mod.CATALOG_REREAD: self._claim_t})[shared_mod.CATALOG_REREAD] is None
            self._claim_t = None
            if not won:
                self._hold_until = now + REREAD_HOLD_S
                return
        generation, client = self.catalog.generation, svc.client
        if client is None:
            return
        try:
            res = self.catalog.read_all(client, now, gate=self.gate, stop=self.stopping,
                                        generation=generation, account=svc.nsid)
        except catalog_mod.Stopped:
            return
        if not res.complete or res.suspicious:
            self._hold_until = now + REREAD_HOLD_S
            return
        self.engine.make_due("snapshot-write")

    def _import_snapshot(self, now: int) -> None:
        svc = self.svc
        generation = self.catalog.generation
        snaps, nsid = svc.snapshots, svc.nsid  # a rewire may replace them while this runs: use one copy
        if snaps is None or not nsid:
            return
        try:
            result, marker = snaps.import_newest(nsid, now, self.db.get_state(snapshots_mod.IMPORTED_KEY),
                                                generation)
            snaps.drop_superseded(nsid)
        except catalog_mod.Stopped:
            return
        except exchange.SnapshotError as exc:
            if exc.newer:
                svc.note_newer_format("snapshot")
            else:
                _LOG.warning("a shared snapshot could not be used: %s", exc)
            return
        if marker is not None and marker != self.db.get_state(snapshots_mod.IMPORTED_KEY):
            self.db.set_state(snapshots_mod.IMPORTED_KEY, marker)
        if result is not None:
            self.engine.wake("uploader")

    def snapshot_import(self, now: int):
        self._import_snapshot(now)

    def snapshot_write(self, now: int):
        snaps, nsid = self.svc.snapshots, self.svc.nsid
        if snaps is not None and nsid:
            snaps.write(nsid, now)

    def other_apps(self, now: int):
        remote, local = self.svc.remote_apps, self.svc.local_apps
        if remote is not None and remote.due(now):
            remote.poll(now)
        if local is not None and local.due(now):
            local.poll(now)

    def shared_changed(self) -> None:
        """The services were rewired (a new login or Drive location): what the old shared folder said no longer holds."""
        self._pause("unreachable", None)

    def backup(self, now: int):
        svc = self.svc
        svc.backups.run_scheduled(now, lambda since: self.engine.heavy_ok(since))
        if svc.backups.test_due(now):
            svc.backups.test_restore(now)

    def drive_backup(self, now: int):
        self.svc.drive_backups.run_scheduled(now, lambda since: self.engine.heavy_ok(since))

    def drive_space(self, now: int):
        self.svc.drive_space.check(now)
        self.svc._refresh_pauses()

    def drives(self, now: int):
        """Tell the other computers about external drives: which drives and folders this computer knows (small, on
        change only) and each drive's file list (weekly, once more when it is unplugged, and only if no other
        computer's copy is newer)."""
        svc = self.svc
        known = drives_mod.KnownDrives(svc.shared, svc.me)
        indexes = drives_mod.DriveIndexes(svc.drive_folder, svc.me, svc.work)
        rows = self.db.con.execute(
            "SELECT id, path, vol, mode, completed_t, rescan_t, rescan_new, tags, tags_t FROM folders "
            f"WHERE vol IS NOT NULL AND mode != {MODE.REQUESTED}").fetchall()
        for fid, path, vol, mode, completed_t, rescan_t, rescan_new, _tags, _tags_t in rows:
            if not svc.is_removable(path):
                continue
            if fid not in self.offline:  # only a drive that is there is asked (an asleep one is left alone)
                info = svc.volume_for(path)
                if info is not None:
                    try:
                        rel = volumes.path_on_volume(path, info.mount)
                        self._drive_cache[fid] = (vol, info.label, rel)
                        if info.id == vol:
                            suggestions.remember(self.db, fid, rel)
                    except ValueError:
                        pass
        by_vol: Dict[str, Dict[int, tuple]] = {}
        for fid, path, vol, mode, completed_t, rescan_t, rescan_new, tags, tags_t in rows:
            cached = self._drive_cache.get(fid)
            if cached is None or cached[0] != vol:
                continue
            by_vol.setdefault(vol, {})[fid] = (cached[1], cached[2], mode, completed_t, rescan_t, rescan_new, tags,
                                               tags_t)
        for vol, folders in by_vol.items():
            try:
                label = next(iter(folders.values()))[0]
                known.note_drive(vol, label, now)
                mine = known.mine().get(vol)
                theirs_here = known.others().get(vol)
                for fid, (label_, rel, mode, completed_t, rescan_t, rescan_new, tags_raw, tags_t) in folders.items():
                    once = mode == MODE.ONCE
                    tags = scanner.folder_tags(tags_raw) if once else []
                    theirs = theirs_here.folders.get(rel) if (theirs_here is not None and once) else None
                    if (theirs is not None and theirs.tags_t is not None
                            and (theirs.tags_t, theirs.tags_by or "") > (tags_t or 0, svc.me)
                            and (theirs.tags != tags or theirs.tags_t != tags_t)):
                        # another computer changed this folder's tags later: take them (decision #112)
                        names = {p.id: p.hb.name for p in svc.peer_info}
                        if scanner.apply_remote_tags(self.db, fid, theirs.tags, theirs.tags_t,
                                                     names.get(theirs.tags_by, theirs.tags_by), now):
                            tags, tags_t = list(theirs.tags), theirs.tags_t
                    with drives_mod.WRITE_LOCK:
                        if not self.db.con.execute("SELECT 1 FROM folders WHERE id = ? AND vol = ?", (fid, vol)).fetchone():
                            continue  # removed while this job was working
                        known.add_folder(vol, rel, mode, now, tags if once else None, tags_t if once else None)
                        have = mine.folders.get(rel) if mine is not None else None
                        if (completed_t or rescan_t) and (have is None or have.completed_t != completed_t
                                                          or have.rescan_t != rescan_t):
                            known.record_result(vol, rel, now, completed_t=completed_t, rescan_t=rescan_t,
                                                rescan_new=rescan_new)
                unplugging = vol in self.unplugged
                if indexes.write_due(self.db, vol, now, unplugging=unplugging):
                    prefixes = {fid: rel for fid, (_l, rel, *_rest) in folders.items()}
                    indexes.write(self.db, vol, label, prefixes, now)
                indexes.drop_superseded(vol)
                self.unplugged.discard(vol)
            except ValueError as exc:  # a volume ID or path the files can't hold: leave this drive out
                _LOG.info("drive %s is not shared: %s", vol, exc)
        known.compact(now)

    def tags_are_shared(self, folder_id: int) -> bool:
        """Whether this folder's tags are kept in step with other computers: only a folder on an external drive that
        the drives job has seen is (decision #112)."""
        return int(folder_id) in self._drive_cache

    def pause_check(self, now: int):
        self.svc._refresh_pauses()

    # ------------------------------------------------------------------------------------------------ shared

    def heartbeat(self, now: int):
        svc = self.svc
        beats, space = svc.heartbeats, svc.drive_space  # one copy each, whatever a rewire does meanwhile
        if beats is None:
            return
        busy = self._has_work() or self.engine.busy_workers() > 0
        echo = svc.setup_echo.heartbeat_fields(now)
        if "setup_token" in echo:  # only while the token is live
            status = "setup"
        elif self.engine.pause_reason() or self._blocked():
            status = "paused"
        else:
            status = "running" if busy else "idle"
        key_fp = svc.login.key_fingerprint() if svc.login is not None else None
        est = svc.estimate
        finish_t = est.finish_t if est is not None and est.state == stats.READY else None
        self._cloned = self._cloned or beats.someone_else()  # read before our own write covers it
        try:
            beats.write(now, svc.computer_name, status, key_fp, svc.calls_hour(now), busy,
                                 svc.allowance(now, busy), svc.nsid, finish_t,
                                 extra=echo)
        except OSError as exc:
            _LOG.warning("heartbeat not written: %s", exc)
            space.write_failed(now, exc)  # a full Drive is told apart from a missing folder
            self._pause("unreachable", UNREACHABLE)
            return
        space.write_ok(now)
        if svc.ctx.identity.was:
            svc.forget_former_machine()
        self._pause("unreachable", None)
        peers, found = beats.read(now, key_fp, svc.computer_name, shared_mod.forgotten_computers(self.db))
        svc.peers = [p.budget_peer() for p in peers if p.id != svc.me]
        svc.peer_info = list(peers)
        svc.peers_read_t = now
        svc.peers_fresh = True
        self._cloned = self._cloned or found.clone
        found.clone = self._cloned  # seen once, it stays until a restart (decision #212)
        svc.findings = found
        svc.setup_echo.observe(peers, now)
        self._pause("clone", CLONE if self._cloned else None)

    def decisions_changed(self) -> None:
        """Choices were read outside :meth:`ledgers`: apply them to the waiting files at the next check."""
        self._decisions_changed = True
        self.engine.wake("uploader")

    def ledgers(self, now: int):
        svc = self.svc
        decisions, peer_ledger, claims = svc.decisions, svc.peer_ledger, svc.claims
        if decisions is None or peer_ledger is None or claims is None:  # rewired away while this was due
            return
        if decisions.poll(now):
            self._decisions_changed = True
        peer_ledger.poll(now)
        claims.fold_in()
        claims.prune(now)
        if now - self._last_clean >= CLAIM_CLEAN_EVERY:
            self._last_clean = now
            claims.clean(now)
            peer_ledger.prune(now)

    def _expire_moved(self, now: int) -> None:
        """*Moved from J: to K:* is dropped after seven days (one small value for each moved folder)."""
        for key, raw in self.db.con.execute("SELECT key, value FROM state WHERE key LIKE 'moved:%'").fetchall():
            try:
                old = now - int(json.loads(raw)["t"]) >= scanner.MOVED_DAYS * 86400
            except (ValueError, KeyError, TypeError):
                old = True
            if old:
                self.db.con.execute("DELETE FROM state WHERE key = ?", (key,))

    def shared_settings(self, now: int):
        sync = self.svc.settings_sync
        if sync is None:
            return
        if sync.adopt(self.settings):
            self.settings.save()  # so a restart doesn't go back to the older value until the next run
            self.svc._refresh_pauses()
            self.engine.wake()
        sync.publish(self.settings)

    def flush_ledger(self, now: int):
        self.svc.flush(force=False)

    def estimate(self, now: int):
        svc = self.svc
        svc.estimate = svc.estimator.estimate(now, self.online_folders(), cap_kbs=svc._cap_kbs(),
                                              allowance_per_hour=svc.allowance(now))

    def watchdog(self, now: int):
        """Write to the log what an unexplained wait needs (18 Dec: a first scan sat at 0 files for 12 minutes and nothing
        was logged): a job that has run for five minutes, once, with where its thread is; and a folder that has waited
        two minutes for its first scan, once, with the jobs running then. Nothing here changes any work."""
        running = self.engine.running_jobs(LONG_JOB_S)
        for job, secs in running:
            if job.name not in self._long_logged:
                self._long_logged.add(job.name)
                _LOG.warning("job %s has been running for %d minutes; its thread is at: %s", job.name, int(secs // 60),
                             self.engine.where(job))
        self._long_logged &= {job.name for job, _ in running}  # one that has ended may be logged again next time
        waiting = {fid for fid, added in self.db.con.execute(
            "SELECT id, added_t FROM folders WHERE scan_t IS NULL AND mode != ?", (MODE.REQUESTED,))
            if now - (added or now) >= FIRST_SCAN_WAIT_S}
        for fid in sorted(waiting - self._wait_logged):
            now_running = ", ".join(f"{j.name} ({int(s)} s)" for j, s in self.engine.running_jobs()) or "none"
            _LOG.warning("folder %s has waited over %d seconds for its first scan; jobs running: %s", fid,
                         FIRST_SCAN_WAIT_S, now_running)
        self._wait_logged = waiting

    def activity(self, now: int):
        svc = self.svc
        if self.engine.pause_reason():
            state = stats.PAUSED
        elif self.engine.busy_workers() > 0:
            state = stats.RUNNING
        elif self._blocked():
            state = stats.PAUSED
        elif self._count(STATUS.CLAIMED) > 0:
            state = stats.SHARED
        elif self._has_work() and svc.budget_wait(now) > 0:
            state = stats.ALLOWANCE
        else:
            state = stats.IDLE
        svc.activity.tick(svc.clock(), state)

    # ---------------------------------------------------------------------------------------------- uploader

    def check(self, now: int):
        """Fingerprint and match the files that are waiting, then apply the user's earlier decisions."""
        svc = self.svc
        uncertain = self.settings.get("uncertain")
        if self._uncertain is not None and uncertain != self._uncertain:
            svc.matcher.apply_uncertain_setting(now)
        self._uncertain = uncertain
        res = svc.matcher.check_pending(now, limit=CHECK_LIMIT, stop=self.stopping)
        if svc.decisions is not None and (res.checked or self._decisions_changed):
            self._decisions_changed = False
            svc.decisions.apply_to_files(svc.matcher, now)
        if res.checked:
            self.engine.wake("uploader")
            self.engine.wake("workers")
        else:
            svc.local_apps.release()  # hashing has paused: let go of the other apps' fingerprint files
        if res.checked >= CHECK_LIMIT:  # only real progress asks for another pass; files that can't be checked wait
            return AGAIN

    def review_hash(self, now: int):
        done = hash_review(self.db, now, stop=self.stopping,
                           allowed=lambda root: not self.svc.is_removable(root))  # let external drives sleep
        if done >= 20:
            return AGAIN

    def match_hash(self, now: int):
        """After the first scan, fingerprint what matched Flickr and write its ``match`` ledger line (decision #211).
        Held while paused, in a clone or newer-format state, and for external drives (so they can sleep)."""
        if self._pauses.get("clone") or self.svc.guard.reason() or self.engine.pause_reason():
            return
        done = self.svc.uploader.hash_matches(now, stop=self.stopping,
                                              allowed=lambda root: not self.svc.is_removable(root))
        if done >= 20:
            return AGAIN

    def claim(self, now: int):
        up = self.svc.uploader
        if self._pauses.get("clone") or self.svc.guard.reason():
            return  # a copy with our ID, or a newer format in the folder: write nothing at all
        if self.engine.pause_reason() or up.block:
            up.keep_claims(now)
            up.try_again(now)  # the next look claims
            return
        up.review_deferred(now)
        claimed = up.claim_next(now, stop=self.stopping)
        settled = up.settle(now)
        if settled.won:
            self.engine.wake("workers")
        if claimed.claimed >= 20:
            return AGAIN

    def recover(self, now: int):
        svc = self.svc

        def refresh() -> bool:
            try:
                generation, client = self.catalog.generation, svc.client
                self.catalog.refresh(client, int(svc.clock()), gate=self.gate, stop=self.stopping,
                                     generation=generation, account=svc.nsid)
                return True
            except Exception as exc:  # the answer is "couldn't confirm"; the uploader decides what that means
                _LOG.info("library refresh for recovery failed: %s", exc)
                return False
        res = svc.uploader.recover_interrupted(now, refresh)
        if res.requeued or res.found:
            self.engine.wake("workers")

    def recovery(self, now: int):
        """After a restore: replay what the ledger holds once the folders are scanned again, then let uploads go."""
        svc = self.svc
        rec = svc.recovery
        rec.catch_up(self.db, shared=svc.shared, me=svc.me, now=now, snapshots=svc.snapshots, account_nsid=svc.nsid)
        rec.finish(self.db, shared=svc.shared, me=svc.me, now=now, online_folders=self.online_folders())
        svc._refresh_pauses()

    def housekeeping(self, now: int):
        """Once a day: exact totals, statistics roll-up, pruning."""
        last = int(self.db.get_state(HOUSEKEEPING_KEY) or 0)
        if now - last < HOUSEKEEPING_GAP_S:
            return
        db_mod.nightly_housekeeping(self.db, now, self.svc._utc_offset())
        scanner.expire_tags_news(self.db, now)
        self._expire_moved(now)
        self.svc.local_api.requests.purge(now)
        self.db.set_state(HOUSEKEEPING_KEY, str(now))

    def idle_housekeeping(self, now: int):
        if self._has_work() or self.engine.busy_workers() > 0:
            return
        db_mod.idle_housekeeping(self.db, on_power=power.on_power())
