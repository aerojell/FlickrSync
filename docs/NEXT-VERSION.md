# Next version: ideas and parked items

Things that are **not** in the current build order (`docs/plan/22-build-order.md`) but may be worth doing later. Nothing here is agreed. An item moves into the plan only after the user approves it, and then it gets a `DECISIONS.md` entry. Delete an item when it is built or rejected.

Each item: what, why, cost or catch, and where it came from.

## Folders and drives

- **A folder follows its drive to a new letter or mount point** (today it shows Offline until it is removed and added again; `KNOWN-ISSUES.md`).
  - Catch: needs its own plan; Browse can also add the same folder twice under the new letter.
  - Left out of version 1 on 11 Dec 2026 (decision #196). **Moved into version 1 on 18 Dec 2026 (decision #239);** kept here until it is built.
- **A scan-progress pill on every folder row** (asked 19 Dec 2026, on every folder, watched and upload once). Today a row says "uploading" while the app is paused and still checking files against Flickr, so it is unclear whether to wait.
  - States: **Scanning for files…**, **Checking against Flickr… (25 of 339 checked)**, **Scan complete** (stays until the first upload, or fades after a day: to decide).
  - Needs: the mockup first (a new pill on the **Style guide** screen only if no existing pill fits), `DESIGN.md`, a plan section and one `DECISIONS.md` entry, then code after your "go".

## History

- **A permanent record of all files FlickrSync has seen:** every file, whatever happened to it, kept after it is deleted, moved or its folder is removed. Today the file list holds only files that exist in added folders; the Skipped log and the upload history are what stay.
  - Catch: needs a size limit and a clean-up rule in the plan before it is built, probably a database migration, and a decision on whether it is shared between computers and how it is shown (mockup first). Asked for by the user, 12 Dec 2026.

## Real-service checks left out of version 1 (decision #199)

- Parallel uploads (2 to 4): how much they help and whether Flickr pushes back. Compressed replies from Flickr.
- A file added in the same second as a scan, exFAT folder times, and moving or deleting a file while it uploads.
- The macOS and Linux items. Detail for all of these is in `REAL-SERVICE-CHECKS.md`.

## Checks left out of version 1 (decision #253, 19 Dec 2026)

Neither can cause a duplicate upload or send people data. Deferred by the user on 19 Dec 2026: the first two as the real-service checks, the rest as the screen checks (step 3 of the first release draft).

- **Drive's old versions** (whether Drive keeps replaced files and counts them toward storage; `REAL-SERVICE-CHECKS.md`, 11 Dec observations): needs days of watching Storage on the test account (0.28 GB), then `versions --cleanup`. Effect if wrong: the Drive storage figure on Backups could be low.
- **Start at login after a real Windows sign-out** (the `.vbs` was run for real, but not from the Startup folder). Effect if wrong: FlickrSync doesn't start by itself after a sign-out; you start it by hand. The README says it's untested.
- **#228:** **Open full size** on HEIC and TIFF not yet seen; the review fixes were not reviewed again. Effect: only the Review screen.
- **By hand:** the new-computer banner's buttons, Setup after **This is a new computer**, step 5 with a real account.
- **By eye:** Overview folders line; Skipped scroll; Folders Edit tags; Review bulk questions; Backups red warning; Setup restore box and final check; Settings tables.
- **Kept in version 1:** Drive free space on the real Drive (`G:`), because it is quick and the real account is now set up (#200).
- **Try the retry limits in a running app** (asked 31 Dec 2026, at the 1.0.1 release; only automated tests cover them): 12 tries for a file whose size and time can't be read, and 6 lost answers (#274). Takes about an hour, or a real lost answer.

## Duplicate detection

- **A better way to compare videos** (asked 19 Dec 2026). Videos are matched by file name, date within 26 hours and compatible dimensions, and only when there is exactly one candidate (`plan/03-duplicate-detection.md`, *Video*). There is no picture to compare, so a video with several look-alike candidates goes to Review and the user has to play each one by hand.
  - Seen on the real folder (19 Dec 2026, 339 files): 6 videos (`IMG_9241` to `IMG_9246`, 7 to 85 MB) went to Review as *Several candidates*, each with the same 4 Flickr videos, and the three videos of section G (`IMG_9307`, `IMG_9309`, `IMG_9310`) had to be played and compared by hand too.
  - Ideas to look at: compare a frame from the video the way photos are compared (the small copy Flickr serves for a video's preview against a frame from the local file); compare duration, and frame size and rate, as well as date and name; show the video's preview and length in Review next to the local file's (today a video can't be opened from Review, only played in File Explorer). Decide from measured data on the real library: how often each signal tells two videos apart.
  - Catch: a frame needs a video decoder, and the app uses only the standard library plus `pillow` and `pillow-heif` (`.claude/rules/code.md`), so this may need a new optional dependency or reading the container's header by hand. It would also have to keep the safety rule that an uncertain match is never uploaded on its own. Needs a plan section and a `DECISIONS.md` entry first.
  - Came from: the user, 19 Dec 2026.
  - **Planned 20 Dec 2026 (decision #262):** `docs/plan/23-video-support.md` (ffmpeg required, a date-offset rule, a frame comparison and a video viewer in Review). Measured on the real library; the mockup and the user's approval come before any code.
- **Match brightness and contrast before comparing pictures** (decision #231). Today the score is the raw mean grey difference, so an edited copy that keeps its file name and pixel size scores as a different picture and uploads again (the accepted risk of #228). Measured 17 Dec on the test account (6 photos: JPG, HEIC, PNG): ordinary changes (black and white, tint, sharpen, blur, vignette, JPEG recompressed) scored 0.2 to 7.2; brightness or contrast changed by 10% scored up to 15; by 25%, up to 59; a zoom of 1% (same size) scored 6 to 22. The score also varies by photo (the same 10% brightening gave 2.2 on one and 14.5 on another).
  - Idea: match the two small grey pictures' brightness and contrast before scoring, and re-measure on the same files (same-picture scores, different photos, the near-identical shots at 5.8 to 6.3, and the edits above).
  - Catch: a different photo that looks alike gets closer, so the limit of 12 must be sized again from real data; a zoom or crop needs a different method. Only matters for a file that keeps its name and size but loses its date taken (an export normally keeps it).
  - Wanted by the user, 17 Dec 2026. Nothing is changed in the app.
- **Read the date taken from PNG files** (asked 19 Dec 2026). Today the local database holds no taken date for the PNGs checked (`IMG_9162.PNG`, `IMG_9250.PNG`), yet Flickr shows one.
  - Idea: read a PNG's `eXIf` chunk and its `Creation Time` text; skip `tIME` (it can be the edit time, not the capture time).
  - Catch: the taken date is a matching clue, so this changes match scores and what goes to Review. First count how many PNGs on the drive carry a date and from which field, then re-measure the matching on the same files. Many PNGs (screenshots) carry none. Nothing is changed in the app; the code that reads the date was not read yet.
- **An *Open on this computer* button for videos on Review** (asked 19 Dec 2026). Today a video row shows only a "Video" placeholder and no way to play the local file (`_picture` in `flickrsync/review.py` skips videos), so comparing it with the Flickr video means finding it in File Explorer.
  - Idea: a button that opens the local file in the default player, read-only.
  - Catch: it opens something outside the app, so it needs a mockup, a `DESIGN.md` look, a plan section, a safety check (the path must be a file FlickrSync indexed, still unchanged, never taken from the request) and one `DECISIONS.md` entry first. No code until you say go.

## What goes to Flickr

- **An option to strip the location (GPS) from the uploaded copy.** Today a photo's own location goes to Flickr with it (seen on three private HEIC uploads, 18 Dec 2026). Only face regions and names are removed (the *Remove people tags* setting).
  - Why not now: the user wants to keep it (to sort the photos by place on Flickr later); the photos are private.
  - Catch: a setting (off by default), a UI change so mockup first, and it must be done on the in-memory copy only, never on the original file.

## Dashboard

- **Two short display slips after files are decided in Review** (found 19 Dec 2026): the status bar says *Running · idle* while files are prepared, and the estimate card's "files waiting for you in Review" line lags up to 5 minutes. Ideas: show *Running · preparing N files*; ask for a new estimate after a Review decision. Detail: `KNOWN-ISSUES-DETAIL.md`. Left out of version 1 (decision #254). **Built 31 Dec 2026 (#302);** kept here until it is released.

- **Show that files are still being checked against Flickr.** The top of the dashboard says "Ready: press Start upload now" while no file has been checked yet, and nothing says checking is held on battery. Show the progress ("Checking 120 of 4,000") and why it is waiting.
  - Catch: a UI change, so mockup first. From the user's first real upload test, 12 Dec 2026. **Left out of version 1 on 19 Dec 2026 (decision #250).** **Built 31 Dec 2026 (#302);** kept here until it is released.
- **A *Finish about* date that is days away for a few files on an idle computer** (`KNOWN-ISSUES.md`, 18 Dec 2026). Mockup first. **Left out of version 1 on 19 Dec 2026 (decision #250).** **Built 31 Dec 2026 (#302);** kept here until it is released.
- **The Computers table for five or more computers, as the mockup has it** (summary tiles above it, Uploaded today and Total columns). Today it is a plain table. Left out of version 1 on 11 Dec 2026 (decision #198).
- **A dark theme pass,** screen by screen. The dark theme stays as built, unchecked on Skipped and Folders (decision #198).
- **"Last asked" time on each paired app** (Settings › Your other photo apps). Shows when the app last called the local API, or "Waiting for changes now" while its change feed is open. Helps spot an app that has gone quiet, or a token still in use that you meant to revoke.
  - Catch: a UI change, so mockup first. Memory only (resets on restart) needs no storage. Saving it in `state.db` needs a write limit in the plan, for example at most one write a minute per app.
  - Suggested timing: a small step once a real app is paired. Raised in the 9e-2b proposal, 9 Dec 2026.
- **Deferred design work** from decision #116: the *Now uploading* card, the estimate card's stat tiles and per-day strip, and progress bars on the Computers rows.
- **Check boxes on Review cards,** to pick which files are already on Flickr and mark just those, instead of **Mark all as already on Flickr** (which takes every file with exactly one possible match).
  - Catch: a UI change, so mockup first; a file with several possible matches also needs the match chosen. Asked for by the user, 16 Dec 2026.
- **Make the *Too many photos on Flickr share this name or date to check them all* message more prominent** on its Review card (asked 31 Dec 2026, after trying #295; fine as it is for 1.0.1). A UI change, so mockup and `DESIGN.md` first; the videos wording too.

## Diagnostics

- **A Copy diagnostics button** (Settings). Bundles counts, recent events, the log tail, the version header and the `match_notes` rows into one file for sending. Leaves out tokens and secrets, and offers to leave out file names, which can hold people's names (decision #217). Replaces copying `state.db` and the log by hand (`docs/steps/SIZE-CHECK-EVIDENCE.md`).
  - Catch: a UI change, so mockup first. Raised 15 Dec 2026 (decision #227).
- **Show why on a Review card** from its `match_notes` row (the sizes and dates compared, and where each size came from).

## Names to remove

Left out of version 1 on 12 Dec 2026 (decision #219); from the review of #217. Until then, edit the list on one computer at a time.

- **Merge edits from two computers.** If the other computer adds a name while this Settings page has unsaved name changes, **Save** drops it. The page would send what was added and removed, and they would be merged.
- **Confirm Start a new list,** which replaces the list on every computer at once. Say "Uploads are paused" only while people tags are removed. A UI change, so mockup first.

## Local API

- **Open questions on the local API, answered "keep" for version 1 (decision #255, 19 Dec 2026).** Revisit when a real app is paired:
  - **Following a moved or deleted requested file** (9e-2a, #180, #181): today a requested file that a local app later moves or deletes isn't followed, and a moved one becomes a Problem. Following it needs the local app's moves to feed into requested files.
  - **The three answers the spec doesn't cover** (9e-1, #178): a file held back by the photos-or-videos setting is told as `skipped` / `unsupported_format`, a Problem as `unknown` / `unreadable`, and while the library is being read `recovering`. A new reason value would be a spec minor version.
  - **A pairing request shown outside Settings** (9e-1, #178): today it shows when Settings reloads (about every 20 seconds). A header notice is a design change: mockup first.
- **Keep the change feed in `state.db`** instead of memory (9e-2b starts with memory only). A small pruned table of `(cursor, file_id)` would survive restarts, so apps would not get a `reset` after each update or reboot, and the spec's "7 days" wording would hold again.
  - Catch: a new table with a size limit and a clean-up rule in the plan, a format 9 migration with its backup, and one extra insert per state change (in the same write as the change).
  - Do it only if a real app turns out to hit resets often. Raised in the 9e-2b proposal, 9 Dec 2026.
- **Let a lookup of a never-seen file compare pictures** (9e-2b lookups use no network, so a name-only match with a different date answers `unknown` / `possible_match`). Catch: slower lookups and its own cap and back-off. Do it only if the "maybe" rate on a real library is high.
- **Follow a requested file that a local app later moves or deletes** (today it becomes a Problem). Open question in `STATUS.md`; decision #180.
- **Show a pairing request outside Settings** (open question from decision #178).

Bugs are in `docs/KNOWN-ISSUES.md`, and checks you still owe are in `docs/STATUS.md` (*Waiting on you*). They are not repeated here.

## Shared folder

- **Resolve the one shared file every computer may write** (`shared/FOR-OTHER-APPS.md`, accepted for now as an exception to safety rule 9). Either remove the copy, or give each computer its own and have apps take the newest.
  - Catch: first check what the spec says about the copy; changing that follows its *Versions* rules. Two computers writing at once can leave a Google Drive conflict copy.
  - Raised in the 9e-2b review (decision #184); accepted 10 Dec 2026 (#190).
- **Pacing of the claim wait, especially when no other computer is online** (asked 19 Dec 2026). Claims are made at most 100 ahead of the upload queue and each must settle for 10 minutes, so when a batch is used up uploading stops with *Running · waiting N min so computers don't upload twice* until the next claims are old enough. Seen on the real folder (19 Dec, one computer active, the other offline): uploads paused for a few minutes mid-run and the run took longer than the 30 to 45 minute estimate.
  - Ideas to look at: claim the next batch before the current one runs out; shorten or skip the wait when no other computer is online (`last_seen_t` and the heartbeat say who is online).
  - Catch: the wait is what stops two computers uploading the same file, so this touches the multi-computer safety design. It needs a plan section and a `DECISIONS.md` entry first (*Multiple computers*, `docs/plan/04-multiple-computers.md`; *Uploading*, `docs/plan/13-uploading.md`), and a test with a second computer that comes online during the wait. Also worth a log line when uploading waits, so the length of a pause can be read afterwards.
  - Left alone for version 1 (the user decided, 19 Dec 2026). Came from: the user.

## macOS and Linux

Version 1 is Windows only (decision #191, 10 Dec 2026). The code is in the repository but unsupported. Before supporting them:

- **A failing test on Linux:** `test_localapi_9e2b` expects `C:/x.jpg` to be refused with 400, and Linux answers 200 (a Windows drive path is not absolute there).
- **Never run on a real computer:** the code is only tested with made-up system output. Includes start at login (LaunchAgent, XDG, systemd) and the no-screen terminal commands (#174).
- **macOS online-only files** (the dataless flag) are not checked.
- **A stale mount** can leave a folder there while reads fail, so its files become Problems.
- **The dashboard may start slowly on macOS** (slow dashboard tests on GitHub's machines; a guess, not checked).
- **GitHub tests:** put `macos-latest` and `ubuntu-latest` back in `.github/workflows/tests.yml`.

## Uploading

- **Retries of one file that still have no limit** (listed 24 Dec 2026): a network or server error before the last byte (hourly for ever if the file reads fine); a same-named picture that can't be downloaded for a reason other than a server error; the six tries for Flickr's temporary codes start again after a restart. "Too many requests" and a drive that doesn't answer are unlimited on purpose.
- **Built 24 Dec (#274), with 6 rather than 3:**
- **A limit on retries of one file whose answer keeps getting lost** (found 19 Dec 2026, decision #256): a PNG lost Flickr's answer four times in six hours, each time followed by a 30-minute wait and another try. Idea: after the third lost answer make it a Problem with **It's on Flickr** and **Upload again**. Catch: the recovery rule is never to guess, so a change needs a plan section and a test. Detail: `KNOWN-ISSUES-DETAIL.md`.

## Limits

- **Revisit the first set of limits now that there is real data** (asked 20 Dec 2026). The thresholds, caps and defaults in the code and plan were set before any real use (for example parallel uploads, claim wait, retry waits, backup cap, API budget, size and age limits). Go through them, measure each against what the real trial showed (two computers, the external drive, 331 files uploaded, the real Drive), and keep, raise or lower each one. Follow the CLAUDE.md rule *Size a limit from real data*: recommend a value that covers every case found, with some buffer, and say what a cheaper value would miss. Start by listing every limit with where it lives (code and `docs/plan/`) and why it was set. The safety limits stay as they are: the API budget under 2,500 calls/hour (rule 6) and the 7-day new-computer package (rule 10) change only with the explicit confirmation CLAUDE.md asks for.
- **Look again at the limit of 3 content mismatches** (`MISMATCH_TRIES`, decision #277; asked by the user, 24 Dec 2026). A file whose content isn't what was fingerprinted 3 times in a row becomes a Problem.
  - Catch: no mismatch has been recorded, so 3 has no data behind it. Each one now leaves a warning in the activity log (*its content isn't what was fingerprinted*): count those first.

## Upgrading old databases

**Done 31 Dec 2026 (decision #301):** samples of every format in `tests/old_databases/`, upgraded by `tests/test_old_databases.py`. What was asked, kept word for word:

- **Test the real migrations on a real old database.** `flickrsync/db.py` has steps for `state.db` formats 2 to 9 and `catalog.db` format 2. The tests (`tests/test_db.py`, `tests/test_backup.py`) check the mechanism with made-up migrations (backup first, rollback, missing step, newer database refused), but no test opens an old-format database and runs the real steps.
  - Catch: the old schemas aren't stored anywhere, so each old format must be rebuilt first (from the git history of `db.py`). From the next format change on, keep a small sample database per format in the tests.
  - Why it can wait: a new install is created at the current format, and the one real `state.db` is already at 9 and backed up. Left out of version 1 on 19 Dec 2026 (decision #252). Came from: the release-steps check, 19 Dec 2026.

## An iPhone app

Asked 19 Dec 2026: how much work to upload from an iPhone directly? Nothing in the docs mentioned iOS before. FlickrSync can't be ported (Python 3.14 and a local browser dashboard don't run on iOS), so any iOS app is a new app that reuses the design, not the code. Rough estimates from general knowledge, not measured.

- **Native Swift app (PhotoKit and the Flickr upload endpoint):** about 2 to 4 months part-time for something solid (OAuth, dedupe, upload queue, small UI, tests).
  - Catch: iOS decides when background work runs, so there is no always-on sync. It needs an Apple developer account (about $99 a year) and TestFlight or App Store review.
- **Shortcuts automation:** days, but fragile, little dedupe, and it can't enforce the safety rules.
- **Today's route (phone to external drive or folder, then FlickrSync):** no work; it is what the trial uses now.
- **Recommended if wanted later:** a small iOS app that only sends *new* photos to a watched folder or to the local API, so FlickrSync still does the dedupe and uploading (about 3 to 6 weeks) and the safety rules stay in one place.
- **Hard parts:**
  - Dedupe against a 1 TB+ library within the shared 2,500 calls/hour budget.
  - Google Drive for desktop doesn't exist on iOS, so the phone needs its own sharing path or must go through a Windows computer.
  - The safety rules (write-only OAuth, nothing on Flickr modified, private by default, people tags stripped) would all be rewritten.
  - iCloud "Optimise Storage" means originals may need downloading first; HEIC and Live Photos need handling.
- **Came from:** the user, 19 Dec 2026. No decision yet; if it is taken up, plan first (a plan section and a `DECISIONS.md` entry).

## Steps files

- **Rewrite sections A to D of `docs/steps/EXTERNAL-DRIVE.md` for a later run** (the first real external drive trial ran them with the old wording; on 18 Dec 2026 they got the saved-state command, "say done" STOPs, drive letters and Quick lines, decision #246, but were not run again).
  - Why: A to D passed as first written, so a rewrite is only worth doing if the trial is repeated (for example on a new drive or a third computer). Then write the sections fresh for that case, not as patches.
  - Catch: until then the steps file keeps A to D as they are, and each is checked against the code before it is used again.
  - Came from: the user, 18 Dec 2026.

- **Real trial of an interrupted upload (item 7, #244): about 45 minutes, parked after version 1 (decision #247).** Steps as drafted on 18 Dec 2026 (to become a steps file when it is done):
  1. Pause uploads; copy one large video (several hundred MB, not on Flickr) into the test folder; wait 3 minutes; **Rescan for new files**; one file waiting.
  2. **Resume uploads**; the status bar waits about 10 minutes, then the video uploads. **Quick:** the user must be there to stop it during the upload.
  3. During the upload, **End task** on the FlickrSync Python process in Task Manager (not **Settings → Quit**).
  4. Start `Start FlickrSync.cmd`, **Pause uploads** at once. The video should say **Uploading**; read the first-look time (`recover_lost` in the `state` table).
  5. After 10 minutes **Restart**, pause at once: the first-look time must be the same.
  6. At 35 minutes after the first look, **Restart** with uploads resumed: the video is waiting (then uploads) or Completed as already on Flickr, never twice.
  7. On Flickr, search the title: exactly 1.
  - Not checked: that a killed process leaves the file **Uploading**; that the `recover_lost` value can be read; the Task Manager process name.
  - Why parked: item 7 is covered by tests and two code reviews, never raises an upload (a file is only sent again if the library list shows it is not on Flickr), and the trial is long. Release step 10 may still choose to run it.

- **Eject the drive while an upload is running (`EXTERNAL-DRIVE.md` C.4), parked with the item 7 trial (decision #248).** It is the likeliest real-world event with one external drive, and it is an interrupted upload like item 7: do both in one trial after version 1. Until then do not claim in the README that unplugging mid-upload is safe. Release step 10 may still choose to run it first.
- **Section E of `EXTERNAL-DRIVE.md` (the drive back on PC 1 after PC 2 uploaded from it)** checks that a second computer's uploads are recognised. Several computers are outside version 1 (#239). Today's rescan on PC 1 already counted PC 2's 2 earlier uploads as on Flickr (5, up from 3), with nothing uploaded twice.
  - Moved from `STATUS.md` word for word (18 Dec 2026): "PC 2 would not eject it (Windows said a program uses it; Resource Monitor showed none; restarting FlickrSync didn't help)." The drive is on PC 1 now.
