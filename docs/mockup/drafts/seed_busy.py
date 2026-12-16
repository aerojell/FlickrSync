"""Builds a throwaway 'busy' FlickrSync data folder for looking at every screen state. Never touches the real data folder.
Usage: python seed_busy.py <base folder>   (makes <base>/data and <base>/pictures)"""
import io
import json
import sys
import time
from pathlib import Path

REPO = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(REPO))
from PIL import Image, ImageDraw  # noqa: E402

from cedarwoodcommon import volumes  # noqa: E402
from flickrsync import config, drives, stats  # noqa: E402
from flickrsync import db as D  # noqa: E402
from flickrsync.db import EVENT, FORMAT, KIND, LEVEL, MODE, REASON, STATUS, WHY, HOW, pack_ids  # noqa: E402

BASE = Path(sys.argv[1])
DATA, PICS = BASE / "data", BASE / "pictures"
DATA.mkdir(parents=True, exist_ok=True)
PICS.mkdir(parents=True, exist_ok=True)
now = int(time.time())
COLORS = [(214, 80, 60), (60, 140, 210), (80, 170, 90), (230, 170, 40), (150, 90, 200), (60, 180, 180)]


def jpeg_bytes(i, w=1200, h=800):
    img = Image.new("RGB", (w, h), COLORS[i % len(COLORS)])
    d = ImageDraw.Draw(img)
    d.ellipse((w // 4, h // 4, 3 * w // 4, 3 * h // 4), fill=(255, 255, 255))
    d.text((w // 2 - 30, h // 2 - 5), f"demo {i}", fill=(0, 0, 0))
    buf = io.BytesIO()
    img.save(buf, format="JPEG", quality=70)
    return buf.getvalue()


SMALL = jpeg_bytes(0, 120, 80)
database = D.Database(DATA)
con = database.con
n_files = 0


def add_folder(path, mode, tags=None, scan=True, completed=False, tags_news=None):
    fid = con.execute(
        "INSERT INTO folders (path, vol, mode, added_t, scan_t, completed_t, tags, tags_t, tags_news) VALUES (?,?,?,?,?,?,?,?,?)",
        (str(path), None, mode, now - 40 * 86400, now - 600 if scan else None, now - 86400 if completed else None,
         json.dumps(tags) if tags else None, now - 9 * 86400 if tags else None,
         json.dumps(tags_news) if tags_news else None)).lastrowid
    return fid


def add_dir(folder_id, sub):
    return con.execute("INSERT INTO dirs (folder_id, path) VALUES (?,?)", (folder_id, sub)).lastrowid


def add_file(folder_path, dir_id, sub, name, status, *, reason=None, how=None, flickr_id=None, peer=None, t=None,
             real=True, data=None, kind="photo", why=None, cands=None, error=None, i=0):
    """One file row (and the file on disk, unless real=False)."""
    global n_files
    n_files += 1
    p = Path(folder_path) / sub / name
    size = 2048
    mtime = now - 5000
    if real:
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_bytes(data if data is not None else (SMALL if kind == "photo" else b"\x00" * 2048))
        st = p.stat()
        size, mtime = st.st_size, int(st.st_mtime)
    fid = con.execute(
        "INSERT INTO files (dir_id, name, size, mtime, kind, fmt, taken, width, height, status, status_t, reason, how, flickr_id, peer) "
        "VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
        (dir_id, name, size, mtime, KIND.video if kind == "video" else KIND.photo, FORMAT.mp4 if kind == "video" else FORMAT.jpg,
         1_500_000_000 + n_files * 997, 1200, 800, status, t or (now - 100 - n_files * 61), reason, how, flickr_id, peer)).lastrowid
    if status == STATUS.REVIEW:
        con.execute("INSERT INTO review (file_id, t, why, cands) VALUES (?,?,?,?)", (fid, now - 100 + i, why, pack_ids(cands)))
    if error:
        con.execute("INSERT INTO events (t, level, code, file_id, detail) VALUES (?,?,?,?,?)",
                    (now - 300 - n_files, LEVEL.ERROR, EVENT.UPLOAD_PROBLEM, fid, error))
    return fid


# ---- the Flickr library (for Review candidates and link targets)
for fid, title, secret in ((101, "Beach at sunset", "abc1234567"), (102, "Beach sunset (edit)", "def1234567"),
                           (103, "Birthday party", None), (105, "Hiking trip", "ghi1234567"), (106, "Holiday clip", "jkl1234567")):
    con.execute("INSERT INTO cat.photos (id, media, taken, taken_gran, uploaded, width, height, format, title, server, osecret, secret) "
                "VALUES (?,?,?,?,?,?,?,?,?,?,?,?)",
                (fid, 1 if fid == 106 else 0, 1_500_000_000 + fid * 1000, 0, 1_600_000_000, 4000, 3000, "jpg", title, "65535", "o", secret))
con.execute("INSERT INTO cat.tombstones (id, deleted_t, source, media, taken, width, height, format, title, size) VALUES (?,?,?,?,?,?,?,?,?,?)",
            (104, now - 86400, "reread", 0, 1_500_104_000, 4000, 3000, "jpg", "Old photo", 2_345_678))

# ---- 1. Family: watched, online, a bit of everything
fam = PICS / "Family"
f1 = add_folder(fam, MODE.WATCHED)
d_root, d_2019, d_sum = add_dir(f1, ""), add_dir(f1, "2019"), add_dir(f1, "2019/Summer trip/Day 3")
for k in range(20):
    add_file(fam, d_root if k % 2 else d_2019, "" if k % 2 else "2019", f"IMG_{4000 + k}.jpg", STATUS.UPLOADED,
             flickr_id=51_000_000_000 + k, t=now - 90 * (k + 1))
for k, name in enumerate(("IMG_8841.HEIC", "IMG_8840.MOV", "IMG_8840.HEIC")):  # the Overview's notes: converted, Live Photo clip
    add_file(fam, d_root, "", name, STATUS.UPLOADED, flickr_id=51_500_000_000 + k, t=now - 10 * (k + 1))
for k in range(14):
    add_file(fam, d_sum, "2019/Summer trip/Day 3", f"DSC_{200 + k:04d}.jpg", STATUS.SKIPPED, reason=REASON.ON_FLICKR, how=HOW.exact,
             flickr_id=52_000_000_000 + k)
add_file(fam, d_root, "", "scan_0042.tif", STATUS.SKIPPED, reason=REASON.UNSUPPORTED)
add_file(fam, d_root, "", "empty.jpg", STATUS.SKIPPED, reason=REASON.EMPTY, data=b"")
copy_id = add_file(fam, d_root, "", "IMG_4001 copy.jpg", STATUS.SKIPPED, reason=REASON.LOCAL_COPY)
con.execute("UPDATE files SET dup_id = (SELECT id FROM files WHERE name = 'IMG_4001.jpg') WHERE id = ?", (copy_id,))
add_file(fam, d_root, "", "IMG_3310.jpg", STATUS.SKIPPED, reason=REASON.DELETED, flickr_id=104)
maybe_id = add_file(fam, d_2019, "2019", "birthday_cake_with_a_very_long_name_that_wraps_in_the_table_view_2019_final_v2.jpg", STATUS.SKIPPED, reason=REASON.POSSIBLE_MATCH, flickr_id=101)
con.execute("INSERT INTO review (file_id, t, why, cands) VALUES (?,?,?,?)", (maybe_id, now, WHY.SEVERAL, pack_ids([101, 102])))
add_file(fam, d_root, "", "holiday.mov", STATUS.SKIPPED, reason=REASON.TYPE_OFF, kind="video")
# Review
database.set_state("review_rule", 228)  # these rows are staged: don't check them again
REVIEW = [("beach_001.jpg", "photo", [101], WHY.UNCONFIRMED), ("beach_002.jpg", "photo", [101, 102, 103], WHY.SEVERAL),
          ("old_photo.jpg", "photo", [104], WHY.TOMBSTONE), ("birthday.jpg", "photo", [103], WHY.UNCONFIRMED),
          ("holiday.mov", "video", [106], WHY.UNCONFIRMED)]
REVIEW += [(f"hike_{n:02d}.jpg", "photo", [105], WHY.UNCONFIRMED) for n in range(1, 8)]
for i, (name, kind, cands, why) in enumerate(REVIEW):
    add_file(fam, d_root, "", "r_" + name if name == "holiday.mov" else name, STATUS.REVIEW, kind=kind, why=why, cands=cands, i=i,
             data=jpeg_bytes(i) if kind == "photo" else None)
# Problems
add_file(fam, d_root, "", "IMG_5100.jpg", STATUS.PROBLEM, error="Flickr said the file is too big for a free account (error 6).")
add_file(fam, d_2019, "2019", "IMG_5101.jpg", STATUS.PROBLEM, error="The network connection dropped at 63% (timed out after 60 s).")
add_file(fam, d_root, "", "IMG_5102.jpg", STATUS.PROBLEM, reason=REASON.INTERRUPTED)

# ---- 2. Trips: watched, other computers, some waiting
trips = PICS / "Trips"
f2 = add_folder(trips, MODE.WATCHED)
d2 = add_dir(f2, "")
for k in range(10):
    add_file(trips, d2, "", f"trip_{k:03d}.jpg", STATUS.UPLOADED, flickr_id=53_000_000_000 + k, t=now - 7200 - k * 400)
for k in range(5):
    add_file(trips, d2, "", f"other_{k}.jpg", STATUS.SKIPPED, reason=REASON.BY_OTHER, peer="peer-office", flickr_id=54_000_000_000 + k)
for k in range(4):
    add_file(trips, d2, "", f"claimed_{k}.jpg", STATUS.SKIPPED, reason=REASON.CLAIMED_BY_OTHER, peer="peer-office")
for k in range(8):
    add_file(trips, d2, "", f"new_{k}.jpg", STATUS.QUEUED)

# ---- 3. Upload once, completed, with tags
wed = PICS / "Wedding 2016"
f3 = add_folder(wed, MODE.ONCE, tags=["wedding", "2016"], completed=True)
d3 = add_dir(f3, "")
for k in range(12):
    add_file(wed, d3, "", f"W_{k:03d}.jpg", STATUS.UPLOADED, flickr_id=55_000_000_000 + k)
con.execute("UPDATE folders SET rescan_t = ?, rescan_new = 0 WHERE id = ?", (now - 3 * 86400, f3))

# ---- 4. Upload once, still uploading, tags changed on another computer
scans = PICS / "Old scans"
f4 = add_folder(scans, MODE.ONCE, tags=["scan", "family"], tags_news={"seen": ["scan", "negative"], "t": now - 3600, "by": "Studio PC"})
d4 = add_dir(f4, "")
for k in range(6):
    add_file(scans, d4, "", f"S_{k:03d}.jpg", STATUS.UPLOADED, flickr_id=56_000_000_000 + k)
for k in range(9):
    add_file(scans, d4, "", f"S_{k + 6:03d}.jpg", STATUS.QUEUED)

# ---- 5. Watched folder on a drive that is not plugged in
off = Path(r"X:\Camera roll")
f5 = add_folder(off, MODE.WATCHED)
d5 = add_dir(f5, "")
for k in range(6):
    add_file(off, d5, "", f"C_{k:03d}.jpg", STATUS.UPLOADED, flickr_id=57_000_000_000 + k, real=False)

# ---- 7. Files other apps asked for (the hidden folder, rooted at the drive; and its two requests on the Folders tab)
f7 = con.execute("INSERT INTO folders (path, vol, mode, added_t, scan_t) VALUES (?,?,?,?,?)",
                 (str(PICS / "Requested"), None, MODE.REQUESTED, now - 3 * 86400, now - 3 * 86400)).lastrowid
d7 = add_dir(f7, "Downloads")
con.execute("INSERT INTO api_apps (app, name, version, token_hash, perms, paired_t) VALUES (?,?,?,?,?,?)",
            ("LocalPhotoApp", "Local photo app", "0.1.0", b"\x00" * 32, 3, now - 5 * 86400))
for rid, when, note, spec in ((1, now - 3 * 86400, "Selected in Local photo app",
                               [STATUS.UPLOADED] * 5 + [(STATUS.SKIPPED, REASON.ON_FLICKR)] + [STATUS.REVIEW]),
                              (2, now - 1200, "Selected in Local photo app",
                               [STATUS.UPLOADED] * 9 + [(STATUS.SKIPPED, REASON.ON_FLICKR)] * 2 + [STATUS.QUEUED] * 13)):
    con.execute("INSERT INTO api_requests (id, app, t, note, n) VALUES (?,?,?,?,?)", (rid, "LocalPhotoApp", when, note, len(spec)))
    for i, st in enumerate(spec):
        status, reason = st if isinstance(st, tuple) else (st, None)
        file_id = add_file(PICS / "Requested", d7, "Downloads", f"req{rid}_{i:02d}.jpg", status, reason=reason,
                           flickr_id=58_000_000_000 + rid * 100 + i if status == STATUS.UPLOADED else None, real=False,
                           why=WHY.UNCONFIRMED if status == STATUS.REVIEW else None, cands=[101] if status == STATUS.REVIEW else None)
        con.execute("INSERT INTO api_request_files (request_id, i, file_id) VALUES (?,?,?)", (rid, i, file_id))

# ---- activity
for t, level, code, detail in ((now - 1800, LEVEL.WARNING, EVENT.REMOVED_BY_APP, "IMG_1009.jpg (FlickrOrganizer)"),
                               (now - 4000, LEVEL.INFO, EVENT.MOVED_BY_APP, "S_003.jpg to Old scans/Done (FlickrOrganizer)"),
                               (now - 9000, LEVEL.ERROR, EVENT.JOB_PROBLEM, "The Google Drive folder is not reachable.")):
    con.execute("INSERT INTO events (t, level, code, file_id, detail) VALUES (?,?,?,?,?)", (t, level, code, None, detail))

# ---- upload history, so the time-to-finish estimate (and each folder's time left) has something to learn from
for i in range(30):
    stats.record(database, now - 2 * 86400 + i * 60, KIND.photo, 2_000_000 + i * 300_000, stats.UPLOADED,
                 hash_ms=200, check_ms=100, upload_ms=40_000 + i * 6_000, wait_ms=0)
with database.transaction() as hours:
    for i in range(30):
        hours.execute("INSERT OR REPLACE INTO activity_hours VALUES (?,?,?,?,?,?,?)",
                      (now // 3600 - 20 - i, 3600, 0, 0, 0, 0, 0))

# ---- known drives from another computer: connected, gone from the drive, and on a drive that isn't there
(PICS / "Phone archive").mkdir(exist_ok=True)
ident = config.load_identity(DATA, now)
settings = config.Settings(DATA, ident.computer_id)
settings.set("drive_location", str(BASE / "Google Drive"), now)
settings.save()
shared = BASE / "Google Drive" / "FlickrSync" / "shared"
shared.mkdir(parents=True, exist_ok=True)
peer = drives.KnownDrives(shared, "b00b00" if ident.computer_id != "b00b00" else "c00c00")
here = volumes.volume_for_path(str(PICS))
if here is not None and here.id:
    peer.note_drive(here.id, here.label, now)
    peer.add_folder(here.id, volumes.path_on_volume(str(PICS / "Phone archive"), here.mount), MODE.WATCHED, now)
    peer.add_folder(here.id, "Phone imports", MODE.WATCHED, now)
peer.note_drive("0000-DEMO", "WEDDING-2TB", now)
peer.add_folder("0000-DEMO", "Wedding 2016", MODE.ONCE, now, ["wedding", "2016"], now - 86400)
peer.record_result("0000-DEMO", "Wedding 2016", now, completed_t=now - 20 * 86400)

# ---- files in the FlickrSync folders, so the Backups tab's Drive table has sizes (the free space shown is this disk's)
for name, mb in (("backups", 24), ("shared", 8), ("export", 0), ("drive-index", 5)):
    folder = BASE / "Google Drive" / "FlickrSync" / name
    folder.mkdir(parents=True, exist_ok=True)
    if mb:
        (folder / (ident.computer_id + "-demo.bin")).write_bytes(bytes(mb << 20))

database.close()
print("seeded", n_files, "files in", DATA)
