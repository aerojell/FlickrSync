# FlickrSync: instructions for Claude

FlickrSync is a background app that uploads photos and videos from local folders and external drives to one Flickr account. It skips anything already on Flickr, runs on several computers at once without duplicating uploads, and shows a local browser dashboard.

## Read first

1. `docs/STATUS.md`: where the project stands and what comes next (one page).
2. `docs/PLAN.md`: an **index** of the specification, which is the **source of truth**. It lists one file per section in `docs/plan/`. Open only the section you need. A reference "PLAN.md -> *Storage*" means the section of that name.
3. `docs/DECISIONS.md`: why each choice was made and which alternatives were rejected (decisions 185 onwards; 1 to 184 are in `docs/archive/`, with an index at the top). Check it before proposing something that was already considered.
4. `docs/FOR-OTHER-APPS.md`: the **v1.11 data-exchange spec and local API** with the user's other photo apps (FlickrOrganizer, and a local photo app). Sections 11 to 13 are in `docs/FOR-OTHER-APPS-LOCAL.md`. Shared files must match it exactly; change it only by its *Versions* rules.
5. `docs/mockup/MOCKUP.md`: the dashboard design (ten screens, including the Style guide).
6. `docs/DESIGN.md`: the design system (colours, type, spacing, components) the dashboard must follow. Approved (decision #116) and enforced by `tests/test_design.py`. A UI change goes into the mockup (and its **Style guide** screen, if it is a new colour or component) and into `DESIGN.md` first, then the app. Never add a one-off colour, font size, radius or shadow to the dashboard's files (`flickrsync/dashboard.html` and `flickrsync/ui/`); if something doesn't fit a listed component, raise it as a design question.

Also: `docs/KNOWN-ISSUES.md`, `docs/REAL-SERVICE-CHECKS.md`, and `docs/archive/` (history; read only when asked).

## How this user likes to work

- **Plan before code.** For any new feature or significant change, first propose the changes to the plan section (and the mockup if the UI changes) and wait for approval. Don't write code until the user says to go ahead.
- **The user reviews the user interface closely.** They look at the mockup and often ask for small changes (a button, a text box, wording).
  - Show the mockup (open the published canvas) when asked, and again after changes. Change the mockup and its docs first; build the screen only after they say "go".
  - Make a UI change in every place it applies (for example, every path box), and say which screens you changed.
  - When a UI change leaves a case with no way forward (for example, no folder picker on Linux), raise it with a recommended default.
- **Keep sessions cheap: read only the part of a file you need.** Search first (Grep, or the plan index), then read just the lines or section that matter (`offset` and `limit`). Read a whole file only when you must change most of it or the user asks. The same goes for tool output: send long test and command output to a file and read the tail.
- **Dates and times are the user's local time,** never UTC. Take today's date from the computer (`date` in the shell), not from the timestamps of a tool result, GitHub run or artifact (they are UTC and can be a day ahead in the evening). This applies to every date in the docs, decisions, status and session log.
- **Never blame the user for something they weren't asked to do.** Don't say they "didn't give" or "didn't tell" me a result the step never asked for, and don't add a request to a message that the steps file doesn't have. If I need something and can read it myself (the API, the log, the database), read it; if only the user can see it, the steps file asks for it first.
- **When I ask the user to check specific photos on Flickr, give a link for each one.** Read the Flickr photo ID from the app's database (`files.flickr_id` in `state.db`, read only) and give `https://www.flickr.com/photo.gne?id=<ID>` (it needs no account number), with the file name beside it. A steps file does the same.
- **Never delete files or folders myself.** Not even test data, clean-up items or my own scratch files in the project. Give the user the exact commands (PowerShell, one per code block, each path in full, no wildcards) and let them run them. I may list or measure what would go (read only) first.
- **Stop immediately** when asked to pause, and report what's done and what isn't.
- **Ask about real decisions,** with a recommended default for each so the user can say "go". Don't skip step 9f's screen-by-screen check against the mockup.
- **Size a limit from real data.** Before recommending or keeping a limit, threshold or cap (including one already in the code or plan), measure what it has to cover where you can, and recommend a value that covers every case found, with some buffer. If that costs too much (time, downloads, memory, disk, API calls), say what it costs and what a lower value would miss, and let the user choose.
- **Never lose collected data or content.** Never delete, shorten, merge or drop text, data or records from any document, log, lesson, known issue, decision or file to meet a size limit, or to tidy. **Split it instead:** move it word for word to an archive or detail file, say where it went, and tell me *before* any content would go. If something truly has to go, ask first.
- **Keep the docs in step.** After any agreed change: one `DECISIONS.md` entry (with the date and reason), the affected plan section in `docs/plan/`, and `STATUS.md`. The one other record is the end-of-session `/wrapup` (a line in `docs/session-log.md`, up to 3 bullets in `docs/lessons.md`). No commit hashes in any document (`tools/check_docs.py` fails on them).
  - **Write `STATUS.md` as it will read after the commit, and commit it with the work,** so it is never stale once the user says "commit". Say "done" or "committed", never "not committed" or "waiting to be pushed". Keep "Waiting on you" to real decisions. Keep it to one page.
  - Before committing, re-read `STATUS.md`'s top section and fix anything the commit makes untrue.
- The user is a software developer and prefers Ubuntu for their own work. The app's main target is **native Windows** (not WSL).

## Steps I carry out myself

@docs/STEPS-RULES.md

## Before any commit: nothing private goes to GitHub

The repository is public (decision #230). Before every commit, check the changed and new files for keys and tokens, data files (logs, databases, login files, reports, photos) and personal details (email addresses, account IDs, real names, photo names or places, screenshots of real data). Never print a secret. Say what you found, or that you found nothing; ask about personal details. `.githooks/pre-commit` (`tools/check_secrets.py`) blocks known shapes; never skip it with `--no-verify`. Once per clone: `git config core.hooksPath .githooks`.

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
   - Each computer writes only its own files there. The two exceptions: after a verified import, the new computer deletes the one-time new-computer package; and `shared/FOR-OTHER-APPS.md`, one file for all computers, is written by a computer whose spec version is newer than the copy there (decisions #184, #190).
   - Everything in Google Drive lives under one `FlickrSync` folder that the app creates in the location the user chooses. Only `FlickrSync/shared` is available offline; `backups`, `export` (new-computer packages) and `drive-index` are online-only.
10. **The new-computer package is one-time only.** It's deleted after import, or after 7 days, and is never used for ongoing sharing. Anything computers need from each other regularly goes through the regular-sharing files (PLAN.md -> *Regular sharing between computers*).
11. **Other apps can only reduce uploads.** Files under `CedarwoodApps/` and `CedarwoodApps-local/` are read-only input that can only turn an upload into a skip (tombstones, aliases, local deletions) or save work (moves and fingerprints, used only when size and modified time match exactly). Never let them trigger an upload, a Flickr call or a write. FlickrSync never writes outside its own folders, and keeps its own API key with `write` permission only, even though the user's organizer apps may delete.
12. **The shared packages stay neutral.** `cedarwoodcommon` contains nothing about Flickr, and `flickrcommon` contains no Flickr method names and no app's allowlist; each app passes its own. Dependencies go one way: apps → `flickrcommon` → `cedarwoodcommon`. The safety test scans `flickrsync/` and both packages. Never move the Organizer's delete code into a shared package.
13. **People data never leaves the computer through FlickrSync.** With "Remove people tags from uploads" on (default), face regions and person names are stripped from the uploaded copy in memory. FlickrSync never writes anything from the local exchange (`CedarwoodApps-local/`) to Google Drive. The one exception (decision #217): the user's own **Names to remove** list is shared through Google Drive, only ever locked with the Flickr API secret, which never goes there. It still never modifies original files.
14. **The local API can only ask, never act.** Upload requests are accepted only from a paired app with the `upload` permission, and still go through every normal check. No endpoint may delete, edit, change settings or call Flickr directly. Tokens are stored only as hashes. Keep the custom-header, Host and localhost checks on every API call.

## Install, versions, constraints and testing

@docs/ENGINEERING.md
