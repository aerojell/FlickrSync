# Status

**As of 11 Dec 2026.** Build steps 0 to 8 are done, and the dashboard (step 9) is built and screen-checked. The real-service checks are under way. **Version 1 is Windows only** (decision #191).

## Done

- **Steps 0 to 8 and 11, and 9a to 9e** (the whole dashboard and the local API): built, committed and code reviewed (see `DECISIONS.md`). No real app has called the local API yet.
- **9d-4 (a second computer):** built; the "seen by another computer" check, step 7's library source and the Known drives card are not yet tried on your two computers.
- **9f:** the HTTP end-to-end test (#185), the slow tests (on 3.14) and the screen check of every tab and the Setup screens (#186 to #206), code reviewed and committed. The Skipped buttons no longer send what another computer has sent (#195). Not seen: see the by-eye list under Next.
- **11 Dec:** Python 3.14 or newer is required (#197); the Drive space check on the test Drive agrees with Google's figure (#200).
- **People-data check on the free test account (#207 to #209), on the branch (see Next):** Flickr made no tag from the person's name, and kept the ordinary keyword, in JPEG, PNG and TIFF. `realcheck.py wire` shows the bytes FlickrSync sends hold no people data, face regions included, and the real uploader is tested over HTTP. A renamed computer now tags new uploads with its new name at once (#208). Free accounts give no originals back: one original is still to be looked at on Pro.
- **Drive detection (#210):** the real `G:` Drive was not offered in Setup (its label is cut short); now it is. Drive space read 0.00 GB on the empty account. Committed with the branch.
- **The second computer is set up** as far as step 10; **Start upload now** is not pressed on either.

## Next

**Pick up here: fix the failing GitHub test, merge the branch, then a small first real upload** (one folder), then the other real-service checks.

**Check these first in a new session:**
- **GitHub run FAILED** for the last push of `worktree-realcheck-flickr` (not in `main`): `test_realcheck` (the refusal of the real data folder, around line 217) got "isn't connected to Flickr" instead of "real FlickrSync", because on a computer with no real FlickrSync the connection check comes first. It passes here only because the real folder is connected. Make the test not depend on the computer, then merge and push and check `gh run list --limit 3`.
- **Slow tests** (`py -3.14 tools/run_tests.py --slow`): not run since the uploader, settings and services changed (#208), nor since the Backups, Settings, Setup and Overview changes.
- **Mockup canvas:** the Overview board (#205, #206) may not be republished; compare it with the repo and publish.
- **By eye** (light and dark): on the Overview, the folders line and **Now: N at a time**; on Skipped, that a refused upload scrolls into view; on Folders, Edit tags and Cancel the rest; on Review, the bulk questions and Show more; on Backups, the red warning and a listed automatic recovery (the demo can't show either); on Setup, the restore box, HEIC not installed, the change-location question, the final check and step 11; on Settings, the computer tables, other apps and a ready package. The busy demo needs `--reset`.

The order for version 1 (*Build order*):

1. **The screen check:** done, apart from what waits (5+ computers and dark theme, #198).
2. **Real-service checks.** People-data stripping is done on the test account. Left: one original looked at on Pro after the first small real upload (`realcheck.py` has no command to scan a downloaded file yet; a small addition), Drive space on the account FlickrSync will use, Drive's old versions, start at login after a real sign-out. Some wait (#199).
3. **Trial on your two computers:** a small folder first, then an external drive.
4. **Release (step 10):** README, version 1.0.0, migrations, slow tests, tag.

## Open bugs

All are in `docs/KNOWN-ISSUES.md`. The ones that matter now:
- A folder doesn't follow its drive to a new letter: it shows Offline until removed and added again (left for a later version, #196).
- **Skipped tab buttons:** a second upload is still possible in a narrow window, before another computer's files or Flickr's listing arrive.

## Waiting on you

- **Merge, then restart both computers:** `git merge worktree-realcheck-flickr`, then close and restart FlickrSync on each (a running copy keeps the old code, including the name bug). Say if the step 3 box now ticks.
- **Clear up the test:** close the test copy; delete `C:\FlickrSyncTest`, `C:\FlickrSyncTest-photos` and `H:\My Drive\test_20261211_001`; delete the three sample photos from the test Flickr account by hand.
- **The first real upload:** you said the check is enough (#209). Update both computers first, add one small folder, press **Start upload now** in your real copy, then tell me; I'll add the command to scan an original you download from your Pro account.
- **Old-versions check:** look at the test account's Storage total again (0.28 GB right after the change), then run `versions --cleanup`.
- **Real Drive:** `G:` (the real account) is signed in on this computer; restart FlickrSync and check Setup offers it, then recheck the Drive space figure once it holds data.
- **Check that the second computer has Python 3.14** before updating it (`py -0` lists what is installed).
- **9e-2a (#180, #181):** say if a requested file that a local app later moves or deletes should be followed (today it just becomes a Problem).
- **9e-1 (#178):** say if the three answers the spec doesn't cover should change (held-back = `unsupported_format`, Problem = `unreadable`, reading the library = `recovering`), and whether a pairing request should show outside Settings.
- **9d-4b and 9d-4c:** try step 7 and the Known drives card on both computers after a restart.
- **Local branches** `backup/before-reword-20261202` and `backup/before-combine-20261202` can be deleted.
- **Build-process task, Stage 4** (two lines in `CLAUDE.md` and a closing report) waits for "apply".

## Tests

- **All 1,862 quick tests pass here** (Windows, Python 3.14, 3 skipped); on GitHub one fails (see Next). The slow ones last passed on 11 Dec, before the changes listed under Next. **`python tools/run_tests.py`** takes about two minutes and `--slow` about 8 (decision #164); run the slow ones before a release and after engine, storage or sharing changes.
- GitHub runs the quick tests and the document check on every push, on Windows with Python 3.14 (#197).
- "Logging error" tracebacks in the output are noise, probably from `test_run.py`.

## Working notes

- **After a code change,** restart FlickrSync (**Settings → Restart**): a second launch only reopens the running copy's dashboard.
- **A test copy of the app:** `set "FLICKRSYNC_DATA=C:\FlickrSyncTest"` then `py -3.14 run.py` in Command Prompt (a trailing space breaks it); keep Start at login off in it. Steps: `REAL-SERVICE-CHECKS.md`.
- **To look at any tab with lots of data,** double-click `Start busy demo.cmd` (rebuild with `--reset`), or run `python docs/mockup/drafts/run_busy_demo.py` (fake data; port 8766 while your real FlickrSync runs).
- **Commands:** `/start-step`, `/fix-bug`, `/add-feature`, `/change-design`, `/safety-review`, `/busy-demo`; a read-only `code-reviewer` agent, given a pack from `python tools/review_pack.py` (decision #168); `/wrapup` at the end of a session.
- **Deferred design work and other ideas** are in `docs/NEXT-VERSION.md`.

## Where things are

- Specification: `docs/PLAN.md` (index) and `docs/plan/`. Decisions: `docs/DECISIONS.md`. Open problems: `docs/KNOWN-ISSUES.md`. Real-service checks: `docs/REAL-SERVICE-CHECKS.md`. History: `docs/archive/`.
- **Your setup:** two Windows computers with Google Drive for desktop on one account, a Flickr library of more than 1 TB, external drives that come and go. Defaults: automatic parallel uploads (up to 4), new uploads private, oldest first, claim wait 10 minutes, 2 GB backup cap.
