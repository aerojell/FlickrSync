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

**144. Tests on three systems, and Claude Code project setup** (6 Dec 2026; the user said "apply" to the Stage 2 proposal). A GitHub Actions workflow (`.github/workflows/tests.yml`) runs the quick tests and `tools/check_docs.py` on Windows, macOS and Linux with Python 3.10 and 3.14. It uses no secrets and read-only permissions; the tests use the fake Flickr client. Why: only Windows with Python 3.14 has ever run the tests. The repository is public, so the runs should cost nothing. Also in `.claude/`: six slash commands as skills (the old `RESUME_PROMPTS.md` prompts, now one copy), a read-only `code-reviewer` agent (Read, Grep and Glob only, so it reports and never edits), and a hook that runs the document check after a `.md` edit. `.claude/settings.json` is tracked; `settings.local.json` is not.
- Not done on purpose: installing Python 3.10 here, and pushing a branch to get Linux and macOS results; they wait for the user's go.

**145. Fixes found by the first runs on Python 3.10, macOS and Linux** (6 Dec 2026; the user said "start on the fixes" and then "go"). One app bug and several tests that only worked on Windows.
- **App bug:** creating a new-computer package failed on Python 3.10 and 3.11, because `tarfile.open(mode="w|gz")` only takes `compresslevel` from 3.12. `transfer.py` now gzips the stream itself (`gzip.GzipFile`, level 6) and writes a plain tar stream into it. The package format is unchanged.
- **Three small code changes with the same result on Windows:** the Windows `My Drive` path in `setupcheck.drive_roots` is built with `ntpath.join`; the Windows start-up script names `run.py` with a Windows path on any system; `volumes._linux_volume` takes an optional device prefix (default `/dev/`), so its test can use a temporary folder.
- **Tests:** the log-rotation test compares resolved paths (Windows short names, macOS `/var`); the Windows `APPDATA` checks run only on Windows or set `APPDATA` themselves; the cloud-state test expects "unknown" where the system doesn't say.

**146. Higher document limits; newer GitHub actions** (6 Dec 2026; the user asked for both). The size limits in `tools/check_docs.py` rise: `CLAUDE.md` from 10 KB to 11 KB (the working habits of Stage 4 need room) and `DECISIONS.md` from 75 KB to 90 KB (it was at 72 KB). When `DECISIONS.md` reaches the limit, move finished decisions to `docs/archive/` as was done for #1 to #99. The workflow now uses `actions/checkout@v7` and `actions/setup-python@v7`, which clear GitHub's warning that the old versions run on Node 20.

**147. Splitting the big files, and an order for the next steps** (6 Dec 2026; the user said "let's go with your recommendations in stage 3"). Agreed as the plan, none applied yet:
- Split `setupcheck.py` (the Drive checks and the HEIC installer into their own modules) and `flickrsync/dashboard.html` (a small shell, `dashboard.css`, ten script files, served from an allowlist; CSP unchanged). Moves only, no behaviour change, old names re-exported. Why: 9d-4 and later steps keep editing these files, and a 32 KB piece is cheaper to read and review than 133 KB. `recovery.py` stays as it is for now and `uploader.py` stays (one cohesive class).
- Order: the user tries 9d-3 and step 11, with the read-only "your apps" page, `secret` and private-preview checks; then the two splits, each its own step in a fresh session; then a code review; then 9d-4.
- The people-tag stripping check on a test account comes before any real upload of photos with faces (safety rule 13); the other read-only real-service checks stay before step 10 (decision #100).

**148. A `/wrapup` skill, a session log and a lessons file** (6 Dec 2026; the user asked for a personal `/wrapup` skill for every project, and agreed to the changes for this one). The skill is at `~/.claude/skills/wrapup/SKILL.md` (outside the repository, user-only, pre-approves only read-only git commands, never commits without the user's OK). It writes one line per session to `docs/session-log.md` (the user pastes `/usage`, which Claude can't read), rewrites `STATUS.md`, adds up to 3 bullets to `docs/lessons.md`, runs `tools/check_docs.py`, and proposes a commit. Why: one place for what each session cost and learned, instead of a step line inside `STATUS.md`. So Stage 4's "one line in `STATUS.md` per step" is replaced by the session log (one log, not two). `CLAUDE.md`'s "no other log" line now names these two files. `tools/check_docs.py` limits them to 20 KB and 6 KB, which means the oldest session lines move to `docs/archive/` when the log nears its limit.

**149. Where `setupcheck.py` was cut** (7 Dec 2026; the first split of #147; the user said "go"). The Google Drive checks are in `drivecheck.py` and the HEIC checks and "Install for me" in `heicinstall.py`. `setupcheck.py` imports from both and re-exports their public names, so no caller changed. `Check`, the check states, the folder names and first/another live in `drivecheck.py`, so that imports go one way. The tests stay in `test_setupcheck.py`. One test patch of `process_running` that never took effect was removed.

**150. The dashboard's files are split but served as one page, and only its own script may run** (7 Dec 2026; the second split of #147; the user said "go").
- `flickrsync/dashboard.html` is a shell; the stylesheet and ten scripts are in `flickrsync/ui/`. `server.py` puts them into the shell on each request, from a fixed ordered list, with LF line endings.
- This replaces #147's "served from an allowlist; CSP unchanged", which could not both hold: the policy allowed only inline script and style. Separate files were rejected: they need new routes, a different policy and about a dozen requests per page load against a limit of 8 at once.
- The policy's `script-src 'unsafe-inline'` is now the SHA-256 of the script being sent, so markup that slips into the page can't run script. Styles stay `'unsafe-inline'`: removing every inline `style` is much work for little benefit.
- So `h()` now sets every `on...` handler as a property. Before, `onerror` and `ontoggle` were written as attributes that did nothing: a Review picture that failed to load never became "No preview", and Setup's "Don't have Python yet?" did not stay open across a redraw. Both work now.

**151. Fixes from the review of 9d-3, step 11 and the two splits** (7 Dec 2026; the user said "go with all three" on the old-computer question).
- **A running library read stops** when the login changes or the list is forgotten, and writes nothing more. Before, it could mark part of the wrong account's list as complete.
- **The list is stamped with its account** whenever it is read or imported, not only on connect.
- **Which computers' accounts count:** not forgotten, and seen in the last 30 days. A 30-day rule alone was rejected: a computer retired yesterday would block for a month, so **Settings → Forget computer** (already planned) is to be built, mockup first.
- **After Forget library list,** Start upload now has to be pressed again, and an upload cut off under the old account becomes a Problem instead of being queued for the new one.
- **The dashboard page is put together when the server starts,** not on each request (changes #150), so a `git pull` can't serve new pieces to old code. A byte-order mark is dropped, and a file that can't be read is named in the log.
- **New wording waits for approval** (mockup first): the pause for a different account, the refusal naming the other computer, a connection lost after the code was accepted, and why the library read failed.

**152. Forgetting a computer can be undone** (7 Dec 2026; the user asked for a list of forgotten computers with an undo button). This replaces the "can't be undone" proposed with #151.
- Settings shows **Forgotten computers** with **Undo**. Undo is a new `restore_computer` line in the writer's `decisions` file; the newest line about a computer wins.
- It is an additive format change, so `docs/FOR-OTHER-APPS.md` becomes v1.8 when it is built (`v` stays 1). A computer still on an older FlickrSync ignores the line and keeps that computer hidden until updated.
- The refusal for a different account, and the upload pause, also give the account ID of the computer they name.

**153. Forget computer and the different-account pause, as built** (7 Dec 2026; the user said "go" on the proposed defaults).
- **When uploads pause** is settled by #154. The Google Drive test's account check is made afresh each time Setup is shown, so a stored failure can't hold uploads after the cause has gone.
- **A forgotten computer** isn't compared by name or API key either, so a retired one can't hold Setup back. Its claims, uploads and API calls still count.
- **After an update the decisions files are read once more from the start.** This corrects #152: an older version moves past a line it doesn't know, so without this the computer would have stayed hidden even after updating.
- **Undo always wins over the Forget it undoes,** even if the other computer's clock is ahead: its time is at least one second later.
- Forget and Undo are off while the shared folder can't be reached; what was forgotten stays hidden meanwhile.
- **From the code review:** a computer now reads its own decisions file too, so a restored or rebuilt database gets its own later choices back (Review decisions as well as Forget and Undo). **Forget library list** asks for a new **Start upload now** before it drops anything. A bad API key (Flickr code 100) is not worded as a lost login.

**154. One Flickr account, strictly** (7 Dec 2026; the user: "we should restrict FlickrSync to one Flickr account").
- **Any computer in use on another account is a mismatch:** uploads pause on every computer that sees it, connecting is refused, and the Google Drive test fails. Forgotten computers and ones not seen for 30 days still aren't compared.
- **Rejected:** pausing only the computer that no other agrees with (the first form of #153). With two computers on each of two accounts, all four would have kept uploading.
- **Forget library list stays,** so a wrong account signed in the first time can be put right.
- With two or more computers on the wrong account, press **Disconnect** on each before connecting any of them again; one still on the wrong account refuses the others.

**155. A change of Drive location, key or login never loses track of an upload** (7 Dec 2026; the user said "go" on the proposed fix). It could upload a long file twice.
- **One uploader while FlickrSync runs.** A rewire gives it the new login and shared folder instead of building another, so it still knows what it is sending and what history is waiting to be written. **Rejected:** keeping the old uploader alongside a new one until it finished (two objects writing one history file).
- **As at a start,** claims are settled again, retry waits are forgotten and a "Flickr rejected the login" or "upload limit" block is cleared. A refusal of the old login that arrives afterwards doesn't block the new one.
- **Forget library list is refused while a file is being sent,** so a lost answer can't queue it for the new account. **Rejected:** allowing it and making the file a Problem.
- **From the code review:** history is never written into a shared folder that has gone (that made it again, empty); it waits until the folder is back.

**156. Two more ways to upload a file twice, closed** (7 Dec 2026; the user said "go"; both found while fixing #155).
- **A new shared folder gets our claims, with their original times,** so its computers reach the same winner as before. A file being sent is recorded there as started. Nothing settles until a claim wait has passed. Two `state.db` entries remember the folder and when it changed. The first run of this version only records the folder. **Rejected:** sending claimed files back to waiting to upload (it would miss a file being sent), and claiming again with a new time (found in review: after moving back, or when two computers both move, each could give way to the other and nobody upload the file).
- **The 30 minutes for a file to show on Flickr count from the first recovery check,** not from when the upload began: a long upload used up the whole wait. The same rule covers a lost answer, a crash and a computer that slept. The 6 hours before it becomes a Problem still count from the start.
- **A claim is never written into a shared folder that has gone** (from the review).

**157. Withdrawn: "Claimed by another computer" as a temporary skip** (7 Dec 2026; built, reviewed and removed the same day before any commit; the user said "go" to removing it). The aim stands: no file should be left for no computer to upload.
- **What was tried:** after 6 hours the skipped file went back to waiting to upload.
- **Why not:** with an **Upload anyway** or **Upload again** choice, which comes before the "already uploaded" checks, the second computer would have sent a second copy; two running computers could still give way to each other for ever (simulated: 4 days, no upload); and a computer waking from sleep, or a restore, could send a file twice.
- **Next:** redesign claims as one step, with a written plan and a simulation of two computers over several days first (`docs/KNOWN-ISSUES.md` lists what it must cover).

**158. Setup step 10 says its dry run is a sample** (7 Dec 2026; the user, trying it on the second computer, expected the list to grow with the folder, and said "go" on the mockup).
- A line above the five results gives the number of files waiting and points to the Folders, Review and Skipped tabs.
- **Rejected:** totals per outcome in step 10 (the other tabs already show them).

**159. Restart uses FlickrSync's own environment once HEIC support is in it** (7 Dec 2026; the user hit it on the second computer and said "fix it").
- **Restart** started the new copy with the Python already running, so after **Install for me** Setup went on asking for a restart. Only quitting and using the start-up file worked.
- The environment is tried first (it must load both packages); if it can't, the restart uses the Python running now, so FlickrSync always comes back.

**160. Claims redesigned: losing a claim only defers** (7 Dec 2026; the user said "go" on the proposal and its three defaults). Built 8 Dec. The rules are in `docs/plan/04-multiple-computers.md`, *Claims*.
- **Why:** one time both ordered claims and showed they were live, a lost claim was final, and **Upload anyway** came before every "already uploaded" check.
- **Chosen defaults:** a deferred file stays on the Skipped tab as "Claimed by", with no screen changes; a started and unfinished upload may be taken after 24 hours; claims renew every 2 hours and lapse after 6.
- **Added while simulating:** release when the drive is gone or the file is a Problem; a 4-hour missed renewal starts over; the winner is checked again just before sending; a started upload stays held while its claim is live.
- **Simulation** (`tools/claims_model.py`, a model and not the app; 3,000 random runs of 6 files): the old rules sent a file twice in 183 runs and never in 1,106; the new ones, none. With Google Drive not syncing: old 263 and 1,101, new 143 and none.
- **After review** (8 Dec, agreed): sending that fails 6 times (not Flickr's error codes or a 429) releases the claim and waits an hour, so another computer can take the file. A file that can't be read then is a Problem instead (a lost connection never is, or an outage would fill the card).
- **Rejected:** counting a deferred file as waiting to upload (needs screen changes); asking the user about every unfinished upload.

**161. A stopped Google Drive sync is noticed from the library list** (7 Dec 2026; the user asked to investigate and said "go"). Built 8 Dec. The rule is in `docs/plan/04-multiple-computers.md`, *Shared folder out of date*.
- **Why:** simulated with 100 files on both computers and one not syncing for a day, the claim rules alone sent all 100 twice; with this test, 4.
- **Rejected:** waiting for our own write to come back (the local folder always has it; the plan said this); computers confirming each other's heartbeats (a full stop looks like the other being off); reading Drive's logs or databases (undocumented, and they hold file names).
- **Wording** (8 Dec, approved): the banner says the other computer "has uploaded" (the upload may be hours old) and how to end the pause if it is gone for good; the status pill is short.
- **Limits:** noticed only after the other computer finishes an upload; a computer that dies before its history syncs can hold the other for 24 hours, unless it is forgotten.

**162. A file that can't be read holds up only itself** (8 Dec 2026; the user said "go"). The rule is in `docs/plan/13-uploading.md`, *A file that can't be read before its claim*.
- **Why:** any read error while fingerprinting left out the whole folder, so one bad file stopped every file after it, on every run, with nothing shown.
- **Also covers** a failed size and time check, which stalled a folder the same way.
- **Trade-off:** a file locked by another program, or an online-only file while offline, reaches Problems after about 30 minutes and needs **Retry**.
- **Rejected:** a Problem on the first failure (a passing lock would fill the card); keeping the count in the database (a new column for a rare case).

**163. The first check counts unreadable files too** (8 Dec 2026; the user said to do both fixes). The rule is in `docs/plan/13-uploading.md`, *A file that can't be read*.
- **Why:** after **Retry**, a file that still couldn't be opened waited unchecked with no message, and 200 such files filled every pass of the first check.
- **Changed from #162:** when 500 files are already being counted, a new one leaves its folder for that run instead of pushing another out, so counts aren't lost to churn.
- **Not copied to the first check:** the limit of 5 failures per folder, which would delay the files behind them.

**164. The tests can run several files at once** (8 Dec 2026; the user asked). `python tools/run_tests.py`, with `--slow` for the full suite.
- **Measured on this computer** (12 logical processors, 8 at once): quick tests 279 s to 45 to 65 s; the full suite about 15 minutes to under 8. Same tests, same results, over six quick runs and one full run.
- **One real wait trimmed:** stopping a dashboard took up to half a second. The tests shorten it (`server.POLL_S`); the app is unchanged.
- **Limit:** the full run can't be shorter than the footprint test, which took 465 s with the others running.
- **`CLAUDE.md`'s Testing section now names the runner** (the user agreed). The plain `unittest` command still works.
- **Not changed:** GitHub still runs the tests one at a time, since the runner has only been tried on this Windows computer.
- **Rejected:** a third-party runner (standard library only); shortening the soak or footprint tests (their length is the point); skipping work in the simulated Drive sync.

**165. GitHub uses the parallel runner, with one macOS job** (8 Dec 2026; the user agreed). This replaces the last point of #164 about GitHub.
- **Why:** a run took about 15 minutes, with macOS jobs waiting for a machine.
- **First result:** Linux halved to about 35 s, but Windows stayed at 5 to 6 minutes, so each job now lists the time per test file.
- **Windows uses the runner's own temporary folder (`D:`).** Every file had been slow there. In one run the test step fell from about 5 minutes to 47 s (Python 3.10) and 125 s (3.14).
- **macOS runs Python 3.14 only.** Windows and Linux still test 3.10, so a fault special to macOS with 3.10 would be missed.
- **Rejected:** skipping runs when only documents change, since some tests read the documents and the mockup.

**166. Step 9d-4 in four parts, and its choices** (8 Dec 2026; the user took recommendations 1, 2, 4 and 5 and asked for a file picker instead of 3).
- **Parts, with a review stop after each:** a) *seen by another computer*; b) the step 7 import; c) the Known drives card; d) restore from a backup.
- **1. Seen by another computer** waits up to 10 minutes, then fails only if another computer is running and has not seen this one; with none running it warns. Why: a rebuilt computer whose partner is off or gone could never finish step 3.
- **2. No Bring over list and no Use these settings?** (changed the same day: the user asked why computers would differ). Shared settings and Review decisions are meant to be the same everywhere, and the running app already takes them from the shared folder, so a choice would have no effect. Step 7 says so instead. The unused preview and part choices in `transfer.py` go in part b.
- **3. Choose another…** stays and opens the computer's own file window (part b). A file chosen outside `FlickrSync/export` is never deleted, as with `--import <file>`. **Rejected:** removing the button.
- **4. Restore from a backup** is in step 7, only before **Start upload now**, after 24 hours of silence from the old computer and a confirmation. It keeps this computer's Google Drive location, key and login, and removes the heartbeat this install wrote.
- **5. Dismiss** on a known drive is remembered on this computer only, at most 200, oldest dropped.

**167. Step 7 reads the library by itself, with no package import** (8 Dec 2026; the user's "go", then "drop it").
- **Why:** the app already takes the newest list in the shared folder, or reads Flickr, as soon as the account is connected, so #166's choices between them would have had no effect.
- **No package box and no file window** (replaces #166's part 3). Any computer that has read the library saves the list to the shared folder, so the box would rarely have appeared. The wording that pointed at step 7 (the Settings tab and step 10's note) changes to match.
- **Kept:** creating a package on Settings and `run.py --import`. Whether to remove them is a separate question.
- **Built:** `catalog.db` remembers where its list first came from, so step 7 can say it; the unused settings preview and part choices are out of `transfer.py`.
- **Rejected:** holding the automatic read until the user chooses; offering a package while the read runs.

**168. Faster code reviews** (8 Dec 2026; the user: "please do all four").
- **Why:** the reviewer can't run git, so it read every changed file whole to find the change.
- **A review pack** (`tools/review_pack.py`): the diff, each changed Python function in full, the changed plan text and decisions, and where changed names are used elsewhere. For 9d-4a and b it is about 100 KB, against about 300 KB of changed files.
- **Skipped:** what tests already enforce (the Flickr method names, the design rules, the document checks, the size budgets).
- **Depth follows risk:** full for uploading, matching, claims, sharing, storage and the server; light for screens, wording and tools.
- **Two reviewers at once** from 500 changed lines of code and tests, split by what they check. It finishes sooner and costs more.

**169. "Seen by another computer" only settles on fresh readings, and a failure stays** (8 Dec 2026; code review of 9d-4, the user said "fix").
- **Judged as of the last heartbeat read,** so a sleep or a stopped Drive can't turn the wait into a warning.
- **After a failure,** only the answer or a new **Test access** changes it. Before, shutting the other computer turned it into a warning and uploads were no longer held, with sync never proven.
- **A button pressed while the result is being worked out wins** (a short lock around replacing the result).

**170. The four nearly full documents are split** (8 Dec 2026; the user asked, all being at 90% of their limit or more). Text is moved, not rewritten.
- **Plan:** regular sharing, the new-computer package and the shared snapshot are in `plan/04b-sharing-between-computers.md`.
- **Mockup notes:** states not drawn are in `mockup/STATES.md`.
- **`CLAUDE.md`:** install, versions, technical constraints and testing are in `docs/ENGINEERING.md`, imported with `@`, so they still load in every session. The safety rules stay where they were.
- **Spec for other apps:** sections 11 to 13 are in `FOR-OTHER-APPS-LOCAL.md` (also under `spec/v1/`). The code that copies it to the shared folder joins the two back into the same document, so the spec version stays (nothing calls that code yet; see `KNOWN-ISSUES.md`).

**171. The Known drives card lists unplugged drives too** (8 Dec 2026; the user's choice).
- Plugged-in drives come first, with **Add**. The others say "Offered when the drive is connected". A folder gone from a connected drive says "Folder not found on this drive". Every row has **Dismiss**, and a pill after the folder and drive name: **Connected** (green) or **Disconnected** (amber), the existing pill.
- **Why:** the user can see what the other computers know without plugging each drive in. **Rejected:** listing only plugged-in drives, as the plan said.
- **Built (9d-4c):** `suggestions.py`. The card is an ordinary card with a bordered list, and the mockup changed to match (its tinted rows and blue edge weren't in `DESIGN.md`). A folder's first scan uses another computer's file list of the drive. Removing a folder now takes it out of this computer's shared list, which never happened before.

**172. Fixes from the code review of 9d-4c** (8 Dec 2026; the user said "fix").
- A folder's place on its drive is noted, so a new drive letter doesn't offer it again, and removing one doesn't remove another with a similar path.
- Files taken from another computer's list wait for the first scan before matching, only files this computer would upload are taken, and a folder holding no photos, videos or subfolders takes none.
- A locked shared file is read again, writes to our drive list are locked, macOS lists local volumes only, and the **Row note** is in the design system.
- **Not done:** making folders follow their drive (its own step; `KNOWN-ISSUES.md`).

**173. Restore from a backup in Setup step 7: the gaps filled** (8 Dec 2026; the user's "go").
- **Folders added before restoring are replaced,** and the confirmation says how many.
- **A forgotten computer comes back** when it is restored, since it is in use again.
- **The temporary install is tidied away:** its heartbeat, drive list and indexes, claims, Drive copies and local backups (which hold the login, and nothing would ever remove them). Its upload history and Review choices stay.
- **Start upload now is still needed.** Without this the restored database's uploads would have counted as a press.
- **Downloaded and checked before the restart,** and a heartbeat that can't be read counts as just seen.
- **Also:** the banner after a restore you asked for no longer calls the replaced files "damaged".
- **From the code review:** a slow download made the next start ignore the request; an install that had switched accounts was offered the box, which would have removed its real backups; and the page never reloaded. All fixed, and a failure at the restart now shows in step 7.

**174. `--add-folder` and `--drive-location` built** (8 Dec 2026; the user's "go").
- **No `FlickrSync` folder at the location: refused unless `--create`,** so a second computer can't make a second one before it has synced.
- **`--tags` added,** with `--once` only: uploads could otherwise start before tags are added, and FlickrSync never edits what is on Flickr.
- **The commands work on every system.** They run only while FlickrSync is closed and use the dashboard's own code.
- **A location that holds FlickrSync's data folder** (a home folder, say) is now refused, in the dashboard too: it was accepted, and FlickrSync would not have started again.
- **Dashboard wording naming the commands** (drawn on the *Linux with no screen* board, approved and built): on the Folders tab, Setup steps 1 and 3 and Settings, with **Browse…** off. Once a location is saved, step 3 shows the Settings wording (*To change it…*) without `--create`.
- **Folders inside FlickrSync's code or data folder are refused,** as the plan already said (it wasn't enforced).

**175. Fixes from the code review of #174** (8 Dec 2026; the user said "fix").
- **`--create` is refused on a computer set to *Adding another computer*,** and moving the location warns that other computers must use the same folder. A computer where neither was ever chosen can still create.
- **`--drive-location` can repair a bad saved location:** the databases are checked against the new one.
- **With no screen, step 3's second instruction names the command,** and Settings takes the no-screen answer with its own page, so **Browse…** is never briefly offered.
- **A folder name that isn't valid UTF-8 is refused in words,** and the own-folder rules compare folders, not text (capitals on macOS and Windows).

**176. Lessons condensed; two became testing rules** (8 Dec 2026; the user said "go"). `docs/lessons.md` was nearly at its 6 KB limit, so similar bullets are merged and three that need no reminder are dropped. The lessons about tests that can't fail and about checking GitHub after a push are now rules in `docs/ENGINEERING.md` (*Testing*), which loads every session; nothing told a session to read the lessons file.

**177. The GitHub run is checked at the start of the next session** (9 Dec 2026; the user, after noticing that "commit and push" waited about 5 minutes for the run). A push is reported as soon as it succeeds. The run of the last push is checked first thing in the next session, as `docs/STATUS.md` already says. The cost is that a failure on another system is noticed a session later. This changes the second rule added in #176.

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

