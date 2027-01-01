# Known issues, gaps and limits

Moved from the old `STATUS.md` on 5 Dec 2026. Update this file when one is fixed or a new one is found.

## Known gaps in finished work
- **Fixed in 1.0.1:** the 40-match cap (#295), the kept pause and retry limits (#273, #274), the bytes check (#277) and lost answers (#292, #293). Detail: `KNOWN-ISSUES-DETAIL.md`, *Fixed in 1.0.1*.
- **An installed `pillow` or `pillow-heif` is never upgraded (28 Dec, #291):** **Install for me** and `--install-heic` take the version current that day, and nothing updates it later, so a security fix doesn't reach an installed copy; Dependabot can't see either package. Found by reading `flickrsync/heicinstall.py`; no fix designed (safety rule 7 covers what the button runs).
- **Flickr gives no true original size,** so a name-only match is compared by picture (#228); measured on JPG, HEIC, PNG and TIFF (#231). Detail: `KNOWN-ISSUES-DETAIL.md`, *Picture check*.
- **A first scan got stuck (18 Dec, not explained):** a new folder said *Scanning* with 0 files for 12 minutes; **Restart** cleared it. Diagnostics added 18 Dec (#243): the log now says what is running; not fixed. Detail: `KNOWN-ISSUES-DETAIL.md`, *A first scan got stuck*.
- **An upload-once folder's drive is noticed missing, and back, only by a rescan (18 Dec):** after eject, **Offline** showed only once **Rescan for new files** was pressed; after plug-in it stayed **Offline** (retry every 6 h). **Fixed 18 Dec (#237, #239); real drive passed 19 Dec (#249).** Detail: `KNOWN-ISSUES-DETAIL.md`, *An upload-once folder's drive*.
- **A misleading *Finish about* date (18 Dec):** a computer that is mostly idle showed *Finish about Dec 21* for 2 files that uploaded in seconds. Detail: `KNOWN-ISSUES-DETAIL.md`, *A misleading Finish about date*. **Fixed (#302), next release.**
- **Two display slips after a Review decision (19 Dec):** `KNOWN-ISSUES-DETAIL.md`, *Display slips*. **Fixed (#302).**
- **Uploads stayed stopped after Flickr's upload limit.** Fixed (#305), next release.
- **A flaky test (9 Dec; another 24 Dec, fixed):** `KNOWN-ISSUES-DETAIL.md`, *A flaky test*.
- **Local API lookups (9e-1):** a path differing only in capitals, or a folder named from `..`, is answered `unknown` (safe). Detail: `KNOWN-ISSUES-DETAIL.md`, *Local API lookups*.
- **The Drive space check forgets the next copy's size,** so *Almost full* can be missed. Detail: `KNOWN-ISSUES-DETAIL.md`, *The Drive space check*.
- **With more than 500 unreadable files** a folder can go unchecked for about an hour before the counting moves on.
- **On Linux and macOS a stale mount** can leave the folder there while reads fail, so its files can become Problems (**Retry all** brings them back).
- **Fixed: an interrupted upload's wait (#244), a drive's new letter (#239):** `KNOWN-ISSUES-DETAIL.md`, *Two fixed gaps*.
- **A folder removed while the shared folder can't be reached** stays in this computer's list of drives, so the other computers may still offer it (**Dismiss** hides it). Folders removed before 9d-4c are still listed too.
- **IPTC keywords (#89):** a person named only in IPTC, a PNG's iptc text, or data after the image end is not blanked. Detail: `KNOWN-ISSUES-DETAIL.md`, *IPTC keywords*.
- **Names to remove, limits (#217):** a name stays in a file name, title, caption or video; an older computer ignores the list. Detail: `KNOWN-ISSUES-DETAIL.md`, *Names to remove*.
- **Flickr code 9, *duplicate detected* (#88, #95):** a Problem for now; may be better treated as "already on Flickr". Detail: `KNOWN-ISSUES-DETAIL.md`, *Flickr code 9*.
- **Local copies:** one waits while the other file is a Problem; after a database restore one could be uploaded (#296). Detail: `KNOWN-ISSUES-DETAIL.md`, *Copies of a file*.
- **Small points from the 1.0.1 review (31 Dec):** `KNOWN-ISSUES-DETAIL.md`, *1.0.1 review*.


## Safety review, 12 Dec 2026 (before the first real upload)
- **A missing heartbeat counts as silent for 24 hours,** so a running computer whose file has not synced yet could be offered for take-over; your confirmation is the only guard.
- **Other apps' requests follow links and junctions** and have no excluded folders (data, code, Google Drive). Only photos and videos are accepted.
- **The dashboard's routes trust any local process,** including another Windows account on the same PC: it could add a folder or approve a pairing. Web pages are stopped.
- **A paired app can tell whether a file exists** from the reason it gets back.

## Skipped tab buttons (decision #195)
- **A second upload is still possible in a narrow window:** if neither another computer's files nor Flickr's listing of its upload have reached this one when the button is pressed, and no earlier choice is visible.
- A *Too large* entry's detail shows today's limit, not the one that applied.

## Claims between computers
Rebuilt in decisions #160 and #161. What is left:
- **A stopped Google Drive sync is noticed only after the other computer finishes an upload,** so a few files can be sent by both before the pause. *Safety net* lists them.
- **A computer that dies before its history syncs** can pause the other for 24 hours, unless it is forgotten in Settings.

## Environment and test gaps
- **Node.js is installed** (`C:\Program Files\nodejs\node.exe`): `node --check` can syntax-check the dashboard scripts. Nothing in the app needs it.
- **Dashboard tests are slow on GitHub's macOS machines** (8 Dec): many files that start the dashboard take 35 to 45 s each. Guess, unchecked: a slow name lookup at server start.
- **Linux and macOS code is only tested with made-up system output.** WSL Debian here has no Python.


## Known limits (by design, for awareness)
In `KNOWN-LIMITS.md`.
- **Small gaps seen in the drive trial (19 Dec, #249):** **Rescan for new files** while Offline gives no message (it runs when the drive is back); the folder says *Uploading* while paused; the log calls a full rescan "rescan". Detail: `KNOWN-ISSUES-DETAIL.md`, *Drive trial notes*.
