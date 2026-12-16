# Status

**As of 16 Dec 2026.** Build steps 0 to 8 are done, and the dashboard (step 9) is built and screen-checked. The real-service checks are under way. **Version 1 is Windows only** (decision #191).

## Done

- **Steps 0 to 9 and 11:** built, committed and code reviewed (#215 to #218, #220, #222 and #223 reviewed; the last round of fixes not reviewed again). No real app has called the local API yet. 9d-4 (a second computer): yours is set up and has uploaded; the Known drives card is not yet tried.
- **People data:** the test-account check passed for made-up samples (#207 to #209). A check on your own tagged photos then found your name going out as a tag.
- **12 Dec:** **Names to remove** (#217) and the review fixes (#218). Your Flickr library was read (332,337 items); `wire` passed on your 25 test files; duplicate detection held back all 6 already-on-Flickr files.
- **Also built (12 Dec):** the new Review rule (#220: a name-only match dated more than 48 h off stays only if the size is equal), the status saying why it waits before an upload (#222), and **Open full size** in Review (#223).
- **First real upload, checked (13 Dec):** 24 test files uploaded; private, no names in tags or titles; `realcheck.py original` passed on downloaded JPEG, PNG, TIFF and HEIC files (Flickr keeps a TIFF as a JPEG); the samples are deleted from Flickr.
- **Second computer (13 Dec):** on the right account; it uploaded 6 test files and matched 3 already on Flickr (seen in the shared folder). One JPG failed twice (connection aborted), then went up.
- **14 Dec:** new uploads are tagged with the computer ID, not its name (#225; spec v1.11). The 30 files uploaded before still carry the names.
- **15 Dec:** a Review card showed a 10.7 MB photo as 0.2 MB on Flickr. Proved: the size check reads Flickr's 1024 px copy, not the original, so PC 2's **Upload anyway** made a duplicate (you deleted it by hand). The other four Review decisions are right (checked against signed-in Originals). Logging planned (#227).

## In progress

- **Decision logging (#227):** built, tested and code reviewed (16 Dec), not yet seen in a real run: a log line per size lookup, a log line and a `match_notes` row for Review, possible-match, size-ruled and uploaded-after-ruling-out files, and a header at each start (`state.db` format 9: the first start after the update migrates it, with a backup).
- **Trial on your two computers:** the small folders are done. The external drive steps are agreed (#226); none is run yet.

## Next

**Pick up here:** follow `docs/steps/SIZE-CHECK-CONFIRM.md` (written 15 Dec, all six steps done 16 Dec: both size lookups got no size; **Open full size** opened a JPG; the waiting status #222 is to be checked at the next real upload) (restart the app, let it check files, read the new `size lookup` lines in `flickrsync.log` to confirm the cause, *Open bugs*); then fix the size check; then section A of `docs/steps/EXTERNAL-DRIVE.md`, which updates both computers (#225).

**Check these first in a new session (not run or not seen):**
- **GitHub** (`gh run list --limit 3`): the run for the last push (the `/pickup` command) passed. The decision-logging commit and its wrap-up passed. The run for the steps-file push was still running at wrap-up, and the run for the final wrap-up push starts after it: check both.
- **Names to remove:** the #218 box changes were seen in the busy demo; not on your real data.
- **In the running app:** restart it (the first start migrates `state.db` to format 9, with a backup; check that it opens and that `flickrsync.log` shows the start line and `size lookup` lines), then the waiting status (#222) and **Open full size** (#223; HEIC and TIFF on real files).
- **Second computer:** the tags and privacy of its 6 uploads on Flickr (**Names to remove** shows your list: confirmed).
- **The new hint** under the computer's name on Settings (#225): not seen in a browser.
- **By hand:** the new-computer banner's two buttons, Setup after **This is a new computer**, and step 5 with a real account.
- **By eye:** Overview folders line and **Now: N at a time**; Skipped, a refused upload scrolls into view; Folders, Edit tags and Cancel the rest; Review, bulk questions and Show more; Backups, red warning and automatic recovery; Setup, restore box, HEIC not installed, change-location question, final check and step 11; Settings, computer tables, other apps and a ready package.

The order for version 1 (*Build order*):

1. **The screen check:** done, apart from what waits (5+ computers and dark theme, #198).
2. **Real-service checks:** Drive space on the real account, Drive's old versions, start at login after a sign-out. Some wait (#199).
3. **Trial on your two computers:** a small folder first, then an external drive.
4. **Release (step 10):** README, version 1.0.0, migrations, slow tests, tag.

## Open bugs

All are in `docs/KNOWN-ISSUES.md`. The ones that matter now:
- **The size check reads a small copy of the original** (proved 15 Dec on two computers), so it confirms nothing and can lead to a duplicate upload (`KNOWN-ISSUES.md`). Not fixed.
- **The top banner says Ready** while files are still unchecked, and nothing says checking waits for power (`NEXT-VERSION.md`).
- A name in a **file name** (Flickr shows it as the title), a caption or a video still reaches Flickr.
- A folder doesn't follow its drive to a new letter (#196).
- **Skipped tab buttons:** a second upload is still possible in a narrow window.

## Waiting on you

- **Go for the size-check fix** once the new log lines confirm the cause; recommended before the external drive.
- **Old name tags (optional):** on Flickr, change `flickrsync:by=<name>` to `b9bba3` (this PC's 24) or `0dd4a7` (second PC's 6). Leave the `sha1` tag.
- **Clear up the test:** delete `Testing\20261214\test-data`, `Testing\20261211\photos`, `H:\My Drive\test_20261211_001`, `Testing\20261215\first-flickr` (your downloads), `Documents\personal\Cedarwood\Debug\20261215` (PC 2's data copy) and the sample photos on the test Flickr account.
- **Old versions:** look at the test account's Storage total (0.28 GB), then `versions --cleanup`.
- **9e-2a (#180, #181):** should a requested file that a local app later moves or deletes be followed?
- **9e-1 (#178):** should the three answers the spec doesn't cover change, and should a pairing request show outside Settings?
- **9d-4c:** the Known drives card, tried in section D of `docs/steps/EXTERNAL-DRIVE.md`.
- **Build-process task, Stage 4** waits for "apply". Branches `backup/before-*-20261202` can be deleted.

## Tests

- **All 1,964 tests pass, slow ones included** (2 skipped; Windows, Python 3.14, 16 Dec, with the decision logging #227). The code review of it found no important defects; its four minor points are dealt with.
- GitHub runs the quick tests and the document check on every push (#197).

## Working notes

- **After a code change,** restart FlickrSync (**Settings → Restart**).
- **A test copy:** `set "FLICKRSYNC_DATA=C:\Users\acapi\Documents\personal\Cedarwood\Testing\20261214\test-data"` then `py -3.14 run.py` in Command Prompt; keep Start at login off. Steps: `REAL-SERVICE-CHECKS.md`.
- **Lots of data:** `Start busy demo.cmd` (port 8766 while your real FlickrSync runs).
- **Commands:** `/pickup` (start of a session: where we left off), `/start-step`, `/fix-bug`, `/add-feature`, `/change-design`, `/safety-review`, `/busy-demo`, `/wrapup`; the `code-reviewer` agent takes a pack from `python tools/review_pack.py`.
- **Deferred ideas:** `docs/NEXT-VERSION.md`.

## Where things are

- Specification: `docs/PLAN.md` and `docs/plan/`. Decisions: `docs/DECISIONS.md`. Problems: `docs/KNOWN-ISSUES.md`. History: `docs/archive/`.
- **Your setup:** two Windows computers with Google Drive for desktop on one account, a Flickr library over 1 TB, external drives. Defaults: up to 4 parallel uploads, private, oldest first, claim wait 10 minutes, 2 GB backup cap.
