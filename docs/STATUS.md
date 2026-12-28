# Status

**As of 27 Dec 2026.** Build steps 0 to 9 and 11 are done. The external drive trial is done; **version 1.0.0 is released** (tag `v1.0.0`, notes in `docs/RELEASE-NOTES-1.0.0.md`). **Version 1 is Windows only** (decision #191).

## Done

- **Steps 0 to 9 and 11:** built, committed and code reviewed (#215 to #218, #220, #222, #223; the last round of fixes not reviewed again). No real app has called the local API yet.
- **People data:** made-up samples passed (#207 to #209); your own tagged photos then showed your name going out as a tag, fixed by **Names to remove** (#217, #218).
- **12 to 18 Dec:** first uploads, Review rule, public repository, picture check (#220 to #235): `docs/archive/STATUS-history.md`.
- **18 to 19 Dec, the external drive (decisions #239 to #249; full text in `docs/archive/STATUS-history.md`):** trial sections A to D passed on both computers; item 2 (a drive noticed offline and back, a folder following its drive to a new letter, **Full rescan**), item 7 (an interrupted upload's wait kept across restarts) and the watchdog logging are built and code reviewed; item 2 passed on the real drive. Section E and the eject-while-uploading check wait until after 1.0.0 (#247, #248).
- **19 Dec (later):** real folder and release work done (#250 to #256); full text moved word for word to `docs/archive/STATUS-history.md`.
- **20 to 22 Dec (#261 to #270):** video support approved (#267) and partly built (now on the `video-support` branch, #271); mockup, limits inventory (`docs/LIMITS.md`), `CLAUDE.md` rewrite. Text in `docs/archive/STATUS-history.md`.
- **23 Dec (#272):** the repository has an MIT `LICENSE`.
- **23 Dec (#271):** `main` runs the 1.0.0 code again: with ffmpeg missing, the unreleased Setup step 3 paused every upload, photos included.
- **19 Dec (release 1.0.0, #257 to #260):** released; text moved to `docs/archive/STATUS-history.md`.
- **24 to 26 Dec (#280 to #282, #284 to #287):** delete and force-push blocks, protected `main`, a test fix and the rules for steps (`docs/STEPS-RULES.md`). Text in `docs/archive/STATUS-history.md`.
- **27 Dec (#288 to #290):** clearer skills, release steps for any version (`docs/steps/RELEASE.md`), and code rules in `.claude/rules/` so less loads in every session. Text in `docs/archive/STATUS-history.md`.

## In progress

- **Branch `release-1.0.1`** (this computer only, not pushed, not released): `main` is merged in and the two faults in the fix for copies are fixed and reviewed (#283). Its own `STATUS.md` has the detail.
- **1.0.1 trial** (test copy in `Testing\20261224`, test account, closed): steps 1 to 16 passed. Step 17 not passed: `d2.jpg` was skipped as a copy, but Flickr's answer for `d1.jpg` was lost twice (26 and 27 Dec); it checks and retries when the copy is started again. The kept pause (#273) and the sent-bytes check (#277) work in the running app.
- **Tag protection and Dependabot alerts** (you said yes, 27 Dec): the steps are saved in `docs/steps/PROTECT-TAGS.md`; none reported done. Branch `protect-tags`.

## Next

**Pick up here:** step 1 of `docs/steps/PROTECT-TAGS.md`; then read both settings back, check `RELEASE.md` steps 15 and 16 still work (first real proof: the 1.0.1 tag), go through any alerts, say what Dependabot can't see (`pillow`, `pillow-heif`, ffmpeg), and add both to `docs/PUBLIC-REPOSITORY.md` and `DECISIONS.md`. After that, step 17 of `docs/steps/RELEASE-1.0.1-TRIAL.md`, on `release-1.0.1` (start the test copy with its step 3 command and check `d1.jpg`), then the release or more known issues (#275). Your app playbook lessons go on `main`, then `main` is merged into the branches. Video work is on `video-support` (#271). Also the limits review (`docs/LIMITS.md`) and `docs/TASKS-NO-PHOTOS.md`.

**Check these first in a new session (not run or not seen):**
- **GitHub** (`gh run list --limit 3`): check the run for the last push. The last on `main` passed (27 Dec, #290). The release branch is not on GitHub, so it has no run.
- **Slow tests:** passed 24 Dec on `release-1.0.1` with #283, and on `main` before the trial.
- **Not seen or not run:** trial steps 17 to 24 (the copy fixes in the app, and #277's type and date check on real photos); your other computer's `git pull` after #271; on `video-support`, a real ffmpeg download and the restart during it.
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
- **Two short display slips** after a Review decision (*idle* status, stale Review line; #254).
- **A small test photo lost Flickr's answer twice** (26 and 27 Dec, trial step 17; cause unknown, nothing logged; like #256).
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
