# Lessons

At most 3 bullets per session, added by `/wrapup`, only when something slowed us down or worked well. Start each new bullet with its date (for example `18 Dec:`). **Never drop a bullet.** When the file nears its 6 KB limit, move the oldest bullets, word for word, to `docs/archive/` (the newest archive file is `LESSONS-to-18-Dec.md`) and tell the user first. Older lessons: `docs/archive/LESSONS-to-18-Dec.md`.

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
- **Worked well:** 20 Dec (third session): the code reviewer found three real flaws in the ffmpeg download (a dropped connection killing the thread, a half-written exe on a full disk, a failed run check leaving a usable file) before it was wired in. Review new code that runs a downloaded file first.
- **Slowed us down:** 20 Dec (third session): I shortened safety rule 7 to fit `CLAUDE.md`'s limit instead of asking. Near a limit, rewrite the whole file or move whole sections, never shorten a rule; and when a plan fact is measured, check the mockup text (83 MB, "ffmpeg 9.1") against it.
- **Slowed us down:** 22 Dec: plain `python` here is 3.10, so the busy demo failed to seed. Use `py -3.14` for every project script, and I have no browser, so a screen check is the user's: say so before starting the demo.

- **Slowed us down:** 23 Dec: I repeated from the docs that a PNG was held by the pause; the database showed a restart had ended it and the file had uploaded three days earlier. Read the app's real state before saying what it is doing.
- **Slowed us down:** 23 Dec: unreleased work on `main`, the branch users update from, would have paused every upload for anyone who pulled. Unreleased code goes on a branch (#271).
- **Worked well:** 23 to 24 Dec: breaking each fix on purpose and rerunning showed that one new test passed without the code it was meant to guard.

- **Worked well:** 24 Dec: a second review, of the review fixes only, found that the copy fix could itself release a copy wrongly. Review the fixes again when they change what gets uploaded.
- **Slowed us down:** 24 Dec: a full slow run takes about 9 minutes because `test_footprint` and `test_soak` each hold two long tests in one process. Try running those tests separately.
