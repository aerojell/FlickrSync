"""Uploads one file at a time through every check (PLAN.md -> *Uploading*, *Upload protocol*).

This module has no threads. The engine (step 5d) calls three methods on its own schedule:

* ``claim_next``: takes files that are *waiting to upload*, fingerprints them, checks them against the
  user's decisions, other computers' ledgers and the catalog, and writes a claim for each one
  that is still to be uploaded (status *Claim settling*).
* ``settle``: after the claim wait, resolves the claims with every other computer's claims. Losers are
  deferred ("Claimed by <computer>"); winners become ready to upload.
* ``keep_claims`` renews our claims, releases those we won't use and starts over those we let lapse;
  ``review_deferred`` looks again at files left to another computer (decision #160).
* ``upload_next``: takes one ready file, checks it still is what was claimed, checks again with
  its fingerprint, waits for the API allowance, writes "upload started" to this computer's ledger,
  removes people tags or converts HEIC in memory, uploads, then writes "upload finished".

The order matters: the claim's key is the file's SHA-1, so a file is fingerprinted before it is
claimed. Before the upload its size, modified time, type and date must still match, and the bytes are
fingerprinted again as they are sent: the last piece only goes out if they match (decision #277).

Nothing here changes a local file or calls Flickr except the upload itself (safety rules 1, 4).
Everything held in memory has a fixed size: at most ``READY_MAX`` files ready, ``RETRY_MAX`` retry
timers and ``LEDGER_BACKLOG`` ledger lines waiting for the shared folder (files that can't be read are
counted by ``matcher.Unread``).

Standard library only; Python 3.14+.
"""
from __future__ import annotations

import hashlib
import io
import json
import os
import threading
import time
from dataclasses import dataclass, field
from typing import Any, Callable, Collection, Dict, FrozenSet, List, Optional, Set, Tuple

from cedarwoodcommon import files as cfiles
from cedarwoodcommon import metadata
from flickrcommon import exchange
from flickrcommon import flickrclient as fc
from flickrcommon.match import Local
from flickrsync import flickr, heic, people, scanner, stats, strip
from flickrsync import log as _log
from flickrsync.db import EVENT, FORMAT, HOW, KIND, LEVEL, MODE, REASON, STATUS, WORKING_MAX, Database
from flickrsync.matcher import _FORMAT_CODE, WAIT, Matcher, _kind_code, cant_read_message
from flickrsync.parallel import Job, Parallelism, SpeedLimiter, Throttled
from flickrsync.shared import Claims, plain_name

CLAIM_AHEAD = 100  #: files claimed ahead of the upload queue at most
READY_MAX = 50  #: claimed files that won and wait for their turn
RENEW_S = 2 * 3600  #: our claim is written again this often (it lapses after 6 hours)
REMAKE_S = 4 * 3600  #: one not written for this long (sleep, shutdown, a restore) starts over
DEFERRED_LOOK_S = 600  #: files left to another computer are looked at again this often
DEFERRED_BATCH = 200  #: ... this many at a time
CLAIM_PASS_S = 30  #: a claim pass ends after this long (picture downloads), so claims are written promptly
PICTURE_FAILS_PER_PASS = 3  #: failed picture downloads that end a claim pass (decision #220)
PICTURE_WAIT_S = 30 * 60  #: a file whose picture download failed is left alone this long
PICTURE_WAIT_MAX = 500  #: files remembered as waiting for that; the oldest go first
RETRY_MAX = 500
RETRY_FIRST_S = 60
RETRY_LAST_S = 3600
DEFERRED_S = 300  #: a file on a drive that doesn't answer is looked at again after this long
LEDGER_BACKLOG = 500
UNREAD_PER_FOLDER = 5  #: after this many unreadable files in one look, the folder is left until the next
LEDGER_BATCH_S = 10  #: "upload finished" and "failed" lines are written at most this often (decision #77)
LOST_KEY = "recover_lost"  #: app state: JSON {file id: first recovery look}, one entry per *Uploading* file (decision #244)
#: why Flickr stopped the uploads (``Uploader.block``); ``waitreason`` has the status bar's words for each
BLOCK_FULL = "Flickr says the account's upload limit is reached"
BLOCK_LOGIN = "Flickr rejected the login"
BLOCK_SECURE = "Flickr requires a secure connection"
FULL_RETRY_S = 3600  #: after Flickr said the account is full, one file is tried again this often (decision #305)
TRIAL_AHEAD = 10  #: files claimed for that, so a damaged one doesn't cost another claim wait; still sent one at a time
TRIAL_BATCH = 50  #: finding the smallest reads every waiting file, so this many are taken from one look
TRIAL_LOOK_S = 60  #: and with none to claim, the next look is this much later
RECOVER_WAIT_S = 30 * 60  #: an interrupted upload not yet in the library list may still be on its way to appearing
RECOVER_GIVE_UP_S = 6 * 3600  #: ... and one that can't be confirmed after this long goes to Problems
HASH_CHUNK = 1 << 20
MISMATCH_TRIES = 3  #: a file whose content isn't what was fingerprinted this often in a row is a Problem (decision #277)
MISMATCH_MAX = 500  #: files remembered for that; the oldest go first
MATCH_HASH_MAX = 200 << 20  #: a matched file over this size is not fingerprinted afterwards (decision #211)
MATCH_HASH_HOWS = ("strong", "size", "heic", "video")  #: the rules whose matches get a fingerprint afterwards
MESSAGE_MAX = 200

#: Flickr's upload error codes, as listed on flickr.com/services/api/upload.api.html (read 24 Nov 2026; decision #88).
#: Anything not named here is a refusal of that one file and becomes a Problem with Flickr's own message, for
#: example 2 no photo, 4 filesize zero, 5 filetype not recognised, 7 video upload limit, 8 filesize too large,
#: 9 duplicate detected, 15 non-safe content.
_FULL = {6}  #: "Upload limit reached"
_LOGIN = {96, 97, 98, 99, 100}  #: invalid or missing signature, login failed / invalid token, insufficient permissions, invalid API key
_SECURE = {95}  #: "SSL is required"
#: Temporary on Flickr's side: 0 video uploads disabled, 3 general failure, 14 auto upload / server at capacity,
#: 105 service unavailable, 106 write failed, and a failure reply with no code. Tried again with a growing wait, but
#: only ``MAX_CODE_TRIES`` times, then it is a Problem (a file Flickr keeps failing on must not wait forever).
_TRANSIENT = {0, 3, 14, 105, 106, fc.UNKNOWN_CODE}
MAX_CODE_TRIES = 6
#: One file is not retried for ever (decision #274). Tries in a row, ``DEFERRED_S`` apart, with its size and time
#: unreadable while its drive is there, before it is a Problem.
STAT_TRIES = 12
#: Sends with no answer from Flickr, and not found in the library list, before the file waits for the user.
LOST_TRIES = 6
#: App state: JSON {file id: [count, what the file was]}. ``COUNTS_MAX`` entries at most (under 50 KB).
STAT_COUNT_KEY = "retry_unreadable"
LOST_COUNT_KEY = "retry_lost"
COUNTS_MAX = 500
#: After this many failed tries for a reason on our side or the line (not Flickr's error codes, not a 429), the claim
#: is released and the file waits ``GIVE_WAY_S`` before we claim it again, so another computer can take it.
GIVE_WAY_TRIES = 6
GIVE_WAY_S = 3600

_CONTENT_TYPE = {"jpg": "image/jpeg", "png": "image/png", "gif": "image/gif", "tiff": "image/tiff",
                 "heic": "image/heic", "mp4": "video/mp4", "mov": "video/quicktime"}
_FORMAT_NAME = {code: name for name, code in FORMAT}


@dataclass
class ClaimResult:
    claimed: int = 0
    skipped: int = 0  #: found to be on Flickr, uploaded by another computer, a local copy, or decided in Review
    changed: int = 0  #: size or time changed; sent back to be checked again
    vanished: int = 0
    deferred: int = 0  #: unreadable now (unplugged drive); stays waiting
    error: Optional[str] = None  #: the claim couldn't be written (shared folder unreachable)


@dataclass
class SettleResult:
    won: int = 0
    lost: int = 0
    renewed: int = 0
    error: Optional[str] = None


@dataclass
class UploadResult:
    """What ``upload_next`` did. ``kind`` is one of: ``idle`` (nothing ready), ``paused`` (``message`` says
    why), ``waiting`` (API allowance used up; try again in ``wait_s``), ``uploaded``, ``skipped``,
    ``vanished``, ``changed``, ``deferred``, ``limited`` (files are ready but none may start now: the
    number at once, a large file, or a removable drive), ``retry`` (will try again), ``uncertain`` (all
    sent but no answer: it stays *Uploading* until crash recovery has checked the library), ``problem``."""
    kind: str
    file_id: Optional[int] = None
    flickr_id: Optional[int] = None
    message: str = ""
    wait_s: int = 0
    size: int = 0
    media: Optional[int] = None  #: KIND code
    upload_ms: int = 0  #: sending the bytes
    wait_ms: int = 0  #: after the last byte, until Flickr answered
    hash_ms: Optional[int] = None
    check_ms: Optional[int] = None
    throttled: bool = False  #: Flickr said 429


@dataclass
class RecoverResult:
    from_ledger: int = 0  #: our own history already says it finished
    found: int = 0  #: the library list has it
    requeued: int = 0  #: not on Flickr after the wait; waiting to upload again
    waiting: int = 0  #: too soon to tell
    problems: int = 0  #: couldn't be confirmed; the user decides
    refreshed: bool = False


@dataclass
class _Row:
    id: int
    name: str
    size: int
    mtime: int
    kind: Optional[int]
    fmt: Optional[int]
    sha1: Optional[bytes]
    status: int
    folder_id: int
    rel: str
    root: str
    vol: Optional[str]
    tags: Optional[str] = None  #: the folder's own tags (JSON), upload once only

    @property
    def path(self) -> str:
        return os.path.join(self.root, *self.rel.split("/"), self.name) if self.rel else os.path.join(self.root, self.name)

    @property
    def rel_path(self) -> str:
        return f"{self.rel}/{self.name}" if self.rel else self.name


_SELECT = ("SELECT f.id, f.name, f.size, f.mtime, f.kind, f.fmt, f.sha1, f.status, d.folder_id, d.path, o.path, o.vol, "
           "o.tags FROM files f JOIN dirs d ON d.id = f.dir_id JOIN folders o ON o.id = d.folder_id ")


MISMATCHED = "This file's content keeps changing or can't be read reliably"
UNCONFIRMED = "Upload was interrupted and couldn't be confirmed on Flickr"


def sha1_of(path: str, stop: Optional[Callable[[], bool]] = None) -> Optional[bytes]:
    """SHA-1 of a file, read in pieces. ``None`` if ``stop`` says so part-way."""
    h = hashlib.sha1()
    with open(path, "rb") as f:
        while True:
            chunk = f.read(HASH_CHUNK)
            if not chunk:
                return h.digest()
            h.update(chunk)
            if stop is not None and stop():
                return None


def _short(text: object) -> str:
    return " ".join(str(text).split())[:MESSAGE_MAX]


CLAIMS_FOLDER_KEY = "claims_folder"  #: app state: the claims folder our waiting claims were written to
CLAIMS_MOVED_KEY = "claims_moved_t"  #: app state: when it last changed; nothing settles until a claim wait after

log = _log.get("uploader")

NAMES_UNREADABLE = ("Your Names to remove list can't be read with this computer's API secret. Check the API key in "
                    "Setup, or start a new list in Settings.")


class Uploader:
    def __init__(self, database: Database, matcher: Matcher, client: Any, claims: Claims,
                 ledger: exchange.LedgerWriter, computer_id: str, computer_name: str,
                 setting: Callable[[str], Any], *,
                 pause_reason: Callable[[], Optional[str]] = lambda: None,
                 budget_wait: Callable[[int], int] = lambda now: 0,
                 parallel: Optional[Parallelism] = None, limiter: Optional[SpeedLimiter] = None,
                 cap_kbs: Callable[[], int] = lambda: 0, is_removable: Callable[[str], bool] = lambda root: False,
                 clock: Callable[[], float] = time.monotonic,
                 fingerprint: Optional[Callable[["_Row"], Optional[bytes]]] = None,
                 people_names: Callable[[], FrozenSet[str]] = frozenset):
        self._people_names = people_names  # the names to remove; raises people.Unreadable
        self.db = database
        self.matcher = matcher
        self.client = client
        self.claims = claims
        self.ledger = ledger
        self.me = computer_id
        self.name = computer_name
        self.setting = setting
        self._pause_reason = pause_reason
        self._budget_wait = budget_wait
        self._clock = clock
        self._fingerprint = fingerprint  # another app's SHA-1 for this exact file (size and time match), or None
        self._parallel = parallel
        self._limiter = limiter
        self._cap_kbs = cap_kbs
        self._is_removable = is_removable
        self._lock = threading.RLock()  # uploads run on several threads; guards the lists below
        self._active: Dict[int, Job] = {}
        self._timing: Dict[int, Tuple[int, int]] = {}  # file id -> (hash ms, check ms), for files claimed ahead
        self._ready: List[int] = []
        self._retry: Dict[int, Tuple[int, int]] = {}  # file id -> (not before, tries)
        self._picture_wait: Dict[int, int] = {}  # file id -> not before, after a failed picture download (``PICTURE_WAIT_MAX``)
        self._mismatch: Dict[int, Tuple[int, int, int]] = {}  # file id -> (times in a row its content wasn't what was fingerprinted, size, mtime) (``MISMATCH_MAX``)
        self._claim_hold = 0  # no claiming until then: the image server keeps failing
        self._backlog: List[exchange.LedgerLine] = []  # lines waiting to be written (batched, or the folder was busy)
        self._ledger_t = clock()  # when the ledger was last written
        self._ledger_down = False  # the last write failed (so one line is logged per outage)
        self._ledger_dropped = 0  # lines lost to a full queue since the last write
        self._hash_last = 0  # where the next ``hash_matches`` starts (file id), so skipped rows can't starve the rest
        self._ledger_io = threading.Lock()  # one ledger write at a time; never taken while holding ``_lock`` first
        self._deferred_at: Optional[Tuple[int, int]] = None  # (status_t, id) reached in the current look
        self._deferred_t: Optional[int] = None  # when the last look at the deferred files began
        self._inflight: Set[int] = set()
        self._rewires = 0
        self._taken: Dict[int, int] = {}  # file id -> ``_rewires`` when a worker took it
        self._lost: Dict[int, Tuple[int, int]] = self._load_lost()  # file id -> (first recovery look, status_t of that *Uploading*): one per *Uploading* file, rebuilt each look, kept across restarts; guarded by ``_lock``
        self._lost_saved = json.dumps({k: list(v) for k, v in self._lost.items()}, sort_keys=True)
        self._move_lock = threading.Lock()  # one ``move_claims`` at a time
        self.block: Optional[str] = None  #: set when Flickr says the login failed or the account is full
        self._block_full = False  # the block is "account full", which can end without us being told
        self._block_t: Optional[int] = None  # when ``try_again`` first saw it
        self._asked = False  # the user pressed Resume: lift it at the next look
        self._trial = False  # a block was lifted to see if Flickr takes files again: one at a time until one is uploaded
        self._trial_look = 0  # no claiming for the trial before this time
        self._before: Set[int] = set()  # files being sent when the trial began: their result says nothing about now

    def rewire(self, client: Any, claims: Claims, ledger: exchange.LedgerWriter, computer_name: str) -> None:
        """The login or the shared folder changed. This stays the same object, so it still knows what it is sending
        and what history is waiting to be written (decision #155). As at a start, claims are settled again (also
        for a file a worker puts back afterwards), retry waits are forgotten and a block is cleared."""
        with self._lock:
            self.client, self.claims, self.ledger, self.name = client, claims, ledger, computer_name
            self._rewires += 1
            self._ready.clear()
            self._retry.clear()
            self._picture_wait.clear()
            self._claim_hold = 0
            self._lift(trial=False)

    # ------------------------------------------------------------- helpers

    def _order(self) -> str:
        return "DESC" if self.setting("upload_order") == "newest" else "ASC"

    def _rows(self, where: str, args: tuple, limit: int, skip_folders: Set[int] = frozenset(), *,
              smallest: bool = False) -> List[_Row]:
        order = self._order()
        if skip_folders:
            where += f" AND d.folder_id NOT IN ({','.join('?' * len(skip_folders))})"
            args = (*args, *sorted(skip_folders))
        by_size = "f.size, " if smallest else ""
        sql = f"{_SELECT} WHERE {where} ORDER BY {by_size}f.taken {order}, f.id {order} LIMIT ?"
        return [_Row(*r) for r in self.db.con.execute(sql, (*args, limit))]

    def _row(self, file_id: int) -> Optional[_Row]:
        r = self.db.con.execute(f"{_SELECT} WHERE f.id = ?", (file_id,)).fetchone()
        return _Row(*r) if r else None

    def _event(self, now: int, level: int, file_id: Optional[int], detail: str) -> None:
        with self.db.transaction() as con:
            con.execute("INSERT INTO events (t, level, code, file_id, detail) VALUES (?,?,?,?,?)",
                        (now, level, EVENT.UPLOAD_PROBLEM, file_id, _short(detail)))

    def _set(self, file_id: int, now: int, status: int, **cols: Any) -> None:
        sets = ", ".join(f"{k} = ?" for k in cols)
        with self.db.transaction() as con:
            con.execute(f"UPDATE files SET status = ?, status_t = ?{', ' + sets if sets else ''} WHERE id = ?",
                        (status, now, *cols.values(), file_id))
            if status != STATUS.REVIEW:
                con.execute("DELETE FROM review WHERE file_id = ?", (file_id,))

    # ------------------------------------------------------------- counts kept over restarts

    def _counts(self, key: str) -> Dict[int, Tuple[int, str]]:
        try:
            raw = json.loads(self.db.get_state(key) or "{}")
            return {int(k): (int(v[0]), str(v[1])) for k, v in raw.items()}
        except (ValueError, TypeError, AttributeError, IndexError, KeyError):
            return {}

    def _save_counts(self, key: str, counts: Dict[int, Tuple[int, str]]) -> None:
        """Entries of files that have since uploaded, been skipped or gone are dropped."""
        ids = list(counts)
        live = {r[0] for r in self.db.con.execute(
            f"SELECT id FROM files WHERE id IN ({','.join('?' * len(ids))}) AND status NOT IN (?, ?)",
            (*ids, STATUS.UPLOADED, STATUS.SKIPPED))} if ids else set()
        kept = [(i, counts[i]) for i in ids if i in live][-COUNTS_MAX:]
        self.db.set_state(key, json.dumps({i: list(v) for i, v in kept}))

    def _count(self, key: str, file_id: int, was: str) -> int:
        """One more for this file, and the total. A count made for a file that has changed since isn't used."""
        with self._lock:
            counts = self._counts(key)
            n, before = counts.pop(file_id, (0, was))
            n = n + 1 if before == was else 1
            counts[file_id] = (n, was)  # newest last
            self._save_counts(key, counts)
        return n

    def _forget_count(self, key: str, file_id: int) -> None:
        with self._lock:
            counts = self._counts(key)
            if counts.pop(file_id, None) is not None:
                self._save_counts(key, counts)

    def _check_unchanged(self, row: _Row, now: int, errors: Optional[List[OSError]] = None) -> Optional[str]:
        """``None`` if the file is as recorded; otherwise what happened to it (and the row is dealt with):
        ``vanished``, ``changed`` or ``deferred``. An error other than "not found" is added to ``errors``."""
        try:
            st = os.stat(row.path)
        except FileNotFoundError:
            if os.path.isdir(row.root):
                with self.db.transaction() as con:
                    scanner.retire(con, "f.id = ?", (row.id,), now)
                return "vanished"
            return "deferred"
        except OSError as exc:
            if errors is not None:
                errors.append(exc)
            return "deferred"
        if st.st_size != row.size or int(st.st_mtime) != row.mtime:
            self._start_over(row, now, st.st_size, int(st.st_mtime))
            return "changed"
        return None

    def _start_over(self, row: _Row, now: int, size: int, mtime: int) -> None:
        """Forget all that was read from the file, so it is checked again from the beginning. It was never sent as
        it was recorded, so files skipped as its copies are checked again too."""
        with self.db.transaction() as con:
            con.execute("UPDATE files SET status = ? WHERE id = ? AND status = ?",
                        (STATUS.CLAIMED, row.id, STATUS.UPLOADING))
            scanner.free_copies(con, "f.id = ?", (row.id,), now)
            con.execute("UPDATE files SET size = ?, mtime = ?, fmt = NULL, taken = NULL, width = NULL, "
                        "height = NULL, sha1 = NULL, status = ?, status_t = ?, reason = NULL, how = NULL, "
                        "flickr_id = NULL, peer = NULL, dup_id = NULL WHERE id = ?",
                        (size, mtime, STATUS.PENDING, now, row.id))
            con.execute("DELETE FROM review WHERE file_id = ?", (row.id,))

    def _same_details(self, row: _Row) -> bool:
        """The type, date and dimensions are still those the duplicate check used. Reads only the header."""
        try:
            info = metadata.read_media(row.path)
        except OSError:
            return True  # opening it for the upload meets the same error, and deals with it
        if info is None:
            return False
        was = self.db.con.execute("SELECT kind, fmt, taken, width, height FROM files WHERE id = ?",
                                  (row.id,)).fetchone()
        return was == (_kind_code(info.kind), _FORMAT_CODE.get(info.format), info.taken, *info.display_size)

    def _content_changed(self, row: _Row, now: int, *, started: bool) -> UploadResult:
        """Same size and time, other content (decision #277). Nothing complete was sent, so the file goes back to
        be checked as a new one; after ``MISMATCH_TRIES`` in a row it is a Problem. ``started``: the history has
        a "started" line, which needs its "failed"."""
        with self._lock:
            before = self._mismatch.pop(row.id, None)
            tries = 1 + (before[0] if before is not None and before[1:] == (row.size, row.mtime) else 0)
            if tries < MISMATCH_TRIES:
                while len(self._mismatch) >= MISMATCH_MAX:
                    self._mismatch.pop(next(iter(self._mismatch)))
                self._mismatch[row.id] = (tries, row.size, row.mtime)  # also: another app's fingerprint isn't used for it again
            self._retry.pop(row.id, None)
        if tries >= MISMATCH_TRIES:  # the wrong fingerprint and details go, so Retry reads the file afresh
            with self.db.transaction():
                self._start_over(row, now, row.size, row.mtime)
                self._set(row.id, now, STATUS.PROBLEM)
            return self._problem(row, now, MISMATCHED)
        if started:
            self._ledger_fail(row, now, "content changed")
        self._event(now, LEVEL.WARNING, row.id,
                    f"{row.rel_path}: its content isn't what was fingerprinted; checking it again")
        self._start_over(row, now, row.size, row.mtime)  # keep_claims releases the claim
        return UploadResult("changed", size=row.size)

    def _line(self, event: str, row: _Row, now: int, **kw: Any) -> exchange.LedgerLine:
        return exchange.LedgerLine(
            t=now, e=event, sha1=row.sha1 or b"", computer=self.me,
            kind="video" if row.kind == KIND.video else "photo", size=row.size, root=row.root,
            vol=row.vol or "unknown", path=row.rel_path, **kw)

    def _write_ledger(self, line: exchange.LedgerLine) -> None:
        """Queue a ``done`` or ``fail`` line. Lines are written together at most every ``LEDGER_BATCH_S``
        seconds, with the next ``start`` line, and by :meth:`flush_ledger` (the engine calls it every few
        seconds and at shutdown). One the shared folder won't take waits (bounded) and is retried."""
        with self._lock:
            if len(self._backlog) >= LEDGER_BACKLOG:
                # A full queue loses a ``fail`` line first (the least useful); only if there is none, the oldest.
                drop = next((i for i, queued in enumerate(self._backlog) if queued.e == "fail"), 0)
                lost = self._backlog.pop(drop)
                self._ledger_dropped += 1
                if self._ledger_dropped == 1:
                    log.warning("the ledger queue is full; dropping a '%s' line (more drops are not logged "
                                "until the ledger is written again)", lost.e)
            self._backlog.append(line)
        self.flush_ledger(force=False)

    def matches_hashable(self) -> bool:
        """True once the first scan has finished: nothing waits to be checked and every folder has been scanned.
        Fingerprinting matched files before that would compete with the scan and the first matching."""
        con = self.db.con
        if con.execute("SELECT 1 FROM files WHERE status = ? LIMIT 1", (STATUS.PENDING,)).fetchone():
            return False
        return con.execute("SELECT 1 FROM folders WHERE scan_t IS NULL AND mode != ? LIMIT 1",
                           (MODE.REQUESTED,)).fetchone() is None

    def hash_matches(self, now: int, *, limit: int = 20, stop: Optional[Callable[[], bool]] = None,
                     allowed: Optional[Callable[[str], bool]] = None,
                     hasher: Optional[Callable[..., Optional[bytes]]] = None) -> int:
        """Remember files that matched something on Flickr by content (decision #211): read each one once, keep its
        SHA-1 on its row and queue one ``match`` ledger line, so the same bytes elsewhere, or on another computer,
        are an exact match. Only files matched by the strong, HEIC, video or size rule, not over
        ``MATCH_HASH_MAX``, and only when the file is still as it was scanned. Returns how many were fingerprinted;
        a full batch means there may be more. Reads local files and writes only the ledger; nothing goes to Flickr."""
        hasher = hasher or sha1_of
        with self._lock:
            if len(self._backlog) >= LEDGER_BACKLOG // 2 or not self.ledger.shared.is_dir():
                return 0  # lines are not leaving; don't read files to make more
        if not self.matches_hashable():
            return 0
        names = {code: name for name, code in HOW}
        codes = [HOW.code(n) for n in MATCH_HASH_HOWS]
        done = examined = 0
        last = self._hash_last  # carries over, so rows that are skipped each time can't hold up the ones behind them
        wrapped = last == 0
        try:
            while done < limit and examined < 10 * limit:
                found = self.db.con.execute(
                    "SELECT f.id, f.how, f.flickr_id FROM files f WHERE f.status = ? AND f.reason = ? "
                    "AND f.sha1 IS NULL "
                    f"AND f.how IN ({','.join('?' * len(codes))}) AND f.flickr_id IS NOT NULL AND f.size <= ? "
                    "AND f.id > ? ORDER BY f.id LIMIT ?",
                    (STATUS.SKIPPED, REASON.ON_FLICKR, *codes, MATCH_HASH_MAX, last, limit)).fetchall()
                if not found:
                    last = 0  # reached the end: start again from the first row next time
                    if wrapped:
                        break
                    wrapped = True
                    continue
                for fid, how, flickr_id in found:
                    last = fid
                    examined += 1
                    if done >= limit or (stop is not None and stop()):
                        return done
                    row = self._row(fid)
                    if row is None or (allowed is not None and not allowed(row.root)):
                        continue
                    try:
                        st = os.stat(row.path)
                        if st.st_size != row.size or int(st.st_mtime) != row.mtime:
                            continue  # changed since it was scanned: the scan deals with it
                        digest = hasher(row.path, stop)
                    except OSError:
                        continue
                    if digest is None:
                        return done
                    with self.db.transaction() as con:
                        twin = con.execute("SELECT 1 FROM files WHERE sha1 = ? AND status = ? AND reason = ? LIMIT 1",
                                           (digest, STATUS.SKIPPED, REASON.ON_FLICKR)).fetchone()
                        changed = con.execute(
                            "UPDATE files SET sha1 = ? WHERE id = ? AND status = ? AND sha1 IS NULL AND size = ? "
                            "AND mtime = ?", (digest, fid, STATUS.SKIPPED, row.size, row.mtime)).rowcount
                    if not changed:
                        continue
                    done += 1
                    if twin is None:  # a second copy of the same bytes adds no second line
                        row.sha1 = digest
                        self._write_ledger(self._line("match", row, now, id=flickr_id, how=names[how]))
            return done
        finally:
            self._hash_last = last
            if self._backlog:  # the fingerprints are kept already; don't leave their lines only in memory
                self.flush_ledger(force=True)

    def _known_fingerprint(self, row: "_Row") -> Optional[bytes]:
        """A fingerprint another app already worked out. It saves reading the file; it can never cause an upload."""
        if self._fingerprint is None:
            return None
        with self._lock:
            if self._mismatch.get(row.id, ())[1:] == (row.size, row.mtime):  # it may have been the wrong one: read the file ourselves
                return None
        try:
            sha1 = self._fingerprint(row)
        except Exception as exc:  # any trouble just means "hash it ourselves"
            log.info("could not use another app's fingerprint: %s", exc)
            return None
        return sha1 if isinstance(sha1, bytes) and len(sha1) == 20 else None

    def _append(self, lines: List[exchange.LedgerLine]) -> None:
        """Add to our history. ``OSError`` if the shared folder has gone, rather than making an empty one."""
        ledger = self.ledger
        if not ledger.shared.is_dir():
            raise OSError("the shared folder isn't there")
        ledger.append(lines)

    def flush_ledger(self, force: bool = True) -> int:
        """Write the queued ledger lines in one append. With ``force=False`` only if ``LEDGER_BATCH_S``
        seconds have passed since the last write. Returns how many are still waiting.

        The write to the shared folder happens outside ``self._lock``, so a stalled Google Drive folder
        can't hold up the upload workers; ``_ledger_io`` keeps two writers from sending the same lines."""
        with self._ledger_io:
            with self._lock:
                if not self._backlog or not (force or self._clock() - self._ledger_t >= LEDGER_BATCH_S):
                    return len(self._backlog)
                lines = list(self._backlog)
            try:
                self._append(lines)
            except OSError as exc:  # kept; tried again next time
                with self._lock:
                    if not self._ledger_down:
                        log.info("the ledger can't be written (%s); %d lines wait", _short(exc), len(self._backlog))
                    self._ledger_down = True
                    return len(self._backlog)
            return self._written(lines)

    def _written(self, lines: List[exchange.LedgerLine]) -> int:
        """These lines are in the ledger: forget them (by identity, since the queue may have changed)."""
        with self._lock:
            done = {id(x) for x in lines}
            self._backlog = [x for x in self._backlog if id(x) not in done]
            self._ledger_t = self._clock()
            self._ledger_written()
            return len(self._backlog)

    def _write_start(self, line: exchange.LedgerLine) -> None:
        """Write the ``start`` line (raises ``OSError`` if it can't be, and then nothing is uploaded), together
        with the queued lines, which come first so the history stays in order."""
        with self._ledger_io:
            with self._lock:
                queued = list(self._backlog)
            try:
                self._append([*queued, line])
            except OSError as exc:
                with self._lock:
                    if not self._ledger_down:
                        log.info("the ledger can't be written (%s); no upload starts until it can", _short(exc))
                    self._ledger_down = True
                raise
            self._written(queued)

    def _ledger_written(self) -> None:
        self._ledger_dropped = 0
        if self._ledger_down:
            self._ledger_down = False
            log.info("the ledger can be written again; %d lines are waiting", len(self._backlog))

    def ask_again(self) -> None:
        """The user pressed **Resume uploads**, perhaps after freeing space on the account: don't wait for the hour,
        whatever stopped the uploads."""
        with self._lock:
            self._asked = self.block is not None

    def try_again(self, now: int) -> None:
        """Lift the block for a trial: one file at a time until one uploads. When the user asked for it, and every
        ``FULL_RETRY_S`` after "account full", because Flickr doesn't say when there is room again. Called by the claim
        job every few seconds, after ``keep_claims`` put every file back to waiting, so that the smallest go first."""
        with self._lock:
            if self.block is None or not (self._block_full or self._asked):
                return
            if self._block_t is None or now < self._block_t:  # new, or the clock was set back
                self._block_t = now
            if self._asked or now - self._block_t >= FULL_RETRY_S:
                log.info("trying one file again after: %s", self.block)
                self._lift(trial=True)

    def _lift(self, *, trial: bool) -> None:
        """With ``_lock`` held."""
        self.block = None
        self._block_full = self._asked = False
        self._block_t = None
        self._trial = trial
        self._trial_look = 0
        self._before = set(self._inflight) if trial else set()

    # ------------------------------------------------------------- 1. fingerprint, check, claim

    def _own(self, sha1: bytes) -> Optional[Tuple[int, int]]:
        """``(since, last written)`` of our open claim on this content."""
        return self.db.con.execute("SELECT since, t FROM own_claims WHERE sha1 = ?", (sha1,)).fetchone()

    def _write_claims(self, claims: Claims, rows: List[Tuple[bytes, int]], now: int) -> None:
        """Write ``(sha1, since)`` claims and remember them. ``OSError`` if the shared folder can't be written."""
        by_since: Dict[int, List[str]] = {}
        for sha1, since in rows:
            by_since.setdefault(since, []).append(cfiles.sha1_to_hex(sha1))
        for since, keys in by_since.items():
            self._claim(claims, keys, now, since)
        with self._lock, self.db.transaction() as con:
            if claims is not self.claims:
                return  # the folder changed meanwhile: written again, to the new one, on the next pass
            con.executemany("INSERT OR REPLACE INTO own_claims (sha1, since, t) VALUES (?,?,?)",
                            [(sha1, since, now) for sha1, since in rows])

    def _forget_claims(self, sha1s: List[bytes]) -> None:
        with self.db.transaction() as con:
            con.executemany("DELETE FROM own_claims WHERE sha1 = ?", [(s,) for s in sha1s])

    def keep_claims(self, now: int) -> SettleResult:
        """Make our claim files say what we will really do (decision #160). Safe to call at any time.

        * A claim whose file we won't send is released: lost, skipped, changed, gone, a Problem, its drive
          unplugged, or uploads stopped (then the file goes back to waiting). One that uploaded is just dropped.
        * One not written for 4 hours starts over, with a new ``since``: the file waits and is checked again.
        * The others are written again every 2 hours.
        """
        result = SettleResult()
        try:
            self.move_claims(now)
            claims = self.claims
            stopped = self.block is not None or bool(self._pause_reason())
            release: List[bytes] = []
            drop: List[bytes] = []
            write: List[Tuple[bytes, int]] = []
            there = {root: os.path.isdir(root) for (root,) in self.db.con.execute(
                "SELECT DISTINCT o.path FROM files f JOIN dirs d ON d.id = f.dir_id JOIN folders o ON o.id = d.folder_id "
                f"WHERE f.status <= {WORKING_MAX} AND f.status = {STATUS.CLAIMED}").fetchall()}
            with self._lock:  # a worker must not take a file while it is being put back
                busy = set(self._active) | self._inflight
                own = {sha1: (since, t) for sha1, since, t in
                       self.db.con.execute("SELECT sha1, since, t FROM own_claims")}
                rows = {r.sha1: r for r in self._rows(
                    f"f.status <= {WORKING_MAX} AND f.status IN ({STATUS.CLAIMED}, {STATUS.UPLOADING})",
                    (), -1) if r.sha1}
                for sha1 in own:
                    if sha1 not in rows:
                        done = self.db.con.execute("SELECT 1 FROM files WHERE sha1 = ? AND status = ?",
                                                   (sha1, STATUS.UPLOADED)).fetchone()
                        (drop if done else release).append(sha1)
                for sha1, r in rows.items():
                    since, t = own.get(sha1, (None, None))
                    waiting = r.status == STATUS.CLAIMED and r.id not in busy
                    if waiting and (stopped or not there.get(r.root, True)):
                        self._set(r.id, now, STATUS.QUEUED)
                        self._drop_ready(r.id)
                        if since is not None:
                            release.append(sha1)
                    elif stopped and r.id not in busy:
                        continue  # nothing is renewed while we can't send
                    elif since is None or (waiting and now - t >= REMAKE_S):
                        if waiting:
                            self._set(r.id, now, STATUS.CLAIMED)
                            self._drop_ready(r.id)
                        write.append((sha1, now))
                    elif now - t >= RENEW_S:
                        write.append((sha1, since))
            if drop:
                self._forget_claims(drop)
            if release:
                if not claims.root.parent.is_dir():
                    raise OSError("the shared folder isn't there")
                claims.release([cfiles.sha1_to_hex(s) for s in release], now)
                self._forget_claims(release)
            if write:
                self._write_claims(claims, write, now)
                result.renewed = len(write)
        except OSError as exc:
            result.error = _short(exc)
        return result

    def _drop_ready(self, file_id: int) -> None:
        with self._lock:
            if file_id in self._ready:
                self._ready.remove(file_id)

    def _claim(self, claims: Claims, keys: List[str], t: int, since: Optional[int] = None) -> None:
        """Write claim lines. ``OSError`` if the shared folder has gone, rather than making an empty one."""
        if not claims.root.parent.is_dir():
            raise OSError("the shared folder isn't there")
        claims.claim(keys, t, since)

    def move_claims(self, now: int) -> None:
        """If the shared folder isn't the one our open claims were written to, copy them into it with their own
        times, so every computer there reaches the same winner as before, and record any file being sent as started
        (decision #156). Nothing settles until a claim wait has passed. Raises ``OSError`` if it can't be done; it is
        then tried again before anything is claimed or settled."""
        with self._move_lock:
            claims = self.claims
            where = str(claims.root)
            was = self.db.get_state(CLAIMS_FOLDER_KEY)
            if was == where:
                return
            if was:  # nothing recorded (first run of this version): only record it
                for sha1, since, t in self.db.con.execute("SELECT sha1, since, t FROM own_claims").fetchall():
                    self._claim(claims, [cfiles.sha1_to_hex(sha1)], t, since)
                with self._ledger_io:  # so a "done" can't be written ahead of its "start"
                    started = [self._line("start", r, self._status_t(r.id),
                                          conv="heic-jpeg" if r.fmt == FORMAT.heic else None)
                               for r in self._rows(f"f.status = {STATUS.UPLOADING}", (), 100) if r.sha1]
                    if started:
                        self._append(started)
            with self.db.transaction():
                if was:
                    self.db.set_state(CLAIMS_MOVED_KEY, str(now))
                self.db.set_state(CLAIMS_FOLDER_KEY, where)
            if was:
                with self._lock:
                    self._ready.clear()

    def review_deferred(self, now: int) -> int:
        """Look at files left to another computer ("Claimed by"), ``DEFERRED_BATCH`` at a time, a full look every
        10 minutes. One becomes "Uploaded by" only on proof (a "finished" line, or its fingerprint tag in the
        library list). With no proof, no live claim and no recent start, it waits to upload again. Returns how many
        changed."""
        if self._deferred_at is None:
            if self._deferred_t is not None and 0 <= now - self._deferred_t < DEFERRED_LOOK_S:
                return 0
            self._deferred_t, self._deferred_at = now, (-1, -1)
        rows = self.db.con.execute(
            f"SELECT id, sha1, peer, status_t, kind, size FROM files WHERE status = {STATUS.SKIPPED} "
            f"AND reason = {REASON.CLAIMED_BY_OTHER} AND (status_t, id) > (?, ?) ORDER BY status_t, id LIMIT ?",
            (*self._deferred_at, DEFERRED_BATCH)).fetchall()
        self._deferred_at = (rows[-1][3], rows[-1][0]) if len(rows) == DEFERRED_BATCH else None
        if rows:
            try:
                self.claims.fold_in()
            except OSError:
                return 0
        changed = 0
        for fid, sha1, peer, _t, kind, size in rows:
            if sha1 is None:
                self._set(fid, now, STATUS.QUEUED, reason=None, peer=None)
                changed += 1
                continue
            chosen = self.matcher.chosen_t(sha1)
            said = self.matcher.sent_by_other(Local(kind="photo", name="", sha1=sha1), now, chosen)
            item = self.matcher.item_with(sha1, chosen)
            if said is not None and said[0] == REASON.BY_OTHER:
                self._set(fid, now, STATUS.SKIPPED, reason=REASON.BY_OTHER, peer=said[1], flickr_id=said[2])
            elif item is not None:
                self._set(fid, now, STATUS.SKIPPED, reason=REASON.BY_OTHER, peer=peer, flickr_id=item)
            elif said is None and self.claims.holder(cfiles.sha1_to_hex(sha1), now, fold=False) is None:
                self._set(fid, now, STATUS.QUEUED, reason=None, peer=None)
                changed += 1
                continue
            else:
                continue
            stats.record(self.db, now, kind, size, stats.ON_FLICKR, cap_kbs=int(self._cap_kbs()))
            changed += 1
        return changed

    def claim_next(self, now: int, *, limit: int = 20, stop: Optional[Callable[[], bool]] = None) -> ClaimResult:
        result = ClaimResult()
        try:
            self.move_claims(now)
        except OSError as exc:
            result.error = _short(exc)
            return result
        have = self.db.con.execute("SELECT count(*) FROM files WHERE status = ?", (STATUS.CLAIMED,)).fetchone()[0]
        trial = self._trial  # a few files, the smallest: Flickr may still refuse one after it is sent
        if trial and now < self._trial_look <= now + TRIAL_LOOK_S:  # further away: the clock was set back
            return result
        batch: List[_Row] = []
        room = min(limit, (TRIAL_AHEAD if trial else CLAIM_AHEAD) - have)
        unavailable: Set[int] = set()
        keys: List[bytes] = []
        ids: List[int] = []
        try:
            self.claims.fold_in()
        except OSError as exc:
            result.error = _short(exc)
            return result
        with self._lock:  # files we are giving other computers a chance at, and ones we couldn't read
            waiting = {i for i, (not_before, n) in self._retry.items() if not_before > now and n >= GIVE_WAY_TRIES}
        waiting |= self.matcher.unread.waiting(now)
        with self._lock:
            waiting |= {i for i, not_before in self._picture_wait.items() if not_before > now}
        if now < self._claim_hold:
            return result
        picture_fails = 0
        started = self._clock()
        failures: Dict[int, int] = {}  # folder id -> files in it that couldn't be read in this look

        def cant_read(row: _Row, exc: Optional[OSError]) -> None:
            """Skip only this file, unless its drive is gone or the folder keeps failing."""
            if exc is None or not os.path.isdir(row.root):
                unavailable.add(row.folder_id)
                return
            waiting.add(row.id)
            failures[row.folder_id] = failures.get(row.folder_id, 0) + 1
            if failures[row.folder_id] >= UNREAD_PER_FOLDER:
                unavailable.add(row.folder_id)
            give_up = self.matcher.unread.failed(row.id, now)
            if give_up is None:
                unavailable.add(row.folder_id)
            elif give_up:  # no fingerprint was taken, so ``_problem`` writes no history line
                self._problem(row, now, cant_read_message(exc))
                stats.record(self.db, now, row.kind, row.size, stats.ERROR, cap_kbs=int(self._cap_kbs()))

        while room > 0 and not (stop is not None and stop()) and self._clock() - started < CLAIM_PASS_S:
            # every file dealt with leaves "waiting to upload", except those that couldn't be read,
            # and they (or their whole drive) are left out of the next look
            if not batch:
                left_out = f" AND f.id NOT IN ({','.join('?' * len(waiting))})" if waiting else ""
                batch = self._rows(f"f.status = {STATUS.QUEUED}{left_out}", tuple(waiting),
                                   TRIAL_BATCH if trial else 1, unavailable, smallest=trial)
                if not batch:
                    if trial and not ids:
                        self._trial_look = now + TRIAL_LOOK_S
                    break
            row = batch.pop(0)
            if trial:  # the look may be a while ago
                again = self._row(row.id)
                if again is None or again.status != STATUS.QUEUED or again.folder_id in unavailable:
                    continue
                row = again
            errors: List[OSError] = []
            problem = self._check_unchanged(row, now, errors)
            if problem is not None:
                setattr(result, problem, getattr(result, problem) + 1)
                if problem == "deferred":
                    cant_read(row, errors[0] if errors else None)
                else:  # changed or gone: whatever is there next starts with a clean count
                    self.matcher.unread.forget(row.id)
                continue
            self._forget_count(STAT_COUNT_KEY, row.id)  # read well: tries are counted in a row
            sha1 = row.sha1
            hash_ms = None
            if sha1 is None:
                t0 = self._clock()
                try:
                    sha1 = self._known_fingerprint(row)
                    if sha1 is None:
                        sha1 = sha1_of(row.path, stop)
                    hash_ms = int((self._clock() - t0) * 1000)
                except OSError as exc:
                    result.deferred += 1
                    cant_read(row, exc)
                    continue
                if sha1 is None:
                    break  # asked to stop part-way through a big file
                with self.db.transaction() as con:
                    con.execute("UPDATE files SET sha1 = ? WHERE id = ?", (sha1, row.id))
            self.matcher.unread.forget(row.id)
            twin = self.db.con.execute(
                "SELECT id FROM files WHERE sha1 = ? AND id != ? AND (status IN (?,?,?) OR (status = ? AND reason = ?)) "
                "ORDER BY id LIMIT 1", (sha1, row.id, STATUS.CLAIMED, STATUS.UPLOADING, STATUS.UPLOADED,
                                        STATUS.PROBLEM, REASON.INTERRUPTED)).fetchone()
            if twin is not None:
                self._set(row.id, now, STATUS.SKIPPED, reason=REASON.LOCAL_COPY, dup_id=twin[0])
                stats.record(self.db, now, row.kind, row.size, stats.OTHER_SKIP, hash_ms=hash_ms,
                             cap_kbs=int(self._cap_kbs()))
                result.skipped += 1
                continue
            t0 = self._clock()
            new_status = self.matcher.recheck(row.id, sha1, now, stop)
            if new_status not in (None, WAIT):
                self._forget_count(LOST_COUNT_KEY, row.id)
            check_ms = int((self._clock() - t0) * 1000)
            if new_status == WAIT:  # left waiting to upload, for a later look
                waiting.add(row.id)
                self._wait_for_picture(row.id, now)
                result.deferred += 1
                picture_fails += 1
                if picture_fails >= PICTURE_FAILS_PER_PASS:  # the server or the line is down: don't ask for every file
                    self._claim_hold = now + DEFERRED_S
                    break
                continue
            if new_status is not None:
                reason = self.db.con.execute("SELECT reason FROM files WHERE id = ?", (row.id,)).fetchone()[0]
                outcome = stats.outcome_for(new_status, reason)
                if outcome is not None:
                    stats.record(self.db, now, row.kind, row.size, outcome, hash_ms=hash_ms, check_ms=check_ms,
                                 cap_kbs=int(self._cap_kbs()))
                result.skipped += 1
                continue
            slow = self._clock() - t0 >= CLAIM_PASS_S  # others may have claimed meanwhile: read their claims again
            holder = self.claims.holder(cfiles.sha1_to_hex(sha1), now, fold=slow)
            if holder is not None:  # another computer is on it: left to it until there is proof, or it lets go
                self._set(row.id, now, STATUS.SKIPPED, reason=REASON.CLAIMED_BY_OTHER, peer=holder)
                result.skipped += 1
                continue
            with self._lock:
                if len(self._timing) >= 2 * CLAIM_AHEAD:
                    self._timing.pop(next(iter(self._timing)))
                self._timing[row.id] = (hash_ms or 0, check_ms)
            self._set(row.id, now, STATUS.CLAIMED)
            ids.append(row.id)
            keys.append(sha1)
            room -= 1
        if keys:
            written = now + int(self._clock() - started)  # the claim wait runs from when others can see the claim
            try:
                self._write_claims(self.claims, [(sha1, written) for sha1 in keys], written)
            except OSError as exc:
                result.error = _short(exc)
                with self._lock:
                    for i in ids:
                        self._timing.pop(i, None)
                with self.db.transaction() as con:  # nothing was claimed, so the files go back to waiting
                    con.executemany("UPDATE files SET status = ?, status_t = ? WHERE id = ? AND status = ?",
                                    [(STATUS.QUEUED, now, i, STATUS.CLAIMED) for i in ids])
                return result
            result.claimed = len(keys)
        return result

    # ------------------------------------------------------------- 2. wait for the claim, resolve it

    def settle(self, now: int, *, limit: int = READY_MAX) -> SettleResult:
        wait = int(self.setting("claim_wait_min")) * 60
        claims = self.claims  # if the folder changes while this runs, nothing becomes ready
        result = self.keep_claims(now)
        if result.error:
            return result
        try:
            with self._lock:
                ready = set(self._ready)
                held = ready | set(self._active) | self._inflight  # a file a worker has taken is still CLAIMED
            room = min(limit, READY_MAX - len(ready))
            if 0 <= now - int(self.db.get_state(CLAIMS_MOVED_KEY) or 0) < wait:
                return result  # give a new shared folder's computers time to see our claims, and us theirs
            if room <= 0:
                return result
            rows = [r for r in self._rows(
                f"f.status = {STATUS.CLAIMED} AND f.sha1 IN (SELECT sha1 FROM own_claims WHERE since <= ?)",
                (now - wait,), room + len(held)) if r.id not in held][:room]
            if not rows:
                return result
            mine = {cfiles.sha1_to_hex(r.sha1): self._own(r.sha1)[0] for r in rows}
            winners = claims.resolve(mine, now=now)
        except OSError as exc:
            result.error = _short(exc)
            return result
        for r in rows:
            winner = winners.get(cfiles.sha1_to_hex(r.sha1))
            if winner is None:
                with self._lock:
                    if self.claims is claims:  # not rewired meanwhile: otherwise it is settled again
                        self._ready.append(r.id)
                result.won += 1
            else:
                self._set(r.id, now, STATUS.SKIPPED, reason=REASON.CLAIMED_BY_OTHER, peer=winner)
                result.lost += 1
        if result.lost:
            self.keep_claims(now)  # release them at once
        return result

    def settling_left(self, now: int) -> Optional[int]:
        """Seconds until the first claimed file may be settled, or ``None`` if nothing is in the claim wait or
        something is already ready or uploading. For the status bar (decision #222)."""
        with self._lock:
            if self._ready or self._active:
                return None
        since = self.db.con.execute(
            f"SELECT min(c.since) FROM files f JOIN own_claims c ON c.sha1 = f.sha1 "
            f"WHERE f.status <= {WORKING_MAX} AND f.status = {STATUS.CLAIMED}").fetchone()[0]
        if since is None:
            return None
        moved = int(self.db.get_state(CLAIMS_MOVED_KEY) or 0)  # a new shared folder holds every claim back too
        left = max(since, moved) + int(self.setting("claim_wait_min")) * 60 - now
        return left if left > 0 else None

    def unclaimed(self, offline: Collection[int] = (), later: Collection[int] = ()) -> int:
        """Files chosen for upload whose claim isn't written yet, because they are still being read (a file just
        decided in Review). Leaves out unplugged folders and files waiting for another try. For the status bar."""
        rows = self.db.con.execute(
            "SELECT f.id, d.folder_id FROM files f JOIN dirs d ON d.id = f.dir_id "
            f"WHERE f.status <= {WORKING_MAX} AND f.status = {STATUS.CLAIMED} "
            "AND (f.sha1 IS NULL OR f.sha1 NOT IN (SELECT sha1 FROM own_claims))").fetchall()
        return sum(1 for i, folder in rows if folder not in offline and i not in later)

    def lost(self) -> int:
        """Uploads that ended with no answer from Flickr, until the library list shows whether they arrived. For the
        status bar."""
        rows = self.db.con.execute(f"SELECT id FROM files WHERE status <= {WORKING_MAX} "
                                   f"AND status = {STATUS.UPLOADING}").fetchall()
        with self._lock:
            return sum(1 for (i,) in rows if i not in self._active and i not in self._inflight)

    def held_until(self, now: int) -> Optional[int]:
        """When files are claimed again after picture downloads kept failing, or ``None``. For the status bar."""
        hold = self._claim_hold
        return max(hold, self.matcher.held_until(now) or 0) if hold > now else None

    def put_off(self, now: int) -> Dict[int, int]:
        """``{file: when}`` for every file waiting for another try: a failed upload, a picture that couldn't be
        downloaded, or a file that couldn't be read. At most a few hundred each (``RETRY_MAX``). For the status bar."""
        with self._lock:
            out = {i: t for i, (t, _n) in self._retry.items() if t > now}
            out.update((i, t) for i, t in self._picture_wait.items() if t > now)
        out.update(self.matcher.unread.times(now))
        return out

    def _wait_for_picture(self, file_id: int, now: int) -> None:
        with self._lock:
            self._picture_wait.pop(file_id, None)
            while len(self._picture_wait) >= PICTURE_WAIT_MAX:
                self._picture_wait.pop(next(iter(self._picture_wait)))
            self._picture_wait[file_id] = now + PICTURE_WAIT_S

    def ready_count(self) -> int:
        with self._lock:
            return len(self._ready)

    def active_count(self) -> int:
        with self._lock:
            return len(self._active)

    def level_now(self, now: int) -> Optional[Tuple[int, Optional[float]]]:
        """:meth:`Parallelism.current` while something is uploading, else None."""
        with self._lock:
            jobs = list(self._active.values())
        if not jobs or self._parallel is None:
            return None
        return self._parallel.current(now, any(j.large for j in jobs), all(j.removable for j in jobs))

    # ------------------------------------------------------------- 3. upload

    def _retry_in(self, file_id: int, now: int, tries: Optional[int] = None, after: Optional[int] = None) -> None:
        with self._lock:
            old = self._retry.get(file_id, (0, 0))[1]
            n = (old + 1) if tries is None else tries
            delay = after if after is not None else min(RETRY_LAST_S, RETRY_FIRST_S * 2 ** (n - 1))
            if file_id not in self._retry and len(self._retry) >= RETRY_MAX:
                self._retry.pop(next(iter(self._retry)))
            self._retry[file_id] = (now + delay, n)

    def _job(self, row: _Row) -> Job:
        return Job(size=row.size, removable=bool(self._is_removable(row.root)), heic=row.fmt == FORMAT.heic)

    def _take_ready(self, now: int) -> Tuple[Optional[_Row], bool]:
        """The first ready file that may start now, marked as running; and whether some were held back
        by the limits (the number at once, a large file, a removable drive)."""
        limited = False
        with self._lock:
            if self.block is not None or (self._trial and self._active):  # asked before, but not under the lock
                return None, True
            ready = list(self._ready)
            if self._trial:
                sizes = {r.id: r.size for r in map(self._row, ready) if r is not None}
                ready.sort(key=lambda i: sizes.get(i, 0))
            for fid in ready:
                if self._retry.get(fid, (0, 0))[0] > now or fid in self._active:
                    continue  # waiting for its retry, or another worker still has it
                row = self._row(fid)
                if row is None or row.status != STATUS.CLAIMED or row.sha1 is None:
                    self._ready.remove(fid)
                    continue
                job = self._job(row)
                if self._parallel is not None and not self._parallel.allow(now, list(self._active.values()), job):
                    limited = True
                    continue
                self._ready.remove(fid)
                self._active[fid] = job
                self._inflight.add(fid)
                self._taken[fid] = self._rewires
                return row, limited
        return None, limited

    def upload_next(self, now: int, *, on_progress: Optional[Callable[[int], None]] = None) -> UploadResult:
        """Start the next ready file that the limits allow and finish it. Safe to call from several threads."""
        self.flush_ledger(force=False)
        if self.block is not None:
            return UploadResult("paused", message=self.block)
        why = self._pause_reason()
        if why:
            return UploadResult("paused", message=why)
        row, limited = self._take_ready(now)
        if row is None:
            if limited:
                return UploadResult("limited")
            if self._parallel is not None:
                self._parallel.starved()
            return UploadResult("idle")
        fid = row.id
        job = self._active[fid]
        try:
            result = self._upload(row, now, on_progress)
        finally:
            with self._lock:
                self._active.pop(fid, None)
                self._inflight.discard(fid)
                self._taken.pop(fid, None)
                self._before.discard(fid)
        result.file_id = fid
        if self._parallel is not None and result.kind in ("uploaded", "retry", "uncertain"):
            self._parallel.finished(now, job, result.kind == "uploaded", result.upload_ms / 1000.0)
        self._record(row, now, result)
        return result

    def _record(self, row: _Row, now: int, result: UploadResult) -> None:
        """One statistics row for a file that reached a final outcome (or a failed try)."""
        if result.kind == "uploaded":
            outcome = stats.UPLOADED
        elif result.kind in ("problem", "retry", "uncertain"):
            outcome = stats.ERROR
        elif result.kind == "skipped":
            r = self.db.con.execute("SELECT status, reason FROM files WHERE id = ?", (row.id,)).fetchone()
            outcome = stats.outcome_for(*r) if r else None
        else:
            return
        if outcome is None:
            return
        stats.record(self.db, now, row.kind, row.size, outcome, hash_ms=result.hash_ms, check_ms=result.check_ms,
                     upload_ms=result.upload_ms or None, wait_ms=result.wait_ms or None, cap_kbs=int(self._cap_kbs()))

    def _put_back(self, fid: int) -> None:
        with self._lock:
            if self._taken.get(fid, self._rewires) == self._rewires:  # else left claimed, to be settled again
                self._ready.insert(0, fid)

    def _upload(self, row: _Row, now: int, on_progress: Optional[Callable[[int], None]]) -> UploadResult:
        fid = row.id
        errors: List[OSError] = []
        problem = self._check_unchanged(row, now, errors)
        if problem is None:
            self._forget_count(STAT_COUNT_KEY, fid)
        else:
            if problem == "deferred":
                if errors and os.path.isdir(row.root):  # the file's fault, not a drive that is away
                    if self._count(STAT_COUNT_KEY, fid, f"{row.size} {row.mtime}") >= STAT_TRIES:
                        return self._problem(row, now, "This file's size and date can't be read: "
                                                       f"{errors[0].strerror or errors[0]}")
                self._retry_in(fid, now, 1, DEFERRED_S)
                self._put_back(fid)
            return UploadResult(problem, size=row.size)
        with self._lock:
            hash_ms, check_ms = self._timing.pop(fid, (None, None))
        t0 = self._clock()
        status = self.matcher.recheck(fid, row.sha1, now)
        check_ms = int((self._clock() - t0) * 1000) + (check_ms or 0)
        if status == WAIT:  # let the claim go, so it holds up neither other files nor other computers
            self._set(fid, now, STATUS.QUEUED)  # keep_claims releases the claim
            self._wait_for_picture(fid, now)
            return UploadResult("deferred", size=row.size)
        if status is not None:
            self._forget_count(LOST_COUNT_KEY, fid)
            return UploadResult("skipped", size=row.size, hash_ms=hash_ms, check_ms=check_ms,
                                message="found to be on Flickr or decided elsewhere")
        wait = self._budget_wait(now)
        if wait > 0:
            self._put_back(fid)
            return UploadResult("waiting", wait_s=wait)
        client = self.client  # one login for this whole upload, whatever a rewire does meanwhile
        if client is None:  # disconnected since the worker took the file
            self._put_back(fid)
            return UploadResult("paused", message="Not connected to Flickr")

        sha1_hex = cfiles.sha1_to_hex(row.sha1)
        own = self._own(row.sha1)
        if own is None or now - own[1] >= REMAKE_S:  # asleep since it was won: left claimed, to start over
            return UploadResult("deferred", size=row.size)
        try:
            winner = self.claims.resolve({sha1_hex: own[0]}, now=now)[sha1_hex]
        except OSError as exc:
            self._put_back(fid)
            return UploadResult("paused", message=f"The shared folder can't be read: {_short(exc)}")
        if winner is not None:
            self._set(fid, now, STATUS.SKIPPED, reason=REASON.CLAIMED_BY_OTHER, peer=winner)
            return UploadResult("skipped", size=row.size, message="another computer claimed it first")
        if not self._same_details(row):
            return self._content_changed(row, now, started=False)
        is_heic = row.fmt == FORMAT.heic
        remove_people = bool(self.setting("strip_people"))
        try:
            names = self._people_names() if remove_people else frozenset()
        except people.Unreadable:  # never upload with names left in
            self._put_back(fid)
            return UploadResult("paused", message=NAMES_UNREADABLE)
        with self._lock:  # before the file is *Uploading* again: a crash from here on starts a fresh wait
            if self._lost.pop(fid, None) is not None:
                self._save_lost()
        self._set(fid, now, STATUS.UPLOADING)
        try:
            self._write_start(self._line("start", row, now, conv="heic-jpeg" if is_heic else None))
        except OSError as exc:  # no history entry, no upload
            self._set(fid, now, STATUS.CLAIMED)
            self._put_back(fid)
            return UploadResult("paused", message=f"The shared folder can't be written: {_short(exc)}")

        started = self._clock()
        sent_at: List[Optional[float]] = [None]
        stream = None
        try:
            if is_heic:
                with open(row.path, "rb") as f:
                    original = f.read()
                if hashlib.sha1(original).digest() != row.sha1:
                    return self._content_changed(row, now, started=True)
                conv = heic.convert_to_jpeg(row.path, data=original)
                del original
                fileobj, size, filename, ctype = conv.data, conv.size, conv.filename, "image/jpeg"
                if remove_people:
                    data = strip.strip_jpeg(fileobj.getvalue(), names | strip.xmp_names(conv.xmp))
                    fileobj, size = io.BytesIO(data), len(data)
                title = os.path.splitext(row.name)[0]
            else:
                stream = strip.open_for_upload(row.path, remove_people, names, row.sha1)
                fileobj, size, filename, title = stream, stream.size, row.name, None
                ctype = _CONTENT_TYPE.get(_FORMAT_NAME.get(row.fmt, ""), "application/octet-stream")
            params = flickr.upload_params(privacy=self.setting("privacy"), tags=scanner.folder_tags(row.tags),
                                          sha1_hex=sha1_hex, computer_id=self.me, title=title)
            if self._limiter is not None:
                fileobj = Throttled(fileobj, self._limiter)

            def progress(sent: int) -> None:
                if sent >= size and sent_at[0] is None:
                    sent_at[0] = self._clock()
                if on_progress is not None:
                    on_progress(sent)
            flickr_id = flickr.upload(client, fileobj, size, filename, params, content_type=ctype,
                                      on_progress=progress)
        except strip.ContentChanged:
            return self._content_changed(row, now, started=True)
        except heic.HeicUnavailable:
            return self._problem(row, now, "HEIC support isn't installed")
        except strip.StripError as exc:
            try:
                same = sha1_of(row.path) == row.sha1
            except OSError:
                same = True
            if not same:  # damaged because it is being rewritten: not this content's fault
                return self._content_changed(row, now, started=True)
            return self._problem(row, now, str(exc))
        except heic.HeicError as exc:
            return self._problem(row, now, str(exc))
        except FileNotFoundError:
            self._ledger_fail(row, now, "file gone")
            with self.db.transaction() as con:
                con.execute("UPDATE files SET status = ? WHERE id = ?", (STATUS.CLAIMED, fid))  # nothing was sent
                scanner.retire(con, "f.id = ?", (fid,), now)
            return UploadResult("vanished", size=row.size)
        except fc.RateLimited as exc:
            return self._retry_result(row, now, str(exc), after=exc.retry_after, throttled=True)
        except fc.FlickrError as exc:
            if exc.code in _FULL:
                return self._blocked(row, now, client, BLOCK_FULL, "upload limit", full=True)
            if exc.code in _LOGIN:
                return self._blocked(row, now, client, BLOCK_LOGIN, "login rejected")
            if exc.code in _SECURE:
                return self._blocked(row, now, client, BLOCK_SECURE,
                                     "secure connection required")
            if exc.code in _TRANSIENT:
                with self._lock:
                    tries = self._retry.get(row.id, (0, 0))[1]
                if tries + 1 >= MAX_CODE_TRIES:
                    return self._problem(row, now, exc.message or str(exc))
                return self._retry_result(row, now, str(exc))
            return self._problem(row, now, exc.message or str(exc))
        except fc.HttpError as exc:
            if exc.status >= 500 or exc.status in (408, 425):
                return self._after_error(row, now, exc, sent_at[0] is not None, self._clock() - started)
            return self._problem(row, now, str(exc))
        except (fc.FlickrClientError, OSError) as exc:
            return self._after_error(row, now, exc, sent_at[0] is not None, self._clock() - started)
        finally:
            if stream is not None:
                stream.close()

        ended = self._clock()
        done_t = int(now + (ended - started))
        self._set(fid, done_t, STATUS.UPLOADED, flickr_id=flickr_id, reason=None, how=None, peer=None)
        self._write_ledger(self._line("done", row, done_t, id=flickr_id, conv="heic-jpeg" if is_heic else None))
        with self._lock:
            self._retry.pop(fid, None)
            self._mismatch.pop(fid, None)
            if fid not in self._before:
                self._trial = False  # Flickr takes files again
        self._forget_count(LOST_COUNT_KEY, fid)
        sent = sent_at[0] if sent_at[0] is not None else ended
        return UploadResult("uploaded", flickr_id=flickr_id, size=row.size, media=row.kind,
                            upload_ms=int((sent - started) * 1000), wait_ms=int((ended - sent) * 1000),
                            hash_ms=hash_ms, check_ms=check_ms)

    # ------------------------------------------------------------- outcomes

    def _requeue(self, row: _Row, now: int, err: str) -> None:
        """Back to *claim settling* with the claim kept, so the upload is tried again."""
        self._set(row.id, now, STATUS.CLAIMED)
        self._write_ledger(self._line("fail", row, now, err=_short(err)))
        self._put_back(row.id)

    def _blocked(self, row: _Row, now: int, client: Any, block: str, err: str, *,
                 full: bool = False) -> UploadResult:
        """Flickr refused the login or the account: stop uploading, unless the login has changed, or a
        trial has begun, since this began: the trial finds out. Its file then waits again like the others, so that
        it isn't sent before the small ones."""
        with self._lock:
            before = row.id in self._before
            if client is self.client and not before:
                self.block = block
                self._block_full, self._block_t, self._trial = full, None, False
        if before:
            self._set(row.id, now, STATUS.QUEUED)  # ``keep_claims`` releases the claim
            self._write_ledger(self._line("fail", row, now, err=_short(err)))
        else:
            self._requeue(row, now, err)
        return UploadResult("paused", message=block)

    def _ledger_fail(self, row: _Row, now: int, err: str) -> None:
        self._write_ledger(self._line("fail", row, now, err=_short(err)))

    def _after_error(self, row: _Row, now: int, exc: Exception, all_sent: bool, took_s: float) -> UploadResult:
        """A network or server error. Before the last byte went, the upload can't have arrived, so it is
        tried again. After it, Flickr may well have it (the reply was lost or late): the file stays
        *Uploading* with its "started" line, and crash recovery settles it from the library list instead
        of risking a duplicate."""
        err = str(exc)
        if not all_sent:
            return self._retry_result(row, now, err)
        self._event(now, LEVEL.WARNING, row.id,
                    f"{row.rel_path}: sent, but Flickr's answer was lost ({_short(err)}); checking the library "
                    "before trying again")
        self._log_lost(row, exc, took_s)
        self._retry.pop(row.id, None)
        return UploadResult("uncertain", size=row.size, message=_short(err))

    def _log_lost(self, row: _Row, exc: Exception, took_s: float) -> None:
        """One line for finding why answers get lost (decision #292): no file name, path, message or key."""
        cause = exc.__cause__ or exc
        if not hasattr(cause, "idle_s"):
            conn = "connection unknown"
        elif cause.idle_s is None:
            conn = "new connection"
        else:
            conn = f"connection reused, idle {cause.idle_s:.0f} s"
        sends = self._counts(LOST_COUNT_KEY).get(row.id, (0, ""))[0] + 1
        log.warning("upload got no answer: file %d, %d bytes, try %d, %s, %.1f s after start, %s",
                    row.id, row.size, sends, type(cause).__name__, took_s, conn)

    def _retry_result(self, row: _Row, now: int, err: str, *, after: Optional[int] = None,
                      throttled: bool = False) -> UploadResult:
        with self._lock:
            tries = self._retry.get(row.id, (0, 0))[1] + 1
        if tries >= GIVE_WAY_TRIES and not throttled:
            why = self._unreadable(row)
            if why:  # the file's own fault: the user is told (Retry all brings it back)
                return self._problem(row, now, why)
        self._requeue(row, now, err)
        with self._lock:
            if row.id in self._ready:  # the retry timer decides when it is taken again
                self._ready.remove(row.id)
                self._ready.append(row.id)
        self._retry_in(row.id, now, after=after)
        with self._lock:
            tries = self._retry[row.id][1]
            if tries >= GIVE_WAY_TRIES and not throttled:
                self._retry[row.id] = (now + GIVE_WAY_S, tries)
                self._drop_ready(row.id)
                self._set(row.id, now, STATUS.QUEUED)  # keep_claims releases the claim
            wait_s = self._retry[row.id][0] - now
        return UploadResult("retry", size=row.size, message=_short(err), throttled=throttled, wait_s=wait_s)

    def _unreadable(self, row: _Row) -> Optional[str]:
        """Why the whole file can't be read, or ``None``: it can, or it isn't the file's fault (its drive is gone)."""
        try:
            sha1_of(row.path)
        except FileNotFoundError:
            return None
        except OSError as exc:
            return f"This file can't be read: {exc.strerror or exc}" if os.path.isdir(row.root) else None
        return None

    def _problem(self, row: _Row, now: int, message: str, *, reason: Optional[int] = None) -> UploadResult:
        self._set(row.id, now, STATUS.PROBLEM, reason=reason)
        self._event(now, LEVEL.ERROR, row.id, f"{row.rel_path}: {message}")
        # An interrupted one may be on Flickr: no "failed", so other computers stay held off it. A history line
        # is keyed by the fingerprint, so a file without one gets none.
        if reason != REASON.INTERRUPTED and row.sha1:
            self._ledger_fail(row, now, message)
        with self._lock:
            self._retry.pop(row.id, None)
            self._mismatch.pop(row.id, None)
        self.matcher.unread.forget(row.id)
        self._forget_count(STAT_COUNT_KEY, row.id)  # "Retry all" starts afresh
        if reason != REASON.INTERRUPTED:
            self._forget_count(LOST_COUNT_KEY, row.id)
        return UploadResult("problem", size=row.size, message=_short(message))

    # ------------------------------------------------------------- after a crash

    def interrupted(self) -> List[int]:
        """Files left *Uploading* by an earlier run (not the ones uploading now)."""
        return [r[0] for r in self.db.con.execute("SELECT id FROM files WHERE status = ? ORDER BY status_t",
                                                  (STATUS.UPLOADING,)) if r[0] not in self._inflight]

    def set_aside_interrupted(self, now: int) -> int:
        """Make every interrupted upload a Problem, for the user to decide: the account is being switched, so the new
        library list can't say whether it arrived."""
        rows = [r for r in (self._row(i) for i in self.interrupted()) if r is not None]
        for r in rows:
            self._problem(r, now, UNCONFIRMED, reason=REASON.INTERRUPTED)
        return len(rows)

    def _ledger_done(self, rows: List[_Row], now: int) -> Dict[bytes, int]:
        """Flickr IDs from our own history for these files' fingerprints (its ``done`` lines)."""
        wanted = {r.sha1 for r in rows if r.sha1}
        found: Dict[bytes, int] = {}
        after = {r.sha1: self.matcher.chosen_t(r.sha1) for r in rows if r.sha1}
        t0 = min(self._status_t(r.id) for r in rows)
        paths = {exchange.ledger_file(self.ledger.shared, self.me, t) for t in (t0, now)}
        try:
            for path in sorted(paths):
                for rec, _end in cfiles.iter_jsonl(path):
                    line = exchange.parse_ledger(rec)
                    if (line is not None and line.e == "done" and line.sha1 in wanted and line.id is not None
                            and (after[line.sha1] is None or line.t > after[line.sha1])):
                        found[line.sha1] = line.id
        except OSError:
            pass
        return found

    def _load_lost(self) -> Dict[int, Tuple[int, int]]:
        """The first recovery looks kept from the last run, so the 30 minutes count across restarts (decision #244).
        Each is ``[time, status_t]``: the look counts only for the same upload of the same file, so a database that was
        restored or rebuilt can't give a file an old look. Times are wall-clock seconds."""
        try:
            raw = json.loads(self.db.get_state(LOST_KEY) or "{}")
            return {int(k): (int(v[0]), int(v[1])) for k, v in raw.items()}
        except (ValueError, TypeError, AttributeError, IndexError, KeyError):
            return {}

    def _save_lost(self) -> None:
        """Call with ``_lock`` held."""
        text = json.dumps({k: list(v) for k, v in self._lost.items()}, sort_keys=True)
        if text != self._lost_saved:
            self.db.set_state(LOST_KEY, text)
            self._lost_saved = text

    def _status_t(self, file_id: int) -> int:
        return self.db.con.execute("SELECT status_t FROM files WHERE id = ?", (file_id,)).fetchone()[0]

    def recover_interrupted(self, now: int, refresh: Callable[[], bool], *,
                            wait_s: int = RECOVER_WAIT_S, give_up_s: int = RECOVER_GIVE_UP_S) -> RecoverResult:
        """Settle every file an earlier run left *Uploading*, without ever uploading it again unless
        it can be shown not to be on Flickr.

        1. Our own history: a ``done`` line for its fingerprint means it finished.
        2. The library list: ``refresh()`` brings the catalog up to date (it returns False if it
           couldn't); an item with the file's fingerprint tag means it arrived. If another
           computer uploaded that item, the file is skipped as already on Flickr.
        3. Not there: ``wait_s`` after the first look here (not after the upload began: it may have been lost
           or have stopped at any point of a long one), it goes back to waiting to upload
           (history gets a ``fail`` line, so other computers stop waiting for it). Sooner, it stays.
        4. If the library couldn't be read for ``give_up_s``, it becomes a Problem and the user
           decides (``resolve_interrupted``).
        """
        result = RecoverResult()
        rows = [r for r in (self._row(i) for i in self.interrupted()) if r is not None]
        with self._lock:
            fresh = {}
            for r in rows:
                st = self._status_t(r.id)
                old = self._lost.get(r.id)
                fresh[r.id] = old if old is not None and old[1] == st else (now, st)  # an entry of an earlier upload of this id is not used
            self._lost = fresh
            self._save_lost()
        if not rows:
            return result
        for r in rows:
            if r.sha1 is None:  # hashed before every upload, so this shouldn't happen; treat as unknown
                self._problem(r, now, "Upload was interrupted and its fingerprint is missing",
                              reason=REASON.INTERRUPTED)
                result.problems += 1
        rows = [r for r in rows if r.sha1 is not None]

        done = self._ledger_done(rows, now) if rows else {}
        left = []
        for r in rows:
            if r.sha1 in done:
                self._finish_recovered(r, now, done[r.sha1], write_line=False)
                result.from_ledger += 1
            else:
                left.append(r)
        if not left:
            return result

        try:
            result.refreshed = bool(refresh())
        except Exception:  # a refresh that fails must not stop recovery of the rest
            result.refreshed = False
        for r in left:
            item = self.matcher.item_with(r.sha1, self.matcher.chosen_t(r.sha1))
            hit = None if item is None else self.db.con.execute("SELECT id, by FROM cat.photos WHERE id = ?",
                                                                (item,)).fetchone()
            age = now - self._status_t(r.id)
            if hit is not None:
                # the ID; uploads made before decision #225 carry the computer's name instead
                if hit[1] == self.me or plain_name(hit[1] or "") == plain_name(self.name):
                    self._finish_recovered(r, now, hit[0], write_line=True)
                else:
                    self._set(r.id, now, STATUS.SKIPPED, reason=REASON.ON_FLICKR, flickr_id=hit[0])
                    self._forget_count(LOST_COUNT_KEY, r.id)
                result.found += 1
            elif result.refreshed and now - self._lost.get(r.id, (now, 0))[0] >= wait_s:
                with self._lock:
                    self._lost.pop(r.id, None)
                # one transaction, so a crash can't count a send and leave it to be counted again (the uploader's
                # lock first, as everywhere)
                with self._lock, self.db.transaction():
                    sends = self._count(LOST_COUNT_KEY, r.id, r.sha1.hex())
                    stop_it = sends >= LOST_TRIES  # not sent again by itself: "It's on Flickr" or "Upload again"
                    if stop_it:
                        self._problem(r, now, f"Sent {sends} times and never confirmed by Flickr, and it isn't in "
                                              "your library list, so FlickrSync stopped sending it",
                                      reason=REASON.INTERRUPTED)
                    else:
                        self._set(r.id, now, STATUS.QUEUED)
                if stop_it:
                    result.problems += 1
                else:
                    self._write_ledger(self._line("fail", r, now, err="interrupted"))
                    result.requeued += 1
            elif not result.refreshed and age >= give_up_s:
                self._problem(r, now, UNCONFIRMED,
                              reason=REASON.INTERRUPTED)
                result.problems += 1
            else:
                result.waiting += 1
        with self._lock:
            self._save_lost()
        return result

    def _finish_recovered(self, row: _Row, now: int, flickr_id: int, *, write_line: bool) -> None:
        self._set(row.id, now, STATUS.UPLOADED, flickr_id=flickr_id, reason=None, how=None, peer=None)
        self._forget_count(LOST_COUNT_KEY, row.id)
        if write_line:
            self._write_ledger(self._line("done", row, now, id=flickr_id,
                                          conv="heic-jpeg" if row.fmt == FORMAT.heic else None))

    def resolve_interrupted(self, file_id: int, on_flickr: bool, now: int) -> bool:
        """The user's answer for an interrupted upload that is a Problem: "It's on Flickr" or "Upload again"."""
        row = self._row(file_id)
        if row is None or row.status != STATUS.PROBLEM:
            return False
        if on_flickr:
            self._set(file_id, now, STATUS.SKIPPED, reason=REASON.ON_FLICKR)
            self._forget_count(LOST_COUNT_KEY, file_id)
        else:
            self._set(file_id, now, STATUS.QUEUED, reason=None)
        return True
