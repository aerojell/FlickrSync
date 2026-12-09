# Status

**As of 9 Dec 2026.** Build steps 0 to 8 are done. Step 9 (the dashboard) is under way.

## Done

- **Step 9 up to 9d-3,** step 11, Forget computer, the claim rules, the double-upload and unreadable-file fixes and faster tests: done, committed and reviewed where noted (decisions #138 to #165; details in `docs/archive/STATUS-history.md`).
- **9d-4a, "seen by another computer",** is built and committed (decision #166). Not yet tried on your two computers.
- **9d-4b, step 7 on a second computer,** is built and committed: it says where the library came from, and there is no package import in the dashboard (decision #167). Looked at in light and dark.
- **9d-4a and b are code reviewed,** and the findings fixed (decision #169). Reviews are faster now (#168), and four full documents are split (#170). The lessons file is condensed, with two lessons now testing rules (#176).
- **9d-4c, the Known drives card,** is built, committed and code reviewed, with the findings fixed (decisions #171, #172). Not yet tried on your two computers.
- **9d-4d, restore from a backup** in Setup step 7, is built, committed and code reviewed (decision #173). Tried with a real restart on throwaway data, in light and dark.
- **Terminal commands for a computer with no screen,** `--add-folder` and `--drive-location`, and the dashboard wording that names them, are built and committed (decision #174). Looked at on Windows, pretending to have no screen; not tried on a real Linux computer. Code reviewed, with the six findings fixed (decision #175).
- **9e-1, the local API's first part,** is built, committed and code reviewed, with the findings fixed (decisions #178, #179): pairing, `status` and lookup of the files FlickrSync already knows, and the pairing card in Settings. Looked at in light and dark. Nothing has called it from a real app yet.
- **9e-2a, upload requests,** is built and committed (decision #180): `POST /api/v1/uploads`, `GET` and `DELETE /api/v1/uploads/<id>`, and *Requested by other apps* on the Folders tab (shown once something has been requested; looked at in light and dark on the busy demo). Spec v1.9. Format 8 adds two small tables. Code reviewed, with the findings fixed (decision #181). Nothing has called it from a real app yet.
- **9e-2b, the rest of the local API,** is built, committed and code reviewed, with the findings fixed (decisions #182, #183, #184): `GET /api/v1/changes` (the change feed, in memory, so a restart resets every app), `files/lookup` with `check_unknown` for files FlickrSync has never seen (read-only, no network request, 200 a call, 50 a second), and the spec copy in `shared/` now written at start-up, only by the computer with the newest spec. Spec v1.10. Nothing has called it from a real app yet.
- **9f part 1, the end-to-end test through HTTP,** is built and committed (decision #185): the page, a folder added, an app paired, lookup and upload request, and the closed doors, with the real engine and the fake Flickr. Parts 2 (screens against the mockup) and 3 (the slow tests) are not done.
- **The second computer is set up** as far as step 10; **Start upload now** is not pressed on either.

## In progress

Step 9: all of 9d and 9e are done, and 9f part 1 (the HTTP test). 9f parts 2 and 3 and step 10 are not started.

## Next

**At the start of every session, first check the last GitHub run** (`gh run list --limit 3`) and say how each machine did. The 9e-2a wrap-up run passed. **The 9e-2b commits are not pushed yet,** so no run has covered them: after the push, check Linux and Python 3.10 first (the new tests use timing and real files in a temporary folder). Also not run since the review fixes: the rest of the slow tests (`--slow`; only soak, footprint and simulation were re-run, on 3.14), after the change to `db.py`.

Each item is its own step, in a fresh session (order from decision #147).

1. **9f parts 3 and 2:** the slow tests (`--slow`), then the screen-by-screen check against the mockup (ask which browser tool first).
2. The read-only real-service checks, then **step 10:** `README.md`, the version and the migrations, with the slow tests before the release.

## Open bugs

All are in `docs/KNOWN-ISSUES.md`. The ones that matter now:
- The slow soak test fails on Python 3.10 on this computer; it passes on 3.14.
- A folder doesn't follow its drive to a new letter: it shows Offline until removed and added again.

## Waiting on you

- **Rule 9 (#184):** every computer writes the one shared spec file, the newest version winning. Say if this exception should be added to safety rule 9 in `CLAUDE.md`, or if the spec copy should go.
- **9e-2a (#180, #181):** say if a requested file that a local app later moves or deletes should be followed (today it just becomes a Problem). The Cancel button's two lines are accepted, and it is centred in its row.
- **9e-1 (#178):** say if the three answers the spec doesn't cover should change (a held-back file is `unsupported_format`, a Problem file is `unreadable`, reading the library is `recovering`), and whether a pairing request should also show outside Settings.
- **No screen (#174):** nothing has been tried on a real Linux or macOS computer.
- **9d-4c:** try the Known drives card with a drive that has been in both computers (update and restart both).
- **9d-4b:** try step 7 and the new Settings wording after a restart.
- **Don't press Start upload now** before the people-tag stripping check on a test account (safety rule 13). Update both computers before uploading from either.
- **Local branches** `backup/before-reword-20261202` and `backup/before-combine-20261202` can be deleted once you are happy with the rewritten history. An older clone needs `git fetch` and `git reset --hard origin/main` (save local work first).
- **Build-process task, Stage 4** (two lines in `CLAUDE.md` and a closing report) waits for "apply".

## Tests

- **All 1,801 quick tests pass** (Windows, 9 Dec, after 9f part 1, on Python 3.10 with 17 skipped; the slow soak, footprint and simulation tests pass on Python 3.14, and the soak test still fails on 3.10 as in *Open bugs*). The GitHub run for the 9e-2b push has not been checked yet. **`python tools/run_tests.py`** runs the quick tests in about a minute, and `--slow` runs everything in about 8 (decision #164). The slow ones are for before a release and after engine, storage or sharing changes.
- GitHub runs the quick tests (with the same runner) and the document check on every push: Windows and Linux with Python 3.10 and 3.14, macOS with 3.14 (decision #165). Its macOS runners are sometimes short, and a run then shows as failed without having run there.
- "Logging error" tracebacks in the output are noise, probably from `test_run.py`.

## Working notes

- **After a code change,** restart FlickrSync (**Settings → Restart**): a second launch only reopens the running copy's dashboard.
- **To look at any tab with lots of data,** double-click `Start busy demo.cmd` (`--reset` rebuilds the data), or run `python docs/mockup/drafts/run_busy_demo.py` (fake data; address printed, 8766 while your real FlickrSync runs).
- **Commands:** `/start-step`, `/fix-bug`, `/add-feature`, `/change-design`, `/safety-review`, `/busy-demo`; a read-only `code-reviewer` agent, given a pack from `python tools/review_pack.py` (decision #168); `/wrapup` at the end of a session.
- **Deferred design work and other ideas** are in `docs/NEXT-VERSION.md`.

## Where things are

- Specification: `docs/PLAN.md` (index) and `docs/plan/`. Decisions: `docs/DECISIONS.md`. Open problems: `docs/KNOWN-ISSUES.md`. Real-service checks: `docs/REAL-SERVICE-CHECKS.md`. History: `docs/archive/`.
- **Your setup:** two Windows computers with Google Drive for desktop on one account, a Flickr library of more than 1 TB, external drives that come and go. Defaults: automatic parallel uploads (up to 4), new uploads private, oldest first, claim wait 10 minutes, 2 GB backup cap.
