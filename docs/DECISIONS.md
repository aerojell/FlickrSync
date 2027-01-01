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

## Index of archived decisions (178 to 184)

In `docs/archive/DECISIONS-178-184.md`.

- #178 9e is built in two parts; 9e-1 is the pairing, `status` and file lookup
- #179 Fixes from the code review of 9e-1
- #180 9e-2 is built in two parts; 9e-2a is upload requests
- #181 Fixes from the code review of 9e-2a
- #182 9e-2b: the change feed is in memory, and a lookup of a never-seen file uses no network
- #183 9e-2b as built
- #184 Fixes from the code review of 9e-2b

## Index of archived decisions (185 to 216)

In `docs/archive/DECISIONS-185-216.md`.

- #185 9f part 1: HTTP end-to-end test.
- #186 Overview paths in Inter.
- #187 Notes on recent uploads.
- #188 Decisions 112 to 125 archived.
- #189 Header resources, the synced time and the Drive-space link.
- #190 Rule 9 names the shared spec file.
- #191 Version 1 is Windows only.
- #192 Folders tab after the screen check.
- #193 Review tab after the screen check.
- #194 Skipped tab after the screen check.
- #195 The Skipped tab's buttons never send what is already there.
- #196 A folder following its drive to a new letter waits for a later version.
- #197 Python 3.14 or newer is required.
- #198 The 5+ computers view and the dark theme wait for a later version.
- #199 Some real-service checks wait for a later version.
- #200 The Drive space check stays open.
- #201 Backups tab after the screen check.
- #202 Settings after the screen check.
- #203 Setup after the screen check.
- #204 Overview folders summary and the paused state after the screen check.
- #205 The upload level on this computer's card.
- #206 Fixes from the review of #204 and #205.
- #207 The app uploads the test set; the check tool only reads.
- #208 A renamed computer tags its next upload with the new name.
- #209 People data is proved on the wire, because a free account can't give its originals back.
- #210 Google Drive detection accepts a label cut short by a long address.
- #211 Matched files are fingerprinted afterwards, so a match is remembered by content.
- #212 Two clone-protection fixes from the safety review.
- #213 A data folder from another computer asks which this is.
- #214 Changing the Flickr account from Setup step 5.
- #215 `realcheck.py original` checks a hand-downloaded original.
- #216 Four faults in the moved-data-folder answers, found by the review of #212 to #214.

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

**261. Revisit the first limits with real data in a later version** (20 Dec 2026, local time; the user asked for it).
- **Decision:** a *Limits* item in `docs/NEXT-VERSION.md`: list every limit, measure it against the trial's real data, and keep, raise or lower it. **Why:** they were set before any real use. Safety rules 6 and 10 are not changed by this.
- **Also:** `DECISIONS.md` went over its 90,000-byte limit, so #178 to #184 moved word for word to `docs/archive/DECISIONS-178-184.md`, with an index here and in `tools/check_docs.py`.

**262. Video support with ffmpeg is planned for a later version** (20 Dec 2026, local time; the user asked for it, chose *required*, and confirmed the change to rule 7).
- **Found (read only, real library):** Flickr's preview of a video is its first frame (`url_q` from `flickr.people.getPhotos`, 3 calls); the same video scored 1.4 to 11.7 against it and different videos 47.6 or more; Flickr's date taken is the file's creation time in local time, a whole offset (4 h), and a whole-quarter-hour test cuts false same-day candidates by about 99 %; 25 of 34 videos are HEVC, which browsers on Windows play only with an extension; Flickr gives no duration.
- **Decision:** `docs/plan/23-video-support.md`: ffmpeg is **required** (a Setup step, uploads wait without it), one pinned LGPL build checked against its checksum; a date-offset rule and a first-frame comparison for videos; a video viewer on Review cards. **Why required:** the user's choice; HEVC playback and frame comparison both need a decoder.
- **Rule 7 changes only when this is built:** "Install for me" may also download that one build into the data folder. `CLAUDE.md` and `02-safety-guarantees.md` stay as they are until then. The comparison limit is sized from the whole library first.
- **Not done yet:** the mockup, the plan edits to `06`, `09`, `02`, `18`, `21`, and any code.

**263. A Restart button on the Review video player** (20 Dec 2026, local time; the user asked, and chose *play from the start* over retrying a failed conversion).
- **Decision:** while the player is open in a video card, a **Restart** button (existing secondary button, no new component or colour) jumps to 0:00 and plays again. It never converts again. Changed: `Review.dc.html`, `MOCKUP.md`, `plan/23-video-support.md`. **Why:** replaying a short clip to compare it needs one click instead of dragging the seek bar.
- **Not done:** the real dashboard (video support is not built, #262) and the published canvas copy.

**264. Review video card: Play and Restart side by side, no play mark, no retry button** (20 Dec 2026, local time; the user asked).
- **Decision:** the first frame is a plain picture; **Play** (then **Close player**, or **Cancel** while a copy is made) and **Restart** sit next to each other. Restart is hidden while converting and after a failure. **No Retry conversion button:** ffmpeg fails the same way on the same file, and the error offers **Open in File Explorer**; Play can still be pressed again. Changed: `Review.dc.html` (also a new idle example, IMG_2208), `MOCKUP.md`, `plan/23-video-support.md`; this replaces where #263 put the button.

**265. Review video card: Play and Restart at the bottom of the player window; Close player stays top right** (20 Dec 2026, local time; the user corrected #264).
- **Decision:** the buttons move from beside the text to a row under the player window (also under the first frame before it is opened). **Close player** (or **Cancel**, or **Open in File Explorer**) stays at the top right of the row. Everything else in #264 stands (plain first frame, no retry button). Changed: `Review.dc.html`, `MOCKUP.md`, `plan/23-video-support.md`.

**266. Review video card: the top-right button is always there** (20 Dec 2026, local time; the user chose it over leaving it off).
- **Decision:** before the player is opened, **Close player** shows greyed out (the existing disabled style, opacity 0.5), so the top-right position never changes. No new component or colour. Changed: `Review.dc.html` (IMG_2208), `MOCKUP.md`, `plan/23-video-support.md`.

**267. Video support is approved and being built; the ffmpeg choices** (20 Dec 2026, local time; the user said "go with the build", then "go with your recommendations").
- **Decided:** (1) **source:** BtbN FFmpeg-Builds, the month-end release `autobuild-2026-11-30-12-45`, the LGPL Windows `n8.1.3` zip, pinned by size and SHA-256 in code; (2) **playable copies:** H.264 made with `libopenh264`, because an LGPL build has no libx264 (found by reading the build's configuration text; to be confirmed by running it once); (3) **size:** keep only `ffmpeg.exe` (about 134 MB) and `LICENSE.txt`, remove the 171 MB zip after the check. **Rejected:** re-hosting the zip in FlickrSync's own release (an LGPL source-offer duty); a GPL build (changes the licence); a daily build (removed after about two weeks).
- **Built:** the date rule (a whole number of quarter-hours, give or take 2 s, at most 26 h: `flickrcommon/match.py`, tested with the measured 4 h, 4 h 1 s and 0 offsets). **Plan:** `03`, `06` (no new column), `09` (Setup step 3 *Video support*, 12 steps), `16`, `18`, `21` and the step numbers in `04`, `04b`, `08`, `20`; `23` updated.
- **Not done:** rule 7 in `CLAUDE.md` and `02` (changes with the download), the download and Setup step, the frame comparison, the viewer, the measuring of all 34 videos (needs ffmpeg run once; the permission check refused a first run).

**268. Safety rule 7 widens to a second fixed button, Download ffmpeg** (20 Dec 2026, local time; the user confirmed it explicitly after asking why the rule matters).
- **Decision:** rule 7 becomes two fixed, input-free buttons: **Install for me** (venv + `pillow` and `pillow-heif`, unchanged) and **Download ffmpeg** (the one pinned build into `<data>/ffmpeg/`, SHA-256 checked before use, a mismatch deletes it and nothing is run). ffmpeg runs only with paths from the database, never writes next to a photo or video, with a time limit and no network. **Rejected:** one "Install for me" that also downloads ffmpeg (the mockup and `09` already have a separate step 3; two buttons are simpler to test); a configurable address (it would let a request choose what is downloaded and run). **Note (code review, 20 Dec):** GitHub may redirect the one pinned address to its own file host; this is allowed because the SHA-256 and size are checked before anything is unpacked or run.
- **When it takes effect:** the wording in `CLAUDE.md` and `02-safety-guarantees.md` and the safety test change in the same commit as the download code, not before (`plan/23`, section 2). Until then the old rule 7 is the one enforced.

**269. Limits review: inventory first, then measure by family** (20 Dec 2026, local time; the user asked for it and said yes to the plan).
- **Decision:** `docs/LIMITS.md` lists every numeric limit in the code (value, where, why set, verdict) in seven families. Step 1, the inventory, is done. Step 2 measures the limits that affect behaviour against the real data (read only: `state.db`, `catalog.db`, the log, the backups folder, the shared Drive folder) and, where the trial is too small, works out a modelled worst case from the library's real size. Step 3 recommends keep, raise or lower per family and changes code only after the user agrees, each with a decision. **Not changed:** safety rule 6 (2,500 calls/hour) and rule 10 (7-day package), without the explicit confirmation CLAUDE.md asks for.
- **First finding:** `catalog.db` is 45.6 MB on the real library; the size-budget test allows 35 MB.

**270. Setup step 3 mockup text matches the pin** (22 Dec 2026, local time; a correction, not a new choice). The mockup (`Setup`, `SetupFirst`, `MOCKUP.md`, published canvas) said 83 MB, ffmpeg 9.1 and **Install for me**; the pinned build is 170 MB, n8.1.3, with the button **Download ffmpeg** (#268). Step 2's **Install for me** (pillow) is unchanged. The step 3 screen check in light and dark is still to be done by the user.

**271. `main` holds only released code; video support moves to a branch** (23 Dec 2026, local time; the user chose this over pausing only videos).
- **Why:** the README has users install and update from `main`. The unreleased Setup step 3 was a required step, so a computer without ffmpeg stopped uploading everything, photos too. Nothing on `main` used ffmpeg yet, and 1.0.0 uploads videos without it.
- **Decision:** one new commit puts `flickrsync/`, `flickrcommon/` and `tests/` back to 1.0.0 (history is not rewritten); the video code is on `video-support`. The video plan and mockup stay on `main`. A test checks that photos upload on a computer without ffmpeg, and `CLAUDE.md` gets the rule.
- **A copy that had updated:** `git pull` and restart. The database format never changed; a downloaded `ffmpeg` folder is ignored.
- **Merging back:** the branch records the removing commit as already merged (`ours`), so a later merge into `main` brings the video code back.
- **Rejected:** keeping it on `main` and holding only videos without ffmpeg (unfinished code would still reach users, and videos would still be worse off than in 1.0.0).

**272. MIT license** (23 Dec 2026, local time; the user's choice).
- **Decision:** `LICENSE` (MIT) covers FlickrSync's own code; README says what it doesn't cover. The bundled fonts stay under the SIL Open Font License.
- **Why:** anyone may use, change and share the code, with the user's copyright notice kept and no warranty.
- **Rejected:** GPL-3.0 (requires shared changed versions to stay open), and no license (others get no clear right to use the code).
- **Note:** if FlickrSync is ever shipped as an installer that includes `pillow-heif` or ffmpeg, check their licenses first, because `pillow-heif`'s ready-made packages are GPLv2.

**273. The user's pause is kept over restarts** (24 Dec 2026, local time).
- **Found:** the pause was held in memory, so any restart resumed. On 20 Dec a restart ended it and `IMG_9163.PNG` was sent and uploaded.
- **Decision:** `pause.json` in the data folder, removed only by **Resume uploads**; if it is there but can't be read, uploads stay paused. It is in no backup, so a restore leaves it, and the database format doesn't change.
- **Rejected:** the `state` table (a restored backup would bring back an old pause or lose the current one).

**274. One file is not retried for ever** (24 Dec 2026, local time; #256 had left this for later).
- **Decision:** size and time unreadable after the claim, drive present: a Problem after 12 tries in a row (about an hour), claim released. Sends never confirmed: after 6, an interrupted Problem with **It's on Flickr** and **Upload again**, only after the library check finds nothing. Such a Problem counts as a copy, so a second identical file (or HEIC/JPG twin) isn't sent.
- **Why 6:** of 364 files in the upload history only one lost answers, four times, then succeeded. **12** has no data behind it: none was seen.
- **Counts** are in the `state` table, so they survive a restart. Another computer counts for itself after the 24-hour hold; changing that would change the shared format.
- **Rejected:** a limit of 3 (would have stopped the one file that then succeeded).

**275. One branch for each known issue** (23 Dec 2026, local time; the user asked).
- **Decision:** a fix for an item in the known-issues lists gets its own branch from `main`, one item per branch.
- **Why:** each fix can then be reviewed, released or held back on its own.

**276. Decisions 185 to 216 archived** (24 Dec 2026, local time; the user said "go").
- **Decision:** moved word for word to `docs/archive/DECISIONS-185-216.md`, with an index here and in `tools/check_docs.py`. `DECISIONS.md` was about to pass its 90,000-byte limit.

**277. The bytes sent are checked against the fingerprint** (24 Dec 2026, local time; the user said "build the fix").
- **Found (safety review, 12 Dec):** the fingerprint is taken before the claim wait, and the last check before the upload looked only at size and time in whole seconds. Other content under the same size and time went out with the old `flickrsync:sha1` tag, which rule 1 means can't be corrected. A wrong fingerprint from another app did the same.
- **Decision:** the original's bytes are fingerprinted as they are sent, and the last piece (up to 64 KB) goes out only if they match; otherwise the connection is closed, so Flickr never has a complete upload. A HEIC is read once into memory (the largest here is 5.9 MB), checked, then converted from those bytes. The type, date and dimensions are read again just before and compared with those the duplicate check used.
- **On a mismatch:** a "failed" history line if one was started, the claim let go, and the file checked again from the beginning, without another app's fingerprint. After 3 in a row it is a Problem.
- **The limit of 3 has no data behind it:** no mismatch has been recorded. The user wants it looked at again for a later version (`NEXT-VERSION.md`). The count is in memory, so a restart starts it again.
- **Rejected:** fingerprinting the file once more before sending (a third full read, and a gap would remain).

**278. Finished fixes are collected on a release branch** (24 Dec 2026, local time; the user said "go").
- **Decision:** `release-1.0.1`, made from `main`, takes each finished fix branch by a merge. The full tests, the code review and the try in the running app are done there. `main` gets it only at the release (#271 stays), and the version number changes then.
- **Why:** the fixes are tested together, and there is one current status page. #275 stays: each fix still has its own branch first.

**279. Fixes from the review of #273, #274 and #277** (24 Dec 2026, local time; the user said "fix what the reviewers find").
- **Copies left behind:** a file skipped as a local copy was never looked at again if the other file was then edited, deleted or found to have other content before it was sent, so that photo never reached Flickr. Now the copy is checked again from the beginning. If the other file had been sent and Flickr never confirmed it, the copy becomes the same kind of Problem (**It's on Flickr**, **Upload again**), because sending it by itself could make a duplicate (rule 8). A copy of an uploaded file stays skipped.
- **Retry after a third mismatch** reads the file afresh: the fingerprint and details known to be wrong are cleared. Any Problem clears the count of mismatches.
- **A file emptied just before it is opened** counts as a mismatch. The header to be rewritten is read twice and must come out the same, because the fingerprint doesn't cover the read it is worked out from.
- **Not changed:** a copy isn't tried because the other file became an ordinary Problem; that could send a JPG in place of its HEIC. It is a known issue.
**280. Claude's "never" commands are enforced, not only written down** (24 Dec 2026, local time; the user asked).
- **Decision:** `.claude/settings.json` gets deny rules and a PreToolUse hook (`tools/hook_never.py`, run with `py -3.14`, blocking if it fails) for Bash, PowerShell and Monitor. It refuses deleting files or folders (anywhere, scratch files too), force push and deleting on the remote, discarding work or rewriting history, and skipping or changing the commit check (also moving, renaming or `chmod` on anything in `.githooks`; editing it or `tools/check_secrets.py` asks first); the refusal says why and hands the command to the user. Editing the settings or the hook asks first. `commit --amend` and `rebase` stay allowed. The *Before any commit* section moved word for word from `CLAUDE.md` to `docs/ENGINEERING.md` to make room.
- **Why:** `CLAUDE.md` is only guidance. Deny rules match the usual form of a command only, so the hook reads command positions; a message that merely mentions a command passes.
- **Limits:** not a security boundary: deletes inside scripts, commands built from variables, Git aliases, overwriting a file and MCP tools get through. Branches without these files aren't protected until `main` is merged into them.
- **Rejected:** deny rules alone (easy to get round, and they can't say why); searching the whole command text (it blocks commit messages).

**281. `main` is protected on GitHub** (24 Dec 2026, local time; the user created it).
- **Decision:** the ruleset **Protect main**: active, on the default branch, empty bypass list, blocking deletion and force pushes. Read back with `gh api`; no test force push or deletion.
- **Why:** #280 stops Claude on this computer only, and not through every route; GitHub refuses them from any computer or tool.
- **Rejected:** requiring a pull request or passing checks (releases and fixes are pushed directly to `main`).

**282. The adopted-list test stops the engine** (24 Dec 2026, local time; the user said "yes").
- **Decision:** `tests/test_people.py` stops the engine before it replaces `adopt` and reads `settings.json`. No app code changed.
- **Why:** the engine runs the same job, so it could rewrite the file during the read; Windows then raises `PermissionError`.
- **Rejected:** retrying the read (it would leave two writers in the test).

**283. Two faults in the fix for copies** (24 Dec 2026, local time; the user said "yes").
- **Found (second review of #279):** a copy kept its link to a file whose content was already on Flickr, so two later changes to that file released the copy to be sent; and a file waiting to be checked (what **Retry** makes it) was left out, so its copy could stay skipped for good.
- **Decision:** the link is removed when a file whose content is on Flickr changes or goes, and the copy stays skipped; a file waiting to be checked counts as never sent. After the review, a copy that has lost its link counts as on Flickr itself, so its own copies are not released.
- **Rejected:** removing the link at upload time (the Skipped tab would stop naming the other file while it is still the same).

**284. Claude reads the screen itself when it can** (24 Dec 2026, local time; the user asked for it in `CLAUDE.md`).
- **Decision:** before a STOP, Claude reads the running app's status and cards with GET requests only, besides the folder, log and database; the STOP then only asks the user to say done. Written in `docs/STEPS-RULES.md`, which `CLAUDE.md` imports.
- **Why:** pasting what Claude can read is wasted work.
- **Rejected:** adding it to `CLAUDE.md` itself (it is at its size limit).

**285. Steps highlight when the computer must be plugged in** (26 Dec 2026, local time; the user asked for it in `CLAUDE.md`).
- **Decision:** a step that needs mains power gets a bold **Plug in:** line, in the message before it and in its own. Written in `docs/STEPS-RULES.md`, which `CLAUDE.md` imports.
- **Why:** in trial step 13 the computer was on battery, so the copies were not checked. The trial file's "Keep the computer plugged in" line at the top was easy to miss.
- **Rejected:** adding it to `CLAUDE.md` itself (it is at its size limit).

**286. Claude keeps the time in steps** (26 Dec 2026, local time; the user asked for it to be documented).
- **Decision:** a step with a wait says what to press, then stops for "pressed"; Claude runs a background timer, checks the result and says when the wait is over. Older steps files are reworded (the 1.0.1 trial's steps 17, 19, 20, 21 and 23). Written in `docs/STEPS-RULES.md`, which `CLAUDE.md` imports.
- **Why:** so the user doesn't have to watch the clock.
- **Rejected:** adding it to `CLAUDE.md` itself (it is at its size limit).

**287. A running timer gives updates every 30 seconds** (26 Dec 2026, local time; the user asked for it to be documented).
- **Decision:** while Claude keeps the time for a step, it says how long is left every 30 seconds. Written in `docs/STEPS-RULES.md`, which `CLAUDE.md` imports.
- **Why:** the user wants to see that the timer is running and how long is left.
- **Cost:** each update is one more turn of the session (about 24 in a 12-minute wait).

**288. The checks we rely on are written into the skills** (27 Dec 2026, local time; the user approved the wording).
- **Decision:** `/start-step` and `/fix-bug` start from a clean `git status`, check that the item isn't already built or decided, list what relied on a changed rule, prove each new test can fail, run the code reviewer and show its findings before fixing, and show the diff before asking to commit. `/fix-bug` also reproduces the bug first and reads the app's real state. `/pickup` names unmerged branches, reads the real state and checks its proposed next action.
- **One branch per item** now covers every step and bug, not only known issues (extends #275). Work already started stays on its branch, and a bug only in unreleased code is fixed on a branch from that code's branch.
- **A step with no code change** skips the test proof and the reviewer.
- **Why:** so the checks happen every time.
- **Rejected:** adding them to `CLAUDE.md` (it is at its size limit). `/add-feature` is unchanged.

**289. The release steps work for every version** (27 Dec 2026, local time; the user said "yes" to the draft).
- **Decision:** `docs/steps/RELEASE.md` is the steps for any version, with the version and folders filled in once at the top. Checks come first: scope and known issues, what writes, reads and calls each change, the trial, the database format and restarts. The release branch passes on GitHub before `main` moves to that same commit, from a separate release folder. It also covers the other computer, the other branches and going back.
- **The 1.0.0 steps** moved word for word to `docs/archive/RELEASE-STEPS-1.0.0.md`; step numbers in #257 and #260 mean that file.
- **Why:** people update from `main`, so a push there is live before its run finishes.
- **Rejected:** pushing `main` first and then waiting for the run; doing the release work in the real app's code folder.

**290. Less loads in every session** (27 Dec 2026, local time; the user said "yes" to the plan).
- **Decision:** `docs/ENGINEERING.md` is no longer imported. Its private-data check and the GitHub run check are in `CLAUDE.md`; the rest is in `.claude/rules/code.md`, with its font and busy demo rules in `.claude/rules/ui.md`. The UI review bullet and the design rules in *Read first* stay in `CLAUDE.md`: in a test in a new session, a screen question only searched, so `ui.md` never loaded. Both load only when a matching file is read, written or edited. Text moved word for word, apart from two sentences that named the import. `docs/STEPS-RULES.md` stays imported, so it applies to steps asked for in chat.
- **Check:** `tools/check_docs.py` counts imports, and any rule file with no paths, towards `CLAUDE.md`'s limit, now 15,500; `code.md` 4,000, `ui.md` 2,000.
- **Why:** an `@` import loads every time, so the #236 split saved nothing.
- **Risk:** searching or a shell edit doesn't load a rule, and summarizing can drop it; `CLAUDE.md` says to read the rule before planning.
- **Rejected:** a plain pointer for the steps rules (relies on Claude following it); skills for the moved rules (they apply without one).

**291. Release tags are protected and Dependabot alerts are on** (28 Dec 2026, local time; the user said yes on 27 Dec and did the steps).
- **Decision:** a tag ruleset `Protect release tags` on `v*`: active, empty bypass list, no updates, deletions or force pushes; creating a tag stays allowed. Dependency graph and Dependabot alerts are on; security and version updates are off. Read back from GitHub the same day: no alerts.
- **Why:** a released version's tag can't be moved or removed, and a known flaw in something the repository lists is reported.
- **Limit:** GitHub lists only the two actions in the test workflow. It doesn't see `pillow`, `pillow-heif` or ffmpeg.
- **Rejected:** automatic update pull requests (changes are reviewed and released by hand).

**292. A lost answer says what connection it was on** (28 Dec 2026, local time; the user said "yes").
- **Found (1.0.1 trial):** one test photo lost Flickr's answer twice, and nothing recorded could say why. A reused idle connection that had been closed is the likely cause, not proven.
- **Decision:** one warning in `flickrsync.log` for each lost answer (PLAN.md -> *Uploading*), with no file name, path, error text or key.
- **Rejected:** changing how connections are reused before the cause is seen; logging the error's message.

**293. Uploads never go over an idle connection** (28 Dec 2026, local time; the user said "yes").
- **Found (1.0.1 trial, step 21):** the log line of #292 showed an upload sent on a connection idle for 1,280 s and failing at once. FlickrSync took it for a lost answer, because every byte had been handed over. Two earlier losses in the trial very likely had the same cause.
- **Decision:** a request whose body can't be sent again (an upload) always opens a new connection and closes it afterwards. Other requests still reuse theirs.
- **Cost:** one connection setup per upload, not measured.
- **Rejected:** reusing only a connection idle for a short time (how long Flickr keeps one open isn't known, so the limit would be a guess); sending a failed upload again at once (it could upload twice).

## 294. A STOP never asks for a word Claude Code reads as a command (30 Dec 2026)

- **Decision:** a step asks for "closed" or "done", never `quit`, `exit` or another command word; `RELEASE.md` steps 11 and 21 now ask for "closed".
- **Why:** typing "quit" as asked closed Claude Code.

## 295. A lookup that leaves items out never ends as "not on Flickr" (30 Dec 2026)

- **Decision:** `CANDIDATE_LIMIT` is 250 (was 40), per kind of hit (fingerprint, name and date together, name, date), and the combined list is not trimmed. If a lookup had more hits than that and no candidate looked similar, the file goes to Review (or is skipped with the *skip* setting), with 10 candidates shown. When a lookup left items out, the card says *Too many photos on Flickr share this name or date to check them all.* (approved in the mockup). Files already in Review are checked once more.
- **Why:** name hits came before date hits, so 40 items sharing a name could push out the real match and upload a duplicate. Reproduced in a test. The largest real name group is 68, and up to 171 videos fall within 26 h of one another.
- **Rejected:** only raising the number (the same fault returns in a larger library); no limit at all.
- **Accepted:** a certain skip can still come from a lookup that left items out (the "exactly one" rules); it never uploads, and it was the same at 40.

## 296. The restore copy case waits until after the release (31 Dec 2026)

- **Decision:** the case (after a database restore, a file uploaded and then edited since the backup could release its copy) is not checked or fixed before 1.0.1. At `docs/steps/RELEASE.md` step 2 it is listed as **defer**.
- **Why:** the user's choice.
- **Risk:** only the library list then stands against a second upload of such a copy.

## 297. Release step 1 reuses a release folder that is there (31 Dec 2026)

- **Decision:** step 1 of `docs/steps/RELEASE.md` adds a release folder only if no folder has the branch yet.
- **Why:** git refuses a second folder for one branch, and `release-1.0.1` already has one.

## 298. The "too many to check" message is made more prominent in a later version (31 Dec 2026)

- **Decision:** the Review card of #295 ships in 1.0.1 as it is; making its message more prominent is listed in `NEXT-VERSION.md`.
- **Why:** the user's choice after trying it.

## 299. The retry limits are tried in the app later (31 Dec 2026)

- **Decision:** 1.0.1 is released with the retry limits (#274) covered by tests only; trying them in a running app is listed in `NEXT-VERSION.md`.
- **Why:** the user's choice.

## 300. Version 1.0.1 (31 Dec 2026)

- **Decision:** release 1.0.1 with the fixes of #273, #274, #277, #279, #283, #292, #293 and #295; the other known issues are deferred or are known limits (`docs/releases/1.0.1.md`, step 2).
- **Why:** they close a possible duplicate upload and endless retries found after 1.0.0.

## 301. A sample of every old database format, upgraded in the tests (31 Dec 2026)

- **Decision:** `tests/old_databases/` holds one sample per format (`state.db` 1 to 9, `catalog.db` 1 and 2), made from the code in git that wrote it, with made-up rows. `tests/test_old_databases.py` upgrades each to the current format and checks the structure against a new database, every row, and that the backup is asked for first. It also fails if the structure changes without a new format number, or a format has no sample. `tools/sample_database.py` writes the next one.
- **Why:** the real upgrade steps had no test on an old database (#252). All of them passed; no app code changed.
- **As text (`.sql`), not `.db`:** the commit check blocks database files, and text shows in a diff.
- **Found:** the structure changed twice without a new number. The `totals` table was added to format 1 on the day it was first written (21 Nov), and `peer_claims` to format 5 (24 Nov). The second is harmless, because format 7 makes that table again; both kinds of format 5 have a sample.
- **Not fixed:** a database made by the very first version of 21 Nov, before `totals`, upgrades without that table. It has no sample.
- **Rejected:** copies of real databases (they hold private names and paths).

## 302. The screen says why it is waiting (31 Dec 2026)

- **Decision:** *Running · idle* is never shown. The status says what is happening or waited for: files being checked (*120 of 4,000*), checking held until mains power, files being prepared, the claim wait (#222), the hour's Flickr calls, another try, a new folder being read, an unplugged drive, Review, problems, or *up to date*. *Ready: press Start upload now* shows only once every file is checked. All wordings and their order: `docs/mockup/WaitingWhy.dc.html`.
- **Finish time, for this computer:** a date only with enough history **and** an hour or more of uploading left. With less than an hour left, the uploading time; without enough history, the files left.
- **Why:** three messages misled the user (#250, #254): *idle* while work was waiting, *Ready* with nothing checked, and a date days away for 2 files that took seconds.
- **The hour, from real data:** the biggest upload day so far (299 files, 1.9 GB) took about 16 minutes, so an hour covers every batch found, nearly four times over.
- **Also:** the estimate card's Review count is the live total; an upload-once folder's time left follows the same rule, so the two never disagree; problem files are named rather than called *up to date*.
- **Rejected for now:** the same for the other computers' cards. Their heartbeat holds only a date, so it needs a new version of the shared format.
- **Known:** the total counts every file FlickrSync knows, not just the new ones, so it is the same after a restart.
- **After the code review (1 Jan 2027):** an upload limit, a rejected login or a secure connection asked for by Flickr is *Paused:* with the reason, also in the local API; *Ready* waits for a new folder's first read; an upload with no answer is *checking whether 1 file arrived on Flickr*; pictures that don't load are named, with the next try. The lookup of files waiting for another try reads only those files: before, 300,000 files on an unplugged drive took about 0.24 seconds each time (measured on a made-up database).
- **Not in `main` until the next release** (#271).

## 303. Lessons are read at pickup, and a repeated one becomes a rule (1 Jan 2027)

- **Decision:** `/pickup` reads `docs/lessons.md` in full and names the lessons that bear on the next action, and any cause there twice that is not a rule yet. The top of `docs/lessons.md` says what to do with a repeated cause, because `/wrapup` is a personal skill outside the repository.
- **Why:** nothing told a session to read the file (#176), so a lesson only helped once someone turned it into a rule.
- **Repeated causes looked for, in the file and the archive:** document size limits (already a hook), tests that can't fail and reading the app's real state (already in the skills), and the 2-minute wait after changing a file (26 and 28 Dec), which is now in `docs/STEPS-RULES.md`.
- **Cost:** about 6 KB more read at each `/pickup`, not in every session.
- **Number 302** is on the `status-says-why` branch.

## 304. What loads in every session may be up to 16,500 bytes (1 Jan 2027)

- **Decision:** the limit for `CLAUDE.md` with everything it imports goes from 15,500 to 16,500 bytes (`tools/check_docs.py`). The user chose it.
- **Measured:** 15,279 bytes load now: how the user likes to work 4.4 KB, safety rules 4.3 KB, the rules for the user's own steps 3.4 KB, what to read first 1.5 KB, the rest 1.7 KB. That left 221 bytes, less than one rule; 16,500 leaves room for about four.
- **Why not the playbook's 6 KB:** the safety rules and the steps rules alone are more than that, and both must apply in every session.
- **Rejected:** keeping 15,500 (each new rule would need another moved out); about 12 KB by loading the steps rules only when a steps file is opened (they would be missed when steps are asked for in chat, #290).
- **Extends** #290. When it is full again, first look for a rule that only some tasks need and move it, word for word, to `.claude/rules/` or a skill.
