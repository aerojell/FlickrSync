# Decision log

Newest entries go at the bottom. Each entry gives the decision, the reason, and any alternatives that were rejected. All decisions up to #99 were made on 2026-11-20 and later while planning and building with Claude.

Decisions 1 to 99 are in `docs/archive/DECISIONS-1-99.md` (finished work). #88 and #95 stay below because their questions are still open (Flickr's code 9). The `R` numbers in entries refer to `docs/archive/REVISIONS.md`.

## Index of archived decisions (1 to 99)

- #1 Python, standard library only, with a browser dashboard on localhost.
- #2 Run natively on Windows, not WSL.
- #3 Plain Python install. New uploads are private by default. Upload oldest first.
- #4 Detect duplicates with a local catalog plus metadata matching, not per-file API searches or file hashes.
- #5 Tag new uploads with hidden `flickrsync:sha1=…` and `flickrsync:by=<computer>` tags.
- #6 Never touch existing Flickr items (user requirement), with extra safeguards in code.
- #7 No albums at all.
- #8 Uncertain matches are held on a Review tab and never uploaded automatically
- #9 HEIC is converted to a temporary JPEG at upload time
- #10 Live Photo clips (.MOV) are uploaded as separate short videos
- #11 RAW files (.CR2, .NEF, .ARW, .DNG…) are not uploaded.
- #12 A permanent skip log
- #13 Any number of computers can upload to one Flickr account.
- #14 Hybrid coordination.
- #15 Claim protocol for new files.
- #16 If the shared folder can't be reached, that computer pauses uploads
- #17 The API budget is split dynamically
- #18 Export and import of the catalog, fingerprints and Review decisions,
- #19 Clone protection and retiring computers.
- #20 Setup tab
- #21 Start at login on Windows, macOS and Linux
- #22 Time-to-finish estimate on Overview
- #23 Backups
- #24 Two backup refinements
- #25 Compact database design
- #26 Seventeen efficiency changes, all adopted
- #27 Folders and Backups get their own tabs; new "Upload once" folders
- #28 Export and import split up and moved to Google Drive
- #29 New private mockup canvas
- #30 The API key and secret always come from Flickr
- #31 Two Setup paths, Python guidance, and FlickrSync's own Python environment
- #32 Exports become a one-time new-computer package; regular sharing is its own process
- #33 One FlickrSync folder in a Google Drive location the user chooses
- #34 Two history windows for the time-to-finish estimate
- #35 Google Drive space card on the Backups tab
- #36 Memory rules, a self-restart safety net and a soak test, planned now
- #37 A Storage section with budgets for every place FlickrSync stores data
- #38 Ten efficiency fixes after reviewing the day's changes
- #39 Seven efficiency fixes for the changes made after the first efficiency check
- #40 Parallel uploads: automatic, up to 4
- #41 Working alongside the user's other Flickr apps
- #42 Data-exchange spec v1 written before either app is built
- #43 Shared code, contract tests and spec v1.1
- #44 Working alongside a local photo app
- #45 A local API so other apps can check files and request uploads
- #46 The shared app folders are `CedarwoodApps/` (Google Drive) and `CedarwoodApps-local/` (each computer)
- #47 No master app; shared code split; a launcher noted as maybe later
- #48 Install with git, update with git pull, and check versions across computers
- #49 How build step 0 is done
- #50 Spec v1.4: two gaps fixed before any app wrote the files
- #51 Choices made while building `cedarwoodcommon`
- #52 Choices made while building `flickrcommon`
- #53 How the safety, dependency and compatibility checks work
- #54 How build step 1 is done
- #55 Choices made while building `config.py`
- #56 A second choice for uncertain matches: skip them as possible matches
- #57 Choices made while building `db.py`
- #58 Choices made for running totals and housekeeping
- #59 Choices made for the scanner
- #60 Choices made for the catalog
- #61 Choices made for the HEIC converter
- #62 Choices made for the matcher
- #63 Choices made for regular sharing, part 4a
- #64 Claims expire, and other computers' upload history is stored
- #65 Choices made for other apps' files, part 4b
- #66 Choices made for the local exchange and Review decisions, part 4c
- #67 Choices made for snapshots and drives, part 4d
- #68 Choices made for the new-computer package, part 4e
- #69 Step 5 is built in five parts, starting with `strip.py`
- #70 Choices made for removing people tags, part 5a
- #71 Choices made for the single-upload pipeline, part 5b
- #72 Crash recovery of interrupted uploads, a follow-up to 5b
- #73 Choices made for parallel uploads and statistics, part 5c
- #74 Engine threads and scheduling, part 5d
- #75 Fixes from the whole-code-base review
- #76 Tombstones match on earlier dates and titles too
- #77 Efficiency pass 4: fixes from a whole-project review
- #78 Memory watch, restart request and soak test, part 5e
- #79 Backups and recovery, step 6 in three parts
- #80 Start-up recovery, part 6b
- #81 The Google Drive copy, Drive space and the footprint check, part 6c
- #82 The time estimate, step 7
- #83 Step 8: setup checks, autostart, start-up files and wiring
- #84 Code review of 24 Nov 2026: nine findings
- #85 Automatic parallelism probes up from 2
- #86 Step 8a: the Setup checks
- #87 Spec wording: people-tag removal covers PNG and TIFF
- #89 IPTC keywords that name a person are blanked
- #90 Start at login takes effect at the next login; the entry runs the interpreter
- #91 Step 8c: single instance, start-up order, flags and start-up files
- #92 Step 8c review follow-ups
- #93 Step 8d plan: `services.py` in three parts
- #94 Step 8d-2: the engine's jobs
- #96 Step 8e: how the whole app is tested
- #97 Code review after step 8d: six findings fixed
- #98 The real-service check pass runs on a test setup
- #99 Google Drive "available offline" is confirmed by the user, and Setup finds Drive by its real label

## Open decisions kept from the archive

**88. Flickr's upload error codes (review finding 9)** (24 Nov 2026; read from Flickr's upload and `flickr.test.login` documentation pages).
- **What was wrong:** the code treated 7, 8, 9 and 10 as login errors (they are *video upload limit*, *filesize too large*, *duplicate detected* and *not a valid URL*), so one rejected file paused every upload; 11 (*fetch from external image failed*, a URL-upload code) counted as temporary; and code 0, which Flickr uses for *video uploads temporarily disabled*, was also what a malformed failure reply turned into.
- **Now:** 6 pauses (upload limit); 96 to 100 pause as a login problem; 95 pauses with its own message; 0, 3, 14, 105, 106 and "no code" (`UNKNOWN_CODE`, -1, in `flickrclient`) are temporary, tried at most 6 times and then a Problem, so a file Flickr keeps failing on doesn't wait for ever; every other code is a Problem for that file only, with Flickr's message. A reply whose code is text ("98") is read as a number.
- **Network and HTTP errors are unchanged** (retried without a limit, since the network may simply be down).
- **Open (needs the real service, read-only):** code 9 says it returns the existing item's ID (`duplicate_photo_id`), but the page doesn't name the XML element. If it behaves as documented, a duplicate could be skipped as "already on Flickr" instead of being a Problem. Left as a Problem for now (the safe choice: nothing is uploaded again).

**95. Answers to the 8d-2 questions and the checkpoint, and step 8d-3** (25 Nov 2026; the user said go, taking every recommended default).
- **Drive indexes and known drives are wired** (a `drives` job every 10 minutes, catalog group). For a removable drive that is there it tells the other computers the drive's label, our folders on it and their mode, and the upload-once results, a line only when something changed. It writes the drive's file list at most weekly, once more after the drive is unplugged (from what was known while it was there), and only if no other computer's copy is newer. A drive that is missing is never asked (so it can sleep). Adding a folder from another computer's suggestion (`prefill`) is step 9.
- **Another app's fingerprint saves hashing.** When the uploader would read a file to fingerprint it, it first asks `LocalApps.fingerprint` for the same volume, path, size and modified time; only an exact 20-byte answer is used, and any failure means "hash it". It can't cause an upload (safety rule 11). `FingerprintLookup` now holds a lock and allows use from several threads.
- **Pause reasons** now come from one place (`RealServices._refresh_pauses`, run every 15 seconds and after the Drive-space check): no login, no Drive folder, the shared folder missing, a newer major format, recovery still running, and a full Google Drive. The engine is woken only when one changes. A failed heartbeat write is also passed to `DriveSpace.write_failed`, so a full Drive is told apart from a missing folder.
- **Recovery** has its own job: while a restore is still finishing it runs `catch_up` again (safe) and `finish` with the folders that are there, then clears the pause.
- **The other apps' exchange** may touch a removable drive's folder only while that folder's drive is known to be there (it was not found missing at its last scan).
- **HEIC:** two conversions at a time only with 1 GB of free memory.
- **Open items from the checkpoint, answered:** (a) Flickr code 9 stays a Problem until it has been checked on the real service. (b) The real-service check pass comes before step 9, starting with how Google Drive marks online-only files. (c) A real Python 3.10 run before step 10; a real macOS or Linux run after the Windows release.

## Index of archived decisions (100 to 111)

In `docs/archive/DECISIONS-100-111.md`.

- #100 Step 9 starts before the rest of the real-service checks; step 9 in six parts
- #101 Step 9a, the server core
- #102 Step 9b, Overview, Folders and Skipped
- #103 Code review of 9b: six findings
- #104 Folder picker: Browse opens the system's own folder window (option A)
- #105 No path text boxes: Browse is the only way to choose a folder
- #106 Folder picker: code review fixes
- #107 Step 9c plan: three parts, Review then Backups then Settings
- #108 Review previews: store each photo's secret (option 3), spec v1.7
- #109 Code review of 9c-1 (30 Nov 2026): six fixes
- #110 Step 9c-2, the Backups tab: how it was built
- #111 Step 9c-3, the Settings tab: how it was built

## Index of archived decisions (112 to 125)

In `docs/archive/DECISIONS-112-125.md`.

- #112 Tags belong to Upload once folders, not to Settings
- #113 Button style: "soft lift" for the white buttons
- #114 The Folders tab takes the mockup's look
- #115 One design system, and the other tabs restyled to the mockup
- #116 The design system is approved and enforced; restyled tabs built
- #117 Settings' Save card scrolls with the page
- #118 Space around buttons checked against DESIGN.md and enforced
- #119 All elements checked against DESIGN.md; padding put on the scale
- #120 The mockup follows DESIGN.md on padding; a busy demo data set; a Folders bug found by it
- #121 Disabled buttons at half strength; Skipped pager only when needed; one File column on Skipped; a one-command busy demo
- #122 After reviewing the busy demo: link buttons, a centred Restore, room before unit words
- #123 The design's fonts are bundled with the app
- #124 Cyrillic, Greek and Vietnamese added to the bundled fonts; Asian scripts left to the system font
- #125 Restart and Quit buttons in Settings; a stop file for Windows

## Current decisions (126 onwards)

## Index of archived decisions (126 to 137)

In `docs/archive/DECISIONS-126-137.md`.

- #126 Code review of steps 9c-3 and 9c-4: three fixes; your approvals recorded
- #127 Step 9d (Setup) planned in four parts; Setup mockups aligned with DESIGN.md
- #128 Step 9d-1 (Setup page and simple steps) built
- #129 Linux and the Setup tab
- #130 Both Linux proposals of #129 approved
- #131 Code review of 9d-1: all findings fixed
- #132 Step 9d-2 (Setup step 3, Google Drive) built
- #133 A refusal on the Setup tab shows in the step's own card
- #134 The "Stored the right way" failure says to tick the box first
- #135 "Stored the right way" is now "Offline settings", with plainer text
- #136 Create folders sits left of Test access
- #137 Code review of 9d-2: all five findings fixed

## Index of archived decisions (138 to 177)

In `docs/archive/DECISIONS-138-177.md`.

- #138 The key's last four characters are shown.
- #139 Step 5 shows the account ID, not the key.
- #140 Choices made while building 9d-3.
- #141 Paid-account note and "Forget library list".
- #142 Uploads really wait for the required Setup steps.
- #143 Uploads wait for "Start upload now".
- #144 Tests on three systems, and Claude Code project setup.
- #145 Fixes found by the first runs on Python 3.10, macOS and Linux.
- #146 Higher document limits; newer GitHub actions.
- #147 Splitting the big files, and an order for the next steps.
- #148 A `/wrapup` skill, a session log and a lessons file.
- #149 Where `setupcheck.py` was cut.
- #150 The dashboard's files are split but served as one page, and only its own script may run.
- #151 Fixes from the review of 9d-3, step 11 and the two splits.
- #152 Forgetting a computer can be undone.
- #153 Forget computer and the different-account pause, as built.
- #154 One Flickr account, strictly.
- #155 A change of Drive location, key or login never loses track of an upload.
- #156 Two more ways to upload a file twice, closed.
- #157 Withdrawn: "Claimed by another computer" as a temporary skip.
- #158 Setup step 10 says its dry run is a sample.
- #159 Restart uses FlickrSync's own environment once HEIC support is in it.
- #160 Claims redesigned: losing a claim only defers.
- #161 A stopped Google Drive sync is noticed from the library list.
- #162 A file that can't be read holds up only itself.
- #163 The first check counts unreadable files too.
- #164 The tests can run several files at once.
- #165 GitHub uses the parallel runner, with one macOS job.
- #166 Step 9d-4 in four parts, and its choices.
- #167 Step 7 reads the library by itself, with no package import.
- #168 Faster code reviews.
- #169 "Seen by another computer" only settles on fresh readings, and a failure stays.
- #170 The four nearly full documents are split.
- #171 The Known drives card lists unplugged drives too.
- #172 Fixes from the code review of 9d-4c.
- #173 Restore from a backup in Setup step 7: the gaps filled.
- #174 `--add-folder` and `--drive-location` built.
- #175 Fixes from the code review of #174.
- #176 Lessons condensed; two became testing rules.
- #177 The GitHub run is checked at the start of the next session.

**178. 9e is built in two parts; 9e-1 is the pairing, `status` and file lookup** (9 Dec 2026; the user said "go" to the proposal). 9e-1: `flickrsync/localapi.py` on top of `cedarwoodcommon.localapi`, `/api/v1/pair`, `/api/v1/pair/<id>`, `/api/v1/status`, `/api/v1/files/lookup`, and the pairing card in Settings (**Allow**, **Check only**, **Deny**, the paired apps and **Revoke**), as drawn in the mockup. 9e-2 is upload requests, cancel, the change feed, *Requested by other apps*, **checking files FlickrSync has never seen** (with the `LookupCache` and its cost in the rate limit), and copying the spec into `shared/`.
- **Own checks on `/api/v1/`:** the app's client header and a bearer token, never the dashboard's header; the dashboard's own routes still need the dashboard header, so a token opens nothing else (tested). Headers are checked before the body is read. The body limit is 4 MB (5,000 requested files with long paths); the dashboard's stays 1 MB.
- **Known files only, for now:** a file is answered from `state.db` when its folder is on that volume and its size and modified time match the record; anything else is `unknown` / `not_checked` (spec 12.4 allows it), also with `check_unknown`. Nothing is read from the file and nothing is queued.
- **Three mappings the spec doesn't spell out:** a file the user's "photos or videos" setting holds back is told as `skipped` / `unsupported_format`; a Problem file as `unknown` / `unreadable`; while the library is still being read the state is `recovering`. `progress` of an uploading file is left out until FlickrSync has per-file progress. Say if any should change (a new reason value would be a spec minor version).
- **`api_apps` is made when first used** (`CREATE TABLE IF NOT EXISTS`, as the common package does), so there is no state-format change and no migration yet; the size and limit were already in the plan's *Storage* table (under 1 KB, 20 apps).
- **Limits:** 10 calls a second per app and endpoint (burst 20), a pairing poll 1 every 2 seconds (burst 3), 2 lookups at a time, 5 pairing requests waiting.
- **A pairing request shows when Settings reloads** (about every 20 seconds while the tab is open and nothing is being edited). Nothing outside Settings shows it. A header notice would be a design change: raise it if wanted.

**179. Fixes from the code review of 9e-1** (9 Dec 2026; the user said "fix").
- **`by` is given only when FlickrSync uploaded the file** (or another computer did, and it is known by name), not for an item that was already on Flickr.
- **The token is checked before the body is read,** and a pairing request may be at most 4 KB (the rest 4 MB), so a caller with no token can't make FlickrSync read megabytes. A too-large body that isn't a lookup says `bad_request`, not `too_many_files`.
- **A body nested thousands deep is a 400,** not a crash. **Allow with 20 apps already paired** tells the user to revoke one, and the request stays waiting.
- **`api_apps` is made once at start,** not on every call. The 404 and 405 answers use the codes `not_found` and `bad_request`, which the spec's table doesn't list; they are for calls the spec doesn't have, so no app depends on them.
- **Accepted as the design, not changed:** the app name in a pairing request is the app's own word, so another program on this computer can fill the 5 waiting slots or reuse a name; you decide on the card, which shows the name. Matching is case-sensitive (a different-case path is answered `unknown`, the safe side), and a folder whose name starts with `..` is always `unknown` (both in `docs/KNOWN-ISSUES.md`). A file still waiting to be checked is told as `queued`.
- The information notice (`.banner.info`) uses the Style guide's colours: `--tint`, `--info` for the edge and the text.

**180. 9e-2 is built in two parts; 9e-2a is upload requests** (9 Dec 2026; the user said "go" to the proposal). **9e-2a:** `POST /api/v1/uploads`, `GET` and `DELETE /api/v1/uploads/<id>`, and *Requested by other apps* on the Folders tab. **9e-2b** (next): the change feed, checking files FlickrSync has never seen (with the `LookupCache`), and copying the spec into `shared/`.
- **Where requested files live (refines the proposal's "one hidden row per app"):** a requested file is an ordinary `files` row in a hidden `MODE.REQUESTED` folder, **one per drive, rooted at the drive** (`folders.path` is unique, and the spec's paths are from the volume root). So duplicates, claims, Review, privacy, tags, the budget, restarts and an unplugged drive all work as for any file, with no second pipeline. The cost is that every place that lists `folders` had to leave this kind out: the scan jobs (it would list the whole drive), the known-drives list and drive file lists (nothing about a requested file is shared), the Folders tab, the folder counts in Setup and takeover, local-app moves and deletes, the nesting check (a folder can be added inside it), and the full rescan after a restore. A test checks each.
- **Format 8 (forward migration, backup first):** `api_requests` and `api_request_files`, with their size, limit and clean-up in *Storage*. A request's rows go 7 days after it finishes; a requested file's row a year after it finished.
- **Size and time come from the file,** not the call (spec: optional). A file the user never gave FlickrSync is only `stat`ed.
- **Spec v1.9 (additive):** rejected reasons `in_review` and `skipped` (with `why`), the state reason `cancelled`, `DELETE`'s answer, `too_many_waiting`, and at most 10 confirmed-deleted files per call (each is read once to fingerprint it, in the call; changed from 50 by #181).
- **Cancel** takes off only files in the hidden folder that are waiting, queued or waiting for a claim. It never touches a file in a folder the user watches, and revoking an app cancels its waiting files. The server gained a `DELETE` for `/api/v1/` only; the dashboard still refuses it.
- **Not done, by choice:** the files' `progress` on an uploading request; moves and deletes by the local app don't follow a requested file (it becomes a Problem if it moved).

**181. Fixes from the code review of 9e-2a** (9 Dec 2026; the user said "fix").
- **The drive root:** adding it as a watched folder after a request now turns the hidden folder into that folder and keeps its files (it was an uncaught database error). A drive that takes over another's letter takes over its hidden row.
- **A file that leaves the index by any route** (vanished, retired by a move, a folder removed) is let go by its request through a trigger on `files`; its number could otherwise be reused, and the request would report another file's state and link. The Folders tab counts it as "no longer listed".
- **A path piece such as `C:` or `a.jpg:stream`** is refused on Windows (it could lead off the drive), and the joined path must stay under the drive's root.
- **The hidden folder and drives:** it is counted offline while its drive isn't there and files wait (the drive isn't asked when nothing waits); it no longer makes a drive "ours" for the other apps' exchange.
- **`even_if_deleted`:** the file is checked to still be skipped-as-deleted before the choice is shared; at most **10** per call (was 50); the module's wording no longer says a request never skips a check. **Trust decision, kept:** an app's word that the user confirmed is enough for the spec's one exception, because the user chose the file in that app, and it is limited to a file FlickrSync already records as deleted.
- **A call that accepts nothing keeps no record** (`request_id` is `null`), so an app can't fill the table. A request is forgotten 7 days after nothing of it is waiting, checking or uploading, and in any case after 90 days. The Folders tab uses two queries, and a request's shared folder is stored when it is accepted.
- **A changed file that a watched folder already records** is left to that folder (rejected `queued`) instead of getting a second row.
- **Tests:** my first "nothing lists the drive" test never ran a scan (the stopped test engine ended it); it now checks a watched folder was scanned. New tests for each place that leaves the hidden folder out, the drive root, a reused letter, a vanished file, the offline state, the gate's 429, the dashboard's cancel route, `DELETE` on a dashboard path, and the failed-confirmation paths.

**182. 9e-2b: the change feed is in memory, and a lookup of a never-seen file uses no network** (9 Dec 2026; the user chose both after the pros and cons).
- **Change feed in memory:** a ring of at most 100,000 entries, one per file, held 7 days; a restart resets every app (spec `reset`), and the cursor carries a start-up marker so an old cursor can never return wrong changes. Rejected for now: a pruned table in `state.db` (a format 9 migration, a write per change). It is in `docs/NEXT-VERSION.md` for if a real app hits resets often.
- **Lookups of unknown files are read-only and make no network request:** the file's size, time and headers and the records already in `state.db`; a file they can't settle is `unknown` / `possible_match` with the candidates (not in Review). Rejected for now: a capped, cached `HEAD` for candidate sizes (slower lookups, load on Flickr's photo server, a write to `head_sizes`); also in `NEXT-VERSION.md`.
- **Spec v1.10** (additive, `v` stays 1): `possible_match` as an `unknown` reason, at most 1,000 changes per call with `more`, and a cursor also ends at a restart. The shared copy of the spec is wired to start-up (`otherapps.publish_spec` existed but nothing called it). It is the whole spec, which is not data from the local exchange.

**183. 9e-2b as built** (9 Dec 2026; the plan and the two choices are #182).
- **One place sees every file change:** twenty places write `files`, so a hook at "where the engine records a state" (what #182's plan said) does not exist. `Database` puts two **temporary triggers** on each connection (insert; update of `status`, `reason`, `flickr_id`) that call one function; they are never stored, so no migration, and no other program, backup or older version can meet them. A change inside a transaction is told after the commit and a rollback forgets it. Nothing is told until an app first asks for the feed.
- **Lookups of unknown files:** `Matcher.classify` is the matcher's own decision (`_decide`) with no network, no local-twin search and no writes, so the rules are written once. It uses a fingerprint another app already worked out (same size and time) and **never hashes a file's contents** (spec wording changed to say so). A removable drive none of our folders is on is not read (`not_checked`). 200 misses a call, 50 a second for everyone, a cache hit or a known file costs nothing.
- **At most 3 change-feed calls wait at once** (a fourth gets 429): each holds one of the server's 8 connections for up to 30 seconds.
- **The spec copy** is written at start-up and when the Google Drive location changes (`_publish_spec`); a failure only logs.

**184. Fixes from the code review of 9e-2b** (9 Dec 2026; the user said "fix A").
- **The newest spec version writes the shared copy.** Every computer shares `shared/FOR-OTHER-APPS.md`, so each used to overwrite the other's at every start. Now a computer writes it only when its own spec version is newer than the one there (`otherapps.spec_version`); the same version is never written again. This is **an exception to safety rule 9** ("each computer writes only its own files") and to #182's "this computer's own file": the one shared file written by every computer. Rule 9's text in `CLAUDE.md` is not changed here; the user is asked to confirm.
- **A change is shown 0.2 s after it was noted** (a write outside a transaction is told while it is still being committed; an app that read the file then would keep the old state for good). A transaction of more than 100,000 changed files makes every cursor reset. A change another app alone may see no longer ends a wait. Recording is switched on inside the lock.
- **The drive rule asks about the drive** (`Services.drive_is_up`: a removable drive is read only while one of our folders on it is there now). It had been asked with `_app_allowed`, which is about a folder inside ours, so a drive holding only a subfolder was never read.
- **Lookups:** only a file that is really read uses the 50 a second; a call reads for at most 5 s; the fingerprint files are let go after the call (Windows cannot replace an open file). Kept, and written in the plan and spec: no hashing means a renamed copy can be `not_on_flickr`; the cache key is the app's own size and time; changes for an unplugged drive are not replayed.
- **Not done, by choice:** the full list of newer changes is still built for each page (at most 100,000 entries).

**185. 9f part 1: HTTP end-to-end test** (9 Dec 2026; "go"). `tests/test_e2e_http.py` runs one computer (real engine, dashboard, local API, fake Flickr) and does everything over HTTP: a folder added and uploaded once, an app paired, lookup, an upload request, and the closed doors. No app bug found; it fails when the header check is turned round. A flaky `test_backuptab` test is in `KNOWN-ISSUES.md`.

**186. Overview paths in Inter** (9 Dec 2026; 9f screen check). The mockup draws Overview paths in Inter; the built page used mono. Overview only now (`.ptext`; `DESIGN.md` Type and rules updated); other screens are checked one at a time.

**187. Notes on recent uploads** (9 Dec 2026; the user said "add both"). Recent uploads show the path on its own line below the name, and a note beside the name: `converted to JPEG` for `.heic`/`.heif` (HEIC is always converted, so the name says it) and `Live Photo clip` for a `.mov` with a still of the same name in the same folder (a guess; a plain video sharing a photo's name is wrongly labelled). Worked out in `views.py` when the list is read; nothing stored.

**188. Decisions 112 to 125 archived** (9 Dec 2026; the user said "apply"). `DECISIONS.md` passed its 90 KB limit, so #112 to #125 moved unchanged to `docs/archive/DECISIONS-112-125.md` (listed in `check_docs.py`), with an index here. Every original line was checked to be in one file or the other.

**189. Header resources, the synced time and the Drive-space link** (9 Dec 2026; the user's answers in the 9f Overview check: tick green, Problems cards kept, header shows all four, Computers card as the mockup).
- **Header (every screen):** `computer · version · Memory N MB · CPU N%`. Memory is `memory.used_bytes` in whole MB; CPU is FlickrSync's own `time.process_time` as a whole percent of the whole computer, averaged over at least 5 seconds (`views.ProcessLoad`). A new small `resources` section carries both, so the page redraws only its header when that is all that changed. Nothing is stored.
- **Computers card:** the pill shows "synced" from `peers_read_t` (the last heartbeat write and read); the Drive-space link comes from the last check through the lists cache (every 15 s) and shows only when the level is not OK.
- **Mockup:** every board with a header now has the computer name and version; the Overview's Problems card is drawn as built (red cards with path and Retry, and the lost-answer card with its two buttons). **Tick:** green, as the mockup draws it (`.ok .ico` had overridden the colour).

**190. Rule 9 names the shared spec file** (10 Dec 2026; the user: "accept it for now"). `CLAUDE.md` rule 9 now lists `shared/FOR-OTHER-APPS.md` as a second exception (#184), because every computer shares that one file. To be resolved later (`NEXT-VERSION.md`).

**191. Version 1 is Windows only** (10 Dec 2026; the user: "let's postpone the macOS and Linux version to a later version", then "yes" to the changes).
- **Why:** the first version is taking longer than expected, and the user's computers run Windows.
- **Postponed, not removed:** the code and the *Linux with no screen* board stay, unsupported, with no new work. What is untested or broken there is in `NEXT-VERSION.md`.
- **GitHub** runs the tests on Windows only (Python 3.10 and 3.14); this replaces the matrix of #165. The Linux failure of the 9e-2b push is recorded there, not fixed.
- **Remaining work** is listed in *Build order*. The local API ships as built; the Python 3.10 soak failure does not hold the release.

**192. Folders tab after the screen check** (10 Dec 2026; the user said "yes").
- Status pills sit beside the folder name; an offline folder has an amber pill and says **Drive not connected · N files waiting · they upload when you plug it in** in place of the counts.
- "1 day" is singular. The tags note reads **This computer only (not on a plugged-in external drive)** (the mockup said "not on an external drive", which is wrong for an unplugged one).
- Requested by other apps is a bordered table with a shaded header, as the mockup draws it.
- An uploading folder says **about N of uploading left**: its own remaining work from the estimator (`Estimate.folder_s`), shown only when the overall estimate is ready. Not a finish time, because uploads go oldest first across all folders.
- Kept as built: "Last scan", the monospace chosen path, the intro sentence.

**193. Review tab after the screen check** (10 Dec 2026; the user said "yes").
- A file's folder uses this computer's separators all the way (it mixed `\` and `/` below the added folder); the Skipped list's sub-folder line too.
- **Showing N of M** and **Show more** are centred; Show more stays a button.
- The mockup now shows what the app can say: the general reasons, and no file size or "video" on a Flickr match (the library copy holds no sizes). The app's wording is kept.

**194. Skipped tab after the screen check** (10 Dec 2026; the user said "yes" to the mockup, then to building it).
- **Upload again** and **Upload anyway** were in the plan and never built: the server refuses any file that isn't in Review. They become small buttons beside **View**, one file at a time with no question, only on files still on disk. **Why not a bulk button:** each one causes an upload.
- All five columns fit, the folder and sub-folder are one path, Detail is in plain words for every reason, When says Today / Yesterday, and the count sits below the table.
- The app's wording **Duplicate of a local file** is kept; the mockup changed.
- The Overview says **Under a minute**, not "About under a minute".
- A local duplicate reads **Same as** (the other copy's path), not "Same content as": a HEIC and its JPG twin differ in content.
- **Upload again** names the deleted Flickr item, as the spec asks. The local API's confirmed-deleted upload now uses the same function: it passed no item ID, which the real decision writer refuses, so it could never have worked (its test used a stand-in that accepted anything).

**195. The Skipped tab's buttons never send what is already there** (11 Dec 2026; the user said "yes").
- **The bug** (code review of #194): a skipped file often has no fingerprint, so another computer's choice never reached it. Pressing the button later recorded a newer choice, which hid the earlier upload, and a second copy was sent. A paired app's confirmed upload did the same.
- The button now fingerprints the file and reads **all** of the other computers' choices and histories first. In the library list, or marked *Same, skip* elsewhere: nothing is queued and the entry says so. Being sent by another computer, or a shared file or folder that can't be read: refused, nothing recorded.
- **Only a history names it:** nothing is queued and the button stays. **Why:** the copy may have been deleted since, and changing the entry would take the button away for good. A full library read a day after the upload that still lacks it counts as deleted.
- An earlier choice to upload keeps its time. A new one is recorded only if there was none, or the copy it led to has gone.
- A paired app is told *already on Flickr*, not *accepted*, when nothing was queued.
- Also: a gone or changed file is refused even with a stored fingerprint, today's type and size settings apply, and an app can only re-send a deleted file.
- **Left as it is:** a *Too large* entry's detail shows today's limit; the old one would need a new value stored for every such file.

**196. A folder following its drive to a new letter waits for a later version** (11 Dec 2026; the user asked).
- Version 1 keeps today's behaviour: the folder shows Offline, and removing and adding it again is the way round it. Nothing is uploaded twice, because matching is by content, not path.

**197. Python 3.14 or newer is required** (11 Dec 2026; the user's choice).
- It was 3.10. **Why:** daily use has been on 3.14, 3.11 isn't installed to try, and the one slow-test failure was on 3.10.
- The start-up files, `run.py`, Setup step 1, the mockup and GitHub (3.14 only) say so. The test that kept the code to 3.10 syntax and library is removed.
- **For later, with Linux:** most distributions' own `python3` is older than 3.14.

**198. The 5+ computers view and the dark theme wait for a later version** (11 Dec 2026; the user asked).
- Both stay as built. Only their screen checks, and bringing the five-computer table up to the mockup, are left out. **Why:** the user has two computers.

**199. Some real-service checks wait for a later version** (11 Dec 2026; the user's choice).
- Deferred: parallel upload speed and push-back, compressed replies, same-second scans and exFAT folder times, moving or deleting a file while it uploads, macOS and Linux. Getting these wrong would cost speed or delay, not a duplicate or people data.
- Kept, though offered for deferral: Drive free space on the real Drive, and whether Drive keeps old versions and counts them toward storage.

**200. The Drive space check stays open** (11 Dec 2026).
- It was closed that day on figures from two different accounts, and neither `G:` nor `H:` is the account FlickrSync will use. The levels are unchanged; run the check once that account is set up.

**201. Backups tab after the screen check** (11 Dec 2026; the user said "yes"; built the same day).
- The app gains what the mockup has: full row lines, the intro sentence, Today / Yesterday, a warning notice and a colour key for Drive space, a Holds column, and Recovery as three boxes.
- The mockup follows the app where it shows what the app can't say: no skipped-backup rows, and no sizes in Where. It also takes the app's dark chosen button, button order and shorter growth sentence.
- **Settled when building** (the user said "go" to the defaults): free space in the bar is grey (`--track`) in both, since green reads as a status; **Back up now** and **Open backups folder** stay beside the page title and the mockup follows; the third Recovery box says **Restore from a backup**, because the weekly Drive copy can be off. The colour key uses the Summary tile's round dot (new *Storage bar* component).
- **Intro sentence** (the user's "yes"): it says FlickrSync recovers by itself from a crash or a damaged file, not from a failed disk, which needs Setup and the Drive copy.
- **Also fixed:** the bar's parts shared the toggle control's class and picked up its padding. The row-line fix adds the missing lines on Settings and Folders tables too.

**202. Settings after the screen check** (11 Dec 2026; the user said "go" to all 13 points).
- The app gains what the mockup has: fields side by side with hints below, the current upload level and photos per hour, the Live Photo line, an inset panel for the account and the Drive folders, the pause warning, where other apps are found, the package and Startup details as label and value lists, and a one-row Backups card.
- The mockup follows the app where it shows what the app can't say or has since changed: no count of cleaned uploads (nothing records one), no "tags" among the shared settings (#112), weekly Drive copies, "all computers", and no external drive lists in the new-computer package (they stay in Google Drive).
- No code ID beside the version and no different-version note on Settings: a zip install has no code ID, and the Overview already marks a different version.
- The right-hand column stays in view while scrolling, as built.

**203. Setup after the screen check** (11 Dec 2026; the user said "yes" to all ten points).
- **App:** step 3 no longer repeats *Click Test access.* and says what the test writes; the instruction numbers and the *Before uploads can start* list are indented as in the mockup; the *Setup isn't finished* banner is hidden on the Setup tab only, where the steps already say which. Other pause banners still show there.
- **Found by the user afterwards:** after **Browse…** the offline box in step 3 stayed disabled until **Test access** saved the folder. Ticking it now saves the folder first (a change of a saved location is still confirmed).
- **Scan now stays enabled during setup.** #127 and the plan said half strength, and the app never did that. Scanning runs before **Start upload now** (#143), so Review and Skipped can fill early. Rejected: dimming it.
- **The test line** says *Your other files are never touched*, not *Nothing else on your Drive is touched*: the test also creates a missing subfolder.
- **The mockup follows the app:** no *Adding a computer later* card (it spoke of the package; the library comes from the shared folder, #167), no operating-system tabs or details in step 9 (Windows only, #191), steps 4, 5 and 7 as on the Flickr states board, and the app's wording, order and buttons elsewhere.

**204. Overview folders summary and the paused state after the screen check** (11 Dec 2026; the user said "yes").
- The summary is one line, as in the mockup: each offline, scanning or uploading folder by its path, then how many wait for Review (counted, not named).
- The paused pill and banner already match; no change. They were checked by feeding the demo page made-up values.
- The upload level on the current-upload line was proposed for now and not built: that line belongs to the *Now uploading* card, deferred by #116.

**205. The upload level on this computer's card** (11 Dec 2026; the user said "yes" to the mockup, then to building it).
- Overview, *Computers*: **Now: 3 at a time · 1,140 photos/hour**, worded and styled as on Settings, only while Automatic is chosen and something is uploading. **Why:** the line the plan meant belongs to the *Now uploading* card, which waits (#116).
- Other computers' cards don't have it: heartbeats don't carry the level, and adding it would change the shared files. Rejected: the status pill (it already counts files uploading) and the estimate card.

**206. Fixes from the review of #204 and #205** (11 Dec 2026; the user said "yes").
- The Review count takes every folder holding files for Review: a watched folder never has the *review* state, so it was never counted, nor was an upload-once folder that was offline or still uploading. Such a folder can be both named and counted.
- With five or more computers (the table), this computer's upload level sits under Status.
- The line still names at most six folders, then says **and 2 more**.

**207. The app uploads the test set; the check tool only reads** (11 Dec 2026; the user said "go"). Replaces the tool uploading in #98.
- `tools/realcheck.py samples` writes photos holding made-up people data; a second copy of FlickrSync with its own data folder, connected to the test account, uploads them; `realcheck.py flickr` then checks what arrived. This tests the real upload path and adds no second piece of upload code.
- `flickr` refuses the real data folder, any account but the ID given, and a library of more than 2,000 items. It makes only the login check and the listing call (through the app's allowlisted client), downloads originals from Flickr's image servers, and writes only its report, which holds no addresses or keys.
- **First run, 11 Dec (free test account):** Flickr listed each upload 6 to 7 s after its upload time; no person reached the Flickr tags and the ordinary keyword survived; Flickr stores the computer name as `veroscapili` for `Veros_Capili` (lower case, no punctuation), which the app already allows for (`plain_name`); a TIFF is kept as a JPG; a free account gets no `url_o` and no original dimensions, but does get the original's secret, so the check builds the address from it, or reads originals you downloaded by hand (`--originals`).
- It fails a file if a person's name or a people block is left in the original or the Flickr tags, or if the original isn't byte for byte the stripped copy. A computer name read back differently, or a format Flickr converted, is reported as a finding.

**208. A renamed computer tags its next upload with the new name** (11 Dec 2026; found in the first real check, the user said "go").
- The uploader kept the name it had at start-up, so after a rename the header showed the new name but uploads carried `flickrsync:by=<old name>` until a restart. Saving the name now tells the uploader at once (`Uploader.set_name`); claims are not settled again, which `rewire` would have done.
- Rejected: `rewire` on a rename (it rebuilds the shared-folder wiring and delays uploads by the claim wait). Items already uploaded keep the old name; the app compares names without case or punctuation.

**209. People data is proved on the wire, because a free account can't give its originals back** (11 Dec 2026; the user said "go").
- On the free test account Flickr gives no original address, refuses the built address (HTTP 429 for four minutes) and offers no download, so the originals can't be read. What the account does show: Flickr turned the control keyword into a tag in all three formats and made no tag from the person's name or the `People|` branch.
- **`realcheck.py wire`** sends files through the app's own client and stripper to a server on this computer and checks the bytes that arrive (no people data in the file or tags, exactly the stripper's output, the ordinary keyword kept, the original unchanged). Flickr can't add what was never sent, so this covers face regions too. `tests/test_realcheck.py` also runs the real `Uploader` over HTTP to that server, and fails when stripping is off.
- **Still open:** one look at an original on Flickr from a Pro account, after the first small real upload.
**210. Google Drive detection accepts a label cut short by a long address** (11 Dec 2026; found by the Drive check on the real account, the user said "go").
- Drive for desktop labels a volume `<address> - Google Drive` and cuts the whole label at 32 characters with `...` at the end. A 23-character address leaves a label such as `someone.lon@example.com - Goo...`, which did not contain ` - google`, so Setup did not offer `G:` (only the test Drive on `H:`).
- `drivecheck._address_label` now accepts a label whose text after the last ` - ` (minus a trailing `...`) is the start of "google drive". The `My Drive` folder is still required, which keeps other drives out.
- Rejected: matching any label with ` - ` (offers backup and photo drives that hold a `My Drive` folder by chance).

**211. Matched files are fingerprinted afterwards, so a match is remembered by content** (12 Dec 2026; the user asked for fingerprints of what is already on Flickr and said "go" to the plan; built 12 Dec).
- Flickr's copies can't be fingerprinted: it would mean downloading over 1 TB, Flickr refused the built original address on the free test account (HTTP 429), and a converted HEIC or a stripped upload would not hash the same as the local file. FlickrSync keeps to HEAD requests for sizes.
- Instead, a file matched certain by the strong, HEIC, video or size rule is hashed in the background after the first scan (not over 200 MB, low priority), the SHA-1 is kept on its `files` row and one `match` ledger line is written. Found while checking: the spec and the readers already have `match` lines (`docs/FOR-OTHER-APPS.md`, `shared.py`, `recovery.py`) but nothing in `flickrsync/` writes one, so the other computer never learns a metadata match. No format change.
- Chosen defaults (the user can change them): background after the first scan, not during it; 200 MB limit. Rejected: hashing at match time (slows the first run); downloading originals; hashing every file in the library whether matched or not.
- Built as `Uploader.hash_matches` and the engine job `match-hash` (every 2 minutes; held on battery, while paused, in a copied or newer-format state, and for external drives). Measured: a `match` line is 256 bytes, so 150,000 lines are 37 MB (`test_shared`). Not measured: the disk time of reading the matched files on the real library.
- Known limit: a skipped file that already has a fingerprint for another reason gets no line (no column records "line written"; adding one would be a format change). The same holds for a second copy of the same bytes whose first copy got its fingerprint another way and wrote no line.
- Code review fixes (12 Dec): the job remembers where it stopped (in memory, wrapping at the end), so rows it must skip every time (a drive that may not be read, a changed or unreadable file) can't hold up the files behind them; it writes the queued lines at the end of every run, so a crash loses at most the lines of the run in progress (a line dropped from a full queue is still lost, but the job stops at half full). The `size` rule is kept: it is the same certainty that already skips the file on this computer, and another computer's skip can only save an upload (rule 11); a match line is not edited later, so the user's way to undo a wrong match is Review.

**212. Two clone-protection fixes from the safety review** (12 Dec 2026; the user said "yes").
- The heartbeat job reads this computer's file before writing it, and a clone pause stays until FlickrSync restarts. **Why:** it read its own write back and lifted the pause at once. A restart clears it if the other copy has stopped.
- A take-over removes the temporary ID's files in Google Drive only if that ID was made on this machine. **Why:** a copied data folder's ID may belong to a running computer.
- A copied data folder that is not noticed at all is a third finding: a banner with two answers is proposed in the mockup (`PausedClone.dc.html`) and not built.

**213. A data folder from another computer asks which this is** (12 Dec 2026; the user approved the mockup).
- The banner has **This is a new computer** and **It's the same computer**; until answered nothing is uploaded and Google Drive is not used. **Why:** the difference was recorded but read nowhere, so two copies acted as one computer. Two answers, because reinstalling Windows changes the machine too.

**214. Changing the Flickr account from Setup step 5** (12 Dec 2026; the user approved the mockup). The user hit a different account on the second computer and saw no way out.
- Step 5 has **Disconnect** (asks first), says when another computer is on another account, and tells how to switch Flickr's own sign-in.
- The two refused states look different: red with numbered steps when other computers settle the account, amber with two choices when only the library list is in the way. **Why:** they read alike.
**215. `realcheck.py original` checks a hand-downloaded original** (12 Dec 2026; the user said "yes").
- It compares a file downloaded from Flickr with the photo it came from: no people data in it, and for JPEG, PNG and TIFF byte for byte what the stripper sends. It makes no request and needs no login, so it serves the real account. **Why:** the `flickr` check refuses the real data folder and any library over 2,000 items (#207), and #209 leaves one original to be looked at on Pro.
- Names given with `--name` show as `name 1`, `name 2` in the report, so it can be pasted back. A photo with no people data gives **PROVES NOTHING**, not a pass.
**216. Four faults in the moved-data-folder answers, found by the review of #212 to #214** (12 Dec 2026; the user said "yes").
- **It's the same computer** led to a clone pause, because the computer's own heartbeat still named the old machine. `identity.json` now keeps the old fingerprint (`was`), accepted until the first heartbeat is written.
- **This is a new computer** kept the old Drive test, offline tick and final check, so step 3 showed Done on an untested computer and two computers might not have seen each other's uploads. They are cleared, and Setup switches to **Adding another computer**.
- It also takes this PC's default name, and the old ID's local backups are removed (the Drive copies stay). The backup made on closing is under the new ID.

**217. A "Names to remove" list, shared only in locked form; the Windows copy of the tags is cleaned** (12 Dec 2026; the user said "yes", including the change to safety rule 13).
- **Why:** the `wire` check on a real photo showed the user's name going out as an ordinary tag: Apple's face boxes carried no name, and EXIF `XPKeywords` was never cleaned. The keyword copies Windows really writes (`MicrosoftPhoto` 1.0 `LastKeywordXMP` and `LastKeywordIPTC`) were not recognised either; fixed.
- The list is a shared setting whose stored value is locked with the Flickr API secret, so Google Drive holds no readable name. No extra password: both computers already have the secret. A computer that can't open it pauses uploads.
- Built from HMAC-SHA256 because the standard library has no cipher. **Rejected:** an encryption package (only Pillow may be installed); keeping the list on each computer (the user wants it shared); hashed names (the list couldn't be shown or edited on the other computer).

**218. Fixes from the review of #215 to #217** (12 Dec 2026; the user asked for the review, plain bugs to be fixed).
- **Names to remove** now matches an accented letter however it is stored, cleans MWG keyword structures, and cannot be replaced by adding a name on a computer that can't read it (only **Start a new list** can). A name typed and not added counts as unsaved, and **Save settings** adds it.
- A damaged EXIF block holding a `People|` tag is not sent; a PNG EXIF chunk with JPEG's prefix is cleaned.
- The old fingerprint of #216 is now removed after the first heartbeat, not accepted again at each start.
- `realcheck.py` looks for the `--remove` names too, and shows them by number.

**219. Two Names to remove improvements wait for a later version** (12 Dec 2026; the user's choice).
- Merging edits made on two computers, and a confirmation for **Start a new list**, are in `docs/NEXT-VERSION.md`. **Why:** version 1 should be out as soon as possible, while staying safe. **Until then:** edit the list on one computer at a time.

**220. A name-only match with a different date no longer holds a photo unless the size agrees** (12 Dec 2026; the user said "yes", accepting the duplicate risk; built 12 Dec).
- **Why:** on the first real test, photos from 2016 to 2018 held 2026 files in Review only because iPhone names and pixel sizes repeat. A large upload would fill Review with these.
- The rule is *Duplicate detection* 7: dates more than 48 h apart, then an equal size goes to Review (it was skipped) and a different or unreported size rules the candidate out. A Flickr date within 14 h of its upload time counts as unknown. Beyond 6 candidates the date alone rules out. Deleted items keep the old matching (the user's choice: the library list has no upload time for them, so a deleted photo with a made-up date could be uploaded again). Files already in Review are checked once more.
- **Accepted risk:** a second upload of a photo whose date on Flickr is more than 48 h off and whose size is different or unreported (common for older originals, always so for a HEIC's JPEG copy). This narrows what counts as an uncertain match (safety rule 8); an uncertain match is still never uploaded automatically.
- **Rejected:** 48 h for the upload-time test (photos auto-uploaded within two days would count as undated); keeping candidates beyond 6 in Review.
- Code review fixes: only a real answer with no size rules out (not being connected, a missing original address and a 404 stay uncertain); a failed lookup just before the upload now makes the file wait; the six checks go to the closest dates first. Second review: a file that waits at upload time lets its claim go and is tried again after 30 minutes; 3 failed lookups end a claim pass for 5 minutes; an empty length counts as no answer.
- Review gets a "why" line on each candidate, and the card's top sentence becomes a count. The local file's row is headed by its file name without the extension, like Flickr's titles (the user read **Your file** as a file's name).

**221. Steps the user carries out live in `docs/steps/`, one file each** (12 Dec 2026; the user gave the rules).
- The rules are in `CLAUDE.md` (*Steps I carry out myself*). **Why:** repeated instructions came out differently from the earlier version. `FIRST-UPLOAD.md` moved there, its steps unchanged.

**222. The status says why it is waiting before an upload** (12 Dec 2026; the user asked; built 12 Dec).
- **Running · waiting 8 min so computers don't upload twice**, while files are claimed and none is uploading. **Why:** on the first real upload, *Running · idle* during the 10-minute claim wait looked like nothing was happening.

**223. A local photo in Review opens full size in a new tab** (12 Dec 2026; the user asked and chose the new tab with a button; built 12 Dec).
- **Why:** a 96 px preview is hard to compare with the full-size picture on Flickr.
- Its thumbnail and an **Open full size** button do it. HEIC and TIFF are converted in memory (up to 60 million pixels, from the review); the others are sent in pieces. Only files waiting in Review, read-only, by ID. **Rejected:** a pop-up over the page (harder to compare side by side, and a new component).

**224. The second-computer steps say to check the Folders list before uploading** (13 Dec 2026; the user agreed).
- Section E, step 4 of `steps/FIRST-UPLOAD.md`. **Why:** **Start upload now** uploads everything waiting in every folder, and that computer was already set up as far as step 10.

**225. The `flickrsync:by=` tag holds the computer ID, not the computer's name** (14 Dec 2026; the user saw the name on uploaded photos and asked for a random code).
- The six-character ID each computer already has. **Why:** a computer's name can hold a person's name, and the tag can be seen on Flickr. Replaces #208: renaming changes no tag.
- The Drive-sync check (#161) and interrupted-upload recovery also accept a name, for items uploaded before. Spec v1.11 is a clarification: it never said `by` was a name.
- Rejected: dropping the tag (both checks need it); only renaming the computers in Settings (the next computer would send its name again); a major format version.

**226. The external drive trial starts with a small folder and unplugs it on purpose** (14 Dec 2026; the user agreed the steps).
- `steps/EXTERNAL-DRIVE.md`: 33 files, then the same drive on the second computer, then the real folder. Uploads start paused so the counts can be checked. **Why:** FlickrSync can't undo an upload.

**227. Log the evidence behind a decision, and keep it for risky cases in a table** (15 Dec 2026; the user asked for logging after a Review match showed a much smaller Flickr copy, then chose a table over a log so the reasons survive the big upload).
- **Why:** the app kept the outcome and rule but not what was compared. The cause of the smaller copy (the size check reads a 1024 px copy, `KNOWN-ISSUES.md`) took downloading files by hand. A log rotates and isn't backed up; `state.db` is backed up every 4 hours.
- **Built:** a log line per size lookup, a log line and a `match_notes` row for Review, possible-match, size-ruled and uploaded-after-ruling-out files, and a header at each start (`state.db` format 9; PLAN.md -> *Database design and footprint*, *Resource use*, *Duplicate detection* 9). No new Flickr call.
- **Rejected:** log only with a separate `matches.log` (not kept or backed up); never rotating the log (no limit, against the footprint rules); a field on the shared upload history (changes the shared spec); a row for every file (about 300,000 rows for no gain, since the rule and Flickr ID are already kept). A **Copy diagnostics** button is for the next version (`NEXT-VERSION.md`).

**228. Compare pictures, not file sizes** (16 Dec 2026; the user approved). *Duplicate detection* 7; built (#229).
- **Why:** Flickr's image server gives no true original size, even to a signed request, so name-only matches were ruled out wrongly and one uploaded twice. Its small copy still scores the same picture 0.2 to 1.0 and different shots 16 or more (JPG only).
- **Chosen:** 12 or more rules out; anything else, or no comparison, goes to Review (the user's choice over skipping look-alikes). Needs Pillow.
- **Rejected:** all such matches to Review (too many); signing the size request (tested, no help).

**229. Picture comparison: 100 per file, and limits are sized from real data** (16 Dec 2026; the user's choice).
- **Why:** the planned limit of 6 was carried over from the size checks. In the real library, 663 groups of one name and pixel size were larger (116 with camera names); the largest had 59.
- **Chosen:** 100 comparisons a file; 2,000 scores in memory; transparent, over-8-bit or over-60-million-pixel pictures go to Review; the Review note *File size couldn't be compared* is gone; `realcheck.py pictures` measures other formats; GitHub installs Pillow for the tests. `CLAUDE.md` now says to size a limit from real data with a buffer, and to say when that costs too much.
- **Added after the code review:** downloads back off after failures, a picture that keeps failing goes to Review, long checking and claim passes end early, and claims are stamped when written (*Duplicate detection* 7).
- **Rejected:** 6, 12, 30, 60 and 90 (too little or no buffer).

**230. The repository stays public, with checks on what goes into it** (16 Dec 2026; the user wants to share the project).
- **Chosen:** commits use GitHub's noreply address; a rule in `CLAUDE.md` to check before every commit; a pre-commit hook (`.githooks/pre-commit`, `tools/check_secrets.py`) that blocks known key shapes, data and photo files, and email addresses; the same check in the user's `/wrapup`.
- **Limits:** it finds known shapes only, and runs only in a clone where `core.hooksPath` is set.
- **Rejected:** making the repository private; rewriting old commits to remove the email address (copies would keep it).

**231. Picture check measured on HEIC, PNG and edited copies; brightness matching parked** (17 Dec 2026; the user's choice).
- **Measured on the test account:** 16 files scored 0.2 to 1.0 against their own copy (6 HEIC, 2 PNG, 2 TIFF, 6 JPG), so 12 holds. The first 2 TIFFs were refused for an opaque alpha channel; re-exported as 8-bit RGB they scored 0.2 (nearest other 49.9). Near-identical shots seconds apart scored 5.8 to 6.3 against each other; they are never compared in the app (same date). Edited copies: brightness or contrast changes of 10% scored up to 15 and of 25% up to 59, so an edited copy that keeps name and size but loses its date can upload again (accepted risk, #228).
- **Chosen:** the limit stays at 12; matching brightness and contrast before comparing goes on the later-version list (`docs/NEXT-VERSION.md`, *Duplicate detection*). No code changes.
- **Rejected:** raising the limit to cover edits (about 35 or more would let different photos through; the lowest different-photo score is 5.8); lowering it (an edited copy would upload again at once).

**232. Steps files stop after every step that needs the user's input** (18 Dec 2026; the user's request).
- **Why:** in section B of `PICTURE-CHECK.md`, step 9 said what the user "should see" but never asked for it, so the first file's counts were lost; the steps ran together and results mixed.
- **Chosen:** every step that needs the user's input ends with a **STOP** naming exactly what to paste; the next step starts only after the reply. Each message repeats the steps in full. The rule is in `CLAUDE.md` (*Steps I carry out myself*); `PICTURE-CHECK.md` section B is rewritten to it (steps 7 to 13).
- **Same day:** the first try of section B scored the second file 0.3 and the third 15.1, so the picture check did what it should; the third file still went to Review because Flickr already had that photo twice under other names (the file-picking error, not the check). A replacement third file was chosen, read from the right date tag.
- **Rejected:** a pause only where a result can differ (the user could not tell which steps those were).

**233. Picture check tried in the real app; steps file changes** (18 Dec 2026; the user's request).
- **Result (sections B and C, uploads paused, nothing uploaded):** a same-picture file with its date moved a month back scored 0.3 and went to Review; a same-name, different-picture file scored 15.1 and was ruled out; a renamed file with no date-and-size twin scored 55.1 and 57.1 against its two same-name photos and was treated as new (held while paused; Review empty). Run twice with the same result. The Review cards showed no size note. Not tried: **Open full size** on HEIC and TIFF.
- **Found:** a file changed in the last 2 minutes is skipped by the scan (`RECENT_SECONDS`, 120), so an **Upload once** folder added at once finishes with 0 files until **Rescan for new files**. Not a bug; the steps now say to wait 3 minutes.
- **Chosen:** steps give one command per code block (rule in `CLAUDE.md`); STOPs ask for pasted text, not "tell me"; I read files and the log myself before asking. No app code changed.

**234. External drive steps follow the STOP rule** (18 Dec 2026; the user's request).
- **Why:** `docs/steps/EXTERNAL-DRIVE.md` still had steps that needed the user's input with no STOP, and used "write down" and "send me" (the picture-check steps had already moved to pasted text, #232 and #233).
- **Chosen:** every step that needs input ends with a **STOP** naming the text to paste (status bar, folder row, Known drives card, Review tab, file names, and each upload's privacy, tags and title on Flickr); section A is split by computer, with `git pull` in its own code block; waits are exact (one minute, five minutes, three minutes); section F says not to press **Resume uploads** until I reply. No step was added or removed, and no app code changed.
- **Rejected:** a STOP only after steps where a result can differ (same reason as #232).

**235. A second file for the full details of known issues** (18 Dec 2026; the user's request).
- **Why:** `KNOWN-ISSUES.md` has a 6,000-byte limit and was at 5,974 bytes; fitting a new entry (a first scan that stuck until a restart) meant cutting its evidence from about 1,500 to 800 bytes. The user does not want to lose details.
- **Chosen:** `docs/KNOWN-ISSUES-DETAIL.md` (limit 20,000 bytes, set from one entry of about 1.5 KB and a few new ones a month, about 13 entries of room; fixed issues then go to `docs/archive/`). `KNOWN-ISSUES.md` keeps one or two lines for each issue and a pointer; eight long entries were moved word for word, so the list has room (4.7 KB).
- **Rejected:** raising the 6,000 limit (the list is hard to scan when it grows); moving only the new entry (the next one would need the same move).

**236. Split documents, never drop content; lessons split into a current file and an archive** (18 Dec 2026; the user's request).
- **Why:** to fit `lessons.md` under its 6 KB limit at the wrap-up I dropped five bullets and shortened `STATUS.md` without asking first. The user does not want to lose any collected data or content, and would rather have a document split.
- **Chosen:** a rule in `CLAUDE.md` (*Never lose collected data or content*): split instead of dropping, move word for word to an archive or detail file, tell the user first, ask before anything goes. `docs/lessons.md` keeps the 10 newest bullets, each new one starting with its date; the rest, with the five dropped bullets restored, is in `docs/archive/LESSONS-to-18-Dec.md` (no limit). The old `STATUS.md` was added word for word to `docs/archive/STATUS-history.md`. To make room in `CLAUDE.md` (10,996 of 11,000 bytes) its *Steps I carry out myself* section moved word for word to `docs/STEPS-RULES.md` (limit 4,000), imported by `@` as `ENGINEERING.md` is; one rule was added there: a bold **Quick:** line for a timed step.
- **Rejected:** raising a limit each time it is hit (the files are read first in a session and the limits keep them cheap); keeping "merge or drop old bullets" (it lost the five).

**237. Fix the first-release bugs: an upload-once drive is watched while files wait; five more fixes planned** (18 Dec 2026; the user's request, after the external drive trial).
- **Why:** the trial showed that an upload-once folder's drive is noticed missing or back only by a rescan (or after the 6-hour retry), and that **Rescan for new files** is grey while the folder is Offline, so there was no way to ask for a look. An external drive is the main use of this app. The release list is: (1) a first scan that stuck, (2) this, (3) sent bytes not checked against the fingerprint, (4) a file unreadable after its claim retried for ever, (5) a misleading *Finish about* date, (6) the top banner saying Ready while files are unchecked. Names in file names, captions and video, and photo location, are deferred with a note in the README and the Flickr notice.
- **Chosen for (2):** an upload-once folder with files waiting is looked at about once a minute (only whether the drive root answers, as `_requested_online` already does for requested files); none when nothing waits. When the drive is back, the folder goes online, uploads resume and a full read is queued. **Resume uploads** makes the same look. **Rescan for new files** stays pressable while Offline (it checks the drive first) and is grey only while Scanning. The minute is checked against the time of one root check on the real drive before the code is written.
- **Rejected:** a longer interval (the drive would still look gone for minutes after the user plugs it in); checking every folder always (a drive with nothing to do would never sleep); a new button (the existing one is enough).
- Items 1, 3, 4, 5 and 6 each get their own entry when their plan is agreed.

**238. Folders rows: the icon sits level with the path** (18 Dec 2026; the user's request).
- **Why:** an upload-once row has several lines (path, counts, dates, tags), so an icon centred on the whole row floats beside the middle of it, away from the name it belongs to.
- **Chosen:** on the Folders tab's **Watched** and **Upload once** rows the icon is aligned to the top, level with the first line (the path and its status pill). Mockup and `DESIGN.md` (Bordered list) changed first; the page change waits for "go". Other lists (Known drives, Review, Backups) keep their centred icons for now.
- **Also (same day, the user's request):** on an upload-once row the **Got it** button after the tags-changed note sits to the right of the note, vertically centred on the whole note (one or two lines), never on a line of its own (a row that does not wrap: the text shrinks and wraps, the button keeps its size). The mockup's sample text now ends "until you press" with the button after it, as the built page does.
- **Rejected:** changing the shared `.item` style for every list (it would change screens nobody asked about); a smaller or hidden icon.

**239. Version 1 is one folder of photos on an external drive; the fixes before 1.0.0 are narrowed to match** (18 Dec 2026; the user's request, after going through every known issue against that scope).
- **Scope:** one computer uploads one folder, on an external drive, to Flickr. Several computers, the local API, and Linux and macOS are not rechecked for 1.0.0.
- **Fix before 1.0.0, in this order:** (2) an upload-once drive noticed when it goes or comes back, **Rescan** pressable while Offline (#237), **together with a folder following its drive to a new letter** (reverses #196: the same look at the drive, and the likeliest thing to happen when a drive is moved to another port); (1) the first scan that stuck; (7) an interrupted upload that waits for 30 minutes of *continuous* running (the first-check time is kept in memory, so a computer that restarts often leaves the file *Uploading*; the plan is to keep that time with the file in the database, one number per *Uploading* file, removed when it is settled; the code is read before this is final).
- **Optional, last:** (6) the top banner saying Ready, (5) the misleading *Finish about* date (mockup first).
- **Deferred (reversing #237's list for 3 and 4):** (3) sent bytes not checked against the fingerprint, (4) an unreadable file retried for ever, Flickr code 9, the people-data limits (README and Flickr-notice line), and everything not on the path of one computer uploading one folder.
- **Why:** the detail file showed the stuck scan and the drive entries are what the trial hit; the deferred ones are rare, cosmetic or only matter with several computers. The drive-letter follow was left out in #196 only for cost; with item 2 it shares the volume lookup.
- **Drive letter, plan:** an Offline folder whose volume ID (`folders.vol`) is found on a connected drive under a different path gets its `folders.path` rewritten (its files are stored relative to the folder, so nothing else moves), goes online and a full read is queued. If another folder already has that path, nothing is rewritten and the row says so. The folders row shows a note, "Moved to K:", until **Got it** is pressed (mockup first). Never touches the photos.
- **Also corrected:** the picture check was scored on HEIC, PNG, TIFF and JPG (#231); `KNOWN-ISSUES-DETAIL.md` said JPG only.
- **Rejected:** keeping #196 deferred (it fails in the same way as the missed plug-in); fixing every item in #237 (it keeps rare and cosmetic work in the way of a release).

**240. Full rescan is a button; a row's buttons sit in two rows** (18 Dec 2026; the user's request).
- **Why:** Full rescan was an underlined link, but `DESIGN.md` says a link that does a job is drawn as a small plain button; it was also easy to miss. With it, an Upload once row can have four buttons (Rescan for new files, Full rescan, Open Review, Remove), too long for one line.
- **Chosen:** Full rescan is a plain button. The buttons sit in a grid of two equal columns (at most 200 px each), two rows (a lone Open Review takes the right column, next to Remove; the user's request, same day), **Remove by itself at the far right of the row** to match the other cards (the user's request, same day; an earlier try put it in the grid's right column); Watched rows keep their single Remove. **Edit tags** stays a link (it opens a box, it doesn't start a job). Mockup, `DESIGN.md` (new *Button group (two rows)*, Remove not part of it) and plan section 12 changed first; the page change waits for "go". Applies to the Upload once rows only: no other list has more than two buttons.
- **Rejected:** a menu for the rare buttons (hides Full rescan, which is the one you need after editing photos in place); one long line that wraps unevenly.

**241. Got it after a note is an underlined link again** (18 Dec 2026; the user's request).
- **Why:** the sentence ends "…until you press", so the words **Got it** read as its last words; a boxed button set apart from it read badly.
- **Chosen:** on a Folders row, the note after the tags (tags changed on another computer, and *Moved from J: to K:*, #239) ends with **Got it** as a small underlined link, inline, as the last word of the sentence (it wraps with the text; its click area is 32 px high, with padding 8 2 and margin -8 0 so the text line keeps its height; the same day the user asked for it to read as part of the sentence, not beside it). It does not do a job on Flickr or the files; it only hides the note. This replaces the button in #238's second paragraph (its placement, centred to the right of the note). Mockup, `DESIGN.md` (*Link button*), `MOCKUP.md` and plan section 4b changed first; `flickrsync/ui/folders.js:93` still draws a button until the page is built on "go".
- **Rejected:** keeping the button; a link on its own line.

**242. Item 2 built; the code review's findings fixed** (18 Dec 2026; the user's "go").
- **Built:** the drive of an upload-once folder with files waiting is looked at about once a minute (the folder's own drive, and the volume ID is checked each time, so another disk at the same letter is not mistaken for it); an Offline folder is looked at on any letter and follows its drive (refused if the new path is added or nested with another folder); **Rescan for new files** works while Offline; **Resume uploads** looks at once; **Rescan for new files** is a quick rescan and the new **Full rescan** lists every subfolder (before, both listed everything); the Folders page changes of #238, #240 and #241.
- **Review fixes:** drive IDs are read once for each drive root (a sleeping drive is not woken each minute); two drives with one ID are never followed; the move and its note are written together under the lock; the pending full read is cleared with the folder; a rescan pressed while Offline is recorded when the drive is back.
- **Not measured:** one drive-root check on `J:` (not plugged in). **Not tried:** the real unplug and replug on a new letter.

**243. First scan stuck: the log says what is running; the cause is not yet known** (18 Dec 2026; the user's "go", item 1 of `FIXES-BEFORE-1.0.md`).
- **Read:** every folder is scanned by one thread, one after another (`jobs.py` `scan`, `engine.py` `_tick_jobs`). A call into a drive that does not answer would hold it, and nothing would be logged. This fits the 18 Dec case (no log line from 11:40, **Scan now** useless, a restart cured it) but was not reproduced.
- **Built (no change to any work):** a job's start time and thread are kept while it runs; a **watchdog** job (every minute, shared-folder thread) logs once a job that has run for 5 minutes, with the last calls of its thread, and once a folder that has waited 2 minutes for its first scan, with the jobs running then; first scans, rescans and full scans log their start and end. No folder path or name is logged (decision on logs, #227).
- **Not built, waits for your yes (a UI change, mockup first):** a warning on the folder row when its first scan has waited a set time, and a way out that does not need a restart (the thread can't be stopped from outside; a replacement thread would be needed).
- **Rejected for now:** guessing at a fix for a cause not seen; a timeout on the drive calls (Python can't cancel a call into the system).

**244. An interrupted upload's 30-minute wait counts across restarts** (18 Dec 2026; the user's "go", item 7).
- **Why:** the time of the first look at a file left *Uploading* was kept in memory, so a computer that restarts, or never runs 30 minutes at a time, never put the file back; it stayed *Uploading*. Nothing was uploaded twice, and the safety rules are unchanged: the file is still never sent again unless the library list shows it is not on Flickr.
- **Chosen:** the first look is kept in the `state` table (`recover_lost`: one JSON value, one entry per *Uploading* file, so a handful; written only when it changes; entries of files that are no longer *Uploading* are dropped at the next look; a damaged value is ignored). No new table or column, no migration.
- **Rejected:** a column on `files` (a migration for a few values); counting from `status_t` (it counts from when the upload began, which #156 rejected: the upload may have stopped at any point of a long one).

**245. Review fixes for #243 and #244** (18 Dec 2026).
- **#243:** the watchdog runs on a thread of its own, not in the shared-folder group (a Drive call that hangs there would also have stopped the watchdog). It does not see a hang inside a job's readiness test, only inside its run. A job's start time and thread are one value.
- **#244:** each `recover_lost` entry is `[time, status_t]` and counts only if the file's `status_t` is the same, so a restored or rebuilt database can't give a file an old look (it would have been requeued after one refresh, with no 30 minutes). Every change of the notes is under the uploader's lock, and the note is dropped before the file becomes *Uploading* again, so a crash during that upload starts a fresh wait. The time is wall-clock seconds.
- **Left as it is:** a folder that is stopped or has a missing drive is also logged once as waiting for its first scan after 2 minutes (the line lists the running jobs, so it can be told from a stuck scan).


**246. External drive steps changed; sections A to D to be rewritten later** (18 Dec 2026; the user's "yes to all").
- **Why:** section E could have uploaded the 2 new files before its rescan; timed steps had no **Quick:** line (`STEPS-RULES.md`); `X:` meant two letters; D.3 didn't say the card button needs no folder picker; many STOPs asked for text that I can read from the running app.
- **Chosen:** E pauses uploads first and resumes after; **Quick:** lines before C.3, D.4, D.5 and E.4; `J:` on PC 1 and `E:` on PC 2; D.3 reworded; PC 1 STOPs say "done" and I read the state; PC 2 STOPs run the saved-state command and the user says "saved". Only what the user alone sees is pasted. A rewrite of A to D is parked in `NEXT-VERSION.md` (*Steps files*).
- **Not checked yet:** that `/api/state` holds every row and card the PC 2 STOPs rely on; if not, those STOPs go back to pastes.
- **Rejected:** rewriting A to D now (they passed as written and are not due to run again).

**247. The real trial of item 7 waits until after version 1; a steps file for item 2 only** (18 Dec 2026; the user's request).
- **Why:** the trial of an interrupted upload takes about 45 minutes and needs a killed process; item 7 has tests and two code reviews, and can only ever wait longer, not upload twice.
- **Chosen:** `docs/steps/DRIVE-FIXES-TRIAL.md` covers item 2 (drive offline and back, a new port or letter, **Rescan for new files** while Offline, **Full rescan**, the two files uploading). The item 7 steps are kept word for word in `NEXT-VERSION.md`.
- **Left open:** the release step (10) may still decide to run the item 7 trial first.

**248. Section E and C.4 of the external drive steps wait until after version 1** (18 Dec 2026; the user's yes).
- **Why:** version 1 is one computer and one folder on an external drive (#239). E tests a second computer's uploads (already seen on PC 1's rescan: 2 files counted as on Flickr, none twice). C.4 (eject during an upload) is an interrupted upload like item 7 (#247).
- **Chosen:** E is marked deferred in `EXTERNAL-DRIVE.md` (text kept); F now follows A to D and `DRIVE-FIXES-TRIAL.md`; C.4 is parked beside item 7 in `NEXT-VERSION.md`, and the README must not say unplugging mid-upload is safe until it is tried.
- **Still needed before 1.0.0:** section C of `DRIVE-FIXES-TRIAL.md`, section F, the slow tests, a push, cleanup of the test data and uploads.

**249. Item 2 passed on the real drive** (19 Dec 2026, local time).
- **Tried (PC 1, `DRIVE-FIXES-TRIAL.md`):** the drive noticed Offline and back; **Rescan for new files** pressable while Offline, run on return; the folder followed its drive from `J:` to `K:` with counts and history kept, the note cleared by **Got it**; **Full rescan** found nothing new; 2 new files (a HEIC and a JPG) uploaded after the move, private, tags `drivetest`, `flickrsync:sha1=` and `flickrsync:by=b9bba3`, no names.
- **Small gaps, not fixed (`KNOWN-ISSUES-DETAIL.md`, *Drive trial notes*):** no message after a rescan pressed while Offline, *Uploading* shown while paused, a full rescan logged as "rescan", the move noticed about 3 minutes after the letter change.
- **Not tried:** item 7 (#247) and the eject during an upload (#248).

**250. Items 6 and 5 are left out of version 1** (19 Dec 2026, local time; the user decided).
- **Item 6:** the top banner says Ready while files are still unchecked. **Item 5:** the *Finish about* date is days away for a few files on an idle computer. Both are listed in `KNOWN-ISSUES.md` and `NEXT-VERSION.md`.
- **Why:** neither loses data or touches a safety rule; each is a display problem that needs a mockup first.
- **Checked the same day (read-only, real data):** the `match_notes` rows (#227) match the spec (56 rows, none for a clear match, none orphaned). The waiting status (#222) was not seen.

**251. A footer with Flickr's notice on every dashboard page** (19 Dec 2026, local time; the user agreed).
- **Why:** Flickr's API terms (https://www.flickr.com/services/api/tos/) say the notice *This product uses the Flickr API but is not endorsed or certified by SmugMug, Inc.* must be placed "prominently on your application". It was only in the README. The terms also ask for a disclosure of how data is collected and stored; one line covers it.
- **Decided:** a one-line footer in plain 13 `--mute2` text on every page, in the mockup (all fifteen screen files and the Style guide), `DESIGN.md` (*Page footer*) and `plan/18-dashboard.md`. No new colour or size. **Built the same day:** one `<footer>` in `flickrsync/dashboard.html` (below `main`, so every tab has it) and one rule in `dashboard.css`. Tests: `test_design` (the notice word for word, one footer, below `main`, no Flickr logo, the footer style) and `test_pictures` (comparing a picture writes no file in its folder or the temp folder).
- **Rejected:** Flickr's "standard header" (it is for commercial partners, loads a style sheet and script from Flickr's servers over plain http, and says "you've left Flickr"); the Flickr logo (needs written permission).
- **Checked:** the picture check keeps Flickr's small copy in memory only (no write found in `services.py`); the test for it is `test_pictures` (above). The waiting status (#222) was seen at a real upload on 19 Dec (12:04).

**252. Release-steps check: no git commit in the version, real migration tests later** (19 Dec 2026, local time; the user agreed to both).
- **Version display:** Settings shows only the number from `VERSION`. The plan said "Version 1.3.0 (a1b2c3d)", but the code never read the commit. The plan (`plan/19-installing-and-updating.md`) now matches the code. **Why:** a git-clone install is identified by its version number; a hash isn't needed for version 1.
- **Migrations:** the real steps for `state.db` formats 2 to 9 and `catalog.db` format 2 have no test against an old database. Left for a later version (`NEXT-VERSION.md`, *Upgrading old databases*).
- **Release steps:** `docs/steps/RELEASE.md` is to be written (drafted 19 Dec, saved after the user's yes) once the trial ends.

**253. Real-service and screen checks left out of version 1** (19 Dec 2026, local time; the user decided).
- **Left out:** Drive's old versions, start at login after a real sign-out, and the screen checks (#228 **Open full size** on HEIC and TIFF, the by-hand checks, the by-eye screens). Moved word for word to `NEXT-VERSION.md` (*Checks left out of version 1*). I had first moved the screen checks without being asked; the user then chose to defer them (step 3 of the first release draft).
- **Why:** none is a safety rule: none can cause a duplicate upload or send people data.
- **Kept:** Drive free space on the real Drive (`G:`), the slow tests, the GitHub run of the tagged commit and the trial's video check.
- **Told to users:** the README says start at login after a sign-out isn't tested; the release notes list every deferred check.
- **Release notes:** written in the repository (`docs/RELEASE-NOTES-1.0.0.md`) and on the GitHub Release page, from the same text (`docs/steps/RELEASE.md`, saved 19 Dec).

**254. Two display slips after a Review decision are left for a later version** (19 Dec 2026, local time; the user agreed to the recommendation).
- **Found:** after 6 videos were decided in Review, the status bar said *Running · idle* for a minute or two while files were prepared, and the estimate card kept saying 3 files waited in Review for up to 5 minutes (read from the database and the running app, nothing changed).
- **Decision:** recorded in `KNOWN-ISSUES.md`, `KNOWN-ISSUES-DETAIL.md` and `NEXT-VERSION.md`; no code changed. **Why:** both clear within minutes, lose nothing and affect no safety rule.

**255. The open local API questions are answered "keep"** (19 Dec 2026, local time; the user said "keep").
- **Kept as built:** a requested file that a local app later moves or deletes isn't followed (#180, #181); the three answers the spec doesn't cover stay as they are (#178); a pairing request shows only when Settings reloads (#178).
- **Why:** no other app has called the local API yet, every answer is on the safe side, a new reason value would be a spec minor version, and a header notice is a design change. Listed in `NEXT-VERSION.md` (*Local API*) to revisit when a real app is paired.

**256. One PNG that Flickr never answers is left alone for version 1** (19 Dec 2026, local time; the user decided).
- **Found:** `IMG_9163.PNG` lost Flickr's answer four times in six hours; 331 other files uploaded normally. Details in `KNOWN-ISSUES-DETAIL.md`.
- **Decision:** uploads were paused before a fifth try; the file is left (not uploaded by hand) until after the release. No retry limit is built for version 1 (`NEXT-VERSION.md`). **Why:** the app's rule is never to guess after a lost answer, and one file doesn't justify changing the recovery.
- **Moved:** the *A flaky test* line moved word for word from `KNOWN-ISSUES.md` to `KNOWN-ISSUES-DETAIL.md`, to keep the short list under its size limit (the user was told first).

**257. The Drive space check on the real Drive passes** (19 Dec 2026, local time; the user pasted Google's figure).
- **Found:** `tools/realcheck.py drive --location "G:\My Drive"` (read-only) showed used 0.01 GB of 15 GB; Google account → Storage showed Drive 10.15 MB (11.14 MB with Gmail's 1,022 KB). The listed file sizes add up to about 10 MB, so they agree.
- **Decision:** the check is closed (step 2 of `RELEASE.md`). **Why:** the test Drive already agreed (#200).

**258. Claude never deletes files or folders; it gives the commands** (19 Dec 2026, local time; the user asked for it).
- **Decision:** a rule in `CLAUDE.md`: Claude lists what would go (read only), then gives exact PowerShell commands for the user to run. **Why:** deleting can't be undone, and one item was in the real Drive.

**259. Version 1.0.0 is set in the files** (19 Dec 2026, local time; the user said "yes" to the diff, release step 4).
- **Changed:** `VERSION`, `README.md` line 5 and `docs/TASKS-NO-PHOTOS.md` (0.1.0 to 1.0.0). The slow tests passed first; 2,010 quick tests pass after. Other `0.1.0` strings are example versions of other apps and stay.

**260. The release notes come before the tag** (19 Dec 2026, local time; the user chose it).
- **Changed:** `docs/steps/RELEASE.md` steps 7 to 11: notes, commit and push, tag, GitHub Release, check the tag's run. **Why:** the tag then includes the notes, and a pushed tag is hard to move.
