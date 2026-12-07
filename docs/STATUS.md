# Status

**As of 7 Dec 2026.** Build steps 0 to 8 are done. **Step 9 (the dashboard) is under way:** 9a, 9b, 9c-1 to 9c-4 and 9d-1, 9d-2 are done, code reviewed and committed. **9d-3** (Setup: the Flickr key, connecting, the library read; decisions #138 to #142), Setup step 11, **Start upload now** (decision #143), and the two file splits are built, code reviewed and committed. 9d-4, 9e, 9f and step 10 are not started.

## Current step

**Forget computer** is done and committed (decisions #151 to #154; code reviewed with the #151 fixes, except the last change, the strict one-account rule, #154): **Your other computers** and **Forgotten computers** with **Undo** in Settings, the one-account rule (uploads pause while any computer in use is on another Flickr account), the new connect and library-read wording, and `FOR-OTHER-APPS.md` v1.8. **Three ways to upload a file twice are fixed** (decisions #155 and #156, code reviewed): a change of Drive location, key or login during an upload, claims left behind in an old shared folder, and a long upload whose answer was lost. **Next:** the claims redesign, then 9d-4.

**9d (Setup tab).** Done: 9d-1 (path chips, progress, steps 1, 2, 6, 8, 9, 10, side panels, tab badge), 9d-2 (step 3, Google Drive), 9d-3 (steps 4, 5, 7) and step 11. The plan for step 9 is in `docs/plan/22-build-order.md` (*Build order*); the reasons are in decisions #100 and #127.

**Open problems** are in `docs/KNOWN-ISSUES.md`. The claims between computers need a redesign (a temporary "Claimed by" skip was tried and withdrawn, decision #157).

## Waiting on you

- **Before uploading from two computers,** the claims redesign (recommended next, in a fresh session, plan first).
- **Local branches** `backup/before-reword-20261202` and `backup/before-combine-20261202` can be deleted once you are happy with the rewritten history. Any other clone needs `git fetch` and `git reset --hard origin/main` (save local work first).
- **Real-service checks** are postponed until just before step 10 (decisions #95 and #100). The list is in `docs/REAL-SERVICE-CHECKS.md`; the Flickr code 9 question in `docs/KNOWN-ISSUES.md` is part of it.

## Next

Order agreed on 6 Dec 2026 (decision #147). Each item is its own step, in a fresh session, with a code review after the splits.

1. ~~Try 9d-3 and step 11 in the app~~ **Done 7 Dec,** with the "your apps" page and private-preview checks (`docs/REAL-SERVICE-CHECKS.md`). **Start upload now** has not been pressed.
2. ~~Split `setupcheck.py`~~ **Done 7 Dec** (decision #149): `drivecheck.py` and `heicinstall.py`.
3. ~~Split `dashboard.html`~~ **Done 7 Dec** (decision #150): `flickrsync/ui/`, still served as one page, and only its own script may run. Every tab was compared before and after in light and dark, and the real app was restarted on it.
4. ~~A code review of 9d-3, step 11 and the two splits~~ **Done 7 Dec** (decision #151); what was left (Forget computer) is done.
5. **Claims redesign** (added 7 Dec): plan first, with a two-computer simulation (`docs/KNOWN-ISSUES.md`, *Claims between computers*).
6. **9d-4, adding another computer:** package import, restore from a backup, the "seen by another computer" check and Known drives. Until then that check says "Not checked yet" as a warning.
7. Linux with no desktop: `--add-folder` and `--drive-location` (decision #130), after 9d and before 9e.
8. **9e,** the local API for the other apps (the rules are in `docs/plan/05-other-photo-apps.md`); **9f,** the final screen-by-screen check against the mockup.
9. The other read-only real-service checks, then **step 10:** rewrite `README.md` for `git clone` / `git pull`, the version, and the migrations. Run the slow tests before the release. The people-tag stripping check on a test account (safety rule 13) must come before any real upload of photos with faces.

## Build-process improvement task (paused after Stage 3)

Stages 0 (preflight), 1 (documents split and archived), 2 (CI and `.claude/` setup) and 3 (proposals, nothing applied) are done. **Still to do:** Stage 4 (two lines in `CLAUDE.md`: a fresh session for each build step, and code reviews in a fresh session; the step log is `docs/session-log.md`, decision #148) and a closing report with before and after document sizes. Each stage waits for "apply" or "next".

**Stage 3 is approved as the plan** (decision #147): the two splits, the real-service checks and the order are under "Next"; both splits are done.

## Tests

- **1,536 tests pass, slow ones included** (Windows, Python 3.14.10, 7 Dec, after those fixes; 2 skipped). GitHub runs them on all six combinations on every push. Run them with `python -m unittest discover -s tests` from the repository folder (about 5 minutes). The documents are checked too (`tools/check_docs.py`).
- **Noise in the output:** "Logging error" tracebacks appear although everything passes; they seem to come from `test_run.py` leaving a log handler on a deleted temporary folder. Not fixed.
- **Slow tests** (soak, footprint, full-scale timing) run with `FLICKRSYNC_SLOW_TESTS=1`. Run them again before a release.
- **Python 3.10, macOS and Linux** now run on GitHub (decisions #144 and #145). The first runs found a Python 3.10 bug in creating a new-computer package (fixed) and tests that only suited Windows (fixed). Real use on macOS and Linux is still untried; see `docs/KNOWN-ISSUES.md`.

## Working notes

- **After a code change,** restart FlickrSync (**Settings → Restart**), or use `Stop FlickrSync.cmd` and start it again: a second launch only reopens the running copy's dashboard.
- **To look at any tab with lots of data,** run `python docs/mockup/drafts/run_busy_demo.py` (fake data in a temporary folder, not connected to Flickr, never touches your real data). It prints the address: http://localhost:8766/ while your real FlickrSync is running, 8765 if not. Ctrl+C stops it; `--reset` rebuilds the data.
- **Automation (decisions #144 to #146):** the quick tests and the document check run on Windows, macOS and Linux with Python 3.10 and 3.14 through `.github/workflows/tests.yml` on every push. GitHub's macOS runners are sometimes short, and a run then shows as failed without having run any test there (7 Dec). Claude Code commands `/start-step`, `/fix-bug`, `/add-feature`, `/change-design`, `/safety-review` and `/busy-demo` are in `.claude/skills/`, a read-only `code-reviewer` agent is in `.claude/agents/`, and a hook checks the documents after a `.md` edit. Python 3.10.11 is also installed on this computer, for local runs. At the end of a session run `/wrapup` (a personal skill in `~/.claude/skills/`, decision #148): it adds a line to `docs/session-log.md`, refreshes this file and proposes a commit.
- **Deferred design work,** to plan as a feature after step 9: the Overview's *Now uploading* card, the estimate card's stat tiles and per-day strip, and progress bars on the Computers rows (decision #116).

## Where things are

- Specification: `docs/PLAN.md` (index) and `docs/plan/`. Decisions: `docs/DECISIONS.md` (100 onwards; 1 to 99 are archived). Open problems: `docs/KNOWN-ISSUES.md`. Real-service checks: `docs/REAL-SERVICE-CHECKS.md`.
- History (the old status text with its build table and spec changes, and every revision request): `docs/archive/`.
- The user's setup: two Windows computers with Google Drive for desktop on one account, a Flickr library of more than 1 TB, and external drives that come and go. Defaults accepted: Python 3.10+ with no installer, automatic parallel uploads (up to 4), new uploads private, oldest first, claim wait 10 minutes, 2 GB backup cap.
