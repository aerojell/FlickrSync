# Known issues, gaps and limits

Moved from the old `STATUS.md` on 5 Dec 2026. Update this file when one is fixed or a new one is found.

## Known gaps in finished work
- **A flaky test:** `test_backuptab` `test_check_now_measures_and_returns_the_card` failed once in a full quick run (the background space check had not finished within its 10 s join) and passed alone and on a rerun (9 Dec).
- **Local API lookups (9e-1):** a path that differs only in capitals from the stored one is answered `unknown` (not matched), and a folder whose own name starts with `..` is always `unknown`. Both are on the safe side (nothing is uploaded because of them). Fix with 9e-2 if a real app runs into it.
- **The Drive space check forgets the next copy's size:** the 6-hourly check (`jobs.py`) records it as 0, so *Almost full* because the next weekly copy would not fit can be missed, and the copy is tried anyway. The 1 GB level still works (code review, 11 Dec).
- **A file whose size and time can't be read after its claim** is tried every 5 minutes for ever, and keeps its claim, so no other computer takes it.
- **With more than 500 unreadable files** a folder can go unchecked for about an hour before the counting moves on.
- **On Linux and macOS a stale mount** can leave the folder there while reads fail, so its files can become Problems (**Retry all** brings them back).
- **An interrupted upload waits for 30 minutes of continuous running.** The time is kept in memory, so a computer that never runs that long leaves the file *Uploading*. Nothing is uploaded twice.
- **A folder doesn't follow its drive to a new letter or mount point:** it shows Offline at the old one. Remove it and add it again (the Known drives card offers it if another computer has it). Browse can also add it a second time under the new letter (code review, 8 Dec). Left for a later version (decision #196).
- **A folder removed while the shared folder can't be reached** stays in this computer's list of drives, so the other computers may still offer it (**Dismiss** hides it). Folders removed before 9d-4c are still listed too.
- **IPTC keywords (decision #89):** keywords that are a `People|` branch or match a person's name in the XMP are blanked. Not covered: a person named only in IPTC with no XMP people data, a PNG's `Raw profile type iptc` text, a dropped (unparseable) XMP's names, and data after the image end.
- **Names to remove, limits** (decision #217): a name stays in the file name (Flickr shows it as the title), a title or caption, and a video; a computer that hasn't yet received the list from Google Drive uses its older one; and a computer still running an older FlickrSync ignores the list, so update both.
- **Flickr code 9, *duplicate detected* (decision #88, #95):** it is a Problem for now. It carries the existing item's ID, so it may be better treated as "already on Flickr"; that needs one read-only check on the real service, which is part of the real-service check pass before step 9.


## Safety review, 12 Dec 2026 (before the first real upload)
- **A missing heartbeat counts as silent for 24 hours,** so a running computer whose file has not synced yet could be offered for take-over; your confirmation is the only guard.
- **The bytes sent are not checked against the earlier fingerprint and type.** A file changed just before upload, keeping its size and time, is sent under the old `flickrsync:sha1` tag.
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
- **Not yet seen with real Google Drive and two real computers.**

## Environment and test gaps
- **Node.js is installed** (`C:\Program Files\nodejs\node.exe`): `node --check` can syntax-check the dashboard scripts. Nothing in the app needs it.
- **Dashboard tests are slow on GitHub's macOS machines** (8 Dec): many files that start the dashboard take 35 to 45 s each. Guess, unchecked: a slow name lookup at server start.
- **Linux and macOS code is only tested with made-up system output.** WSL Debian here has no Python.


## Known limits (by design, for awareness)
- **Remembered matches (#211):** if the app is killed before a run's lines are written, or the queue is full and a line is dropped, that file has a fingerprint but no `match` line and never gets one. A second copy of the same bytes gets no line when its first copy got its fingerprint another way.
- A damaged or unreadable JPEG, PNG or TIFF becomes a Problem instead of uploading, because the app can't tell whether it holds people data.
- A drive file that is unplugged when recovery finishes is scanned in full when it returns; the matcher covers files the ledger replay couldn't see.
- Google Drive's `G:` reports FAT32, so a watched folder inside it would always get full rescans.
- The Windows Drive-root search asks each drive letter D to Z for its label, which can wake a sleeping external drive. It runs only while the Setup tab asks for it.

