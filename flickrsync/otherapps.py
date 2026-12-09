"""Your other photo apps: what they tell FlickrSync, and what FlickrSync tells them
(PLAN.md -> *Your other photo apps*, docs/FOR-OTHER-APPS.md sections 5, 6 and 11).

**Information from other apps can only make FlickrSync upload less**: a deletion
becomes a tombstone, an edit becomes an alias. Nothing here calls Flickr, uploads,
or writes outside FlickrSync's own places: its own folder in ``CedarwoodApps-local/``
and its copy of the spec in ``shared/`` (safety rule 11).

Two parts: the apps in Google Drive's ``CedarwoodApps/`` (:class:`RemoteApps`: ``deleted``
and ``edited`` lines) and the apps on this computer in ``CedarwoodApps-local/``
(:class:`LocalApps`: ``moved``, ``deleted-local``, ``fingerprints.db``, drive turns),
plus FlickrSync's own presence.

Efficiency (decision #77): a file whose size and modified time haven't changed isn't opened; a saved
position also keeps a checksum of the file's first bytes, so a replaced file is read again; positions of
files that are gone are dropped; lines are applied in chunks of about 500 per transaction; state is
written only when something changed; and the local exchange looks up drives only when a line needs one.
"""
import json
import os
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Callable, Dict, Iterable, Iterator, List, Optional, Set, Tuple

from cedarwoodcommon import apps, files, volumes
from cedarwoodcommon.files import StreamPos, StreamRead
from flickrcommon import exchange
from flickrsync import scanner
from flickrsync.catalog import Catalog
from flickrsync.db import EVENT, LEVEL, MODE, Database

OWN_APP = "FlickrSync"
POLL_INTERVAL = 15 * 60  #: other apps' files are read at start-up and this often
POSITIONS_KEY = "otherapps_positions"
INFO_KEY = "otherapps_info"
SPEC_NAME = "FOR-OTHER-APPS.md"
SPEC_LOCAL = "FOR-OTHER-APPS-LOCAL.md"  #: sections 11 to 13, joined back in the shared copy
CHUNK = 500  #: lines applied in one transaction
DIR_LIST_MIN = 20  #: moves into one folder before it is listed instead of each file being checked


def _load_json(db: Database, key: str) -> dict:
    raw = db.get_state(key)
    try:
        obj = json.loads(raw) if raw else {}
    except ValueError:
        return {}
    return obj if isinstance(obj, dict) else {}


def _dump(obj: dict) -> str:
    return json.dumps(obj, sort_keys=True, separators=(",", ":"))


def _load_positions(db: Database, key: str) -> Dict[str, StreamPos]:
    out = {}
    for k, v in _load_json(db, key).items():
        pos = StreamPos.from_json(v)
        if pos is not None:
            out[k] = pos
    return out


def _prune(positions: Dict[str, StreamPos], seen: Set[str], listed_apps: Set[str]) -> None:
    """Drop positions of files that are gone. An app that wasn't listed this time (no usable ``app.json``,
    another account) or isn't there at all keeps its positions: it may only be away for now."""
    for key in list(positions):
        app = key.split("/", 1)[0]
        if app in listed_apps and key not in seen:
            del positions[key]


def _info_without_times(info: dict) -> str:
    def clean(v):
        if isinstance(v, dict):
            return {k: clean(x) for k, x in v.items() if k not in ("checked_t", "_checked_t")}
        return v
    return _dump(clean(info))


@dataclass
class AppReport:
    """What Settings -> *Your other photo apps* shows about one app."""

    name: str
    version: Optional[str] = None
    problem: Optional[str] = None  #: why its files aren't used (no app.json, another account, ...)
    deleted: int = 0  #: deletions turned into tombstones
    edited: int = 0  #: edits turned into aliases
    bad_lines: int = 0  #: lines skipped: unparseable, newer format, or not valid
    checked_t: Optional[int] = None
    dashboard_url: Optional[str] = None
    dashboard_item_url: Optional[str] = None


class RemoteApps:
    """Reads ``CedarwoodApps/<app>/`` incrementally and applies it to the catalog."""

    def __init__(self, database: Database, catalog: Catalog, root: Path, account_nsid: Optional[str]):
        self.db, self.catalog, self.root, self.nsid = database, catalog, Path(root), account_nsid
        self._last_t: Optional[int] = None  #: when this run last looked (every start-up looks once)

    # ---- stored state (small JSON in the state table)

    def _load(self, key: str) -> dict:
        return _load_json(self.db, key)

    def _save(self, key: str, obj: dict) -> None:
        self.db.set_state(key, _dump(obj))

    def due(self, now: int) -> bool:
        return self._last_t is None or now - self._last_t >= POLL_INTERVAL

    def reports(self) -> List[AppReport]:
        """The apps found at the last check, for the Settings tab."""
        info = self._load(INFO_KEY)
        out = []
        for name, rec in sorted(info.items()):
            if name.startswith("_") or not isinstance(rec, dict):
                continue
            out.append(AppReport(name, rec.get("version"), rec.get("problem"), int(rec.get("deleted", 0)),
                                 int(rec.get("edited", 0)), int(rec.get("bad", 0)),
                                 self._last_t if self._last_t is not None else rec.get("checked_t"),
                                 rec.get("dashboard_url"), rec.get("dashboard_item_url")))
        return out

    # ---- reading

    def poll(self, now: int, *, force: bool = False) -> List[AppReport]:
        """Read every app's new lines and apply them. Waits until the library has been read once,
        so a deletion is never applied to a catalog that doesn't know the item yet.

        Positions are saved only after a file's lines were applied, so a crash repeats lines
        (harmless: a tombstone or alias is added once) and never loses them.
        """
        if not self.catalog.ready or not (force or self.due(now)):
            return self.reports()
        positions = _load_positions(self.db, POSITIONS_KEY)
        old_positions = {k: v.as_json() for k, v in positions.items()}
        old_info = self._load(INFO_KEY)
        info: Dict[str, object] = {}
        seen: Set[str] = set()
        listed: Set[str] = set()
        found = apps.discover_apps(self.root, exclude=(OWN_APP,))
        for app in found:
            info[app.name] = self._poll_app(app, positions, now, old_info.get(app.name) or {}, seen, listed)
        _prune(positions, seen, listed)
        self._last_t = now
        new_positions = {k: v.as_json() for k, v in positions.items()}
        if new_positions != old_positions or _info_without_times(info) != _info_without_times(old_info):
            for rec in info.values():
                rec["checked_t"] = now  # type: ignore[index]
            with self.db.transaction():
                self._save(POSITIONS_KEY, new_positions)
                self._save(INFO_KEY, info)
        return self.reports()

    def _poll_app(self, app: apps.AppInfo, positions: Dict[str, StreamPos], now: int, before: dict,
                  seen: Set[str], listed: Set[str]) -> dict:
        rec = {"deleted": int(before.get("deleted", 0)), "edited": int(before.get("edited", 0)),
               "bad": int(before.get("bad", 0)), "checked_t": before.get("checked_t", now)}
        obj = app.app_json
        if obj is None:
            rec["problem"] = {"mismatch": "app.json names a different app"}.get(app.status, "no usable app.json")
            return rec
        rec["version"] = obj.get("version") if isinstance(obj.get("version"), str) else None
        for k in ("dashboard_url", "dashboard_item_url"):
            if isinstance(obj.get(k), str):
                rec[k] = obj[k]
        nsid = obj.get("account_nsid")
        if not isinstance(nsid, str) or (self.nsid is not None and nsid != self.nsid):
            rec["problem"] = "belongs to another Flickr account" if isinstance(nsid, str) else "app.json has no account"
            return rec
        if self.nsid is None:
            rec["problem"] = "this computer isn't connected to Flickr yet"
            return rec
        listed.add(app.name)
        for base, parse, apply in (("deleted", exchange.parse_deleted, self._apply_deleted),
                                   ("edited", exchange.parse_edited, self._apply_edited)):
            for path in apps.stream_files(app.folder, base, instances=True):
                key = f"{app.name}/{files.logical_name(path.name)}"
                seen.add(key)
                rd = StreamRead(path, positions.get(key))
                if rd.unchanged:
                    continue
                stats = files.ReadStats()
                end, done, bad = rd.offset, 0, 0
                chunk: List[Tuple[dict, int]] = []

                def flush() -> None:
                    nonlocal end, done, bad
                    with self.db.transaction():
                        for line, line_end in chunk:
                            item = parse(line)
                            if item is None:
                                bad += 1
                            elif apply(item, app.name, now):
                                done += 1
                            end = line_end
                    chunk.clear()

                for line, line_end in rd.lines(stats):
                    chunk.append((line, line_end))
                    if len(chunk) >= CHUNK:
                        flush()
                if chunk:
                    flush()
                rec["bad"] += bad + stats.invalid + stats.newer
                rec["deleted" if base == "deleted" else "edited"] += done
                positions[key] = rd.position(end, complete=not (stats.unreadable or stats.damaged))
        return rec

    # ---- applying (each can only make FlickrSync upload less)

    def _apply_deleted(self, item: exchange.DeletedItem, app: str, now: int) -> bool:
        if self.catalog.tombstone(item.id, now, f"app:{app}", size=item.size, deleted_t=item.t):
            return True
        return self.catalog.tombstone_record(
            item.id, item.t, f"app:{app}", media=item.media, taken=item.taken, width=item.w, height=item.h,
            fmt=item.format, title=item.title, size=item.size, sha1=item.sha1)

    def _apply_edited(self, item: exchange.EditedItem, app: str, now: int) -> bool:
        if item.field == "taken":
            return self.catalog.add_alias(item.id, now, taken=item.old)  # type: ignore[arg-type]
        return self.catalog.add_alias(item.id, now, title=item.old)  # type: ignore[arg-type]


# --------------------------------------------------------------------------- apps on this computer

LOCAL_POLL_INTERVAL = 15 * 60  #: local exchange files are read at start-up and this often (as for the others)
LOCAL_POSITIONS_KEY = "localapps_positions"
LOCAL_INFO_KEY = "localapps_info"
ADDED_KEY = "moved_into_completed"
VolumeResolver = Callable[[str], Optional[volumes.VolumeInfo]]
Allowed = Callable[[str], bool]


class _Defer(Exception):
    """A line that has to wait: its drive may not be woken now."""


class _LazyPlaces:
    """The watched folders and their volumes, looked up the first time a line needs them (looking up a
    volume touches its drive, so a poll with nothing new must not do it)."""

    def __init__(self, load: Callable[[], list]):
        self._load = load
        self._value: Optional[list] = None

    @property
    def loaded(self) -> bool:
        return self._value is not None

    def __iter__(self) -> Iterator:
        if self._value is None:
            self._value = self._load()
        return iter(self._value)


@dataclass
class LocalReport:
    """What Settings -> *Your other photo apps* shows about an app on this computer."""

    name: str
    version: Optional[str] = None
    problem: Optional[str] = None
    moved: int = 0  #: file records carried to their new path
    removed: int = 0  #: files taken out of the queue because the app deleted them
    bad_lines: int = 0
    checked_t: Optional[int] = None


class LocalApps:
    """Reads ``CedarwoodApps-local/<app>/`` (spec section 11) and applies it to the file index.

    Like everything from other apps, it can only save work or skip uploads: a move carries a
    file's record to its new path (only if size and modified time still match exactly, so
    nothing is re-read or re-hashed), a local deletion takes a file out of the queue quietly,
    and ``fingerprints.db`` supplies a SHA-1 when size and modified time match exactly. It never
    uploads anything and never writes in another app's folder.

    ``allowed(folder path)`` says whether a folder's drive may be touched now (a removable drive that
    is asleep may not): a line that needs such a folder waits, and so do the lines after it in that file.
    """

    def __init__(self, database: Database, local_root: Path, resolver: VolumeResolver = volumes.volume_for_path,
                 allowed: Optional[Allowed] = None):
        self.db, self.root, self._resolve = database, Path(local_root), resolver
        self._allowed: Allowed = allowed or (lambda path: True)
        self.turns = apps.DriveTurns(self.root, OWN_APP)
        self._fp: Dict[str, apps.FingerprintLookup] = {}
        self._last_t: Optional[int] = None

    def _load(self, key: str) -> dict:
        return _load_json(self.db, key)

    def _save(self, key: str, obj: dict) -> None:
        self.db.set_state(key, _dump(obj))

    def due(self, now: int) -> bool:
        return self._last_t is None or now - self._last_t >= LOCAL_POLL_INTERVAL

    def reports(self) -> List[LocalReport]:
        out = []
        for name, rec in sorted(self._load(LOCAL_INFO_KEY).items()):
            if name.startswith("_") or not isinstance(rec, dict):
                continue
            out.append(LocalReport(name, rec.get("version"), rec.get("problem"), int(rec.get("moved", 0)),
                                   int(rec.get("removed", 0)), int(rec.get("bad", 0)),
                                   self._last_t if self._last_t is not None else rec.get("checked_t")))
        return out

    def added_since_completion(self) -> Dict[int, int]:
        """Upload-once folders that already completed and have since had files moved into them:
        ``folder ID -> how many`` (they show "files added since completion" until rescanned)."""
        return {int(k): int(v) for k, v in self._load(ADDED_KEY).items()}

    def clear_added(self, folder_id: int) -> None:
        added = self._load(ADDED_KEY)
        if added.pop(str(folder_id), None) is not None:
            self._save(ADDED_KEY, added)

    # ---- fingerprints

    def fingerprint(self, vol: str, path: str, size: int, mtime: int) -> Optional[bytes]:
        """A SHA-1 another app already worked out for this exact file (same size and modified time),
        or None, in which case the caller hashes it itself."""
        for lookup in self._fp.values():
            sha1 = lookup.lookup(vol, path, size, mtime)
            if sha1 is not None:
                return sha1
        return None

    def release(self) -> None:
        """Let go of the other apps' ``fingerprints.db`` files (on Windows an open file can't be
        deleted or replaced). Call when hashing pauses; the next lookup opens them again."""
        for lookup in self._fp.values():
            lookup.close()

    def close(self) -> None:
        self.release()
        self._fp = {}

    # ---- reading

    def poll(self, now: int, *, force: bool = False) -> List[LocalReport]:
        if not (force or self.due(now)):
            return self.reports()
        positions = _load_positions(self.db, LOCAL_POSITIONS_KEY)
        old_positions = {k: v.as_json() for k, v in positions.items()}
        old = self._load(LOCAL_INFO_KEY)
        info: Dict[str, object] = {}
        places = _LazyPlaces(self._places)
        found = apps.discover_apps(self.root, exclude=(OWN_APP,))
        for stale in set(self._fp) - {a.name for a in found}:
            self._fp.pop(stale).close()
        seen: Set[str] = set()
        listed: Set[str] = set()
        for app in found:
            info[app.name] = self._poll_app(app, positions, places, now, old.get(app.name) or {}, seen, listed)
        _prune(positions, seen, listed)
        self._last_t = now
        new_positions = {k: v.as_json() for k, v in positions.items()}
        if new_positions != old_positions or _info_without_times(info) != _info_without_times(old):
            for rec in info.values():
                rec["checked_t"] = now  # type: ignore[index]
            with self.db.transaction():
                self._save(LOCAL_POSITIONS_KEY, new_positions)
                self._save(LOCAL_INFO_KEY, info)
        return self.reports()

    def _poll_app(self, app: apps.AppInfo, positions: Dict[str, StreamPos], places: "_LazyPlaces", now: int,
                  before: dict, seen: Set[str], listed: Set[str]) -> dict:
        rec = {"moved": int(before.get("moved", 0)), "removed": int(before.get("removed", 0)),
               "bad": int(before.get("bad", 0)), "checked_t": before.get("checked_t", now)}
        obj = app.app_json
        if obj is None:
            rec["problem"] = {"mismatch": "app.json names a different app"}.get(app.status, "no usable app.json")
            return rec
        rec["version"] = obj.get("version") if isinstance(obj.get("version"), str) else None
        if app.name not in self._fp:
            self._fp[app.name] = apps.FingerprintLookup(app.folder / "fingerprints.db")
        listed.add(app.name)
        for base, parse, kind, count in (("moved", apps.parse_moved, "moved", "moved"),
                                         ("deleted-local", apps.parse_deleted_local, "deleted", "removed")):
            for path in apps.stream_files(app.folder, base):
                key = f"{app.name}/{files.logical_name(path.name)}"
                seen.add(key)
                rd = StreamRead(path, positions.get(key))
                if rd.unchanged:
                    continue
                stats = files.ReadStats()
                end, stopped = rd.offset, False
                chunk: List[Tuple[object, int]] = []
                for line, line_end in rd.lines(stats):
                    chunk.append((parse(line), line_end))
                    if len(chunk) >= CHUNK:
                        end, stopped = self._apply_chunk(kind, chunk, app.name, places, now, rec, count, end)
                        chunk = []
                        if stopped:
                            break
                if chunk and not stopped:
                    end, stopped = self._apply_chunk(kind, chunk, app.name, places, now, rec, count, end)
                rec["bad"] += stats.invalid + stats.newer
                positions[key] = rd.position(end, complete=not (stopped or stats.unreadable or stats.damaged))
        return rec

    def _apply_chunk(self, kind: str, chunk: List[Tuple[object, int]], app: str, places: "_LazyPlaces", now: int,
                     rec: dict, count: str, end: int) -> Tuple[int, bool]:
        """Apply up to :data:`CHUNK` parsed lines in one transaction. Returns ``(end of the last line handled,
        stopped)``; ``stopped`` means a line has to wait for its drive and the rest of the file with it."""
        listed = self._list_folders(chunk, places) if kind == "moved" else {}
        with self.db.transaction():
            for item, line_end in chunk:
                if item is None:
                    rec["bad"] += 1
                else:
                    try:
                        if kind == "moved":
                            applied = self._apply_moved(item, app, places, now, listed)  # type: ignore[arg-type]
                        else:
                            applied = self._apply_deleted(item, app, places, now)  # type: ignore[arg-type]
                    except _Defer:
                        return end, True
                    if applied:
                        rec[count] += 1
                end = line_end
        return end, False

    def _list_folders(self, chunk: List[Tuple[object, int]], places: "_LazyPlaces") -> Dict[str, Dict[str, tuple]]:
        """For folders that many moves in this chunk go into: one listing each (name -> size, modified time)
        instead of a ``stat`` per file. Listing a folder costs about the same as checking a few dozen files,
        so only busy folders are listed, and never one on a drive that may not be woken."""
        per_dir: Dict[str, int] = {}
        roots: Dict[str, str] = {}
        for item, _end in chunk:
            if item is None:
                continue
            dst = self._locate(places, item.to_vol, item.dst)  # type: ignore[attr-defined]
            if dst is None:
                continue
            _fid, dpath, dsub, _name, _mode, _completed = dst
            folder = scanner._abs(dpath, dsub) if dsub else dpath
            per_dir[folder] = per_dir.get(folder, 0) + 1
            roots[folder] = dpath
        out: Dict[str, Dict[str, tuple]] = {}
        for folder, n in per_dir.items():
            if n < DIR_LIST_MIN or not self._allowed(roots[folder]):
                continue
            try:
                with os.scandir(folder) as it:
                    out[folder] = {e.name: (st.st_size, int(st.st_mtime)) for e in it
                                   if e.is_file() for st in (e.stat(),)}
            except OSError:
                continue
        return out

    # ---- where a (volume, path) is in the file index

    def _places(self) -> List[Tuple[int, str, str, str, int, Optional[int]]]:
        """For each watched or upload-once folder on a reachable drive: ``(folder ID, folder path,
        volume ID, path of the folder from the volume root, mode, completed_t)``."""
        out = []
        for fid, path, mode, completed in self.db.con.execute(
                "SELECT id, path, mode, completed_t FROM folders WHERE mode != ?", (MODE.REQUESTED,)):
            info = self._resolve(path)
            if info is None or not info.id:
                continue
            try:
                prefix = volumes.path_on_volume(path, info.mount)
            except ValueError:
                prefix = ""  # the folder is the volume's root
            out.append((fid, path, info.id, prefix, mode, completed))
        return out

    @staticmethod
    def _locate(places: Iterable, vol: str, rel: str):
        """``(folder ID, folder path, subfolder inside it, file name, mode, completed_t)`` for a file
        given as volume + path from the volume root, or None if no folder of ours holds it."""
        for fid, path, v, prefix, mode, completed in places:
            if v != vol:
                continue
            if prefix and not rel.startswith(prefix + "/"):
                continue
            inner = rel[len(prefix) + 1:] if prefix else rel
            sub, _, name = inner.rpartition("/")
            return fid, path, sub, name, mode, completed
        return None

    @staticmethod
    def _row(con, folder_id: int, sub: str, name: str):
        return con.execute("SELECT f.id, f.size, f.mtime FROM files f JOIN dirs d ON d.id = f.dir_id "
                           "WHERE d.folder_id = ? AND d.path = ? AND f.name = ?", (folder_id, sub, name)).fetchone()

    # ---- applying

    def _apply_moved(self, m: apps.Moved, app: str, places: Iterable, now: int,
                     listed: Optional[Dict[str, Dict[str, tuple]]] = None) -> bool:
        src = self._locate(places, m.vol, m.src)
        dst = self._locate(places, m.to_vol, m.dst)
        if src is None or dst is None:
            return False  # not ours; or it left our folders (the scanner retires it)
        sfid, _sp, ssub, sname, _m, _c = src
        dfid, dpath, dsub, dname, dmode, dcompleted = dst
        folder = scanner._abs(dpath, dsub) if dsub else dpath
        if listed is not None and folder in listed:
            found = listed[folder].get(dname)
            if found is None:
                return False
            size, mtime = found
        else:
            if not self._allowed(dpath):
                raise _Defer()
            try:
                st = os.stat(scanner._abs(dpath, f"{dsub}/{dname}" if dsub else dname))
            except OSError:
                return False
            size, mtime = st.st_size, int(st.st_mtime)
        if size != m.size or mtime != m.mtime:
            return False  # not the file the app moved any more: treat the new path normally
        with self.db.transaction() as con:
            row = self._row(con, sfid, ssub, sname)
            if row is None or row[1] != m.size or row[2] != m.mtime:
                return False  # we hadn't recorded that file as it is now
            moved_id = row[0]
            dir_row = con.execute("SELECT id FROM dirs WHERE folder_id = ? AND path = ?", (dfid, dsub)).fetchone()
            dir_id = dir_row[0] if dir_row else con.execute(
                "INSERT INTO dirs (folder_id, path, mtime) VALUES (?, ?, NULL)", (dfid, dsub)).lastrowid
            there = con.execute("SELECT id FROM files WHERE dir_id = ? AND name = ?", (dir_id, dname)).fetchone()
            if there is not None and there[0] == moved_id:
                return False
            if there is not None:  # the scanner already saw the new path: the moved record replaces it
                con.execute("DELETE FROM review WHERE file_id = ?", (there[0],))
                con.execute("DELETE FROM files WHERE id = ?", (there[0],))
            con.execute("UPDATE files SET dir_id = ?, name = ? WHERE id = ?", (dir_id, dname, moved_id))
            if dfid != sfid and dmode == MODE.ONCE and dcompleted:
                added = self._load(ADDED_KEY)
                added[str(dfid)] = int(added.get(str(dfid), 0)) + 1
                self._save(ADDED_KEY, added)
        return True

    def _apply_deleted(self, d: apps.DeletedLocal, app: str, places: Iterable, now: int) -> bool:
        place = self._locate(places, d.vol, d.path)
        if place is None:
            return False
        fid, fpath, sub, name, _m, _c = place
        if not self._allowed(fpath):
            raise _Defer()
        if os.path.exists(scanner._abs(fpath, f"{sub}/{name}" if sub else name)):
            return False  # it's still there: nothing to take out of the queue
        with self.db.transaction() as con:
            row = self._row(con, fid, sub, name)
            if row is None:
                return False
            scanner.retire(con, "f.id = ?", (row[0],), now)
            con.execute("INSERT INTO events (t, level, code, file_id, detail) VALUES (?,?,?,NULL,?)",
                        (now, LEVEL.INFO, EVENT.REMOVED_BY_APP, f"{app}: {d.path}"[:200]))
        return True


# --------------------------------------------------------------------------- what FlickrSync publishes


def spec_text(spec_source: Path) -> bytes:
    """The whole spec: the repository keeps sections 11 to 13 in a second file, other apps get one document."""
    main = Path(spec_source)
    local = main.with_name(SPEC_LOCAL).read_bytes()
    return re.sub(rb"(?m)^\*\*Sections 11 to 13\*\*[^\r\n]*\r?\n", lambda _m: local, main.read_bytes(), count=1)


def spec_version(data: bytes) -> Optional[Tuple[int, ...]]:
    """``(1, 10)`` for a spec whose first line says ``specification v1.10``, or ``None``."""
    got = re.search(rb"specification v(\d+)\.(\d+)", data[:300])
    return (int(got.group(1)), int(got.group(2))) if got else None


def publish_spec(shared: Path, spec_source: Path) -> bool:
    """Copy the exchange spec to ``shared/FOR-OTHER-APPS.md`` for other apps to read. True if it wrote.

    Every computer shares this one file, so it is written only when this copy of the spec is **newer** than the one
    there (decision #184): the newest version wins, an older computer leaves it alone, and two computers on the same
    version never write it again. A file that has no version is replaced."""
    data = spec_text(spec_source)
    dest = Path(shared) / SPEC_NAME
    try:
        there = dest.read_bytes()
    except FileNotFoundError:
        there = None
    if there == data:
        return False
    if there is not None:
        mine, theirs = spec_version(data), spec_version(there)
        if theirs is not None and (mine is None or mine <= theirs):
            return False
    files.atomic_write_bytes(dest, data)
    return True


class LocalPresence:
    """FlickrSync's own folder in ``CedarwoodApps-local/``: ``app.json`` and ``status.json``.
    This is the only place FlickrSync writes in the local exchange."""

    def __init__(self, local_root: Path, version: str, api_port: Optional[int] = None):
        self.folder = Path(local_root) / OWN_APP
        self.version = version
        self.status = apps.StatusPublisher(self.folder, OWN_APP, api_port)

    def announce(self, now: int) -> None:
        """Write ``app.json`` (at start-up and when the version changes)."""
        apps.write_app_json(self.folder, OWN_APP, self.version, now, writes=[], local=True)

    def publish_status(self, now: int, busy_vols=(), heavy: bool = False, on_battery_pause: Optional[bool] = None) -> bool:
        return self.status.publish(now, busy_vols, heavy, on_battery_pause)
