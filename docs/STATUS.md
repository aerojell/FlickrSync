# Status

**As of 19 Dec 2026.** Build steps 0 to 9 and 11 are done. The external drive trial is done (one PNG left, #256); the release (step 10) is under way: the version is 1.0.0 in the files, and the tag and release notes are still to do. **Version 1 is Windows only** (decision #191).

## Done

- **Steps 0 to 9 and 11:** built, committed and code reviewed (#215 to #218, #220, #222, #223; the last round of fixes not reviewed again). No real app has called the local API yet.
- **People data:** made-up samples passed (#207 to #209); your own tagged photos then showed your name going out as a tag, fixed by **Names to remove** (#217, #218).
- **12 to 16 Dec:** first real uploads checked, the Review rule and waiting status (#220 to #229), uploads tagged with the computer ID (#225), public repository (#230). Moved text: `docs/archive/STATUS-history.md`.
- **18 Dec:** picture check tried in the real app, passed with uploads paused (#233). Known-issue details moved to `KNOWN-ISSUES-DETAIL.md` (#235).
- **18 to 19 Dec, the external drive (decisions #239 to #249; full text in `docs/archive/STATUS-history.md`):** trial sections A to D passed on both computers; item 2 (a drive noticed offline and back, a folder following its drive to a new letter, **Full rescan**), item 7 (an interrupted upload's wait kept across restarts) and the watchdog logging are built and code reviewed; item 2 passed on the real drive. Section E and the eject-while-uploading check wait until after 1.0.0 (#247, #248).
- **19 Dec (later; the real folder and the release work):** 331 files uploaded, 44 skipped, none twice; 9 videos and 21 files checked on Flickr (private, only the checksum and `b9bba3` tags, no names) (#256). The `match_notes` rows (#227) match the spec; the waiting status (#222) was seen at a real upload (#250, #254). Flickr's notice is a footer on every page (#251); the README, release steps (`docs/steps/RELEASE.md`) and what is left out of version 1 are recorded (#250, #252, #253); the local API questions are kept as built (#255). 2,010 quick tests pass.
- **19 Dec (release steps 1 to 4, #257 to #259):** the Drive space check on the real `G:` passed (#257); the slow tests passed; `VERSION`, `README.md` and `TASKS-NO-PHOTOS.md` say 1.0.0 (#259); Claude gives you delete commands, never deletes (#258).

## In progress

- **Release 1.0.0:** `docs/steps/RELEASE.md` (#252): steps 1 to 6 are done (Drive space, slow tests, version 1.0.0, docs, restart: version and footer seen). Left: commit the notes, the tag, the GitHub release, the check of the tag's run. Left out of version 1: items 6, 5, 3, 4 and the rest (#250), Drive's old versions, start at login, the screen checks (#253).
- **The external drive trial is finished except one file** (19 Dec): the real folder `K:\<your iPhone folder>\2026-10` (Upload once, 339 files) has 331 uploaded, 44 skipped as already on Flickr, 0 in Review, 0 Problems, no file uploaded twice. The 9 videos and 21 files before them were checked on Flickr: private, only the `flickrsync:sha1` and `flickrsync:by=b9bba3` tags, no names. **`IMG_9163.PNG` lost Flickr's answer four times** and is left (#256); uploads are **paused** so it isn't tried again. Section E and C.4 wait until after 1.0.0 (#248).

## Next

**Pick up here:** `docs/steps/RELEASE.md` step 7: the release notes are written (`docs/RELEASE-NOTES-1.0.0.md`) and wait for your "yes", then "commit". Steps 1 to 6 are done. Without the drive, `docs/TASKS-NO-PHOTOS.md`.

**Check these first in a new session (not run or not seen):**
- **GitHub** (`gh run list --limit 3`): the last pushes passed (19 Dec); this commit's push starts one more run, so check that one.
- **Slow tests:** passed 19 Dec after the footer change (2,010 tests, skipped 2, 7½ minutes); nothing but the version and docs has changed since.
- **Left out of version 1 (#253, moved word for word to `NEXT-VERSION.md`):** Drive's old versions, start at login after a sign-out, #228 (**Open full size** on HEIC and TIFF), the by-hand and by-eye screen checks.
- **Names to remove** on your real data; the hint under the computer's name (#225). **Restart FlickrSync** (**Settings → Restart**) to see the new footer, which has not been seen in the real dashboard.

The order for version 1 (*Build order*):

1. **The screen check:** done, apart from 5+ computers and dark theme (#198).
2. **Real-service checks:** Drive space on the real Drive only; the rest are left out of version 1 (#253).
3. **Trial on your two computers:** done (the external drive trial is finished except `IMG_9163.PNG`, #256).
4. **Release (step 10):** README (done), the Flickr notice (done, #251), then `RELEASE.md`: Drive space check, slow tests, version 1.0.0, tag, release notes.

## Open bugs

All are in `docs/KNOWN-ISSUES.md`, with details in `KNOWN-ISSUES-DETAIL.md`. The ones that matter now:
- **`IMG_9163.PNG` never gets Flickr's answer** (4 tries, 19 Dec, #256); left alone, uploads paused.
- **Two short display slips** after a Review decision (*idle* status, stale Review line; #254).
- **A first scan can stick** until FlickrSync restarts (18 Dec, unexplained; logging added, #243).
- **A *Finish about* date days away** for a few files on an idle computer.
- **The top banner says Ready** while files are still unchecked (`NEXT-VERSION.md`).
- A name in a **file name**, a caption or a video still reaches Flickr; a photo's location goes too (`NEXT-VERSION.md`).

## Waiting on you

- **`docs/steps/RELEASE.md`** (saved 19 Dec): the release steps, now at step 7: the notes first, then the tag and the GitHub release (I ask first for each) (#252, #253, #260).
- **Page footer with Flickr's notice (#251):** done: mockup, `DESIGN.md`, the plan, the dashboard and its tests. **Restart FlickrSync** (**Settings → Restart**) to see it, after the upload finishes. Not seen in the real dashboard yet.
- **The paused PNG (#256):** uploads stay paused so `IMG_9163.PNG` isn't tried a fifth time; press **Resume uploads** whenever you want it tried. The people-data gap is deferred with a README and Flickr-notice line (agreed).
- **Clean-up left to you:** the sample photos on Flickr (tag `drivetest`: the 30 + 2 drive-test uploads and the 2 of 19 Dec); `Testing\20261211\originals` (not on the list) is still there. The other local test folders and `pc2-state.json` are gone.
- **Old name tags (optional):** change `flickrsync:by=<name>` to `b9bba3` (24) or `0dd4a7` (6) on Flickr.
- **Build-process task, Stage 4** waits for "apply".

## Tests

- **2,010 quick tests pass on Python 3.14** (19 Dec; plain `python` here is 3.10, where four files fail on the version check: use `py -3.14`). The slow ones last passed on 19 Dec before the footer change. GitHub runs the quick tests and the document check on every push (#197).

## Working notes

- **After a code change,** restart FlickrSync (**Settings → Restart**).
- **A test copy:** `set "FLICKRSYNC_DATA=C:\Users\acapi\Documents\personal\Cedarwood\Testing\20261214\test-data"` then `py -3.14 run.py` in Command Prompt; keep Start at login off.
- **Lots of data:** `Start busy demo.cmd` (port 8766 while your real FlickrSync runs).
- **Commands:** `/pickup`, `/start-step`, `/fix-bug`, `/add-feature`, `/change-design`, `/safety-review`, `/busy-demo`, `/wrapup`; the `code-reviewer` agent takes a pack from `python tools/review_pack.py`.
- **Public repository (#230):** in a new clone run `git config core.hooksPath .githooks` (`docs/PUBLIC-REPOSITORY.md`).

## Where things are

- Specification: `docs/PLAN.md` and `docs/plan/`. Decisions: `docs/DECISIONS.md`. Problems: `docs/KNOWN-ISSUES.md` and `KNOWN-ISSUES-DETAIL.md`. History and old lessons: `docs/archive/` (nothing is dropped from a document: it is moved there word for word, #236).
- **Your setup:** two Windows computers with Google Drive for desktop on one account, a Flickr library over 1 TB, external drives. Defaults: up to 4 parallel uploads, private, oldest first, claim wait 10 minutes, 2 GB backup cap.
