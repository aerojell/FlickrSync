"""The footprint report: what FlickrSync takes on this computer and in Google Drive, laid out like the two tables in
PLAN.md -> *Storage*, with anything the tables don't list shown separately (``run.py --footprint``, the Backups
tab's *On this computer* line, and the footprint test; decision #81).

Reads directory listings only. Standard library only.
"""
from __future__ import annotations

import os
import re
from pathlib import Path
from typing import Dict, List, Optional, Tuple

from flickrsync.drivespace import SUBFOLDERS, folder_size

#: ``(row, how a name is recognised)``: the rows of the Storage table for a computer, in order. A name that
#: matches no row is reported under ``unknown``.
_ROWS: List[Tuple[str, "re.Pattern[str]"]] = [
    ("state.db", re.compile(r"^state\.db$")),
    ("catalog.db", re.compile(r"^catalog\.db$")),
    ("Write-ahead logs", re.compile(r"^(state|catalog)\.db-(wal|shm|journal)$")),
    ("Settings and identity", re.compile(r"^(settings|settings\.last-good|identity|login)\.json$|^flickrsync\.lock$")),
    ("Recovery, memory and Drive-space notes", re.compile(r"^(recovery|memory-restarts|drive-space|pause)\.json$")),
    ("Local backups", re.compile(r"^backups$")),
    ("Log files", re.compile(r"^flickrsync\.log(\.\d+)?$")),
    ("HEIC support (venv)", re.compile(r"^venv$")),
    ("damaged/", re.compile(r"^damaged$")),
    ("Temporary files", re.compile(r"^(work|~.*)$")),
]

LOCAL_LIMIT = 600 * 1024 * 1024  #: the footprint test's limit for the data folder
STATE_LIMIT = 45 * 1024 * 1024  #: the size-budget test's limit for state.db
CATALOG_LIMIT = 35 * 1024 * 1024  #: ... and for catalog.db
DRIVE_LIMIT_PER_COMPUTER = 250 * 1024 * 1024


def _size(path: str) -> int:
    try:
        if os.path.isdir(path) and not os.path.islink(path):
            return folder_size(Path(path))[0]
        return os.lstat(path).st_size
    except OSError:
        return 0


def local(data_dir: Path) -> dict:
    """``{"rows": [(label, bytes)], "total": bytes, "unknown": [(name, bytes)]}`` for the data folder."""
    sizes: Dict[str, int] = {label: 0 for label, _ in _ROWS}
    unknown: List[Tuple[str, int]] = []
    try:
        names = sorted(os.listdir(data_dir))
    except OSError:
        names = []
    for name in names:
        n = _size(os.path.join(data_dir, name))
        for label, pattern in _ROWS:
            if pattern.match(name):
                sizes[label] += n
                break
        else:
            unknown.append((name, n))
    return {"rows": [(label, sizes[label]) for label, _ in _ROWS], "total": sum(sizes.values()) + sum(n for _, n in unknown),
            "unknown": unknown}


#: What may appear in each Drive subfolder (the second table).
_DRIVE_OK = {
    "backups": re.compile(r"^[0-9a-f]{6}$"),
    "export": re.compile(r"^[0-9a-f]{6}\.fsdb\.gz$"),
}


def drive(drive_folder: Path, me: Optional[str] = None) -> dict:
    """``{"rows": [(folder, bytes)], "total", "mine", "unknown": [relative path]}`` for the ``FlickrSync`` folder in
    Google Drive. ``mine`` is this computer's share. File sizes only (hidden older versions aren't counted)."""
    rows, total, mine, unknown = [], 0, 0, []
    for name in SUBFOLDERS:
        size, own = folder_size(Path(drive_folder) / name, me)
        rows.append((name, size))
        total += size
        mine += own
        ok = _DRIVE_OK.get(name)
        if ok is not None:
            try:
                unknown += [f"{name}/{e}" for e in sorted(os.listdir(Path(drive_folder) / name)) if not ok.match(e)]
            except OSError:
                pass
    try:
        unknown += [e for e in sorted(os.listdir(drive_folder)) if e not in SUBFOLDERS]
    except OSError:
        pass
    return {"rows": rows, "total": total, "mine": mine, "unknown": unknown}


def _mb(n: int) -> str:
    return f"{n / (1 << 20):.1f} MB"


def format_report(loc: dict, drv: Optional[dict] = None) -> str:
    """The text ``run.py --footprint`` prints."""
    lines = ["On this computer (data folder)"]
    for label, n in loc["rows"]:
        if n:
            lines.append(f"  {label:<42}{_mb(n):>12}")
    for name, n in loc["unknown"]:
        lines.append(f"  NOT IN THE TABLE: {name:<26}{_mb(n):>12}")
    lines.append(f"  {'Total':<42}{_mb(loc['total']):>12}   (limit {_mb(LOCAL_LIMIT)})")
    if drv is not None:
        lines += ["", "In Google Drive (FlickrSync folder; file sizes only, hidden older versions not counted)"]
        for label, n in drv["rows"]:
            lines.append(f"  {label + '/':<42}{_mb(n):>12}")
        for name in drv["unknown"]:
            lines.append(f"  NOT IN THE TABLE: {name}")
        lines.append(f"  {'Total':<42}{_mb(drv['total']):>12}")
        lines.append(f"  {'This computer':<42}{_mb(drv['mine']):>12}   (limit {_mb(DRIVE_LIMIT_PER_COMPUTER)})")
    return "\n".join(lines)
