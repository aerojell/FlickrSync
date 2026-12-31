# Status

**As of 28 Dec 2026.** Build steps 0 to 9 and 11 are done. The external drive trial is done; **version 1.0.0 is released** (tag `v1.0.0`, notes in `docs/RELEASE-NOTES-1.0.0.md`). **Version 1 is Windows only** (decision #191).

## Done

- **Steps 0 to 9 and 11:** built, committed and code reviewed (#215 to #218, #220, #222, #223; the last round of fixes not reviewed again). No real app has called the local API yet.
- **People data:** made-up samples passed (#207 to #209); your own tagged photos then showed your name going out as a tag, fixed by **Names to remove** (#217, #218).
- **12 to 18 Dec:** first uploads, Review rule, public repository, picture check (#220 to #235): `docs/archive/STATUS-history.md`.
- **18 to 19 Dec, the external drive (decisions #239 to #249; full text in `docs/archive/STATUS-history.md`):** trial sections A to D passed on both computers; item 2 (a drive noticed offline and back, a folder following its drive to a new letter, **Full rescan**), item 7 (an interrupted upload's wait kept across restarts) and the watchdog logging are built and code reviewed; item 2 passed on the real drive. Section E and the eject-while-uploading check wait until after 1.0.0 (#247, #248).
- **19 to 23 Dec:** 1.0.0 released (#250 to #260); video support approved and partly built (#261 to #270); MIT licence (#272). Text in `docs/archive/STATUS-history.md`.
- **23 Dec (#271):** `main` runs the 1.0.0 code again: with ffmpeg missing, the unreleased Setup step 3 paused every upload, photos included.
- **24 to 26 Dec (#280 to #282, #284 to #287):** delete and force-push blocks, protected `main`, a test fix and the rules for steps (`docs/STEPS-RULES.md`). Text in `docs/archive/STATUS-history.md`.
- **27 Dec (#288 to #290):** clearer skills, release steps for any version (`docs/steps/RELEASE.md`), and code rules in `.claude/rules/` so less loads in every session. Text in `docs/archive/STATUS-history.md`.
- **28 Dec (#291):** release tags (`v*`) are protected and Dependabot alerts are on (no alerts). It can't see `pillow`, `pillow-heif` or ffmpeg (`docs/PUBLIC-REPOSITORY.md`).

## In progress

- **`fix-match-cap`:** fixed (#295).

- **Branch `release-1.0.1`** (this computer only, not pushed, not released): `main` is merged in, the two faults in the fix for copies are fixed and reviewed (#283), and the cause of the lost answers is fixed (#292, #293; **not reviewed**). Its own `STATUS.md` has the detail.
- **1.0.1 trial** (test copy in `Testing\20261224`, test account): steps 1 to 21 passed. Step 21 lost Flickr's answer once; the new log line showed an idle connection had been reused, and after the fix it passed. Steps 22 and 23 are to be run again with newer photos in `real2`, then step 24.

## Next

**Pick up here:** step 22 of `docs/steps/RELEASE-1.0.1-TRIAL.md`, on `release-1.0.1` (if the test copy is closed, start it with its step 3 command). When the trial is finished, Claude lists what is left before the release, including the smaller copy cases in `KNOWN-ISSUES-DETAIL.md`, with a recommendation for each; the release waits for your word. Also: your app playbook lessons go on `main`, then `main` is merged into the branches; video work is on `video-support` (#271); the limits review (`docs/LIMITS.md`) and `docs/TASKS-NO-PHOTOS.md`. The first real proof that tagging still works with the tag rules is the 1.0.1 tag (`docs/steps/RELEASE.md` steps 15 and 16).

**Check these first in a new session (not run or not seen):**
- **GitHub** (`gh run list --limit 3`): check the run for the last push. The last one seen on `main` passed (28 Dec, #291). The release branch is not on GitHub, so it has no run.
- **Slow tests:** **not run since #292 and #293** on `release-1.0.1`; run them before the release. Its quick tests passed after both (2,088, skipped 3).
- **Not seen or not run:** trial steps 22 to 24 (#277's type and date check, and uploads after a long idle spell, on real photos); a code review of #292 and #293; your other computer's `git pull` after #271; on `video-support`, a real ffmpeg download and the restart during it.
- **Seen, not looked into:** the test copy's log has `heartbeat not written: [Errno 28] No space left on device` (25 Dec, 09:45).
- **#280:** the deny rules have not been tested on their own (the hook stopped `rm` first).
- **Limits review (#261, #269):** inventory done (344 limits), measuring started: `docs/LIMITS.md`.
- **Left out of version 1 (#253, moved word for word to `NEXT-VERSION.md`):** Drive's old versions, start at login after a sign-out, #228 (**Open full size** on HEIC and TIFF), the by-hand and by-eye screen checks.
- **Names to remove** on your real data; the hint under the computer's name (#225). The footer was seen on 20 Dec.

The order for version 1 (*Build order*):

1. **The screen check:** done, apart from 5+ computers and dark theme (#198).
2. **Real-service checks:** Drive space on the real Drive only; the rest are left out of version 1 (#253).
3. **Trial on your two computers:** done (the external drive trial is finished).
4. **Release (step 10):** done, 19 Dec (`docs/archive/RELEASE-STEPS-1.0.0.md`).

## Open bugs

All are in `docs/KNOWN-ISSUES.md`, with details in `KNOWN-ISSUES-DETAIL.md`. The ones that matter now:
- **An installed `pillow` is never upgraded** (#291).
- **Two short display slips** after a Review decision (*idle* status, stale Review line; #254).
- **Flickr's answer lost on an upload** (26 to 28 Dec): an idle connection was reused. Fixed on `release-1.0.1` (#293), **not released**; the PNG case (#256) is likely the same cause. Update `KNOWN-ISSUES.md` with the release.
- **A first scan can stick** until FlickrSync restarts (18 Dec, unexplained; logging added, #243).
- **A *Finish about* date days away** for a few files on an idle computer.
- **The top banner says Ready** while files are still unchecked (`NEXT-VERSION.md`).
- A name in a **file name**, a caption or a video still reaches Flickr; a photo's location goes too (`NEXT-VERSION.md`).

## Waiting on you

- **Clean-up left to you:** the sample photos on Flickr (tag `drivetest`: the 30 + 2 drive-test uploads and the 2 of 19 Dec); `Testing\20261211\originals` (not on the list) is still there. The other local test folders and `pc2-state.json` are gone.
- **Old name tags (optional):** change `flickrsync:by=<name>` to `b9bba3` (24) or `0dd4a7` (6) on Flickr.
- **Build-process task, Stage 4** waits for "apply".
- **Limits review (#269):** the size budgets assumed 200,000 library items; the real library has 332,697. Raising them is recommended once the rest is measured.

## Tests

- **Quick tests:** Python 3.14 (`py -3.14`; plain `python` here is 3.10, where four files fail on the version check). GitHub runs them and the document check on every push (#197).

## Working notes

- **After a code change,** restart FlickrSync (**Settings → Restart**).
- **A test copy:** `set "FLICKRSYNC_DATA=C:\Users\acapi\Documents\personal\Cedarwood\Testing\20261214\test-data"` then `py -3.14 run.py` in Command Prompt; keep Start at login off.
- **Lots of data:** `Start busy demo.cmd` (port 8766 while your real FlickrSync runs).
- **Commands:** `/pickup`, `/start-step`, `/fix-bug`, `/add-feature`, `/change-design`, `/safety-review`, `/busy-demo`, `/wrapup`; the `code-reviewer` agent takes a pack from `python tools/review_pack.py`.
- **Public repository (#230):** in a new clone run `git config core.hooksPath .githooks` (`docs/PUBLIC-REPOSITORY.md`).

## Where things are

- Specification: `docs/PLAN.md` and `docs/plan/`. Decisions: `docs/DECISIONS.md`. Problems: `docs/KNOWN-ISSUES.md` and `KNOWN-ISSUES-DETAIL.md`. History and old lessons: `docs/archive/` (nothing is dropped from a document: it is moved there word for word, #236).
- **Your setup:** two Windows computers with Google Drive for desktop on one account, a Flickr library over 1 TB, external drives. Defaults: up to 4 parallel uploads, private, oldest first, claim wait 10 minutes, 2 GB backup cap.
