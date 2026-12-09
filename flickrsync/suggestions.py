"""Known drives from your other computers: the folders they have on external drives that this computer doesn't
(PLAN.md -> *Regular sharing between computers*, decision #171). **Nothing is added until the user chooses.**

The list is rebuilt by the ``known-drives`` job and after **Add** or **Dismiss**; the dashboard only reads it. The
system is asked about drives only while there is something to offer, and each answer is remembered for ten minutes,
so a sleeping drive is left alone.
"""
import json
import os
import threading
from typing import Any, Dict, List, Optional, Tuple

from cedarwoodcommon import files, volumes
from flickrsync import drives, scanner
from flickrsync.db import MODE

STATE_KEY = "dismissed_drives"
MAX_DISMISSED = 200  #: the oldest is dropped (PLAN.md -> *Storage*)
MAX_ROWS = 100  #: the most the card holds
MAX_CHECKED = 500  #: the most folders remembered as there or not
RECHECK_S = 600  #: how long a drive's volume ID, or whether a folder is on it, is remembered
RETRY_S = 60  #: a drive that couldn't be read (an empty card reader) is asked again after this


class Suggestions:
    def __init__(self, services: Any) -> None:
        self.svc = services
        self.rows: List[Dict[str, Any]] = []
        self._lock = threading.RLock()  # the job and the dashboard's actions both rebuild the list
        self._others: Tuple[Any, Dict[str, drives.KnownDrive]] = (None, {})
        self._roots: Dict[str, tuple] = {}  # mount root -> (time, VolumeInfo or None)
        self._there: Dict[str, tuple] = {}  # folder -> (time, is it there)

    # ------------------------------------------------------------------------------------------------ reading

    def _read_others(self, known: drives.KnownDrives) -> Dict[str, drives.KnownDrive]:
        """What the other computers know, read again only when one of their files changed."""
        stamp = []
        for p in files.list_files(known.dir, (".jsonl",)):
            if p != known.path:
                st = p.stat()
                stamp.append((p.name, st.st_size, st.st_mtime_ns))
        key = (str(known.dir), tuple(sorted(stamp)))
        if key != self._others[0]:
            got = known.others()
            if not known.unreadable:
                self._others = (key, got)
            elif self._others[0] is None or self._others[0][0] != key[0]:
                self._others = (None, got)  # nothing better yet; read again next time
        return self._others[1]

    def _mounts(self, now: float) -> Dict[str, volumes.VolumeInfo]:
        """The connected drives by volume ID."""
        roots = volumes.mount_roots()
        if set(roots) != set(self._roots):
            self._there.clear()  # a drive came or went: look for the folders again
        self._roots = {r: v for r, v in self._roots.items() if r in roots}
        out: Dict[str, volumes.VolumeInfo] = {}
        for root in roots:
            hit = self._roots.get(root)
            if hit is None or now - hit[0] >= (RECHECK_S if hit[1] is not None else RETRY_S):
                hit = self._roots[root] = (now, volumes.volume_for_path(root))
            if hit[1] is not None and hit[1].id:
                out.setdefault(hit[1].id, hit[1])
        return out

    def _is_there(self, folder: str, now: float) -> bool:
        hit = self._there.get(folder)
        if hit is None or now - hit[0] >= RECHECK_S:
            if len(self._there) >= MAX_CHECKED:
                self._there.clear()
            hit = self._there[folder] = (now, os.path.isdir(folder))
        return hit[1]

    def _dismissed(self) -> List[List[str]]:
        try:
            got = json.loads(self.svc.db.get_state(STATE_KEY) or "[]")
        except ValueError:
            return []
        return [x for x in got if isinstance(x, list) and len(x) == 2] if isinstance(got, list) else []

    # ------------------------------------------------------------------------------------------------ the list

    def refresh(self, now: float) -> None:
        with self._lock:
            self.rows = self._build(now)

    def _build(self, now: float) -> List[Dict[str, Any]]:
        svc = self.svc
        if svc.shared is None:
            return []
        known = drives.KnownDrives(svc.shared, svc.me)
        others = self._read_others(known)
        if not others:
            return []
        mine = known.mine()
        dismissed = {(v, p) for v, p in self._dismissed()}
        wanted = [(vol, drive, f) for vol, drive in others.items() for path, f in drive.folders.items()
                  if (vol, path) not in dismissed and not (vol in mine and path in mine[vol].folders)]
        if not wanted:
            return []
        local = svc.db.con.execute("SELECT id, path, vol FROM folders WHERE mode != ?", (MODE.REQUESTED,)).fetchall()
        here = [scanner._norm(path) for _fid, path, _vol in local]
        # the same folders by their place on the drive, which stays when the drive's letter doesn't
        placed = [(vol, scanner._norm(rel)) for fid, _path, vol in local for rel in [recall(svc.db, fid)] if vol and rel]
        mounted = self._mounts(now)
        names = {p.id: p.hb.name for p in svc.peer_info}
        indexes = drives.DriveIndexes(svc.drive_folder, svc.me, svc.work) if svc.drive_folder else None
        rows = []
        for vol, drive, f in wanted:
            there = scanner._norm(f.path)
            if any(v == vol and (scanner._inside(there, rel) or scanner._inside(rel, there)) for v, rel in placed):
                continue  # already added, or it couldn't be (one folder inside another)
            info = mounted.get(vol)
            label = (info.label if info else "") or drive.label
            if info is not None:
                folder = os.path.join(info.mount, *f.path.split("/"))
                norm = scanner._norm(folder)
                if any(scanner._inside(norm, h) or scanner._inside(h, norm) for h in here):
                    continue  # already added, or it couldn't be (one folder inside another)
                state = "connected" if self._is_there(folder, now) else "missing"
            else:
                folder, state = f.path, "disconnected"
            rows.append({"vol": vol, "path": f.path, "folder": folder, "label": label, "state": state,
                         "mode": drives.MODE_NAMES[f.mode], "completed_t": f.completed_t,
                         "tags": list(f.tags) if f.mode == MODE.ONCE else [],
                         "computers": sorted(names.get(c, "another computer") for c in f.computers),
                         "indexed": bool(state == "connected" and indexes and indexes.copies(vol))})
        order = ("connected", "missing", "disconnected")
        rows.sort(key=lambda r: (order.index(r["state"]), r["label"].lower(), r["path"].lower()))
        return rows[:MAX_ROWS]

    def drive_count(self) -> int:
        return len({r["vol"] for r in self.rows})

    # ------------------------------------------------------------------------------------------------ actions

    def add(self, vol: str, path: str) -> int:
        """**Add as watched / upload once**: only a row on the list, on a drive that is still there. An upload-once
        folder starts with the other computers' tags and keeps their completion date."""
        with self._lock:
            now = int(self.svc.clock())
            self._roots.clear()  # ask the system again: the drive may have been swapped
            self._there.clear()
            self.refresh(now)
            row = next((r for r in self.rows if r["vol"] == vol and r["path"] == path), None)
            if row is None or row["state"] != "connected":
                raise scanner.FolderError("That folder isn't on a connected drive any more.")
            f = self._others[1][vol].folders[path]
            once = f.mode == MODE.ONCE
            fid = self.svc.add_folder(row["folder"], f.mode, list(f.tags) if once else None)
            if once:
                self.svc.db.con.execute(
                    "UPDATE folders SET completed_t = ?, rescan_t = ?, rescan_new = ?, tags_t = coalesce(?, tags_t) "
                    "WHERE id = ?", (f.completed_t, f.rescan_t, f.rescan_new, f.tags_t, fid))
            self.refresh(now)
            return fid

    def dismiss(self, vol: str, path: str) -> None:
        """Remembered on this computer only."""
        with self._lock:
            if not any(r["vol"] == vol and r["path"] == path for r in self.rows):
                return
            kept = [x for x in self._dismissed() if x != [vol, path]] + [[vol, path]]
            self.svc.db.set_state(STATE_KEY, json.dumps(kept[-MAX_DISMISSED:], ensure_ascii=False))
            self.refresh(int(self.svc.clock()))


def remember(database: Any, folder_id: int, rel: str) -> None:
    """A folder's path from the root of its drive, noted while the drive is there to be asked (one per folder)."""
    if recall(database, folder_id) != rel:
        database.set_state(f"folderrel:{folder_id}", rel)


def recall(database: Any, folder_id: int) -> Optional[str]:
    return database.get_state(f"folderrel:{folder_id}")


def forget(database: Any, folder_id: int) -> None:
    """A folder was removed; its number may be used again."""
    database.con.execute("DELETE FROM state WHERE key IN (?, ?)", (f"folderrel:{folder_id}", f"prefill:{folder_id}"))


def forget_shared(database: Any, shared: Any, me: str, vol: str, rel: Optional[str], local_path: str, now: int) -> None:
    """The user removed a folder: say so in our list of drives, so the other computers stop offering it. ``rel`` is
    its place on the drive; for a folder added before that was noted, the longest entry its path ends with."""
    if rel is None:
        known_drive = drives.KnownDrives(shared, me).mine().get(vol)
        path = os.path.normcase(local_path).replace("\\", "/").rstrip("/")
        ends = [r for r in (known_drive.folders if known_drive else [])
                if r and path.endswith("/" + os.path.normcase(r).replace("\\", "/"))]
        rel = max(ends, key=len, default=None)
    if rel is None:
        return
    for (fid,) in database.con.execute("SELECT id FROM folders WHERE vol = ?", (vol,)).fetchall():
        if recall(database, fid) == rel:
            return  # the same folder is still on the list here under another drive letter
    drives.KnownDrives(shared, me).remove_folder(vol, rel, now)
