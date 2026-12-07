"""The one shared library snapshot (PLAN.md -> *One shared snapshot*, spec 4.4).

Only one fresh snapshot is needed for all computers. A computer writes
``snapshots/<its-id>-latest.fsdb.gz`` only if **no snapshot is newer than a week and its
own library list has changed since the newest one**; a quiet library causes no rewrite. Every
computer imports the newest snapshot whoever wrote it (a weekly full re-read made by one
computer then reaches the others without any API calls), and deletes its own once another
computer's is newer.

Snapshots are built and opened only in a local work folder, never inside Google Drive.
"""
import contextlib
import os
from pathlib import Path
from typing import Optional, Tuple

from flickrcommon import exchange
from flickrcommon.exchange import SnapshotError
from flickrsync.catalog import Catalog, ImportResult

MIN_AGE_S = 7 * 24 * 3600  #: no new snapshot while one is younger than this (weekly: decision #77)
IMPORTED_KEY = "snapshot_imported"  #: state: "<written_t>:<computer>" of the last snapshot imported


class SharedSnapshots:
    def __init__(self, shared: Path, me: str, workdir: Path, catalog: Catalog):
        if not exchange.valid_computer_id(me):
            raise ValueError("bad computer ID")
        self.shared, self.me, self.workdir, self.catalog = Path(shared), me, Path(workdir), catalog

    def newest(self, account_nsid: str) -> Tuple[Optional[Path], dict]:
        """The newest usable snapshot for this account (``(None, {})`` if there is none). Raises
        :class:`SnapshotError` with ``newer=True`` if one is from a newer major format: the
        app must then tell the user to update."""
        return exchange.newest_snapshot(exchange.snapshot_paths(self.shared), self.workdir / "read", account_nsid)

    # ---- writing

    def write_due(self, account_nsid: str, now: int) -> bool:
        """No snapshot in the folder is under a week old, and our library changed since the newest."""
        if not self.catalog.ready:
            return False
        path, meta = self.newest(account_nsid)
        if path is None:
            return True
        written = int(meta.get("written_t", 0))
        return now - written >= MIN_AGE_S and self.catalog.changed_t > written

    def write(self, account_nsid: str, now: int) -> Optional[dict]:
        """Write our snapshot if :meth:`write_due`. Returns the row counts, or None if it wasn't due."""
        if not self.write_due(account_nsid, now):
            return None
        photos, tombstones, aliases = self.catalog.snapshot_rows()
        return exchange.write_snapshot(
            exchange.snapshot_file(self.shared, self.me), self.catalog.snapshot_meta(self.me, account_nsid, now),
            photos, tombstones, aliases, workdir=self.workdir / "write")

    def drop_superseded(self, account_nsid: str) -> bool:
        """Delete our own snapshot once another computer's is newer. True if deleted."""
        mine = exchange.snapshot_file(self.shared, self.me)
        if not mine.exists():
            return False
        newest, meta = self.newest(account_nsid)
        if newest is None or newest == mine:
            return False
        with contextlib.suppress(OSError):
            os.unlink(mine)
            return True
        return False

    # ---- reading

    def import_newest(self, account_nsid: str, now: int, imported: Optional[str] = None,
                      generation: Optional[int] = None) -> Tuple[Optional[ImportResult], Optional[str]]:
        """Import the newest snapshot unless it is ours or already imported (``imported`` is the
        marker returned last time). Returns ``(result or None, new marker)``."""
        path, meta = self.newest(account_nsid)
        if path is None:
            return None, imported
        marker = f"{meta.get('written_t')}:{meta.get('written_by')}"
        if marker == imported or meta.get("written_by") == self.me:
            return None, marker if meta.get("written_by") == self.me else imported
        before = self.catalog.changed_t
        with exchange.open_snapshot(path, self.workdir / "read") as con:
            result = self.catalog.import_snapshot(con, now, generation=generation, account=account_nsid)
        # What came from a snapshot is already in the shared folder: it doesn't make our library "changed".
        self.catalog.set_meta("changed_t", before)
        return result, marker
