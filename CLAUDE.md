# FlickrSync: instructions for Claude

FlickrSync is a background app that uploads photos and videos from local folders and external drives to one Flickr account. It skips anything already on Flickr, runs on several computers at once without duplicating uploads, and shows a local browser dashboard.

## Read first

1. `docs/STATUS.md`: where the project stands and what comes next.
2. `docs/PLAN.md`: the full specification. **This is the source of truth.**
   - **Never read `docs/PLAN.md` whole.** It's over 1,000 lines. Search it for the section you need (its `##` headings are a good index), or read only the lines you need.
3. `docs/DECISIONS.md`: why each choice was made and which alternatives were rejected. Check it before proposing something that was already considered.
4. `docs/FOR-OTHER-APPS.md`: the **v1.7 data-exchange spec and local API** with the user's other photo apps (FlickrOrganizer, and a local photo app). Shared files must match it exactly; change it only by its *Versions* rules.
5. `docs/mockup/MOCKUP.md`: the dashboard design (ten screens, including the Style guide).
6. `docs/DESIGN.md`: the design system (colours, type, spacing, components) the dashboard must follow. Approved (decision #116) and enforced by `tests/test_design.py`. A UI change goes into the mockup (and its **Style guide** screen, if it is a new colour or component) and into `DESIGN.md` first, then the app. Never add a one-off colour, font size, radius or shadow to `dashboard.html`; if something doesn't fit a listed component, raise it as a design question.

## How this user likes to work

- **Plan before code.** For any new feature or significant change, first propose the changes to `docs/PLAN.md` (and the mockup if the UI changes) and wait for approval. Don't write code until the user says to go ahead.
- **The user reviews the user interface closely.** They look at the mockup and often ask for small changes (a button, a text box, wording).
  - Show the mockup (open the published canvas) when asked, and show it again after changes.
  - Change the mockup and its docs first, and build the screen only after they say "go".
  - Make a UI change in every place it applies (for example, every path box), and say which screens you changed.
  - When a UI change leaves a case with no way forward (for example, no folder picker on Linux), raise it with a recommended default.
  - Don't skip the screen-by-screen check against the mockup in step 9f.
- **Stop immediately** when asked to pause. Report what's done and what isn't.
- **Ask about real decisions,** and offer a recommended default for each so the user can just say "go".
- **Keep the docs in step.** After any agreed change, update `PLAN.md`, add an entry to `DECISIONS.md` (with the date and reason), update `STATUS.md`, and add the request and its result to `docs/REVISIONS.md`.
  - **Write `STATUS.md` as it will read after the commit, and commit it with the work,** so it is never stale once the user says "commit". Say "done" or "committed", never "not committed" or "waiting to be pushed", and don't write the commit's own hash or push state (`git log` and `git status` show those). Keep "Waiting on you" to real decisions.
  - Before committing, re-read `STATUS.md`'s top section and fix anything the commit makes untrue.
- The user is a software developer and prefers Ubuntu for their own work. The app's main target is **native Windows** (not WSL).

## Non-negotiable safety rules

These are enforced in code and covered by tests. Never weaken them, even if asked casually; if the user really wants to change one, confirm explicitly and record it in `DECISIONS.md`.

1. **Nothing already on Flickr is ever modified.** No edits, tags, titles, moves, deletes, replaces or album changes. The Flickr client allowlist is only `flickr.test.login`, `flickr.people.getPhotos` and the upload endpoint. Any other method is refused before a request is sent.
2. **OAuth permission is `write`, never `delete`.** There is no code for the replace endpoint.
3. **No albums** are created, and existing albums are never changed.
4. **Local photo and video files are read-only.** The app writes only to its own data folder, its own files in the shared folder, and its start-at-login entry.
5. **A safety test** fails the build if any Flickr method outside the allowlist appears in the code.
6. **API budget:** all computers together stay under 2,500 calls/hour, below Flickr's 3,600. Back off on HTTP 429.
7. **"Install for me"** can only create FlickrSync's venv in its data folder and install `pillow` and `pillow-heif` into it. It accepts no input.
8. **Uncertain duplicate matches are never uploaded automatically.** They go to the Review tab, or, if the user chose the *skip* setting, they're skipped as possible matches. Only the user's own choice uploads them.
9. **The SQLite databases never live in the Google Drive folders.**
   - Each computer writes only its own files there. The one exception: after a verified import, the new computer deletes the one-time new-computer package.
   - Everything in Google Drive lives under one `FlickrSync` folder that the app creates in the location the user chooses. Only `FlickrSync/shared` is available offline; `backups`, `export` (new-computer packages) and `drive-index` are online-only.
10. **The new-computer package is one-time only.** It's deleted after import, or after 7 days, and is never used for ongoing sharing. Anything computers need from each other regularly goes through the regular-sharing files (PLAN.md → *Regular sharing between computers*).
11. **Other apps can only reduce uploads.** Files under `CedarwoodApps/` and `CedarwoodApps-local/` are read-only input that can only turn an upload into a skip (tombstones, aliases, local deletions) or save work (moves and fingerprints, used only when size and modified time match exactly). Never let them trigger an upload, a Flickr call or a write. FlickrSync never writes outside its own folders, and keeps its own API key with `write` permission only, even though the user's organizer apps may delete.
12. **The shared packages stay neutral.** `cedarwoodcommon` contains nothing about Flickr, and `flickrcommon` contains no Flickr method names and no app's allowlist; each app passes its own. Dependencies go one way: apps → `flickrcommon` → `cedarwoodcommon`. The safety test scans `flickrsync/` and both packages. Never move the Organizer's delete code into a shared package.
13. **People data never leaves the computer through FlickrSync.** With "Remove people tags from uploads" on (default), face regions and person names are stripped from the uploaded copy in memory. FlickrSync never writes anything from the local exchange (`CedarwoodApps-local/`) to Google Drive. It still never modifies original files.
14. **The local API can only ask, never act.** Upload requests are accepted only from a paired app with the `upload` permission, and still go through every normal check. No endpoint may delete, edit, change settings or call Flickr directly. Tokens are stored only as hashes. Keep the custom-header, Host and localhost checks on every API call.

## Install, update, versions

- Users install with `git clone` (or a zip) and update with `git pull` + restart (PLAN.md → *Installing and updating*). Never assume an installer.
- **Code and data stay apart.** Nothing the app writes goes into the code folder.
- **Database migrations only move forward.** A backup is made before each one, and an older version must refuse a newer database and offer that backup.
- **Versions:** bump the single repository version for every release. Format changes follow the spec's *Versions* rules. A computer that sees a newer *major* format pauses uploads.

## Technical constraints

- **Python 3.10+, standard library only.**
  - The one optional dependency is `pillow` + `pillow-heif`, for HEIC→JPEG conversion. Without it, HEIC files wait under Problems.
  - It's installed only into FlickrSync's own venv in its data folder, never system-wide.
  - The start-up files (`Start FlickrSync.cmd` / `.command` / `start-flickrsync.sh`) check for Python 3.10+ before anything else.
- **Cross-platform:** Windows first, plus macOS and Linux.
  - Use `pathlib` and `os.path`; never hard-code path separators.
  - Per-user data folder: `%APPDATA%\FlickrSync`, `~/Library/Application Support/FlickrSync` or `~/.config/flickrsync`.
- **Low resource use:**
  - Below-normal process priority.
  - Background threads that sleep when idle.
  - Header-only metadata reads.
  - Streaming uploads, never loading a whole file into memory.
- **Atomic writes everywhere:** write to a temporary name, then rename. This applies to settings, heartbeats, snapshots and backups.
- **Keep the databases compact** (PLAN.md → *Database design and footprint*):
  - `state.db` holds what only this computer knows; `catalog.db` holds the rebuildable Flickr library list.
  - Integer IDs and timestamps, binary SHA-1, small codes in place of text labels.
  - Paths stored once (`folders` table + relative paths). The skip log is read from the file index.
  - No derived columns, and only partial indexes where needed.
  - The size-budget tests (`state.db` under 45 MB, `catalog.db` under 35 MB at full scale) must keep passing. Any new table or column needs a footprint check.
- **Keep the footprint slim** (PLAN.md → *Storage*):
  - Every table, file or folder that can grow needs a typical size, a limit and a clean-up rule in the Storage tables before it's built.
  - Never copy photos, never save what can be derived, delete downloads once imported, and only clean up FlickrSync's own files.
  - Write to Google Drive only when something changed (drive indexes, snapshots), and compress large files.
  - The footprint test (a simulated year: under 600 MB locally, 250 MB per computer in Google Drive) must keep passing.
- **Keep memory flat** (PLAN.md → *Memory*):
  - Under about 150 MB normally. Every queue, cache and log held in memory has a fixed maximum size.
  - The catalog and file index stay in SQLite, read in pages, never loaded into dicts.
  - Close Pillow images, cursors, HTTP responses and files with `with` blocks.
  - Import Pillow and pillow-heif only when a HEIC is first converted or thumbnailed, never at start-up.
  - The soak test (`tracemalloc`) must keep passing.
- **Stay efficient** (PLAN.md → *Efficiency*):
  - Prefer quick rescans and let external drives sleep.
  - Refresh the catalog at most every 5 minutes.
  - Reuse connections and request gzip.
  - Write heartbeats only on change.
  - Parallel uploads are automatic (up to 4) and must back off on HTTP 429, errors, the speed cap and the API allowance; at most 2 from removable drives.
  - Never write temporary copies of photos.
  - The dashboard sends only what changed.
- **Fonts are bundled (required, `docs/DESIGN.md` Type; checked by `tests/test_design.py`)** in `flickrsync/fonts/` and served by the app itself (`server.py` `FONTS`, policy `font-src 'self'`); never link a font host. A new font file also gets its licence text beside it.
- **Font styles matter to the user; never default to system fonts.** The dashboard must always render in Inter, Space Grotesk and JetBrains Mono, never in whatever the computer has. Don't rely on an installed font, don't add a system font as the intended look, and don't remove or skip a bundled file to save space or time. A system font is only the last fallback in a stack (for a script the bundled files lack, such as Asian scripts, left for the next version, decision #124).
- **Dashboard security:**
  - Bind to 127.0.0.1 only and check the Host header.
  - Require a custom header on every POST.

## Code layout (planned)

```
spec/v1/        FOR-OTHER-APPS.md, JSON Schemas, sample files
cedarwoodcommon/ files.py  apps.py  volumes.py  metadata.py  localapi.py   (general; shared with all the user's apps)
flickrcommon/   exchange.py  flickrclient.py  match.py                       (Flickr-specific; shared with the Flickr apps)
run.py, README.md
flickrsync/
  __main__.py  config.py  db.py  scanner.py  heic.py  flickr.py
  budget.py  catalog.py  matcher.py  stats.py  shared.py  transfer.py  backup.py  recovery.py
  setupcheck.py  pickfolder.py  folderwindow.py  review.py  backuptab.py  settingstab.py  setuptab.py  setupflickr.py  otherapps.py  engine.py  services.py  jobs.py  instance.py  server.py  localapi.py  dashboard.html  autostart.py
tests/  (incl. tests/contract/)
```

What each module does is in `docs/PLAN.md` → *Files*.

## Testing

- Run the quick tests with `python -m unittest discover -s tests`. Add new tests alongside the code you change.
- Run the slow soak and footprint tests with `FLICKRSYNC_SLOW_TESTS=1` before a release and after changes to the engine, storage or sharing.
- **Tests never call the real Flickr API.** Use the fake Flickr client.
- Multi-computer behaviour is tested with simulated computers sharing a temp folder with random sync delays.
- The safety allowlist test and the database size-budget tests must always pass.
- **To look at the dashboard with data in every state,** run `python docs/mockup/drafts/run_busy_demo.py` (fake data in a temporary folder, never the real one, not connected to Flickr). Check a UI change there, in light and dark, before saying it is done; an empty demo hides bugs (the Folders list once went blank only while an Upload-once folder was uploading).

## Things to verify against the real services

These are assumptions to check during the build, with care not to modify anything on the account:
- That `url_o` HEAD sizes equal the original upload's size.
- How deep `people.getPhotos` paging goes before results are capped.
- How quickly new uploads appear in the getPhotos listing.
- How Google Drive for desktop marks online-only files on Windows and macOS.
