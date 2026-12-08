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
                                          → Flickr ID), plus one per confirmed match; exact fields in docs/FOR-OTHER-APPS.md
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
- On first run each computer creates a random ID and stores it locally. Its display name defaults to the computer's name and is editable. The name appears in the dashboard and in the `flickrsync:by=` tag on new uploads.
- **Clone protection.** If two computers end up with the same ID (for example, the app's data folder was copied to a new machine), they would write the same files. Each heartbeat therefore includes a machine fingerprint. If a computer sees its own ID with a different fingerprint, it pauses uploads and asks you to make it a new computer. Duplicate display names are flagged too.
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
- **Calls only.** The image-server size checks (HEAD requests) and the upload's file bytes aren't API calls. Each upload request counts as one call.
- **Practical scale.** With the 5-minute catalog refresh, each upload costs about one API call, so even with ten computers each one can upload over 200 files an hour. Above 10 computers the dashboard warns that shares are getting small. Nothing breaks, it just slows down.

**Shared folder unreachable.** Uploads pause and the dashboard shows a banner saying why. Scanning, Review and catalog refreshes (within the reduced allowance) keep working.

**Shared folder out of date** (decision #161). A program can't see that Google Drive has stopped syncing, but the library list shows it. Uploads pause if another computer's upload from the last 24 hours isn't in its ledger here and is over 15 minutes newer than its last heartbeat here. This clears when its files arrive; a forgotten computer isn't tested. Names in Flickr's tags are compared ignoring case, spaces and punctuation. The status bar says **Paused: waiting for LAPTOP's files**; the banner says to check that Google Drive is syncing on both, and to forget a computer that is gone for good.

**Safety net.** If two Flickr items ever carry the same `flickrsync:sha1` tag, the dashboard lists them as "Duplicates created by FlickrSync" with links and which computers uploaded them. The app never deletes anything; you'd remove the extra one yourself.

**Regular sharing between computers.** This happens continuously, with nothing for you to do. Every item follows the shared-folder rules above: one writer per file, append or replace-in-one-step, readers tolerate partial lines.

| What | Where | Written by each computer | Used by the others for |
|---|---|---|---|
| Heartbeat | `computers/<id>.json` | On change, at least every 4 min | Online status, API budget, path detection, key-mismatch check |
| Upload history (ledger) | `ledger/<id>/<YYYY-MM>.jsonl` | Each upload start/finish and each confirmed match | Never uploading what another computer did; recovery replay |
| Claims | `claims/<id>/<date>.jsonl` | In batches before uploading | One winner per new file |
| Review decisions | `decisions/<id>.jsonl` | Each decision | Decide once, applied everywhere |
| **Shared settings** | `settings/<id>.json` | When you change a shared setting | Keeping the rules the same on every computer |
| **Known external drives** | `drives/<id>.jsonl` | When a folder on an external drive is added, changed (mode or an upload-once folder's tags), removed or completes (upload once); compacted once mostly outdated | Suggesting folders when that drive is plugged in elsewhere (with the folder's tags); keeping upload-once results |
| **Drive file indexes** | `FlickrSync/drive-index/<volume>/<id>.fsdb.gz` (online-only) | Only when the drive's file list has changed: at most once a week, plus once more on unplug if anything changed since the last copy; one current copy per drive | Quick first scan when that drive moves to another computer; downloaded only then |
| Library snapshot | `snapshots/<id>-latest.fsdb.gz` | At most weekly, only if nobody else's is newer than 7 days and the library changed | Sharing the weekly Flickr re-read; starting a new computer without a package |

- **Shared vs this-computer settings.**
  - **Shared** settings describe *what* gets uploaded and how it looks on Flickr, plus the rules computers must agree on:
    - privacy, upload order
    - file types and size limits
    - uncertain-match handling: **Hold in Review** (default) or **Skip as a possible match**. Either way an uncertain match is never uploaded automatically. Switching back to Review moves the skipped possible matches onto the Review tab; nothing is uploaded until you decide
    - remove people tags from uploads
    - claim wait
    - full library re-read interval
    - backup schedule and retention
  - **This computer** settings depend on the hardware or connection:
    - name, folders, Google Drive location
    - speed cap, uploads at the same time
    - scan and external-drive rescan intervals
    - start at login
  - Settings shows a **Shared** or **This computer** tag next to each.
- **Most recent change wins.** Each computer keeps the shared settings with the time each one was last changed. When it sees a newer change in another computer's `settings/<id>.json`, it adopts it and notes "changed on LAPTOP" in Activity. If two computers change the same setting within the same minute, the later timestamp wins, with ties broken by computer ID.
- **Drives are recognised by volume ID,** not letter or mount point. When a known drive is plugged in, the Folders tab shows **Known drives from your other computers** with **Add as watched / upload once** and **Dismiss**. Nothing is added automatically. Adding one applies its upload-once results and, if available, downloads its file index first. An upload-once suggestion carries that folder's **tags** (the newest set any computer wrote), which the new folder starts with; adding it is still the user's choice,. **Tags stay in step between computers:** the newest change to a folder's tags (by the time it was made) is applied by every other computer that has the same folder on the same drive, within a few minutes of Google Drive delivering the file, while the drive is plugged in on that computer (it is when FlickrSync knows the folder's path on the drive). Only folders on external drives take part, because only they have a volume ID and a path that mean the same on every computer; a folder on a computer's own disk keeps its tags there only. **Changes made on another computer are marked:** tags added there show in green and bold, tags removed there stay in the list struck through in red, with a line "Changed on LAPTOP, Nov 28: …" and a **Got it** button. The marks go when the user presses Got it, edits the tags here, or after 7 days (decision #112).
- **Drive file indexes stay small and rare.**
  - **Only when changed.** After a full scan, the index is written only if files on the drive were added, removed or changed since the copy in Google Drive, and at most once a week. It's also written once more when the drive is unplugged, if anything changed since the last copy (unplugging is the last chance to record the changes, and it costs at most one extra write per unplug). An unchanged drive causes no Drive traffic at all.
  - **One current copy per drive.** Like the library snapshot: a computer writes its index only if it's newer than every other computer's copy for that drive, and deletes its own older copy once another computer's is newer. Each computer still writes only its own file.
- **Settings › Multiple computers** lists everything shared, why, and when this computer last updated each.

**New-computer package (one-time).** Only for adding a new or rebuilt computer; never used for ongoing sharing.
- **Create:** on the **Settings** tab, **Prepare a new computer** (below Multiple computers) › **Create a new package**, or `run.py --new-computer-package`.
  - It's written to `FlickrSync/export/<computer-id>.fsdb.gz` (online-only).
  - Only one package per computer exists at a time; creating another replaces it.
  - It takes about a minute, and uploading continues meanwhile.
- **Contents:** a compressed bundle of exactly what a new computer would otherwise read from the shared folder (the same files, frozen at one moment), so it starts in minutes from one download. Because it's the same data in the same format, **one importer handles both**: importing a package and building from the shared folder run the same code; only the source differs.
  - the Flickr catalog and its upload-date watermark (a fresh snapshot, written for the package)
  - upload history and content fingerprints (every computer's ledger)
  - Review decisions
  - shared settings
  - the Flickr account ID

  Known external drives (`shared/drives`) and drive file indexes (`drive-index`) are **not** copied in: they are not stored in the new computer's databases, they stay in Google Drive, and they are read there when a known drive is plugged in (the index is then downloaded, as described above).

  About 18 MB compressed at today's scale (about 40 MB unpacked).
- **Never contains:**
  - the Flickr login token, the API key or the secret
  - anything on the computer's own internal disks (no file index, no drive indexes; the ledger lines are copied as they are, and they already sit in the shared folder)
  - the activity log, skip log or upload statistics
- **Import:** in **Setup step 7** on the new computer (or `run.py --import <file>`).
  - It lists the packages found in the folder, plus **Build it from the shared folder instead** (snapshot, ledgers, decisions, settings, drives; slower, about 5 minutes) and **Read the whole library from Flickr instead**.
  - A **Bring over** checklist lets you untick parts; the library and fingerprints are always included.
  - Importing **merges** and never replaces local data. It refuses a package from a different Flickr account. Afterwards only library items newer than the watermark are fetched.
  - **Shared settings** are shown as a "Use these settings?" summary before being applied.
- **Deleted after use:**
  - As soon as an import has finished and been verified (row counts and account ID match), the importing computer **deletes the package from Google Drive**. It records "imported and deleted" in its own decisions file, and the creating computer shows "Imported by NEW-PC on …, then deleted".
  - This is the one place a computer removes another computer's file. It's safe, because the package is complete and nobody writes to it again.
  - If the import fails or is cancelled, the package is kept so it can be retried.
  - **Unused packages expire:** the creating computer deletes its own package after 7 days if nobody has imported it.
  - **Delete package** on the Settings tab removes it at any time.
- **No package?** A new computer can always build itself from the shared folder, or read the library from Flickr.

**API key and secret on a new computer.** Every computer should use the same key, so they share one API budget.
- **Both always come from Flickr.** Setup step 4 links to Flickr's list of your apps (`https://www.flickr.com/services/apps/by/me`); choose the FlickrSync app there and copy the key and secret.
- **FlickrSync never reveals them again** after they're saved. There's no "show" option anywhere, on this or any other computer.
- **They're never written** to Google Drive, the shared folder, new-computer packages or backups copied off the computer.
- **Mismatch check:** each heartbeat carries a short fingerprint of the key (a hash, from which the key can't be recovered). Setup warns if a computer's key doesn't match the others'.
- The new computer still connects to Flickr itself in step 5.

**One shared snapshot.** Only one fresh library snapshot is needed for all computers.
- A computer writes `snapshots/<its-id>-latest.fsdb.gz` (compressed, ~10 MB instead of ~25 MB) only if no snapshot in the folder is newer than 7 days **and** its library has changed since the newest one. A quiet library causes no rewrite. **Weekly, not daily (decision #77):** Google Drive keeps replaced versions and deleted files for up to 30 days, so a daily snapshot would leave about a month of 6 to 10 MB copies behind. A computer that joins later only needs the items newer than the snapshot's watermark, which it fetches itself (a few API calls).
- Every computer keeps reading from the newest snapshot, whoever wrote it, and deletes its own snapshot once another computer's is newer.
- **Weekly full re-read of Flickr:** only one computer does it. It claims a `catalog-reread` token through the normal claim protocol, so the earliest claim wins. After the re-read it writes a fresh snapshot; the others import it, and items no longer on Flickr become tombstones in their catalog (see *Your other photo apps*). This saves ~450 API calls a week for each extra computer.

