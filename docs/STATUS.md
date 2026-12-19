# Status

**As of 19 Dec 2026.** Build steps 0 to 9 and 11 are done. The real-service checks and the external drive trial are under way. **Version 1 is Windows only** (decision #191).

## Done

- **Steps 0 to 9 and 11:** built, committed and code reviewed (#215 to #218, #220, #222, #223; the last round of fixes not reviewed again). No real app has called the local API yet.
- **People data:** made-up samples passed (#207 to #209); your own tagged photos then showed your name going out as a tag, fixed by **Names to remove** (#217, #218).
- **12 to 16 Dec:** first real uploads checked, the Review rule and waiting status (#220 to #229), uploads tagged with the computer ID (#225), public repository (#230). Moved text: `docs/archive/STATUS-history.md`.
- **18 Dec:** picture check tried in the real app, passed with uploads paused (#233). Known-issue details moved to `KNOWN-ISSUES-DETAIL.md` (#235).
- **External drive trial (18 Dec; `docs/steps/EXTERNAL-DRIVE.md`; the drive is `J:` on PC 1, `E:` on PC 2):** A, B and D passed. 30 files uploaded, 3 matched, all private with the right tags, no names (HEIC, JPG, video). PC 2 added the drive from the Known drives card, uploaded nothing twice, then 2 new files (tag `0dd4a7`). C.4 (eject while uploading) wasn't tried. C.2's failure (a drive that comes back isn't noticed) is fixed (#242, #249).

- **18 Dec (version 1 is one folder on an external drive, #239):** item 2 built: an upload-once drive is noticed offline and back within a minute, **Rescan** works while Offline, a folder follows its drive to a new letter, new **Full rescan** button, Folders page changes (#240, #241, #242). Item 7: an interrupted upload's 30-minute wait now counts across restarts (#244). Item 1: not fixed, the watchdog and scan log lines will show the cause next time (#243). Code reviewed, findings fixed (#245). All pushed.
- **19 Dec (item 2 on the real drive, #249):** passed: offline and back, a new letter (`J:` to `K:`), 2 files uploaded private with the right tags. Section E and the eject-while-uploading check wait until after 1.0.0 (#248), item 7's trial too (#247). Steps: `DRIVE-FIXES-TRIAL.md`. Slow tests passed (2,008, skipped 2).

## In progress

- **Remaining before 1.0.0 (#239):** item 2 passed on the real drive (19 Dec, #249); item 7's real trial waits for after 1.0.0 (#247). Items 6 (banner says Ready) and 5 (*Finish about*) are left out of version 1 (#250), as are items 3 and 4 and the rest.
- **Section F and G are the last trial steps** (the real folder, 19 Dec): the folder `K:\<your iPhone folder>\2026-10` is added as Upload once (339 files, 36 already on Flickr). Review decided (all 4 uploaded as new). 21 files uploaded and 5 checked on Flickr: private, right tags, no names. Uploads are **paused** with 279 left (246 photos, 33 videos, 1.86 GB); estimate 30 to 45 minutes after **Resume uploads**. Section E and C.4 wait until after 1.0.0 (#248).

## Next

**Pick up here:** `EXTERNAL-DRIVE.md` section G step 5: **Resume uploads** and let the rest run, then I check the 3 videos on Flickr (a step to add, with your yes). Without the drive, `docs/TASKS-NO-PHOTOS.md`.

**Check these first in a new session (not run or not seen):**
- **GitHub** (`gh run list --limit 3`): the last push's run passed; the doc edits of this session are committed with the wrap-up, so check the run of that push.
- **Slow tests** (`py -3.14 tools/run_tests.py --slow`): passed 19 Dec after items 2 and 7 (2,008 tests, skipped 2, 8½ minutes). Run them again before the release tag.
- **#228:** **Open full size** on HEIC and TIFF not yet seen; the review fixes were not reviewed again.
- **Names to remove** on your real data; the waiting status (#222) at a real upload (the `match_notes` rows were checked 19 Dec and match, #250); the hint under the computer's name (#225).
- **By hand:** the new-computer banner's buttons, Setup after **This is a new computer**, step 5 with a real account.
- **By eye:** Overview folders line; Skipped scroll; Folders Edit tags; Review bulk questions; Backups red warning; Setup restore box and final check; Settings tables.

The order for version 1 (*Build order*):

1. **The screen check:** done, apart from 5+ computers and dark theme (#198).
2. **Real-service checks:** Drive space, Drive's old versions, start at login after a sign-out. Some wait (#199).
3. **Trial on your two computers:** small folders done; the external drive under way.
4. **Release (step 10):** README (done), the Flickr notice, version 1.0.0, migrations, slow tests, tag.

## Open bugs

All are in `docs/KNOWN-ISSUES.md`, with details in `KNOWN-ISSUES-DETAIL.md`. The ones that matter now:
- **A first scan can stick** until FlickrSync restarts (18 Dec, unexplained; logging added, #243).
- **A *Finish about* date days away** for a few files on an idle computer.
- **The top banner says Ready** while files are still unchecked (`NEXT-VERSION.md`).
- A name in a **file name**, a caption or a video still reaches Flickr; a photo's location goes too (`NEXT-VERSION.md`).

## Waiting on you

- **Page footer with Flickr's notice (#251):** mockup, `DESIGN.md` and the dashboard plan are done. Look at the mockup and say "go" to build it in the dashboard (it blocks 1.0.0; the README already has the notice). Then a test that no Flickr image reaches the data folder.
- **Press Resume uploads** (section G step 5) when you are back, and say "resumed". The people-data gap is deferred with a README and Flickr-notice line (agreed).
- **Delete** `G:\My Drive\Cedarwood\Testing\pc2-state.json` when the trial ends; **clear up the test:** `Testing\20261214\test-data`, `Testing\20261211\photos`, `H:\My Drive\test_20261211_001`, `Testing\20261215\first-flickr`, `Documents\personal\Cedarwood\Debug\20261215`, and the sample photos on Flickr (including the 30 + 2 drive-test uploads and the 2 of 19 Dec: tag `drivetest`).
- **Old name tags (optional):** change `flickrsync:by=<name>` to `b9bba3` (24) or `0dd4a7` (6) on Flickr.
- **Old versions:** check the test account's Storage (0.28 GB), then `versions --cleanup`.
- **9e-2a (#180, #181)** and **9e-1 (#178):** open questions on the local API.
- **Build-process task, Stage 4** waits for "apply".

## Tests

- **2,008 quick tests pass on Python 3.14** (18 Dec; plain `python` here is 3.10, where four files fail on the version check: use `py -3.14`). The slow ones were last run on 16 Dec (1,969, with #228) and not since items 2 and 7. GitHub runs the quick tests and the document check on every push (#197).

## Working notes

- **After a code change,** restart FlickrSync (**Settings → Restart**).
- **A test copy:** `set "FLICKRSYNC_DATA=C:\Users\acapi\Documents\personal\Cedarwood\Testing\20261214\test-data"` then `py -3.14 run.py` in Command Prompt; keep Start at login off.
- **Lots of data:** `Start busy demo.cmd` (port 8766 while your real FlickrSync runs).
- **Commands:** `/pickup`, `/start-step`, `/fix-bug`, `/add-feature`, `/change-design`, `/safety-review`, `/busy-demo`, `/wrapup`; the `code-reviewer` agent takes a pack from `python tools/review_pack.py`.
- **Public repository (#230):** in a new clone run `git config core.hooksPath .githooks` (`docs/PUBLIC-REPOSITORY.md`).

## Where things are

- Specification: `docs/PLAN.md` and `docs/plan/`. Decisions: `docs/DECISIONS.md`. Problems: `docs/KNOWN-ISSUES.md` and `KNOWN-ISSUES-DETAIL.md`. History and old lessons: `docs/archive/` (nothing is dropped from a document: it is moved there word for word, #236).
- **Your setup:** two Windows computers with Google Drive for desktop on one account, a Flickr library over 1 TB, external drives. Defaults: up to 4 parallel uploads, private, oldest first, claim wait 10 minutes, 2 GB backup cap.
