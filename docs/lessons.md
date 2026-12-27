# Lessons

At most 3 bullets per session, added by `/wrapup`, only when something slowed us down or worked well. Start each new bullet with its date (for example `18 Dec:`). **Never drop a bullet.** When the file nears its 6 KB limit, move the oldest bullets, word for word, to `docs/archive/` (the newest archive file is `LESSONS-to-18-Dec.md`) and tell the user first. Older lessons: `docs/archive/LESSONS-to-18-Dec.md`.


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
- **Slowed us down:** 24 Dec: "ask Claude to run it" tested nothing when the new session declined unasked. Give the exact prompt that forces the attempt, and what a pass shows.
- **Slowed us down:** 24 Dec: GitHub kept only the last line of a test's error, so a flaky test's cause had to be inferred. When a run fails, read its annotations and full log first, and record the cause as inferred if the failing line is missing.
- **Worked well:** 24 Dec: screenshots for GitHub settings pages showed the ticked boxes, which pasted text loses. A steps file that checks ticks should ask for a screenshot.

- **Worked well:** 24 Dec: reading the test copy's state (database, history, the screen) turned most STOPs into "done" and showed at once that **Resume uploads** had not yet been pressed.
- **Slowed us down:** 24 Dec: a new test for a copy fault passed before the fix, because it never reached the state that fails. Run each new test against the old code and check why it fails.
- **Slowed us down:** 24 Dec: trial steps were followed while unsaved, so each change lived only in the chat. Save a steps file before step 1.

- **Slowed us down:** 26 Dec: trial steps left out the tab, the 2-minute wait for a changed file and mains power. Check each step against the code's waits and screens first.
- **Worked well:** 26 Dec: Claude kept the time and read `state.db`, so the user only said "pressed", and a lost upload showed at once.
