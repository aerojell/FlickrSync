# Decision log, 217 to 236 (first real uploads, picture comparison, public repository and the document rules, finished)

Moved word for word from `docs/DECISIONS.md` to keep it under its size limit (decision #306). Newer decisions are in `docs/DECISIONS.md`.

**217. A "Names to remove" list, shared only in locked form; the Windows copy of the tags is cleaned** (12 Dec 2026; the user said "yes", including the change to safety rule 13).
- **Why:** the `wire` check on a real photo showed the user's name going out as an ordinary tag: Apple's face boxes carried no name, and EXIF `XPKeywords` was never cleaned. The keyword copies Windows really writes (`MicrosoftPhoto` 1.0 `LastKeywordXMP` and `LastKeywordIPTC`) were not recognised either; fixed.
- The list is a shared setting whose stored value is locked with the Flickr API secret, so Google Drive holds no readable name. No extra password: both computers already have the secret. A computer that can't open it pauses uploads.
- Built from HMAC-SHA256 because the standard library has no cipher. **Rejected:** an encryption package (only Pillow may be installed); keeping the list on each computer (the user wants it shared); hashed names (the list couldn't be shown or edited on the other computer).

**218. Fixes from the review of #215 to #217** (12 Dec 2026; the user asked for the review, plain bugs to be fixed).
- **Names to remove** now matches an accented letter however it is stored, cleans MWG keyword structures, and cannot be replaced by adding a name on a computer that can't read it (only **Start a new list** can). A name typed and not added counts as unsaved, and **Save settings** adds it.
- A damaged EXIF block holding a `People|` tag is not sent; a PNG EXIF chunk with JPEG's prefix is cleaned.
- The old fingerprint of #216 is now removed after the first heartbeat, not accepted again at each start.
- `realcheck.py` looks for the `--remove` names too, and shows them by number.

**219. Two Names to remove improvements wait for a later version** (12 Dec 2026; the user's choice).
- Merging edits made on two computers, and a confirmation for **Start a new list**, are in `docs/NEXT-VERSION.md`. **Why:** version 1 should be out as soon as possible, while staying safe. **Until then:** edit the list on one computer at a time.

**220. A name-only match with a different date no longer holds a photo unless the size agrees** (12 Dec 2026; the user said "yes", accepting the duplicate risk; built 12 Dec).
- **Why:** on the first real test, photos from 2016 to 2018 held 2026 files in Review only because iPhone names and pixel sizes repeat. A large upload would fill Review with these.
- The rule is *Duplicate detection* 7: dates more than 48 h apart, then an equal size goes to Review (it was skipped) and a different or unreported size rules the candidate out. A Flickr date within 14 h of its upload time counts as unknown. Beyond 6 candidates the date alone rules out. Deleted items keep the old matching (the user's choice: the library list has no upload time for them, so a deleted photo with a made-up date could be uploaded again). Files already in Review are checked once more.
- **Accepted risk:** a second upload of a photo whose date on Flickr is more than 48 h off and whose size is different or unreported (common for older originals, always so for a HEIC's JPEG copy). This narrows what counts as an uncertain match (safety rule 8); an uncertain match is still never uploaded automatically.
- **Rejected:** 48 h for the upload-time test (photos auto-uploaded within two days would count as undated); keeping candidates beyond 6 in Review.
- Code review fixes: only a real answer with no size rules out (not being connected, a missing original address and a 404 stay uncertain); a failed lookup just before the upload now makes the file wait; the six checks go to the closest dates first. Second review: a file that waits at upload time lets its claim go and is tried again after 30 minutes; 3 failed lookups end a claim pass for 5 minutes; an empty length counts as no answer.
- Review gets a "why" line on each candidate, and the card's top sentence becomes a count. The local file's row is headed by its file name without the extension, like Flickr's titles (the user read **Your file** as a file's name).

**221. Steps the user carries out live in `docs/steps/`, one file each** (12 Dec 2026; the user gave the rules).
- The rules are in `CLAUDE.md` (*Steps I carry out myself*). **Why:** repeated instructions came out differently from the earlier version. `FIRST-UPLOAD.md` moved there, its steps unchanged.

**222. The status says why it is waiting before an upload** (12 Dec 2026; the user asked; built 12 Dec).
- **Running · waiting 8 min so computers don't upload twice**, while files are claimed and none is uploading. **Why:** on the first real upload, *Running · idle* during the 10-minute claim wait looked like nothing was happening.

**223. A local photo in Review opens full size in a new tab** (12 Dec 2026; the user asked and chose the new tab with a button; built 12 Dec).
- **Why:** a 96 px preview is hard to compare with the full-size picture on Flickr.
- Its thumbnail and an **Open full size** button do it. HEIC and TIFF are converted in memory (up to 60 million pixels, from the review); the others are sent in pieces. Only files waiting in Review, read-only, by ID. **Rejected:** a pop-up over the page (harder to compare side by side, and a new component).

**224. The second-computer steps say to check the Folders list before uploading** (13 Dec 2026; the user agreed).
- Section E, step 4 of `steps/FIRST-UPLOAD.md`. **Why:** **Start upload now** uploads everything waiting in every folder, and that computer was already set up as far as step 10.

**225. The `flickrsync:by=` tag holds the computer ID, not the computer's name** (14 Dec 2026; the user saw the name on uploaded photos and asked for a random code).
- The six-character ID each computer already has. **Why:** a computer's name can hold a person's name, and the tag can be seen on Flickr. Replaces #208: renaming changes no tag.
- The Drive-sync check (#161) and interrupted-upload recovery also accept a name, for items uploaded before. Spec v1.11 is a clarification: it never said `by` was a name.
- Rejected: dropping the tag (both checks need it); only renaming the computers in Settings (the next computer would send its name again); a major format version.

**226. The external drive trial starts with a small folder and unplugs it on purpose** (14 Dec 2026; the user agreed the steps).
- `steps/EXTERNAL-DRIVE.md`: 33 files, then the same drive on the second computer, then the real folder. Uploads start paused so the counts can be checked. **Why:** FlickrSync can't undo an upload.

**227. Log the evidence behind a decision, and keep it for risky cases in a table** (15 Dec 2026; the user asked for logging after a Review match showed a much smaller Flickr copy, then chose a table over a log so the reasons survive the big upload).
- **Why:** the app kept the outcome and rule but not what was compared. The cause of the smaller copy (the size check reads a 1024 px copy, `KNOWN-ISSUES.md`) took downloading files by hand. A log rotates and isn't backed up; `state.db` is backed up every 4 hours.
- **Built:** a log line per size lookup, a log line and a `match_notes` row for Review, possible-match, size-ruled and uploaded-after-ruling-out files, and a header at each start (`state.db` format 9; PLAN.md -> *Database design and footprint*, *Resource use*, *Duplicate detection* 9). No new Flickr call.
- **Rejected:** log only with a separate `matches.log` (not kept or backed up); never rotating the log (no limit, against the footprint rules); a field on the shared upload history (changes the shared spec); a row for every file (about 300,000 rows for no gain, since the rule and Flickr ID are already kept). A **Copy diagnostics** button is for the next version (`NEXT-VERSION.md`).

**228. Compare pictures, not file sizes** (16 Dec 2026; the user approved). *Duplicate detection* 7; built (#229).
- **Why:** Flickr's image server gives no true original size, even to a signed request, so name-only matches were ruled out wrongly and one uploaded twice. Its small copy still scores the same picture 0.2 to 1.0 and different shots 16 or more (JPG only).
- **Chosen:** 12 or more rules out; anything else, or no comparison, goes to Review (the user's choice over skipping look-alikes). Needs Pillow.
- **Rejected:** all such matches to Review (too many); signing the size request (tested, no help).

**229. Picture comparison: 100 per file, and limits are sized from real data** (16 Dec 2026; the user's choice).
- **Why:** the planned limit of 6 was carried over from the size checks. In the real library, 663 groups of one name and pixel size were larger (116 with camera names); the largest had 59.
- **Chosen:** 100 comparisons a file; 2,000 scores in memory; transparent, over-8-bit or over-60-million-pixel pictures go to Review; the Review note *File size couldn't be compared* is gone; `realcheck.py pictures` measures other formats; GitHub installs Pillow for the tests. `CLAUDE.md` now says to size a limit from real data with a buffer, and to say when that costs too much.
- **Added after the code review:** downloads back off after failures, a picture that keeps failing goes to Review, long checking and claim passes end early, and claims are stamped when written (*Duplicate detection* 7).
- **Rejected:** 6, 12, 30, 60 and 90 (too little or no buffer).

**230. The repository stays public, with checks on what goes into it** (16 Dec 2026; the user wants to share the project).
- **Chosen:** commits use GitHub's noreply address; a rule in `CLAUDE.md` to check before every commit; a pre-commit hook (`.githooks/pre-commit`, `tools/check_secrets.py`) that blocks known key shapes, data and photo files, and email addresses; the same check in the user's `/wrapup`.
- **Limits:** it finds known shapes only, and runs only in a clone where `core.hooksPath` is set.
- **Rejected:** making the repository private; rewriting old commits to remove the email address (copies would keep it).

**231. Picture check measured on HEIC, PNG and edited copies; brightness matching parked** (17 Dec 2026; the user's choice).
- **Measured on the test account:** 16 files scored 0.2 to 1.0 against their own copy (6 HEIC, 2 PNG, 2 TIFF, 6 JPG), so 12 holds. The first 2 TIFFs were refused for an opaque alpha channel; re-exported as 8-bit RGB they scored 0.2 (nearest other 49.9). Near-identical shots seconds apart scored 5.8 to 6.3 against each other; they are never compared in the app (same date). Edited copies: brightness or contrast changes of 10% scored up to 15 and of 25% up to 59, so an edited copy that keeps name and size but loses its date can upload again (accepted risk, #228).
- **Chosen:** the limit stays at 12; matching brightness and contrast before comparing goes on the later-version list (`docs/NEXT-VERSION.md`, *Duplicate detection*). No code changes.
- **Rejected:** raising the limit to cover edits (about 35 or more would let different photos through; the lowest different-photo score is 5.8); lowering it (an edited copy would upload again at once).

**232. Steps files stop after every step that needs the user's input** (18 Dec 2026; the user's request).
- **Why:** in section B of `PICTURE-CHECK.md`, step 9 said what the user "should see" but never asked for it, so the first file's counts were lost; the steps ran together and results mixed.
- **Chosen:** every step that needs the user's input ends with a **STOP** naming exactly what to paste; the next step starts only after the reply. Each message repeats the steps in full. The rule is in `CLAUDE.md` (*Steps I carry out myself*); `PICTURE-CHECK.md` section B is rewritten to it (steps 7 to 13).
- **Same day:** the first try of section B scored the second file 0.3 and the third 15.1, so the picture check did what it should; the third file still went to Review because Flickr already had that photo twice under other names (the file-picking error, not the check). A replacement third file was chosen, read from the right date tag.
- **Rejected:** a pause only where a result can differ (the user could not tell which steps those were).

**233. Picture check tried in the real app; steps file changes** (18 Dec 2026; the user's request).
- **Result (sections B and C, uploads paused, nothing uploaded):** a same-picture file with its date moved a month back scored 0.3 and went to Review; a same-name, different-picture file scored 15.1 and was ruled out; a renamed file with no date-and-size twin scored 55.1 and 57.1 against its two same-name photos and was treated as new (held while paused; Review empty). Run twice with the same result. The Review cards showed no size note. Not tried: **Open full size** on HEIC and TIFF.
- **Found:** a file changed in the last 2 minutes is skipped by the scan (`RECENT_SECONDS`, 120), so an **Upload once** folder added at once finishes with 0 files until **Rescan for new files**. Not a bug; the steps now say to wait 3 minutes.
- **Chosen:** steps give one command per code block (rule in `CLAUDE.md`); STOPs ask for pasted text, not "tell me"; I read files and the log myself before asking. No app code changed.

**234. External drive steps follow the STOP rule** (18 Dec 2026; the user's request).
- **Why:** `docs/steps/EXTERNAL-DRIVE.md` still had steps that needed the user's input with no STOP, and used "write down" and "send me" (the picture-check steps had already moved to pasted text, #232 and #233).
- **Chosen:** every step that needs input ends with a **STOP** naming the text to paste (status bar, folder row, Known drives card, Review tab, file names, and each upload's privacy, tags and title on Flickr); section A is split by computer, with `git pull` in its own code block; waits are exact (one minute, five minutes, three minutes); section F says not to press **Resume uploads** until I reply. No step was added or removed, and no app code changed.
- **Rejected:** a STOP only after steps where a result can differ (same reason as #232).

**235. A second file for the full details of known issues** (18 Dec 2026; the user's request).
- **Why:** `KNOWN-ISSUES.md` has a 6,000-byte limit and was at 5,974 bytes; fitting a new entry (a first scan that stuck until a restart) meant cutting its evidence from about 1,500 to 800 bytes. The user does not want to lose details.
- **Chosen:** `docs/KNOWN-ISSUES-DETAIL.md` (limit 20,000 bytes, set from one entry of about 1.5 KB and a few new ones a month, about 13 entries of room; fixed issues then go to `docs/archive/`). `KNOWN-ISSUES.md` keeps one or two lines for each issue and a pointer; eight long entries were moved word for word, so the list has room (4.7 KB).
- **Rejected:** raising the 6,000 limit (the list is hard to scan when it grows); moving only the new entry (the next one would need the same move).

**236. Split documents, never drop content; lessons split into a current file and an archive** (18 Dec 2026; the user's request).
- **Why:** to fit `lessons.md` under its 6 KB limit at the wrap-up I dropped five bullets and shortened `STATUS.md` without asking first. The user does not want to lose any collected data or content, and would rather have a document split.
- **Chosen:** a rule in `CLAUDE.md` (*Never lose collected data or content*): split instead of dropping, move word for word to an archive or detail file, tell the user first, ask before anything goes. `docs/lessons.md` keeps the 10 newest bullets, each new one starting with its date; the rest, with the five dropped bullets restored, is in `docs/archive/LESSONS-to-18-Dec.md` (no limit). The old `STATUS.md` was added word for word to `docs/archive/STATUS-history.md`. To make room in `CLAUDE.md` (10,996 of 11,000 bytes) its *Steps I carry out myself* section moved word for word to `docs/STEPS-RULES.md` (limit 4,000), imported by `@` as `ENGINEERING.md` is; one rule was added there: a bold **Quick:** line for a timed step.
- **Rejected:** raising a limit each time it is hit (the files are read first in a session and the limits keep them cheap); keeping "merge or drop old bullets" (it lost the five).
