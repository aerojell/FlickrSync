# Status

**As of 10 Dec 2026.** Build steps 0 to 8 are done. Step 9 (the dashboard) is under way. **Version 1 is Windows only** (decision #191).

## Done

- **Steps 0 to 8 and 11, and 9a to 9e** (the whole dashboard and the local API): built, committed and code reviewed (details in `DECISIONS.md` and `docs/archive/STATUS-history.md`). No real app has called the local API yet.
- **9d-4 (a second computer):** built; the "seen by another computer" check, step 7's library source and the Known drives card are not yet tried on your two computers.
- **9f:** the HTTP end-to-end test (#185) and the slow tests (only the known 3.10 soak failure) are done. In the screen check, the Overview is done except its folders summary (#186, #187, #189). Folders (#192), Review (#193) and Skipped (#194) are done; the Skipped buttons have review findings to fix; not seen on Folders: dark theme, the Edit tags box, the Cancel the rest question.
- **The second computer is set up** as far as step 10; **Start upload now** is not pressed on either.

## Next

**Check these first in a new session:**
- **GitHub** (`gh run list --limit 3`): check the run for the last push. The one before (the Review tab, 10 Dec) passed.
- **Fix the Skipped tab's upload buttons first** (code review of #194, not yet fixed): **Upload again / Upload anyway can upload a second copy** of a file another computer already re-sent. Details in `KNOWN-ISSUES.md`, *Skipped tab buttons*.
- **Slow tests:** not run since the estimator and views changed (#192 to #194): `python tools/run_tests.py --slow`.
- **By eye:** dark theme (Skipped too); on Skipped, that a refused upload scrolls into view (added after the browser check); the busy demo needs `--reset`; on Folders the Edit tags box and the Cancel the rest question; on Review the two bulk questions and Show more.

The order for version 1 (*Build order*):

1. **The screen check,** in Chrome (run `/chrome` first), one tab at a time: next is Backups (republish the canvas too: Skipped's "Same as" line is newer than it); then Settings, both Setups, 5+ computers and paused, dark theme. The Overview's folders summary is still open (one line recommended).
2. **A folder follows its drive to a new letter** (plan it first).
3. **Real-service checks.** People-tag stripping comes before any real upload.
4. **Trial on your two computers.**
5. **Release (step 10):** README, version 1.0.0, migrations, slow tests, tag.

## Open bugs

All are in `docs/KNOWN-ISSUES.md`. The ones that matter now:
- **Upload again / Upload anyway on the Skipped tab can duplicate an upload** (see *Next*). Don't use them for real until fixed.
- The slow soak test fails on Python 3.10 on this computer; it passes on 3.14.
- A folder doesn't follow its drive to a new letter: it shows Offline until removed and added again.

## Waiting on you

- **9e-2a (#180, #181):** say if a requested file that a local app later moves or deletes should be followed (today it just becomes a Problem). The Cancel button's two lines are accepted, and it is centred in its row.
- **9e-1 (#178):** say if the three answers the spec doesn't cover should change (a held-back file is `unsupported_format`, a Problem file is `unreadable`, reading the library is `recovering`), and whether a pairing request should also show outside Settings.
- **9d-4c:** try the Known drives card with a drive that has been in both computers (update and restart both).
- **9d-4b:** try step 7 and the new Settings wording after a restart.
- **Don't press Start upload now** before the people-tag stripping check on a test account (safety rule 13). Update both computers before uploading from either.
- **Local branches** `backup/before-reword-20261202` and `backup/before-combine-20261202` can be deleted once you are happy with the rewritten history. An older clone needs `git fetch` and `git reset --hard origin/main` (save local work first).
- **Build-process task, Stage 4** (two lines in `CLAUDE.md` and a closing report) waits for "apply".

## Tests

- **All 1,817 quick tests pass** (Windows, Python 3.10, 17 skipped). The slow soak, footprint and simulation tests pass on 3.14; the soak test fails on 3.10. **`python tools/run_tests.py`** takes about a minute and `--slow` about 8 (decision #164); run the slow ones before a release and after engine, storage or sharing changes.
- GitHub runs the quick tests and the document check on every push, on Windows with Python 3.10 and 3.14.
- "Logging error" tracebacks in the output are noise, probably from `test_run.py`.

## Working notes

- **After a code change,** restart FlickrSync (**Settings → Restart**): a second launch only reopens the running copy's dashboard.
- **To look at any tab with lots of data,** double-click `Start busy demo.cmd` (`--reset` rebuilds the data), or run `python docs/mockup/drafts/run_busy_demo.py` (fake data; address printed, 8766 while your real FlickrSync runs).
- **Commands:** `/start-step`, `/fix-bug`, `/add-feature`, `/change-design`, `/safety-review`, `/busy-demo`; a read-only `code-reviewer` agent, given a pack from `python tools/review_pack.py` (decision #168); `/wrapup` at the end of a session.
- **Deferred design work and other ideas** are in `docs/NEXT-VERSION.md`.

## Where things are

- Specification: `docs/PLAN.md` (index) and `docs/plan/`. Decisions: `docs/DECISIONS.md`. Open problems: `docs/KNOWN-ISSUES.md`. Real-service checks: `docs/REAL-SERVICE-CHECKS.md`. History: `docs/archive/`.
- **Your setup:** two Windows computers with Google Drive for desktop on one account, a Flickr library of more than 1 TB, external drives that come and go. Defaults: automatic parallel uploads (up to 4), new uploads private, oldest first, claim wait 10 minutes, 2 GB backup cap.
