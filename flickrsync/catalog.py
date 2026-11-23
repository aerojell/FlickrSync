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
``get_photos_page`` is used. Standard library only; Python 3.10+.
"""
from __future__ import annotations

import re
import sqlite3
from typing import Callable, Dict, Iterable, List, Mapping, Optional, Sequence, Tuple

from cedarwoodcommon import files
from flickrcommon import match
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
CANDIDATE_LIMIT = 40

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
    """(fingerprint, computer name) from an item's machine tags; ``None`` for what's missing or invalid."""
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


# --------------------------------------------------------------------------- the catalog


class Catalog:
    """Reads and writes the ``cat`` schema of an open :class:`flickrsync.db.Database`."""

    def __init__(self, database: Database):
        self.db = database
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

    def refresh_due(self, now: int) -> bool:
        return now - self._meta_int("refresh_t") >= REFRESH_INTERVAL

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
        row = con.execute("SELECT taken, title, sha1, by FROM cat.photos WHERE id = ?", (fid,)).fetchone()
        outcome = "new"
        if row is not None:
            old_taken, old_title, old_sha1, old_by = row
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
            "(id, media, taken, taken_gran, uploaded, width, height, format, title, server, osecret, sha1, by) "
            "VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)",
            (fid, _media(item.get("media")), taken, int(item.get("taken_gran") or 0) or 0,
             int(item.get("uploaded") or 0), int(item.get("width") or 0) or None, int(item.get("height") or 0) or None,
             _norm_format(item.get("format")), title or None, str(item.get("server") or "") or None,
             str(item.get("osecret") or "") or None, sha1, by))
        con.execute("DELETE FROM cat.tombstones WHERE id = ?", (fid,))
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
        return cur.rowcount > 0

    # ------------------------------------------------------------- reading from Flickr

    def _read_range(self, client, lo: int, hi: int, now: int, result: ReadResult,
                    gate: Optional[Callable[[], None]], stop: Optional[Callable[[], bool]]) -> None:
        """Every item uploaded in ``[lo, hi]``, splitting windows that are too big."""
        todo: List[Tuple[int, int]] = [(lo, hi)]
        while todo:
            a, b = todo.pop()
            if stop is not None and stop():
                raise Stopped()
            if gate is not None:
                gate()
            items, pages = flickr.get_photos_page(client, 1, min_upload=a, max_upload=b)
            result.calls += 1
            self.upsert_many(items, now, result)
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
                items, _ = flickr.get_photos_page(client, page, min_upload=a, max_upload=b)
                result.calls += 1
                self.upsert_many(items, now, result)

    def _finish(self, now: int) -> None:
        if self._wm > self.watermark:
            self.set_meta("watermark_t", self._wm)

    def refresh(self, client, now: int, *, gate: Optional[Callable[[], None]] = None,
                stop: Optional[Callable[[], bool]] = None) -> ReadResult:
        """Fetch what was uploaded since the watermark (with some overlap). Needs a finished first read."""
        if not self.ready:
            raise CatalogError("the first full read hasn't finished")
        result = ReadResult()
        self._wm = self.watermark
        self._seen_on = False
        lo = max(0, self._wm - OVERLAP)
        self._read_range(client, lo, now + 86400, now, result, gate, stop)
        self._finish(now)
        self.set_meta("refresh_t", now)
        result.complete = True
        return result

    def read_all(self, client, now: int, *, gate: Optional[Callable[[], None]] = None,
                 stop: Optional[Callable[[], bool]] = None) -> ReadResult:
        """Read the whole library. The first time this makes matching possible; later (weekly) it
        also notices items that disappeared from Flickr and turns them into tombstones, but only
        after a complete and plausible read."""
        result = ReadResult()
        con = self.db.con
        con.execute("CREATE TEMP TABLE IF NOT EXISTS seen (id INTEGER PRIMARY KEY)")
        con.execute("DELETE FROM temp.seen")
        self._seen_on = True
        self._wm = self.watermark
        try:
            self._read_range(client, 0, now + 86400, now, result, gate, stop)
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
        finally:
            self._seen_on = False
            con.execute("DELETE FROM temp.seen")
        return result

    # ------------------------------------------------------------- finding candidates for matching

    def _rows(self, table: str, ids: Sequence[int]) -> List[sqlite3.Row]:
        if not ids:
            return []
        marks = ",".join("?" * len(ids))
        return self.db.con.execute(
            f"SELECT id, media, taken, {'taken_gran' if table == 'photos' else '0'}, width, height, format, title, "
            f"sha1, {'NULL' if table == 'photos' else 'size'} FROM cat.{table} WHERE id IN ({marks}) ORDER BY id",
            list(ids)).fetchall()

    def find_candidates(self, local: Local, *, limit: int = CANDIDATE_LIMIT) -> List[Candidate]:
        """Library items and tombstones that might be the same as ``local``: same fingerprint, same
        date taken (within 26 hours for videos), or same name, counting earlier values (aliases).
        Cheap, index-only lookups; at most ``limit`` of each kind."""
        con = self.db.con
        names = []
        if local.name:
            stem = match.norm_name(local.name)
            names = [local.name] + ([stem] if stem and stem != local.name.casefold() else [])
        window = match.VIDEO_WINDOW if local.kind == "video" else 0

        def ids_in(table: str) -> List[int]:
            found: List[int] = []

            def add(sql: str, args: Tuple) -> None:
                found.extend(r[0] for r in con.execute(sql, args + (limit,)))

            if local.sha1 is not None:
                add(f"SELECT id FROM cat.{table} WHERE sha1 = ? LIMIT ?", (local.sha1,))
            if local.taken is not None:
                add(f"SELECT id FROM cat.{table} WHERE taken BETWEEN ? AND ? LIMIT ?",
                    (local.taken - window, local.taken + window))
                if table == "photos":
                    add("SELECT id FROM cat.aliases WHERE taken BETWEEN ? AND ? LIMIT ?",
                        (local.taken - window, local.taken + window))
            for n in names:
                add(f"SELECT id FROM cat.{table} WHERE title = ? COLLATE NOCASE LIMIT ?", (n,))
                if table == "photos":
                    add("SELECT id FROM cat.aliases WHERE title = ? COLLATE NOCASE LIMIT ?", (n,))
            return sorted(set(found))[:limit]

        out: List[Candidate] = []
        for table, deleted in (("photos", False), ("tombstones", True)):
            ids = ids_in(table)
            if table == "photos":
                # an alias lookup can name an item that has since become a tombstone
                ids = [i for i in ids if con.execute("SELECT 1 FROM cat.photos WHERE id = ?", (i,)).fetchone()]
            rows = self._rows(table, ids)
            alias_t: Dict[int, List[int]] = {}
            alias_n: Dict[int, List[str]] = {}
            if table == "photos" and ids:
                marks = ",".join("?" * len(ids))
                for aid, at, an in con.execute(f"SELECT id, taken, title FROM cat.aliases WHERE id IN ({marks})", ids):
                    if at is not None:
                        alias_t.setdefault(aid, []).append(at)
                    if an is not None:
                        alias_n.setdefault(aid, []).append(an)
            for fid, media, taken, gran, w, h, fmt, title, sha1, size in rows:
                out.append(Candidate(
                    id=fid, media="video" if media == VIDEO else "photo", taken=taken, taken_gran=gran,
                    width=w, height=h, format=fmt, title=title, sha1=sha1, deleted=deleted, size=size,
                    alias_taken=tuple(alias_t.get(fid, ())), alias_titles=tuple(alias_n.get(fid, ()))))
        return out
