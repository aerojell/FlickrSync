# Lessons

At most 3 bullets per session, added by `/wrapup`, only when something slowed us down or worked well. Keep the file under 6 KB: merge or drop old bullets.

- **Worked well:** a reviewer that has not seen the code, above all for upload safety or restore (`tools/review_pack.py`; two with different focuses for large changes). It finds what passing tests and my own safety review miss: a duplicate on every run, a take-over that would delete real backups, clone protection that did not work.
- **Watch for:** an agreed or suggested change can already exist, or be impossible or pointless as written. Search `docs/plan/` and check the code before proposing or building it.
- **Watch for:** a new rule can leave old answers behind: a stored result, a line read only once, or code that treats a now temporary state as final. List them for each rule.
- **Slowed us down:** claim changes that passed their own tests and failed review. Before changing claims, compare old and new rules over several days of both computers acting (`tools/claims_model.py`).
- **Watch for:** in this computer's Git Bash, `python` is 3.10. Use `py -3.14` and check the version before recording a test result.
- **Slowed us down:** repeating test runs. Send the output to a file, run only the affected tests while fixing, and start the slow run after the review.
- **Worked well:** breaking the code on purpose (one edit at a time, restoring after each) showed that three new tests could not fail. Do it for every new guard or limit.
- **Watch for:** a plan that says "one hook" may be wrong: about twenty places wrote `files`. Search for every writer before promising a single place; a database-level trigger on each connection solved it without a migration.
- **Watch for:** a reviewer's suggested fix can miss the cause (the drive rule was passed the wrong kind of path; asking about the file's folder would not have fixed it). Reproduce the case before applying it.
- **Worked well:** the screen check one tab at a time: a numbered table of differences (mockup, app, suggestion), then one "yes" from the user.
- **Watch for:** a mockup that shows what the app can't know (a file size for a Flickr match; the library copy holds none). Check where the data comes from before drawing it, and before calling it a gap.
- **Watch for:** a mock that accepts anything. The local API's *upload again* passed no Flickr ID, which the real writer refuses; its `Mock(record=...)` test passed for weeks. Run each write path once against the real class.
- **Worked well:** the reviewer on a duplicate-protection fix whose own tests passed: it found a "Same, skip" that was ignored and a button that could vanish for good. Review these even when the tests are green.
- **Watch for:** a screen check that compares looks misses order of use: the step 3 box was disabled until **Test access**, and the user found it. Follow the numbered steps in order on an empty data folder.
- **Watch for:** the published canvas can lag the repo (seven old boards) or hold the user's own edits. Compare first, then publish every board a commit changes.
- **Slowed us down:** a free Flickr account gives no originals back (no address; the built one got HTTP 429), so the read-back check couldn't finish. Ask what the test account can return before designing a check on it; prove the bytes on the wire instead.
- **Watch for:** a spec feature can have readers and tests but no writer (`match` ledger lines). Search for who writes a line before assuming it exists.
- **Worked well:** a review of a background job that "does a batch each run" found a starvation bug no test had: rows skipped every time stay first in line. For any job that restarts from the top, ask what happens when the first N rows are always skipped, and write that test.

- **Worked well:** the `wire` check on the user's own tagged photos found leaks the made-up samples missed (a plain name tag, EXIF `XPKeywords`, Windows' `MicrosoftPhoto` 1.0 keyword lists). Build privacy test data from real tools' output.
- **Worked well:** a first run on the real library showed what no test had: name and pixel size alone flood Review with other years' photos. Try matching on real data before a big upload.
- **Watch for:** a status that reads as more than it is ("Ready", "Waiting" before any check). Read the data before saying what a screen means.
- **Watch for:** a new "try again later" result inside a loop. Both reviewers found it had no limit: a failing server would be asked for every waiting file, and stuck files blocked the queue. Bound the pass and test with many failing items.
- **Slowed us down:** a command with the placeholder `First Last` was run as written. Use placeholders that can't pass as a value (`YOUR NAME`) and say to replace them.
- **Watch for:** Flickr converts what it stores: a TIFF's "original" is a JPEG, and the byte-for-byte check failed on a good upload. Try every file type against the real service before trusting a comparison.
- **Worked well:** checking recorded steps against the code first: **Start upload now** could have sent every folder.
- **Watch for:** "hidden" outside the app: our upload tags showed on Flickr with a computer's name, a person's.
- **Watch for:** an address asked without signing in can answer with something else: Flickr's "original" was a 1024 px copy. Compare with a signed-in download before trusting what the app reads there.
- **Worked well:** proving "same file" by a signed-in Original's SHA-1 against the fingerprint the app recorded, and finding the second computer's file from the shared folder's decisions and ledger plus the one remembered size. No file needed copying first.
- **Slowed us down:** I went on analysing instead of following the recorded steps file. Open the steps file first and give its next step; analyse only what a step hands back.
- **Watch for:** a clean-up run "every N writes" by a counter reset at each start never runs if restarts come first. Run it on the first write too.
