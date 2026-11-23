# Status

**As of 2026-11-23: build steps 0, 1, 2 and 3 are done and pushed (latest commit `0d3f5a1`: the matcher always keeps the HEIC of a HEIC/JPG twin). Step 4 (shared folder and regular sharing) has started: parts 4a (budget, heartbeats, claims, shared settings, peer ledger; committed) and 4b (other apps' files) are built; 4b is waiting for review.**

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
- **Next (not started):**
  - **4c:** the local exchange (`moved`, `deleted-local`, `fingerprints.db`, drive turns), which needs the file index, plus Review decision intake.
  - **4d:** known drives and drive indexes, and snapshots.
  - **4e:** the new-computer package (`transfer.py`) and the n-computer simulation.
