# Decision log, 126 to 137 (steps 9c-3 to 9d-2, finished)

Moved from `docs/DECISIONS.md` to keep it under its size limit. Newer decisions are in `docs/DECISIONS.md`.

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
