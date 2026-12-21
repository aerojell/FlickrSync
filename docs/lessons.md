# Lessons

At most 3 bullets per session, added by `/wrapup`, only when something slowed us down or worked well. Start each new bullet with its date (for example `18 Dec:`). **Never drop a bullet.** When the file nears its 6 KB limit, move the oldest bullets, word for word, to `docs/archive/` (the newest archive file is `LESSONS-to-18-Dec.md`) and tell the user first. Older lessons: `docs/archive/LESSONS-to-18-Dec.md`.

- **Slowed us down:** a limit carried over from old code (6 size checks) was proposed without counting the real data; 663 groups were larger. Count first, with a buffer (now in `CLAUDE.md`).
- **Watch for:** before suggesting a public project is safe to share, turn on GitHub's own secret scanning; it flagged a made-up test key that our search had passed over without mention.
- **Watch for:** steps pointed to by number, or a "you should see" with no request to paste, lose results; write each step out and end it with a STOP naming what to paste (#232).
- **Watch for:** the first date in a photo's EXIF is the wrong tag; read `DateTimeOriginal` before saying a photo is not on Flickr.
- **Slowed us down:** a USB drive looked "Fixed" in Windows; the app checks the bus type too (`cedarwoodcommon/volumes.py`). Read the code first.
- **Slowed us down:** a step that starts a timer (Resume uploads: 10 minutes' wait, then 5 of uploading) lost its eject test because the window was not said first. Put a bold **Quick:** line and the length of the window before the step.
- **Worked well:** reading the second computer from the shared Google Drive folder (heartbeat, ledger, claims) and a one-line `curl.exe` of its dashboard state into a Drive folder replaced pasting by USB stick.
- **Watch for:** a step that says "wait a minute" can wait for ever when nothing looks (an upload-once folder's drive, a scan that stuck). Read the state first and ask for a restart, not more waiting.
- **Slowed us down:** "vertically centred with the text" for a button was ambiguous (inline at the end, or beside the text); I guessed once and had to redo it. For a layout request with two readings, say which one the mockup shows and change only that.
- **Worked well:** going through every known issue against a one-line scope ("upload one folder from an external drive") cut six planned fixes to three and showed two entries (the picture check, `Finish about`) were out of date or narrower than written. Do it before building.
- **Slowed us down:** a code review found real races each time (a sleeping drive woken every minute; a saved wait with no lock and no identity). Reading the review's pack first for threads and shared state would save a round.

- **Worked well:** reading the app's state myself (`/api/state`, the log, `state.db` read only) at each step of the drive trial turned most STOPs into "say done" and caught a count that differed (37 files, not 33) before it was blamed on the app. Do it before asking for a paste.
- **Slowed us down:** I asked for a result the steps file never asked for, and wrote as if it had been left out; the user rightly objected (rule in `CLAUDE.md`). Photos to check on Flickr also need a link each (same file).
- **Slowed us down:** the first batch after **Resume uploads** only starts after the 10-minute claim wait, and the first 21 files were the smallest, so a time estimate from them would have been far too short. Say the wait in the Quick line, and size an estimate from the remaining files' sizes, not from the files done.

- **Slowed us down:** 19 Dec: I listed "other things I'd defer" under one recommendation, and the user's "Defer" was taken as all of them; they had named only some, so I had to put the rest back (#253). Defer only what was named, and ask about extras separately.
- **Worked well:** 19 Dec: reading the real `state.db` (read only), the log and `/api/state` answered "why did it pause mid-upload" at once (the 10-minute claim wait) and showed two display slips and a PNG that Flickr never answers, with no change to the running app.
- **Slowed us down:** 19 Dec: `KNOWN-ISSUES.md` has a 6,000-byte limit, so two new entries failed the document check and had to be cut to pointers. Run `python tools/check_docs.py` right after editing a size-limited file, and write a pointer line first.
- **Slowed us down:** 19 Dec (again): three of my own doc edits (`REAL-SERVICE-CHECKS.md`, `DECISIONS.md`, `STATUS.md`) went over their size limits and each failed the check one at a time. Run `python tools/check_docs.py` after every edit to a document near its limit, not once at the end.
- **Worked well:** 19 Dec: asking before each outward-facing release step (push, tag, GitHub Release) and waiting for the GitHub run before tagging meant nothing had to be undone.
- **Worked well:** 20 Dec: measuring on the real library before planning (read only, a few real API calls with the user's yes) overturned two of my ideas: Flickr gives no video duration, and the catalog's `server` of `0` for videos hides the real preview address. It also showed the preview is the first frame. Measure, then plan.
- **Slowed us down:** 20 Dec: a new decision pushed `DECISIONS.md` 250 bytes over its limit and the commit had to wait for a split. Check `tools/check_docs.py` before saying "commit" and, near a limit, plan the move first.

- **Slowed us down:** 20 Dec (second session): I said the Setup step mockup was still to do, but it was already drawn in uncommitted files from the first session. Run `git status` and `git diff --stat` before listing what is next.
- **Slowed us down:** 20 Dec (second session): the permission check refused running a downloaded `ffmpeg.exe`. Ask the user to allow it before the download, and read the file's build text (read only) to learn what you can.
- **Worked well:** 20 Dec (second session): one question with a recommended default for an unclear request ("Restart" on a video card), then mockup, docs and canvas changed together, kept each round to one reply.
