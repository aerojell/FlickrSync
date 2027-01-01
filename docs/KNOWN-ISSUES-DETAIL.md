# Known issues: the full details

Created 18 Dec 2026 (decision #235). `KNOWN-ISSUES.md` is the short list, one or two lines for each issue; each long one ends with *Detail:* and the heading below. Read a section only when working on that issue. Nothing in the text was shortened when it moved. Limit: 20,000 bytes (`tools/check_docs.py`); when it fills, move fixed issues to `docs/archive/`.

## Picture check: Flickr gives no true size
**Flickr's image server gives no true original size** (only a 1024-pixel copy), so a name-only match is compared by picture (#228). The score limit was first measured on JPG only; HEIC, PNG and TIFF were scored later (17 Dec, #231: all 16 under the limit of 12); edited copies were measured for brightness, contrast and zoom (`realcheck.py pictures`). *(Corrected 18 Dec, #239; the old wording said only JPG was measured.)* A picture already on Flickr under a date over 48 h off and visibly changed since is uploaded again.

## A first scan got stuck (18 Dec 2026, not explained)
- **Seen on PC 1:** a new upload-once folder on an external drive (`J:`, 33 files) was added at 14:32. At 14:44 it still said *Scanning* with 0 files. **Scan now** did nothing. **Settings → Restart** cleared it: the scan finished within a minute (14:46) and found all 33 files.
- **Read before the restart (read only):**
  - The folder row had `scan_t` empty, and the database had no directory or file rows.
  - The drive listed in 0.00 s from outside the app, and Windows named the volume correctly (removable, NTFS).
  - The shared `drive-index` folder was empty, so the file-list step was skipped.
  - Uploads were paused by the user. The scan job is not held by a pause (it is neither `pausable` nor `heavy`).
  - The computer was on power.
  - The app had run since 11:10 (about 3 hours) and used 60 MB and 0% CPU.
  - The log had no line from 11:40 on, and no event or Problem was recorded since the three old library-refresh failures of 16 and 17 Dec.
- **So:** the scan thread was not running the job, or was waiting, and nothing logged it.
- **To look at:** the `scan` loop in `jobs.py` and the engine's thread loop (`engine.py`, `_loop` and `tick`) for a place that waits with no log line; and a log line when a scan starts and ends.
- **Note:** a restart ends the user's pause, so press **Pause uploads** again straight after one.
- **Read 18 Dec (#243):** one thread runs every scan, folder after folder (`scan` and `scan-full` share the `watcher` thread). A call into a drive that does not answer (a listing, or the volume lookup, `volumes.py` `_windows_bus_type`) would hold it, and so every folder after it; nothing is logged meanwhile, **Scan now** only marks the job due, and a restart clears it. That fits what was seen but is **not proved**. The watchdog and the scan log lines (#243) will show it the next time.

## Local API lookups (9e-1)
**Local API lookups (9e-1):** a path that differs only in capitals from the stored one is answered `unknown` (not matched), and a folder whose own name starts with `..` is always `unknown`. Both are on the safe side (nothing is uploaded because of them). Fix with 9e-2 if a real app runs into it.

## The Drive space check forgets the next copy's size
**The Drive space check forgets the next copy's size:** the 6-hourly check (`jobs.py`) records it as 0, so *Almost full* because the next weekly copy would not fit can be missed, and the copy is tried anyway. The 1 GB level still works (code review, 11 Dec).

## A folder doesn't follow its drive to a new letter
**A folder doesn't follow its drive to a new letter or mount point:** it shows Offline at the old one. Remove it and add it again (the Known drives card offers it if another computer has it). Browse can also add it a second time under the new letter (code review, 8 Dec). Left for a later version (decision #196); **agreed for version 1 on 18 Dec (#239), not built yet.**

## IPTC keywords (decision #89)
**IPTC keywords (decision #89):** keywords that are a `People|` branch or match a person's name in the XMP are blanked. Not covered: a person named only in IPTC with no XMP people data, a PNG's `Raw profile type iptc` text, a dropped (unparseable) XMP's names, and data after the image end.

## Names to remove, limits (decision #217)
**Names to remove, limits** (decision #217): a name stays in the file name (Flickr shows it as the title), a title or caption, and a video; a computer that hasn't yet received the list from Google Drive uses its older one; and a computer still running an older FlickrSync ignores the list, so update both.

## Flickr code 9, duplicate detected (decisions #88, #95)
**Flickr code 9, *duplicate detected* (decision #88, #95):** it is a Problem for now. It carries the existing item's ID, so it may be better treated as "already on Flickr"; that needs one read-only check on the real service, which is part of the real-service check pass before step 9.

## An upload-once folder's drive is noticed missing, and back, only by a rescan (18 Dec 2026)
- **Seen on PC 1** (external drive `J:`, upload-once folder, uploads paused, first scan done): the drive was ejected and unplugged at about 14:55. At 15:01 the row still said *Uploading · 9%*, and the app listed no offline folder. Pressing **Rescan for new files** showed **Offline** and *Drive not connected · 30 files waiting · they upload when you plug it in* at once.
- **Then** the drive was plugged back into the same port. At 15:08 `J:` listed again, but the row still said **Offline**.
- **Why:** only the `scan` job (`jobs.py`, `_scan`) sets or clears a folder's offline state. It skips an upload-once folder once its first scan is done (`jobs.py:296`), unless a rescan is asked for; the full scan (`scan_full`) takes watched folders only (`jobs.py:338`); the 10-minute drives job skips a folder that is marked offline (`jobs.py:492`). A rescan that finds the drive missing keeps its request and is retried every `external_rescan_min` (default 360 minutes). Uploads skip an offline folder.
- **So:** the plan's promise (*they upload when you plug it in*, `docs/plan/18-dashboard.md`) holds only after a rescan or up to 6 hours later. Whether **Resume uploads** also rechecks the drive has not been tried yet.
- **To look at:** have the scan job also look at an upload-once folder that has files waiting, at a short interval (the file list of the drive is not read, only whether the root answers), or look at an offline folder whenever its volume appears.
- **And the button:** **Rescan for new files** is disabled while a folder is offline or scanning (`flickrsync/ui/folders.js:117`), so once the row says **Offline** there is no way to ask for a look. Seen at 15:10: the drive was back and the button was grey. Only a restart of FlickrSync (which ends the user's pause) or the 6-hour retry clears it.

## A misleading Finish about date (18 Dec 2026)
- **Seen on PC 2:** the Computers card said *Finish about* 21 Dec for 2 files (2.8 MB) that were waiting for the claim wait. They uploaded 8 seconds after it ended. PC 2's clock was right (within seconds of PC 1's, from the shared heartbeat and the saved state).
- **Why:** the estimate was marked `estimating` ("not enough data; `wall_s` is a rough figure", `stats.py`). It divides the work left by the share of the last 11 days that this computer spent uploading (duty 0.004%: 6 uploads in that time), so a computer that is mostly off gets days for a few files.
- **To look at:** show **—** or a short phrase when the estimate is rough and few files remain, or leave the date out until there is enough data (a UI change, so mockup first).
- **Fixed 31 Dec (#302), for the next release:** no date without enough history, or with under an hour of uploading left.


## Drive trial notes (19 Dec 2026, decision #249)

Item 2 (#242) tried on the real drive (`docs/steps/DRIVE-FIXES-TRIAL.md`, PC 1): offline and back on the same port and another port (same letter), then `J:` to `K:` in Disk Management. Passed; these were seen on the way:
- **Rescan for new files while Offline:** the button can be pressed and nothing is shown. The press is kept and the rescan runs when the drive is back (it did, at once, in the log). Nothing on screen says it was taken.
- **Paused, but *Uploading*:** with uploads paused and files waiting, the folder state read *Uploading*. Nothing uploaded.
- **Log label:** a full rescan is logged as "rescan" (`jobs.py`: `"rescan" if rescan else "full" if full else "first"`); the 5.6 s run time (against 0.0 s) shows it was a full listing.
- **Timing:** the move to `K:` was logged about 3 minutes after the letter change (the step expected 1 minute); the 10-minute claim wait before the 2 uploads took less than 10 minutes (Resume about 23:47, uploaded by 23:58).
- **Location:** a HEIC upload still carries its GPS place (known, `NEXT-VERSION.md`). A JPG with no EXIF showed no date taken on Flickr.

## Display slips after a Review decision (19 Dec 2026)

Seen on the real folder after deciding 6 videos in Review (**Not a duplicate, upload it**), read from the database and the running app (read only).

- **Idle, then waiting:** the status bar said *Running · idle* with 7 files in *Claim settling*, then *waiting 4 min so computers don't upload twice* a minute later. Cause: `settling_left` (`flickrsync/uploader.py`, decision #222) takes the oldest claim row of the files in *Claim settling*; a file just decided has no claim row until it is read and fingerprinted (the 84 MB video takes longest), so it returns nothing and the bar says idle.
- **A stale Review line:** the Overview estimate card (`flickrsync/ui/overview.js`) said "3 files are waiting for you in Review" while the six totals and the database said 0. `review_n` comes from the estimate, which the `estimate` job recalculates every 300 s (`ESTIMATE_EVERY`, `flickrsync/jobs.py`) and which a Review decision does not ask for.
- **Ideas, not built:** show *Running · preparing N files* while files in *Claim settling* have no claim row; ask for a new estimate (`make_due("estimate")`) after a Review decision, or take `review_n` from the live totals. Each needs a test. Left for a later version (decision #254).
- **Both fixed 31 Dec (#302), for the next release:** *preparing N files*, and the count comes from the live totals.

## A flaky test

Moved word for word from `KNOWN-ISSUES.md` on 19 Dec 2026 (decision #256), to keep that file under its 6,000-byte limit.

- **A flaky test:** `test_backuptab` `test_check_now_measures_and_returns_the_card` failed once in a full quick run (the background space check had not finished within its 10 s join) and passed alone and on a rerun (9 Dec).
- **Fixed 24 Dec (#282):** `test_people` `test_a_list_adopted_from_another_computer_is_saved_and_pauses_uploads` failed once on GitHub with `PermissionError` on its temporary `settings.json`. Likely cause (only the error's last line was kept): the running engine's shared-settings job rewrote the file while the test read it. The test now stops the engine first.
- **Fixed 1 Jan 2027 (#307):** `test_settingstab` `test_route` (`PermissionError` on `login.json`) and `test_people` `test_the_list_is_stored_and_shared_only_in_locked_form` (`FileNotFoundError` in a backup's scratch folder) each failed once on GitHub. Cause: the running engine's backup job used the same files. Every test built on `TabData` now stops the engine first.

## A PNG whose answer Flickr never sends (19 Dec 2026)

Seen in the external drive trial, section G (read from the database, the log and the file itself, read only).

- **What happened:** `IMG_9163.PNG` (1179 x 2556, 699 KB, an iPhone screenshot) was sent four times (about 07:48, 11:56, 12:36 and 13:19). Each time the connection closed before Flickr's answer: "Remote end closed connection without response" three times, "An established connection was aborted by the software in your host machine" once. FlickrSync never guesses after a lost answer: it checked the library each time, found nothing, and tried again 30 minutes after that check (`docs/plan/13-uploading.md`, *After a crash*).
- **The file looks normal:** one `sRGB` chunk, 250 bytes of `eXIf`, a 931-byte `iTXt` chunk, 43 `IDAT` chunks. The other 331 uploads, including 9 videos up to 85 MB, got their answers. The user checked Flickr at 12:55: the file was not there. Cause unknown; one error came from this computer's side, so a security program or the network may be involved.
- **Handling:** the user paused uploads before a fifth try and chose to leave the file (19 Dec 2026). It stays *Uploading* with its lost answer pending. If it is uploaded by hand on Flickr, FlickrSync should find it as already on Flickr at the next library read (to check).
- **Ideas, not built:** a limit on how often one file is retried; a Problem after the third lost answer, with the **It's on Flickr** and **Upload again** buttons. Left for a later version (decision #256).

## Retries and the pause (fixed 24 Dec 2026, #273, #274)

Moved word for word from `KNOWN-ISSUES.md`:

- **A file whose size and time can't be read after its claim** is tried every 5 minutes for ever, and keeps its claim, so no other computer takes it.
- **A PNG Flickr never answers (19 Dec, #256):** `KNOWN-ISSUES-DETAIL.md`, *A PNG whose answer Flickr never sends*.

- **What happened to the PNG:** FlickrSync was closed on 19 Dec and started on 20 Dec at 01:45. That start ended the pause; at 02:14 the file was sent a fifth time and Flickr answered. The library list shows one copy. The "Handling" above is as it was on 19 Dec.
- **The note above that a restart ends the pause** is no longer true.

## Bytes sent (safety review, 12 Dec 2026)
- **The bytes sent are not checked against the earlier fingerprint and type.** A file changed just before upload, keeping its size and time, is sent under the old `flickrsync:sha1` tag.
- **Fixed 24 Dec (decision #277),** on the branch `fix-sent-bytes-check`; not released yet.
- **What is left:** a change made before the first check of the file can't be seen, and needs none: that content is what is checked and sent.

## Copies of a file that is a Problem (review, 24 Dec 2026)
- **What happens:** a file skipped as a local copy stays skipped while the other file is an ordinary Problem (for example Flickr refused it, or HEIC support isn't installed), also after **Upload again** ends that way.
- **Way forward:** **Retry** the other file, or delete or edit it: the copy is then checked again (decision #279).
- **Why it isn't tried by itself:** it could send a JPG in place of its HEIC, and each copy would become a Problem too.
- **Two faults in the #279 fix (second review, 24 Dec), fixed 24 Dec (#283)** on `release-1.0.1`; not released. `free_copies` is in `scanner.py`; A is the other file, B its copy.
  - **Fixed, B could be uploaded wrongly:** B kept its link to A after A's content reached Flickr, so two later changes to A released B. The link is now removed when such an A changes or goes; B stays skipped, and the Skipped tab no longer names A.
  - **Fixed, B could stay skipped for good:** A *waiting to be checked* (what **Retry** makes it) was left out, so editing or deleting A never checked B again.
  - **Reported, not checked by me, B stays skipped:** A skipped for another reason (claimed by another computer, type off, too large, possible match); a row replaced by another app's move record (`otherapps.py`, `_apply_moved`); a scan retiring A between finding it and marking B; a copy of a copy when both go at once.
  - **Reported, not checked by me, other:** several copies of one interrupted file each become a Problem, and **Upload again** on one is skipped because of the next; removing a file while it uploads marks its copies as never confirmed; each changed waiting file reads every local copy, so mass edits may be slow (measure first).
  - **Fixed after the review of #283:** B's own copy (C, copying B) is no longer released once B's content is on Flickr, and links are looked for only when the file that changes is on Flickr.
  - **From that review, not checked by me:** after a database restore, a file uploaded and then edited since the backup could release its copy; the library list is then the only protection. A mass edit or removal of uploaded files still reads every local copy once per file (measure first).
  - **The restore case, reproduced 1 Jan 2027** (made-up files, tests only; A was uploaded after the backup). An ordinary restore is safe: the history is read before the folders are scanned. A file was sent twice when Flickr's library list didn't hold it, in three cases; with the photo in the list, none of them sent it twice:
    - Google Drive not reachable at the start, and A edited since: the scan sees the edit before the history is read, and releases B.
    - The drive has another letter than in the backup, and A edited since: the history line isn't matched to A (`recovery.py`, `_FIND` compares the folder's path).
    - Google Drive not back until the folders are scanned: recovery ends without reading the history (`Recovery.finish` with no shared folder), so every upload since the backup waits to be sent again, also with nothing edited.
  - **Tests missing:** each case above, and the call in `uploadrequests.py`.

## Two fixed gaps

Moved word for word from `KNOWN-ISSUES.md` on 28 Dec 2026 to make room.

- **An interrupted upload waits for 30 minutes.** *Fixed 18 Dec (#244):* the first look is kept on disk, so restarts no longer start the wait again. (Before: the time was kept in memory, so a computer that never ran that long left the file *Uploading*. Nothing was ever uploaded twice.)
- **A folder doesn't follow its drive to a new letter:** it shows Offline; remove it and add it again. **Fixed 18 Dec (#239, reverses #196); real drive passed 19 Dec (#249).** Detail: `KNOWN-ISSUES-DETAIL.md`, *A folder doesn't follow its drive*.

## The 40-match cap (30 Dec 2026)

`catalog.CANDIDATE_LIMIT` was 40. `find_candidates` puts fingerprint hits first, then name hits, then date hits, and keeps that many, so 40 items sharing a name pushed out every other hit. Reproduced: with 40 other items of the same name, the real match was not looked at and the file was queued to upload. The real library has a name group of 68. Found by the limits review. Fixed by #295; not released.

## Fixed in 1.0.1 (31 Dec 2026)

Released in 1.0.1: #273, #274, #277, #279, #283, #292, #293 and #295. Where a section above says "not released" or "on `release-1.0.1`", that was before the release.

- **Lost answers:** an upload went over a connection that had been idle and failed at once; uploads now open a new one (#293), and each lost answer is logged (#292). Very likely the cause of the PNG case (#256).
- **Two real computers:** the trials used two computers with real Google Drive, so the last line below is out of date.

Lines replaced in `KNOWN-ISSUES.md`, word for word:

- **40-match cap (1.0.0):** fixed (#295), not released.
- **Fixed 24 Dec (#273, #274):** a restart ended the pause; an unreadable file and a lost answer were retried for ever. Detail: `KNOWN-ISSUES-DETAIL.md`, *Retries and the pause*.
- **A copy waits while the other file is a Problem.** Detail: `KNOWN-ISSUES-DETAIL.md`, *Copies of a file*.
- **The bytes sent are not checked against the earlier fingerprint and type.** *Fixed 24 Dec (#277).* Detail: `KNOWN-ISSUES-DETAIL.md`, *Bytes sent*.
- **Not yet seen with real Google Drive and two real computers.**

## 1.0.1 review (31 Dec 2026)

Code review of #292, #293 and the follow-up fixes to #295. Nothing important; not fixed.
- **Lost-answer log:** the line says *upload got no answer* even when Flickr sent an error status (503, 408, 425) or an unreadable reply, and doesn't record the status (`uploader.py`, `_log_lost`).
- **Lost-answer log wording:** *connection reused* can no longer happen for an upload (#293); plan 13 still describes it.
- **Plan 13:** the two new bullets sit inside the numbered recovery list, so item 4 nests under them.
- **Plan 03:** it words the *too many* case more narrowly than the code: any uncertain result from a cut lookup gets it (#295 says it correctly).
- **Tests missing:** a cut lookup ruled out only after the size or picture check; the lost-answer log from the connection to the line; a dropped upload being sent once; `idle_s` on a real dropped connection.
- **Upload all** in Review includes the *too many* files, whose real match may never have been looked at (the user's own choice).
