# Status

**Where we stopped (2026-11-24).** Build steps 0 to 4 and 5a to 5d are committed, and so are the documentation of *efficiency pass 4* (decision #77, spec v1.6), **batch A** (`7411c77`) and **batch B** (`e244e4d`) and **batch C** (`646ba45`). **Efficiency batch C (committed) holds:** snapshots and drive file lists are written at most weekly; `cedarwoodcommon/power.py` and `Engine.heavy_ok()` / `Job(heavy=True)` hold heavy jobs on battery until they are 6 hours overdue; `tests/footprint.py` models the 30-day hidden Google Drive space (daily rules 1.86 GB, weekly 0.31 GB); the simulation seeds run in threads (12 seeds 133 s → 52 s). **753 quick tests pass** (19 new, in `tests/test_efficiency_c.py`).

**Code review fixes (decision #84), built, not committed:** 8 of 9 findings fixed (PNG/TIFF people-tag removal, start-up recovery, ledger lock, backups, engine hold); **958 quick tests pass.** The ninth (parallelism never left 2 without an error) is settled by decision #85: it probes up from 2 and backs off for an hour after a failed probe.

**Step 8a (decision #86) is built, not committed:** `flickrsync/setupcheck.py`, `shared.SetupEcho`, `Matcher.dry_run`; **1,031 quick tests pass.** Next: 8b `autostart.py`.

**Step 8 (decision #83) is planned and approved:** 8a `setupcheck.py`, 8b `autostart.py`, 8c start-up files and `__main__`, 8d `services.py` wiring, 8e end-to-end test; a review stop after each.

**Step 7 (decision #82) is built and committed (`d6fdb47`):** `flickrsync/stats.py` now holds `ActivityClock` (books the engine's ticks into `activity_hours`, gaps as off time, written every 5 minutes) and `Estimator.estimate(now, online_folders, cap_kbs=, allowance_per_hour=)`, which returns an `Estimate`: state (ready / estimating / nothing left), wall-clock time, finish time, range, left to check, expected uploads, speed, running time, drives not plugged in, Review count and the last 5 upload days. `tests/test_stats.py` has 51 tests; **939 quick tests pass**; a full-scale database answers well under a second. **Not wired (steps 8 and 9):** the engine's 5-minute job and `ActivityClock` ticks, `finish_t` in the heartbeat, the endpoint and the Overview card.

**Step 6c (decision #81) is committed (`6fd64ae`):** `flickrsync/drivebackup.py` (weekly Google Drive copy of the newest local backup without `catalog.db` or `login.json`, 4 kept, skipped when unchanged, waits on battery and when Drive is almost full), `flickrsync/drivespace.py` (account and FlickrSync use from the volume and listings, levels OK / Getting low / Almost full / Full, `drive-space.json`), `flickrsync/footprint.py` (report against the Storage table), and `recovery.startup(drive_folder=...)` falling back to the Drive copy (banner: connect Flickr again). `tests/test_drivebackup.py` (33) and `tests/test_footprint.py` (2; 70 days at full scale with `FLICKRSYNC_SLOW_TESTS=1`); **888 quick tests pass**. **Not wired (steps 8 and 9):** the engine jobs, `drive_folder` into `startup`, `blocks_package` and `blocks_uploads`, the Backups tab's Drive card, "Restore this computer from a backup", `run.py --footprint`. **Step 6 is then complete;** next is step 7 (`stats.py`).

**Step 6b (decision #80) is committed (`e45f2e3`):** `flickrsync/recovery.py` checks the files at start-up (`quick_check`, parsing), sets damaged ones aside in `damaged/<time>/` (all or nothing), and restores them (settings from `settings.last-good.json`, the rest from the newest backup that verifies; the catalog from a snapshot, a backup or Flickr). `Recovery.catch_up` / `finish` import the snapshot, mark every folder for a full rescan and replay this computer's own ledger twice (before and after the rescan); `restore_backup` / `restore_cli` restore on request. `Settings.save` now writes the last-good copy. `tests/test_recovery.py` has 43 tests; **853 quick tests pass**. **Not wired (steps 8 and 9):** `startup` before `Database`, `catch_up`/`finish` and `pause_reason` in the engine, the banner and Restore button, `run.py --restore`.

**Step 6a (decision #79) is committed (`219f3f5`):** `flickrsync/backup.py` makes, checks, thins and test-restores local backups (zip of `state.db` by online backup, `catalog.db` daily, settings files, `backup.json`); skipping uses `PRAGMA data_version`; `before_migrate` is ready for `Database`. `tests/test_backup.py` has 28 tests. **Not wired (steps 8 and 9):** the engine job (call `run_scheduled` with `heavy_ok`), the shutdown backup, `Backups.close()` before any restore replaces the database, `clean_temp()` at start-up, and the Backups tab. **5e (memory watch, self-restart request, soak test) is committed (`47d07e0`, decision #78):** `cedarwoodcommon/memory.py` (process and free memory), `flickrsync/memwatch.py` (400 MB for 10 minutes, 1-hour cool-down, three restarts in 24 hours is a Problem; history in `memory-restarts.json`), the engine's `memory` job with `restart_ready` / `on_restart`, and `tests/test_soak.py`. **782 quick tests pass** (23 new); the slow soak (3,000 uploads) passed in 261 s with about 10 KB of drift. **Not wired (steps 8 and 9):** re-launching the process after `restart_ready`, and the HEIC "1 GB free" rule using `free_bytes()`.

**Efficiency batch D is built and committed, waiting for review:** the local API's pure limiters (`split_unknown`, `LookupCache`, `ConcurrencyGate`, `OneWaiter`, the 50-per-second rate constant) in `cedarwoodcommon/localapi.py`; spec v1.6 needed no change. **759 quick tests pass** (6 new, in `tests/test_localapi.py`). The server (step 9) must wire them, following the review answers recorded in PLAN.md step 9 and decision #77.

**Batch C: for the user's review.** (1) **Settled:** a drive file list is written once more on unplug whenever anything changed (plan wording fixed to match the code). (2) The jobs don't set `heavy=True` yet; that happens when steps 8 and 9 add them. (3) The Google Drive backup cadence is only in the plan until `backup.py` (step 6).

**Batch B review notes (answered; for the user's final look).** The five review questions and what was found:
1. **Can two computers upload the same file?** The winner rule is unchanged (earliest `(time, computer ID)`), but the claim lines now come from the `peer_claims` table. Protections: lines and file positions are saved in one transaction; a half-synced last line doesn't advance the position; the first-64-bytes checksum catches a replaced file; a randomized test compares the table with the old file scan through interleaved appends, prunes, pauses and time jumps (it fails with the old 12-hour prune). `start` lines are still written and flushed before any upload.
2. **Can a `done` line come before its `start`?** No, for the same file (`start` is synchronous, `done` is queued after, one lock). Harmless: batch timestamps needn't increase; a batch spanning two month files can write duplicate lines (idempotent); the 500-line cap drops the oldest queued line (as before).
3. **Shared folder unreachable?** The next upload doesn't start; running uploads finish and queue their lines. **Fixed 24 Nov:** an outage is now logged once at INFO, and so is the recovery.
4. **Losing queued `done` lines (crash)?** Only the `done` record (Flickr ID) of the last few uploads plus the 10-second window; the computer's own `state.db` is right and a peer's "started" row blocks duplicates for 2 days. **Open for the user:** until steps 8–9 wire the 10-second flush job and the shutdown flush, the last `done` of a session waits for the next upload.
5. **Is the 24-hour prune right?** **Fixed 24 Nov:** every claim line is now stored when read (no floor), so no line a waiting claim could need is skipped for good; `Claims.prune(now, oldest_own)` keeps what the oldest waiting claim still needs, and the uploader now calls it hourly from `settle`, so the table can't grow without a prune job.

**Next, in order:**
1. *(Done 24 Nov: the user confirmed the weekly Google Drive backup copy, decision #77.)*
2. The user reviews batch D (built and committed).
3. *(5e committed as `47d07e0`.)* **Step 6 is committed (6a `219f3f5`, 6b `e45f2e3`, 6c `6fd64ae`). Step 7 (time estimate) is committed (`d6fdb47`).** Step 8 is planned (decision #83); 8a is next.
4. Still open: review finding 9 (real Flickr error codes), and the read-only Google Drive check under *Assumptions to verify*. Not yet wired (steps 8 and 9): the `allowed` hook for `LocalApps`, `heavy_ok()`, `log.setup`, the engine's 10-second `flush_ledger(force=False)` job and shutdown `flush_ledger()`,  and building `Claims` with the database.

*Earlier headline:* **As of 2026-11-23: build steps 0 to 4 are done and committed. Step 5 (the engine) is in progress: 5a (people-tag removal), 5b (the single-upload pipeline, with crash recovery), 5c (parallel uploads, speed cap, statistics) and 5d (engine threads and scheduling) are built and committed. 5e is next. 690 quick tests pass.**

## Build progress

Step 0 is done in four parts, each followed by a review stop:

- **0a: done (reviewed).** Layout, `spec/v1/`, `cedarwoodcommon/files.py`, contract tests.
  - **Layout:** `cedarwoodcommon/`, `flickrcommon/`, `flickrsync/` (empty packages so far), `tests/` and `tests/contract/`, a `VERSION` file (`0.1.0`), `.gitignore`, and `.gitattributes`. The `.gitattributes` keeps the sample files byte-exact, because this repo has `core.autocrlf=true`.
  - **`spec/v1/FOR-OTHER-APPS.md`:** a copy of `docs/FOR-OTHER-APPS.md`. A test fails if the two differ, so change both together.
  - **`spec/v1/schemas/`:** JSON Schemas for the heartbeat, ledger, decisions, `app.json`, `deleted`, `edited`, `moved`, `deleted-local`, `status.json` and every local API message (`api.schema.json`), plus shared definitions in `common.schema.json`. Also the three SQLite formats as `.sql` (snapshot, `fingerprints.db`, drive index); a test checks they match the spec text word for word.
  - **`spec/v1/samples/`:** sample files with a `MANIFEST.json` that says what a correct reader gets from each. They include awkward cases: a partial last line, non-JSON lines, unknown fields, an unknown `e`, a `v:2` line, non-ASCII paths, and `[Conflict]` and `(1)` copies.
  - **`cedarwoodcommon/files.py`:**
    - atomic writes: temporary `~name.xxxx.tmp`, fsync, rename, retried while Windows briefly locks the target
    - `write_json_if_changed`, for heartbeats
    - `append_jsonl`, which isolates a line cut short by a crash
    - incremental readers (`iter_jsonl`, `JsonlCursor`) that keep only a byte position. They also follow the position across gzipped month files, wait on partial last lines, skip bad or newer-version lines with counts, tolerate a BOM and CRLF, and report a file locked by another program instead of failing.
    - `list_files`, which applies the ignore rules
    - `read_json`, with statuses: ok, missing, invalid, newer, unreadable
    - gzip/gunzip, the date-taken and SHA-1 encodings, and `utc_month`
  - **`tests/schemacheck.py`:** a test-only JSON Schema checker, because only the standard library is allowed. It refuses any keyword it doesn't support. Tests also make sure broken samples fail it.
- **0b: done (reviewed, committed as "Build 0b").** The rest of `cedarwoodcommon`. 127 quick tests passed at that point.
  - **`apps.py`:**
    - `app.json` writing and discovery; an `app.json` that names a different app than its folder is ignored
    - `StatusPublisher`: writes `status.json` on change, at most once a minute, and refreshes it every minute only while busy
    - `DriveTurns`: waits up to 30 minutes for another app busy with a removable drive; a status older than 2 minutes counts as idle
    - stream file names (`moved[-YYYY-MM].jsonl[.gz]`, optional instances)
    - checked parsing of `moved` / `deleted-local` lines; paths with `..`, `\` or a leading `/` are refused
    - `FingerprintLookup`: opens the other app's `fingerprints.db` read-only and trusts a row only on an exact size and mtime match; a missing, damaged or newer-format database just means "not known"
  - **`volumes.py`:**
    - **Windows:** volume serial `XXXX-XXXX`, label and file system. Removable means a removable drive type, or a disk on a USB, FireWire or SD bus, because USB hard drives say "fixed".
    - **macOS:** `diskutil info -plist`.
    - **Linux:** `/proc/self/mountinfo`, `/dev/disk/by-uuid` and `by-label`, `/sys/class/block`.
    - Also `is_fat` (FAT drives always get full rescans) and `path_on_volume`.
    - Tested for real on Windows; the macOS and Linux parts with made-up system output.
  - **`metadata.py`:**
    - header-only readers for JPEG and TIFF (EXIF DateTimeOriginal, else DateTimeDigitized; orientation), PNG, GIF, HEIC (primary item's `ispe`/`irot` and its EXIF item) and MP4/MOV (`mvhd` creation time, the video track's `tkhd` size and rotation, `moov` at either end)
    - the type comes from the file's first bytes, not its extension
    - every read has a byte budget (4 MB at most), and damaged files give partial results, never exceptions
    - tests build every format byte by byte, including truncated and corrupt files and a 6 MB `mdat` that's never read
  - **`localapi.py`:**
    - request checks: Host must be this computer on the right port; the custom header is required; any `Origin` is refused; POSTs must be JSON
    - pairing in memory only: at most 5 waiting, 10-minute expiry, the token handed out once, `denied` and `expired` per spec v1.4
    - paired apps in an `api_apps` table holding only SHA-256 token hashes, at most 20 apps, `last_used_t` written at most hourly
    - permission bits; token-bucket rate limits with a fixed number of keys
  - **Contract tests** also check what these modules write and answer (`app.json`, `status.json`, pairing replies, errors) against the schemas.
  - **Bug found and fixed:** a damaged `fingerprints.db` was left open, which on Windows locks it against the other app.
- **0c: done (reviewed, committed as "Build 0c").** `flickrcommon`. 192 quick tests passed at that point.
  - **`exchange.py`:**
    - checked readers and writers for ledger lines, decisions (including v1.4's `forget`), heartbeats, and other apps' `deleted` and `edited` lines
    - writers refuse a line that breaks the spec, or that belongs to another computer
    - readers refuse a line whose `computer` differs from the folder or file it's in, and drop a wrong optional field in a `deleted` line without losing the line
    - `FolderReader` / `LedgerReader` / `DecisionReader`: incremental across many files, one byte position per file, carried over when a month file is gzipped
    - the snapshot: built in a local work folder from streamed rows, compressed straight into a temporary file, then renamed; opened from a local copy, read-only, and the copy deleted afterwards; `newest_snapshot` by `meta.written_t`, skipping damaged ones and other accounts; a newer major format raises instead of quietly using an older snapshot
  - **`flickrclient.py`:**
    - the allowlist is required, has no default and is checked before anything is built or sent (an upload that isn't allowed doesn't even read the file); `UPLOAD` is a separate entry, not a method name
    - OAuth 1.0a signing (checked against a published worked example) and the three login steps; the app passes the permission level
    - persistent keep-alive connections per host, `Accept-Encoding: gzip`, and caps on reply size (16 MB for API replies, 64 KB for upload and login replies, gzip bombs included)
    - HTTP 429: no API request is sent until `Retry-After` or the back-off (1 minute, doubling to 1 hour) has passed; a success resets it
    - reads retried twice on network and server errors; POSTs and uploads never retried by the client
    - streaming multipart uploads in 64 KB pieces, with progress; the item ID from Flickr's XML reply
    - HEAD size checks only to `*.staticflickr.com` over HTTPS, at most 10 a second; not counted as API calls
    - tested against a fake HTTP server on `127.0.0.1`; nothing talks to Flickr
  - **`match.py`:** the rules table from PLAN.md as pure functions: exact, strong, HEIC, video (±26 h, compatible dimensions), size check (asks the caller for at most 6 sizes), tombstones (library items first, so the kept copy of a deleted duplicate wins), aliases, Review otherwise. Also `local_twins` for HEIC/JPG pairs.
  - **Contract tests** check the ledger, decision and heartbeat output against the schemas, that the snapshot tables equal `snapshot.sql` column for column, and that the readers get exactly the manifest's counts from every sample.
- **0d: done (reviewed, committed as "Build 0d").** 204 quick tests passed at that point.
  - **`tests/codescan.py`**, a test-only set of source checks, each with its own tests on deliberately bad code (`tests/test_codescan.py`), so a check can't pass by finding nothing.
  - **Safety scan** (`tests/test_safety.py`) over `cedarwoodcommon/`, `flickrcommon/`, `flickrsync/` and `run.py`:
    - no Flickr method names at all in the shared packages; in FlickrSync only `flickr.test.login` and `flickr.people.getPhotos`
    - catches names written whole, without the `flickr.` prefix, glued from pieces (`"flickr.photos." + verb`, f-strings), and in comments and docstrings
    - the replace endpoint appears nowhere; only `flickrcommon/flickrclient.py` may name the upload endpoint
  - **Dependency direction:** `cedarwoodcommon` imports only the standard library; `flickrcommon` adds `cedarwoodcommon`; `flickrsync` adds both, plus Pillow and pillow-heif only inside functions. `importlib.import_module` and `__import__` count too. A second test imports every module of each package in a fresh Python and checks nothing above it got loaded.
  - **Python 3.10:** every file in the packages and the tests must parse as 3.10, and must not use standard-library names added later (`datetime.UTC`, `tomllib`, `typing.Self`, `itertools.batched` and others). This catches most problems without a 3.10 install; running the tests on a real 3.10 is still worth doing once.
  - **Contract coverage for step 0:** everything the packages write (`app.json`, `status.json`, pairing replies, errors, ledger, decisions, heartbeats, snapshots) is checked against the schemas, and every sample file is read back with the manifest's counts. The local API's other replies (lookup, uploads, changes) are written by FlickrSync's server in step 9 and get their contract tests then.

Step 1 is done in four parts, each followed by a review stop (decision #54):

- **1a: done (reviewed, committed as "Build 1a" and "Build 1a uncertain option").** `flickrsync/config.py`. 221 quick tests passed at that point.
  - **Data folder:** `%APPDATA%\FlickrSync`, `~/Library/Application Support/FlickrSync` or `~/.config/flickrsync`. `FLICKRSYNC_DATA` overrides it (tests use this). It's refused if it points inside the code folder.
  - **`settings.json`:** 14 shared settings (privacy, tags, upload order, photo/video types and size limits, uncertain matches, people tags, claim wait, re-read interval, backup interval, cap and Drive copy) and 7 for this computer (name, Google Drive location, speed cap, uploads at the same time, rescan intervals, start at login). Each shared change records its time and computer; `adopt` takes another computer's change only if it's newer (equal times: the larger computer ID wins). Invalid values in the file fall back to the default and are reported; unknown keys from a newer version are kept; a newer major file format stops start-up.
  - **`identity.json`:** a random 6-character computer ID and a 16-character hash of this machine's ID (Windows MachineGuid, macOS hardware UUID, Linux `machine-id`). A data folder copied to another machine is flagged as moved and isn't rewritten until the user makes it a new computer.
  - **`login.json`:** API key, secret and token; never in the object's printed form; only the owner may read it on macOS and Linux. Its key fingerprint (an 8-character hash) is for heartbeats.
  - **Single-instance lock** on `flickrsync.lock`, released by the operating system if FlickrSync crashes.
  - **Uncertain matches (user's choice, decision #56):** **Hold in Review** (default) or **Skip as a possible match**. Either way they're never uploaded automatically. Spec v1.5 adds the matching lookup reason. The matcher (step 3) and the Skipped tab (step 9) will use it.
- **1b: done (reviewed, committed as "Build 1b").** `flickrsync/db.py`. 240 quick tests passed at that point.
  - **`state.db`:** `folders`, `dirs`, `files` (subfolder + name), `review` (candidates packed 8 bytes each), `skip_archive`, `events`, `state`, `upload_stats`, `upload_days`, `activity_hours`, and the local API's `api_apps`. **`catalog.db`:** exactly the snapshot's four tables (checked column for column against `snapshot.sql`) plus the matching indexes. It's attached as `cat`.
  - **Codes with their labels in code:** file status (the "still to do" ones are 0–4, so one partial index covers the queue), skip reason (including **Possible match on Flickr**), match method, kind, format, event level, folder mode, why a file is in Review.
  - **Files on disk:** incremental vacuum and write-ahead logging set at creation, a 64 MB WAL limit, an `application_id` so a foreign database is refused, one connection per thread.
  - **Versions:** each file has its format number. Migrations only move forward, each in its own transaction (a failed one rolls back), and only after the `before_migrate` hook has made a backup; an older FlickrSync refuses a migrated database with `NewerDatabase`.
  - **Never in Google Drive:** refused inside the chosen Drive location or on a path with a Google Drive folder name, before anything is created.
  - **Size budget at today's scale** (200k library items, 150k files in 20k subfolders, 40k archived skips, 14 days of statistics; built in about 3 s): **`state.db` 20.9 MB** (budget 45, plan's estimate ~32) and **`catalog.db` 20.9 MB** (budget 35, estimate ~25).
  - **Query plans:** 23 queries the app depends on (catalog and tombstone lookups by date, title and fingerprint; the upload queue in date order; the Skipped tab by reason and time; folder scans) must use their indexes, with no full table scans and no extra sorting. A check makes sure the scan detector itself fires.
  - **Bug found and fixed:** a database that failed to open (for example, too new) was left open, which on Windows locks the files.
- **1c: done.** Running totals and housekeeping, in `flickrsync/db.py`. **250 quick tests pass on Windows (Python 3.14.10)**; 1 is skipped there because it needs Linux symlinks.
  - **Running totals:** a small `totals` table (folder × status × skip reason: number of files and bytes), added to PLAN.md's Storage table first. Three triggers update it in the same transaction as every insert, delete, or change of a file's status, reason, size or subfolder, so a rolled-back change leaves it alone. The dashboard's counts and each folder's progress come from it without counting files.
  - **Nightly rebuild** recounts from the file index, reports whether the kept totals were already right, and drops rows that reached zero. Tests: 3,000 random inserts, updates, moves and deletes always match a recount; deliberate drift is found and fixed; at full scale (150k files) the totals match too. The triggers add about 1.5 s to inserting 150k files.
  - **Idle housekeeping:** free pages returned to the disk, write-ahead logs folded in and truncated, and a full `VACUUM` when over 20% of a file is free, only when idle and on power.
  - **Nightly housekeeping:** totals rebuild; raw upload statistics older than 14 days rolled into one row per local day and kind (sums kept exactly, merged if a day is rolled twice), daily rows kept a year; activity hours kept 90 days; events capped at the newest 2,000; `PRAGMA optimize`.
  - When these run is the engine's job (step 5); 1c provides the functions.
- **1d: done (reviewed).** `flickrsync/scanner.py`. **278 quick tests pass on Windows (Python 3.14.10)**; 2 are skipped there (Linux symlinks, and the slow tests).
  - **Quick rescan:** known subfolders are checked by modification time, page by page from the database; only changed ones are listed, and new subfolders are listed in full. **Full rescan:** everything is listed; folders no longer there are removed. FAT drives, a first scan and "Full rescan" always go full.
  - **Files:** only photos, videos and camera RAW are recorded. New files start as "waiting to be checked"; RAW, empty and too-large files go straight to Skipped. A file whose size or time changed is reset for re-checking. Files under 2 minutes old wait, and their folder is listed again next time.
  - **Safety for unplugged drives:** a folder that doesn't answer, or a populated folder that lists as empty, changes nothing. Folder links (symlinks and Windows junctions) aren't followed.
  - **Removal:** files that disappeared leave the index; skipped ones move to `skip_archive` first. `add_folder` refuses nested and repeated folders; `remove_folder` keeps the skip log.
  - `apply_size_limits` re-applies changed size settings. A scan can be stopped between subfolders.
  - Not in the scanner: dates and fingerprints (step 3 and the uploader), and *when* scans run (the engine, step 5).
- **Step 1 is complete.**

Step 2 (one part, then a review stop):

- **2: done (reviewed, committed as "Build 2").** `flickrsync/flickr.py`, on top of `flickrcommon.flickrclient` (which already had the allowlist mechanism, 429 back-off, streaming upload and HEAD checks from 0c). **286 quick tests pass on Windows (Python 3.14.10).**
  - **Allowlist:** exactly `flickr.test.login`, `flickr.people.getPhotos` and upload. Anything else, including delete, set-meta, album and replace names, is refused before a request is built (tested; nothing reaches the fake server).
  - **Login:** asks for `write`; a grant of any other level is refused.
  - **Library reads:** `get_photos_page` (500 per page, optional upload-date window, the extras the catalog needs, plain-typed items) and `test_login`.
  - **Uploads:** `upload_params` builds the privacy flags, the user's tags and the two machine tags (`flickrsync:sha1`, `flickrsync:by`); `upload` streams from an open file.
  - The safety scan already covers `flickrsync/` and passes with the new file.

Step 3 (in parts, each followed by a review stop):

- **3a: done (committed as "Build 3a: the catalog").** `flickrsync/catalog.py`: windowed first read, weekly re-read, tombstones, aliases, candidate lookups. Decision #60.
- **3b: done (committed as "Build 3b: the HEIC converter").** `flickrsync/heic.py`: HEIC→JPEG in memory (quality 95, EXIF date and colour profile kept, orientation reset), Review thumbnails, imports Pillow only on first use, no temporary files, pictures over 150 megapixels refused. `HeicUnavailable` (not installed) is separate from `HeicError` (damaged file). **353 quick tests pass** (the whole suite, after 3c). pillow 13.0 and pillow-heif 1.8.1 are now installed on this machine, and all 8 HEIC tests pass here for real (none skipped). On a Python without them the 6 conversion tests skip. Decision #61.
- **3c: done (committed as "Build 3c: the matcher", then "Matcher: always keep the HEIC...", both pushed), waiting for review.** `flickrsync/matcher.py`: checks waiting files once the catalog is ready. Reads headers (type, date, dimensions), finds candidates, applies `flickrcommon.match`, looks up sizes on the image server only when needed. Outcomes: skipped as already on Flickr or deleted on Flickr, skipped as a local HEIC/JPG twin (the HEIC is always kept, decision #62), Review (or *Possible match* with the skip setting), or queued. Files it can't check now (unplugged drive, network trouble) stay waiting. Also the user's Review decisions and moving files when the uncertain setting changes. Another computer's ledger is a hook until step 4. **353 quick tests pass.** Decision #62.

Step 4 (in parts, each followed by a review stop):

- **4a: built, waiting for review.** `flickrsync/budget.py`: rolling-hour call counter (60 one-minute buckets, fixed memory) and the shared allowance for n computers (fair share, idle reserve, spare split among busy computers, departed computers' calls still counted, start-up and unreachable cases, the >10 computers warning). `flickrsync/shared.py`: the heartbeat (written on change at most once a minute, otherwise every 4 minutes) with the clone, API-key and duplicate-name checks; claims (write, streaming resolution, own-file clean-up); shared settings (publish, adopt newest). **400 quick tests pass.** Decision #63.
- **4a also gained (approved): claims expire after 6 hours, and `peer_ledger`** (other computers' upload history in `state.db`, format 2) with `shared.PeerLedger`, which is the matcher's `peer_check`. 412 quick tests pass. Decision #64.
- **4b: built, waiting for review.** `flickrsync/otherapps.py`: reads the apps in `CedarwoodApps/` (`deleted` and `edited` lines, instance, month and gzipped files) every 15 minutes, once the library has been read; deletions become tombstones, edits become aliases; per-app report (version, counts, bad lines, problem, dashboard links); copies the spec to `shared/`; writes FlickrSync's own `app.json` and `status.json` in `CedarwoodApps-local/FlickrSync/`. **434 quick tests pass.** Decision #65.
- **4c: built and committed, waiting for review.** `otherapps.LocalApps`: applies `moved` (record carried to the new path only when size and modified time agree, nothing re-read) and `deleted-local` (only if the file is really gone; Activity event), looks up fingerprints in other apps' `fingerprints.db` (released when hashing pauses), drive turns, per-app report, "files added since completion". `shared.Decisions`: Review decisions from every computer in a new `decisions` table (state.db **format 3**), newest wins, applied to waiting files and, through the matcher's new `decision_check` hook, to files checked later; forgotten computers. **465 quick tests pass.** Decision #66.
- **4d: built, waiting for review.** `flickrsync/snapshots.py` and `Catalog.import_snapshot`: one shared snapshot (written only if none is under 24 h old and our library changed; the newest is merged into every computer; a newer full read tombstones what it no longer lists, with a suspicious-size guard; an older snapshot never revives a deleted item; our own is deleted once another's is newer). `flickrsync/drives.py`: known drives (`drives/<id>.jsonl`, compacted when over half outdated, suggestions for other computers), drive file lists (written only on change, at most daily plus at unplug, one current copy per drive), and prefilling a never-scanned folder from one. Fix: other apps' tombstones are now `app:<name>`. **499 quick tests pass.** Decision #67.
- **4e: built and committed, waiting for review.** `flickrsync/transfer.py`: the one-time package (a gzip'd tar laid out like `shared/`, with a manifest and sizes; fresh snapshot, all ledgers, decisions, shared settings), one `Importer` for both the package and the shared folder, Bring-over (library and history always; decisions and settings optional), settings preview, account check, verified import then delete and `package_imported`, 7-day expiry, delete. `tests/simnet.py` and `tests/test_simulation.py`: 5 simulated computers with sync delays and half-arrived files (history, decisions, settings, claims, budget, snapshots, joining). **529 quick tests pass** (simulation also with 12 seeds). Decision #68. This finishes step 4 once you've reviewed it.
- **Step 5 is planned in five parts (decision #69):** 5a `strip.py`, 5b single-upload pipeline, 5c parallel uploads and statistics, 5d engine threads, 5e memory watch and soak test.
- **5a: built and committed, waiting for review.** `flickrsync/strip.py`: `open_for_upload(path, remove_people)` gives a file-like object with the exact `size` to send. For a JPEG (found by its first bytes) only the header is read; the XMP is cleaned in memory (face regions, `MP:RegionInfo`, `PersonInImage`, `apple-fi:Faces`, `People|` keyword branches, and plain keyword copies of region or branch names) and the image data streams from disk unchanged. XMP that can't be parsed safely (bad XML, DOCTYPE or entity, over-size) is dropped whole; extended XMP is always dropped; XMP with no people data keeps its exact bytes; EXIF and other segments are kept. A header that can't be read raises `StripError`. Other file types are sent as they are. Not covered: IPTC keywords in a Photoshop (APP13) segment and data after the end of the image. 550 quick tests pass (21 new). Decision #70.
- **5b: built and committed, waiting for review.** `flickrsync/uploader.py`: the single-upload pipeline with no threads. `claim_next` (fingerprint, local-copy check, `Matcher.recheck`, claim, at most 100 claimed ahead), `settle` (resolve after the claim wait, renew claims over 5 hours old, at most 50 ready), `upload_next` (checks, API allowance wait, ledger start, strip or HEIC, upload, ledger done). Failures: network, 5xx and 429 retry with back-off (60 s doubling to 1 h, or Flickr's `Retry-After`); Flickr's rejections become Problems with its message; upload limit or login rejected pauses uploads until `clear_block`; a vanished file leaves quietly; a changed file goes back to be checked. New: `Matcher.recheck`, event code `UPLOAD_PROBLEM`. 584 quick tests pass (34 new). Decision #71. **Not in 5b:** statistics, parallelism and the speed cap (5c); the threads and when each method runs (5d).
- **5b follow-up, crash recovery: built and committed, waiting for review.** `Uploader.recover_interrupted(now, refresh)` settles files left *Uploading*: our own ledger's `done` line, then the catalog's fingerprint tag after a refresh (ours: marked uploaded and the missing `done` line written; another computer's: skipped as on Flickr), then, 30 minutes after the upload began and only if the library was read, back to the queue with a `fail` "interrupted" line; if the library can't be read for 6 hours, a Problem with `resolve_interrupted` (**It's on Flickr** / **Upload again**). An upload running now is never treated as interrupted. 595 quick tests pass (11 new). Decision #72. The engine (5d) calls it at start-up and every few minutes while any remain; step 6 adds the start-up recovery from a backup, which uses the same function.
- **5c: built and committed, waiting for review.** `flickrsync/parallel.py` (`Parallelism`: automatic 2 to 4 judged every 10 minutes, step down, 429 or error to 1 for 30 minutes, cap holds it at 1, a fixed setting kept; a file over 20 MB alone, at most 2 from removable drives, HEIC one at a time; `SpeedLimiter` and `Throttled` for the shared speed cap), `flickrsync/stats.py` (one `upload_stats` row per processed file), and the uploader made thread-safe: `upload_next` can run on several threads, takes the next ready file the limits allow (new result `limited`), records times (hash, check, bytes sent, Flickr's wait) and the cap. The matcher records a row for files it skips. 628 quick tests pass (33 new, including threaded runs). Decision #73. **Not in 5c:** the threads and when each method runs (5d); the time estimate that reads the rows (step 7).
- **5d: built and committed (decision #74).** `flickrsync/engine.py`: `Engine` with four group threads (`watcher`, `catalog`, `shared`, `uploader`) and up to 4 upload workers, one loop each; `Job` (interval or a setting's function, a ready gate, `pausable`, `AGAIN` for "more to do now"); failures back off 60 s doubling to 1 h and three in a row become a Problem (`problems()`); `set_pause` / `pause_reason`; `wake`, `make_due`, `start`, `stop` (a running upload finishes); an injectable clock and `tick(group)` for tests. `hash_review()` fingerprints files in Review. Also `Database.close_thread()` and event code `JOB_PROBLEM`. **669 quick tests pass** (41 new). A code review found 7 small issues, all fixed: a failing upload worker is now logged once and becomes one Problem; "retry now" clears a job's Problem; clearing a pause wakes every thread; times are read again after each job; a broken ready-gate counts as a failure; `hash_review` takes an `allowed(root)` hook (so removable drives can sleep) and counts only rows it changed. **Not in 5d:** the real job list. The engine runs whatever jobs it is given; building them from the real modules (scans, `Catalog.refresh`, `Matcher.check_pending`, `Uploader.claim_next` / `settle` / `recover_interrupted`, the polls, `Decisions.apply_to_files` after hashing) is the start-up wiring that goes with step 8/9, where the settings, the Flickr client and the shared folder all exist.
- **Efficiency batches A to D (decision #77), planned, before 5e:** A (other-apps read gates, chunked applies, `head_sizes`, logging, wake staggering), B (`peer_claims`, batched ledger writes, `state.db` format 5, Drive-traffic simulator), C (weekly Drive cadences, `heavy_ok()`, faster simulation tests), D (spec v1.6 follow-through and the local API's pure limiters). Each ends with a review stop.
- **Next (not started):**
  - **5e:** propose a plan (memory watch, self-restart, soak test; PLAN.md → *Memory*) and wait for the user's go.
  - **Finding 9** (the real Flickr error codes for "login rejected", needs the live service; see *Code review findings* below), and plan 5e (memory watch, self-restart, soak test).
  - **For the engine (step 5):** hash files that are in Review so decisions can find them; call `Decisions.poll`, `PeerLedger.poll`, `RemoteApps.poll` and `LocalApps.poll` on their intervals; `LocalApps.release()` when hashing pauses.

**Running the tests on Windows:** `python -m unittest discover -s tests` from the repository folder. Python was installed with winget for the current user; open a new terminal so it's on PATH, or use `%LOCALAPPDATA%\Programs\Python\Python314\python.exe`. The code avoids anything newer than Python 3.10, but it has only been run on 3.14 so far.

## Code review findings (23 Nov 2026, whole code base)

A `/code-review high` found 10 issues; one is still open (9). **Fixed (9), with tests; 690 quick tests pass (decisions #75 and #76):** 7 (a tombstone also matches on its earlier alias dates and titles), 1 (an error after the last byte is no longer retried), 2 (a file a worker has taken can't be settled into the ready list again), 3 (candidate lookup keeps fingerprint hits first and only same-kind items by date), 4 (`prefill` classifies with this computer's limits), 5 (`settings.json` that can't be read now raises; a damaged one is kept as `settings.json.damaged`), 6 (an uploaded twin counts; state.db **format 4**), 8 (`zlib.error` in snapshots and drive lists), 10 (the photo and video switches work; new skip reason).

**Still open:**
- **9. `flickrsync/uploader.py:56`:** the `_LOGIN` error codes (7 to 10, 95, 99) are unverified, and a wrong one pauses all uploads for one file's rejection; code 0 from an unparseable reply counts as transient and retries forever. **Needs the real Flickr error codes** (on the check list).

## Spec changes during the build

- **v1.4 (21 Nov 2026), approved by the user:** `forget_computer` decision lines name the hidden computer in a new `forget` field, because `computer` is always the writer. Pairing polls can also answer `denied` and `expired`. Decision #50.
- **v1.5 (21 Nov 2026), from the user's request for a second uncertain-match choice:** a lookup can answer `skipped` with reason `possible_match` and the candidates in `flickr_ids`. Decision #56.
- Noticed, not changed: the spec's example times (e.g. `1763740800`) are in November **2025**, not 2026. This is harmless, and the samples follow the spec's numbers, so the sample month files are named `2025-11`.

## Found on the real machine

- **Google Drive for desktop's `G:` reports its file system as FAT32** (volume ID `1983-1116`, label "Google Drive"). So a watched folder inside Google Drive would always get full rescans, never quick ones. Worth remembering if the user ever watches a folder there.
- WSL Debian on this machine has no Python, so the Linux-only test hasn't run yet.

## Done (planning)

- Full specification: `docs/PLAN.md`
- Decision log: `docs/DECISIONS.md`
- Dashboard mockup, nine screens: `docs/mockup/` (see `MOCKUP.md`); live private canvas https://claude.ai/artifact/KaQJakKfK2kR4XeTwUF3z3
- User manual (private doc): https://claude.ai/artifact/EbbmNzDArivLriVREy6Xij

Some draft code was written early in the first session, before the plan existed. The user asked to start over with a plan first, so that draft was discarded and **isn't part of this kit**. Start the build from scratch, following `PLAN.md`.

## Next steps (build order from PLAN.md)

0. *(done)* Repository layout, `spec/v1/` schemas and samples, `cedarwoodcommon` (files, apps, volumes, metadata, local API base) and `flickrcommon` (exchange, client, match) with contract tests
1. *(done)* Config, databases (`state.db` + `catalog.db`, compact schema, skip log as a view, housekeeping, running totals, size-budget tests), scanner (quick and full rescans)
2. *(done)* Flickr client (persistent gzip connections, HEAD pool) + safety allowlist test
3. *(done)* Metadata reader, HEIC converter, catalog, matcher, with tests for bursts, edited copies, missing dates, HEIC/JPG twins and Live Photo clips
4. *(done)* Shared folder and regular sharing, other-apps exchange (tombstones, aliases, FOR-OTHER-APPS.md) (incl. shared settings, known drives, drive file indexes), API budget, one-time new-computer package, with the n-computer simulation tests
5. *(5a to 5e built; 5e awaits review)* Engine: people-tag removal, single-upload pipeline with crash recovery, parallel uploads and statistics, then the threads, and the memory rules, self-restart and soak test
6. Backups and start-up recovery, plus the footprint report and footprint test
7. *(done)* Time estimate
8. *(planned, 8a to 8e)* Setup checks for both paths (first computer / adding another computer), start-up files, FlickrSync's own venv for HEIC support, and autostart for Windows, macOS and Linux
9. Server + dashboard + local API (seven tabs), matching the mockup, checked visually
10. README (install with git clone, update with git pull), version number and migrations

Wait for the user's "go" before starting, and confirm the build step before moving to the next.

## Defaults the user accepted without discussing further

- Plain Python install (no .exe), Python 3.10 or newer
- Uploads at the same time: Automatic (up to 4)
- New uploads private
- Oldest first
- Claim wait 10 minutes
- 2 GB backup cap

## Assumptions to verify against the real services during the build

Use read-only checks, and never modify anything on the account.
- That HEAD sizes of `url_o` match the original upload's size.
- The paging limit on `flickr.people.getPhotos` (the plan already pages in upload-date windows to be safe).
- How quickly a new upload appears in getPhotos and in machine-tag searches.
- How Google Drive for desktop marks online-only files (Windows file attributes, macOS file provider), and whether folder modification times update reliably on its virtual drive.
- That folder modification times update on create/delete/rename on the user's external drives (NTFS/exFAT); FAT32 falls back to full rescans.
- That Flickr API replies honour `Accept-Encoding: gzip`.
- How much 2, 3 and 4 parallel uploads actually speed things up on the user's connection, and whether Flickr pushes back (HTTP 429) at 3–4.
- Whether a deleted item disappears from `people.getPhotos` straight away (tombstones rely on it at the weekly re-read).
- Which XMP fields common tools use for people and face regions (Lightroom, digiKam, Windows Photos, Picasa, Apple Photos exports), and that Flickr shows nothing of them after stripping.
- That a file being uploaded can't be moved or deleted on Windows (sharing mode), and how macOS and Linux behave.
- Which video originals Flickr keeps, and how it reports video date taken.
- Reading a drive's volume ID and label on each system (Windows `GetVolumeInformationW`, macOS `diskutil info`, Linux `/dev/disk/by-uuid`), so external drives are recognised whatever their letter or mount point.
- That the free and total space the operating system reports for the Google Drive volume match the Google account's storage, on Windows and macOS.
- Whether Google Drive for desktop lets an app set a folder to available offline (the plan assumes not, so the user sets `FlickrSync/shared` by hand and Setup checks it).
- That Flickr's "your apps" page (`https://www.flickr.com/services/apps/by/me`) shows the app's key and secret to its owner.

- **New (decision #77):** whether Google Drive for desktop re-uploads a changed file whole and how long it keeps replaced versions and deleted files (30 days?), and whether they count toward the account's storage. Check read-only: note the account's storage, let FlickrSync run for a week, and compare it with the file sizes shown on the Google Drive space card.

## The user's setup

- Two computers today, both native Windows.
- Google Drive for desktop on both, signed in to the same Google account. One `FlickrSync` folder, created by the app in a location the user chooses, with `shared` (available offline) and `backups`, `export`, `drive-index` (online-only).
- A Flickr library of more than 1 TB, originally uploaded through Flickr's web uploader and Uploadr.
- External drives that get plugged in and out.
- That `winget install Python.Python.3.14` is the current Windows command, and how Python's newer "install manager" changes the python.org route.
- That `python -m venv` works with every Windows Python source (python.org, winget, Microsoft Store), and that `pillow-heif` wheels exist for the Python version installed.
