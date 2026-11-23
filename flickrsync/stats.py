"""Upload statistics, recorded as files are processed (PLAN.md -> *Upload statistics and time estimate*).

One row in ``upload_stats`` per file that reached a final outcome here: uploaded, found to be
already on Flickr, skipped for another reason, or failed. The raw rows are rolled up by the nightly
housekeeping in ``db.py``. The time estimate that reads them is step 7.

Standard library only; Python 3.10+.
"""
from __future__ import annotations

from typing import Optional

from flickrsync.db import KIND, REASON, STATUS, Database

UPLOADED, ON_FLICKR, OTHER_SKIP, ERROR = 0, 1, 2, 3

#: Skips that mean "this content is already on Flickr" (another computer's upload counts: it is there).
_ON_FLICKR_REASONS = frozenset({REASON.ON_FLICKR, REASON.BY_OTHER, REASON.MARKED_SAME})


def outcome_for(status: int, reason: Optional[int]) -> Optional[int]:
    """The statistics outcome of a file's new status, or ``None`` if it isn't final (still waiting, in Review)."""
    if status == STATUS.UPLOADED:
        return UPLOADED
    if status == STATUS.PROBLEM:
        return ERROR
    if status == STATUS.SKIPPED:
        return ON_FLICKR if reason in _ON_FLICKR_REASONS else OTHER_SKIP
    return None


def record(database: Database, now: int, kind: Optional[int], size: int, outcome: int, *,
           hash_ms: Optional[int] = None, check_ms: Optional[int] = None, upload_ms: Optional[int] = None,
           wait_ms: Optional[int] = None, cap_kbs: int = 0) -> None:
    """Add one statistics row. ``upload_ms`` is the time to send the bytes; ``wait_ms`` is the time
    after that until Flickr answered (its processing)."""
    with database.transaction() as con:
        con.execute("INSERT INTO upload_stats (t, kind, size, outcome, hash_ms, check_ms, upload_ms, wait_ms, cap_kbs) "
                    "VALUES (?,?,?,?,?,?,?,?,?)",
                    (now, KIND.video if kind == KIND.video else KIND.photo, size, outcome, hash_ms, check_ms,
                     upload_ms, wait_ms, cap_kbs))
