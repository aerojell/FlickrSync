# Lessons history

Bullets moved word for word from `docs/lessons.md` to keep it under its 6 KB limit (23 Dec 2026).

- **Slowed us down:** a USB drive looked "Fixed" in Windows; the app checks the bus type too (`cedarwoodcommon/volumes.py`). Read the code first.
- **Slowed us down:** a step that starts a timer (Resume uploads: 10 minutes' wait, then 5 of uploading) lost its eject test because the window was not said first. Put a bold **Quick:** line and the length of the window before the step.

Moved word for word from `docs/lessons.md` (24 Dec 2026).

- **Worked well:** reading the second computer from the shared Google Drive folder (heartbeat, ledger, claims) and a one-line `curl.exe` of its dashboard state into a Drive folder replaced pasting by USB stick.
- **Watch for:** a step that says "wait a minute" can wait for ever when nothing looks (an upload-once folder's drive, a scan that stuck). Read the state first and ask for a restart, not more waiting.
- **Slowed us down:** "vertically centred with the text" for a button was ambiguous (inline at the end, or beside the text); I guessed once and had to redo it. For a layout request with two readings, say which one the mockup shows and change only that.

## Moved from lessons.md on 24 Dec 2026, word for word

## Moved from lessons.md at the 24 Dec wrap-up (the 1.0.1 trial), word for word

- **Worked well:** going through every known issue against a one-line scope ("upload one folder from an external drive") cut six planned fixes to three and showed two entries (the picture check, `Finish about`) were out of date or narrower than written. Do it before building.
- **Slowed us down:** a code review found real races each time (a sleeping drive woken every minute; a saved wait with no lock and no identity). Reading the review's pack first for threads and shared state would save a round.
- **Worked well:** reading the app's state myself (`/api/state`, the log, `state.db` read only) at each step of the drive trial turned most STOPs into "say done" and caught a count that differed (37 files, not 33) before it was blamed on the app. Do it before asking for a paste.
