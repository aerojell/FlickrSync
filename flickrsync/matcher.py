"""Checks waiting files against the library (PLAN.md -> Duplicate detection).

For each file that is "waiting to be checked" the matcher reads the header
(date taken, dimensions, real type), asks the catalog for candidates and applies
``flickrcommon.match``. The outcome moves the file on:

* a certain match -> **Skipped** ("Already on Flickr", or "Deleted on Flickr"
  for a tombstone), with how it matched and the Flickr ID;
* a local HEIC/JPG twin already on its way -> **Skipped** ("Duplicate of a local file");
* uncertain -> **In Review**, or, with the *skip* setting, **Skipped** as
  "Possible match on Flickr". Never uploaded either way (safety rule 8);
* nothing similar -> **Waiting to upload**.

Nothing here uploads, writes to Flickr or changes a local file. File sizes of
a few candidates are looked up with HEAD requests to the image server (not API
calls), only when the metadata alone isn't conclusive. Checking waits until
the catalog has been read completely.

Standard library only; Python 3.14+.
"""
from __future__ import annotations

import hashlib
import json
import os
import threading
import time
from dataclasses import dataclass, field
from typing import Callable, Dict, List, Optional, Sequence, Set, Tuple

from cedarwoodcommon import metadata
from flickrcommon import match
from flickrcommon.match import Local
from flickrsync import log, scanner, stats
from flickrsync.catalog import Catalog
from flickrsync.db import (DECISION, EVENT, FORMAT, HEAD_SIZES_MAX, HOW, KIND, LEVEL, MATCH_NOTES_MAX, REASON,
                           SIZE_SOURCE, STATUS, WHY, WORKING_MAX, Database, pack_ids, unpack_ids)

#: A hook for other computers' ledgers: given the local file, the time, and (for "Upload anyway") when the user
#: chose, return ``(reason, computer ID, Flickr ID or None)``. See ``shared.PeerLedger.check``.
PeerCheck = Callable[[Local, int, Optional[int]], Optional[Tuple[int, str, Optional[int]]]]
#: A hook for the user's earlier Review decisions (any computer): given a fingerprint, return
#: ``(DECISION code, Flickr ID or None, when)`` if the user already decided about a file with this content.
DecisionCheck = Callable[[bytes], Optional[Tuple[int, Optional[int], int]]]
#: Looks up an original's size on the image server: ``None`` if the server gives no size, ``match.UNKNOWN_SIZE`` if it
#: couldn't be asked or the original isn't there. May raise on network trouble.
SizeLookup = Callable[[str], Optional[int]]
HEAD_PRUNE_EVERY = 500  #: how many remembered sizes are written between checks of the table's cap
WAIT = -1  #: from ``recheck``: a size lookup failed, so the file isn't to be sent yet
REVIEW_RULE = 220  #: the matching change after which files already in Review are checked once more

_FORMAT_CODE = {name: code for name, code in FORMAT}
_FORMAT_NAME = {code: name for name, code in FORMAT}
_HOW_CODE = {name: code for name, code in HOW}
_STATUS_TWINS = (STATUS.QUEUED, STATUS.CLAIMED, STATUS.UPLOADING, STATUS.UPLOADED)

_LOG = log.get("matcher")
IMAGE_URL = "https://live.staticflickr.com/{server}/{id}_{secret}_o.{fmt}"


UNREAD_TRIES = 6  #: a file that can't be read is a Problem after this many tries (decision #162)
UNREAD_FIRST_S = 60  #: the wait after the first failure; it doubles each time
UNREAD_MAX = 500  #: files being counted at once
UNREAD_STALE_S = 3600  #: an entry not looked at this long after it was due can make room


def _empty(folder: str) -> bool:
    try:
        with os.scandir(folder) as entries:
            return next(entries, None) is None
    except OSError:
        return True


def cant_read_message(exc: OSError) -> str:
    return f"This file can't be read: {exc.strerror or exc}"


class Unread:
    """Files that couldn't be read: how often, and when to look again. In memory, at most ``UNREAD_MAX``; shared by
    the first check and the claim."""

    def __init__(self) -> None:
        self._files: Dict[int, Tuple[int, int]] = {}  # file id -> (not before, tries)
        self._lock = threading.Lock()

    def waiting(self, now: int) -> Set[int]:
        with self._lock:
            return {i for i, (not_before, _n) in self._files.items() if not_before > now}

    def failed(self, file_id: int, now: int) -> Optional[bool]:
        """Count a failure. ``True``: make it a Problem. ``False``: it waits. ``None``: there is no room to count it,
        so leave its folder for now (room comes as counted files end, or after about an hour)."""
        with self._lock:
            tries = self._files.get(file_id, (0, 0))[1] + 1
            if tries >= UNREAD_TRIES:
                self._files.pop(file_id, None)
                return True
            if file_id not in self._files and len(self._files) >= UNREAD_MAX:
                for i in [i for i, (t, _n) in self._files.items() if t < now - UNREAD_STALE_S]:
                    del self._files[i]  # gone, changed, or on a drive that is away
                if len(self._files) >= UNREAD_MAX:
                    return None
            self._files[file_id] = (now + UNREAD_FIRST_S * 2 ** (tries - 1), tries)
            return False

    def forget(self, file_id: int) -> None:
        with self._lock:
            self._files.pop(file_id, None)

    def __len__(self) -> int:
        with self._lock:
            return len(self._files)


@dataclass(frozen=True)
class DryRunItem:
    """What the full check would do with one local file (Setup step 10); nothing was written."""

    path: str
    what: str  #: a short sentence, e.g. "Would be skipped: Already on Flickr"
    would_upload: bool = False


DRY_RUN_HASH_MAX = 20 << 20  #: files up to this size are fingerprinted for the dry run (the rest skip that part)


@dataclass
class CheckResult:
    checked: int = 0
    queued: int = 0
    on_flickr: int = 0
    deleted: int = 0  #: matched a tombstone
    twins: int = 0
    by_other: int = 0
    review: int = 0
    possible: int = 0  #: skipped as a possible match
    unsupported: int = 0
    deferred: int = 0  #: couldn't be checked now (drive gone, no answer); left waiting
    unreadable: int = 0  #: the file itself couldn't be read; these don't count towards the pass's limit
    vanished: int = 0  #: deleted or moved since the scan; its record is retired
    size_lookups: int = 0
    unavailable_folders: Set[int] = field(default_factory=set)


def original_url(server: Optional[str], secret: Optional[str], item_id: int, fmt: Optional[str]) -> Optional[str]:
    """Where an original lives on the image server, or None if the catalog doesn't know."""
    if not server or not secret or not fmt:
        return None
    return IMAGE_URL.format(server=server, id=item_id, secret=secret, fmt=fmt)


class Matcher:
    def __init__(self, database: Database, catalog: Catalog, *, uncertain: Callable[[], str] = lambda: "review",
                 head_size: Optional[SizeLookup] = None, peer_check: Optional[PeerCheck] = None,
                 decision_check: Optional[DecisionCheck] = None):
        self.db = database
        self.catalog = catalog
        self._uncertain = uncertain
        self._head_size = head_size
        self._head_writes = 0
        self._notes_written = 0
        self._peer_check = peer_check
        self._decision_check = decision_check
        self.unread = Unread()

    # ------------------------------------------------------------- the pass

    def ready(self) -> bool:
        return self.catalog.ready

    def check_pending(self, now: int, *, limit: int = 200, stop: Optional[Callable[[], bool]] = None) -> CheckResult:
        """Check up to ``limit`` waiting files, oldest first. Does nothing until the catalog is ready."""
        result = CheckResult()
        if not self.ready():
            return result
        self._recheck_held(now)
        sizes: Dict[int, Optional[int]] = {}
        seen: Set[int] = set()
        waiting = self.unread.waiting(now)
        while result.checked + result.deferred + result.vanished < limit:
            if stop is not None and stop():
                break
            row = self._next_pending(result.unavailable_folders, seen, waiting)
            if row is None:
                break
            before = result.unreadable
            self._check_one(row, now, result, sizes)
            (waiting if result.unreadable > before else seen).add(row[0])
        return result

    def _recheck_held(self, now: int) -> None:
        """Once, after the matching rule changes: files waiting in Review go back to be checked (PLAN.md ->
        Duplicate detection, 7). Skipped files stay skipped."""
        if self.db.get_state("review_rule") == REVIEW_RULE:
            return
        with self.db.transaction() as con:
            con.execute("DELETE FROM review WHERE file_id IN (SELECT id FROM files WHERE status = ?)", (STATUS.REVIEW,))
            con.execute("UPDATE files SET status = ?, status_t = ?, reason = NULL, how = NULL, flickr_id = NULL "
                        "WHERE status = ?", (STATUS.PENDING, now, STATUS.REVIEW))
            self.db.set_state("review_rule", REVIEW_RULE)

    def _next_pending(self, skip_folders: Set[int], seen: Set[int], waiting: Set[int]) -> Optional[tuple]:
        sql = ("SELECT f.id, f.dir_id, f.name, f.size, f.sha1, d.folder_id, d.path, o.path "
               "FROM files f JOIN dirs d ON d.id = f.dir_id JOIN folders o ON o.id = d.folder_id "
               f"WHERE f.status <= {WORKING_MAX} AND f.status = {STATUS.PENDING} "
               # another computer's file list, not yet checked against the files (a folder's first scan)
               "AND NOT (o.scan_t IS NULL AND EXISTS (SELECT 1 FROM state WHERE key = 'prefill:' || o.id)) ")
        args: list = []
        if skip_folders:
            sql += f"AND d.folder_id NOT IN ({','.join('?' * len(skip_folders))}) "
            args += sorted(skip_folders)
        if waiting:
            sql += f"AND f.id NOT IN ({','.join('?' * len(waiting))}) "
            args += sorted(waiting)
        # ``seen`` is bounded by ``limit``; a few extra rows cover the files deferred earlier in this pass
        sql += "ORDER BY f.taken, f.id LIMIT ?"
        args.append(len(seen) + 1)
        for row in self.db.con.execute(sql, args):
            if row[0] not in seen:
                return row
        return None

    def _check_one(self, row: tuple, now: int, result: CheckResult, sizes: Dict[int, Optional[int]]) -> None:
        fid, dir_id, name, size, sha1, folder_id, rel, root = row
        path = os.path.join(root, *rel.split("/"), name) if rel else os.path.join(root, name)
        try:
            info = metadata.read_media(path)
        except OSError as exc:
            missing = isinstance(exc, FileNotFoundError)
            # as in the scanner, a folder that is empty now counts as unplugged (a drive's mount folder stays behind)
            if not os.path.isdir(root) or (missing and _empty(root)):
                result.deferred += 1
                result.unavailable_folders.add(folder_id)
                return
            if missing:  # no Problem for a file that is simply gone
                with self.db.transaction() as con:
                    scanner.retire(con, "f.id = ?", (fid,), now)
                self.unread.forget(fid)
                result.vanished += 1
                return
            result.unreadable += 1
            give_up = self.unread.failed(fid, now)
            if give_up is None:
                result.unavailable_folders.add(folder_id)
            elif give_up:
                self._unreadable(fid, now, size, f"{rel}/{name}" if rel else name, exc)
            return
        self.unread.forget(fid)
        if info is None:
            self._set(fid, now, STATUS.SKIPPED, reason=REASON.UNSUPPORTED)
            stats.record(self.db, now, None, size, stats.OTHER_SKIP)
            result.checked += 1
            result.unsupported += 1
            return
        width, height = info.display_size
        local = Local(kind=info.kind, name=name, format=info.format, width=width, height=height,
                      taken=info.taken, size=size, sha1=sha1)
        meta = dict(kind=_kind_code(info.kind), fmt=_FORMAT_CODE.get(info.format), taken=info.taken,
                    width=width, height=height)

        started = time.monotonic()
        outcome = self._decide(local, fid, now, result, sizes)
        if outcome is None:  # a size lookup failed on the network: try again later, as it was
            result.deferred += 1
            return
        status, extra = outcome
        self._record_note(fid, name, now, status, extra.pop("note", None))
        self._set(fid, now, status, **meta, **extra)
        result.checked += 1
        final = stats.outcome_for(status, extra.get("reason"))
        if final is not None:  # skipped here: one statistics row (what's uploaded later gets its own)
            stats.record(self.db, now, meta["kind"], size, final, check_ms=int((time.monotonic() - started) * 1000))

    def _unreadable(self, file_id: int, now: int, size: int, rel_path: str, exc: OSError) -> None:
        """A Problem, so the user sees it (**Retry** puts it back to be checked)."""
        with self.db.transaction() as con:
            changed = con.execute("UPDATE files SET status = ?, status_t = ?, reason = NULL WHERE id = ? AND status = ?",
                                  (STATUS.PROBLEM, now, file_id, STATUS.PENDING)).rowcount
            if not changed:  # skipped or retired while the read was failing
                return
            con.execute("INSERT INTO events (t, level, code, file_id, detail) VALUES (?,?,?,?,?)",
                        (now, LEVEL.ERROR, EVENT.UPLOAD_PROBLEM, file_id,
                         " ".join(f"{rel_path}: {cant_read_message(exc)}".split())[:200]))
        stats.record(self.db, now, None, size, stats.ERROR)

    def recheck(self, file_id: int, sha1: bytes, now: int) -> Optional[int]:
        """Check a queued or claimed file again once its fingerprint is known (just before it is uploaded).

        Applies the user's earlier decisions, other computers' ledgers and the catalog (whose
        fingerprint tags may now match) with the same rules as the first check. A file that
        turns out to be on Flickr is skipped, and one that is now uncertain goes to Review (or is
        skipped as a possible match). Returns the file's new status, ``None`` if nothing changed, or
        :data:`WAIT` if a size lookup failed on the network. The local-twin rule isn't applied again.
        """
        row = self.db.con.execute(
            "SELECT name, size, kind, fmt, taken, width, height FROM files WHERE id = ?", (file_id,)).fetchone()
        if row is None:
            return None
        name, size, kind, fmt, taken, width, height = row
        local = Local(kind="video" if kind == KIND.video else "photo", name=name, format=_FORMAT_NAME.get(fmt),
                      width=width, height=height, taken=taken, size=size, sha1=sha1)
        outcome = self._decide(local, file_id, now, CheckResult(), {}, twins=False)
        if outcome is None:
            return WAIT
        status, extra = outcome
        self._record_note(file_id, name, now, status, extra.pop("note", None))
        if status == STATUS.QUEUED:
            return None
        self._set(file_id, now, status, kind=kind, fmt=fmt, taken=taken, width=width, height=height, **extra)
        return status

    # ------------------------------------------------------------- proof that a file was sent

    def sent_by_other(self, local: Local, now: int,
                      after: Optional[int] = None) -> Optional[Tuple[int, str, Optional[int]]]:
        """What the other computers' upload histories say (``PeerCheck``)."""
        if self._peer_check is None or not local.sha1:
            return None
        return self._peer_check(local, now, after)

    def item_with(self, sha1: bytes, after: Optional[int] = None) -> Optional[int]:
        """A library item carrying this fingerprint tag, uploaded after ``after`` if given."""
        row = self.db.con.execute("SELECT id FROM cat.photos WHERE sha1 = ? AND uploaded > ? ORDER BY id LIMIT 1",
                                  (sha1, -1 if after is None else after)).fetchone()
        return row[0] if row else None

    def chosen_t(self, sha1: bytes) -> Optional[int]:
        """When the user chose "Upload anyway" or "Upload again" for this content, if they did."""
        decided = self._decision_check(sha1) if self._decision_check is not None else None
        if decided is None or decided[0] not in (DECISION.UPLOAD, DECISION.UPLOAD_AGAIN):
            return None
        return decided[2]

    def waiting_count(self) -> int:
        """How many files are still waiting: what :meth:`dry_run` takes its sample from."""
        return self.db.con.execute(f"SELECT count(*) FROM files WHERE status <= {WORKING_MAX}").fetchone()[0]

    def dry_run(self, now: int, limit: int = 5) -> List[DryRunItem]:
        """Run the full check on a few of the local files and say what would happen, without changing anything:
        no status, claim or ledger line is written and nothing is uploaded (Setup step 10). Files still waiting
        are preferred, spread across the list; a file that can't be read now is reported as such. Sizes already
        looked up are reused; a new lookup is a HEAD request to the image server, as in a real check."""
        if not self.ready():
            return []
        rows = self.db.con.execute(
            "SELECT f.id, f.name, f.size, f.sha1, d.path, o.path FROM files f JOIN dirs d ON d.id = f.dir_id "
            "JOIN folders o ON o.id = d.folder_id WHERE f.status <= ? ORDER BY f.id LIMIT 2000",
            (WORKING_MAX,)).fetchall()
        if not rows:  # everything is done: any ordinary file will show the rules
            rows = self.db.con.execute(
                "SELECT f.id, f.name, f.size, f.sha1, d.path, o.path FROM files f JOIN dirs d ON d.id = f.dir_id "
                "JOIN folders o ON o.id = d.folder_id WHERE f.status NOT IN (?, ?) ORDER BY f.id LIMIT 2000",
                (STATUS.SKIPPED, STATUS.PROBLEM)).fetchall()
        step = max(1, len(rows) // max(1, limit))
        out: List[DryRunItem] = []
        sizes: Dict[int, Optional[int]] = {}
        for fid, name, size, sha1, rel, root in rows[::step][:limit]:
            path = os.path.join(root, *rel.split("/"), name) if rel else os.path.join(root, name)
            try:
                info = metadata.read_media(path)
                if sha1 is None and size is not None and size <= DRY_RUN_HASH_MAX:
                    h = hashlib.sha1()
                    with open(path, "rb") as f:
                        for block in iter(lambda: f.read(1 << 20), b""):
                            h.update(block)
                    sha1 = h.digest()
            except OSError:
                out.append(DryRunItem(path, "Can't be read now (drive not connected?)"))
                continue
            if info is None:
                out.append(DryRunItem(path, "Would be skipped: Unsupported format"))
                continue
            width, height = info.display_size
            local = Local(kind=info.kind, name=name, format=info.format, width=width, height=height,
                          taken=info.taken, size=size, sha1=sha1)
            outcome = self._decide(local, fid, now, CheckResult(), sizes, twins=False)
            if outcome is None:
                out.append(DryRunItem(path, "Couldn't be checked now (no answer from Flickr's image server)"))
                continue
            status, extra = outcome  # its note is not kept: nothing is written
            if status == STATUS.QUEUED:
                out.append(DryRunItem(path, "Would be claimed, then uploaded", True))
            elif status == STATUS.REVIEW:
                out.append(DryRunItem(path, "Would go to Review"))
            else:
                out.append(DryRunItem(path, "Would be skipped: " + REASON.label(extra.get("reason"))))
        return out

    # ------------------------------------------------------------- deciding

    def classify(self, local: Local, now: int) -> Tuple[int, dict]:
        """What :meth:`_decide` would say about a file FlickrSync has no record of, **changing nothing** (the local
        API's lookup of an unknown file, decision #182): no row is written or queued, no local twin is looked for, and
        no network request is made, so a size that is not already remembered stays unknown and the file comes back as
        an uncertain match. Safe on any thread (each has its own connection)."""
        out = self._decide(local, 0, now, CheckResult(), {}, twins=False, network=False)
        if out is None:
            return STATUS.QUEUED, {}
        out[1].pop("note", None)  # the evidence is kept only for a file FlickrSync has a record of
        return out

    def _decide(self, local: Local, fid: int, now: int, result: CheckResult,
                sizes: Dict[int, Optional[int]], twins: bool = True,
                network: bool = True) -> Optional[Tuple[int, dict]]:
        # The user's own earlier choice about this content comes first, whatever another computer did.
        decided = self._decision_check(local.sha1) if self._decision_check is not None and local.sha1 else None
        if decided is not None:
            code, flickr_id = decided[:2]
            if code == DECISION.SAME and flickr_id is not None:
                return STATUS.SKIPPED, dict(reason=REASON.MARKED_SAME, how=_HOW_CODE["review"], flickr_id=flickr_id)
            if code in (DECISION.UPLOAD, DECISION.UPLOAD_AGAIN):
                # The choice is done once any computer has sent the file after it was made (decision #160).
                sent = self.sent_by_other(local, now, decided[2])
                if sent is not None:
                    result.by_other += 1
                    return STATUS.SKIPPED, dict(reason=sent[0], peer=sent[1], flickr_id=sent[2])
                item = self.item_with(local.sha1, decided[2])
                if item is not None:
                    result.on_flickr += 1
                    return STATUS.SKIPPED, dict(reason=REASON.ON_FLICKR, how=_HOW_CODE["exact"], flickr_id=item)
                result.queued += 1
                return STATUS.QUEUED, {}
        peer = self.sent_by_other(local, now)
        if peer is not None:
            reason, computer, flickr_id = peer
            result.by_other += 1
            return STATUS.SKIPPED, dict(reason=reason, peer=computer, flickr_id=flickr_id)

        cands = self.catalog.find_candidates(local)
        res = match.match(local, cands, sizes)
        fresh: Set[int] = set()  # sizes looked up for this file, as against remembered ones
        if res.need_sizes:
            if network:
                if not self._fetch_sizes(res.need_sizes, sizes, result, now, fresh):
                    return None
            else:  # only the sizes already remembered; what's missing leaves the match uncertain
                for item_id in res.need_sizes:
                    known = self._remembered_size(item_id)
                    if known is not None:
                        sizes[item_id] = known
            res = match.match(local, cands, sizes)

        if res.certain:
            if res.deleted:
                result.deleted += 1
                reason = REASON.DELETED
            else:
                result.on_flickr += 1
                reason = REASON.ON_FLICKR
            extra = dict(reason=reason, how=_HOW_CODE[res.how], flickr_id=res.id)
            if res.how == match.SIZE and fid:  # decided by size alone: keep what it rested on
                extra["note"] = self._note(local, cands, res, sizes, fresh)
            return STATUS.SKIPPED, extra

        if res.how == match.REVIEW:
            status, extra = self._uncertain_outcome(res, cands, result)
            if fid:
                extra["note"] = self._note(local, cands, res, sizes, fresh)
            return status, extra

        twin = self._local_twin(local, fid) if twins else None
        if twin is not None:
            other, other_status, other_is_heic = twin
            result.twins += 1
            # The HEIC is the camera original, so it is the one kept. A JPG twin that is only waiting
            # to upload gives way to it; one already claimed or uploading stays, and the HEIC is skipped.
            if match.norm_format(local.format) == "heic" and not other_is_heic and other_status == STATUS.QUEUED:
                with self.db.transaction() as con:
                    con.execute("UPDATE files SET status = ?, status_t = ?, reason = ?, dup_id = ? "
                                "WHERE id = ? AND status = ?",
                                (STATUS.SKIPPED, now, REASON.LOCAL_COPY, fid, other, STATUS.QUEUED))
                result.queued += 1
                return STATUS.QUEUED, {}
            return STATUS.SKIPPED, dict(reason=REASON.LOCAL_COPY, dup_id=other)
        result.queued += 1
        if res.ruled and fid:  # sent although a similar item was ruled out by size: keep why
            return STATUS.QUEUED, dict(note=self._note(local, cands, res, sizes, fresh))
        return STATUS.QUEUED, {}

    # ------------------------------------------------------------- the evidence (decision #227)

    def _note(self, local: Local, cands: Sequence, res: match.Result, sizes: Dict[int, Optional[int]],
              fresh: Set[int]) -> dict:
        """What a risky decision rested on: the rule, the nearest candidate as the catalog knew it, where its
        size came from, and how many candidates the size ruled out."""
        ids = [res.id] if res.id is not None else list(res.similar or res.ruled)
        cand = next((c for c in cands if ids and c.id == ids[0]), None)
        if cand is None or (cand.size is None and cand.id not in sizes):
            src = SIZE_SOURCE.NONE
        elif cand.size is None and sizes[cand.id] is None:
            src = SIZE_SOURCE.NO_SIZE
        elif cand.size is None and sizes[cand.id] == match.UNKNOWN_SIZE:
            src = SIZE_SOURCE.UNKNOWN
        elif cand.id in fresh:
            src = SIZE_SOURCE.LOOKED_UP
        else:
            src = SIZE_SOURCE.REMEMBERED
        size = cand.size if cand is not None and cand.size is not None else (
            sizes.get(cand.id) if cand is not None and isinstance(sizes.get(cand.id), int)
            and sizes.get(cand.id) != match.UNKNOWN_SIZE else None)
        return dict(rule=_HOW_CODE.get(res.how, 0) if res.certain else 0, cand=ids[0] if ids else None,
                    width=cand.width if cand else None, height=cand.height if cand else None,
                    taken=cand.taken if cand else None, size=size, ssrc=src,
                    ruled=len(res.ruled), ncands=len(set(res.similar) | set(res.ruled) | set(ids)),
                    how=res.how, local_size=local.size, local_width=local.width, local_height=local.height,
                    local_taken=local.taken)

    def _record_note(self, fid: int, name: str, now: int, status: int, note: Optional[dict]) -> None:
        """Log the evidence and keep it in ``match_notes``; a file checked again has its old note replaced or removed."""
        if note is None:
            _LOG.debug("match name=%s outcome=%s", json.dumps(name), STATUS.label(status))  # a clear decision
            if self.db.con.execute("SELECT 1 FROM match_notes WHERE file_id = ?", (fid,)).fetchone():
                with self.db.transaction() as c:
                    c.execute("DELETE FROM match_notes WHERE file_id = ?", (fid,))
            return
        fields = " ".join(f"{k}={'none' if v is None else (json.dumps(v) if k == 'name' else v)}" for k, v in (
            ("name", name), ("outcome", STATUS.label(status)),
            ("rule", note["how"]), ("cand", note["cand"]), ("cand_dims", f"{note['width']}x{note['height']}"),
            ("cand_taken", note["taken"]), ("cand_size", note["size"]), ("size_src", SIZE_SOURCE.label(note["ssrc"])),
            ("local_size", note["local_size"]), ("local_dims", f"{note['local_width']}x{note['local_height']}"),
            ("local_taken", note["local_taken"]), ("ruled", note["ruled"]), ("ncands", note["ncands"])))
        _LOG.info("match %s", fields)
        with self.db.transaction() as c:
            c.execute("INSERT OR REPLACE INTO match_notes (file_id, t, rule, cand, width, height, taken, size, ssrc, "
                      "ruled, ncands) VALUES (?,?,?,?,?,?,?,?,?,?,?)",
                      (fid, now, note["rule"], note["cand"], note["width"], note["height"], note["taken"],
                       note["size"], note["ssrc"], note["ruled"], note["ncands"]))
            self._notes_written += 1
            if (self._notes_written - 1) % HEAD_PRUNE_EVERY == 0:  # the first write after a start, then every so often
                extra = c.execute("SELECT count(*) FROM match_notes").fetchone()[0] - MATCH_NOTES_MAX
                if extra > 0:
                    c.execute("DELETE FROM match_notes WHERE file_id IN "
                              "(SELECT file_id FROM match_notes ORDER BY t, file_id LIMIT ?)", (extra,))

    def _uncertain_outcome(self, res: match.Result, cands: Sequence, result: CheckResult) -> Tuple[int, dict]:
        live = {c.id for c in cands if not c.deleted}
        similar = res.similar
        if not any(i in live for i in similar):
            why = WHY.TOMBSTONE
        elif len(similar) > 1:
            why = WHY.SEVERAL
        else:
            why = WHY.UNCONFIRMED
        extra = dict(review=(why, similar), flickr_id=similar[0] if similar else None)
        if self._uncertain() == "skip":
            result.possible += 1
            return STATUS.SKIPPED, dict(reason=REASON.POSSIBLE_MATCH, **extra)
        result.review += 1
        return STATUS.REVIEW, extra

    def _remembered_size(self, item_id: int) -> Optional[int]:
        row = self.db.con.execute("SELECT size FROM head_sizes WHERE id = ?", (item_id,)).fetchone()
        return row[0] if row else None

    def _remember_size(self, item_id: int, size: int, now: int) -> None:
        """Keep a looked-up size (an original never changes). The table is capped; the oldest go first."""
        con = self.db.con
        con.execute("INSERT OR REPLACE INTO head_sizes (id, size, t) VALUES (?,?,?)", (item_id, size, now))
        self._head_writes += 1
        if self._head_writes % HEAD_PRUNE_EVERY == 0:
            extra = con.execute("SELECT count(*) FROM head_sizes").fetchone()[0] - HEAD_SIZES_MAX
            if extra > 0:
                con.execute("DELETE FROM head_sizes WHERE id IN (SELECT id FROM head_sizes ORDER BY t, id LIMIT ?)",
                            (extra,))

    def _fetch_sizes(self, ids: Sequence[int], sizes: Dict[int, Optional[int]], result: CheckResult,
                     now: int = 0, fresh: Optional[Set[int]] = None) -> bool:
        """Look up original sizes: remembered ones first, then HEAD requests. False if the network failed and
        the file should wait."""
        con = self.db.con
        for item_id in ids:
            if item_id in sizes:
                continue
            known = self._remembered_size(item_id)
            if known is not None:
                sizes[item_id] = known
                continue
            row = con.execute("SELECT server, osecret, format FROM cat.photos WHERE id = ?", (item_id,)).fetchone()
            url = original_url(*row[:2], item_id, row[2]) if row else None
            if url is None or self._head_size is None:
                sizes[item_id] = match.UNKNOWN_SIZE  # a tombstone, or nothing to ask: not the same as "no size"
                continue
            try:
                sizes[item_id] = self._head_size(url)
                if fresh is not None:
                    fresh.add(item_id)
                result.size_lookups += 1
                if isinstance(sizes[item_id], int) and sizes[item_id] >= 0:
                    self._remember_size(item_id, sizes[item_id], now)
            except Exception:  # network trouble: don't decide on missing information
                return False
        return True

    def _local_twin(self, local: Local, fid: int) -> Optional[Tuple[int, int, bool]]:
        """An earlier file that is the same shot (HEIC and its exported JPG) and is already on its way to Flickr."""
        if local.kind != "photo" or local.taken is None or match.norm_format(local.format) not in ("heic", "jpg"):
            return None
        con = self.db.con
        for status in _STATUS_TWINS:
            for other, fmt, w, h, name in con.execute(
                    f"SELECT id, fmt, width, height, name FROM files WHERE "
                    f"{f'status <= {WORKING_MAX} AND ' if status <= WORKING_MAX else ''}status = {int(status)} "
                    "AND taken = ? AND id != ?",
                    (local.taken, fid)):
                theirs = Local(kind="photo", name=name, format=_FORMAT_NAME.get(fmt), width=w, height=h,
                               taken=local.taken)
                if match.local_twins(local, theirs):
                    return other, status, match.norm_format(theirs.format) == "heic"
        return None

    # ------------------------------------------------------------- writing

    def _set(self, fid: int, now: int, status: int, *, reason: Optional[int] = None, how: Optional[int] = None,
             flickr_id: Optional[int] = None, peer: Optional[str] = None, dup_id: Optional[int] = None,
             review: Optional[Tuple[int, Sequence[int]]] = None, kind: Optional[int] = None,
             fmt: Optional[int] = None, taken: Optional[int] = None, width: Optional[int] = None,
             height: Optional[int] = None) -> None:
        with self.db.transaction() as con:
            con.execute(
                "UPDATE files SET status = ?, status_t = ?, reason = ?, how = ?, flickr_id = ?, peer = ?, "
                "dup_id = ?, kind = coalesce(?, kind), fmt = ?, taken = ?, width = ?, height = ? WHERE id = ?",
                (status, now, reason, how, flickr_id, peer, dup_id, kind, fmt, taken, width, height, fid))
            con.execute("DELETE FROM review WHERE file_id = ?", (fid,))
            if review is not None:
                con.execute("INSERT INTO review (file_id, t, why, cands) VALUES (?,?,?,?)",
                            (fid, now, review[0], pack_ids(review[1])))

    # ------------------------------------------------------------- Review decisions (the user's own choices)

    def decide_same(self, file_id: int, flickr_id: int, now: int) -> bool:
        """"Same, skip": the user says the file is already on Flickr as ``flickr_id``."""
        return self._decide_from(file_id, now, STATUS.SKIPPED, reason=REASON.MARKED_SAME, how=_HOW_CODE["review"],
                                 flickr_id=flickr_id)

    def decide_upload(self, file_id: int, now: int) -> bool:
        """"Upload anyway", or "Upload again" for a file skipped as deleted: the user's own choice."""
        return self._decide_from(file_id, now, STATUS.QUEUED)

    def decide_sent(self, file_id: int, now: int, reason: int, flickr_id: Optional[int],
                    peer: Optional[str] = None) -> bool:
        """The user asked to upload it, but it turns out to be on Flickr already (decision #195)."""
        return self._decide_from(file_id, now, STATUS.SKIPPED, reason=reason, flickr_id=flickr_id, peer=peer,
                                 how=_HOW_CODE["exact"] if reason == REASON.ON_FLICKR else None)

    def _decide_from(self, file_id: int, now: int, status: int, **kw) -> bool:
        with self.db.transaction() as con:
            row = con.execute("SELECT status, reason FROM files WHERE id = ?", (file_id,)).fetchone()
            if row is None or not _decidable(*row):
                return False
            con.execute("UPDATE files SET status = ?, status_t = ?, reason = ?, how = ?, flickr_id = ?, peer = ?, "
                        "dup_id = NULL WHERE id = ?",
                        (status, now, kw.get("reason"), kw.get("how"), kw.get("flickr_id"), kw.get("peer"), file_id))
            con.execute("DELETE FROM review WHERE file_id = ?", (file_id,))
        return True

    def apply_uncertain_setting(self, now: int) -> int:
        """After the *uncertain matches* setting changed: move waiting uncertain files between the Review
        tab and "Possible match on Flickr". Nothing is ever uploaded by this. Returns files moved."""
        con = self.db.con
        if self._uncertain() == "skip":
            to, reason, flickr = STATUS.SKIPPED, REASON.POSSIBLE_MATCH, True
            where, args = f"status = {STATUS.REVIEW} AND id IN (SELECT file_id FROM review)", ()
        else:
            to, reason, flickr = STATUS.REVIEW, None, False
            where, args = f"status = {STATUS.SKIPPED} AND reason = {REASON.POSSIBLE_MATCH}", ()
        with self.db.transaction():
            ids = [r[0] for r in con.execute(f"SELECT id FROM files WHERE {where}", args)]
            for fid in ids:
                first = None
                if flickr:
                    blob = con.execute("SELECT cands FROM review WHERE file_id = ?", (fid,)).fetchone()
                    cands = unpack_ids(blob[0]) if blob else ()
                    first = cands[0] if cands else None
                con.execute("UPDATE files SET status = ?, status_t = ?, reason = ?, flickr_id = ? WHERE id = ?",
                            (to, now, reason, first, fid))
        return len(ids)


def _decidable(status: int, reason: Optional[int]) -> bool:
    """Files the user may decide on: in Review, skipped as a possible match, or skipped as deleted on Flickr."""
    if status == STATUS.REVIEW:
        return True
    return status == STATUS.SKIPPED and reason in (REASON.POSSIBLE_MATCH, REASON.DELETED)


def _kind_code(kind: str) -> int:
    return KIND.code("video") if kind == "video" else KIND.code("photo")
