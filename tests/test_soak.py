"""The soak test (PLAN.md -> *Memory*, decision #78): the same work again and again must not make Python's
memory grow. A short run is part of the everyday tests; with ``FLICKRSYNC_SLOW_TESTS=1`` it runs thousands of
uploads. Memory is measured with ``tracemalloc`` after a warm-up; if it keeps rising the test fails and
prints the lines that allocate the most."""
import gc
import os
import tempfile
import tracemalloc
import unittest
from pathlib import Path

import support  # noqa: F401
from flickrcommon import exchange
from flickrsync import heic
from test_heic import HAVE as HAVE_HEIC, make_heic
from test_matcher import NOW, photo
from test_uploader import ME, OTHER, WAIT, UploaderBase

SLOW = bool(os.environ.get("FLICKRSYNC_SLOW_TESTS"))
ROUNDS = 150 if SLOW else 12
PER_ROUND = 20 if SLOW else 5
WARMUP = ROUNDS // 4
#: Python allocations may rise by this much between the first and the last quarter of the measured rounds
#: (caches filling to their fixed limits; normal noise is about 20 KB). The everyday run is short, so its
#: allowance is small; a leak of a few hundred bytes per upload is above both.
ALLOWED_GROWTH = (128 if SLOW else 64) * 1024


class DiscardingClient:
    """Reads what would be uploaded and throws it away, so the test measures FlickrSync, not the fake."""

    def __init__(self):
        self.count = 0

    def upload(self, fileobj, size, filename, params, *, content_type="", on_progress=None):
        left = size
        while left > 0:
            chunk = fileobj.read(min(65536, left))
            if not chunk:
                break
            left -= len(chunk)
        self.count += 1
        return 10_000 + self.count


class Soak(UploaderBase):
    def setUp(self):
        super().setUp()
        self.client = DiscardingClient()
        self.up.client = self.client  # the uploader was built with the recording fake
        self.pl = None
        self.other_ledger = exchange.LedgerWriter(self.shared, OTHER)
        self.n_files = 0
        self.heic_path = None
        if HAVE_HEIC:
            self.heic_path = self.tmp / "sample.heic"
            make_heic(self.heic_path)

    def one_round(self, r):
        now = NOW + r * 10_000
        for i in range(PER_ROUND):
            self.n_files += 1
            name = f"r{r}/p{i}.jpg"
            taken = f"2018:03:{1 + self.n_files % 28:02d} 10:{self.n_files // 28 % 60:02d}:00"
            self.make(name, photo(taken=taken, scan=f"{self.n_files}".encode() * 30))
        self.scan()
        self.m.check_pending(now)
        self.up.claim_next(now)
        self.up.settle(now + WAIT)
        for _ in range(PER_ROUND + 2):
            if self.up.upload_next(now + WAIT).kind not in ("uploaded", "skipped"):
                break
        self.up.flush_ledger()
        if self.heic_path is not None:
            heic.convert_to_jpeg(self.heic_path)
        # dashboard-style reads
        for q in ("SELECT status, COUNT(*) FROM files GROUP BY status",
                  "SELECT id, name, status FROM files ORDER BY id DESC LIMIT 50"):
            self.con.execute(q).fetchall()

    def measure(self):
        gc.collect()
        return tracemalloc.get_traced_memory()[0]

    def test_memory_does_not_keep_growing(self):
        tracemalloc.start(8)
        try:
            for r in range(WARMUP):
                self.one_round(r)
            base = self.measure()
            snap0 = tracemalloc.take_snapshot()
            sizes = []
            for r in range(WARMUP, ROUNDS):
                self.one_round(r)
                sizes.append(self.measure() - base)
            snap1 = tracemalloc.take_snapshot()
        finally:
            tracemalloc.stop()
        q = max(1, len(sizes) // 4)
        early, late = sum(sizes[:q]) / q, sum(sizes[-q:]) / q
        uploaded = self.client.count
        self.assertGreaterEqual(uploaded, ROUNDS * PER_ROUND * 0.9)  # the work really happened
        if late - early > ALLOWED_GROWTH:
            top = "\n".join(str(s) for s in snap1.compare_to(snap0, "lineno")[:10])
            self.fail(f"memory grew by {(late - early) / 1024:.0f} KB over {uploaded} uploads "
                      f"(allowed {ALLOWED_GROWTH // 1024} KB). Biggest growth:\n{top}")

    def test_the_bounded_structures_stay_bounded(self):
        for r in range(max(4, WARMUP)):
            self.one_round(r)
        for name, limit in (("_retry", 500), ("_ready", 50)):
            held = getattr(self.up, name, None)
            if held is not None:
                self.assertLessEqual(len(held), limit, name)


if __name__ == "__main__":
    unittest.main()
