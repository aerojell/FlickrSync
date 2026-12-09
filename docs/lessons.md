# Lessons

At most 3 bullets per session, added by `/wrapup`, only when something slowed us down or worked well. Keep the file under 6 KB: merge or drop old bullets.

- **Worked well:** pushing a throwaway branch to run the tests on all three systems before merging found a real Python 3.10 bug (`tarfile` `compresslevel`) and 10 tests that only passed on Windows. Do this before relying on any cross-platform claim.
- **Worked well:** `tools/ci_annotate.py` turns failed tests into GitHub annotations, which can be read without signing in. Without it, a failing run is a black box, because the logs need a login.
- **Slowed us down:** editing files with a Python heredoc when the text holds backslashes (`\n`, line continuations, Windows paths) failed in three sessions, even when the heredoc only wrote a script file. Write the script with the Write tool, or use Edit, and check `git diff` after.
- **Worked well:** splitting a module with a script that moves whole blocks, then lists every old line missing from the new files. It shows at a glance that nothing was lost. It worked for `dashboard.html` too.
- **Watch for:** when moving code, a `mock.patch` on a re-exported name no longer reaches the callers in the new module, and the test can still pass. Patch the module that looks the name up.
- **Worked well:** driving headless Edge over its DevTools port (standard library only) to open every tab on the old and new code, with probes in the page. It found two handlers that had silently never worked, which the tests could not see.
- **Watch for:** an agreed plan can be impossible or pointless as written (#147's separate files; #166's Bring over list, whose boxes the running app would have ignored). Check it against what the code already does before proposing or building it.
- **Worked well:** giving read-only reviewers the diff as a file (`tools/review_pack.py`; two at once for large changes). One took 2 minutes and found three real gaps that passing tests had missed.
- **Slowed us down:** a fix was recommended before checking the plan, which already had *Forget computer*. Search `docs/plan/` for the feature before proposing one.
- **Watch for:** a test class that starts the real engine (`TabData`) races its jobs. It passed 30 times here and failed on four GitHub machines. Stop the engine in tests that set what it reads.
- **Watch for:** a result that is stored (the Drive test) or a line that is read once (this computer's own decisions) goes stale when a new rule can change it. For each new rule, list what keeps the old answer.
- **Slowed us down:** three claim changes each passed their own tests and were then found wrong in review. Before changing claims, simulate both computers acting over several days; a second computer that only writes one claim proves little.
- **Worked well:** a read-only review after each change to upload safety. It found serious problems every round, including a file nobody would upload and a duplicate on every run.
- **Watch for:** in this computer's Git Bash, `python` is 3.10. Use `py -3.14` and check the version before recording a test result.
- **Worked well:** setting up the second computer for real, up to step 10. It found two problems the tests had not: **Restart** never switching to the new HEIC environment, and a dry-run list that looked unbounded.
- **Watch for:** headless Edge follows the system's dark theme, so a "light" screenshot can be dark. Set the colour scheme both ways (`screenshot-tabs.js` only forces dark).
- **Worked well:** a small standalone model of the claim rules (`tools/claims_model.py`) with scripted cases and 3,000 random runs. It compared old and new rules before any app code changed.
- **Watch for:** a weak spot described from reasoning alone was understated ("the same file at the same moment"); a 100-file run showed every shared file sent twice. Measure it before saying how bad it is.
- **Watch for:** when a final state becomes temporary ("Claimed by" now comes back), list everything that treated it as final. Review found an Upload once folder marked Completed with files still to send; the tests had not.
- **Slowed us down:** the whole suite was run again because its output was mixed with other output, and a slow run was thrown away because the code changed under it. Send test output to a file, run only the affected tests while fixing, and start the slow run after the review.
- **Slowed us down:** a test that depended on the order files are listed in failed on Linux and macOS, and went unnoticed because the GitHub run wasn't checked after the push. Check it every time.
- **Watch for:** GitHub's Windows machines are very slow with their default temporary folder. A speed-up estimated from this computer was wrong; the time per file and a trial branch found the real fix.
- **Watch for:** a function with its own test can still never be called (`publish_spec`, promised by the plan and the spec). For each promised behaviour, check who calls it.
- **Worked well:** settling the card's rows and wording in the mockup, in several small rounds, before any code. The build then needed no wording changes.
- **Slowed us down:** `--help` was passed to `run_busy_demo.py`, which ignores it and started the demo, and a stray `&` put the edit before it in the background. Read a script's options before running it.
- **Watch for:** a new test that passes because nothing happens (the matcher did nothing, its library not ready). Also assert the case where it does act.
- **Worked well:** two reviewers on a restore. They found cases the tests had not, including an install that had switched accounts being offered a take-over that would delete real backups.
- **Watch for:** a test that makes a folder the running app also makes. It passed here and failed on three GitHub machines, where the app got there first.
