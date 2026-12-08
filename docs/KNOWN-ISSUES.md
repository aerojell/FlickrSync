# Known issues, gaps and limits

Moved from the old `STATUS.md` on 5 Dec 2026. Update this file when one is fixed or a new one is found.

## Known gaps in finished work
- **An interrupted upload waits for 30 minutes of continuous running.** The time is kept in memory, so a computer that never runs that long leaves the file *Uploading*. Nothing is uploaded twice.
- **IPTC keywords (decision #89):** keywords that are a `People|` branch or match a person's name in the XMP are blanked. Still not covered: a person named only in IPTC with no XMP people data, a PNG's `Raw profile type iptc` text, a dropped (unparseable) XMP's names, and data after the image end.
- **Flickr code 9, *duplicate detected* (decision #88, #95):** it is a Problem for now. It carries the existing item's ID, so it may be better treated as "already on Flickr"; that needs one read-only check on the real service, which is part of the real-service check pass before step 9.


## Claims between computers (redesign before uploading from two computers)
The fix is designed (decision #160) and not built.
- **A file can be left for no computer to upload** (reproduced, 7 Dec). A claim gets a new time when renewed after 5 hours or when its upload is retried, so two computers can each give way to the other. Also, "Claimed by" is final: if the winner never comes back, the file stays skipped. A temporary skip was tried and withdrawn (decision #157).
- **Upload anyway / Upload again skips the "already uploaded" checks** (confirmed in the code, 7 Dec). A copy that turns up on another computer more than 6 hours after the upload could be sent again.
- **A retried upload doesn't renew its claim in the shared folder** (found in review): its time is reset here only, so the others may take it over while this computer still means to send it.
- **A computer waking from a long sleep could start an upload before renewing its claim** (found in review), before it has seen what the others did meanwhile.
- **A winner that can't finish holds the file** (found in review): one that stops for good mid-upload leaves it "Uploaded by" that computer, and one blocked by a rejected login keeps claiming.
- **An interrupted *Upload again* can be taken as done** (read in the code, 7 Dec): recovery accepts the older copy on Flickr as proof.
- **Uploads don't pause for a stale shared folder** (read in the code, 7 Dec). The plan says they do when this computer's own write hasn't come back from Drive in 30 minutes; only a folder that can't be written pauses them. That test can't work (the local folder always holds our own write); decision #161 replaces it with one using the library list, not built yet.

## Environment and test gaps
- **`test_waiting_reading_failed_and_done` (`test_setupflickr.py`) failed once** (7 Dec: "failed" instead of "reading") and passed on the next four runs. Probably the running engine's library job getting in the way.
- **The slow soak test fails on Python 3.10 on Windows** (7 Dec; also without that day's changes; it passes on 3.14): one 1.3 MB allocation inside `pathlib`, which looks like an internal table growing once rather than a leak. To look at before a release. In this computer's Git Bash, `python` is 3.10; use `py -3.14`.
- **Node.js 26.13.1 is installed** (26 Nov, `winget install OpenJS.NodeJS.LTS`); it is at `C:\Program Files\nodejs\node.exe` and may not be on PATH in an old terminal. Use it to syntax-check the dashboard's script (`node --check` on the text between `<script>` and `</script>`; passed for 9b). It is not a browser: it can't show whether the page renders. Nothing in the app needs Node.
- **`dashboard.html` was checked by hand in a browser on 27 Nov** (9b: Overview, Folders, Skipped all worked). The 26 tests in `tests/test_views.py` cover the data and routes over real HTTP, not the page's JavaScript.
- **Never run on a real Python 3.10** (only 3.14.10). Source scans check the syntax and the standard-library names, but a real 3.10 run is still worth doing once.
- **Linux and macOS code is only tested with made-up system output.** WSL Debian here has no Python.
- **Slow tests** (soak, footprint, full-scale estimate timing; `FLICKRSYNC_SLOW_TESTS=1`): all 1,201 passed on 25 Nov (692 s) after step 8e, with the engine fully wired (run them again after the review fixes of decision #97, before a release). The footprint test reached 328.9 MB locally after 70 simulated days (limit 600) and 78.1 MB per computer in Google Drive (limit 250). Run them again after step 9, before a release.
- The 3 skipped tests here are the POSIX symlink test(s) and the slow timing test.


## Known limits (by design, for awareness)
- A damaged or unreadable JPEG, PNG or TIFF becomes a Problem instead of uploading, because the app can't tell whether it holds people data.
- A drive file that is unplugged when recovery finishes is scanned in full when it returns; the matcher covers files the ledger replay couldn't see.
- Google Drive's `G:` reports FAT32, so a watched folder inside it would always get full rescans.
- The Windows Drive-root search asks each drive letter D to Z for its label, which can wake a sleeping external drive. It runs only while the Setup tab asks for it.

