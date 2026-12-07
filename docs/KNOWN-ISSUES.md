# Known issues, gaps and limits

Moved from the old `STATUS.md` on 5 Dec 2026. Update this file when one is fixed or a new one is found.

## Known gaps in finished work
- **A rewire during a long upload could upload it twice** (found in review, 7 Dec; not reproduced). Changing the Google Drive location, the key or the login builds a new uploader that doesn't know what the old one is sending, so the recovery job can take that file for an interrupted one and queue it again once its wait has passed. To fix before step 10.
- **IPTC keywords (decision #89):** keywords that are a `People|` branch or match a person's name in the XMP are blanked. Still not covered: a person named only in IPTC with no XMP people data, a PNG's `Raw profile type iptc` text, a dropped (unparseable) XMP's names, and data after the image end.
- **Flickr code 9, *duplicate detected* (decision #88, #95):** it is a Problem for now. It carries the existing item's ID, so it may be better treated as "already on Flickr"; that needs one read-only check on the real service, which is part of the real-service check pass before step 9.


## Environment and test gaps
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

