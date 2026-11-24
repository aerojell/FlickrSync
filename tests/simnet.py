"""Simulated computers sharing one Google Drive folder, with sync delays.

Every computer has its **own copy** of the ``FlickrSync`` folder (as Google Drive for desktop
would give it). A computer writes only files it owns; ``sync`` moves changes between the copies
through a "cloud": a computer's own changes go up, and each other file is brought down only
sometimes (random delay), and sometimes only part of a ``.jsonl`` file arrives (a sync caught
half-way). ``sync_all`` is "everything has arrived".
"""
import os
import random
import re
import shutil
from pathlib import Path
from typing import Dict, List, Optional

from flickrcommon import exchange
from flickrsync import budget, catalog as K, db as D, shared as SH, snapshots as SN, transfer as TR
from flickrsync.config import Settings

NSID = "12345678@N00"
NOW = 1_800_000_000
ID = r"[0-9a-f]{6}"
#: Which computer owns a file: the ID in its path.
_OWNER = [re.compile(p) for p in (
    rf"^shared/computers/({ID})\.json$", rf"^shared/ledger/({ID})/", rf"^shared/decisions/({ID})\.jsonl$",
    rf"^shared/settings/({ID})\.json$", rf"^shared/drives/({ID})\.jsonl$", rf"^shared/snapshots/({ID})-latest",
    rf"^shared/claims/({ID})/", rf"^export/({ID})\.fsdb\.gz$", rf"^drive-index/[^/]+/({ID})\.fsdb\.gz$")]


def owner_of(rel: str) -> Optional[str]:
    for r in _OWNER:
        m = r.match(rel)
        if m:
            return m.group(1)
    return None


def _files(root: Path) -> Dict[str, Path]:
    """Every file under ``root``: path relative to it (with ``/``) -> the file. (Plain string work: this runs
    thousands of times in a simulation and ``pathlib`` made it the slowest part.)"""
    out = {}
    base = str(root)
    cut = len(base) + 1
    for dirpath, _dirs, names in os.walk(base):
        rel_dir = dirpath[cut:].replace("\\", "/")
        for n in names:
            out[f"{rel_dir}/{n}" if rel_dir else n] = Path(dirpath, n)
    return out


def _same(a: Path, b: Path) -> bool:
    """Same content. A copy made here keeps the source's modified time, so equal size and time is enough;
    anything else is compared byte by byte."""
    sa, sb = a.stat(), b.stat()
    if sa.st_size != sb.st_size:
        return False
    return sa.st_mtime_ns == sb.st_mtime_ns or a.read_bytes() == b.read_bytes()


def _copy(src: Path, dest: Path) -> None:
    dest.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(src, dest)


class Cloud:
    def __init__(self, root: Path):
        self.root = Path(root)
        self.root.mkdir(parents=True, exist_ok=True)


class Computer:
    """One simulated computer: its copy of the Drive folder, its databases, and the app pieces on top."""

    def __init__(self, base: Path, cloud: Cloud, cid: str, name: Optional[str] = None):
        self.cid, self.cloud = cid, cloud
        self.dir = Path(base) / cid
        self.drive = self.dir / "FlickrSync"
        self.shared = self.drive / "shared"
        self.data = self.dir / "data"
        self.work = self.dir / "work"
        self.db = D.Database(self.data)
        self.cat = K.Catalog(self.db)
        self.settings = Settings(self.data, cid)
        self.name = name or f"PC-{cid}"
        self.ledger = exchange.LedgerWriter(self.shared, cid)
        self.peers = SH.PeerLedger(self.db, self.shared, cid)
        self.decisions = SH.Decisions(self.db, self.shared, cid)
        self.settings_sync = SH.SettingsSync(self.shared, cid)
        self.claims = SH.Claims(self.shared, cid, self.db)
        self.beats = SH.Heartbeats(self.shared, cid, f"machine-{cid}", "1.0")
        self.snaps = SN.SharedSnapshots(self.shared, cid, self.work, self.cat)
        self.packages = TR.Packages(self.drive, self.shared, cid, self.work)
        self.importer = TR.Importer(self.db, self.cat, cid, self.work)
        self.known: set = set()  # other computers' files that have reached this copy
        self.pushed: set = set()  # our own files that have reached the cloud

    def close(self) -> None:
        self.db.close()

    # ---- the cloud

    def push(self) -> None:
        """Our own files go up to the cloud; our deletions of them (and a package another computer deleted
        after importing it) are carried over, both ways."""
        mine = _files(self.drive)
        cloud = _files(self.cloud.root)
        for rel, p in mine.items():
            if owner_of(rel) != self.cid:
                continue
            dest = self.cloud.root / rel
            if rel not in cloud and rel in self.pushed:
                os.unlink(p)  # another computer deleted it (a package, after a verified import)
                self.pushed.discard(rel)
            elif rel not in cloud or not _same(p, dest):
                _copy(p, dest)
                self.pushed.add(rel)
        for rel in cloud:
            if rel not in mine and rel in self.pushed and owner_of(rel) == self.cid:
                os.unlink(self.cloud.root / rel)  # we deleted our own file
                self.pushed.discard(rel)
            elif rel not in mine and rel in self.known and rel.startswith("export/") and owner_of(rel) != self.cid:
                os.unlink(self.cloud.root / rel)  # a package deleted after a verified import
                self.known.discard(rel)

    def pull(self, rng: random.Random, p: float = 1.0, partial: float = 0.0) -> None:
        """Bring down the other computers' files: each one arrives with probability ``p``, and a
        ``.jsonl`` that arrives may be cut short with probability ``partial``."""
        cloud = _files(self.cloud.root)
        mine = _files(self.drive)
        for rel, src in cloud.items():
            if owner_of(rel) == self.cid or rng.random() >= p:
                continue
            dest = self.drive / rel
            if rel not in mine or not _same(src, dest):
                size = src.stat().st_size
                if rel.endswith(".jsonl") and rng.random() < partial:
                    size = rng.randint(0, size)  # a sync caught half-way
                if rel in mine and rel.endswith(".jsonl") and size < dest.stat().st_size:
                    continue  # a sync never takes a file back to an older version
                if size == src.stat().st_size:
                    _copy(src, dest)
                else:
                    dest.parent.mkdir(parents=True, exist_ok=True)
                    dest.write_bytes(src.read_bytes()[:size])
            self.known.add(rel)
        for rel, local in mine.items():
            if rel not in cloud and owner_of(rel) != self.cid and rng.random() < p:
                os.unlink(local)  # another computer's file was deleted
                self.known.discard(rel)

    # ---- what a computer does

    def put_photo(self, fid: int, now: int = NOW, **kw) -> None:
        d = {"id": fid, "uploaded": 1000 + fid, "taken": "2020-01-01 10:00:00", "title": f"IMG_{fid}", "server": "s",
             "osecret": "o", "format": "jpg", "width": 4000, "height": 3000}
        d.update(kw)
        self.cat.upsert(d, now)

    def ids(self, table: str = "photos") -> List[int]:
        return [r[0] for r in self.db.con.execute(f"SELECT id FROM cat.{table} ORDER BY id")]

    def table(self, name: str) -> list:
        return [tuple(r) for r in self.db.con.execute(f"SELECT * FROM {name} ORDER BY 1")]

    def ledger_line(self, e: str, sha1: bytes, t: int, flickr_id: Optional[int] = None) -> None:
        self.ledger.append([exchange.LedgerLine(t, e, sha1, self.cid, "photo", 1000, "Pictures", "9C2E-11F0",
                                                f"a/{sha1.hex()[:6]}.jpg", flickr_id if e == "done" else None)])


def sync_all(computers: List[Computer], rng: Optional[random.Random] = None) -> None:
    """Everything has arrived everywhere."""
    rng = rng or random.Random(0)
    for _ in range(2):
        for c in computers:
            c.push()
        for c in computers:
            c.pull(rng, 1.0, 0.0)
        for c in computers:
            c.push()


def sync_some(computers: List[Computer], rng: random.Random, p: float = 0.4, partial: float = 0.3) -> None:
    for c in computers:
        c.push()
    for c in computers:
        c.pull(rng, p, partial)
    for c in computers:
        c.push()
