# Lessons

At most 3 bullets per session, added by `/wrapup`, only when something slowed us down or worked well. Start each new bullet with its date (for example `18 Dec:`). **Never drop a bullet.** When the file nears its 6 KB limit, move the oldest bullets, word for word, to `docs/archive/` (the newest archive file is `LESSONS-from-19-Dec.md`) and tell the user first. Older lessons: `docs/archive/LESSONS-to-18-Dec.md` and `LESSONS-from-19-Dec.md`.

**Same cause twice** (search here and in the archive before adding a bullet)**:** propose a rule with it: a test or hook if it can be checked, else a skill step, `.claude/rules/` or `CLAUDE.md` (#303).

- **Slowed us down:** 20 Dec (third session): I shortened safety rule 7 to fit `CLAUDE.md`'s limit instead of asking. Near a limit, rewrite the whole file or move whole sections, never shorten a rule; and when a plan fact is measured, check the mockup text (83 MB, "ffmpeg 9.1") against it.
- **Slowed us down:** 22 Dec: plain `python` here is 3.10, so the busy demo failed to seed. Use `py -3.14` for every project script, and I have no browser, so a screen check is the user's: say so before starting the demo.

- **Slowed us down:** 23 Dec: I repeated from the docs that a PNG was held by the pause; the database showed a restart had ended it and the file had uploaded three days earlier. Read the app's real state before saying what it is doing.
- **Slowed us down:** 23 Dec: unreleased work on `main`, the branch users update from, would have paused every upload for anyone who pulled. Unreleased code goes on a branch (#271).
- **Worked well:** 23 to 24 Dec: breaking each fix on purpose and rerunning showed that one new test passed without the code it was meant to guard.

- **Worked well:** 24 Dec: a second review, of the review fixes only, found that the copy fix could itself release a copy wrongly. Review the fixes again when they change what gets uploaded.
- **Slowed us down:** 24 Dec: a full slow run takes about 9 minutes because `test_footprint` and `test_soak` each hold two long tests in one process. Try running those tests separately.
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

- **Worked well:** 30 Dec: a reviewer that had not seen the code found that the fix's own test passed while the real match was missing. Assert what must be found, not only how many.
- **Slowed us down:** 30 Dec: a STOP asked for "quit", which closed Claude Code. Never ask for a word it reads as a command (#294).
- **Worked well:** 30 Dec: subagents measured the limits while the trial ran, one first to see the cost; rechecking their key numbers in the code took minutes.

- **Worked well:** 31 Dec: the cap fix was tried in the running app with made-up library rows, a local folder in place of Google Drive and uploads paused, so nothing could reach Flickr.
- **Slowed us down:** 31 Dec: each merge between `main` and the release branch hit the same document conflicts and size limits. Merge `main` in before editing documents on a branch.
- **Slowed us down:** 31 Dec: results written in the release folder weren't visible to the user, who looked in the main one. Give the full path of any file outside the main folder.
