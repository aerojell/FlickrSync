# Status

**As of 5 Dec 2026.** Build steps 0 to 8 are done. **Step 9 (the dashboard) is under way:** 9a, 9b, 9c-1 to 9c-4 and 9d-1, 9d-2 are done, code reviewed and committed. **9d-3** (Setup: the Flickr key, connecting, the library read; decisions #138 to #142) and Setup step 11, **Start upload now** (decision #143), are built and committed but not yet code reviewed. 9d-4, 9e, 9f and step 10 are not started.

## Current step

**9d (Setup tab).** Done: 9d-1 (path chips, progress, steps 1, 2, 6, 8, 9, 10, side panels, tab badge), 9d-2 (step 3, Google Drive), 9d-3 (steps 4, 5, 7) and step 11. The plan for step 9 is in `docs/plan/22-build-order.md` (*Build order*); the reasons are in decisions #100 and #127.

## Waiting on you

- **Try 9d-3 and step 11 in the app** (restart FlickrSync first): steps 4, 5 and 7 with the paid-account note and **Forget library list** (#141), and **Start upload now** (#143). Uploads now wait for every required Setup step (#142). It uses your real account (login and library listing only). Check that the account ID link in step 5 opens your photos. Step 11 has not been looked at in a browser yet.
- **Local branches** `backup/before-reword-20261202` and `backup/before-combine-20261202` can be deleted once you are happy with the rewritten history. Any other clone needs `git fetch` and `git reset --hard origin/main` (save local work first).
- **Real-service checks** are postponed until just before step 10 (decisions #95 and #100). The list is in `docs/REAL-SERVICE-CHECKS.md`; the Flickr code 9 question in `docs/KNOWN-ISSUES.md` is part of it.

## Next

1. A code review of 9d-3 and step 11, in a fresh session.
2. **9d-4, adding another computer:** package import, restore from a backup, the "seen by another computer" check and Known drives. Until then that check says "Not checked yet" as a warning.
3. Linux with no desktop: `--add-folder` and `--drive-location` (decision #130), after 9d and before 9e.
4. **9e,** the local API for the other apps (the rules are in `docs/plan/05-other-photo-apps.md`); **9f,** the final screen-by-screen check against the mockup.
5. The real-service checks, then **step 10:** rewrite `README.md` for `git clone` / `git pull` (it still describes the handoff kit), the version, and the migrations. Run the slow tests before the release.

## Build-process improvement task (paused after Stage 3)

Stages 0 (preflight), 1 (documents split and archived), 2 (CI and `.claude/` setup) and 3 (proposals, nothing applied) are done. **Still to do:** Stage 4 (working habits in `CLAUDE.md`, a step log in `STATUS.md`) and a closing report with before and after document sizes. Each stage waits for "apply" or "next".

**Stage 3 proposals, recommended but not yet approved** (the details are in the 6 Dec session; none is applied):
1. Split `flickrsync/dashboard.html` (133 KB) into a small shell, `dashboard.css` and ten plain script files, served from an allowlist, with no behaviour change and the CSP unchanged. Do it before 9d-4, as its own step in a fresh session, with a code review and a hand check of every tab in the busy demo (nothing tests the page's JavaScript automatically). `tests/test_design.py` must read the CSS file and the joined script files.
2. Split `setupcheck.py` (the Drive checks and the HEIC installer move out) before 9d-4. `recovery.py` is optional and `uploader.py` stays as it is. Moves only, old names re-exported, and the tests that patch `setupcheck.process_running` and `setupcheck.drive_roots` pointed at the new module.
3. Do the read-only real-service checks for the "your apps" page and for `secret` and private previews while trying 9d-3. The other read-only checks wait for just before step 10. The people-tag stripping check (safety rule 13) on a test account must come before any real upload of photos with faces.
Suggested order: try 9d-3 and step 11 → the two splits → code review of 9d-3 and step 11 in a fresh session → 9d-4.

## Tests

- **1,479 quick tests pass** (Windows, Python 3.14.10; 3 skipped). Run them with `python -m unittest discover -s tests` from the repository folder (about 3 minutes). The documents are checked too (`tools/check_docs.py`).
- **Slow tests** (soak, footprint, full-scale timing) with `FLICKRSYNC_SLOW_TESTS=1`: all passed on 25 Nov. Run them again after step 9, before a release.
- **Python 3.10, macOS and Linux** now run on GitHub (decisions #144 and #145). The first runs found a Python 3.10 bug in creating a new-computer package (fixed) and tests that only suited Windows (fixed). Real use on macOS and Linux is still untried; see `docs/KNOWN-ISSUES.md`.

## Working notes

- **After a code change,** restart FlickrSync (**Settings → Restart**), or use `Stop FlickrSync.cmd` and start it again: a second launch only reopens the running copy's dashboard.
- **To look at any tab with lots of data,** run `python docs/mockup/drafts/run_busy_demo.py` (fake data in a temporary folder, not connected to Flickr, never touches your real data). It prints the address: http://localhost:8766/ while your real FlickrSync is running, 8765 if not. Ctrl+C stops it; `--reset` rebuilds the data.
- **Automation (decisions #144 to #146):** the quick tests and the document check run on Windows, macOS and Linux with Python 3.10 and 3.14 through `.github/workflows/tests.yml` on every push. All six combinations pass on `main`. Claude Code commands `/start-step`, `/fix-bug`, `/add-feature`, `/change-design`, `/safety-review` and `/busy-demo` are in `.claude/skills/`, a read-only `code-reviewer` agent is in `.claude/agents/`, and a hook checks the documents after a `.md` edit. Python 3.10.11 is also installed on this computer, for local runs.
- **Deferred design work,** to plan as a feature after step 9: the Overview's *Now uploading* card, the estimate card's stat tiles and per-day strip, and progress bars on the Computers rows (decision #116).

## Where things are

- Specification: `docs/PLAN.md` (index) and `docs/plan/`. Decisions: `docs/DECISIONS.md` (100 onwards; 1 to 99 are archived). Open problems: `docs/KNOWN-ISSUES.md`. Real-service checks: `docs/REAL-SERVICE-CHECKS.md`.
- History (the old status text with its build table and spec changes, and every revision request): `docs/archive/`.
- The user's setup: two Windows computers with Google Drive for desktop on one account, a Flickr library of more than 1 TB, and external drives that come and go. Defaults accepted: Python 3.10+ with no installer, automatic parallel uploads (up to 4), new uploads private, oldest first, claim wait 10 minutes, 2 GB backup cap.
