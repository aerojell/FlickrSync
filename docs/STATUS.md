# Status

**As of 11 Dec 2026.** Build steps 0 to 8 are done. Step 9 (the dashboard) is under way. **Version 1 is Windows only** (decision #191).

## Done

- **Steps 0 to 8 and 11, and 9a to 9e** (the whole dashboard and the local API): built, committed and code reviewed (details in `DECISIONS.md` and `docs/archive/STATUS-history.md`). No real app has called the local API yet.
- **9d-4 (a second computer):** built; the "seen by another computer" check, step 7's library source and the Known drives card are not yet tried on your two computers.
- **9f:** the HTTP end-to-end test (#185) and the slow tests (on 3.14) are done. In the screen check, the Overview (#186, #187, #189, folders summary #204) and the paused state (#204) are done; this computer's card now shows the upload level (#205); both are code reviewed (fixes #206) and committed. Folders (#192), Review (#193) and Skipped (#194) are done, and the Skipped buttons no longer send what another computer has sent (#195); not seen on Folders: the Edit tags box, the Cancel the rest question.
- **11 Dec:** Python 3.14 or newer is required (#197); the Drive space check on the test Drive agrees with Google's figure (#200).
- **Backups tab (#201) and Settings tab (#202):** match the screen check, reviewed and committed, canvas republished; Settings not seen with a Flickr connection, other computers or apps, or a ready package.
- **Setup screens:** both match the screen check (#203), code reviewed and committed; every canvas board now matches the repo. The step 3 offline box can be ticked before **Test access** (fixed after the review). Seen only from code: the connected, reading and account-mismatch states.
- **The second computer is set up** as far as step 10; **Start upload now** is not pressed on either.

## Next

**Pick up here: the real-service checks** (step 2 below). The people-data check is built (#207, #209): on the test account the Flickr tags are clean and the bytes sent contain no people data (the `wire` check); only a look at an original from a Pro account is left, after the first small real upload.

**Check these first in a new session:**
- **GitHub** (`gh run list --limit 3`): check the run for the last push. The last one seen passed (the Setup commit, 11 Dec); nothing after it has run there.
- **Slow tests** (`py -3.14 tools/run_tests.py --slow`): not run since the Backups, Settings, Setup and Overview changes. Needed before a release.
- **Mockup canvas:** the Overview board (#205, #206) may not be republished; compare it with the repo and publish.
- **By eye:** on the Overview, the one-line folders summary and the **Now: N at a time** line on this computer's card (and in the table with 5+ computers), in light and dark; on Skipped, that a refused upload scrolls into view (added after the browser check); the busy demo needs `--reset`; on Folders the Edit tags box and the Cancel the rest question; on Review the two bulk questions and Show more; on Backups the red warning (Almost full, Full) a listed automatic recovery (the demo can't show either), and the review fixes made after the browser check (**Needs a look**, the *Getting low* wording, folder names on one line); on Setup the restore box, HEIC not installed, the change-location question, the final check's results, step 11 before it is pressed and the no-screen note; on Settings the connected account, the computer tables, the other-apps table, a ready package and the **Now: N at a time** line.

The order for version 1 (*Build order*):

1. **The screen check:** done (#186 to #206), apart from what waits (5+ computers and dark theme, #198).
2. **Real-service checks.** People-tag stripping comes before any real upload. Some checks wait (#199).
3. **Trial on your two computers.**
4. **Release (step 10):** README, version 1.0.0, migrations, slow tests, tag.

## Open bugs

All are in `docs/KNOWN-ISSUES.md`. The ones that matter now:
- A folder doesn't follow its drive to a new letter: it shows Offline until removed and added again (left for a later version, #196).
- **Skipped tab buttons:** a second upload is still possible in a narrow window, before another computer's files or Flickr's listing arrive.

## Waiting on you

- **People-data check (#209):** say if the wire check and the clean Flickr tags are enough to start a small real upload, with a look at one original on your Pro account afterwards.
- **Restart FlickrSync** (**Settings → Restart**) to get the Setup and Overview changes, and say if the step 3 box now ticks as expected.
- **Old-versions check:** look at the test account's Storage total again (0.28 GB right after the change, so the old version didn't count yet), then run `versions --cleanup`.
- **Add the Google account FlickrSync will use** to Drive for desktop, then run the Drive space check on it (`REAL-SERVICE-CHECKS.md`).
- **Check that the second computer has Python 3.14** before updating it (`py -0` lists what is installed).
- **9e-2a (#180, #181):** say if a requested file that a local app later moves or deletes should be followed (today it just becomes a Problem). The Cancel button's two lines are accepted, and it is centred in its row.
- **9e-1 (#178):** say if the three answers the spec doesn't cover should change (a held-back file is `unsupported_format`, a Problem file is `unreadable`, reading the library is `recovering`), and whether a pairing request should also show outside Settings.
- **9d-4c:** try the Known drives card with a drive that has been in both computers (update and restart both).
- **9d-4b:** try step 7 and the new Settings wording after a restart.
- **Don't press Start upload now** in your real copy before that check passes (safety rule 13). Update both computers before uploading from either.
- **Local branches** `backup/before-reword-20261202` and `backup/before-combine-20261202` can be deleted once you are happy with the rewritten history. An older clone needs `git fetch` and `git reset --hard origin/main` (save local work first).
- **Build-process task, Stage 4** (two lines in `CLAUDE.md` and a closing report) waits for "apply".

## Tests

- **All 1,861 quick tests pass** (Windows, Python 3.14, 3 skipped). The slow ones passed on 11 Dec, before the Backups and Settings changes (screen and read-only figures, so no rerun needed; the Setup changes are page-only too). **`python tools/run_tests.py`** takes about a minute and `--slow` about 8 (decision #164); run the slow ones before a release and after engine, storage or sharing changes.
- GitHub runs the quick tests and the document check on every push, on Windows with Python 3.14, the oldest version the app accepts (#197).
- "Logging error" tracebacks in the output are noise, probably from `test_run.py`.

## Working notes

- **After a code change,** restart FlickrSync (**Settings → Restart**): a second launch only reopens the running copy's dashboard.
- **To look at any tab with lots of data,** double-click `Start busy demo.cmd` (to rebuild the data, in PowerShell: `& ".\Start busy demo.cmd" --reset`), or run `python docs/mockup/drafts/run_busy_demo.py` (fake data; address printed, 8766 while your real FlickrSync runs).
- **Commands:** `/start-step`, `/fix-bug`, `/add-feature`, `/change-design`, `/safety-review`, `/busy-demo`; a read-only `code-reviewer` agent, given a pack from `python tools/review_pack.py` (decision #168); `/wrapup` at the end of a session.
- **Deferred design work and other ideas** are in `docs/NEXT-VERSION.md`.

## Where things are

- Specification: `docs/PLAN.md` (index) and `docs/plan/`. Decisions: `docs/DECISIONS.md`. Open problems: `docs/KNOWN-ISSUES.md`. Real-service checks: `docs/REAL-SERVICE-CHECKS.md`. History: `docs/archive/`.
- **Your setup:** two Windows computers with Google Drive for desktop on one account, a Flickr library of more than 1 TB, external drives that come and go. Defaults: automatic parallel uploads (up to 4), new uploads private, oldest first, claim wait 10 minutes, 2 GB backup cap.
