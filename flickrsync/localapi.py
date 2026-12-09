"""FlickrSync's local API for other apps on this computer (PLAN.md -> *Local API for your other apps*, spec section 12,
decisions #178 onward).

The general parts (request checks, pairing, hashed tokens, permissions, rate limits, the lookup cache) are in
:mod:`cedarwoodcommon.localapi`; this module is the FlickrSync side: it answers from FlickrSync's own records.

**The API can only ask, never act** (safety rule 14). Nothing here calls Flickr, deletes, edits, changes a setting or
writes a file. Pairing writes one row in ``state.db`` (the hash of a token) after the user has pressed **Allow** on the
dashboard; the dashboard routes that do so (:meth:`LocalApi.answer`, :meth:`LocalApi.revoke`) are the dashboard's, with
its own header check, and are not reachable with an app's token.

Part 9e-1: pairing, ``status`` and ``files/lookup`` for the files FlickrSync already knows. Part 9e-2a: upload
requests, their state and cancel (:mod:`flickrsync.uploadrequests`). Part 9e-2b: checking files it has never seen
(read-only, no network, decision #182) and the change feed (:mod:`flickrsync.changefeed`).
"""
from __future__ import annotations

import contextlib
import json
import os
import threading
import time
from typing import Any, Callable, Dict, List, Mapping, Optional, Tuple

from cedarwoodcommon import localapi as common
from cedarwoodcommon import metadata, volumes
from flickrcommon.match import Local
from flickrsync import changefeed, log, scanner, views
from flickrsync.db import HOW, MODE, REASON, STATUS
from flickrsync.uploadrequests import UploadRequests, _valid_path

_LOG = log.get("localapi")

CLIENT_HEADER = "X-FlickrSync-Client"
PERMS = common.Permissions(["check", "upload"])
MAX_LOOKUP_FILES = 1000
CHECK_BUDGET_S = 5.0  #: how long one lookup call may spend reading unknown files; the rest are asked for again
MAX_WAITING_CALLS = 3  #: change-feed calls waiting at once (one per app, and the server has 8 connections in all)
MAX_BODY = 4 << 20  #: 5,000 upload requests of long paths fit (9e-2)
PAIR_MAX_BODY = 4096  #: a pairing request is a few lines, and needs no token
#: Calls per second one app may make to one endpoint (a burst of 20 first). A pairing answer is polled every 2 s.
CALL_RATE = (10.0, 20.0)
POLL_RATE = (0.5, 3.0)
PERMISSION_WORDS = {"check": "check files", "upload": "request uploads"}

Reply = Tuple[int, Any]

#: How each reason a file is skipped is told to an app (spec 12.4).
_SKIP_REASONS = {
    REASON.LOCAL_COPY: "copy_of_local_file", REASON.MARKED_SAME: "marked_same", REASON.UNSUPPORTED: "unsupported_format",
    REASON.TOO_LARGE: "too_large", REASON.EMPTY: "empty", REASON.POSSIBLE_MATCH: "possible_match",
    # Not in the spec's list: a file kept back by the user's own "photos or videos" setting is told as the nearest one.
    REASON.TYPE_OFF: "unsupported_format",
}
_HOW_NAMES = {code: name for name, code in HOW}


class _Paired(common.PairedApps):
    """``PairedApps`` on a connection whose table already exists (made once, in :class:`_PerThreadPaired`)."""

    def __init__(self, con: Any):
        self.con = con


class _PerThreadPaired:
    """``PairedApps`` over each thread's own database connection (a connection can't be shared between threads)."""

    def __init__(self, database: Any):
        self._db = database
        self._local = threading.local()
        common.PairedApps(database.connect())  # makes the table, once; each call's thread then only uses it

    def _paired(self) -> common.PairedApps:
        con = self._db.connect()
        mine = getattr(self._local, "paired", None)
        if mine is None or mine.con is not con:
            mine = self._local.paired = _Paired(con)
        return mine

    def save(self, *a: Any, **k: Any) -> None:
        return self._paired().save(*a, **k)

    def authenticate(self, *a: Any, **k: Any) -> common.Grant:
        return self._paired().authenticate(*a, **k)

    def revoke(self, app: str) -> bool:
        return self._paired().revoke(app)

    def list(self) -> List[common.PairedApp]:
        return self._paired().list()


def _int(v: Any) -> Optional[int]:
    return v if isinstance(v, int) and not isinstance(v, bool) and v >= 0 else None


class LocalApi:
    def __init__(self, services: Any, *, clock: Callable[[], float] = time.time):
        self.services = services
        self.clock = clock
        self.paired = _PerThreadPaired(services.db)
        self.book = common.PairingBook(self.paired, PERMS)
        self.calls = common.RateLimiter(*CALL_RATE)
        self.polls = common.RateLimiter(*POLL_RATE)
        self.lookups = common.ConcurrencyGate()
        # Only the lookup of files FlickrSync doesn't track holds this (spec 12.4); an upload request never reads it.
        self.cache = common.LookupCache()
        # About 50 files a second for everyone, so lookups don't slow uploads (a burst of one call's worth first).
        self.unknown_checks = common.RateLimiter(common.UNKNOWN_CHECKS_PER_S, common.MAX_UNKNOWN_CHECKS, max_keys=1)
        self.requests = UploadRequests(services)
        self.feed = changefeed.ChangeFeed(self._watch, clock)
        # A waiting call holds one of the server's 8 connections for up to 30 s, and the dashboard needs the rest.
        self.waiting = common.ConcurrencyGate(MAX_WAITING_CALLS, retry_after=5)
        self.accepting = common.ConcurrencyGate(1)  # one request of up to 5,000 files is taken at a time

    # ------------------------------------------------------------------------------------------- the server side

    def _watch(self, changed: Optional[Callable[[int], None]], lost: Optional[Callable[[], None]]) -> None:
        self.services.db.on_file_change = changed
        self.services.db.on_changes_lost = lost

    def check(self, method: str, headers: Mapping[str, str], port: int) -> str:
        """The calling app's name, or :class:`common.ApiError` (Host, Origin, client header, JSON type)."""
        return common.check_request(method, headers, port=port, client_header=CLIENT_HEADER)

    def body_limit(self, path: str) -> int:
        """The most bytes a call to ``path`` may send: a pairing request is tiny, the rest may list thousands of files."""
        return PAIR_MAX_BODY if path.rstrip("/") == "/api/v1/pair" else MAX_BODY

    def admit(self, app: str, path: str, headers: Mapping[str, str]) -> Optional[common.Grant]:
        """The grant for a call, checked before its body is read (nobody without a token makes FlickrSync read 4 MB).
        Pairing needs no token, so it gets ``None``."""
        if path[len("/api/v1/"):].split("/")[:1] == ["pair"]:
            return None
        return self.paired.authenticate(common.bearer_token(headers), app, int(self.clock()))

    def call(self, app: str, method: str, path: str, query: Mapping[str, str], headers: Mapping[str, str],
             raw: bytes, grant: Optional[common.Grant] = None) -> Reply:
        """Answer one call as ``(status, body)``. A refusal is raised as :class:`common.ApiError`, which the server
        turns into its answer (with ``Retry-After`` for a 429); anything unexpected is left to the server's 500."""
        now = self.clock()
        parts = [p for p in path[len("/api/v1/"):].split("/") if p]
        if parts[:1] == ["pair"] and len(parts) in (1, 2):
            return self._pairing(app, method, parts, raw, now)
        name = "/".join(parts)
        if parts[:1] == ["uploads"] and len(parts) in (1, 2):
            return self._uploads(app, method, parts, raw, headers, grant, now)
        if name == "changes":
            return self._changes(app, method, query, headers, grant, now)
        routes = {"status": ("GET", self._status), "files/lookup": ("POST", self._lookup)}
        if name not in routes:
            raise common.ApiError(404, "not_found", "That isn't a call this API has")
        if routes[name][0] != method:
            raise common.ApiError(405, "bad_request", f"Use {routes[name][0]} for {name}")
        grant = grant or self.paired.authenticate(common.bearer_token(headers), app, int(now))
        self.calls.check(f"{app}:{name}", now)
        common.require(grant, PERMS, "check")
        return routes[name][1](grant, self._json(raw))

    def _uploads(self, app: str, method: str, parts: List[str], raw: bytes, headers: Mapping[str, str],
                 grant: Optional[common.Grant], now: float) -> Reply:
        """Upload requests (spec 12.5, 12.6): ``POST /uploads``, ``GET`` and ``DELETE /uploads/<id>``."""
        want = "POST" if len(parts) == 1 else None
        if method not in ((want,) if want else ("GET", "DELETE")):
            raise common.ApiError(405, "bad_request", f"Use {want or 'GET or DELETE'} for {'/'.join(parts)}")
        grant = grant or self.paired.authenticate(common.bearer_token(headers), app, int(now))
        self.calls.check(f"{app}:uploads", now)
        common.require(grant, PERMS, "upload")
        if len(parts) == 1:
            body = self._json(raw)
            with self.accepting:
                return self.requests.accept(app, body, _Known(self.services))
        if method == "DELETE":
            return self.requests.cancel(app, parts[1])
        return self.requests.status(app, parts[1], _Known(self.services))

    def _changes(self, app: str, method: str, query: Mapping[str, str], headers: Mapping[str, str],
                 grant: Optional[common.Grant], now: float) -> Reply:
        """``GET /changes?since=<cursor>`` (spec 12.7): what changed, waiting up to 30 seconds if nothing has yet."""
        if method != "GET":
            raise common.ApiError(405, "bad_request", "Use GET for changes")
        grant = grant or self.paired.authenticate(common.bearer_token(headers), app, int(now))
        self.calls.check(f"{app}:changes", now)
        common.require(grant, PERMS, "check")
        since = query.get("since")
        if not since:
            raise common.bad_request("'since' is needed: a cursor, or 0 for a new one")
        feed = self.feed
        feed.start()
        if since == "0":
            return 200, {"cursor": feed.cursor(), "changes": []}
        number = feed.check(since)
        if number is None:
            return 200, {"reset": True, "cursor": feed.cursor()}
        known = _Known(self.services)
        deadline = time.monotonic() + changefeed.WAIT_S
        ticket = None
        try:
            with contextlib.ExitStack() as stack:
                while True:
                    ids, more, last = feed.since(number)
                    changes = [told for told in (known.change(i, app) for i in ids) if told is not None]
                    if changes or more:
                        out: Dict[str, Any] = {"cursor": feed.cursor(last), "changes": changes}
                        if more:
                            out["more"] = True
                        return 200, out
                    if ids:  # all of them hidden from this app (another app's requests): go on past them
                        number = last
                        continue
                    if ticket is None:  # one of at most 3 waiting calls, and this app's only one
                        stack.enter_context(self.waiting)
                        ticket = feed.begin(app)
                    left = deadline - time.monotonic()
                    if left <= 0 or feed.wait(ticket, number, left) != "changed":
                        return 200, {"cursor": feed.cursor(number), "changes": []}
                    if not feed.valid(number):  # it fell off the end, or changes were lost, while we waited
                        return 200, {"reset": True, "cursor": feed.cursor()}
        finally:
            if ticket is not None:
                feed.end(app, ticket)

    def close(self) -> None:
        """FlickrSync is stopping: end the waiting calls."""
        self.feed.close()

    @staticmethod
    def _json(raw: bytes) -> Any:
        if not raw:
            return {}
        try:
            return json.loads(raw.decode("utf-8"))
        except (ValueError, UnicodeDecodeError, RecursionError):  # RecursionError: a body of thousands of "["
            raise common.bad_request("The body isn't valid JSON")

    # ------------------------------------------------------------------------------------------------- pairing

    def _pairing(self, app: str, method: str, parts: List[str], raw: bytes, now: float) -> Reply:
        if method == "POST" and len(parts) == 1:
            self.polls.check(f"{app}:pair", now)
            return 200, self.book.request(self._json(raw), app, int(now))
        if method == "GET" and len(parts) == 2:
            self.polls.check(f"{app}:pair-poll", now)
            return 200, self.book.poll(parts[1], app, int(now))
        raise common.ApiError(405, "bad_request", "Wrong method")

    # --------------------------------------------------------------------------------------------------- status

    def _status(self, grant: common.Grant, body: Any) -> Reply:
        s = self.services
        kind = views.status(s)["kind"]
        state = {"setup": "setup", "reading": "recovering", "paused": "paused", "running": "running"}[kind]
        return 200, {"api": 1, "flickrsync_version": s.version, "account_nsid": s.nsid, "computer": s.computer_name,
                     "state": state, "uploads_allowed": kind == "running" and not s.user_paused,
                     "allowed": PERMS.to_names(grant.perms)}

    # ---------------------------------------------------------------------------------------------- file lookup

    def _lookup(self, grant: common.Grant, body: Any) -> Reply:
        files = body.get("files") if isinstance(body, dict) else None
        if not isinstance(files, list):
            raise common.bad_request("'files' must be a list")
        if len(files) > MAX_LOOKUP_FILES:
            raise common.ApiError(413, "too_many_files", f"At most {MAX_LOOKUP_FILES} files in one call")
        check_unknown = isinstance(body, dict) and body.get("check_unknown") is True
        wanted: List[Tuple[str, str, int, int]] = []
        for f in files:
            vol, path = (f.get("vol"), f.get("path")) if isinstance(f, dict) else (None, None)
            size, mtime = (_int(f.get("size")), _int(f.get("mtime"))) if isinstance(f, dict) else (None, None)
            if not isinstance(vol, str) or not 0 < len(vol) <= 64 or not _valid_path(path) or size is None or mtime is None:
                raise common.bad_request("Every file needs 'vol', 'path', 'size' and 'mtime'")
            wanted.append((vol, path, size, mtime))
        with self.lookups:  # at most 2 at a time; a third gets 429
            known = _Known(self.services)
            answers: List[Optional[dict]] = [known.answer(*w) for w in wanted]
            unknown = [i for i, a in enumerate(answers) if a is None]
            checked = self._check_unknown(known, [(i, *wanted[i]) for i in unknown]) if check_unknown and unknown else {}
            results = []
            for i, answer in enumerate(answers):
                if answer is None:
                    answer = checked.get(i) or {"state": "unknown", "reason": "not_checked"}
                results.append(dict(i=i, **answer))
        return 200, {"results": results}

    def _check_unknown(self, known: "_Known", items: List[Tuple[int, str, str, int, int]]) -> Dict[int, dict]:
        """Answers for files FlickrSync has no record of (spec 12.4). The cache is asked first, and a hit costs nothing;
        only the misses count towards the 200 per call, and only a file that is really read counts towards the 50 a
        second. A call stops reading after :data:`CHECK_BUDGET_S`. Nothing is written, queued or sent."""
        now = self.clock()
        out: Dict[int, dict] = {}
        misses = []
        for item in items:
            hit = self.cache.get(item[1:], now)
            if hit is not None:
                out[item[0]] = dict(hit)
            else:
                misses.append(item)
        todo, _later = common.split_unknown(misses)
        if not todo:
            return out
        mounts = self.requests._mounts()
        limits = self.requests._limits()
        stop = time.monotonic() + CHECK_BUDGET_S
        spent = False  # the rate or the time is used up: files that need no read are still answered
        for i, vol, path, size, mtime in todo:
            mount = mounts.get(vol)
            if mount is None:
                out[i] = {"state": "unknown", "reason": "not_found"}
                continue
            if not self.services.drive_is_up(mount):  # a removable drive isn't woken for a file we don't track
                continue
            if spent or time.monotonic() >= stop or self.unknown_checks.allow("all", self.clock()):
                spent = True  # over the rate or the time: the rest are asked for again later
                continue
            answer = self._check_file(known, mount, limits, vol, path, size, mtime)
            out[i] = answer
            if answer.get("reason") not in ("not_found", "unreadable"):  # a file that is there is cached
                self.cache.put((vol, path, size, mtime), answer, self.clock())
        if self.services.local_apps is not None:
            self.services.local_apps.release()  # on Windows another app can't replace its fingerprint file while we hold it
        return out

    def _check_file(self, known: "_Known", mount: str, limits: Any, vol: str, path: str,
                    size: int, mtime: int) -> dict:
        """The answer for one unknown file on a drive that is there."""
        full = os.path.join(mount, *path.split("/"))
        try:
            if os.path.commonpath([os.path.normcase(os.path.abspath(full)),
                                   os.path.normcase(os.path.abspath(mount))]) != os.path.normcase(os.path.abspath(mount)):
                return {"state": "unknown", "reason": "not_found"}  # a piece such as ".." or "C:" leads off the drive
            st = os.stat(full)
        except (OSError, ValueError):
            return {"state": "unknown", "reason": "not_found"}
        if not os.path.isfile(full):
            return {"state": "unknown", "reason": "not_found"}
        # The app's own size and time are only a key; what is read is the file itself.
        real_size, real_mtime = int(st.st_size), int(st.st_mtime)
        cls = scanner.classify(os.path.basename(path), real_size, limits)
        if cls is None or cls[1] != STATUS.PENDING:
            why = {REASON.EMPTY: "empty", REASON.TOO_LARGE: "too_large"}.get(cls[2] if cls else None, "unsupported_format")
            return {"state": "skipped", "reason": why}
        try:
            info = metadata.read_media(full)
        except OSError:
            return {"state": "unknown", "reason": "unreadable"}
        if info is None:
            return {"state": "skipped", "reason": "unsupported_format"}
        local_apps = self.services.local_apps
        sha1 = local_apps.fingerprint(vol, path, real_size, real_mtime) if local_apps is not None else None
        width, height = info.display_size
        local = Local(kind=info.kind, name=os.path.basename(path), format=info.format, width=width, height=height,
                      taken=info.taken, size=real_size, sha1=sha1)
        status, extra = self.services.matcher.classify(local, int(self.clock()))
        if status == STATUS.QUEUED:
            return {"state": "not_on_flickr"}
        if status == STATUS.REVIEW or extra.get("reason") == REASON.POSSIBLE_MATCH:
            ids = (extra.get("review") or (None, ()))[1]
            return {"state": "unknown", "reason": "possible_match", "flickr_ids": [str(i) for i in ids]}
        row = (real_size, real_mtime, status, extra.get("reason"), extra.get("how"), extra.get("flickr_id"),
               extra.get("peer"), 0, None)
        return known._told(row)

    # ------------------------------------------------------------------------- the dashboard's side (Settings)

    def pairing_section(self) -> Dict[str, Any]:
        """What Settings › Your other photo apps shows: requests waiting for the user, and apps already allowed."""
        now = int(self.clock())
        words = lambda bits: [PERMISSION_WORDS[n] for n in PERMS.to_names(bits)]  # noqa: E731
        return {
            "pending": [{"id": p.id, "app": p.app, "name": p.name, "version": p.version, "wants": PERMS.to_names(p.wants),
                         "wants_text": words(p.wants)} for p in self.book.pending(now)],
            "paired": [{"app": a.app, "name": a.name, "version": a.version, "perms": PERMS.to_names(a.perms),
                        "paired_t": a.paired_t, "last_used_t": a.last_used_t} for a in self.paired.list()],
        }

    def answer(self, pairing_id: str, choice: str) -> bool:
        """The user's answer to a request: ``allow`` (what it asked for), ``check`` (only checking) or ``deny``."""
        now = int(self.clock())
        if choice == "deny":
            return self.book.deny(pairing_id, now)
        if choice == "allow":
            return self.book.approve(pairing_id, list(PERMS.bits), now)
        if choice == "check":
            return self.book.approve(pairing_id, ["check"], now)
        raise ValueError(choice)

    def revoke(self, app: str) -> bool:
        done = self.paired.revoke(app)
        if done:
            self.requests.forget_app(app)  # what it asked for and hasn't started comes off the list
        return done


class _Known:
    """Answers about files FlickrSync already has a record of, from ``state.db`` (nothing is read from the files)."""

    def __init__(self, services: Any):
        self.s = services
        self.con = services.db.connect()
        self._folders: Dict[str, List[Tuple[int, str]]] = {}
        self._dirs: Dict[Tuple[int, str], Optional[int]] = {}

    def _roots(self, vol: str) -> List[Tuple[int, str]]:
        """This computer's folders on the volume, each with its path from the volume root."""
        if vol not in self._folders:
            out = []
            for fid, path in self.con.execute("SELECT id, path FROM folders WHERE vol = ?", (vol,)).fetchall():
                info = self.s.volume_for(path)
                if info is None:
                    continue
                try:
                    out.append((fid, volumes.path_on_volume(path, info.mount)))
                except ValueError:  # the folder is the volume's root
                    if os.path.abspath(path) == os.path.abspath(info.mount):
                        out.append((fid, ""))
            self._folders[vol] = out
        return self._folders[vol]

    def _row(self, vol: str, path: str) -> Optional[tuple]:
        dirpath, _, name = path.rpartition("/")
        for fid, root in self._roots(vol):
            if root and not (dirpath + "/").startswith(root + "/"):
                continue
            inside = dirpath[len(root) + 1:] if root else dirpath
            if root and dirpath == root:
                inside = ""
            key = (fid, inside)
            if key not in self._dirs:
                got = self.con.execute("SELECT id FROM dirs WHERE folder_id = ? AND path = ?", key).fetchone()
                self._dirs[key] = got[0] if got else None
            if self._dirs[key] is None:
                continue
            row = self.con.execute(
                "SELECT f.size, f.mtime, f.status, f.reason, f.how, f.flickr_id, f.peer, f.id, r.cands "
                "FROM files f LEFT JOIN review r ON r.file_id = f.id WHERE f.dir_id = ? AND f.name = ?",
                (self._dirs[key], name)).fetchone()
            if row is not None:
                return row
        return None

    def _url(self, flickr_id: int) -> Optional[str]:
        nsid = self.s.nsid
        return f"https://www.flickr.com/photos/{nsid}/{flickr_id}" if nsid else None

    def _by(self, peer: Optional[str]) -> Optional[str]:
        if peer is None:
            return self.s.computer_name
        for p in self.s.peer_info or []:
            if getattr(p, "id", None) == peer:
                return getattr(getattr(p, "hb", None), "name", None)
        return None

    def answer(self, vol: str, path: str, size: int, mtime: int) -> Optional[dict]:
        """The spec's answer for a file, or ``None`` when FlickrSync has no record of it, or its size or modified time
        differ from the record (it counts as changed, so it isn't answered from the old record; spec 12.4)."""
        row = self._row(vol, path)
        if row is None:
            return None
        if row[0] != size or row[1] != mtime:
            return None
        return self._told(row)

    def in_folder_user_added(self, vol: str, path: str) -> bool:
        """Is the file in a folder the user watches or uploads once (not in the hidden one for requested files)?"""
        row = self._row(vol, path)
        if row is None:
            return False
        got = self.con.execute("SELECT o.mode FROM files f JOIN dirs d ON d.id = f.dir_id "
                               "JOIN folders o ON o.id = d.folder_id WHERE f.id = ?", (row[7],)).fetchone()
        return got is not None and got[0] != MODE.REQUESTED

    def file_id(self, vol: str, path: str) -> Optional[int]:
        """The ID of the record of a file, if FlickrSync has one."""
        row = self._row(vol, path)
        return row[7] if row else None

    def change(self, file_id: int, app: str) -> Optional[dict]:
        """One entry of the change feed for ``app``: the file's place and its state now. ``None`` when the file is gone,
        its folder isn't on a known drive, or it is a file another app requested (spec 12.7)."""
        row = self.con.execute(
            "SELECT o.path, o.vol, o.mode, d.path, f.name FROM files f JOIN dirs d ON d.id = f.dir_id "
            "JOIN folders o ON o.id = d.folder_id WHERE f.id = ?", (file_id,)).fetchone()
        if row is None or not row[1]:
            return None
        root, vol, mode, dirpath, name = row
        if mode == MODE.REQUESTED and self.con.execute(
                "SELECT 1 FROM api_request_files rf JOIN api_requests r ON r.id = rf.request_id "
                "WHERE rf.file_id = ? AND r.app = ?", (file_id, app)).fetchone() is None:
            return None
        info = self.s.volume_for(root)
        if info is None:
            return None
        full = os.path.join(root, *dirpath.split("/"), name) if dirpath else os.path.join(root, name)
        try:
            path = volumes.path_on_volume(full, info.mount)
        except ValueError:
            return None
        told = self.describe_file(file_id)
        return None if told is None else dict(vol=vol, path=path, **told)

    def describe_file(self, file_id: int) -> Optional[dict]:
        """The spec's answer for a record by its ID (an upload request's files), whatever its size or time now."""
        row = self.con.execute(
            "SELECT f.size, f.mtime, f.status, f.reason, f.how, f.flickr_id, f.peer, f.id, r.cands "
            "FROM files f LEFT JOIN review r ON r.file_id = f.id WHERE f.id = ?", (file_id,)).fetchone()
        return self._told(row) if row else None

    def _told(self, row: tuple) -> dict:
        _size, _mtime, status, reason, how, flickr_id, peer, _fid, cands = row

        def on_flickr() -> dict:
            out: Dict[str, Any] = {"state": "on_flickr"}
            if flickr_id:
                out["flickr_id"] = str(flickr_id)
                url = self._url(flickr_id)
                if url:
                    out["url"] = url
            if how in _HOW_NAMES:
                out["how"] = _HOW_NAMES[how]
            # "by" only when FlickrSync uploaded it (spec 12.4): not for an item that was already on Flickr
            by = self._by(peer) if status == STATUS.UPLOADED or (reason == REASON.BY_OTHER and peer) else None
            if by:
                out["by"] = by
            return out

        if status == STATUS.UPLOADED:
            return on_flickr()
        if status in (STATUS.PENDING, STATUS.QUEUED, STATUS.CLAIMED):
            return {"state": "queued"}
        if status == STATUS.UPLOADING:
            return {"state": "uploading"}
        if status == STATUS.REVIEW:
            return {"state": "review"}
        if status == STATUS.PROBLEM:
            return {"state": "unknown", "reason": "unreadable"}
        if status == STATUS.SKIPPED:
            if reason in (REASON.ON_FLICKR, REASON.BY_OTHER):
                return on_flickr()
            if reason == REASON.CLAIMED_BY_OTHER:
                return {"state": "queued"}  # another computer is uploading it
            if reason == REASON.DELETED:
                out = {"state": "deleted_on_flickr"}
                if flickr_id:
                    out["flickr_id"] = str(flickr_id)
                return out
            if reason in _SKIP_REASONS:
                out = {"state": "skipped", "reason": _SKIP_REASONS[reason]}
                if reason == REASON.POSSIBLE_MATCH:
                    from flickrsync.db import unpack_ids
                    ids = unpack_ids(cands) if cands else ((flickr_id,) if flickr_id else ())
                    out["flickr_ids"] = [str(i) for i in ids]
                return out
        return {"state": "unknown", "reason": "not_checked"}
