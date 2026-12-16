## Multiple computers (n)

**Why not put the database on Google Drive.** SQLite relies on file locks that Google Drive doesn't share between computers. Simultaneous writes or mid-write syncs can corrupt it, and Drive creates "[Conflict]" copies the app would never read. Sync delay also means a shared database wouldn't prevent the same new photo being uploaded twice. Instead, each computer keeps its working database locally and shares only files that are safe to sync.

**One FlickrSync folder in Google Drive, chosen by you.**
- In Setup step 3 you choose **where in Google Drive** FlickrSync keeps its files, e.g. `My Drive` or `My Drive/Apps`. FlickrSync creates a base folder named **`FlickrSync`** there, with every subfolder it needs. You never create or name subfolders yourself.
- **Other computers** choose the same location (or the `FlickrSync` folder itself). FlickrSync finds the existing `FlickrSync` folder and uses it; it never creates a second one. If the chosen location has no `FlickrSync` folder while other computers' heartbeats are expected, Setup says so instead of creating an empty one.
- The location is a **This computer** setting, because the Drive letter or mount path differs between computers (`G:\My Drive\…` on Windows, `~/Library/CloudStorage/GoogleDrive-…/My Drive/…` on macOS).
- Subfolders are created when first needed, so a later version can add one without any setup step.

```
<chosen location>/FlickrSync/
  shared/        Available offline on every computer, so reads are instant: heartbeats, upload history,
                 claims, Review decisions, shared settings, known drives, library snapshot
  backups/       Online-only: each computer's weekly backup copies
  export/        Online-only: one-time new-computer packages
  drive-index/   Online-only: file lists of external drives
```

- Only `shared/` must be set to **Available offline**. The rest stay **online-only**, so no computer downloads another computer's backups, packages or drive lists unless it needs one. Google Drive for desktop has no reliable way for an app to change this, so Setup asks you to right-click `FlickrSync/shared` › *Offline access › Available offline*. On Windows (and Linux) a program can't see that setting (checked on a real Drive on 26 Nov 2026: online-only and offline files carry the same attributes, and first-read timing is no help), so Setup asks you to **tick a box** saying you did it; on macOS it also checks the file-provider status. Drive for desktop must be on *Stream files*, not *Mirror files*, or nothing can be online-only. If `shared` were online-only, reads would be slow or fail and the unreachable rule pauses uploads.

**Shared folder layout:**

```
FlickrSync/shared/
  computers/<computer-id>.json            heartbeat: name, version, last seen, status, API usage, demand,
                                          allowance, estimated finish time, the Setup tests it has seen from
                                          other computers, and a short fingerprint of the API key in use (a hash, never the key or secret)
  ledger/<computer-id>/<YYYY-MM>.jsonl    one line when an upload starts and one when it finishes (fingerprint, folder and path
                                          → Flickr ID), plus one per confirmed match (written once the matched file has been hashed, PLAN.md -> *Duplicate detection* 6); exact fields in docs/FOR-OTHER-APPS.md
  claims/<computer-id>/<YYYY-MM-DD>.jsonl "I intend to upload fingerprint X" + times, and releases; one file per day, and the owner
                                          deletes its own files older than 2 days
  decisions/<computer-id>.jsonl           Review decisions (keyed by file content) and "forget computer" choices and their undo
  settings/<computer-id>.json             this computer's copy of the shared settings, each with the time it was changed
  drives/<computer-id>.jsonl              known external drives (volume ID, label), folders on them and their mode,
                                          upload-once results; one line per change, rewritten in one step
                                          (latest state only) once over half its lines are outdated
  snapshots/<computer-id>-latest.fsdb.gz  a compressed copy of catalog.db (~10 MB), written only when no computer has
                                          written one in the last 7 days and the library has changed (see *One shared snapshot*)
```

**Online-only folders:**

```
FlickrSync/backups/
  <computer-id>/                          this computer's weekly backup copies (no Flickr login)
FlickrSync/export/
  <computer-id>.fsdb.gz                   at most one one-time new-computer package per computer, compressed
                                          (~18 MB; deleted after import, or after 7 days)
FlickrSync/drive-index/
  <volume-id>/<computer-id>.fsdb.gz       file index of one external drive; one current copy per drive (see below);
                                          downloaded only when that drive is plugged into another computer
```

- Each computer **only ever writes its own files**, and it only appends lines (heartbeats, settings, snapshots, drive indexes and compacted drive lists are replaced in one step). No two computers ever write the same file, whatever n is, so Drive can't create conflict copies.
- Snapshots and heartbeats are written to a temporary name and then renamed in one step, so Drive never syncs a half-written file.
- Readers ignore partial last lines, unknown fields and "[Conflict]" copies.
- **Reading stays cheap as n grows.** Each computer remembers how far it has read in every other computer's ledger and claims files, and only reads new lines. Heartbeats are small. Each computer keeps only its own latest snapshot.

**Computer identity.**
- On first run each computer creates a random ID and stores it locally. Its display name defaults to the computer's name and is editable; The name appears in the dashboard only: the `flickrsync:by=` tag on new uploads holds the computer ID, so no name goes to Flickr (decision #225).
- **Clone protection.** If two computers end up with the same ID (for example, the app's data folder was copied to a new machine), they would write the same files. Each heartbeat therefore includes a machine fingerprint. If a computer sees its own ID with a different fingerprint, it pauses uploads and asks you to make it a new computer. The computer looks at its own file **before** writing it, and the pause stays until FlickrSync is restarted (decision #212). Duplicate display names are flagged too. **A data folder from another machine** (`identity.json` names a different one) is noticed at start-up (decision #213): nothing under its ID is read from or written to Google Drive, and a banner asks **This is a new computer** (a fresh ID and this PC's default name; the old claims, Drive test, offline tick, final check and local backups dropped; Setup set to **Adding another computer**; **Start upload now** again) or **It's the same computer** (the ID is kept, and the heartbeat the old machine wrote is accepted as its own until the first new one; decision #216). FlickrSync then restarts.
- **Retired computers.** Computers not seen for 30 days are shown as *Inactive*. **Settings → Forget computer** hides one from the dashboard; the choice is recorded in this computer's own `decisions` file. A **Forgotten computers** list has **Undo**, recorded the same way; the newest choice about a computer wins, on every computer (decision #152). Its ledger is never ignored, so its uploads still count for duplicate checks. A forgotten or inactive computer's Flickr account is no longer compared (decision #151). A forgotten computer's name and API key aren't compared either, but its claims and API calls still count. FlickrSync works with one Flickr account: uploads pause while any computer in use is on another one, and connecting to it is refused (decision #154).

**Upload protocol (per file, after matching says "upload"):**
1. Read all other computers' ledgers. If any of them has uploaded the file, skip it and log "Uploaded by <computer>".
2. Write a claim. Claims are made in batches ahead of the upload queue.
3. Wait for the claim to settle: 10 minutes by default, adjustable, enough for Google Drive to deliver it to every computer.
4. Re-read all other computers' claims. The earliest live claim wins, with ties broken by computer ID. Every other claimant logs "Claimed by <computer>".
5. If the Flickr catalog hasn't been refreshed in the last 5 minutes, refresh it for anything uploaded since the last check (usually one API call, shared by every upload in those 5 minutes).
6. Check the winner again, append an "upload started" line to this computer's ledger, upload, then append "upload finished" with the Flickr ID.

**Claims** (decision #160; `tests/test_claims.py` runs two computers through them).
- **Two times.** `since` (first claimed) never changes and decides who wins. `t` (last renewed) only shows the claim is live: one not renewed for **6 hours** has lapsed. A release line ends one at once (its key is in a `release` field, which older versions ignore).
- **Renewed every 2 hours** while the file is waiting, retrying or being sent and uploads can run.
- **Released** when this computer won't send the file: it lost, uploads are paused by you or stopped by Flickr (login, upload limit), the file's drive is gone, the file changed or vanished, it became a Problem, or sending it failed 6 times (it then waits an hour; if the file can't be read, it is a Problem instead).
- **A missed renewal starts over.** A claim of ours 4 hours without renewal (sleep, shutdown, a restore) is made again with a new `since`, and waits and is checked again.
- **Losing only defers.** The file shows as "Claimed by <computer>" and is looked at again every 10 minutes. It becomes "Uploaded by <computer>" only on proof (a "finished" line, or its fingerprint tag in the library list). With no proof and no live claim, it is claimed again.
- **A started upload holds the file** for 24 hours, and longer while its claim is live. Then another computer may take it, if the library list still doesn't show it. An unconfirmed upload that becomes a Problem writes no "failed" line, so it is held the same way.
- **"Upload anyway" and "Upload again"** are done once any computer has sent the file after the choice was made. Only an item uploaded after the choice proves that, here and in crash recovery.
- **The Skipped tab's buttons look first** (decision #195). A skipped file often has no fingerprint, so another computer's choice may not have reached it. The button fingerprints the file and reads the other computers' choices and upload histories: if another computer chose *Same, skip*, or the content is in the library list, nothing is queued and the entry says so; if only an upload history names it, nothing is queued and the button stays; while another computer is sending it, or the shared files can't all be read, the press is refused. An earlier choice to upload keeps its time; a new one is recorded only if there was none, or the copy it led to has gone from Flickr (found deleted, or still unlisted by a full library read a day later).
- **Limit:** until a stopped sync is noticed (*Shared folder out of date*), both computers can send the same files. *Safety net* lists them.
- **Kept small.** `own_claims` (content, `since`, last renewal): about 100 rows, a row dropped when its claim ends. `peer_claims`: one row per file and computer, built from new claim lines only (decision #77), dropped once lapsed. Deferred files are read 200 at a time.
- **A new shared folder gets our claims** (decision #156): when the Google Drive location changes, the claims still waiting are copied into the new folder with their original times, a file being sent is recorded there as started, and nothing settles until a claim wait has passed. Two `state.db` entries remember the folder and when it changed. A claim is never written into a folder that has gone.

**API budget sharing (dynamic, any n).** Flickr's limit applies to the API key, which all computers share. Total budget **B = 2,500 calls/hour**.
- **Heartbeat.** Each computer rewrites its `computers/<id>.json` when something in it changes (at most once a minute), and otherwise every 4 minutes. Writing only on change keeps Google Drive from syncing a new file version every minute. The heartbeat holds:
  - Last-seen time and status (running / paused / idle)
  - Calls made in the rolling past hour
  - Demand: whether it has work queued
  - Its current allowance
- **Online.** A computer counts as online if its heartbeat is under 10 minutes old. *n* = the number of online computers.
- **Fair share.** *F* = B ÷ n, recalculated every minute: 2,500 with one computer, 1,250 with two, 500 with five, 250 with ten.
- **Idle computers keep a reserve.** An online computer with no work queued keeps *max(calls it already used, R)*, where the reserve *R* = min(200, F ÷ 2). That way it can start working right away without pushing the total over.
- **Busy computers share the spare.** Every idle computer's unused fair share goes into a pool. The pool is split **equally among the busy computers**. Each busy computer's allowance = F + pool ÷ (number of busy computers). The allowances always add up to B, so several busy computers can't borrow the same spare twice.
- **Calls already made keep counting.** If a computer stops after using 900 calls, those calls stay counted against B until they age out of the rolling hour.
- **Starting up.** A computer that has just started uses B ÷ (online computers it knows of + 1) until it has read fresh heartbeats.
- **Stale heartbeat.** After 15 minutes (sleep, shutdown), a computer is no longer counted in *n*. Its recent usage still counts, and the rest of its share goes to the pool.
- **Shared folder unreachable.** Uploads pause, and that computer's API use drops to min(300, F) calls/hour, enough for catalog refreshes only. It can't use calls the others don't know about.
- **Safety margin.** The 2,500 target leaves 1,100 calls of headroom under Flickr's 3,600, which covers Drive sync delays. Any HTTP 429 from Flickr triggers an immediate back-off on that computer.
- **Calls only.** The image-server downloads for picture comparisons and the upload's file bytes aren't API calls. Each upload request counts as one call.
- **Practical scale.** With the 5-minute catalog refresh, each upload costs about one API call, so even with ten computers each one can upload over 200 files an hour. Above 10 computers the dashboard warns that shares are getting small. Nothing breaks, it just slows down.

**Shared folder unreachable.** Uploads pause and the dashboard shows a banner saying why. Scanning, Review and catalog refreshes (within the reduced allowance) keep working.

**Shared folder out of date** (decision #161). A program can't see that Google Drive has stopped syncing, but the library list shows it. Uploads pause if another computer's upload from the last 24 hours isn't in its ledger here and is over 15 minutes newer than its last heartbeat here. This clears when its files arrive; a forgotten computer isn't tested. The tag holds the computer ID; a name in an older tag is compared ignoring case, spaces and punctuation. The status bar says **Paused: waiting for LAPTOP's files**; the banner says to check that Google Drive is syncing on both, and to forget a computer that is gone for good.

**Safety net.** If two Flickr items ever carry the same `flickrsync:sha1` tag, the dashboard lists them as "Duplicates created by FlickrSync" with links and which computers uploaded them. The app never deletes anything; you'd remove the extra one yourself.
