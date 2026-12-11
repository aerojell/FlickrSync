"""The Review tab: what to show for a file waiting for the user, the previews, and the user's decisions
(PLAN.md -> *Build order* 9c-1, decisions #107 and #108).

Reading is separate from changing. :func:`page` only reads. :func:`decide` and :func:`bulk` record the user's own
choice, "Same, skip" or "Upload anyway", through the same two calls the shared decisions already use
(``Decisions.record`` and ``Matcher.decide_same`` / ``decide_upload``), so the choice reaches the other computers and
still goes through every normal check. **Nothing here calls Flickr or changes a file** (safety rules 1, 4 and 14); the
only outside read is the local file's own preview, made in memory and never saved.
"""
from __future__ import annotations

import os
import threading
import time
from collections import OrderedDict
from typing import Any, Dict, List, Optional, Sequence, Tuple

from flickrsync import heic, log, scanner
from flickrsync.db import DECISION, FORMAT, KIND, REASON, STATUS, WHY, unpack_ids
from flickrsync.matcher import Local

_LOG = log.get("review")

PAGE_SIZE = 10  #: files per page: each shows a preview, and the previews are made on demand
MAX_PAGE = 1000
THUMB_CACHE_MAX = 50  #: previews kept in memory (PLAN.md -> *Memory*); never saved to disk
RAW_PREVIEW_MAX = 4 << 20  #: without Pillow, a plain JPEG, PNG or GIF this small is sent as it is
BULK_MAX = 500  #: decisions made in one bulk request
BULK_SECONDS = 20  #: ... or this long, whichever is first; the answer says how many are left
READ_BATCH = 20_000  #: lines of the other computers' files read at a time, before a Skipped-tab choice
LISTED_AFTER_S = 86400  #: a full library read this long after an upload would have listed it
_RAW_TYPES = {FORMAT.jpg: "image/jpeg", FORMAT.png: "image/png", FORMAT.gif: "image/gif"}
THUMB_URL = "https://live.staticflickr.com/{server}/{id}_{secret}_q.jpg"  #: 150 px square (spec v1.7)
FLICKR_PAGE = "https://www.flickr.com/photos/{nsid}/{id}"

_decoding = threading.BoundedSemaphore(2)  # at most two pictures are read or decoded at once, so memory stays flat
_deciding = threading.Lock()  # one decision at a time on this computer: check, share, apply


class Thumbs:
    """The last few previews, so a page that is shown again doesn't decode its pictures again."""

    def __init__(self, limit: int = THUMB_CACHE_MAX):
        self.limit = limit
        self._items: "OrderedDict[tuple, Tuple[bytes, str]]" = OrderedDict()
        self._lock = threading.Lock()

    def get(self, key: tuple) -> Optional[Tuple[bytes, str]]:
        with self._lock:
            hit = self._items.get(key)
            if hit is not None:
                self._items.move_to_end(key)
            return hit

    def put(self, key: tuple, value: Tuple[bytes, str]) -> None:
        with self._lock:
            self._items[key] = value
            self._items.move_to_end(key)
            while len(self._items) > self.limit:
                self._items.popitem(last=False)


def thumbs(services: Any) -> Thumbs:
    cache = getattr(services, "thumbs", None)
    if cache is None:
        cache = services.thumbs = Thumbs()
    return cache


# ----------------------------------------------------------------------------------------------------- reading


def counts(services: Any) -> Dict[str, int]:
    """Files waiting in Review, by kind. Uses the small ``review`` table, so it never scans the file index."""
    out = {"all": 0, "photo": 0, "video": 0}
    for kind, n in services.db.con.execute(
            "SELECT f.kind, count(*) FROM review r JOIN files f ON f.id = r.file_id WHERE f.status = ? GROUP BY f.kind",
            (STATUS.REVIEW,)):
        out["video" if kind == KIND.video else "photo"] += n
        out["all"] += n
    return out


def _why(why: int, live: int, total: int) -> str:
    if why == WHY.TOMBSTONE:
        return "This looks like something that was deleted from Flickr, so FlickrSync can't be sure it is a duplicate."
    if why == WHY.SEVERAL:
        return (f"{live} items on Flickr look like this file, so FlickrSync can't tell which one (if any) it is."
                if live > 1 else "Several items on Flickr look like this file, so FlickrSync can't tell which one it is.")
    return ("Something on Flickr looks like this file, but FlickrSync couldn't confirm it "
            "(for example the file size or the time taken doesn't match exactly).")


def _candidates(services: Any, ids: Sequence[int]) -> List[Dict[str, Any]]:
    """The library items (and deleted items) with these IDs, with a preview address when the secret is known."""
    con = services.db.con
    nsid = services.nsid
    out = []
    for fid in ids:
        row = con.execute("SELECT media, taken, width, height, format, title, uploaded, server, secret "
                          "FROM cat.photos WHERE id = ?", (fid,)).fetchone()
        if row is not None:
            media, taken, w, h, fmt, title, uploaded, server, secret = row
            thumb = THUMB_URL.format(server=server, id=fid, secret=secret) if server and secret else None
            out.append({"id": fid, "title": title or "", "media": "video" if media == 1 else "photo", "taken": taken,
                        "width": w, "height": h, "format": fmt, "uploaded": uploaded, "size": None, "deleted": False,
                        "thumb": thumb, "url": FLICKR_PAGE.format(nsid=nsid, id=fid) if nsid else None})
            continue
        row = con.execute("SELECT media, taken, width, height, format, title, size, deleted_t "
                          "FROM cat.tombstones WHERE id = ?", (fid,)).fetchone()
        if row is not None:
            media, taken, w, h, fmt, title, size, deleted_t = row
            out.append({"id": fid, "title": title or "", "media": "video" if media == 1 else "photo", "taken": taken,
                        "width": w, "height": h, "format": fmt, "uploaded": None, "size": size, "deleted": True,
                        "deleted_t": deleted_t, "thumb": None, "url": None})
    return out


def page(services: Any, *, kind: Optional[str] = None, page: int = 1) -> Dict[str, Any]:
    """One page of the Review tab: the files, each with its Flickr candidates. ``kind`` is ``photo`` or ``video``."""
    c = counts(services)
    total = c.get(kind or "all", 0) if kind in (None, "photo", "video") else c["all"]
    page = max(1, min(int(page), MAX_PAGE))
    where, args = "", [STATUS.REVIEW]
    if kind in ("photo", "video"):
        where, args = " AND f.kind = ?", [STATUS.REVIEW, getattr(KIND, kind)]
    rows = services.db.con.execute(
        "SELECT f.id, f.name, f.size, f.taken, f.width, f.height, f.kind, f.fmt, d.path, o.path, r.why, r.cands, r.t "
        "FROM review r JOIN files f ON f.id = r.file_id JOIN dirs d ON d.id = f.dir_id "
        "JOIN folders o ON o.id = d.folder_id WHERE f.status = ?" + where +
        " ORDER BY r.t, f.id LIMIT ? OFFSET ?", args + [PAGE_SIZE, (page - 1) * PAGE_SIZE]).fetchall()
    items = []
    for fid, name, size, taken, w, h, k, fmt, sub, root, why, blob, t in rows:
        cands = _candidates(services, unpack_ids(blob))
        live = sum(1 for x in cands if not x["deleted"])
        items.append({"id": fid, "name": name, "folder": root, "sub": sub.replace("/", os.sep), "size": size, "taken": taken, "width": w,
                      "height": h, "media": "video" if k == KIND.video else "photo", "since": t,
                      "reason": _why(why, live, len(cands)), "candidates": cands,
                      "can_same": len(cands) == 1 and live == 1})
    return {"counts": c, "total": total, "page": page, "page_size": PAGE_SIZE, "rows": items}


# --------------------------------------------------------------------------------------------------- previews


def _path(root: str, rel: str, name: str) -> str:
    return os.path.join(root, *rel.split("/"), name) if rel else os.path.join(root, name)


def preview(services: Any, file_id: int) -> Optional[Tuple[bytes, str]]:
    """``(bytes, content type)`` for a picture waiting in Review, or ``None`` (a video, a file that has changed or
    can't be reached, or nothing that can be shown). Only files in Review are served, and only by their ID."""
    row = services.db.con.execute(
        "SELECT f.name, f.size, f.mtime, f.kind, f.fmt, d.path, o.path FROM files f JOIN dirs d ON d.id = f.dir_id "
        "JOIN folders o ON o.id = d.folder_id WHERE f.id = ? AND f.status = ?", (file_id, STATUS.REVIEW)).fetchone()
    if row is None:
        return None
    name, size, mtime, kind, fmt, rel, root = row
    if kind == KIND.video:
        return None
    path = _path(root, rel, name)
    try:
        st = os.stat(path)
    except OSError:
        return None  # the drive is unplugged or the file is gone
    if st.st_size != size or int(st.st_mtime) != mtime:
        return None  # it changed since it was indexed: the preview would show something else
    key = (file_id, size, mtime)
    cache = thumbs(services)
    hit = cache.get(key)
    if hit is not None:
        return hit
    with _decoding:
        try:
            made = (heic.thumbnail_jpeg(path), "image/jpeg")
        except (heic.HeicUnavailable, heic.HeicError) as exc:
            _LOG.debug("no preview from Pillow for %s: %s", path, exc)
            made = None
        except OSError:
            return None
        except Exception as exc:  # whatever else Pillow raises for a damaged or odd file: no preview, not an error page
            _LOG.debug("no preview for %s: %r", path, exc)
            return None
    if made is not None:
        cache.put(key, made)
        return made
    ctype = _RAW_TYPES.get(fmt)
    if ctype is None or size > RAW_PREVIEW_MAX:
        return None
    with _decoding:
        try:
            with open(path, "rb") as f:
                return f.read(RAW_PREVIEW_MAX + 1), ctype  # not cached: it can be several megabytes
        except OSError:
            return None


# -------------------------------------------------------------------------------------------------- deciding


def _fingerprint(services: Any, file_id: int, name: str, size: int, mtime: int, sha1: Optional[bytes],
                 rel: str, root: str) -> Optional[bytes]:
    """The file's SHA-1, which keys the decision. Files on external drives are not fingerprinted in the background
    (so the drive can sleep), so the first decision reads it now."""
    if sha1 is not None:
        return sha1
    from flickrsync.uploader import sha1_of
    path = _path(root, rel, name)
    try:
        st = os.stat(path)
        if st.st_size != size or int(st.st_mtime) != mtime:
            return None
        digest = sha1_of(path)
    except OSError:
        return None
    if digest is None:
        return None
    with services.db.transaction() as con:
        con.execute("UPDATE files SET sha1 = ? WHERE id = ? AND status IN (?, ?) AND sha1 IS NULL",
                    (digest, file_id, STATUS.REVIEW, STATUS.SKIPPED))
    return digest


#: Skipped files the user may still send, from the Skipped tab (decision #194).
SKIP_DECIDABLE = (REASON.DELETED, REASON.POSSIBLE_MATCH)


def upload_skipped(services: Any, file_id: int, *, only: Optional[int] = None) -> Tuple[int, Dict[str, Any]]:
    """**Upload again** (a file skipped as deleted on Flickr) or **Upload anyway** (skipped as a possible match): the
    user's own choice about one file. It is shared with the other computers, then the file is queued and goes through
    the usual upload checks. A skipped file is often without a fingerprint, so another computer's choice or upload may
    not have reached it: those are looked up first, and nothing is queued that is already there (decision #195).
    ``only`` limits it to one reason (a paired app may only re-send a deleted file). Returns ``(HTTP status, body)``;
    ``body["message"]`` is set when nothing was queued because the file is on Flickr."""
    con = services.db.con
    gone = (409, {"error": "That file isn't waiting for that choice any more."})
    unreadable = (409, {"error": "FlickrSync couldn't read that file just now (is its drive plugged in, or did the "
                                 "file change?). Try again in a moment."})
    reasons = SKIP_DECIDABLE if only is None else (only,)
    row = con.execute(
        "SELECT f.status, f.reason, f.name, f.size, f.mtime, f.sha1, d.path, o.path FROM files f "
        "JOIN dirs d ON d.id = f.dir_id JOIN folders o ON o.id = d.folder_id WHERE f.id = ?", (file_id,)).fetchone()
    if row is None or row[0] != STATUS.SKIPPED or row[1] not in reasons:
        return gone
    _status, _reason, name, size, mtime, sha1, rel, root = row
    try:  # even with a stored fingerprint: queuing a file that has gone would lose its entry in the skip log
        st = os.stat(_path(root, rel, name))
    except OSError:
        return unreadable
    if st.st_size != size or int(st.st_mtime) != mtime:
        return unreadable
    refused = _not_allowed(services, name, size)
    if refused:
        return 409, {"error": refused}
    digest = _fingerprint(services, file_id, name, size, mtime, sha1, rel, root)
    if digest is None:
        return unreadable
    news: List[bool] = []
    try:
        with _deciding:
            return _settle_skipped(services, file_id, name, digest, reasons, int(services.clock()), news)
    finally:
        # Only now: told earlier, the engine could apply another computer's choice to this file while it was being
        # settled here.
        if news and services.jobs is not None:
            services.jobs.decisions_changed()


def _settle_skipped(services: Any, file_id: int, name: str, digest: bytes, reasons: Sequence[int], now: int,
                    news: List[bool]) -> Tuple[int, Dict[str, Any]]:
    """The part of :func:`upload_skipped` done one file at a time. ``news`` gets an entry if other computers' choices
    were read on the way."""
    from flickrsync.views import _computer  # views imports this module
    con = services.db.con
    gone = (409, {"error": "That file isn't waiting for that choice any more."})
    unshared = (503, {"error": "The shared Google Drive folder can't be read or written right now, so the other "
                               "computers couldn't be asked or told. Try again in a moment."})

    def queued_meanwhile() -> Tuple[int, Dict[str, Any]]:
        """The engine may have applied the same choice from another computer while this one was being made."""
        row = con.execute("SELECT status FROM files WHERE id = ?", (file_id,)).fetchone()
        return (200, {"ok": True}) if row and row[0] not in (STATUS.SKIPPED, STATUS.PROBLEM) else gone

    cur = con.execute("SELECT status, reason, flickr_id FROM files WHERE id = ?", (file_id,)).fetchone()
    if cur is None or cur[0] != STATUS.SKIPPED or cur[1] not in reasons:
        return gone
    try:
        if not _read_others(services, now, news):
            return unshared
    except OSError as exc:
        _LOG.warning("the other computers' files could not be read: %s", exc)
        return unshared
    deleted_id = cur[2] if cur[1] == REASON.DELETED else None

    decided = services.decisions.dated(digest) if services.decisions is not None else None
    if decided is not None and decided[0] == DECISION.SAME and decided[1] is not None and _listed(services, decided[1]):
        if not services.matcher.decide_same(file_id, decided[1], now):
            return gone
        return 200, {"ok": True, "flickr_id": decided[1], "message":
                     f"{name} was marked as the same as a photo already on Flickr. Nothing was sent."}

    chosen = services.matcher.chosen_t(digest)  # an earlier choice to upload, from any computer
    sent, vanished = _sent_already(services, digest, deleted_id, chosen, now)
    if sent is not None:
        reason, peer, item = sent
        if reason == REASON.CLAIMED_BY_OTHER:
            return 409, {"error": f"{_computer(services, peer)} is uploading that file now. Try again later."}
        who = f"{_computer(services, peer)} uploaded it" if reason == REASON.BY_OTHER else ""
        if not _listed(services, item):  # only the history says so: it may have been deleted since, so keep the button
            return 200, {"ok": True, "flickr_id": item, "message":
                         f"{name}: {who}, but this computer hasn't seen it on Flickr yet. Nothing was sent."}
        if not services.matcher.decide_sent(file_id, now, reason, item, peer):
            return gone
        return 200, {"ok": True, "flickr_id": item, "message":
                     f"{name} is already on Flickr{f' ({who})' if who else ''}. Nothing was sent."}

    # A choice keeps its time, however often it is pressed: a newer one would hide the upload it led to. Only once the
    # copy it produced has gone from Flickr is there something new to choose.
    if chosen is None or vanished or _deleted_since(services, digest, deleted_id, chosen):
        # "upload_again" names the deleted item, so the other apps treat it as kept by the user (spec 4.3)
        again = bool(deleted_id)
        try:
            if services.decisions is not None:
                services.decisions.record(digest, DECISION.UPLOAD_AGAIN if again else DECISION.UPLOAD,
                                          deleted_id if again else None, now)
        except OSError as exc:
            _LOG.warning("a Skipped-tab choice could not be shared: %s", exc)
            return unshared
    if not services.matcher.decide_upload(file_id, now):
        return queued_meanwhile()
    services.engine.wake("uploader")
    return 200, {"ok": True}


def _not_allowed(services: Any, name: str, size: int) -> Optional[str]:
    """Why today's type and size settings don't let this file be sent, or ``None``."""
    got = scanner.classify(name, size, scanner.Limits.from_settings(services.settings))
    reason = got[2] if got else None
    if reason == REASON.TYPE_OFF:
        return f"{'Videos' if got[0] == KIND.video else 'Photos'} are turned off in Settings."
    if reason == REASON.TOO_LARGE:
        return f"That file is over the {'video' if got[0] == KIND.video else 'photo'} size limit in Settings."
    return None


def _read_others(services: Any, now: int, news: List[bool]) -> bool:
    """Take in all the choices and upload histories that have arrived since the last look. Choices first: a newer
    upload replaces an older one only for a file the user chose to send again. ``False`` if they can't all be read: a
    folder that has gone, or a file another program holds, would otherwise read as "nothing there"."""
    for source in (services.decisions, services.peer_ledger):
        if source is None:
            continue
        if not source.shared.is_dir():
            return False
        while True:
            n = source.poll(now, limit=READ_BATCH)
            if n and source is services.decisions:
                news.append(True)  # the periodic job won't see these lines again
            if source.unreadable:
                return False
            if n < READ_BATCH:
                break
    return True


def _listed(services: Any, item: Optional[int]) -> bool:
    """Is this item in this computer's copy of the Flickr library (so: seen there, and not found deleted)?"""
    return services.db.con.execute("SELECT 1 FROM cat.photos WHERE id = ?", (item,)).fetchone() is not None


def _sent_already(services: Any, digest: bytes, deleted_id: Optional[int], after: Optional[int],
                  now: int) -> Tuple[Optional[Tuple[int, Optional[str], Optional[int]]], bool]:
    """``(sent, vanished)``. ``sent`` is ``(reason, computer, Flickr ID)`` if this content is on Flickr or being sent
    by another computer; ``after`` is an earlier choice's time, so only what was uploaded after it counts.
    ``vanished``: an upload history names a copy that has since gone from Flickr."""
    con = services.db.con
    item = services.matcher.item_with(digest, after)
    said = services.matcher.sent_by_other(Local(kind="photo", name="", sha1=digest), now, after)
    vanished = False
    if said is not None:
        reason, peer, theirs = said
        if reason == REASON.CLAIMED_BY_OTHER:
            return (reason, peer, None), False
        if not _listed(services, theirs):
            t = con.execute("SELECT t FROM peer_ledger WHERE sha1 = ?", (digest,)).fetchone()
            vanished = (theirs == deleted_id
                        or con.execute("SELECT 1 FROM cat.tombstones WHERE id = ?", (theirs,)).fetchone() is not None
                        or (t is not None and services.matcher.catalog.full_read_t > t[0] + LISTED_AFTER_S))
        if not vanished and (item is None or _listed(services, theirs)):
            return said, False
    return (None if item is None else (REASON.ON_FLICKR, None, item)), vanished


def _deleted_since(services: Any, digest: bytes, deleted_id: Optional[int], t: int) -> bool:
    """Has a copy of this content been deleted from Flickr since ``t``?"""
    return services.db.con.execute(
        "SELECT 1 FROM cat.tombstones WHERE deleted_t > ? AND (sha1 = ? OR id = ?) LIMIT 1",
        (t, digest, deleted_id)).fetchone() is not None


def decide(services: Any, file_id: int, *, same: bool, flickr_id: Optional[int] = None) -> Tuple[int, Dict[str, Any]]:
    """The user's choice for one file. Returns ``(HTTP status, body)``."""
    con = services.db.con
    row = con.execute(
        "SELECT f.status, f.name, f.size, f.mtime, f.sha1, d.path, o.path FROM files f JOIN dirs d ON d.id = f.dir_id "
        "JOIN folders o ON o.id = d.folder_id WHERE f.id = ?", (file_id,)).fetchone()
    if row is None or row[0] != STATUS.REVIEW:
        return 409, {"error": "That file isn't waiting in Review any more."}
    _status, name, size, mtime, sha1, rel, root = row
    if same:
        blob = con.execute("SELECT cands FROM review WHERE file_id = ?", (file_id,)).fetchone()
        if flickr_id is None or blob is None or flickr_id not in unpack_ids(blob[0]):
            return 400, {"error": "Choose one of the photos shown for this file."}
        if con.execute("SELECT 1 FROM cat.photos WHERE id = ?", (flickr_id,)).fetchone() is None:
            return 400, {"error": "That photo has been deleted from Flickr, so the file can't be marked as it."}
    digest = _fingerprint(services, file_id, name, size, mtime, sha1, rel, root)
    if digest is None:
        return 409, {"error": "FlickrSync couldn't read that file just now (is its drive plugged in, or did the file "
                              "change?). Try again in a moment."}
    now = int(services.clock())
    decisions = services.decisions
    with _deciding:
        now_row = con.execute("SELECT status FROM files WHERE id = ?", (file_id,)).fetchone()
        if now_row is None or now_row[0] != STATUS.REVIEW:  # settled while the file was being read: tell no one
            return 409, {"error": "That file isn't waiting in Review any more."}
        try:
            if decisions is not None:
                decisions.record(digest, DECISION.SAME if same else DECISION.UPLOAD, flickr_id if same else None, now)
        except OSError as exc:  # the shared folder: telling the other computers is part of the choice
            _LOG.warning("a Review decision could not be shared: %s", exc)
            return 503, {"error": "The shared Google Drive folder can't be written right now, so the other computers "
                                  "couldn't be told. Try again when it is back."}
        done = (services.matcher.decide_same(file_id, flickr_id, now) if same
                else services.matcher.decide_upload(file_id, now))
    if not done:
        return 409, {"error": "That file isn't waiting in Review any more."}
    if not same:
        services.engine.wake("uploader")
    return 200, {"ok": True}


def bulk(services: Any, *, same: bool, kind: Optional[str] = None) -> Dict[str, Any]:
    """The same choice for every file waiting (of one kind, or all). "Same, skip" is applied only where exactly one
    item on Flickr is the candidate; files with several or a deleted candidate are left for the user to decide one
    by one. Stops after :data:`BULK_MAX` files or :data:`BULK_SECONDS`; ``left`` says how many are still waiting."""
    where, args = "", [STATUS.REVIEW]
    if kind in ("photo", "video"):
        where, args = " AND f.kind = ?", [STATUS.REVIEW, getattr(KIND, kind)]
    rows = services.db.con.execute(
        "SELECT f.id, r.cands, r.why FROM review r JOIN files f ON f.id = r.file_id WHERE f.status = ?" + where +
        " ORDER BY r.t, f.id", args).fetchall()
    done = skipped = failed = 0
    started = time.monotonic()
    for k, (fid, blob, why) in enumerate(rows):
        if done >= BULK_MAX or time.monotonic() - started > BULK_SECONDS:
            break
        ids = unpack_ids(blob)
        if same:
            if len(ids) != 1 or why == WHY.TOMBSTONE:
                skipped += 1
                continue
            status, _body = decide(services, fid, same=True, flickr_id=ids[0])
        else:
            status, _body = decide(services, fid, same=False)
        if status == 200:
            done += 1
        elif status == 503:
            failed += 1
            break  # the shared folder is not writable; every further file would fail the same way
        else:
            failed += 1
    return {"ok": True, "done": done, "left_for_you": skipped, "failed": failed,
            "left": max(0, len(rows) - done - skipped - failed)}
