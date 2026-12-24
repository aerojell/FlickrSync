## Storage

FlickrSync should take little disk space on each computer and in Google Drive, and stay that way over years of use. Every place it stores something has a budget, a cap or a rollup, and a test checks the totals.

**In the code folder** (not the data folder; static, replaced by an update): the dashboard page (~90 KB) and `flickrsync/fonts/` (310 KB). Nothing the app writes goes there.

**On each computer** (the data folder; figures at today's scale: ~200k library items, ~150k local files)

| What | Typical | Hard limit | How it's kept in check |
|---|---|---|---|
| `state.db` | ~32 MB | 45 MB (test) | Compact schema (see *Database design and footprint*) |
| `catalog.db` | ~25 MB | 35 MB (test) | Same; rebuildable, so only one copy kept locally. Includes tombstones and aliases (~40 bytes each) and each photo's secret (~2 MB at 200,000 items; 23 MB measured at full scale, decision #108) |
| Running totals (`totals` in `state.db`) | < 50 KB | One row per folder × status × skip reason (a few hundred) | Kept by triggers; rebuilt from scratch nightly, which also drops rows that reached zero |
| Subfolders (`dirs` in `state.db`) | ~1 MB (20k subfolders) | Part of the `state.db` budget | One row per subfolder of a watched or upload-once folder; deleted with its folder, or when a rescan finds the subfolder gone |
| Settings and identity (`settings.json`, `identity.json`, `login.json`, `flickrsync.lock`) | < 20 KB | (fixed) | Replaced in one step, never appended; the lock file is empty |
| Other computers' upload history (`peer_ledger` in `state.db`) | ~7 MB (150k fingerprints) | 300k rows (test); ~14 MB | One row per fingerprint: 20-byte SHA-1, line type, Flickr ID, computer, time (~45 bytes). Filled incrementally from the other computers' ledgers (only new lines; one byte position per file). A confirmed match is kept (it saves re-matching); "upload started" rows are dropped when the upload finishes or fails, or after 2 days; "upload finished" rows after 30 days, by when the library list holds the item with its fingerprint tag. This computer's own lines are never copied in. A new computer reading old ledgers skips lines already past those limits |
| Review decisions from every computer (`decisions` in `state.db`) | < 1 MB | ~10,000 rows (a few hundred typical) | One row per file fingerprint the user decided on, from any computer (including this one): the choice (same / upload / upload again), the Flickr ID, time and writer; the newest decision wins, ties to the larger computer ID. Filled incrementally from the decisions files; never pruned (it is the user's own record). Forgotten computers are one value in `state`: per computer the time, who chose and forgotten or undone, at most 200 (forgotten kept before undone, newer before older) |
| Local API: paired apps (`api_apps` in `state.db`) | < 1 KB | 20 apps | One row per paired app (name, version, SHA-256 of the token, permission bits, times); a revoked app's row is deleted. The table is made the first time the API is used (no format change). Pending pairing requests are held only in memory (at most 5, gone after 10 minutes or a restart) |
| Local API: upload requests (`api_requests`, `api_request_files` in `state.db`, format 8, decision #180) | ~1 MB at the limit | 20 apps × 50,000 waiting files (about 16 bytes a file in `api_request_files`; the files themselves are ordinary `files` rows) | One row per request that accepted a file (app, time, note up to 200 characters, count, the folder the files share) and one per accepted file (its place in the call, its file row, cancelled or not; a trigger clears the file row when the file leaves the index, by any route). A request's rows are dropped 7 days after nothing of it is waiting, checking or uploading (a Problem or a file in Review doesn't keep it), and in any case after 90 days; a requested file's own row is kept a year after it finished (so a lookup still answers for it), then removed with its folder entry, once a day. Revoking an app removes its rows. Waiting files are capped at 50,000 per app |
| Other computers' claims (`peer_claims` in `state.db`) | ~3.6 MB (measured at 100,000 rows) | 100,000 rows (test) | One row per file and other computer: 20-byte SHA-1, computer, its two times, released or not. Filled incrementally from their claim files (one position per file; an unchanged file isn't opened); a row is dropped 6 hours after it was last written (decision #160). Our own open claims (`own_claims`) are about 100 rows, each dropped when its claim ends |
| Old size results (`head_sizes` in `state.db`) | 0 | emptied once | No longer written (decision #228): emptied at the first start, the table left in place so the format doesn't change |
| The user's pause (`pause.json`, decision #273) | < 100 bytes | 1 file | Written by **Pause uploads**, removed by **Resume uploads**. Not in backups |
| Retry counts (`retry_unreadable`, `retry_lost` in `state.db`, decision #274) | < 1 KB | 500 files each (under 50 KB each) | An entry is dropped when its file uploads, is skipped or goes; the unreadable count also on a good read or a Problem, the lost count also on an ordinary Problem |
| Memory restarts (`memory-restarts.json`) | < 1 KB | 3 entries | The last three restart times with the MB at each; replaced in one step, never appended; entries older than 24 hours are ignored |
| Setup state (`setup.json`) | < 5 KB | (fixed) | Which path was chosen, the last Google Drive test (each check with its time), the last final check, the last health check and when **Start upload now** was pressed, the computer this one took over, and why the last try failed (300 characters). (The chosen Drive location is the `drive_location` setting; each step's state is worked out when asked, not stored.) Replaced in one step, never appended; echo tokens are never stored here |
| Dismissed drive suggestions (in `state.db`) | < 20 KB | 200 entries | Drive and folder of each **Dismiss**; the oldest is dropped (built in 9d-4c) |
| Folders' places on their drives (in `state.db`) | < 10 KB | One per folder | `folderrel:<folder>`, the path from the drive's root, plus `prefill:<folder>` until a first scan that used another computer's file list has finished; both go with the folder |
| Start-at-login state (`autostart.json`) | < 1 KB | (fixed) | Whether the app has started from the start-at-login entry since it was turned on, so Settings can say "On" instead of "On · from your next sign-in". Deleted whenever the entry is turned on or off |
| Drive space notes (`drive-space.json`) | < 2 KB | 1 file | The last Google Drive space check, when a write was last refused, and one total per day for 30 days; replaced in one step, never appended. Not in backups |
| Last good settings (`settings.last-good.json`) | < 20 KB | (fixed) | A copy of `settings.json` written at every save, replaced in one step, never appended. Not in backups (it is derived) |
| Take-over download (`takeover.zip`) | one Drive copy (under 100 MB) | 1 file | Between **Restore and restart** and the next start, which removes it, used or not (decision #173) |
| Recovery state (`recovery.json`) | < 2 KB | 1 file | Written only after a restore: what was done, and which catch-up steps are still to do. Deleted when the user closes the banner and nothing is left to do |
| Write-ahead logs | ~0–10 MB | 64 MB each | `journal_size_limit`, truncated when idle |
| Local backups | ~250 MB | 2 GB (setting) | Retention 8 recent / 7 daily / 4 weekly; library list only in the 2 newest daily; compressed; skipped when nothing changed |
| Log files | ~10 MB | 25 MB | Rotated: 5 files of 5 MB. INFO by default, so a quiet day writes little; `--debug` or `FLICKRSYNC_DEBUG=1` turns on more (not a setting) |
| Video support (`ffmpeg/ffmpeg.exe`, decision #267) | ~134 MB, plus the 171 MB download while it is being checked | 1 file | One pinned build, kept as `ffmpeg.exe` and its licence text only; the zip is removed after its checksum passes and a failed download is removed at once. A new build is a release with a new pin; the old file is replaced after the new one passes |
| Playable copy of a video (`tmp/video-view/`) | at most 1 GB | 1 file | One H.264 copy made for the Review player (`23-video-support.md`); a new one replaces it; removed when the player closes, after 1 hour, and at start-up |
| HEIC support (`venv`) | ~45 MB | (fixed) | Only `pillow` and `pillow-heif`; installed with `--no-cache-dir`, so pip keeps no download cache |
| `damaged/` | usually 0 | (see below) | Damaged files set aside during recovery are removed after 30 days; the newest set is always kept |
| Downloads | 0 when idle | (none kept) | Snapshots, drive file indexes and new-computer packages are read and then deleted; nothing is kept after it's imported |
| Temporary files | 0 | (none) | No temporary copies of photos or videos (HEIC is converted in memory); temporary names are used only while writing a file, then renamed. While a backup runs, a `~work-…` folder in `backups/` holds a scratch copy of the databases (about the size of `state.db`); it is removed at once and any leftover (`~` names) at start-up |
| App itself | ~2 MB | | Standard library only |
| **Total** | **~380 MB** | **~2.2 GB** | Most of it is local backups, which you can cap lower in Backups |

**In Google Drive** (the `FlickrSync` folder; shared by all computers)

| Folder | Typical | Limit | How it's kept in check |
|---|---|---|---|
| `shared/` | ~85 MB for 2 computers | grows ~20 MB a week | One compressed snapshot for everyone, rewritten only when the library changed; claims files deleted after 2 days; ledger months compressed after 3 months; heartbeats and settings replaced; drive lists compacted |
| `backups/` | ~50 MB per computer | 4 weekly per computer | Retention; no library list (the shared snapshot covers it); no copy when nothing changed |
| `export/` | 0 (~18 MB while a package waits) | 1 package per computer, compressed | Deleted after import or after 7 days |
| `drive-index/` | ~15 MB per external drive | 1 current copy per drive | Compressed; written only when the drive's files changed, at most daily; older copies deleted by their owners; removed when a drive's folders are removed on every computer |
| **Total, 2 computers** | **~230 MB** of files (see *Hidden space* below) | | Shown on the **Google Drive space** card |

**Hidden space (decision #77).** Google Drive for desktop keeps replaced versions and deleted files for up to 30 days (to be checked on the real Drive: see *Assumptions to verify*), and they may count toward the account's storage. The tables above count file sizes only. Worst case with the old daily rules was about 1.5 GB hidden for two computers and two drives (30 days of 6 to 10 MB snapshots, 12 MB deleted backups per computer and 15 MB drive indexes); the weekly rules cut that by about 7 times. The **Google Drive space** card reports the account's real free space (from the volume), so it stays right, and says its "FlickrSync's use" line counts files only. The footprint test includes a 30-day versions-and-Trash model.

**Rules for the code**
- **Everything that grows has a limit.** Any new table, file or folder needs a typical size, a limit and a way to stay under it (cap, retention, rollup or replacement), added to the tables above before it's built.
- **Never store what can be derived or fetched again** (URLs, labels, readable text, thumbnails). Review thumbnails are made in memory when shown, never saved.
- **Never copy photos or videos.** FlickrSync reads them in place.
- **Delete what's done.** Downloaded snapshots, indexes and packages are removed once imported. Old claims files, expired packages, old backups and old `damaged/` sets are removed by their owner on schedule.
- **Only touch your own files.** Clean-up removes only files FlickrSync created, and in Google Drive only this computer's own files (the one exception is deleting a new-computer package after importing it).

**Visible and checked**
- **Backups tab:** database sizes by table (as before), plus a short **On this computer** line: data folder total, with backups, databases, logs and HEIC support listed. The **Google Drive space** card shows the Drive side.
- **`run.py --footprint`** prints both tables with real figures. It replaces `--db-report` and includes the per-table database detail.
- **A footprint test** (marked *slow*) simulates a year of use at today's scale (daily scans, uploads, backups, a weekly re-read, two computers sharing a folder). It fails if the data folder goes over **600 MB** with default settings, if `FlickrSync/` in Google Drive goes over **250 MB per computer**, or if anything outside the tables above appears. It also checks that an unchanged library and unchanged drives cause no snapshot or index rewrites.

