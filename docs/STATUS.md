# Status

**As of 1 Dec 2026.** Build steps 0 to 8 are done and committed; **step 9 is under way: 9a (server core) and 9b (Overview, Folders, Skipped; decisions #102, #103) are committed and pushed, and 9b was checked by hand in a browser on 27 Nov.** **9c-1 (Review) is done, and 9c-2 (Backups) is done and reviewed, and 9c-3 (Settings) and 9c-4 (tags for Upload once folders) are built and waiting for their code review.** **The design system is approved and built (1 Dec, decision #116):** every tab now has the mockup's look and `tests/test_design.py` keeps it that way. 9d to 9f and step 10 are not started.

**Where we stand (30 Nov):**
- **Done earlier:** decisions #104 and #105 (docs only), the mockup changes, and the `CLAUDE.md` note that the user reviews the UI closely. The published mockup canvas matches the files in `docs/mockup/`.
- **Built and committed:** the folder picker (decisions #104, #105). `flickrsync/pickfolder.py`; routes `POST /api/folders/browse` and `/api/folders/picker-check`; `picker` in the dashboard's `app` section; the Folders tab with Browse only (no path box) and, when no folder window can be shown, a note with `sudo apt install python3-tk` and Check again. Tests: `tests/test_pickfolder.py` (14) and three in `tests/test_views.py`, with the dialog faked. **1,293 quick tests pass** (Windows, Python 3.14.10; 3 skipped). The docs for it (`PLAN.md`, `REVISIONS.md` R168, this file) are in the same commit.
- **Code review of the picker (30 Nov, decision #106, R170):** five findings fixed and committed: `folderwindow.py` (new standalone child, `python -I`), exit code 2 turns the `python3-tk` note on, a timeout answers 408, the Browse button catches failed requests, the add-folder error says "Choose a folder with Browse". Needs the running FlickrSync closed and started again to try.
- **Checked by hand (30 Nov):** the user pressed Browse on the Folders tab and it works (real Windows folder window). The first try failed only because the old FlickrSync process from 27 Nov was still running; **after a code change, close the running FlickrSync (Task Manager, `python run.py`) and start it again, because a second launch only reopens the old copy's dashboard.**
- **Decisions (#105):** no path text box anywhere (Folders, Setup step 3, Settings' Google Drive location). Browse is the only way. The Setup step 1 *Folder picker* line is no longer optional.
- **Not built, belongs to later parts:** Browse for Setup step 3 and the Setup step 1 Folder picker line (9d); Browse for Settings' Google Drive location (9c); the interrupted-upload buttons "It's on Flickr" / "Upload again" (9c).

**Step 9c-1 (Review) is done and committed** (decisions #107 to #109, R172 to R177): the Review tab, each photo's secret stored (`catalog.db` format 2, snapshot minor 6, spec v1.7; the first start after the upgrade asks for one full re-read, about 450 API calls once), the code review's six fixes, and the Review layout the user approved on demo data (the real data folder has no files in Review yet). Still to check on the real service: whether `people.getPhotos` returns `secret`, and whether Flickr shows a preview of a private photo to a browser that isn't signed in.

**Step 9c-3 (Settings) is built, not yet reviewed or checked by hand (30 Nov; decision #111, R183):** `flickrsync/settingstab.py`, routes `/api/settings*`, and the Settings tab with one **Save settings** button in a card at the bottom of the page (every value is checked first; an **Unsaved changes** pill shows beside the page title while there are edits, decision #117), an in-page **Disconnect**, the Google Drive location with Browse (confirmed in the page, then `rewire()`), **Startup** with **Fix**, the one-time package buttons and the read-only other-apps table. The pairing card is 9e. Differences from the mockup are in `MOCKUP.md`. **Not yet checked: the page with a real Flickr login and Google Drive folder.**

**Step 9c-2 (Backups) is done, reviewed and fixed (30 Nov; decision #110, R178 to R182):** `flickrsync/backuptab.py`, routes `/api/backups*`, and the Backups tab: schedule (saved at once), list with **Restore…** (asks in the page; FlickrSync then closes and the next start restores before opening the databases), **Back up now**, **Open backups folder**, database sizes "about" by table, the weekly Google Drive copy switch, the Drive-space card with **Check now**, and the Recovery card. After the first look the card was redone for quick scanning (R179 to R181: three tiles, a **Storage on this computer** table with size, budget and a bar per row, folded explanations, equal-size Drive buttons). Three differences from the original mockup, now in the mockup too: the Drive copy is **weekly** (the mockup said daily), table sizes are marked **about** (no `dbstat` in Python's SQLite), and the "tidied" time is dropped. **1,350 quick tests passed then; 1,429 pass now.** The code review's seven findings are fixed (R182: sampled sizes, a restore runs only after its own restart, any restore error becomes a note, background space check). The 9c plan is in `PLAN.md` → *Build order* (decision #107); 9c-3 (Settings) and 9c-4 (folder tags) follow below.

## Next

1. **8e and the 8d review fixes are done and committed** (25 Nov, `93e81c1`): `tests/test_e2e.py` and the six fixes of decision #97 in `services.py` and `jobs.py` (tests in `tests/test_jobs_hooks.py`). `tests/test_e2e.py`: Real engine threads and a clock 600 times faster, with the fake Flickr: start, scan, match, claim, upload, shut down in `__main__`'s order, start again, nothing uploaded twice and a new photo still uploads; a copy of an uploaded file is a local copy; a paused computer uploads nothing and then resumes; the heartbeat and snapshot reach the shared folder.
2. **The real-service check pass** (list below; work so far is from decisions #98 and #99, committed 26 Nov as `329be0a`. Next: the read-only `drive` run on the real G: Drive, the `versions` observations, then Flickr groups 2 and 3), then the Step 9 plan for your approval.
3. **Decision checkpoint before step 9 (answered 25 Nov, decision #95):** (a) code 9 stays a Problem until checked on the real service; (b) the real-service check pass comes before step 9, starting with how Google Drive marks online-only files; (c) a real Python 3.10 run before step 10, macOS and Linux after the Windows release. The original three questions were: (a) Flickr's code 9, *duplicate detected*: keep it a Problem or treat it as "already on Flickr" (needs one read-only check of the real service); (b) when to do the real-service check pass (the list below), and which of its items could change step 9; (c) a real Python 3.10 run, and a real macOS or Linux run, and when.
4. **Step 9 (plan saved 26 Nov, decision #100; 9a and 9b built, 9b review fixes in decision #103, 9c plan approved in decision #107, 9c-1 Review done, 9c-2 Backups done and reviewed, 9c-3 Settings and 9c-4 folder tags built, next their review):** server, dashboard and local API in six parts (9a server core, 9b Overview, Skipped and Folders, 9c Review, Backups and Settings, 9d Setup, 9e the local API, 9f the final check), a review stop after each; see `PLAN.md` → *Build order*. **The real-service checks are postponed until just before step 10** (decision #100); item 2 above stays open. **Step 10** README, version, migrations.

8d-1 (`services.py`, the object graph and the `Services` methods) is committed as `5a1ee62`. Each part ends with a review stop. Plan: `PLAN.md` → *Build order*; reasons: decision #83.

## Outstanding issues

### Waiting on you
- **Design system, done (1 Dec; decisions #115 and #116, R187, R188):** you approved Overview, Skipped, Review, Backups, Settings and `DESIGN.md`. They are built into `flickrsync/dashboard.html` (with the Skipped chip bug fixed) and checked by `tests/test_design.py` (21 tests). The mockup canvas has a **Style guide** screen and a redrawn Review; `CLAUDE.md` has the rule. Your changes while approving are in: Review as one card per file with plain green-tick buttons, Settings with pull-down menus and a full-width Save card, the Setup mockup's Drive buttons aligned to the top. **Needs a look in the real app:** the restyled Overview, Skipped, Review, Backups and Settings in light and dark (close and restart FlickrSync first; the demo app works). **Deferred, to plan as a feature after step 9 (you agreed):** the Overview's *Now uploading* card, the estimate card's stat tiles and per-day strip, and progress bars on the Computers rows; they need new data.
- **Design checks, 1 Dec (decisions #118 to #121, R191 to R194):** every button has the space `DESIGN.md` asks for; padding is on the spacing scale (the mockup too); a disabled button is its normal look at half strength; the Skipped table has one File column and its Previous / Next show only with more than one page; the busy demo shows every screen state, and with it a real bug was found and fixed (the Folders list went blank while an Upload-once folder was uploading). `tests/test_design.py` (21 tests) enforces gaps, margins, padding, button spacing and shadowed helpers. **Restart and Quit (2 Dec; decision #125, R199):** `Stop FlickrSync.cmd` is done (ends a running FlickrSync from outside), and Settings has a **Restart or quit** card at the top of the right-hand column, above Safety guarantees. Restart reloads the page by itself when the app is back; Quit asks first, then shows "FlickrSync has stopped". **Restart FlickrSync to get the buttons.** **Fonts (2 Dec; decision #123, R197):** the app now bundles Inter, Space Grotesk and JetBrains Mono (`flickrsync/fonts/`, 310 KB; Latin, Cyrillic, Greek and Vietnamese, Asian scripts left for the next version, decision #124) and serves them itself; before this it drew Segoe UI and Consolas, because the fonts were only used if installed. **Restart FlickrSync to see them.** **Still unchecked:** the Backups space warnings (they need a connected Google Drive) and Setup (step 9d).
- **9c-4 is built (30 Nov; decision #112, R184), not yet reviewed or looked at by you:** the Settings page's save card is titled **Save settings** and the general tags setting is gone; the Folders tab has the mockup's look (decision #114, R186: page title, an add card with a Watch / Upload once toggle, Watched and Upload once cards with bordered rows), and for Upload once an optional tags box appears under the Browse note with **Add folder** moving below it, and each Upload once row shows its tags with **Edit tags**; tags go on that folder's new uploads; they are kept in step between computers for folders on a plugged-in external drive (`flickrsync/drives.py`, the `drives` job), with a change from another computer marked (added green and bold, removed struck through, **Got it**, cleared after 7 days). `state.db` is format 6 (three columns on `folders`; backup before migrating). Tests: `tests/test_foldertags.py` (21); the full quick suite passes (1,429, 3 skipped). **Not yet checked: a real second computer, and the pages in a browser.**
- **Button style (30 Nov; decision #113, R185), your look needed:** all white buttons now use option A, "soft lift" (a firmer edge, a hairline shadow, medium weight, a blue tint on hover), in the dashboard and in all mockups; blue buttons have white text in both themes (new `--fill` colour). **To review next session: how shadows could make the buttons pop more, while staying understated.** Ideas to try: a stronger or two-layer shadow (a tight one plus a soft one), a slightly darker edge, a bottom edge that is a shade darker than the top, a lift on hover (`translateY(-1px)` with a bigger shadow), a faint top highlight in dark mode, and whether primary (blue) buttons should get a coloured shadow. The preview page with the options is https://claude.ai/artifact/Gzr244jqwFM6cshxqRNa56 (private; open it signed in); the values live in `dashboard.html` (`--edge`, `--shadow`, `--tint`, `--fill` and the `button.act` rules). Compare light and dark.
- **Folders tab restyled to match the mockup (30 Nov; decision #114, R186), your look needed:** built from the draft you approved; same content as before, no Known drives card or Full rescan (no backend yet). Look at it in light and dark.
- **Folders tab, to review next session (your request, 30 Nov):** the text under the Browse button. That is the small "Browse opens your computer's own folder window…" line and the "Tags for this folder's uploads (optional)" box with its hint, which show only when Upload once is chosen, with **Add folder** below them. Check the wording, spacing, size and placement against the rest of the tab in light and dark. (`mountFolders` in `dashboard.html`.)
- **Next:** the `/code-review` of 9c-3 and 9c-4 (the restyle was reviewed on 1 Dec and its five findings fixed, R189), then 9d (Setup, built in the design system's look).
- **To look at any tab with lots of data (the busy demo):** from the FlickrSync folder run `python docs/mockup/drafts/run_busy_demo.py`. It builds fake data in a temporary folder the first time, starts FlickrSync on it, and opens the dashboard in your browser (it prints the address; it is http://localhost:8766/ while your real FlickrSync is running, 8765 if not). Press Ctrl+C in that window to stop it; `--reset` rebuilds the data. It is not connected to Flickr, uploads nothing and never touches your real data folder. For an empty demo instead, run `python run.py --no-browser` with `FLICKRSYNC_DATA` pointing at an empty throwaway folder.

### Known gaps in finished work
- **IPTC keywords (decision #89):** keywords that are a `People|` branch or match a person's name in the XMP are blanked. Still not covered: a person named only in IPTC with no XMP people data, a PNG's `Raw profile type iptc` text, a dropped (unparseable) XMP's names, and data after the image end.
- **Flickr code 9, *duplicate detected* (decision #88, #95):** it is a Problem for now. It carries the existing item's ID, so it may be better treated as "already on Flickr"; that needs one read-only check on the real service, which is part of the real-service check pass before step 9.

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

### Verify against the real services (read-only; never modify the Flickr account)
**How (decision #98):** on a test Flickr account, a test Google Drive and a separate test data folder, with `tools/realcheck.py`. **Group 1 is built** (no Flickr account): `drive --location <test Drive> --init`, then `drive` again (process names, volume label and file system, free space, online-only attributes), `versions --step 1/2/--cleanup` (does Drive re-upload a changed file whole, how versions count toward storage), `fs --folder <folder on an NTFS or exFAT drive>` (folder times, same-second changes, files in use) and `wheels` (Pillow and pillow-heif). Each saves `realcheck-<command>.txt`; paste the output back. Group 2 (read-only Flickr) and group 3 (uploads to the test account, guarded by its account ID) come next. Run so far: `drive`, `fs` (E:, NTFS), `wheels` (Pillow 13.0.0 and pillow-heif 1.9.0 install for Python 3.14) and `readtime`; `versions` still needs its observations.
Marked ✱ are new from step 8a.
- **Done 26 Nov (decision #99): Drive for desktop on Windows marks online-only files with no attribute and no timing difference**, so `shared` offline is confirmed by a tick box; Drive's Windows volume label is the account's address followed by ` - Google Drive` (cut at 32 characters), and Setup now finds it. **Still to check:** the macOS dataless flag, and whether Drive keeps replaced versions for 30 days and counts them toward storage (the `versions` check; observations not yet given).
- **Open (Drive space):** on the test Drive Windows reported 4.79 GB used for an account with 0.14 GB; the total (15 GB) matched. The Drive-space levels read the volume's figures, so run `python tools/realcheck.py drive --location "G:\My Drive"` on the real Drive (read-only) and compare with Google account → Storage before deciding whether to change them.
- ✱ Start at login on real systems: sign out and in on Windows (the `.vbs` was run for real here, but not from the Startup folder), and on macOS and Linux (only the file texts are tested). Check the Task Manager › Startup apps entry on Windows, that a LaunchAgent with `RunAtLoad` starts at the next login, and that the systemd user service works with and without `loginctl enable-linger`.
- ✱ The Drive process name (`GoogleDriveFS.exe`, `Google Drive`) and the volume label ("Google Drive") used to find the drive.
- ✱ `python -m venv` and `pillow-heif` wheels for this Python, and `winget install Python.Python.3.14`.
- Whether a quick rescan can miss a file added within the same second as the previous scan of its folder (folder times compare whole seconds; the scanner skips files changed in the last few seconds, which may already cover it). Check on a real NTFS and an exFAT drive.
- **Review previews (decision #108):** whether `people.getPhotos` really returns each photo's `secret` (the first full re-read after the upgrade will show it), and whether Flickr shows a `_q` preview of a **private** photo to a browser that isn't signed in.
- `url_o` HEAD sizes equal the original's size; how deep `people.getPhotos` pages before a cap; how quickly a new upload appears in the listing and in machine-tag searches; whether a deleted item leaves the listing at once (tombstones rely on it).
- Flickr honours `Accept-Encoding: gzip`; how much 2, 3 and 4 parallel uploads help and whether Flickr pushes back (429) at 3 or 4.
- Whether Google Drive for desktop re-uploads a changed file whole, how long it keeps replaced and deleted versions (30 days?) and whether they count toward storage (decision #77).
- Folder modification times on the user's NTFS/exFAT drives; the free and total space reported for the Drive volume against the account's storage.
- Which XMP fields common tools use for people (Lightroom, digiKam, Windows Photos, Picasa, Apple Photos) and that Flickr shows nothing after stripping; which video originals Flickr keeps and how it reports video date taken.
- That a file being uploaded can't be moved or deleted on Windows, and how macOS and Linux behave.
- The "your apps" page shows the key and secret to its owner.

### Environment and test gaps
- **Node.js 26.13.1 is installed** (26 Nov, `winget install OpenJS.NodeJS.LTS`); it is at `C:\Program Files
odejs
ode.exe` and may not be on PATH in an old terminal. Use it to syntax-check the dashboard's script (`node --check` on the text between `<script>` and `</script>`; passed for 9b). It is not a browser: it can't show whether the page renders. Nothing in the app needs Node.
- **`dashboard.html` was checked by hand in a browser on 27 Nov** (9b: Overview, Folders, Skipped all worked). The 26 tests in `tests/test_views.py` cover the data and routes over real HTTP, not the page's JavaScript.
- **Never run on a real Python 3.10** (only 3.14.10). Source scans check the syntax and the standard-library names, but a real 3.10 run is still worth doing once.
- **Linux and macOS code is only tested with made-up system output.** WSL Debian here has no Python.
- **Slow tests** (soak, footprint, full-scale estimate timing; `FLICKRSYNC_SLOW_TESTS=1`): all 1,201 passed on 25 Nov (692 s) after step 8e, with the engine fully wired (run them again after the review fixes of decision #97, before a release). The footprint test reached 328.9 MB locally after 70 simulated days (limit 600) and 78.1 MB per computer in Google Drive (limit 250). Run them again after step 9, before a release.
- The 3 skipped tests here are the POSIX symlink test(s) and the slow timing test.

### Known limits (by design, for awareness)
- A damaged or unreadable JPEG, PNG or TIFF becomes a Problem instead of uploading, because the app can't tell whether it holds people data.
- A drive file that is unplugged when recovery finishes is scanned in full when it returns; the matcher covers files the ledger replay couldn't see.
- Google Drive's `G:` reports FAT32, so a watched folder inside it would always get full rescans.
- The Windows Drive-root search asks each drive letter D to Z for its label, which can wake a sleeping external drive. It runs only while the Setup tab asks for it.

## Build progress (details: `DECISIONS.md` by number, `REVISIONS.md` by date)

| Step | What | Commit | Decision |
|---|---|---|---|
| 0a to 0d | Layout, `spec/v1`, `cedarwoodcommon`, `flickrcommon`, contract tests, safety and source scans | `09b2980` `ebc0282` `2149e14` `b5cd359` | |
| 1a to 1d | Config, databases (`state.db`, `catalog.db`), running totals and housekeeping, scanner | `2e77a42` `f791959` `22994a0` `a07839c` `da8ff59` `d9c7e22` | #54, #56 |
| 2 | Flickr client layer and allowlist | `b40ca4e` | |
| 3a to 3c | Catalog, HEIC converter, matcher | `746942b` `222f5ff` `04a7eec` `0d3f5a1` | #60 to #62 |
| 4a to 4e | Budget, heartbeats, claims, other apps, decisions, snapshots, drives, new-computer package, n-computer simulation | `32c9e8f` `7536b3b` `8641675` `d81fc3a` `3e97f93` | #63 to #68 |
| 5a to 5e | People-tag removal, upload pipeline and crash recovery, parallel uploads and statistics, engine threads, memory watch and soak test | `dbff63d` `778f35c` `8ee4f6e` `d1b41d4` `7d3c41d` `47d07e0` | #69 to #74, #78 |
| Reviews | Code review of 23 Nov (10 findings, all fixed; finding 9 in #88) | `635b23e` `921bb5f` | #75, #76, #88 |
| Efficiency A to D | Read gates, `peer_claims`, batched ledger, weekly Drive cadences, `heavy_ok`, local API limiters | `7411c77` `e244e4d` `646ba45` `f97d68a` | #77 |
| 6a to 6c | Local backups, start-up recovery, weekly Drive copy, Drive space, footprint report | `219f3f5` `e45f2e3` `6fd64ae` | #79 to #81 |
| 7 | Activity clock and time-to-finish estimate | `d6fdb47` | #82 |
| Review 24 Nov | Nine findings: PNG/TIFF people tags, recovery, ledger lock, backups, engine hold; parallelism now probes up from 2 | `2584a09` `746cebe` | #84, #85 |
| 8 plan | Step 8 in five parts | `2584a09` | #83 |
| **8a** | `setupcheck.py`, `shared.SetupEcho`, `Matcher.dry_run` | `f91d1a4` | #86 |
| **8b** | `autostart.py`: Windows `.vbs`, macOS LaunchAgent, Linux desktop entry and systemd user service; takes effect at the next login; out-of-date detection and fix | `7b23cff` | #90 |
| **8c** | `run.py`, `__main__.py`, `instance.py`, the three start-up files; single instance, start-up and shutdown order, every flag | `062ddcd` | #91, #92 |
| **8d-1** | `services.py`: the object graph, `rewire()`, pauses for a missing login, Drive folder or shared folder, the `Services` methods | `5a1ee62` | #93 |
| **8d-2** | `jobs.py`: every engine job by group, the upload step, `Engine.sleep` | `abd120b` | #94 |
| **8d-3** | pause reasons in one place, the recovery job, the other apps' exchange rule, HEIC memory rule, shared drive lists, fingerprint reuse | `abd120b` | #95 |
| **8e** | `tests/test_e2e.py`: the whole app with the fake Flickr; the slow tests run (1,201 pass) | `93e81c1` | #96, #97 |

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
