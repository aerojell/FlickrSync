# FlickrSync: instructions for Claude

FlickrSync is a background app that uploads photos and videos from local folders and external drives to one Flickr account. It skips anything already on Flickr, runs on several computers at once without duplicating uploads, and shows a local browser dashboard.

## Read first

1. `docs/STATUS.md`: where the project stands and what comes next (one page).
2. `docs/PLAN.md`: an **index** of the specification, which is the **source of truth**. It lists one file per section in `docs/plan/`. Open only the section you need. A reference "PLAN.md -> *Storage*" means the section of that name.
3. `docs/DECISIONS.md`: why each choice was made and which alternatives were rejected (decisions 112 onwards; 1 to 111 are in `docs/archive/`, with an index at the top). Check it before proposing something that was already considered.
4. `docs/FOR-OTHER-APPS.md`: the **v1.8 data-exchange spec and local API** with the user's other photo apps (FlickrOrganizer, and a local photo app). Shared files must match it exactly; change it only by its *Versions* rules.
5. `docs/mockup/MOCKUP.md`: the dashboard design (ten screens, including the Style guide).
6. `docs/DESIGN.md`: the design system (colours, type, spacing, components) the dashboard must follow. Approved (decision #116) and enforced by `tests/test_design.py`. A UI change goes into the mockup (and its **Style guide** screen, if it is a new colour or component) and into `DESIGN.md` first, then the app. Never add a one-off colour, font size, radius or shadow to the dashboard's files (`flickrsync/dashboard.html` and `flickrsync/ui/`); if something doesn't fit a listed component, raise it as a design question.

Also: `docs/KNOWN-ISSUES.md`, `docs/REAL-SERVICE-CHECKS.md`, and `docs/archive/` (history; read only when asked).

## How this user likes to work

- **Plan before code.** For any new feature or significant change, first propose the changes to the plan section (and the mockup if the UI changes) and wait for approval. Don't write code until the user says to go ahead.
- **The user reviews the user interface closely.** They look at the mockup and often ask for small changes (a button, a text box, wording).
  - Show the mockup (open the published canvas) when asked, and again after changes. Change the mockup and its docs first; build the screen only after they say "go".
  - Make a UI change in every place it applies (for example, every path box), and say which screens you changed.
  - When a UI change leaves a case with no way forward (for example, no folder picker on Linux), raise it with a recommended default.
- **Stop immediately** when asked to pause, and report what's done and what isn't.
- **Ask about real decisions,** with a recommended default for each so the user can say "go". Don't skip step 9f's screen-by-screen check against the mockup.
- **Keep the docs in step.** After any agreed change: one `DECISIONS.md` entry (with the date and reason), the affected plan section in `docs/plan/`, and `STATUS.md`. The one other record is the end-of-session `/wrapup` (a line in `docs/session-log.md`, up to 3 bullets in `docs/lessons.md`). No commit hashes in any document (`tools/check_docs.py` fails on them).
  - **Write `STATUS.md` as it will read after the commit, and commit it with the work,** so it is never stale once the user says "commit". Say "done" or "committed", never "not committed" or "waiting to be pushed". Keep "Waiting on you" to real decisions. Keep it to one page.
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
10. **The new-computer package is one-time only.** It's deleted after import, or after 7 days, and is never used for ongoing sharing. Anything computers need from each other regularly goes through the regular-sharing files (PLAN.md -> *Regular sharing between computers*).
11. **Other apps can only reduce uploads.** Files under `CedarwoodApps/` and `CedarwoodApps-local/` are read-only input that can only turn an upload into a skip (tombstones, aliases, local deletions) or save work (moves and fingerprints, used only when size and modified time match exactly). Never let them trigger an upload, a Flickr call or a write. FlickrSync never writes outside its own folders, and keeps its own API key with `write` permission only, even though the user's organizer apps may delete.
12. **The shared packages stay neutral.** `cedarwoodcommon` contains nothing about Flickr, and `flickrcommon` contains no Flickr method names and no app's allowlist; each app passes its own. Dependencies go one way: apps → `flickrcommon` → `cedarwoodcommon`. The safety test scans `flickrsync/` and both packages. Never move the Organizer's delete code into a shared package.
13. **People data never leaves the computer through FlickrSync.** With "Remove people tags from uploads" on (default), face regions and person names are stripped from the uploaded copy in memory. FlickrSync never writes anything from the local exchange (`CedarwoodApps-local/`) to Google Drive. It still never modifies original files.
14. **The local API can only ask, never act.** Upload requests are accepted only from a paired app with the `upload` permission, and still go through every normal check. No endpoint may delete, edit, change settings or call Flickr directly. Tokens are stored only as hashes. Keep the custom-header, Host and localhost checks on every API call.

## Install, update, versions

- Users install with `git clone` (or a zip) and update with `git pull` + restart (PLAN.md -> *Installing and updating*). Never assume an installer.
- **Code and data stay apart.** Nothing the app writes goes into the code folder.
- **Database migrations only move forward.** A backup is made before each one, and an older version must refuse a newer database and offer that backup.
- **Versions:** bump the single repository version for every release. Format changes follow the spec's *Versions* rules. A computer that sees a newer *major* format pauses uploads.

## Technical constraints

- **Python 3.10+, standard library only.** The one optional dependency is `pillow` + `pillow-heif` (HEIC to JPEG), installed only into FlickrSync's own venv in its data folder, imported only when first needed. The start-up files check for Python 3.10+ first.
- **Cross-platform:** Windows first, plus macOS and Linux. Use `pathlib` and `os.path`; never hard-code path separators. Writes are atomic (temporary name, then rename).
- **Fonts are bundled** (Inter, Space Grotesk, JetBrains Mono, in `flickrsync/fonts/`) and served by the app. Never default to system fonts, link a font host, or remove a bundled file; a new font file gets its licence text beside it (`docs/DESIGN.md` Type).
- **Dashboard security:** bind to 127.0.0.1 only, check the Host header, require a custom header on every POST.
- **Footprint, memory and efficiency:** follow PLAN.md -> *Database design and footprint*, *Storage*, *Memory*, *Resource use* and *Efficiency*. Any new table, column, file, queue or cache needs a size, a limit and a clean-up rule there before it is built. The size-budget, footprint and soak tests must keep passing.
- **Code layout:** PLAN.md -> *Files*.

## Testing

- Run the quick tests with `python tools/run_tests.py` (they include the document check; `python -m unittest discover -s tests` runs the same tests one at a time). A name runs just those files: `python tools/run_tests.py uploader`. Add new tests alongside the code you change.
- Run the slow soak and footprint tests too, with `python tools/run_tests.py --slow`, before a release and after changes to the engine, storage or sharing.
- **Tests never call the real Flickr API.** Use the fake Flickr client. Multi-computer behaviour is tested with simulated computers sharing a temp folder.
- The safety allowlist test and the database size-budget tests must always pass.
- **To look at the dashboard with data in every state,** run `python docs/mockup/drafts/run_busy_demo.py` (fake data, never the real folder). Check a UI change there, in light and dark, before saying it is done.
