# Limits inventory (decision #269)

Every numeric limit, cap, wait and threshold in the code, found by reading the source (module and class constants in `flickrsync/`, `flickrcommon/`, `cedarwoodcommon/`). Built for the *Limits* review that CLAUDE.md asks for (*Size a limit from real data*). **Status (20 Dec):** step 1 of 3 (the inventory) is done; step 2 (measure by family) has started (*Findings so far*); step 3 (recommend, then change) has not.

- **Why set** is what the code comment says. Where it says *not recorded*, no comment, plan section or decision gives a reason: the value was chosen before real use.
- **Verdict** is filled in per family after measuring: *keep*, *raise*, *lower* or *model* (the trial is too small to test it; a worst case is worked out instead). Empty means not measured yet.
- **Fixed** rows are set by a format or protocol, or are the safety rules (API budget, 7-day package); they are listed but not measured.
- Real data (read only, copies): `state.db`, `catalog.db`, `flickrsync.log`, the backups folder, the shared Google Drive folder.

## Intervals and job timing (75)

| Limit | Value | Where | Why set | Verdict |
|---|---|---|---|---|
| `READ_BUDGET` | `4 << 20` | cedarwoodcommon/metadata.py:36 | : Most bytes read from one file. Real headers need far less. | |
| `CACHE_S` | `30` | cedarwoodcommon/power.py:22 | not recorded | |
| `MAX_ENTRIES` | `100_000` | changefeed.py:28 | not recorded | |
| `MAX_AGE_S` | `7 * 24 * 3600` | changefeed.py:29 | not recorded | |
| `WAIT_S` | `30.0` | changefeed.py:30 | not recorded | |
| `PAGE` | `1000` | changefeed.py:31 | most changes one call returns; ``more`` says there are others | |
| `HOLD_S` | `0.2` | changefeed.py:32 | a change is shown this long after it was noted (it is committed by then, and a burst comes as one answer) | |
| `MAX_WORKERS` | `4` | engine.py:43 | not recorded | |
| `MAX_SLEEP_S` | `60.0` | engine.py:44 | a thread wakes at least this often | |
| `NOT_READY_S` | `30` | engine.py:45 | how long to wait before asking a job's gate again | |
| `BACKOFF_FIRST_S` | `60` | engine.py:46 | not recorded | |
| `BACKOFF_LAST_S` | `3600` | engine.py:47 | not recorded | |
| `PROBLEM_AFTER` | `3` | engine.py:48 | failures in a row that become a Problem | |
| `PAUSED_WAIT_S` | `15` | engine.py:49 | not recorded | |
| `IDLE_WAIT_S` | `30` | engine.py:50 | not recorded | |
| `LIMITED_WAIT_S` | `5` | engine.py:51 | not recorded | |
| `RETRY_WAIT_S` | `5` | engine.py:52 | not recorded | |
| `WAITING_MAX_S` | `60` | engine.py:53 | not recorded | |
| `JOIN_S` | `60.0` | engine.py:54 | not recorded | |
| `EXAMINE_MAX` | `1000` | engine.py:55 | most files looked at in one hashing pass | |
| `WAKE_GAP_S` | `120` | engine.py:56 | a longer gap between two ticks of a group means sleep or a clock change | |
| `STAGGER_S` | `5` | engine.py:57 | jobs that became due during a gap start this far apart | |
| `GROUP_OFFSET_S` | `2` | engine.py:58 | and each group starts a little after the one before | |
| `HEAVY_OVERDUE_S` | `6 * 3600` | engine.py:59 | a heavy job held for this long on battery runs anyway | |
| `MEMORY_EVERY_S` | `60` | engine.py:60 | how often memory use is read | |
| `RESTART_WAIT_S` | `30 * 60` | engine.py:61 | a restart waits this long for running uploads to finish, then goes ahead | |
| `EXIT_NO_TK` | `2` | folderwindow.py:10 | **Fixed**: not recorded | |
| `PROBE_WAIT_S` | `0.6` | instance.py:20 | a normal launch retries this long, because a status probe holds the lock for an instant | |
| `RESTART_WAIT_S` | `30` | instance.py:21 | a re-launched copy waits this long for the old one to let go of the lock | |
| `MB` | `1024 * 1024` | jobs.py:41 | see DECISIONS.md, DESIGN.md | |
| `SCAN_EVERY` | `30` | jobs.py:44 | --- how often each job looks (seconds); every job also has its own "is it due" test, so these are cheap checks | |
| `WATCHDOG_EVERY` | `60.0` | jobs.py:45 | not recorded | |
| `LONG_JOB_S` | `300` | jobs.py:46 | a job that has run this long is written to the log once, with where it is | |
| `FIRST_SCAN_WAIT_S` | `120` | jobs.py:47 | a folder waiting this long for its first scan is written to the log once | |
| `WATCH_ONCE_S` | `60` | jobs.py:48 | an upload-once folder with files waiting has its drive looked at this often (decision #237) | |
| `FULL_SCAN_EVERY` | `300` | jobs.py:49 | not recorded | |
| `FULL_SCAN_AFTER_S` | `6 * 3600` | jobs.py:50 | a watched folder is read in full this often (and when its drive comes back) | |
| `LIBRARY_EVERY` | `60` | jobs.py:51 | not recorded | |
| `REREAD_EVERY` | `120` | jobs.py:52 | not recorded | |
| `REREAD_HOLD_S` | `3600` | jobs.py:53 | after losing the claim, or a read that did not finish, wait this long | |
| `SNAPSHOT_IMPORT_EVERY` | `900` | jobs.py:54 | not recorded | |
| `SNAPSHOT_WRITE_EVERY` | `3600` | jobs.py:55 | not recorded | |
| `APPS_EVERY` | `60` | jobs.py:56 | not recorded | |
| `BACKUP_EVERY` | `600` | jobs.py:57 | not recorded | |
| `DRIVE_BACKUP_EVERY` | `3600` | jobs.py:58 | not recorded | |
| `DRIVE_SPACE_EVERY` | `6 * 3600` | jobs.py:59 | not recorded | |
| `DRIVES_EVERY` | `600` | jobs.py:60 | not recorded | |
| `KNOWN_DRIVES_EVERY` | `15` | jobs.py:61 | not recorded | |
| `PAUSES_EVERY` | `15` | jobs.py:62 | not recorded | |
| `RECOVERY_EVERY` | `30` | jobs.py:63 | not recorded | |
| `HEARTBEAT_EVERY` | `30` | jobs.py:64 | not recorded | |
| `LEDGERS_EVERY` | `60` | jobs.py:65 | not recorded | |
| `CLAIM_CLEAN_EVERY` | `600` | jobs.py:66 | not recorded | |
| `SETTINGS_EVERY` | `120` | jobs.py:67 | not recorded | |
| `FLUSH_EVERY` | `10` | jobs.py:68 | not recorded | |
| `ESTIMATE_EVERY` | `300` | jobs.py:69 | see KNOWN-ISSUES-DETAIL.md | |
| `ACTIVITY_EVERY` | `30` | jobs.py:70 | not recorded | |
| `CHECK_EVERY` | `10` | jobs.py:71 | not recorded | |
| `CHECK_LIMIT` | `200` | jobs.py:72 | not recorded | |
| `REVIEW_HASH_EVERY` | `60` | jobs.py:73 | not recorded | |
| `MATCH_HASH_EVERY` | `120` | jobs.py:74 | fingerprinting files that matched Flickr (decision #211) | |
| `CLAIM_EVERY` | `10` | jobs.py:75 | not recorded | |
| `RECOVER_EVERY` | `120` | jobs.py:76 | not recorded | |
| `HOUSEKEEPING_EVERY` | `3600` | jobs.py:77 | not recorded | |
| `IDLE_HOUSEKEEPING_EVERY` | `1800` | jobs.py:78 | not recorded | |
| `HOUSEKEEPING_GAP_S` | `22 * 3600` | jobs.py:80 | not recorded | |
| `SECONDS_PER_DAY` | `86400` | jobs.py:83 | **Fixed**: not recorded | |
| `TIMEOUT_S` | `300` | pickfolder.py:29 | a dialog nobody answers is closed after this long | |
| `MAX_PATH` | `1024` | pickfolder.py:30 | not recorded | |
| `EXIT_NO_TK` | `2` | pickfolder.py:35 | **Fixed**: the child could not use tkinter (the same number as ``folderwindow.EXIT_NO_TK``) | |
| `GB` | `1 << 30` | services.py:46 | see DECISIONS.md, KNOWN-ISSUES-DETAIL.md | |
| `VOLUME_TTL_S` | `600` | services.py:48 | how long a volume lookup (mount point) is remembered | |
| `BUDGET_WAIT_S` | `60` | services.py:49 | how long an upload waits when this computer's hourly API allowance is used up | |
| `SETUP_CHECK_S` | `10` | services.py:57 | how long the answer is kept (a Setup button drops it at once) | |
| `STALE_CHECK_S` | `60` | services.py:58 | how often the library list is looked at for a shared folder that stopped syncing | |

## Uploading: pace, retries, claims, budget (78)

| Limit | Value | Where | Why set | Verdict |
|---|---|---|---|---|
| `MAX_API_REPLY` | `16 << 20` | flickrcommon/flickrclient.py:49 | decompressed bytes of one API reply | |
| `MAX_SMALL_REPLY` | `64 << 10` | flickrcommon/flickrclient.py:50 | upload and login replies | |
| `BACKOFF_START` | `60` | flickrcommon/flickrclient.py:51 | not recorded | |
| `BACKOFF_MAX` | `3600` | flickrcommon/flickrclient.py:52 | not recorded | |
| `HEAD_MIN_INTERVAL` | `0.1` | flickrcommon/flickrclient.py:53 | at most 10 requests a second to the image servers | |
| `MAX_IMAGE` | `20 << 20` | flickrcommon/flickrclient.py:54 | the largest picture downloaded to be compared | |
| `UNKNOWN_SIZE` | `-1` | flickrcommon/flickrclient.py:55 | from :meth:`FlickrClient.head_size`: the original isn't there | |
| `READ_RETRIES` | `2` | flickrcommon/flickrclient.py:56 | not recorded | |
| `UNKNOWN_CODE` | `-1` | flickrcommon/flickrclient.py:98 | a failure reply with no usable error code (Flickr's own codes are 0 and up) | |
| `BUDGET` | `2500` | budget.py:16 | calls an hour, all computers together | |
| `RESERVE_MAX` | `200` | budget.py:17 | an idle computer keeps up to this many calls ready (R = min(200, F / 2)) | |
| `ONLINE_S` | `600` | budget.py:18 | a heartbeat under 10 minutes old means online | |
| `HOUR_S` | `3600` | budget.py:19 | **Fixed**: not recorded | |
| `UNREACHABLE_CALLS` | `300` | budget.py:20 | calls an hour while the shared folder can't be reached (catalog refreshes only) | |
| `WARN_COMPUTERS` | `10` | budget.py:21 | above this the dashboard warns that shares are getting small | |
| `PAGE_SIZE` | `500` | flickr.py:27 | **Fixed**: not recorded | |
| `WINDOW_S` | `600` | parallel.py:28 | how often the automatic level is judged | |
| `GAIN` | `1.15` | parallel.py:29 | a step up must make uploads at least this much faster | |
| `SATURATED` | `0.75` | parallel.py:30 | ... and each upload may not slow below this share of its earlier speed | |
| `COOLDOWN_S` | `1800` | parallel.py:31 | after an error or a 429, back at 1 for this long | |
| `PROBE_BACKOFF_S` | `3600` | parallel.py:32 | after a step down, don't try the next level again for this long unless level 1 is known | |
| `LARGE_BYTES` | `20 << 20` | parallel.py:33 | not recorded | |
| `REMOVABLE_MAX` | `2` | parallel.py:34 | not recorded | |
| `MAX_LEVEL` | `4` | parallel.py:35 | not recorded | |
| `START_LEVEL` | `2` | parallel.py:36 | not recorded | |
| `HEARTBEAT_MIN_S` | `60` | shared.py:32 | a changed heartbeat is written at most this often | |
| `HEARTBEAT_MAX_S` | `240` | shared.py:33 | an unchanged one is still rewritten this often | |
| `CLAIM_KEEP_DAYS` | `2` | shared.py:34 | an owner deletes its own claim files older than this | |
| `CLAIM_TTL_S` | `6 * 3600` | shared.py:35 | a claim not renewed for this long has lapsed | |
| `STARTED_HOLD_S` | `24 * 3600` | shared.py:36 | another computer's unfinished upload holds the file this long (and while claimed) | |
| `STALE_MARGIN_S` | `15 * 60` | shared.py:37 | an upload this much newer than its computer's heartbeat here: files aren't arriving | |
| `STALE_LOOK_S` | `24 * 3600` | shared.py:38 | ... only uploads this recent are looked at | |
| `STALE_NEWEST` | `5000` | shared.py:39 | ... among this many of the library's newest items | |
| `PEER_STARTED_KEEP_S` | `2 * 86400` | shared.py:40 | "upload started" rows of other computers are dropped after this | |
| `PEER_DONE_KEEP_S` | `30 * 86400` | shared.py:41 | ... "upload finished" rows after this (the library list has them by then) | |
| `MAX_FORGOTTEN` | `200` | shared.py:46 | not recorded | |
| `INACTIVE_S` | `30 * 86400` | shared.py:49 | a computer not seen for this long no longer says which account is in use | |
| `MAX_SEEN_TOKENS` | `5` | shared.py:92 | not recorded | |
| `ECHO_TTL_S` | `3600` | shared.py:133 | a test token is published, and echoed, for this long at most | |
| `MAX_ROWS` | `20` | takeover.py:35 | not recorded | |
| `PACKAGE_VERSION` | `1` | transfer.py:45 | not recorded | |
| `EXPIRY_S` | `7 * 86400` | transfer.py:46 | not recorded | |
| `MAX_MEMBER` | `4 << 30` | transfer.py:48 | a package member bigger than this is refused | |
| `MAX_MEMBERS` | `5000` | transfer.py:49 | ... and so is a package with more members than this | |
| `MAX_TOTAL` | `16 << 30` | transfer.py:50 | not recorded | |
| `CLAIM_AHEAD` | `100` | uploader.py:48 | files claimed ahead of the upload queue at most | |
| `READY_MAX` | `50` | uploader.py:49 | claimed files that won and wait for their turn | |
| `RENEW_S` | `2 * 3600` | uploader.py:50 | our claim is written again this often (it lapses after 6 hours) | |
| `REMAKE_S` | `4 * 3600` | uploader.py:51 | one not written for this long (sleep, shutdown, a restore) starts over | |
| `DEFERRED_LOOK_S` | `600` | uploader.py:52 | files left to another computer are looked at again this often | |
| `DEFERRED_BATCH` | `200` | uploader.py:53 | ... this many at a time | |
| `CLAIM_PASS_S` | `30` | uploader.py:54 | a claim pass ends after this long (picture downloads), so claims are written promptly | |
| `PICTURE_FAILS_PER_PASS` | `3` | uploader.py:55 | failed picture downloads that end a claim pass (decision #220) | |
| `PICTURE_WAIT_S` | `30 * 60` | uploader.py:56 | a file whose picture download failed is left alone this long | |
| `PICTURE_WAIT_MAX` | `500` | uploader.py:57 | files remembered as waiting for that; the oldest go first | |
| `RETRY_MAX` | `500` | uploader.py:58 | see FIXES-BEFORE-1.0.md | |
| `RETRY_FIRST_S` | `60` | uploader.py:59 | not recorded | |
| `RETRY_LAST_S` | `3600` | uploader.py:60 | not recorded | |
| `DEFERRED_S` | `300` | uploader.py:61 | a file on a drive that doesn't answer is looked at again after this long | |
| `LEDGER_BACKLOG` | `500` | uploader.py:62 | not recorded | |
| `UNREAD_PER_FOLDER` | `5` | uploader.py:63 | after this many unreadable files in one look, the folder is left until the next | |
| `LEDGER_BATCH_S` | `10` | uploader.py:64 | "upload finished" and "failed" lines are written at most this often (decision #77) | |
| `RECOVER_WAIT_S` | `30 * 60` | uploader.py:66 | an interrupted upload not yet in the library list may still be on its way to appearing | |
| `RECOVER_GIVE_UP_S` | `6 * 3600` | uploader.py:67 | ... and one that can't be confirmed after this long goes to Problems | |
| `HASH_CHUNK` | `1 << 20` | uploader.py:68 | not recorded | |
| `STAT_TRIES` | `12` | uploader.py | tries in a row, 5 minutes apart, with a file's size and time unreadable while its drive is there, before it is a Problem (decision #274) | no data: none was seen |
| `LOST_TRIES` | `6` | uploader.py | sends Flickr never confirmed before the user decides (decision #274) | of 364 files one lost answers, 4 times, then succeeded |
| `COUNTS_MAX` | `500` | uploader.py | files remembered for each of those two counts (under 50 KB) | |
| `MISMATCH_TRIES` | `3` | uploader.py | times in a row a file's content isn't what was fingerprinted before it is a Problem (decision #277) | no data: look again later |
| `MISMATCH_MAX` | `500` | uploader.py | files remembered for that; the oldest go first | |
| `MATCH_HASH_MAX` | `200 << 20` | uploader.py:69 | a matched file over this size is not fingerprinted afterwards (decision #211) | |
| `MESSAGE_MAX` | `200` | uploader.py:71 | not recorded | |
| `MAX_CODE_TRIES` | `6` | uploader.py:84 | not recorded | |
| `GIVE_WAY_TRIES` | `6` | uploader.py:87 | : is released and the file waits ``GIVE_WAY_S`` before we claim it again, so another computer can take it. | |
| `GIVE_WAY_S` | `3600` | uploader.py:88 | not recorded | |
| `MAX_FILES_PER_CALL` | `5000` | uploadrequests.py:27 | not recorded | |
| `MAX_WAITING_PER_APP` | `50_000` | uploadrequests.py:28 | not recorded | |
| `MAX_NOTE` | `200` | uploadrequests.py:29 | not recorded | |
| `MAX_CONFIRMED_PER_CALL` | `10` | uploadrequests.py:31 | : Files deleted on Flickr that one call may confirm: each is read once to fingerprint it, in the call. | |
| `KEEP_DONE_DAYS` | `7` | uploadrequests.py:32 | a finished request's record is dropped after this | |
| `KEEP_ANY_DAYS` | `90` | uploadrequests.py:33 | and any request's, whatever its files are doing | |
| `KEEP_FILES_DAYS` | `365` | uploadrequests.py:34 | a finished requested file's row is kept this long, so a lookup still answers for it | |
| `LISTED_REQUESTS` | `50` | uploadrequests.py:35 | how many requests the Folders tab lists | |

## Matching and pictures (70)

| Limit | Value | Where | Why set | Verdict |
|---|---|---|---|---|
| `VIDEO_WINDOW` | `26 * 3600` | flickrcommon/match.py:51 | : Videos: the local date is the container's UTC time; Flickr's is wall-clock. | |
| `VIDEO_STEP` | `15 * 60` | flickrcommon/match.py:52 | time zones are whole quarter-hours (decision #262) | |
| `VIDEO_STEP_SLACK` | `2` | flickrcommon/match.py:53 | seconds a video's two dates may be off a whole step (one real .MOV was 1 s off) | |
| `MAX_COMPARES` | `100` | flickrcommon/match.py:56 | : library was 59. A candidate beyond the limit goes to review. | |
| `NAME_ONLY_WINDOW` | `48 * 3600` | flickrcommon/match.py:58 | : A name-only photo match dated further than this from the local file is weak. | |
| `UPLOAD_TIME_SLACK` | `14 * 3600` | flickrcommon/match.py:60 | : A date this close to the upload time was filled in by Flickr (any time zone). | |
| `MAX_PAGES` | `8` | catalog.py:40 | : A window with more pages than this is split (500 items per page). | |
| `REFRESH_INTERVAL` | `300` | catalog.py:42 | : Refresh at most this often (seconds), and re-read the whole library this often. | |
| `FULL_READ_INTERVAL` | `7 * 86400` | catalog.py:43 | not recorded | |
| `OVERLAP` | `6 * 3600` | catalog.py:45 | : A refresh starts this far before the watermark, because new uploads can take a while to be listed. | |
| `GRACE` | `3600` | catalog.py:47 | : Items uploaded this recently are never tombstoned by a re-read (they may not be listed yet). | |
| `SUSPICIOUS_SHARE` | `0.2` | catalog.py:50 | : items is treated as a bad read (an API hiccup), not as deletions. | |
| `SUSPICIOUS_MIN` | `100` | catalog.py:51 | not recorded | |
| `MAX_ALIASES` | `5` | catalog.py:53 | : At most this many earlier values are kept per item. | |
| `CANDIDATE_LIMIT` | `40` | catalog.py:55 | : Most candidates returned for one local file. | |
| `SECRETS_MISSING_SHARE` | `0.01` | catalog.py:157 | : A snapshot counts as carrying the secrets when at most this share of photos lacks one (items uploaded since the read). | |
| `QUALITY` | `95` | heic.py:19 | not recorded | |
| `THUMB_QUALITY` | `80` | heic.py:20 | not recorded | |
| `ORIENTATION_TAG` | `0x0112` | heic.py:21 | **Fixed**: not recorded | |
| `MAX_PIXELS` | `150_000_000` | heic.py:23 | : Refuse absurd pictures before decoding (a 200-megapixel image is ~800 MB decoded). | |
| `FULL_MAX_PIXELS` | `60_000_000` | heic.py:24 | a larger HEIC or TIFF isn't decoded to be looked at full size | |
| `HeicInstaller.OUTPUT_LINES` | `200` | heicinstall.py:96 | not recorded | |
| `SCORES_MAX` | `2000` | matcher.py:51 | scores kept in memory, so a file checked again (claim, upload) doesn't download again | |
| `NOTES_PRUNE_EVERY` | `500` | matcher.py:52 | how many notes are written between checks of the table's cap | |
| `PASS_S` | `60` | matcher.py:53 | a checking pass that downloads pictures ends after this long, so claims aren't held up | |
| `FAILS_TO_HOLD` | `3` | matcher.py:54 | failed downloads in a row (or one "too many requests") before no more are tried for a while | |
| `HOLD_S` | `5 * 60` | matcher.py:55 | not recorded | |
| `BAD_PICTURE_TRIES` | `5` | matcher.py:56 | a picture the server keeps failing on (5xx) is then "can't be compared" | |
| `BAD_PICTURES_MAX` | `500` | matcher.py:57 | not recorded | |
| `WAIT` | `-1` | matcher.py:58 | **Fixed**: from ``recheck``: a download failed, so the file isn't to be sent yet | |
| `REVIEW_RULE` | `228` | matcher.py:59 | **Fixed**: the matching change after which files already in Review are checked once more | |
| `UNREAD_TRIES` | `6` | matcher.py:70 | a file that can't be read is a Problem after this many tries (decision #162) | |
| `UNREAD_FIRST_S` | `60` | matcher.py:71 | the wait after the first failure; it doubles each time | |
| `UNREAD_MAX` | `500` | matcher.py:72 | files being counted at once | |
| `UNREAD_STALE_S` | `3600` | matcher.py:73 | an entry not looked at this long after it was due can make room | |
| `DRY_RUN_HASH_MAX` | `20 << 20` | matcher.py:134 | files up to this size are fingerprinted for the dry run (the rest skip that part) | |
| `MAX_NAMES` | `100` | people.py:26 | not recorded | |
| `MAX_NAME` | `64` | people.py:27 | not recorded | |
| `PADDED` | `8192` | people.py:28 | bytes of the list before locking: its length, the names, then zeros | |
| `SIDE` | `128` | pictures.py:18 | not recorded | |
| `DIFFERENT_AT` | `12` | pictures.py:19 | a score this high or higher is a different picture (measured: same 0.2 to 1.0, others 16 or more) | |
| `PAGE_SIZE` | `10` | review.py:25 | **Fixed**: files per page: each shows a preview, and the previews are made on demand | |
| `MAX_PAGE` | `1000` | review.py:26 | not recorded | |
| `THUMB_CACHE_MAX` | `50` | review.py:27 | previews kept in memory (PLAN.md -> *Memory*); never saved to disk | |
| `RAW_PREVIEW_MAX` | `4 << 20` | review.py:28 | without Pillow, a plain JPEG, PNG or GIF this small is sent as it is | |
| `BULK_MAX` | `500` | review.py:29 | decisions made in one bulk request | |
| `BULK_SECONDS` | `20` | review.py:30 | ... or this long, whichever is first; the answer says how many are left | |
| `READ_BATCH` | `20_000` | review.py:31 | lines of the other computers' files read at a time, before a Skipped-tab choice | |
| `LISTED_AFTER_S` | `86400` | review.py:32 | a full library read this long after an upload would have listed it | |
| `FULL_CHUNK` | `64 << 10` | review.py:35 | a JPEG, PNG or GIF is sent in pieces this size | |
| `TAGS_NEWS_DAYS` | `7` | scanner.py:40 | how long a tag change made on another computer stays marked (decision #112) | |
| `MOVED_DAYS` | `7` | scanner.py:41 | how long *Moved from J: to K:* stays on a folder's row (decision #239) | |
| `RECENT_SECONDS` | `120` | scanner.py:42 | files newer than this wait for the next scan | |
| `MAX_HEADER` | `8 * 1024 * 1024` | strip.py:54 | header bytes held in memory at most | |
| `MAX_SEGMENT` | `65533` | strip.py:55 | **Fixed**: the most a JPEG segment can hold after its 2 length bytes | |
| `MAX_IFD_BYTES` | `16 * 1024 * 1024` | strip.py:469 | **Fixed**: not recorded | |
| `MAX_IFDS` | `256` | strip.py:470 | **Fixed**: not recorded | |
| `MAX_DISMISSED` | `200` | suggestions.py:18 | the oldest is dropped (PLAN.md -> *Storage*) | |
| `MAX_ROWS` | `100` | suggestions.py:19 | the most the card holds | |
| `MAX_CHECKED` | `500` | suggestions.py:20 | the most folders remembered as there or not | |
| `RECHECK_S` | `600` | suggestions.py:21 | how long a drive's volume ID, or whether a folder is on it, is remembered | |
| `RETRY_S` | `60` | suggestions.py:22 | a drive that couldn't be read (an empty card reader) is asked again after this | |
| `LISTS_TTL_S` | `15` | views.py:32 | not recorded | |
| `RECENT_N` | `10` | views.py:33 | not recorded | |
| `PROBLEMS_N` | `20` | views.py:34 | not recorded | |
| `ACTIVITY_N` | `25` | views.py:35 | not recorded | |
| `PAGE_SIZE` | `50` | views.py:36 | **Fixed**: not recorded | |
| `MAX_OFFSET` | `10_000` | views.py:37 | paging stops here; filters, search and the CSV reach the rest | |
| `CSV_CHUNK` | `1000` | views.py:38 | not recorded | |
| `RESOURCE_EVERY_S` | `5` | views.py:68 | memory and CPU are measured at most this often (decision #189) | |

## Storage, retention and backups (62)

| Limit | Value | Where | Why set | Verdict |
|---|---|---|---|---|
| `KEEP_WITH_CATALOG` | `2` | backup.py:44 | only this many of the newest backups keep ``catalog.db`` | |
| `PROTECT_NEWEST` | `2` | backup.py:45 | the newest verified backups are never removed | |
| `OVERDUE_S` | `6 * 3600` | backup.py:46 | on battery a backup waits, unless the last good one is older than this | |
| `RETRY_AFTER_FAIL_S` | `15 * 60` | backup.py:47 | not recorded | |
| `PROBLEM_AFTER` | `2` | backup.py:48 | failed backups in a row that become a Problem | |
| `TEST_RESTORE_EVERY_S` | `7 * 86400` | backup.py:49 | not recorded | |
| `DAY` | `86400` | backup.py:50 | not recorded | |
| `REQUEST_MAX_AGE_S` | `120` | backuptab.py:29 | an old request (the restart never happened) is thrown away, not carried out later | |
| `SAMPLE_ROWS` | `500` | backuptab.py:30 | rows read per table to estimate its size | |
| `SIZES_TTL_S` | `60` | backuptab.py:31 | database and folder sizes are measured at most this often | |
| `INTERVALS` | `(1, 3, 4, 6, 12, 24)` | backuptab.py:32 | not recorded | |
| `APPLICATION_ID` | `0x464C5359` | db.py:36 | **Fixed**: "FLSY" | |
| `STATE_VERSION` | `9` | db.py:37 | 9: match_notes (decision #227); 8: api_requests and api_request_files (decision #180); 7: own_claims, and peer_claims one row per file and c | |
| `CATALOG_VERSION` | `2` | db.py:38 | 2: photos.secret (decision #108) | |
| `JOURNAL_LIMIT` | `64 << 20` | db.py:39 | not recorded | |
| `WORKING_MAX` | `4` | db.py:78 | not recorded | |
| `MATCH_NOTES_MAX` | `50_000` | db.py:184 | rows kept; the oldest go first | |
| `PENDING_MAX` | `100_000` | db.py:554 | : makes every app's cursor reset instead. | |
| `RAW_STATS_DAYS` | `14` | db.py:775 | not recorded | |
| `DAILY_STATS_DAYS` | `365` | db.py:776 | not recorded | |
| `ACTIVITY_DAYS` | `90` | db.py:777 | not recorded | |
| `MAX_EVENTS` | `2000` | db.py:778 | not recorded | |
| `COMPACT_FREE_FRACTION` | `0.20` | db.py:779 | not recorded | |
| `KEEP` | `4` | drivebackup.py:35 | **Fixed**: not recorded | |
| `EVERY_S` | `7 * 86400` | drivebackup.py:36 | not recorded | |
| `SLOT_HOUR` | `3` | drivebackup.py:37 | not recorded | |
| `RETRY_AFTER_FAIL_S` | `3600` | drivebackup.py:38 | not recorded | |
| `TAKEOVER_SILENT_S` | `24 * 3600` | drivebackup.py:40 | not recorded | |
| `ECHO_WAIT_S` | `600` | drivecheck.py:32 | how long "Seen by another computer" waits before it judges | |
| `INDEX_MIN_INTERVAL` | `7 * 24 * 3600` | drives.py:37 | weekly (decision #77) | |
| `INDEX_USER_VERSION` | `1` | drives.py:38 | not recorded | |
| `COMPACT_MIN_LINES` | `20` | drives.py:39 | not recorded | |
| `CHECK_EVERY_S` | `6 * 3600` | drivespace.py:29 | not recorded | |
| `HISTORY_DAYS` | `30` | drivespace.py:30 | not recorded | |
| `GB` | `1 << 30` | drivespace.py:32 | see DECISIONS.md, KNOWN-ISSUES-DETAIL.md | |
| `MB` | `1 << 20` | drivespace.py:33 | see DECISIONS.md, DESIGN.md | |
| `ALMOST_BYTES` | `1 * GB` | drivespace.py:35 | not recorded | |
| `MARGIN_BYTES` | `500 * MB` | drivespace.py:36 | left over after the next Drive copy | |
| `LOCAL_LIMIT` | `600 * 1024 * 1024` | footprint.py:31 | the footprint test's limit for the data folder | |
| `STATE_LIMIT` | `45 * 1024 * 1024` | footprint.py:32 | the size-budget test's limit for state.db | |
| `CATALOG_LIMIT` | `35 * 1024 * 1024` | footprint.py:33 | ... and for catalog.db | |
| `DRIVE_LIMIT_PER_COMPUTER` | `250 * 1024 * 1024` | footprint.py:34 | not recorded | |
| `MAX_BYTES` | `5 * 1024 * 1024` | log.py:16 | not recorded | |
| `BACKUPS` | `4` | log.py:17 | plus the current file: 5 files of 5 MB | |
| `KEEP_DAMAGED_S` | `30 * 86400` | recovery.py:47 | not recorded | |
| `REPLAY_SLACK_S` | `60` | recovery.py:48 | ledger lines this much older than the backup are replayed too (harmless: it is idempotent) | |
| `REPLAY_CHUNK` | `500` | recovery.py:49 | lines applied in one transaction | |
| `MIN_AGE_S` | `7 * 24 * 3600` | snapshots.py:21 | no new snapshot while one is younger than this (weekly: decision #77) | |
| `GAP_S` | `120` | stats.py:58 | no tick for this long means the computer was off or asleep, or the app was closed | |
| `FLUSH_S` | `300` | stats.py:59 | not recorded | |
| `DAY_S` | `86400` | stats.py:145 | **Fixed**: not recorded | |
| `SPEED_WINDOW_S` | `7 * DAY_S` | stats.py:146 | not recorded | |
| `RUN_WINDOW_S` | `14 * DAY_S` | stats.py:147 | not recorded | |
| `HALF_LIFE_S` | `2 * DAY_S` | stats.py:148 | not recorded | |
| `MIN_UPLOADS` | `20` | stats.py:149 | not recorded | |
| `MIN_RUNNING_S` | `3600` | stats.py:150 | not recorded | |
| `MIN_SHARE_ROWS` | `20` | stats.py:151 | fewer rows of one kind than this: use both kinds together | |
| `CALLS_PER_UPLOAD` | `2` | stats.py:152 | not recorded | |
| `MIN_ACTIVE_HOURS` | `6` | stats.py:153 | for the range | |
| `ACTIVE_HOUR_S` | `600` | stats.py:154 | **Fixed**: not recorded | |
| `MAX_CONCURRENCY` | `4` | stats.py:155 | not recorded | |
| `PER_DAY` | `5` | stats.py:156 | not recorded | |

## Memory (7)

| Limit | Value | Where | Why set | Verdict |
|---|---|---|---|---|
| `CACHE_S` | `5` | cedarwoodcommon/memory.py:20 | not recorded | |
| `MB` | `1024 * 1024` | memwatch.py:19 | see DECISIONS.md, DESIGN.md | |
| `LIMIT_BYTES` | `400 * MB` | memwatch.py:20 | not recorded | |
| `HOLD_S` | `10 * 60` | memwatch.py:21 | not recorded | |
| `COOLDOWN_S` | `3600` | memwatch.py:22 | not recorded | |
| `WINDOW_S` | `24 * 3600` | memwatch.py:23 | not recorded | |
| `PROBLEM_AFTER` | `3` | memwatch.py:24 | restarts in the window that become a Problem | |

## Local API, dashboard and other apps (35)

| Limit | Value | Where | Why set | Verdict |
|---|---|---|---|---|
| `STATUS_FRESH_SECONDS` | `120` | cedarwoodcommon/apps.py:31 | : A status older than this counts as idle (the app may have crashed). Spec 11.8. | |
| `STATUS_MIN_INTERVAL` | `60` | cedarwoodcommon/apps.py:33 | : Apps replace status.json at most this often. Spec 11.8. | |
| `DRIVE_TURN_MAX_WAIT` | `30 * 60` | cedarwoodcommon/apps.py:35 | : How long to wait for another app that's busy with a removable drive. Spec 11.8. | |
| `MAX_LINE_BYTES` | `1 << 20` | cedarwoodcommon/files.py:40 | : Longest JSON line a reader accepts. Longer lines are skipped as invalid. | |
| `MAX_JSON_FILE_BYTES` | `4 << 20` | cedarwoodcommon/files.py:42 | : Largest ``.json`` file :func:`read_json` will load. | |
| `HEAD_BYTES` | `64` | cedarwoodcommon/files.py:336 | not recorded | |
| `PAIRING_TTL` | `10 * 60` | cedarwoodcommon/localapi.py:28 | not recorded | |
| `MAX_PENDING_PAIRINGS` | `5` | cedarwoodcommon/localapi.py:29 | not recorded | |
| `MAX_PAIRED_APPS` | `20` | cedarwoodcommon/localapi.py:30 | not recorded | |
| `MAX_UNKNOWN_CHECKS` | `200` | cedarwoodcommon/localapi.py:367 | files not in the app's records that one call may check | |
| `LOOKUP_CACHE_MAX` | `5000` | cedarwoodcommon/localapi.py:368 | not recorded | |
| `LOOKUP_CACHE_TTL` | `30.0` | cedarwoodcommon/localapi.py:369 | seconds | |
| `MAX_CONCURRENT_LOOKUPS` | `2` | cedarwoodcommon/localapi.py:370 | not recorded | |
| `UNKNOWN_CHECKS_PER_S` | `50` | cedarwoodcommon/localapi.py:371 | for ``RateLimiter(UNKNOWN_CHECKS_PER_S, burst)``; cost = files checked | |
| `SNAPSHOT_USER_VERSION` | `1` | flickrcommon/exchange.py:533 | not recorded | |
| `SNAPSHOT_FORMAT_MINOR` | `7` | flickrcommon/exchange.py:535 | 6: photos.secret (spec v1.7); 7: restore_computer decision lines (spec v1.8) | |
| `MAX_PATH` | `1024` | api.py:19 | not recorded | |
| `MAX_LOOKUP_FILES` | `1000` | localapi.py:36 | not recorded | |
| `CHECK_BUDGET_S` | `5.0` | localapi.py:37 | how long one lookup call may spend reading unknown files; the rest are asked for again | |
| `MAX_WAITING_CALLS` | `3` | localapi.py:38 | change-feed calls waiting at once (one per app, and the server has 8 connections in all) | |
| `MAX_BODY` | `4 << 20` | localapi.py:39 | 5,000 upload requests of long paths fit (9e-2) | |
| `PAIR_MAX_BODY` | `4096` | localapi.py:40 | a pairing request is a few lines, and needs no token | |
| `CALL_RATE` | `(10.0, 20.0)` | localapi.py:42 | : Calls per second one app may make to one endpoint (a burst of 20 first). A pairing answer is polled every 2 s. | |
| `POLL_RATE` | `(0.5, 3.0)` | localapi.py:43 | not recorded | |
| `POLL_INTERVAL` | `15 * 60` | otherapps.py:34 | other apps' files are read at start-up and this often | |
| `CHUNK` | `500` | otherapps.py:39 | **Fixed**: lines applied in one transaction | |
| `DIR_LIST_MIN` | `20` | otherapps.py:40 | moves into one folder before it is listed instead of each file being checked | |
| `LOCAL_POLL_INTERVAL` | `15 * 60` | otherapps.py:231 | local exchange files are read at start-up and this often (as for the others) | |
| `POLL_S` | `0.5` | server.py:39 | how soon the serving thread notices it should stop (the tests shorten it) | |
| `MAX_BODY` | `1 << 20` | server.py:42 | not recorded | |
| `API_MAX_BODY` | `4 << 20` | server.py:43 | the local API's limit: 5,000 requested files with long paths | |
| `MAX_CONNECTIONS` | `8` | server.py:44 | not recorded | |
| `SOCKET_TIMEOUT_S` | `15` | server.py:57 | not recorded | |
| `DOWNLOAD_MAX_S` | `600` | server.py:58 | a download that is still going after this long is ended | |
| `DRAIN_MAX` | `1 << 16` | server.py:59 | a refused POST's body up to this size is read first; a larger one just ends the connection | |

## Setup and video (17)

| Limit | Value | Where | Why set | Verdict |
|---|---|---|---|---|
| `ZIP_SIZE` | `171_076_505` | ffmpegsetup.py:32 | **Fixed**: not recorded | |
| `KEEP` | `(("bin/ffmpeg.exe", "ffmpeg.exe", 134_102_528), ` | ffmpegsetup.py:36 | **Fixed**: : What is kept from the zip: (path in the zip, file name kept, exact size). | |
| `CHUNK` | `1 << 20` | ffmpegsetup.py:39 | **Fixed**: not recorded | |
| `SPARE_BYTES` | `20 << 20` | ffmpegsetup.py:40 | free space wanted beyond the zip and the unpacked exe | |
| `TIMEOUT_SECONDS` | `60` | ffmpegsetup.py:42 | not recorded | |
| `VERSION_TIMEOUT_SECONDS` | `20` | ffmpegsetup.py:43 | not recorded | |
| `FfmpegInstaller.OUTPUT_LINES` | `50` | ffmpegsetup.py:97 | not recorded | |
| `START_STEP` | `12` | setupcheck.py:35 | **Fixed**: **Start upload now** (decision #143) | |
| `MIN_PYTHON` | `(3, 14)` | setupcheck.py:36 | **Fixed**: not recorded | |
| `HEALTH_EVERY_S` | `86400` | setupcheck.py:37 | not recorded | |
| `ECHO_WAIT_S` | `600` | setupcheck.py:38 | how long the "seen by another computer" check waits | |
| `MIN_FREE_MEMORY` | `200 << 20` | setupcheck.py:39 | for HEIC conversion (final check) | |
| `REQUIRED_STEPS` | `(1, 3, 4, 5, 6, 7, 8, 9)` | setupcheck.py:44 | **Fixed**: not recorded | |
| `TOTAL_STEPS` | `12` | setuptab.py:22 | **Fixed**: not recorded | |
| `PROGRESS_KEEP_S` | `30` | setuptab.py:25 | the tab bar's "7/10" is recomputed at most this often | |
| `HEAD_TRIES` | `5` | setuptab.py:26 | library photos the final check may ask the image server about | |
| `BEFORE` | `((1, "Python 3.14 or newer"), (3, "Video support` | setuptab.py:32 | : "Before uploads can start" (a side card): the required steps, in the words of the mockup. | |

## Findings so far (step 2, started 20 Dec 2026)

Measured on a read-only copy of the real databases on PC 1 (`state.db` 233 KB, `catalog.db` 47.8 MB). The trial is small: 376 files in `state.db`, 425 upload records over about 7 days, one drive folder.

- **The size budgets were modelled for 200,000 library items; the real library has 332,697.** `catalog.db` is 47.8 MB, about 144 bytes per photo, against a budget of 35 MB (`footprint.CATALOG_LIMIT`; `plan/06`). At 144 bytes a library of 500,000 photos needs about 72 MB. The budget, the 200k model in the size-budget and footprint tests, and the 600 MB data-folder limit (`LOCAL_LIMIT`) all need sizing again. Verdict for step 3: **raise**, sized from 144 bytes per photo with a growth buffer.
- **`state.db` is tiny today** (233 KB against a 45 MB budget): 376 files, 425 upload records, 565 activity hours. Its budget can't be tested by this trial; **model** it from the real per-row sizes.
- **Upload sizes:** median 2.2 MB, 90th percentile 4.8 MB, 99th 80.8 MB, largest seen 257 MB. The 34 videos in the drive folder run up to 269 MB (the longest, 199 s).
- **Upload speed** (uploads over 0.5 s, n = 282): 10th percentile 0.83 MB/s, median 1.45, 90th 3.54, best 37. The upload step itself takes a median 1.4 s, 99th percentile 3.5 s, worst 19 s. Flickr's own wait after an upload (`wait_ms`) is a median 1.7 s, 99th percentile 4.2 s, worst 8.1 s.
- **Hashing and checking:** hashing a file takes a median 16 ms, 99th percentile 1.4 s, worst 9.7 s; the Flickr check a median 3 ms, 99th percentile 141 ms, worst 1 s. Nothing here is near a timeout.
- **Still to measure (next):** the 12 matching thresholds against the 53 `match_notes` and the 16 `decisions`; the claim wait, retry and backoff values against the log; the parallel-upload levels; memory against the log; the shared-folder file sizes; the local API limits (no real caller has used it yet, so those must be modelled).
