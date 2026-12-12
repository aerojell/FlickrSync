# Status

**As of 12 Dec 2026.** Build steps 0 to 8 are done, and the dashboard (step 9) is built and screen-checked. The real-service checks are under way. **Version 1 is Windows only** (decision #191).

## Done

- **Steps 0 to 8 and 11, and 9a to 9e** (the whole dashboard and the local API): built, committed and code reviewed (see `DECISIONS.md`). No real app has called the local API yet.
- **9d-4 (a second computer):** built; the "seen by another computer" check, step 7's library source and the Known drives card are not yet tried on your two computers.
- **9f:** the HTTP end-to-end test (#185), the slow tests (on 3.14) and the screen check of every tab and the Setup screens (#186 to #206), code reviewed and committed. The Skipped buttons no longer send what another computer has sent (#195). Not seen: see the by-eye list under Next.
- **11 Dec:** Python 3.14 or newer is required (#197); the Drive space check on the test Drive agrees with Google's figure (#200).
- **People-data check on the free test account (#207 to #209):** Flickr made no tag from the person's name, and kept the ordinary keyword, in JPEG, PNG and TIFF. The bytes sent hold no people data (`realcheck.py wire`). One original is still to be looked at on Pro. Drive detection for a long account address is fixed (#210).
- **Remembered matches (#211):** built and code reviewed; not tried on your files.
- **12 Dec:** folders summary and upload level on the Overview (#204, #205); safety review, with two clone-protection faults fixed and a banner for a data folder from another computer (#212, #213); Setup step 5 has **Disconnect** and clearer wrong-account states (#214).
- **Review of #212 to #214:** four faults in the two answers on the new-computer banner, fixed (#216). `realcheck.py original` checks a downloaded original (#215).
- **The second computer is set up** as far as step 10, on the wrong Flickr account; **Start upload now** is not pressed on either.

## In progress

- **Real-service checks:** the first small real upload has not been made.

## Next

**Pick up here:** get the second computer onto the right Flickr account (step 5), then a small first real upload (one folder), then the other real-service checks.

**Check these first in a new session (not run or not seen):**
- **GitHub** (`gh run list --limit 3`): check the run for the last push.
- **Code review:** not done on the fixes in #216.
- **`realcheck.py original`** (#215): tested with made-up files only, not yet on a file downloaded from Flickr.
- **By hand:** the new-computer banner's two buttons were not clicked in a browser, Setup after **This is a new computer** was not seen, and step 5 was seen only with made-up account data.
- **By eye** (light and dark): on the Overview, the folders line and **Now: N at a time**; on Skipped, that a refused upload scrolls into view; on Folders, Edit tags and Cancel the rest; on Review, the bulk questions and Show more; on Backups, the red warning and a listed automatic recovery; on Setup, the restore box, HEIC not installed, the change-location question, the final check and step 11; on Settings, the computer tables, other apps and a ready package.

The order for version 1 (*Build order*):

1. **The screen check:** done, apart from what waits (5+ computers and dark theme, #198).
2. **Real-service checks.** Left: one original looked at on Pro after the first small real upload (`realcheck.py original`, #215), Drive space on the account FlickrSync will use, Drive's old versions, start at login after a real sign-out. Some wait (#199).
3. **Trial on your two computers:** a small folder first, then an external drive.
4. **Release (step 10):** README, version 1.0.0, migrations, slow tests, tag.

## Open bugs

All are in `docs/KNOWN-ISSUES.md`. The ones that matter now:
- A folder doesn't follow its drive to a new letter: it shows Offline until removed and added again (left for a later version, #196).
- **Skipped tab buttons:** a second upload is still possible in a narrow window, before another computer's files or Flickr's listing arrive.

## Waiting on you

- **Second computer (#214):** run `git pull` there, restart, then in Setup step 5 press **Disconnect**, sign out on flickr.com and connect the right account.
- **Restart this computer** too (a running copy keeps the old code). Say if the step 3 box now ticks.
- **Clear up the test:** close the test copy; delete `C:\FlickrSyncTest`, `C:\FlickrSyncTest-photos` and `H:\My Drive\test_20261211_001`; delete the three sample photos from the test Flickr account by hand.
- **The first real upload:** you said the check is enough (#209). Update both computers, add one small folder with a photo that has a tagged face or person (or make test ones in a new subfolder: `py -3.14 tools/realcheck.py samples --folder <folder>\people-test`, and delete them from Flickr by hand afterwards), press **Start upload now** in your real copy, then download that original from your Pro account and check it (`REAL-SERVICE-CHECKS.md`, step 6).
- **Remembered matches (#211):** after the first scan, matched files get a fingerprint and a `match` ledger line (background, skips files over 200 MB).
- **Old-versions check:** look at the test account's Storage total again (0.28 GB), then `versions --cleanup`.
- **Real Drive:** `G:` (the real account) is signed in on this computer; restart FlickrSync and check Setup offers it, then recheck the Drive space figure once it holds data.
- **9e-2a (#180, #181):** say if a requested file that a local app later moves or deletes should be followed (today it just becomes a Problem).
- **9e-1 (#178):** say if the three answers the spec doesn't cover should change (held-back = `unsupported_format`, Problem = `unreadable`, reading the library = `recovering`), and whether a pairing request should show outside Settings.
- **9d-4b and 9d-4c:** try step 7 and the Known drives card on both computers after a restart.
- **Build-process task, Stage 4** waits for "apply". Local branches `backup/before-*-20261202` can be deleted.

## Tests

- **All 1,892 tests pass here**, the slow ones included (Windows, Python 3.14, 12 Dec, after #216). `python tools/run_tests.py` takes about two minutes; run `--slow` before a release and after engine, storage or sharing changes.
- GitHub runs the quick tests and the document check on every push, on Windows with Python 3.14 (#197).

## Working notes

- **After a code change,** restart FlickrSync (**Settings → Restart**): a second launch only reopens the running copy's dashboard.
- **A test copy of the app:** `set "FLICKRSYNC_DATA=C:\FlickrSyncTest"` then `py -3.14 run.py` in Command Prompt (a trailing space breaks it); keep Start at login off in it. Steps: `REAL-SERVICE-CHECKS.md`.
- **To look at any tab with lots of data,** double-click `Start busy demo.cmd` (rebuild with `--reset`), or run `python docs/mockup/drafts/run_busy_demo.py` (fake data; port 8766 while your real FlickrSync runs).
- **Commands:** `/start-step`, `/fix-bug`, `/add-feature`, `/change-design`, `/safety-review`, `/busy-demo`; a read-only `code-reviewer` agent, given a pack from `python tools/review_pack.py` (decision #168); `/wrapup` at the end of a session.
- **Deferred design work and other ideas** are in `docs/NEXT-VERSION.md`.

## Where things are

- Specification: `docs/PLAN.md` (index) and `docs/plan/`. Decisions: `docs/DECISIONS.md`. Open problems: `docs/KNOWN-ISSUES.md`. Real-service checks: `docs/REAL-SERVICE-CHECKS.md`. History: `docs/archive/`.
- **Your setup:** two Windows computers with Google Drive for desktop on one account, a Flickr library of more than 1 TB, external drives that come and go. Defaults: automatic parallel uploads (up to 4), new uploads private, oldest first, claim wait 10 minutes, 2 GB backup cap.
