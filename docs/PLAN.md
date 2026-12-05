# FlickrSync: build plan

A background app for native Windows (it also works on macOS and Linux). It watches photo and video folders, including external drives, and uploads anything not already on Flickr. A browser dashboard on localhost shows what's happening, including an estimate of when this computer will finish. It never changes anything already on Flickr. Any number of computers can upload to the same Flickr account at the same time without duplicating each other's work.

## Decisions

| Topic | Decision |
|---|---|
| Platform | Native Windows (not WSL); **Python 3.10 or newer** (the HEIC package requires 3.10). A start-up file checks for Python and shows how to install it if it's missing |
| Installing and updating | `git clone` of your repository (or a zip of it) into one folder, e.g. `Cedarwood`; the start-up file does the rest. `git pull` + restart to update. Code and data are kept apart, so updates never touch your data. No installer or standalone app for now |
| Dashboard | Browser page at `http://localhost:8765`, usable only from this computer |
| Existing Flickr items | Never modified, tagged, re-titled, moved or deleted |
| Albums | None: no albums are created and existing albums are never changed |
| Privacy for new uploads | Private by default (can be changed in Settings; affects only future uploads) |
| Upload order | Oldest first |
| Uncertain duplicate matches | Never uploaded automatically. Held on the dashboard's Review tab (default), or, with the shared setting **Uncertain matches: skip**, skipped as **Possible match on Flickr** |
| HEIC | Converted to JPEG in memory at upload time; the original is never modified and no temporary file is written |
| Live Photo clips | Uploaded as separate short videos |
| RAW (.CR2, .NEF, .ARW, .DNG…) | Not uploaded (Flickr doesn't accept RAW); recorded in the skip log |
| Skipped files | Every skipped photo/video is recorded in a permanent skip log with the reason |
| Folders | Two kinds, managed on a **Folders** tab: **Watched** (checked continuously) and **Upload once** (uploaded a single time, then left alone, with a completion date and a **Rescan for new files** button) |
| Computers | Any number (n), all uploading to the same Flickr account; two planned today. The dashboard warns above 10, where each computer's API share gets small |
| Coordination | Hybrid: each computer keeps a local database; a shared folder on Google Drive (same Google account on every computer, via Google Drive for desktop) holds append-only per-computer files |
| Google Drive location | You choose where in Google Drive; FlickrSync creates one `FlickrSync` folder there with `shared` (available offline), `backups`, `export` and `drive-index` (online-only). Other computers choose the same location and reuse it |
| Other Flickr apps | Your organizer apps use their **own API keys**; they read FlickrSync's snapshot and upload history read-only, and publish deletions (and optionally edits) in `CedarwoodApps/<app>/`. Deleted items become tombstones and are never re-uploaded |
| Local photo app | Exchange per computer in `CedarwoodApps-local/` (never Google Drive): it publishes moves, local deletions, fingerprints and when it's busy with a drive; it never modifies originals and keeps face data on the computer. FlickrSync removes people tags from uploads (on by default) |
| Local API | Apps on the same computer can ask FlickrSync whether files are on Flickr and request uploads of files you pick, through a local API on the dashboard's server. Each app is paired once with your approval, with separate **check** and **upload** permissions. FlickrSync stays the only uploader and runs all its usual checks |
| Shared code | Two packages in one repository: `cedarwoodcommon` (general, for all your apps) and `flickrcommon` (Flickr-specific). A launcher for all apps is noted as maybe later |
| Shared folder unreachable | That computer pauses uploads until the folder is reachable again |
| API budget | 2,500 calls/hour in total, split automatically among the computers online, with idle computers' spare capacity shared among busy ones |
| Sharing between computers | Everything computers need from each other is shared **continuously and automatically** through the Google Drive folders: upload history, claims, Review decisions, shared settings, known external drives, drive file indexes, library snapshot (see *Regular sharing between computers*) |
| New-computer package | A **one-time** package, created on the Settings tab only when adding a computer and imported in Setup step 7. It's **deleted from Google Drive right after a successful import**, or after 7 days if unused. It's never used for ongoing sharing
| API key on new computers | Both the key and the secret are always copied from Flickr's "your apps" page. After saving, FlickrSync shows only the key's **last four characters** (to check which key it is), never the whole key or the secret, and never stores them in Google Drive, the shared folder or new-computer packages |
| Setup | A Setup tab with two paths, **First computer** and **Adding another computer**, walks through every first-run step, checks each one itself, and blocks uploads until the required ones (1, 3 to 8) pass; the header names the missing steps, and a computer pauses again if one stops passing (decision #142). Step 10 is recommended, not required. The Flickr API key is entered and changed only there |
| Start at login | Windows, macOS and Linux (desktop session), plus a systemd user service option for Linux computers with no desktop |
| Time estimate | Upload speed from the last 7 days (recent days weighted more) and running time from the last 14 days (all days equal), or all history if shorter, from the local database; shown on Overview |
| Backups | Database and settings backed up every 4 hours (adjustable) plus on shutdown, before updates and before imports; verified after each backup; a weekly copy without the Flickr login goes to the shared Google Drive folder. A damaged database is restored automatically at start-up without re-uploading anything |
| Database footprint | Two compact SQLite files: `state.db` (what only this computer knows) and `catalog.db` (the rebuildable Flickr library list). Numeric IDs and codes, relative paths, binary fingerprints, partial indexes, a skip log derived from the file index, automatic space reclaim. About 57 MB per computer at today's scale, enforced by size-budget tests |
| Efficiency | Quick rescans, sleeping external drives, catalog refresh every 5 minutes instead of per upload, reused and compressed connections, parallel size checks, adaptive parallel photo uploads (automatic, up to 4), change-driven heartbeats, one shared library snapshot, lean dashboard polling (see *Efficiency*) |
| Dependencies | **Install yourself:** Python 3.10+, Google Drive for desktop (on Linux, where Google has no client, a sync tool you choose; decision #130), a web browser (Ubuntu/Debian also `python3-venv`, and `python3-tk` for the Browse buttons, which are the only way to choose a folder), and Git if you install with `git clone` (a zip download needs no Git). **Installed by Setup:** `pillow` + `pillow-heif`, into FlickrSync's own Python environment in its data folder. Without them, HEIC files are listed under Problems. Nothing else is needed |

## Safety guarantees (enforced in code)

1. **Allowlist.** The Flickr client can call only:
   - `flickr.test.login`
   - `flickr.people.getPhotos` (read-only)
   - the upload endpoint (creates new items)

   Everything else is refused before a request is sent, and there is no setting to change this.
2. **Permissions.** The app asks Flickr for **write** permission only, never **delete**. Write is the minimum Flickr allows for uploading.
3. **No replace.** There is no code for Flickr's replace endpoint, which overwrites an existing photo's file.
4. **Local files are read-only.** Photo and video files are opened read-only. The app writes only to:
   - its own data folder (databases, logs, backups)
   - its own files in the shared coordination folder and in its own subfolder of the backup folder
   - its start-at-login entry, when you turn that on
5. **Safety test.** A test fails the build if any Flickr method outside the allowlist appears anywhere in FlickrSync's code **or in the shared `flickrcommon` and `cedarwoodcommon` packages**. Neither contains any Flickr method names: each app passes its own allowlist to the shared client, which refuses everything else and has no default.
6. **API budget.** All computers together stay under 2,500 calls per hour (Flickr allows 3,600 per key), split dynamically (see *API budget sharing*). Every computer backs off immediately on HTTP 429.
7. **Package install is fixed.** The Setup tab's "Install for me" button can only create FlickrSync's own Python environment and install `pillow` and `pillow-heif` into it (below). It takes no input from the page, so nothing else can be installed or run through it, and nothing outside FlickrSync's data folder is changed.
8. **Other apps can only reduce uploads.** Files from other apps (`CedarwoodApps/` and `CedarwoodApps-local/`) are read-only input that can only stop a file being uploaded (tombstones, aliases, local deletions) or save work (moves, fingerprints that must still match size and time). They can never cause an upload, a Flickr call or a change to any file. FlickrSync never writes outside its own folders.
9. **Upload requests only from apps you paired.** The local API is the only way another app can cause an upload: only from an app you approved with the **upload** permission, only for files you picked in it, and only through FlickrSync's normal checks. No API call can delete, edit, change settings or reach Flickr in any other way.

## Duplicate detection

**1. Catalog.** The app reads the list of everything on the account through `flickr.people.getPhotos`, 500 items per page, with these extras: date taken, upload date, original dimensions, original format, media, machine tags, original URL.
- It pages in upload-date windows so very large accounts are read completely.
- After the first read, it fetches only new items. A full re-read runs weekly so deletions on Flickr are noticed.
- No matching happens until the first read finishes, or until a snapshot from the shared folder is loaded.

**2. Local fingerprint.** The app reads file headers only, using plain Python:
- JPEG/TIFF EXIF date taken and dimensions
- PNG/GIF dimensions
- HEIC dimensions and EXIF date (from the ISO-BMFF boxes)
- MP4/MOV creation time and dimensions

**3. Matching rules.**

| Result | Rule | Action |
|---|---|---|
| Exact | SHA-1 matches the hidden `flickrsync:sha1=` tag on an item this app uploaded (from any computer) | Skip |
| Another computer | Any other computer's ledger shows this fingerprint uploaded or claimed | Skip (or wait, if only claimed) |
| Strong (photo) | Date taken to the second + dimensions (either orientation) + format + filename, with exactly one candidate | Skip |
| Verified (photo) | A candidate's original file size on the image server (HEAD request, read-only, not an API call) equals the local size | Skip |
| HEIC | Date taken + dimensions with exactly one candidate (HEIC counts as JPG, because Flickr's copy of an iPhone upload is a converted JPEG) | Skip |
| Video | Filename + date within ±26 h (handles time zones) + compatible dimensions, with exactly one candidate | Skip |
| Deleted on Flickr | Matches a **tombstone**: an item that was on Flickr and has since been deleted (see *Your other photo apps*), by the same rules as above | Skip, never re-uploaded unless you choose **Upload again** |
| Uncertain | Similar candidates but no confirmation (bursts, edited copies, several candidates), including uncertain tombstone matches | Review tab, or skipped as **Possible match on Flickr** with the *skip* setting |
| None | No candidate | Upload (after the claim step below) |

**4. Local copies.** The same content in two folders or drives is caught by SHA-1 before upload. A HEIC and its exported JPG twin match each other through date + dimensions, including a twin that has already uploaded but isn't in the library list yet.

**Match aliases.** When a re-read or refresh finds that an item's date taken or title changed on Flickr (for example, an organizer app fixed a date), the catalog keeps the **first values it saw** as aliases, and matching tries both. Fixing a date or title on Flickr therefore never makes FlickrSync think the local file is new. **Aliases survive deletion:** a tombstone is also found by its item's earlier dates and titles, so a photo that was edited and then deleted is still "Deleted on Flickr", not uploaded again.

**5. New uploads** carry two hidden tags, applied only to new items: `flickrsync:sha1=<fingerprint>` and `flickrsync:by=<computer name>`. A file from an **Upload once** folder that has **tags** (set on the Folders tab, decision #112) also carries those tags; there is no general tag setting.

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

- Only `shared/` must be set to **Available offline**. The rest stay **online-only**, so no computer downloads another computer's backups, packages or drive lists unless it needs one. Google Drive for desktop has no reliable way for an app to change this, so Setup asks you to right-click `FlickrSync/shared` › *Offline access › Available offline*. On Windows (and Linux) a program can't see that setting (checked on a real Drive on 26 Nov 2026: online-only and offline files carry the same attributes, and first-read timing is no help), so Setup asks you to **tick a box** saying you did it; on macOS it also checks the file-provider status. Drive for desktop must be on *Stream files*, not *Mirror files*, or nothing can be online-only. If `shared` were online-only, reads would be slow or fail and the existing unreachable/stale rules pause uploads.

**Shared folder layout:**

```
FlickrSync/shared/
  computers/<computer-id>.json            heartbeat: name, version, last seen, status, API usage, demand,
                                          allowance, estimated finish time, the Setup tests it has seen from
                                          other computers, and a short fingerprint of the API key in use (a hash, never the key or secret)
  ledger/<computer-id>/<YYYY-MM>.jsonl    one line when an upload starts and one when it finishes (fingerprint, folder and path
                                          → Flickr ID), plus one per confirmed match; exact fields in docs/FOR-OTHER-APPS.md
  claims/<computer-id>/<YYYY-MM-DD>.jsonl "I intend to upload fingerprint X" + time; one file per day, and the owner
                                          deletes its own files older than 2 days
  decisions/<computer-id>.jsonl           Review decisions (keyed by file content) and "forget computer" choices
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
- **Retired computers.** Computers not seen for 30 days are shown as *Inactive*. **Settings → Forget computer** hides one from the dashboard; the choice is recorded in this computer's own `decisions` file. Its ledger is never ignored, so its uploads still count for duplicate checks.

**Upload protocol (per file, after matching says "upload"):**
1. Read all other computers' ledgers. If the file is already uploaded by any of them, skip it and log "Uploaded by <computer>".
2. Write a claim. Claims are made in batches ahead of the upload queue.
3. Wait for the claim to settle: 10 minutes by default, adjustable, enough for Google Drive to deliver it to every computer.
4. Re-read all other computers' claims. If several computers claimed the same file, the earliest claim wins, with ties broken by computer ID. Every other claimant skips the file and logs "Claimed by <computer>". Any number of computers resolve to the same single winner.
   - **A claim only blocks for 6 hours.** A claim made more than 6 hours before another computer's claim for the same file is ignored by that other computer. This way a computer that claimed files and then died (or stayed off) can't hold them forever; its files are claimed again by whoever reaches them next. A computer whose queue is long therefore claims only what it expects to start within about 5 hours, and renews a claim that is still unused after 5 hours. The ledger check in step 1 still stops any file a computer has actually started. **Reading the others' claims is incremental (decision #77):** new claim lines are folded into a small `peer_claims` table in `state.db` (key, time, computer), pruned after 6 hours, so a settle looks keys up instead of re-reading three days of every computer's claim files (measured about 0.9 s per settle with four computers at 1,000 uploads an hour).
5. If the Flickr catalog hasn't been refreshed in the last 5 minutes, refresh it for anything uploaded since the last check (usually one API call, shared by every upload in those 5 minutes).
6. Append an "upload started" line to this computer's ledger, upload, then append "upload finished" with the Flickr ID.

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

**Shared folder unreachable or stale.** Uploads pause and the dashboard shows a banner saying why. Scanning, Review and catalog refreshes (within the reduced allowance) keep working. The folder counts as stale if this computer's own last write hasn't come back from Drive within 30 minutes, or if Drive reports the folder as offline.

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

## Your other photo apps

You plan to build one or two more apps that organise your Flickr collection and may **delete** items. FlickrSync is designed to work alongside them safely.

**Separate API keys (required).** Each app gets its own Flickr API key from the "your apps" page, under the same account.
- Each key has its own 3,600 calls an hour, so the apps never compete for FlickrSync's 2,500.
- Each app asks only for the permissions it needs. An organizer that deletes needs **delete** permission; FlickrSync keeps asking only for **write**, has no delete code, and its allowlist is unchanged. A bug in another app can't make FlickrSync delete anything, and a FlickrSync token can't be used to delete.
- Every app should still back off when Flickr replies HTTP 429, because Flickr may also limit a whole account.

**What FlickrSync shares with your apps (read-only).** Everything is already in `FlickrSync/shared/`; other apps may read it but must never write, rename or delete anything in `FlickrSync/`.
- **Library snapshot** (`snapshots/*-latest.fsdb.gz`): every item with Flickr ID, date taken, upload date, dimensions, format, title and FlickrSync's own tags (other tags aren't kept), plus tombstones and aliases. A new app starts with the whole library at no API cost, then fetches only what's newer than the snapshot's watermark.
- **Upload history** (`ledger/`): which local file (fingerprint, folder, path) became which Flickr item, when, and from which computer.
- **Review decisions** (`decisions/`), if useful.
- **A written spec,** **v1.7 is in the kit as `docs/FOR-OTHER-APPS.md`** (and `spec/v1/` in the code) (exact fields for every shared file, examples, reading rules) and FlickrSync copies it to `FlickrSync/shared/FOR-OTHER-APPS.md`. It covers file formats, a **format version** (the snapshot's SQLite `user_version`, a `v` field in each JSON line), and the rules. Formats only change in ways old readers can ignore (new fields, new tables); anything else bumps the major version, and FlickrSync keeps writing the old format alongside for 3 months.
- **Please keep FlickrSync's hidden tags.** Organizer apps should leave the `flickrsync:sha1=` and `flickrsync:by=` machine tags on items they edit; they make duplicate checks exact. If they're removed, FlickrSync falls back to metadata matching.

**What your apps tell FlickrSync.** A neutral folder next to FlickrSync, `<Drive location>/CedarwoodApps/<app-name>/`, where each app writes only its own files:
- `deleted.jsonl`: one line per deleted item: Flickr ID, time, and optionally a reason ("duplicate", "blurry"). **Required for any app that deletes.**
- `edited.jsonl` (optional): Flickr ID plus the old and new date taken or title, when an app changes them.
- `app.json`: the app's name, version and format version.

FlickrSync reads these files **read-only**, incrementally (keeping only a position in each, like ledgers), every 15 minutes and at start-up. **A file whose size and modified time haven't changed isn't opened**, and a position also keeps a checksum of the file's first 64 bytes: if the file was replaced by different content, it is read again from the start (harmless, because tombstones and aliases are only added once). Positions of files that no longer exist are dropped. The same rules apply to `CedarwoodApps-local/`, which is read every 15 minutes too (the code's 5 minutes was a mistake), and its volumes are looked up only when a line needs applying, so a sleeping external drive isn't woken for nothing.

**What FlickrSync does with them.** Information from other apps can only ever make FlickrSync upload **less**: never more, and never change anything on Flickr.
- **Deletions become tombstones.** A deleted item is moved from the catalog to a small `tombstones` table with the metadata it had (dates, dimensions, format, size if known, title, fingerprint tag). Local files that match a tombstone are skipped as **Deleted on Flickr** instead of being uploaded again. Uncertain matches go to Review.
- **Deletions you made elsewhere are caught too.** If an item disappears without a notice (deleted on Flickr's website or by an app that doesn't publish `deleted.jsonl`), the weekly full re-read finds it missing and makes a tombstone. Until then the item is still in the catalog, so local copies keep matching it, which means there's no gap where a deleted photo could be re-uploaded.
- **Edits become aliases** (see *Duplicate detection*), from `edited.jsonl` straight away or from the next refresh.
- **Upload again.** On the Skipped tab, **Upload again** on a "Deleted on Flickr" file queues it once. The choice is recorded in this computer's decisions file so other computers honour it too.
- **Kept by you.** An item restored with **Upload again** is recorded as `upload_again` in the decisions file. Spec v1.1 requires other apps to treat it as kept by you and never propose deleting it again, so a duplicate finder and FlickrSync can't loop.
- **Tombstones are shared** through the library snapshot, so every computer and every app knows what was deleted.

**Limits.** Photos deleted from Flickr before FlickrSync first read the library can't be known, so local copies of those would look new. If that matters, run the first big upload folder by folder and check Review and the Overview counts first.

**On the dashboard.** **Settings › Your other photo apps** lists each app found under `CedarwoodApps/` and, on this computer, `CedarwoodApps-local/`, with what FlickrSync used from it and when last checked. The Skipped tab has a **Deleted on Flickr** reason with **Upload again**.

**Storage.** Tombstones and aliases are small: about 40 bytes per deleted or edited item (1 MB per 25,000), in `catalog.db`. Other apps' files are read in place, never copied. **Their size is the apps' job, with guidance in the spec (v1.6):** month files, gzip after 3 months, and `moved` and `deleted-local` month files older than 12 months may be deleted; `deleted` and `edited` history is kept for ever. **Settings › Your other photo apps** shows the size of each app's folder, and the Google Drive space card shows `CedarwoodApps/` on its own line, not counted as FlickrSync's use.

### Your local photo app

You also plan an app that displays, organises (possibly with face recognition) and de-duplicates photos and videos on a computer and its external drives (called the **local photo app** here; its real name will come from its own `app.json`). It works on the same files FlickrSync reads, so the exchange is **per computer** (spec section 11, `CedarwoodApps-local/`), never in Google Drive.

**Rules for the local app** (in the spec):
- **Never modify originals.** Ratings, tags, albums, people and faces live in its own database or `.xmp` sidecars, which FlickrSync ignores. Moving, renaming and deleting are fine.
- **Face and people data stays on the computer:** never in Google Drive, never embedded in files, never sent to Flickr.
- **Treat "file in use" as try again later.** On Windows a file FlickrSync is uploading can't be moved or deleted.
- **Prefer keeping the copy FlickrSync knows** (in the ledger) when removing duplicates.
- **Its library folder should be a FlickrSync watched folder,** so photos it files there still get uploaded.

**What FlickrSync does:**
- **Removes people tags from uploads** (shared setting, on by default). Face regions and person names in XMP (`mwg-rs:Regions`, `MP:RegionInfo`, `Iptc4xmpExt:PersonInImage`, `People|…` keyword branches) are stripped from the JPEG copy sent to Flickr, in memory. If the XMP can't be parsed safely, the whole XMP block is dropped; EXIF is kept. Your files aren't changed, and the fingerprint tag still uses the original's SHA-1. The same is done to a PNG's or TIFF's XMP in place (same size). **Old-style IPTC keywords** (a JPEG's Photoshop APP13 block, a TIFF's IPTC or Photoshop tags) are blanked with spaces, at the same size, when they are a `People|…` branch or match a person's name found in the file's XMP; other keywords stay (decision #89). A damaged IPTC block makes the file a Problem. GIF and videos are sent unchanged. Settings shows how many uploads were cleaned.
- **Applies published moves** (`moved.jsonl`): if the file at the new path has the same size and modified time, its record (status, match, fingerprint, skip-log entry) moves with it. Nothing is re-read or re-hashed, so reorganising a library doesn't cause thousands of re-checks. Lines are applied in chunks of about 500 per transaction, grouped by destination folder so each folder is listed once, and lines for a drive that is asleep wait for its next scan.
- **Handles local deletions quietly** (`deleted-local.jsonl`, or a queued file that simply disappears): the file leaves the queue without a Problem, and Activity notes "Removed from disk by <app name>". Nothing on Flickr changes.
- **Reuses fingerprints** from the app's `fingerprints.db` when size and modified time match exactly, instead of reading the file again. It still hashes the file itself if anything differs.
- **Takes turns on drives.** Before a full scan or hashing on a removable drive, FlickrSync checks the other apps' `status.json`. If one is busy with that drive, FlickrSync waits up to 30 minutes, then goes ahead. FlickrSync publishes its own status the same way.
- **Shares its drive file lists** (`drive-index/`) read-only, so the local app needn't rescan a drive FlickrSync already listed. The format is in the spec (11.7).
- **Completed upload-once folders:** when a published move puts new files into one, the folder shows "files added since completion" with **Rescan for new files**.

**Storage and resources.** FlickrSync writes one small `status.json` per computer and copies nothing from the local app. Both apps run at low priority; heavy work (face recognition) pauses on battery and eases off while FlickrSync uploads.

### Local API for your other apps

So the local photo app (or any app you pair) can show which files are on Flickr and offer an **Upload to Flickr** button for files you pick. The full API is in the spec (`docs/FOR-OTHER-APPS.md`, section 12). The app's name isn't decided, so FlickrSync never hard-codes names; it shows what each app reports.

- **Where:** `http://127.0.0.1:8765/api/v1/`, on the dashboard's server, only on this computer.
- **Pairing:** an app asks once; the dashboard shows *"<app> wants to check files and request uploads"* with **Allow**, **Check only** and **Deny**. Allowed apps get a random token, which FlickrSync stores only as a hash. **Settings › Your other photo apps** lists paired apps, their permissions and **Revoke**.
- **Permissions:** **check**: status, file lookups and the change feed. **upload**: request uploads, see and cancel the app's own requests.
- **File lookup:** up to 1,000 files per call. The answer is one of on Flickr (with link), uploading, queued, in Review, skipped (why), deleted on Flickr, or not on Flickr.
  - Files FlickrSync knows are answered from its records.
  - Files it has never seen (a random JPG in Downloads) are checked right then: headers only, hashing only if needed. Nothing is queued. The checks are limited to about 50 files a second and to **200 per call** (the rest come back `not_checked` to ask again; 1,000 at 50 a second would hold a call for 20 seconds).
- **Upload requests:** up to 5,000 files per call, at most 50,000 waiting per app.
  - Accepted files go through all the normal steps: duplicates, claims, Review, privacy and tags, the API budget.
  - They're uploaded once, without watching their folders, and listed on the Folders tab under **Requested by other apps**, where you can cancel them.
  - Files deleted on Flickr are refused unless the app says you confirmed (recorded like **Upload again**). Requests survive restarts.
- **Change feed:** a long-polling "what changed since cursor" call, so badges update as uploads finish. One waiting call per app (a new one ends the older), woken by an event, not by sleeping and polling.
- **Never in the way of uploads (decision #77):** lookups run at low priority, at most 2 at a time, and answer 429 under load. Reads on a removable drive follow the drive-turns rule and don't wake a sleeping drive for unknown files. A **lookup cache** for files FlickrSync doesn't track holds at most 5,000 results for 30 seconds, is bypassed when size or modified time differ, and is never used by upload requests. These limits are in spec v1.6; the server itself is step 9.
- **Security:** localhost only, Host check, the custom header and JSON content type (which keep web pages out), a bearer token on every call, rate limits (HTTP 429), and at most 5 pending pairings.
- **When FlickrSync isn't running,** apps read the snapshot and upload history and use `flickrcommon.match` for badges. Upload buttons are disabled ("Start FlickrSync to upload").
- **Storage:** paired apps (hash of token, permissions) and requests are small tables in `state.db`. Requested files join the file index like an upload-once folder. Pending pairing requests live only in memory, so after a restart an app's poll gets `expired` and it pairs again (spec 12.2).



## Database design and footprint

Each computer keeps two SQLite files in its data folder:

| File | Holds | Size at today's scale | Backed up |
|---|---|---|---|
| `state.db` | What only this computer knows: folders, file index, Review decisions, stored skip entries, upload statistics, activity, events, state | ~32 MB | Every 4 hours (the backup schedule) |
| `catalog.db` | The Flickr library list. It can always be rebuilt from a shared snapshot or from Flickr | ~25 MB | Once a day, and it doubles as the shared snapshot |

- **`state.db` also holds `peer_ledger`** and **`decisions`** (added in formats 2 and 3, by forward migrations; format 4 adds the small `files_uploaded` index by date taken, for the HEIC/JPG twin check; format 5, decision #77, adds `peer_claims` and `head_sizes`; format 6, decision #112, adds three small columns to `folders` for an upload-once folder's tags: `tags`, `tags_t` and `tags_news`, empty for most rows, so no measurable growth and the size-budget tests are unchanged): the other computers' upload history, searchable by fingerprint without holding it in memory (see *Storage*).
- **Total about 57 MB.** The single compact database planned earlier was about 70 MB, and a naive schema about 170 MB. A compressed `state.db` backup is about 12 MB.
- The app opens `state.db` and `ATTACH`es `catalog.db`, so queries can join across both.

**Storage rules**
- **Paths stored once.**
  - A `folders` table holds each folder: id, path, mode (watched / upload once), and for upload-once folders the date added, the date first completed, the date and result of the last rescan, and its optional **tags** (a short list, at most 20 tags of 1 to 64 characters; empty for most folders) with the time they were last changed (an edit is stamped as the later of now and the stamp of the tags it replaces plus one, so the newest edit wins even when one computer's clock runs fast; decision #126), and, while a change from another computer is still marked, a small note of what the tags were before it (`tags_news`: the tags last seen, the computer's name and when it arrived; empty normally).
  - A `dirs` table holds each subfolder once: id, folder_id, its path inside the folder, and its modification time at the last scan (which quick rescans compare). About 20k rows at today's scale.
  - Files are stored as `dir_id` + file name, with an integer `id` primary key and a unique index on (dir_id, name). The path inside the folder is rebuilt by a join when a ledger line, the skip log or the dashboard needs it.
  - Every other table (review, skip log, upload statistics) refers to files by `id`, or by `folder_id` + relative path where the entry has to outlive the file (`skip_archive`).
- **Numbers as numbers:**
  - Flickr IDs are `INTEGER`.
  - SHA-1 fingerprints are 20-byte `BLOB`s.
  - Timestamps and dates taken are `INTEGER` seconds. Dates taken are stored as "local wall-clock seconds", because EXIF dates have no time zone.
  - Sizes and dimensions are `INTEGER`.
- **Codes instead of text.** Status, file kind, match method, skip reason and event level are small integer codes, with their labels defined in code. They're turned into words only on the dashboard and in the CSV export.
- **Nothing that can be derived is stored.**
  - The original's URL is built from server + ID + original secret + format.
  - Titles are compared case-insensitively through a `COLLATE NOCASE` index, not a second lowercase column.
  - Skip-log detail sentences are built from the reason code, match method and Flickr ID.
  - **The skip log is mostly a view.** Files still on disk that were skipped (186k "already on Flickr" and the rest) are already in the file index with their status, reason code, match method and Flickr ID. The Skipped tab reads them from there. Only skips for files that later disappear from disk are copied into a small `skip_archive` table, so the log stays permanent. That's about 2 MB instead of 16 MB.
- **Catalog primary key** is the Flickr photo ID as `INTEGER PRIMARY KEY`, the table's own row ID, so it needs no extra index.
- **Only the indexes the app needs:**
  - catalog: date taken; title (NOCASE); fingerprint (partial: only rows that have one)
  - tombstones and aliases: date taken; title (NOCASE); fingerprint (partial)
  - dirs: (folder_id, path) unique
  - files: (dir_id, name) unique; status (partial: only waiting/working rows); fingerprint (partial: only hashed files)
  - files: skip reason + time (partial: only skipped rows), for the Skipped tab's filter and paging
- **Fingerprints only when needed.** Files matched to the library by metadata or file size are never hashed, so most rows have no fingerprint and add nothing to its index.

**Housekeeping (when idle, at low priority)**
- **Free pages:** `auto_vacuum = INCREMENTAL` is set when the database is created, and `PRAGMA incremental_vacuum` returns free pages to the disk when idle.
- **Full compaction:** `VACUUM` runs when free space exceeds 20% of the file, only when idle and on power.
- **Write-ahead log:** `journal_size_limit` of 64 MB, plus `wal_checkpoint(TRUNCATE)` when idle, so the WAL file doesn't stay large after big scans.
- **Query plans:** `PRAGMA optimize` once a day and on shutdown.
- **Statistics:** raw `upload_stats` rows are kept for **14 days**; older ones are rolled into one row per day per kind, kept for a year. `activity_hours` is kept for 90 days. Events are capped at 2,000 rows.

**Shared-folder ledger.** Each computer compresses its own ledger month files once they're more than 3 months old (`<YYYY-MM>.jsonl` → `.jsonl.gz`). Readers handle both. Only the owner touches its files, so there are no conflicts. This keeps each computer's ledger to roughly 20 MB per 200k uploads instead of about 80 MB (each line carries the folder and path, per the spec).

**Checking it**
- **Size-budget tests:** the test suite builds synthetic databases at today's scale (200k catalog items; 150k files in 20k subfolders, most of them skipped; 40k `skip_archive` rows for files since gone, so 190k skip entries in all; 14 days of statistics). They fail if `state.db` goes over **45 MB** or `catalog.db` over **35 MB**, or if a query used by the dashboard does a full table scan where an index is expected.
- **Visible size:** the Backups tab shows the database size, the size of each table and the free space. `run.py --footprint` prints the same, with the rest of the footprint (see *Storage*), using the `dbstat` virtual table where available, or page counts otherwise.

## Upload statistics and time estimate

**Stored in the local SQLite database** (compact layout per *Database design and footprint*). A database makes rolling 7- and 14-day windows, per-day totals and weighting simple queries, and it survives restarts.
- `upload_stats`: one row per processed file. It records:
  - Time, file kind, size and outcome (uploaded / already on Flickr / other skip / error)
  - Seconds spent hashing, checking, uploading and waiting for Flickr to finish processing
  - The upload speed cap in force at the time
- `activity_hours`: one row per hour with seconds spent:
  - running and uploading
  - running with nothing to do
  - paused (by you, setup, problem)
  - waiting for API allowance
  - waiting for the shared folder
  - not running (computer asleep or off, worked out from gaps between ticks)
- Raw `upload_stats` rows are kept for 14 days, then rolled into one row per day per kind (kept for a year). `activity_hours` is kept for 90 days. The estimate uses the last 7 days of `upload_stats` and the last 14 days of `activity_hours`.
- **How `activity_hours` is filled** (`stats.ActivityClock`, decision #82). The engine reports what the app is doing about every 30 seconds (running, idle, paused, waiting for allowance, waiting for the shared folder). The seconds since the previous report are booked to the previous state, split at hour boundaries. A gap of over 2 minutes (asleep, off, app closed, including across a restart) is booked as *not running*. Held in memory and written every 5 minutes and at shutdown, so a crash loses at most 5 minutes.

**History used.** Two windows, because the two things being measured change differently:
- **Upload speed** (time per file, per kind): the last **7 days**, with newer data counting more (half-life of 2 days), so a network change or new speed cap shows up quickly.
- **Running time** (how often the computer is on and able to upload): the last **14 days**, all days counted equally. That covers two full weeks, so a weekly routine (a laptop closed at weekends, a desktop used only on workdays) is averaged fairly instead of swinging the estimate after a weekend.
- With less history than a window, all history so far is used, and the card says how much (e.g. "Based on 5 days 18 hours of history"). Going beyond 14 days was rejected: old habits would keep skewing the estimate after they stopped being true.

**What's left.** Only files on drives that are plugged in now and still waiting, from both watched and upload-once folders:
- **Left to check:** count and total size of pending files.
- **Expected to upload:** files not yet checked × the share of recently checked new files that actually needed uploading (the rest turned out to be already on Flickr or skipped), plus files that were already checked and are waiting, which all upload. Photos and videos are counted separately, because their sizes and match rates differ. A kind with under 20 recent rows uses the overall share; with no rows at all the share is 1.
- *Left to check* counts files that are waiting to be checked, waiting to upload, settling a claim or uploading. Files claimed by another computer (skipped as such), Problems and files in Review are excluded; Review is listed separately.

**How long it takes.**
1. **Upload time per file** is modelled per kind (photo / video) as *fixed overhead + size ÷ speed*. Both numbers are fitted from the 7-day `upload_stats` rows (weighted least squares; a kind with under 3 uploads uses both kinds together; a degenerate fit falls back to total time ÷ total bytes), so many small photos and a few big videos are both estimated well. If the speed cap is lowered, the cap is used instead of the measured speed (the time can't be shorter than expected bytes ÷ the cap).
   - **Parallel uploads.** Per-file times add up to more than the clock time when up to 4 uploads run at once, so the sum is divided by the *concurrency* seen in the last 7 days: total per-file seconds ÷ seconds running (between 1 and 4).
   - **Checking time.** A file not yet checked also costs its recent average hashing and checking time.
2. **API limit.** The time can't be shorter than expected uploads × ~2 calls ÷ this computer's typical hourly allowance. Whichever of the two is longer wins.
3. **Running time.** From the last 14 days of `activity_hours`, unweighted: *running ÷ (running + paused + waiting for the shared folder + not running)*. Idle time (nothing to do, waiting for a drive or for Review) and time waiting for API allowance don't count against it (the allowance is already in step 2). Paused and off time do. Wall-clock estimate = active time needed ÷ running time.
4. **Range.** The estimate is repeated with the slower and faster quarter of recent hours (25th/75th percentile of hourly throughput) to give a likely range.

**When there isn't enough data.**
- **Fewer than 20 uploads, or under 1 hour uploading:** "Estimating… needs about an hour of uploading". A rough figure from what's available is shown underneath, marked rough.
- **Nothing left on plugged-in drives:** "Nothing left to upload". If files are waiting on unplugged drives, it says how long those would take once connected.

**Shown on the dashboard.**
- **Overview → "Estimated time to finish on this computer" card:**
  - The headline estimate ("About 1 day 8 hours"), a finish time ("Sat Nov 21, 11 PM") and a likely range
  - Progress: uploads done against expected uploads
  - Four facts: left to check, expected to upload (with the already-on-Flickr rate), upload speed (MB/s and files/hour), and running time %
  - **Uploaded per day:** the last 5 days on which something was uploaded, oldest first, each labelled with weekday, month and date (e.g. "Thu, Nov 19") so gaps are visible. Read from the per-day totals, which are kept for a year, so it works even after long gaps and never scans raw statistics. Days with no uploads are left out, even if they fall in between. Notes such as "paused 6 h", "started 2 PM" or "so far" for today. With fewer than 5 upload days, only those are shown. (This display is separate from the estimate, which still uses the last 7 calendar days.)
  - **Not included:** each unplugged drive with its own estimate once connected, and files waiting in Review
- **Overview → Computers card/table:** each computer's estimated finish, taken from its heartbeat ("est. finish Sat 11 PM", "nothing left to upload").
- The estimate is recalculated every 5 minutes and whenever a folder comes online or goes offline.

## Backups and recovery

**What's backed up**

| Item | Why it matters | In local backups | In the Google Drive copy |
|---|---|---|---|
| `state.db`: file index, Review decisions, skip entries, upload statistics, activity log | Everything only this computer knows | Yes, every 4 hours | Yes, weekly |
| `catalog.db`: the Flickr library list | Rebuildable from a shared snapshot or Flickr, but slow to re-read | Only in the 2 newest daily backups | No: the shared snapshot already covers it |
| Settings: folders (with an upload-once folder's tags), privacy, intervals, computer name | Your choices | Yes | Yes |
| Computer ID and machine fingerprint | Keeps this computer's identity in the shared folder | Yes | Yes |
| Flickr login token and API secret | Needed to upload | Yes (same protection as the settings file) | **No.** You reconnect in Setup after restoring from Drive |
| Log files | Troubleshooting only | No (they rotate on their own) | No |

Not backed up because they already live elsewhere:
- Photos and videos: never touched.
- The shared ledger, claims and snapshots: already on Google Drive.
- HEIC→JPEG conversions: done in memory, never written to disk.

**How a backup is made** (low priority, no pause in uploading)
1. SQLite's online backup API copies `state.db` (plus `catalog.db` in the first backup of each day (UTC, or the *This computer* offset); it's dropped from a daily backup once two newer ones have it) page by page while the app keeps running, with short pauses so uploads aren't blocked. The copy is always consistent, never half-written.
2. The settings and identity files are added. Everything is compressed into one `flickrsync-backup-<computer>-<YYYYMMDD-HHMM>.zip`.
3. The file is written under a temporary name and then renamed, so an interrupted backup never looks complete.
4. **Verification:** the backup is opened, `PRAGMA integrity_check` must pass, and the table row counts must match. A SHA-256 checksum goes into a `manifest.json` next to the backups. A backup that fails verification is deleted and retried, and the dashboard warns if two in a row fail.

**When**
- Every 4 hours by default (Settings: 1, 3, 4, 6, 12 or 24 hours).
- Also:
  - On clean shutdown
  - Before a FlickrSync update changes the database layout
  - Before an Import
  - Before any Restore
- **Google Drive copy:** once a week at about 3 AM on Sunday, or the next time the computer is on (decision #77: Google Drive keeps deleted and replaced files for up to 30 days, so a daily copy would leave about a month of hidden copies; the daily copies stay on this computer), into `<computer-id>/` in the online-only `FlickrSync/backups` folder. Other computers never download it.
- **Skipped when nothing changed.** Before a scheduled or shutdown backup, the app compares SQLite's `PRAGMA data_version` and the settings and identity files' timestamps with the values taken at the last good backup. `data_version` is read on one long-lived connection and changes whenever *any other* connection commits, so writes from every thread count (`total_changes` is per connection and would miss them; decision #79). If nothing moved, the backup is skipped and logged as "skipped, no changes". An idle computer therefore does no backup work at all. After a restart nothing is known, so the first backup is always made. Backups before an update, an import or a restore, and **Back up now**, are never skipped. The weekly Google Drive copy is skipped the same way when it would be identical to the previous one.
- **Waits on battery.** If a laptop is running on battery, a scheduled backup waits until it's plugged in. The exception is when the last good backup is more than 6 hours old; then it runs anyway.
  - Power is detected with `GetSystemPowerStatus` on Windows, `pmset -g batt` on macOS and `/sys/class/power_supply` on Linux.
  - If the power state can't be read (e.g. a desktop with no battery), the computer counts as plugged in.
- **Never skipped:** the backups on shutdown, before updates, before an Import and before a Restore run every time, on battery or not, as long as something changed.

**Retention**
- **Local** (in the data folder's `backups/`): 8 most recent (about 32 hours at the default interval), 7 daily, 4 weekly. Only the 2 newest daily backups keep the library list; older ones are slimmed to `state.db` and settings. The total is capped at 2 GB (adjustable); the oldest go first. The two newest verified backups are never removed.
- **Google Drive:** the 4 newest weekly copies. Only this computer's own backups, so no two computers write the same file. A copy is the newest local backup (made current first if something changed) rewritten **without `catalog.db` and without `login.json`**, checked, written under a temporary name and renamed, and compared by SHA-256 with what was written. Name: `flickrsync-drive-<computer>-<YYYYMMDD-HHMM>.zip` in `FlickrSync/backups/<computer-id>/`. A failed write is retried an hour later, and a write refused for lack of room marks Google Drive *Full* (see *Google Drive space*).

**Test restore.** Once a week the newest backup is restored into a temporary folder, checked, and thrown away. The result shows in Settings ("Last test restore passed Sunday").

**Automatic recovery at start-up** (`recovery.py`, decision #80)
1. Before the databases are opened, the app runs `PRAGMA quick_check` on `state.db` and `catalog.db` and parses `settings.json`, `identity.json` and `login.json`. A file from a *newer* FlickrSync, or held open by another program, is not damage and is never touched. A first run (none of the files exist) does nothing. A missing `settings.json` with no copy anywhere is just the defaults; a missing `login.json` means the user is not connected, so it is never brought back.
2. If a file is damaged or missing, it is **moved** (with a database's `-wal` and `-shm`) to `damaged/<time>/` (kept 30 days; the newest set is always kept). All or nothing: if one can't be moved (it is in use), the ones already moved go back and nothing changes. Then `settings.json` is put back from its last-good copy; every other file comes from the newest backup that passes verification (checksum, `integrity_check`, row counts) and isn't from a newer FlickrSync.
3. **Catching up after the backup** (once the database is open; what is left survives a restart in `recovery.json`, and uploads wait until it is empty):
   - If `catalog.db` is damaged or missing, it's taken from the newest shared snapshot (this computer's own counts: after losing the catalog it is the best source), or else from the newest backup that holds a catalog, or else it is read from Flickr again.
   - Every folder is marked for a full rescan. The file index rebuilds from file headers, so this is fast.
   - This computer's ledger in the shared folder is replayed from the backup's time (from the beginning if no backup was usable). A `done` line marks its file uploaded and a `match` line marks it as already on Flickr, so nothing is uploaded again; a file whose size has changed since is left to be checked again. A `start` line with no `done`, `fail` or `match` leaves the file *Uploading* with its fingerprint, for step 4. Reading the ledger is streamed, so memory stays flat however long the history is.
   - The ledger is replayed a second time once every folder has been scanned, for files the backup had never seen. Replaying is idempotent.
   - The Flickr catalog is refreshed from its own watermark, which came back with `catalog.db`.
4. **Uploads that were in progress during a crash** (an "upload started" line in the ledger with no "finished") are held for 10 minutes. The app then checks Flickr for the file's `flickrsync:sha1` tag. If Flickr has it, it's recorded as uploaded; if not, it's uploaded again. This closes the one gap where an upload could finish on Flickr just before a crash.
5. A banner reports what happened, e.g. "Recovered from the backup taken 2:00 PM; 23 uploads replayed from the ledger; 1 interrupted upload confirmed on Flickr". Uploads resume only after recovery completes.
6. If no good local backup exists, this computer's newest Google Drive copy that passes verification is used instead (a damaged newest copy is skipped for the next one). The copy holds no Flickr login, so the banner says to connect Flickr again in Setup. Everything after that (catalog, rescan, ledger replay from the copy's time) is the same.

**Recovering on a new or rebuilt computer**
- Setup offers **"Restore this computer from a backup"** and lists the computers whose backups are in the `FlickrSync/backups` folder. Only the chosen backup is downloaded.
- Taking over a computer's identity is allowed only if that computer's heartbeat has been silent for at least 24 hours, and you confirm it. This avoids two live computers sharing one ID (see *Clone protection*).
- If there's no backup at all, nothing is lost that matters for duplicates. The shared snapshots, every computer's ledger and the hidden tags on Flickr still let the new install recognise everything already uploaded. Only this computer's skip log, statistics and Review decisions would start fresh.

**Manual control** (the **Backups** tab)
- Status: the last backup and whether it's verified, plus the next scheduled time. If a backup is being held, the reason is shown ("waiting for power", "skipped, no changes").
- Options: interval, the Google Drive copy on/off, space used.
- A list of recent backups with **Restore…**, plus **Back up now** and **Open backups folder**.
- Restoring asks for confirmation, keeps the current database aside, and runs the same catch-up steps as automatic recovery.
- CLI: `run.py --backup-now`, `run.py --restore latest` or `run.py --restore <file>`.

**Google Drive space** (a card on the **Backups** tab)
- **What it shows:**
  - The Google account's storage: used, total and free, as a bar split into *other things in your Google account*, *FlickrSync* and *free*. Google storage is shared with Gmail and Google Photos, so the card says when most of it isn't FlickrSync's.
  - FlickrSync's own use per subfolder (`backups`, `shared`, `export`, `drive-index`) and in total, plus this computer's share.
  - FlickrSync's weekly growth. Backups are capped by retention, so growth is mainly upload history (roughly 20 MB a week at today's pace).
  - **Check now** and **Manage Google storage** (opens Google's storage page).
- **How it's measured, without any Google API or extra login:**
  - **Account storage:** the free and total space the operating system reports for the Google Drive volume (`shutil.disk_usage` on the Drive path). Google Drive for desktop reports the account's storage there. If it can't be read, the card says so and shows only FlickrSync's use.
  - **FlickrSync's use:** the sum of file sizes in its folders, read from file listings. Online-only files aren't downloaded to measure them.
  - Checked every 6 hours, after each Google Drive backup copy, when a write to Google Drive fails, and on **Check now**. That's a few directory listings, no API calls.
- **Levels:**

  | Level | When | What happens |
  |---|---|---|
  | OK | At least 5 GB **and** 10% of storage free | Nothing |
  | Getting low | Under 5 GB **or** under 10% free | Amber badge and explanation on the card; a note on Overview linking to it |
  | Almost full | Under 1 GB free, or not enough for the next Google Drive copy plus 500 MB | The weekly Google Drive copy and creating a new-computer package pause; backups on this computer continue. A banner on every tab |
  | Full | Google Drive refuses FlickrSync's writes | Shared files can't be saved, so uploads pause, as when the shared folder is unreachable, until space is freed |

  The thresholds have fixed defaults; nothing to set. *Full* is cleared when a later check sees at least 1 GB free, or after a write succeeds. `drive-space.json` in the data folder keeps the last check, when a write was refused and one total per day for 30 days (for the weekly growth).
- **Never frees space itself.** FlickrSync doesn't delete anything to make room, apart from its own old backups under the normal retention rules.

**Settings file safety.** Settings are already written to a temporary file and renamed in one step. A copy of the last good settings (`settings.last-good.json`) is also written at every save, so a damaged settings file is replaced even between backups: by `Settings` when it loads, and by start-up recovery (which also sets the damaged file aside in `damaged/`).

**Manual restore** (`recovery.restore_backup`, `restore_cli`). The caller stops the engine and closes the database first; the CLI refuses while FlickrSync is running. A backup of the current files is made first (reason `restore`) when they are healthy. The chosen backup must pass its checks and not be from a newer FlickrSync. It restores `state.db`, `catalog.db` if the backup holds one, and `settings.json`; `identity.json` and `login.json` stay as they are unless damaged. The files that were there are kept in `damaged/`. Then the same catch-up steps run.

## Setup tab

A dashboard tab that walks through first-run setup on each computer. Every step is checked by the app itself, and each shows Done / Needs action / In progress / Optional / Not run yet.

**When checks run.** Only when needed: while the Setup tab is open, when you click a check button, and when something fails (an upload error, a missing folder). Nothing in Setup runs in the background. Once setup is complete, a quick **health check** runs at start-up and once a day: Python version, HEIC support importable (without loading it), the `FlickrSync` folder present and writable. A failure reopens the relevant step.

 The header shows "Setup not finished" and **Scan now** stays disabled (half strength) until all required steps pass. Uploads then wait for **Start upload now** (step 11, decision #143).

**Two paths.** At the top of the tab you choose **First computer** or **Adding another computer**.
- After step 3, FlickrSync double-checks: if other computers' heartbeats are already in the shared folder, it switches to *Adding another computer* and says so. If none are, a user who chose *Adding another computer* stays on it (Drive may not have brought the files over yet) and the test warns; otherwise it is *First computer* (decision #137).
- Both paths use the same step order. Google Drive comes early so the app knows which situation it's in.

| # | Step | First computer | Adding another computer | Required |
|---|---|---|---|---|
| 1 | Python | Shows the version and location found; Python 3.10+ is required. Includes install instructions for reference (see *Getting Python*). A second line, **Folder picker**, shows whether the Browse buttons' folder window is available (`tkinter` imports and, on Linux, a screen is set). If not, it says folders can't be chosen yet and gives the fix, `sudo apt install python3-tk` on Ubuntu/Debian, with a copy button and **Check again**; on Linux with no screen it says that instead, with no fix to run (the Folders tab's note does the same, decision #129). It never stops anything already running | Same | Yes for Python; the folder picker is needed only to add or change a folder (Ubuntu/Debian) |
| 2 | HEIC support | "Install for me" (below) | Same | No: HEIC files wait under Problems without it |
| 3 | Google Drive folders | Install Google Drive for desktop and sign in. **Choose a location** in Google Drive; **Create folders** makes `FlickrSync` and its subfolders there. Set `FlickrSync/shared` to available offline and tick the box saying so. Then **Test access**; the cross-computer check is skipped | Sign in with the **same Google account**, **choose the same location** (the existing `FlickrSync` folder is found and reused), set `shared` to available offline and tick the box, **Test access**, including the cross-computer echo (below) | Yes |
| 4 | Flickr API key | **Create** the app: link to Flickr's *Create an App* → non-commercial key, named FlickrSync; paste the key and secret | **Copy** the key and secret from Flickr's "your apps" page. Warns if the key doesn't match the other computers' | Yes |
| 5 | Connect Flickr account | `flickr.test.login` succeeds with upload-only access | Same | Yes |
| 6 | Name this computer | Set the name | Set it; must be unique among the heartbeats | Yes |
| 7 | Flickr library | **Read the whole library** from Flickr (~15 minutes, ~450 API calls), with progress. You can carry on with later steps meanwhile | **Start from another computer:** pick the one-time new-computer package from Google Drive and tick what to bring over (the package is deleted after import). Or build from the shared folder, or read the full library. On a rebuilt computer, also "Restore this computer from a backup" | Yes |
| 8 | Choose folders | Add folders on the Folders tab (Watch or Upload once) | Review the **known drives from your other computers**, then add any others | Yes: at least one folder |
| 9 | Start at login | Per-system switch (see *Running in the background*) | Same | No |
| 10 | Final check | The dry run below. A note explains that a new-computer package can be created on the Settings tab when you add your next computer | The dry run below | No (recommended) |
| 11 | Start uploading | **Start upload now** (below) | Same | Yes, once |

**Step 11: Start uploading** (button **Start upload now**; decision #143).
- The button is disabled until every other required step passes, and the step says to finish them first. Step 10 stays optional.
- **Until it is pressed nothing is uploaded,** including upload requests from other apps. Scanning and duplicate matching run as usual, so Review and Skipped can be checked first. When only the press is left, the status bar says *Ready: press Start upload now on Setup*.
- **Pressed once per computer.** The time is saved on this computer, so restarts, updates and start at login don't ask again. A required step that fails later pauses uploads, which resume by themselves once it passes. A computer set up from a new-computer package needs its own press.
- **A computer that has already uploaded something counts as started,** so an update doesn't stop it.
- Once started, the step shows Done with the date and time (no date for a computer counted as started) and no button. The POST takes no input and is refused while a required step fails.
- *Before uploads can start* has a line for it, and progress counts 11 steps.

**What you need** (a panel beside the steps on both paths):
- **Install yourself:**
  - Python 3.10 or newer
  - Google Drive for desktop
  - A web browser
  - On Ubuntu/Debian only, the `python3-venv` package, and `python3-tk`, which gives the **Browse** buttons (Folders tab, Google Drive location) their folder window. There is no path text box anywhere, so without it no folder can be added or changed until it is installed; uploads from folders already added keep running. Windows and macOS need nothing extra (the usual Python installers include it)
- **Installed by Setup:** HEIC support (`pillow`, `pillow-heif`). The HEIC library is bundled with `pillow-heif` on Windows, macOS and Linux (x86-64 and ARM64), so nothing else is needed for it.
- **Accounts:** the same Flickr account and the same Google account on every computer.
- **Git:** required to install and update with `git clone` / `git pull`. Downloading the repository as a zip instead needs no Git.
- **Not needed:** ffmpeg, ExifTool, compilers, separate HEIC libraries.

**Getting Python** (shown by the start-up file when Python is missing, and in step 1 for reference):
- **Windows:** in PowerShell, `winget install Python.Python.3.14`. Or download the installer from python.org and tick **"Add python.exe to PATH"**.
- **macOS:** the installer from python.org, or `brew install python` with Homebrew.
- **Linux:** usually already installed. On Ubuntu/Debian, `sudo apt install python3 python3-venv python3-tk` (`python3-tk` is only for the Browse buttons, but they are the only way to choose a folder).
- The Setup tab itself needs Python to open, so the **start-up file** is what helps on a computer without it:
  - `Start FlickrSync.cmd` on Windows, `Start FlickrSync.command` on macOS, `start-flickrsync.sh` on Linux.
  - It checks for Python 3.10+ before starting anything. **If FlickrSync's own environment exists, it uses that Python directly** and skips searching for a system Python, so normal starts (including at login) are quick.
  - If Python is missing or too old, it prints the steps above and waits. On Windows it offers to run the winget command, but only after you type **y**.
  - Once Python is there, it starts FlickrSync and opens the dashboard.

**Step 2: "Install for me".**
- **FlickrSync's own Python environment.** HEIC support is installed into a private environment (a venv) inside FlickrSync's data folder, never system-wide.
  - This works the same on every system. It's also needed on recent Ubuntu/Debian, where pip refuses installs outside a virtual environment (even `--user`).
  - Nothing else on the computer is affected.
- **The button does exactly two fixed things:**
  1. Create the environment if it doesn't exist: `<python> -m venv <data folder>/venv`.
  2. Install the two packages into it: `<venv python> -m pip install --no-cache-dir pillow pillow-heif`.

  It streams the output into the page and re-checks when it finishes.
- **No input is accepted.** The button sends no package names or arguments, and the server ignores anything in the request body. It's a POST, so the dashboard's localhost-only and custom-header protections apply.
- **Starting from the environment.** Once the environment exists, the start-up files and the start-at-login entry run FlickrSync with the environment's Python. The app itself still needs only the standard library.
- **Manual fallback:** `py run.py --install-heic` (`python3 run.py --install-heic` on macOS/Linux) does the same two steps from a terminal.
- **Check again** re-runs the import check.
- **If it fails** (no network, `python3-venv` missing on Ubuntu/Debian), the output is shown with the fix and the manual command.

**Step 3: Google Drive test** (button **Test access**; results are kept with a timestamp). The step asks for one **Google Drive location**. On the first computer, **Create folders** makes `FlickrSync` with `shared`, `backups`, `export` and `drive-index` inside it; on other computers the existing `FlickrSync` folder is found there.
- **Buttons,** in the order used: **Browse…**, the chosen path, **Create folders** (first computer only), **Test access** (decision #136).
- **Location rules** (decision #132): without **Create folders**, a `FlickrSync` folder must already be there, so a later computer never makes a second one; choosing the `FlickrSync` folder itself uses its parent.
- **A result belongs to one location and path:** changing either, or the tick box, drops it. After a test, other computers' heartbeats settle the path.
- **A refusal shows in the card of the step whose button was pressed** (decision #133), on every step.
- **Linux:** its own instructions and tick box wording (*The shared folder is kept on this computer*).
- **Changing a saved location is confirmed first,** as on Settings. The folder list says `shared` *should be* available offline until that is confirmed. A shared folder that appears after start-up is used from the next **Test access**, and a write error says why (decision #137).

1. **Google Drive for desktop is running and signed in.** Detected from its running process and the mounted drive (on Windows a drive labelled `Google Drive…`, or the account's address followed by ` - Google Drive`, cut at 32 characters, that holds a `My Drive` folder; two signed-in accounts give two places to choose from; the label holds the address, so it is shown only on this computer's Setup page and never stored or shared. On macOS the CloudStorage/Google Drive folder).
2. **FlickrSync folder found** (or created) at the chosen location, with its subfolders. A missing subfolder is created.
3. **Offline settings** (decision #99; titled so by #135). `shared` must be available offline, and `backups`, `export` and `drive-index` online-only. **macOS:** the file-provider status is checked; `shared` online-only blocks, an online-only folder set to offline is a warning. **Windows and Linux:** nothing can be read, so this check fails until the user ticks *I set shared to Available offline* (remembered with the time and the Google Drive location in `setup.json`; a different location asks again), and it then passes with a reminder to set the other three to Online only. The box is required, so step 3 can't be marked done without it.
4. **Can write and remove a file.** Writes one small test file with a random token in each folder, reads it back, then deletes it. These are the only files the test creates.
5. **Other computers found:** heartbeats of other computers, with their age. None is a warning on *Adding another computer*.
6. **Seen by another computer** (*Adding another computer* only). This proves sync really works. The test token is also written into this computer's heartbeat. Every other running FlickrSync records in its own heartbeat which tokens it has seen, and when that echo comes back here the check passes. It waits up to 10 minutes.
   - **Leaves no trace.** A token is written only while this computer is in Setup and expires after an hour, and echoes are dropped with it, so heartbeats never collect old tokens. Other computers look for tokens only while some heartbeat says it's in Setup.
7. **Same Flickr account.** The other heartbeats report the same Flickr account ID. A mismatch blocks uploads with a clear message.

**Step 10: Final check** (button **Run final check**; uploads nothing):
- Safety allowlist self-test (the same check the build test runs)
- Flickr login and API budget status
- The Flickr image server is reachable: one HEAD request on a catalog item
- Shared folder: re-runs checks 1–5 of the Google Drive test
- Free memory for HEIC conversion (at least 200 MB available)
- A dry-run match: picks a few local files, runs the full matching and claim logic without writing claims or uploading, and shows what would happen to each
- **First computer only:** a note explains that when you add your next computer, you can create a one-time new-computer package on the Settings tab.

## Skip log

Every photo or video that is not uploaded gets a permanent entry. Entries are never pruned, unlike the activity log.

| Reason | Detail recorded |
|---|---|
| Already on Flickr | Flickr ID and link, and how it was matched (exact / strong / file size / HEIC / video) |
| Uploaded by another computer | That computer's name, Flickr ID and link |
| Claimed by another computer | That computer's name (it uploads the file) |
| Duplicate of a local file | Path of the copy that was uploaded or matched |
| Marked "same" in Review | Flickr ID chosen, and which computer decided |
| Unsupported format | Extension (RAW such as .CR2/.NEF/.ARW/.DNG/.RAF/.ORF/.RW2, and other formats Flickr doesn't accept) |
| Too large | Size vs Flickr's limit (200 MB photo / 1 GB video) |
| Empty file | (none) |
| Photos or videos turned off in Settings | Which type. Turning it back on returns the waiting files (those over a size limit stay *Too large*); files already uploading carry on |
| Deleted on Flickr | Which app deleted it and when, or "missing at the weekly re-read"; **Upload again** puts it back in the queue |
| Possible match on Flickr | Only with **Uncertain matches: skip**. The candidate Flickr IDs and why it was uncertain (burst, edited copy, several candidates); **Upload anyway** puts it back in the queue |

- For files still on disk, the entry is the file's own row in the file index: status, reason code, match method or other detail (as codes or IDs), Flickr ID (if any), and time. When a skipped file disappears from disk, its entry moves to the small `skip_archive` table (folder, relative path, size and the same codes), so the log stays permanent. The readable wording is built when shown or exported.
- One entry per file. If the reason changes later (e.g. a file is edited and re-checked), the entry is updated.
- If a skipped file is later uploaded (e.g. "Upload anyway"), its entry is removed.
- Other files (documents, sidecars like `.AAE`/`.XMP`, system files) are not logged; they aren't photos or videos.
- Files Flickr rejects during upload are **Problems**, not skips. They have their own list with Retry.

**On the dashboard:** a **Skipped** tab with counts per reason, a reason filter, a path search, and a **Download CSV** button that exports the full log. The table has one **File** column (the name, with its folder and subfolder under it, so a long path never squeezes the other columns), then Reason, Detail, On Flickr and When (kept on one line). **Previous / Next** and "Page n of m" appear only when the log has more than one page. Cells that start like a spreadsheet formula (`=`, `+`, `-`, `@`) are prefixed with `'`. A download that stops with an error, or runs over 10 minutes, ends with an "EXPORT INCOMPLETE" line.

## HEIC conversion

- **Loaded only when needed.** Pillow and `pillow-heif` are imported the first time a HEIC needs converting or a Review thumbnail is made, not at start-up. A computer with no HEIC work saves about 25–30 MB of memory. The daily health check only confirms they can be found, without loading them.
- Decoded with `pillow-heif`, rotation applied, saved as a quality-95 JPEG.
- EXIF orientation is reset so the image isn't rotated twice.
- EXIF and the color profile are kept, so Flickr shows the correct date taken.
- The title is the original filename stem.
- The fingerprint tag uses the SHA-1 of the original HEIC.

## Folders and drives

- Add folders only with **Browse…** (there is no path text box; decision #105), which opens the computer's own folder window (on Windows, the same "Select Folder" window File Explorer uses; decision #104).
  - **How it works.** The button sends `POST /api/folders/browse` (the body is ignored) to the dashboard; **Check again** sends `POST /api/folders/picker-check`, and the dashboard's `app` section carries `picker` (true or false) so the page knows whether to show Browse or the note. The server starts a short-lived child process (`folderwindow.py`, run with `python -I` so it imports nothing from FlickrSync and reads no `PYTHON*` settings) that opens the system's folder dialog in front of the browser and prints the chosen path. If the child finds it can't use `tkinter` (exit code 2) the note is shown from then on; a dialog nobody answers is closed after 5 minutes and the page says it timed out (decision #106). A child process is used so the dialog's toolkit (`tkinter`, standard library) is never loaded into the main process (memory stays flat) and so the dialog always runs on its own main thread (required on macOS). Only one dialog at a time; it is closed after 5 minutes if nobody answers.
  - **It only selects.** The answer is the folder's path as text (or "cancelled"). The chosen path is shown as plain text; you still choose **Watch** or **Upload once** and press **Add folder**, and the usual checks apply (exists, is a folder, not inside the code or data folder, not already added). The dialog lists and changes nothing, and FlickrSync reads no folder contents for it. The dialog runs on the computer where FlickrSync runs, which is the only computer that can reach the dashboard.
  - **When it isn't available.** Browse is shown only if the picker check passes: `tkinter` can be imported and, on Linux, a screen is available (`DISPLAY` or `WAYLAND_DISPLAY`). Otherwise Browse is replaced by a note with the fix (`sudo apt install python3-tk`) and a **Check again** button; there is no path box to fall back on (decision #105). The result is cached for the session and re-run by Setup's **Check again**. On Ubuntu/Debian the fix is `sudo apt install python3-tk`; FlickrSync does **not** install it, because it is a system package and "Install for me" is limited to FlickrSync's own environment (safety rule 7).
- Every 15 seconds the app checks which **drives** are reachable: one check per drive or volume, however many watched and upload-once folders are on it. Folders follow their drive's state, and folders on an unplugged drive aren't checked at all:
  - Unplugged → *Offline*, and its queue waits.
  - Plugged back in → rescanned within seconds.
- **Quick rescan every 15 minutes:** only folders whose modification time changed since the last scan are listed again. New, deleted and renamed files change their folder's time, so they're found within 15 minutes.
- **Full rescan every 6 hours,** when a drive is plugged in, and with **Scan now.** This catches photos edited in place, which change the file's time but not the folder's.
- **FAT32 drives** don't update folder times reliably, so they always get full rescans. NTFS, exFAT, APFS, HFS+ and ext4 support quick rescans.
- **External hard drives are left to sleep.** After the scan on plug-in, drives the app detects as removable are rescanned only every 6 hours, so they can spin down. **Scan now** rescans them straight away. (Settings: "Rescan external drives every 6 hours / 15 minutes".)
- Every rescan only re-reads files whose size or date changed.
- A previously populated folder that looks empty is treated as unplugged, so its records are kept.
- Files modified in the last 2 minutes are skipped until the next scan, so partially copied files aren't uploaded.
- **Files that disappear** (deleted or moved by you or another app) leave the queue quietly. Moves published by your local photo app are applied without re-reading (see *Your local photo app*).
- Nested folders (one folder inside another, of either kind) are rejected.
- The same external drive can be plugged into any computer. Matching is by content and metadata, not by path or drive letter.

**Two kinds of folder** (chosen when adding one; a folder can be switched between them later):

| | Watched | Upload once |
|---|---|---|
| Meant for | Folders that keep getting new photos: Pictures, phone backups, a camera import folder | Archives and old backups that won't change: scanned albums, an old phone's backup, a finished project |
| Scanning | Quick rescans every 15 minutes, full rescans every 6 hours and on plug-in | One full scan when added. No background rescans afterwards, so its drive can sleep and nothing is re-read |
| When files are added later | Found automatically | Found only when you click **Rescan for new files** |
| Status shown | Online / Scanning / Offline, file counts, last scan | Scanning → Uploading (with progress) → Waiting for Review (if any of its files are there) → **Completed** |

**Upload-once lifecycle:**
1. **Added:** one full scan, then its files join the normal upload queue with the same matching, claims and skip rules as everything else.
2. **Uploading:** a progress bar shows files checked out of the total, with counts uploaded / already on Flickr / skipped and a time estimate.
3. **Waiting for Review:** if any of its files are on the Review tab, it isn't complete until you decide on them.
4. **Completed:** once every file has a final outcome (uploaded, already on Flickr, skipped or decided in Review), the folder is marked **Completed** with the date, e.g. "Uploaded Nov 12, 2026". Files that failed with a Problem keep it at "Uploading" until they succeed or are skipped.
5. **Rescan for new files:**
   - A **quick rescan** of just that folder: only subfolders whose modification time changed since the last scan are listed again, so a 50,000-file archive with a few new files is rescanned in seconds. Only new or changed files are queued.
   - FAT32 drives get a full rescan, because they don't update folder times reliably. A **Full rescan** link next to the button also re-reads everything, for photos edited in place.
   - When it finishes, the folder shows "last rescan Nov 18, 2026 (no new files)" or "(12 new files uploaded)". The original completion date is kept. The folder shows as Uploading again, without the date, while the new files are processed.
   - If the folder's drive isn't plugged in, the button is disabled with "plug in drive H: to rescan". A request made anyway is kept until a scan finishes, and is retried at the usual interval.
6. **Unplugged mid-upload:** an upload-once folder on a drive that's unplugged before it completes waits, like a watched folder, and carries on when the drive returns.

**Removing a folder** of either kind only stops FlickrSync from looking at it. Nothing on the computer or on Flickr is deleted, and its skip-log entries are kept.

## Uploading

- Oldest first.
- **Several uploads at once, adjusted automatically.** Much of each photo's time is Flickr processing it after the bytes arrive, so the connection sits idle unless another upload is running.
  - **Setting:** "Uploads at the same time": **Automatic (up to 4)** (default), or a fixed 1, 2, 3 or 4. A This computer setting.
  - **Automatic** starts at 2 for photos under 20 MB. Every 10 minutes it compares photos per hour at the current level with the level below. It adds one more (up to 4) only if the last step up made uploads at least 15% faster (at the start, when level 1 was never measured, it tries one step up from 2 and judges it against level 2's own rate; if that isn't 15% faster it goes back to 2 and doesn't try again for an hour) **and** the connection isn't saturated (transfer speed per upload isn't falling) **and** this computer's API allowance has room for the extra uploads this hour.
  - **It steps down** when throughput stops improving, on any HTTP 429 or upload error (straight to 1, then climbing again after 30 minutes), at the speed cap, and for files over 20 MB (large videos go one at a time). "Upload error" means a network or server problem, not Flickr refusing one particular file (that file becomes a Problem and the level stays).
  - **Judging a window.** A 10-minute window counts only when at least 2 small photos finished, no file over 20 MB ran, no removable-drive limit held a file back and the queue never ran dry; otherwise the level is left alone. Stepping down needs the level below to have been measured, so the first window at 2 changes nothing.
  - **The speed cap** is shared by all uploads together and paces the bytes read for each upload.
  - **External hard drives:** at most 2 at once for files on removable drives, so a spinning disk isn't made to jump between files. Internal drives and SSDs can use up to 4.
  - **HEIC:** conversions normally run one at a time. With at least 1 GB of free memory, two may run at once (about 50 MB more).
  - **Shown on Settings** ("Now: 3 at a time · 1,140 photos/hour") and on Overview's current-upload line.
  - **Expected gain:** roughly 2× the photos per hour of one at a time on a fast connection, about the same as two at a time on a slow one, never worse. The API budget limits the real gain, especially with several computers.
- **Statistics.** Each file that reaches a final outcome gets one `upload_stats` row: uploaded, already on Flickr (including uploaded by another computer), other skip, or error (a Flickr rejection, or a failed try that will be retried). A file that vanished, changed or is still waiting gets none. For an upload, `upload_ms` is the time to send the bytes and `wait_ms` the time after the last byte until Flickr answered; `hash_ms` and `check_ms` are measured when the file is claimed.
- Files are streamed from disk.
- **Two reads per uploaded file (measured, decision #77).** A file's SHA-1 is its claim key, so it is computed when the file is claimed, before the claim wait (at least 10 minutes, up to hours when the queue is long). The upload reads the file again later, from the disk and not the cache. A fingerprint already known from the same size and modified time is reused, so a file the local photo app hashed isn't read a third time. Skipping the claim wait when no other computer is online was considered and **rejected**: it reopens a duplicate race.
- **Ledger writes.** `start` is written and flushed to disk immediately, because nothing is uploaded unless it is on record. `done`, `fail` and `match` lines are batched and written at most every 10 seconds, before the next `start`, and at shutdown, without a separate flush to disk for each. Every upload used to change a Google Drive file twice, and a ledger month file can reach about 100 MB. A `done` lost in a crash is settled by *After a crash* from the library list.
- **People tags removed in memory** when that setting is on (see *Your local photo app*): only a JPEG's small header segments are rewritten (a PNG or TIFF has its XMP packet replaced in place, same size, with the PNG checksum recomputed); the image data streams from disk unchanged.
- **HEIC in memory.** HEIC files are converted to JPEG in memory and streamed from there; no temporary file is written. That uses about 50 MB of memory briefly, and conversions run one at a time.
- **The pipeline for one file, in order:** (1) take the next waiting file; (2) check it still exists with the same size and modified time; (3) fingerprint it (the claim's key is its SHA-1, so this comes before the claim; a fingerprint already known from the same size and time is reused); (4) check again with the fingerprint: the same content already on its way from this computer, the user's Review decisions, other computers' ledgers, the catalog's fingerprint tags; (5) write the claim; (6) wait for it to settle and resolve it (a lost claim becomes a skip, "Claimed by <computer>"); (7) just before uploading, check size and time again and repeat step 4 (the catalog may have changed); (8) check the pause conditions below; (9) wait for the API allowance if it's used up; (10) write the ledger line "upload started" (if it can't be written, nothing is uploaded); (11) strip people tags or convert HEIC, in memory, and upload; (12) queue "upload finished" with the Flickr ID for the next batch write (a line the shared folder won't take is kept, at most 500, and retried); (13) mark the file done.
  - **Network errors and HTTP 429** retry with back-off; the file stays queued and its "upload started" row is dropped. **A Flickr rejection** goes to Problems with Flickr's message. **A file that vanished** leaves the queue with no Problem. **A crash mid-upload** leaves the file *Uploading* and an "upload started" row; see *After a crash* below. **A network or server error after the last byte was sent** is treated the same way, not retried: Flickr may already have the file, so it stays *Uploading* and *After a crash* settles it from the library list (an answer from Flickr itself, such as a temporary error code, is a definite failure and does retry). **Flickr's error codes** (from its upload documentation, decision #88): *upload limit reached* (6) pauses uploads until cleared; *login failed or invalid token, insufficient permissions, invalid API key, invalid or missing signature* (96 to 100) pause them with "Flickr rejected the login"; *SSL is required* (95) pauses them with a note about the secure connection; *temporary* codes (0 videos disabled, 3 general failure, 14 at capacity, 105 unavailable, 106 write failed, or a failure with no code) are tried again with a growing wait, six times at most, then the file is a Problem; every other code (no photo, zero size, type not recognised, video limit, too large, duplicate detected, non-safe content) is a Problem for that file with Flickr's message, and the rest of the queue carries on.
- **After a crash.** A file left *Uploading* is never sent again until it is shown not to be on Flickr. At start-up, and every few minutes while any remain, FlickrSync settles each one in this order:
  1. **Our own history:** a `done` line for its fingerprint means it finished (no API call).
  2. **The library list:** the catalog is refreshed (the usual shared 5-minute refresh) and searched for the fingerprint tag. An item uploaded from this computer means it arrived: the file is marked uploaded and the missing `done` line is written. An item another computer uploaded means the file is skipped as already on Flickr.
  3. **Not there:** 30 minutes after the upload began (long enough for it to show in the library list; to be measured, see *Assumptions to verify*), the file goes back to waiting to upload through every normal check again, and a `fail` line ("interrupted") tells the other computers to stop waiting for it. Sooner, it stays *Uploading*.
  4. **Can't tell:** if the library list couldn't be read for 6 hours, the file becomes a Problem ("Upload was interrupted and couldn't be confirmed on Flickr") with two buttons: **It's on Flickr** (skip it) or **Upload again**. FlickrSync never guesses, because a wrong guess is a duplicate in a very large library. The dashboard's **Retry** never touches these (they are marked with their own reason code); only the two buttons settle them.
- Retries use exponential backoff.
- If Flickr rejects the login, the account is full, the shared folder is unreachable, a cloned computer ID is detected, setup isn't finished or a recovery is in progress, uploads pause and a banner explains why.
- When this computer's API allowance for the hour is used up, it waits rather than failing, and the dashboard shows when it resumes.
- Files Flickr rejects (e.g. unsupported codecs) appear under Problems with Flickr's message.

## Resource use

- Runs at below-normal process priority.
- Four background threads that sleep when idle: drive watcher, catalog sync, shared-folder sync (heartbeat, ledgers, claims), uploader (up to four uploads at once). Backups run as a scheduled job on the catalog-sync thread, copying the database in small steps.
- See *Efficiency* for scanning, network and dashboard savings.
- The time estimate is recalculated every 5 minutes from a few small queries.
- Optional upload speed cap.
- Small pauses while scanning very large drives.

### Engine scheduling (`engine.py`, step 5d)

`engine.py` only decides *when* the existing modules' methods run. It never calls Flickr or touches photo files itself.

| Thread | Runs | Sleeps until |
|---|---|---|
| **Drive watcher** | Quick and full rescans on the *This computer* intervals; drive plug and unplug (`drives.py`); `LocalApps.release()` when hashing pauses. A scan stops between subfolders when asked. | A scan is due or a drive changes |
| **Catalog sync** | Catalog refresh (at most every 5 minutes), the weekly re-read, snapshots, `RemoteApps.poll` and `LocalApps.poll` every 15 minutes (once the library has been read). Backups join this thread in step 6. | The next job is due |
| **Shared-folder sync** | Heartbeat (on change at most once a minute, otherwise every 4 minutes), `Decisions.poll`, `PeerLedger.poll`, claim clean-up, shared settings, the API budget | The next job is due |
| **Matcher and uploader** | The matcher once the catalog is ready; hashing of files in Review (low priority, so decisions can find them); `recover_interrupted` at start-up and every few minutes while any file is *Uploading*; up to 4 upload workers (the limit comes from `Parallelism`) looping on `claim_next`, `settle` and `upload_next` | The queue is empty or a pause condition holds |

- **One loop per thread:** run the jobs that are due, then sleep until the next due time or until woken by an event (a drive change, a new setting, stop). There is no general scheduler class.
- **Pause conditions** are answered by one function, `pause_reason()`: login rejected, account full, shared folder unreachable, cloned computer ID, setup unfinished, recovery running, or the user's own pause. While it returns a reason, the upload workers take no new file; an upload already running finishes. The dashboard banner (step 9) shows the reason.
- **Errors:** a job that raises is logged as an Activity event and retried with back-off; it never ends its thread. Three failures in a row show a Problem.
- **Start and stop:** `start()` and `stop()`. Stopping lets running uploads finish, closes each thread's database connection and releases the lock. Each thread has its own connection (`db.py`).
- **Bounded hand-over:** threads pass work through bounded queues, never lists of callbacks.
- **Testable time:** the clock is injected and `tick()` runs the due jobs once, so tests are deterministic and the simulation can drive several engines.
- **Heavy jobs wait for power (decision #77).** One gate, `heavy_ok()`, holds the full rescan, the weekly re-read, snapshot building, `hash_review` and HEIC conversion while the computer is on battery. It's the same rule backups already follow, including the exception: a job that is badly overdue (backups: the last good one over 6 hours old) runs anyway. Uploads themselves aren't held. Power state: Windows `GetSystemPowerStatus`, macOS `pmset -g batt`, Linux `/sys/class/power_supply`; a computer with no battery, or whose state can't be read, counts as on power.
- **After sleep or a long gap.** If more than 2 minutes pass between ticks (sleep, hibernation, a clock change), due times are recomputed and the jobs that became due run one at a time, a few seconds apart, not all at once. Claims expire by wall-clock time, and the call counter and upload-speed windows already cope with a gap.
- **Logging.** The standard `logging` module, INFO by default, in the 5 × 5 MB rotating file; `--debug` or `FLICKRSYNC_DEBUG=1` adds detail. There is no Settings option for it.
- **Memory watch (5e, decision #78).** With a `MemoryWatch` the `memory` job (shared-folder thread, every minute) asks for a restart as described in *Memory*. Upload workers are counted while inside the upload step, so "idle" means none is.
- **Not in the engine:** the process re-launch after `restart_ready` (step 8/9), the server (step 9), backups (step 6), the Setup flow (step 8).

## Memory

FlickrSync runs for weeks without restarting, so memory use must stay flat.

**Budget**
- **Normal:** under about **150 MB** while scanning, matching and uploading.
- **Short peaks:** HEIC conversion adds about 50 MB per image, one at a time (two only with at least 1 GB free memory). Parallel uploads stream from disk, so they add little.
- **Shown on the dashboard:** the Overview header shows current use, e.g. "Memory 96 MB · CPU 2%".

**Rules for the code**
- **Bounded collections.** The upload queue, claim batches, the dashboard's list of changes, the in-memory activity log (last 500 events) and any cache (e.g. Review thumbnails, at most 50) have fixed maximum sizes. No list or dict grows with the number of files or library items.
- **Big data stays in SQLite.** The 200k-item Flickr catalog and the 150k-file index are queried as needed, never loaded into Python dictionaries. Scans and catalog reads work in pages (e.g. 1,000 rows or one directory at a time).
- **Streams, not whole files.** Uploads, hashing and HEAD checks read files in chunks. Only HEIC conversion holds one decoded image, and it's released right after.
- **Always closed.** Pillow images, database cursors, HTTP responses and file handles are closed with `with` blocks, including on errors.
- **Other computers' files.** Reading ledgers and claims keeps only a position per file, never the lines already read.
- **No reference cycles from callbacks.** Threads hand work over through bounded queues, not lists of callbacks or closures that keep old objects alive.

**Self-restart safety net (5e, decision #78).** Python doesn't always return freed memory to the operating system, even without a leak.
- **What is measured:** this process's resident memory (Windows working set, `/proc/self/statm`, `ps -o rss=`), read once a minute by the engine's `memory` job (`cedarwoodcommon/memory.py`; unreadable counts as "don't know" and never restarts). `tracemalloc` is for the soak test only.
- If memory stays above **400 MB for 10 minutes** (dropping below it starts the count again), the engine pauses new uploads ("Restarting to free memory"), lets running uploads finish, and when none is running (or after at most 30 minutes) sets `Engine.restart_ready` and calls `on_restart`. The process owner (`__main__`, step 8/9) then calls `stop()` and starts a new process; the engine never does that itself.
- Everything resumes from the database, so nothing is lost or uploaded twice (an upload cut after the 30-minute wait is settled by crash recovery).
- No second restart within **1 hour** of the last.
- The restart is noted in Activity. Three restarts in 24 hours show a Problem with the memory figures, pointing to a real leak. The restart times (at most 3, with the MB at each) are kept in `memory-restarts.json` in the data folder, replaced atomically.
- It's not a setting; the thresholds are fixed defaults.
- **Free memory:** `memory.free_bytes()` (Windows `GlobalMemoryStatusEx`, `MemAvailable`, `vm_stat`) is there for the HEIC rule "two conversions only with 1 GB free"; step 8/9 wires it.

**Checking it**
- **Soak test** (`tests/test_soak.py`; a short run in the everyday tests, thousands of uploads with `FLICKRSYNC_SLOW_TESTS=1`): the real matcher and uploader against a fake client that discards the data, with new files, scans, claims, settles, uploads, ledger flushes, HEIC conversions and dashboard-style reads each round. After a warm-up, `tracemalloc` is read each round; it fails if the last quarter holds more than 64 KB (128 KB in the slow run, where it measured about 10 KB of drift over 3,000 uploads) above the first, and prints the ten lines that grew most. It also checks the retry and ready limits.
- **Real use:** during the build, memory is watched on the real computers over several days, with large drives and many HEIC files.

## Storage

FlickrSync should take little disk space on each computer and in Google Drive, and stay that way over years of use. Every place it stores something has a budget, a cap or a rollup, and a test checks the totals.

**In the code folder** (not the data folder; static, replaced by an update): the dashboard page (~90 KB) and `flickrsync/fonts/` (310 KB). Nothing the app writes goes there.

**On each computer** (the data folder; figures at today's scale: ~200k library items, ~150k local files)

| What | Typical | Hard limit | How it's kept in check |
|---|---|---|---|
| `state.db` | ~32 MB | 45 MB (test) | Compact schema (see *Database design and footprint*) |
| `catalog.db` | ~25 MB | 35 MB (test) | Same; rebuildable, so only one copy kept locally. Includes tombstones and aliases (~40 bytes each) and each photo's secret (~2 MB at 200,000 items; 23 MB measured at full scale, decision #108) |
| Running totals (`totals` in `state.db`) | < 50 KB | One row per folder × status × skip reason (a few hundred) | Kept by triggers; rebuilt from scratch nightly, which also drops rows that reached zero |
| Subfolders (`dirs` in `state.db`) | ~1 MB (20k subfolders) | Part of the `state.db` budget | One row per subfolder of a watched or upload-once folder; deleted with its folder, or when a rescan finds the subfolder gone |
| Settings and identity (`settings.json`, `identity.json`, `login.json`, `flickrsync.lock`) | < 20 KB | (fixed) | Replaced in one step, never appended; the lock file is empty |
| Other computers' upload history (`peer_ledger` in `state.db`) | ~7 MB (150k fingerprints) | 300k rows (test); ~14 MB | One row per fingerprint: 20-byte SHA-1, line type, Flickr ID, computer, time (~45 bytes). Filled incrementally from the other computers' ledgers (only new lines; one byte position per file). A confirmed match is kept (it saves re-matching); "upload started" rows are dropped when the upload finishes or fails, or after 2 days; "upload finished" rows after 30 days, by when the library list holds the item with its fingerprint tag. This computer's own lines are never copied in. A new computer reading old ledgers skips lines already past those limits |
| Review decisions from every computer (`decisions` in `state.db`) | < 1 MB | ~10,000 rows (a few hundred typical) | One row per file fingerprint the user decided on, from any computer (including this one): the choice (same / upload / upload again), the Flickr ID, time and writer; the newest decision wins, ties to the larger computer ID. Filled incrementally from the decisions files; never pruned (it is the user's own record). Also holds which computers were forgotten |
| Local API: paired apps (`api_apps` in `state.db`) | < 1 KB | 20 apps | One row per paired app (name, version, SHA-256 of the token, permission bits, times); a revoked app's row is deleted. Pending pairing requests are held only in memory (at most 5, gone after 10 minutes or a restart) |
| Other computers' claims (`peer_claims` in `state.db`) | ~3.6 MB (measured at 100,000 rows) | 100,000 rows (test) | One row per claim line from the other computers: 20-byte SHA-1, computer, time. Filled incrementally from their claim files (one position per file; an unchanged file isn't opened) and pruned after 24 hours, or later while one of our own claims is older than 18 hours: a claim only counts if it is within 6 hours before ours, ours are renewed at 5 hours, and a paused or sleeping computer can hold older ones |
| HEAD size results (`head_sizes` in `state.db`) | ~0.4 MB (measured at 20,000 rows) | 20,000 rows | One row per Flickr item whose original size was looked up (ID, size). The oldest rows go first. An original never changes, because FlickrSync never edits and nothing else may replace it, so a row stays right |
| Memory restarts (`memory-restarts.json`) | < 1 KB | 3 entries | The last three restart times with the MB at each; replaced in one step, never appended; entries older than 24 hours are ignored |
| Setup state (`setup.json`) | < 5 KB | (fixed) | Which path was chosen, the last Google Drive test (each check with its time), the last final check, the last health check and when **Start upload now** was pressed. (The chosen Drive location is the `drive_location` setting; each step's state is worked out when asked, not stored.) Replaced in one step, never appended; echo tokens are never stored here |
| Start-at-login state (`autostart.json`) | < 1 KB | (fixed) | Whether the app has started from the start-at-login entry since it was turned on, so Settings can say "On" instead of "On · from your next sign-in". Deleted whenever the entry is turned on or off |
| Drive space notes (`drive-space.json`) | < 2 KB | 1 file | The last Google Drive space check, when a write was last refused, and one total per day for 30 days; replaced in one step, never appended. Not in backups |
| Last good settings (`settings.last-good.json`) | < 20 KB | (fixed) | A copy of `settings.json` written at every save, replaced in one step, never appended. Not in backups (it is derived) |
| Recovery state (`recovery.json`) | < 2 KB | 1 file | Written only after a restore: what was done, and which catch-up steps are still to do. Deleted when the user closes the banner and nothing is left to do |
| Write-ahead logs | ~0–10 MB | 64 MB each | `journal_size_limit`, truncated when idle |
| Local backups | ~250 MB | 2 GB (setting) | Retention 8 recent / 7 daily / 4 weekly; library list only in the 2 newest daily; compressed; skipped when nothing changed |
| Log files | ~10 MB | 25 MB | Rotated: 5 files of 5 MB. INFO by default, so a quiet day writes little; `--debug` or `FLICKRSYNC_DEBUG=1` turns on more (not a setting) |
| HEIC support (`venv`) | ~45 MB | (fixed) | Only `pillow` and `pillow-heif`; installed with `--no-cache-dir`, so pip keeps no download cache |
| `damaged/` | usually 0 | (see below) | Damaged files set aside during recovery are removed after 30 days; the newest set is always kept |
| Downloads | 0 when idle | (none kept) | Snapshots, drive file indexes and new-computer packages are read and then deleted; nothing is kept after it's imported |
| Temporary files | 0 | (none) | No temporary copies of photos or videos (HEIC is converted in memory); temporary names are used only while writing a file, then renamed. While a backup runs, a `~work-…` folder in `backups/` holds a scratch copy of the databases (about the size of `state.db`); it is removed at once and any leftover (`~` names) at start-up |
| App itself | ~2 MB | | Standard library only |
| **Total** | **~380 MB** | **~2.2 GB** | Most of it is local backups, which you can cap lower in Backups |

**In Google Drive** (the `FlickrSync` folder; shared by all computers)

| Folder | Typical | Limit | How it's kept in check |
|---|---|---|---|
| `shared/` | ~85 MB for 2 computers | grows ~20 MB a week | One compressed snapshot for everyone, rewritten only when the library changed; claims files deleted after 2 days; ledger months compressed after 3 months; heartbeats and settings replaced; drive lists compacted |
| `backups/` | ~50 MB per computer | 4 weekly per computer | Retention; no library list (the shared snapshot covers it); no copy when nothing changed |
| `export/` | 0 (~18 MB while a package waits) | 1 package per computer, compressed | Deleted after import or after 7 days |
| `drive-index/` | ~15 MB per external drive | 1 current copy per drive | Compressed; written only when the drive's files changed, at most daily; older copies deleted by their owners; removed when a drive's folders are removed on every computer |
| **Total, 2 computers** | **~230 MB** of files (see *Hidden space* below) | | Shown on the **Google Drive space** card |

**Hidden space (decision #77).** Google Drive for desktop keeps replaced versions and deleted files for up to 30 days (to be checked on the real Drive: see *Assumptions to verify*), and they may count toward the account's storage. The tables above count file sizes only. Worst case with the old daily rules was about 1.5 GB hidden for two computers and two drives (30 days of 6 to 10 MB snapshots, 12 MB deleted backups per computer and 15 MB drive indexes); the weekly rules cut that by about 7 times. The **Google Drive space** card reports the account's real free space (from the volume), so it stays right, and says its "FlickrSync's use" line counts files only. The footprint test includes a 30-day versions-and-Trash model.

**Rules for the code**
- **Everything that grows has a limit.** Any new table, file or folder needs a typical size, a limit and a way to stay under it (cap, retention, rollup or replacement), added to the tables above before it's built.
- **Never store what can be derived or fetched again** (URLs, labels, readable text, thumbnails). Review thumbnails are made in memory when shown, never saved.
- **Never copy photos or videos.** FlickrSync reads them in place.
- **Delete what's done.** Downloaded snapshots, indexes and packages are removed once imported. Old claims files, expired packages, old backups and old `damaged/` sets are removed by their owner on schedule.
- **Only touch your own files.** Clean-up removes only files FlickrSync created, and in Google Drive only this computer's own files (the one exception is deleting a new-computer package after importing it).

**Visible and checked**
- **Backups tab:** database sizes by table (as before), plus a short **On this computer** line: data folder total, with backups, databases, logs and HEIC support listed. The **Google Drive space** card shows the Drive side.
- **`run.py --footprint`** prints both tables with real figures. It replaces `--db-report` and includes the per-table database detail.
- **A footprint test** (marked *slow*) simulates a year of use at today's scale (daily scans, uploads, backups, a weekly re-read, two computers sharing a folder). It fails if the data folder goes over **600 MB** with default settings, if `FlickrSync/` in Google Drive goes over **250 MB per computer**, or if anything outside the tables above appears. It also checks that an unchanged library and unchanged drives cause no snapshot or index rewrites.

## Efficiency

Summary of the savings built into the design. Each item is described in full in its own section.

| Area | What's done | Saves |
|---|---|---|
| Database | Split into `state.db` + `catalog.db`; skip log read from the file index (*Database design and footprint*) | ~57 MB instead of ~70 MB; backups ~12 MB |
| Drive space | Backups in a separate online-only folder; one shared snapshot; daily claims files cleaned up; change-driven heartbeats (*Multiple computers*) | ~275 MB of local disk per extra computer; most Drive sync churn |
| Disk reads | Quick rescans of changed folders, full rescans every 6 h; external drives left to sleep; upload-once folders never rescanned in the background; a fingerprint from the local photo app is reused (*Folders and drives*, *Uploading*) | ~95% of rescan reads. (Each upload reads its file twice, once to fingerprint and once to send; the earlier "half the reads" claim was wrong, decision #77) |
| Disk writes | HEIC converted in memory (*Uploading*) | One temporary file per HEIC |
| API calls | Catalog refresh every 5 minutes instead of per upload; one computer does the weekly full re-read (*Multiple computers*) | About half of all API calls, so roughly twice the uploads within the budget |
| Network | Reused connections (HTTP keep-alive) for API calls and size checks; gzip-compressed API responses; up to 4 size checks at once during matching | ~100–300 ms per request; catalog reads ~100 MB → ~16 MB; a first run several times faster |
| Throughput | Up to 4 photo uploads at once, adjusted automatically (*Uploading*) | Up to ~2× photo throughput on fast connections |
| Dashboard | Running totals instead of recounting; tiered polling (*Dashboard*) | Nearly all dashboard CPU |
| Google Drive sync | Drive file indexes written only when changed (at most weekly) and one copy per drive; snapshot and package compressed, snapshot skipped when the library is unchanged; drive lists compacted (*Regular sharing between computers*) | ~200 MB a day of Drive sync with a few external drives; Drive use ~600 → ~400 MB for 2 computers |
| Local backups | Library list only in the 2 newest daily backups (*Backups and recovery*) | ~80 MB per computer |
| Code | One importer for the new-computer package and the shared folder; slow tests separated from quick ones | One import path to build and test; fast everyday test runs |
| Folders and Setup | Quick "Rescan for new files" on upload-once folders; per-folder counters; one reachability check per drive; Setup checks only on demand plus a daily health check; echo tokens expire; HEIC support loaded on first use; start-up file uses the venv Python directly | Minutes of drive reading per archive rescan; ~25–30 MB of memory without HEIC work; idle background work |
| Efficiency pass 4 (decision #77) | Ledger `done` lines batched; weekly snapshot, drive index and Drive backup; `peer_claims`; `head_sizes`; unchanged other-app files skipped; heavy jobs wait for power; wake staggering; local API limits | About half the Drive file changes per upload; about 7× less hidden Drive space; ~0.9 s CPU per settle saved; 20,000 deletions apply in 0.4 s instead of 2.7 s (**built and measured, batches A to D**) |

**Efficiency pass 4: what it measured** (23 Nov 2026, local temp disk, fake client, nothing real called). 100 uploads: 2 ledger appends and 2.05 flushes to disk per file (about 29 ms each), 1.0 upload call per file, 2 reads per file. One settle against four computers' 72,000 claim lines each: 0.94 s. An idle other-apps poll: 2 ms for 1 app, 21 ms for 10 apps and 55 files. `state.db` 27.9 MB and `catalog.db` 20.9 MB at full scale; a 200,000-item snapshot 6.4 MB compressed (synthetic titles). 690 quick tests in 62 to 76 s; 204 s with `FLICKRSYNC_SLOW_TESTS=1`.

**Tests it adds** (each batch lists its own in STATUS.md): a Drive-traffic simulator counting file changes × size for a simulated 8-hour day and the 150k-file first upload; a second other-apps poll opens 0 files and writes nothing, and one with no new lines looks up no volumes; settles read only the last 6 hours of claims; no job behind `heavy_ok()` starts on battery unless overdue; a clock jump of 8 hours runs each job once, staggered; a second matcher pass makes 0 HEAD requests; a replaced stream file loses no lines; 20,000 deletions apply in under 1 s; the footprint test's 30-day Drive model; the 12-seed simulation in under 60 s (**built in batch C**: the seeds of one test run in 6 threads, 133 s → 52 s).

**Network details**
- One persistent HTTPS connection (`http.client`) is kept per host (`api.flickr.com`, `up.flickr.com`, the image servers). It reconnects automatically after errors or idle timeouts.
- API requests send `Accept-Encoding: gzip`, and the replies are decompressed with the standard library.
- **Size checks during matching:**
  - Up to 4 HEAD requests run at once, on a small fixed pool of connections.
  - They're polite to Flickr's image servers: at most 10 a second in total, and they back off on errors.

## Dashboard

- **Look (decisions #115 and #116):** every tab follows `docs/DESIGN.md` (tokens, type, shape, components), enforced by `tests/test_design.py`; the mockup canvas has a **Style guide** screen. Each tab opens with a page title and intro outside the cards (Overview opens with the Flickr library card). Not built yet, planned later as a feature because they need new data: Overview's *Now uploading* card, the estimate card's stat tiles and per-day strip, and progress bars on the Computers rows.
- **Overview:**
  - Status: Setup not finished / Reading library / Running / Paused (with reason) / Waiting for drive / Waiting for shared folder / Waiting for API allowance
  - Totals and current file progress and speed
  - **Estimated time to finish** card (see *Upload statistics and time estimate*)
  - **Folders** summary line: counts of watched and upload-once folders, anything offline, uploading or waiting for Review, with a link to the Folders tab
  - **Computers** card:
    - For each computer: name, status, last seen, uploads, estimated finish, FlickrSync version (flagged when it differs)
    - API calls used against its current allowance, including its share of idle computers' spare
    - Shared-folder status and claims settling
    - Up to four computers show as cards; more switch to a compact table. Inactive computers are collapsed.
  - Catalog sync progress
  - Recent uploads linking to Flickr
- **Folders:** known drives from your other computers (when any are suggested), an Add-a-folder bar (press **Browse…** for the system's folder window, which shows the chosen path as plain text, then **Watch** or **Upload once**; with Upload once an optional **Tags for this folder's uploads** box appears under the Browse note and **Add folder** moves below it; with Watch the box is hidden and Add folder stays beside the choice), and two sections:
  - **Watched:** each folder with its Online / Scanning / Offline badge, file counts, last scan, and Remove.
  - **Upload once:** each folder with its status (Scanning, Uploading with a progress bar, Waiting for Review with an Open Review link, Completed with the date). It also shows the last rescan's date and result, the folder's tags with **Edit tags** (a text box with Save tags and Cancel; the change applies to files uploaded from then on, and files already uploaded keep their tags), **Rescan for new files** (disabled while the drive is unplugged), and Remove.
- **Review:** local file (JPEG thumbnail, including for HEIC) next to the candidate Flickr thumbnails. Actions: "Same, skip" and "Upload anyway", one at a time or in bulk (decisions #107 and #108).
  - **Previews.** The local preview is made in memory when shown (Pillow when installed; without it a small (up to 4 MB) JPEG, PNG or GIF is sent as it is; a video shows a placeholder), at most 50 kept, never saved. The Flickr preview is the photo's `_q` picture from Flickr's image server, built from the **secret** the catalog now keeps for every photo (`catalog.db` format 2, snapshot minor 6, spec v1.7). The dashboard's content-security policy allows `https://live.staticflickr.com` for images and nothing else outside. A photo whose secret isn't known yet, or that Flickr won't show to a browser that isn't signed in (a private photo), shows "No preview yet" or "No preview" and an **Open on Flickr** link.
  - **Upgrading.** The first start after the upgrade adds the column and asks for one full re-read of the library (the normal weekly re-read, brought forward: about 450 API calls once, claimed by one computer, which then writes a snapshot the others import). Until it finishes, previews of Flickr photos show "No preview yet".
  - **Deciding.** Each choice is recorded in the shared decisions (so every computer applies it) and then applied here. If the file has no fingerprint yet (files on external drives aren't fingerprinted in the background) it is read now. If the shared folder can't be written the choice is refused, not half-made. **Mark all as already on Flickr** only takes files with exactly one live candidate; files with several or a deleted candidate are left for the user. Bulk actions stop after 500 files or 20 seconds and say how many are left. Only one decision is made at a time on a computer, and a file settled in the meantime is not announced to the others (decision #109). Without Pillow a plain JPEG, PNG or GIF up to 4 MB is sent as it is.
- **Skipped:** the skip log, with filter, search and CSV download.
- **Problems & Activity:** errors with Retry, plus an event log.
- **Backups:**
  - Backup status, interval, Google Drive copy, space used, list with Restore…, Back up now, Open backups folder.
  - The size of `state.db` and `catalog.db` by table, with their free space.
  - **Google Drive space:** account storage used/free with FlickrSync's share, FlickrSync's use per subfolder, weekly growth, the space level (OK / Getting low / Almost full / Full) with what each means, **Check now** and **Manage Google storage**.
  - A **Recovery** card: last start-up check, any automatic recoveries, and how to restore a rebuilt computer.
- **Settings:**
  - Flickr account: who's connected (upload-only access) and Disconnect. The API key and connecting are handled on the Setup tab (steps 4 and 5), which Settings links to; Settings doesn't show the key or secret
  - Privacy, scan interval, external-drive rescan interval, speed cap, "Uploads at the same time" (Automatic up to 4, or 1–4) with the current level and photos per hour
  - This computer's name, **Google Drive location** (with the FlickrSync subfolders it uses), claim wait, Forget computer
  - **Version** (e.g. "Version 1.3.0 (a1b2c3d)"), with a note when another computer runs a different version
  - **Restart or quit** (decision #125), a card at the top of the right-hand column, above *Safety guarantees* (built): **Restart** (no question; the page reloads by itself when the app is back) and **Quit** (asks first: uploads and scans stop, the page stops working, how to start again) use the app's own orderly close (the same one a memory restart and a restore use: uploads in flight finish or are retried, files are closed), never a kill. Each is a POST (`/api/restart`, `/api/quit`) with the usual custom-header and Host checks; a paired app cannot call them (the local API can only ask, never act). After Quit the page shows "FlickrSync has stopped" and how to start it again.) Each is a POST (`/api/restart`, `/api/quit`) with the usual custom-header and Host checks, and a paired app cannot call them (the local API can only ask, never act; this is the dashboard's own API). After Quit the page shows "FlickrSync has stopped" and how to start it again.
  - **Shared automatically with your other computers:** a table of everything shared, why, and when this computer last updated it, plus a pointer to import (Setup step 7)
  - **Prepare a new computer:** the one-time package's status (ready, expiry, or last imported and deleted), location, contents, **Create a new package** and **Delete package**
  - A **Shared** or **This computer** tag next to every setting
  - **Your other photo apps:** each app found (Google Drive or this computer), what FlickrSync used from it (deletions, edits, moves, local deletions, fingerprints reused, drive it's busy with) and when last checked, with links to its dashboard
  - A link to the Backups tab
  - **Startup:** shows the detected system with an on/off switch worded for it ("sign in to Windows", "log in to this Mac", "start automatically"), where the start-at-login entry is installed and where the data folder is, and a line saying it starts at your next sign-in (FlickrSync is already running, so turning it on opens no second copy). It shows **Out of date** with a **Fix** button when the entry points at a folder that moved. On Linux it also offers a choice between starting with the desktop session and running as a background service. macOS shows a hint about allowing drive and Pictures access
- **Setup:** the ten-step checklist above, with a progress count in the tab label (e.g. "7/10").
- **Tab order:** Overview · Folders · Review (count) · Skipped · Backups · Settings · Setup (progress).
- **Lean updates:**
  - **Polling:** every 3 seconds while the tab is visible, every 30 seconds when it's hidden, and not at all when it's closed.
  - **Only changes are sent.** The status call sends only the parts that changed since the browser's last version number. Lists (recent uploads, problems, activity) refresh every 15 seconds.
  - **Running totals.** Totals are kept as counters, updated by database triggers in the same transaction as each file's status change (whatever code made it), so the dashboard never recounts 150k rows. **Each folder has its own counters** too (checked, uploaded, already on Flickr, skipped, in Review, problems), which drive the Folders tab's progress bars and the move to **Completed** without any counting query. All counters are rebuilt from scratch nightly to stay exact.
- **Folders** also lists **Requested by other apps**: each request with its app, files, progress and **Cancel the rest**.
- **Settings › Your other photo apps** also shows pairing requests (**Allow** / **Check only** / **Deny**) and paired apps with their permissions and **Revoke**.
- **Security:** the dashboard listens on 127.0.0.1 only, checks the Host header, and requires a custom header on every POST, which blocks other websites and DNS rebinding. Details as built (9a, decision #101): the header is `X-FlickrSync-Dashboard`; any `Origin` must be the dashboard's own; POST bodies are JSON and at most 1 MB; at most 8 requests are handled at once (a ninth gets a 503), and every answer closes its connection so no idle socket holds a slot; a failing route answers 500 with no details; the page's content-security policy allows only its own inline script and style.

## Installing and updating

**Install (once per computer).**
1. `git clone <your repository address> Cedarwood`, e.g. into `Documents`. Without git, a zip of the repository unpacked to the same place works too.
2. Double-click the start-up file. It checks for Python 3.10+, uses FlickrSync's own Python environment if Setup step 2 has created one (the start-up file never creates it), starts FlickrSync and opens the dashboard.

The one folder holds every app and the shared packages (`cedarwoodcommon`, `flickrcommon`, `flickrsync`, `organizer`, `localphotoapp`), so they're always at matching versions.

**Code and data are kept apart.** The code lives in the cloned folder. Settings, databases, backups and logs live in the per-user data folder (`%APPDATA%\FlickrSync`, `~/Library/Application Support/FlickrSync`, `~/.config/flickrsync`). Updating or deleting the code folder never touches the data.

**Update.**
1. Pause uploads (or close FlickrSync).
2. `git pull` in the folder (or unpack a newer zip over it).
3. Run the start-up file again.
- **Database changes on update:** if a new version changes the database layout, FlickrSync makes a backup first (already in *Backups and recovery*), then migrates. Migrations only move forward.
- **Going back:** `git checkout <version>` and restart. If the newer version had already migrated the databases, the older version refuses to open them and offers the pre-update backup (**Backups › Restore…**) instead of guessing.
- **The start-up-at-login entry** points at the start-up file in the cloned folder, so it keeps working after `git pull`. Moving the folder makes the entry *out of date*; Settings detects that and offers **Fix**, which rewrites it (see *Running in the background*).

**Versions across computers.**
- **Version number:** a single version for the whole repository (e.g. `1.3.0`), plus the git commit when available. Shown in Settings ("Version 1.3.0 (a1b2c3d)") and for each computer on the Computers card. Each heartbeat already carries it. The number is read from the `VERSION` file (and the commit from the repository, if there is one); **FlickrSync never checks for updates over the network.**
- **Different versions:** a banner says which computer is behind ("LAPTOP runs 1.2.0; this computer runs 1.3.0. Update LAPTOP"). Computers on different versions keep working together as long as they share the same major format version.
- **Format guard:** if a computer sees shared files with a newer **major** format version than it understands (spec *Versions*), it pauses its uploads and says to update, instead of misreading them. Newer minor versions are fine; unknown fields are ignored.
- **The local API** reports its version in `/api/v1/status`, so your other apps can tell you to update FlickrSync too.

**Not now.**
- `pipx install`: little gain over git for a private repository on a few computers.
- A standalone app (PyInstaller) or real installers (MSI, .pkg, .deb): separate builds per system, plus paid code-signing to avoid Windows SmartScreen and macOS Gatekeeper warnings, and antivirus false alarms. Worth it only to share FlickrSync with people who don't have Python. The code/data split means it could be added later without changing the design.

## Running in the background

Turned on from Setup step 9 (the **Turn on** button), from the Startup switch on Settings, or with the command below. Each entry runs the interpreter directly, `<python> <code folder>/run.py --from-login`, with no window: FlickrSync's own Python environment when HEIC support is installed, otherwise the system Python (`pythonw` on Windows). `run.py` lowers its own priority on every system (step 8c). `--uninstall-autostart` removes the entry.

- **It takes effect at the next sign-in or log-in.** Turning it on never starts anything: FlickrSync is already running, so no second copy opens. Turning it off leaves the running app alone. The one exception is a Linux command-line install with no desktop, which starts the service now only if FlickrSync isn't already running (decision #90).
- **Every file we write carries a marker line** with the code folder and interpreter it was made for (`FlickrSync autostart v1 code=… python=…`). A file at our path without the marker is someone else's: it is never overwritten or removed, and Settings says another file is in the way.
- **Out of date.** The entry is *out of date* when the marker's code folder no longer exists, or its interpreter is missing or is no longer the one FlickrSync would use now (for example after HEIC support is installed). Settings and Setup then show **Out of date** with a **Fix** button, which rewrites our own file; nothing else changes.
- **On, from next sign-in.** The status reads "On · from your next sign-in" until FlickrSync has started once from the entry (`--from-login`, recorded in the data folder), then plain "On".
- **Only fixed commands run:** none on Windows or macOS (removing the file is enough; a job already loaded keeps running, so turning it off never stops the app), and on Linux with systemd only `systemctl --user daemon-reload`, `enable` (with `--now` only when asked and FlickrSync isn't running) and `disable` (never `--now`). A failed command is reported plainly; the file stays right and takes effect at the next login.

| System | Command | What it installs | Notes |
|---|---|---|---|
| Windows | `py run.py --install-autostart` | `FlickrSync.vbs` in `%APPDATA%\Microsoft\Windows\Start Menu\Programs\Startup`, starting `pythonw` (no console) at below-normal priority | Also visible and switchable in Task Manager › Startup apps. Log: `%APPDATA%\FlickrSync\flickrsync.log` |
| macOS | `python3 run.py --install-autostart` | LaunchAgent `~/Library/LaunchAgents/com.flickrsync.agent.plist` with `RunAtLoad`, `ProcessType=Background`, low-priority I/O; loaded with `launchctl` | macOS asks once whether Python may access external drives and Pictures; Setup explains where to allow it in Privacy & Security if missed. Log: `~/Library/Application Support/FlickrSync/flickrsync.log` |
| Linux (desktop) | `python3 run.py --install-autostart` | `~/.config/autostart/flickrsync.desktop`, started with `nice 10` | Starts with the desktop session, so USB drives auto-mounted under `/media/<you>` are visible. Log: `~/.config/flickrsync/flickrsync.log` |
| Linux (no desktop) | `python3 run.py --install-autostart --systemd` | systemd **user** service `~/.config/systemd/user/flickrsync.service` (`Nice=10`, `IOSchedulingClass=idle`, `Restart=on-failure`), enabled with `systemctl --user enable` (and started now only when FlickrSync isn't running) | For a home server or headless machine. Setup suggests `loginctl enable-linger` so it runs without anyone logged in. Drives must be mounted by the system (e.g. `/etc/fstab`), since no desktop auto-mounts them |

The Setup tab detects the system it's running on and shows only the **Turn on** button for that one (with a line saying it takes effect at the next sign-in, and no command to copy). It shows the commands, with **Copy command**, only for the other two systems. Settings shows the same wording.

## Files

**One repository, two shared packages.** FlickrSync and your other apps live in one git repository so the shared code can't drift. The shared code is split so apps that have nothing to do with Flickr reuse only the general part:

```
spec/v1/                    the data-exchange spec (FOR-OTHER-APPS.md), JSON Schema files for every shared file,
                            and sample files; created at the start of the build from docs/FOR-OTHER-APPS.md
cedarwoodcommon/            general code for all of your apps; nothing about Flickr
  files.py                  atomic writes (temporary name, then rename), incremental JSON Lines readers that keep
                            only a position, the safe-reading rules, gzip month files
  apps.py                   app.json, status.json and the CedarwoodApps-local/ exchange (moves, local deletions,
                            fingerprints.db), taking turns on drives
  volumes.py                volume ID and label on Windows, macOS and Linux; removable-drive detection
  power.py                  on battery or plugged in (Windows, macOS, Linux); unknown counts as plugged in
  memory.py                 this process's memory and the system's free memory (Windows, macOS, Linux); unreadable gives None
  metadata.py               EXIF / HEIC / MP4 / MOV header reading
  localapi.py               the pairing, token and rate-limit parts of a local API, for any app that offers one
flickrcommon/               shared by your Flickr apps; uses cedarwoodcommon; no Flickr method names
  exchange.py               FlickrSync's published formats: ledger, decisions, snapshot (tombstones, aliases),
                            deleted/edited Flickr items
  flickrclient.py           OAuth 1.0a, persistent gzip connections, HTTP 429 back-off; refuses any
                            method not in the allowlist the app passes in
  match.py                  the duplicate-matching rules (date + dimensions + format + filename, HEIC,
                            video, file size, tombstones, aliases), so all apps agree on "the same item"
flickrsync/                 this app (below)
organizer/                  FlickrOrganizer, planned separately
localphotoapp/              the local photo app (placeholder name), planned separately
tests/contract/             every app's output validated against spec/v1 schemas, and the sample files read back
```

- **Dependencies only go one way:** apps → `flickrcommon` → `cedarwoodcommon`. `cedarwoodcommon` never imports anything Flickr-related, so a non-Flickr app can use it without pulling in Flickr code.

**Maybe later: a Cedarwood launcher.** Not planned now; noted so it can be added without changing any app.
- A small page that reads each app's `app.json` and `status.json`, shows whether each app is running and healthy, links to their dashboards, and optionally starts them. It could also offer one start-at-login entry for all apps.
- It holds **no data**, makes **no Flickr calls** and has **no special permissions**; it only reads what the apps already publish.
- Pairing approvals stay in each app's own dashboard.
- Revisit once two apps are running together.

FlickrSync's own files:

```
run.py, README.md
Start FlickrSync.cmd        Windows start-up file: checks for Python 3.10+, offers winget install, starts and opens the dashboard
Stop FlickrSync.cmd         Windows: ends a running FlickrSync from outside the dashboard (reads its process id from `instance.json`, checks that the process is `run.py`, then ends it at once, like Task Manager's End task)
Start FlickrSync.command    macOS start-up file (same checks)
start-flickrsync.sh         Linux start-up file (same checks)
flickrsync/
  __main__.py     startup and shutdown order, CLI flags, the re-launch after restart_ready
  instance.py     single-instance lock, instance.json, low process priority
                  (--import / --new-computer-package / --install-autostart [--systemd] / --uninstall-autostart / --install-heic /
                   --backup-now / --restore latest|<file> / --footprint / --from-login / --no-browser / --debug / --version)
  config.py       settings, per-user data folder, computer ID and name
  db.py           state.db + attached catalog.db; compact schema (folders, files, review, skip_archive,
                  events, state, upload_stats, daily rollups, activity_hours; catalog), codes and labels,
                  partial indexes, running totals, idle housekeeping
  scanner.py      quick (changed folders) and full folder walks, filesystem detection, add/remove folder (fingerprints are taken when a file is claimed)
  heic.py         HEIC→JPEG conversion in memory
  strip.py        removes people tags (XMP face regions and person fields) from a JPEG, PNG or TIFF stream in memory (PNG and TIFF: same-size in-place patch of the XMP)
  flickr.py       FlickrSync's allowlist (test.login, people.getPhotos, upload) on top of
                  flickrcommon.flickrclient; streaming upload, pooled HEAD size checks
  budget.py       rolling-hour call counter and dynamic allowance for n computers
  parallel.py     uploads at the same time (automatic 2 to 4, limits for large files, removable drives and HEIC) and the shared speed cap
  uploader.py     one file through every check: fingerprint, claim, settle, upload, crash recovery; safe to call from several threads
  stats.py        one `upload_stats` row per processed file (the time estimate that reads them is step 7)
  catalog.py      library read in date windows, incremental refresh, tombstones and match aliases
  matcher.py      applies flickrcommon.match to the catalog, ledger and Review
  otherapps.py    reads CedarwoodApps/<app>/ and CedarwoodApps-local/<app>/ files through flickrcommon.exchange and cedarwoodcommon.apps
                  (read-only, incremental): deletions, edits, moves, local deletions, fingerprints, status;
                  writes CedarwoodApps-local/FlickrSync/status.json;
                  copies spec/v1/FOR-OTHER-APPS.md to FlickrSync/shared/
  stats.py        upload statistics, the activity clock (`activity_hours`), per-kind speed fit, running-time ratio,
                  finish estimate and range
  shared.py       regular sharing: heartbeats, ledgers, claims (resolved from the incremental `peer_claims` table), decisions, shared settings (newest wins),
                  known drives, drive file indexes, snapshots, clone detection, test echo
  snapshots.py    the one shared library snapshot: write rule (none under 7 days old, library changed), import of the
                  newest, delete own once superseded
  drives.py       known drives (shared/drives), drive file lists (drive-index), prefilling a never-scanned folder from one
  transfer.py     one-time new-computer package (a tar inside gzip with a manifest, laid out like shared/): create,
                  the one importer shared with "build from the shared folder", Bring-over, delete after import,
                  7-day expiry
  backup.py       scheduled backups, verification, retention, test restore, the before-migration hook
  drivebackup.py  the weekly Google Drive copy (no catalog, no login), its retention, listing the computers' copies,
                  the 24-hour silence rule for taking over an identity
  drivespace.py   Google Drive space: account and FlickrSync use, the four levels, what each pauses, `drive-space.json`
  footprint.py    the footprint report (`run.py --footprint`, the Backups tab's line) and its table of known names
  recovery.py     start-up recovery (files set aside in `damaged/`, restore, catalog from a snapshot or a
                  backup), own-ledger replay, the banner and what is left to do (`recovery.json`),
                  manual restore (CLI and Backups tab)
  setupcheck.py   Setup tab checks for both paths: the ten steps and their states, Python, packages, fixed venv + pip install,
                  Google Drive test and folder creation, path detection, daily health check, final check (the echo token
                  lives in `shared.SetupEcho`; the dry run is `Matcher.dry_run`)
  engine.py       background threads, bounded work queues, the `memory` job and the idle restart request; after a gap it starts due jobs a few seconds apart
  services.py     builds the object graph from the modules above, owns start-up and shutdown order, and gives the server plain methods to call (no HTTP)
  jobs.py         the engine's jobs by group (which method runs when), with their intervals as named constants (decision #94)
  memwatch.py     the memory watch's decisions (400 MB for 10 minutes, 1-hour cool-down, three in a day is a Problem)
  log.py          the rotating log file (INFO by default, `--debug` or `FLICKRSYNC_DEBUG=1` for more)
  views.py        the read-only data behind each dashboard tab (no HTTP), so it is tested on its own
  setuptab.py     the Setup tab: its data, the path choice, Install for me, Google Drive (location, tick box, test) and the final check
  setupflickr.py  Setup steps 4, 5 and 7: the API key, connecting the account, the library read's progress
  settingstab.py  the Settings tab: the page (account, every setting with its Shared / This computer tag, Google Drive location and folders, other apps, new-computer package, Startup), the one validated Save, Disconnect, Fix, and creating or removing the package
  backuptab.py    the Backups tab: the page (schedule, list, sizes, Drive space, Recovery), Back up now, the schedule setting, Check now, Open backups folder, and Restore (asked for in the page, done at the next start before the databases open)
  review.py       the Review tab: the page of files with their Flickr candidates, the previews (in memory, at most 50 kept), and the user's choices ("Same, skip", "Upload anyway", bulk), recorded in the shared decisions and applied through the matcher
  folderwindow.py the folder dialog itself, run by `pickfolder.py` as its own program: imports only `tkinter`, prints the chosen path
  pickfolder.py   the Browse button: starts `folderwindow.py` as a child process (`python -I`), one dialog at a time, and turns its answer into a path, cancelled, timed out or unavailable; `available()` checks for `tkinter` and, on Linux, a screen
  server.py       dashboard API (incl. skip-log CSV export, setup endpoints, estimate)
                  (9a built: the loopback server, request checks, port 8765 to 8774, changed-only `/api/state`, which also names removed sections)
  localapi.py     FlickrSync's local API (/api/v1/): lookup, upload requests, cancel, change feed, on top of
                  cedarwoodcommon.localapi (pairing, hashed tokens, permissions, rate limits)
  dashboard.html  dashboard page, in the look of `docs/DESIGN.md` (tokens first, then the components; `tests/test_design.py` keeps it that way)
  fonts/          the design's three fonts (Inter, Space Grotesk, JetBrains Mono; Latin, Latin Extended, Cyrillic, Greek and Vietnamese, 16 woff2 files, 310 KB in all) with their SIL Open Font
                  Licence texts. `server.py` serves exactly these sixteen files at `/fonts/<name>` and nothing else from the disk; the page's policy has
                  `font-src 'self'`, so the dashboard looks the same on every computer, online or off, and never asks a font host for anything (decision #123)
  autostart.py    start at login: Windows Startup folder, macOS LaunchAgent, Linux XDG autostart or systemd user service
tests/            quick tests run by default (`python -m unittest discover -s tests`; `test_design.py` checks the dashboard against `docs/DESIGN.md`); the slow soak and
                  footprint tests run with `FLICKRSYNC_SLOW_TESTS=1`, before each release and in Claude Code
                  after changes to the engine, storage or sharing.
                  Covered: safety allowlist, OAuth signature, header parsing, catalog paging,
                  matching cases, skip log,
                  local API (unpaired or revoked tokens refused, check-only apps can't request uploads,
                  requests without the custom header or from a browser origin refused, lookups of unknown
                  files queue nothing, requested files still go through duplicates/claims/Review, deleted-on-
                  Flickr files refused without confirmation, an app can only cancel its own requests,
                  change feed resets on stale cursors, rate limits, API responses match spec/v1 schemas),
                  local photo app (moves applied without re-reading only when size and time match,
                  vanished files leave the queue without a Problem, fingerprints reused only on exact
                  size and time, waits for a busy removable drive then proceeds after 30 min,
                  people tags stripped from the uploaded copy while the original file is unchanged,
                  unparseable XMP dropped and EXIF kept, nothing written to Google Drive from the local exchange),
                  other apps (deleted items never re-uploaded, tombstone from re-read when no notice,
                  edited date/title still matches via aliases, other apps' files only ever reduce uploads,
                  FlickrSync never writes outside its own folders, Upload again honoured on every computer,
                  unknown fields and newer minor format versions ignored),
                  n simulated computers (2, 5 and 12) sharing a folder with random sync
                  delays: same-file races, single winner, unreachable folder → pause,
                  clone ID detection, forgotten computers, Drive test echo,
                  API budget (allowances always sum to the total, fair share,
                  pooled spare, stale heartbeat, start-up, offline cap),
                  time estimate (speed window 7 days weighted, running-time window 14 days
                  unweighted, less history than either window, not enough data, mixed
                  photo/video sizes, speed cap change, API-limited case, offline drives
                  and Review excluded, range ordering),
                  backups (consistent copy while writing, failed verification retried,
                  retention never drops the two newest good ones, Drive copy has no login,
                  skipped when nothing changed, held on battery until plugged in or 6 h old,
                  unknown power state treated as plugged in),
                  Google Drive space (levels at each threshold, Drive copy and package paused when
                  almost full while local backups continue, uploads paused when writes are refused,
                  unreadable account storage handled, nothing deleted to free space),
                  recovery (corrupted database and settings restored automatically,
                  ledger replay prevents re-uploads, interrupted upload confirmed on Flickr,
                  identity takeover refused while the old computer is alive),
                  database size budgets (state.db under 45 MB, catalog.db under 35 MB at full scale,
                  dashboard queries use indexes, housekeeping reclaims space, skip log identical whether
                  read from the file index or the archive),
                  upload-once folders (one scan only, no background rescans, completes only when
                  every file has a final outcome incl. Review, completion date kept across rescans,
                  rescan queues only new/changed files, rescan is quick (changed subfolders only) except
                  on FAT32 or Full rescan, per-folder counters match a full recount, rescan blocked while the drive is offline,
                  switching between watched and upload once),
                  efficiency (quick rescan finds new/renamed files and full rescan finds in-place edits,
                  FAT32 always full, external drives on the slower schedule, catalog refreshed at most
                  every 5 minutes, one computer does the weekly re-read, single shared snapshot,
                  heartbeats only on change, claims files cleaned up, parallel uploads (automatic level rises only
                  while faster and within the API allowance, drops on 429/errors/speed cap/large files,
                  at most 2 from removable drives, fixed setting respected), connection reuse and gzip, HEAD pool rate limit,
                  dashboard sends only changes, running totals match a full recount),
                  new-computer package (round trip; one per computer; deleted after a verified import and
                  kept after a failed one; expires after 7 days; never contains the API key, secret or
                  internal-disk paths; refuses another Flickr account; settings applied only after confirming),
                  regular sharing (drive index written only when changed and at most weekly, one current
                  copy per drive, snapshot skipped when the library is unchanged, drive lists compacted,
                  package import and shared-folder build give identical results;
                  shared settings converge with newest-wins and tie-break; this-computer
                  settings never shared; known drives matched by volume ID whatever their letter; suggestions
                  never auto-added; upload-once results and drive index applied on add; drive index
                  downloaded only when that drive is connected; new computer can build from the shared folder alone),
                  API key and secret (only the key's last four characters shown once saved, never written to the shared folder,
                  only a hash of the key in heartbeats, mismatch warning),
                  setup checks (nothing runs in the background after setup, daily health check, echo
                  tokens expire and never accumulate, one reachability check per drive, HEIC modules not
                  loaded until needed, start-up file prefers the venv Python, install endpoint ignores input,
                  uploads blocked until required steps pass, path switches automatically when other
                  computers are or aren't found, venv created only in the data folder, start-up file
                  refuses Python older than 3.10 and never installs without confirmation),
                  autostart files generated correctly for each system,
                  installing and updating (code folder and data folder independent, backup before a
                  migration, older version refuses migrated databases and offers the backup, version
                  mismatch banner, newer major format pauses uploads, stale start-at-login entry detected),
                  memory (soak test with tracemalloc: no steady growth over thousands of uploads, HEIC
                  conversions, scans, ledger reads and dashboard polls; bounded queues and caches;
                  self-restart above the ceiling resumes without re-uploading),
                  storage (a simulated year stays under 600 MB locally and 250 MB per computer in Drive
                  with defaults; downloads and expired packages removed; logs rotate; damaged/ cleaned
                  after 30 days; no temporary photo copies; only own files cleaned up),
                  engine with a fake Flickr, dashboard security
```

## Build order

0. Repository layout, `spec/v1/` (schemas and samples from `docs/FOR-OTHER-APPS.md`), `cedarwoodcommon` (files, apps, volumes, metadata, local API base) and `flickrcommon` (exchange, client, match) with contract tests
1. Config, databases (`state.db` + `catalog.db`, compact schema, skip log as a view, housekeeping, running totals, size-budget tests), scanner (quick and full rescans)
2. FlickrSync's Flickr client on `flickrcommon` (allowlist, HEAD pool) + safety test covering both shared packages
3. HEIC converter, catalog, matcher (using `flickrcommon.match`), with tests for bursts, edited copies, missing dates, HEIC/JPG twins and Live Photo clips
4. Shared folder and regular sharing, other-apps exchange (tombstones, aliases, FOR-OTHER-APPS.md), API budget, new-computer package, with the n-computer simulation tests
5. Engine, in five parts with a review stop after each:
   - **5a:** `strip.py`, people-tag removal from the upload copy in memory
   - **5b:** the single-upload pipeline (no threads yet)
   - **5c:** parallel uploads (automatic 2 to 4) and recording upload statistics
   - **5d:** the engine threads and their scheduling
   - **Efficiency batches A to D (decision #77), before 5e,** each with a review stop: **A** (other-apps gates, chunking, HEAD sizes, logging, wake staggering), **B** (`peer_claims` and batched ledger writes, `state.db` format 5, Drive-traffic simulator), **C** (weekly Drive cadences, `heavy_ok()`, faster simulation tests), **D** (spec v1.6 follow-through and the local API's pure limiters; the server is step 9)
   - **5e:** the memory watch, self-restart and soak test
6. Backups and start-up recovery, with crash and corruption tests, plus the footprint report and footprint test (decision #79), in three parts with a review stop after each:
   - **6a:** `backup.py`: local backups, verification, retention, skipping, power, the weekly test restore, the before-migration hook
   - **6b:** `recovery.py`: start-up recovery (damaged files set aside, restore, own-ledger replay, the banner), manual restore, the settings last-good copy (decision #80)
   - **6c:** the weekly Google Drive copy, the Drive-space levels, the footprint report and the footprint test (decision #81)
7. Time estimate (`stats.py`) with its tests (decision #82)
8. Setup checks, autostart, start-up files and the wiring of everything built so far (no HTTP; decision #83), in five parts with a review stop after each:
   - **8a:** `setupcheck.py`: Python and HEIC checks, FlickrSync's venv and the fixed "Install for me", the Google Drive test (items 1 to 7), path detection, the required-steps gate, the daily health check, the step 10 final check with its dry run
   - **8b:** `autostart.py`: Windows `.vbs`, macOS LaunchAgent, Linux XDG and systemd user service, uninstall, out-of-date detection and fix; takes effect at the next login (decision #90); all outside effects injected
   - **8c:** the three start-up files, `run.py`, `__main__.py` and `instance.py` (decision #91). Built last, because the engine wiring they start is 8d:
     - **Start-up order:** log, single-instance lock, low priority, `recovery.startup` (before the `Database`, with `Backups.before_migrate`), open the databases (a newer format stops the run with a message pointing to `--restore latest`), build the services through an injected factory (the real one is 8d's `services.py`), record a `--from-login` start (`Autostart.record_login_start`), run until Ctrl-C, SIGTERM or `restart_ready`.
     - **Shutdown order:** stop the engine, `flush_ledger()`, the shutdown backup, `ActivityClock.close`, `Backups.close`, release the lock.
     - **Single instance:** an OS-held file lock in the data folder (a crash can't leave a stale lock) and `instance.json` (pid, start time, dashboard address). A second launch opens the running copy's dashboard and exits with code 0. The browser opens only on a manual start, never for `--from-login`, `--no-browser` or a re-launch.
     - **Re-launch after `restart_ready`:** the lock is released, then a new process starts with the internal `--after-restart` flag, which waits up to 30 s for the lock and opens no browser.
     - **Flags:** the existing `--import`, `--new-computer-package`, `--install-autostart [--systemd]`, `--uninstall-autostart`, `--install-heic`, `--backup-now`, `--restore latest|<file>`, `--footprint`, plus `--from-login`, `--no-browser`, `--debug`, `--version`. `--restore`, `--import`, `--install-heic` and `--new-computer-package` need FlickrSync to be closed: they refuse with a message if it is running (the last because opening the databases could migrate them under the running copy; the dashboard makes the package while running) and hold the lock while they run. `--footprint`, `--backup-now` and the autostart flags may run beside the app. Only one command flag is accepted at a time. `--install-autostart --systemd` starts the service now only when no copy is running.
     - **Start-up files:** use the environment's Python from the data folder first (honouring `FLICKRSYNC_DATA`), else `py -3`, `python` or `python3`; check 3.10 or newer; if missing, print the install steps and wait (Windows offers the one fixed winget command after the user types `y`); then run `<python> run.py` with the arguments, pausing on a failure so the window stays readable. They never create the environment (rule 7).
     - **Tests:** the lock (held, released, a killed child process releases it, a stale `instance.json`), every flag, each command's action with fakes, the exclusive commands refusing, start-up and shutdown order, second-launch and `--from-login` rules, the re-launch, the start-up files (text checks, plus real runs of the `.cmd` on Windows and of the `.sh` and `.command` files through Git Bash with `--version`, in a folder with spaces and accents), and a real `python run.py --version`.
   - **8d (decision #93), in three parts with a review stop after each:** **8d-1** the object graph and the `Services` methods (no jobs yet; `clean_temp`, the format guard, `Recovery.catch_up`/`finish`); **8d-2** the engine jobs, group by group (watcher, catalog, shared, uploader); **8d-3** the hooks and pause rules (`pause_reason`, `blocks_uploads`, `blocks_package`, `allowed`, the HEIC free-memory rule, `restart_ready`), plus the shared drive lists and fingerprint reuse (decision #95). Job intervals are named constants in `services.py` taken from this plan; no new settings. `services.py`: builds the real engine job list and hooks from the modules of steps 1 to 7 (scans, catalog, matcher, uploader, polls, backups, Drive backup and space, the estimate and `ActivityClock`, ledger flush, `finish_t`, `allowed`, `heavy=True`, `blocks_package` / `blocks_uploads`, the HEIC free-memory rule) and the plain methods the server will call
   - **8e (decision #96):** `tests/test_e2e.py`, an end-to-end test with the fake Flickr on real engine threads and a clock 600 times faster than the wall clock (start, scan, match, claim, upload, shut down in `__main__`'s order, restart, no re-upload; a copy becomes a local copy; pause and resume; heartbeat and snapshot written), and a run of the safety, size-budget, footprint and soak tests with `FLICKRSYNC_SLOW_TESTS=1`
9. Server + dashboard + local API (decision #100), in six parts with a review stop after each. All seven tabs (Overview, Folders, Review, Skipped, Backups, Settings, Setup), the Computers card and the estimate card; each screen is checked against `docs/mockup/`:
   - **9a, server core:** `server.py` (the standard library's threaded server, bound to 127.0.0.1, a cap on simultaneous requests so memory stays flat, the Host check, the custom header and a JSON content type on every POST), the port choice (8765 first, then the next free port up to 8774, published in `instance.json` and as `dashboard_url`, so the second-launch rule and the browser opening work), `dashboard.html` served as one plain HTML, CSS and JavaScript file with no framework, no build step and no outside files, and a state endpoint that sends only the sections that changed (the page polls every few seconds, and only while its tab is visible).
   - **9b, Overview, Skipped, Folders (built; decision #102):** the three tabs and the banners. Moved out: the known-drives card to 9d, *Requested by other apps* to 9e, per-file *Now uploading* progress to a later step. Overview has the estimate card, the Computers card and the recovery banner; Skipped has capped paging and the CSV download.
   - **9c, Review, Backups, Settings (plan approved 30 Nov, decision #107):** three parts, each ending with a review stop and a `/code-review`. No route in 9c can reach Flickr or change a file (safety rules 1, 4 and 14).
     - **9c-1, Review (built; decisions #107, #108):** each waiting file shows a preview of the local file (HEIC converted in memory, never saved) next to its Flickr candidates, with **Same, skip** and **Upload anyway**, one at a time or in bulk (`review.py`, `matcher.decide_same` and `decide_upload`, recorded through `Decisions.record`). The Flickr previews come from the photo's secret, which the catalog now stores (catalog format 2, snapshot minor 6, spec v1.7); the first start after the upgrade asks for one full re-read. The tab label shows the count. Also the interrupted-upload buttons **It's on Flickr** and **Upload again** on the Problems list (`uploader.resolve_interrupted`).
     - **9c-2, Backups (done and reviewed; decision #110):** the Backups tab (`backuptab.py`, routes `/api/backups*`): backup status and schedule (the interval is a shared setting, saved at once), the list with **Restore…**, **Back up now**, **Open backups folder**, the `state.db` and `catalog.db` sizes "about" by table, the weekly Google Drive copy switch and its list rows, the Drive-space card with **Check now**, and the Recovery card with **Dismiss**. **Restore** asks in the page, writes `restore-request.json` and closes FlickrSync the way a memory restart does; only the copy FlickrSync starts for it (`--after-restart`) carries it out, within 2 minutes, before the databases are opened (`apply_pending_restore`, then the usual catch-up); a request left over from a closed app is discarded, and any error becomes a Recovery note. Sizes are sampled, and **Check now** runs in the background. Drive copies are listed but restored only from Setup on a new computer.
     - **9c-3, Settings (built, reviewed; decisions #111, #126):** the Flickr account (who is connected, **Disconnect**), upload options, this computer's name, claim wait, scanning, speed cap and *Uploads at the same time*, each with its **Shared** or **This computer** tag; the **Google Drive location** with Browse only (changing it repoints the shared folder through `rewire()`); **Startup** (the switch with the "next sign-in" wording and the **Fix** button, `autostart.py`); Version; the *Shared automatically* table; *Prepare a new computer*; *Your other photo apps* (the pairing card belongs to 9e). **Settings are saved only when the user presses Save,** which shows a clear "saved" state. **Disconnect** only removes this computer's saved Flickr login and asks for confirmation in the page; it never touches Flickr.
   - **9c-4, tags for Upload once folders (built, reviewed; decisions #112, #126):** an optional tags box in the Folders tab's Add-a-folder bar (shown only for Upload once), the tags and **Edit tags** on each Upload once row, a `tags` column on `folders` (state.db migration with its backup), the upload using the folder's tags, and the tags kept in step across computers through the `folder` line of `drives/<id>.jsonl` (external drives only; the `drives` job applies the newest change to this computer's matching folder) and offered with the drive suggestions. The general **Tags for new uploads** setting is removed from Settings and from the settings file's checked keys. The Settings page's Save bar becomes a card titled **Save settings**, the last card on the page (it scrolls with the page, decision #117). **Button style (decision #113):** every white button gets a firmer edge, a hairline shadow, medium weight and a blue tint on hover, and blue buttons keep white text in both themes (a separate `--fill` colour); how shadows could make buttons pop more is still to be reviewed (see `STATUS.md`).
   - **Design system and restyle (built 1 Dec; decisions #115 and #116):** `docs/DESIGN.md` approved, the dashboard shell and every built tab in the mockup's look, `tests/test_design.py`, and a Style guide screen in the mockup. The Overview's *Now uploading* card, the estimate card's stat tiles and per-day strip, and the Computers progress bars are not built (they need new data) and are planned later as a feature.
   - **9d, Setup, in four parts with a review stop after each (decision #127):** the ten steps and every setup endpoint, on top of `setupcheck.py`, which already judges the steps and runs the HEIC install, the Drive test and the final check. "Install for me" ignores any request body (safety rule 7). The path switch is a pair of chips.
     - **9d-1, the page and the simple steps:** a `setup` section in the dashboard data (steps, path, progress, the "Before uploads can start" list); the page shell (First computer / Adding another computer chips, progress bar, *What you need* and *Before uploads can start* panels); step 1 (Python, Folder picker), 2 (**Install for me** with streamed output, **Check again**), 6 (name), 8 (links to Folders), 9 (Start at login, reusing Settings) and 10 (**Run final check**).
     - **9d-2, step 3 Google Drive (done, reviewed; decisions #132 to #137):** location with Browse, **Create folders**, the "I set shared to Available offline" box, **Test access** with its results list, and the automatic switch of path after step 3.
       - *Linux (approved, decision #130):* Google has no official Linux client, so step 3 accepts any local folder that a tool you provide (for example Insync) keeps in sync; the tick box reads "the shared folder is kept on this computer"; step 3 and *What you need* say that you provide the sync tool.
       - *Until 9d-4 the "seen by another computer" check shows "Not checked yet" as a warning.*
     - **9d-3, steps 4, 5 and 7 (built; decisions #138 to #140):** the Flickr key and secret (saved on this computer only; afterwards only the key's last four characters are shown, never the secret; decision #138). Step 4 says creating a key needs a paid (Pro) account. When only this computer's library list belongs to another account, step 5 offers **Forget library list** (confirmed; never offered when other computers use that account; decision #141). Step 5 shows the connected account ID as a link to `https://www.flickr.com/photos/<ID>/`; a different account from the other computers is refused, showing both IDs as links (decision #139), **Connect** (open Flickr, paste the code, login check) and the library read with its progress.
     - **9d-4, adding another computer:** import from a new-computer package, "Restore this computer from a backup", the cross-computer "seen by another computer" check, and the **Known drives from your other computers** card on the Folders tab (moved here from 9b).
   - **Linux with no desktop (approved, decision #130; built after 9d, before 9e):** two terminal commands, `python3 run.py --add-folder PATH [--once]` and `python3 run.py --drive-location PATH`, with the same checks as the dashboard, run while FlickrSync is stopped (so only one process writes). The dashboard still has no path text box (#105).
   - **9e, the local API (`localapi.py`):** `/api/v1` pairing, status, lookup, uploads, cancel and the change feed, plus the pairing approval card. It must follow the batch D answers: only the lookup handler holds the `LookupCache` (with a test that an upload request right after a lookup sees fresh data); cache hits and already-known files cost no rate-limit budget, and `split_unknown` gets only the cache misses; a per-app, per-call `RateLimiter` sits in front of every endpoint; an ended change-feed call answers 200 with `{"cursor": <the cursor it sent>, "changes": []}`.
   - **9f, final check:** an end-to-end test through HTTP with the fake Flickr, each screen against the mockup (with a browser tool, asked for first), and the safety, size-budget, footprint and soak tests.
   - **All parts:** no endpoint can delete, edit or call Flickr directly (safety rule 14 for the local API; the dashboard changes settings only through the existing validation); read-only data for each tab comes from `views.py`, so it is tested without HTTP.
10. README (install with git clone, update with git pull), version number and migrations
