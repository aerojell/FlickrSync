# Decision log

All of these decisions were made on 2026-11-20 while planning with Claude. Newest entries go at the bottom. Each entry gives the decision, the reason, and any alternatives that were rejected.

## Foundations

**1. Python, standard library only, with a browser dashboard on localhost.**
- *Why:* It's cross-platform, there's nothing to install beyond Python, it uses few resources, and it's easy to run in the background.
- *Rejected:*
  - A desktop window or tray icon: it needs extra packages and per-OS work.
  - A standalone .exe: it can be added later with PyInstaller.

**2. Run natively on Windows, not WSL.**
- *Why:* WSL doesn't reliably see USB drives being plugged in and unplugged.

**3. Plain Python install. New uploads are private by default. Upload oldest first.**
- *Why:* These were offered as defaults and accepted. Oldest first keeps the Flickr photostream in date order.

## Existing Flickr library (more than 1 TB, uploaded with the web uploader or Uploadr)

**4. Detect duplicates with a local catalog plus metadata matching, not per-file API searches or file hashes.**
- *Why:*
  - Flickr's API doesn't expose file hashes.
  - Old uploads have no tags from this app.
  - One search per file would blow the 3,600 calls/hour limit.
- *How:*
  - Read the whole library once (about 400 calls for 200k items) and keep it locally.
  - Match local files on date taken, dimensions, format and filename.
  - Confirm uncertain matches with a HEAD request for the original's file size. Flickr's documentation says originals are stored as the exact uploaded file, and these requests aren't API calls.
- *Rejected:* downloading every original to hash it (far too slow at this scale).

**5. Tag new uploads with hidden `flickrsync:sha1=…` and `flickrsync:by=<computer>` tags.**
- *Why:* Future duplicate checks become exact, even from another computer or after losing the database.

**6. Never touch existing Flickr items (user requirement), with extra safeguards in code.**
- *How:* An allowlist of three API methods, `write` permission only (never `delete`), and a build-failing safety test.
- *Rejected:* adding the fingerprint tag to existing photos ("backfill").

**7. No albums at all.** Nothing is created, and nothing is added to existing albums (user requirement).

**8. Uncertain matches are held on a Review tab and never uploaded automatically** (user requirement).

## Apple files

**9. HEIC is converted to a temporary JPEG at upload time** (the original is never changed).
- *Why:* Flickr's upload API doesn't accept HEIC.
- *How:* Conversion needs `pillow` + `pillow-heif`. HEIC files are matched against the library by date + dimensions, because Flickr holds converted JPEGs.

**10. Live Photo clips (.MOV) are uploaded as separate short videos** (user choice). The skip alternative was rejected.

**11. RAW files (.CR2, .NEF, .ARW, .DNG…) are not uploaded.** Flickr doesn't accept RAW.

## Records

**12. A permanent skip log** shows every file that wasn't uploaded and why. It's on its own Skipped tab with filters and a CSV download (user requirement).

## Several computers

**13. Any number of computers can upload to one Flickr account.** Two are planned today; this started as 2 and was generalised to n.

**14. Hybrid coordination.** Each computer keeps its own SQLite database. A shared Google Drive folder (same Google account on every computer) holds only per-computer, append-only files: heartbeats, ledgers, claims, decisions, snapshots and backups.
- *Rejected:* putting the database itself on Google Drive.
  - SQLite file locks don't work across Drive, so corruption is likely.
  - Drive creates "[Conflict]" copies.
  - Sync lag means it wouldn't prevent duplicate uploads anyway.

**15. Claim protocol for new files.**
- A computer claims a file, waits 10 minutes for Drive to sync, and then the earliest claim wins (ties broken by computer ID).
- Just before uploading, the app refreshes the Flickr catalog.
- A safety net lists any duplicates the app did create, with links. The app never deletes them.

**16. If the shared folder can't be reached, that computer pauses uploads** (user choice).
- The other option was to continue with Flickr-only checks, which carried a small risk of duplicates.

**17. The API budget is split dynamically** (user request). The total is 2,500 calls/hour.
- Each online computer gets a fair share.
- Idle computers keep a small reserve, and their spare is pooled and split among busy computers, so allowances always add up to 2,500.
- Calls already made keep counting for the rest of the hour.
- A computer that loses the shared folder is capped at a small allowance.

**18. Export and import of the catalog, fingerprints and Review decisions,** plus automatic snapshots in the shared folder.
- New computers start from a snapshot instead of re-reading Flickr.
- Exports never include login tokens or local paths.

**19. Clone protection and retiring computers.**
- Each computer has a random ID and a machine fingerprint, so a copied data folder is detected.
- Computers unseen for 30 days are shown as inactive and can be forgotten. Their ledgers always count.

## Setup and operation

**20. Setup tab** (user request): a 10-step checklist that the app checks itself. Uploads are blocked until the required steps pass.
- Added on request:
  - "Install for me" for the HEIC packages, using a fixed command
  - A Google Drive test whose "seen by another computer" echo proves sync works
  - A final dry-run check
- The API key is entered and changed **only** in Setup. It was removed from Settings at the user's request.

**21. Start at login on Windows, macOS and Linux** (user request).
- Windows: Startup folder. macOS: LaunchAgent. Linux: desktop autostart, with a systemd user service option for computers with no desktop.
- The Settings Startup card is worded for the system it's running on.

**22. Time-to-finish estimate on Overview** (user request).
- It's based on the last 7 days of upload statistics stored in the local database, or all history if there's less.
- It models photos and videos separately and takes into account the API limit and how often the computer is actually running.
- It shows a likely range and excludes unplugged drives and Review files.

**23. Backups** (user request).
- **What:** the database, settings and identity are backed up using SQLite's online backup, and each backup is verified.
- **When:** every **4 hours** by default. The user first asked about 1 hour and settled on 4 as a compromise. Also on shutdown, before updates, imports and restores.
- **Kept:** 8 recent, 7 daily and 4 weekly, capped at 2 GB.
- **Off the computer:** a daily copy goes to Google Drive *without* the Flickr login.
- **Recovery:**
  - A damaged database or settings file is restored automatically at start-up.
  - The ledger is replayed so nothing is uploaded twice.
  - Uploads interrupted by a crash are confirmed on Flickr by their fingerprint tag before they're retried.

**24. Two backup refinements** (user request).
- A scheduled backup is skipped when nothing has changed.
- On battery, a scheduled backup waits for power unless the last good backup is more than 6 hours old.

## Storage

**25. Compact database design** (user request: "no unnecessary large footprint").
- **Expected size:** about 70 MB per computer at today's scale, against about 170 MB for the original naive design. Compressed backups are about 25 MB.
- **How:**
  - Paths are stored once, through a `folders` table and relative paths.
  - Flickr IDs, timestamps and dates are integers, and fingerprints are 20-byte binary.
  - Statuses and skip reasons are small codes.
  - Nothing that can be derived is stored (original URLs, lowercase titles, detail sentences).
  - Only partial indexes where needed.
  - Incremental vacuum, a capped WAL, idle compaction and a daily `PRAGMA optimize`.
  - Raw statistics are kept for 14 days, then rolled up per day.
  - Each computer compresses its own ledger files once they're more than 3 months old.
- **Enforced by:**
  - A size-budget test: a synthetic database at full scale must stay under 90 MB, and dashboard queries must use indexes.
  - The database size by table, shown in Settings and printed by `--db-report`.
- *Rejected:* keeping full paths, text IDs and hex fingerprints for readability. The dashboard and the CSV export show readable text anyway.

## Efficiency

**26. Seventeen efficiency changes, all adopted** (user request: "add everything").
- **Storage:**
  - The database is split into `state.db` (~32 MB) and a rebuildable `catalog.db` (~25 MB), so `state.db` backups are ~12 MB.
  - The skip log is read from the file index. Only skips for files that vanish from disk are stored separately (~16 MB → ~2 MB).
  - Drive backups go to a separate **online-only** `FlickrSync-backups` folder, so computers don't download each other's backups.
  - One shared library snapshot, and one computer does the weekly full re-read, chosen through the claim protocol.
  - Claims files rotate daily and are cleaned up after 2 days.
  - Heartbeats are written on change or every 4 minutes. *Online* is now under 10 minutes; *stale* is after 15.
  - HEIC is converted in memory, with no temporary files.
- **Disk and CPU:**
  - Quick rescans every 15 minutes only re-list folders whose modification time changed. Full rescans run every 6 hours, on plug-in and on Scan now. FAT32 drives always get full rescans.
  - External drives are rescanned every 6 hours after plug-in, so they can sleep (adjustable).
  - Files are fingerprinted right before upload, so the upload reads from cache.
  - The dashboard uses running totals instead of recounting.
- **Network and API:**
  - The catalog is refreshed at most every 5 minutes instead of before every upload, which about halves API calls.
  - Persistent HTTPS connections, and gzip-compressed API replies.
  - Up to 4 size checks at once (at most 10 a second).
  - Two small photos (under 20 MB) upload at once, adaptively. This is on by default and can be switched off.
- **Dashboard:** polls every 3 seconds when visible, 30 seconds when hidden, and not at all when closed. The status sends only what changed.
- *Trade-offs accepted:*
  - An in-place edit to a photo may take up to 6 hours to be noticed.
  - New files on an external drive that's already plugged in are found within 6 hours unless you click Scan now.
  - An upload from another tool, such as the Flickr phone app, in the last 5 minutes could slip past the catalog check. The duplicate safety net would list it.
  - Two-at-a-time uploads use more bandwidth.

## Dashboard layout

**27. Folders and Backups get their own tabs; new "Upload once" folders** (user request, 20 Nov 2026, 23:52).
- **Tabs are now:** Overview · Folders · Review · Skipped · Backups · Settings · Setup.
  - The watched-folder list moved off Overview, which keeps a one-line summary.
  - The Backups card moved off Settings, which keeps a link.
- **Folders tab** has two sections:
  - **Watched:** the existing behaviour.
  - **Upload once:** for archives and old backups. The user asked for a better name than "One Time", and this one was chosen because it says what happens.
- **Upload-once behaviour:**
  - One full scan when added; no background rescans after that, which also lets the drive sleep.
  - Marked **Completed** with the date once every file has a final outcome, including decisions in Review.
  - **Rescan for new files** queues only new or changed files. It records the rescan date and result, keeps the original completion date, and is disabled while the drive is unplugged.
- Folders can be switched between the two kinds, and removing a folder never deletes anything.

## Moving to a new computer

**28. Export and import split up and moved to Google Drive** (user request, 21 Nov 2026).
- **Where they live now:**
  - **Export** is on the Backups tab and **import** is Setup step 7. Settings only points to them.
  - Exports are stored in the online-only `FlickrSync-backups/exports/` folder, with the 3 newest kept per computer.
- **What an export now carries** (items 1–4 of Claude's proposal, user's choice):
  - shared settings
  - folder suggestions for external drives, identified by volume ID rather than drive letter
  - upload-once results
  - the external-drive file index

  This is on top of the catalog, fingerprints and Review decisions, for about 40 MB in total.
- *Rejected:* putting the API key and secret in the export (item 5). Instead:
  - The key is pre-filled from the shared folder.
  - The secret is copied from Flickr's "your apps" page, or revealed for 60 seconds on an existing computer. That reveal is logged and never written to Drive.
- Imported folder suggestions are never added automatically, and settings are applied only after you confirm.

**29. New private mockup canvas** (user request, 21 Nov 2026). The original mockup had been made public and can't be changed from a Claude session, so all mockup work continues in a new private copy: https://claude.ai/artifact/KaQJakKfK2kR4XeTwUF3z3

**30. The API key and secret always come from Flickr** (user request, 21 Nov 2026). This replaces part of #28.
- The "Show for 60 seconds" reveal and the key pre-fill from the shared folder are removed.
- On every computer, Setup step 3 links to Flickr's "your apps" page, where you copy both the key and the secret.
- FlickrSync never shows them again once saved, and never writes them to Google Drive, the shared folder or exports.
- Heartbeats carry only a hash of the key, so Setup can still warn about a mismatched key.

## Setup

**31. Two Setup paths, Python guidance, and FlickrSync's own Python environment** (user request, 21 Nov 2026).
- **Two paths:**
  - The Setup tab has **First computer** and **Adding another computer**, with the same 10-step order. Google Drive moved to step 3 so the app can detect other computers and switch paths automatically.
  - The first computer creates the Drive folders and the Flickr app, and reads the whole library. It finishes with a prompt to export for the next computer.
  - Later computers reuse both and import an export.
- **Python:**
  - The minimum is now **3.10**, because `pillow-heif` requires it.
  - A start-up file on each system checks for Python before anything else and shows install steps if it's missing. On Windows it offers `winget install Python.Python.3.14`, but only after you confirm.
  - Step 1 shows the same steps for reference.
- **HEIC support** is installed into FlickrSync's own venv in its data folder, not with `pip --user`.
  - *Why:* recent Ubuntu/Debian refuse pip installs outside a virtual environment, and a private environment affects nothing else on the computer.
  - "Install for me" does only the two fixed steps (create the venv, install the two packages). `run.py --install-heic` is the manual fallback.
- **Other software:** only Python, Google Drive for desktop and a web browser (plus `python3-venv` on Ubuntu/Debian). The HEIC library comes bundled with `pillow-heif`. No Git, ffmpeg, ExifTool or compilers.

**32. Exports become a one-time new-computer package; regular sharing is its own process** (user request, 21 Nov 2026). This replaces the export parts of #18 and #28.
- **The package:**
  - It's created on the Settings tab (**Prepare a new computer**; briefly on the Backups tab, moved back per R47) only when adding a computer, and imported in Setup step 7.
  - It's **deleted from Google Drive right after a verified import**, or after 7 days if unused. A failed import keeps it.
  - One per computer at a time, stored in `FlickrSync-backups/new-computer/`.
  - Deleting it is the only time a computer removes another computer's file. That's safe, because the package is finished and never written again.
- **Regular sharing:** everything computers need from each other is shared continuously through the Drive folders, one writer per file:
  - heartbeats, ledgers, claims and Review decisions (as before)
  - plus new **shared settings** (`settings/<id>.json`, most recent change wins)
  - **known external drives** with upload-once results (`drives/<id>.jsonl`)
  - **drive file indexes** (online-only `drive-index/`, downloaded only when that drive is connected)
  - and the library snapshot.
- **Settings are now tagged Shared or This computer.**
  - **Shared:** privacy, tags, order, file types and limits, uncertain-match handling, claim wait, re-read interval, backup schedule.
  - **This computer:** name, folders, speed cap, two-at-a-time, scan intervals, start at login.
- A new computer can also build itself from the shared folder alone, so the package is a speed-up, not a requirement.

**33. One FlickrSync folder in a Google Drive location the user chooses** (user request, 21 Nov 2026).
- In Setup step 3 the user picks where in Google Drive FlickrSync should keep its files. The app creates a base `FlickrSync` folder there, with subfolders it manages itself:
  - `shared` (available offline)
  - `backups`, `export` (one-time new-computer packages) and `drive-index` (online-only)
- Other computers choose the same location; the existing `FlickrSync` folder is found and reused, never duplicated.
- The location is a per-computer setting, because the Drive path differs between systems.
- This replaces the two top-level folders `FlickrSync-shared` and `FlickrSync-backups`. The new-computer package folder is now `export`, the name the user asked for.
- The user still sets `FlickrSync/shared` to available offline by hand, because Google Drive for desktop offers apps no reliable way to do it. Setup checks it.

**34. Two history windows for the time-to-finish estimate** (user approved Claude's suggestion, 21 Nov 2026). Refines #22.
- **Upload speed:** last 7 days, recent days weighted more (2-day half-life). Speed changes with real events (network, speed cap, video-heavy drives), so it should react quickly.
- **Running time:** last 14 days, all days equal. It follows a weekly routine, so two full weeks average weekends and workdays fairly.
- Fewer days of history → all history is used.
- *Rejected:* stretching everything to 14 days or more. With the weighting, speed would barely change and would react more slowly; past 14 days, old habits would linger.
- No storage cost: `activity_hours` is already kept 90 days and raw `upload_stats` 14 days.

**35. Google Drive space card on the Backups tab** (user request, 21 Nov 2026).
- Shows Google account storage (used, total, free; FlickrSync vs everything else), FlickrSync's use per subfolder, weekly growth, and a space level.
- Measured from the operating system's free/total space for the Google Drive volume and from file listings, so no Google API or extra login is needed.
- **Levels:** Getting low under 5 GB or 10% free; Almost full under 1 GB, which pauses the Google Drive backup copy and new-computer packages while local backups continue; Full pauses uploads like an unreachable shared folder.
- FlickrSync never deletes anything to free space beyond its normal backup retention.

**36. Memory rules, a self-restart safety net and a soak test, planned now** (user request, 21 Nov 2026).
- *Why now:* how memory is bounded shapes how the code is written; finding actual leaks needs running code, so that part happens in Claude Code during the build.
- **Budget:** about 150 MB normally, with short HEIC peaks; shown in the dashboard header.
- **Rules:** bounded queues, caches and logs; the catalog and file index stay in SQLite; streaming reads; `with` blocks for images, cursors, responses and files; only file positions kept for other computers' ledgers.
- **Safety net:** above 400 MB for 10 minutes, FlickrSync restarts itself when idle and resumes from the database. Three restarts in a day raise a Problem.
- **Soak test** with `tracemalloc` in the test suite, plus watching memory on the real computers.

**37. A Storage section with budgets for every place FlickrSync stores data** (user request, 21 Nov 2026).
- **On each computer:** about 460 MB typical (mostly local backups), about 2.2 GB worst case with the default 2 GB backup cap. Each item has a limit: databases (size tests), WAL (64 MB), backups (retention and cap), logs (5 × 5 MB), HEIC support (~45 MB, installed with `--no-cache-dir`), `damaged/` (30 days, newest kept), downloads (deleted after import), no temporary photo copies.
- **In Google Drive:** about 600 MB for two computers, kept in check by retention, one shared snapshot, claims clean-up, compressed old ledgers and single-use packages.
- **Rules:** anything that can grow needs a size, a limit and a clean-up rule first; never copy photos or store what can be derived; delete what's done; only clean up FlickrSync's own files.
- **Checked by:** a "On this computer" line on the Backups tab, `run.py --footprint` (replaces `--db-report`), and a footprint test simulating a year of use.
- Moved-aside damaged files are now removed after 30 days (newest set kept) instead of being kept forever.

**38. Ten efficiency fixes after reviewing the day's changes** (user request: "please add the ten", 21 Nov 2026).
1. Google Drive backup figures corrected: the Drive copy never includes the library list, so ~130 MB per computer, not ~235.
2. Drive file indexes are written only when the drive's files changed, at most once a day, plus once on unplug.
3. One current index per drive: write only if newer, delete your own older copy (the snapshot rule).
4. Library snapshot and new-computer package are compressed (~10 MB and ~18 MB); the snapshot is skipped when the library is unchanged.
5. The known-drives file is compacted in one step once mostly outdated.
6. Only the 2 newest local daily backups keep the library list (local backups ~330 → ~250 MB).
7. Google Drive space is checked every 6 hours (plus after Drive copies, failed writes and Check now) instead of hourly.
8. One importer: the package is a compressed bundle of the shared-folder data, so package import and "build from the shared folder" share code.
9. "Uploaded per day" reads the per-day totals (kept a year), so it works across long gaps.
10. Soak and footprint tests are marked slow and run with `FLICKRSYNC_SLOW_TESTS=1`.
- **Net:** ~380 MB per computer (was ~460), ~400 MB in Google Drive for two computers (was ~600), and about 200 MB a day less Drive syncing with a few external drives plugged in.

**39. Seven efficiency fixes for the changes made after the first efficiency check** (R36 and R39–R43; user request, 21 Nov 2026).
1. "Rescan for new files" on upload-once folders is a quick rescan (changed subfolders only); FAT32 and a new **Full rescan** link read everything.
2. Per-folder running counters drive the Folders tab's progress and the move to Completed; rebuilt nightly with the other counters.
3. One reachability check per drive every 15 seconds, not per folder; folders on unplugged drives aren't checked.
4. Setup checks run only while the Setup tab is open, on request or after a failure; afterwards a quick health check at start-up and daily.
5. Google Drive echo tokens exist only while a computer is in Setup and expire after an hour, so heartbeats never collect them.
6. Pillow and pillow-heif load on first use, saving ~25–30 MB of memory on computers with no HEIC work.
7. The start-up file uses FlickrSync's own Python environment directly when it exists.

**40. Parallel uploads: automatic, up to 4** (user approved Claude's suggestion, 21 Nov 2026). Replaces the on/off "two at a time" switch from #26.
- **Setting:** "Uploads at the same time": Automatic (up to 4, default) or a fixed 1–4, per computer.
- **Automatic:** starts at 2; every 10 minutes steps up only if the last step made uploads at least 15% faster, the connection isn't saturated and the API allowance has room; steps down when gains stop, on 429 or errors (to 1, retrying after 30 minutes), at the speed cap and for files over 20 MB.
- **Limits:** at most 2 from removable drives (a spinning disk shouldn't seek between files); two HEIC conversions at once only with 1 GB free memory.
- *Why not simply 4:* gains depend on the connection's upload speed, the shared API budget caps the total, and Flickr publishes no concurrency limit, so the level adapts instead. The real gain is to be measured during the build.

**41. Working alongside the user's other Flickr apps** (user request, 21 Nov 2026; the planned apps organise and may delete items).
- **Separate API keys** for each app, instead of a shared budget folder or a gateway program. Each key has its own limit, and FlickrSync keeps `write` permission only while organizers can have `delete`.
- **FlickrSync shares read-only:** library snapshot (with tombstones and aliases), upload history and decisions, described in `FlickrSync/shared/FOR-OTHER-APPS.md` with a format version.
- **Other apps publish** in `CedarwoodApps/<app>/`: `deleted.jsonl` (required if they delete), `edited.jsonl` (optional), `app.json`.
- **Tombstones:** deleted items (from notices, or found missing at the weekly re-read) are kept with their metadata, and matching local files are skipped as "Deleted on Flickr", never re-uploaded unless the user chooses Upload again.
- **Aliases:** the first date taken and title seen are kept, so edits on Flickr don't make local files look new.
- **New safety rule 8:** other apps' files can only reduce uploads.
- *Rejected:* a shared budget folder (only needed with a shared key) and a gateway program (single point of failure; would need the broadest permissions).

**42. Data-exchange spec v1 written before either app is built** (user request, 21 Nov 2026). `docs/FOR-OTHER-APPS.md` fixes:
- the folders: `FlickrSync/` is read-only for others, and each app owns `CedarwoodApps/<app>/`
- common encodings: UTC Unix seconds, date taken as local `"YYYY-MM-DD HH:MM:SS"`, Flickr IDs as strings, SHA-1 as lowercase hex
- exact fields for heartbeats, ledger, decisions, the snapshot schema (`photos`, `tombstones`, `aliases`, `meta`), `app.json`, `deleted.jsonl` and `edited.jsonl`
- reading rules and versioning: minor changes are additive; a major change keeps v1 files written for 3 months
- Deletions are logged only **after** Flickr confirms them.
- Ledger lines carry the folder, volume ID and path, so other apps know where originals live (ledger estimate ~20 MB per 200k uploads compressed).
- The snapshot keeps only FlickrSync's own tags.

**43. Shared code, contract tests and spec v1.1** (user approved Claude's suggestions, 21 Nov 2026).
- **One repository** with `spec/v1/` (spec, JSON Schemas, samples), a shared `flickrcommon` package (spec readers and writers, Flickr client with OAuth and back-off, matching rules, header readers), `flickrsync/` and `organizer/`. *Why:* the apps must agree on what "the same item" is, and copies would drift.
- `flickrcommon` has no Flickr method names; each app passes its allowlist. FlickrSync's safety test also scans `flickrcommon`.
- **Contract tests** validate both apps' files against the schemas and samples.
- **Spec v1.1:**
  - items restored with Upload again are "kept by the user" and never proposed for deletion again, which prevents a delete/re-upload loop
  - optional `dashboard_url` and `dashboard_item_url` in `app.json` for links between dashboards
  - notes for the Organizer's plan: a "newly uploaded" inbox from the ledger, its own port (8766), easing off downloads while FlickrSync uploads
- Build step 0 added for the repository, spec schemas and `flickrcommon`.

**44. Working alongside a local photo app** (user request, 21 Nov 2026; the app displays, organises with possible face recognition, and de-duplicates files on a computer and its drives; name not yet decided). Spec v1.2.
- **Local exchange, per computer** (`CedarwoodApps-local/`, never Google Drive): the app publishes `moved.jsonl`, `deleted-local.jsonl`, `fingerprints.db` and `status.json`; FlickrSync publishes its own `status.json`.
- **FlickrSync:** applies moves without re-reading (only when size and time match); drops vanished files quietly; reuses fingerprints on exact size and time; waits for a removable drive another app is busy with (up to 30 minutes); shares its drive file lists read-only.
- **Rules for the app:** never modify originals (use its own database or `.xmp` sidecars); face and people data stays on the computer; treat "file in use" as try again later; keep the copy FlickrSync knows; its library folder should be watched.
- **Remove people tags from uploads**, a shared setting on by default: XMP face regions and person fields stripped from the uploaded JPEG copy in memory; unparseable XMP dropped; EXIF kept; originals untouched.
- Section renamed **Your other photo apps**. `CLAUDE.md` safety rule 13.

**45. A local API so other apps can check files and request uploads** (user request, 21 Nov 2026). Spec v1.3, section 12.
- **Why an API:** the local photo app needs instant answers ("is this file on Flickr?") and an **Upload to Flickr** button for files the user picks. *Rejected:* a request file (no instant answers, harder to secure) and letting other apps upload themselves (a second uploader on the same key, duplicating every safety check).
- **Shape:** `/api/v1/` on the dashboard's localhost server.
  - pairing approved by the user, with **check** and **upload** permissions
  - status
  - file lookup, including files FlickrSync has never seen, checked on the spot without queuing
  - upload requests that go through every normal check and appear under **Requested by other apps**
  - request status and cancel
  - a long-polling change feed
- **Security:** localhost, Host check, custom header and JSON (blocks browsers), hashed bearer tokens, rate limits.
- **Safety rule 9** (plan) / **14** (`CLAUDE.md`): the API is the only way another app can cause an upload, and it can't delete, edit or change settings.
- **Names:** the local app's name isn't decided, so the docs use the placeholder "local photo app" / `LocalPhotoApp`, replacing the earlier example name. FlickrSync never hard-codes app names; it shows what each app's `app.json` or pairing request reports.

**46. The shared app folders are `CedarwoodApps/` (Google Drive) and `CedarwoodApps-local/` (each computer)** (user request, 21 Nov 2026). They were `FlickrApps/` and `FlickrApps-local/`. The general name covers all of the user's apps, including ones not related to Flickr. Nothing had been built, so nothing needs migrating.

**47. No master app; shared code split; a launcher noted as maybe later** (user request, 21 Nov 2026).
- **No master app now.** The spec, the shared packages and the contract tests already coordinate the apps. A master app would be one more thing that must run, a single point of failure, and (if it handled Flickr for everyone) would need the broadest permissions, which would weaken FlickrSync's upload-only safety.
- **Shared code split in two:** `cedarwoodcommon` (general: files, app and status files, local exchange, volumes, header readers, local API base) and `flickrcommon` (Flickr: FlickrSync's formats, the Flickr client, matching rules). Dependencies go one way, so non-Flickr apps reuse only the general part.
- **Maybe later: a Cedarwood launcher.** It reads each app's `app.json` and `status.json`, shows health and links, and optionally starts the apps. It holds no data and has no permissions, so it can be added without changing any app. Revisit once two apps run together.

**48. Install with git, update with git pull, and check versions across computers** (user approved Claude's recommendation, 21 Nov 2026).
- **Install:** `git clone` of the repository (or a zip) into one folder holding all the apps, then the start-up file.
- **Update:** pause, `git pull`, restart. Code and data are kept apart, so updates never touch data. Migrations are forward-only, with a backup first; an older version refuses a migrated database and offers the backup.
- **Versions:** one repository version, shown in Settings and per computer; a banner when computers differ; a newer major shared-file format pauses uploads on the older computer.
- *Rejected for now:* `pipx` (little gain), standalone apps or installers (per-system builds, paid code signing, antivirus false alarms). They're worth revisiting only if FlickrSync is shared with people who don't have Python.
- **Git in "What you need"** (21 Nov 2026, later): Git is listed as required for the git install; downloading the repository as a zip needs no Git. This replaces "No Git" in #31.

## Building

**49. How build step 0 is done** (user approved Claude's proposal, 21 Nov 2026).
- **Four parts with a review after each:** 0a layout, spec and file helpers; 0b the rest of `cedarwoodcommon`; 0c `flickrcommon`; 0d contract, dependency and early safety tests.
- **Python on the build machine:** installed natively on Windows with `winget install Python.Python.3.14` (user scope), because Windows is the main target. Testing in WSL was rejected: it can't exercise the Windows-only code, such as volume IDs.
- **One `VERSION` file** at the repository root, starting at `0.1.0`. Shared files stay at spec v1.
- **Schemas are checked by a small test-only checker** (`tests/schemacheck.py`), because the standard-library rule rules out the `jsonschema` package. It refuses keywords it doesn't support, so a schema can't depend on a rule that's silently ignored.
- **`spec/v1/FOR-OTHER-APPS.md` is a copy of `docs/FOR-OTHER-APPS.md`,** kept identical by a test, so neither the docs nor the code-side spec can drift.
- **Sample files are marked binary in `.gitattributes`,** so git's CRLF conversion on Windows can't change them.
- **A file another program holds open** (Google Drive, antivirus) is reported as "unreadable, try again later", never as an error or as bad data.
- **No commits** unless the user asks.

**50. Spec v1.4: two gaps fixed before any app wrote the files** (user approved, 21 Nov 2026).
- `forget_computer` lines in `decisions/` name the hidden computer in a new `forget` field. *Why:* every line already uses `computer` for the computer that wrote it, so one field couldn't hold both.
- Pairing polls can answer `denied` (the user chose Deny) and `expired` (no answer in 10 minutes, the token already collected, or the pairing unknown, e.g. after a restart).
- Treated as a minor change (`v` stays 1), because nothing has written these files yet.

**51. Choices made while building `cedarwoodcommon`** (part 0b, 21 Nov 2026).
- **Pending pairings live only in memory** (at most 5, 10 minutes). A restart answers `expired` and the app pairs again; nothing about an unanswered request is ever stored. Paired apps are kept in a small `api_apps` table (token hashes only, at most 20 apps), added to PLAN.md's Storage table first.
- **Removable drives on Windows** are recognised by the disk's bus (USB, FireWire, SD) as well as the drive type, because USB hard drives report "fixed". This needs no administrator rights.
- **`status.json` is written as little as possible:** on change (at most once a minute), refreshed every minute only while busy, and not at all while idle and unchanged.
- **An `app.json` that names another app than its folder is ignored,** so one app can't speak for another.
- **Header readers find the file type from its first bytes,** not the extension, and every read has a byte budget.
- **Video dates** are the container's UTC creation time on the wall-clock scale, without conversion; the ±26 h video matching rule covers the time-zone difference. Apple's QuickTime `creationdate` key (local time with zone) isn't read yet; it can be added if real files need it.

**52. Choices made while building `flickrcommon`** (part 0c, 21 Nov 2026).
- **The allowlist is a required argument with no default,** checked before a request is built. Uploading is its own entry (`UPLOAD`), so an app can be upload-only or never upload. The login permission level is also passed in by the app. *Why:* the shared client must not decide what any app may do.
- **HTTP 429 blocks every API request from that client** until `Retry-After` or an exponential back-off (1 minute doubling to 1 hour) has passed, whichever is longer. Reads are retried twice on network or server errors; POSTs and uploads never are, because they may have arrived. *Why:* Flickr may limit a whole account, and a retried upload could create a duplicate.
- **Size checks go only to Flickr's image servers over HTTPS, at most 10 a second,** and aren't counted as API calls.
- **Matching tries library items before tombstones,** so when an organizer deletes one of two duplicates, a local file matching both is "on Flickr", not "deleted". Size checks are limited to 6 candidates per file. A candidate tagged with a different `flickrsync:sha1` can still match on metadata, because HEIC/JPG twins and re-saved copies are the same photo.
- **Names are compared case-folded, with only photo and video extensions removed,** so a title like `Trip.v2` keeps its `.v2`.
- **Video dimensions are "compatible"** if equal either way, if either side is unknown, or if the shapes agree within 2% (Flickr may report a re-encoded size).
- **A snapshot from a newer major format stops the reader** with an error rather than letting it fall back to an older snapshot (spec 7).
- **The snapshot's `meta.format_minor` is 4,** following the spec's minor version.

**53. How the safety, dependency and compatibility checks work** (part 0d, 21 Nov 2026).
- **They read the source, not just running code:** one test-only module (`tests/codescan.py`) scans every `.py` file in `cedarwoodcommon/`, `flickrcommon/`, `flickrsync/` and `run.py`. Method names are caught whole, without their `flickr.` prefix, glued from pieces, in f-strings, and in comments and docstrings. *Why:* a name in a comment is harmless, but forbidding it keeps the rule simple and the scan strict.
- **Every check is tested against deliberately bad code,** so a broken check fails instead of passing quietly.
- **Only `flickrcommon/flickrclient.py` may name the upload endpoint;** the replace endpoint may appear nowhere.
- **Import direction is checked twice:** statically (including `importlib.import_module` and `__import__`) and by importing each package in a fresh Python. Pillow and pillow-heif are allowed only in `flickrsync`, and only inside functions.
- **Python 3.10 is checked without installing it:** the parser's 3.10 mode plus a list of newer standard-library names. *Rejected for now:* installing a second Python just for tests. Running the suite once on a real 3.10 is noted in STATUS.md.

**54. How build step 1 is done** (user approved Claude's proposal, 21 Nov 2026).
- **Four parts with a review after each:** 1a `config.py`; 1b `db.py` (schema, migrations, size-budget tests); 1c running totals and housekeeping; 1d `scanner.py`.
- **A `dirs` table, and files stored as subfolder + file name.** Quick rescans need each subfolder's modification time, which had no table. Storing each subfolder's path once also makes `state.db` smaller than repeating the path inside the folder on every file. The full path is rebuilt by a join when needed. PLAN.md's database rules, indexes and Storage table were updated first.
- **Running totals are kept by database triggers,** so every status change updates the counters in the same transaction, whatever code made it. *Rejected:* updating them in Python, which is slightly faster for bulk scans but easier to get out of step.
- **Size-budget scale:** 150k file rows (most of them skipped) plus 40k `skip_archive` rows for files that have since gone, 190k skip entries in all. PLAN.md's wording was clarified.

**55. Choices made while building `config.py`** (part 1a, 21 Nov 2026).
- **Three small files instead of one:** `settings.json`, `identity.json` and `login.json`. *Why:* the Google Drive backup copy must leave the login out, and the identity must survive a settings reset.
- **Equal change times are settled by the larger computer ID,** so every computer picks the same winner.
- **Computer IDs are 6 hex characters,** as in the spec's examples, chosen to avoid IDs already seen in the shared folder.
- **The machine fingerprint is a hash of the operating system's own machine ID,** never the raw value. If the data folder turns up on another machine, FlickrSync flags it and waits for the user instead of rewriting the identity.
- **Settings from a newer version are kept, not dropped,** so going back a version and forward again loses nothing.

**56. A second choice for uncertain matches: skip them as possible matches** (user request, 21 Nov 2026).
- The shared setting **Uncertain matches** offers **Hold in Review** (default) or **Skip as a possible match**. With *skip*, an uncertain match is recorded in the skip log as **Possible match on Flickr**, with its candidates and **Upload anyway**. Switching back to Review moves those files onto the Review tab.
- **Safety rule 8 still holds:** an uncertain match is never uploaded automatically; only the user's own choice uploads it. CLAUDE.md's wording of rule 8 now mentions the skip choice.
- **Spec v1.5 (additive):** a lookup can answer `skipped` with reason `possible_match` and the candidates in `flickr_ids`. The schema requires `flickr_ids` for that reason; the sample shows one. The snapshot's `meta.format_minor` follows to 5. *Why:* other apps must be able to tell a possible match from a certain one.
- *Rejected:* "treat as already on Flickr" without a separate reason, because the dashboard and other apps would then show uncertain matches as certain.

**57. Choices made while building `db.py`** (part 1b, 21 Nov 2026).
- **`catalog.db` uses the snapshot's tables unchanged,** with matching indexes added. *Why:* writing the shared snapshot becomes a straight copy, and reading one needs no conversion.
- **File statuses still to do are numbered 0–4,** so the queue's partial index is `WHERE status <= 4` and queries name that condition, which SQLite needs in order to use a partial index.
- **Review candidates are packed into one blob** (8 bytes per Flickr ID) instead of a separate table, because there are only a few per file and they're always read together.
- **An `application_id` marks both files as FlickrSync's,** so a foreign or damaged database is refused instead of being used or migrated.
- **Migrations require the backup hook.** Without it, opening a database that needs migrating fails, so a migration can never run without a backup first.
- **The size-budget and query-plan tests run with the quick tests** (about 3 s), so the budgets are checked on every run rather than only before a release.

**58. Choices made for running totals and housekeeping** (part 1c, 21 Nov 2026).
- **One `totals` table keyed by folder, status and skip reason,** holding file counts and bytes. Every figure the dashboard needs (checked, uploaded, already on Flickr, skipped by reason, in Review, problems) is a sum over a few rows. *Rejected:* one column per figure, which would need trigger changes whenever a figure is added.
- **The triggers fire only when status, reason, size or subfolder actually change,** so routine updates (metadata, fingerprints, times) cost nothing extra.
- **Added to schema version 1 directly,** with no migration, because no database has been created outside tests yet.
- **Statistics roll up by local day,** using the computer's UTC offset at roll-up time, so "uploaded per day" matches the user's calendar.
- **Housekeeping is a set of functions; the engine decides when.** Compaction still requires idle and on power, as PLAN.md says.

**59. Choices made for the scanner** (part 1d, 21 Nov 2026).
- **Quick rescans stat the known subfolders from the database, page by page,** instead of walking the disk. A changed folder is listed again; a new subfolder is found in its parent's listing and listed in full. Memory stays flat, and a folder that was deleted is noticed because its own `stat` fails.
- **A folder holding a too-recent file has its stored time cleared,** so the next quick rescan lists it again even if its time didn't change. Otherwise a file skipped for being under 2 minutes old would be missed until something else changed in that folder.
- **"Looks unplugged" is checked three ways:** the folder itself doesn't answer, a populated folder lists as completely empty, or a subfolder vanishes while the folder itself no longer answers. In all three nothing in the index changes.
- **Only photos, videos and camera RAW are recorded.** RAW files become "Unsupported format" skips; documents and sidecars aren't logged. Names starting with `.` or `~$` and the recycle bin, `System Volume Information`, `@eaDir` and `lost+found` are never entered. Folder links aren't followed, so a link can't cause a loop or a scan outside the folder.
- **The shared-folder rule that ignores names containing "(1)" does not apply to photos,** because `IMG (1).jpg` is a real photo.
- **Changed files are reset to "waiting to be checked"** (dates, fingerprint and match cleared, Review entry removed), except one that is being uploaded, which is picked up by the next scan.
- **Size limits are applied at scan time, and again by `apply_size_limits`** when the user changes them, so a changed setting doesn't need a full rescan.
- **No hashing in the scanner.** PLAN.md listed it, but fingerprints are taken just before upload, and metadata comes from the matcher (step 3).
- **Removing a folder moves its skip entries to `skip_archive`** with the folder's old ID, so the log is kept.

**60. Choices made for the catalog** (part 3a, 21 Nov 2026).
- **Windows split by halving, not by a guessed paging limit.** A window of upload dates with more than 8 pages (4,000 items) is split in half and read again, so the whole library is read whatever Flickr's real limit is. Only a single second with more than 4,000 uploads can't be split; it's reported as `truncated`, never hidden.
- **Only a complete, plausible re-read makes tombstones.** A failed or stopped read changes nothing. If a re-read would tombstone more than 20% of a catalog of over 100 items, it's treated as a bad read (an API hiccup): nothing is tombstoned and the "last full read" time doesn't move. Items uploaded in the last hour are never tombstoned, because new uploads can take a while to be listed.
- **The listing is authoritative.** An item in the tombstones that Flickr lists again goes back to the catalog. Either way a local copy still matches it, so this can't cause an upload.
- **A removed `flickrsync:sha1` tag doesn't make the catalog forget the fingerprint.** Keeping it only ever means fewer uploads.
- **Aliases keep the first values seen, at most 5 per item, never repeated.** A change of date or title adds the old value; the catalog stores the new one.
- **A deletion notice for an item not in the catalog makes no tombstone,** since there's no metadata to match. (A later listing can't bring it back, because it isn't listed.)
- **Candidate lookups use indexes only and are capped at 40 per table.** The matcher still sees "more than one", so the cap can't turn a burst into a false "exactly one".
- `flickr.parse_item` now also returns the date-taken granularity, server and original secret, which the catalog stores.

**61. Choices made for the HEIC converter** (part 3b, 21 Nov 2026).
- **Orientation is reset to 1 in the kept EXIF** (pillow-heif has already turned the pixels), so Flickr doesn't rotate twice. A broken EXIF block is dropped rather than failing the upload.
- **Pictures over 150 megapixels are refused** before decoding (about 600 MB decoded) and wait under Problems, which keeps the memory rule.
- **Not installed is its own error** (`HeicUnavailable`), apart from a damaged file (`HeicError`), so the engine can show "HEIC support isn't installed" instead of a file problem.
- `available()` uses `find_spec`, so the health check never loads the libraries.

**62. Choices made for the matcher** (part 3c, 21 Nov 2026).
- **It waits for the catalog.** Nothing is checked until the library has been read completely (or a snapshot loaded), so no file is wrongly treated as new.
- **It reads each file's header itself** (real type, date taken, display dimensions) and records them in the file index; the scanner never does. A file that isn't a supported type becomes "Unsupported format".
- **A file it can't check right now stays "waiting".** An unreadable file or an unplugged folder is deferred without changing anything, and the rest of that folder is skipped for the pass so one missing drive can't hold up the others. A failed size lookup (network) also leaves the file waiting; it is never decided on missing information.
- **Size lookups ask the image server only when the metadata alone isn't conclusive**, at most 6 candidates, never for tombstones (they can't be fetched; a tombstone's stored size is used if known). A missing original counts as "not the same size".
- **Uncertain files keep their candidates in the `review` table in both settings.** With *Hold in Review* the file is "In Review"; with *Skip* it is "Possible match on Flickr" with the first candidate as its Flickr ID. Switching the setting moves files between the two and uploads nothing, so the Review tab shows only files whose status is "In Review".
- **Why a file is in Review:** only tombstones similar → "Possibly deleted on Flickr"; several similar → "Several candidates"; otherwise "Similar, not confirmed".
- **HEIC and exported JPG twins:** after the Flickr check finds nothing, a file is skipped as "Duplicate of a local file" if an earlier twin (same date and dimensions, one HEIC, one JPG) is already waiting to upload, claimed or uploading. **The HEIC is always the one kept** (it is the camera original; user's choice, 23 Nov 2026). A JPG twin that is only waiting to upload gives way to a HEIC found later; one already claimed or uploading stays, and the HEIC is skipped instead.
- **The user's choices are the only way out of Review or "Deleted on Flickr":** "Same, skip", "Upload anyway" and "Upload again" refuse files in any other state.
- **Another computer's ledger is a hook for now** (step 4 supplies it). It's consulted only for files whose fingerprint is known.
- **Queries on the work queue state `status <= 4` as well as the exact status,** because SQLite only uses a partial index when the query repeats its condition.

**63. Choices made for regular sharing, part 4a** (23 Nov 2026).
- **Heartbeat extras** beyond the contract fields: `machine` (clone check), `key_fp`, `calls_hour` (rounded up to 10), `busy`, `allowance` (rounded down to 10) and `finish_t` (to 10 minutes). The rounding keeps small changes from rewriting the file, so Google Drive isn't asked to sync a new version each minute. A changed heartbeat is written at most once a minute; an unchanged one every 4 minutes.
- **Budget:** exactly the plan's rules. Idle computers keep `max(used, min(200, F/2))`; the rest is split equally among busy computers; calls made by a computer that's gone offline stay counted for an hour. Online means a heartbeat under 10 minutes old (the plan's 15-minute "stale" wording is treated as the same line, so there's no half-counted state in between).
- **Claims are resolved by streaming** other computers' claim files and looking only at the keys being asked about, so memory is bounded by the batch size, not the number of claims. The earliest claim wins; ties go to the smaller computer ID. An owner deletes its own claim files older than 2 days.
- **Settings:** each computer publishes the shared settings it has changed (value, time, who), and adopts any newer one from the others' files. Because it publishes what it adopted too, a change still reaches a computer after the computer that made it has gone.

**64. Claims expire, and other computers' upload history is stored** (23 Nov 2026, both proposed by Claude and approved by the user).
- **A claim only blocks for 6 hours.** A competing claim made more than 6 hours before ours is ignored, so a computer that claimed files and died can't hold them forever. The ledger check still stops anything actually started. Computers claim only what they expect to start within about 5 hours and renew older unused claims.
- **`peer_ledger` table in `state.db` (format 2, forward migration with backup).** One row per fingerprint from the other computers' ledgers: started rows kept 2 days, finished rows 30 days, confirmed matches kept. Own lines are never copied in. About 7 MB at 150k rows (`state.db` is 27.8 MB against its 45 MB limit); the lookup is a primary-key search. It feeds the matcher's "uploaded by another computer" check.

**65. Choices made for other apps' files, part 4b** (23 Nov 2026).
- **Nothing is applied until the library has been read once.** Other apps' lines wait (their positions don't move), so a deletion is never applied to a catalog that doesn't yet know the item.
- **An app is used only if its `app.json` is valid, names the same app as its folder and carries this Flickr account's ID.** Otherwise its files are ignored and the reason is shown under *Your other photo apps*. FlickrSync can't check the account while it isn't connected to Flickr, so it reads nothing until then.
- **Tombstones are named after the app** (`source` = app name, shown as "Deleted on Flickr (by <app>)"). A deletion for an item the catalog never saw becomes a tombstone from the line's own fields, but only if it has a date taken, a title or a fingerprint to match on. The first notice wins.
- **Edits keep the old value as an alias even if the item isn't in the catalog yet** (about 40 bytes; a later library read can't recover the old value).
- **Reading repeats safely after a crash:** positions are saved after a poll, and a repeated line adds nothing new. Instance files (`deleted-laptop.jsonl`), month files and gzipped files are all read, and a month file gzipped later is not read twice.
- **FlickrSync's own presence** in `CedarwoodApps-local/FlickrSync/` is just `app.json` and `status.json`; the spec copy goes to `shared/FOR-OTHER-APPS.md` only when it changed.

**66. Choices made for the local exchange and Review decisions, part 4c** (23 Nov 2026).
- **A move is applied only if three things agree:** the file at the new path has the size and modified time the app reported, and our own record of the old path has that same size and time. Otherwise the new path is treated as a new file. If the scanner already made a record for the new path, the moved record replaces it (it keeps the status, match, fingerprint and skip entry; nothing is re-read).
- **A local deletion is applied only if the file is really gone from disk.** Skipped entries go to the archive as usual, and Activity gets a "Removed from disk by <app>" event.
- **Other apps' `fingerprints.db` is released when hashing pauses.** On Windows an open file can't be deleted or replaced by its owner, so FlickrSync closes it between bursts of lookups.
- **Moves into a completed upload-once folder are counted** (small state value, cleared by the rescan) so the Folders tab can show "files added since completion".
- **Review decisions from every computer are kept in a `decisions` table (state.db format 3):** one row per file fingerprint, newest wins (ties to the larger computer ID). A decision applies to files already waiting in Review, as a possible match or as deleted on Flickr, and to every file the matcher checks later whose fingerprint is known; **it comes before any match or other computer's upload**, because it is the user's own choice. Hashing files that are in Review so a decision can find them is the engine's job (step 5). "Forget computer" is global: any computer's choice hides it everywhere.

**67. Choices made for snapshots and drives, part 4d** (23 Nov 2026).
- **"The library changed" means the catalog changed after the newest snapshot was written** (a new or changed item, a tombstone, an alias; recorded as `changed_t` in the catalog). What a computer imported from a snapshot does not count, so importing never causes a rewrite.
- **Importing merges, never replaces.** A snapshot from a *newer full read* than ours is authoritative: items it no longer lists (uploaded before that read, minus an hour's grace) become tombstones, unless that would be over 20% of a catalog of more than 100 items (then nothing is removed and the read time isn't taken). An *older* snapshot never revives an item we know is deleted. A snapshot from a newer major format stops with "update FlickrSync", it isn't skipped.
- **Tombstone sources follow the spec:** `app:<app name>` for another app's deletion (part 4b wrongly used the bare name; fixed) and `reread`.
- **Drive file lists use the file's modified time to compare copies,** so no online-only copy has to be downloaded. A list is written only if its files changed (a cheap count/size/time signature), at most daily plus once at unplug, and only if no other computer's copy is newer than our last scan of that drive. We delete our own copy once another's is newer.
- **Prefilling from a drive list happens only for a folder that has never been scanned.** The scan then keeps each row whose size and modified time still match, and re-reads only what differs.
- **Known-drives files** (`drives/<computer>.jsonl`) hold: drive seen (volume ID, label), folder added or changed (path from the volume root, kind), folder removed, upload-once result. Nothing is added from them automatically; they only feed the "Known drives from your other computers" suggestions.

**68. Choices made for the new-computer package, part 4e** (23 Nov 2026).
- **A package is laid out like `shared/`, so one importer serves both sources.** It holds a fresh library snapshot (written for it, not the shared one), every computer's ledger and decision files, and the shared settings files, copied byte for byte, plus a manifest (creator, time, account, snapshot row counts, the size of every member). Importing unpacks it into the local work folder and runs the same `Importer` that builds from the real shared folder. Because the files are byte-for-byte copies, the read positions the importer saves stay valid for the real files, so ordinary polling carries on from where the import stopped, with no re-reading.
- **The file keeps the name `export/<computer-id>.fsdb.gz` from the plan,** although inside it is a tar (gzip-compressed), not a single database. I kept the name rather than change the plan, CLAUDE.md and the spec's folder list; it can be renamed later if you prefer.
- **Known drives and drive file indexes are not in the package** (the plan listed them). Nothing about them is stored in the new computer's databases: they are read from Google Drive when a known drive is plugged in, and the index is downloaded only then. Copying them in would only have meant a second local copy to keep up to date.
- **"Upload history and content fingerprints" is the ledger** (it carries every uploaded file's SHA-1). Always included with the library; the Bring-over list can untick only the Review decisions and the shared settings.
- **The ledger lines are copied unchanged,** so they include the uploading computers' folder paths, as they already do in the shared folder. Stripping them would change the byte positions and force a full re-read. "Nothing from the computer's own internal disks" is kept for what the package would otherwise add: no file index, no drive indexes, no databases, no activity or skip log, no token, key or secret. Only whitelisted member names are written, and only those are accepted on import.
- **Verified means:** the account matches, every member is present at its listed size, and the library now holds at least as many items (photos plus tombstones) as the package listed. The check looks at the library itself, so a retry after an interrupted import verifies too. Only then is the package deleted and `package_imported` (with `from`) appended to the importer's own decisions file. A failed or unverified import keeps the package.
- **The package's age is its file's modified time** (set to the creation time), so a package that is online-only needn't be downloaded to see its expiry. The 7-day expiry deletes it, as does **Delete package**.
- **Settings:** `Importer.settings_preview` gives the "Use these settings?" summary without changing anything; settings are adopted only when the caller passes them and lists them in the Bring-over parts, and the caller saves.
- **Tests with several computers** use `tests/simnet.py`: each simulated computer has its own copy of the Drive folder and its own databases; changes move through a "cloud" after random delays, and a `.jsonl` file may arrive cut short. Two seeds run in the everyday suite, twelve with `FLICKRSYNC_SLOW_TESTS=1`, because copying files is slow on Windows.

**69. Step 5 is built in five parts, starting with `strip.py`** (23 Nov 2026).
- **Decision:** 5a `strip.py`, 5b single-upload pipeline, 5c parallel uploads and statistics, 5d engine threads, 5e memory watch and soak test, with a review stop after each.
- **Why:** `strip.py` was in *Files* but in no build step, and the uploader needs it because "Remove people tags" is on by default. The pipeline order and what each failure does are now written in *Uploading* before any code.
- **Rejected:** building the pipeline first with a no-op stripping hook (risks uploading people data if the hook is left in).

**70. Choices made for removing people tags, part 5a** (23 Nov 2026).
- **A header that can't be read is an error, not a pass-through.** Without reading it we can't tell whether it holds people data, so the file isn't sent (it surfaces as a Problem in 5b). An unparseable XMP block alone is dropped, as the plan says.
- **Extended XMP is always dropped** (it is split across segments and can't be cleaned piece by piece). **Unchanged XMP keeps its exact bytes,** so photos with no people data are sent byte for byte.
- **Names are removed wherever they're copied:** a name found in a face region or a `People|` branch is also removed from plain keyword lists (`dc:subject`), because tools write both. The cost is that a real keyword equal to a person's name goes too.
- **Out of scope, noted:** IPTC keywords in an APP13 segment and data stored after the image end. Both can be added later.
- **A DOCTYPE or entity in XMP is refused outright** (no entity expansion), and the rewritten packet must fit one segment.

**71. Choices made for the single-upload pipeline, part 5b** (23 Nov 2026).
- **The fingerprint comes before the claim.** The plan's first draft of the step order put the claim before the fingerprint, but the claim's key is the SHA-1. So a file is hashed when it is claimed (up to 100 files ahead) and the upload reuses that fingerprint after checking size and modified time again. This gives up some of the "hash just before sending, from the OS cache" saving, which only mattered for files hashed and sent back to back.
- **The check is repeated just before the upload** (`Matcher.recheck`): the user's decisions, other computers' ledgers and the catalog may have changed during the 10-minute claim wait. It leaves out the HEIC/JPG twin rule, which would otherwise make two claimed twins skip each other.
- **A crash mid-upload leaves the file *Uploading*, and it is not retried** until start-up recovery (step 6) has checked the library for its fingerprint tag. Retrying sooner could upload it twice.
- **Retry timers and the ready list live in memory with fixed sizes** (500 timers, 50 ready files). After a restart, claimed files are resolved again, which is cheap and safe.
- **The history line "started" must be written before uploading;** if the shared folder can't be written, nothing is sent. A "finished" line that can't be written is kept (at most 500) and retried, and the file is already marked uploaded locally.
- **Flickr's upload error codes** (6 upload limit, 7 to 10 and 95 to 100 login or signature, 0, 3, 11, 105 temporary) are from Flickr's documentation as remembered and are on the list to check against the real service. Any other code is a Problem.

**72. Crash recovery of interrupted uploads, a follow-up to 5b** (23 Nov 2026).
- **Decision:** a file left *Uploading* by a crash is settled in four steps: our own ledger, the catalog's fingerprint tag after a refresh, a wait of 30 minutes since the upload began and then a safe re-queue, and a Problem with the user's choice if the library couldn't be read for 6 hours. Built in 5b instead of step 6 so 5c and 5d are written against it; step 6 reuses it after a restore from a backup.
- **Why not retry straight away:** a wrong guess uploads a duplicate into a library of over 1 TB, and FlickrSync can't delete or edit anything to undo it (safety rule 1).
- **The 30-minute wait is a conservative default** until how quickly a new upload appears in `getPhotos` has been measured on the real account.
- **An item with our fingerprint tag uploaded by another computer** (the `flickrsync:by` name differs) skips the file as already on Flickr and writes no history line, since the interrupted upload most likely never arrived.
- **"It's on Flickr" writes no history line** (there is no Flickr ID to record); other computers' "started" rows for it expire after 2 days, by which time the library list holds the item.

**73. Choices made for parallel uploads and statistics, part 5c** (23 Nov 2026).
- **The controller has no threads or database;** the uploader asks it before each start (`allow`) and tells it what finished. The engine just runs up to 4 worker threads that call `upload_next`; the controller holds the real limit.
- **Only network or server errors count as "upload errors" for stepping down.** A file Flickr refuses (unsupported codec) is a Problem for that file and says nothing about the connection. The plan's "any upload error" was ambiguous on this.
- **Unknown below-level means hold.** At the start the level is 2 and level 1 has never been measured, so the first windows change nothing. The first error sends it to 1, where the 30 minutes of cool-down measure level 1, and the climb back is then judged against real numbers.
- **A window that says nothing is skipped:** fewer than 2 small photos, a file over 20 MB, a limit that held a file back (large file or removable drive), or an empty queue.
- **One statistics row per final outcome;** the retry of a failed upload adds an error row each time. Files the matcher skips at first check get a row too, because the estimate's "share of new files that needed uploading" counts them.
- **`upload_ms` is the time to send the bytes and `wait_ms` is Flickr's processing after the last byte,** found from the upload's progress; this matches the plan's "seconds waiting for Flickr to finish processing".
- **The speed cap is a pacing of reads shared by all uploads,** so two uploads together stay at the cap.

**74. Engine threads and scheduling, part 5d** (23 Nov 2026).
- **Decision:** four threads (drive watcher, catalog sync, shared-folder sync, matcher and uploader), each a simple loop that runs due jobs and sleeps until the next one or an event. The upload workers (1 to 4, as `Parallelism` allows) belong to the matcher and uploader thread. Details in PLAN.md → *Resource use* → *Engine scheduling*.
- **Review hashing on the matcher thread** (not a fifth thread): a fifth thread would cost memory and disk contention for little gain. Hashing runs at low priority so decisions can find files in Review.
- **No general scheduler class:** a per-thread loop is smaller and easier to test. A fake clock and `tick()` make it deterministic.
- **One `pause_reason()`** for every reason uploads stop, so the dashboard banner and the workers can't disagree. A running upload always finishes.
- **A failing job never ends its thread;** it is retried with back-off, and three failures in a row become a Problem.
- **Rejected:** a fifth hashing thread; a general scheduler class.
- **Built as:** the engine runs jobs it is given (`Job` plus a group), so it doesn't import the modules it schedules and is tested on its own. The real job list is start-up wiring, done once settings, the Flickr client and the shared folder exist (steps 8 and 9). Upload workers are four threads that call one upload step and sleep when it answers idle, limited, waiting or paused; `Parallelism` still decides how many may upload at once. Review hashing reads at most 1,000 rows and 20 files per pass, and skips folders the caller says aren't allowed now (removable drives).
- **Review fixes:** a worker whose upload step keeps raising is logged once and, after 3 in a row, becomes one Problem (`upload`); a job's next run counts from when it finished.

**75. Fixes from the whole-code-base review** (23 Nov 2026). Eight of ten findings fixed; 7 and 9 wait for the user (STATUS.md).
- **An error after the last byte is not retried.** The client never retries an upload because it may have arrived; the uploader now follows the same rule. A network error or 5xx once the last byte went leaves the file *Uploading* with its "started" line (no `fail` line, so other computers keep waiting) and the new result `uncertain`; crash recovery settles it from the library list. An answer from Flickr itself (a temporary error code, 429) is definite and still retries. **Why:** a duplicate in a library of over 1 TB can't be undone (safety rule 1).
- **A file a worker has taken is not settled into the ready list again** (it stays *Claimed* until the upload starts), and another worker can't take it while the first still holds it.
- **Candidate lookup keeps the strongest evidence:** fingerprint hits, then name hits, then date hits, capped at the end; the date lookup only returns items of the same kind (photo or video), so a busy day can't push out the match.
- **A prefilled drive list is classified with this computer's own limits** (empty, too large, a type turned off), not left as *Pending*.
- **`settings.json`:** a file that can't be read right now stops start-up with a clear message instead of loading defaults over it; a damaged one is set aside as `settings.json.damaged` (one copy, replaced each time) and defaults are used.
- **A HEIC/JPG twin that has uploaded counts** even before the library list shows it. This needs **`state.db` format 4**: a small partial index `files_uploaded` on date taken (about 2 MB at 150k files, inside the size budget; the budget test still passes).
- **The photo and video switches now work.** New skip reason **Photos or videos turned off in Settings**; waiting files move to Skipped when a type is turned off and come back when it is turned on again (still over a size limit: *Too large*). Files already uploading carry on.
- **A corrupt gzip is a damaged file, not a crash** (`zlib.error` is caught for snapshots and drive lists).
- **Left open:** whether a deleted item should match on its earlier alias dates and titles (7); the real Flickr error codes for "login rejected" (9).

**76. Tombstones match on earlier dates and titles too** (23 Nov 2026, the user's answer to review finding 7).
- **Decision:** the aliases kept for an edited item survive its deletion, and `find_candidates` now searches them for tombstones as well as live items, attaching them to the tombstone's candidate. A photo edited (date or title changed) and then deleted is still "Deleted on Flickr" when the local original has the old date.
- **Why:** tombstones exist so a deliberate deletion is never undone by a re-upload, which FlickrSync can't reverse (safety rule 1). The cost is two indexed lookups and a few more Review entries; an uncertain tombstone match goes to Review (or is skipped as a possible match), never uploaded.
- **Rejected:** leaving tombstones on current values only (simpler, but it silently re-uploads this case).

**77. Efficiency pass 4: fixes from a whole-project review** (23 Nov 2026; user request, then "let's start with Phase 0"). The review covered R62–R118, which no earlier pass had (decisions #25, #26, #38 and #39 covered R0–R61). It measured with a fake client and temp folders only. Documentation only so far; the code follows in batches A to D, each with a review stop.
- **Ledger writes.** `start` is written and flushed at once (nothing uploads unless it is on record). `done`, `fail` and `match` lines are batched, at most every 10 seconds. **Why:** measured 2 ledger appends and 2 flushes (~29 ms each) per upload, so every upload changed a Google Drive file twice, and a month file can reach ~100 MB. A lost `done` is settled by crash recovery. *Rejected:* day-sized ledger files (needs a spec version change; revisit if the real Drive check shows the batching isn't enough).
- **Weekly, not daily, for the library snapshot, each drive file list and the Google Drive backup copy.** **Why:** Drive keeps replaced and deleted files for up to 30 days (unverified; on the check list), so daily writes would leave about a month of hidden copies, estimated ~1.5 GB for two computers and two drives against the ~400 MB the plan counted. The daily backups stay on the computer. **Trade-off:** off-computer recovery can be up to a week old (the shared files and decisions still cover history, decisions and settings); a joining computer fetches a few more recent items from Flickr itself. **Confirmed by the user, 24 Nov 2026:** the weekly Google Drive backup copy, with its weaker off-computer recovery (up to a week old), is accepted.
- **`peer_claims`** (`state.db` format 5): other computers' claims folded in incrementally and pruned after **24** hours, or later while an older claim of ours waits (see batch B below). **Why:** a settle re-read three days of every peer's claim files, measured 0.94 s with four computers.
- **`head_sizes`** (same migration): HEAD results kept by Flickr ID, 20,000 rows. **Why:** the memo lived only for one pass. Originals never change.
- **Other apps' files:** an unchanged file (same size and modified time) isn't opened; a position carries a checksum of the first 64 bytes so a replaced file is read again; positions of missing files are dropped; the local exchange is read every 15 minutes (the code used 5, against the plan); volumes are looked up only when a line needs applying, so a sleeping drive isn't woken; moves and local deletions are applied in chunks of about 500, grouped by folder.
- **Heavy jobs wait for power** (`heavy_ok()`): full rescan, weekly re-read, snapshot build, `hash_review`, HEIC conversion; same overdue exception as backups; uploads aren't held.
- **After sleep:** recompute and stagger due jobs after a gap of over 2 minutes. **Logging:** `logging`, INFO, `--debug`, no setting. **Updates:** no network version check, stated in the plan.
- **Local API (spec v1.6, text only, no format change):** at most 200 unknown files checked per call, a 30-second 5,000-entry cache that uploads never use, lookups at low priority and two at a time, one waiting change-feed call per app; retention guidance for `moved` and `deleted-local`. The server is step 9.
- **Corrected claim:** each upload reads its file **twice** (the SHA-1 is the claim key, so it is computed before the claim wait). The plan said "half the reads". Skipping the claim wait when no other computer is online was **rejected**: it reopens a duplicate race, and a duplicate in a library of over 1 TB can't be undone.
- **Left out:** time-of-day speed cap and metered-connection detection (high effort, small gain); a disk thumbnail cache (thumbnails stay in memory, with browser caching). **Not deferred:** drive indexes, the package and adaptive parallelism stay, because they're built; `check_unknown` and the change feed stay in the spec, built with the server.
- **Batch A built (23 Nov 2026).** `state.db` **format 5** with `head_sizes` (the matcher remembers HEAD sizes; capped at 20,000 rows, +0.4 MB at full scale, size budget still passes). Other apps' files: unchanged files (size and modified time) aren't opened, a checksum of the first 64 bytes catches a replaced file, positions of missing files are dropped, state is written only when something changed, applies run in chunks of 500, busy destination folders are listed once, and a line for a drive that may not be woken (`allowed` hook) waits together with the lines after it. The local exchange is read every 15 minutes, and volumes are looked up only when a line needs one. `Database.transaction()` now joins an enclosing transaction on the same thread (an error anywhere still rolls everything back). The engine staggers jobs after a gap of over 2 minutes and clamps a clock set back. `flickrsync/log.py` adds the rotating INFO log. **Measured:** 20,000 deletions 2.7 s → 0.4 s; an idle poll with 12 fully-read gzip months 29.6 → 17.6 ms. An idle poll with many apps stays near 20 ms because it still lists each app folder and reads its `app.json`; that is the remaining cost and was left alone. **Not in this batch:** the claim table and batched ledger writes (batch B).
- **Batch B built (23 Nov 2026).** `peer_claims` is in format 5 (primary key = SHA-1 or token, computer, time; every claim line is kept, because a renewed claim must still count after its first line is too old). `Claims(shared, me, database)` resolves from it; without a database the old file scan remains, and a randomized test checks that both give identical answers. **Measured:** a settle against 3 peers × 3 days × 3,000 claims 276 ms → 0.9 ms (the first fold-in of 27,000 lines 119 ms; one new line 21 ms). `state.db` grows 3.6 MB at 100,000 rows (the plan said ~1 MB; now 31.9 MB of 45 MB). **Ledger:** `done` and `fail` lines are queued and written together with the next `start` line (one append, so one Google Drive change per upload instead of two), or after 10 seconds by `flush_ledger(force=False)`, or at shutdown by `flush_ledger()`. If the folder can't be written, the queued lines wait (500 at most) and the upload does not start. A crash can lose queued `done` lines; settled from the library list as before. **Not yet wired:** the engine's 10-second `flush_ledger(False)` job, the shutdown flush and the hourly `prune` (steps 8 and 9). `tests/drivetraffic.py` counts writes and bytes to the shared folder for a test; six uploads now change ledger files 7 times, not 12.
- **Batch B review fix (23 Nov 2026).** The first version pruned at 12 hours, which is only safe while our own claim is under 6 hours old; after a long sleep or pause an older claim of ours needs peer lines from before the cutoff, and the table could pick a different winner than the old file scan (a possible duplicate). Now rows are kept 24 hours, and `Claims.prune(now, oldest_own)` keeps what the oldest waiting claim of ours (`Uploader.oldest_claim_t()`) still needs. A randomized test interleaves peer claims, renewals, our claims, pauses, prunes and time jumps and checks the table against the file scan after every step; with the old 12-hour prune it fails at step 12.
- **Batch B follow-up (24 Nov 2026).** Claim lines are now stored without an age floor: a position moves past a line for good, and a waiting claim of ours can need a line of any age the files still hold (the earlier floor of 24 hours could skip one). The table is bounded by `Claims.prune(now, oldest_own)`, which `Uploader.settle` now calls hourly (`PRUNE_CLAIMS_S`), so no separate job is needed; at most 3 days of lines are held right after the first read. A ledger that can't be written is logged once per outage at INFO, and once when it recovers.
- **Batch C built (24 Nov 2026).**
  - **Weekly cadences in code:** `snapshots.MIN_AGE_S` and `drives.INDEX_MIN_INTERVAL` are 7 days (were 24 hours). The Google Drive backup copy is weekly too, but `backup.py` is step 6, so only its rule is in the plan. **Unplug rule (user agreed, 24 Nov):** a drive file list is written once more on unplug whenever anything changed since the last copy. The plan's earlier wording ("if the last copy is over 7 days old") was the same test as the weekly rule and would have added nothing; unplug is the last chance to record changes, at the cost of at most one extra Drive write per unplug. The code already did this; the plan now says so.
  - **`heavy_ok()`:** `cedarwoodcommon/power.py` reads the power state (Windows `GetSystemPowerStatus`, macOS `pmset -g batt`, Linux `/sys/class/power_supply`; a mouse or phone battery is ignored; unknown or no battery counts as plugged in; remembered 30 s). `Engine.heavy_ok(since, overdue_s)` is the one gate; a `Job(heavy=True)` is held on battery and runs anyway after waiting `overdue_s` (default 6 hours) from when it first became due. HEIC conversion will call `heavy_ok()` directly. **Not wired yet:** the real jobs (steps 8 and 9) must set `heavy=True`.
  - **Footprint model:** `tests/footprint.py` (`drive_footprint`) models replaced versions kept 30 days. With the plan's sizes, daily rules leave about 1.86 GB hidden and weekly about 0.31 GB (6 times less); Drive file changes drop 7 times. The step 6 footprint test will use it.
  - **Faster simulation:** copies keep the source's modified time so unchanged files aren't read, paths are handled as strings, and the seeds of one test run in 6 threads. 12 seeds: 133 s → 52 s (target under 60). Everyday run (2 seeds) 25 s → about 10 s.
- **Batch D built (24 Nov 2026).** The pure parts of the v1.6 local-API limits are in `cedarwoodcommon/localapi.py`, with no server and nothing about Flickr: `split_unknown` (at most 200 unknown files checked per call, the rest answered `not_checked`), `LookupCache` (5,000 entries, 30 seconds, a clock set back counts as expired; the key must include `size` and `mtime`; upload requests never use it), `ConcurrencyGate` (2 lookups at once, a third gets 429 `slow_down`), `OneWaiter` (one waiting change-feed call per app; a new one ends the older), and `UNKNOWN_CHECKS_PER_S` = 50 for the existing `RateLimiter` (cost = files checked). Time is passed in, so they test without sleeping. The existing spec text, schemas and samples already matched v1.6, so there was no spec change. **Not wired:** the server (step 9) must use them. **Review answers (24 Nov, user said "apply the recommendations"):** Step 9 must follow the batch D review answers: only the lookup handler holds the `LookupCache` (with a test that an upload request right after a lookup sees fresh data); cache hits and already-known files cost no rate-limit budget, and `split_unknown` gets only the cache misses; a per-app, per-call `RateLimiter` sits in front of every endpoint; an ended change-feed call answers 200 with `{"cursor": <the cursor it sent>, "changes": []}`. **Why:** the cache class is generic and can't know about uploads; hits are plain reads; a short ended call must not skip changes.

**78. Memory watch, restart request and soak test, part 5e** (24 Nov 2026; the user approved the plan with its four defaults: "go").
- **What counts as memory:** the process's resident memory (working set / RSS), read once a minute; `tracemalloc` only in the soak test. **Why:** it is what the 400 MB rule in the plan means, and `tracemalloc` is too costly to leave on. An unreadable value never restarts.
- **The engine asks, the process owner acts.** The `memory` job pauses new uploads, waits for running uploads to finish (at most 30 minutes, then goes ahead; crash recovery settles a cut upload) and sets `Engine.restart_ready` and calls `on_restart`. It never stops itself or re-launches. **Why:** `stop()` called from an engine thread would join itself, and a re-launch belongs to `__main__`, which is step 8/9.
- **Restart history in `memory-restarts.json`, not `state.db`** (3 entries, replaced atomically). **Why:** no database format change after format 5, and it must survive the restart itself. *Rejected:* a `state.db` table.
- **1-hour cool-down** between restarts, so a process that is above 400 MB again right after a restart waits instead of looping; three in 24 hours is a Problem with the figures.
- **`memory.free_bytes()`** is built (for the HEIC "1 GB free" rule) but wired in step 8/9.
- **Soak test:** a short run in the everyday tests (allowance 64 KB of growth between the first and last quarter), thousands of uploads with `FLICKRSYNC_SLOW_TESTS=1` (allowance 128 KB; measured about 10 KB of drift over 3,000 uploads, 261 s). A test that injected a small leak checked that the short run catches it.

**79. Backups and recovery, step 6 in three parts** (24 Nov 2026; the user approved the plan with its five defaults: "go").
- **Three parts with a review stop each:** 6a local backups (`backup.py`), 6b start-up recovery, 6c the weekly Google Drive copy, Drive-space levels and the footprint report and test.
- **"Nothing changed" uses `PRAGMA data_version`,** not `total_changes`. **Why:** the engine has one connection per thread, and `total_changes` counts only a connection's own writes, so a backup job on its own connection would see nothing and skip every backup. `data_version` changes when any other connection commits. The settings and identity files' timestamps count too. After a restart the first backup is always made. *Rejected:* comparing file sizes or timestamps of `state.db` (in WAL mode the main file changes only at a checkpoint).
- **6a, as built:** one zip per backup (`state.db` by SQLite's online backup, `catalog.db` in the first backup of each day, the three settings files, and `backup.json` with row counts); checked (zip CRCs, `integrity_check`, row counts) before the rename; one automatic retry, a Problem after two failed runs, and a 15-minute wait before the next try. `manifest.json` holds each SHA-256, the last result and the test restore. Backups made before an update, import, restore, and **Back up now**, are never skipped; scheduled and shutdown backups are skipped when nothing changed. The scheduled job asks the engine's `heavy_ok(since=<last good backup>)`, so battery holds it until that backup is over 6 hours old.
- **Retention:** 8 recent, 7 daily, 4 weekly, the 2 newest never removed even under the size cap; backups beyond the newest two that hold the library list are rewritten without it. Only files named like this computer's own backups are ever deleted; a damaged file with such a name is left alone and not listed.
- **`before_migrate`** works on the database files, not on an open `Database`; if no backup can be made, the migration doesn't run.
- **Setting label:** `backup_to_drive` now reads "Weekly backup copy to Google Drive" (it said "Daily"; decision #77 made it weekly).
- **Still to do in 6b:** the settings last-good copy (written on every save; the plan promised it, the code doesn't have it yet). *Done in decision #80.*

**80. Start-up recovery, part 6b** (24 Nov 2026; the user said "go 6b" to the plan already in PLAN.md).
- **Two phases.** `recovery.startup` fixes files before `Database` is opened (a database can't be repaired while it is open); `Recovery.catch_up` and `finish` do the rest once it is. **Why:** the catalog snapshot import and the ledger replay need an open database, and the file moves need a closed one.
- **Only damage is acted on.** A file from a newer FlickrSync or held open is left alone. A missing `settings.json` with no copy anywhere is the defaults, not damage. A missing `login.json` is never restored (the user may have disconnected). **Why:** restoring an old token over a deliberate disconnect, or reporting a "recovery" on a normal first run, would be worse than doing nothing. *Rejected:* restoring every missing file.
- **Nothing is deleted, and a move is all or nothing.** Damaged files go to `damaged/<time>/` with their `-wal` and `-shm` (a stale WAL next to a restored database could corrupt it). If a move fails, the ones already moved go back. Sets older than 30 days go, except the newest.
- **Settings:** `Settings.save` writes `settings.last-good.json` every time; `Settings.load` uses it if the settings file is damaged (the damaged one is still kept as `settings.json.damaged`), and start-up recovery tries it before any backup. **Why:** it is newer than any backup and costs one small write only when settings change.
- **Catalog order:** shared snapshot (this computer's own included), else a backup that holds a catalog, else a full read from Flickr. Importing a snapshot uses `Catalog.import_snapshot` directly, because `SharedSnapshots.import_newest` skips the computer's own snapshot (right in normal running, wrong after a loss).
- **Ledger replay** is from the backup's time (60 s earlier), or from the beginning if no backup was usable. It marks files uploaded (`done`) or matched (`match`) only if their size is unchanged and they are still waiting, *Uploading*, in Review or a Problem; it leaves `start` lines with no end as *Uploading* with the fingerprint, so `Uploader.recover_interrupted` asks Flickr. It runs again after the rescan, because a file the backup never saw isn't in the index until then. Streamed and idempotent. **Why:** the ledger is the one record of uploads made after the backup, and the uploader's own crash recovery already knows what to do with an unfinished one.
- **Uploads wait** while `recovery.json` lists steps (`pause_reason()`); the file survives a restart.
- **Manual restore** keeps the current files in `damaged/`, makes a backup of them first when healthy, restores `state.db`, a catalog if the backup has one, and `settings.json`, and leaves identity and login alone. The CLI takes the instance lock so it can't run beside the app.
- **Not wired (steps 8 and 9):** calling `startup` before `Database` in `__main__`, `catch_up` / `finish` from the engine, `pause_reason` as the engine's pause hook, the banner and the Backups tab's Restore button, and `run.py --restore`. 

**81. The Google Drive copy, Drive space and the footprint check, part 6c** (24 Nov 2026; the user said "go 6c").
- **The copy is made from the newest local backup,** rewritten without `catalog.db` and `login.json`, so it needs no second database copy and the Flickr token never reaches Google Drive. It is checked (`verify_zip`), written under a temporary name, renamed, and its SHA-256 compared with the source. **Why:** the plan already said no catalog and no token; reusing the local backup keeps one code path for what a backup holds. *Rejected:* a fresh database copy for Drive (a second heavy read for the same data).
- **Weekly slot:** the latest Sunday 03:00 in the computer's own time (the *This computer* offset). Due when no copy was made since that slot, so a computer that was off runs it when it is next on. Skipped, and counted as done for the week, when the newest local backup is the one last copied and that copy is still in Drive. On battery it waits, counted from the slot (so the 6-hour rule starts Sunday 03:00).
- **Drive space needs no Google login:** `shutil.disk_usage` on the Drive path plus directory listings. Levels are the plan's (5 GB / 10%, 1 GB or next copy + 500 MB, a refused write). Almost full pauses the Drive copy and creating a package; full also pauses uploads (`blocks_uploads`). Nothing is deleted to make room. A refused write is recorded only when the error is "no space" (`ENOSPC`, `EDQUOT`, Windows 39/112); other write errors just retry in an hour.
- **Start-up fallback:** when no local backup restores a needed file, this computer's own newest Drive copy that passes is used; a damaged newer copy is skipped for an older one. The banner says to connect Flickr again. `startup` takes `drive_folder` for this.
- **Footprint:** `flickrsync/footprint.py` lists the data folder and the Drive folder against the Storage table and reports any name that isn't in it. `tests/test_footprint.py` runs the real backup and Drive-copy code against a moved clock: 40 days small in the everyday run, 70 days at full scale with `FLICKRSYNC_SLOW_TESTS=1` (past the 28 days where the 4 weekly rules are in steady state). It checks 600 MB local, 250 MB in Drive, no unknown names, retention counts that stop growing, and that five unchanged weeks write nothing to Drive. The shared snapshot, ledgers and drive indexes are not written by it; their own tests and the hidden-space model cover them.
- **Not wired (steps 8 and 9):** the engine jobs (`DriveBackups.run_scheduled` weekly with `heavy_ok`, `DriveSpace.check` every 6 hours), `drive_folder` passed to `startup`, `blocks_package` before `Packages.create`, `blocks_uploads` as an engine pause reason, the Backups tab's Drive card and options, "Restore this computer from a backup" on Setup (the pieces are `drivebackup.computers`, `copies`, `fetch`, `takeover_allowed`), and `run.py --footprint`.

**82. The time estimate, step 7** (24 Nov 2026; the user said "go" to the plan with its four defaults).
- **Parallel uploads:** per-file times are fitted, then divided by the concurrency seen in the last 7 days (total per-file seconds ÷ running seconds, between 1 and 4). **Why:** the spec's per-file fit would overstate the time with up to 4 uploads at once, and fitting it this way keeps the fit independent of how many ran together. *Rejected:* fitting bytes per running second directly (simpler, but it blurs a change in the number of parallel uploads).
- **Running time** is `running ÷ (running + paused + shared + off)`: idle and allowance waits are left out (idle is waiting for a drive or Review; the allowance is in the API floor), paused and off count against. **Why:** the estimate should answer "when will it be done if I carry on as I have", pauses included.
- **Files already checked and waiting upload in full;** only files not yet checked are multiplied by the recent upload share. This refines the spec's "left to check × share", which would understate files that had already passed the check.
- **Activity is written every 5 minutes** (and at shutdown); a gap over 2 minutes, also across a restart, is booked as *not running*.
- **Peer-claimed files** are already skipped (reason *Claimed by another computer*), so they are not in the working statuses; no special rule was needed. Problems are excluded too, because they wait for the user.
- **Range:** the estimate scaled by median ÷ 75th and median ÷ 25th percentile of bytes per running second per active hour (hours with at least 10 minutes running), shown only with 6 or more such hours.
- **Estimating:** under 20 uploads in 7 days or under 1 hour running gives the state `estimating` with a rough figure; with no upload to learn from, no figure.
- **No new tables or files;** `activity_hours` gets at most 24 rows a day (kept 90 days).
- **Not wired (steps 8 and 9):** the engine's 5-minute job and its recalculation when a folder goes online or offline, the `ActivityClock` ticks (and `close` at shutdown), `finish_t` into the heartbeat, the server endpoint and the Overview card.

**83. Step 8: setup checks, autostart, start-up files and wiring** (24 Nov 2026; the user said "go" to the plan with its four defaults).
- **Scope:** all non-HTTP wiring (the real job list, start-up and shutdown order, the hooks left open by steps 5 to 7) is in step 8; step 9 is only the server, dashboard and local API. **Why:** each earlier step listed its unwired pieces under "steps 8 and 9"; wiring them before the server keeps step 9 to HTTP and screens, and the whole app can be tested end to end first. *Rejected:* leaving the wiring to step 9 (one very large step).
- **New module `services.py`** holds the wiring so `__main__.py` stays thin. **New small file `setup.json`** (under 5 KB, replaced in one step), added to the Storage table first.
- **Windows autostart** stays the `.vbs` in the Startup folder (`pythonw`, below-normal priority).
- **Five parts with a review stop each:** 8a setupcheck, 8b autostart, 8c start-up files and `__main__`, 8d services, 8e end-to-end test.
- **Real-machine checks (read-only):** how Google Drive for desktop marks online-only files, whether folder times update on its FAT32-reporting `G:`, and that `venv` and the `pillow-heif` wheels work with this Python.

**84. Code review of 24 Nov 2026: nine findings** (the user said "fix all nine").
- **Fixed:** (1) people-tag removal now also covers PNG and TIFF: the XMP is cleaned and padded with spaces to the same length (PNG `XML:com.adobe.xmp` text chunks with a new checksum; TIFF tag 700, classic and BigTIFF, both byte orders); a compressed or unparseable XMP becomes an empty packet (a `zTXt` one becomes a private zeroed chunk); a PNG or TIFF that can't be read raises `StripError`, as a JPEG does. **Why same size:** the upload size must be known exactly and nothing is written to disk. (2) A SQLite error other than "not a database" at start-up (disk I/O, unable to open, read-only, locked) is *unreadable*, not *damaged*, so a healthy `state.db` is never replaced from a backup because of a flaky volume. (3) `Recovery.finish(..., online_folders=)` and `rescan_pending(db, online_folders)` ignore folders whose drive is unplugged, so uploads aren't paused until it returns (it is scanned in full then; the matcher covers files the replay couldn't see). (4) The ledger is written outside the uploader's lock (a separate write lock), so a stalled Drive folder no longer stops the workers. (5) A full ledger queue drops a `fail` line first, then the oldest, and logs the first drop. (6) `make_due` no longer makes a heavy job look 6 hours overdue on battery. (7) Backup names get a later minute if the name exists, so no backup is replaced. (8) `Backups.pin()` keeps the backups a restore will use out of the safety backup's retention.
- **Not changed: automatic parallelism staying at 2 on a fresh start.** This is the documented rule (decision #73, "Unknown below-level means hold": the first error measures level 1, then the climb is judged against real numbers). The review took it as a bug. **Open for the user:** if you want it to climb without an error first, the plan's rule changes (for example, measure level 1 for one window after start-up).
- **Tests:** 19 new; 958 quick tests pass.

**85. Automatic parallelism probes up from 2** (24 Nov 2026; the user chose the recommended option after a code review noted that it never left 2 without an error). This replaces the "unknown below-level means hold" rule of decision #73.
- **Rule:** with no rate measured for the level below (a fresh start at 2), the first valid 10-minute window may step up one level, judged against the current level's own rate. A step that isn't at least 15% faster goes back down and the probe waits an hour (`PROBE_BACKOFF_S`); the saturation and API-allowance checks still apply. After an error the normal climb from 1 is unchanged.
- **Why:** on a healthy connection the old rule never went above 2. *Rejected:* measuring level 1 first (10 slow minutes at every start, since rates are kept in memory only), and keeping the old rule.
- Nothing new is stored.

**86. Step 8a: the Setup checks** (24 Nov 2026).
- **`setupcheck.py` takes everything from outside** (processes, file system, Flickr, clock), so nothing runs by itself and the tests need no real Drive or network. The ten steps are *worked out when asked* from a `Facts` record; only the last Drive test, final check and health check are kept (`setup.json`). The chosen location stays the `drive_location` setting. **Why:** a stored step state can go stale; the facts are cheap to read.
- **The echo (Drive test item 6)** is a token in the heartbeat while this computer is in Setup (`setup_token`, `setup_token_t`) and a `seen_tokens` list (at most 5) in the other computers' heartbeats, rebuilt from the heartbeats each time, so an expired or withdrawn token leaves every file. Only these three extra fields are accepted. Needs one heartbeat round trip each way (about 2 to 3 minutes), well inside the 10-minute wait.
- **"Stored the right way":** `shared` online-only is a blocker; another folder kept offline is a warning; a system that can't say (and macOS/Linux, until checked on real machines) is "can't tell", not a failure. Windows placeholder attributes and macOS `SF_DATALESS` are the signals; **still to verify against real Google Drive** (on the check list).
- **Install for me** is three fixed commands (venv if missing, `pip install --no-cache-dir pillow pillow-heif`, and an import check), no shell, no input, never in the code folder; one run at a time, output bounded to 200 lines.
- **Dry run:** `Matcher.dry_run` runs the same decision as a real check on up to 5 files spread over the waiting ones, writing no status, claim, ledger line or statistic. It may look up a size on the image server (cached like any other lookup) and fingerprints files up to 20 MB for the peer and decision checks.
- **Not in 8a:** the endpoints and buttons (step 9), the autostart switch (8b), and calling `Heartbeats.write(extra=...)` and `SetupEcho.observe` from the engine (8d).
**87. Spec wording: people-tag removal covers PNG and TIFF** (24 Nov 2026; the user said "spec wording next").
- `FOR-OTHER-APPS.md` 11.6 said PNG isn't cleaned; since decision #84 it is. The section now says JPEG, PNG and TIFF (the XMP replaced in place at the same size, an empty packet if it can't be parsed) and that IPTC keywords and other metadata outside the XMP are unchanged. A line in the change list records it as a v1.6 clarification.
- **Why no version bump:** *Versions* makes only format changes (fields, tables, meanings) minor or major; this changes what FlickrSync does to an upload, not a file or API another app reads. The copy in `spec/v1/` is identical (a contract test checks).
**88. Flickr's upload error codes (review finding 9)** (24 Nov 2026; read from Flickr's upload and `flickr.test.login` documentation pages).
- **What was wrong:** the code treated 7, 8, 9 and 10 as login errors (they are *video upload limit*, *filesize too large*, *duplicate detected* and *not a valid URL*), so one rejected file paused every upload; 11 (*fetch from external image failed*, a URL-upload code) counted as temporary; and code 0, which Flickr uses for *video uploads temporarily disabled*, was also what a malformed failure reply turned into.
- **Now:** 6 pauses (upload limit); 96 to 100 pause as a login problem; 95 pauses with its own message; 0, 3, 14, 105, 106 and "no code" (`UNKNOWN_CODE`, -1, in `flickrclient`) are temporary, tried at most 6 times and then a Problem, so a file Flickr keeps failing on doesn't wait for ever; every other code is a Problem for that file only, with Flickr's message. A reply whose code is text ("98") is read as a number.
- **Network and HTTP errors are unchanged** (retried without a limit, since the network may simply be down).
- **Open (needs the real service, read-only):** code 9 says it returns the existing item's ID (`duplicate_photo_id`), but the page doesn't name the XML element. If it behaves as documented, a duplicate could be skipped as "already on Flickr" instead of being a Problem. Left as a Problem for now (the safe choice: nothing is uploaded again).

**89. IPTC keywords that name a person are blanked** (24 Nov 2026; the user chose option A).
- **Why:** old tools (older Picasa, Windows Photo Gallery) write a person's name as a plain IPTC keyword, which decision #70 had left out of scope, so the name could reach Flickr as a tag (safety rule 13).
- **Rule:** in a JPEG's Photoshop APP13 block, and a TIFF's IPTC (33723) or Photoshop (34377) tag, each keyword record (2:25) that is a `People|` branch or equals (ignoring case) a person name found in the file's XMP is overwritten with spaces. The file keeps its size and every length field stays valid; no other record changes. Text is read as UTF-8, else Windows-1252.
- **Why only names from the XMP:** an IPTC keyword on its own can't be told from "Beach". Blanking every keyword (option B) would strip ordinary tags; leaving it (option C) leaves rule 13 open.
- **A damaged IPTC or Photoshop block** raises `StripError` (a Problem), like a damaged header, since it can't be known to be free of names.
- **Not covered:** a person named only in IPTC with no XMP people data; a PNG's `Raw profile type iptc` text; names from an XMP block that had to be dropped; data after the image end.

**90. Start at login takes effect at the next login; the entry runs the interpreter** (24 Nov 2026; the user asked for this wording and the Setup change).
- **No second copy.** Turning on start at login (Setup step 9, Settings, or `--install-autostart`) writes the entry only; it starts nothing, because FlickrSync is already running. The dashboard says so: "Takes effect at your next sign-in", and the status reads "On · from your next sign-in" until the app has started once from the entry (`--from-login`). A Linux command-line install with no desktop starts the service now only if FlickrSync isn't running. The plan's earlier `enable --now` is dropped.
- **The entry runs `<python> <code folder>/run.py --from-login`** (FlickrSync's venv Python when HEIC is installed, else the system Python, `pythonw` on Windows), not the start-up file, so no console window flashes at login. It still survives `git pull`. `run.py` lowers its own priority on every system, so the entry doesn't try to.
- **Marker and out-of-date.** Every file we write has a marker with the code folder and interpreter. A file without it is never touched. An entry is *out of date* if the folder or interpreter is gone or isn't what FlickrSync would use now; Settings and Setup offer **Fix**, which rewrites our own file.
- **Setup shows only the button on the system you are on** (no command, no copy button, no "turn off" command; Settings has the switch). The commands show for the other systems only.
- **Fixed commands only:** none on Windows and macOS (a loaded LaunchAgent keeps running; the file just isn't loaded again), and `systemctl --user daemon-reload` / `enable [--now]` / `disable` on Linux. Never `disable --now`, so turning it off doesn't stop the running app. No input from the page (safety rule 4: only the start-at-login entry, plus `autostart.json`, is written).
- **For 8c:** `run.py` accepts `--from-login`, calls `Autostart.record_login_start` once it is up, and a second instance that finds the single-instance lock held must exit with code **0**, or `Restart=on-failure` would loop.

**91. Step 8c: single instance, start-up order, flags and start-up files** (24 Nov 2026; the user took the defaults).
- **Single instance** by an OS-held lock file in the data folder, so a crash can't leave it stuck. A second launch opens the running copy's dashboard and exits with code 0 (required by #90's `Restart=on-failure`). The browser opens only on a manual start.
- **Port (decided for step 9):** `localhost:8765` first, then the next free port up to 8774, published as `dashboard_url` and in `instance.json`.
- **`--restore`, `--import` and `--install-heic` need FlickrSync closed** (they refuse while it runs and hold the lock). Reason: they replace the databases or the environment the running app is using. `--footprint`, `--backup-now`, `--new-computer-package` and the autostart flags may run beside it.
- **The start-up files never create the Python environment** (safety rule 7: only "Install for me" or `--install-heic` does). `PLAN.md` said "creates ... on first use"; corrected.
- **A re-launch after `restart_ready`** releases the lock first and starts the new process with an internal `--after-restart` flag that waits up to 30 s for the lock and opens no browser.
- **The services come in through an injected factory** so 8c is testable before 8d writes `services.py`.

**92. Step 8c review follow-ups** (25 Nov 2026; the user said go).
- **`--new-computer-package` needs FlickrSync closed** (it moves from the "beside the app" list of #91): opening the databases could migrate them under a running older copy. The dashboard makes the package while the app runs.
- **A launch retries the lock for 0.6 s** and, if the holder has just gone, takes it, so a status probe or a copy that is closing can't make a real launch say "already running" and exit.
- **Signals are caught from the moment the lock is taken**, so a SIGTERM during start-up still runs the shutdown order. A failed re-launch is logged and reported, never a traceback. Two command flags together are an error. `InstanceLock.held` is public.

**93. Step 8d plan: `services.py` in three parts** (25 Nov 2026; the user said go).
- **Split:** 8d-1 the object graph and the `Services` methods; 8d-2 the engine jobs by group; 8d-3 the hooks and pause rules. A review stop after each.
- **Intervals** are named constants in `services.py`, taken from the plan; no new settings.
- **Real-service checks** (code 9 duplicate, Drive process name, and the rest) stay on the decision checkpoint before step 9; 8d changes none of them.

**94. Step 8d-2: the engine's jobs** (25 Nov 2026; the user said go).
- **Where:** `flickrsync/jobs.py` (`Jobs(services).install()`), so `services.py` stays the object graph. Intervals are named constants at the top.
- **Scanning:** a first scan of a new folder, then a quick rescan every *Quick rescan* minutes (every *External rescan* minutes for a removable drive). An upload-once folder is scanned only the first time. A watched folder is read in full every 6 hours (heavy), and at once when its drive comes back. A drive that isn't there is tried again only after its own interval, so it isn't polled every 30 seconds. Because plug-in is noticed by an attempted scan, a removable drive is noticed within its rescan interval (15 or 360 minutes), not at the moment it is plugged in; this lets drives sleep.
- **Library:** the first read (a shared snapshot first, else all of Flickr), the refresh every 5 minutes, and the weekly re-read: the earliest `catalog-reread` claim wins after the claim wait; the loser (or an unfinished or suspicious read) waits an hour. The winner makes a snapshot afterwards. Every page of a read waits while this computer's hourly API allowance is used up.
- **Held on battery** (decision #77): the full rescan, the weekly re-read, snapshot writing, backups, the Drive copy, matching and hashing (`check`), hashing in Review, and the daily housekeeping. Uploads and claims are not held.
- **Pauses:** only `claim` stops while uploads are paused (the others read or write only FlickrSync's own and shared data). A heartbeat that can't be written pauses uploads ("unreachable"); a heartbeat showing another machine using this computer's ID pauses them ("clone"). Both clear themselves.
- **Not wired yet (8d-3 or later):** `Recovery.finish` and its pause, `blocks_uploads` / `blocks_package`, the `allowed` hook for `LocalApps`, the HEIC 1 GB rule, and reuse of other apps' fingerprints when hashing. The shared drive indexes (`DriveIndexes`, `KnownDrives`) are not written by any job; they need a decision (see STATUS).

**95. Answers to the 8d-2 questions and the checkpoint, and step 8d-3** (25 Nov 2026; the user said go, taking every recommended default).
- **Drive indexes and known drives are wired** (a `drives` job every 10 minutes, catalog group). For a removable drive that is there it tells the other computers the drive's label, our folders on it and their mode, and the upload-once results, a line only when something changed. It writes the drive's file list at most weekly, once more after the drive is unplugged (from what was known while it was there), and only if no other computer's copy is newer. A drive that is missing is never asked (so it can sleep). Adding a folder from another computer's suggestion (`prefill`) is step 9.
- **Another app's fingerprint saves hashing.** When the uploader would read a file to fingerprint it, it first asks `LocalApps.fingerprint` for the same volume, path, size and modified time; only an exact 20-byte answer is used, and any failure means "hash it". It can't cause an upload (safety rule 11). `FingerprintLookup` now holds a lock and allows use from several threads.
- **Pause reasons** now come from one place (`RealServices._refresh_pauses`, run every 15 seconds and after the Drive-space check): no login, no Drive folder, the shared folder missing, a newer major format, recovery still running, and a full Google Drive. The engine is woken only when one changes. A failed heartbeat write is also passed to `DriveSpace.write_failed`, so a full Drive is told apart from a missing folder.
- **Recovery** has its own job: while a restore is still finishing it runs `catch_up` again (safe) and `finish` with the folders that are there, then clears the pause.
- **The other apps' exchange** may touch a removable drive's folder only while that folder's drive is known to be there (it was not found missing at its last scan).
- **HEIC:** two conversions at a time only with 1 GB of free memory.
- **Open items from the checkpoint, answered:** (a) Flickr code 9 stays a Problem until it has been checked on the real service. (b) The real-service check pass comes before step 9, starting with how Google Drive marks online-only files. (c) A real Python 3.10 run before step 10; a real macOS or Linux run after the Windows release.

**96. Step 8e: how the whole app is tested** (25 Nov 2026; the user said go).
- **A fast clock, real threads.** The end-to-end test gives the services a clock that runs 600 times faster than the wall clock, so the 2-minute claim wait and the 30-second job intervals take fractions of a second, while the engine, the upload workers and the databases are the real ones. Only Flickr is fake. The test wakes the engine every 50 ms, because the engine sleeps in real seconds.
- **"Nothing uploaded twice" is checked across a real shutdown and start** on the same data folder, using `__main__`'s shutdown order (stop, flush the ledger, shutdown backup, close).
- **The slow tests are part of this step.** All 1,201 passed in 692 s with the engine fully wired (footprint 328.9 MB locally after 70 simulated days against 600 MB; 78.1 MB per computer in Google Drive against 250 MB). They run again after step 9 and before a release.

**97. Code review after step 8d: six findings fixed** (25 Nov 2026; the user said go).
- **Matching job** (`check`): it asks to run again at once only after real progress (200 files checked), not when 200 files merely couldn't be checked now, which could spin the CPU.
- **Pause reasons** are worked out and given to the engine under one lock, because four threads call `_refresh_pauses`; before, an older answer could overwrite a newer one (a stale "Google Drive is full").
- **`is_removable` uses the cached volume lookup** (ten minutes), so scan ticks, hashing and uploads no longer ask the system about a drive each time, which could wake a sleeping external drive.
- **Jobs take one copy** of `snapshots`, `claims`, `decisions`, `peer_ledger`, `uploader`, `heartbeats`, `settings_sync`, `remote_apps`, `local_apps` and `drive_space` and return quietly if it is gone, because `rewire()` can replace them while a job runs.
- **`_app_allowed` works before the jobs exist** (`self.jobs` starts as `None`).
- **`rewire()` clears the "unreachable" pause** (`Jobs.shared_changed()`), so it can't hide "Choose your Google Drive folder". A new failed write sets it again.
- **Test flake found on the way:** the end-to-end test missed a new file about one run in five, because the folder's modified time did not change from a quick rescan's point of view (the test's fake clock is ahead of the real file times). The test now sets the folder's time explicitly; 10 runs in a row pass. The app itself is unchanged by this.

**98. The real-service check pass runs on a test setup** (25 Nov 2026; the user has a test Flickr account and a test Google Drive).
- **Everything separate:** a test Flickr account, a test Google Drive account (signed in beside the real one in Drive for desktop) and a test data folder (`FLICKRSYNC_DATA`, for example `C:\FlickrSyncTest`). Nothing from the real setup is shared with it.
- **Three groups, in this order:** (1) local and Google Drive checks, no Flickr account; (2) read-only Flickr checks (only the allowlisted calls and HEAD requests); (3) checks that upload to the test account, behind a guard that refuses unless the logged-in account ID is the one given. The test account's photos can't be deleted by FlickrSync's key (rule 2), so they are removed by hand.
- **The helper is `tools/realcheck.py`**, outside the app, standard library only, so the app's safety scan is unaffected. `drive` and `versions` work only in a location holding a marker file made with `--init`; `fs` writes one temporary folder of its own and removes it. Reports are saved as `realcheck-<command>.txt` (git-ignored).

**99. Google Drive "available offline" is confirmed by the user, and Setup finds Drive by its real label** (26 Nov 2026; real-service check on a test Drive; the user chose option 1).
- **Finding:** on Drive for desktop on Windows, online-only files show the same attributes as offline ones (plain "normal", real sizes), so `cloud_state` says "local" for everything. The first 4 KB read is slow once and fast afterwards for offline files too, so timing can't tell them apart either. Rejected: a read-timing check (false results), and digging in Drive's own settings database (fragile, unsupported).
- **Decision:** on Windows and Linux the Drive test's "Stored the right way" check fails until the user ticks *I set shared to Available offline*; the tick is kept per Google Drive location in `setup.json`. macOS still reads the file-provider status. The rest of the safety net is unchanged: a really online-only `shared` shows up as slow or failed reads, which pause uploads under the unreachable/stale rules. This cannot be verified, and the plan says so.
- **Finding:** Drive for desktop labels its Windows volume with the account's address and " - Google Drive" (cut at 32 characters), not "Google Drive", so `drive_roots` found nothing. It now accepts both forms (the address form needs a `My Drive` folder); two accounts give two places. The label holds an address, so it is never stored or shared.
- **Not decided:** the Drive-space levels read the volume's free space, which on the test Drive was far off the account's real use (4.79 GB used against 0.14 GB). Left as written until the same figures are read from a real Drive.

**100. Step 9 starts before the rest of the real-service checks; step 9 in six parts** (26 Nov 2026; the user asked to postpone the checks and move on, being away from home).
- **Overrides #95(b)** ("the real-service check pass comes before step 9"). The checks are postponed, not dropped: they resume just before step 10, together with the real Python 3.10 run. Still owed from them: the read-only Drive run on the real G: Drive and the account's used storage (the Drive-space levels), the `versions` observations, Flickr groups 2 and 3 (read-only checks, then uploads to the test account), the macOS dataless flag.
- **What step 9 depends on them for:** only the Backups tab's Drive card, built on the current Drive-space logic and revisited after the real-Drive check. Code 9 (*duplicate detected*) stays a Problem (#95a).
- **Six parts, a review stop after each:** 9a server core, 9b Overview, Skipped and Folders, 9c Review, Backups and Settings, 9d Setup, 9e the local API, 9f the final check. The local API comes last because nothing depends on it.
- **Defaults taken for the design:** one plain `dashboard.html` (no framework, build step or outside files, so it works offline); the page polls and the server sends only what changed, with polling paused while the tab is hidden (no websockets: the standard library server doesn't suit them); the standard library's threaded server with a cap on simultaneous requests (memory stays flat); a new `views.py` holds each tab's read-only data so it is testable without HTTP; capped paging on Skipped; each screen is checked against the mockup, using a browser tool only after asking.

**101. Step 9a, the server core** (26 Nov 2026; the user said "go" to the saved plan).
- **`server.py`:** standard-library threaded server on 127.0.0.1 only; the first free port from 8765 to 8774 (none free: FlickrSync runs without a dashboard and logs it). Every request needs a Host of `127.0.0.1:<port>` or `localhost:<port>`, and any `Origin` must be our own. Every POST needs the header `X-FlickrSync-Dashboard`, a JSON content type and a body of at most 1 MB (refused unread when larger). At most 8 requests are handled at once; the ninth gets a bare 503. A failing route answers 500 with no details. Responses carry `no-store`, `nosniff`, no framing and a policy that allows only the page's own inline script and style.
- **State:** `GET /api/state?since=<version>&epoch=<id>` sends only sections whose JSON changed since that version; a different `epoch` (the app started again) sends everything. The server keeps only each section's JSON text. 9a has one section, `app` (`views.py`: version, computer name, whether the engine runs, the pause reason, restart pending).
- **Port reuse:** `SO_REUSEADDR` is off on Windows, where it would let another program share the port.
- **Wiring:** `RealServices.start()` starts the dashboard after the engine and sets `dashboard_url`, which `__main__` already publishes in `instance.json` and opens; `stop()` closes it first. Tests set `services.SERVE_DASHBOARD = False` in `tests/support.py` so they never bind the real ports.
- **Page:** `dashboard.html` is a shell (seven tab names, the pause and "not answering" banners, polling every 3 s visible and 30 s hidden, one poll chain only). The tabs' content arrives in 9b to 9d.
- **Not here:** the local API's `/api/v1` (9e, with its own header and token checks); `/api/v1/...` answers 404 for now.
- **Review of 9a (26 Nov, six findings, all fixed):** (1) every answer now sends `Connection: close`, so no idle keep-alive socket can hold one of the 8 slots and make a second tab see 503 (the page polls every 3 s, so keep-alive saved almost nothing); a refused POST's small body (up to 64 KB) is read first so closing can't reset the reply, and the 503 path reads the request before answering; (2) more than 20 query fields answers 400; (3) the state reply carries `full` and a `removed` list, so a section that goes away is dropped by the page; (4) reading the state and recording it is one step under the tracker's lock, so two tabs can't apply an older reading over a newer; (5) a failed start frees the port, both in `Dashboard.start` and in `_start_dashboard`.

**102. Step 9b, Overview, Folders and Skipped** (26 Nov 2026; "go").
- **Data and routes:** `views.py` (read-only: `app`, `overview`, `folders` and the cached `lists` are the state's sections; the skip log is paged by `GET /api/skipped` and streamed by `/api/skipped.csv`) and `api.py` (the routes). Routes: `pause`, `scan-now`, `retry`, `folders/add`, `folders/remove`, `folders/rescan`. None can delete or edit anything on Flickr, change a setting or touch a file; a test checks the route names.
- **Lean:** totals come from the running counters; the folder counts from the `totals` table; the recent, problem and activity lists are read at most every 15 s however many tabs ask; the skip log counts come from the counters plus the archive, and a count query runs only for a text search. The page builds everything with `textContent` (a file name can never become markup).
- **Skipped:** 50 rows a page, paging stops at 10,000 entries (narrow the filter or download the CSV); the CSV is written in pieces of 1,000 rows with keyset paging (never the whole log in memory), with a byte-order mark so Excel reads it as UTF-8. `server.Download` sends it without a length and ends the connection.
- **A request thread's database connection is closed** when the request ends (`Dashboard(cleanup=db.close_thread)`), because the database keeps one connection per thread and each request runs in a new thread.
- **Pause uploads** is a pause reason (`user`) held in memory only: a restart resumes. **Scan now** makes the scan jobs due. **Retry** puts a Problem file back to *waiting to be checked*, so it goes through every normal check again.
- **Rescan for new files** is a *full* scan, done by the scan job (the folder's own time can't be trusted to the second, and nothing else watches an upload-once folder).
- **Found while building:** nothing ever set `folders.completed_t`; the scan job now sets it once, when an upload-once folder is scanned and has nothing waiting, in a problem or in Review.
- **Not in 9b (deferred on purpose):** the *Known drives from your other computers* card on Folders (with `drives.prefill`) and *Requested by other apps* (there are no requests until the local API, 9e) go to 9d and 9e. The "Now uploading" card's per-file progress and speed need a live-progress object the uploader doesn't keep yet; Overview shows the status line's count of files uploading instead. Memory and CPU in the status bar are not shown.
- **Checked:** the server, data and routes are tested through real services and HTTP (26 tests). **The page itself has not been opened in a browser** (the plan says to ask before using a browser tool; 9f). Node.js was installed afterwards and the script passes `node --check`, which finds typos only.

**103. Code review of 9b: six findings** (26 Nov 2026; the user said "fix all six").
- **Retry never touches an interrupted upload.** A Problem from an interrupted upload (Flickr's answer was lost) now carries the reason code 12 (*Upload interrupted*), and `retry_problems` skips it, by ID too. Only "It's on Flickr" or "Upload again" (`resolve_interrupted`) settles it, so a blind retry can't upload the same file twice (safety rule 8's spirit; PLAN.md, *interrupted uploads*). No schema change: `reason` already existed.
- **Completed date stays (not changed).** PLAN.md already says the first completion date is kept, and the Folders tab's state comes from the counters, so a rescan that finds new files already shows "Uploading" and hides the date. The review's finding is answered by a test, not a change.
- **A rescan request is kept until a scan finishes OK** (an offline drive or a stopped scan keeps it; it is tried again at the usual interval) and the request set has a lock.
- **CSV skip-log paging:** not a bug: `t` is NOT NULL in both tables. A comment says so.
- **CSV cells** starting with `=`, `+`, `-`, `@`, tab or return get a leading `'` so spreadsheets show text.
- **Downloads** that break part-way end with a visible "EXPORT INCOMPLETE" line, and one that runs over 10 minutes is ended the same way; a stalled reader was already cut off by the 15 s socket timeout.

**104. Folder picker: Browse opens the system's own folder window (option A)** (27 Nov 2026; **changed by #105: no path box, and `python3-tk` is no longer optional**; the user asked for File Explorer-style folder selection, saw both options, and chose A).
- **Chosen:** **Browse…** on the Folders tab opens the operating system's folder dialog (on Windows the "Select Folder" window File Explorer uses), through `tkinter` from the standard library. **Rejected (B):** a folder browser drawn inside the page. It needs no `tkinter` and looks the same everywhere, but it adds a route that lists folder names and looks less like Explorer. It stays the fallback idea if the system dialog ever proves unreliable.
- **A child process, not a thread.** `POST /api/folders/browse` (no body accepted, the usual POST checks) starts `python -m flickrsync.pickfolder`, which opens the dialog in front of the browser and prints the path. This keeps `tkinter` out of the main process (memory stays flat, no import at start-up) and gives the dialog its own main thread (macOS needs that). One dialog at a time, closed after 5 minutes.
- **It only selects.** The route returns a path as text or "cancelled". The path is shown as plain text; the user still presses Watch or Upload once, and the normal folder checks run. Nothing is listed, read, created or changed by the dialog (safety rule 4 unchanged).
- **`python3-tk` is optional and never installed by FlickrSync.** It is a system package; "Install for me" stays limited to FlickrSync's own venv with `pillow` and `pillow-heif` (safety rule 7 unchanged). Setup step 1 gets an optional **Folder picker** line (`tkinter` imports and, on Linux, `DISPLAY` or `WAYLAND_DISPLAY` is set) with the fix `sudo apt install python3-tk` and **Check again**. If it isn't available, Browse is hidden and typing the path works as before. Windows and macOS need nothing extra.
- **Documents changed:** `PLAN.md` (dependencies, *What you need*, *Getting Python*, *Folders and drives*, the Folders tab, Setup step 1, Files list), `CLAUDE.md` (module list), the Folders, Setup and Setup-first mockup pages, `MOCKUP.md`.

**105. No path text boxes: Browse is the only way to choose a folder** (29 Nov 2026; the user asked to remove the Folders tab's path box, and chose to apply it to every path box).
- **Chosen:** the Folders tab's Add-a-folder bar, Setup step 3 (both boards) and Settings' **Google Drive location** have no path text box. A **Browse…** button opens the system's folder window (decision #104); the chosen path is shown as plain text. It changes #104's fallback: **Rejected:** keeping a typed-path box when Browse isn't available.
- **Linux without `python3-tk`:** Browse is replaced by a note with the fix (`sudo apt install python3-tk`) and a **Check again** button, as on Setup step 1. The Setup **Folder picker** line is no longer "optional": it is needed only to add or change a folder, and it never stops anything already running. Windows and macOS are unaffected.
- **Safety:** unchanged. The route still only returns a chosen path, which then goes through the normal folder checks (safety rule 4). Not built yet: `dashboard.html` and the picker code come later.
- **Documents changed:** `PLAN.md` (dependencies, *What you need*, *Getting Python*, *Folders and drives*, Setup step 1, the Folders tab), the Folders, Settings, Setup and Setup-first mockups, `MOCKUP.md`.

**106. Folder picker: code review fixes** (30 Nov 2026; `/code-review` of `edadf34` found one real issue and four small ones; the user said "go, fix all five").
- **A window that can't use `tkinter` turns the note on.** The quick check can pass (`find_spec`) while the real import or screen fails. The child now exits with code 2 in that case, and the picker treats it as *unavailable*: the page shows the `python3-tk` note and Check again, instead of a 500 "closed unexpectedly" on every press.
- **A timeout is not a cancel.** A window nobody answered in 5 minutes now answers 408 "The folder window timed out…" and the page shows it.
- **The Browse button catches a failed request** (for example the server restarting) and says so.
- **The add-folder error** now says "Choose a folder with Browse" (there is no path box).
- **The child is a standalone script,** `flickrsync/folderwindow.py`, run with `python -I`: it imports only `tkinter`, so nothing in FlickrSync (config, log) runs in a second process, and our `PYTHONPATH` no longer replaces the user's. A test checks the command and that the script mentions no FlickrSync import.
- **Documents changed:** `PLAN.md` (Folders and drives, Files list), `CLAUDE.md` (module list).

**107. Step 9c plan: three parts, Review then Backups then Settings** (30 Nov 2026; the user approved the plan as written).
- **Chosen:** 9c is split into **9c-1 Review, 9c-2 Backups, 9c-3 Settings**, each with a review stop and a `/code-review` (the same habit as 9a and 9b). **Rejected:** one review stop for all of 9c (too much to review at once).
- **Order:** Review first (the tab the user will use most), Settings last (the biggest).
- **Settings are saved with a Save button,** not the moment a value changes, so there is a clear "saved" state. **Rejected:** applying each setting as it is changed.
- **Disconnect and Restore ask for confirmation in the page.** Disconnect only removes this computer's saved Flickr login; it never touches Flickr. Restore restarts FlickrSync the way `--restore` does.
- **Also in 9c-1:** the interrupted-upload buttons "It's on Flickr" and "Upload again". **Left to later parts:** Browse on Setup step 3 and the Setup *Folder picker* line (9d), the pairing card for other apps (9e).
- **Documents changed:** `PLAN.md` (*Build order*).

**108. Review previews: store each photo's secret (option 3), spec v1.7** (30 Nov 2026; the user saw the three options and the costs, and chose option 3).
- **The problem:** the library list kept only the *original* secret, which builds the original's address but not a small preview's. Showing the Flickr candidates next to the local file (the plan for the Review tab) needs the photo's ordinary secret.
- **Chosen (option 3):** store `photos.secret` in `catalog.db` (format 2, forward-only migration with the usual backup first) and in the shared snapshot (spec v1.7, `meta.format_minor` 6, `v` and `user_version` stay 1; a snapshot written before it simply has no such column, and importing one never removes a known secret). **Rejected:** (1) no Flickr previews, only details and an **Open on Flickr** link (cheapest, kept as the fallback state); (2) loading each candidate's full original and shrinking it in the page (megabytes per candidate, likely to fail for private photos).
- **No extra API calls.** `people.getPhotos` already returns `secret` with each photo; `parse_item` now keeps it. The migration sets `secrets_pending`, which brings the weekly full re-read forward once (about 450 calls, one computer, the existing claim protocol); a full read or a newer snapshot with minor 6 clears it. A newly learned secret also makes the shared snapshot worth rewriting.
- **Footprint:** `catalog.db` 23.1 MB at full scale (limit 35); the snapshot grows about 1 MB; the footprint test still passes (78.1 MB per computer in Drive, limit 250).
- **The page may load images from `https://live.staticflickr.com`,** the one outside address in the content-security policy (images only, no scripts or connections). Whether Flickr serves a preview of a **private** photo to a browser that isn't signed in is unchecked; the page shows "No preview" and an **Open on Flickr** link if not. Added to the real-service checks.
- **Review decisions:** recorded in the shared decisions first (so the other computers apply them), then applied here; refused if the shared folder can't be written. Files on external drives are fingerprinted at decision time. **Mark all as already on Flickr** takes only files with exactly one live candidate. Bulk stops after 500 files or 20 seconds.
- **The interrupted-upload buttons** ("It's on Flickr", "Upload again") are on the Problems list; Retry still never touches an interrupted file.
- **Documents changed:** `FOR-OTHER-APPS.md` (and its copy in `spec/v1/`, the schema and sample), `PLAN.md` (Review tab, Files, Build order, Storage), `CLAUDE.md`, `MOCKUP.md`.

**109. Code review of 9c-1 (30 Nov 2026): six fixes** (R173).
- **A snapshot without secrets can't end the wait for them.** A computer that upgraded but hasn't re-read the library writes snapshots stamped minor 6 with empty secrets. Importing one now clears `secrets_pending` only if at most 1% of photos still lack a secret (`Catalog._secrets_known`).
- **Review decisions are made one at a time, and checked again just before they are shared.** A file settled while it was being read (a double click, another thread) is no longer announced to the other computers.
- **"Same, skip" needs a live photo.** A candidate deleted from Flickr is refused with 400 (the page already hid the button).
- **A preview never causes an error page.** Any decoder error means "No preview". Without Pillow the raw picture is sent only up to 4 MB (was 8) and under the same two-at-a-time limit as decoding, so memory stays flat.
- **The Review tab reloads only when the Overview's count changes, and one reload at a time**, so a mismatch between the two counts can't cause a reload every 3 seconds and a slow answer can't overwrite a newer one.
- **Not changed:** the review worried that a failed full read for the secrets would retry every tick. It doesn't: the existing hold after a failed or suspicious read (`_hold_until`) is checked first. A test now covers it.

**110. Step 9c-2, the Backups tab: how it was built** (30 Nov 2026; R178).
- **Restore happens at the next start, not inside the running app.** Windows can't replace an open database, so **Restore and restart** writes `restore-request.json` (one small file, deleted as soon as it is read, ignored if over two minutes old) and closes FlickrSync the same orderly way as a memory restart. The new copy applies it before opening the databases, then runs the normal catch-up (ledger replay, rescan). A failed restore is removed first (no loop) and leaves a note on the Recovery card. **Rejected:** closing the databases inside the running app (races with the engine and the server).
- **A restore is carried out only by the copy FlickrSync starts for it** (`--after-restart`). A request found by a start the user made by hand is removed and ignored, and the app removes the request if it closes without starting again (quit, shutdown, failed relaunch), so a restore can never fire later by surprise (code review 30 Nov). Any error while restoring, not only the expected ones, becomes a Recovery note and the app starts normally.
- **Sizes are sampled, not read whole** (code review): up to 500 rows per table are measured and scaled by the row count, so the tab never reads millions of file-index rows on the shared connection. **Check now** measures Google Drive in a background thread (the button shows "Checking…" and the page reloads until it is done) so a slow Drive can't hang a request.
- **The in-page confirmation says what happens:** FlickrSync closes, puts the backup back and starts again; the current database is kept aside, not deleted.
- **Only this computer's local backups can be restored from the tab.** The weekly Google Drive copies are listed but restored from Setup on a new or rebuilt computer.
- **The Drive copy is weekly,** as decision #77 set and as the code does. The mockup still said "daily" in several places; the mockup and the page now say weekly.
- **Layout (R179, R181):** after the first look the user asked for a quicker-to-scan card. The Backups card has three tiles (last, next, stored), the interval as buttons, the Drive-copy switch, the list, and a folded "How backups work"; the database numbers moved to a **Storage on this computer** table with *Size now*, *Budget* and a bar per row. The budgets are FlickrSync's own: state.db 45 MB and catalog.db 35 MB (the size-budget tests), the data folder 600 MB (the footprint test) and the user's backup cap. The Drive card's "What the warnings mean" is folded too, and its two buttons are the same size.
- **Table sizes are marked "about".** Python's SQLite has no `dbstat`, so the real size per table can't be read. The page estimates each table from its data and scales the estimate to the file's real size less its free pages. The "tidied" time in the mockup is dropped: nothing records when the database was last compacted.
- **The schedule is saved at once** (no Save button; two controls on this tab only). Interval and the Drive switch are shared settings, so the other computers adopt them. The rest of Settings follows in 9c-3 with its own Save button.
- **Open backups folder** opens FlickrSync's own folder only; nothing from the request is used.
- **Footprint:** one new file, `restore-request.json` (< 1 KB, exists only between the click and the restart).

**111. Step 9c-3, the Settings tab: how it was built** (30 Nov 2026; R183; the general tags setting and the bar's look were changed afterwards in #112 and #113).
- **One Save button.** Nothing is written until **Save settings** is pressed; the bar stays at the bottom of the window and says "You have unsaved changes", the error, or "Saved ✓ 2:41 PM". **Discard changes** puts the page back. Leaving the tab with unsaved changes asks first. Every value is checked before anything is written, so one bad value saves nothing. **Rejected:** saving each box as it changes (the plan says Save).
- **What acts at once, not through Save:** **Disconnect** (with an in-page confirmation), **Fix** for a start-at-login entry that is out of date, and **Create / Replace / Delete package** (delete asks first). These are actions, not choices.
- **Disconnect removes the token, its secret and the account ID from this computer, and keeps the API key,** so Setup can connect again. It never contacts Flickr; the page says the permission stays in the user's Flickr account until they remove it there.
- **The Google Drive location changes only on Save, after an in-page confirmation** that says FlickrSync will use (and, if needed, make) its folder there, uploads pause until it is reachable and nothing in the old place is moved or deleted. The server checks it is a real folder outside the code folder, makes FlickrSync's four subfolders, then calls `rewire()`.
- **Startup is applied on Save** (as chosen at the plan stage); on Linux the choice between a desktop entry and a background service appears when the switch is on. A file that isn't FlickrSync's is never touched; the failure is shown and the setting is not recorded as on.
- **The route set that touches settings is exact and tested:** `/api/backups/settings` (decision #110) and the six `/api/settings*` routes. No route can change a Flickr, delete or login setting, or turn a safety rule off.
- **Not on this tab, on purpose:** the backup schedule and cap (Backups tab), the largest photo and video sizes and the photo/video switches (the mockup has no controls for them; they keep their defaults), and the pairing card (9e).
- **Differences from the mockup** (listed in `MOCKUP.md`): a bar with Discard changes and Save replaces Cancel and Save at the bottom; *Uncertain matches* is a two-choice control instead of text; the account line shows the Flickr account ID, because the login file doesn't keep the user name; the Windows / macOS / Linux preview tabs are dropped (the page shows this system only); *Shared automatically* is folded.
- **Footprint:** no new file and no new table.

**112. Tags belong to Upload once folders, not to Settings** (30 Nov 2026; R184; the user's request, then the three questions below).
- **Why:** the user does not want one tag list for every upload. Tags are useful per archive ("wedding, 2016"), which is what Upload once folders are for.
- **Remove the general `tags` setting** (not only its text box): nothing else would read it. An old settings file that still holds `tags` has it ignored. The Settings page's Save bar also becomes a card titled **Save settings** so it matches the others.
- **Upload once only.** Watched folders get no tags box. (Easy to add later: the column and the upload step don't care about the mode.)
- **Shared with the other computers, and kept in step live** (the user chose sharing over keeping tags on one computer, then asked for live sync). They travel in the `folder` line of the computer's `drives/<id>.jsonl` file (an optional `tags` list), which is internal to FlickrSync and not part of the v1.7 spec, so no spec change is needed. A suggestion for a drive folder carries the newest tags any computer wrote, and the new folder starts with them. **Live sync (replaces my first proposal that an edit would not reach folders other computers already have):** each folder keeps `tags` and `tags_t`, the time they were last changed on any computer. Editing tags writes a new `folder` line with both. The `drives` job reads the other computers' files and, for each of this computer's upload-once folders on an external drive that another computer also has (same volume ID and path), takes the tags with the newest `tags_t` (a tie goes to the higher computer ID, so all computers agree) and keeps that `tags_t` rather than stamping a new one, so computers don't pass a change back and forth. Clearing the tags syncs too. The row says where a change came from, e.g. "changed on LAPTOP, Nov 28". Only the tags change; no folder is added, removed or rescanned, and tags that don't pass the usual check (a `flickrsync:` tag, control characters, too long) from another computer's file are ignored. **Changes from another computer are marked, for a while** (the user's request): tags added there show in green and bold; tags removed there stay in the list, struck through in red, so the change is clear; a line says which computer changed them and when, with a **Got it** button. The marks are not colour alone (bold and strikethrough too). Stored as one small text column `tags_news` (the tags the user last saw, the computer's name and the time it arrived), so the page shows the difference between what was seen and what is there now, and several changes in a row add up correctly. The marks end when the user presses **Got it**, edits the tags on this computer, or after **7 days** (the daily clean-up clears it; chosen as the default, easy to change). Tags added or removed on this computer are never marked. **Only external drives take part:** the drives file holds only removable drives, because only they have a volume ID and a path that mean the same on every computer; a folder on a computer's own disk keeps its tags on that computer, and the page says so. A computer shares and applies tags while the drive is plugged in (that is when it knows the folder's path on the drive); a change made to an unplugged drive's folder is kept here and shared when the drive is back. Clock differences between computers are handled the same way as for shared settings (newest time wins).
- **Only new uploads.** The tags are applied when a file is uploaded. Files already uploaded keep the tags they have; nothing on Flickr is ever changed (safety rule 1). The two hidden `flickrsync:` tags are always added and a user tag may not start with `flickrsync:` (the same check as before).
- **Storage:** three columns on `folders`, `tags` text, `tags_t` integer and `tags_news` text (all empty for most rows), added by a state.db migration with its backup first, as for every migration. No new table, file or growing store. The drives file gains a few bytes per folder line.

**113. Button style: "soft lift" for the white buttons** (30 Nov 2026; R185; the user saw three options and chose A).
- **Why:** the white buttons had a one-pixel pale border on a white card, so their edge nearly disappeared.
- **What:** a firmer grey edge (`--edge`), a hairline shadow, medium-weight text, and a pale blue tint with a blue edge on hover; pressing settles the button flat; disabled buttons have no shadow. Applies to every `button.act` and `a.btn` on every tab, and the mockups (the same edge and shadow on their white buttons).
- **Blue buttons keep white text in both themes.** In the dark theme the page's blue (`--accent`) is light, so white text on it was hard to read; blue buttons and the selected chip now use a separate fill colour (`--fill`: `#1F5BD8` light, `#2F6AE0` dark) that keeps white text readable. Links and borders keep `--accent`.
- **Unchanged:** the green "Same, skip" buttons, link-style buttons such as "Edit tags", the 40 px height and 8 px corners, and the keyboard focus ring.

**114. The Folders tab takes the mockup's look** (30 Nov 2026; R186; the user saw a draft page first and said go).
- **Why:** after #112 the built tab looked different from the mockup (one big card, a dropdown, a flat list).
- **What:** the content stays as built. The look follows the mockup: a "Folders" page title and intro outside any card; an "Add a folder or drive" card with Browse and the chosen path on the left and a Watch / Upload once toggle on the right (Add folder beside it for Watch; for Upload once the tags box and then Add folder go under the Browse note); Watched and Upload once as separate cards with the title and description on one line and rows in a bordered list with a drive or folder icon, a coloured status pill, a progress bar while uploading, a blue-outlined Rescan and a purple-outlined Open Review. Styles are scoped under `.fp` so no other tab changes.
- **Left out on purpose:** the mockup's Known drives card and Full rescan link (no backend yet, still on the "not done on purpose" list); the right-hand "Plugged in 1 min ago" wording (the built "Last scan" text stays); the Ubuntu fix text in the Browse note (shown only when it applies).
- **Rejected:** keeping the compact bar (#112 option 2), because the user now wants the mockup's look.

**115. One design system, and the other tabs restyled to the mockup** (30 Nov 2026; R187; plan approved; finished in #116).
- **Why:** after the Folders tab was restyled (#114) the other tabs still looked different from the mockup, and the user wants the app to always look like the mockup and never drift.
- **Plan (approved, "go"):** (1) `docs/DESIGN.md` is the written design system (tokens, type scale, shape and space, page structure, components, dark theme, how to change it). (2) A **Style guide** screen in the mockup canvas shows the same tokens and components. (3) A test (`tests/test_design.py`) fails the build if `dashboard.html` uses a colour, font size, radius or shadow outside the token set, if its tokens differ from `DESIGN.md`, or if a mockup colour is outside the palette. (4) A `CLAUDE.md` rule: a UI change goes into the mockup and `DESIGN.md` first, then the app. (5) Every tab is restyled with its built content kept and mockup-only content left out, as with Folders.
- **Drafts first (user's request):** a draft is shown for every tab except Folders before the real dashboard is changed. The draft is a restyled working copy of the dashboard, saved as `docs/mockup/drafts/dashboard-restyle.html`, with screenshots at https://claude.ai/artifact/TPKzQQ3U2XssmbtSZvLmSW (private). Setup is not built yet (step 9d), so its draft is the mockup; it will be built in this look.
- **Decisions already made in the drafts:** built content kept; Settings keeps its button groups (the mockup draws drop-down lists) and stacked fields; no Overview "Now uploading" card or estimate tiles (no data for them); the mockup's off-palette colours are mapped to the nearest token. Open: the user approves or changes each tab.
- **Found on the way:** the Skipped reason chips showed "[object HTMLButtonElement]" (an array passed to `replaceChildren`); fixed in the draft with a spread.
- **Own commit:** this is separate from the 9c-3/9c-4 code review, which is still owed.

**116. The design system is approved and enforced; restyled tabs built** (1 Dec 2026; R188).
- **Why:** the user looked at the drafts from #115, approved Overview, Skipped, Review, Backups, Settings and `DESIGN.md`, and asked for the Overview's *Now uploading* and estimate cards to wait.
- **Built:** `flickrsync/dashboard.html` is the approved draft (shell, Overview, Skipped, Review, Backups, Settings; Folders already matched), with the Skipped reason-chip bug fixed. `tests/test_design.py` (17 tests) checks the tokens against `DESIGN.md`, that the dark theme has the same names, and that nothing outside the token block uses a colour literal, a font size, radius or shadow that `DESIGN.md` does not list. The mockup canvas has a **Style guide** screen and a redrawn Review; `CLAUDE.md` says a UI change goes mockup → `DESIGN.md` → app.
- **Changes the user asked for while approving:** Review's comparison block became one card per file in the Folders pattern (no uppercase underlined column heads, no purple notice, no tiles inside the card); **Same file, skip** and **Mark all as already on Flickr** are plain buttons with a green tick instead of a 2 px green outline (`DESIGN.md` button row changed); Settings' choices are pull-down menus again, not button groups (this reverses the draft decision in #115); the **Save settings** card is in the left column so it is as wide as the other cards; in the Setup mockup the Browse, Test access and Create folders buttons are aligned to the top.
- **Tidied to match `DESIGN.md`:** a new `--onfill` token for text on the blue button (was a literal white), and the round dots and the storage bar use the 999 radius (were 50% and 6 px). `--track` and `--onfill` were added to the colour table. Overview is the one tab without a page title.
- **Deferred (the user agreed):** the *Now uploading* card, the estimate card's stat tiles and per-day strip, and per-computer progress bars. Reasons: they need new data (current file progress and speed, daily history, progress shared between computers), any stored history needs Storage-table entries and the footprint test, and a feature goes through plan approval; a visual-only commit is easier to review. Nothing is lost: the Overview already shows the estimate as text.
- **Rejected:** keeping Settings' button groups; keeping the heavy green button (kept the green tick instead).
- **Code review (1 Dec), five findings fixed (R189):** the drift test now also checks inline styles (radius, shadow, colour, no em/rem sizes) and finds each tab's page title properly (the unused spacing list was dropped); a Settings pull-down shows a stored value that is not in its list as "(current)"; the Folders rows use the shared `icon()` helper; the screen count is ten; `DESIGN.md` has a **Pull-down menu** component, drawn in the Style guide.

**117. Settings' Save card scrolls with the page** (1 Dec 2026; R190).
- **Why:** the user did not like the Save card always sitting at the bottom of the window.
- **Pros and cons discussed:** less clutter, nothing covers the last lines, matches the other tabs and a simpler `DESIGN.md`; but you must scroll to save, the "unsaved changes" message and **Discard changes** are out of sight, and the Drive-location confirmation could be off-screen.
- **Decision (the middle option, user's choice):** the Save card is an ordinary last card. While there are unsaved edits an **Unsaved changes** pill (warn) shows beside the page title. The Google Drive location confirmation moved into the Drive card (a notice with **Change location and save** and **Back**), and the page scrolls to it when Save is pressed. `DESIGN.md`'s "Save bar" row is now **Save card**.
- **Also:** in the Backups tab's Recovery card there is 12 px of space between the recovery text and **Dismiss**.
- **Rejected:** keeping the pinned card; a plain bottom card with no pill (loses the sign that edits are pending).

**118. Space around buttons checked against DESIGN.md and enforced** (1 Dec 2026; R191).
- **Why:** the user asked for every button to have the space `DESIGN.md` specifies. The Dismiss button had touched its text; the audit found more of the same kind.
- **Found and fixed:** Retry (Overview, Problems) sat 4 px under its message; the folder picker note had a button inside a sentence; **Show more**, the Restore confirmation, the Disconnect confirmation, **Check now / Manage Google storage** and the start-up **Fix** button were separated from text or each other by a bare space (about 4 px); the toolbar gap was 10 and a few gaps and margins were 6 or 10. All now use a flex group (`.toolbar`) with gaps of 8 and 12 and the card's 12 px gap above.
- **Rule added to `DESIGN.md`** (*Rules of thumb*): buttons in a row are in a flex group, never separated by a space character; a group sits at least 12 from the text above and beside it; every `gap` and `margin` is on the 4 / 8 / 12 / 16 / 20 / 24 scale (40 and 48 for page-level space). The Chip row now says 40 high, which is what the mockup and the app already used.
- **Enforced:** two new tests in `tests/test_design.py` (gaps and margins on the scale, in the stylesheet and inline styles; no bare space between buttons). A live check in a browser on the demo app (33 buttons across Overview, Folders, Review, Skipped, Backups and Settings, plus the Restore confirmation) found no button under 8 px from its neighbours and none below its minimum height.
- **Not seen on screen** (not in the demo data): the Problems Retry rows, the Disconnect confirmation, the start-up Fix button, the folder picker note. They were fixed in the code and are covered by the static tests.

**119. All elements checked against DESIGN.md; padding put on the scale** (1 Dec 2026; R192).
- **Why:** you asked for every element on every tab to be checked against `DESIGN.md`. A live check of colours, fonts, sizes, radii, shadows, spacing, borders and heights (light and dark, six tabs) found everything on the design except padding and two small slips.
- **Changed in the app:** button, nav, fold and banner/problem-row padding 14 became 16 (and 10 became 12); list items 14 16 became 12 16; the Toggle labels 6 became 8; the Backups sub-row indent 34 became 24; the Activity rows 6 became 8; small buttons 4 10 became 4 12; buttons are 15 px even inside small text (one Backups button was 13); the Backups "How backups work" list has 12 above and below instead of the browser's 13.
- **Written into `DESIGN.md`:** padding follows the spacing scale except the status pill (2 10), tag chip (1 8) and text box (10 12); plain-button row says 15 / 500, padding 8 16.
- **Enforced:** a test that every `padding` in the stylesheet is on the scale except those three. Chips stay 40 high (your decision).
- **Not changed:** the mockup canvas still draws 14-wide padding in many places (about 230 spots across ten boards, with 9, 10 and 12 tall variants). Raised with you, not edited.

**120. The mockup follows DESIGN.md on padding; a busy demo data set; a Folders bug found by it** (1 Dec 2026; R193).
- **Padding, option A (your choice):** the ten mockup boards now use `DESIGN.md`'s padding: 16 sideways on buttons, tabs, notices, panels and table cells; 12 tall on cells, notices and list rows; the Toggle's buttons 8 12. About 215 paddings changed. The canvas is republished.
- **Busy demo data (your choice):** `docs/mockup/drafts/seed_busy.py` builds a throwaway data folder with watched and upload-once folders (one offline, one uploading with tags changed on another computer, one completed), 12 Review files, 28 skipped files in nine reasons, 54 uploaded files, three Problems (two failed, one interrupted), and activity. Run it, then `FLICKRSYNC_DATA=<folder> python run.py --no-browser`. It never touches the real data folder.
- **Bug found with it:** in `mountFolders`, a local `const bar` hid the shared `bar(percent)` helper, so any Upload-once folder that was uploading made the whole Folders list draw blank. Two more local names hid shared helpers (`listCard` in Backups, `bar` in Settings; harmless today). All three are renamed and a test now fails if any local name hides a shared function.
- **Not decided:** the pager's disabled look (Fix 2), waiting on you.

**121. Disabled buttons at half strength; Skipped pager only when needed; one File column on Skipped; a one-command busy demo** (1 Dec 2026; R194).
- **Disabled look (your choice, Fix 2):** any disabled button is its normal look at half strength (`opacity: .5`, no hover, arrow cursor), instead of the grey flat look. It stays recognisably the same button, and the blue one already worked this way. `DESIGN.md` *Disabled* row changed; the mockup's disabled buttons (Skipped Previous, Folders Rescan, Setup and SetupFirst **Start uploading** now blue at half strength, Style guide) changed first. In the app it is one rule for every disabled button.
- **Skipped pager (your choice):** Previous, Next and "Page n of m" appear only when there is more than one page. The "Showing 1 to n of N" line stays.
- **Skipped Folder column:** the table's separate Folder column was squeezed to a few characters by long paths (a path breaks anywhere, so the browser made the column as narrow as it could). The mockup already had the folder under the file name, so the app now matches it: one File column with the name, the folder and the subfolder under it, and the When column on one line. Rows are about half as tall with long paths. The CSV is unchanged.
- **Busy demo:** `docs/mockup/drafts/run_busy_demo.py` builds the demo data (first time only), starts FlickrSync on it and opens the dashboard. Ctrl+C stops it. `--reset` rebuilds it.

**122. After reviewing the busy demo: link buttons, a centred Restore, room before unit words** (1 Dec 2026; R196).
- **View on Flickr / View are small buttons** (Overview *Recent uploads*, Skipped *On Flickr*): a link that does a job is a small plain button (`a.btn.sm`, 32 high), not underlined text. It sits in the existing row, so no row got taller than its content.
- **Backups list:** the cells of a row that holds a button are centred vertically, so the date, kind, place, size and check line up with **Restore…** (table class `mid`). The mockup already centred them; the app had top-aligned cells.
- **Unit words (KB/s, minutes, days)** after a number box in Settings sit 12 px away in a flex row, instead of after a space character (about 4 px). Changed in the *New uploads*, *Scanning and duplicates* and *Multiple computers* cards (four boxes). The Settings mockup now shows the unit words too (it only had them in the label); `DESIGN.md` has a rule.
- Mockup and `DESIGN.md` were changed first (Buttons row, Table row, spacing rule); `PLAN.md` needed no change.

**123. The design's fonts are bundled with the app** (2 Dec 2026; R197).
- **Why:** the mockup loads Inter, Space Grotesk and JetBrains Mono from Google Fonts, but the app had no font files and its content-security policy (`default-src 'none'`) forbids outside fonts. So the dashboard only showed them where they happened to be installed; on the user's computer it was drawing Segoe UI, Segoe UI Semibold and Consolas (checked in Chrome with `CSS.getPlatformFontsForNode`). The user: "fonts are very important to me."
- **Chosen (the user's pick of two):** bundle them, rather than allow Google Fonts in the policy. It works offline, identical on every computer, and the dashboard stays free of outside requests (the one existing outside address is Flickr's image server, decision #108).
- **What:** `flickrsync/fonts/` holds five variable woff2 files from Google Fonts (Inter latin and latin-ext, Space Grotesk latin, JetBrains Mono latin and latin-ext; 310 KB) and the three SIL Open Font Licence texts (copied from each font's own repository). `server.py` serves exactly those names at `/fonts/<name>` (a fixed list, nothing built from the request, 404 for anything else, the Host check as everywhere), `font/woff2`, cached for a day. The policy gains `font-src 'self'`. The stylesheet has `@font-face` rules with `unicode-range`, so the extended file loads only when a character needs it.
- **Not covered:** Cyrillic, Greek, Vietnamese and Asian scripts fall back to the system font (a file name in those scripts is still shown). Adding a subset costs 20 to 90 KB each; say if you want one.
- **Checked:** in headless Chrome on the busy demo the headline, body and path text are drawn by Space Grotesk, Inter and JetBrains Mono (loaded from `/fonts/`, status 200, no request to any font host). Five new tests in `tests/test_server.py` (each font served as woff2, anything else 404 including `..` tries, the Host check, the policy, the page and the folder agree, licences present).

**124. Cyrillic, Greek and Vietnamese added to the bundled fonts; Asian scripts left to the system font** (2 Dec 2026; R198; extends #123, whose "five files, 184 KB" is now 16 files, 310 KB).
- **Request:** "please add the Cyrillic, Greek, Vietnamese and Asian scripts".
- **Done:** 11 more woff2 files (Inter: cyrillic, cyrillic-ext, greek, greek-ext, vietnamese; JetBrains Mono: cyrillic, cyrillic-ext, greek, vietnamese; Space Grotesk: vietnamese), 310 KB in all, with `unicode-range` so a script's file loads only when a character needs it. Space Grotesk has no Cyrillic or Greek, so those headings use Inter, the next font in its stack.
- **Not done, and why:** none of the three fonts contains Chinese, Japanese, Korean or Thai glyphs, so adding them means a fourth, different font (Noto Sans CJK is several MB per script) that would break the three-font rule of `DESIGN.md`. Asian text (file names, folder names) shows in the system font (Microsoft YaHei on this computer). Say if you want a bundled CJK font anyway; I would suggest one subset such as Noto Sans SC, and the design rule would need a change first.
- **Checked:** in Chrome on the busy demo, Cyrillic, Greek and Vietnamese text in body, heading and path styles is drawn by the bundled fonts, and Japanese by the system font.
- **User's answer:** "we dont have to worry about japanese for now. let's save that for the next version." Asian scripts are deferred to the next version.

**125. Restart and Quit buttons in Settings; a stop file for Windows** (2 Dec 2026; R199).
- **Why:** restarting FlickrSync to see a change meant ending the Python job in Task Manager. The user: "please add a restart and quit buttons but put them in the settings tab. could you also create a .cmd file for the powershell one liner to stop the FlickrSync process?"
- **`Stop FlickrSync.cmd` (done, in the repo root):** reads the process id in `instance.json` (honours `FLICKRSYNC_DATA`), ends the process only if its command line is `run.py` (so a stale id that now belongs to something else is left alone), says what it did, and waits for a key. It ends the app at once (like Task Manager), which is safe because every file is written in one step. Tried against a throwaway demo copy: not running, running (stopped), and a wrong process id (refused).
- **Restart and Quit buttons (planned; mockup and docs done, code after your "go"):** first drawn as a **Restart or quit** card in Settings; the user found it odd (it sat among the form cards and showed the Quit question all the time) and asked about a new tab. I advised against a tab (two buttons do not need one) and offered the page header, which was drawn and shown (mockup v75). The user then proposed the **right-hand column of Settings, above Safety guarantees**, which is what the mockup shows now (v77): a calm card with a line of text and the two buttons; the Quit question appears only after pressing Quit. The header version is not kept in the docs. **Restart** needs no question and reuses the existing orderly restart (`restart_ready`, as after a Backups restore); the page reconnects by itself. **Quit** asks first and uses the normal orderly shutdown (the `stop` event); the page then says FlickrSync has stopped and how to start it. Both are POSTs with the custom-header and Host checks; the local API for other apps gets neither (decision rule 14). They are not settings, so they are not saved.
- **Built (2 Dec; the user: "go with the automatic reload please"):** after Restart the page shows "Restarting FlickrSync…", checks every second, and reloads itself as soon as a new copy answers (the server's start-up id changes; 3 seconds on the demo; after 60 seconds the banner adds that FlickrSync closes after the upload in progress finishes). After Quit the page shows "FlickrSync has stopped" with the three start-up file names once the app stops answering. `POST /api/restart` sets the existing `restart_ready`; `POST /api/quit` sets a new `quit_ready` that `__main__` waits on (Quit wins over a restart that was also pending; a Restart after Quit changes nothing). Restart with unsaved Settings edits asks first. `views` reports `app.ending` so another open tab shows "FlickrSync is restarting/quitting". Tried end to end in Chrome on the busy demo (restart reload, quit page, the process and `instance.json` gone); 5 new tests.

**126. Code review of steps 9c-3 and 9c-4: three fixes; your approvals recorded** (2 Dec 2026; R200).
- **Approved by you (2 Dec):** the restyled tabs look good in the real app; the button shadow (decision #113, "soft lift") stays as it is; the wording under the Folders Browse button stays.
- **Fixed:** (1) `config.valid_tags` raised `TypeError` for a list or dict among the tags (`[[1]]`, `[{}]`) because it built a set before checking the items were strings; a peer's drives file with such a line would have crashed the drives job on every run, and the tags request would have answered 500 instead of 400. The string check now comes first. (2) Save, with start at login turned **off**, kept `false` when the uninstall failed (a locked Startup file) although the entry was still installed; it now keeps `true`, as it already did for a failed turn-on. (3) A tag edit is stamped `max(now, the stamp of the tags it replaces + 1)`: tags are chosen by the newest stamp, so a computer whose clock ran fast could pin its tags and override later edits on other computers; an edit made after seeing its tags now always wins. Each fix has a test that fails without it.
- **Not changed:** the old global "tags for all new uploads" setting was dropped in decision #112 and is not migrated (you confirmed it can be dropped); an old `tags` value left in a settings file is simply unused.

**127. Step 9d (Setup) planned in four parts; Setup mockups aligned with DESIGN.md** (2 Dec 2026; R201).
- **The user accepted all three recommendations ("i accept your recommendations. please proceed"):**
  1. **No "Start uploading" button.** The app has no such step: uploads begin by themselves once no pause reason is left (the header already says "Connect FlickrSync to your Flickr account in Setup before uploading"). Until the required steps pass, the header shows **Pause uploads** and **Scan now** at half strength, and the status pill says "Setup not finished · uploads not started". `PLAN.md` and both Setup mockups changed to match (`setup_complete()` still decides when).
  2. **The path switch is a pair of chips** (the existing Chip component), not a new segmented control.
  3. **9d in four parts, with a review stop after each,** as in 9c: 9d-1 the page and the simple steps, 9d-2 Google Drive, 9d-3 Flickr key, connect and library read, 9d-4 adding another computer (package import, restore from a backup, the echo check, the Known drives card).
- **Mockup audit against `DESIGN.md` (the two Setup boards), fixed:** step cards had padding 18 20 (now 20) and amber or blue borders (now `--line`, the state shows in the circle); gaps 6 (now 4), list indent 18 (20), inline code padding 2 6 (4 8), a shadow at .12 (.10); the progress bars were 8 high, green and 520 wide (now 6 high, `--accent`, 420); the path switch was a segmented control (now chips). **Added to `DESIGN.md`:** a *Step card (Setup)* component row, and the Setup path switch in the Chip row. Left as they are in the mockup: the dark code boxes for install commands, and the mockup-only OS tabs in step 9.
- **Real-service checks:** steps 3, 4, 5 and 7 touch the real Google Drive and Flickr. They are built and tested with fakes, as before; running them against the real services stays postponed (decision #100).
- **Not started when decided:** no code (9d-1 was built next, decision #128).

**128. Step 9d-1 (Setup page and simple steps) built** (2 Dec 2026; R202).
- `flickrsync/setuptab.py`, routes `GET /api/setup`, `POST /api/setup/path`, `POST /api/setup/heic-install`, `GET /api/setup/heic`, `POST /api/setup/final-check`, and the Setup tab in `dashboard.html`. `setupcheck.py` still does the judging; the tab only gathers the facts.
- **Install for me ignores the request body** (safety rule 7): the same fixed commands run whatever is sent; a test sends package names and commands and checks none is run.
- **The tab bar's "n/10" badge** comes from a read-only evaluation remembered for 30 seconds (and refreshed whenever the Setup tab loads), so nothing runs in the background for Setup. It hides when setup is complete.
- **Step 9 reuses Settings' start-at-login save**, so the Linux kind choice stays in Settings; **step 6** reuses the name setting.
- **Done circle** is `--goodbg` with a `--good` tick (the white-on-light-green tick of the first draft could not be read in dark mode); `DESIGN.md` Step card row matches.
- Steps 3, 4, 5 and 7 show their state and a note; their buttons come in 9d-2 and 9d-3.

**129. Linux and the Setup tab** (2 Dec 2026; R203).
- **Done:** on Linux with no screen, Setup step 1 and the Folders tab say there is no screen for the folder window, instead of advising `python3-tk`, which would not help.
- **Proposed, awaiting approval:** (a) step 3 on Linux accepts a local folder kept in sync by a tool the user provides, since Google has no official Linux client; (b) `--add-folder` and `--drive-location` terminal commands for Linux with no desktop, run while FlickrSync is stopped. A dashboard path box was not considered again (#105).

**130. Both Linux proposals of #129 approved** (2 Dec 2026; R204).
- Step 3 on Linux accepts a local folder kept in sync by a tool the user provides (built in 9d-2).
- `--add-folder` and `--drive-location` terminal commands for Linux with no desktop, run while FlickrSync is stopped (built after 9d, before 9e). The dashboard still has no path text box.

**131. Code review of 9d-1: all findings fixed** (2 Dec 2026; R205).
- The Setup page redraws only when something shown has changed, and keeps the open help fold, the focused control, the caret and the place in the install output.
- A request that gets no answer is a failed one, so no button stays stuck. A finished install's output and hint show again after switching tabs.
- The final check asks the image server about up to 5 of the newest library photos before calling it unreachable (one may have been deleted on Flickr).
- Step 9 is judged from the start-up entry itself, not the saved setting, so an out-of-date entry no longer shows Done.
- Install output keeps flowing past the 200-line buffer.

**132. Step 9d-2 (Setup step 3, Google Drive) built** (2 Dec 2026; R206).
- Routes `POST /api/setup/drive/location`, `/offline` and `/test`. **Create folders** and **Test access** work as on the boards; Browse only, no path box.
- Using a location without **Create folders** requires a `FlickrSync` folder already there, so a later computer never makes a second one. Choosing the `FlickrSync` folder itself uses its parent.
- A test result belongs to one location and one path: changing either, or the tick box, drops it.
- After a test, other computers' heartbeats settle the path (shown as a note when it changes).
- **Until 9d-4, "Seen by another computer" shows as a warning, "Not checked yet"** on the Adding-another-computer path, so step 3 can pass without it. 9d-4 must replace this with the real check.
- Linux has its own instructions, tick box label and messages (decision #130).

**133. A refusal on the Setup tab shows in the step's own card** (2 Dec 2026; R207). It was shown only at the top of the page, so pressing **Test access** further down looked like it did nothing.

**134. The "Stored the right way" failure says to tick the box first** (2 Dec 2026; R208). The old text ("set shared to Available offline ..., then tick the box") was read as if changing Google Drive's setting alone would pass.

**135. "Stored the right way" is now "Offline settings", with plainer text** (2 Dec 2026; R209). The messages are full sentences that say what to set and then to tick the box.

**136. Create folders sits left of Test access** (2 Dec 2026; R211), in the order they are used.

**137. Code review of 9d-2: all five findings fixed** (2 Dec 2026; R215).
- Changing a saved Google Drive location on Setup is confirmed first, as on Settings (otherwise the old folder's claims and history would silently stop being read).
- **Test access** starts using a shared folder that appeared after start-up.
- A write error is shown with its reason.
- The folder list says `shared` *should be* available offline until confirmed.
- The path no longer switches back to *First computer* when the user chose *Adding another computer* and no heartbeats are found yet. This changes the earlier rule "none means First computer".

**138. The key's last four characters are shown** (4 Dec 2026; R220), in Setup step 4, to check which key is saved. The whole key and the secret are still never shown, and nothing new is written to Google Drive. Replaces "never shown again" for the key's last four only.

**139. Step 5 shows the account ID, not the key** (4 Dec 2026; R221). The ID identifies the account (the key only identifies the app, and is the same on every computer). It links to `https://www.flickr.com/photos/<ID>/`, so one click confirms it even with a custom web address (not yet tried on a real account). A different account from the other computers shows both IDs.

**140. Choices made while building 9d-3** (4 Dec 2026; R222).
- A key is saved only after Flickr accepts it; saving a different key drops the login, the same key keeps it. A half-done login is held in memory only.
- A login is also refused when this computer's library list belongs to another account (`catalog.db` meta `account_nsid`), not only when the other computers differ. Otherwise one account's list would decide what to skip for another.
- `login.json` gains the account's display name. `catalog.db` gains one meta value; no format change.
- The page refreshes itself every 3 s while the library is read.

**141. Paid-account note and "Forget library list"** (4 Dec 2026; R223, R224; built).
- Step 4 and *What you need* say creating a key needs a paid (Pro) account (as the user found; not checked against Flickr's terms).
- **Forget library list** appears only when the approved account differs from this computer's library list and no other computer uses that account. It clears the library list in `catalog.db` (including its tombstones and aliases) after a confirmation. File history in `state.db` stays, so handled files are not uploaded to the new account.

**142. Uploads really wait for the required Setup steps** (4 Dec 2026; R225). `PLAN.md` said so, but only the account, library and Drive location were enforced. Now steps 1 and 3 to 8 must pass (pause key `setup`); the header names what is missing; if the check itself fails, uploads stay paused. A required step that stops passing pauses a computer that was uploading. Step 10 stays optional.

**143. Uploads wait for "Start upload now"** (4 Dec 2026; R226, R228; built). A new Setup step 11 on both paths; nothing is uploaded until it is pressed, once per computer. Why: the user wants to choose when the first upload begins. This replaces the part of #127 that said there is no Start uploading button, and adds to #142.
- Scanning and matching run before the press; only uploading waits.
- The final check stays optional.
- A computer that has already uploaded counts as started, so an update doesn't stop it.
