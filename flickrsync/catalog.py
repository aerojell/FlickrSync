"""The catalog: the account's Flickr library as FlickrSync knows it (PLAN.md ->
Duplicate detection, *Your other photo apps*).

Lives in ``catalog.db`` (attached as ``cat``) and stays in SQLite: nothing here
loads the library into memory. Three tables:

* ``photos``: every item on Flickr, read through ``people.getPhotos``.
* ``tombstones``: items that were on Flickr and have since been deleted.
  Local files matching one are skipped as "Deleted on Flickr".
* ``aliases``: earlier dates and titles of edited items, so an old local file
  still matches after an organizer app fixes a date.

Reading:

* **First read / weekly re-read** (:meth:`Catalog.read_all`): the whole library
  in upload-date windows. A window with more than ``MAX_PAGES`` pages is
  split in half, so any account size is read completely whatever Flickr's
  paging limit is. A *complete* re-read turns items that are gone into
  tombstones (source ``reread``); an incomplete one never does.
* **Refresh** (:meth:`Catalog.refresh`): only items uploaded since the
  watermark (a little before, because newly uploaded items can take a while
  to appear). At most every 5 minutes.

Nothing here talks to Flickr except through the client it is given, and only
``get_photos_page`` is used. Standard library only; Python 3.14+.
"""
from __future__ import annotations

import re
import sqlite3
from typing import Callable, Dict, Iterable, List, Mapping, Optional, Sequence, Tuple

from cedarwoodcommon import files
from flickrcommon import exchange, match
from flickrcommon.match import Candidate, Local
from flickrsync import flickr
from flickrsync.db import Database

#: A window with more pages than this is split (500 items per page).
MAX_PAGES = 8
#: Refresh at most this often (seconds), and re-read the whole library this often.
REFRESH_INTERVAL = 300
FULL_READ_INTERVAL = 7 * 86400
#: A refresh starts this far before the watermark, because new uploads can take a while to be listed.
OVERLAP = 6 * 3600
#: Items uploaded this recently are never tombstoned by a re-read (they may not be listed yet).
GRACE = 3600
#: A re-read that would tombstone more than this share of a catalog of more than ``SUSPICIOUS_MIN``
#: items is treated as a bad read (an API hiccup), not as deletions.
SUSPICIOUS_SHARE = 0.2
SUSPICIOUS_MIN = 100
#: At most this many earlier values are kept per item.
MAX_ALIASES = 5
#: Most candidates returned for one local file.
CANDIDATE_LIMIT = 250  #: of each kind; the largest real case seen was 171 (videos close in time), decision #295

PHOTO, VIDEO = 0, 1

_TAG_RE = re.compile(r'flickrsync:(sha1|by)=("[^"]*"|\S+)', re.IGNORECASE)


class CatalogError(Exception):
    pass


class Stopped(Exception):
    """A read was stopped by the caller (shutting down); what was read is kept."""


# --------------------------------------------------------------------------- parsing


def parse_taken(text: object) -> Optional[int]:
    """Flickr's ``datetaken`` (``YYYY-MM-DD HH:MM:SS``) as wall-clock seconds; ``None`` when
    it's missing or Flickr's "unknown" ``0000-00-00 00:00:00``."""
    try:
        return files.taken_to_seconds(str(text))
    except ValueError:
        return None


def parse_machine_tags(text: object) -> Tuple[Optional[bytes], Optional[str]]:
    """(fingerprint, computer ID; a name before decision #225) from an item's machine tags; ``None`` for what's missing or invalid."""
    sha1: Optional[bytes] = None
    by: Optional[str] = None
    for kind, value in _TAG_RE.findall(str(text or "")):
        value = value.strip('"')
        if kind.lower() == "sha1":
            try:
                sha1 = files.hex_to_sha1(value.lower())
            except ValueError:
                pass
        elif value:
            by = value
    return sha1, by


def _media(name: object) -> int:
    return VIDEO if name == "video" else PHOTO


def _norm_format(fmt: object) -> Optional[str]:
    fmt = match.norm_format(str(fmt) if fmt else None)
    return fmt


# --------------------------------------------------------------------------- results


class ReadResult:
    """What a read did (for the Overview and the event log)."""

    def __init__(self) -> None:
        self.items = 0  #: items listed by Flickr
        self.new = 0  #: items not in the catalog before
        self.changed = 0  #: items whose date taken or title changed (an alias was kept)
        self.calls = 0  #: API calls used
        self.tombstoned = 0  #: items found missing (full re-read only)
        self.complete = False
        self.suspicious = False  #: a re-read that looked wrong; nothing was tombstoned
        self.truncated = 0  #: windows of one second that still had too many pages

    def __repr__(self) -> str:  # pragma: no cover - debugging aid
        return f"ReadResult({self.__dict__})"


class ImportResult:
    """What importing a snapshot did."""

    def __init__(self) -> None:
        self.photos = 0  #: items added or updated
        self.tombstones = 0
        self.aliases = 0
        self.missing = 0  #: items the snapshot's newer full read doesn't list: now tombstones
        self.newer_read = False  #: the snapshot's full read was newer than ours
        self.suspicious = False  #: it would have tombstoned too much; nothing was removed

    def __repr__(self) -> str:  # pragma: no cover - debugging aid
        return f"ImportResult({self.__dict__})"


def _pages(rows: Iterable[tuple], size: int = 2000) -> Iterable[List[tuple]]:
    page: List[tuple] = []
    for row in rows:
        page.append(row)
        if len(page) >= size:
            yield page
            page = []
    if page:
        yield page


# --------------------------------------------------------------------------- the catalog


#: A snapshot counts as carrying the secrets when at most this share of photos lacks one (items uploaded since the read).
SECRETS_MISSING_SHARE = 0.01


class Candidates(List[Candidate]):
    """What :meth:`Catalog.find_candidates` found."""

    cut = False  #: a lookup had more hits than its limit, so some items were not looked at


class Catalog:
    """Reads and writes the ``cat`` schema of an open :class:`flickrsync.db.Database`."""

    def __init__(self, database: Database):
        self.progress: Optional[Dict[str, int]] = None  #: the first full read: items done, total, when it began
        self.db = database
        self.generation = 0  #: goes up when the list stops belonging to what a running read was told
        self._seen_on = False  # while a full read runs: note every listed ID in temp.seen
        self._wm = 0  # newest upload time seen by the running read

    # ------------------------------------------------------------- meta

    def meta(self, key: str, default: Optional[str] = None) -> Optional[str]:
        row = self.db.con.execute("SELECT value FROM cat.meta WHERE key = ?", (key,)).fetchone()
        return row[0] if row else default

    def set_meta(self, key: str, value: object) -> None:
        self.db.con.execute("INSERT INTO cat.meta (key, value) VALUES (?, ?) "
                            "ON CONFLICT(key) DO UPDATE SET value = excluded.value", (key, str(value)))

    def _meta_int(self, key: str) -> int:
        try:
            return int(self.meta(key) or 0)
        except ValueError:
            return 0

    @property
    def watermark(self) -> int:
        """Newest upload time (UTC seconds) the catalog includes."""
        return self._meta_int("watermark_t")

    @property
    def full_read_t(self) -> int:
        """When the library was last read completely (0 = never)."""
        return self._meta_int("full_read_t")

    @property
    def ready(self) -> bool:
        """Matching may start: the library was read completely (or a snapshot was loaded)."""
        return self.full_read_t > 0

    def full_read_due(self, now: int) -> bool:
        return now - self.full_read_t >= FULL_READ_INTERVAL

    @property
    def secrets_pending(self) -> bool:
        """The catalog was upgraded (decision #108) and no full read has filled in the photos' secrets yet."""
        return self.meta("secrets_pending") == "1"

    def refresh_due(self, now: int) -> bool:
        return now - self._meta_int("refresh_t") >= REFRESH_INTERVAL

    def _changed(self, now: int) -> None:
        self.set_meta("changed_t", now)

    @property
    def changed_t(self) -> int:
        """When the library list last changed (a new or changed item, a tombstone, an alias)."""
        return self._meta_int("changed_t")

    def counts(self) -> Dict[str, int]:
        con = self.db.con
        return {t: con.execute(f"SELECT COUNT(*) FROM cat.{t}").fetchone()[0]
                for t in ("photos", "tombstones", "aliases")}

    # ------------------------------------------------------------- writing items

    def add_alias(self, item_id: int, now: int, *, taken: Optional[int] = None, title: Optional[str] = None) -> bool:
        """Keep an earlier date taken or title of an item (first values win). Returns True if added."""
        if taken is None and title is None:
            return False
        con = self.db.con
        if taken is not None and con.execute("SELECT 1 FROM cat.aliases WHERE id = ? AND taken = ?",
                                             (item_id, taken)).fetchone():
            return False
        if title is not None and con.execute("SELECT 1 FROM cat.aliases WHERE id = ? AND title = ? COLLATE NOCASE",
                                             (item_id, title)).fetchone():
            return False
        if con.execute("SELECT COUNT(*) FROM cat.aliases WHERE id = ?", (item_id,)).fetchone()[0] >= MAX_ALIASES:
            return False
        con.execute("INSERT INTO cat.aliases (id, taken, title, seen_t) VALUES (?, ?, ?, ?)",
                    (item_id, taken, title, now))
        self._changed(now)
        return True

    def upsert(self, item: Mapping[str, object], now: int) -> str:
        """Add or update one item from :func:`flickrsync.flickr.parse_item`. Returns ``"new"``,
        ``"changed"`` (date taken or title differs; the old value is kept as an alias) or ``"same"``.
        An item that was wrongly tombstoned comes back to life: the listing is authoritative."""
        con = self.db.con
        fid = int(item["id"])  # type: ignore[call-overload]
        taken = parse_taken(item.get("taken"))
        title = str(item.get("title") or "")
        sha1, by = parse_machine_tags(item.get("machine_tags"))
        secret = str(item.get("secret") or "") or None
        row = con.execute("SELECT taken, title, sha1, by, secret FROM cat.photos WHERE id = ?", (fid,)).fetchone()
        outcome = "new"
        secret_filled = False
        if row is not None:
            old_taken, old_title, old_sha1, old_by, old_secret = row
            secret_filled = secret is not None and secret != old_secret
            secret = secret if secret is not None else old_secret
            sha1 = sha1 if sha1 is not None else old_sha1  # a removed tag doesn't forget the fingerprint
            by = by if by is not None else old_by
            moved_date = old_taken is not None and taken is not None and old_taken != taken
            moved_title = old_title is not None and title != old_title and bool(old_title)
            outcome = "same"
            if moved_date or moved_title:
                self.add_alias(fid, now, taken=old_taken if moved_date else None,
                               title=old_title if moved_title else None)
                outcome = "changed"
        con.execute(
            "INSERT OR REPLACE INTO cat.photos "
            "(id, media, taken, taken_gran, uploaded, width, height, format, title, server, osecret, sha1, by, secret) "
            "VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
            (fid, _media(item.get("media")), taken, int(item.get("taken_gran") or 0) or 0,
             int(item.get("uploaded") or 0), int(item.get("width") or 0) or None, int(item.get("height") or 0) or None,
             _norm_format(item.get("format")), title or None, str(item.get("server") or "") or None,
             str(item.get("osecret") or "") or None, sha1, by, secret))
        con.execute("DELETE FROM cat.tombstones WHERE id = ?", (fid,))
        if outcome != "same" or secret_filled:  # a newly learned secret makes the shared snapshot worth rewriting
            self._changed(now)
        return outcome

    def upsert_many(self, items: Iterable[Mapping[str, object]], now: int, result: Optional[ReadResult] = None) -> None:
        with self.db.transaction():
            for item in items:
                outcome = self.upsert(item, now)
                if result is not None:
                    result.items += 1
                    result.new += outcome == "new"
                    result.changed += outcome == "changed"
                if self._seen_on:
                    self.db.con.execute("INSERT OR IGNORE INTO temp.seen (id) VALUES (?)", (int(item["id"]),))  # type: ignore[call-overload]
                up = int(item.get("uploaded") or 0)  # type: ignore[call-overload]
                if up > self._wm:
                    self._wm = up

    # ------------------------------------------------------------- tombstones

    def tombstone(self, item_id: int, now: int, source: str, *, size: Optional[int] = None,
                  deleted_t: Optional[int] = None) -> bool:
        """Move an item from the catalog to the tombstones, keeping the metadata it had. Returns False
        if the item isn't in the catalog (nothing to match, so nothing is kept)."""
        con = self.db.con
        with self.db.transaction():
            cur = con.execute(
                "INSERT OR REPLACE INTO cat.tombstones (id, deleted_t, source, media, taken, width, height, "
                "format, title, size, sha1) SELECT id, ?, ?, media, taken, width, height, format, title, ?, sha1 "
                "FROM cat.photos WHERE id = ?", (deleted_t or now, source, size, item_id))
            if cur.rowcount == 0:
                return False
            con.execute("DELETE FROM cat.photos WHERE id = ?", (item_id,))
            self._changed(now)
        return True

    def tombstone_record(self, item_id: int, deleted_t: int, source: str, *, media: Optional[str] = None,
                         taken: Optional[int] = None, width: Optional[int] = None, height: Optional[int] = None,
                         fmt: Optional[str] = None, title: Optional[str] = None, size: Optional[int] = None,
                         sha1: Optional[bytes] = None) -> bool:
        """A tombstone for an item this catalog never saw, from what the app that deleted it told us.
        Needs something to match on (date taken, title or fingerprint). An existing tombstone is kept
        (the first notice wins). Returns True if one was added."""
        if taken is None and not title and sha1 is None:
            return False
        cur = self.db.con.execute(
            "INSERT OR IGNORE INTO cat.tombstones (id, deleted_t, source, media, taken, width, height, format, "
            "title, size, sha1) VALUES (?,?,?,?,?,?,?,?,?,?,?)",
            (item_id, deleted_t, source, _media(media), taken, width, height, _norm_format(fmt), title or None,
             size, sha1))
        if cur.rowcount > 0:
            self._changed(deleted_t)
        return cur.rowcount > 0

    def abandon(self) -> None:
        """Stop every read and import that is running: the login changed, or the list is being dropped. What they
        have not written yet is never written."""
        self.generation += 1

    def _check(self, generation: int) -> None:
        """Raise :class:`Stopped` if :meth:`abandon` ran since ``generation``. Inside a write transaction the answer
        holds until the commit, because :meth:`forget` needs the same write lock."""
        if generation != self.generation:
            raise Stopped()

    def _claim(self, generation: int, account: Optional[str]) -> None:
        """Say whose library this list is, as soon as anything is about to go into it."""
        with self.db.transaction():
            self._check(generation)
            if account:
                self.set_meta("account_nsid", account)

    def forget(self) -> None:
        """Drop the whole library list, with its tombstones and aliases: it belongs to an account that is no longer
        the one being set up (decision #141). Only this computer's rebuildable list; nothing on Flickr is touched."""
        with self.db.transaction() as con:
            self.abandon()
            for table in ("photos", "tombstones", "aliases"):
                con.execute(f"DELETE FROM cat.{table}")
            con.execute("DELETE FROM cat.meta WHERE key IN ('watermark_t', 'full_read_t', 'refresh_t', "
                        "'secrets_pending', 'changed_t', 'account_nsid', 'source')")

    # ------------------------------------------------------------- reading from Flickr

    def _read_range(self, client, lo: int, hi: int, now: int, result: ReadResult,
                    gate: Optional[Callable[[], None]], stop: Optional[Callable[[], bool]], generation: int) -> None:
        """Every item uploaded in ``[lo, hi]``, splitting windows that are too big."""
        todo: List[Tuple[int, int]] = [(lo, hi)]
        while todo:
            a, b = todo.pop()
            if stop is not None and stop():
                raise Stopped()
            if gate is not None:
                gate()
            self._check(generation)  # no more calls with a login that was just removed
            totals: List[int] = []
            items, pages = flickr.get_photos_page(client, 1, min_upload=a, max_upload=b, totals=totals)
            result.calls += 1
            with self.db.transaction():
                self._check(generation)
                self.upsert_many(items, now, result)
            if self.progress is not None:
                if not self.progress["total"] and totals:
                    self.progress["total"] = totals[0]  # the first window is the whole library
                if not (pages > MAX_PAGES and a < b):  # a window that gets split is read again, so don't count it
                    self.progress["done"] += len(items)
            if pages > MAX_PAGES and a < b:
                mid = (a + b) // 2
                todo.append((mid + 1, b))
                todo.append((a, mid))
                continue
            if pages > MAX_PAGES:
                result.truncated += 1
            for page in range(2, min(pages, MAX_PAGES) + 1):
                if stop is not None and stop():
                    raise Stopped()
                if gate is not None:
                    gate()
                self._check(generation)
                items, _ = flickr.get_photos_page(client, page, min_upload=a, max_upload=b)
                result.calls += 1
                with self.db.transaction():
                    self._check(generation)
                    self.upsert_many(items, now, result)
                if self.progress is not None:
                    self.progress["done"] += len(items)

    def _finish(self, now: int) -> None:
        if self._wm > self.watermark:
            self.set_meta("watermark_t", self._wm)

    def refresh(self, client, now: int, *, gate: Optional[Callable[[], None]] = None,
                stop: Optional[Callable[[], bool]] = None, generation: Optional[int] = None,
                account: Optional[str] = None) -> ReadResult:
        """Fetch what was uploaded since the watermark (with some overlap). Needs a finished first read."""
        if not self.ready:
            raise CatalogError("the first full read hasn't finished")
        generation = self.generation if generation is None else generation
        self._claim(generation, account)
        result = ReadResult()
        self._wm = self.watermark
        self._seen_on = False
        lo = max(0, self._wm - OVERLAP)
        self._read_range(client, lo, now + 86400, now, result, gate, stop, generation)
        with self.db.transaction():
            self._check(generation)
            self._finish(now)
            self.set_meta("refresh_t", now)
        result.complete = True
        return result

    def read_all(self, client, now: int, *, gate: Optional[Callable[[], None]] = None,
                 stop: Optional[Callable[[], bool]] = None, generation: Optional[int] = None,
                 account: Optional[str] = None) -> ReadResult:
        """Read the whole library. The first time this makes matching possible; later (weekly) it
        also notices items that disappeared from Flickr and turns them into tombstones, but only
        after a complete and plausible read."""
        generation = self.generation if generation is None else generation
        self._claim(generation, account)
        result = ReadResult()
        con = self.db.con
        con.execute("CREATE TEMP TABLE IF NOT EXISTS seen (id INTEGER PRIMARY KEY)")
        con.execute("DELETE FROM temp.seen")
        self._seen_on = True
        self._wm = self.watermark
        if not self.ready:  # the first read is the one Setup shows
            self.progress = {"done": 0, "total": 0, "since": now}
        try:
            self._read_range(client, 0, now + 86400, now, result, gate, stop, generation)
            with self.db.transaction():
                self._check(generation)
                self._finish(now)
                result.complete = True
                was_ready = self.ready
                cutoff = now - GRACE
                missing = [r[0] for r in con.execute(
                    "SELECT id FROM cat.photos WHERE uploaded <= ? AND id NOT IN (SELECT id FROM temp.seen)", (cutoff,))]
                total = con.execute("SELECT COUNT(*) FROM cat.photos").fetchone()[0]
                if was_ready and len(missing) > SUSPICIOUS_MIN and len(missing) > SUSPICIOUS_SHARE * total:
                    result.suspicious = True  # keep the catalog as it was; try again later
                elif was_ready:
                    for fid in missing:
                        result.tombstoned += self.tombstone(fid, now, "reread")
                if not result.suspicious:
                    self.set_meta("full_read_t", now)
                    self.set_meta("refresh_t", now)
                    self.set_meta("secrets_pending", 0)  # every item was read again, so every secret is known
                    if not was_ready:
                        self.set_meta("source", "flickr")  # where the list first came from (Setup step 7)
        finally:
            self.progress = None
            self._seen_on = False
            con.execute("DELETE FROM temp.seen")
        return result

    # ------------------------------------------------------------- the shared snapshot

    def snapshot_meta(self, computer: str, account_nsid: str, now: int) -> Dict[str, object]:
        """The ``meta`` of a snapshot of this catalog."""
        return {"account_nsid": account_nsid, "written_by": computer, "written_t": now,
                "watermark_t": self.watermark, "full_read_t": self.full_read_t}

    def snapshot_rows(self) -> Tuple[Iterable[tuple], Iterable[tuple], Iterable[tuple]]:
        """``(photos, tombstones, aliases)`` rows in the snapshot's column order, streamed in pages."""
        def stream(table: str, columns: Sequence[str], order: str) -> Iterable[tuple]:
            cur = self.db.con.execute(f"SELECT {','.join(columns)} FROM cat.{table} ORDER BY {order}")
            try:
                while True:
                    rows = cur.fetchmany(1000)
                    if not rows:
                        return
                    yield from (tuple(r) for r in rows)
            finally:
                cur.close()
        x = exchange
        return (stream("photos", x.PHOTO_COLUMNS, "id"), stream("tombstones", x.TOMBSTONE_COLUMNS, "id"),
                stream("aliases", x.ALIAS_COLUMNS, "id, seen_t"))

    def import_snapshot(self, snap: sqlite3.Connection, now: int, *, generation: Optional[int] = None,
                        account: Optional[str] = None) -> "ImportResult":
        """Merge another computer's snapshot into this catalog (rows are read in pages).

        * Items, tombstones and aliases we don't have are added.
        * If the snapshot comes from a **newer full read** than ours, its listing is authoritative:
          items we have that it doesn't list (and that were uploaded before that read, minus a grace
          period) become tombstones (source ``reread``), unless that would be a suspiciously large
          share, and our last-full-read time moves up to the snapshot's, so we needn't re-read.
        * If it is older than our own read, it never revives an item we know is deleted.
        """
        meta = exchange.snapshot_meta(snap)
        try:
            snap_full = int(meta.get("full_read_t", 0))
            snap_wm = int(meta.get("watermark_t", 0))
        except ValueError:
            raise CatalogError("the snapshot's meta is damaged")
        generation = self.generation if generation is None else generation
        self._claim(generation, account)
        con = self.db.con
        result = ImportResult()
        result.newer_read = snap_full > self.full_read_t
        was_ready = self.ready
        con.execute("CREATE TEMP TABLE IF NOT EXISTS seen (id INTEGER PRIMARY KEY)")
        con.execute("DELETE FROM temp.seen")
        try:
            cols = ",".join(exchange.PHOTO_COLUMNS)
            marks = ",".join("?" * len(exchange.PHOTO_COLUMNS))
            for page in _pages(exchange.iter_rows(snap, "photos", exchange.PHOTO_COLUMNS)):
                with self.db.transaction():
                    self._check(generation)
                    for row in page:
                        fid = row[0]
                        con.execute("INSERT OR IGNORE INTO temp.seen (id) VALUES (?)", (fid,))
                        if not result.newer_read and con.execute(
                                "SELECT 1 FROM cat.tombstones WHERE id = ?", (fid,)).fetchone():
                            continue
                        result.photos += self._merge_photo(row, now, cols, marks)
            for page in _pages(exchange.iter_rows(snap, "tombstones", exchange.TOMBSTONE_COLUMNS)):
                with self.db.transaction():
                    self._check(generation)
                    for row in page:
                        tcols = ",".join(exchange.TOMBSTONE_COLUMNS)
                        got = con.execute(
                            f"INSERT OR IGNORE INTO cat.tombstones ({tcols}) VALUES ({','.join('?' * len(row))})", row)
                        con.execute("DELETE FROM cat.photos WHERE id = ?", (row[0],))
                        result.tombstones += got.rowcount
            for page in _pages(exchange.iter_rows(snap, "aliases", exchange.ALIAS_COLUMNS)):
                with self.db.transaction():
                    self._check(generation)
                    for _id, taken, title, seen_t in page:
                        result.aliases += self.add_alias(_id, seen_t, taken=taken, title=title)
            with self.db.transaction():
                self._check(generation)
                if result.newer_read and was_ready:
                    cutoff = snap_full - GRACE
                    missing = [r[0] for r in con.execute(
                        "SELECT id FROM cat.photos WHERE uploaded <= ? AND id NOT IN (SELECT id FROM temp.seen)",
                        (cutoff,))]
                    total = con.execute("SELECT COUNT(*) FROM cat.photos").fetchone()[0]
                    if len(missing) > SUSPICIOUS_MIN and len(missing) > SUSPICIOUS_SHARE * total:
                        result.suspicious = True
                    else:
                        for fid in missing:
                            result.missing += self.tombstone(fid, now, "reread")
                if result.newer_read and not result.suspicious:
                    self.set_meta("full_read_t", snap_full)
                    if not was_ready:
                        self.set_meta("source", f"shared:{meta.get('written_by', '')}")
                    if int(meta.get("format_minor") or 0) >= 6 and self._secrets_known():
                        self.set_meta("secrets_pending", 0)  # a full read that really carries the secrets
                if snap_wm > self.watermark:
                    self.set_meta("watermark_t", snap_wm)
        finally:
            con.execute("DELETE FROM temp.seen")
        if result.photos or result.tombstones or result.aliases or result.missing:
            self._changed(now)
        return result

    def _secrets_known(self) -> bool:
        """True when nearly every photo has its secret (a computer that upgraded but hasn't re-read the library yet
        writes snapshots stamped minor 6 whose secrets are empty; those must not end the wait)."""
        total, missing = self.db.con.execute(
            "SELECT COUNT(*), COALESCE(SUM(secret IS NULL), 0) FROM cat.photos").fetchone()
        return missing <= total * SECRETS_MISSING_SHARE

    def _merge_photo(self, row: tuple, now: int, cols: str, marks: str) -> int:
        """Add or update one photo row from a snapshot, keeping earlier values as aliases. 1 if it changed anything."""
        con = self.db.con
        fid, taken, title, sha1, by, secret = row[0], row[2], row[8], row[11], row[12], row[13]
        old = con.execute("SELECT taken, title, sha1, by, secret FROM cat.photos WHERE id = ?", (fid,)).fetchone()
        if old is not None:
            otaken, otitle, osha1, oby, osecret = old
            if secret is None:
                secret = osecret  # a snapshot from before v1.7 never takes a known secret away
            if (otaken, otitle, osha1, oby, osecret) == (taken, title, sha1, by, secret):
                return 0
            if otaken is not None and taken is not None and otaken != taken:
                self.add_alias(fid, now, taken=otaken)
            if otitle and title != otitle:
                self.add_alias(fid, now, title=otitle)
            row = row[:11] + (sha1 if sha1 is not None else osha1, by if by is not None else oby, secret)
        con.execute(f"INSERT OR REPLACE INTO cat.photos ({cols}) VALUES ({marks})", row)
        con.execute("DELETE FROM cat.tombstones WHERE id = ?", (fid,))
        return 1

    # ------------------------------------------------------------- finding candidates for matching

    def _rows(self, table: str, ids: Sequence[int]) -> List[sqlite3.Row]:
        if not ids:
            return []
        marks = ",".join("?" * len(ids))
        return self.db.con.execute(
            f"SELECT id, media, taken, {'taken_gran' if table == 'photos' else '0'}, width, height, format, title, "
            f"sha1, {'NULL' if table == 'photos' else 'size'}, {'uploaded' if table == 'photos' else 'NULL'} FROM cat.{table} WHERE id IN ({marks}) ORDER BY id",
            list(ids)).fetchall()

    def find_candidates(self, local: Local, *, limit: int = CANDIDATE_LIMIT) -> Candidates:
        """Library items and tombstones that might be the same as ``local``: same fingerprint, same
        date taken (within 26 hours for videos), or same name, counting earlier values (aliases).
        Cheap, index-only lookups; at most ``limit`` of each kind (and of those matching both name and date).
        ``cut`` says that more were there."""
        con = self.db.con
        out = Candidates()
        names = []
        if local.name:
            stem = match.norm_name(local.name)
            names = [local.name] + ([stem] if stem and stem != local.name.casefold() else [])
        window = match.VIDEO_WINDOW if local.kind == "video" else 0

        media = VIDEO if local.kind == "video" else PHOTO

        def ids_in(table: str) -> List[int]:
            """Fingerprint hits, then items with both the name and the date, then name hits, then date hits. Each
            kind has its own cap, so a crowd of one kind never drops the others."""
            by_sha1: List[int] = []
            by_both: List[int] = []
            by_name: List[int] = []
            by_date: List[int] = []

            def add(into: List[int], sql: str, args: Tuple) -> None:
                hits = [r[0] for r in con.execute(sql, args + (limit + 1,))]
                out.cut = out.cut or len(hits) > limit
                into.extend(hits)

            if local.sha1 is not None:
                add(by_sha1, f"SELECT id FROM cat.{table} WHERE sha1 = ? LIMIT ?", (local.sha1,))
            if local.taken is not None:
                add(by_date, f"SELECT id FROM cat.{table} WHERE taken BETWEEN ? AND ? AND media = ? LIMIT ?",
                    (local.taken - window, local.taken + window, media))
                add(by_date, "SELECT id FROM cat.aliases WHERE taken BETWEEN ? AND ? LIMIT ?",
                    (local.taken - window, local.taken + window))  # an item's earlier dates, deleted or not
                for n in names:
                    add(by_both, f"SELECT id FROM cat.{table} WHERE title = ? COLLATE NOCASE "
                                 "AND taken BETWEEN ? AND ? AND media = ? LIMIT ?",
                        (n, local.taken - window, local.taken + window, media))
            for n in names:
                add(by_name, f"SELECT id FROM cat.{table} WHERE title = ? COLLATE NOCASE LIMIT ?", (n,))
                add(by_name, "SELECT id FROM cat.aliases WHERE title = ? COLLATE NOCASE LIMIT ?", (n,))
            ordered: List[int] = []
            for kind in (by_sha1, by_both, by_name, by_date):
                ids = list(dict.fromkeys(kind))
                out.cut = out.cut or len(ids) > limit
                ordered.extend(ids[:limit])
            ordered = list(dict.fromkeys(ordered))
            # an alias names an item by ID, whichever table it is in now: keep this table's own
            marks = ",".join("?" * len(ordered))
            if ordered:
                mine = {r[0] for r in con.execute(f"SELECT id FROM cat.{table} WHERE id IN ({marks})", ordered)}
                ordered = [i for i in ordered if i in mine]
            return ordered

        for table, deleted in (("photos", False), ("tombstones", True)):
            ids = ids_in(table)
            rows = self._rows(table, ids)
            alias_t: Dict[int, List[int]] = {}
            alias_n: Dict[int, List[str]] = {}
            if ids:
                marks = ",".join("?" * len(ids))
                for aid, at, an in con.execute(f"SELECT id, taken, title FROM cat.aliases WHERE id IN ({marks})", ids):
                    if at is not None:
                        alias_t.setdefault(aid, []).append(at)
                    if an is not None:
                        alias_n.setdefault(aid, []).append(an)
            for fid, media, taken, gran, w, h, fmt, title, sha1, size, uploaded in rows:
                out.append(Candidate(
                    id=fid, media="video" if media == VIDEO else "photo", taken=taken, taken_gran=gran,
                    width=w, height=h, format=fmt, title=title, sha1=sha1, deleted=deleted, size=size, uploaded=uploaded,
                    alias_taken=tuple(alias_t.get(fid, ())), alias_titles=tuple(alias_n.get(fid, ()))))
        return out
