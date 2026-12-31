# Lessons, 1 to 18 Dec 2026 (archive)

Moved from `docs/lessons.md` on 18 Dec 2026 (decision #236), word for word and in their original order. It includes the five bullets that were dropped from `lessons.md` earlier that day to fit its limit; they are restored here. Nothing here is checked for size. New bullets go in `docs/lessons.md`; when it nears its limit, the oldest move here.

- **Worked well:** a reviewer that has not seen the code, above all for upload safety or restore (`tools/review_pack.py`; two with different focuses for large changes). It finds what passing tests and my own safety review miss: a duplicate on every run, a take-over that would delete real backups, clone protection that did not work.
- **Watch for:** an agreed or suggested change can already exist, or be impossible or pointless as written. Search `docs/plan/` and check the code before proposing or building it.
- **Watch for:** a new rule can leave old answers behind: a stored result, a line read only once, or code that treats a now temporary state as final. List them for each rule.
- **Slowed us down:** claim changes that passed their own tests and failed review. Before changing claims, compare old and new rules over several days of both computers acting (`tools/claims_model.py`).
- **Worked well:** breaking the code on purpose (one edit at a time, restoring after each) showed that three new tests could not fail. Do it for every new guard or limit.
- **Watch for:** a reviewer's suggested fix can miss the cause (the drive rule was passed the wrong kind of path; asking about the file's folder would not have fixed it). Reproduce the case before applying it.
- **Watch for:** a mock that accepts anything. The local API's *upload again* passed no Flickr ID, which the real writer refuses; its `Mock(record=...)` test passed for weeks. Run each write path once against the real class.
- **Worked well:** the reviewer on a duplicate-protection fix whose own tests passed: it found a "Same, skip" that was ignored and a button that could vanish for good. Review these even when the tests are green.
- **Watch for:** a screen check that compares looks misses order of use: the step 3 box was disabled until **Test access**, and the user found it. Follow the numbered steps in order on an empty data folder.
- **Watch for:** the published canvas can lag the repo (seven old boards) or hold the user's own edits. Compare first, then publish every board a commit changes.
- **Slowed us down:** a free Flickr account gives no originals back (no address; the built one got HTTP 429), so the read-back check couldn't finish. Ask what the test account can return before designing a check on it; prove the bytes on the wire instead.
- **Watch for:** a spec feature can have readers and tests but no writer (`match` ledger lines). Search for who writes a line before assuming it exists.
- **Worked well:** a review of a background job that "does a batch each run" found a starvation bug no test had: rows skipped every time stay first in line. For any job that restarts from the top, ask what happens when the first N rows are always skipped, and write that test.
- **Worked well:** the `wire` check on the user's own tagged photos found leaks the made-up samples missed (a plain name tag, EXIF `XPKeywords`, Windows' `MicrosoftPhoto` 1.0 keyword lists). Build privacy test data from real tools' output.
- **Worked well:** a first run on the real library showed what no test had: name and pixel size alone flood Review with other years' photos. Try matching on real data before a big upload.
- **Watch for:** a new "try again later" result inside a loop. Both reviewers found it had no limit: a failing server would be asked for every waiting file, and stuck files blocked the queue. Bound the pass and test with many failing items.
- **Watch for:** Flickr converts what it stores: a TIFF's "original" is a JPEG, and the byte-for-byte check failed on a good upload. Try every file type against the real service before trusting a comparison.
- **Watch for:** an address asked without signing in can answer with something else: Flickr's "original" was a 1024 px copy. Compare with a signed-in download before trusting what the app reads there.
- **Worked well:** proving "same file" by a signed-in Original's SHA-1 against the fingerprint the app recorded, and finding the second computer's file from the shared folder's decisions and ledger plus the one remembered size. No file needed copying first.
- **Watch for:** a clean-up run "every N writes" by a counter reset at each start never runs if restarts come first. Run it on the first write too.
- **Watch for:** making one step much slower (6 small requests to 100 downloads) breaks what assumed it was quick: claim timestamps, back-off, stop and pause.
- **Worked well:** scoring made-up edits on the test account found the limit's weak side, no upload.
- **Slowed us down:** asking for what can be read here, and two commands in one block (#233).

## Moved from lessons.md at the 20 Dec 2026 wrap-up (second session; the two oldest bullets)

- **Watch for:** a notice that a file changed on disk can show only some of its lines. I took the excerpt for the whole file and wrongly said step 6 was missing; read the file before saying a part is gone.
- **Watch for:** a commit hash written in a steps file fails the document check. Name the commit by its message, and run `python tools/run_tests.py docs` before committing.

## Moved from lessons.md at the 20 Dec 2026 wrap-up (third session; the four oldest bullets)

- **Slowed us down:** a limit carried over from old code (6 size checks) was proposed without counting the real data; 663 groups were larger. Count first, with a buffer (now in `CLAUDE.md`).
- **Watch for:** before suggesting a public project is safe to share, turn on GitHub's own secret scanning; it flagged a made-up test key that our search had passed over without mention.
- **Watch for:** steps pointed to by number, or a "you should see" with no request to paste, lose results; write each step out and end it with a STOP naming what to paste (#232).
- **Watch for:** the first date in a photo's EXIF is the wrong tag; read `DateTimeOriginal` before saying a photo is not on Flickr.

- **Worked well:** reading the second computer from the shared Google Drive folder (heartbeat, ledger, claims) and a one-line `curl.exe` of its dashboard state into a Drive folder replaced pasting by USB stick.
- **Watch for:** a step that says "wait a minute" can wait for ever when nothing looks (an upload-once folder's drive, a scan that stuck). Read the state first and ask for a restart, not more waiting.
- **Slowed us down:** "vertically centred with the text" for a button was ambiguous (inline at the end, or beside the text); I guessed once and had to redo it. For a layout request with two readings, say which one the mockup shows and change only that.
- **Worked well:** going through every known issue against a one-line scope ("upload one folder from an external drive") cut six planned fixes to three and showed two entries (the picture check, `Finish about`) were out of date or narrower than written. Do it before building.
- **Slowed us down:** a code review found real races each time (a sleeping drive woken every minute; a saved wait with no lock and no identity). Reading the review's pack first for threads and shared state would save a round.

## Moved from lessons.md on 27 Dec (word for word)

- **Slowed us down:** I asked for a result the steps file never asked for, and wrote as if it had been left out; the user rightly objected (rule in `CLAUDE.md`). Photos to check on Flickr also need a link each (same file).
- **Slowed us down:** the first batch after **Resume uploads** only starts after the 10-minute claim wait, and the first 21 files were the smallest, so a time estimate from them would have been far too short. Say the wait in the Quick line, and size an estimate from the remaining files' sizes, not from the files done.
- **Slowed us down:** 19 Dec: I listed "other things I'd defer" under one recommendation, and the user's "Defer" was taken as all of them; they had named only some, so I had to put the rest back (#253). Defer only what was named, and ask about extras separately.
