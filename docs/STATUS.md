# Status

**As of 2026-11-21: build step 0 has started. Part 0a is done and waiting for review.**

## Build progress

Step 0 is done in four parts, each followed by a review stop:

- **0a: done.** Layout, `spec/v1/`, `cedarwoodcommon/files.py`, contract tests. 50 quick tests pass on Windows (Python 3.14.10).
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
- **0b: next.** `cedarwoodcommon`: `apps.py`, `volumes.py`, `metadata.py`, `localapi.py`. Before `localapi.py` adds its two small tables, add them to PLAN.md's Storage table.
- **0c:** `flickrcommon`: `exchange.py`, `flickrclient.py`, `match.py`.
- **0d:** contract tests for everything the packages write, the dependency-direction test, and an early safety scan of both packages.

**Running the tests on Windows:** `python -m unittest discover -s tests` from the repository folder. Python was installed with winget for the current user; open a new terminal so it's on PATH, or use `%LOCALAPPDATA%\Programs\Python\Python314\python.exe`. The code avoids anything newer than Python 3.10, but it has only been run on 3.14 so far.

## Open questions found while building (spec v1.3)

Neither one blocks 0b. Both should be settled before 0c writes the decisions file and the pairing endpoints.

1. **`forget_computer` in `decisions/*.jsonl` (4.3):** the spec gives the extra field as `computer`, but every line already has `computer` for the computer that wrote it. One field can't hold both. *Suggested fix:* add a field `forget` holding the forgotten computer's ID. That only adds a field, so it's a minor (v1.4) change.
2. **Pairing poll (12.2):** the spec only defines the `pending` and `approved` states. It doesn't say what the app gets after **Deny**, or after 10 minutes with no answer. *Suggested fix:* add `denied` and `expired` (also v1.4).

Also noticed: the spec's example times (e.g. `1763740800`) are in November **2025**, not 2026. This is harmless, and the samples follow the spec's numbers, so the sample month files are named `2025-11`.

## Done (planning)

- Full specification: `docs/PLAN.md`
- Decision log: `docs/DECISIONS.md`
- Dashboard mockup, nine screens: `docs/mockup/` (see `MOCKUP.md`); live private canvas https://claude.ai/artifact/KaQJakKfK2kR4XeTwUF3z3
- User manual (private doc): https://claude.ai/artifact/EbbmNzDArivLriVREy6Xij

Some draft code was written early in the first session, before the plan existed. The user asked to start over with a plan first, so that draft was discarded and **isn't part of this kit**. Start the build from scratch, following `PLAN.md`.

## Next steps (build order from PLAN.md)

0. *(in progress, see Build progress above)* Repository layout, `spec/v1/` schemas and samples, `cedarwoodcommon` (files, apps, volumes, metadata, local API base) and `flickrcommon` (exchange, client, match) with contract tests
1. Config, databases (`state.db` + `catalog.db`, compact schema, skip log as a view, housekeeping, running totals, size-budget tests), scanner (quick and full rescans)
2. Flickr client (persistent gzip connections, HEAD pool) + safety allowlist test
3. Metadata reader, HEIC converter, catalog, matcher, with tests for bursts, edited copies, missing dates, HEIC/JPG twins and Live Photo clips
4. Shared folder and regular sharing, other-apps exchange (tombstones, aliases, FOR-OTHER-APPS.md) (incl. shared settings, known drives, drive file indexes), API budget, one-time new-computer package, with the n-computer simulation tests
5. Engine, recording upload statistics, with the memory rules, self-restart and soak test
6. Backups and start-up recovery, plus the footprint report and footprint test
7. Time estimate
8. Setup checks for both paths (first computer / adding another computer), start-up files, FlickrSync's own venv for HEIC support, and autostart for Windows, macOS and Linux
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

## The user's setup

- Two computers today, both native Windows.
- Google Drive for desktop on both, signed in to the same Google account. One `FlickrSync` folder, created by the app in a location the user chooses, with `shared` (available offline) and `backups`, `export`, `drive-index` (online-only).
- A Flickr library of more than 1 TB, originally uploaded through Flickr's web uploader and Uploadr.
- External drives that get plugged in and out.
- That `winget install Python.Python.3.14` is the current Windows command, and how Python's newer "install manager" changes the python.org route.
- That `python -m venv` works with every Windows Python source (python.org, winget, Microsoft Store), and that `pillow-heif` wheels exist for the Python version installed.
