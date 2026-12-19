# Plan: fix items before 1.0.0

**Narrowed by decision #239 (18 Dec 2026): version 1 is one folder on an external drive.** To do: items 2 (with the drive-letter follow), 1 and 7. Optional, last: 6 and 5. Deferred: 3 and 4 (their text below is kept).

People data (names in file names, captions, video, location) is deferred, with a README and Flickr-notice line. Each item below gets: a DECISIONS entry, the plan section in docs/plan/, STATUS.md and KNOWN-ISSUES.md, then code and tests, only after your yes. Items 5 and 6 change the UI, so the mockup and DESIGN.md come first.

## 1. First scan sticks
- Cause unknown. Nothing logged from 11:40 to 14:44; the scan job is not held by a pause.
- Step 1: read `jobs.py` (the scan loop) and `engine.py` (`_loop`, `tick`) for a wait with no log line. Read only.
- Step 2: add a log line when a scan starts and ends, and when a scan is requested but not picked up.
- Step 3: try to reproduce with a fake clock and an external-drive folder added while uploads are paused.
- Step 4: if it can't be reproduced, show a warning on the folder row when a scan has run more than a set time with no progress. The time is sized from real scan durations (33 files took under a minute).
- Tests: a scan stuck in a fake job is flagged; a normal one is not.

## 2. Offline drive not noticed, and Rescan grey (built 19 Dec 2026, #239; one root check was not measured: `J:` was not plugged in; `os.path.isdir` on a root is a single system call)
- Cause is known (`jobs.py:296`, `:338`, `:492`; `folders.js:117`).
- Step 1: the scan job also checks an upload-once folder that has files waiting, at a short interval. It reads only whether the drive root answers, not the file list.
- Step 2: an Offline folder is re-checked as soon as its volume appears, and when you press **Resume uploads**.
- Step 3: **Rescan for new files** stays enabled while Offline (mockup and `folders.js`). Pressing it only checks the drive.
- Size the interval from the cost of one root check (measure it). Recommended default: 1 minute while files wait, and no checks when nothing waits.
- Step 4 (#239, reverses #196): an Offline folder whose volume ID (`folders.vol`) is found on a connected drive under a different path gets `folders.path` rewritten, goes online and a full read is queued. If another folder already has that path, nothing is rewritten and the row says so. The row shows "Moved to K:" until **Got it** (mockup first). First check whether the Windows code can already turn a volume ID into its current drive letter; the files are stored relative to the folder, so nothing else moves.
- Tests: drive removed then returned, folder goes Offline then back with no rescan; the button is enabled while Offline; a drive moved from `J:` to `K:` keeps its folder and files; a taken path is refused.

## 3. Sent bytes not checked against the fingerprint (deferred, #239)
- Step 1: read where `uploader.py` fingerprints a claimed file and where the bytes are sent. Confirm the gap.
- Step 2: measure the cost of re-checking size and modified time just before sending (cheap), versus re-hashing (expensive for large videos).
- Recommended: compare size and time at send time, and put the file back to waiting if it changed. Re-hash only below a size limit, if the measurement says it is cheap enough.
- Tests: a file changed after its claim is not uploaded under the old tag; an unchanged file is.

## 4. Unreadable file after its claim retried for ever (deferred, #239)
- Step 1: read the retry code (`_retry_in`, `RETRY_MAX`, `GIVE_WAY_TRIES`) and where the claim is kept.
- Step 2: after a set number of tries, release the claim and show the file as a Problem with a plain reason. Size the number from the retry schedule (60 s up to 3600 s).
- Tests: a file that stays unreadable ends as a Problem and its claim is released; a file readable on the second try uploads.

## 5. Misleading Finish about date (optional, last, #239)
- Mockup first: when the estimate is rough and few files remain, show a dash or a short phrase, never a date.
- Then `stats.py` and the Computers card. The threshold (how many files, how much data) is sized from the real numbers in the detail file.
- Tests: the rough case shows no date; a well-measured case still does.

## 6. Top banner says Ready while files are unchecked (optional, #239)
- Mockup first: the banner says Checking while files are unchecked, with a count.
- Then the banner code. Check how the unchecked count is already counted on the Overview.
- Tests: Ready only when nothing is unchecked.

## 7. An interrupted upload waits for 30 minutes of continuous running (#239; built 19 Dec 2026, #244)
- Today the time of the first check is kept in memory (`plan/13-uploading.md`, *After a crash*, step 3), so a computer that restarts often leaves the file *Uploading*. Nothing is uploaded twice.
- Step 1: read where that time is kept and how a restart clears it. Read only.
- Step 2: keep the time with the file in the database (one number per *Uploading* file, removed when it is settled), so 30 minutes counts across restarts. The plan section gets the size and clean-up rule before any column is added.
- Tests: a file left *Uploading* is put back after 30 minutes counted across a restart; not before; a file found on Flickr is never put back.

## Order and checks
- Order (#239): 2 (with the drive letter), 1, 7, then 6 and 5 if time allows. Items 1 and 2 are what the drive trial hit.
- After each item: quick tests, a code-reviewer pass, restart FlickrSync, and a check in the busy demo in light and dark.
- Then: slow tests, and the trial section E on PC 1.
- Also deferred, as agreed: everything else on the defer list, plus the flaky `test_backuptab` timeout fix whenever it is handy.
