# Known issues, gaps and limits

Moved from the old `STATUS.md` on 5 Dec 2026. Update this file when one is fixed or a new one is found.

## Known gaps in finished work
- **200 or more unreadable files at the front of the first check stall it** (read in the code, 8 Dec). They are skipped one at a time but count towards the 200 files of one pass, so a pass made only of them reaches nothing else.
- **Retry on a file that still can't be opened hides it** (read in the code, 8 Dec). The first check leaves it waiting to be checked, so it doesn't come back to Problems. Nothing else is held up.
- **A file whose size and time can't be read after its claim** is tried every 5 minutes for ever, and keeps its claim, so no other computer takes it (read in the code, 8 Dec).
- **On Linux and macOS a stale mount** can leave the folder there while reads fail, so its files can become Problems (**Retry all** brings them back).
- **An interrupted upload waits for 30 minutes of continuous running.** The time is kept in memory, so a computer that never runs that long leaves the file *Uploading*. Nothing is uploaded twice.
- **IPTC keywords (decision #89):** keywords that are a `People|` branch or match a person's name in the XMP are blanked. Still not covered: a person named only in IPTC with no XMP people data, a PNG's `Raw profile type iptc` text, a dropped (unparseable) XMP's names, and data after the image end.
- **Flickr code 9, *duplicate detected* (decision #88, #95):** it is a Problem for now. It carries the existing item's ID, so it may be better treated as "already on Flickr"; that needs one read-only check on the real service, which is part of the real-service check pass before step 9.


## Claims between computers
Rebuilt in decisions #160 and #161. What is left:
- **A stopped Google Drive sync is noticed only after the other computer finishes an upload,** so a few files can be sent by both before the pause. *Safety net* lists them.
- **A computer that dies before its history syncs** can pause the other for 24 hours, unless it is forgotten in Settings.
- **Not yet seen with real Google Drive and two real computers.**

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

