# Known limits

Moved from `KNOWN-ISSUES.md` on 14 Dec 2026.

## Known limits (by design, for awareness)
- **Remembered matches (#211):** if the app is killed before a run's lines are written, or the queue is full and a line is dropped, that file has a fingerprint but no `match` line and never gets one. A second copy of the same bytes gets no line when its first copy got its fingerprint another way.
- A damaged or unreadable JPEG, PNG or TIFF becomes a Problem instead of uploading, because the app can't tell whether it holds people data.
- A drive file that is unplugged when recovery finishes is scanned in full when it returns; the matcher covers files the ledger replay couldn't see.
- Google Drive's `G:` reports FAT32, so a watched folder inside it would always get full rescans.
- The Windows Drive-root search asks each drive letter D to Z for its label, which can wake a sleeping external drive. It runs only while the Setup tab asks for it.
