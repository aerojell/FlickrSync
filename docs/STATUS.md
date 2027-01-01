# Status

**As of 1 Jan 2027.** Build steps 0 to 9 and 11 are done. **Version 1.0.1 is released** (tag `v1.0.1`, notes in `docs/RELEASE-NOTES-1.0.1.md`). **Version 1 is Windows only** (decision #191).

## Done

- **Steps 0 to 9 and 11:** built, committed and code reviewed (#215 to #218, #220, #222, #223; the last round of fixes not reviewed again). No real app has called the local API yet.
- **People data:** made-up samples passed (#207 to #209); your own tagged photos then showed your name going out as a tag, fixed by **Names to remove** (#217, #218).
- **12 to 18 Dec:** first uploads, Review rule, public repository, picture check (#220 to #235): `docs/archive/STATUS-history.md`.
- **18 to 23 Dec:** the external drive trial, then 1.0.0 released; video support approved and partly built; MIT licence (#239 to #272). Text in `docs/archive/STATUS-history.md`.
- **23 Dec (#271):** `main` runs the 1.0.0 code again: with ffmpeg missing, the unreleased Setup step 3 paused every upload, photos included.
- **24 to 26 Dec (#280 to #282, #284 to #287):** delete and force-push blocks, protected `main`, a test fix and the rules for steps (`docs/STEPS-RULES.md`). Text in `docs/archive/STATUS-history.md`.
- **27 Dec (#288 to #290):** clearer skills, release steps for any version (`docs/steps/RELEASE.md`), and code rules in `.claude/rules/` so less loads in every session. Text in `docs/archive/STATUS-history.md`.
- **28 Dec (#291):** release tags (`v*`) are protected and Dependabot alerts are on (no alerts). It can't see `pillow`, `pillow-heif` or ffmpeg (`docs/PUBLIC-REPOSITORY.md`).
- **31 Dec (#301):** every old database format now has a sample that the tests upgrade (`tests/old_databases/`). Tests and documents only; merged into `main`, the app code is unchanged.
- **1 Jan (#303):** `/pickup` reads `docs/lessons.md`, and a lesson that repeats becomes a rule. Documents and a skill only; the app code is unchanged.
- **1 Jan (#304):** what loads in every session may be up to 16,500 bytes (15,279 now).
- **1 Jan (#307):** dashboard tests run with the engine stopped, which ends the random failures on Windows. Tests only; the app code is unchanged.

## In progress

- **Nothing.** 1.0.1 (#300) was released on 31 Dec, all steps of `docs/steps/RELEASE.md` done; results in `docs/releases/1.0.1.md`. Both computers run it.
- **The screen says why it is waiting (#302)** is built on the `next-release` branch, for the next release. It fixes the three status and finish-date bugs below. The code review's five findings (1 Jan) are fixed there too.
- **Uploads go on after Flickr's upload limit (#305)** is built on the `next-release` branch, for the next release: one small file is tried every hour, and **Pause** then **Resume uploads** tries sooner.
- **More fixes before the next release (#308),** on `next-release`: the release review's small points are in. Next: the restore copy case (#296), `pillow` never upgraded (#291), Flickr's *duplicate detected*. Each starts with a plan for your "go". The release itself is on hold at step 2 (`docs/releases/1.0.2.md`).
- **Video support** is on the `video-support` branch, not released (#271). `main` (1.0.1) is merged in; one test fails there, as expected: without ffmpeg, photos do not upload. Fix it before releasing that branch.

## Next

**Pick up here:** the fixes of #308, in their order. After the release: the limit raises (#269) or video support (first the failing test). Also `docs/TASKS-NO-PHOTOS.md`.

**Check these first in a new session (not run or not seen):**
- **GitHub** (`gh run list --limit 3`): check the run for the last push (the wrap-up's). The 1.0.1 runs on `main` and the tag passed.
- **Not seen or not run:** the retry limits in the app (#299); on `video-support`, the slow tests since `main` was merged in, a real ffmpeg download and the restart during it.
- **Seen, not looked into:** the test copy's log has `heartbeat not written: [Errno 28] No space left on device` (25 Dec 09:45, 29 Dec 17:42).
- **#280:** the deny rules have not been tested on their own (the hook stopped `rm` first).
- **Limits review (#261, #269):** all groups have verdicts in `docs/LIMITS.md` (30 Dec), many modelled, not measured; recheck a figure before changing its limit. No limit changed except the match cap (#295).
- **Left out of version 1 (#253, moved word for word to `NEXT-VERSION.md`):** Drive's old versions, start at login after a sign-out, #228 (**Open full size** on HEIC and TIFF), the by-hand and by-eye screen checks.
- **Names to remove** on your real data; the hint under the computer's name (#225). The footer was seen on 20 Dec.

## Open bugs

All are in `docs/KNOWN-ISSUES.md`, with details in `KNOWN-ISSUES-DETAIL.md`. The ones that matter now:
- **Restore copy:** after a database restore a local copy could be uploaded (#296).
- **An installed `pillow` is never upgraded** (#291).
- **Two short display slips** after a Review decision (*idle* status, stale Review line; #254). Fixed on the branch (#302).
- **A first scan can stick** until FlickrSync restarts (18 Dec, unexplained; logging added, #243).
- **A *Finish about* date days away** for a few files on an idle computer. Fixed on the branch (#302).
- **The top banner says Ready** while files are still unchecked (`NEXT-VERSION.md`). Fixed on the branch (#302).
- A name in a **file name**, a caption or a video still reaches Flickr; a photo's location goes too (`NEXT-VERSION.md`).

## Waiting on you

- **Your real app is paused** on this computer: press **Resume uploads** when you like.
- **1.0.1 release page:** its three links to other documents likely don't work; say if they should be edited.
- **Clean-up left to you:** the sample photos on Flickr (tag `drivetest`: the 30 + 2 drive-test uploads and the 2 of 19 Dec); `Testing\20261211\originals` (not on the list) is still there. The other local test folders and `pc2-state.json` are gone.
- **Old name tags (optional):** change `flickrsync:by=<name>` to `b9bba3` (24) or `0dd4a7` (6) on Flickr.
- **Build-process task, Stage 4** waits for "apply".
- **Limits (#269):** say which raises to make (`docs/LIMITS.md`, *Findings so far*); recommended after 1.0.1.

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
