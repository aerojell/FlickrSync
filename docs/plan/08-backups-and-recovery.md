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
- The **Names to remove** list is backed up with the settings, locked: it can be read again once you reconnect with the same API secret.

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
4. **Uploads that were in progress during a crash** (an "upload started" line in the ledger with no "finished") are never sent again until shown not to be on Flickr (see *Uploading* → *After a crash*). This closes the one gap where an upload could finish on Flickr just before a crash.
5. A banner reports what happened, e.g. "Recovered from the backup taken 2:00 PM; 23 uploads replayed from the ledger; 1 interrupted upload confirmed on Flickr". Uploads resume only after recovery completes.
6. If no good local backup exists, this computer's newest Google Drive copy that passes verification is used instead (a damaged newest copy is skipped for the next one). The copy holds no Flickr login, so the banner says to connect Flickr again in Setup. Everything after that (catalog, rescan, ledger replay from the copy's time) is the same.

**Recovering on a new or rebuilt computer**
- Setup offers **"Restore this computer from a backup"** and lists the computers whose backups are in the `FlickrSync/backups` folder. Only the chosen backup is downloaded.
- Taking over a computer's identity is allowed only if that computer's heartbeat has been silent for at least 24 hours, and you confirm it. This avoids two live computers sharing one ID (see *Clone protection*).
- **Where and when** (decision #166): in Setup step 7, only before **Start upload now** has been pressed here. FlickrSync restarts to carry it out, keeps this computer's Google Drive location, key and login, and removes the heartbeat this new install wrote, so no extra computer is left.
- **How** (decision #173, `takeover.py`):
  - The box lists each other computer with a copy. A heartbeat that is there but can't be read counts as just seen.
  - **Restore and restart** downloads the newest copy that passes its checks to `takeover.zip` in the data folder, so a bad one is reported on the page. The file is removed at the next start, used or not.
  - Never offered to an install that has uploaded anything (even one asked to press Start upload now again) or has been restored once.
  - Both rules (silent 24 hours, Start upload now not pressed) are checked again at that start. A failure changes nothing, and step 7 says why.
  - The other apps' files are read again, since what they said is in the library list that was kept.
  - Kept from this computer: the Google Drive location, key, login, library list and start-at-login choice. The folders, name, other settings and computer ID come from the copy, and the ID is tied to this machine.
  - **Start upload now** must still be pressed. The confirmation says how many folders added here are replaced; the replaced files go to `damaged/`.
  - The old computer is taken off the forgotten list. Its old heartbeat is removed, as are the new install's drive list, drive indexes, claims, library snapshot, Drive copies and local backups. Its upload history and Review choices stay.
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

