## Folders and drives

- Add folders only with **Browse…** (there is no path text box; decision #105), which opens the computer's own folder window (on Windows, the same "Select Folder" window File Explorer uses; decision #104).
  - **How it works.** The button sends `POST /api/folders/browse` (the body is ignored) to the dashboard; **Check again** sends `POST /api/folders/picker-check`, and the dashboard's `app` section carries `picker` (true or false) so the page knows whether to show Browse or the note. The server starts a short-lived child process (`folderwindow.py`, run with `python -I` so it imports nothing from FlickrSync and reads no `PYTHON*` settings) that opens the system's folder dialog in front of the browser and prints the chosen path. If the child finds it can't use `tkinter` (exit code 2) the note is shown from then on; a dialog nobody answers is closed after 5 minutes and the page says it timed out (decision #106). A child process is used so the dialog's toolkit (`tkinter`, standard library) is never loaded into the main process (memory stays flat) and so the dialog always runs on its own main thread (required on macOS). Only one dialog at a time; it is closed after 5 minutes if nobody answers.
  - **It only selects.** The answer is the folder's path as text (or "cancelled"). The chosen path is shown as plain text; you still choose **Watch** or **Upload once** and press **Add folder**, and the usual checks apply (exists, is a folder, not inside the code or data folder, not already added). The dialog lists and changes nothing, and FlickrSync reads no folder contents for it. The dialog runs on the computer where FlickrSync runs, which is the only computer that can reach the dashboard.
  - **When it isn't available.** Browse is shown only if the picker check passes: `tkinter` can be imported and, on Linux, a screen is available (`DISPLAY` or `WAYLAND_DISPLAY`). Otherwise Browse is replaced by a note with the fix (`sudo apt install python3-tk`) and a **Check again** button; there is no path box to fall back on (decision #105). The result is cached for the session and re-run by Setup's **Check again**. On Ubuntu/Debian the fix is `sudo apt install python3-tk`; FlickrSync does **not** install it, because it is a system package and "Install for me" is limited to FlickrSync's own environment (safety rule 7).
- **With no screen, from a terminal** (decisions #130, #174; any system), while FlickrSync is closed: `python3 run.py --add-folder PATH [--once [--tags "a, b"]]`, with the same checks as the dashboard. `PATH` may be relative or start with `~`. The Folders tab, Setup and Settings name the command where there is no screen.
- Every 15 seconds the app checks which **drives** are reachable: one check per drive or volume, however many watched and upload-once folders are on it. Folders follow their drive's state, and folders on an unplugged drive aren't checked at all:
  - Unplugged → *Offline*, and its queue waits.
  - Plugged back in → rescanned within seconds.
  - **An upload-once folder with files waiting** is looked at about once a minute (decision #237): only whether its drive root answers, never the file list, and not at all when nothing waits, so an idle drive can sleep. It shows *Offline* within a minute of being unplugged, and when the drive is back it goes online, uploads resume, and a full read of the folder is queued. **Resume uploads** makes the same look at once. **Rescan for new files** stays pressable while the folder is *Offline*: it only checks the drive, and does the rescan if the drive is there. It is grey only while the folder is *Scanning*.
- **Quick rescan every 15 minutes:** only folders whose modification time changed since the last scan are listed again. New, deleted and renamed files change their folder's time, so they're found within 15 minutes.
- **Full rescan every 6 hours,** when a drive is plugged in, and with **Scan now.** This catches photos edited in place, which change the file's time but not the folder's.
- **FAT32 drives** don't update folder times reliably, so they always get full rescans. NTFS, exFAT, APFS, HFS+ and ext4 support quick rescans.
- **External hard drives are left to sleep.** After the scan on plug-in, drives the app detects as removable are rescanned only every 6 hours, so they can spin down. **Scan now** rescans them straight away. (Settings: "Rescan external drives every 6 hours / 15 minutes".)
- Every rescan only re-reads files whose size or date changed.
- A previously populated folder that looks empty is treated as unplugged, so its records are kept.
- Files modified in the last 2 minutes are skipped until the next scan, so partially copied files aren't uploaded.
- **Files that disappear** (deleted or moved by you or another app) leave the queue quietly. Moves published by your local photo app are applied without re-reading (see *Your local photo app*).
- Nested folders (one folder inside another, of either kind) are rejected.
- The same external drive can be plugged into any computer. Matching is by content and metadata, not by path or drive letter.
- **A folder follows its drive to a new letter or mount point** (decision #239, reversing #196; built 18 Dec 2026). An *Offline* folder whose volume ID is found on a connected drive under a different path gets its path rewritten (its files are stored relative to the folder), goes online and a full read is queued. If another folder already has the new path, nothing is rewritten and the row says so. The row shows *Moved from J: to K:* until **Got it** is pressed. The photos are never touched. Only a drive that has a letter is followed (not one mounted under a folder). The drive is found by its volume ID among the connected local drives, looked up once for each pass of the scan job and only while a folder is offline. *Footprint:* the "moved" note is one small value per moved folder in the `state` table (`moved:<folder>`), removed by **Got it**, after 7 days (housekeeping) or when the folder is removed; the time of the last look (one number per upload-once folder) and the refused path are kept in memory only.

**Two kinds of folder** (chosen when adding one; a folder can be switched between them later):

| | Watched | Upload once |
|---|---|---|
| Meant for | Folders that keep getting new photos: Pictures, phone backups, a camera import folder | Archives and old backups that won't change: scanned albums, an old phone's backup, a finished project |
| Scanning | Quick rescans every 15 minutes, full rescans every 6 hours and on plug-in | One full scan when added. No background rescans afterwards, so its drive can sleep and nothing is re-read |
| When files are added later | Found automatically | Found only when you click **Rescan for new files** |
| Status shown | Online / Scanning / Offline, file counts, last scan | Scanning → Uploading (with progress) → Waiting for Review (if any of its files are there) → **Completed** |

**Upload-once lifecycle:**
1. **Added:** one full scan, then its files join the normal upload queue with the same matching, claims and skip rules as everything else.
2. **Uploading:** a progress bar shows files checked out of the total, with counts uploaded / already on Flickr / skipped and a time estimate.
3. **Waiting for Review:** if any of its files are on the Review tab, it isn't complete until you decide on them.
4. **Completed:** once every file has a final outcome (uploaded, already on Flickr, skipped or decided in Review), the folder is marked **Completed** with the date, e.g. "Uploaded Nov 12, 2026". Files that failed with a Problem keep it at "Uploading" until they succeed or are skipped.
5. **Rescan for new files:**
   - A **quick rescan** of just that folder: only subfolders whose modification time changed since the last scan are listed again, so a 50,000-file archive with a few new files is rescanned in seconds. Only new or changed files are queued.
   - FAT32 drives get a full rescan, because they don't update folder times reliably. A **Full rescan** button next to it (decision #240; it was a link) also re-reads everything, for photos edited in place. The row's buttons sit in two rows of two (a lone Open Review takes the right column, next to Remove) (Rescan for new files, Full rescan; then Open Review when needed), and Remove stands alone at the far right of the row, as on the other cards.
   - When it finishes, the folder shows "last rescan Nov 18, 2026 (no new files)" or "(12 new files uploaded)". The original completion date is kept. The folder shows as Uploading again, without the date, while the new files are processed.
   - If the folder's drive isn't plugged in, the button is disabled with "plug in drive H: to rescan". A request made anyway is kept until a scan finishes, and is retried at the usual interval.
6. **Unplugged mid-upload:** an upload-once folder on a drive that's unplugged before it completes waits, like a watched folder, and carries on when the drive returns.

**Removing a folder** of either kind only stops FlickrSync from looking at it. Nothing on the computer or on Flickr is deleted, and its skip-log entries are kept.

