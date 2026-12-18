# Status

**As of 18 Dec 2026.** Build steps 0 to 8 are done, and the dashboard (step 9) is built and screen-checked. The real-service checks are under way. **Version 1 is Windows only** (decision #191).

## Done

- **Steps 0 to 9 and 11:** built, committed and code reviewed (#215 to #218, #220, #222 and #223 reviewed; the last round of fixes not reviewed again). No real app has called the local API yet. 9d-4 (a second computer): yours is set up and has uploaded; the Known drives card is not yet tried.
- **People data:** the test-account check passed for made-up samples (#207 to #209). A check on your own tagged photos then found your name going out as a tag.
- **12 Dec:** **Names to remove** (#217) and the review fixes (#218). Your Flickr library was read (332,337 items); `wire` passed on your 25 test files; duplicate detection held back all 6 already-on-Flickr files.
- **Also built (12 Dec):** the new Review rule (#220, changed by #228), the status saying why it waits before an upload (#222), and **Open full size** in Review (#223).
- **First real upload, checked (13 Dec):** 24 test files uploaded; private, no names in tags or titles; `realcheck.py original` passed on downloaded JPEG, PNG, TIFF and HEIC files (Flickr keeps a TIFF as a JPEG); the samples are deleted from Flickr.
- **Second computer (13 Dec):** on the right account; it uploaded 6 test files and matched 3 already on Flickr (seen in the shared folder). One JPG failed twice (connection aborted), then went up.
- **14 Dec:** new uploads are tagged with the computer ID, not its name (#225; spec v1.11). The 30 files uploaded before still carry the names.
- **15 and 16 Dec:** a size check caused a duplicate upload (deleted by hand): Flickr gives no true size. Name-only matches are now compared by picture (#228, #229; built and code reviewed). Decisions 138 to 177 archived.
- **Public repository (16 Dec, #230):** noreply commit email, a pre-commit secrets check, GitHub secret scanning and push protection on (its one alert was a made-up test value, closed). README rewritten.

## In progress

- **Picture check (#228) tried in the real app (18 Dec, #233):** passed with uploads paused: a same picture with a changed date went to Review (0.3), a different picture was ruled out (15.1, 55.1, 57.1), a file with no twin was treated as new, nothing uploaded. Steps: `docs/steps/PICTURE-CHECK.md` (done).
- **External drive:** the picture check is done and the steps stop after every input step (#234). The trial drive is **`J:`** (USB; removable to the app); read `X:` in the file as `J:`. Step A.6's copy is done: `J:\FlickrSyncDriveTest` has 33 files (30 not on Flickr, 3 HEIC that are), checked. A.1 to A.5, A.7 not run.
- **Trial on your two computers:** the small folders are done; the external drive steps are agreed (#226).

## Next

**Pick up here:** with your photos and `J:` plugged in, section A of `docs/steps/EXTERNAL-DRIVE.md`, which updates both computers (#225). Without them, `docs/TASKS-NO-PHOTOS.md`: next is the offer to add the Flickr notice to the mockup (Settings tab, bottom). Your real app has no folders, so it shows Setup step 8 and uploads nothing.

**Check these first in a new session (not run or not seen):**
- **GitHub** (`gh run list --limit 3`): check the run for the push of this wrap-up (the commits since the last pushed run are docs only); those before passed.
- **#228:** compared on real photos (done, #233). Not yet seen: **Open full size** on HEIC and TIFF; the code-review fixes were not reviewed again. Setup's final check may be slow for a file with many namesakes.
- **Names to remove:** the #218 box changes were seen in the busy demo; not on your real data.
- **In the running app:** the waiting status (#222) at the next real upload; **Open full size** with HEIC and TIFF (a JPG opened, #223); the `match_notes` rows behind the log lines (#227).
- **Second computer:** the tags and privacy of its 6 uploads on Flickr (**Names to remove** shows your list: confirmed).
- **The hint** under the computer's name (#225): unseen.
- **By hand:** the new-computer banner's two buttons, Setup after **This is a new computer**, and step 5 with a real account.
- **By eye:** Overview folders line and **Now: N at a time**; Skipped, a refused upload scrolls into view; Folders, Edit tags and Cancel the rest; Review, bulk questions and Show more; Backups, red warning and automatic recovery; Setup, restore box, HEIC not installed, change-location question, final check and step 11; Settings, computer tables, other apps and a ready package.

The order for version 1 (*Build order*):

1. **The screen check:** done, apart from what waits (5+ computers and dark theme, #198).
2. **Real-service checks:** Drive space on the real account, Drive's old versions, start at login after a sign-out. Some wait (#199).
3. **Trial on your two computers:** a small folder first, then an external drive.
4. **Release (step 10):** README (done), the Flickr notice in the dashboard, version 1.0.0, migrations, slow tests, tag.

## Open bugs

All are in `docs/KNOWN-ISSUES.md`. The ones that matter now:
- **The top banner says Ready** while files are still unchecked, and nothing says checking waits for power (`NEXT-VERSION.md`).
- A name in a **file name** (Flickr shows it as the title), a caption or a video still reaches Flickr.
- A folder doesn't follow its drive to a new letter (#196).
- **Skipped tab buttons:** a second upload is still possible in a narrow window.

## Waiting on you

- **Old name tags (optional):** on Flickr, change `flickrsync:by=<name>` to `b9bba3` (this PC's 24) or `0dd4a7` (second PC's 6). Leave the `sha1` tag.
- **Clear up the test:** delete `Testing\20261214\test-data`, `Testing\20261211\photos`, `H:\My Drive\test_20261211_001`, `Testing\20261215\first-flickr` (your downloads), `Documents\personal\Cedarwood\Debug\20261215` (PC 2's data copy) and the sample photos on the test Flickr account.
- **Old versions:** check the test account's Storage total (0.28 GB), then `versions --cleanup`.
- **9e-2a (#180, #181):** should a requested file that a local app later moves or deletes be followed?
- **9e-1 (#178):** should the three answers the spec doesn't cover change, and should a pairing request show outside Settings?
- **9d-4c:** the Known drives card, tried in section D of `docs/steps/EXTERNAL-DRIVE.md`.
- **Build-process task, Stage 4** waits for "apply".

## Tests

- **All 1,969 tests passed, slow ones included** (16 Dec, with #228). Quick tests with #230: 1,974 run, 3 skipped. No app code changed since.
- GitHub runs the quick tests and the document check on every push (#197).

## Working notes

- **After a code change,** restart FlickrSync (**Settings → Restart**).
- **A test copy:** `set "FLICKRSYNC_DATA=C:\Users\acapi\Documents\personal\Cedarwood\Testing\20261214\test-data"` then `py -3.14 run.py` in Command Prompt; keep Start at login off. Steps: `REAL-SERVICE-CHECKS.md`. `REAL-SERVICE-CHECKS.md` and older steps files still show `C:\` paths.
- **Lots of data:** `Start busy demo.cmd` (port 8766 while your real FlickrSync runs).
- **Commands:** `/pickup` (start of a session: where we left off), `/start-step`, `/fix-bug`, `/add-feature`, `/change-design`, `/safety-review`, `/busy-demo`, `/wrapup`; the `code-reviewer` agent takes a pack from `python tools/review_pack.py`.
- **Public repository (#230):** a pre-commit hook checks for secrets; in a new clone run `git config core.hooksPath .githooks`. See `docs/PUBLIC-REPOSITORY.md`.
- **Away from your photos:** the task list and its status are in `docs/TASKS-NO-PHOTOS.md`.

## Where things are

- Specification: `docs/PLAN.md` and `docs/plan/`. Decisions: `docs/DECISIONS.md`. Problems: `docs/KNOWN-ISSUES.md`. History: `docs/archive/`.
- **Your setup:** two Windows computers with Google Drive for desktop on one account, a Flickr library over 1 TB, external drives. Defaults: up to 4 parallel uploads, private, oldest first, claim wait 10 minutes, 2 GB backup cap.
