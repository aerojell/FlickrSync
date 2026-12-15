# Status

**As of 14 Dec 2026.** Build steps 0 to 8 are done, and the dashboard (step 9) is built and screen-checked. The real-service checks are under way. **Version 1 is Windows only** (decision #191).

## Done

- **Steps 0 to 9 and 11:** built, committed and code reviewed (#215 to #218, #220, #222 and #223 reviewed; the last round of fixes not reviewed again). No real app has called the local API yet. 9d-4 (a second computer): yours is set up and has uploaded; the Known drives card is not yet tried.
- **People data:** the test-account check passed for made-up samples (#207 to #209). A check on your own tagged photos then found your name going out as a tag.
- **12 Dec:** **Names to remove** (#217) and the review fixes (#218). Your Flickr library was read (332,337 items); `wire` passed on your 25 test files; duplicate detection held back all 6 already-on-Flickr files.
- **Also built (12 Dec):** the new Review rule (#220: a name-only match dated more than 48 h off stays only if the size is equal), the status saying why it waits before an upload (#222), and **Open full size** in Review (#223).
- **First real upload, checked (13 Dec):** 24 test files uploaded; private, no names in tags or titles; `realcheck.py original` passed on downloaded JPEG, PNG, TIFF and HEIC files (Flickr keeps a TIFF as a JPEG); the samples are deleted from Flickr.
- **Second computer (13 Dec):** on the right account; it uploaded 6 test files and matched 3 already on Flickr (seen in the shared folder). One JPG failed twice (connection aborted), then went up.
- **14 Dec:** new uploads are tagged with the computer ID, not its name (#225; spec v1.11). The 30 files uploaded before still carry the names. A Review match with a smaller Flickr copy was checked: that copy was uploaded in 2019, not by FlickrSync, and its signed-in **Original** equals the local file. It showed the size-check fault (*Open bugs*).

## In progress

- **Decision logging (#227):** planned, no code yet: log lines for size lookups and risky decisions, a header at each start, and a `match_notes` table (format 9). To be built and reviewed before the big upload.
- **Trial on your two computers:** the small folders are done. The external drive steps are agreed (#226); none is run yet.

## Next

**Pick up here:** your go for the decision logging (#227); then run the app and read the new size-lookup lines to confirm the size-check fault (*Open bugs*); then fix it; then section A of `docs/steps/EXTERNAL-DRIVE.md`, which updates both computers (#225).

**Check these first in a new session (not run or not seen):**
- **GitHub** (`gh run list --limit 3`): check the run for the last push, including the one the next push starts (the run for the 14 Dec wrap-up passed; the next one has not run).
- **Names to remove:** the #218 box changes were seen in the busy demo; not on your real data.
- **In the running app:** restart it, then the waiting status (#222) and **Open full size** (#223; HEIC and TIFF on real files).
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
- **The size check reads a small copy of the original** (14 Dec), so it confirms nothing and can lead to a duplicate upload (`KNOWN-ISSUES.md`). Not fixed.
- **The top banner says Ready** while files are still unchecked, and nothing says checking waits for power (`NEXT-VERSION.md`).
- A name in a **file name** (Flickr shows it as the title), a caption or a video still reaches Flickr.
- A folder doesn't follow its drive to a new letter (#196).
- **Skipped tab buttons:** a second upload is still possible in a narrow window.

## Waiting on you

- **Go for the decision logging (#227)**, the plan is in `docs/plan/` (*Resource use*, *Database design and footprint*, *Duplicate detection* 9).
- **The size check, before the external drive** (recommended: fix it first). **Proved 15 Dec** from PC 2's data: the Review card's "smaller on Flickr" was the 1024 px copy (213,046 bytes for item 55666471134); your signed-in **Original** of it is the same file as PC 2's local one (10,662,756 bytes, same SHA-1). PC 2's **Upload anyway** therefore made a **duplicate**, item 55707068275 (uploaded 13 Dec). You deleted it on Flickr by hand (15 Dec); FlickrSync never deletes. The other four Review decisions were checked against signed-in Originals and are right (two "same" match byte for byte; the two "upload" files are different shots). Next: the logging (#227), then the fix; a "better copy here" pill is not needed for this case.
- **Old name tags (optional):** on Flickr, change `flickrsync:by=<name>` to `b9bba3` (this PC's 24) or `0dd4a7` (second PC's 6). Leave the `sha1` tag.
- **Clear up the test:** delete `C:\FlickrSyncTest`, `C:\FlickrSyncTest-photos`, `H:\My Drive\test_20261211_001` `C:\FlickrSyncTest-first-flickr` (your downloads) and the sample photos on the test Flickr account.
- **Old versions:** look at the test account's Storage total (0.28 GB), then `versions --cleanup`.
- **9e-2a (#180, #181):** should a requested file that a local app later moves or deletes be followed?
- **9e-1 (#178):** should the three answers the spec doesn't cover change, and should a pairing request show outside Settings?
- **9d-4c:** the Known drives card, tried in section D of `docs/steps/EXTERNAL-DRIVE.md`.
- **Build-process task, Stage 4** waits for "apply". Branches `backup/before-*-20261202` can be deleted.

## Tests

- **All 1,950 tests pass, slow ones included** (2 skipped; Windows, Python 3.14, 14 Dec, with #225).
- GitHub runs the quick tests and the document check on every push (#197).

## Working notes

- **After a code change,** restart FlickrSync (**Settings → Restart**).
- **A test copy:** `set "FLICKRSYNC_DATA=C:\FlickrSyncTest"` then `py -3.14 run.py` in Command Prompt; keep Start at login off. Steps: `REAL-SERVICE-CHECKS.md`.
- **Lots of data:** `Start busy demo.cmd` (port 8766 while your real FlickrSync runs).
- **Commands:** `/start-step`, `/fix-bug`, `/add-feature`, `/change-design`, `/safety-review`, `/busy-demo`, `/wrapup`; the `code-reviewer` agent takes a pack from `python tools/review_pack.py`.
- **Deferred ideas:** `docs/NEXT-VERSION.md`.

## Where things are

- Specification: `docs/PLAN.md` and `docs/plan/`. Decisions: `docs/DECISIONS.md`. Problems: `docs/KNOWN-ISSUES.md`. History: `docs/archive/`.
- **Your setup:** two Windows computers with Google Drive for desktop on one account, a Flickr library over 1 TB, external drives. Defaults: up to 4 parallel uploads, private, oldest first, claim wait 10 minutes, 2 GB backup cap.
