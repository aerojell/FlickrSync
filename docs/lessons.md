# Lessons

At most 3 bullets per session, added by `/wrapup`, only when something slowed us down or worked well. Start each new bullet with its date (for example `18 Dec:`). **Never drop a bullet.** When the file nears its 6 KB limit, move the oldest bullets, word for word, to `docs/archive/` (the newest archive file is `LESSONS-from-19-Dec.md`) and tell the user first. Older lessons: `docs/archive/LESSONS-to-18-Dec.md` and `LESSONS-from-19-Dec.md`.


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

- **Slowed us down:** 27 Dec: a rule in `.claude/rules/` loads only when a file is read, written or edited; a screen question only searched, so it never loaded, pointer or not. Keep what applies before a file is opened in `CLAUDE.md`, and test it in a new session.
- **Slowed us down:** 27 Dec: a stray `cat > /dev/null` before a heredoc waited for input and hung a command for 10 minutes. Read a command once for anything that reads standard input.
- **Worked well:** 27 Dec: reading the test session's log showed exactly which rule files loaded, so a failed test was proved, not guessed.

- **Worked well:** 28 Dec: a STOP with a screenshot caught an unticked rule before **Create**, and `gh api` read the finished setting back. Check GitHub settings both ways.

- **Worked well:** 28 Dec: one log line saying whether the connection was reused, and how long it had been idle, showed the cause of the lost answers the first time it happened again.
- **Slowed us down:** 28 Dec: photos for a step that needs ones not on the account were added without checking the account's list first. Check them before the user adds the folder.
- **Slowed us down:** 28 Dec: Claude changed a test photo and the folder was added about 90 seconds later, so the scan left it out (2-minute rule). After changing a file, wait 2 minutes before giving the next step.
