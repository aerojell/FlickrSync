"""The one-time new-computer package, and the one importer behind it
(PLAN.md -> *New-computer package (one-time)*).

A package is a compressed bundle of **exactly what a new computer would otherwise read from
the shared folder**, frozen at one moment: a fresh library snapshot, every computer's upload
history (ledger), Review decisions and shared settings, laid out like ``shared/``. So **one
importer** (:class:`Importer`) serves both sources: it reads a folder shaped like ``shared/``,
which is either the real shared folder ("build it from the shared folder instead") or a package
unpacked into the local work folder. Even the read positions it keeps stay valid for the real
files, so the normal polling later carries on where the import stopped.

Never in a package: the Flickr login token, the API key or secret, anything about the computer's
own internal disks, the activity log, skip log or statistics. Only the members listed above are
ever written (and only they are accepted on import).

* A package is **one per computer**, written to ``export/<computer-id>.fsdb.gz`` (online-only).
* It's **deleted** once an import has finished and been verified (the one place a computer removes
  another computer's file), or after 7 days by the computer that made it.
* Importing **merges** and never replaces local data, and refuses another Flickr account.
"""
import contextlib
import copy
import gzip
import json
import os
import re
import secrets
import shutil
import tarfile
import zlib
from dataclasses import dataclass, field
from pathlib import Path
from typing import Dict, Iterable, Iterator, List, Optional, Sequence, Tuple

from cedarwoodcommon import files
from flickrcommon import exchange
from flickrcommon.exchange import valid_computer_id
from flickrsync import snapshots as snapshots_mod
from flickrsync.catalog import Catalog, ImportResult
from flickrsync.config import Settings
from flickrsync.db import Database
from flickrsync.shared import Decisions, PeerLedger, SettingsSync

EXPORT_DIR = "export"
PACKAGE_SUFFIX = ".fsdb.gz"
PACKAGE_VERSION = 1
EXPIRY_S = 7 * 86400
MANIFEST = "manifest.json"
MAX_MEMBER = 4 << 30  #: a package member bigger than this is refused
MAX_MEMBERS = 5000  #: ... and so is a package with more members than this
MAX_TOTAL = 16 << 30
_CHUNK = 1 << 16
_POLL = 20_000

#: Bring-over parts. The library and the upload history (with its fingerprints) are always included.
LIBRARY, HISTORY, DECISIONS, SETTINGS = "library", "history", "decisions", "settings"
ALWAYS = (LIBRARY, HISTORY)
OPTIONAL = (DECISIONS, SETTINGS)
ALL_PARTS = ALWAYS + OPTIONAL

_MEMBER_RES = (
    re.compile(r"^snapshots/[0-9a-f]{6}-latest\.fsdb\.gz$"),
    re.compile(r"^ledger/[0-9a-f]{6}/\d{4}-\d{2}\.jsonl(\.gz)?$"),
    re.compile(r"^decisions/[0-9a-f]{6}\.jsonl$"),
    re.compile(r"^settings/[0-9a-f]{6}\.json$"),
)


class PackageError(Exception):
    """A package that can't be used. ``newer`` means it is from a newer FlickrSync."""

    def __init__(self, message: str, newer: bool = False):
        super().__init__(message)
        self.newer = newer


def _valid_member(name: str) -> bool:
    return any(r.match(name) for r in _MEMBER_RES)


@dataclass
class Manifest:
    creator: str
    created_t: int
    account_nsid: str
    watermark_t: int
    full_read_t: int
    snapshot: Dict[str, int]  #: row counts of the snapshot inside: photos, tombstones, aliases
    members: Dict[str, int]  #: member name -> size in bytes (all but the manifest)
    v: int = PACKAGE_VERSION

    def to_json(self) -> dict:
        return {"v": self.v, "kind": "new-computer-package", "creator": self.creator, "created_t": self.created_t,
                "account_nsid": self.account_nsid, "watermark_t": self.watermark_t, "full_read_t": self.full_read_t,
                "snapshot": self.snapshot, "members": self.members}

    @staticmethod
    def parse(raw: bytes) -> "Manifest":
        try:
            obj = json.loads(raw.decode("utf-8"))
        except (ValueError, UnicodeDecodeError) as exc:
            raise PackageError("the package's manifest is damaged") from exc
        if not isinstance(obj, dict) or obj.get("kind") != "new-computer-package" or not isinstance(obj.get("v"), int):
            raise PackageError("this isn't a FlickrSync new-computer package")
        if obj["v"] > PACKAGE_VERSION:
            raise PackageError("this package is from a newer FlickrSync; update this copy first", newer=True)
        try:
            members = obj["members"]
            snap = obj["snapshot"]
            if not isinstance(members, dict) or not isinstance(snap, dict):
                raise TypeError
            m = Manifest(obj["creator"], int(obj["created_t"]), obj["account_nsid"], int(obj["watermark_t"]),
                         int(obj["full_read_t"]), {k: int(snap[k]) for k in ("photos", "tombstones", "aliases")},
                         {str(k): int(v) for k, v in members.items()}, obj["v"])
        except (KeyError, TypeError, ValueError) as exc:
            raise PackageError("the package's manifest is damaged") from exc
        if not valid_computer_id(m.creator) or not isinstance(m.account_nsid, str) or not m.account_nsid:
            raise PackageError("the package's manifest is damaged")
        if any(not _valid_member(k) or v < 0 for k, v in m.members.items()):
            raise PackageError("the package lists files it should not contain")
        return m


@dataclass
class ImportReport:
    snapshot: Optional[ImportResult] = None  #: None if the source has no usable snapshot
    ledger_lines: int = 0
    decision_lines: int = 0
    settings_adopted: List[Tuple[str, str]] = field(default_factory=list)  #: (setting, computer that changed it)
    verified: bool = True
    problems: List[str] = field(default_factory=list)


@dataclass
class PackageStatus:
    state: str  #: "none", "ready", "expired" (will be deleted), or "imported" (last one was imported, then deleted)
    created_t: Optional[int] = None
    expires_t: Optional[int] = None
    size: int = 0
    imported_by: Optional[str] = None
    imported_t: Optional[int] = None


# --------------------------------------------------------------------------- one importer


class Importer:
    """Reads a folder shaped like ``shared/`` into this computer's databases and settings."""

    def __init__(self, database: Database, catalog: Catalog, me: str, workdir: Path):
        if not valid_computer_id(me):
            raise ValueError("bad computer ID")
        self.db, self.catalog, self.me, self.workdir = database, catalog, me, Path(workdir)

    def settings_preview(self, source: Path, settings: Settings) -> List[Tuple[str, object, str]]:
        """What adopting the shared settings in ``source`` would change: ``(key, new value, computer)``.
        Nothing is changed (it works on a copy)."""
        trial = copy.deepcopy(settings)
        adopted = SettingsSync(source, self.me).adopt(trial)
        return [(key, trial.get(key), by) for key, by in adopted]

    def run(self, source: Path, account_nsid: str, now: int, parts: Sequence[str] = ALL_PARTS,
            settings: Optional[Settings] = None, expect: Optional[Manifest] = None) -> ImportReport:
        """Merge ``source`` into this computer. The library and history are always read; decisions and
        settings only if listed in ``parts`` (settings also need ``settings``, which the caller saves
        afterwards). With ``expect`` (a package's manifest) the result is checked against it."""
        source = Path(source)
        report = ImportReport()
        # 1. the library
        snaps = snapshots_mod.SharedSnapshots(source, self.me, self.workdir / "import", self.catalog)
        before = self._counts()
        marker_key = snapshots_mod.IMPORTED_KEY
        report.snapshot, marker = snaps.import_newest(account_nsid, now, self.db.get_state(marker_key))
        if marker is not None:
            self.db.set_state(marker_key, marker)
        # 2. upload history and fingerprints
        ledger = PeerLedger(self.db, source, self.me)
        report.ledger_lines = self._drain(ledger.poll, now)
        # 3. Review decisions
        if DECISIONS in parts:
            report.decision_lines = self._drain(Decisions(self.db, source, self.me).poll, now)
        # 4. shared settings (the caller has shown them and saves the result)
        if SETTINGS in parts and settings is not None:
            report.settings_adopted = SettingsSync(source, self.me).adopt(settings)
        if expect is not None:
            self._verify(report, expect, before)
        return report

    @staticmethod
    def _drain(poll, now: int) -> int:
        total = 0
        while True:
            n = poll(now, _POLL)
            total += n
            if n < _POLL:
                return total

    def _counts(self) -> Tuple[int, int]:
        con = self.db.con
        return (con.execute("SELECT count(*) FROM cat.photos").fetchone()[0],
                con.execute("SELECT count(*) FROM cat.tombstones").fetchone()[0])

    def _verify(self, report: ImportReport, expect: Manifest, before: Tuple[int, int]) -> None:
        """Row counts: every item the package lists is now either in the library or a tombstone."""
        # (judged by the library itself, not by this run's counts, so a retry after an interrupted
        # import, which skips the library it already merged, verifies too)
        photos, tombstones = self._counts()
        need = expect.snapshot["photos"] + expect.snapshot["tombstones"]
        if photos + tombstones < need:
            report.verified = False
            report.problems.append(f"the library has {photos + tombstones} items but the package listed {need}")


# --------------------------------------------------------------------------- creating, finding and deleting packages


class Packages:
    def __init__(self, drive_folder: Path, shared: Path, me: str, workdir: Path):
        """``drive_folder`` is the ``FlickrSync`` folder in Google Drive; ``shared`` its ``shared`` folder."""
        if not valid_computer_id(me):
            raise ValueError("bad computer ID")
        self.dir, self.shared, self.me, self.workdir = Path(drive_folder) / EXPORT_DIR, Path(shared), me, Path(workdir)

    def path(self, computer: Optional[str] = None) -> Path:
        return self.dir / f"{computer or self.me}{PACKAGE_SUFFIX}"

    # ---- creating

    def _sources(self) -> List[Tuple[str, Path]]:
        """``(member name, file)`` for everything a package carries from the shared folder."""
        out: List[Tuple[str, Path]] = []
        for p in exchange.ledger_paths(self.shared):
            out.append((f"ledger/{p.parent.name}/{p.name}", p))
        for p in exchange.decision_paths(self.shared):
            out.append((f"decisions/{p.name}", p))
        for p in files.list_files(self.shared / "settings", (".json",)):
            if p.name.endswith(".json") and valid_computer_id(p.stem):
                out.append((f"settings/{p.name}", p))
        return [(n, p) for n, p in out if _valid_member(n)]

    def create(self, catalog: Catalog, account_nsid: str, now: int) -> Manifest:
        """Write our package (replacing an earlier one). The library is written fresh from our catalog, so
        the package is as new as this moment; uploading can carry on meanwhile."""
        if not catalog.ready:
            raise PackageError("the Flickr library hasn't been read yet, so there is nothing to hand over")
        tmpdir = self.workdir / "package-write"
        shutil.rmtree(tmpdir, ignore_errors=True)
        tmpdir.mkdir(parents=True, exist_ok=True)
        try:
            snap_name = f"snapshots/{self.me}-latest.fsdb.gz"
            snap_file = tmpdir / "snapshot.fsdb.gz"
            photos, tombstones, aliases = catalog.snapshot_rows()
            counts = exchange.write_snapshot(snap_file, catalog.snapshot_meta(self.me, account_nsid, now),
                                             photos, tombstones, aliases, workdir=tmpdir / "work")
            sources = [(snap_name, snap_file)] + self._sources()
            sizes: Dict[str, int] = {}
            for name, p in sources:
                try:
                    sizes[name] = p.stat().st_size
                except OSError:
                    continue
            sources = [(n, p) for n, p in sources if n in sizes]
            manifest = Manifest(self.me, now, account_nsid, catalog.watermark, catalog.full_read_t,
                                {k: int(counts[k]) for k in ("photos", "tombstones", "aliases")}, sizes)
            raw = files.dumps_json(manifest.to_json()) + b"\n"
            with files.atomic_writer(self.path()) as out:
                # gzip it here: tarfile's own "w|gz" only takes compresslevel from Python 3.12, and 3.10 is supported
                with gzip.GzipFile(fileobj=out, mode="wb", compresslevel=6, mtime=now) as gz,                         tarfile.open(fileobj=gz, mode="w|", format=tarfile.PAX_FORMAT) as tf:
                    self._add(tf, MANIFEST, now, len(raw), _BytesReader(raw))
                    for name, p in sources:
                        with open(p, "rb") as f:
                            self._add(tf, name, now, sizes[name], f)
            # The file's modified time is the package's age (known without downloading an online-only file).
            with contextlib.suppress(OSError):
                os.utime(self.path(), (now, now))
            return manifest
        except (OSError, tarfile.TarError) as exc:
            raise PackageError(f"the package couldn't be written: {exc}") from exc
        finally:
            shutil.rmtree(tmpdir, ignore_errors=True)

    @staticmethod
    def _add(tf: tarfile.TarFile, name: str, now: int, size: int, fileobj) -> None:
        info = tarfile.TarInfo(name)
        info.size, info.mtime, info.mode = size, now, 0o600
        tf.addfile(info, fileobj)

    # ---- looking at the packages in the folder

    def found(self) -> List[Tuple[str, Path, int]]:
        """``(creator, file, last modified)`` of every package in the folder, newest first. Reads only
        names and dates, so nothing online-only is downloaded."""
        out = []
        for p in files.list_files(self.dir, (PACKAGE_SUFFIX,)):
            creator = p.name[: -len(PACKAGE_SUFFIX)]
            if p.name.endswith(PACKAGE_SUFFIX) and valid_computer_id(creator):
                with contextlib.suppress(OSError):
                    out.append((creator, p, int(p.stat().st_mtime)))
        return sorted(out, key=lambda r: -r[2])

    def status(self, now: int) -> PackageStatus:
        """Our own package: ready (with its expiry), or when it was last imported and deleted."""
        mine = self.path()
        if mine.exists():
            st = mine.stat()
            created = int(st.st_mtime)
            state = "expired" if now - created >= EXPIRY_S else "ready"
            return PackageStatus(state, created, created + EXPIRY_S, st.st_size)
        by, t = None, None
        for p in exchange.decision_paths(self.shared):
            for rec in files.JsonlCursor().read_all(p):
                if rec.get("e") == "package_imported" and rec.get("from") == self.me and isinstance(rec.get("t"), int):
                    if t is None or rec["t"] > t:
                        by, t = rec.get("computer"), rec["t"]
        return PackageStatus("imported", imported_by=by, imported_t=t) if t is not None else PackageStatus("none")

    def expire(self, now: int) -> bool:
        """Delete our own package once it is 7 days old. True if deleted."""
        mine = self.path()
        try:
            old = now - int(mine.stat().st_mtime) >= EXPIRY_S
        except OSError:
            return False
        return old and self.delete()

    def delete(self) -> bool:
        """Delete our own package (**Delete package**). True if there was one."""
        try:
            os.unlink(self.path())
            return True
        except OSError:
            return False

    # ---- opening

    @contextlib.contextmanager
    def open(self, path: Path) -> Iterator[Tuple[Manifest, Path]]:
        """Unpack a package into the local work folder as a ``shared/``-shaped tree and give
        ``(manifest, that folder)``; the folder is deleted afterwards. Only the known members are
        accepted, each only once and under a size limit, and nothing is ever written outside the folder."""
        root = self.workdir / f"package-read-{secrets.token_hex(4)}"
        try:
            manifest = self._unpack(Path(path), root)
            yield manifest, root
        finally:
            shutil.rmtree(root, ignore_errors=True)

    def _unpack(self, path: Path, root: Path) -> Manifest:
        root.mkdir(parents=True, exist_ok=True)
        manifest: Optional[Manifest] = None
        seen: Dict[str, int] = {}
        total = 0
        try:
            with tarfile.open(path, mode="r|gz") as tf:
                for info in tf:
                    if len(seen) > MAX_MEMBERS:
                        raise PackageError("the package has too many files")
                    if not info.isreg() or info.size < 0 or info.size > MAX_MEMBER:
                        raise PackageError("the package contains something it should not")
                    src = tf.extractfile(info)
                    if src is None:
                        raise PackageError("the package contains something it should not")
                    if manifest is None:
                        if info.name != MANIFEST or info.size > 1 << 20:
                            raise PackageError("this isn't a FlickrSync new-computer package")
                        manifest = Manifest.parse(src.read())
                        continue
                    name = info.name
                    if name in seen or not _valid_member(name) or name not in manifest.members:
                        raise PackageError("the package contains something it should not")
                    total += info.size
                    if total > MAX_TOTAL:
                        raise PackageError("the package is too big")
                    dest = root.joinpath(*name.split("/"))
                    dest.parent.mkdir(parents=True, exist_ok=True)
                    with open(dest, "xb") as out:
                        shutil.copyfileobj(src, out, _CHUNK)
                    seen[name] = info.size
        except (tarfile.TarError, EOFError, zlib.error, OSError) as exc:
            if isinstance(exc, PackageError):
                raise
            raise PackageError(f"the package is damaged: {exc}") from exc
        if manifest is None:
            raise PackageError("this isn't a FlickrSync new-computer package")
        if seen != manifest.members:
            raise PackageError("the package is incomplete")
        if f"snapshots/{manifest.creator}-latest.fsdb.gz" not in seen:
            raise PackageError("the package has no library list")
        return manifest

    # ---- importing

    def preview_settings(self, path: Path, importer: Importer, settings: Settings) -> List[Tuple[str, object, str]]:
        """The "Use these settings?" summary for a package."""
        with self.open(path) as (_manifest, root):
            return importer.settings_preview(root, settings)

    def import_package(self, importer: Importer, path: Path, account_nsid: str, now: int,
                       parts: Sequence[str] = ALL_PARTS, settings: Optional[Settings] = None) -> ImportReport:
        """Import a package and, once the result is verified, delete it from Google Drive.

        Refuses a package from another Flickr account, or our own. If anything fails or doesn't
        verify the package is kept so the import can be retried (importing merges, so a retry is safe).
        """
        parts = tuple(dict.fromkeys(tuple(ALWAYS) + tuple(p for p in parts if p in OPTIONAL)))
        with self.open(path) as (manifest, root):
            if manifest.account_nsid != account_nsid:
                raise PackageError("this package belongs to a different Flickr account")
            if manifest.creator == self.me:
                raise PackageError("this package was made by this computer")
            report = importer.run(root, account_nsid, now, parts, settings, expect=manifest)
        if not report.verified:
            raise PackageError("the import couldn't be verified, so the package was kept: " + "; ".join(report.problems))
        # Verified: remember it in our own decisions file, then delete the package (the one file of
        # another computer that a computer ever removes: complete, and nobody writes to it again).
        files.append_jsonl(exchange.decisions_file(self.shared, self.me),
                           {"v": 1, "computer": self.me, "t": now, "e": "package_imported", "from": manifest.creator})
        with contextlib.suppress(OSError):
            os.unlink(path)
        return report


class _BytesReader:
    """A minimal file object for ``tarfile.addfile`` (``read(n)`` only)."""

    def __init__(self, data: bytes):
        self._data, self._pos = data, 0

    def read(self, n: int = -1) -> bytes:
        end = len(self._data) if n is None or n < 0 else self._pos + n
        chunk = self._data[self._pos:end]
        self._pos += len(chunk)
        return chunk
