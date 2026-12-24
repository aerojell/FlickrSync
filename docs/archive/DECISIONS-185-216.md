# Decision log, 185 to 216 (step 9f screen checks and the safety review, finished)

Moved word for word from `docs/DECISIONS.md` to keep it under its size limit (decision #276). Newer decisions are in `docs/DECISIONS.md`.

**185. 9f part 1: HTTP end-to-end test** (9 Dec 2026; "go"). `tests/test_e2e_http.py` runs one computer (real engine, dashboard, local API, fake Flickr) and does everything over HTTP: a folder added and uploaded once, an app paired, lookup, an upload request, and the closed doors. No app bug found; it fails when the header check is turned round. A flaky `test_backuptab` test is in `KNOWN-ISSUES.md`.

**186. Overview paths in Inter** (9 Dec 2026; 9f screen check). The mockup draws Overview paths in Inter; the built page used mono. Overview only now (`.ptext`; `DESIGN.md` Type and rules updated); other screens are checked one at a time.

**187. Notes on recent uploads** (9 Dec 2026; the user said "add both"). Recent uploads show the path on its own line below the name, and a note beside the name: `converted to JPEG` for `.heic`/`.heif` (HEIC is always converted, so the name says it) and `Live Photo clip` for a `.mov` with a still of the same name in the same folder (a guess; a plain video sharing a photo's name is wrongly labelled). Worked out in `views.py` when the list is read; nothing stored.

**188. Decisions 112 to 125 archived** (9 Dec 2026; the user said "apply"). `DECISIONS.md` passed its 90 KB limit, so #112 to #125 moved unchanged to `docs/archive/DECISIONS-112-125.md` (listed in `check_docs.py`), with an index here. Every original line was checked to be in one file or the other.

**189. Header resources, the synced time and the Drive-space link** (9 Dec 2026; the user's answers in the 9f Overview check: tick green, Problems cards kept, header shows all four, Computers card as the mockup).
- **Header (every screen):** `computer · version · Memory N MB · CPU N%`. Memory is `memory.used_bytes` in whole MB; CPU is FlickrSync's own `time.process_time` as a whole percent of the whole computer, averaged over at least 5 seconds (`views.ProcessLoad`). A new small `resources` section carries both, so the page redraws only its header when that is all that changed. Nothing is stored.
- **Computers card:** the pill shows "synced" from `peers_read_t` (the last heartbeat write and read); the Drive-space link comes from the last check through the lists cache (every 15 s) and shows only when the level is not OK.
- **Mockup:** every board with a header now has the computer name and version; the Overview's Problems card is drawn as built (red cards with path and Retry, and the lost-answer card with its two buttons). **Tick:** green, as the mockup draws it (`.ok .ico` had overridden the colour).

**190. Rule 9 names the shared spec file** (10 Dec 2026; the user: "accept it for now"). `CLAUDE.md` rule 9 now lists `shared/FOR-OTHER-APPS.md` as a second exception (#184), because every computer shares that one file. To be resolved later (`NEXT-VERSION.md`).

**191. Version 1 is Windows only** (10 Dec 2026; the user: "let's postpone the macOS and Linux version to a later version", then "yes" to the changes).
- **Why:** the first version is taking longer than expected, and the user's computers run Windows.
- **Postponed, not removed:** the code and the *Linux with no screen* board stay, unsupported, with no new work. What is untested or broken there is in `NEXT-VERSION.md`.
- **GitHub** runs the tests on Windows only (Python 3.10 and 3.14); this replaces the matrix of #165. The Linux failure of the 9e-2b push is recorded there, not fixed.
- **Remaining work** is listed in *Build order*. The local API ships as built; the Python 3.10 soak failure does not hold the release.

**192. Folders tab after the screen check** (10 Dec 2026; the user said "yes").
- Status pills sit beside the folder name; an offline folder has an amber pill and says **Drive not connected · N files waiting · they upload when you plug it in** in place of the counts.
- "1 day" is singular. The tags note reads **This computer only (not on a plugged-in external drive)** (the mockup said "not on an external drive", which is wrong for an unplugged one).
- Requested by other apps is a bordered table with a shaded header, as the mockup draws it.
- An uploading folder says **about N of uploading left**: its own remaining work from the estimator (`Estimate.folder_s`), shown only when the overall estimate is ready. Not a finish time, because uploads go oldest first across all folders.
- Kept as built: "Last scan", the monospace chosen path, the intro sentence.

**193. Review tab after the screen check** (10 Dec 2026; the user said "yes").
- A file's folder uses this computer's separators all the way (it mixed `\` and `/` below the added folder); the Skipped list's sub-folder line too.
- **Showing N of M** and **Show more** are centred; Show more stays a button.
- The mockup now shows what the app can say: the general reasons, and no file size or "video" on a Flickr match (the library copy holds no sizes). The app's wording is kept.

**194. Skipped tab after the screen check** (10 Dec 2026; the user said "yes" to the mockup, then to building it).
- **Upload again** and **Upload anyway** were in the plan and never built: the server refuses any file that isn't in Review. They become small buttons beside **View**, one file at a time with no question, only on files still on disk. **Why not a bulk button:** each one causes an upload.
- All five columns fit, the folder and sub-folder are one path, Detail is in plain words for every reason, When says Today / Yesterday, and the count sits below the table.
- The app's wording **Duplicate of a local file** is kept; the mockup changed.
- The Overview says **Under a minute**, not "About under a minute".
- A local duplicate reads **Same as** (the other copy's path), not "Same content as": a HEIC and its JPG twin differ in content.
- **Upload again** names the deleted Flickr item, as the spec asks. The local API's confirmed-deleted upload now uses the same function: it passed no item ID, which the real decision writer refuses, so it could never have worked (its test used a stand-in that accepted anything).

**195. The Skipped tab's buttons never send what is already there** (11 Dec 2026; the user said "yes").
- **The bug** (code review of #194): a skipped file often has no fingerprint, so another computer's choice never reached it. Pressing the button later recorded a newer choice, which hid the earlier upload, and a second copy was sent. A paired app's confirmed upload did the same.
- The button now fingerprints the file and reads **all** of the other computers' choices and histories first. In the library list, or marked *Same, skip* elsewhere: nothing is queued and the entry says so. Being sent by another computer, or a shared file or folder that can't be read: refused, nothing recorded.
- **Only a history names it:** nothing is queued and the button stays. **Why:** the copy may have been deleted since, and changing the entry would take the button away for good. A full library read a day after the upload that still lacks it counts as deleted.
- An earlier choice to upload keeps its time. A new one is recorded only if there was none, or the copy it led to has gone.
- A paired app is told *already on Flickr*, not *accepted*, when nothing was queued.
- Also: a gone or changed file is refused even with a stored fingerprint, today's type and size settings apply, and an app can only re-send a deleted file.
- **Left as it is:** a *Too large* entry's detail shows today's limit; the old one would need a new value stored for every such file.

**196. A folder following its drive to a new letter waits for a later version** (11 Dec 2026; the user asked).
- Version 1 keeps today's behaviour: the folder shows Offline, and removing and adding it again is the way round it. Nothing is uploaded twice, because matching is by content, not path.

**197. Python 3.14 or newer is required** (11 Dec 2026; the user's choice).
- It was 3.10. **Why:** daily use has been on 3.14, 3.11 isn't installed to try, and the one slow-test failure was on 3.10.
- The start-up files, `run.py`, Setup step 1, the mockup and GitHub (3.14 only) say so. The test that kept the code to 3.10 syntax and library is removed.
- **For later, with Linux:** most distributions' own `python3` is older than 3.14.

**198. The 5+ computers view and the dark theme wait for a later version** (11 Dec 2026; the user asked).
- Both stay as built. Only their screen checks, and bringing the five-computer table up to the mockup, are left out. **Why:** the user has two computers.

**199. Some real-service checks wait for a later version** (11 Dec 2026; the user's choice).
- Deferred: parallel upload speed and push-back, compressed replies, same-second scans and exFAT folder times, moving or deleting a file while it uploads, macOS and Linux. Getting these wrong would cost speed or delay, not a duplicate or people data.
- Kept, though offered for deferral: Drive free space on the real Drive, and whether Drive keeps old versions and counts them toward storage.

**200. The Drive space check stays open** (11 Dec 2026).
- It was closed that day on figures from two different accounts, and neither `G:` nor `H:` is the account FlickrSync will use. The levels are unchanged; run the check once that account is set up.

**201. Backups tab after the screen check** (11 Dec 2026; the user said "yes"; built the same day).
- The app gains what the mockup has: full row lines, the intro sentence, Today / Yesterday, a warning notice and a colour key for Drive space, a Holds column, and Recovery as three boxes.
- The mockup follows the app where it shows what the app can't say: no skipped-backup rows, and no sizes in Where. It also takes the app's dark chosen button, button order and shorter growth sentence.
- **Settled when building** (the user said "go" to the defaults): free space in the bar is grey (`--track`) in both, since green reads as a status; **Back up now** and **Open backups folder** stay beside the page title and the mockup follows; the third Recovery box says **Restore from a backup**, because the weekly Drive copy can be off. The colour key uses the Summary tile's round dot (new *Storage bar* component).
- **Intro sentence** (the user's "yes"): it says FlickrSync recovers by itself from a crash or a damaged file, not from a failed disk, which needs Setup and the Drive copy.
- **Also fixed:** the bar's parts shared the toggle control's class and picked up its padding. The row-line fix adds the missing lines on Settings and Folders tables too.

**202. Settings after the screen check** (11 Dec 2026; the user said "go" to all 13 points).
- The app gains what the mockup has: fields side by side with hints below, the current upload level and photos per hour, the Live Photo line, an inset panel for the account and the Drive folders, the pause warning, where other apps are found, the package and Startup details as label and value lists, and a one-row Backups card.
- The mockup follows the app where it shows what the app can't say or has since changed: no count of cleaned uploads (nothing records one), no "tags" among the shared settings (#112), weekly Drive copies, "all computers", and no external drive lists in the new-computer package (they stay in Google Drive).
- No code ID beside the version and no different-version note on Settings: a zip install has no code ID, and the Overview already marks a different version.
- The right-hand column stays in view while scrolling, as built.

**203. Setup after the screen check** (11 Dec 2026; the user said "yes" to all ten points).
- **App:** step 3 no longer repeats *Click Test access.* and says what the test writes; the instruction numbers and the *Before uploads can start* list are indented as in the mockup; the *Setup isn't finished* banner is hidden on the Setup tab only, where the steps already say which. Other pause banners still show there.
- **Found by the user afterwards:** after **Browse…** the offline box in step 3 stayed disabled until **Test access** saved the folder. Ticking it now saves the folder first (a change of a saved location is still confirmed).
- **Scan now stays enabled during setup.** #127 and the plan said half strength, and the app never did that. Scanning runs before **Start upload now** (#143), so Review and Skipped can fill early. Rejected: dimming it.
- **The test line** says *Your other files are never touched*, not *Nothing else on your Drive is touched*: the test also creates a missing subfolder.
- **The mockup follows the app:** no *Adding a computer later* card (it spoke of the package; the library comes from the shared folder, #167), no operating-system tabs or details in step 9 (Windows only, #191), steps 4, 5 and 7 as on the Flickr states board, and the app's wording, order and buttons elsewhere.

**204. Overview folders summary and the paused state after the screen check** (11 Dec 2026; the user said "yes").
- The summary is one line, as in the mockup: each offline, scanning or uploading folder by its path, then how many wait for Review (counted, not named).
- The paused pill and banner already match; no change. They were checked by feeding the demo page made-up values.
- The upload level on the current-upload line was proposed for now and not built: that line belongs to the *Now uploading* card, deferred by #116.

**205. The upload level on this computer's card** (11 Dec 2026; the user said "yes" to the mockup, then to building it).
- Overview, *Computers*: **Now: 3 at a time · 1,140 photos/hour**, worded and styled as on Settings, only while Automatic is chosen and something is uploading. **Why:** the line the plan meant belongs to the *Now uploading* card, which waits (#116).
- Other computers' cards don't have it: heartbeats don't carry the level, and adding it would change the shared files. Rejected: the status pill (it already counts files uploading) and the estimate card.

**206. Fixes from the review of #204 and #205** (11 Dec 2026; the user said "yes").
- The Review count takes every folder holding files for Review: a watched folder never has the *review* state, so it was never counted, nor was an upload-once folder that was offline or still uploading. Such a folder can be both named and counted.
- With five or more computers (the table), this computer's upload level sits under Status.
- The line still names at most six folders, then says **and 2 more**.

**207. The app uploads the test set; the check tool only reads** (11 Dec 2026; the user said "go"). Replaces the tool uploading in #98.
- `tools/realcheck.py samples` writes photos holding made-up people data; a second copy of FlickrSync with its own data folder, connected to the test account, uploads them; `realcheck.py flickr` then checks what arrived. This tests the real upload path and adds no second piece of upload code.
- `flickr` refuses the real data folder, any account but the ID given, and a library of more than 2,000 items. It makes only the login check and the listing call (through the app's allowlisted client), downloads originals from Flickr's image servers, and writes only its report, which holds no addresses or keys.
- **First run, 11 Dec (free test account):** Flickr listed each upload 6 to 7 s after its upload time; no person reached the Flickr tags and the ordinary keyword survived; Flickr stores the computer name as `veroscapili` for `Veros_Capili` (lower case, no punctuation), which the app already allows for (`plain_name`); a TIFF is kept as a JPG; a free account gets no `url_o` and no original dimensions, but does get the original's secret, so the check builds the address from it, or reads originals you downloaded by hand (`--originals`).
- It fails a file if a person's name or a people block is left in the original or the Flickr tags, or if the original isn't byte for byte the stripped copy. A computer name read back differently, or a format Flickr converted, is reported as a finding.

**208. A renamed computer tags its next upload with the new name** (11 Dec 2026; found in the first real check, the user said "go").
- The uploader kept the name it had at start-up, so after a rename the header showed the new name but uploads carried `flickrsync:by=<old name>` until a restart. Saving the name now tells the uploader at once (`Uploader.set_name`); claims are not settled again, which `rewire` would have done.
- Rejected: `rewire` on a rename (it rebuilds the shared-folder wiring and delays uploads by the claim wait). Items already uploaded keep the old name; the app compares names without case or punctuation.

**209. People data is proved on the wire, because a free account can't give its originals back** (11 Dec 2026; the user said "go").
- On the free test account Flickr gives no original address, refuses the built address (HTTP 429 for four minutes) and offers no download, so the originals can't be read. What the account does show: Flickr turned the control keyword into a tag in all three formats and made no tag from the person's name or the `People|` branch.
- **`realcheck.py wire`** sends files through the app's own client and stripper to a server on this computer and checks the bytes that arrive (no people data in the file or tags, exactly the stripper's output, the ordinary keyword kept, the original unchanged). Flickr can't add what was never sent, so this covers face regions too. `tests/test_realcheck.py` also runs the real `Uploader` over HTTP to that server, and fails when stripping is off.
- **Still open:** one look at an original on Flickr from a Pro account, after the first small real upload.
**210. Google Drive detection accepts a label cut short by a long address** (11 Dec 2026; found by the Drive check on the real account, the user said "go").
- Drive for desktop labels a volume `<address> - Google Drive` and cuts the whole label at 32 characters with `...` at the end. A 23-character address leaves a label such as `someone.lon@example.com - Goo...`, which did not contain ` - google`, so Setup did not offer `G:` (only the test Drive on `H:`).
- `drivecheck._address_label` now accepts a label whose text after the last ` - ` (minus a trailing `...`) is the start of "google drive". The `My Drive` folder is still required, which keeps other drives out.
- Rejected: matching any label with ` - ` (offers backup and photo drives that hold a `My Drive` folder by chance).

**211. Matched files are fingerprinted afterwards, so a match is remembered by content** (12 Dec 2026; the user asked for fingerprints of what is already on Flickr and said "go" to the plan; built 12 Dec).
- Flickr's copies can't be fingerprinted: it would mean downloading over 1 TB, Flickr refused the built original address on the free test account (HTTP 429), and a converted HEIC or a stripped upload would not hash the same as the local file. FlickrSync keeps to HEAD requests for sizes.
- Instead, a file matched certain by the strong, HEIC, video or size rule is hashed in the background after the first scan (not over 200 MB, low priority), the SHA-1 is kept on its `files` row and one `match` ledger line is written. Found while checking: the spec and the readers already have `match` lines (`docs/FOR-OTHER-APPS.md`, `shared.py`, `recovery.py`) but nothing in `flickrsync/` writes one, so the other computer never learns a metadata match. No format change.
- Chosen defaults (the user can change them): background after the first scan, not during it; 200 MB limit. Rejected: hashing at match time (slows the first run); downloading originals; hashing every file in the library whether matched or not.
- Built as `Uploader.hash_matches` and the engine job `match-hash` (every 2 minutes; held on battery, while paused, in a copied or newer-format state, and for external drives). Measured: a `match` line is 256 bytes, so 150,000 lines are 37 MB (`test_shared`). Not measured: the disk time of reading the matched files on the real library.
- Known limit: a skipped file that already has a fingerprint for another reason gets no line (no column records "line written"; adding one would be a format change). The same holds for a second copy of the same bytes whose first copy got its fingerprint another way and wrote no line.
- Code review fixes (12 Dec): the job remembers where it stopped (in memory, wrapping at the end), so rows it must skip every time (a drive that may not be read, a changed or unreadable file) can't hold up the files behind them; it writes the queued lines at the end of every run, so a crash loses at most the lines of the run in progress (a line dropped from a full queue is still lost, but the job stops at half full). The `size` rule is kept: it is the same certainty that already skips the file on this computer, and another computer's skip can only save an upload (rule 11); a match line is not edited later, so the user's way to undo a wrong match is Review.

**212. Two clone-protection fixes from the safety review** (12 Dec 2026; the user said "yes").
- The heartbeat job reads this computer's file before writing it, and a clone pause stays until FlickrSync restarts. **Why:** it read its own write back and lifted the pause at once. A restart clears it if the other copy has stopped.
- A take-over removes the temporary ID's files in Google Drive only if that ID was made on this machine. **Why:** a copied data folder's ID may belong to a running computer.
- A copied data folder that is not noticed at all is a third finding: a banner with two answers is proposed in the mockup (`PausedClone.dc.html`) and not built.

**213. A data folder from another computer asks which this is** (12 Dec 2026; the user approved the mockup).
- The banner has **This is a new computer** and **It's the same computer**; until answered nothing is uploaded and Google Drive is not used. **Why:** the difference was recorded but read nowhere, so two copies acted as one computer. Two answers, because reinstalling Windows changes the machine too.

**214. Changing the Flickr account from Setup step 5** (12 Dec 2026; the user approved the mockup). The user hit a different account on the second computer and saw no way out.
- Step 5 has **Disconnect** (asks first), says when another computer is on another account, and tells how to switch Flickr's own sign-in.
- The two refused states look different: red with numbered steps when other computers settle the account, amber with two choices when only the library list is in the way. **Why:** they read alike.
**215. `realcheck.py original` checks a hand-downloaded original** (12 Dec 2026; the user said "yes").
- It compares a file downloaded from Flickr with the photo it came from: no people data in it, and for JPEG, PNG and TIFF byte for byte what the stripper sends. It makes no request and needs no login, so it serves the real account. **Why:** the `flickr` check refuses the real data folder and any library over 2,000 items (#207), and #209 leaves one original to be looked at on Pro.
- Names given with `--name` show as `name 1`, `name 2` in the report, so it can be pasted back. A photo with no people data gives **PROVES NOTHING**, not a pass.
**216. Four faults in the moved-data-folder answers, found by the review of #212 to #214** (12 Dec 2026; the user said "yes").
- **It's the same computer** led to a clone pause, because the computer's own heartbeat still named the old machine. `identity.json` now keeps the old fingerprint (`was`), accepted until the first heartbeat is written.
- **This is a new computer** kept the old Drive test, offline tick and final check, so step 3 showed Done on an untested computer and two computers might not have seen each other's uploads. They are cleared, and Setup switches to **Adding another computer**.
- It also takes this PC's default name, and the old ID's local backups are removed (the Drive copies stay). The backup made on closing is under the new ID.

