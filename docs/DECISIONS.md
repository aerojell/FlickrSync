# Decision log

Newest entries go at the bottom. Each entry gives the decision, the reason, and any alternatives that were rejected. All decisions up to #99 were made on 2026-11-20 and later while planning and building with Claude.

Decisions 1 to 99 are in `docs/archive/DECISIONS-1-99.md` (finished work). #88 and #95 stay below because their questions are still open (Flickr's code 9). The `R` numbers in entries refer to `docs/archive/REVISIONS.md`.

## Index of archived decisions (1 to 99)

- #1 Python, standard library only, with a browser dashboard on localhost.
- #2 Run natively on Windows, not WSL.
- #3 Plain Python install. New uploads are private by default. Upload oldest first.
- #4 Detect duplicates with a local catalog plus metadata matching, not per-file API searches or file hashes.
- #5 Tag new uploads with hidden `flickrsync:sha1=…` and `flickrsync:by=<computer>` tags.
- #6 Never touch existing Flickr items (user requirement), with extra safeguards in code.
- #7 No albums at all.
- #8 Uncertain matches are held on a Review tab and never uploaded automatically
- #9 HEIC is converted to a temporary JPEG at upload time
- #10 Live Photo clips (.MOV) are uploaded as separate short videos
- #11 RAW files (.CR2, .NEF, .ARW, .DNG…) are not uploaded.
- #12 A permanent skip log
- #13 Any number of computers can upload to one Flickr account.
- #14 Hybrid coordination.
- #15 Claim protocol for new files.
- #16 If the shared folder can't be reached, that computer pauses uploads
- #17 The API budget is split dynamically
- #18 Export and import of the catalog, fingerprints and Review decisions,
- #19 Clone protection and retiring computers.
- #20 Setup tab
- #21 Start at login on Windows, macOS and Linux
- #22 Time-to-finish estimate on Overview
- #23 Backups
- #24 Two backup refinements
- #25 Compact database design
- #26 Seventeen efficiency changes, all adopted
- #27 Folders and Backups get their own tabs; new "Upload once" folders
- #28 Export and import split up and moved to Google Drive
- #29 New private mockup canvas
- #30 The API key and secret always come from Flickr
- #31 Two Setup paths, Python guidance, and FlickrSync's own Python environment
- #32 Exports become a one-time new-computer package; regular sharing is its own process
- #33 One FlickrSync folder in a Google Drive location the user chooses
- #34 Two history windows for the time-to-finish estimate
- #35 Google Drive space card on the Backups tab
- #36 Memory rules, a self-restart safety net and a soak test, planned now
- #37 A Storage section with budgets for every place FlickrSync stores data
- #38 Ten efficiency fixes after reviewing the day's changes
- #39 Seven efficiency fixes for the changes made after the first efficiency check
- #40 Parallel uploads: automatic, up to 4
- #41 Working alongside the user's other Flickr apps
- #42 Data-exchange spec v1 written before either app is built
- #43 Shared code, contract tests and spec v1.1
- #44 Working alongside a local photo app
- #45 A local API so other apps can check files and request uploads
- #46 The shared app folders are `CedarwoodApps/` (Google Drive) and `CedarwoodApps-local/` (each computer)
- #47 No master app; shared code split; a launcher noted as maybe later
- #48 Install with git, update with git pull, and check versions across computers
- #49 How build step 0 is done
- #50 Spec v1.4: two gaps fixed before any app wrote the files
- #51 Choices made while building `cedarwoodcommon`
- #52 Choices made while building `flickrcommon`
- #53 How the safety, dependency and compatibility checks work
- #54 How build step 1 is done
- #55 Choices made while building `config.py`
- #56 A second choice for uncertain matches: skip them as possible matches
- #57 Choices made while building `db.py`
- #58 Choices made for running totals and housekeeping
- #59 Choices made for the scanner
- #60 Choices made for the catalog
- #61 Choices made for the HEIC converter
- #62 Choices made for the matcher
- #63 Choices made for regular sharing, part 4a
- #64 Claims expire, and other computers' upload history is stored
- #65 Choices made for other apps' files, part 4b
- #66 Choices made for the local exchange and Review decisions, part 4c
- #67 Choices made for snapshots and drives, part 4d
- #68 Choices made for the new-computer package, part 4e
- #69 Step 5 is built in five parts, starting with `strip.py`
- #70 Choices made for removing people tags, part 5a
- #71 Choices made for the single-upload pipeline, part 5b
- #72 Crash recovery of interrupted uploads, a follow-up to 5b
- #73 Choices made for parallel uploads and statistics, part 5c
- #74 Engine threads and scheduling, part 5d
- #75 Fixes from the whole-code-base review
- #76 Tombstones match on earlier dates and titles too
- #77 Efficiency pass 4: fixes from a whole-project review
- #78 Memory watch, restart request and soak test, part 5e
- #79 Backups and recovery, step 6 in three parts
- #80 Start-up recovery, part 6b
- #81 The Google Drive copy, Drive space and the footprint check, part 6c
- #82 The time estimate, step 7
- #83 Step 8: setup checks, autostart, start-up files and wiring
- #84 Code review of 24 Nov 2026: nine findings
- #85 Automatic parallelism probes up from 2
- #86 Step 8a: the Setup checks
- #87 Spec wording: people-tag removal covers PNG and TIFF
- #89 IPTC keywords that name a person are blanked
- #90 Start at login takes effect at the next login; the entry runs the interpreter
- #91 Step 8c: single instance, start-up order, flags and start-up files
- #92 Step 8c review follow-ups
- #93 Step 8d plan: `services.py` in three parts
- #94 Step 8d-2: the engine's jobs
- #96 Step 8e: how the whole app is tested
- #97 Code review after step 8d: six findings fixed
- #98 The real-service check pass runs on a test setup
- #99 Google Drive "available offline" is confirmed by the user, and Setup finds Drive by its real label

## Open decisions kept from the archive

**88. Flickr's upload error codes (review finding 9)** (24 Nov 2026; read from Flickr's upload and `flickr.test.login` documentation pages).
- **What was wrong:** the code treated 7, 8, 9 and 10 as login errors (they are *video upload limit*, *filesize too large*, *duplicate detected* and *not a valid URL*), so one rejected file paused every upload; 11 (*fetch from external image failed*, a URL-upload code) counted as temporary; and code 0, which Flickr uses for *video uploads temporarily disabled*, was also what a malformed failure reply turned into.
- **Now:** 6 pauses (upload limit); 96 to 100 pause as a login problem; 95 pauses with its own message; 0, 3, 14, 105, 106 and "no code" (`UNKNOWN_CODE`, -1, in `flickrclient`) are temporary, tried at most 6 times and then a Problem, so a file Flickr keeps failing on doesn't wait for ever; every other code is a Problem for that file only, with Flickr's message. A reply whose code is text ("98") is read as a number.
- **Network and HTTP errors are unchanged** (retried without a limit, since the network may simply be down).
- **Open (needs the real service, read-only):** code 9 says it returns the existing item's ID (`duplicate_photo_id`), but the page doesn't name the XML element. If it behaves as documented, a duplicate could be skipped as "already on Flickr" instead of being a Problem. Left as a Problem for now (the safe choice: nothing is uploaded again).

**95. Answers to the 8d-2 questions and the checkpoint, and step 8d-3** (25 Nov 2026; the user said go, taking every recommended default).
- **Drive indexes and known drives are wired** (a `drives` job every 10 minutes, catalog group). For a removable drive that is there it tells the other computers the drive's label, our folders on it and their mode, and the upload-once results, a line only when something changed. It writes the drive's file list at most weekly, once more after the drive is unplugged (from what was known while it was there), and only if no other computer's copy is newer. A drive that is missing is never asked (so it can sleep). Adding a folder from another computer's suggestion (`prefill`) is step 9.
- **Another app's fingerprint saves hashing.** When the uploader would read a file to fingerprint it, it first asks `LocalApps.fingerprint` for the same volume, path, size and modified time; only an exact 20-byte answer is used, and any failure means "hash it". It can't cause an upload (safety rule 11). `FingerprintLookup` now holds a lock and allows use from several threads.
- **Pause reasons** now come from one place (`RealServices._refresh_pauses`, run every 15 seconds and after the Drive-space check): no login, no Drive folder, the shared folder missing, a newer major format, recovery still running, and a full Google Drive. The engine is woken only when one changes. A failed heartbeat write is also passed to `DriveSpace.write_failed`, so a full Drive is told apart from a missing folder.
- **Recovery** has its own job: while a restore is still finishing it runs `catch_up` again (safe) and `finish` with the folders that are there, then clears the pause.
- **The other apps' exchange** may touch a removable drive's folder only while that folder's drive is known to be there (it was not found missing at its last scan).
- **HEIC:** two conversions at a time only with 1 GB of free memory.
- **Open items from the checkpoint, answered:** (a) Flickr code 9 stays a Problem until it has been checked on the real service. (b) The real-service check pass comes before step 9, starting with how Google Drive marks online-only files. (c) A real Python 3.10 run before step 10; a real macOS or Linux run after the Windows release.

## Index of archived decisions (100 to 111)

In `docs/archive/DECISIONS-100-111.md`.

- #100 Step 9 starts before the rest of the real-service checks; step 9 in six parts
- #101 Step 9a, the server core
- #102 Step 9b, Overview, Folders and Skipped
- #103 Code review of 9b: six findings
- #104 Folder picker: Browse opens the system's own folder window (option A)
- #105 No path text boxes: Browse is the only way to choose a folder
- #106 Folder picker: code review fixes
- #107 Step 9c plan: three parts, Review then Backups then Settings
- #108 Review previews: store each photo's secret (option 3), spec v1.7
- #109 Code review of 9c-1 (30 Nov 2026): six fixes
- #110 Step 9c-2, the Backups tab: how it was built
- #111 Step 9c-3, the Settings tab: how it was built

## Current decisions (112 onwards)

**112. Tags belong to Upload once folders, not to Settings** (30 Nov 2026; R184; the user's request, then the three questions below).
- **Why:** the user does not want one tag list for every upload. Tags are useful per archive ("wedding, 2016"), which is what Upload once folders are for.
- **Remove the general `tags` setting** (not only its text box): nothing else would read it. An old settings file that still holds `tags` has it ignored. The Settings page's Save bar also becomes a card titled **Save settings** so it matches the others.
- **Upload once only.** Watched folders get no tags box. (Easy to add later: the column and the upload step don't care about the mode.)
- **Shared with the other computers, and kept in step live** (the user chose sharing over keeping tags on one computer, then asked for live sync). They travel in the `folder` line of the computer's `drives/<id>.jsonl` file (an optional `tags` list), which is internal to FlickrSync and not part of the v1.7 spec, so no spec change is needed. A suggestion for a drive folder carries the newest tags any computer wrote, and the new folder starts with them. **Live sync (replaces my first proposal that an edit would not reach folders other computers already have):** each folder keeps `tags` and `tags_t`, the time they were last changed on any computer. Editing tags writes a new `folder` line with both. The `drives` job reads the other computers' files and, for each of this computer's upload-once folders on an external drive that another computer also has (same volume ID and path), takes the tags with the newest `tags_t` (a tie goes to the higher computer ID, so all computers agree) and keeps that `tags_t` rather than stamping a new one, so computers don't pass a change back and forth. Clearing the tags syncs too. The row says where a change came from, e.g. "changed on LAPTOP, Nov 28". Only the tags change; no folder is added, removed or rescanned, and tags that don't pass the usual check (a `flickrsync:` tag, control characters, too long) from another computer's file are ignored. **Changes from another computer are marked, for a while** (the user's request): tags added there show in green and bold; tags removed there stay in the list, struck through in red, so the change is clear; a line says which computer changed them and when, with a **Got it** button. The marks are not colour alone (bold and strikethrough too). Stored as one small text column `tags_news` (the tags the user last saw, the computer's name and the time it arrived), so the page shows the difference between what was seen and what is there now, and several changes in a row add up correctly. The marks end when the user presses **Got it**, edits the tags on this computer, or after **7 days** (the daily clean-up clears it; chosen as the default, easy to change). Tags added or removed on this computer are never marked. **Only external drives take part:** the drives file holds only removable drives, because only they have a volume ID and a path that mean the same on every computer; a folder on a computer's own disk keeps its tags on that computer, and the page says so. A computer shares and applies tags while the drive is plugged in (that is when it knows the folder's path on the drive); a change made to an unplugged drive's folder is kept here and shared when the drive is back. Clock differences between computers are handled the same way as for shared settings (newest time wins).
- **Only new uploads.** The tags are applied when a file is uploaded. Files already uploaded keep the tags they have; nothing on Flickr is ever changed (safety rule 1). The two hidden `flickrsync:` tags are always added and a user tag may not start with `flickrsync:` (the same check as before).
- **Storage:** three columns on `folders`, `tags` text, `tags_t` integer and `tags_news` text (all empty for most rows), added by a state.db migration with its backup first, as for every migration. No new table, file or growing store. The drives file gains a few bytes per folder line.

**113. Button style: "soft lift" for the white buttons** (30 Nov 2026; R185; the user saw three options and chose A).
- **Why:** the white buttons had a one-pixel pale border on a white card, so their edge nearly disappeared.
- **What:** a firmer grey edge (`--edge`), a hairline shadow, medium-weight text, and a pale blue tint with a blue edge on hover; pressing settles the button flat; disabled buttons have no shadow. Applies to every `button.act` and `a.btn` on every tab, and the mockups (the same edge and shadow on their white buttons).
- **Blue buttons keep white text in both themes.** In the dark theme the page's blue (`--accent`) is light, so white text on it was hard to read; blue buttons and the selected chip now use a separate fill colour (`--fill`: `#1F5BD8` light, `#2F6AE0` dark) that keeps white text readable. Links and borders keep `--accent`.
- **Unchanged:** the green "Same, skip" buttons, link-style buttons such as "Edit tags", the 40 px height and 8 px corners, and the keyboard focus ring.

**114. The Folders tab takes the mockup's look** (30 Nov 2026; R186; the user saw a draft page first and said go).
- **Why:** after #112 the built tab looked different from the mockup (one big card, a dropdown, a flat list).
- **What:** the content stays as built. The look follows the mockup: a "Folders" page title and intro outside any card; an "Add a folder or drive" card with Browse and the chosen path on the left and a Watch / Upload once toggle on the right (Add folder beside it for Watch; for Upload once the tags box and then Add folder go under the Browse note); Watched and Upload once as separate cards with the title and description on one line and rows in a bordered list with a drive or folder icon, a coloured status pill, a progress bar while uploading, a blue-outlined Rescan and a purple-outlined Open Review. Styles are scoped under `.fp` so no other tab changes.
- **Left out on purpose:** the mockup's Known drives card and Full rescan link (no backend yet, still on the "not done on purpose" list); the right-hand "Plugged in 1 min ago" wording (the built "Last scan" text stays); the Ubuntu fix text in the Browse note (shown only when it applies).
- **Rejected:** keeping the compact bar (#112 option 2), because the user now wants the mockup's look.

**115. One design system, and the other tabs restyled to the mockup** (30 Nov 2026; R187; plan approved; finished in #116).
- **Why:** after the Folders tab was restyled (#114) the other tabs still looked different from the mockup, and the user wants the app to always look like the mockup and never drift.
- **Plan (approved, "go"):** (1) `docs/DESIGN.md` is the written design system (tokens, type scale, shape and space, page structure, components, dark theme, how to change it). (2) A **Style guide** screen in the mockup canvas shows the same tokens and components. (3) A test (`tests/test_design.py`) fails the build if `dashboard.html` uses a colour, font size, radius or shadow outside the token set, if its tokens differ from `DESIGN.md`, or if a mockup colour is outside the palette. (4) A `CLAUDE.md` rule: a UI change goes into the mockup and `DESIGN.md` first, then the app. (5) Every tab is restyled with its built content kept and mockup-only content left out, as with Folders.
- **Drafts first (user's request):** a draft is shown for every tab except Folders before the real dashboard is changed. The draft is a restyled working copy of the dashboard, saved as `docs/mockup/drafts/dashboard-restyle.html`, with screenshots at https://claude.ai/artifact/TPKzQQ3U2XssmbtSZvLmSW (private). Setup is not built yet (step 9d), so its draft is the mockup; it will be built in this look.
- **Decisions already made in the drafts:** built content kept; Settings keeps its button groups (the mockup draws drop-down lists) and stacked fields; no Overview "Now uploading" card or estimate tiles (no data for them); the mockup's off-palette colours are mapped to the nearest token. Open: the user approves or changes each tab.
- **Found on the way:** the Skipped reason chips showed "[object HTMLButtonElement]" (an array passed to `replaceChildren`); fixed in the draft with a spread.
- **Own commit:** this is separate from the 9c-3/9c-4 code review, which is still owed.

**116. The design system is approved and enforced; restyled tabs built** (1 Dec 2026; R188).
- **Why:** the user looked at the drafts from #115, approved Overview, Skipped, Review, Backups, Settings and `DESIGN.md`, and asked for the Overview's *Now uploading* and estimate cards to wait.
- **Built:** `flickrsync/dashboard.html` is the approved draft (shell, Overview, Skipped, Review, Backups, Settings; Folders already matched), with the Skipped reason-chip bug fixed. `tests/test_design.py` (17 tests) checks the tokens against `DESIGN.md`, that the dark theme has the same names, and that nothing outside the token block uses a colour literal, a font size, radius or shadow that `DESIGN.md` does not list. The mockup canvas has a **Style guide** screen and a redrawn Review; `CLAUDE.md` says a UI change goes mockup → `DESIGN.md` → app.
- **Changes the user asked for while approving:** Review's comparison block became one card per file in the Folders pattern (no uppercase underlined column heads, no purple notice, no tiles inside the card); **Same file, skip** and **Mark all as already on Flickr** are plain buttons with a green tick instead of a 2 px green outline (`DESIGN.md` button row changed); Settings' choices are pull-down menus again, not button groups (this reverses the draft decision in #115); the **Save settings** card is in the left column so it is as wide as the other cards; in the Setup mockup the Browse, Test access and Create folders buttons are aligned to the top.
- **Tidied to match `DESIGN.md`:** a new `--onfill` token for text on the blue button (was a literal white), and the round dots and the storage bar use the 999 radius (were 50% and 6 px). `--track` and `--onfill` were added to the colour table. Overview is the one tab without a page title.
- **Deferred (the user agreed):** the *Now uploading* card, the estimate card's stat tiles and per-day strip, and per-computer progress bars. Reasons: they need new data (current file progress and speed, daily history, progress shared between computers), any stored history needs Storage-table entries and the footprint test, and a feature goes through plan approval; a visual-only commit is easier to review. Nothing is lost: the Overview already shows the estimate as text.
- **Rejected:** keeping Settings' button groups; keeping the heavy green button (kept the green tick instead).
- **Code review (1 Dec), five findings fixed (R189):** the drift test now also checks inline styles (radius, shadow, colour, no em/rem sizes) and finds each tab's page title properly (the unused spacing list was dropped); a Settings pull-down shows a stored value that is not in its list as "(current)"; the Folders rows use the shared `icon()` helper; the screen count is ten; `DESIGN.md` has a **Pull-down menu** component, drawn in the Style guide.

**117. Settings' Save card scrolls with the page** (1 Dec 2026; R190).
- **Why:** the user did not like the Save card always sitting at the bottom of the window.
- **Pros and cons discussed:** less clutter, nothing covers the last lines, matches the other tabs and a simpler `DESIGN.md`; but you must scroll to save, the "unsaved changes" message and **Discard changes** are out of sight, and the Drive-location confirmation could be off-screen.
- **Decision (the middle option, user's choice):** the Save card is an ordinary last card. While there are unsaved edits an **Unsaved changes** pill (warn) shows beside the page title. The Google Drive location confirmation moved into the Drive card (a notice with **Change location and save** and **Back**), and the page scrolls to it when Save is pressed. `DESIGN.md`'s "Save bar" row is now **Save card**.
- **Also:** in the Backups tab's Recovery card there is 12 px of space between the recovery text and **Dismiss**.
- **Rejected:** keeping the pinned card; a plain bottom card with no pill (loses the sign that edits are pending).

**118. Space around buttons checked against DESIGN.md and enforced** (1 Dec 2026; R191).
- **Why:** the user asked for every button to have the space `DESIGN.md` specifies. The Dismiss button had touched its text; the audit found more of the same kind.
- **Found and fixed:** Retry (Overview, Problems) sat 4 px under its message; the folder picker note had a button inside a sentence; **Show more**, the Restore confirmation, the Disconnect confirmation, **Check now / Manage Google storage** and the start-up **Fix** button were separated from text or each other by a bare space (about 4 px); the toolbar gap was 10 and a few gaps and margins were 6 or 10. All now use a flex group (`.toolbar`) with gaps of 8 and 12 and the card's 12 px gap above.
- **Rule added to `DESIGN.md`** (*Rules of thumb*): buttons in a row are in a flex group, never separated by a space character; a group sits at least 12 from the text above and beside it; every `gap` and `margin` is on the 4 / 8 / 12 / 16 / 20 / 24 scale (40 and 48 for page-level space). The Chip row now says 40 high, which is what the mockup and the app already used.
- **Enforced:** two new tests in `tests/test_design.py` (gaps and margins on the scale, in the stylesheet and inline styles; no bare space between buttons). A live check in a browser on the demo app (33 buttons across Overview, Folders, Review, Skipped, Backups and Settings, plus the Restore confirmation) found no button under 8 px from its neighbours and none below its minimum height.
- **Not seen on screen** (not in the demo data): the Problems Retry rows, the Disconnect confirmation, the start-up Fix button, the folder picker note. They were fixed in the code and are covered by the static tests.

**119. All elements checked against DESIGN.md; padding put on the scale** (1 Dec 2026; R192).
- **Why:** you asked for every element on every tab to be checked against `DESIGN.md`. A live check of colours, fonts, sizes, radii, shadows, spacing, borders and heights (light and dark, six tabs) found everything on the design except padding and two small slips.
- **Changed in the app:** button, nav, fold and banner/problem-row padding 14 became 16 (and 10 became 12); list items 14 16 became 12 16; the Toggle labels 6 became 8; the Backups sub-row indent 34 became 24; the Activity rows 6 became 8; small buttons 4 10 became 4 12; buttons are 15 px even inside small text (one Backups button was 13); the Backups "How backups work" list has 12 above and below instead of the browser's 13.
- **Written into `DESIGN.md`:** padding follows the spacing scale except the status pill (2 10), tag chip (1 8) and text box (10 12); plain-button row says 15 / 500, padding 8 16.
- **Enforced:** a test that every `padding` in the stylesheet is on the scale except those three. Chips stay 40 high (your decision).
- **Not changed:** the mockup canvas still draws 14-wide padding in many places (about 230 spots across ten boards, with 9, 10 and 12 tall variants). Raised with you, not edited.

**120. The mockup follows DESIGN.md on padding; a busy demo data set; a Folders bug found by it** (1 Dec 2026; R193).
- **Padding, option A (your choice):** the ten mockup boards now use `DESIGN.md`'s padding: 16 sideways on buttons, tabs, notices, panels and table cells; 12 tall on cells, notices and list rows; the Toggle's buttons 8 12. About 215 paddings changed. The canvas is republished.
- **Busy demo data (your choice):** `docs/mockup/drafts/seed_busy.py` builds a throwaway data folder with watched and upload-once folders (one offline, one uploading with tags changed on another computer, one completed), 12 Review files, 28 skipped files in nine reasons, 54 uploaded files, three Problems (two failed, one interrupted), and activity. Run it, then `FLICKRSYNC_DATA=<folder> python run.py --no-browser`. It never touches the real data folder.
- **Bug found with it:** in `mountFolders`, a local `const bar` hid the shared `bar(percent)` helper, so any Upload-once folder that was uploading made the whole Folders list draw blank. Two more local names hid shared helpers (`listCard` in Backups, `bar` in Settings; harmless today). All three are renamed and a test now fails if any local name hides a shared function.
- **Not decided:** the pager's disabled look (Fix 2), waiting on you.

**121. Disabled buttons at half strength; Skipped pager only when needed; one File column on Skipped; a one-command busy demo** (1 Dec 2026; R194).
- **Disabled look (your choice, Fix 2):** any disabled button is its normal look at half strength (`opacity: .5`, no hover, arrow cursor), instead of the grey flat look. It stays recognisably the same button, and the blue one already worked this way. `DESIGN.md` *Disabled* row changed; the mockup's disabled buttons (Skipped Previous, Folders Rescan, Setup and SetupFirst **Start uploading** now blue at half strength, Style guide) changed first. In the app it is one rule for every disabled button.
- **Skipped pager (your choice):** Previous, Next and "Page n of m" appear only when there is more than one page. The "Showing 1 to n of N" line stays.
- **Skipped Folder column:** the table's separate Folder column was squeezed to a few characters by long paths (a path breaks anywhere, so the browser made the column as narrow as it could). The mockup already had the folder under the file name, so the app now matches it: one File column with the name, the folder and the subfolder under it, and the When column on one line. Rows are about half as tall with long paths. The CSV is unchanged.
- **Busy demo:** `docs/mockup/drafts/run_busy_demo.py` builds the demo data (first time only), starts FlickrSync on it and opens the dashboard. Ctrl+C stops it. `--reset` rebuilds it.

**122. After reviewing the busy demo: link buttons, a centred Restore, room before unit words** (1 Dec 2026; R196).
- **View on Flickr / View are small buttons** (Overview *Recent uploads*, Skipped *On Flickr*): a link that does a job is a small plain button (`a.btn.sm`, 32 high), not underlined text. It sits in the existing row, so no row got taller than its content.
- **Backups list:** the cells of a row that holds a button are centred vertically, so the date, kind, place, size and check line up with **Restore…** (table class `mid`). The mockup already centred them; the app had top-aligned cells.
- **Unit words (KB/s, minutes, days)** after a number box in Settings sit 12 px away in a flex row, instead of after a space character (about 4 px). Changed in the *New uploads*, *Scanning and duplicates* and *Multiple computers* cards (four boxes). The Settings mockup now shows the unit words too (it only had them in the label); `DESIGN.md` has a rule.
- Mockup and `DESIGN.md` were changed first (Buttons row, Table row, spacing rule); `PLAN.md` needed no change.

**123. The design's fonts are bundled with the app** (2 Dec 2026; R197).
- **Why:** the mockup loads Inter, Space Grotesk and JetBrains Mono from Google Fonts, but the app had no font files and its content-security policy (`default-src 'none'`) forbids outside fonts. So the dashboard only showed them where they happened to be installed; on the user's computer it was drawing Segoe UI, Segoe UI Semibold and Consolas (checked in Chrome with `CSS.getPlatformFontsForNode`). The user: "fonts are very important to me."
- **Chosen (the user's pick of two):** bundle them, rather than allow Google Fonts in the policy. It works offline, identical on every computer, and the dashboard stays free of outside requests (the one existing outside address is Flickr's image server, decision #108).
- **What:** `flickrsync/fonts/` holds five variable woff2 files from Google Fonts (Inter latin and latin-ext, Space Grotesk latin, JetBrains Mono latin and latin-ext; 310 KB) and the three SIL Open Font Licence texts (copied from each font's own repository). `server.py` serves exactly those names at `/fonts/<name>` (a fixed list, nothing built from the request, 404 for anything else, the Host check as everywhere), `font/woff2`, cached for a day. The policy gains `font-src 'self'`. The stylesheet has `@font-face` rules with `unicode-range`, so the extended file loads only when a character needs it.
- **Not covered:** Cyrillic, Greek, Vietnamese and Asian scripts fall back to the system font (a file name in those scripts is still shown). Adding a subset costs 20 to 90 KB each; say if you want one.
- **Checked:** in headless Chrome on the busy demo the headline, body and path text are drawn by Space Grotesk, Inter and JetBrains Mono (loaded from `/fonts/`, status 200, no request to any font host). Five new tests in `tests/test_server.py` (each font served as woff2, anything else 404 including `..` tries, the Host check, the policy, the page and the folder agree, licences present).

**124. Cyrillic, Greek and Vietnamese added to the bundled fonts; Asian scripts left to the system font** (2 Dec 2026; R198; extends #123, whose "five files, 184 KB" is now 16 files, 310 KB).
- **Request:** "please add the Cyrillic, Greek, Vietnamese and Asian scripts".
- **Done:** 11 more woff2 files (Inter: cyrillic, cyrillic-ext, greek, greek-ext, vietnamese; JetBrains Mono: cyrillic, cyrillic-ext, greek, vietnamese; Space Grotesk: vietnamese), 310 KB in all, with `unicode-range` so a script's file loads only when a character needs it. Space Grotesk has no Cyrillic or Greek, so those headings use Inter, the next font in its stack.
- **Not done, and why:** none of the three fonts contains Chinese, Japanese, Korean or Thai glyphs, so adding them means a fourth, different font (Noto Sans CJK is several MB per script) that would break the three-font rule of `DESIGN.md`. Asian text (file names, folder names) shows in the system font (Microsoft YaHei on this computer). Say if you want a bundled CJK font anyway; I would suggest one subset such as Noto Sans SC, and the design rule would need a change first.
- **Checked:** in Chrome on the busy demo, Cyrillic, Greek and Vietnamese text in body, heading and path styles is drawn by the bundled fonts, and Japanese by the system font.
- **User's answer:** "we dont have to worry about japanese for now. let's save that for the next version." Asian scripts are deferred to the next version.

**125. Restart and Quit buttons in Settings; a stop file for Windows** (2 Dec 2026; R199).
- **Why:** restarting FlickrSync to see a change meant ending the Python job in Task Manager. The user: "please add a restart and quit buttons but put them in the settings tab. could you also create a .cmd file for the powershell one liner to stop the FlickrSync process?"
- **`Stop FlickrSync.cmd` (done, in the repo root):** reads the process id in `instance.json` (honours `FLICKRSYNC_DATA`), ends the process only if its command line is `run.py` (so a stale id that now belongs to something else is left alone), says what it did, and waits for a key. It ends the app at once (like Task Manager), which is safe because every file is written in one step. Tried against a throwaway demo copy: not running, running (stopped), and a wrong process id (refused).
- **Restart and Quit buttons (planned; mockup and docs done, code after your "go"):** first drawn as a **Restart or quit** card in Settings; the user found it odd (it sat among the form cards and showed the Quit question all the time) and asked about a new tab. I advised against a tab (two buttons do not need one) and offered the page header, which was drawn and shown (mockup v75). The user then proposed the **right-hand column of Settings, above Safety guarantees**, which is what the mockup shows now (v77): a calm card with a line of text and the two buttons; the Quit question appears only after pressing Quit. The header version is not kept in the docs. **Restart** needs no question and reuses the existing orderly restart (`restart_ready`, as after a Backups restore); the page reconnects by itself. **Quit** asks first and uses the normal orderly shutdown (the `stop` event); the page then says FlickrSync has stopped and how to start it. Both are POSTs with the custom-header and Host checks; the local API for other apps gets neither (decision rule 14). They are not settings, so they are not saved.
- **Built (2 Dec; the user: "go with the automatic reload please"):** after Restart the page shows "Restarting FlickrSync…", checks every second, and reloads itself as soon as a new copy answers (the server's start-up id changes; 3 seconds on the demo; after 60 seconds the banner adds that FlickrSync closes after the upload in progress finishes). After Quit the page shows "FlickrSync has stopped" with the three start-up file names once the app stops answering. `POST /api/restart` sets the existing `restart_ready`; `POST /api/quit` sets a new `quit_ready` that `__main__` waits on (Quit wins over a restart that was also pending; a Restart after Quit changes nothing). Restart with unsaved Settings edits asks first. `views` reports `app.ending` so another open tab shows "FlickrSync is restarting/quitting". Tried end to end in Chrome on the busy demo (restart reload, quit page, the process and `instance.json` gone); 5 new tests.

**126. Code review of steps 9c-3 and 9c-4: three fixes; your approvals recorded** (2 Dec 2026; R200).
- **Approved by you (2 Dec):** the restyled tabs look good in the real app; the button shadow (decision #113, "soft lift") stays as it is; the wording under the Folders Browse button stays.
- **Fixed:** (1) `config.valid_tags` raised `TypeError` for a list or dict among the tags (`[[1]]`, `[{}]`) because it built a set before checking the items were strings; a peer's drives file with such a line would have crashed the drives job on every run, and the tags request would have answered 500 instead of 400. The string check now comes first. (2) Save, with start at login turned **off**, kept `false` when the uninstall failed (a locked Startup file) although the entry was still installed; it now keeps `true`, as it already did for a failed turn-on. (3) A tag edit is stamped `max(now, the stamp of the tags it replaces + 1)`: tags are chosen by the newest stamp, so a computer whose clock ran fast could pin its tags and override later edits on other computers; an edit made after seeing its tags now always wins. Each fix has a test that fails without it.
- **Not changed:** the old global "tags for all new uploads" setting was dropped in decision #112 and is not migrated (you confirmed it can be dropped); an old `tags` value left in a settings file is simply unused.

**127. Step 9d (Setup) planned in four parts; Setup mockups aligned with DESIGN.md** (2 Dec 2026; R201).
- **The user accepted all three recommendations ("i accept your recommendations. please proceed"):**
  1. **No "Start uploading" button.** The app has no such step: uploads begin by themselves once no pause reason is left (the header already says "Connect FlickrSync to your Flickr account in Setup before uploading"). Until the required steps pass, the header shows **Pause uploads** and **Scan now** at half strength, and the status pill says "Setup not finished · uploads not started". `PLAN.md` and both Setup mockups changed to match (`setup_complete()` still decides when).
  2. **The path switch is a pair of chips** (the existing Chip component), not a new segmented control.
  3. **9d in four parts, with a review stop after each,** as in 9c: 9d-1 the page and the simple steps, 9d-2 Google Drive, 9d-3 Flickr key, connect and library read, 9d-4 adding another computer (package import, restore from a backup, the echo check, the Known drives card).
- **Mockup audit against `DESIGN.md` (the two Setup boards), fixed:** step cards had padding 18 20 (now 20) and amber or blue borders (now `--line`, the state shows in the circle); gaps 6 (now 4), list indent 18 (20), inline code padding 2 6 (4 8), a shadow at .12 (.10); the progress bars were 8 high, green and 520 wide (now 6 high, `--accent`, 420); the path switch was a segmented control (now chips). **Added to `DESIGN.md`:** a *Step card (Setup)* component row, and the Setup path switch in the Chip row. Left as they are in the mockup: the dark code boxes for install commands, and the mockup-only OS tabs in step 9.
- **Real-service checks:** steps 3, 4, 5 and 7 touch the real Google Drive and Flickr. They are built and tested with fakes, as before; running them against the real services stays postponed (decision #100).
- **Not started when decided:** no code (9d-1 was built next, decision #128).

**128. Step 9d-1 (Setup page and simple steps) built** (2 Dec 2026; R202).
- `flickrsync/setuptab.py`, routes `GET /api/setup`, `POST /api/setup/path`, `POST /api/setup/heic-install`, `GET /api/setup/heic`, `POST /api/setup/final-check`, and the Setup tab in `dashboard.html`. `setupcheck.py` still does the judging; the tab only gathers the facts.
- **Install for me ignores the request body** (safety rule 7): the same fixed commands run whatever is sent; a test sends package names and commands and checks none is run.
- **The tab bar's "n/10" badge** comes from a read-only evaluation remembered for 30 seconds (and refreshed whenever the Setup tab loads), so nothing runs in the background for Setup. It hides when setup is complete.
- **Step 9 reuses Settings' start-at-login save**, so the Linux kind choice stays in Settings; **step 6** reuses the name setting.
- **Done circle** is `--goodbg` with a `--good` tick (the white-on-light-green tick of the first draft could not be read in dark mode); `DESIGN.md` Step card row matches.
- Steps 3, 4, 5 and 7 show their state and a note; their buttons come in 9d-2 and 9d-3.

**129. Linux and the Setup tab** (2 Dec 2026; R203).
- **Done:** on Linux with no screen, Setup step 1 and the Folders tab say there is no screen for the folder window, instead of advising `python3-tk`, which would not help.
- **Proposed, awaiting approval:** (a) step 3 on Linux accepts a local folder kept in sync by a tool the user provides, since Google has no official Linux client; (b) `--add-folder` and `--drive-location` terminal commands for Linux with no desktop, run while FlickrSync is stopped. A dashboard path box was not considered again (#105).

**130. Both Linux proposals of #129 approved** (2 Dec 2026; R204).
- Step 3 on Linux accepts a local folder kept in sync by a tool the user provides (built in 9d-2).
- `--add-folder` and `--drive-location` terminal commands for Linux with no desktop, run while FlickrSync is stopped (built after 9d, before 9e). The dashboard still has no path text box.

**131. Code review of 9d-1: all findings fixed** (2 Dec 2026; R205).
- The Setup page redraws only when something shown has changed, and keeps the open help fold, the focused control, the caret and the place in the install output.
- A request that gets no answer is a failed one, so no button stays stuck. A finished install's output and hint show again after switching tabs.
- The final check asks the image server about up to 5 of the newest library photos before calling it unreachable (one may have been deleted on Flickr).
- Step 9 is judged from the start-up entry itself, not the saved setting, so an out-of-date entry no longer shows Done.
- Install output keeps flowing past the 200-line buffer.

**132. Step 9d-2 (Setup step 3, Google Drive) built** (2 Dec 2026; R206).
- Routes `POST /api/setup/drive/location`, `/offline` and `/test`. **Create folders** and **Test access** work as on the boards; Browse only, no path box.
- Using a location without **Create folders** requires a `FlickrSync` folder already there, so a later computer never makes a second one. Choosing the `FlickrSync` folder itself uses its parent.
- A test result belongs to one location and one path: changing either, or the tick box, drops it.
- After a test, other computers' heartbeats settle the path (shown as a note when it changes).
- **Until 9d-4, "Seen by another computer" shows as a warning, "Not checked yet"** on the Adding-another-computer path, so step 3 can pass without it. 9d-4 must replace this with the real check.
- Linux has its own instructions, tick box label and messages (decision #130).

**133. A refusal on the Setup tab shows in the step's own card** (2 Dec 2026; R207). It was shown only at the top of the page, so pressing **Test access** further down looked like it did nothing.

**134. The "Stored the right way" failure says to tick the box first** (2 Dec 2026; R208). The old text ("set shared to Available offline ..., then tick the box") was read as if changing Google Drive's setting alone would pass.

**135. "Stored the right way" is now "Offline settings", with plainer text** (2 Dec 2026; R209). The messages are full sentences that say what to set and then to tick the box.

**136. Create folders sits left of Test access** (2 Dec 2026; R211), in the order they are used.

**137. Code review of 9d-2: all five findings fixed** (2 Dec 2026; R215).
- Changing a saved Google Drive location on Setup is confirmed first, as on Settings (otherwise the old folder's claims and history would silently stop being read).
- **Test access** starts using a shared folder that appeared after start-up.
- A write error is shown with its reason.
- The folder list says `shared` *should be* available offline until confirmed.
- The path no longer switches back to *First computer* when the user chose *Adding another computer* and no heartbeats are found yet. This changes the earlier rule "none means First computer".

**138. The key's last four characters are shown** (4 Dec 2026; R220), in Setup step 4, to check which key is saved. The whole key and the secret are still never shown, and nothing new is written to Google Drive. Replaces "never shown again" for the key's last four only.

**139. Step 5 shows the account ID, not the key** (4 Dec 2026; R221). The ID identifies the account (the key only identifies the app, and is the same on every computer). It links to `https://www.flickr.com/photos/<ID>/`, so one click confirms it even with a custom web address (not yet tried on a real account). A different account from the other computers shows both IDs.

**140. Choices made while building 9d-3** (4 Dec 2026; R222).
- A key is saved only after Flickr accepts it; saving a different key drops the login, the same key keeps it. A half-done login is held in memory only.
- A login is also refused when this computer's library list belongs to another account (`catalog.db` meta `account_nsid`), not only when the other computers differ. Otherwise one account's list would decide what to skip for another.
- `login.json` gains the account's display name. `catalog.db` gains one meta value; no format change.
- The page refreshes itself every 3 s while the library is read.

**141. Paid-account note and "Forget library list"** (4 Dec 2026; R223, R224; built).
- Step 4 and *What you need* say creating a key needs a paid (Pro) account (as the user found; not checked against Flickr's terms).
- **Forget library list** appears only when the approved account differs from this computer's library list and no other computer uses that account. It clears the library list in `catalog.db` (including its tombstones and aliases) after a confirmation. File history in `state.db` stays, so handled files are not uploaded to the new account.

**142. Uploads really wait for the required Setup steps** (4 Dec 2026; R225). `PLAN.md` said so, but only the account, library and Drive location were enforced. Now steps 1 and 3 to 8 must pass (pause key `setup`); the header names what is missing; if the check itself fails, uploads stay paused. A required step that stops passing pauses a computer that was uploading. Step 10 stays optional.

**143. Uploads wait for "Start upload now"** (4 Dec 2026; R226, R228; built). A new Setup step 11 on both paths; nothing is uploaded until it is pressed, once per computer. Why: the user wants to choose when the first upload begins. This replaces the part of #127 that said there is no Start uploading button, and adds to #142.
- Scanning and matching run before the press; only uploading waits.
- The final check stays optional.
- A computer that has already uploaded counts as started, so an update doesn't stop it.

**144. Tests on three systems, and Claude Code project setup** (6 Dec 2026; the user said "apply" to the Stage 2 proposal). A GitHub Actions workflow (`.github/workflows/tests.yml`) runs the quick tests and `tools/check_docs.py` on Windows, macOS and Linux with Python 3.10 and 3.14. It uses no secrets and read-only permissions; the tests use the fake Flickr client. Why: only Windows with Python 3.14 has ever run the tests. The repository is public, so the runs should cost nothing. Also in `.claude/`: six slash commands as skills (the old `RESUME_PROMPTS.md` prompts, now one copy), a read-only `code-reviewer` agent (Read, Grep and Glob only, so it reports and never edits), and a hook that runs the document check after a `.md` edit. `.claude/settings.json` is tracked; `settings.local.json` is not.
- Not done on purpose: installing Python 3.10 here, and pushing a branch to get Linux and macOS results; they wait for the user's go.

**145. Fixes found by the first runs on Python 3.10, macOS and Linux** (6 Dec 2026; the user said "start on the fixes" and then "go"). One app bug and several tests that only worked on Windows.
- **App bug:** creating a new-computer package failed on Python 3.10 and 3.11, because `tarfile.open(mode="w|gz")` only takes `compresslevel` from 3.12. `transfer.py` now gzips the stream itself (`gzip.GzipFile`, level 6) and writes a plain tar stream into it. The package format is unchanged.
- **Three small code changes with the same result on Windows:** the Windows `My Drive` path in `setupcheck.drive_roots` is built with `ntpath.join`; the Windows start-up script names `run.py` with a Windows path on any system; `volumes._linux_volume` takes an optional device prefix (default `/dev/`), so its test can use a temporary folder.
- **Tests:** the log-rotation test compares resolved paths (Windows short names, macOS `/var`); the Windows `APPDATA` checks run only on Windows or set `APPDATA` themselves; the cloud-state test expects "unknown" where the system doesn't say.

**146. Higher document limits; newer GitHub actions** (6 Dec 2026; the user asked for both). The size limits in `tools/check_docs.py` rise: `CLAUDE.md` from 10 KB to 11 KB (the working habits of Stage 4 need room) and `DECISIONS.md` from 75 KB to 90 KB (it was at 72 KB). When `DECISIONS.md` reaches the limit, move finished decisions to `docs/archive/` as was done for #1 to #99. The workflow now uses `actions/checkout@v7` and `actions/setup-python@v7`, which clear GitHub's warning that the old versions run on Node 20.

**147. Splitting the big files, and an order for the next steps** (6 Dec 2026; the user said "let's go with your recommendations in stage 3"). Agreed as the plan, none applied yet:
- Split `setupcheck.py` (the Drive checks and the HEIC installer into their own modules) and `flickrsync/dashboard.html` (a small shell, `dashboard.css`, ten script files, served from an allowlist; CSP unchanged). Moves only, no behaviour change, old names re-exported. Why: 9d-4 and later steps keep editing these files, and a 32 KB piece is cheaper to read and review than 133 KB. `recovery.py` stays as it is for now and `uploader.py` stays (one cohesive class).
- Order: the user tries 9d-3 and step 11, with the read-only "your apps" page, `secret` and private-preview checks; then the two splits, each its own step in a fresh session; then a code review; then 9d-4.
- The people-tag stripping check on a test account comes before any real upload of photos with faces (safety rule 13); the other read-only real-service checks stay before step 10 (decision #100).

**148. A `/wrapup` skill, a session log and a lessons file** (6 Dec 2026; the user asked for a personal `/wrapup` skill for every project, and agreed to the changes for this one). The skill is at `~/.claude/skills/wrapup/SKILL.md` (outside the repository, user-only, pre-approves only read-only git commands, never commits without the user's OK). It writes one line per session to `docs/session-log.md` (the user pastes `/usage`, which Claude can't read), rewrites `STATUS.md`, adds up to 3 bullets to `docs/lessons.md`, runs `tools/check_docs.py`, and proposes a commit. Why: one place for what each session cost and learned, instead of a step line inside `STATUS.md`. So Stage 4's "one line in `STATUS.md` per step" is replaced by the session log (one log, not two). `CLAUDE.md`'s "no other log" line now names these two files. `tools/check_docs.py` limits them to 20 KB and 6 KB, which means the oldest session lines move to `docs/archive/` when the log nears its limit.

**149. Where `setupcheck.py` was cut** (7 Dec 2026; the first split of #147; the user said "go"). The Google Drive checks are in `drivecheck.py` and the HEIC checks and "Install for me" in `heicinstall.py`. `setupcheck.py` imports from both and re-exports their public names, so no caller changed. `Check`, the check states, the folder names and first/another live in `drivecheck.py`, so that imports go one way. The tests stay in `test_setupcheck.py`. One test patch of `process_running` that never took effect was removed.

**150. The dashboard's files are split but served as one page, and only its own script may run** (7 Dec 2026; the second split of #147; the user said "go").
- `flickrsync/dashboard.html` is a shell; the stylesheet and ten scripts are in `flickrsync/ui/`. `server.py` puts them into the shell on each request, from a fixed ordered list, with LF line endings.
- This replaces #147's "served from an allowlist; CSP unchanged", which could not both hold: the policy allowed only inline script and style. Separate files were rejected: they need new routes, a different policy and about a dozen requests per page load against a limit of 8 at once.
- The policy's `script-src 'unsafe-inline'` is now the SHA-256 of the script being sent, so markup that slips into the page can't run script. Styles stay `'unsafe-inline'`: removing every inline `style` is much work for little benefit.
- So `h()` now sets every `on...` handler as a property. Before, `onerror` and `ontoggle` were written as attributes that did nothing: a Review picture that failed to load never became "No preview", and Setup's "Don't have Python yet?" did not stay open across a redraw. Both work now.

**151. Fixes from the review of 9d-3, step 11 and the two splits** (7 Dec 2026; the user said "go with all three" on the old-computer question).
- **A running library read stops** when the login changes or the list is forgotten, and writes nothing more. Before, it could mark part of the wrong account's list as complete.
- **The list is stamped with its account** whenever it is read or imported, not only on connect.
- **Which computers' accounts count:** not forgotten, and seen in the last 30 days. A 30-day rule alone was rejected: a computer retired yesterday would block for a month, so **Settings → Forget computer** (already planned) is to be built, mockup first.
- **After Forget library list,** Start upload now has to be pressed again, and an upload cut off under the old account becomes a Problem instead of being queued for the new one.
- **The dashboard page is put together when the server starts,** not on each request (changes #150), so a `git pull` can't serve new pieces to old code. A byte-order mark is dropped, and a file that can't be read is named in the log.
- **New wording waits for approval** (mockup first): the pause for a different account, the refusal naming the other computer, a connection lost after the code was accepted, and why the library read failed.

**152. Forgetting a computer can be undone** (7 Dec 2026; the user asked for a list of forgotten computers with an undo button). This replaces the "can't be undone" proposed with #151.
- Settings shows **Forgotten computers** with **Undo**. Undo is a new `restore_computer` line in the writer's `decisions` file; the newest line about a computer wins.
- It is an additive format change, so `docs/FOR-OTHER-APPS.md` becomes v1.8 when it is built (`v` stays 1). A computer still on an older FlickrSync ignores the line and keeps that computer hidden until updated.
- The refusal for a different account, and the upload pause, also give the account ID of the computer they name.

**153. Forget computer and the different-account pause, as built** (7 Dec 2026; the user said "go" on the proposed defaults).
- **When uploads pause** is settled by #154. The Google Drive test's account check is made afresh each time Setup is shown, so a stored failure can't hold uploads after the cause has gone.
- **A forgotten computer** isn't compared by name or API key either, so a retired one can't hold Setup back. Its claims, uploads and API calls still count.
- **After an update the decisions files are read once more from the start.** This corrects #152: an older version moves past a line it doesn't know, so without this the computer would have stayed hidden even after updating.
- **Undo always wins over the Forget it undoes,** even if the other computer's clock is ahead: its time is at least one second later.
- Forget and Undo are off while the shared folder can't be reached; what was forgotten stays hidden meanwhile.
- **From the code review:** a computer now reads its own decisions file too, so a restored or rebuilt database gets its own later choices back (Review decisions as well as Forget and Undo). **Forget library list** asks for a new **Start upload now** before it drops anything. A bad API key (Flickr code 100) is not worded as a lost login.

**154. One Flickr account, strictly** (7 Dec 2026; the user: "we should restrict FlickrSync to one Flickr account").
- **Any computer in use on another account is a mismatch:** uploads pause on every computer that sees it, connecting is refused, and the Google Drive test fails. Forgotten computers and ones not seen for 30 days still aren't compared.
- **Rejected:** pausing only the computer that no other agrees with (the first form of #153). With two computers on each of two accounts, all four would have kept uploading.
- **Forget library list stays,** so a wrong account signed in the first time can be put right.
- With two or more computers on the wrong account, press **Disconnect** on each before connecting any of them again; one still on the wrong account refuses the others.

**155. A change of Drive location, key or login never loses track of an upload** (7 Dec 2026; the user said "go" on the proposed fix). It could upload a long file twice.
- **One uploader while FlickrSync runs.** A rewire gives it the new login and shared folder instead of building another, so it still knows what it is sending and what history is waiting to be written. **Rejected:** keeping the old uploader alongside a new one until it finished (two objects writing one history file).
- **As at a start,** claims are settled again, retry waits are forgotten and a "Flickr rejected the login" or "upload limit" block is cleared. A refusal of the old login that arrives afterwards doesn't block the new one.
- **Forget library list is refused while a file is being sent,** so a lost answer can't queue it for the new account. **Rejected:** allowing it and making the file a Problem.
- **From the code review:** history is never written into a shared folder that has gone (that made it again, empty); it waits until the folder is back.

**156. Two more ways to upload a file twice, closed** (7 Dec 2026; the user said "go"; both found while fixing #155).
- **A new shared folder gets our claims, with their original times,** so its computers reach the same winner as before. A file being sent is recorded there as started. Nothing settles until a claim wait has passed. Two `state.db` entries remember the folder and when it changed. The first run of this version only records the folder. **Rejected:** sending claimed files back to waiting to upload (it would miss a file being sent), and claiming again with a new time (found in review: after moving back, or when two computers both move, each could give way to the other and nobody upload the file).
- **The 30 minutes for a file to show on Flickr count from the first recovery check,** not from when the upload began: a long upload used up the whole wait. The same rule covers a lost answer, a crash and a computer that slept. The 6 hours before it becomes a Problem still count from the start.
- **A claim is never written into a shared folder that has gone** (from the review).

**157. Withdrawn: "Claimed by another computer" as a temporary skip** (7 Dec 2026; built, reviewed and removed the same day before any commit; the user said "go" to removing it). The aim stands: no file should be left for no computer to upload.
- **What was tried:** after 6 hours the skipped file went back to waiting to upload.
- **Why not:** with an **Upload anyway** or **Upload again** choice, which comes before the "already uploaded" checks, the second computer would have sent a second copy; two running computers could still give way to each other for ever (simulated: 4 days, no upload); and a computer waking from sleep, or a restore, could send a file twice.
- **Next:** redesign claims as one step, with a written plan and a simulation of two computers over several days first (`docs/KNOWN-ISSUES.md` lists what it must cover).

**158. Setup step 10 says its dry run is a sample** (7 Dec 2026; the user, trying it on the second computer, expected the list to grow with the folder, and said "go" on the mockup).
- A line above the five results gives the number of files waiting and points to the Folders, Review and Skipped tabs.
- **Rejected:** totals per outcome in step 10 (the other tabs already show them).

**159. Restart uses FlickrSync's own environment once HEIC support is in it** (7 Dec 2026; the user hit it on the second computer and said "fix it").
- **Restart** started the new copy with the Python already running, so after **Install for me** Setup went on asking for a restart. Only quitting and using the start-up file worked.
- The environment is tried first (it must load both packages); if it can't, the restart uses the Python running now, so FlickrSync always comes back.

**160. Claims redesigned: losing a claim only defers** (7 Dec 2026; the user said "go" on the proposal and its three defaults). Built 8 Dec. The rules are in `docs/plan/04-multiple-computers.md`, *Claims*.
- **Why:** one time both ordered claims and showed they were live, a lost claim was final, and **Upload anyway** came before every "already uploaded" check.
- **Chosen defaults:** a deferred file stays on the Skipped tab as "Claimed by", with no screen changes; a started and unfinished upload may be taken after 24 hours; claims renew every 2 hours and lapse after 6.
- **Added while simulating:** release when the drive is gone or the file is a Problem; a 4-hour missed renewal starts over; the winner is checked again just before sending; a started upload stays held while its claim is live.
- **Simulation** (`tools/claims_model.py`, a model and not the app; 3,000 random runs of 6 files): the old rules sent a file twice in 183 runs and never in 1,106; the new ones, none. With Google Drive not syncing: old 263 and 1,101, new 143 and none.
- **After review** (8 Dec, agreed): sending that fails 6 times (not Flickr's error codes or a 429) releases the claim and waits an hour, so another computer can take the file. A file that can't be read then is a Problem instead (a lost connection never is, or an outage would fill the card).
- **Rejected:** counting a deferred file as waiting to upload (needs screen changes); asking the user about every unfinished upload.

**161. A stopped Google Drive sync is noticed from the library list** (7 Dec 2026; the user asked to investigate and said "go"). Built 8 Dec. The rule is in `docs/plan/04-multiple-computers.md`, *Shared folder out of date*.
- **Why:** simulated with 100 files on both computers and one not syncing for a day, the claim rules alone sent all 100 twice; with this test, 4.
- **Rejected:** waiting for our own write to come back (the local folder always has it; the plan said this); computers confirming each other's heartbeats (a full stop looks like the other being off); reading Drive's logs or databases (undocumented, and they hold file names).
- **Wording** (8 Dec, approved): the banner says the other computer "has uploaded" (the upload may be hours old) and how to end the pause if it is gone for good; the status pill is short.
- **Limits:** noticed only after the other computer finishes an upload; a computer that dies before its history syncs can hold the other for 24 hours, unless it is forgotten.

**162. A file that can't be read holds up only itself** (8 Dec 2026; the user said "go"). The rule is in `docs/plan/13-uploading.md`, *A file that can't be read before its claim*.
- **Why:** any read error while fingerprinting left out the whole folder, so one bad file stopped every file after it, on every run, with nothing shown.
- **Also covers** a failed size and time check, which stalled a folder the same way.
- **Trade-off:** a file locked by another program, or an online-only file while offline, reaches Problems after about 30 minutes and needs **Retry**.
- **Rejected:** a Problem on the first failure (a passing lock would fill the card); keeping the count in the database (a new column for a rare case).

**163. The first check counts unreadable files too** (8 Dec 2026; the user said to do both fixes). The rule is in `docs/plan/13-uploading.md`, *A file that can't be read*.
- **Why:** after **Retry**, a file that still couldn't be opened waited unchecked with no message, and 200 such files filled every pass of the first check.
- **Changed from #162:** when 500 files are already being counted, a new one leaves its folder for that run instead of pushing another out, so counts aren't lost to churn.
- **Not copied to the first check:** the limit of 5 failures per folder, which would delay the files behind them.

**164. The tests can run several files at once** (8 Dec 2026; the user asked). `python tools/run_tests.py`, with `--slow` for the full suite.
- **Measured on this computer** (12 logical processors, 8 at once): quick tests 279 s to 45 to 65 s; the full suite about 15 minutes to under 8. Same tests, same results, over six quick runs and one full run.
- **One real wait trimmed:** stopping a dashboard took up to half a second. The tests shorten it (`server.POLL_S`); the app is unchanged.
- **Limit:** the full run can't be shorter than the footprint test, which took 465 s with the others running.
- **`CLAUDE.md`'s Testing section now names the runner** (the user agreed). The plain `unittest` command still works.
- **Not changed:** GitHub still runs the tests one at a time, since the runner has only been tried on this Windows computer.
- **Rejected:** a third-party runner (standard library only); shortening the soak or footprint tests (their length is the point); skipping work in the simulated Drive sync.

**165. GitHub uses the parallel runner, with one macOS job** (8 Dec 2026; the user agreed). This replaces the last point of #164 about GitHub.
- **Why:** a run took about 15 minutes, with macOS jobs waiting for a machine.
- **First result:** Linux halved to about 35 s, but Windows stayed at 5 to 6 minutes, so each job now lists the time per test file.
- **Windows uses the runner's own temporary folder (`D:`).** Every file had been slow there. In one run the test step fell from about 5 minutes to 47 s (Python 3.10) and 125 s (3.14).
- **macOS runs Python 3.14 only.** Windows and Linux still test 3.10, so a fault special to macOS with 3.10 would be missed.
- **Rejected:** skipping runs when only documents change, since some tests read the documents and the mockup.

**166. Step 9d-4 in four parts, and its choices** (8 Dec 2026; the user took recommendations 1, 2, 4 and 5 and asked for a file picker instead of 3).
- **Parts, with a review stop after each:** a) *seen by another computer*; b) the step 7 import; c) the Known drives card; d) restore from a backup.
- **1. Seen by another computer** waits up to 10 minutes, then fails only if another computer is running and has not seen this one; with none running it warns. Why: a rebuilt computer whose partner is off or gone could never finish step 3.
- **2. No Bring over list and no Use these settings?** (changed the same day: the user asked why computers would differ). Shared settings and Review decisions are meant to be the same everywhere, and the running app already takes them from the shared folder, so a choice would have no effect. Step 7 says so instead. The unused preview and part choices in `transfer.py` go in part b.
- **3. Choose another…** stays and opens the computer's own file window (part b). A file chosen outside `FlickrSync/export` is never deleted, as with `--import <file>`. **Rejected:** removing the button.
- **4. Restore from a backup** is in step 7, only before **Start upload now**, after 24 hours of silence from the old computer and a confirmation. It keeps this computer's Google Drive location, key and login, and removes the heartbeat this install wrote.
- **5. Dismiss** on a known drive is remembered on this computer only, at most 200, oldest dropped.

**167. Step 7 reads the library by itself, with no package import** (8 Dec 2026; the user's "go", then "drop it").
- **Why:** the app already takes the newest list in the shared folder, or reads Flickr, as soon as the account is connected, so #166's choices between them would have had no effect.
- **No package box and no file window** (replaces #166's part 3). Any computer that has read the library saves the list to the shared folder, so the box would rarely have appeared. The wording that pointed at step 7 (the Settings tab and step 10's note) changes to match.
- **Kept:** creating a package on Settings and `run.py --import`. Whether to remove them is a separate question.
- **Built:** `catalog.db` remembers where its list first came from, so step 7 can say it; the unused settings preview and part choices are out of `transfer.py`.
- **Rejected:** holding the automatic read until the user chooses; offering a package while the read runs.

**168. Faster code reviews** (8 Dec 2026; the user: "please do all four").
- **Why:** the reviewer can't run git, so it read every changed file whole to find the change.
- **A review pack** (`tools/review_pack.py`): the diff, each changed Python function in full, the changed plan text and decisions, and where changed names are used elsewhere. For 9d-4a and b it is about 100 KB, against about 300 KB of changed files.
- **Skipped:** what tests already enforce (the Flickr method names, the design rules, the document checks, the size budgets).
- **Depth follows risk:** full for uploading, matching, claims, sharing, storage and the server; light for screens, wording and tools.
- **Two reviewers at once** from 500 changed lines of code and tests, split by what they check. It finishes sooner and costs more.

**169. "Seen by another computer" only settles on fresh readings, and a failure stays** (8 Dec 2026; code review of 9d-4, the user said "fix").
- **Judged as of the last heartbeat read,** so a sleep or a stopped Drive can't turn the wait into a warning.
- **After a failure,** only the answer or a new **Test access** changes it. Before, shutting the other computer turned it into a warning and uploads were no longer held, with sync never proven.
- **A button pressed while the result is being worked out wins** (a short lock around replacing the result).

**170. The four nearly full documents are split** (8 Dec 2026; the user asked, all being at 90% of their limit or more). Text is moved, not rewritten.
- **Plan:** regular sharing, the new-computer package and the shared snapshot are in `plan/04b-sharing-between-computers.md`.
- **Mockup notes:** states not drawn are in `mockup/STATES.md`.
- **`CLAUDE.md`:** install, versions, technical constraints and testing are in `docs/ENGINEERING.md`, imported with `@`, so they still load in every session. The safety rules stay where they were.
- **Spec for other apps:** sections 11 to 13 are in `FOR-OTHER-APPS-LOCAL.md` (also under `spec/v1/`). The code that copies it to the shared folder joins the two back into the same document, so the spec version stays (nothing calls that code yet; see `KNOWN-ISSUES.md`).

**171. The Known drives card lists unplugged drives too** (8 Dec 2026; the user's choice).
- Plugged-in drives come first, with **Add**. The others say "Offered when the drive is connected". A folder gone from a connected drive says "Folder not found on this drive". Every row has **Dismiss**, and a pill after the folder and drive name: **Connected** (green) or **Disconnected** (amber), the existing pill.
- **Why:** the user can see what the other computers know without plugging each drive in. **Rejected:** listing only plugged-in drives, as the plan said.
- **Built (9d-4c):** `suggestions.py`. The card is an ordinary card with a bordered list, and the mockup changed to match (its tinted rows and blue edge weren't in `DESIGN.md`). A folder's first scan uses another computer's file list of the drive. Removing a folder now takes it out of this computer's shared list, which never happened before.

**172. Fixes from the code review of 9d-4c** (8 Dec 2026; the user said "fix").
- A folder's place on its drive is noted, so a new drive letter doesn't offer it again, and removing one doesn't remove another with a similar path.
- Files taken from another computer's list wait for the first scan before matching, only files this computer would upload are taken, and a folder holding no photos, videos or subfolders takes none.
- A locked shared file is read again, writes to our drive list are locked, macOS lists local volumes only, and the **Row note** is in the design system.
- **Not done:** making folders follow their drive (its own step; `KNOWN-ISSUES.md`).

**173. Restore from a backup in Setup step 7: the gaps filled** (8 Dec 2026; the user's "go").
- **Folders added before restoring are replaced,** and the confirmation says how many.
- **A forgotten computer comes back** when it is restored, since it is in use again.
- **The temporary install is tidied away:** its heartbeat, drive list and indexes, claims, Drive copies and local backups (which hold the login, and nothing would ever remove them). Its upload history and Review choices stay.
- **Start upload now is still needed.** Without this the restored database's uploads would have counted as a press.
- **Downloaded and checked before the restart,** and a heartbeat that can't be read counts as just seen.
- **Also:** the banner after a restore you asked for no longer calls the replaced files "damaged".
- **From the code review:** a slow download made the next start ignore the request; an install that had switched accounts was offered the box, which would have removed its real backups; and the page never reloaded. All fixed, and a failure at the restart now shows in step 7.

**174. `--add-folder` and `--drive-location` built** (8 Dec 2026; the user's "go").
- **No `FlickrSync` folder at the location: refused unless `--create`,** so a second computer can't make a second one before it has synced.
- **`--tags` added,** with `--once` only: uploads could otherwise start before tags are added, and FlickrSync never edits what is on Flickr.
- **The commands work on every system.** They run only while FlickrSync is closed and use the dashboard's own code.
- **A location that holds FlickrSync's data folder** (a home folder, say) is now refused, in the dashboard too: it was accepted, and FlickrSync would not have started again.
- **Dashboard wording naming the commands** (drawn on the *Linux with no screen* board, approved and built): on the Folders tab, Setup steps 1 and 3 and Settings, with **Browse…** off. Once a location is saved, step 3 shows the Settings wording (*To change it…*) without `--create`.
- **Folders inside FlickrSync's code or data folder are refused,** as the plan already said (it wasn't enforced).

**175. Fixes from the code review of #174** (8 Dec 2026; the user said "fix").
- **`--create` is refused on a computer set to *Adding another computer*,** and moving the location warns that other computers must use the same folder. A computer where neither was ever chosen can still create.
- **`--drive-location` can repair a bad saved location:** the databases are checked against the new one.
- **With no screen, step 3's second instruction names the command,** and Settings takes the no-screen answer with its own page, so **Browse…** is never briefly offered.
- **A folder name that isn't valid UTF-8 is refused in words,** and the own-folder rules compare folders, not text (capitals on macOS and Windows).

**176. Lessons condensed; two became testing rules** (8 Dec 2026; the user said "go"). `docs/lessons.md` was nearly at its 6 KB limit, so similar bullets are merged and three that need no reminder are dropped. The lessons about tests that can't fail and about checking GitHub after a push are now rules in `docs/ENGINEERING.md` (*Testing*), which loads every session; nothing told a session to read the lessons file.

**177. The GitHub run is checked at the start of the next session** (9 Dec 2026; the user, after noticing that "commit and push" waited about 5 minutes for the run). A push is reported as soon as it succeeds. The run of the last push is checked first thing in the next session, as `docs/STATUS.md` already says. The cost is that a failure on another system is noticed a session later. This changes the second rule added in #176.

**178. 9e is built in two parts; 9e-1 is the pairing, `status` and file lookup** (9 Dec 2026; the user said "go" to the proposal). 9e-1: `flickrsync/localapi.py` on top of `cedarwoodcommon.localapi`, `/api/v1/pair`, `/api/v1/pair/<id>`, `/api/v1/status`, `/api/v1/files/lookup`, and the pairing card in Settings (**Allow**, **Check only**, **Deny**, the paired apps and **Revoke**), as drawn in the mockup. 9e-2 is upload requests, cancel, the change feed, *Requested by other apps*, **checking files FlickrSync has never seen** (with the `LookupCache` and its cost in the rate limit), and copying the spec into `shared/`.
- **Own checks on `/api/v1/`:** the app's client header and a bearer token, never the dashboard's header; the dashboard's own routes still need the dashboard header, so a token opens nothing else (tested). Headers are checked before the body is read. The body limit is 4 MB (5,000 requested files with long paths); the dashboard's stays 1 MB.
- **Known files only, for now:** a file is answered from `state.db` when its folder is on that volume and its size and modified time match the record; anything else is `unknown` / `not_checked` (spec 12.4 allows it), also with `check_unknown`. Nothing is read from the file and nothing is queued.
- **Three mappings the spec doesn't spell out:** a file the user's "photos or videos" setting holds back is told as `skipped` / `unsupported_format`; a Problem file as `unknown` / `unreadable`; while the library is still being read the state is `recovering`. `progress` of an uploading file is left out until FlickrSync has per-file progress. Say if any should change (a new reason value would be a spec minor version).
- **`api_apps` is made when first used** (`CREATE TABLE IF NOT EXISTS`, as the common package does), so there is no state-format change and no migration yet; the size and limit were already in the plan's *Storage* table (under 1 KB, 20 apps).
- **Limits:** 10 calls a second per app and endpoint (burst 20), a pairing poll 1 every 2 seconds (burst 3), 2 lookups at a time, 5 pairing requests waiting.
- **A pairing request shows when Settings reloads** (about every 20 seconds while the tab is open and nothing is being edited). Nothing outside Settings shows it. A header notice would be a design change: raise it if wanted.

**179. Fixes from the code review of 9e-1** (9 Dec 2026; the user said "fix").
- **`by` is given only when FlickrSync uploaded the file** (or another computer did, and it is known by name), not for an item that was already on Flickr.
- **The token is checked before the body is read,** and a pairing request may be at most 4 KB (the rest 4 MB), so a caller with no token can't make FlickrSync read megabytes. A too-large body that isn't a lookup says `bad_request`, not `too_many_files`.
- **A body nested thousands deep is a 400,** not a crash. **Allow with 20 apps already paired** tells the user to revoke one, and the request stays waiting.
- **`api_apps` is made once at start,** not on every call. The 404 and 405 answers use the codes `not_found` and `bad_request`, which the spec's table doesn't list; they are for calls the spec doesn't have, so no app depends on them.
- **Accepted as the design, not changed:** the app name in a pairing request is the app's own word, so another program on this computer can fill the 5 waiting slots or reuse a name; you decide on the card, which shows the name. Matching is case-sensitive (a different-case path is answered `unknown`, the safe side), and a folder whose name starts with `..` is always `unknown` (both in `docs/KNOWN-ISSUES.md`). A file still waiting to be checked is told as `queued`.
- The information notice (`.banner.info`) uses the Style guide's colours: `--tint`, `--info` for the edge and the text.

**180. 9e-2 is built in two parts; 9e-2a is upload requests** (9 Dec 2026; the user said "go" to the proposal). **9e-2a:** `POST /api/v1/uploads`, `GET` and `DELETE /api/v1/uploads/<id>`, and *Requested by other apps* on the Folders tab. **9e-2b** (next): the change feed, checking files FlickrSync has never seen (with the `LookupCache`), and copying the spec into `shared/`.
- **Where requested files live (refines the proposal's "one hidden row per app"):** a requested file is an ordinary `files` row in a hidden `MODE.REQUESTED` folder, **one per drive, rooted at the drive** (`folders.path` is unique, and the spec's paths are from the volume root). So duplicates, claims, Review, privacy, tags, the budget, restarts and an unplugged drive all work as for any file, with no second pipeline. The cost is that every place that lists `folders` had to leave this kind out: the scan jobs (it would list the whole drive), the known-drives list and drive file lists (nothing about a requested file is shared), the Folders tab, the folder counts in Setup and takeover, local-app moves and deletes, the nesting check (a folder can be added inside it), and the full rescan after a restore. A test checks each.
- **Format 8 (forward migration, backup first):** `api_requests` and `api_request_files`, with their size, limit and clean-up in *Storage*. A request's rows go 7 days after it finishes; a requested file's row a year after it finished.
- **Size and time come from the file,** not the call (spec: optional). A file the user never gave FlickrSync is only `stat`ed.
- **Spec v1.9 (additive):** rejected reasons `in_review` and `skipped` (with `why`), the state reason `cancelled`, `DELETE`'s answer, `too_many_waiting`, and at most 10 confirmed-deleted files per call (each is read once to fingerprint it, in the call; changed from 50 by #181).
- **Cancel** takes off only files in the hidden folder that are waiting, queued or waiting for a claim. It never touches a file in a folder the user watches, and revoking an app cancels its waiting files. The server gained a `DELETE` for `/api/v1/` only; the dashboard still refuses it.
- **Not done, by choice:** the files' `progress` on an uploading request; moves and deletes by the local app don't follow a requested file (it becomes a Problem if it moved).

**181. Fixes from the code review of 9e-2a** (9 Dec 2026; the user said "fix").
- **The drive root:** adding it as a watched folder after a request now turns the hidden folder into that folder and keeps its files (it was an uncaught database error). A drive that takes over another's letter takes over its hidden row.
- **A file that leaves the index by any route** (vanished, retired by a move, a folder removed) is let go by its request through a trigger on `files`; its number could otherwise be reused, and the request would report another file's state and link. The Folders tab counts it as "no longer listed".
- **A path piece such as `C:` or `a.jpg:stream`** is refused on Windows (it could lead off the drive), and the joined path must stay under the drive's root.
- **The hidden folder and drives:** it is counted offline while its drive isn't there and files wait (the drive isn't asked when nothing waits); it no longer makes a drive "ours" for the other apps' exchange.
- **`even_if_deleted`:** the file is checked to still be skipped-as-deleted before the choice is shared; at most **10** per call (was 50); the module's wording no longer says a request never skips a check. **Trust decision, kept:** an app's word that the user confirmed is enough for the spec's one exception, because the user chose the file in that app, and it is limited to a file FlickrSync already records as deleted.
- **A call that accepts nothing keeps no record** (`request_id` is `null`), so an app can't fill the table. A request is forgotten 7 days after nothing of it is waiting, checking or uploading, and in any case after 90 days. The Folders tab uses two queries, and a request's shared folder is stored when it is accepted.
- **A changed file that a watched folder already records** is left to that folder (rejected `queued`) instead of getting a second row.
- **Tests:** my first "nothing lists the drive" test never ran a scan (the stopped test engine ended it); it now checks a watched folder was scanned. New tests for each place that leaves the hidden folder out, the drive root, a reused letter, a vanished file, the offline state, the gate's 429, the dashboard's cancel route, `DELETE` on a dashboard path, and the failed-confirmation paths.

**182. 9e-2b: the change feed is in memory, and a lookup of a never-seen file uses no network** (9 Dec 2026; the user chose both after the pros and cons).
- **Change feed in memory:** a ring of at most 100,000 entries, one per file, held 7 days; a restart resets every app (spec `reset`), and the cursor carries a start-up marker so an old cursor can never return wrong changes. Rejected for now: a pruned table in `state.db` (a format 9 migration, a write per change). It is in `docs/NEXT-VERSION.md` for if a real app hits resets often.
- **Lookups of unknown files are read-only and make no network request:** the file's size, time and headers and the records already in `state.db`; a file they can't settle is `unknown` / `possible_match` with the candidates (not in Review). Rejected for now: a capped, cached `HEAD` for candidate sizes (slower lookups, load on Flickr's photo server, a write to `head_sizes`); also in `NEXT-VERSION.md`.
- **Spec v1.10** (additive, `v` stays 1): `possible_match` as an `unknown` reason, at most 1,000 changes per call with `more`, and a cursor also ends at a restart. The shared copy of the spec is wired to start-up (`otherapps.publish_spec` existed but nothing called it). It is the whole spec, which is not data from the local exchange.

**183. 9e-2b as built** (9 Dec 2026; the plan and the two choices are #182).
- **One place sees every file change:** twenty places write `files`, so a hook at "where the engine records a state" (what #182's plan said) does not exist. `Database` puts two **temporary triggers** on each connection (insert; update of `status`, `reason`, `flickr_id`) that call one function; they are never stored, so no migration, and no other program, backup or older version can meet them. A change inside a transaction is told after the commit and a rollback forgets it. Nothing is told until an app first asks for the feed.
- **Lookups of unknown files:** `Matcher.classify` is the matcher's own decision (`_decide`) with no network, no local-twin search and no writes, so the rules are written once. It uses a fingerprint another app already worked out (same size and time) and **never hashes a file's contents** (spec wording changed to say so). A removable drive none of our folders is on is not read (`not_checked`). 200 misses a call, 50 a second for everyone, a cache hit or a known file costs nothing.
- **At most 3 change-feed calls wait at once** (a fourth gets 429): each holds one of the server's 8 connections for up to 30 seconds.
- **The spec copy** is written at start-up and when the Google Drive location changes (`_publish_spec`); a failure only logs.

**184. Fixes from the code review of 9e-2b** (9 Dec 2026; the user said "fix A").
- **The newest spec version writes the shared copy.** Every computer shares `shared/FOR-OTHER-APPS.md`, so each used to overwrite the other's at every start. Now a computer writes it only when its own spec version is newer than the one there (`otherapps.spec_version`); the same version is never written again. This is **an exception to safety rule 9** ("each computer writes only its own files") and to #182's "this computer's own file": the one shared file written by every computer. Rule 9's text in `CLAUDE.md` is not changed here; the user is asked to confirm.
- **A change is shown 0.2 s after it was noted** (a write outside a transaction is told while it is still being committed; an app that read the file then would keep the old state for good). A transaction of more than 100,000 changed files makes every cursor reset. A change another app alone may see no longer ends a wait. Recording is switched on inside the lock.
- **The drive rule asks about the drive** (`Services.drive_is_up`: a removable drive is read only while one of our folders on it is there now). It had been asked with `_app_allowed`, which is about a folder inside ours, so a drive holding only a subfolder was never read.
- **Lookups:** only a file that is really read uses the 50 a second; a call reads for at most 5 s; the fingerprint files are let go after the call (Windows cannot replace an open file). Kept, and written in the plan and spec: no hashing means a renamed copy can be `not_on_flickr`; the cache key is the app's own size and time; changes for an unplugged drive are not replayed.
- **Not done, by choice:** the full list of newer changes is still built for each page (at most 100,000 entries).

**185. 9f part 1: HTTP end-to-end test** (9 Dec 2026; "go"). `tests/test_e2e_http.py` runs one computer (real engine, dashboard, local API, fake Flickr) and does everything over HTTP: a folder added and uploaded once, an app paired, lookup, an upload request, and the closed doors. No app bug found; it fails when the header check is turned round. A flaky `test_backuptab` test is in `KNOWN-ISSUES.md`.

**186. Overview paths in Inter** (9 Dec 2026; 9f screen check). The mockup draws Overview paths in Inter; the built page used mono. Overview only now (`.ptext`; `DESIGN.md` Type and rules updated); other screens are checked one at a time.

**187. Notes on recent uploads** (9 Dec 2026; the user said "add both"). Recent uploads show the path on its own line below the name, and a note beside the name: `converted to JPEG` for `.heic`/`.heif` (HEIC is always converted, so the name says it) and `Live Photo clip` for a `.mov` with a still of the same name in the same folder (a guess; a plain video sharing a photo's name is wrongly labelled). Worked out in `views.py` when the list is read; nothing stored.
