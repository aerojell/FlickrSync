# Status

**As of 12 Dec 2026.** Build steps 0 to 8 are done, and the dashboard (step 9) is built and screen-checked. The real-service checks are under way. **Version 1 is Windows only** (decision #191).

## Done

- **Steps 0 to 9 and 11:** built, committed and code reviewed (#217 is not reviewed). No real app has called the local API yet. 9d-4 (a second computer) is not yet tried on your two computers.
- **People data:** the test-account check passed for made-up samples (#207 to #209). A check on your own tagged photos then found your name going out as a tag.
- **#217 (12 Dec):** **Names to remove** in Settings (shared, stored only locked with the API secret), and the Windows copies of the tags are cleaned. Your 22 tagged photos: the 17 JPEGs pass with your name listed; 5 HEIC and video files are not checked by `wire`.
- **The second computer is set up** as far as step 10, on the wrong Flickr account; **Start upload now** is not pressed on either.

## In progress

- **Real-service checks:** the first small real upload has not been made.

## Next

**Pick up here:** finish the checks below, then the first small real upload from this computer (see Waiting on you).

**Check these first in a new session (not run or not seen):**
- **GitHub** (`gh run list --limit 3`): check the run for the last push.
- **Code review:** not done on #217 (privacy and locking code) or on the fixes in #216.
- **`realcheck.py original`** (#215): not yet run on a file downloaded from Flickr.
- **Names to remove:** seen in the busy demo (light and dark); the "can't read the list" warning and **Start a new list** were not seen.
- **By hand:** the new-computer banner's two buttons, Setup after **This is a new computer**, and step 5 with a real account.
- **By eye:** Overview folders line and **Now: N at a time**; Skipped, a refused upload scrolls into view; Folders, Edit tags and Cancel the rest; Review, bulk questions and Show more; Backups, red warning and automatic recovery; Setup, restore box, HEIC not installed, change-location question, final check and step 11; Settings, computer tables, other apps and a ready package.

The order for version 1 (*Build order*):

1. **The screen check:** done, apart from what waits (5+ computers and dark theme, #198).
2. **Real-service checks:** one original looked at on Pro, Drive space on the real account, Drive's old versions, start at login after a sign-out. Some wait (#199).
3. **Trial on your two computers:** a small folder first, then an external drive.
4. **Release (step 10):** README, version 1.0.0, migrations, slow tests, tag.

## Open bugs

All are in `docs/KNOWN-ISSUES.md`. The ones that matter now:
- A name in a **file name** (Flickr shows it as the title), a caption or a video still reaches Flickr.
- A folder doesn't follow its drive to a new letter (#196).
- **Skipped tab buttons:** a second upload is still possible in a narrow window.

## Waiting on you

- **First real upload** (this computer):
  1. Restart FlickrSync. In Setup, check the real Pro account and Drive `G:`.
  2. Add your names in **Settings → New uploads → Names to remove**.
  3. Run `wire` on the upload folder with `--name` and `--remove`.
  4. Add a folder already on Flickr: it should all land in Skipped or Review.
  5. Upload folder, 5 to 10 files: tagged JPEG, ordinary JPEGs, a HEIC, a short video, one already on Flickr. No names in file names.
  6. **Start upload now**, then check one original (`REAL-SERVICE-CHECKS.md`, step 6).
- **Second computer:** `git pull` (an older copy ignores the names list), restart, then Setup step 5 **Disconnect** and connect the right account with the same API key and secret.
- **Clear up the test:** delete `C:\FlickrSyncTest`, `C:\FlickrSyncTest-photos`, `H:\My Drive\test_20261211_001` and the sample photos on the test Flickr account.
- **Old versions:** look at the test account's Storage total (0.28 GB), then `versions --cleanup`.
- **9e-2a (#180, #181):** should a requested file that a local app later moves or deletes be followed?
- **9e-1 (#178):** should the three answers the spec doesn't cover change, and should a pairing request show outside Settings?
- **9d-4b and 9d-4c:** try step 7 and the Known drives card on both computers.
- **Build-process task, Stage 4** waits for "apply". Branches `backup/before-*-20261202` can be deleted.

## Tests

- **All 1,911 quick tests pass**, and the slow ones (Windows, Python 3.14, 12 Dec, after #217).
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
