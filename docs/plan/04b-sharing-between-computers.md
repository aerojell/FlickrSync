## Sharing between computers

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
    - remove people tags from uploads, and the **Names to remove** list (stored locked)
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
- **Drives are recognised by volume ID,** not letter or mount point. The Folders tab shows **Known drives from your other computers**, listing the folders on drives plugged in here and on drives that are not, plugged-in ones first, each with a **Connected** or **Disconnected** pill. A plugged-in one has **Add as watched / upload once**; the others say "Offered when the drive is connected"; a folder no longer on a connected drive says "Folder not found on this drive". Every row has **Dismiss** (this computer only) (decision #171). Nothing is added automatically. Adding one applies its upload-once results and, if available, downloads its file index first. An upload-once suggestion carries that folder's **tags** (the newest set any computer wrote), which the new folder starts with; adding it is still the user's choice. **Tags stay in step between computers:** the newest change to a folder's tags (by the time it was made) is applied by every other computer that has the same folder on the same drive, within a few minutes of Google Drive delivering the file, while the drive is plugged in on that computer (it is when FlickrSync knows the folder's path on the drive). Only folders on external drives take part, because only they have a volume ID and a path that mean the same on every computer; a folder on a computer's own disk keeps its tags there only. **Changes made on another computer are marked:** tags added there show in green and bold, tags removed there stay in the list struck through in red, with a line "Changed on LAPTOP, Nov 28: …" and a **Got it** link (decision #241). The marks go when the user presses Got it, edits the tags here, or after 7 days (decision #112).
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
- **Import:** `run.py --import` on the new computer (the newest package in Google Drive), or `run.py --import <file>`. The dashboard has no import (decision #167): a new computer normally takes the library list from the shared folder by itself, so a package is only needed when it can't.
  - Importing **merges** and never replaces local data. It refuses a package from a different Flickr account. Afterwards only library items newer than the watermark are fetched.
- **Deleted after use:**
  - As soon as an import has finished and been verified (row counts and account ID match), the importing computer **deletes the package from Google Drive** (a file chosen from elsewhere is never deleted). It records "imported and deleted" in its own decisions file, and the creating computer shows "Imported by NEW-PC on …, then deleted".
  - This is the one place a computer removes another computer's file. It's safe, because the package is complete and nobody writes to it again.
  - If the import fails or is cancelled, the package is kept so it can be retried.
  - **Unused packages expire:** the creating computer deletes its own package after 7 days if nobody has imported it.
  - **Delete package** on the Settings tab removes it at any time.
- **No package?** A new computer can always build itself from the shared folder, or read the library from Flickr.

**API key and secret on a new computer.** Every computer should use the same key, so they share one API budget.
- **Both always come from Flickr.** Setup step 5 links to Flickr's list of your apps (`https://www.flickr.com/services/apps/by/me`); choose the FlickrSync app there and copy the key and secret.
- **FlickrSync never reveals them again** after they're saved. There's no "show" option anywhere, on this or any other computer.
- **They're never written** to Google Drive, the shared folder, new-computer packages or backups copied off the computer.
- **Mismatch check:** each heartbeat carries a short fingerprint of the key (a hash, from which the key can't be recovered). Setup warns if a computer's key doesn't match the others'.
- The new computer still connects to Flickr itself in step 6.

**One shared snapshot.** Only one fresh library snapshot is needed for all computers.
- A computer writes `snapshots/<its-id>-latest.fsdb.gz` (compressed, ~10 MB instead of ~25 MB) only if no snapshot in the folder is newer than 7 days **and** its library has changed since the newest one. A quiet library causes no rewrite. **Weekly, not daily (decision #77):** Google Drive keeps replaced versions and deleted files for up to 30 days, so a daily snapshot would leave about a month of 6 to 10 MB copies behind. A computer that joins later only needs the items newer than the snapshot's watermark, which it fetches itself (a few API calls).
- Every computer keeps reading from the newest snapshot, whoever wrote it, and deletes its own snapshot once another computer's is newer.
- **Weekly full re-read of Flickr:** only one computer does it. It claims a `catalog-reread` token through the normal claim protocol, so the earliest claim wins. After the re-read it writes a fresh snapshot; the others import it, and items no longer on Flickr become tombstones in their catalog (see *Your other photo apps*). This saves ~450 API calls a week for each extra computer.

