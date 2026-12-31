# Drive fixes trial: your steps (item 2, decision #242)

Follow these as written. If a step has to change, this file is changed first and you are told what changed.

**Where you are (18 Dec 2026):** agreed; nothing run yet. Next is section A. The real trial of item 7 (an interrupted upload, #244) is not here: it waits until after version 1 (`NEXT-VERSION.md`, decision #247).

**Words used:** *PC 1* is your first computer (ID `b9bba3`). The test folder is `FlickrSyncDriveTest` on the external drive (`J:` on PC 1, `E:` on PC 2; if Windows gives another letter, use that).

**Rule for every section:** at each **STOP**, do what it says, then wait for my reply before the next step.

**What I read myself:** the status bar, the **Folders** rows and **Review** from the running app on PC 1, and the log. So most STOPs only ask you to say "done". You paste only what only you see: Windows messages, Flickr pages, file names, what a button said.

**Stop for any of these:** a file uploaded twice, a public photo, a person's name or a computer name in a tag, a count that differs from what's written, or a folder stuck on **Scanning**. Press **Pause uploads** and tell me what the screen shows.

## A. Where the drive is, and restart

1. Tell me which computer the drive is plugged into and its letter. If it is on PC 2: on PC 2 press **Settings → Quit** (FlickrSync closes), then **Safely remove hardware**.
   **STOP:** say where the drive is. If Windows says the drive is in use, paste the message text.
2. Plug the drive into PC 1.
3. On PC 1 open **Settings → Restart**.
   The pause is kept over a restart (from 1.0.1). If uploads aren't paused when the dashboard is back, press **Pause uploads** (next step).
4. Press **Pause uploads**.
   **STOP:** say "done". I read the status bar; it should say **Paused**.
5. Look at the `FlickrSyncDriveTest` row on **Folders**.
   **STOP:** say "done". I read the row; it should be **Completed**, not **Offline** or **Scanning**.

## B. A drive that goes and comes back

1. Copy 2 photos that are **not** on Flickr into `J:\FlickrSyncDriveTest`. Wait 3 minutes.
   **STOP:** paste the 2 file names.
2. Still paused, press **Rescan for new files** on the folder's row.
   **STOP:** say "done". I read the row; it should show 2 waiting, 0 uploaded.
3. Use Windows **Safely remove hardware** and unplug the drive. Wait one minute.
   **STOP:** say "done". I read the row; it should say **Offline** and *Drive not connected · 2 files waiting*.
4. While it says **Offline**, press **Rescan for new files**.
   **STOP:** paste what the screen shows right after you press it (any message at all), and say whether the button let you press it.
5. Plug the drive into the same port. Wait one minute.
   **STOP:** say "done". I read the row; it should no longer say **Offline**, still 2 waiting, nothing uploaded.
6. Unplug the drive again. Wait one minute, then plug it into a different USB port.
   **STOP:** paste the drive letter Windows gave it.
7. If the letter is still `J:`: right-click Start, open **Disk Management**, right-click the drive's volume, **Change Drive Letter and Paths…**, change it to `K:`. Wait one minute.
   **STOP:** say "done". I read the row. It should follow the drive to the new letter and say *Moved from J: to K:*, its files and history carried over, 2 waiting.
8. Press **Got it** on the *Moved from…* note.
   **STOP:** say "done". I read the row; the note should be gone.
9. Press **Full rescan**. Wait until the counts stop changing for one minute.
   **STOP:** say "done". I read the row; it should show the same files as before and nothing newly uploaded.

## C. The two files upload

**Quick:** the next step starts a timer. After **Resume uploads** the status bar waits about 10 minutes so computers don't upload twice, then the 2 files upload in a few minutes. There is nothing to do in that time; stay near the computer.

1. Press **Resume uploads**.
   **STOP:** say "done". I read the status bar and the row until **Completed**.
2. On Flickr, open the 2 new uploads.
   **STOP:** for each, paste the privacy setting, the full list of tags and the title. Expected: private, tags `drivetest` and `flickrsync:by=b9bba3`, no names.

## D. Finish

1. Tell me the results to write up. I add them to `STATUS.md` and `KNOWN-ISSUES.md`, and list the 2 test uploads for your cleanup.
