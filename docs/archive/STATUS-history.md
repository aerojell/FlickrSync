# Status history (to 5 Dec 2026)

The old `STATUS.md`, moved here unchanged on 5 Dec 2026, except for the lists that are still live: they moved to `docs/REAL-SERVICE-CHECKS.md` and `docs/KNOWN-ISSUES.md`. Commit hashes are kept here as history.

# Status

**As of 4 Dec 2026.** Build steps 0 to 8 are done and committed; **step 9 is under way: 9a (server core) and 9b (Overview, Folders, Skipped; decisions #102, #103) are committed and pushed, and 9b was checked by hand in a browser on 27 Nov.** **9c-1 (Review) is done, and 9c-2 (Backups) is done and reviewed, and 9c-3 (Settings) and 9c-4 (tags for Upload once folders) are done: built, reviewed and fixed on 2 Dec (decision #126), and you approved how they look.** **The design system is approved and built (1 Dec, decision #116):** every tab now has the mockup's look and `tests/test_design.py` keeps it that way. **9d (Setup) is under way: 9d-1 and 9d-2 are done, reviewed and committed; 9d-3 is built and committed, awaiting its code review.** Setup step 11, **Start upload now** (decision #143), is built and committed, and an Overview error after the first library read is fixed (R229). 9d-4, 9e, 9f and step 10 are not started.

**Where we stand (4 Dec):**
- **9d-1 is done, reviewed and committed** (decisions #127 to #131): the Setup tab with its path chips, progress, steps 1, 2, 6, 8, 9 and 10, side panels and tab badge.
- **9d-2 is done, reviewed and committed** (decisions #132 to #137, R206 to R215): step 3 Google Drive. **Browse**, **Create folders**, the offline tick box, **Test access** with its "Offline settings" and other results, the automatic path switch and Linux wording. Fixed after your first tries: refusals now show in the step's card, ticking the box no longer hangs the page, the offline message says to tick the box, and **Create folders** sits left of **Test access**. You confirmed it works; code reviewed and fixed (decision #137). Tested with fakes, a temporary folder and your test Drive folder on `H:`.
- **9d-3 is built and committed, not yet code reviewed** (decisions #138 to #142): the Flickr key, connecting, and the library read's progress. Tested with a faked Flickr only.
- **Not built yet:** package import, restore from a backup, the "seen by another computer" check and Known drives (9d-4). Until then that check says "Not checked yet" as a warning.
- **Linux** (decision #130): the sync-folder wording is built; `--add-folder` and `--drive-location` for Linux with no desktop come after 9d, before 9e.
- **Tests:** 1,479 quick tests pass (Windows, Python 3.14.10; 3 skipped). Nothing has been run on Linux or macOS.
- **After a code change,** restart FlickrSync (**Settings → Restart**), or use `Stop FlickrSync.cmd` and start it again: a second launch only reopens the running copy's dashboard.

**Step 9c-1 (Review) is done and committed** (decisions #107 to #109, R172 to R177): the Review tab, each photo's secret stored (`catalog.db` format 2, snapshot minor 6, spec v1.7; the first start after the upgrade asks for one full re-read, about 450 API calls once), the code review's six fixes, and the Review layout the user approved on demo data (the real data folder has no files in Review yet). Still to check on the real service: whether `people.getPhotos` returns `secret`, and whether Flickr shows a preview of a private photo to a browser that isn't signed in.

**Step 9c-3 (Settings) is done, reviewed (2 Dec, decision #126) and approved by you for its look (30 Nov; decision #111, R183):** `flickrsync/settingstab.py`, routes `/api/settings*`, and the Settings tab with one **Save settings** button in a card at the bottom of the page (every value is checked first; an **Unsaved changes** pill shows beside the page title while there are edits, decision #117), an in-page **Disconnect**, the Google Drive location with Browse (confirmed in the page, then `rewire()`), **Startup** with **Fix**, the one-time package buttons and the read-only other-apps table. The pairing card is 9e. Differences from the mockup are in `MOCKUP.md`. **Not yet checked: the page with a real Flickr login and Google Drive folder.**

**Step 9c-2 (Backups) is done, reviewed and fixed (30 Nov; decision #110, R178 to R182):** `flickrsync/backuptab.py`, routes `/api/backups*`, and the Backups tab: schedule (saved at once), list with **Restore…** (asks in the page; FlickrSync then closes and the next start restores before opening the databases), **Back up now**, **Open backups folder**, database sizes "about" by table, the weekly Google Drive copy switch, the Drive-space card with **Check now**, and the Recovery card. After the first look the card was redone for quick scanning (R179 to R181: three tiles, a **Storage on this computer** table with size, budget and a bar per row, folded explanations, equal-size Drive buttons). Three differences from the original mockup, now in the mockup too: the Drive copy is **weekly** (the mockup said daily), table sizes are marked **about** (no `dbstat` in Python's SQLite), and the "tidied" time is dropped. **1,350 quick tests passed then; 1,432 pass now.** The code review's seven findings are fixed (R182: sampled sizes, a restore runs only after its own restart, any restore error becomes a note, background space check). The 9c plan is in `PLAN.md` → *Build order* (decision #107); 9c-3 (Settings) and 9c-4 (folder tags) follow below.

## Next

1. **8e and the 8d review fixes are done and committed** (25 Nov, `a4c7ab4`): `tests/test_e2e.py` and the six fixes of decision #97 in `services.py` and `jobs.py` (tests in `tests/test_jobs_hooks.py`). `tests/test_e2e.py`: Real engine threads and a clock 600 times faster, with the fake Flickr: start, scan, match, claim, upload, shut down in `__main__`'s order, start again, nothing uploaded twice and a new photo still uploads; a copy of an uploaded file is a local copy; a paused computer uploads nothing and then resumes; the heartbeat and snapshot reach the shared folder.
2. **The real-service check pass** (list below; work so far is from decisions #98 and #99, committed 26 Nov as `0090f63`. Next: the read-only `drive` run on the real G: Drive, the `versions` observations, then Flickr groups 2 and 3), then the Step 9 plan for your approval.
3. **Decision checkpoint before step 9 (answered 25 Nov, decision #95):** (a) code 9 stays a Problem until checked on the real service; (b) the real-service check pass comes before step 9, starting with how Google Drive marks online-only files; (c) a real Python 3.10 run before step 10, macOS and Linux after the Windows release. The original three questions were: (a) Flickr's code 9, *duplicate detected*: keep it a Problem or treat it as "already on Flickr" (needs one read-only check of the real service); (b) when to do the real-service check pass (the list below), and which of its items could change step 9; (c) a real Python 3.10 run, and a real macOS or Linux run, and when.
4. **Step 9 (plan saved 26 Nov, decision #100; 9a and 9b built, 9b review fixes in decision #103, 9c plan approved in decision #107, 9c-1 Review done, 9c-2 Backups done and reviewed, 9c-3 Settings and 9c-4 folder tags done and reviewed, 9d-1 done, 9d-2 built, decisions #127 to #136):** server, dashboard and local API in six parts (9a server core, 9b Overview, Skipped and Folders, 9c Review, Backups and Settings, 9d Setup, 9e the local API, 9f the final check), a review stop after each; see `PLAN.md` → *Build order*. **The real-service checks are postponed until just before step 10** (decision #100); item 2 above stays open. **Step 10** README, version, migrations.

8d-1 (`services.py`, the object graph and the `Services` methods) is committed as `2bc0856`. Each part ends with a review stop. Plan: `PLAN.md` → *Build order*; reasons: decision #83.

## Outstanding issues

### Waiting on you
- **9d-3 is committed; try it** (restart FlickrSync first): steps 4, 5 and 7, with the paid-account note and **Forget library list** (#141). Uploads now wait for every required Setup step (#142). It uses your real account (login and library listing only). Check that the account ID link in step 5 opens your photos. Then a code review before 9d-4.
- **After the history rewrite (2 Dec, R217, R218):** local branches `backup/before-reword-20261202` and `backup/before-combine-20261202` can be deleted once you are happy; any other clone needs `git fetch` and `git reset --hard origin/main` (save local work first).
- **Design system, done (1 Dec; decisions #115 and #116, R187, R188):** you approved Overview, Skipped, Review, Backups, Settings and `DESIGN.md`. They are built into `flickrsync/dashboard.html` (with the Skipped chip bug fixed) and checked by `tests/test_design.py` (21 tests). The mockup canvas has a **Style guide** screen and a redrawn Review; `CLAUDE.md` has the rule. Your changes while approving are in: Review as one card per file with plain green-tick buttons, Settings with pull-down menus and a full-width Save card, the Setup mockup's Drive buttons aligned to the top. **You looked at the restyled tabs in the real app and approved them (2 Dec);** the button shadow ("soft lift", decision #113) stays as it is, and the wording under the Folders Browse button stays. **Deferred, to plan as a feature after step 9 (you agreed):** the Overview's *Now uploading* card, the estimate card's stat tiles and per-day strip, and progress bars on the Computers rows; they need new data.
- **Design checks, 1 Dec (decisions #118 to #121, R191 to R194):** every button has the space `DESIGN.md` asks for; padding is on the spacing scale (the mockup too); a disabled button is its normal look at half strength; the Skipped table has one File column and its Previous / Next show only with more than one page; the busy demo shows every screen state, and with it a real bug was found and fixed (the Folders list went blank while an Upload-once folder was uploading). `tests/test_design.py` (21 tests) enforces gaps, margins, padding, button spacing and shadowed helpers. **Restart and Quit (2 Dec; decision #125, R199):** `Stop FlickrSync.cmd` is done (ends a running FlickrSync from outside), and Settings has a **Restart or quit** card at the top of the right-hand column, above Safety guarantees. Restart reloads the page by itself when the app is back; Quit asks first, then shows "FlickrSync has stopped". **Fonts (2 Dec; decision #123, R197):** the app now bundles Inter, Space Grotesk and JetBrains Mono (`flickrsync/fonts/`, 310 KB; Latin, Cyrillic, Greek and Vietnamese, Asian scripts left for the next version, decision #124) and serves them itself; before this it drew Segoe UI and Consolas, because the fonts were only used if installed. **Still unchecked:** the Backups space warnings (they need a connected Google Drive) and Setup's 9d-4 parts (not built).
- **Code review of 9c-3 and 9c-4 (2 Dec; decision #126, R200):** four findings; three fixed with tests (a list inside a tag list crashed `valid_tags`; turning start at login off when the uninstall fails no longer claims it is off; a tag edit is stamped after the tags it replaces, so a computer with a fast clock cannot pin its tags). The fourth, the dropped global tags setting, you confirmed can stay dropped. 1,432 quick tests.
- **Start upload now (decision #143) is built and committed; try it** (restart FlickrSync first): Setup step 11. If this computer has already uploaded something, the step shows Done. Not yet looked at in a browser.
- **Next:** the 9d-3 code review (with #143), then 9d-4 (adding another computer), each with a review.
- **To look at any tab with lots of data (the busy demo):** from the FlickrSync folder run `python docs/mockup/drafts/run_busy_demo.py`. It builds fake data in a temporary folder the first time, starts FlickrSync on it, and opens the dashboard in your browser (it prints the address; it is http://localhost:8766/ while your real FlickrSync is running, 8765 if not). Press Ctrl+C in that window to stop it; `--reset` rebuilds the data. It is not connected to Flickr, uploads nothing and never touches your real data folder. For an empty demo instead, run `python run.py --no-browser` with `FLICKRSYNC_DATA` pointing at an empty throwaway folder.

### Wired in step 8 (end-to-end tested in 8e)
Everything built in steps 1 to 7 is now called by `services.py` and `jobs.py` (decisions #93 to #95): start-up and shutdown order, the engine's 23 jobs, the upload step, the pause reasons (login, Drive folder, shared folder, newer major format, recovery, full Drive, unreachable shared folder, cloned computer ID), the other apps' exchange rule, the HEIC 1 GB rule, the shared drive lists, fingerprint reuse, and the re-launch after `Engine.restart_ready` (8c). The pieces are tested through the real services with a fake Flickr, and `tests/test_e2e.py` runs the whole app (start, upload, shut down, restart, no re-upload).
- **Run options [8c, built]:** `--restore`, `--backup-now`, `--footprint`, `--install-heic`, `--install-autostart`, `--import` and `--new-computer-package` all work now.
- **Not done on purpose, for step 9:** adding a folder from another computer's drive suggestion (`drives.prefill`), the server's calls into `RealServices` (`rewire()`, `note_newer_format()`, `setup_echo`, `estimate`, `findings`, a rescan-now call), and publishing `dashboard_url`.
- **Dashboard [9]:**
  - The Backups tab (Drive card, options, Restore), "Restore this computer from a backup" on Setup, and the recovery banner.
  - The Overview estimate card.
  - Setup endpoints (Install for me must ignore any request body).
  - The local API server, which must follow the batch D answers in `PLAN.md` step 9: only the lookup handler holds the `LookupCache`, cache hits cost no rate budget, a per-app per-call `RateLimiter` in front of every endpoint, an ended change-feed call answers 200 with the cursor it was sent.
- **Docs [10]:** `README.md` still describes the handoff kit; rewrite for git clone / git pull.

## Build progress (details: `DECISIONS.md` by number, `REVISIONS.md` by date)

| Step | What | Commit | Decision |
|---|---|---|---|
| 0a to 0d | Layout, `spec/v1`, `cedarwoodcommon`, `flickrcommon`, contract tests, safety and source scans | `d4693f2` `64954d1` `19b9458` `f3cff23` | |
| 1a to 1d | Config, databases (`state.db`, `catalog.db`), running totals and housekeeping, scanner | `1c38255` `c9941d8` `e9c6f1a` `d8868f5` `88e7b19` `120ab92` | #54, #56 |
| 2 | Flickr client layer and allowlist | `c2e5f05` | |
| 3a to 3c | Catalog, HEIC converter, matcher | `e111cbe` `4edc7f8` `a8fb93e` `a305c32` | #60 to #62 |
| 4a to 4e | Budget, heartbeats, claims, other apps, decisions, snapshots, drives, new-computer package, n-computer simulation | `7165fb7` `bd1b420` `cc6bf6f` `4527fd3` `ddc71a3` | #63 to #68 |
| 5a to 5e | People-tag removal, upload pipeline and crash recovery, parallel uploads and statistics, engine threads, memory watch and soak test | `3f6f561` `b6b67ac` `85e22b0` `4135800` `1dd32f1` `ac0a737` | #69 to #74, #78 |
| Reviews | Code review of 23 Nov (10 findings, all fixed; finding 9 in #88) | `786359a` `2752e7d` | #75, #76, #88 |
| Efficiency A to D | Read gates, `peer_claims`, batched ledger, weekly Drive cadences, `heavy_ok`, local API limiters | `a5f2e90` `e3800f4` `84bc533` `2eeccde` | #77 |
| 6a to 6c | Local backups, start-up recovery, weekly Drive copy, Drive space, footprint report | `1af3594` `b6f45bf` `d85b158` | #79 to #81 |
| 7 | Activity clock and time-to-finish estimate | `4703d32` | #82 |
| Review 24 Nov | Nine findings: PNG/TIFF people tags, recovery, ledger lock, backups, engine hold; parallelism now probes up from 2 | `3950522` `6116070` | #84, #85 |
| 8 plan | Step 8 in five parts | `3950522` | #83 |
| **8a** | `setupcheck.py`, `shared.SetupEcho`, `Matcher.dry_run` | `55edb09` | #86 |
| **8b** | `autostart.py`: Windows `.vbs`, macOS LaunchAgent, Linux desktop entry and systemd user service; takes effect at the next login; out-of-date detection and fix | `179c03e` | #90 |
| **8c** | `run.py`, `__main__.py`, `instance.py`, the three start-up files; single instance, start-up and shutdown order, every flag | `2acf623` | #91, #92 |
| **8d-1** | `services.py`: the object graph, `rewire()`, pauses for a missing login, Drive folder or shared folder, the `Services` methods | `2bc0856` | #93 |
| **8d-2** | `jobs.py`: every engine job by group, the upload step, `Engine.sleep` | `7865fe7` | #94 |
| **8d-3** | pause reasons in one place, the recovery job, the other apps' exchange rule, HEIC memory rule, shared drive lists, fingerprint reuse | `7865fe7` | #95 |
| **8e** | `tests/test_e2e.py`: the whole app with the fake Flickr; the slow tests run (1,201 pass) | `a4c7ab4` | #96, #97 |

State of the data formats: `state.db` format 6 (decision #112), `catalog.db` per `snapshot.sql`, spec v1.6.

## Spec changes during the build
- **v1.4 (21 Nov 2026):** `forget_computer` decision lines name the hidden computer in a `forget` field; pairing polls can answer `denied` and `expired` (decision #50).
- **v1.5 (21 Nov 2026):** a lookup can answer `skipped` with reason `possible_match` and the candidates in `flickr_ids` (decision #56).
- **v1.6:** the local API's limits (decision #77).
- The spec's example times (for example `1763740800`) are in November **2025**; harmless. The sample month files are named `2025-11`.
- Heartbeats carry three extra FlickrSync fields for the Setup echo (`setup_token`, `setup_token_t`, `seen_tokens`). The contract allows extras, so the spec is unchanged.

## Found on the real machine
- Google Drive for desktop's `G:` reports **FAT32** (volume ID `1983-1116`, label "Google Drive").
- `pillow` 13.0 and `pillow-heif` 1.8.1 are installed here, so the HEIC tests run for real.
- Python 3.14.10 came from winget for the current user; open a new terminal so it's on PATH, or use `%LOCALAPPDATA%\Programs\Python\Python314\python.exe`.

## The user's setup
- Two computers today, both native Windows, each with Google Drive for desktop on the same Google account.
- One `FlickrSync` folder, created by the app in a location the user chooses: `shared` available offline; `backups`, `export` and `drive-index` online-only.
- A Flickr library of more than 1 TB, originally uploaded through Flickr's web uploader and Uploadr. External drives that get plugged in and out.

## Defaults the user accepted without discussing
Plain Python install (no .exe), Python 3.10+; uploads at the same time: Automatic (up to 4); new uploads private; oldest first; claim wait 10 minutes; 2 GB backup cap.

## Running the tests
- Quick: `python -m unittest discover -s tests` from the repository folder (about 3 minutes).
- Slow (soak, footprint, full-scale timing): set `FLICKRSYNC_SLOW_TESTS=1`. Run them before a release and after changes to the engine, storage or sharing.
- The code avoids anything newer than Python 3.10 (a test checks this).

Some draft code written early in the first session was discarded; the build started again from the plan.

# Moved from STATUS.md on 8 Dec 2026

Finished items, unchanged.

- **Step 9:** 9a, 9b, 9c, 9d-1 to 9d-3, Setup step 11 with **Start upload now**, the two file splits, and **Forget computer** with the one-account rule (decisions #138 to #154). All committed.
- **Three ways to upload a file twice are fixed** (decisions #155 and #156, code reviewed, committed): a change of Drive location, key or login during an upload; claims left behind in an old shared folder; and a long upload whose answer was lost.
- **Setup step 10 says its dry run is a sample** (decision #158), from trying it on the second computer.
- **Restart picks up newly installed HEIC support** (decision #159).
- **The claim rules are rebuilt and a stopped Google Drive sync pauses uploads** (decisions #160, #161; `state.db` format 7; code reviewed).
- **A file that can't be read no longer stalls its folder** (decisions #162, #163; code reviewed).
- **The tests are much faster,** here and on GitHub (decisions #164, #165). A GitHub run took under 5 minutes when macOS had a machine free.

## STATUS.md as it stood before the 18 Dec 2026 wrap-up (fourth session)

Moved word for word, so nothing shortened in the new `STATUS.md` is lost (decision #236). Headings are one level lower.

## Status

**As of 18 Dec 2026.** Build steps 0 to 8 are done, and the dashboard (step 9) is built and screen-checked. The real-service checks are under way. **Version 1 is Windows only** (decision #191).

### Done

- **Steps 0 to 9 and 11:** built, committed and code reviewed (#215 to #218, #220, #222 and #223 reviewed; the last round of fixes not reviewed again). No real app has called the local API yet. 9d-4 (a second computer): yours is set up and has uploaded; the Known drives card is not yet tried.
- **People data:** the test-account check passed for made-up samples (#207 to #209). A check on your own tagged photos then found your name going out as a tag.
- **12 Dec:** **Names to remove** (#217) and the review fixes (#218). Your Flickr library was read (332,337 items); `wire` passed on your 25 test files; duplicate detection held back all 6 already-on-Flickr files.
- **Also built (12 Dec):** the new Review rule (#220, changed by #228), the status saying why it waits before an upload (#222), and **Open full size** in Review (#223).
- **First real upload, checked (13 Dec):** 24 test files uploaded; private, no names in tags or titles; `realcheck.py original` passed on downloaded JPEG, PNG, TIFF and HEIC files (Flickr keeps a TIFF as a JPEG); the samples are deleted from Flickr.
- **Second computer (13 Dec):** on the right account; it uploaded 6 test files and matched 3 already on Flickr (seen in the shared folder). One JPG failed twice (connection aborted), then went up.
- **14 Dec:** new uploads are tagged with the computer ID, not its name (#225; spec v1.11). The 30 files uploaded before still carry the names.
- **15 and 16 Dec:** a size check caused a duplicate upload (deleted by hand): Flickr gives no true size. Name-only matches are now compared by picture (#228, #229; built and code reviewed). Decisions 138 to 177 archived.
- **Public repository (16 Dec, #230):** noreply commit email, a pre-commit secrets check, GitHub secret scanning and push protection on (its one alert was a made-up test value, closed). README rewritten.

### In progress

- **Picture check (#228) tried in the real app (18 Dec, #233):** passed with uploads paused: a same picture with a changed date went to Review (0.3), a different picture was ruled out (15.1, 55.1, 57.1), a file with no twin was treated as new, nothing uploaded. Steps: `docs/steps/PICTURE-CHECK.md` (done).
- **External drive:** the picture check is done and the steps stop after every input step (#234). The trial drive is **`J:`** (USB; removable to the app); read `X:` in the file as `J:`. Step A.6's copy is done: `J:\FlickrSyncDriveTest` has 33 files (30 not on Flickr, 3 HEIC that are), checked. A.1 to A.5, A.7 not run.
- **Trial on your two computers:** the small folders are done; the external drive steps are agreed (#226).

### Next

**Pick up here:** with your photos and `J:` plugged in, section A of `docs/steps/EXTERNAL-DRIVE.md`, which updates both computers (#225). Without them, `docs/TASKS-NO-PHOTOS.md`: next is the offer to add the Flickr notice to the mockup (Settings tab, bottom). Your real app has no folders, so it shows Setup step 8 and uploads nothing.

**Check these first in a new session (not run or not seen):**
- **GitHub** (`gh run list --limit 3`): check the run for the push of this wrap-up (the commits since the last pushed run are docs only); those before passed.
- **#228:** compared on real photos (done, #233). Not yet seen: **Open full size** on HEIC and TIFF; the code-review fixes were not reviewed again. Setup's final check may be slow for a file with many namesakes.
- **Names to remove:** the #218 box changes were seen in the busy demo; not on your real data.
- **In the running app:** the waiting status (#222) at the next real upload; **Open full size** with HEIC and TIFF (a JPG opened, #223); the `match_notes` rows behind the log lines (#227).
- **Second computer:** the tags and privacy of its 6 uploads on Flickr (**Names to remove** shows your list: confirmed).
- **The hint** under the computer's name (#225): unseen.
- **By hand:** the new-computer banner's two buttons, Setup after **This is a new computer**, and step 5 with a real account.
- **By eye:** Overview folders line and **Now: N at a time**; Skipped, a refused upload scrolls into view; Folders, Edit tags and Cancel the rest; Review, bulk questions and Show more; Backups, red warning and automatic recovery; Setup, restore box, HEIC not installed, change-location question, final check and step 11; Settings, computer tables, other apps and a ready package.

The order for version 1 (*Build order*):

1. **The screen check:** done, apart from what waits (5+ computers and dark theme, #198).
2. **Real-service checks:** Drive space on the real account, Drive's old versions, start at login after a sign-out. Some wait (#199).
3. **Trial on your two computers:** a small folder first, then an external drive.
4. **Release (step 10):** README (done), the Flickr notice in the dashboard, version 1.0.0, migrations, slow tests, tag.

### Open bugs

All are in `docs/KNOWN-ISSUES.md`. The ones that matter now:
- **The top banner says Ready** while files are still unchecked, and nothing says checking waits for power (`NEXT-VERSION.md`).
- A name in a **file name** (Flickr shows it as the title), a caption or a video still reaches Flickr.
- A folder doesn't follow its drive to a new letter (#196).
- **Skipped tab buttons:** a second upload is still possible in a narrow window.

### Waiting on you

- **Old name tags (optional):** on Flickr, change `flickrsync:by=<name>` to `b9bba3` (this PC's 24) or `0dd4a7` (second PC's 6). Leave the `sha1` tag.
- **Clear up the test:** delete `Testing\20261214\test-data`, `Testing\20261211\photos`, `H:\My Drive\test_20261211_001`, `Testing\20261215\first-flickr` (your downloads), `Documents\personal\Cedarwood\Debug\20261215` (PC 2's data copy) and the sample photos on the test Flickr account.
- **Old versions:** check the test account's Storage total (0.28 GB), then `versions --cleanup`.
- **9e-2a (#180, #181):** should a requested file that a local app later moves or deletes be followed?
- **9e-1 (#178):** should the three answers the spec doesn't cover change, and should a pairing request show outside Settings?
- **9d-4c:** the Known drives card, tried in section D of `docs/steps/EXTERNAL-DRIVE.md`.
- **Build-process task, Stage 4** waits for "apply".

### Tests

- **All 1,969 tests passed, slow ones included** (16 Dec, with #228). Quick tests with #230: 1,974 run, 3 skipped. No app code changed since.
- GitHub runs the quick tests and the document check on every push (#197).

### Working notes

- **After a code change,** restart FlickrSync (**Settings → Restart**).
- **A test copy:** `set "FLICKRSYNC_DATA=C:\Users\acapi\Documents\personal\Cedarwood\Testing\20261214\test-data"` then `py -3.14 run.py` in Command Prompt; keep Start at login off. Steps: `REAL-SERVICE-CHECKS.md`. `REAL-SERVICE-CHECKS.md` and older steps files still show `C:\` paths.
- **Lots of data:** `Start busy demo.cmd` (port 8766 while your real FlickrSync runs).
- **Commands:** `/pickup` (start of a session: where we left off), `/start-step`, `/fix-bug`, `/add-feature`, `/change-design`, `/safety-review`, `/busy-demo`, `/wrapup`; the `code-reviewer` agent takes a pack from `python tools/review_pack.py`.
- **Public repository (#230):** a pre-commit hook checks for secrets; in a new clone run `git config core.hooksPath .githooks`. See `docs/PUBLIC-REPOSITORY.md`.
- **Away from your photos:** the task list and its status are in `docs/TASKS-NO-PHOTOS.md`.

### Where things are

- Specification: `docs/PLAN.md` and `docs/plan/`. Decisions: `docs/DECISIONS.md`. Problems: `docs/KNOWN-ISSUES.md`. History: `docs/archive/`.
- **Your setup:** two Windows computers with Google Drive for desktop on one account, a Flickr library over 1 TB, external drives. Defaults: up to 4 parallel uploads, private, oldest first, claim wait 10 minutes, 2 GB backup cap.

## Moved from STATUS.md on 18 Dec 2026 (decision #239, scope narrowed)

- **Earlier plan (#237):** six items (first scan stuck, offline drive not noticed, sent bytes vs fingerprint, unreadable file retried for ever, *Finish about* date, banner says Ready). Item 2 is documented and in the mockup (Folders: an Offline upload-once row with **Rescan for new files** pressable). The Folders mockup also has two layout changes (#238): the row icon level with the path (Watched and Upload once), and **Got it** to the right of the tags-changed note, centred. **No code is built yet; waiting for your "go".** The plan is `docs/FIXES-BEFORE-1.0.md` (order 2, 1, 4, 3, 6, 5); items 1 and 3 to 6 get their own decision entries when agreed. Item 2 first measures one drive-root check on `J:` (the 1-minute interval).

## Moved from STATUS.md on 18 Dec 2026 (wrap-up, sixth session; text replaced by the 18 Dec lines)

> **As of 18 Dec 2026.**

> ## In progress

- **Scope for 1.0.0 (#239): one folder on an external drive, one computer.** Fix, in order: item 2 (offline drive, with a folder following its drive to a new letter, reversing #196), item 1 (first scan stuck), item 7 (interrupted upload counted across restarts). Optional, last: 6 and 5. Deferred: 3 and 4 and the rest. The Folders mockup is agreed: two new sample rows (*Moved from J: to K:*, and a refused move), Full rescan as a button, two rows of buttons, **Got it** as a link (#240, #241).

> **Pick up here:** item 2 is built, with the Folders page changes (#242); restart FlickrSync, then try it with the real drive (unplug, replug, a different port or letter). Item 1 (first scan stuck): the log now says what is running (#243); the cause is not found, so the fix waits for your choice. Item 7 (interrupted upload counted across restarts) is built (#244). Next: items 6 and 5 (optional), then the real-drive trial of items 2 and 7.

> - **GitHub** (`gh run list --limit 3`): check the run for the push of this wrap-up; the last three passed.

> - **A first scan can stick** until FlickrSync restarts (18 Dec, unexplained).
- **An upload-once folder's drive** is noticed missing or back only by a rescan, and **Rescan** is grey while it is Offline.

> - A folder doesn't follow its drive to a new letter: fix agreed with item 2 (#239).

> - **Try item 2 with the real drive** (restart FlickrSync first): unplug and replug `J:` (same port, then another), and press **Rescan for new files** while Offline. The people-data gap is deferred with a README and Flickr-notice line (agreed).


## Moved from `STATUS.md` on 19 Dec 2026 (wrap-up), word for word

- **12 and 13 Dec:** your Flickr library read (332,337 items); new Review rule (#220, #228), waiting status (#222), **Open full size** (#223). First real upload checked: 24 files private, no names; `realcheck.py original` passed on JPEG, PNG, TIFF and HEIC. Second computer set up and uploaded 6 files.

- **14 to 16 Dec:** uploads tagged with the computer ID, not its name (#225). A size check caused a duplicate, so name-only matches are compared by picture (#228, #229). Public repository with a secrets check (#230).

- **External drive trial (18 Dec; `docs/steps/EXTERNAL-DRIVE.md`; the drive is `J:` on PC 1, `E:` on PC 2):** A, B and D passed. 30 files uploaded, 3 matched, all private with the right tags, no names (HEIC, JPG, video). PC 2 added the drive from the Known drives card, uploaded nothing twice, then 2 new files (tag `0dd4a7`). C.4 (eject while uploading) wasn't tried. C.2 failed: a drive that comes back isn't noticed (`KNOWN-ISSUES.md`).

- **Steps file changed (18 Dec, your yes):** a pause before E's rescan (and a resume step after it); **Quick:** lines on C.3, D.4, D.5 and E.4; `J:` and `E:` for `X:`; D.3 "press the button on the card, pick nothing"; PC 2 pastes replaced by the saved-state command; pastes I can read replaced by "say done" (#246; a rewrite of A to D is parked).

- **On PC 1,** if the folder still says **Offline**, restart FlickrSync and press **Pause uploads** at once (a restart ends the pause).

- **PC 2's saved state:** `curl.exe -s --create-dirs -o "G:\My Drive\Cedarwood\Testing\pc2-state.json" http://localhost:8765/api/state` on PC 2 lets PC 1 read it. Delete that file when done.

- **The steps-file changes** above (a yes, then I edit the file and list them).

- **GitHub** (`gh run list --limit 3`): check the run for the push of this wrap-up; the run for the code push (items 1 and 7) was still running at wrap-up, the two before it passed.

- **Slow tests** (`py -3.14 tools/run_tests.py --slow`): not run since items 2 and 7 changed the engine, scan and uploader; run them before a release.

**Pick up here:** run the slow tests, then `EXTERNAL-DRIVE.md` F (the real folder). Items 6 and 5 if wanted. Without the drive, `docs/TASKS-NO-PHOTOS.md`.

## Moved from STATUS.md on 19 Dec 2026 (the drive trial finished except one file)

- **Section F and G are the last trial steps** (the real folder, 19 Dec): the folder `K:\<your iPhone folder>\2026-10` is added as Upload once (339 files, 36 already on Flickr). Review decided (all 4 uploaded as new). 21 files uploaded and 5 checked on Flickr: private, right tags, no names. Uploads are **paused** with 279 left (246 photos, 33 videos, 1.86 GB); estimate 30 to 45 minutes after **Resume uploads**. Section E and C.4 wait until after 1.0.0 (#248).
- **Press Resume uploads** (section G step 5) when you are back, and say "resumed". The people-data gap is deferred with a README and Flickr-notice line (agreed).
**Pick up here:** `EXTERNAL-DRIVE.md` section G step 5 (the folder's row says completed; one PNG, `IMG_9163.PNG`, lost Flickr's answer three times and is being tried again), then step 6: check the 9 videos on Flickr. Then `docs/steps/RELEASE.md`. Without the drive, `docs/TASKS-NO-PHOTOS.md`.

## Moved from STATUS.md at the 19 Dec 2026 wrap-up (second move that day)

**As of 19 Dec 2026.** Build steps 0 to 9 and 11 are done. The real-service checks and the external drive trial are under way. **Version 1 is Windows only** (decision #191).
- **Remaining before 1.0.0 (#239):** item 2 passed on the real drive (19 Dec, #249); item 7's real trial waits for after 1.0.0 (#247). Items 6 (banner says Ready) and 5 (*Finish about*) are left out of version 1 (#250), as are items 3 and 4 and the rest.
- **GitHub** (`gh run list --limit 3`): the last push's run passed; the doc edits of this session are committed with the wrap-up, so check the run of that push.
- **Slow tests** (`py -3.14 tools/run_tests.py --slow`): passed 19 Dec after items 2 and 7 (2,008 tests, skipped 2, 8½ minutes). Run them again before the release tag.
- **Names to remove** on your real data; the waiting status (#222) at a real upload (the `match_notes` rows were checked 19 Dec and match, #250); the hint under the computer's name (#225).
3. **Trial on your two computers:** small folders done; the external drive under way.
4. **Release (step 10):** README (done), the Flickr notice, version 1.0.0, migrations, slow tests, tag.
- **A first scan can stick** until FlickrSync restarts (18 Dec, unexplained; logging added, #243).
- **2,010 quick tests pass on Python 3.14** (19 Dec; plain `python` here is 3.10, where four files fail on the version check: use `py -3.14`). The slow ones were last run on 16 Dec (1,969, with #228) and not since items 2 and 7. GitHub runs the quick tests and the document check on every push (#197).

## Moved from STATUS.md at the 19 Dec 2026 wrap-up (the three external-drive bullets, replaced there by one summary)

- **External drive trial (18 Dec; `docs/steps/EXTERNAL-DRIVE.md`; the drive is `J:` on PC 1, `E:` on PC 2):** A, B and D passed. 30 files uploaded, 3 matched, all private with the right tags, no names (HEIC, JPG, video). PC 2 added the drive from the Known drives card, uploaded nothing twice, then 2 new files (tag `0dd4a7`). C.4 (eject while uploading) wasn't tried. C.2's failure (a drive that comes back isn't noticed) is fixed (#242, #249).
- **18 Dec (version 1 is one folder on an external drive, #239):** item 2 built: an upload-once drive is noticed offline and back within a minute, **Rescan** works while Offline, a folder follows its drive to a new letter, new **Full rescan** button, Folders page changes (#240, #241, #242). Item 7: an interrupted upload's 30-minute wait now counts across restarts (#244). Item 1: not fixed, the watchdog and scan log lines will show the cause next time (#243). Code reviewed, findings fixed (#245). All pushed.
- **19 Dec (item 2 on the real drive, #249):** passed: offline and back, a new letter (`J:` to `K:`), 2 files uploaded private with the right tags. Section E and the eject-while-uploading check wait until after 1.0.0 (#248), item 7's trial too (#247). Steps: `DRIVE-FIXES-TRIAL.md`. Slow tests passed (2,008, skipped 2).

## Moved from STATUS.md at the 20 Dec 2026 wrap-up (one bullet, replaced there by a pointer)

- **18 Dec:** picture check tried in the real app, passed with uploads paused (#233). Known-issue details moved to `KNOWN-ISSUES-DETAIL.md` (#235).

## Moved from STATUS.md at the 20 Dec 2026 wrap-up (two more bullets: the footer item, done; and 12 to 16 Dec)

- **Page footer with Flickr's notice (#251):** done: mockup, `DESIGN.md`, the plan, the dashboard and its tests. Seen in the real dashboard after a restart (20 Dec): the text matches `DESIGN.md`.
- **12 to 16 Dec:** first real uploads checked, the Review rule and waiting status (#220 to #229), uploads tagged with the computer ID (#225), public repository (#230). Moved text: `docs/archive/STATUS-history.md`.

## Moved from STATUS.md at the 20 Dec 2026 commit (one bullet, replaced there by a pointer)

- **19 Dec (later; the real folder and the release work):** 331 files uploaded, 44 skipped, none twice; 9 videos and 21 files checked on Flickr (private, only the checksum and `b9bba3` tags, no names) (#256). The `match_notes` rows (#227) match the spec; the waiting status (#222) was seen at a real upload (#250, #254). Flickr's notice is a footer on every page (#251); the README, release steps (`docs/steps/RELEASE.md`) and what is left out of version 1 are recorded (#250, #252, #253); the local API questions are kept as built (#255). 2,010 quick tests pass.

- **19 Dec (release 1.0.0, #257 to #260):** the Drive space check on the real `G:` passed (#257); the slow tests passed; `VERSION`, `README.md` and `TASKS-NO-PHOTOS.md` say 1.0.0 (#259); Claude gives you delete commands, never deletes (#258); release notes written, committed and tagged, then published on GitHub (#260).

## Moved from STATUS.md at the 20 Dec 2026 wrap-up (second session; two bullets, replaced there by one pointer)

- **12 to 16 Dec:** first real uploads checked, Review rule and waiting status (#220 to #229), computer ID tag (#225), public repository (#230). Full text: `docs/archive/STATUS-history.md`.
- **18 Dec:** picture check passed (#233); known-issue details moved (#235). Full text: `docs/archive/STATUS-history.md`.

## Moved from STATUS.md at the 20 Dec 2026 wrap-up (third session; the 20 Dec bullet, the Pick up here paragraph and three checks, replaced there by updated lines)

- **20 Dec (#261, #262):** the footer was seen in the real dashboard. A later review of the first limits is noted (#261). Video support is planned and measured on the real library (details in #262): `docs/plan/23-video-support.md`, ffmpeg **required**; approved (#267) and being built; the date rule is built, rule 7 unchanged until the download is. Decisions #178 to #184 moved to `docs/archive/`. **Mockup for video support drawn (#263 to #266):** the Review video card (first frame, **Play** and **Restart** at the bottom of the player window, **Close player** always at the top right, no retry button), the Setup step *Video support* (12 steps, a failed download shown) and the video player on the Style guide; the canvas is updated.
**Pick up here:** 1.0.0 is out; video support (#262, #267, #268) is being built. Done: ffmpeg measured and run (34 videos), the download module (code reviewed), Setup step 3 *Video support* with **Download ffmpeg** (12 steps), rule 7 text. Next: the mockup still says 83 MB, ffmpeg 9.1, **Install for me** (pin: 170 MB, n8.1.3, **Download ffmpeg**), then the screen check, uploads waiting without ffmpeg, frame comparison, viewer. The player's move into `DESIGN.md` needs a split first. Otherwise *Waiting on you*. Without the drive, `docs/TASKS-NO-PHOTOS.md`.
- **GitHub** (`gh run list --limit 3`): every run to the video-support mockup push passed. The #267 commit and the 20 Dec wrap-up are pushed (20 Dec); check that run first.
- **Slow tests:** passed 19 Dec after the footer change (2,010 tests, skipped 2, 7½ minutes); not run since the video date rule (`flickrcommon/match.py`) changed; the quick tests pass (2,012).
- **ffmpeg:** run on 20 Dec with a GPL build (`Documents\opt`); run the downloaded LGPL build once to confirm `libopenh264`.

## Replaced in the 23 Dec wrap-up (word for word)

**As of 20 Dec 2026.** Build steps 0 to 9 and 11 are done. The external drive trial is done (one PNG left, #256); **version 1.0.0 is released** (tag `v1.0.0`, GitHub Release and notes in `docs/RELEASE-NOTES-1.0.0.md`; the tag's GitHub run passed). **Version 1 is Windows only** (decision #191).
**Pick up here:** 1.0.0 is out; video support is being built. ffmpeg was run on the real videos (34: 29 HEVC, 5 H.264; the downloaded LGPL build has `libopenh264`). Next: fix the Setup mockup text (it says 83 MB, ffmpeg 9.1, **Install for me**; the pin is 170 MB, n8.1.3, **Download ffmpeg**), the screen check of step 3, a review of the Setup wiring, then the frame comparison and the viewer. The player's move into `DESIGN.md` needs a split first. Also the limits review (step 2 of `docs/LIMITS.md`). Without the drive, `docs/TASKS-NO-PHOTOS.md`.
- **GitHub** (`gh run list --limit 3`): every run to the 20 Dec wrap-up passed. The video-support build commit and this wrap-up are committed; check the run for the last push first.

## Replaced on 23 Dec, the return to 1.0.0 code (word for word)

- **20 Dec (#261 to #269):** video support is approved and being built (#267; details in #262 and `docs/plan/23-video-support.md`): the date rule, the **Download ffmpeg** module (code reviewed), Setup step 3 *Video support* (12 steps) and rule 7 with two fixed buttons (#268) are built and committed; the mockup was drawn earlier (#263 to #266). The limits review started: `docs/LIMITS.md` (#269). `CLAUDE.md` was rewritten as a whole. Decisions #178 to #184 moved to `docs/archive/`.
**Pick up here:** 1.0.0 is out; video support is being built. The Setup mockup text is fixed (170 MB, n8.1.3, **Download ffmpeg**; #270; `Setup`, `SetupFirst`, `MOCKUP.md`, canvas updated, 22 Dec). Next: you look at step 3 in the busy demo in light and dark (not yet seen), a review of the Setup wiring, then the frame comparison and the viewer. The player's move into `DESIGN.md` needs a split first. Also the limits review (step 2 of `docs/LIMITS.md`). Without the drive, `docs/TASKS-NO-PHOTOS.md`.
- **GitHub** (`gh run list --limit 3`): every run to the 20 Dec wrap-up passed. The 22 Dec mockup fix and this wrap-up are committed; check the run for the last push first.
- **Slow tests:** passed 19 Dec (2,010 tests); not run since the video date rule (`flickrcommon/match.py`) and the Setup change; the quick tests pass (2,040).
- **Not seen or not run:** the new step 3 card on screen (light and dark; `py -3.14 docs/mockup/drafts/run_busy_demo.py`, Setup tab, do not press Download ffmpeg); the Setup wiring was not code reviewed; a real download of ffmpeg from the Setup button; the restart during a download.
- **2,040 quick tests pass on Python 3.14** (20 Dec; plain `python` here is 3.10, where four files fail on the version check: use `py -3.14`). The slow ones last passed on 19 Dec before the footer change. GitHub runs the quick tests and the document check on every push (#197).

## Replaced on 24 Dec, the pause and retry fix (word for word)

**As of 23 Dec 2026.** Build steps 0 to 9 and 11 are done. The external drive trial is done (one PNG left, #256); **version 1.0.0 is released** (tag `v1.0.0`, GitHub Release and notes in `docs/RELEASE-NOTES-1.0.0.md`; the tag's GitHub run passed). **Version 1 is Windows only** (decision #191).
- **The external drive trial is finished except one file** (19 Dec): the real folder `K:\<your iPhone folder>\2026-10` (Upload once, 339 files) has 331 uploaded, 44 skipped as already on Flickr, 0 in Review, 0 Problems, no file uploaded twice. The 9 videos and 21 files before them were checked on Flickr: private, only the `flickrsync:sha1` and `flickrsync:by=b9bba3` tags, no names. **`IMG_9163.PNG` lost Flickr's answer four times** and is left (#256); uploads are **paused** so it isn't tried again. Section E and C.4 wait until after 1.0.0 (#248).
- **`IMG_9163.PNG` never gets Flickr's answer** (4 tries, 19 Dec, #256); left alone, uploads paused.
- **The paused PNG (#256):** uploads stay paused so `IMG_9163.PNG` isn't tried a fifth time; press **Resume uploads** whenever you want it tried. The people-data gap is deferred with a README and Flickr-notice line (agreed).

## Replaced in the 24 Dec wrap-up (word for word)

**Pick up here:** `main` is what users update from, so its code is the released 1.0.0; video work goes on the `video-support` branch (local until you ask for a push). Before video is released: photos must upload without ffmpeg (`tests/test_e2e.py` fails there until then), and the Setup review findings need fixing (`docs/plan/23-video-support.md`, section 7). Also the limits review (step 2 of `docs/LIMITS.md`). Without the drive, `docs/TASKS-NO-PHOTOS.md`.
- **GitHub** (`gh run list --limit 3`): check the run for the last push.
- **Slow tests:** passed 23 Dec on the 1.0.0 code with the new test (2,011 tests with the quick ones, skipped 2).
- **Video, not run:** a real download of ffmpeg from the Setup button; the restart during a download. You saw the step 3 card (23 Dec, good).
- **Release the fix as 1.0.1, or hold it.**

## Replaced in STATUS.md on 24 Dec 2026, when the two fix branches were merged (#278)

From `fix-pause-and-retries`:

**Pick up here:** the pause and retry fix (#273, #274) is committed on `fix-pause-and-retries`, not pushed or merged. You chose to work on other known issues before releasing 1.0.1, each on its own branch (#275). Waiting for your yes: put the #275 rule on `main`, archive older decisions (`DECISIONS.md` is nearly full), then plan an item (proposed: sent bytes not checked against the fingerprint). Video work is on `video-support` (#271; `docs/plan/23-video-support.md`, section 7). Also the limits review (step 2 of `docs/LIMITS.md`) and `docs/TASKS-NO-PHOTOS.md`.

**Check these first in a new session (not run or not seen):**
- **GitHub** (`gh run list --limit 3`): the last pushes to `main` passed (23 Dec); the fix branch is not pushed, so it has no run. Check the run for the last push.
- **Slow tests:** passed 24 Dec on the fix branch (2,033 tests with the quick ones, skipped 2).
- **Not seen or not run:** the kept pause in a running app or a test copy; the fixes made after the code review (not reviewed again); your other computer's `git pull` and restart after #271; a real download of ffmpeg from the Setup button (video branch), and the restart during it.

From `fix-sent-bytes-check`:

**Branch `fix-sent-bytes-check` (#277):** the bytes sent are checked against the fingerprint. Built, not merged or released; not code reviewed. `fix-pause-and-retries` has the newer status page.

**Pick up here:** `main` is what users update from, so its code is the released 1.0.0; video work goes on the `video-support` branch (local until you ask for a push). Before video is released: photos must upload without ffmpeg (`tests/test_e2e.py` fails there until then), and the Setup review findings need fixing (`docs/plan/23-video-support.md`, section 7). Also the limits review (step 2 of `docs/LIMITS.md`). Without the drive, `docs/TASKS-NO-PHOTOS.md`.

**Check these first in a new session (not run or not seen):**
- **GitHub** (`gh run list --limit 3`): check the run for the last push.
- **Slow tests:** passed 24 Dec with #277 (2,029 tests with the quick ones).
- **Video, not run:** a real download of ffmpeg from the Setup button; the restart during a download. You saw the step 3 card (23 Dec, good).

Two more lines:

- **Branch `fix-pause-and-retries` (#273, #274):** the pause is kept over restarts, and one file is no longer retried for ever. Not merged into `main`, so not released.
- **Release 1.0.1:** held until other items are done (your choice, 24 Dec). Until then, on `main` a restart still ends the pause: press **Pause uploads** again after one.

## Replaced in STATUS.md on 24 Dec 2026, at the wrap-up

- **Branch `release-1.0.1`:** the pause is kept over restarts, one file is no longer retried for ever (#273, #274), and a file is sent only if its bytes match its fingerprint (#277). Not on `main`, so not released.

**Pick up here:** branch `release-1.0.1` (#278) holds both finished fixes: the kept pause and retry limits (#273, #274) and the check of the sent bytes (#277), code reviewed together and fixed (#279; those fixes not reviewed again). It is on this computer only: not pushed, `main` is still 1.0.0. Next: a try in the running app, then more known issues (each on its own branch, #275) or the release. Video work is on `video-support` (#271; `docs/plan/23-video-support.md`, section 7). Also the limits review (step 2 of `docs/LIMITS.md`) and `docs/TASKS-NO-PHOTOS.md`.

- **GitHub** (`gh run list --limit 3`): the last pushes to `main` passed (23 Dec). Two commits on `main` (#275, #276) and the release branch are not on GitHub.

- **Slow tests:** passed 24 Dec on `release-1.0.1`, with the review fixes.

- **Release 1.0.1:** when you say "release". Until then, on `main` a restart still ends the pause: press **Pause uploads** again after one.

## Moved from STATUS.md on 24 Dec 2026 (wrap-up on protect-main), word for word

**As of 24 Dec 2026.** Build steps 0 to 9 and 11 are done. The external drive trial is done (one PNG left, #256); **version 1.0.0 is released** (tag `v1.0.0`, GitHub Release and notes in `docs/RELEASE-NOTES-1.0.0.md`; the tag's GitHub run passed). **Version 1 is Windows only** (decision #191).
- **Release 1.0.0:** `docs/steps/RELEASE.md` (#252): all 11 steps are done (the tag's run passed). Left out of version 1: items 6, 5, 3, 4 and the rest (#250), Drive's old versions, start at login, the screen checks (#253).
- **The external drive trial is finished except one file** (19 Dec): the real folder `K:\<your iPhone folder>\2026-10` (Upload once, 339 files) has 331 uploaded, 44 skipped as already on Flickr, 0 in Review, 0 Problems, no file uploaded twice. The 9 videos and 21 files before them were checked on Flickr: private, only the `flickrsync:sha1` and `flickrsync:by=b9bba3` tags, no names. **`IMG_9163.PNG` lost Flickr's answer four times** and is left (#256); uploads are **paused** so it isn't tried again. Section E and C.4 wait until after 1.0.0 (#248).
**Pick up here:** `main` is what users update from, so its code is the released 1.0.0; video work goes on the `video-support` branch (local until you ask for a push). Before video is released: photos must upload without ffmpeg (`tests/test_e2e.py` fails there until then), and the Setup review findings need fixing (`docs/plan/23-video-support.md`, section 7). Also the limits review (step 2 of `docs/LIMITS.md`). Without the drive, `docs/TASKS-NO-PHOTOS.md`.
- **GitHub** (`gh run list --limit 3`): check the run for the last push.
- **Slow tests:** passed 23 Dec on the 1.0.0 code with the new test (2,011 tests with the quick ones, skipped 2).
- **Video, not run:** a real download of ffmpeg from the Setup button; the restart during a download. You saw the step 3 card (23 Dec, good).
3. **Trial on your two computers:** done (the external drive trial is finished except `IMG_9163.PNG`, #256).
- **`IMG_9163.PNG` never gets Flickr's answer** (4 tries, 19 Dec, #256); left alone, uploads paused.
- **The paused PNG (#256):** uploads stay paused so `IMG_9163.PNG` isn't tried a fifth time; press **Resume uploads** whenever you want it tried. The people-data gap is deferred with a README and Flickr-notice line (agreed).

## Replaced in STATUS.md on 24 Dec 2026, when `main` was merged into `release-1.0.1`

**As of 24 Dec 2026.** Build steps 0 to 9 and 11 are done. The external drive trial is done; **version 1.0.0 is released** (tag `v1.0.0`, notes in `docs/RELEASE-NOTES-1.0.0.md`). **Version 1 is Windows only** (decision #191).

- **Branch `release-1.0.1`** (this computer only, not pushed, not ready to release): its own `STATUS.md` is newer on the release work and on `IMG_9163.PNG` (uploaded 20 Dec). Two faults in the fix for copies (#279) are open there. It needs `main` merged in (#280 to #282).

## Next

**Pick up here:** `release-1.0.1`. Video work is on `video-support` (#271; `docs/plan/23-video-support.md`, section 7). Also the limits review (`docs/LIMITS.md`) and `docs/TASKS-NO-PHOTOS.md`.

**Check these first in a new session (not run or not seen):**
- **GitHub** (`gh run list --limit 3`): check the run for the last push. The #282 push's run was still going when this was written. The #282 cause is inferred, so passing runs don't prove it.
- **Slow tests:** not run on `main` since the hook tests were added (last passed 23 Dec; 24 Dec on `release-1.0.1`).
- **Not seen or not run:** on `release-1.0.1`, the kept pause and sent-bytes check in a running app, and #277 against real photos (drive `K:`); your other computer's `git pull` after #271; on `video-support`, a real ffmpeg download and the restart during it.
- **#280:** the deny rules have not been tested on their own (the hook stopped `rm` first).

- **GitHub** (`gh run list --limit 3`): check the run for the last push. The last three on `main` passed (23 Dec). Two commits on `main` (#275, #276) and the release branch are not on GitHub, so they have no run.

- **Slow tests:** passed 24 Dec on `release-1.0.1` (2,064 tests with the quick ones, skipped 2). Run them again after the copy fixes.

## Moved from STATUS.md on 24 Dec 2026 to make room, word for word

- **18 to 19 Dec, the external drive (decisions #239 to #249; full text in `docs/archive/STATUS-history.md`):** trial sections A to D passed on both computers; item 2 (a drive noticed offline and back, a folder following its drive to a new letter, **Full rescan**), item 7 (an interrupted upload's wait kept across restarts) and the watchdog logging are built and code reviewed; item 2 passed on the real drive. Section E and the eject-while-uploading check wait until after 1.0.0 (#247, #248).
- **Release 1.0.0:** `docs/steps/RELEASE.md` (#252): all 11 steps are done (the tag's run passed). Left out of version 1: items 6, 5, 3, 4 and the rest (#250), Drive's old versions, start at login, the screen checks (#253).
- **The external drive trial is finished** (19 and 20 Dec): the real folder has 332 uploaded and 44 skipped as already on Flickr, 0 in Review, 0 Problems. `IMG_9163.PNG` uploaded on 20 Dec (#273).
- **`docs/steps/RELEASE.md`** (saved 19 Dec): the release steps, all done (#252, #253, #260).
The order for version 1 (*Build order*):
1. **The screen check:** done, apart from 5+ computers and dark theme (#198).
2. **Real-service checks:** Drive space on the real Drive only; the rest are left out of version 1 (#253).
3. **Trial on your two computers:** done (the external drive trial is finished).
4. **Release (step 10):** done, 19 Dec (`RELEASE.md`).

## Replaced in KNOWN-ISSUES-DETAIL.md on 24 Dec 2026, when the two copy faults were fixed (#283), word for word

- **Faults in the #279 fix (second review, 24 Dec; on `release-1.0.1` only, none fixed yet).** `free_copies` is in `scanner.py`; A is the other file, B its copy.
  - **Confirmed in the code, B can be uploaded wrongly:** when A's content is on Flickr, B keeps its link to A's row. If A is edited, then edited again or deleted before the new version is sent, B is released as never sent. The library list usually stops it, but not if it is out of date, or if you had answered **It's on Flickr** for A. Fix: remove the link once A's content is on Flickr, and keep B skipped (the Skipped tab shows A's name through that link).
  - **Confirmed in the code, B can stay skipped for good:** the fix leaves out A *waiting to be checked* (PENDING), which is what **Retry** makes it. If A is then edited or deleted, B is never checked again. Until fixed, the way forward above is unsafe after a **Retry**.

## Replaced in STATUS.md on 24 Dec 2026, when the 1.0.1 trial steps were saved, word for word

**Pick up here:** branch `release-1.0.1` (#278). `main` is merged in, and the two faults in the fix for copies are fixed and reviewed (#283; the two small fixes made after the review were not reviewed again). Next: a try in the running app, then more known issues (each on its own branch, #275) or the release. Smaller reported cases are open: `KNOWN-ISSUES-DETAIL.md`, *Copies of a file*. The branch is on this computer only, not pushed. Video work is on `video-support` (#271; `docs/plan/23-video-support.md`, section 7). Also the limits review (step 2 of `docs/LIMITS.md`) and `docs/TASKS-NO-PHOTOS.md`.
- **Not seen or not run:** the kept pause and the sent-bytes check in a running app or a test copy; #277's type and date check against your real photos (needs drive `K:`); your other computer's `git pull` and restart after #271; a real download of ffmpeg from the Setup button (video branch), and the restart during it.

## Replaced in STATUS.md at the 24 Dec wrap-up (the 1.0.1 trial), word for word

- **Branch `release-1.0.1`** (this computer only, not pushed, not ready to release): its own `STATUS.md` is newer on the release work and on `IMG_9163.PNG` (uploaded 20 Dec). Two faults in the fix for copies (#279) are open there. It needs `main` merged in (#280 to #282).
**Pick up here:** `release-1.0.1`. Video work is on `video-support` (#271; `docs/plan/23-video-support.md`, section 7). Also the limits review (`docs/LIMITS.md`) and `docs/TASKS-NO-PHOTOS.md`.
- **GitHub** (`gh run list --limit 3`): check the run for the last push. The #282 push's run was still going when this was written. The #282 cause is inferred, so passing runs don't prove it.
- **Slow tests:** not run on `main` since the hook tests were added (last passed 23 Dec; 24 Dec on `release-1.0.1`).
- **Not seen or not run:** on `release-1.0.1`, the kept pause and sent-bytes check in a running app, and #277 against real photos (drive `K:`); your other computer's `git pull` after #271; on `video-support`, a real ffmpeg download and the restart during it.

## Moved from STATUS.md on 27 Dec 2026

- **24 Dec (#280):** settings and a hook (`tools/hook_never.py`) stop Claude deleting files, force pushing, discarding work or skipping the commit check. If every command is refused, the hook is broken: run `py -3.14 tools/run_tests.py hook_never`.
- **24 Dec (#281):** GitHub refuses force pushes to `main` and its deletion (ruleset **Protect main**, read back with `gh api`).
- **24 Dec (#282):** the `test_people` test that failed on the #280 push now stops the engine first.
- **24 Dec (#284):** in steps, Claude reads the running app's screen itself instead of asking for a paste (`docs/STEPS-RULES.md`).
- **26 Dec (#285):** steps highlight when the computer must be plugged in (`docs/STEPS-RULES.md`).
- **26 Dec (#286):** in steps with a wait, Claude keeps the time once you say "pressed" (`docs/STEPS-RULES.md`).
- **26 Dec (#287):** while a step's timer runs, Claude says the time left every 30 seconds (`docs/STEPS-RULES.md`).
- **1.0.1 trial** (test copy in `Testing\20261224`, test account): steps 1 to 16 passed; step 17 is next (26 Dec). The kept pause (#273) and the sent-bytes check (#277) work in the running app. Steps 19 and 20 now wait 2 minutes before the rescan.
**Pick up here:** step 17 of `docs/steps/RELEASE-1.0.1-TRIAL.md`, a file on `release-1.0.1` (copy: `Testing\20261224\app`). Then the release, or more known issues (#275). Video work is on `video-support` (#271; `docs/plan/23-video-support.md`, section 7). Also the limits review (`docs/LIMITS.md`) and `docs/TASKS-NO-PHOTOS.md`.
- **GitHub** (`gh run list --limit 3`): check the run for the last push. The last three on `main` passed (24 Dec). The release branch is not on GitHub, so it has no run.
- **Not seen or not run:** trial steps 17 to 24 (the copy fixes in the app, and #277's type and date check on real photos); your other computer's `git pull` after #271; on `video-support`, a real ffmpeg download and the restart during it.
- **`docs/steps/RELEASE.md`** (saved 19 Dec): the release steps, all done (#252, #253, #260).

## Moved from STATUS.md at the 27 Dec wrap-up (word for word)

- **27 Dec (#288):** `/start-step`, `/fix-bug` and `/pickup` now spell out the checks (branch, already built or decided, test proof, code review).
- **27 Dec (#289):** `docs/steps/RELEASE.md` now covers any version.
- **27 Dec (#290):** code rules (and the font and demo rules) moved to `.claude/rules/`, so less loads in every session.
**Pick up here:** step 17 of `docs/steps/RELEASE-1.0.1-TRIAL.md`, a file on `release-1.0.1` (start the test copy with its step 3 command and check `d1.jpg`). Then the release, or more known issues (#275). Your app playbook lessons go on `main`, then `main` is merged into the branches. Video work is on `video-support` (#271; `docs/plan/23-video-support.md`, section 7: none of it done). Also the limits review (`docs/LIMITS.md`) and `docs/TASKS-NO-PHOTOS.md`.
- **GitHub** (`gh run list --limit 3`): check the run for the last push. The last on `main` passed (27 Dec). The release branch is not on GitHub, so it has no run.
- **Tag protection and Dependabot alerts:** yes or no (recommended: both).

## Replaced in STATUS.md on 28 Dec 2026

- **GitHub** (`gh run list --limit 3`): check the run for the last push. The last on `main` passed (27 Dec, #290). The release branch is not on GitHub, so it has no run.

## Replaced in STATUS.md on 28 Dec 2026 (later wrap-up)

- **Branch `release-1.0.1`** (this computer only, not pushed, not released): `main` is merged in and the two faults in the fix for copies are fixed and reviewed (#283). Its own `STATUS.md` has the detail.
- **1.0.1 trial** (test copy in `Testing\20261224`, test account, closed): steps 1 to 16 passed. Step 17 not passed: `d2.jpg` was skipped as a copy, but Flickr's answer for `d1.jpg` was lost twice (26 and 27 Dec); it checks and retries when the copy is started again. The kept pause (#273) and the sent-bytes check (#277) work in the running app.
**Pick up here:** step 17 of `docs/steps/RELEASE-1.0.1-TRIAL.md`, on `release-1.0.1` (start the test copy with its step 3 command and check `d1.jpg`), then the release or more known issues (#275). Your app playbook lessons go on `main`, then `main` is merged into the branches. Video work is on `video-support` (#271). Also the limits review (`docs/LIMITS.md`) and `docs/TASKS-NO-PHOTOS.md`. The first real proof that tagging still works with the tag rules is the 1.0.1 tag (`docs/steps/RELEASE.md` steps 15 and 16).
- **GitHub** (`gh run list --limit 3`): check the run for the last push. The last on `main` passed (28 Dec, #291). The release branch is not on GitHub, so it has no run.
- **Slow tests:** passed 24 Dec on `release-1.0.1` with #283, and on `main` before the trial.
- **Not seen or not run:** trial steps 17 to 24 (the copy fixes in the app, and #277's type and date check on real photos); your other computer's `git pull` after #271; on `video-support`, a real ffmpeg download and the restart during it.
- **A small test photo lost Flickr's answer twice** (26 and 27 Dec, trial step 17; cause unknown, nothing logged; like #256).
- **19 Dec (later):** real folder and release work done (#250 to #256); full text moved word for word to `docs/archive/STATUS-history.md`.
- **20 to 22 Dec (#261 to #270):** video support approved (#267) and partly built (now on the `video-support` branch, #271); mockup, limits inventory (`docs/LIMITS.md`), `CLAUDE.md` rewrite. Text in `docs/archive/STATUS-history.md`.
- **23 Dec (#272):** the repository has an MIT `LICENSE`.
- **19 Dec (release 1.0.0, #257 to #260):** released; text moved to `docs/archive/STATUS-history.md`.

## Replaced in STATUS.md on 31 Dec 2026, when `fix-match-cap` was merged into `release-1.0.1`, word for word

**As of 28 Dec 2026.** Build steps 0 to 9 and 11 are done. The external drive trial is done; **version 1.0.0 is released** (tag `v1.0.0`, GitHub Release and notes in `docs/RELEASE-NOTES-1.0.0.md`; the tag's GitHub run passed). **Version 1 is Windows only** (decision #191).

- **19 Dec (later):** real folder and release work done (#250 to #256); full text moved word for word to `docs/archive/STATUS-history.md`.
- **20 to 22 Dec (#261 to #270):** video support approved (#267) and partly built (now on the `video-support` branch, #271); mockup, limits inventory (`docs/LIMITS.md`), `CLAUDE.md` rewrite. Text in `docs/archive/STATUS-history.md`.
- **23 Dec (#272):** the repository has an MIT `LICENSE`.

- **Branch `release-1.0.1`, not ready to release:** the pause is kept over restarts, one file is no longer retried for ever (#273, #274), and a file is sent only if its bytes match its fingerprint (#277). Two faults in the fix for copies (#279) are fixed (#283). Not on `main`, so not released.

## Next

**Pick up here:** step 21 of `docs/steps/RELEASE-1.0.1-TRIAL.md` (the 1.0.1 trial in `Testing\20261224`; steps 1 to 20 passed). One test photo lost Flickr's answer twice; a lost answer is now logged (#292). Step 21 lost it again: the upload went over an idle connection; fixed (#293), so step 21 is to be run again. Then more known issues (each on its own branch, #275) or the release (#278). Smaller reported copy cases are open: `KNOWN-ISSUES-DETAIL.md`, *Copies of a file*. The branch is on this computer only, not pushed. Video work is on `video-support` (#271; `docs/plan/23-video-support.md`, section 7). Also the limits review (step 2 of `docs/LIMITS.md`) and `docs/TASKS-NO-PHOTOS.md`.

**Check these first in a new session (not run or not seen):**
- **GitHub** (`gh run list --limit 3`): check the run for the last push. The last on `main` passed (24 Dec). The release branch is not on GitHub, so it has no run.
- **Slow tests:** passed 24 Dec on `release-1.0.1` with #283.
- **#280:** the deny rules have not been tested on their own (the hook stopped `rm` first). The #282 cause is inferred, so passing runs don't prove it.
- **Not seen or not run:** trial steps 21 to 24 (the copy fixes in the app, and #277's type and date check on real photos); your other computer's `git pull` and restart after #271; a real download of ffmpeg from the Setup button (video branch), and the restart during it.

- **The smaller copy cases** (reported, not checked): recommended to check them before the release. Keep uploads paused if you run the branch before it is tried.
- **Release 1.0.1:** when you say "release". Until then, on `main` a restart still ends the pause: press **Pause uploads** again after one.
- **Steps files** that say a restart ends the pause (`EXTERNAL-DRIVE.md`, `PICTURE-CHECK.md`, `DRIVE-FIXES-TRIAL.md`): change them on your yes.
- **Tag protection and Dependabot alerts:** yes or no (recommended: both).

## Replaced on 30 Dec 2026 (moved word for word)

- **Branch `release-1.0.1`** (this computer only, not pushed, not released): `main` is merged in, the two faults in the fix for copies are fixed and reviewed (#283), and the cause of the lost answers is fixed (#292, #293; **not reviewed**). Its own `STATUS.md` has the detail.
- **1.0.1 trial** (test copy in `Testing\20261224`, test account): steps 1 to 21 passed. Step 21 lost Flickr's answer once; the new log line showed an idle connection had been reused, and after the fix it passed. Steps 22 and 23 are to be run again with newer photos in `real2`, then step 24.
**Pick up here:** step 22 of `docs/steps/RELEASE-1.0.1-TRIAL.md`, on `release-1.0.1` (if the test copy is closed, start it with its step 3 command). When the trial is finished, Claude lists what is left before the release, including the smaller copy cases in `KNOWN-ISSUES-DETAIL.md`, with a recommendation for each; the release waits for your word. Also: your app playbook lessons go on `main`, then `main` is merged into the branches; video work is on `video-support` (#271); the limits review (`docs/LIMITS.md`) and `docs/TASKS-NO-PHOTOS.md`. The first real proof that tagging still works with the tag rules is the 1.0.1 tag (`docs/steps/RELEASE.md` steps 15 and 16).
- **Slow tests:** **not run since #292 and #293** on `release-1.0.1`; run them before the release. Its quick tests passed after both (2,088, skipped 3).
- **Not seen or not run:** trial steps 22 to 24 (#277's type and date check, and uploads after a long idle spell, on real photos); a code review of #292 and #293; your other computer's `git pull` after #271; on `video-support`, a real ffmpeg download and the restart during it.
- **Seen, not looked into:** the test copy's log has `heartbeat not written: [Errno 28] No space left on device` (25 Dec, 09:45).
- **Limits review (#261, #269):** inventory done (344 limits), measuring started: `docs/LIMITS.md`.
- **Limits review (#269):** the size budgets assumed 200,000 library items; the real library has 332,697. Raising them is recommended once the rest is measured.

## Replaced at the 30 Dec 2026 wrap-up (moved word for word)

- **Branch `release-1.0.1`** (this computer only, not released): the pause, copy, sent-bytes and lost-answer fixes (#283, #292, #293; #292 and #293 **not reviewed**).
- **Slow tests:** **not run since #292 and #293** on `release-1.0.1`; run them before the release. They passed on `fix-match-cap` (30 Dec).
- **GitHub** (`gh run list --limit 3`): check the run for the last push. The last one seen on `main` passed (28 Dec, #291). The release branch is not on GitHub, so it has no run.

## `main`'s STATUS.md lines replaced when `main` was merged for release 1.0.1 (31 Dec 2026), word for word

**As of 30 Dec 2026.** Build steps 0 to 9 and 11 are done. The external drive trial is done; **version 1.0.0 is released** (tag `v1.0.0`, notes in `docs/RELEASE-NOTES-1.0.0.md`). **Version 1 is Windows only** (decision #191).

- **Branch `release-1.0.1`** (this computer only, not released): the pause, copy, sent-bytes and lost-answer fixes (#283, #292, #293; #292 and #293 **not reviewed**). The trial passed. Checked out in `Testing\20261230\release`.
- **Branch `fix-match-cap`** (this computer only, from `main`): the 40-match cap (#295), reviewed, fixed and committed; not merged. Its folder is `Testing\20261230\fix-cap`.
- **Limits review:** all groups have verdicts in `docs/LIMITS.md` (30 Dec); no limit changed except on `fix-match-cap`.

## Next

**Pick up here:** list what is left before 1.0.1, with `fix-match-cap` to merge in. The 1.0.1 trial passed every step (30 Dec). That list covers the smaller copy cases in `KNOWN-ISSUES-DETAIL.md` too; the release waits for your word. Also: your app playbook lessons go on `main`, then `main` is merged into the branches; video work is on `video-support` (#271); `docs/TASKS-NO-PHOTOS.md`. The first real proof that tagging still works with the tag rules is the 1.0.1 tag (`docs/steps/RELEASE.md` steps 15 and 16).

**Check these first in a new session (not run or not seen):**
- **GitHub** (`gh run list --limit 3`): check the run for the last push. The last one seen on `main` passed (28 Dec); the 30 Dec commits were pushed at the wrap-up, so check that run. The branches are not on GitHub, so they have no runs.
- **Slow tests:** **not run since #292 and #293** on `release-1.0.1`; run them before the release. On `fix-match-cap` they passed before its last change (the Review wording), quick tests after it.
- **Not seen or not run:** a code review of #292 and #293; your other computer's `git pull` after #271; on `video-support`, a real ffmpeg download and the restart during it.
- **Seen, not looked into:** the test copy's log has `heartbeat not written: [Errno 28] No space left on device` (25 Dec 09:45, 29 Dec 17:42).

## Replaced in STATUS.md for the 1.0.1 release (31 Dec 2026), word for word

**As of 31 Dec 2026.** Build steps 0 to 9 and 11 are done. The external drive trial is done; **version 1.0.0 is released** (tag `v1.0.0`, notes in `docs/RELEASE-NOTES-1.0.0.md`). **Version 1 is Windows only** (decision #191).
- **18 to 19 Dec, the external drive (decisions #239 to #249; full text in `docs/archive/STATUS-history.md`):** trial sections A to D passed on both computers; item 2 (a drive noticed offline and back, a folder following its drive to a new letter, **Full rescan**), item 7 (an interrupted upload's wait kept across restarts) and the watchdog logging are built and code reviewed; item 2 passed on the real drive. Section E and the eject-while-uploading check wait until after 1.0.0 (#247, #248).
- **19 to 23 Dec:** 1.0.0 released (#250 to #260); video support approved and partly built (#261 to #270); MIT licence (#272). Text in `docs/archive/STATUS-history.md`.
- **Branch `release-1.0.1`** (this computer only, not released): the pause, copy, sent-bytes, lost-answer and 40-match cap fixes (#283, #292, #293, #295; #292 and #293 **not reviewed**). `fix-match-cap` is merged in; the newest commits on `main` are not yet. Checked out in `Testing\20261230\release`.
- **1.0.1 trial** (test copy in `Testing\20261224`, test account): every step passed (30 Dec), before the cap fix was in.
- **Cap fix in the running app** (31 Dec, a copy in `Testing\20261231\cap`, made-up library rows, uploads paused): with 251 same-named items the file went to Review with the new message; with 250 it was queued; the three older Review files were checked again and skipped as already on Flickr (same fingerprint).
**Pick up here:** `docs/steps/RELEASE.md`; the release waits for your word. The restore copy case is left until after it (#296). Also: your app playbook lessons go on `main`, then `main` is merged into the branches; video work is on `video-support` (#271); `docs/TASKS-NO-PHOTOS.md`. The first real proof that tagging still works with the tag rules is the 1.0.1 tag (`docs/steps/RELEASE.md` steps 15 and 16).
- **GitHub** (`gh run list --limit 3`): check the run for the last push. The last one seen on `main` passed (30 Dec). The release branch is not on GitHub, so it has no run.
- **Slow tests:** **not run since #292, #293 and the cap merge**; run them before the release.
- **Not seen or not run:** a code review of #292 and #293; your other computer's `git pull` after #271; on `video-support`, a real ffmpeg download and the restart during it.
The order for version 1 (*Build order*):

1. **The screen check:** done, apart from 5+ computers and dark theme (#198).
2. **Real-service checks:** Drive space on the real Drive only; the rest are left out of version 1 (#253).
3. **Trial on your two computers:** done (the external drive trial is finished).
4. **Release (step 10):** done, 19 Dec (`docs/archive/RELEASE-STEPS-1.0.0.md`).
- **The 40-match cap** could upload a duplicate (30 Dec, in 1.0.0); fixed on `fix-match-cap`, not merged.
- **Flickr's answer lost on an upload** (26 to 28 Dec): an idle connection was reused. Fixed on `release-1.0.1` (#293), **not released**; the PNG case (#256) is likely the same cause. Update `KNOWN-ISSUES.md` with the release.

## Replaced in STATUS.md at the 31 Dec 2026 wrap-up (word for word)

## In progress

- **31 Dec:** 1.0.1 released: upload safety and retry fixes (#300). Results in `docs/releases/1.0.1.md`.
- **Video support** is on the `video-support` branch, not released (#271). `main` (1.0.1) is merged in; one test fails there, as expected: without ffmpeg, photos do not upload. Fix it before releasing that branch.

**Pick up here:** after the release, `docs/steps/RELEASE.md` section C. Then: the limit raises (#269); your app playbook lessons on `main`; video work; `docs/TASKS-NO-PHOTOS.md`. The restore copy case can be taken up now (#296).

- **GitHub** (`gh run list --limit 3`): check the run for the last push and the `v1.0.1` tag.
- **Not seen or not run:** your other computer on 1.0.1; the retry limits in the app (#299); on `video-support`, a real ffmpeg download and the restart during it.
