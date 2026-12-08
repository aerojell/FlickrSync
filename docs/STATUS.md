# Status

**As of 8 Dec 2026.** Build steps 0 to 8 are done. Step 9 (the dashboard) is under way.

## Done

- **Step 9:** 9a, 9b, 9c, 9d-1 to 9d-3, Setup step 11 with **Start upload now**, the two file splits, and **Forget computer** with the one-account rule (decisions #138 to #154). All committed.
- **Three ways to upload a file twice are fixed** (decisions #155 and #156, code reviewed, committed): a change of Drive location, key or login during an upload; claims left behind in an old shared folder; and a long upload whose answer was lost.
- **Setup step 10 says its dry run is a sample** (decision #158), from trying it on the second computer.
- **Restart picks up newly installed HEIC support** (decision #159).
- **The claim rules are rebuilt and a stopped Google Drive sync pauses uploads** (decisions #160, #161; `state.db` format 7; code reviewed).
- **A file that can't be read no longer stalls its folder** (decisions #162, #163; code reviewed).
- **The tests are much faster,** here and on GitHub (decisions #164, #165). A GitHub run took under 5 minutes when macOS had a machine free.
- **9d-4a, "seen by another computer",** is built and committed (decision #166). Not code reviewed, not looked at in a browser, and not yet tried on your two computers.
- **9d-4b, step 7 on a second computer,** is built and committed: it says where the library came from, and there is no package import in the dashboard (decision #167). Looked at in light and dark; not code reviewed.
- **The second computer is set up** as far as step 10; **Start upload now** is not pressed on either.

## In progress

9d-4 (decisions #166, #167): parts a and b are done. 9e, 9f and step 10 are not started.

## Next

Each item is its own step, in a fresh session (order from decision #147).

1. **9d-4c and d:** the Known drives card, then restore from a backup.
2. Linux with no desktop: `--add-folder` and `--drive-location` (decision #130).
3. **9e,** the local API (`docs/plan/05-other-photo-apps.md`); **9f,** the screen-by-screen check against the mockup.
4. The read-only real-service checks, then **step 10:** `README.md`, the version and the migrations, with the slow tests before the release.

## Open bugs

All are in `docs/KNOWN-ISSUES.md`. The ones that matter now:
- The slow soak test fails on Python 3.10 on this computer; it passes on 3.14.

## Waiting on you

- **9d-4b:** try step 7 and the new Settings wording after a restart; a code review of 9d-4a and b is still to do.
- **Don't press Start upload now** before the people-tag stripping check on a test account (safety rule 13). Update both computers before uploading from either.
- **Local branches** `backup/before-reword-20261202` and `backup/before-combine-20261202` can be deleted once you are happy with the rewritten history. An older clone needs `git fetch` and `git reset --hard origin/main` (save local work first).
- **Build-process task, Stage 4** (two lines in `CLAUDE.md` and a closing report) waits for "apply".

## Tests

- **All 1,592 tests pass, slow ones included** (Windows, Python 3.14.10, 8 Dec; 2 skipped). **`python tools/run_tests.py`** runs the quick tests in about a minute, and `--slow` runs everything in about 8 (decision #164). The slow ones are for before a release and after engine, storage or sharing changes.
- GitHub runs the quick tests (with the same runner) and the document check on every push: Windows and Linux with Python 3.10 and 3.14, macOS with 3.14 (decision #165). Its macOS runners are sometimes short, and a run then shows as failed without having run there.
- GitHub's first run of 9d-4a failed on one test that raced the background engine; the test is fixed.
- "Logging error" tracebacks in the output are noise, probably from `test_run.py`.

## Working notes

- **After a code change,** restart FlickrSync (**Settings → Restart**): a second launch only reopens the running copy's dashboard.
- **To look at any tab with lots of data,** run `python docs/mockup/drafts/run_busy_demo.py` (fake data; address printed, 8766 while your real FlickrSync runs).
- **Commands:** `/start-step`, `/fix-bug`, `/add-feature`, `/change-design`, `/safety-review`, `/busy-demo`; a read-only `code-reviewer` agent; `/wrapup` at the end of a session.
- **Deferred design work** (decision #116): the *Now uploading* card, the estimate card's stat tiles and per-day strip, and progress bars on the Computers rows.

## Where things are

- Specification: `docs/PLAN.md` (index) and `docs/plan/`. Decisions: `docs/DECISIONS.md`. Open problems: `docs/KNOWN-ISSUES.md`. Real-service checks: `docs/REAL-SERVICE-CHECKS.md`. History: `docs/archive/`.
- **Your setup:** two Windows computers with Google Drive for desktop on one account, a Flickr library of more than 1 TB, external drives that come and go. Defaults: automatic parallel uploads (up to 4), new uploads private, oldest first, claim wait 10 minutes, 2 GB backup cap.
