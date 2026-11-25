# Status

**As of 25 Nov 2026.** Build steps 0 to 7 are done and committed; **step 8 is in progress** (8a, 8b done; 8c committed; **8d-1 built, waiting for your review**; 8d-2, 8d-3 and 8e to do); steps 9 and 10 are not started. **1,158 quick tests pass** (Windows, Python 3.14.10; 3 skipped). Last commit: `062ddcd`.

## Next

1. **Review 8d-1** (built 25 Nov, not committed): `flickrsync/services.py` and `tests/test_services.py`. It builds the object graph and the `Services` methods; `rewire()` rebuilds what depends on the login or `drive_location`; uploads pause with a reason when the login, the Drive folder or the shared folder is missing, or a newer major format is seen (`note_newer_format`). The engine has no jobs or upload workers yet.
2. **8d-2 then 8d-3** (decision #93): the engine jobs by group, then the hooks and pause rules (the backlog below). It must provide `services.build(context)` returning an object with the `Services` methods in `__main__.py` (`start`, `stop`, `flush`, `shutdown_backup`, `close`, `import_package`, `new_computer_package`, `dashboard_url`, `restart_ready`). Until then `python run.py` stops with "services aren't built yet".
3. **8e** end-to-end test with the fake Flickr, plus the slow tests.
4. **Decision checkpoint before step 9 (scheduled by the user, 24 Nov):** discuss and answer three open questions first: (a) Flickr's code 9, *duplicate detected*: keep it a Problem or treat it as "already on Flickr" (needs one read-only check of the real service); (b) when to do the real-service check pass (the list below), and which of its items could change step 9; (c) a real Python 3.10 run, and a real macOS or Linux run, and when.
5. **Step 9** server, dashboard and local API (port 8765 first, then the next free port up to 8774, published as `dashboard_url`). **Step 10** README, version, migrations.

Each part ends with a review stop. Plan: `PLAN.md` → *Build order*; reasons: decision #83.

## Outstanding issues

### Waiting on you
- **Push** `f91d1a4`.
- *(Done 24 Nov, not committed.)* `FOR-OTHER-APPS.md` 11.6 now says people-tag removal covers JPEG, PNG and TIFF and that IPTC keywords are not changed (a v1.6 clarification; no format change). `spec/v1/FOR-OTHER-APPS.md` is the same file.
- *(Done 24 Nov, not committed.)* **IPTC keywords** that are a `People|` branch or match a person's name in the XMP are now blanked (decision #89). Still not covered: a person named only in IPTC with no XMP people data, a PNG's `Raw profile type iptc` text, a dropped (unparseable) XMP's names, and data after the image end.
- *(Done 24 Nov, not committed.)* **Review finding 9** is fixed (decision #88): the codes now follow Flickr's upload documentation, and a failure reply with no code is capped like the other temporary ones. **Still to check on the real service** (read-only): that code 9 (*duplicate detected*, which carries the existing item's ID) behaves as documented; today it is a Problem, but it may be better treated as "already on Flickr".

### Built but not wired (owner step in brackets)
Every module below works and is tested alone; nothing calls it yet.
- **Start-up and shutdown [8c built the order; 8d the rest]:**
  - *(Done in 8c: `recovery.startup` before `Database` with `Backups.before_migrate`; `log.setup`; `Backups.close()`; the lock; the shutdown order.)*
  - `clean_temp()` at start-up.
  - The format guard (a newer major format pauses uploads).
  - Re-launching the process after `Engine.restart_ready`.
  - The shutdown backup and the shutdown `flush_ledger()`.
  - `ActivityClock.close` at shutdown.
- **Engine jobs [8d]:**
  - Scans, `Catalog.refresh`, `Matcher.check_pending`, `Uploader.claim_next` / `settle` / `recover_interrupted`.
  - The polls: `Decisions`, `PeerLedger`, `RemoteApps`, `LocalApps`.
  - `Decisions.apply_to_files` after hashing, and `hash_review`.
  - `LocalApps.release()` when hashing pauses.
  - Backups `run_scheduled` (heavy), the weekly Drive backup (heavy), `DriveSpace.check` every 6 hours.
  - The 5-minute estimate job and `ActivityClock` ticks, and a recalculation when a folder goes online or offline.
  - The 10-second `flush_ledger(force=False)`, the weekly snapshot, nightly housekeeping.
- **Hooks [8d]:**
  - `heavy=True` on the heavy jobs, and the `allowed` hook for `LocalApps`.
  - `Claims` built with the database.
  - `finish_t` into the heartbeat.
  - `Recovery.catch_up` / `finish` (with `online_folders`) and `pause_reason` as the engine's pause hook.
  - `blocks_package` before `Packages.create`, and `blocks_uploads` as a pause reason.
  - The HEIC "1 GB free" rule using `memory.free_bytes()`.
  - `Heartbeats.write(extra=SetupEcho.heartbeat_fields(...))` and `SetupEcho.observe` (8a).
- **Run options [8c, built]:** `--restore`, `--backup-now`, `--footprint`, `--install-heic`, `--install-autostart` work now. `--import` and `--new-computer-package` call the services, so they work when 8d lands.
- **Dashboard [9]:**
  - The Backups tab (Drive card, options, Restore), "Restore this computer from a backup" on Setup, and the recovery banner.
  - The Overview estimate card.
  - Setup endpoints (Install for me must ignore any request body).
  - The local API server, which must follow the batch D answers in `PLAN.md` step 9: only the lookup handler holds the `LookupCache`, cache hits cost no rate budget, a per-app per-call `RateLimiter` in front of every endpoint, an ended change-feed call answers 200 with the cursor it was sent.
- **Docs [10]:** `README.md` still describes the handoff kit; rewrite for git clone / git pull.

### Verify against the real services (read-only; never modify the Flickr account)
Marked ✱ are new from step 8a.
- ✱ How Google Drive for desktop marks online-only files (Windows file attributes, macOS dataless flag) and whether `shared` can be set to offline by hand. The Drive test relies on both.
- ✱ Start at login on real systems: sign out and in on Windows (the `.vbs` was run for real here, but not from the Startup folder), and on macOS and Linux (only the file texts are tested). Check the Task Manager › Startup apps entry on Windows, that a LaunchAgent with `RunAtLoad` starts at the next login, and that the systemd user service works with and without `loginctl enable-linger`.
- ✱ The Drive process name (`GoogleDriveFS.exe`, `Google Drive`) and the volume label ("Google Drive") used to find the drive.
- ✱ `python -m venv` and `pillow-heif` wheels for this Python, and `winget install Python.Python.3.14`.
- `url_o` HEAD sizes equal the original's size; how deep `people.getPhotos` pages before a cap; how quickly a new upload appears in the listing and in machine-tag searches; whether a deleted item leaves the listing at once (tombstones rely on it).
- Flickr honours `Accept-Encoding: gzip`; how much 2, 3 and 4 parallel uploads help and whether Flickr pushes back (429) at 3 or 4.
- Whether Google Drive for desktop re-uploads a changed file whole, how long it keeps replaced and deleted versions (30 days?) and whether they count toward storage (decision #77).
- Folder modification times on the user's NTFS/exFAT drives; the free and total space reported for the Drive volume against the account's storage.
- Which XMP fields common tools use for people (Lightroom, digiKam, Windows Photos, Picasa, Apple Photos) and that Flickr shows nothing after stripping; which video originals Flickr keeps and how it reports video date taken.
- That a file being uploaded can't be moved or deleted on Windows, and how macOS and Linux behave.
- The "your apps" page shows the key and secret to its owner.

### Environment and test gaps
- **Never run on a real Python 3.10** (only 3.14.10). Source scans check the syntax and the standard-library names, but a real 3.10 run is still worth doing once.
- **Linux and macOS code is only tested with made-up system output.** WSL Debian here has no Python.
- **Slow tests** (soak, footprint, full-scale estimate timing; `FLICKRSYNC_SLOW_TESTS=1`): all 1,031 passed on 24 Nov (945 s) after the code review fixes and step 8a. Run them again after step 8d (the engine wiring), before a release.
- The 3 skipped tests here are the POSIX symlink test(s) and the slow timing test.

### Known limits (by design, for awareness)
- A damaged or unreadable JPEG, PNG or TIFF becomes a Problem instead of uploading, because the app can't tell whether it holds people data.
- A drive file that is unplugged when recovery finishes is scanned in full when it returns; the matcher covers files the ledger replay couldn't see.
- Google Drive's `G:` reports FAT32, so a watched folder inside it would always get full rescans.
- The Windows Drive-root search asks each drive letter D to Z for its label, which can wake a sleeping external drive. It runs only while the Setup tab asks for it.

## Build progress (details: `DECISIONS.md` by number, `REVISIONS.md` by date)

| Step | What | Commit | Decision |
|---|---|---|---|
| 0a to 0d | Layout, `spec/v1`, `cedarwoodcommon`, `flickrcommon`, contract tests, safety and source scans | `09b2980` `ebc0282` `2149e14` `b5cd359` | |
| 1a to 1d | Config, databases (`state.db`, `catalog.db`), running totals and housekeeping, scanner | `2e77a42` `f791959` `22994a0` `a07839c` `da8ff59` `d9c7e22` | #54, #56 |
| 2 | Flickr client layer and allowlist | `b40ca4e` | |
| 3a to 3c | Catalog, HEIC converter, matcher | `746942b` `222f5ff` `04a7eec` `0d3f5a1` | #60 to #62 |
| 4a to 4e | Budget, heartbeats, claims, other apps, decisions, snapshots, drives, new-computer package, n-computer simulation | `32c9e8f` `7536b3b` `8641675` `d81fc3a` `3e97f93` | #63 to #68 |
| 5a to 5e | People-tag removal, upload pipeline and crash recovery, parallel uploads and statistics, engine threads, memory watch and soak test | `dbff63d` `778f35c` `8ee4f6e` `d1b41d4` `7d3c41d` `47d07e0` | #69 to #74, #78 |
| Reviews | Code review of 23 Nov (10 findings, all fixed; finding 9 in #88) | `635b23e` `921bb5f` | #75, #76, #88 |
| Efficiency A to D | Read gates, `peer_claims`, batched ledger, weekly Drive cadences, `heavy_ok`, local API limiters | `7411c77` `e244e4d` `646ba45` `f97d68a` | #77 |
| 6a to 6c | Local backups, start-up recovery, weekly Drive copy, Drive space, footprint report | `219f3f5` `e45f2e3` `6fd64ae` | #79 to #81 |
| 7 | Activity clock and time-to-finish estimate | `d6fdb47` | #82 |
| Review 24 Nov | Nine findings: PNG/TIFF people tags, recovery, ledger lock, backups, engine hold; parallelism now probes up from 2 | `2584a09` `746cebe` | #84, #85 |
| 8 plan | Step 8 in five parts | `2584a09` | #83 |
| **8a** | `setupcheck.py`, `shared.SetupEcho`, `Matcher.dry_run` | `f91d1a4` | #86 |
| **8b** | `autostart.py`: Windows `.vbs`, macOS LaunchAgent, Linux desktop entry and systemd user service; takes effect at the next login; out-of-date detection and fix | `7b23cff` | #90 |
| **8c** | `run.py`, `__main__.py`, `instance.py`, the three start-up files; single instance, start-up and shutdown order, every flag | `062ddcd` | #91, #92 |

State of the data formats: `state.db` format 5, `catalog.db` per `snapshot.sql`, spec v1.6.

## Spec changes during the build
- **v1.4 (21 Nov 2026):** `forget_computer` decision lines name the hidden computer in a `forget` field; pairing polls can answer `denied` and `expired` (decision #50).
- **v1.5 (21 Nov 2026):** a lookup can answer `skipped` with reason `possible_match` and the candidates in `flickr_ids` (decision #56).
- **v1.6:** the local API's limits (decision #77).
- The spec's example times (for example `1763740800`) are in November **2025**; harmless. The sample month files are named `2025-11`.
- Heartbeats carry three extra FlickrSync fields for the Setup echo (`setup_token`, `setup_token_t`, `seen_tokens`). The contract allows extras, so the spec is unchanged.

## Found on the real machine
- Google Drive for desktop's `G:` reports **FAT32** (volume ID `1983-1116`, label "Google Drive").
- `pillow` 13.0 and `pillow-heif` 1.8.1 are installed here, so the HEIC tests run for real.
- Python 3.14.10 came from winget for the current user; open a new terminal so it's on PATH, or use `%LOCALAPPDATA%\Programs\Python\Python314\python.exe`.

## The user's setup
- Two computers today, both native Windows, each with Google Drive for desktop on the same Google account.
- One `FlickrSync` folder, created by the app in a location the user chooses: `shared` available offline; `backups`, `export` and `drive-index` online-only.
- A Flickr library of more than 1 TB, originally uploaded through Flickr's web uploader and Uploadr. External drives that get plugged in and out.

## Defaults the user accepted without discussing
Plain Python install (no .exe), Python 3.10+; uploads at the same time: Automatic (up to 4); new uploads private; oldest first; claim wait 10 minutes; 2 GB backup cap.

## Running the tests
- Quick: `python -m unittest discover -s tests` from the repository folder (about 3 minutes).
- Slow (soak, footprint, full-scale timing): set `FLICKRSYNC_SLOW_TESTS=1`. Run them before a release and after changes to the engine, storage or sharing.
- The code avoids anything newer than Python 3.10 (a test checks this).

Some draft code written early in the first session was discarded; the build started again from the plan.
