# Status

**As of 8 Dec 2026.** Build steps 0 to 8 are done. Step 9 (the dashboard) is under way.

## Done

- **Step 9:** 9a, 9b, 9c, 9d-1 to 9d-3, Setup step 11 with **Start upload now**, the two file splits, and **Forget computer** with the one-account rule (decisions #138 to #154). All committed.
- **Three ways to upload a file twice are fixed** (decisions #155 and #156, code reviewed, committed): a change of Drive location, key or login during an upload; claims left behind in an old shared folder; and a long upload whose answer was lost.
- **Setup step 10 says its dry run is a sample** (decision #158), from trying it on the second computer.
- **Restart picks up newly installed HEIC support** (decision #159).
- **The second computer is set up** as far as step 10; **Start upload now** is not pressed on either.

## In progress

**Claims redesign:** designed and simulated, with a test for a stopped Google Drive sync (decisions #160, #161). The plan and the mockup are updated; **no app code is changed yet**. The build waits for your answer on the banner wording. 9d-4, 9e, 9f and step 10 are not started.

## Next

Each item is its own step, in a fresh session (order from decision #147).

1. **Build the claims redesign** (`docs/plan/04-multiple-computers.md`, *Claims* and *Shared folder out of date*), with the same cases run against the real code, then the quick and slow tests and a code review. Update both computers before uploading from either.
2. **9d-4, adding another computer:** package import, restore from a backup, the "seen by another computer" check (it says "Not checked yet" until then) and Known drives.
3. Linux with no desktop: `--add-folder` and `--drive-location` (decision #130).
4. **9e,** the local API (`docs/plan/05-other-photo-apps.md`); **9f,** the screen-by-screen check against the mockup.
5. The read-only real-service checks, then **step 10:** `README.md`, the version and the migrations, with the slow tests before the release.

## Open bugs

All are in `docs/KNOWN-ISSUES.md`. The ones that matter now:
- **Between computers,** a file can be left for no computer to upload, and some narrow cases could upload one twice (item 1 above).
- The slow soak test fails on Python 3.10 on this computer; it passes on 3.14.

## Waiting on you

- **The paused banner** (mockup: *Overview · paused: files not arriving*). Proposed new text, not on the mockup yet: "Uploads are paused: LAPTOP has uploaded to Flickr, but its files aren’t reaching this computer. Check that Google Drive is syncing on both. If LAPTOP is gone for good, forget it in Settings." Say "go" to use it and build decisions #160 and #161, or "keep the wording". `python tools/claims_model.py` reruns the simulation.
- **Don't press Start upload now** before the people-tag stripping check on a test account (safety rule 13), and don't upload from two computers before the claims redesign.
- **Local branches** `backup/before-reword-20261202` and `backup/before-combine-20261202` can be deleted once you are happy with the rewritten history. An older clone needs `git fetch` and `git reset --hard origin/main` (save local work first).
- **Build-process task, Stage 4** (two lines in `CLAUDE.md` and a closing report) waits for "apply".

## Tests

- **1,541 quick tests pass** (Windows, Python 3.14.10, 7 Dec; 3 skipped); the slow ones last passed on 7 Dec, before decisions #158 and #159. Quick tests: `python -m unittest discover -s tests`, about 5 minutes. Slow ones add `FLICKRSYNC_SLOW_TESTS=1`; run them before a release.
- GitHub runs the quick tests and the document check on Windows, macOS and Linux with Python 3.10 and 3.14 on every push. Its macOS runners are sometimes short, and a run then shows as failed without having run there.
- "Logging error" tracebacks in the output are noise, probably from `test_run.py`.

## Working notes

- **After a code change,** restart FlickrSync (**Settings → Restart**): a second launch only reopens the running copy's dashboard.
- **To look at any tab with lots of data,** run `python docs/mockup/drafts/run_busy_demo.py` (fake data; address printed, 8766 while your real FlickrSync runs).
- **Commands:** `/start-step`, `/fix-bug`, `/add-feature`, `/change-design`, `/safety-review`, `/busy-demo`; a read-only `code-reviewer` agent; `/wrapup` at the end of a session.
- **Deferred design work** (decision #116): the *Now uploading* card, the estimate card's stat tiles and per-day strip, and progress bars on the Computers rows.

## Where things are

- Specification: `docs/PLAN.md` (index) and `docs/plan/`. Decisions: `docs/DECISIONS.md`. Open problems: `docs/KNOWN-ISSUES.md`. Real-service checks: `docs/REAL-SERVICE-CHECKS.md`. History: `docs/archive/`.
- **Your setup:** two Windows computers with Google Drive for desktop on one account, a Flickr library of more than 1 TB, external drives that come and go. Defaults: automatic parallel uploads (up to 4), new uploads private, oldest first, claim wait 10 minutes, 2 GB backup cap.
