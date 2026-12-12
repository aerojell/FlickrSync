# Lessons

At most 3 bullets per session, added by `/wrapup`, only when something slowed us down or worked well. Keep the file under 6 KB: merge or drop old bullets.

- **Worked well:** a reviewer that has not seen the code, above all for upload safety or restore (`tools/review_pack.py`; two with different focuses for large changes). It finds what passing tests and my own safety review miss: a duplicate on every run, a take-over that would delete real backups, clone protection that did not work.
- **Watch for:** an agreed or suggested change can already exist, or be impossible or pointless as written. Search `docs/plan/` and check the code before proposing or building it.
- **Watch for:** a new rule can leave old answers behind: a stored result, a line read only once, or code that treats a now temporary state as final. List them for each rule.
- **Slowed us down:** claim changes that passed their own tests and failed review. Before changing claims, compare old and new rules over several days of both computers acting (`tools/claims_model.py`).
- **Watch for:** in this computer's Git Bash, `python` is 3.10. Use `py -3.14` and check the version before recording a test result.
- **Slowed us down:** repeating test runs. Send the output to a file, run only the affected tests while fixing, and start the slow run after the review.
- **Watch for:** a test that passes because the code under test never ran. With the test engine stopped, `jobs.scan` ends at once, so my "nothing lists the drive" test proved nothing. Give such a test a control that must act (a watched folder that does get scanned).
- **Slowed us down:** changing a format's tables after building demo data on it (`place` added to format 8): the demo failed with "isn't answering". Run `Start busy demo.cmd --reset` after any schema change; the log (`flickrsync.log` in the demo's data folder) names the cause.
- **Worked well:** breaking the code on purpose (one edit at a time, restoring after each) showed that three new tests could not fail. Do it for every new guard or limit.
- **Watch for:** a plan that says "one hook" may be wrong: about twenty places wrote `files`. Search for every writer before promising a single place; a database-level trigger on each connection solved it without a migration.
- **Watch for:** a reviewer's suggested fix can miss the cause (the drive rule was passed the wrong kind of path; asking about the file's folder would not have fixed it). Reproduce the case before applying it.
- **Worked well:** the screen check one tab at a time: a numbered table of differences (mockup, app, suggestion), then one "yes" from the user.
- **Watch for:** a mockup that shows what the app can't know (a file size for a Flickr match; the library copy holds none). Check where the data comes from before drawing it, and before calling it a gap.
- **Slowed us down:** a new feature the busy demo had no data for (time left needs upload history). Add the demo data in the same change, and use `stats.UPLOADED`, not `STATUS.UPLOADED`, in statistics rows.
- **Watch for:** a mock that accepts anything. The local API's *upload again* passed no Flickr ID, which the real writer refuses; its `Mock(record=...)` test passed for weeks. Run each write path once against the real class.
- **Worked well:** the reviewer on a duplicate-protection fix whose own tests passed: it found a "Same, skip" that was ignored and a button that could vanish for good. Review these even when the tests are green.
- **Watch for:** two Google accounts on one computer. A storage figure from one was compared with the other drive and a check closed on it. Ask which account a figure comes from before concluding.
- **Watch for:** a screen check that compares looks misses order of use: the step 3 box was disabled until **Test access**, and the user found it. Follow the numbered steps in order on an empty data folder.
- **Watch for:** the published canvas can lag the repo (seven old boards) or hold the user's own edits. Compare first, then publish every board a commit changes.
- **Slowed us down:** a free Flickr account gives no originals back (no address; the built one got HTTP 429), so the read-back check couldn't finish. Ask what the test account can return before designing a check on it; prove the bytes on the wire instead.
- **Slowed us down:** STATUS said the branch was not pushed, but it was and its GitHub run had failed. Run `gh run list` and `git branch -vv` before trusting STATUS on what is pushed.
- **Slowed us down:** a test that needed the real data folder failed on GitHub. Don't depend on the computer.
- **Watch for:** the user's shell here is Command Prompt: give `set "X=y"`; a step that waits (the 10-minute claim wait) needs its length said.
- **Worked well:** breaking the new code one edit at a time shows which tests can fail. Break by a rename or a removed call, not a text splice.
- **Watch for:** a spec feature can have readers and tests but no writer (`match` ledger lines). Search for who writes a line before assuming it exists.
- **Worked well:** a review of a background job that "does a batch each run" found a starvation bug no test had: rows skipped every time stay first in line. For any job that restarts from the top, ask what happens when the first N rows are always skipped, and write that test.

- **Watch for:** two states that read alike. The user nearly dismissed one as a repeat of the other. Give a dead end and a choice different headlines, colours and ways forward.
- **Worked well:** a review before the first upload found two faults the tests missed.
- **Slowed us down:** start slow tests after review findings are settled.
- **Worked well:** the `wire` check on the user's own tagged photos found leaks the made-up samples missed (a plain name tag, EXIF `XPKeywords`, Windows' `MicrosoftPhoto` 1.0 keyword lists). Build privacy test data from what real tools write.
- **Slowed us down:** an agreed upload checklist got lost in chat. Put it in STATUS.
