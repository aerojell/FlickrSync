"""Upload requests from paired apps (PLAN.md -> *Local API for your other apps*, spec 12.5 and 12.6, decision #180).

An app asks FlickrSync to upload files the user picked. Each accepted file becomes an ordinary ``files`` row, waiting
to be checked, in a ``MODE.REQUESTED`` folder: one hidden folder per drive, rooted at the drive and never scanned, so
nothing lists the drive and the files are uploaded once. From there they go through every normal step (duplicates,
claims, Review, privacy and tags, the API budget). Two small tables say which request a file came from.

**The API can only ask, never act** (safety rule 14). This module reads a file's size and modified time (``os.stat``),
adds rows to FlickrSync's own database and, for a file the user already has as "deleted on Flickr" and the app says
they confirmed, records the user's choice like **Upload again**. It never calls Flickr, never opens a file to change
it. A request never skips a check, with one exception the spec allows: a file FlickrSync has as "deleted on Flickr" is
put back in the queue when the app says the user confirmed it (``even_if_deleted``).
"""
from __future__ import annotations

import os
import sys
from typing import Any, Dict, List, Optional, Tuple

from cedarwoodcommon import localapi as common
from cedarwoodcommon import volumes
from flickrsync import log, scanner
from flickrsync.db import DECISION, MODE, REASON, STATUS, WORKING_MAX

_LOG = log.get("requests")

MAX_FILES_PER_CALL = 5000
MAX_WAITING_PER_APP = 50_000
MAX_NOTE = 200
#: Files deleted on Flickr that one call may confirm: each is read once to fingerprint it, in the call.
MAX_CONFIRMED_PER_CALL = 10
KEEP_DONE_DAYS = 7  #: a finished request's record is dropped after this
KEEP_ANY_DAYS = 90  #: and any request's, whatever its files are doing
KEEP_FILES_DAYS = 365  #: a finished requested file's row is kept this long, so a lookup still answers for it
LISTED_REQUESTS = 50  #: how many requests the Folders tab lists

Reply = Tuple[int, Any]

#: What a file FlickrSync already knows is told as when it is asked for again (spec 12.5).
_SKIP_TOLD = {"unsupported_format", "too_large", "empty"}


def _request_id(text: Any) -> Optional[int]:
    if isinstance(text, str) and text.startswith("r_") and text[2:].isdigit() and len(text) <= 20:
        return int(text[2:])
    return None


class UploadRequests:
    def __init__(self, services: Any):
        self.s = services

    # ------------------------------------------------------------------------------------------------- accepting

    def _mounts(self) -> Dict[str, str]:
        """Volume ID -> its root, for the drives that are there now."""
        out: Dict[str, str] = {}
        for root in volumes.mount_roots():
            info = self.s.volume_for(root)
            if info is not None and info.id:
                out.setdefault(info.id, info.mount)
        return out

    def _limits(self) -> scanner.Limits:
        jobs = self.s.jobs
        return jobs.limits() if jobs is not None else scanner.Limits()

    def waiting(self, app: str) -> int:
        return self.s.db.con.execute(
            "SELECT count(*) FROM api_requests r JOIN api_request_files rf ON rf.request_id = r.id "
            "JOIN files f ON f.id = rf.file_id WHERE r.app = ? AND f.status <= ?", (app, WORKING_MAX)).fetchone()[0]

    def accept(self, app: str, body: Any, known: Any) -> Reply:
        """``POST /api/v1/uploads``. ``known`` answers about files FlickrSync already has (localapi._Known)."""
        if not isinstance(body, dict) or not isinstance(body.get("files"), list) or not body["files"]:
            raise common.bad_request("'files' must be a list with at least one file")
        files = body["files"]
        if len(files) > MAX_FILES_PER_CALL:
            raise common.ApiError(413, "too_many_files", f"At most {MAX_FILES_PER_CALL} files in one call")
        note = body.get("note", "")
        if not isinstance(note, str):
            raise common.bad_request("'note' must be text")
        again = body.get("even_if_deleted", False)
        if not isinstance(again, bool):
            raise common.bad_request("'even_if_deleted' must be true or false")
        wanted: List[Tuple[str, str]] = []
        for f in files:
            vol, path = (f.get("vol"), f.get("path")) if isinstance(f, dict) else (None, None)
            if not isinstance(vol, str) or not 0 < len(vol) <= 64 or not _valid_path(path):
                raise common.bad_request("Every file needs 'vol' and 'path'")
            wanted.append((vol, path))
        s = self.s
        from flickrsync import views
        if views.status(s)["kind"] == "setup":
            raise common.ApiError(409, "not_ready", "FlickrSync isn't set up yet")

        mounts = self._mounts()
        limits = self._limits()
        rejected: List[Dict[str, Any]] = []
        todo: List[Tuple[int, str, str, str, int, int, int]] = []  # i, vol, mount, path, size, mtime, kind
        confirmed = 0
        accepted_known: List[int] = []  # places of files already in the index that are accepted anyway
        known_ids: Dict[int, int] = {}  # place -> file ID, for those

        def reject(i: int, reason: str, **extra: Any) -> None:
            rejected.append(dict(i=i, reason=reason, **extra))

        for i, (vol, path) in enumerate(wanted):
            mount = mounts.get(vol)
            full = os.path.join(mount, *path.split("/")) if mount else None
            try:
                if full and os.path.commonpath([os.path.normcase(os.path.abspath(full)),
                                                os.path.normcase(os.path.abspath(mount))]) != os.path.normcase(os.path.abspath(mount)):
                    full = None  # a piece such as "C:" can lead off the drive on Windows
            except ValueError:
                full = None
            try:
                st = os.stat(full) if full else None
            except OSError:
                st = None
            if st is None or not os.path.isfile(full):
                reject(i, "not_found")
                continue
            size, mtime = int(st.st_size), int(st.st_mtime)
            answer = known.answer(vol, path, size, mtime)
            if answer is None and known.in_folder_user_added(vol, path):
                reject(i, "queued")  # the file changed; its own folder's next scan reads it again
                continue
            if answer is not None:
                state = answer["state"]
                if state == "on_flickr":
                    reject(i, "on_flickr", **({"flickr_id": answer["flickr_id"]} if "flickr_id" in answer else {}))
                elif state in ("uploading", "queued"):
                    reject(i, state)
                elif state == "review":
                    reject(i, "in_review")
                elif state == "deleted_on_flickr":
                    if again and confirmed < MAX_CONFIRMED_PER_CALL and self._confirm(known, vol, path, size, mtime):
                        confirmed += 1
                        accepted_known.append(i)
                        known_ids[i] = known.file_id(vol, path)
                    else:
                        reject(i, "deleted_on_flickr", **({"flickr_id": answer["flickr_id"]} if "flickr_id" in answer else {}))
                elif state == "skipped":
                    why = answer["reason"]
                    reject(i, why if why in _SKIP_TOLD else "skipped", **({} if why in _SKIP_TOLD else {"why": why}))
                else:  # a Problem the file has: FlickrSync is dealing with it
                    reject(i, "queued")
                continue
            cls = scanner.classify(os.path.basename(path), size, limits)
            if cls is None or cls[1] != STATUS.PENDING:
                why = {REASON.EMPTY: "empty", REASON.TOO_LARGE: "too_large"}.get(cls[2] if cls else None, "unsupported_format")
                reject(i, why)
                continue
            todo.append((i, vol, mount, path, size, mtime, cls[0]))

        accepted = sorted([t[0] for t in todo] + accepted_known)
        if accepted and self.waiting(app) + len(accepted) > MAX_WAITING_PER_APP:
            raise common.ApiError(409, "too_many_waiting",
                                  f"At most {MAX_WAITING_PER_APP:,} requested files can wait for one app")
        now = int(s.clock())
        place = self._place([mount_ for _i, _v, mount_, _p, *_r in todo], [p for _i, _v, _m, p, *_r in todo])
        with s.db.transaction() as con:
            rid = int(con.execute("INSERT INTO api_requests (app, t, note, n, place) VALUES (?,?,?,?,?)",
                                  (app, now, note[:MAX_NOTE] or None, len(accepted), place)).lastrowid)
            for i, fid in known_ids.items():
                con.execute("INSERT INTO api_request_files (request_id, i, file_id) VALUES (?,?,?)", (rid, i, fid))
            folders: Dict[str, int] = {}
            dirs: Dict[Tuple[int, str], int] = {}
            for i, vol, mount, path, size, mtime, kind in todo:
                fid = folders.get(vol)
                if fid is None:
                    fid = folders[vol] = self._folder(con, vol, mount, now)
                rel, _, name = path.rpartition("/")
                dir_id = dirs.get((fid, rel))
                if dir_id is None:
                    got = con.execute("SELECT id FROM dirs WHERE folder_id = ? AND path = ?", (fid, rel)).fetchone()
                    dir_id = dirs[(fid, rel)] = int(got[0]) if got else int(
                        con.execute("INSERT INTO dirs (folder_id, path) VALUES (?,?)", (fid, rel)).lastrowid)
                row = con.execute("SELECT id, status FROM files WHERE dir_id = ? AND name = ?", (dir_id, name)).fetchone()
                if row is None:
                    file_id = int(con.execute(
                        "INSERT INTO files (dir_id, name, size, mtime, kind, status, status_t) VALUES (?,?,?,?,?,?,?)",
                        (dir_id, name, size, mtime, kind, STATUS.PENDING, now)).lastrowid)
                elif row[1] == STATUS.UPLOADING:
                    accepted.remove(i)
                    reject(i, "uploading")
                    continue
                else:  # the file has changed since FlickrSync last looked: read it again, like a scan does
                    file_id = int(row[0])
                    con.execute("UPDATE files SET size=?, mtime=?, kind=?, fmt=NULL, taken=NULL, width=NULL, height=NULL, "
                                "sha1=NULL, status=?, status_t=?, reason=NULL, how=NULL, flickr_id=NULL, peer=NULL, "
                                "dup_id=NULL WHERE id=?", (size, mtime, kind, STATUS.PENDING, now, file_id))
                    con.execute("DELETE FROM review WHERE file_id = ?", (file_id,))
                con.execute("INSERT INTO api_request_files (request_id, i, file_id) VALUES (?,?,?)", (rid, i, file_id))
            if accepted:
                con.execute("UPDATE api_requests SET n = ? WHERE id = ?", (len(accepted), rid))
            else:  # nothing to follow: no record is kept, so an app that asks in a loop can't fill the table
                con.execute("DELETE FROM api_requests WHERE id = ?", (rid,))
        if accepted:
            s.engine.wake("uploader")
        rejected.sort(key=lambda r: r["i"])
        return 200, {"request_id": f"r_{rid}" if accepted else None, "accepted": accepted, "rejected": rejected}

    @staticmethod
    def _place(mounts: List[str], paths: List[str]) -> Optional[str]:
        """The folder the newly accepted files share (the deepest one that holds them all), for the Folders tab."""
        folders = {os.path.join(m, *p.split("/")[:-1]) for m, p in zip(mounts, paths)}
        try:
            return os.path.commonpath(list(folders)) if folders else None
        except ValueError:  # different drives
            return None

    @staticmethod
    def _folder(con: Any, vol: str, mount: str, now: int) -> int:
        """The folder the files requested on this drive live in: a folder that is already the drive's root, or the
        hidden one made for requests. It is never scanned (``jobs.scan`` skips ``MODE.REQUESTED``)."""
        row = con.execute("SELECT id, vol, mode FROM folders WHERE path = ?", (mount,)).fetchone()
        if row is not None:
            if row[1] != vol and row[2] == MODE.REQUESTED:  # another drive now has this letter: its row follows it
                con.execute("UPDATE folders SET vol = ? WHERE id = ?", (vol, row[0]))
            return int(row[0])
        return int(con.execute("INSERT INTO folders (path, vol, mode, added_t, scan_t) VALUES (?,?,?,?,?)",
                               (mount, vol, MODE.REQUESTED, now, now)).lastrowid)

    def _confirm(self, known: Any, vol: str, path: str, size: int, mtime: int) -> bool:
        """The app says the user confirmed a file that was deleted on Flickr: record it like **Upload again** and put it
        back in the queue. Reads the file once, to fingerprint it. ``False`` if that can't be done."""
        from flickrsync import review
        s = self.s
        fid = known.file_id(vol, path)
        row = s.db.con.execute("SELECT f.name, f.size, f.mtime, f.sha1, d.path, o.path FROM files f "
                               "JOIN dirs d ON d.id = f.dir_id JOIN folders o ON o.id = d.folder_id WHERE f.id = ?",
                               (fid,)).fetchone() if fid else None
        if row is None or s.decisions is None:
            return False
        name, fsize, fmtime, sha1, rel, root = row
        now_row = s.db.con.execute("SELECT status, reason FROM files WHERE id = ?", (fid,)).fetchone()
        if now_row != (STATUS.SKIPPED, REASON.DELETED):  # settled meanwhile: nothing is shared for it
            return False
        digest = review._fingerprint(s, fid, name, fsize, fmtime, sha1, rel, root)
        if digest is None:
            return False
        now = int(s.clock())
        try:
            s.decisions.record(digest, DECISION.UPLOAD_AGAIN, None, now)
        except OSError as exc:  # the shared folder: the other computers are told as part of the choice
            _LOG.warning("an upload-again choice could not be shared: %s", exc)
            return False
        return bool(s.matcher.decide_upload(fid, now))

    # --------------------------------------------------------------------------------------- one request, cancel

    def _owned(self, app: str, rid: Optional[int]) -> Optional[int]:
        if rid is None:
            return None
        got = self.s.db.con.execute("SELECT 1 FROM api_requests WHERE id = ? AND app = ?", (rid, app)).fetchone()
        return rid if got else None

    def status(self, app: str, text: str, known: Any) -> Reply:
        """``GET /api/v1/uploads/{id}``: the states of the files the request accepted (spec 12.6)."""
        rid = self._owned(app, _request_id(text))
        if rid is None:
            raise common.ApiError(404, "not_found", "No such request")
        out = []
        rows = self.s.db.con.execute(
            "SELECT i, file_id, cancelled FROM api_request_files WHERE request_id = ? ORDER BY i", (rid,)).fetchall()
        for i, file_id, cancelled in rows:
            if cancelled:
                out.append({"i": i, "state": "unknown", "reason": "cancelled"})
                continue
            got = known.describe_file(file_id) if file_id else None
            out.append(dict(i=i, **(got or {"state": "unknown", "reason": "not_found"})))
        return 200, {"request_id": f"r_{rid}", "files": out}

    def cancel(self, app: str, text: str) -> Reply:
        """``DELETE /api/v1/uploads/{id}``: the app's own request, files that haven't started."""
        rid = self._owned(app, _request_id(text))
        if rid is None:
            raise common.ApiError(404, "not_found", "No such request")
        return 200, {"request_id": f"r_{rid}", "cancelled": self.cancel_request(rid)}

    def cancel_request(self, rid: int) -> int:
        """Take the request's files that are still waiting off the list (also the Folders tab's **Cancel the rest**).
        Only files in a hidden requested-files folder: a file in a folder the user watches stays, it is theirs. A
        file already uploading, uploaded, skipped, in Review or a Problem is left as it is. Returns how many."""
        s = self.s
        with s.db.transaction() as con:
            ids = [r[0] for r in con.execute(
                "SELECT f.id FROM api_request_files rf JOIN files f ON f.id = rf.file_id "
                "JOIN dirs d ON d.id = f.dir_id JOIN folders o ON o.id = d.folder_id "
                "WHERE rf.request_id = ? AND o.mode = ? AND f.status IN (?,?,?)",
                (rid, MODE.REQUESTED, STATUS.PENDING, STATUS.QUEUED, STATUS.CLAIMED))]
            for start in range(0, len(ids), 500):
                part = ids[start:start + 500]
                marks = ",".join("?" * len(part))
                con.execute(f"UPDATE api_request_files SET cancelled = 1, file_id = NULL WHERE request_id = ? "
                            f"AND file_id IN ({marks})", (rid, *part))
                scanner.retire(con, f"f.id IN ({marks})", part, int(s.clock()))
        if ids:
            s.engine.wake("uploader")
        return len(ids)

    def forget_app(self, app: str) -> None:
        """The app was revoked: its waiting files come off the list and its requests are forgotten."""
        ids = [r[0] for r in self.s.db.con.execute("SELECT id FROM api_requests WHERE app = ?", (app,))]
        for rid in ids:
            self.cancel_request(rid)
        with self.s.db.transaction() as con:
            for rid in ids:
                con.execute("DELETE FROM api_request_files WHERE request_id = ?", (rid,))
                con.execute("DELETE FROM api_requests WHERE id = ?", (rid,))

    # ------------------------------------------------------------------------------------------ the Folders tab

    def section(self) -> List[Dict[str, Any]]:
        """The rows of *Requested by other apps*: the newest requests, with how far each has got (two queries)."""
        from flickrsync.views import FLICKR_WAIT_REASONS
        con = self.s.db.con
        names = {a: n for a, n in con.execute("SELECT app, name FROM api_apps")}
        rows = con.execute("SELECT id, app, t, note, n, place FROM api_requests WHERE n > 0 "
                           "ORDER BY t DESC, id DESC LIMIT ?", (LISTED_REQUESTS,)).fetchall()
        if not rows:
            return []
        counts: Dict[int, Dict[str, int]] = {
            r[0]: {"uploaded": 0, "on_flickr": 0, "skipped": 0, "review": 0, "problems": 0, "waiting": 0, "gone": 0,
                   "cancelled": 0} for r in rows}
        marks = ",".join("?" * len(rows))
        for rid, status, reason, cancelled, k in con.execute(
                "SELECT rf.request_id, f.status, f.reason, rf.cancelled, count(*) FROM api_request_files rf "
                "LEFT JOIN files f ON f.id = rf.file_id WHERE rf.request_id IN (" + marks + ") GROUP BY 1, 2, 3, 4",
                [r[0] for r in rows]):
            c = counts[rid]
            if cancelled:
                c["cancelled"] += k
            elif status is None:
                c["gone"] += k
            elif status == STATUS.UPLOADED:
                c["uploaded"] += k
            elif status == STATUS.SKIPPED:
                c["on_flickr" if reason in FLICKR_WAIT_REASONS else "skipped"] += k
            elif status == STATUS.REVIEW:
                c["review"] += k
            elif status == STATUS.PROBLEM:
                c["problems"] += k
            else:
                c["waiting"] += k
        return [{"id": rid, "app": names.get(app, app), "t": t, "note": note, "files": n, "where": place or "",
                 **counts[rid]} for rid, app, t, note, n, place in rows]

    # --------------------------------------------------------------------------------------------- housekeeping

    def purge(self, now: int) -> None:
        """Once a day: forget finished requests after 7 days; drop requested files a year after they finished."""
        s = self.s
        old = now - KEEP_DONE_DAYS * 86400
        with s.db.transaction() as con:
            # finished: nothing waiting, checking or uploading (a Problem or a file in Review waits for the user, not for
            # the request); any request is forgotten after 90 days
            done = [r[0] for r in con.execute(
                "SELECT r.id FROM api_requests r WHERE r.t < ? AND (r.t < ? OR NOT EXISTS (SELECT 1 FROM api_request_files "
                "rf JOIN files f ON f.id = rf.file_id WHERE rf.request_id = r.id AND f.status <= ?))",
                (old, now - KEEP_ANY_DAYS * 86400, STATUS.UPLOADING))]
            for rid in done:
                con.execute("DELETE FROM api_request_files WHERE request_id = ?", (rid,))
                con.execute("DELETE FROM api_requests WHERE id = ?", (rid,))
            gone = now - KEEP_FILES_DAYS * 86400
            while True:
                ids = [r[0] for r in con.execute(
                    "SELECT f.id FROM files f JOIN dirs d ON d.id = f.dir_id JOIN folders o ON o.id = d.folder_id "
                    "WHERE o.mode = ? AND f.status IN (?,?) AND f.status_t < ? LIMIT 500",
                    (MODE.REQUESTED, STATUS.UPLOADED, STATUS.SKIPPED, gone))]
                if not ids:
                    break
                marks = ",".join("?" * len(ids))
                con.execute(f"UPDATE api_request_files SET file_id = NULL WHERE file_id IN ({marks})", ids)
                scanner.retire(con, f"f.id IN ({marks})", ids, now)
            con.execute("DELETE FROM dirs WHERE folder_id IN (SELECT id FROM folders WHERE mode = ?) "
                        "AND NOT EXISTS (SELECT 1 FROM files WHERE files.dir_id = dirs.id)", (MODE.REQUESTED,))


def _valid_path(path: Any) -> bool:
    """A file's path from the volume root: '/' separators, relative, no '..' (spec 11.1)."""
    if not isinstance(path, str) or not path or "\\" in path or "\0" in path or path.startswith("/") or len(path) > 1024:
        return False
    parts = path.split("/")
    if sys.platform == "win32" and any(c in p for p in parts for c in ':<>"|?*'):
        return False  # "C:" would lead off the drive; "a.jpg:stream" is not a file
    return not any(p in ("", ".", "..") for p in parts)
