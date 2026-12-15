"""Fills a FlickrSync database with realistic synthetic data at today's scale
(PLAN.md -> *Database design and footprint* -> *Checking it*). Test-only.

Deterministic (fixed random seed), streamed with executemany so memory stays flat.
"""
import hashlib
import random

from cedarwoodcommon.files import taken_to_seconds
from flickrsync import db as D

SCALE = {
    "catalog": 200_000,
    "tombstones": 2_000,
    "aliases": 3_000,
    "folders": 6,
    "dirs": 20_000,
    "files": 150_000,
    "skip_archive": 40_000,
    "stats_days": 14,
    "stats_per_day": 1_500,
    "upload_days": 365,
    "activity_hours": 90 * 24,
    "events": 2_000,
    "review": 500,
    "peer_ledger": 150_000,
    "head_sizes": 20_000,
    "match_notes": 50_000,
    "peer_claims": 100_000,
}

_WORDS = ("Hawaii", "Christmas", "Birthday", "Beach", "Garden", "Wedding", "Trip", "Snow", "School", "Party",
          "Hiking", "Grandma", "Paris", "Lake", "Camping", "Zoo", "Graduation", "Concert", "Spring", "Autumn")
_PREFIX = ("IMG_", "DSC_", "DSCN", "P", "IMG_E", "MVI_", "PXL_2023")
_DIMS = ((4032, 3024), (6000, 4000), (3264, 2448), (5472, 3648), (4000, 3000), (1920, 1080), (3840, 2160))
T0 = taken_to_seconds("2004-01-01 00:00:00")
NOW = 1_763_740_800


def _sha1(i: int) -> bytes:
    return hashlib.sha1(i.to_bytes(8, "big")).digest()


def _title(r: random.Random, i: int) -> str:
    if r.random() < 0.1:
        return f"{r.choice(_WORDS)} {r.randint(1, 99)}"
    return f"{r.choice(_PREFIX)}{i % 10000:04d}"


def fill(database: "D.Database", scale: dict = SCALE) -> None:
    r = random.Random(1)
    con = database.con
    n_cat = scale["catalog"]
    with database.transaction():
        con.executemany(
            "INSERT INTO cat.photos VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
            ((40_000_000_000 + i * 37, int(r.random() < 0.08), T0 + i * 3000 + r.randint(0, 2999), 0,
              1_300_000_000 + i * 2000, *r.choice(_DIMS), r.choice(("jpg", "jpg", "jpg", "png", "mov")),
              _title(r, i), str(r.choice((65535, 4567, 7890, 31337))), f"{r.getrandbits(40):010x}",
              _sha1(i) if i > n_cat * 0.85 else None, "LAPTOP" if i > n_cat * 0.85 else None,
              f"{r.getrandbits(40):010x}")  # secret (decision #108): every photo has one
             for i in range(n_cat)))
        con.executemany(
            "INSERT INTO cat.tombstones VALUES (?,?,?,?,?,?,?,?,?,?,?)",
            ((30_000_000_000 + i, NOW - i * 600, r.choice(("app:FlickrOrganizer", "reread")), 0,
              T0 + i * 9000, *r.choice(_DIMS), "jpg", _title(r, i), r.randint(1 << 20, 1 << 24),
              _sha1(10_000_000 + i) if r.random() < 0.2 else None) for i in range(scale["tombstones"])))
        con.executemany(
            "INSERT INTO cat.aliases VALUES (?,?,?,?)",
            ((40_000_000_000 + r.randrange(n_cat) * 37, T0 + r.randint(0, n_cat * 3000), _title(r, i), NOW)
             for i in range(scale["aliases"])))
        con.executemany("INSERT INTO cat.meta VALUES (?,?)",
                        (("account_nsid", "12345678@N00"), ("watermark_t", str(NOW))))

        for f in range(scale["folders"]):
            con.execute("INSERT INTO folders (id, path, vol, mode, added_t, scan_t) VALUES (?,?,?,?,?,?)",
                        (f + 1, f"E:\\Photos Archive {f}", "5A1B-3C2D", f % 2, NOW, NOW))
        con.executemany(
            "INSERT INTO dirs (id, folder_id, path, mtime) VALUES (?,?,?,?)",
            ((d + 1, d % scale["folders"] + 1,
              f"{2004 + d % 20}/{2004 + d % 20}-{d % 12 + 1:02d} {r.choice(_WORDS)} {d}", NOW - d)
             for d in range(scale["dirs"])))

        n_files = scale["files"]

        def file_row(i):
            kind = int(r.random() < 0.08)
            roll = r.random()
            if roll < 0.92:
                status, reason, how, fid = D.STATUS.SKIPPED, D.REASON.ON_FLICKR, r.choice((2, 2, 2, 3, 4, 5)), \
                    40_000_000_000 + r.randrange(n_cat) * 37
            elif roll < 0.97:
                status, reason, how, fid = D.STATUS.UPLOADED, None, None, 50_000_000_000 + i
            elif roll < 0.985:
                status, reason, how, fid = D.STATUS.SKIPPED, r.choice((2, 4, 6, 7)), None, None
            else:
                status, reason, how, fid = r.choice((0, 1, 4, 5)), None, None, None
            hashed = status == D.STATUS.UPLOADED or how == 1 or reason in (2, 4)
            w, h = r.choice(_DIMS)
            return (i + 1, i % scale["dirs"] + 1, f"{r.choice(_PREFIX)}{i:06d}.{'MOV' if kind else 'JPG'}",
                    r.randint(1 << 21, 1 << 23) * (8 if kind else 1), NOW - r.randint(0, 10 ** 8), kind,
                    7 if kind else 1, T0 + r.randint(0, n_cat * 3000), w, h,
                    _sha1(20_000_000 + i) if hashed else None, status, NOW - r.randint(0, 10 ** 7),
                    reason, how, fid, "d2e4b9" if reason == 2 else None, (i // 2 + 1) if reason == 4 else None)

        con.executemany("INSERT INTO files VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                        (file_row(i) for i in range(n_files)))
        con.executemany(
            "INSERT INTO skip_archive (folder_id, path, size, reason, how, flickr_id, peer, t) VALUES (?,?,?,?,?,?,?,?)",
            ((i % scale["folders"] + 1, f"{2004 + i % 20}/{r.choice(_WORDS)} {i % 500}/{r.choice(_PREFIX)}{i % 10000:04d}.JPG",
              r.randint(1 << 21, 1 << 23), D.REASON.ON_FLICKR, 2, 40_000_000_000 + r.randrange(n_cat) * 37, None,
              NOW - r.randint(0, 10 ** 8)) for i in range(scale["skip_archive"])))
        con.executemany(
            "INSERT INTO peer_ledger VALUES (?,?,?,?,?)",
            ((_sha1(10 ** 9 + i), 2 if i % 20 else 1, 40_000_000_000 + r.randrange(n_cat) * 37, "bbbbbb",
              NOW - r.randint(0, 10 ** 8)) for i in range(scale["peer_ledger"])))
        con.executemany(
            "INSERT INTO review VALUES (?,?,?,?)",
            ((n_files - i, NOW, D.WHY.SEVERAL, D.pack_ids([40_000_000_000 + r.randrange(n_cat) * 37 for _ in range(3)]))
             for i in range(scale["review"])))
        per_day = scale["stats_per_day"]
        con.executemany(
            "INSERT INTO upload_stats VALUES (?,?,?,?,?,?,?,?,?)",
            ((NOW - scale["stats_days"] * 86400 + i * (86400 // per_day), int(r.random() < 0.08),
              r.randint(1 << 21, 1 << 23), r.choice((0, 0, 1, 1, 1, 2, 3)), r.randint(5, 400), r.randint(1, 50),
              r.randint(500, 20000), r.randint(200, 5000), 0) for i in range(scale["stats_days"] * per_day)))
        con.executemany(
            "INSERT INTO peer_claims VALUES (?,?,?,?,0)",
            ((r.randbytes(20), r.choice(("aaaaaa", "bbbbbb", "cccccc")), NOW - r.randint(21_600, 43_200),
              NOW - r.randint(0, 21_600))
             for _ in range(scale["peer_claims"])))
        con.executemany("INSERT INTO own_claims VALUES (?,?,?)",
                        ((r.randbytes(20), NOW - 900, NOW) for _ in range(100)))
        con.executemany(
            "INSERT INTO head_sizes VALUES (?,?,?)",
            ((40_000_000_000 + i * 37, r.randint(1 << 18, 1 << 24), NOW - i) for i in range(scale["head_sizes"])))
        con.executemany(
            "INSERT INTO match_notes VALUES (?,?,?,?,?,?,?,?,?,?,?)",
            ((i + 1, NOW - i, r.choice((0, 3)), 40_000_000_000 + i * 37, 4032, 3024, NOW - r.randint(0, 10 ** 8),
              r.randint(1 << 18, 1 << 24), r.randint(0, 4), r.randint(0, 3), r.randint(1, 4))
             for i in range(scale["match_notes"])))
        con.executemany(
            "INSERT INTO upload_days VALUES (?,?,?,?,?,?,?,?,?)",
            ((20_000 + d, k, r.randint(0, 3000), r.randint(0, 10 ** 10), r.randint(0, 1000), r.randint(0, 2000),
              r.randint(0, 50), r.randint(0, 5), r.randint(0, 10 ** 8)) for d in range(scale["upload_days"]) for k in (0, 1)))
        con.executemany(
            "INSERT INTO activity_hours VALUES (?,?,?,?,?,?,?)",
            ((490_000 + h, r.randint(0, 3600), r.randint(0, 3600), 0, r.randint(0, 600), 0, 0)
             for h in range(scale["activity_hours"])))
        con.executemany(
            "INSERT INTO events (t, level, code, file_id, detail) VALUES (?,?,?,?,?)",
            ((NOW - i * 60, r.choice((0, 0, 0, 1, 2)), r.randint(1, 40), r.randint(1, n_files),
              "Flickr: video processing failed" if r.random() < 0.05 else None) for i in range(scale["events"])))
