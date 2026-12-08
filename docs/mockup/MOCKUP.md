# Dashboard mockup

Live canvas, ten artboards (the Style guide is one), private to you (open it while signed in to Claude): https://claude.ai/artifact/KaQJakKfK2kR4XeTwUF3z3

An older public copy at https://claude.ai/artifact/Dcp9E4kurLQu9BnDsjqbWU is no longer updated.

All numbers, filenames and folders in the mockup are **sample data**.

## Screens

| File | Screen | Shows |
|---|---|---|
| `Main.dc.html` | Overview | Status bar, library index strip, six totals, now uploading, **estimated time to finish**, a one-line **folders summary** linking to Folders, Computers card, recent uploads, problems, activity |
| `ComputersTable.dc.html` | Overview, 5+ computers | Compact table version of the Computers card: per-computer allowance (fair share + pooled spare), asleep and inactive computers |
| `PausedSync.dc.html` | Overview, paused: files not arriving (decision #161) | The amber status pill **Paused: waiting for LAPTOP's files** and the banner under the tab bar, shown when another computer's uploads are on Flickr but its shared files aren't arriving. No new colour or component |
| `StyleGuide.dc.html` | Style guide | The tokens and components every screen is built from, drawn from `docs/DESIGN.md` (decision #116): colours, type, buttons and chips, pills, tags and notices, tiles, lists, progress, text box, table, shape and space. Light theme only. |
| `Folders.dc.html` | Folders | **Known drives from your other computers** (Add / Dismiss), Add-a-folder card (the built page now has this look, decision #114: a "Folders" page title outside the cards, an "Add a folder or drive" card with a Watch / Upload once toggle, and Watched and Upload once cards with bordered rows; with Upload once chosen the tags box shows under the Browse note and Add folder moves below it; the built page has no Known drives card or Full rescan yet) (**Browse…** only, no path box: the computer's own folder window, the chosen path shown as plain text, then Watch / Upload once; without `python3-tk` on Ubuntu/Debian a note with the fix replaces Browse). **Watched:** online/offline drives with counts. **Upload once:** progress, Completed with date, Waiting for Review, offline drive, **Rescan for new files**, **tags** with **Edit tags** (tags another computer added are green and bold, removed ones struck through, with a Got it button) (an optional tags box also appears in the Add-a-folder bar for Upload once, decision #112); **Requested by other apps** (requests with progress and Cancel the rest) |
| `Review.dc.html` | Review | Possible duplicates next to their Flickr candidates (the page shows each candidate's Flickr preview, or "No preview yet" until the library has been read again). Each file is one card in the Folders pattern (decision #116): the file name as the card title with its folder beside it, the reason as one grey line, then a bordered list whose first row is "Your file" (96 px preview, an "On this computer" pill) and whose other rows are the Flickr matches (96 px preview, "On Flickr" pill, **Open on Flickr** and **Same file, skip**); **Not a duplicate, upload it** is the one blue button at the bottom right. "Same file, skip" and "Mark all as already on Flickr" are plain buttons with a green tick. "Same file, skip" / "Not a duplicate, upload it", plus bulk actions |
| `Skipped.dc.html` | Skipped | Permanent skip log: reason filters with counts (incl. **Deleted on Flickr**), search, folder filter, CSV download; one File column (name, folder under it); View is a small button; Previous / Next only when there is more than one page; a disabled button is shown at half strength |
| `Backups.dc.html` | Backups | Backup status, schedule, retention, `state.db`/`catalog.db` size by table, weekly Google Drive copy, backup list with Restore… (asks in the page, then FlickrSync restarts itself), table sizes marked "about", **Google Drive space** (storage bar, FlickrSync use per folder, Getting low warning), Recovery card |
| `Settings.dc.html` (built in 9c-3; differences: a last card with **Discard changes** and **Save settings** instead of Cancel and Save (it scrolls with the page; an **Unsaved changes** pill shows beside the title; the Google Drive location confirmation is a notice in the Drive card), *Uncertain matches* as two choices, the account shown by its Flickr ID, no OS preview tabs, *Shared automatically* folded, no pairing card yet; a **Restart or quit** card at the top of the right-hand column, above Safety guarantees (Restart FlickrSync; Quit FlickrSync, which asks first); the save controls are a card titled **Save settings**; there is no general tags setting, decision #112) | Settings | Flickr account (no key fields; those are on Setup), new-upload options incl. **Uploads at the same time** (Automatic up to 4, or 1–4), scanning incl. external drives, **Shared / This computer** tags on every setting, multiple computers with the Google Drive location and its FlickrSync subfolders and a **Shared automatically** table, **Your other photo apps** card (Flickr Organizer and the local photo app, pairing request, paired apps with permissions), **Remove people tags from uploads**, **Prepare a new computer** (one-time package, deleted after import), link to Backups, **Startup** (Windows/macOS/Linux; "starts at your next sign-in" note, status "On · from your next sign-in"), safety guarantees |
| `SetupFirst.dc.html` | Setup · first computer | Path switch (two chips; the header's Scan now is at half strength until setup is done), "What you need" panel, 11 steps: Python (with install steps), HEIC support (own environment), **create** the Drive folders (**Browse…**, path, **Create folders**, **Test access**; tick box under instruction 3; results titled *Offline settings* and so on), **create** the Flickr app, connect, name, **read the whole library** (in progress), folders, start at login, final check, with a note that the one-time new-computer package is created on Settings; step 11 **Start uploading** with **Start upload now** (both paths; disabled until the required steps pass; once pressed, Done with the date and time and no button). When only the press is left, the status bar says **Ready: press Start upload now on Setup** (decision #143) |
| `Setup.dc.html` | Setup · adding another computer | Same structure: **choose** existing Drive folders with the cross-computer echo, **copy** the key and secret from Flickr, **the library list** taken from the shared folder by itself, restore from a backup, known-drive suggestions |

## Design notes

- **Type:** Inter for body text, Space Grotesk for headings and numbers, JetBrains Mono for commands and paths.
- **Buttons:** white buttons have a `#C3CAD5` edge and a hairline shadow (decision #113); blue buttons have white text.
- **Colours:** background `#F6F7F9`; cards white with a `#E3E6EB` border and 12 px radius; text `#14171C`; muted text `#4A5260` / `#5B6472`; accent blue `#1F5BD8`.
- **Status colours:** green `#16603C` on `#E7F5EE` (good), amber `#7A4A00` on `#FFF4E0` (attention), red `#B42318` / `#8A1C12` on `#FDECEA` (problem), purple `#4A2A93` on `#F1ECFC` (review).
- **Layout:**
  - Max content width 1280 px. Grids use `auto-fit` columns so they work on a phone.
  - Wide tables scroll sideways inside their card.
  - Touch targets are at least 44 px.
- **Tabs:** Overview · Folders · Review (count) · Skipped · Backups · Settings · Setup (progress, e.g. 7/11).

## About the files

The `.dc.html` files are the sources of Claude's design canvas. They need the canvas runtime, so opening them straight in a browser won't render them properly. To edit or re-create the mockup, give them to Claude and ask for a design canvas built from them. `canvas.json` holds the artboard layout.

When building the real dashboard (`flickrsync/dashboard.html` and `flickrsync/ui/`), treat these as the visual spec. The real page is plain HTML/CSS/JS that polls the local API, not canvas markup. It must work offline on localhost, so bundle the fonts or fall back to `system-ui` instead of loading Google Fonts.

**Built dashboard compared with the mockup (decision #116).** The built Overview does not draw the mockup's *Now uploading* card, the estimate card's stat tiles and per-day strip, or the progress bars on the Computers rows: they need data the app does not produce yet, and are planned later as a feature. Settings keeps stacked fields (the mockup puts three across) and has no "Connected as" initials block or file-tree box for the Google Drive folder. Every choice in Settings is a pull-down menu, as in the mockup.

**Built (decisions #151 to #154):** **Your other computers**, **Forgotten computers** and the Flickr step wording (5c, 5f, 5g, 5h, 7c, 7e, 7f). Not drawn on the boards: the whole section is hidden with no other computers; the account column can also say *A different account* (seen in the last 30 days) or *Not connected yet*; and with the shared folder unreachable the buttons are off and a line says why. When only some computers are on the approved account, the step 5 refusal starts *Not all your computers are on this account.*

**Setup step 10's results (decision #158):** both Setup boards show what follows the check results after a run: a line saying the dry run is a sample (**A sample of 5 of 1,240 files waiting.** See the Folders, Review and Skipped tabs for the rest.), then the five files and what would happen to each. With five or fewer waiting the line reads **All 3 files waiting.** (**The only file waiting.** for one); with none waiting, **A sample of 5 files already handled.**

**Folder picker with no screen (Linux, decision #129):** Setup step 1 and the Folders tab's note say there is no screen to show the folder window on, with no command to run and no Check again button. The boards show the `python3-tk` case only.

**Setup step 3 on Linux (decision #130):** its own instructions (a sync tool the user provides), the box reads "The shared folder is kept on this computer", and the folder list says "kept on this computer". The boards show the Windows wording only.

**Setup step 7 states not drawn (decision #167):** the board shows the usual case, the list taken from the shared folder. With no list there, the card shows the library read and its progress bar as on the first-computer board, then **214,382 items listed, read from Flickr.** After `run.py --import` it says **from LAPTOP's new-computer package**. With no name known it says **another computer's** list; a list made before this was remembered says only how many items.

**Setup step 3 states not drawn (decision #137):** a **Change the Google Drive location?** notice (**Change location** / **Back**) when a different folder is chosen over a saved one, and "should be available offline" in the folder list until the box is ticked.
