# Lessons moved from `docs/lessons.md` (19 Dec on), word for word

- **Worked well:** 19 Dec: reading the real `state.db` (read only), the log and `/api/state` answered "why did it pause mid-upload" at once (the 10-minute claim wait) and showed two display slips and a PNG that Flickr never answers, with no change to the running app.
- **Slowed us down:** 19 Dec: `KNOWN-ISSUES.md` has a 6,000-byte limit, so two new entries failed the document check and had to be cut to pointers. Run `python tools/check_docs.py` right after editing a size-limited file, and write a pointer line first.

## Moved from lessons.md on 31 Dec 2026, word for word

- **Slowed us down:** 19 Dec (again): three of my own doc edits (`REAL-SERVICE-CHECKS.md`, `DECISIONS.md`, `STATUS.md`) went over their size limits and each failed the check one at a time. Run `python tools/check_docs.py` after every edit to a document near its limit, not once at the end.
- **Worked well:** 19 Dec: asking before each outward-facing release step (push, tag, GitHub Release) and waiting for the GitHub run before tagging meant nothing had to be undone.
- **Worked well:** 20 Dec: measuring on the real library before planning (read only, a few real API calls with the user's yes) overturned two of my ideas: Flickr gives no video duration, and the catalog's `server` of `0` for videos hides the real preview address. It also showed the preview is the first frame. Measure, then plan.
- **Slowed us down:** 20 Dec: a new decision pushed `DECISIONS.md` 250 bytes over its limit and the commit had to wait for a split. Check `tools/check_docs.py` before saying "commit" and, near a limit, plan the move first.
- **Slowed us down:** 20 Dec (second session): I said the Setup step mockup was still to do, but it was already drawn in uncommitted files from the first session. Run `git status` and `git diff --stat` before listing what is next.

## Moved from lessons.md at the 31 Dec 2026 wrap-up, word for word

- **Slowed us down:** 20 Dec (second session): the permission check refused running a downloaded `ffmpeg.exe`. Ask the user to allow it before the download, and read the file's build text (read only) to learn what you can.
- **Worked well:** 20 Dec (second session): one question with a recommended default for an unclear request ("Restart" on a video card), then mockup, docs and canvas changed together, kept each round to one reply.
- **Worked well:** 20 Dec (third session): the code reviewer found three real flaws in the ffmpeg download (a dropped connection killing the thread, a half-written exe on a full disk, a failed run check leaving a usable file) before it was wired in. Review new code that runs a downloaded file first.
