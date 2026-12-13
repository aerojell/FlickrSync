# Status

**As of 12 Dec 2026.** Build steps 0 to 8 are done, and the dashboard (step 9) is built and screen-checked. The real-service checks are under way. **Version 1 is Windows only** (decision #191).

## Done

- **Steps 0 to 9 and 11:** built, committed and code reviewed (#215 to #217 reviewed, fixes in #218; #218 itself is not reviewed). No real app has called the local API yet. 9d-4 (a second computer) is not yet tried on your two computers.
- **People data:** the test-account check passed for made-up samples (#207 to #209). A check on your own tagged photos then found your name going out as a tag.
- **12 Dec:** **Names to remove** (#217) and the review fixes (#218). Your Flickr library was read (332,337 items); `wire` passed on your 25 test files; duplicate detection held back all 6 already-on-Flickr files.
- **The second computer is set up** as far as step 10, on the wrong Flickr account; **Start upload now** is not pressed on either.

## In progress

- **First real upload:** not made. Stopped before **Start upload now** until the new Review rule is in (`docs/FIRST-UPLOAD.md`).
- **New Review rule: proposed, waiting for your yes** (not yet in the plan, mockup or code).
  - Photos matched only by name and pixel size, with both dates known and more than 48 h apart: equal file size goes to **Review** (today skipped); a different or unreported size rules the photo out, so the file uploads. **Why:** iPhone names repeat over the years.
  - A missing date, or a Flickr date equal to its upload time (give or take a time zone), stays in Review. Videos and date-taken matches don't change.
  - Sizes are compared for at most 6 candidates. **Option A** (recommended): beyond 6, rule out by date alone. B: keep in Review.
  - Review shows a "why" line on each candidate (**Same:** … **Different:** … **File size:** …); the card's top sentence becomes a count.
  - Steps: plan section, decision (you accept the duplicate risk) and Review mockup, then stop; code (`flickrcommon/match.py`, `catalog.py`, `review.py`, `review.js`, no database change); tests, code review, busy demo.

## Next

**Pick up here:** your answer on the new Review rule, then sections B onwards of `docs/FIRST-UPLOAD.md`.

**Check these first in a new session (not run or not seen):**
- **GitHub** (`gh run list --limit 3`): check the run for the last push; the one for the first-upload steps was still running at wrap-up.
- **`realcheck.py original`** (#215): not yet run on a file downloaded from Flickr. HEIC uploads are unchecked until then.
- **Code review:** not done on the #218 fixes.
- **Names to remove:** the #218 box changes were seen in the busy demo; not on your real data.
- **By hand:** the new-computer banner's two buttons, Setup after **This is a new computer**, and step 5 with a real account.
- **By eye:** Overview folders line and **Now: N at a time**; Skipped, a refused upload scrolls into view; Folders, Edit tags and Cancel the rest; Review, bulk questions and Show more; Backups, red warning and automatic recovery; Setup, restore box, HEIC not installed, change-location question, final check and step 11; Settings, computer tables, other apps and a ready package.

The order for version 1 (*Build order*):

1. **The screen check:** done, apart from what waits (5+ computers and dark theme, #198).
2. **Real-service checks:** one original looked at on Pro, Drive space on the real account, Drive's old versions, start at login after a sign-out. Some wait (#199).
3. **Trial on your two computers:** a small folder first, then an external drive.
4. **Release (step 10):** README, version 1.0.0, migrations, slow tests, tag.

## Open bugs

All are in `docs/KNOWN-ISSUES.md`. The ones that matter now:
- **Flickr often gives no file size** for older originals, so the size check can't confirm them (seen 12 Dec; a one-byte request got HTTP 429).
- **The top banner says Ready** while files are still unchecked, and nothing says checking waits for power (`NEXT-VERSION.md`).
- A name in a **file name** (Flickr shows it as the title), a caption or a video still reaches Flickr.
- A folder doesn't follow its drive to a new letter (#196).
- **Skipped tab buttons:** a second upload is still possible in a narrow window.

## Waiting on you

- **New Review rule:** yes or no, and option A or B (see In progress).
- **First real upload:** follow `docs/FIRST-UPLOAD.md` (this computer, then the second).
- **Second computer:** `git pull` (an older copy ignores the names list), restart, then Setup step 5 **Disconnect** and connect the right account with the same API key and secret.
- **Clear up the test:** delete `C:\FlickrSyncTest`, `C:\FlickrSyncTest-photos`, `H:\My Drive\test_20261211_001` and the sample photos on the test Flickr account.
- **Old versions:** look at the test account's Storage total (0.28 GB), then `versions --cleanup`.
- **9e-2a (#180, #181):** should a requested file that a local app later moves or deletes be followed?
- **9e-1 (#178):** should the three answers the spec doesn't cover change, and should a pairing request show outside Settings?
- **9d-4b and 9d-4c:** try step 7 and the Known drives card on both computers.
- **Build-process task, Stage 4** waits for "apply". Branches `backup/before-*-20261202` can be deleted.

## Tests

- **All 1,921 quick tests pass**, and the slow ones (Windows, Python 3.14, 12 Dec, after #218).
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
