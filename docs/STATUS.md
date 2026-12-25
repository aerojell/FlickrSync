# Status

**As of 24 Dec 2026.** Build steps 0 to 9 and 11 are done. The external drive trial is done; **version 1.0.0 is released** (tag `v1.0.0`, GitHub Release and notes in `docs/RELEASE-NOTES-1.0.0.md`; the tag's GitHub run passed). **Version 1 is Windows only** (decision #191).

## Done

- **Steps 0 to 9 and 11:** built, committed and code reviewed (#215 to #218, #220, #222, #223; the last round of fixes not reviewed again). No real app has called the local API yet.
- **People data:** made-up samples passed (#207 to #209); your own tagged photos then showed your name going out as a tag, fixed by **Names to remove** (#217, #218).
- **12 to 18 Dec:** first uploads, Review rule, public repository, picture check (#220 to #235): `docs/archive/STATUS-history.md`.
- **19 Dec (later):** real folder and release work done (#250 to #256); full text moved word for word to `docs/archive/STATUS-history.md`.
- **20 to 22 Dec (#261 to #270):** video support approved (#267) and partly built (now on the `video-support` branch, #271); mockup, limits inventory (`docs/LIMITS.md`), `CLAUDE.md` rewrite. Text in `docs/archive/STATUS-history.md`.
- **23 Dec (#272):** the repository has an MIT `LICENSE`.
- **23 Dec (#271):** `main` runs the 1.0.0 code again: with ffmpeg missing, the unreleased Setup step 3 paused every upload, photos included.
- **19 Dec (release 1.0.0, #257 to #260):** released; text moved to `docs/archive/STATUS-history.md`.
- **24 Dec (#280):** settings and a hook (`tools/hook_never.py`) stop Claude deleting files, force pushing, discarding work or skipping the commit check. If every command is refused, the hook is broken: run `py -3.14 tools/run_tests.py hook_never`.
- **24 Dec (#281):** GitHub refuses force pushes to `main` and its deletion (ruleset **Protect main**, read back with `gh api`).
- **24 Dec (#282):** the `test_people` test that failed on the #280 push now stops the engine first.

## In progress

- **Branch `release-1.0.1`, not ready to release:** the pause is kept over restarts, one file is no longer retried for ever (#273, #274), and a file is sent only if its bytes match its fingerprint (#277). The fix for copies (#279) has faults, listed below. Not on `main`, so not released.

## Next

**Pick up here:** branch `release-1.0.1` (#278). A second review of #279 found two real faults in the fix for copies, both confirmed in the code, plus smaller ones: `KNOWN-ISSUES-DETAIL.md`, *Copies of a file*. Nothing is fixed yet. On your go: a failing test for each, then the fix, then the full tests. After that a try in the running app, then more known issues (each on its own branch, #275) or the release. The branch is on this computer only, not pushed. Video work is on `video-support` (#271; `docs/plan/23-video-support.md`, section 7). Also the limits review (step 2 of `docs/LIMITS.md`) and `docs/TASKS-NO-PHOTOS.md`.

**Check these first in a new session (not run or not seen):**
- **GitHub** (`gh run list --limit 3`): check the run for the last push. The last on `main` passed (24 Dec). The release branch is not on GitHub, so it has no run.
- **Slow tests:** passed 24 Dec on `main` (2,027 tests with the quick ones, skipped 2) and on this branch before #280 to #282 came in (2,064). Run them again after the copy fixes.
- **#280:** the deny rules have not been tested on their own (the hook stopped `rm` first). The #282 cause is inferred, so passing runs don't prove it.
- **Not seen or not run:** the kept pause and the sent-bytes check in a running app or a test copy; #277's type and date check against your real photos (needs drive `K:`); your other computer's `git pull` and restart after #271; a real download of ffmpeg from the Setup button (video branch), and the restart during it.
- **Limits review (#261, #269):** inventory done (344 limits), measuring started: `docs/LIMITS.md`.
- **Left out of version 1 (#253, moved word for word to `NEXT-VERSION.md`):** Drive's old versions, start at login after a sign-out, #228 (**Open full size** on HEIC and TIFF), the by-hand and by-eye screen checks.
- **Names to remove** on your real data; the hint under the computer's name (#225). The footer was seen on 20 Dec.

## Open bugs

All are in `docs/KNOWN-ISSUES.md`, with details in `KNOWN-ISSUES-DETAIL.md`. The ones that matter now:
- **Two short display slips** after a Review decision (*idle* status, stale Review line; #254).
- **A first scan can stick** until FlickrSync restarts (18 Dec, unexplained; logging added, #243).
- **A *Finish about* date days away** for a few files on an idle computer.
- **The top banner says Ready** while files are still unchecked (`NEXT-VERSION.md`).
- A name in a **file name**, a caption or a video still reaches Flickr; a photo's location goes too (`NEXT-VERSION.md`).

## Waiting on you

- **Fix the review findings** on `release-1.0.1`: recommended, all of them, before any release. Keep uploads paused if you run that branch before then.
- **Release 1.0.1:** after those fixes, when you say "release". Until then, on `main` a restart still ends the pause: press **Pause uploads** again after one.
- **Steps files** that say a restart ends the pause (`EXTERNAL-DRIVE.md`, `PICTURE-CHECK.md`, `DRIVE-FIXES-TRIAL.md`): change them on your yes.
- **Tag protection and Dependabot alerts:** yes or no (recommended: both).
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
