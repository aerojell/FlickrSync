# Status

**As of 18 Dec 2026.** Build steps 0 to 9 and 11 are done. The real-service checks and the external drive trial are under way. **Version 1 is Windows only** (decision #191).

## Done

- **Steps 0 to 9 and 11:** built, committed and code reviewed (#215 to #218, #220, #222, #223; the last round of fixes not reviewed again). No real app has called the local API yet.
- **People data:** made-up samples passed (#207 to #209); your own tagged photos then showed your name going out as a tag, fixed by **Names to remove** (#217, #218).
- **12 and 13 Dec:** your Flickr library read (332,337 items); new Review rule (#220, #228), waiting status (#222), **Open full size** (#223). First real upload checked: 24 files private, no names; `realcheck.py original` passed on JPEG, PNG, TIFF and HEIC. Second computer set up and uploaded 6 files.
- **14 to 16 Dec:** uploads tagged with the computer ID, not its name (#225). A size check caused a duplicate, so name-only matches are compared by picture (#228, #229). Public repository with a secrets check (#230).
- **18 Dec:** picture check tried in the real app, passed with uploads paused (#233). Known-issue details moved to `KNOWN-ISSUES-DETAIL.md` (#235).
- **External drive trial (18 Dec; `docs/steps/EXTERNAL-DRIVE.md`; the drive is `J:` on PC 1, `E:` on PC 2):** A, B and D passed. 30 files uploaded, 3 matched, all private with the right tags, no names (HEIC, JPG, video). PC 2 added the drive from the Known drives card, uploaded nothing twice, then 2 new files (tag `0dd4a7`). C.4 (eject while uploading) wasn't tried. C.2 failed: a drive that comes back isn't noticed (`KNOWN-ISSUES.md`).

- **18 Dec (version 1 is one folder on an external drive, #239):** item 2 built: an upload-once drive is noticed offline and back within a minute, **Rescan** works while Offline, a folder follows its drive to a new letter, new **Full rescan** button, Folders page changes (#240, #241, #242). Item 7: an interrupted upload's 30-minute wait now counts across restarts (#244). Item 1: not fixed, the watchdog and scan log lines will show the cause next time (#243). Code reviewed, findings fixed (#245). All pushed.

## In progress

- **Remaining before 1.0.0 (#239):** the real-drive trial of items 2 and 7 (not tried yet). Optional, last: item 6 (banner says Ready) and item 5 (*Finish about*), mockup first. Deferred: items 3 and 4 and the rest.
- **Section E is next, on PC 1,** with the drive moved back from PC 2. PC 2 would not eject it (Windows said a program uses it; Resource Monitor showed none; restarting FlickrSync didn't help). Unknown if it is out yet: ask where it is.
- **Steps file changed (18 Dec, your yes):** a pause before E's rescan (and a resume step after it); **Quick:** lines on C.3, D.4, D.5 and E.4; `J:` and `E:` for `X:`; D.3 "press the button on the card, pick nothing"; PC 2 pastes replaced by the saved-state command; pastes I can read replaced by "say done" (#246). A fresh rewrite of sections A to D is parked in `NEXT-VERSION.md`.

## Next

**Pick up here:** restart FlickrSync, then try items 2 and 7 with the real drive (unplug, replug, a different port or letter; press **Rescan for new files** while Offline). Then items 6 and 5 if wanted. Also open: `docs/steps/EXTERNAL-DRIVE.md`, section E (then F, the real folder, only after E). Without the drive, `docs/TASKS-NO-PHOTOS.md`.

**Check these first in a new session (not run or not seen):**
- **GitHub** (`gh run list --limit 3`): check the run for the push of this wrap-up; the run for the code push (items 1 and 7) was still running at wrap-up, the two before it passed.
- **Slow tests** (`py -3.14 tools/run_tests.py --slow`): not run since items 2 and 7 changed the engine, scan and uploader; run them before a release.
- **On PC 1,** if the folder still says **Offline**, restart FlickrSync and press **Pause uploads** at once (a restart ends the pause).
- **PC 2's saved state:** `curl.exe -s --create-dirs -o "G:\My Drive\Cedarwood\Testing\pc2-state.json" http://localhost:8765/api/state` on PC 2 lets PC 1 read it. Delete that file when done.
- **#228:** **Open full size** on HEIC and TIFF not yet seen; the review fixes were not reviewed again.
- **Names to remove** on your real data; the waiting status (#222) at a real upload; the `match_notes` rows (#227); the hint under the computer's name (#225).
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

- **Try items 2 and 7 with the real drive** (restart FlickrSync first). The people-data gap is deferred with a README and Flickr-notice line (agreed).
- **The steps-file changes** above (a yes, then I edit the file and list them).
- **Delete** `G:\My Drive\Cedarwood\Testing\pc2-state.json` when the trial ends; **clear up the test:** `Testing\20261214\test-data`, `Testing\20261211\photos`, `H:\My Drive\test_20261211_001`, `Testing\20261215\first-flickr`, `Documents\personal\Cedarwood\Debug\20261215`, and the sample photos on Flickr (including the 30 + 2 drive-test uploads).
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
