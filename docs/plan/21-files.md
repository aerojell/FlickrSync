## Files

**One repository, two shared packages.** FlickrSync and your other apps live in one git repository so the shared code can't drift. The shared code is split so apps that have nothing to do with Flickr reuse only the general part:

```
spec/v1/                    the data-exchange spec (FOR-OTHER-APPS.md), JSON Schema files for every shared file,
                            and sample files; created at the start of the build from docs/FOR-OTHER-APPS.md
cedarwoodcommon/            general code for all of your apps; nothing about Flickr
  files.py                  atomic writes (temporary name, then rename), incremental JSON Lines readers that keep
                            only a position, the safe-reading rules, gzip month files
  apps.py                   app.json, status.json and the CedarwoodApps-local/ exchange (moves, local deletions,
                            fingerprints.db), taking turns on drives
  volumes.py                volume ID and label on Windows, macOS and Linux; removable-drive detection
  power.py                  on battery or plugged in (Windows, macOS, Linux); unknown counts as plugged in
  memory.py                 this process's memory and the system's free memory (Windows, macOS, Linux); unreadable gives None
  metadata.py               EXIF / HEIC / MP4 / MOV header reading
  localapi.py               the pairing, token and rate-limit parts of a local API, for any app that offers one
flickrcommon/               shared by your Flickr apps; uses cedarwoodcommon; no Flickr method names
  exchange.py               FlickrSync's published formats: ledger, decisions, snapshot (tombstones, aliases),
                            deleted/edited Flickr items
  flickrclient.py           OAuth 1.0a, persistent gzip connections, HTTP 429 back-off; refuses any
                            method not in the allowlist the app passes in
  match.py                  the duplicate-matching rules (date + dimensions + format + filename, HEIC,
                            video, file size, tombstones, aliases), so all apps agree on "the same item"
flickrsync/                 this app (below)
organizer/                  FlickrOrganizer, planned separately
localphotoapp/              the local photo app (placeholder name), planned separately
tests/contract/             every app's output validated against spec/v1 schemas, and the sample files read back
```

- **Dependencies only go one way:** apps → `flickrcommon` → `cedarwoodcommon`. `cedarwoodcommon` never imports anything Flickr-related, so a non-Flickr app can use it without pulling in Flickr code.

**Maybe later: a Cedarwood launcher.** Not planned now; noted so it can be added without changing any app.
- A small page that reads each app's `app.json` and `status.json`, shows whether each app is running and healthy, links to their dashboards, and optionally starts them. It could also offer one start-at-login entry for all apps.
- It holds **no data**, makes **no Flickr calls** and has **no special permissions**; it only reads what the apps already publish.
- Pairing approvals stay in each app's own dashboard.
- Revisit once two apps are running together.

FlickrSync's own files:

```
run.py, README.md
Start FlickrSync.cmd        Windows start-up file: checks for Python 3.14+, offers winget install, starts and opens the dashboard
Stop FlickrSync.cmd         Windows: ends a running FlickrSync from outside the dashboard (reads its process id from `instance.json`, checks that the process is `run.py`, then ends it at once, like Task Manager's End task)
Start FlickrSync.command    macOS start-up file (same checks)
start-flickrsync.sh         Linux start-up file (same checks)
flickrsync/
  __main__.py     startup and shutdown order, CLI flags, the re-launch after restart_ready
  instance.py     single-instance lock, instance.json, low process priority
                  (--import / --new-computer-package / --install-autostart [--systemd] / --uninstall-autostart / --install-heic /
                   --backup-now / --restore latest|<file> / --footprint / --from-login / --no-browser / --debug / --version)
  config.py       settings, per-user data folder, computer ID and name
  db.py           state.db + attached catalog.db; compact schema (folders, files, review, skip_archive,
                  events, state, upload_stats, daily rollups, activity_hours; catalog), codes and labels,
                  partial indexes, running totals, idle housekeeping
  scanner.py      quick (changed folders) and full folder walks, filesystem detection, add/remove folder (fingerprints are taken when a file is claimed)
  heic.py         HEIC→JPEG conversion in memory
  pictures.py     is a Flickr copy the same picture as a local file (the score, in memory)
  people.py       the Names to remove list: how names are compared, and locking it with the API secret
  strip.py        removes people tags (XMP face regions and person fields) from a JPEG, PNG or TIFF stream in memory (PNG and TIFF: same-size in-place patch of the XMP)
  flickr.py       FlickrSync's allowlist (test.login, people.getPhotos, upload) on top of
                  flickrcommon.flickrclient; streaming upload, pooled image downloads for picture comparisons
  budget.py       rolling-hour call counter and dynamic allowance for n computers
  parallel.py     uploads at the same time (automatic 2 to 4, limits for large files, removable drives and HEIC) and the shared speed cap
  uploader.py     one file through every check: fingerprint, claim, settle, upload, crash recovery; safe to call from several threads
  stats.py        one `upload_stats` row per processed file (the time estimate that reads them is step 7)
  catalog.py      library read in date windows, incremental refresh, tombstones and match aliases
  matcher.py      applies flickrcommon.match to the catalog, ledger and Review
  otherapps.py    reads CedarwoodApps/<app>/ and CedarwoodApps-local/<app>/ files through flickrcommon.exchange and cedarwoodcommon.apps
                  (read-only, incremental): deletions, edits, moves, local deletions, fingerprints, status;
                  writes CedarwoodApps-local/FlickrSync/status.json;
                  copies spec/v1/FOR-OTHER-APPS.md to FlickrSync/shared/
  stats.py        upload statistics, the activity clock (`activity_hours`), per-kind speed fit, running-time ratio,
                  finish estimate and range
  shared.py       regular sharing: heartbeats, ledgers, claims (resolved from the incremental `peer_claims` table), decisions, shared settings (newest wins),
                  known drives, drive file indexes, snapshots, clone detection, test echo
  snapshots.py    the one shared library snapshot: write rule (none under 7 days old, library changed), import of the
                  newest, delete own once superseded
  drives.py       known drives (shared/drives), drive file lists (drive-index), prefilling a never-scanned folder from one
  suggestions.py  the Known drives card: what the other computers have that this one doesn't, Add and Dismiss
  transfer.py     one-time new-computer package (a tar inside gzip with a manifest, laid out like shared/): create,
                  the one importer for a folder shaped like shared/, delete after import,
                  7-day expiry
  backup.py       scheduled backups, verification, retention, test restore, the before-migration hook
  drivebackup.py  the weekly Google Drive copy (no catalog, no login), its retention, listing the computers' copies,
                  the 24-hour silence rule for taking over an identity
  drivespace.py   Google Drive space: account and FlickrSync use, the four levels, what each pauses, `drive-space.json`
  footprint.py    the footprint report (`run.py --footprint`, the Backups tab's line) and its table of known names
  recovery.py     start-up recovery (files set aside in `damaged/`, restore, catalog from a snapshot or a
                  backup), own-ledger replay, the banner and what is left to do (`recovery.json`),
                  manual restore (CLI and Backups tab)
  takeover.py     a rebuilt computer carries on as another one, from its Google Drive copy (Setup step 8)
  setupcheck.py   Setup tab checks for both paths: the twelve steps and their states, `setup.json`, path detection,
                  daily health check, final check (the echo token lives in `shared.SetupEcho`; the dry run is
                  `Matcher.dry_run`); re-exports the public names of the next two
  drivecheck.py   Setup step 4: finding Google Drive, creating the folders, the Google Drive test (and the check
                  result type the final check uses too)
  ffmpegsetup.py  Setup step 3 (decision #267): the pinned ffmpeg build (address, SHA-256 and size in code), the download, the check, `ffmpeg -version`, and the one place ffmpeg is run (fixed arguments, a time limit, no network)
  heicinstall.py  Setup step 2: whether HEIC support is there, and "Install for me" (fixed venv + pip install)
  engine.py       background threads, bounded work queues, the `memory` job and the idle restart request; after a gap it starts due jobs a few seconds apart
  services.py     builds the object graph from the modules above, owns start-up and shutdown order, and gives the server plain methods to call (no HTTP)
  jobs.py         the engine's jobs by group (which method runs when), with their intervals as named constants (decision #94)
  memwatch.py     the memory watch's decisions (400 MB for 10 minutes, 1-hour cool-down, three in a day is a Problem)
  log.py          the rotating log file (INFO by default, `--debug` or `FLICKRSYNC_DEBUG=1` for more)
  waitreason.py   why nothing is uploading, in one line for the status bar (decision #302)
  views.py        the read-only data behind each dashboard tab (no HTTP), so it is tested on its own
  setuptab.py     the Setup tab: its data, the path choice, Install for me, Google Drive (location, tick box, test) and the final check
  setupflickr.py  Setup steps 4, 5 and 7: the API key, connecting the account, the library read's progress
  settingstab.py  the Settings tab: the page (account, every setting with its Shared / This computer tag, Google Drive location and folders, other apps, new-computer package, Startup), the one validated Save, Disconnect, Fix, and creating or removing the package
  backuptab.py    the Backups tab: the page (schedule, list, sizes, Drive space, Recovery), Back up now, the schedule setting, Check now, Open backups folder, and Restore (asked for in the page, done at the next start before the databases open)
  review.py       the Review tab: the page of files with their Flickr candidates, the previews (in memory, at most 50 kept), and the user's choices ("Same, skip", "Upload anyway", bulk), recorded in the shared decisions and applied through the matcher
  folderwindow.py the folder dialog itself, run by `pickfolder.py` as its own program: imports only `tkinter`, prints the chosen path
  pickfolder.py   the Browse button: starts `folderwindow.py` as a child process (`python -I`), one dialog at a time, and turns its answer into a path, cancelled, timed out or unavailable; `available()` checks for `tkinter` and, on Linux, a screen
  server.py       dashboard API (incl. skip-log CSV export, setup endpoints, estimate)
                  (9a built: the loopback server, request checks, port 8765 to 8774, changed-only `/api/state`, which also names removed sections)
  localapi.py     FlickrSync's local API (/api/v1/): lookup, upload requests, cancel, change feed, on top of
                  cedarwoodcommon.localapi (pairing, hashed tokens, permissions, rate limits)
  uploadrequests.py upload requests from paired apps: accept, state, cancel, the Folders tab rows, clean-up (9e-2a)
  changefeed.py   the local API's change feed: an in-memory ring of changed files, cursors, the long wait (9e-2b)
  dashboard.html  the dashboard page's shell: header, tab bar, banners and two markers for the files in `ui/`
  ui/             `dashboard.css`, in the look of `docs/DESIGN.md` (tokens first, then the components; `tests/test_design.py` keeps it that way), and ten scripts that are one program, in this order:
                  `core` (shared helpers), `header`, `overview`, `folders`, `skipped`, `review`, `backups`, `settings`, `setup`, `app` (tabs, restart and quit, polling, start-up).
                  `server.py` puts them all into the shell when it starts and serves one page; its policy lets only that script run, by its SHA-256, so handlers are never written as attributes (decision #150)
  fonts/          the design's three fonts (Inter, Space Grotesk, JetBrains Mono; Latin, Latin Extended, Cyrillic, Greek and Vietnamese, 16 woff2 files, 310 KB in all) with their SIL Open Font
                  Licence texts. `server.py` serves exactly these sixteen files at `/fonts/<name>` and nothing else from the disk; the page's policy has
                  `font-src 'self'`, so the dashboard looks the same on every computer, online or off, and never asks a font host for anything (decision #123)
  autostart.py    start at login: Windows Startup folder, macOS LaunchAgent, Linux XDG autostart or systemd user service
tools/run_tests.py  the same tests, one process per test file, several at once (`--slow`; decision #164)
tools/check_secrets.py  stops a commit holding secrets, data files or a private email (`.githooks/pre-commit`; decision #230)
tools/review_pack.py  one change in one file for the code reviewer, with its depth and how many reviewers (decision #168)
tools/sample_database.py  writes a sample of the current database format for `tests/old_databases/` (decision #301)
tests/            quick tests run by default (`python -m unittest discover -s tests`; `test_design.py` checks the dashboard against `docs/DESIGN.md`); the slow soak and
                  footprint tests run with `FLICKRSYNC_SLOW_TESTS=1`, before each release and in Claude Code
                  after changes to the engine, storage or sharing.
                  Covered: safety allowlist, OAuth signature, header parsing, catalog paging,
                  matching cases, skip log,
                  local API (unpaired or revoked tokens refused, check-only apps can't request uploads,
                  requests without the custom header or from a browser origin refused, lookups of unknown
                  files queue nothing, requested files still go through duplicates/claims/Review, deleted-on-
                  Flickr files refused without confirmation, an app can only cancel its own requests,
                  change feed resets on stale cursors, rate limits, API responses match spec/v1 schemas),
                  local photo app (moves applied without re-reading only when size and time match,
                  vanished files leave the queue without a Problem, fingerprints reused only on exact
                  size and time, waits for a busy removable drive then proceeds after 30 min,
                  people tags stripped from the uploaded copy while the original file is unchanged,
                  unparseable XMP dropped and EXIF kept, nothing written to Google Drive from the local exchange),
                  other apps (deleted items never re-uploaded, tombstone from re-read when no notice,
                  edited date/title still matches via aliases, other apps' files only ever reduce uploads,
                  FlickrSync never writes outside its own folders, Upload again honoured on every computer,
                  unknown fields and newer minor format versions ignored),
                  n simulated computers (2, 5 and 12) sharing a folder with random sync
                  delays: same-file races, single winner, unreachable folder → pause,
                  clone ID detection, forgotten computers, Drive test echo,
                  API budget (allowances always sum to the total, fair share,
                  pooled spare, stale heartbeat, start-up, offline cap),
                  time estimate (speed window 7 days weighted, running-time window 14 days
                  unweighted, less history than either window, not enough data, mixed
                  photo/video sizes, speed cap change, API-limited case, offline drives
                  and Review excluded, range ordering),
                  backups (consistent copy while writing, failed verification retried,
                  retention never drops the two newest good ones, Drive copy has no login,
                  skipped when nothing changed, held on battery until plugged in or 6 h old,
                  unknown power state treated as plugged in),
                  Google Drive space (levels at each threshold, Drive copy and package paused when
                  almost full while local backups continue, uploads paused when writes are refused,
                  unreadable account storage handled, nothing deleted to free space),
                  recovery (corrupted database and settings restored automatically,
                  ledger replay prevents re-uploads, interrupted upload confirmed on Flickr,
                  identity takeover refused while the old computer is alive),
                  database size budgets (state.db under 45 MB, catalog.db under 35 MB at full scale,
                  dashboard queries use indexes, housekeeping reclaims space, skip log identical whether
                  read from the file index or the archive),
                  upload-once folders (one scan only, no background rescans, completes only when
                  every file has a final outcome incl. Review, completion date kept across rescans,
                  rescan queues only new/changed files, rescan is quick (changed subfolders only) except
                  on FAT32 or Full rescan, per-folder counters match a full recount, a rescan pressed while the drive is offline only checks the drive; an offline upload-once folder with files waiting goes offline and back within a minute with no rescan (#237),
                  switching between watched and upload once),
                  efficiency (quick rescan finds new/renamed files and full rescan finds in-place edits,
                  FAT32 always full, external drives on the slower schedule, catalog refreshed at most
                  every 5 minutes, one computer does the weekly re-read, single shared snapshot,
                  heartbeats only on change, claims files cleaned up, parallel uploads (automatic level rises only
                  while faster and within the API allowance, drops on 429/errors/speed cap/large files,
                  at most 2 from removable drives, fixed setting respected), connection reuse and gzip, HEAD pool rate limit,
                  dashboard sends only changes, running totals match a full recount),
                  new-computer package (round trip; one per computer; deleted after a verified import and
                  kept after a failed one; expires after 7 days; never contains the API key, secret or
                  internal-disk paths; refuses another Flickr account; settings applied only after confirming),
                  regular sharing (drive index written only when changed and at most weekly, one current
                  copy per drive, snapshot skipped when the library is unchanged, drive lists compacted,
                  package import and shared-folder build give identical results;
                  shared settings converge with newest-wins and tie-break; this-computer
                  settings never shared; known drives matched by volume ID whatever their letter; suggestions
                  never auto-added; upload-once results and drive index applied on add; drive index
                  downloaded only when that drive is connected; new computer can build from the shared folder alone),
                  API key and secret (only the key's last four characters shown once saved, never written to the shared folder,
                  only a hash of the key in heartbeats, mismatch warning),
                  setup checks (nothing runs in the background after setup, daily health check, echo
                  tokens expire and never accumulate, one reachability check per drive, HEIC modules not
                  loaded until needed, start-up file prefers the venv Python, install endpoint ignores input,
                  uploads blocked until required steps pass, path switches automatically when other
                  computers are or aren't found, venv created only in the data folder, start-up file
                  refuses Python older than 3.14 and never installs without confirmation),
                  autostart files generated correctly for each system,
                  installing and updating (code folder and data folder independent, backup before a
                  migration, older version refuses migrated databases and offers the backup, a sample of every old
                  format upgraded (`test_old_databases.py`, decision #301), version
                  mismatch banner, newer major format pauses uploads, stale start-at-login entry detected),
                  memory (soak test with tracemalloc: no steady growth over thousands of uploads, HEIC
                  conversions, scans, ledger reads and dashboard polls; bounded queues and caches;
                  self-restart above the ceiling resumes without re-uploading),
                  storage (a simulated year stays under 600 MB locally and 250 MB per computer in Drive
                  with defaults; downloads and expired packages removed; logs rotate; damaged/ cleaned
                  after 30 days; no temporary photo copies; only own files cleaned up),
                  engine with a fake Flickr, dashboard security
```

