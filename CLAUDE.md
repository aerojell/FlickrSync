# FlickrSync: instructions for Claude

FlickrSync is a background app that uploads photos and videos from local folders and external drives to one Flickr account. It skips anything already on Flickr, runs on several computers at once without duplicating uploads, and shows a local browser dashboard. The user is a software developer who prefers Ubuntu for their own work; the app's main target is **native Windows** (not WSL).

## Read first

1. `docs/STATUS.md`: where the project stands and what comes next (one page).
2. `docs/PLAN.md`: an **index** of the specification, the **source of truth**, with one file per section in `docs/plan/`. Open only the section you need ("PLAN.md -> *Storage*" means the section of that name).
3. `docs/DECISIONS.md`: why each choice was made and what was rejected (217 onwards; 1 to 216 are in `docs/archive/`, indexed at its top). Check it before proposing something already considered.
4. `docs/FOR-OTHER-APPS.md`: the **v1.11 data-exchange spec and local API** shared with the user's other photo apps (FlickrOrganizer, a local photo app); sections 11 to 13 are in `docs/FOR-OTHER-APPS-LOCAL.md`. Shared files must match it exactly; change it only by its *Versions* rules.
5. `docs/mockup/MOCKUP.md`: the dashboard design (ten screens, including the Style guide).
6. `docs/DESIGN.md`: the design system (colours, type, spacing, components), approved in decision #116 and enforced by `tests/test_design.py`. A UI change goes into the mockup (and its **Style guide**, if it is a new colour or component) and `DESIGN.md` first, then the app. Never add a one-off colour, font size, radius or shadow to `flickrsync/dashboard.html` or `flickrsync/ui/`; if something doesn't fit a listed component, raise it as a design question.

Also: `docs/KNOWN-ISSUES.md`, `docs/REAL-SERVICE-CHECKS.md`, and `docs/archive/` (history; read only when asked).

## How this user likes to work

- **Plan before code.** For a new feature or significant change, first propose the plan-section changes (and the mockup, if the UI changes) and wait for approval. No code until the user says to go ahead.
- **The user reviews the UI closely** and often asks for small changes (a button, a text box, wording). Show the mockup (open the published canvas) when asked and after changes. Change the mockup and its docs first; build the screen only after "go". Apply a UI change everywhere it applies (for example every path box) and say which screens changed. If a change leaves a case with no way forward (for example no folder picker on Linux), raise it with a recommended default.
- **Keep sessions cheap.** Search first (Grep, the plan index), then read only the lines or section you need (`offset`, `limit`). Read a whole file only to change most of it or when asked. Send long test and command output to a file and read the tail.
- **Dates and times are the user's local time,** never UTC. Take today's date from the computer (`date`), not from a tool result, GitHub run or artifact timestamp (UTC, possibly a day ahead in the evening). This covers every date in the docs, decisions, status and session log.
- **Never blame the user for something they weren't asked to do.** Don't say they "didn't give" or "didn't tell" me a result the step never asked for, and don't add a request the steps file doesn't have. If I can read it myself (the API, the log, the database), I do; if only the user can see it, the steps file asks for it first.
- **To have the user check specific photos on Flickr, give a link for each:** read the photo ID from `files.flickr_id` in `state.db` (read only) and give `https://www.flickr.com/photo.gne?id=<ID>` (no account number needed) with the file name beside it. A steps file does the same.
- **Never delete files or folders myself,** not even test data, clean-up items or my own scratch files in the project. Give the user the exact commands (PowerShell, one per code block, each path in full, no wildcards). I may list or measure what would go (read only) first.
- **Users `git pull` `main`: its code is only ever a released version** (#271). Unreleased code goes on a branch.
- **Fix each known issue on its own branch** from `main`, one issue per branch (#275).
- **Stop immediately** when asked to pause, and report what's done and what isn't.
- **Ask about real decisions,** with a recommended default for each so the user can say "go". Don't skip step 9f's screen-by-screen check against the mockup.
- **Size a limit from real data.** Before recommending or keeping a limit, threshold or cap (including one already in the code or plan), measure what it has to cover and recommend a value that covers every case found, with a buffer. If measuring costs too much (time, downloads, memory, disk, API calls), say what it costs and what a lower value would miss, and let the user choose.
- **Never lose collected data or content.** Never delete, shorten, merge or drop text, data or records from any document, log, lesson, known issue, decision or file to meet a size limit or to tidy. **Split instead:** move it word for word to an archive or detail file, say where it went, and tell the user *before* any content would go. If something truly has to go, ask first.
- **Keep the docs in step.** After any agreed change: one `DECISIONS.md` entry (date and reason), the affected plan section in `docs/plan/`, and `STATUS.md`. The only other record is the end-of-session `/wrapup` (a line in `docs/session-log.md`, up to 3 bullets in `docs/lessons.md`). No commit hashes in any document (`tools/check_docs.py` fails on them).
  - **Write `STATUS.md` as it will read after the commit and commit it with the work,** so it is never stale once the user says "commit". Say "done" or "committed", never "not committed" or "waiting to be pushed". Keep "Waiting on you" to real decisions, and the file to one page.
  - Before committing, re-read `STATUS.md`'s top section and fix anything the commit makes untrue.
- **Check the GitHub run of the last push at the start of the next session,** without waiting for it after the push (decision #177). Results differ by system (file order, no screen, folders the running app also makes), so before relying on a cross-platform claim, run it there, on a throwaway branch if need be (the user deletes it afterwards; Claude can't, #280).

## Steps I carry out myself

@docs/STEPS-RULES.md

## Blocked commands

`.claude/settings.json` and `tools/hook_never.py` refuse these (#280): deleting files or folders; force push or deleting a remote branch; `reset --hard`, discarding changes, dropping a stash; `--no-verify` or changing `core.hooksPath`. **When one is refused, don't get it done another way:** give me the command to run myself. The hook catches mistakes, not everything, so these rules hold where it can't see (inside a script).

The commit checks for private data are in *Before any commit*.

## Before any commit: nothing private goes to GitHub

The repository is public (decision #230). Before every commit, check changed and new files for keys and tokens, data files (logs, databases, login files, reports, photos) and personal details (email addresses, account IDs, real names, photo names or places, screenshots of real data). Never print a secret. Say what you found, or that you found nothing; ask about personal details. `.githooks/pre-commit` (`tools/check_secrets.py`) blocks known shapes; never skip it with `--no-verify`. Once per clone: `git config core.hooksPath .githooks`.

## Non-negotiable safety rules

Enforced in code and covered by tests. Never weaken them, even if asked casually; if the user really wants to change one, confirm explicitly and record it in `DECISIONS.md`.

1. **Nothing already on Flickr is ever modified:** no edits, tags, titles, moves, deletes, replaces or album changes. The Flickr client allowlist is only `flickr.test.login`, `flickr.people.getPhotos` and the upload endpoint; any other method is refused before a request is sent.
2. **OAuth permission is `write`, never `delete`.** There is no code for the replace endpoint.
3. **No albums** are created, and existing albums are never changed.
4. **Local photo and video files are read-only.** The app writes only to its own data folder, its own files in the shared folder, and its start-at-login entry.
5. **A safety test** fails the build if any Flickr method outside the allowlist appears in the code.
6. **API budget:** all computers together stay under 2,500 calls/hour, below Flickr's 3,600. Back off on HTTP 429.
7. **Two fixed buttons, neither takes input** (#268). "Install for me" can only create FlickrSync's venv in its data folder and install `pillow` and `pillow-heif` into it. "Download ffmpeg" can only download the one pinned ffmpeg build (fixed address and size, SHA-256 checked before use; a mismatch deletes it and nothing from it runs) into `<data>/ffmpeg/`. ffmpeg runs only on paths read from the database, never writes next to a photo or video, and has a time limit and no network. Nothing else is installed or run.
8. **Uncertain duplicate matches are never uploaded automatically.** They go to the Review tab, or, if the user chose the *skip* setting, are skipped as possible matches. Only the user's own choice uploads them.
9. **The SQLite databases never live in the Google Drive folders.**
   - Each computer writes only its own files there. Two exceptions: after a verified import, the new computer deletes the one-time new-computer package; and `shared/FOR-OTHER-APPS.md`, one file for all computers, is written by a computer whose spec version is newer than the copy there (decisions #184, #190).
   - Everything in Google Drive lives under one `FlickrSync` folder the app creates in the location the user chooses. Only `FlickrSync/shared` is available offline; `backups`, `export` (new-computer packages) and `drive-index` are online-only.
10. **The new-computer package is one-time only:** deleted after import or after 7 days, never used for ongoing sharing. What computers need from each other regularly goes through the regular-sharing files (PLAN.md -> *Regular sharing between computers*).
11. **Other apps can only reduce uploads.** Files under `CedarwoodApps/` and `CedarwoodApps-local/` are read-only input that can only turn an upload into a skip (tombstones, aliases, local deletions) or save work (moves and fingerprints, used only when size and modified time match exactly). They never trigger an upload, a Flickr call or a write. FlickrSync never writes outside its own folders and keeps its own API key with `write` permission only, even though the user's organizer apps may delete.
12. **The shared packages stay neutral.** `cedarwoodcommon` contains nothing about Flickr; `flickrcommon` contains no Flickr method names and no app's allowlist (each app passes its own). Dependencies go one way: apps → `flickrcommon` → `cedarwoodcommon`. The safety test scans `flickrsync/` and both packages. Never move the Organizer's delete code into a shared package.
13. **People data never leaves the computer through FlickrSync.** With "Remove people tags from uploads" on (default), face regions and person names are stripped from the uploaded copy in memory. Nothing from the local exchange (`CedarwoodApps-local/`) is ever written to Google Drive, except (decision #217) the user's own **Names to remove** list, shared only locked with the Flickr API secret, which never goes there. Original files are never modified.
14. **The local API can only ask, never act.** Upload requests are accepted only from a paired app with the `upload` permission and still pass every normal check. No endpoint may delete, edit, change settings or call Flickr directly. Tokens are stored only as hashes. Keep the custom-header, Host and localhost checks on every API call.

## Rules for code and screens

Before planning a change to code, tests or screens, read the matching file in `.claude/rules/`.
