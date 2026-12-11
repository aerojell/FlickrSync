# Lessons

At most 3 bullets per session, added by `/wrapup`, only when something slowed us down or worked well. Keep the file under 6 KB: merge or drop old bullets.

- **Worked well:** a read-only review of each change, above all to upload safety or restore (`tools/review_pack.py`; two reviewers for large ones). It keeps finding what passing tests miss: a file nobody would upload, a duplicate on every run, a take-over that would delete real backups.
- **Watch for:** an agreed or suggested change can already exist, or be impossible or pointless as written. Search `docs/plan/` and check the code before proposing or building it.
- **Watch for:** a new rule can leave old answers behind: a stored result, a line read only once, or code that treats a now temporary state as final. List them for each rule.
- **Slowed us down:** claim changes that passed their own tests and failed review. Before changing claims, compare old and new rules over several days of both computers acting (`tools/claims_model.py`).
- **Watch for:** a weak spot judged by reasoning alone can be much worse. Measure it before saying how bad it is.
- **Worked well:** setting up the second computer for real found problems the tests had not.
- **Worked well:** driving headless Edge over its DevTools port to probe every tab found handlers that had never worked. It follows the system theme, so force light and dark both ways. Faking a computer with no screen (patch the picker) is worth doing too.
- **Slowed us down:** a Python heredoc with backslashes in the text has failed repeatedly. Write the script with the Write tool, or use Edit, and check `git diff` after.
- **Watch for:** in this computer's Git Bash, `python` is 3.10. Use `py -3.14` and check the version before recording a test result.
- **Slowed us down:** repeating test runs. Send the output to a file, run only the affected tests while fixing, and start the slow run after the review.
- **Worked well:** two reviewers with different focuses (security; tests and spec) each found things the other did not, and the tests that could fail caught three of my own wrong test setups. A test that sends fewer bytes than its Content-Length makes the server wait out its 15-second drain.
- **Watch for:** a test that passes because the code under test never ran. With the test engine stopped, `jobs.scan` ends at once, so my "nothing lists the drive" test proved nothing. Give such a test a control that must act (a watched folder that does get scanned).
- **Slowed us down:** changing a format's tables after building demo data on it (`place` added to format 8): the demo failed with "isn't answering". Run `Start busy demo.cmd --reset` after any schema change; the log (`flickrsync.log` in the demo's data folder) names the cause.
- **Worked well:** breaking the code on purpose (one edit at a time, restoring after each) showed that three new tests could not fail. Do it for every new guard or limit.
- **Watch for:** a plan that says "one hook" may be wrong: about twenty places wrote `files`. Search for every writer before promising a single place; a database-level trigger on each connection solved it without a migration.
- **Watch for:** a reviewer's suggested fix can miss the cause (the drive rule was passed the wrong kind of path; asking about the file's folder would not have fixed it). Reproduce the case before applying it.
- **Worked well:** the screen check one tab at a time: a numbered table of differences (mockup, app, suggestion), then one "yes" from the user.
- **Watch for:** a mockup that shows what the app can't know (a file size for a Flickr match; the library copy holds none). Check where the data comes from before drawing it, and before calling it a gap.
- **Slowed us down:** a new feature the busy demo had no data for (time left needs upload history). Add the demo data in the same change, and use `stats.UPLOADED`, not `STATUS.UPLOADED`, in statistics rows.
- **Watch for:** a mock that accepts anything. The local API's *upload again* passed no Flickr ID, which the real writer refuses; its `Mock(record=...)` test passed for weeks. Run each write path once against the real class.
- **Worked well:** comparing plan, mockup and app together in the screen check: it found two buttons the plan promised that were never built.
- **Watch for:** `run_busy_demo.py --reset` while a demo is already running deletes what it can of that demo's files. Look for a running one first, or seed a copy in the scratchpad.
- **Worked well:** the reviewer on a duplicate-protection fix whose own tests passed: it found a "Same, skip" that was ignored and a button that could vanish for good. Review these even when the tests are green.
- **Watch for:** two Google accounts on one computer. A storage figure from one was compared with the other drive and a check closed on it. Ask which account a figure comes from before concluding.
- **Slowed us down:** a multi-line PowerShell block pasted by the user ran in reverse order. Give commands meant for pasting as one line.
- **Watch for:** demo data that the app recalculates at start. A faked Google account was overwritten by the real disk's figures; look at the demo before saying it can show a state.
- **Worked well:** the reviewer on a screen-only change: a fallback headline claimed "Recovered" after a failed restore. Check what each fallback says in the failure states.
- **Slowed us down:** plain `python` here is 3.10 and gave eight false test failures. Run the tests with `py -3.14`.
- **Watch for:** a screen check that compares looks misses order of use: the step 3 box was disabled until **Test access**, and the user found it. Follow the numbered steps in order on an empty data folder.
- **Watch for:** the published canvas can lag the repo (seven old boards) or hold the user's own edits. Compare first, then publish every board a commit changes.
- **Slowed us down:** `/wrapup` in a background job can't edit the main checkout. Run it where the work was done.
