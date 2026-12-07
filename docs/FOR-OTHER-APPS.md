# FlickrSync data exchange: specification v1.8

**Status:** v1.8, 7 Dec 2026 (see *Versions* for what changed since v1.0). FlickrSync reads and writes these files as specified, and contract tests check its files against the schemas and samples here. The local API in section 12 is specified but not built yet. FlickrOrganizer and the local photo app are not built yet, so no other app has been checked against this spec. Both FlickrSync and any app that reads or publishes these files must follow it exactly. Change it only by the rules in *Versions*.

**Who it's for:** your other photo apps:
- **FlickrOrganizer**, which organises (and may delete) items on Flickr
- **a local photo app** that displays, organises (possibly with face recognition) and de-duplicates photos and videos on a computer and its external drives. Its name isn't decided, so this spec calls it the **local photo app**, with the placeholder app name `LocalPhotoApp`. FlickrSync never hard-codes app names; it shows whatever name each app's `app.json` gives.

They may want to:
- **read** what FlickrSync knows: your Flickr library, what was uploaded from which local file, Review decisions
- **tell** FlickrSync what they deleted or edited on Flickr, so it never uploads a deleted item again
- **tell** FlickrSync what they moved or deleted on the computer, and share file fingerprints, so it doesn't re-read files needlessly (section 11)
- **ask** FlickrSync, on the same computer, whether files are on Flickr, and request uploads of files the user picks (local API, section 12)

FlickrSync writes a copy of this file to `FlickrSync/shared/FOR-OTHER-APPS.md` so every app can find it.

---

## 1. Ground rules

1. **Separate API keys.** Every app uses its own Flickr API key and its own OAuth login. Never reuse FlickrSync's key, secret or tokens, which are never stored in Google Drive anyway.
2. **`FlickrSync/` is read-only for other apps.** Never create, change, rename or delete anything inside it, not even temporary files.
3. **FlickrSync never writes outside its own folders:** `FlickrSync/` in Google Drive and `CedarwoodApps-local/FlickrSync/` on each computer. Each app owns its folders under `CedarwoodApps/` and `CedarwoodApps-local/`.
4. **One writer per file.** A file is written by exactly one copy of one app on one computer. That's what keeps Google Drive from making conflict copies.
5. **Append, or replace in one step.** `.jsonl` files only ever get new lines at the end; past lines are never rewritten. `.json` files and snapshots are written to a temporary name in the same folder, then renamed over the old file.
6. **Other apps' files can only make FlickrSync upload less.** FlickrSync treats them as hints to skip uploads. Nothing in them can make FlickrSync upload, call Flickr, or change any file. The **only** way another app can cause an upload is the local API's upload request (section 12), from an app the user has paired and allowed, for files the user chose.
7. **Back off on HTTP 429.** Every app backs off when Flickr says it's sending too many requests, because Flickr may also limit a whole account.
8. **Never re-delete what the user restored.** An item FlickrSync re-uploaded because the user chose **Upload again** is *kept by the user*. Other apps must never propose deleting it, even if it looks like a duplicate (see 4.3).
9. **Share code, not copies.** Your apps use the shared packages (`cedarwoodcommon` for general pieces, `flickrcommon` for Flickr ones) for these files, the Flickr client and the duplicate-matching rules, so they agree on what "the same item" means (section 10).
10. **Never modify original photo or video files.** Keep ratings, tags, albums, people and faces in the app's own database or in sidecar files (`.xmp` next to the file), which FlickrSync ignores. Rewriting an original changes its fingerprint and metadata, and can make FlickrSync upload a second copy or send it to Review. Moving, renaming and deleting files are fine (publish them, section 11).
11. **Face and people data stays on the computer.** Never write it into Google Drive (including `CedarwoodApps/`), never embed people's names or face regions inside photo files, and never send it to Flickr. FlickrSync also removes people tags from uploads by default (section 11.6).
12. **Keep FlickrSync's hidden tags.** When editing an item, leave its `flickrsync:sha1=…` and `flickrsync:by=…` machine tags in place. They make duplicate checks exact. If an app removes them, FlickrSync falls back to metadata matching.

## 2. Where things are

`<location>` is the Google Drive folder chosen in FlickrSync's Setup step 3, for example `G:\My Drive\Apps`. Paths below use `/`; use your OS's separator.

```
<location>/
  FlickrSync/                         owned by FlickrSync — read-only for everyone else
    shared/
      FOR-OTHER-APPS.md               this spec
      computers/<computer-id>.json    heartbeats
      ledger/<computer-id>/<YYYY-MM>.jsonl[.gz]
      decisions/<computer-id>.jsonl
      snapshots/<computer-id>-latest.fsdb.gz
      (claims/, settings/, drives/    internal to FlickrSync; not part of this spec)
    backups/, export/, drive-index/   internal to FlickrSync; not part of this spec
  CedarwoodApps/                         created by the first app that needs it
    <app-name>/                       one folder per app, owned by that app
      app.json
      deleted[-<instance>][-<YYYY-MM>].jsonl[.gz]
      edited[-<instance>][-<YYYY-MM>].jsonl[.gz]
```

- Apps that work on files on a computer also use a per-computer folder, `CedarwoodApps-local/`, outside Google Drive (section 11). Both `CedarwoodApps/` and `CedarwoodApps-local/` have a general name because they're shared by all of your apps, including ones that have nothing to do with Flickr.
- `<app-name>`: letters, digits and `-` only, e.g. `FlickrOrganizer`.
- `<instance>`: needed only if the app runs on more than one computer at once. Use a short, stable ID per computer, e.g. `deleted-laptop.jsonl`, so each file still has one writer.
- `-<YYYY-MM>`: optional monthly files. An app may gzip month files older than 3 months (`.jsonl.gz`). Readers handle all these name forms.

## 3. Common formats

| Thing | Format | Example |
|---|---|---|
| Text encoding | UTF-8, no BOM, `\n` line endings | |
| JSON Lines | One JSON object per line, no blank lines | `{"v":1,…}` |
| Format version | `"v": 1` on every JSON line and in every `.json` file | |
| Points in time | Integer Unix seconds, UTC, key `t` or named `…_t` | `1763740800` |
| Date taken | String `"YYYY-MM-DD HH:MM:SS"`, local wall-clock time as in EXIF, no time zone | `"2019-06-02 14:03:11"` |
| Flickr item IDs | **Strings** of digits (safe for JavaScript and any language) | `"53201876543"` |
| Fingerprints | SHA-1 of the original local file, 40 lowercase hex characters | `"3f786850e387550fdab836ed7e6dc881de23001b"` |
| Media | `"photo"` or `"video"` | |
| Format | Lowercase extension as Flickr reports `originalformat` | `"jpg"`, `"png"`, `"gif"`, `"mov"`, `"mp4"` |

In the SQLite snapshot, the same values use native types (see section 4.4).

**Readers must:**
- ignore a last line that doesn't end in `\n`, because it may still be syncing
- ignore any line that isn't valid JSON, and keep going
- ignore unknown fields, and unknown `e` values in `.jsonl` lines
- skip files whose names contain `[Conflict]`, `(1)`, `.tmp` or start with `~`
- read files incrementally: remember the byte offset reached in each file and read only new bytes next time
- never lock, rename or touch any file in another app's folder

## 4. What FlickrSync publishes (read-only)

### 4.1 Heartbeats: `shared/computers/<computer-id>.json`

Only these fields are part of the contract. Other fields may change at any time.

```json
{"v":1,"id":"c7f3a1","name":"LAPTOP","last_seen_t":1763740800,"status":"running","app_version":"1.0.0","account_nsid":"12345678@N00"}
```

- `status`: `running`, `paused`, `idle` or `setup`
- A computer is online if `last_seen_t` is less than 10 minutes old.
- Use `account_nsid` to check you're looking at the same Flickr account as your app.

### 4.2 Upload history: `shared/ledger/<computer-id>/<YYYY-MM>.jsonl[.gz]`

One line per event, oldest first. Lines are never rewritten.

| Field | Type | In | Meaning |
|---|---|---|---|
| `v` | int | all | 1 |
| `t` | int | all | When it happened |
| `e` | string | all | `start`, `done`, `fail` or `match` (below) |
| `sha1` | string | all | Fingerprint of the local file |
| `computer` | string | all | Computer ID that wrote it (same as the folder name) |
| `kind` | string | all | `photo` or `video` |
| `size` | int | all | Local file size in bytes |
| `root` | string | all | The watched or upload-once folder, as shown on that computer, e.g. `E:\Photos Archive` |
| `vol` | string | all | Volume ID of the drive the folder is on; lets you recognise an external drive whatever its letter |
| `path` | string | all | Path inside `root`, always with `/`, e.g. `2023/Hawaii/DSC_7702.JPG` |
| `id` | string | `done`, `match` | Flickr item ID |
| `how` | string | `match` | How it was matched: `exact`, `strong`, `size`, `heic`, `video`, `review` |
| `conv` | string | optional | `heic-jpeg` when FlickrSync converted HEIC to JPEG before uploading |
| `err` | string | `fail` | Short error text |

- `start`: an upload began. `done`: it finished and Flickr returned `id`. `fail`: it gave up for now.
- `match`: the local file was found to be already on Flickr, so it was **not** uploaded.
- A `start` with no later `done` or `fail` means a crash mid-upload. FlickrSync resolves it itself, writing a `done` or `fail` later.
- **Timing (v1.6):** `start` is written the moment an upload begins. `done`, `fail` and `match` lines may be written up to about 10 seconds after the event, in small batches, so a `done` can reach the folder a few seconds after Flickr answered. `t` is still when it happened.
- **Is this local file on Flickr?** Look for a `done` or `match` with its `sha1`. The newest line wins.

Examples:

```json
{"v":1,"t":1763740100,"e":"start","sha1":"3f78…001b","computer":"c7f3a1","kind":"photo","size":4823311,"root":"C:\\Users\\you\\Pictures","vol":"9C2E-11F0","path":"2024/Fall/IMG_8812.HEIC","conv":"heic-jpeg"}
{"v":1,"t":1763740109,"e":"done","sha1":"3f78…001b","computer":"c7f3a1","kind":"photo","size":4823311,"root":"C:\\Users\\you\\Pictures","vol":"9C2E-11F0","path":"2024/Fall/IMG_8812.HEIC","conv":"heic-jpeg","id":"53201876543"}
{"v":1,"t":1763740200,"e":"match","sha1":"9a0c…77e1","computer":"c7f3a1","kind":"photo","size":6100422,"root":"E:\\Photos Archive","vol":"5A1B-3C2D","path":"2023/Hawaii/DSC_7702.JPG","id":"40112233445","how":"size"}
```

### 4.3 Review decisions: `shared/decisions/<computer-id>.jsonl`

| `e` | Extra fields | Meaning |
|---|---|---|
| `same` | `sha1`, `id` | You said this local file is the same as Flickr item `id`; it isn't uploaded |
| `upload` | `sha1` | You said "Upload anyway" in Review |
| `upload_again` | `sha1`, `id` (the deleted item) | You chose **Upload again** for a file whose Flickr copy was deleted. The new Flickr item is the next `done` line for this `sha1` in the ledger; **treat it as kept by the user** and never propose deleting it |
| `forget_computer` | `forget` (the hidden computer's ID) | A retired computer was hidden from the dashboard. `computer` is still the computer that wrote the line (v1.4) |
| `restore_computer` | `restore` (that computer's ID) | The hiding was undone (v1.8). Of the `forget_computer` and `restore_computer` lines about one computer, the newest `t` wins; ties go to the larger writer ID |

Other `e` values are FlickrSync-internal; ignore them. Every line also has `v`, `t` and `computer`.

### 4.4 Library snapshot: `shared/snapshots/<computer-id>-latest.fsdb.gz`

A gzip-compressed SQLite 3 database, written at most once a week (v1.6; it was once a day), and only when the library changed. A computer that has just joined needs only the items newer than the snapshot's `watermark_t`, which it fetches itself. Several may exist briefly; **use the one with the newest `meta.written_t`**.

**To read it:** copy the `.gz` to a local temporary folder, decompress it, open it read-only (`file:…?mode=ro`), read what you need, then delete your copy. Never open it inside Google Drive.

`PRAGMA user_version` = **1** (the major format version).

```sql
CREATE TABLE meta (key TEXT PRIMARY KEY, value TEXT NOT NULL);
-- keys: account_nsid, written_by (computer ID), written_t, watermark_t (newest upload time included),
--       full_read_t (time of the last full re-read), format_minor

CREATE TABLE photos (
  id        INTEGER PRIMARY KEY,   -- Flickr item ID
  media     INTEGER NOT NULL,      -- 0 photo, 1 video
  taken     INTEGER,               -- date taken, local wall-clock seconds since 1970-01-01 00:00:00 (no time zone)
  taken_gran INTEGER,              -- Flickr's datetakengranularity: 0 exact, 4 month, 6 year, 8 circa
  uploaded  INTEGER NOT NULL,      -- upload time, UTC seconds
  width     INTEGER,               -- original width
  height    INTEGER,               -- original height
  format    TEXT,                  -- originalformat, e.g. 'jpg'
  title     TEXT,
  server    TEXT,                  -- for building the original's URL
  osecret   TEXT,                  -- original secret, for building the original's URL
  sha1      BLOB,                  -- 20 bytes, from the flickrsync:sha1= tag; NULL if none
  by        TEXT,                  -- from the flickrsync:by= tag; NULL if none
  secret    TEXT                   -- the photo's ordinary secret, for building preview URLs (v1.7); NULL until read
);

CREATE TABLE tombstones (
  id        INTEGER PRIMARY KEY,   -- the deleted Flickr item ID
  deleted_t INTEGER NOT NULL,      -- when it was deleted, or when it was found missing
  source    TEXT NOT NULL,         -- 'app:<app-name>' or 'reread'
  media INTEGER, taken INTEGER, width INTEGER, height INTEGER, format TEXT, title TEXT,
  size      INTEGER,               -- original size in bytes, if known
  sha1      BLOB                   -- 20 bytes, if the item had a flickrsync tag
);

CREATE TABLE aliases (            -- earlier values of edited items, so old local files still match
  id     INTEGER NOT NULL,        -- Flickr item ID (in photos)
  taken  INTEGER,                 -- an earlier date taken, same encoding as photos.taken
  title  TEXT,                    -- an earlier title
  seen_t INTEGER NOT NULL
);
```

- **Tags:** only FlickrSync's own machine tags are kept, parsed into `sha1` and `by`. Other tags, descriptions, albums and privacy aren't in the snapshot; read them from Flickr if your app needs them.
- **Original's URL:** `https://live.staticflickr.com/<server>/<id>_<osecret>_o.<format>`
- **Preview URL (v1.7):** `https://live.staticflickr.com/<server>/<id>_<secret>_<size>.jpg`, for example size `q` (150 px square) or `m` (240 px). `secret` is NULL until FlickrSync has read the item again, so build the URL only when it is set. Flickr may not serve a preview of a private photo to a browser that isn't signed in to Flickr; show nothing then.
- **Freshness:** the snapshot covers uploads up to `watermark_t`. To catch up, ask Flickr for items with `min_upload_date` = `watermark_t` + 1.

## 5. What other apps publish

### 5.1 `CedarwoodApps/<app-name>/app.json` (required)

```json
{"v":1,"app":"FlickrOrganizer","version":"0.1.0","writes":["deleted","edited"],"account_nsid":"12345678@N00","updated_t":1763740800,"dashboard_url":"http://localhost:8766","dashboard_item_url":"http://localhost:8766/item/{id}"}
```

- `dashboard_url` and `dashboard_item_url` (v1.1, optional): where the app's own dashboard is on this computer. `{id}` is replaced by a Flickr item ID. FlickrSync links to them from **Settings › Your other Flickr apps** and from "Deleted on Flickr" rows on its Skipped tab. They're only used on the same computer as the app.

FlickrSync lists the app on **Settings › Your other Flickr apps** and ignores its files if `account_nsid` differs from its own account.

### 5.2 `deleted….jsonl` (required for any app that deletes)

Write one line **right after Flickr confirms a delete**. Don't write it beforehand: if the delete failed, FlickrSync would skip a file that's still on Flickr.

| Field | Type | Required | Meaning |
|---|---|---|---|
| `v` | int | yes | 1 |
| `t` | int | yes | When it was deleted |
| `id` | string | yes | The deleted Flickr item ID |
| `media` | string | recommended | `photo` or `video` |
| `taken` | string | recommended | Date taken, `"YYYY-MM-DD HH:MM:SS"` |
| `w`, `h` | int | recommended | Original width and height |
| `format` | string | recommended | Original format |
| `title` | string | recommended | Title at the time of deletion |
| `size` | int | optional | Original size in bytes, if you know it |
| `sha1` | string | optional | From the item's `flickrsync:sha1=` tag, if it had one |
| `reason` | string | optional | Free text shown on FlickrSync's Skipped tab, e.g. `duplicate`, `blurry` |
| `kept` | string | optional | For duplicates: the Flickr ID of the copy you kept |

Include the recommended fields. With them, FlickrSync can make a tombstone even for an item its own catalog never saw.

```json
{"v":1,"t":1763560800,"id":"40990011223","media":"photo","taken":"2019-06-02 14:03:11","w":4032,"h":3024,"format":"jpg","title":"IMG_3310","reason":"duplicate","kept":"40990011224"}
```

### 5.3 `edited….jsonl` (optional, recommended)

Write one line after Flickr confirms a change to an item's **date taken** or **title**. Other edits (tags, albums, descriptions, privacy) don't matter to FlickrSync and needn't be logged.

| Field | Type | Required | Meaning |
|---|---|---|---|
| `v`, `t`, `id` | | yes | As above |
| `field` | string | yes | `taken` or `title` |
| `old` | string | yes | Value before the change (date taken in `"YYYY-MM-DD HH:MM:SS"`) |
| `new` | string | yes | Value after the change |

```json
{"v":1,"t":1763561000,"id":"53201876543","field":"taken","old":"2024-10-03 09:12:44","new":"2024-10-03 15:12:44"}
```

## 6. What FlickrSync does with your files

- It reads `CedarwoodApps/*/app.json`, `deleted*.jsonl[.gz]` and `edited*.jsonl[.gz]` at start-up and every 15 minutes, incrementally, and skips a file whose size and modified time haven't changed since it last read it (v1.6). On first run it reads everything, so deletions made before FlickrSync existed still count.
- **Deleted:** the item becomes a tombstone. Local files matching it, by fingerprint or by the usual metadata rules, are skipped as **Deleted on Flickr (by \<app\>)**. Uncertain matches go to Review. A user can override with **Upload again**, which is recorded in `decisions/` as `upload_again`.
- **Edited:** the old value becomes an alias, so local files still match the item.
- **Deleted without a notice** (on Flickr's website, or by an app that doesn't publish): the weekly full re-read finds it missing and makes a tombstone with `source = 'reread'`. Until then the item is still in the catalog, so local copies keep matching it.
- **Bad input:** lines that don't parse, have an unknown major version, or come from another Flickr account are skipped and counted under **Settings › Your other Flickr apps**. They never cause an error elsewhere.

## 7. Versions

- **Minor changes** don't change `v` or `user_version`: new optional fields, new tables, new `e` values. They're recorded in `meta.format_minor` and in this document's change list. Readers ignore what they don't know.
- **Major changes** bump `v` and `user_version` to 2: renamed or removed fields, changed meanings or encodings. For 3 months afterwards, FlickrSync keeps writing the v1 files alongside the v2 ones, so other apps have time to update.
- A reader that meets a **higher major version than it knows** must stop using that file and tell the user the app needs updating. It must not guess.

## 8. Notes for apps that delete

These are advice for FlickrOrganizer's own design, not part of the file format.

- **Flickr has no recycle bin.** A deleted item can't be restored. Build in a preview, a confirmation step and batch limits.
- **Know what you have locally.** The upload history (4.2) tells you which Flickr items came from which local files and where those files live. That's useful before deleting a copy you might want back.
- **Choosing which duplicate to keep:** prefer the copy that has a `flickrsync:sha1=` tag. FlickrSync can then match it exactly forever.
- **Your app's permissions:** ask Flickr for `delete` only in the app that deletes. Keep a read-only or write-only mode for everything else.

## 9. Notes for FlickrOrganizer's plan

Not part of the file format; things the Organizer's design should include.

- **"Newly uploaded" inbox.** FlickrSync never touches albums. To find what arrived since you last looked, read the ledger's `done` lines after your saved offset. There's no need to scan the library.
- **Its own port.** FlickrSync's dashboard uses `localhost:8765`, so use another, e.g. `8766`, and publish it as `dashboard_url`.
- **Share the bandwidth.** If the Organizer downloads originals (for example, before deleting), read FlickrSync's heartbeat on the same computer. While its `status` is `running` and it's uploading, limit downloads (e.g. one at a time, or half the connection), so the two apps don't fight over the upload and download link.
- **Kept by the user.** Build the rule in section 1.8 into the duplicate finder from the start.

## 10. Shared code and contract tests

- **One repository** holds `spec/v1/` (this document, JSON Schema files for every shared file, sample files), two shared packages, and each app (`flickrsync/`, `organizer/`, `localphotoapp/`).
- **`cedarwoodcommon`** is for all of your apps, Flickr-related or not:
  - atomic writes and the safe-reading rules for `.json` / `.jsonl` files
  - `app.json`, `status.json` and the `CedarwoodApps-local/` exchange (section 11)
  - volume IDs and removable-drive detection
  - header readers for EXIF, HEIC and MP4/MOV
  - the pairing, token and rate-limit parts of a local API

  It contains nothing about Flickr.
- **`flickrcommon`** is for your Flickr apps and builds on `cedarwoodcommon`:
  - readers and writers for FlickrSync's formats (ledger, decisions, snapshot, deleted/edited items)
  - the Flickr client: OAuth, connections and HTTP 429 back-off
  - the duplicate-matching rules

  It contains **no Flickr method names**. Each app passes its own allowlist, so FlickrSync stays upload-only even though the Organizer may delete.
- **Dependencies go one way:** apps → `flickrcommon` → `cedarwoodcommon`.
- **Contract tests** (`tests/contract/`) check every file each app writes against the schemas, and check that each app reads the sample files correctly, including partial last lines, unknown fields and a newer minor version. A change that breaks the other app fails the build.

## 11. Local exchange: apps that work on files on a computer (v1.2)

For apps like the local photo app that move, delete or fingerprint files on a computer. These files are **per computer and never in Google Drive**: paths and drives are machine-specific, and nothing about people should leave the computer.

### 11.1 Where

```
<local data>/CedarwoodApps-local/
  FlickrSync/                     written only by FlickrSync
    status.json
  <app-name>/                     written only by that app
    app.json
    moved[-<YYYY-MM>].jsonl
    deleted-local[-<YYYY-MM>].jsonl
    fingerprints.db
    status.json
```

`<local data>` is `%LOCALAPPDATA%` on Windows, `~/Library/Application Support` on macOS, and `~/.local/share` on Linux.

**Identifying files.** `vol` is the volume ID, the same value as in the ledger (4.2), so drive letters and mount points don't matter. `path` is the path from the volume's root, always with `/`, e.g. `Photos Archive/2023/Hawaii/DSC_7702.JPG`. `mtime` is the file's modification time in integer UTC seconds.

### 11.2 `app.json` (local)

Same fields as 5.1, plus `"scope":"local"`. FlickrSync shows the app on **Settings › Your other photo apps** as "This computer".

### 11.3 `moved.jsonl`

One line after each move or rename completes (one line per file; for a whole folder, one line per file inside it).

```json
{"v":1,"t":1763741000,"vol":"5A1B-3C2D","from":"Photos Archive/2023/Hawaii/DSC_7702.JPG","to":"Library/2023/2023-06 Hawaii/DSC_7702.JPG","size":6100422,"mtime":1688400000,"sha1":"9a0c…77e1"}
```

`sha1` is optional. A move may cross volumes (`to_vol`, optional; defaults to `vol`).

**Keeping the file small (v1.6):** write month files (`moved-<YYYY-MM>.jsonl`) and gzip those older than 3 months, as for the other streams. Because FlickrSync reads this stream every 15 minutes and only once per line, an app may **delete** `moved` month files older than 12 months. (Never delete or shorten `deleted` files: a new computer reads their whole history.)

**What FlickrSync does:** if a file at `to` has the same `size` and `mtime`, it moves its record from `from` to `to`, keeping its status, match, fingerprint and skip-log entry. It doesn't re-read or re-hash the file. If size or mtime differ, it treats the file normally.

### 11.4 `deleted-local.jsonl`

One line after each local file is deleted, e.g. a duplicate removed.

```json
{"v":1,"t":1763741200,"vol":"5A1B-3C2D","path":"Photos Archive/2023/Hawaii copy/DSC_7702 (1).JPG","size":6100422,"sha1":"9a0c…77e1","reason":"duplicate","kept_vol":"5A1B-3C2D","kept_path":"Library/2023/2023-06 Hawaii/DSC_7702.JPG"}
```

**Keeping the file small (v1.6):** the same rule as `moved` (11.3): month files, gzip after 3 months, and month files older than 12 months may be deleted.

**What FlickrSync does:** it removes the file from its queue without reporting a Problem, and records "Removed from disk by <app name>" in Activity. Skip-log entries move to the archive as usual. Nothing on Flickr changes. Deleting a local file never deletes anything on Flickr.

**Choosing which duplicate to keep:** prefer the copy that appears in the ledger (4.2) as `done` or `match`. FlickrSync then keeps its record without re-checking.

### 11.5 `fingerprints.db`

A SQLite file the app keeps up to date (WAL mode). FlickrSync opens it **read-only**.

```sql
PRAGMA user_version = 1;
CREATE TABLE files (
  vol   TEXT NOT NULL,
  path  TEXT NOT NULL,          -- from the volume root, '/' separators
  size  INTEGER NOT NULL,
  mtime INTEGER NOT NULL,       -- UTC seconds
  sha1  BLOB NOT NULL,          -- 20 bytes, SHA-1 of the whole file
  t     INTEGER NOT NULL,       -- when it was hashed
  PRIMARY KEY (vol, path)
) WITHOUT ROWID;
```

**What FlickrSync does:** before hashing a file, it looks it up. If `size` and `mtime` match exactly, it uses that `sha1` instead of reading the file. FlickrSync still hashes it itself if the row is missing or different. **The app may fill this table in any order; FlickrSync never trusts a row whose size or mtime differs.**

FlickrSync publishes nothing like this, because it hashes only files it's about to upload. Its drive file lists (11.7) carry `sha1` where it has one.

### 11.6 People tags in uploads

With **Remove people tags from uploads** on (the default; a shared setting), FlickrSync removes these from the copy it sends to Flickr, in memory, without touching your file:
- XMP face regions: `mwg-rs:Regions` (Lightroom, digiKam, Picasa and others) and `MP:RegionInfo` (Windows Photo Gallery)
- XMP person fields: `Iptc4xmpExt:PersonInImage`, and keyword branches under `People|` / `People/` in `lr:hierarchicalSubject` and `digiKam:TagsList`
- If the XMP can't be parsed safely, the whole XMP block is dropped (in a PNG or TIFF it is replaced by an empty packet). EXIF (date, camera, GPS) is kept.

This applies to JPEG, PNG and TIFF uploads, including HEIC converted to JPEG. In a PNG or TIFF the XMP is replaced in place by the cleaned packet, padded to the same size, so the file keeps its size. It doesn't apply to GIF or videos, which rarely carry face data. Old-style IPTC keywords (a JPEG's Photoshop block, a TIFF's IPTC tags) that are a `People|` branch or match a person's name found in the XMP are blanked with spaces at the same size; other keywords and other metadata outside the XMP are not changed. The `flickrsync:sha1=` tag still uses the fingerprint of your **original** file.

### 11.7 Reading FlickrSync's drive file lists

Other apps may read FlickrSync's lists of files on external drives, read-only, to avoid rescanning a drive (v1.6: each list is rewritten at most once a week, so it can be up to a week old): `FlickrSync/drive-index/<vol>/<computer-id>.fsdb.gz` in Google Drive (online-only; it's downloaded when opened). Each is a gzip-compressed SQLite file; use the newest for a `vol`.

```sql
PRAGMA user_version = 1;
CREATE TABLE meta (key TEXT PRIMARY KEY, value TEXT NOT NULL);  -- vol, label, written_by, written_t
CREATE TABLE files (
  path   TEXT PRIMARY KEY,      -- from the volume root, '/' separators
  size   INTEGER NOT NULL,
  mtime  INTEGER NOT NULL,      -- UTC seconds
  kind   INTEGER NOT NULL,      -- 0 photo, 1 video, 2 other photo/video FlickrSync doesn't upload (e.g. RAW)
  taken  INTEGER,               -- date taken, local wall-clock seconds (as in 4.4)
  width  INTEGER, height INTEGER,
  sha1   BLOB                   -- 20 bytes, only if FlickrSync hashed it
) WITHOUT ROWID;
```

It doesn't contain people data, thumbnails or anything Flickr-related beyond `sha1`.

### 11.8 Taking turns on a drive: `status.json`

Each app that does heavy work on drives publishes a small status file, replaced in one step, at most once a minute:

```json
{"v":1,"app":"LocalPhotoApp","updated_t":1763741300,"busy_vols":["5A1B-3C2D"],"heavy":true,"on_battery_pause":true}
```

- `busy_vols`: volumes it's scanning, hashing or moving files on right now.
- `heavy`: true while doing CPU-heavy work (e.g. face recognition).

FlickrSync publishes its own at `CedarwoodApps-local/FlickrSync/status.json`, with `busy_vols` for drives it's scanning or uploading from.

- Before a full scan or hashing of a **removable** volume, each app checks the others' `busy_vols`. If the volume is busy (status under 2 minutes old), it waits, up to 30 minutes, then goes ahead anyway.
- While FlickrSync is uploading, heavy apps should run at low priority. All apps pause heavy work on battery.
- A status older than 2 minutes counts as idle (the app may have crashed).

### 11.9 Files in use

On Windows, a file FlickrSync is reading for an upload can't be moved or deleted. Apps should treat "file in use" as **try again later** (e.g. after 5 minutes), never as a failure, and never force it.

### 11.10 Folders

- If the app reorganises photos into a new library folder, that folder should be a FlickrSync **watched** folder (the user adds it on FlickrSync's Folders tab). Otherwise new photos arriving there won't be uploaded.
- Files moved into an upload-once folder that's already **Completed** aren't noticed until **Rescan for new files**. FlickrSync shows "files added since completion" when a move into such a folder is published.

## 12. Local API (v1.3)

For apps on the **same computer** as FlickrSync, for example the local photo app, to check whether files are on Flickr and to request uploads of files the user picks. FlickrSync remains the only uploader; the API just lets another app ask.

### 12.1 Basics

- **Address:** `http://127.0.0.1:8765/api/v1/`, the dashboard's server. It listens only on this computer. The port is in `CedarwoodApps-local/FlickrSync/status.json` as `api_port` if it ever changes.
- **Format:** JSON request and response bodies, UTF-8. Every request must send `Content-Type: application/json` (for POST) and the header `X-FlickrSync-Client: <app-name>`. Without that header, FlickrSync refuses the request. Browsers can't add it without FlickrSync's permission, which blocks web pages.
- **Authentication:** `Authorization: Bearer <token>` on every call except pairing (12.2).
- **Files** are identified as in section 11: `vol` (volume ID), `path` (from the volume root, `/` separators), `size`, `mtime`, and optionally `sha1`.
- **Versions:** `/api/v1/` changes only by adding fields or endpoints. Anything else becomes `/api/v2/`, served alongside v1 for at least 3 months.
- **Errors:** `{"error":"<code>","message":"…"}` with HTTP status:

| HTTP | `error` | Meaning |
|---|---|---|
| 400 | `bad_request` | Malformed body or missing field |
| 401 | `unauthorized` | Missing, wrong or revoked token |
| 403 | `not_allowed` | The app hasn't been allowed this permission |
| 409 | `not_ready` | Setup not finished, recovering, or uploads paused (`message` says which) |
| 413 | `too_many_files` | More files in one call than allowed |
| 429 | `slow_down` | Too many calls; wait `Retry-After` seconds |

### 12.2 Pairing

The user approves each app once, in FlickrSync's dashboard.

1. `POST /api/v1/pair` with `{"app":"LocalPhotoApp","name":"Local photo app","version":"0.1.0","wants":["check","upload"]}`. Response: `{"pairing_id":"p_9f2c","state":"pending"}`.
2. FlickrSync shows on its dashboard: *"Local photo app wants to check files and request uploads. Allow?"* The user chooses **Allow**, **Check only** or **Deny**.
3. The app polls `GET /api/v1/pair/p_9f2c` (at most every 2 seconds, for up to 10 minutes). When approved: `{"state":"approved","token":"…","allowed":["check","upload"]}`. **The token is returned once.** The app stores it in its own `CedarwoodApps-local/<app>/` folder, readable only by the user.
4. The poll answers with one of these `state` values (v1.4):

| `state` | Meaning | What the app does |
|---|---|---|
| `pending` | The user hasn't answered yet | Keep polling |
| `approved` | Allowed; `token` and `allowed` are included, this once | Store the token and stop polling |
| `denied` | The user chose **Deny** | Stop polling; ask again only when the user asks |
| `expired` | No answer within 10 minutes, the token was already collected, or FlickrSync doesn't know this `pairing_id` (e.g. it restarted) | Stop polling; start a new pairing if the user still wants it |

- **Permissions:** `check` (status and lookups; harmless) and `upload` (request uploads). The user can change or revoke them any time in **Settings › Your other photo apps**.
- Tokens are random, 32 bytes, and stored by FlickrSync only as a hash. A revoked or forgotten token gets 401; the app pairs again.
- At most 5 pairing requests may wait at once; more get 429.

### 12.3 `GET /api/v1/status` (`check`)

```json
{"api":1,"flickrsync_version":"1.0.0","account_nsid":"12345678@N00","computer":"LAPTOP","state":"running","uploads_allowed":true,"allowed":["check","upload"]}
```

`state`: `running`, `paused`, `setup`, `recovering`. `uploads_allowed` is false while uploads are paused for any reason.

### 12.4 `POST /api/v1/files/lookup` (`check`)

Ask about up to 1,000 files per call.

```json
{"files":[{"vol":"9C2E-11F0","path":"Users/you/Downloads/IMG_1234.JPG","size":3120044,"mtime":1763000000}],"check_unknown":true}
```

Response, in the same order:

```json
{"results":[{"i":0,"state":"on_flickr","flickr_id":"53201876543","url":"https://www.flickr.com/photos/12345678@N00/53201876543","how":"strong","by":"LAPTOP"}]}
```

| `state` | Meaning | Extra fields |
|---|---|---|
| `on_flickr` | Already on Flickr, uploaded by FlickrSync or matched | `flickr_id`, `url`, `how`, `by` (computer, if FlickrSync uploaded it) |
| `uploading` | Being uploaded now | `progress` (0–1) |
| `queued` | Waiting to upload (incl. waiting for a claim or a drive) | `position` (approximate) |
| `review` | Possible match; waiting for the user in FlickrSync's Review | |
| `skipped` | FlickrSync won't upload it | `reason`: `unsupported_format`, `too_large`, `empty`, `copy_of_local_file`, `marked_same`, `possible_match` (v1.5: an uncertain match skipped because the user chose to skip uncertain matches; `flickr_ids` lists the candidates) |
| `deleted_on_flickr` | It was on Flickr and was deleted | `flickr_id`, `deleted_by` |
| `not_on_flickr` | Checked: no match on Flickr | |
| `unknown` | Not in FlickrSync's records and `check_unknown` was false, or the file can't be read | `reason`: `not_checked`, `not_found`, `unreadable` |

- For files FlickrSync already knows (in a watched or upload-once folder, or requested before), the answer comes from its records straight away.
- With `check_unknown: true`, FlickrSync checks other files right then. It reads only their headers, matches them against the library, and hashes a file only if needed to decide. Nothing is queued. These checks are limited to about 50 files a second so they don't slow uploads.
- **At most 200 unknown files are checked per call (v1.6).** The rest of the call is still answered, as `unknown` with reason `not_checked`; ask for those again in a later call. Files FlickrSync already knows are always answered in full, up to the 1,000 per call.
- **Short-lived answers (v1.6).** For files it doesn't track, FlickrSync may answer from a cache of at most 5,000 recent results, each kept at most 30 seconds. A change in a file's `size` or `mtime` bypasses it, and **upload requests (12.5) never use it**. Apps that need a fresh answer use the change feed (12.7).
- **Lookups never slow uploads (v1.6).** FlickrSync runs them at low priority with at most 2 at a time, and reads from a removable drive follow the drive-turns rule (11.8). Under load it answers 429 `slow_down`.
- If `size` or `mtime` differ from FlickrSync's record, it treats the file as changed and checks it again.

### 12.5 `POST /api/v1/uploads` (`upload`)

Request uploads of up to 5,000 files per call, only files **the user chose** in the app.

```json
{"files":[{"vol":"9C2E-11F0","path":"Users/you/Downloads/IMG_1234.JPG","size":3120044,"mtime":1763000000}],"note":"Selected in Local photo app","even_if_deleted":false}
```

Response:

```json
{"request_id":"r_4471","accepted":[0],"rejected":[{"i":1,"reason":"on_flickr","flickr_id":"40112233445"}]}
```

- **Rejected reasons:** `on_flickr`, `uploading`, `queued` (already on its way), `unsupported_format`, `too_large`, `empty`, `not_found`, `deleted_on_flickr`.
  - A file deleted on Flickr is accepted only with `"even_if_deleted": true`. Set it only after asking the user. FlickrSync records it like **Upload again**.
- **Accepted files** go through all of FlickrSync's normal steps: duplicate checks, claims with other computers, Review for uncertain matches, the user's privacy and tag settings, the API budget. A request can still end as "already on Flickr" or "in Review" rather than uploaded.
- **They're uploaded once.** Requested files outside FlickrSync's folders don't make it watch their folder. They appear on FlickrSync's Folders tab under **Requested by other apps**, per app, where the user can cancel them.
- Requests survive restarts. Files on a drive that's unplugged wait for it, as usual.
- **Limits:** at most 50,000 requested files waiting per app. Uploads requested while uploads are paused are accepted and wait; while setup isn't finished, the call returns 409.

### 12.6 `GET /api/v1/uploads/{request_id}` and `DELETE /api/v1/uploads/{request_id}` (`upload`)

- `GET` returns `{"request_id":"r_4471","files":[{"i":0,"state":"on_flickr","flickr_id":"…","url":"…"}]}`, using the states in 12.4. `on_flickr` here means uploaded or matched.
- `DELETE` cancels the files in that request that haven't started uploading. An app can only see and cancel its own requests.

### 12.7 `GET /api/v1/changes?since=<cursor>` (`check`)

Lets an app keep its "on Flickr" badges current without polling every file.

- Response: `{"cursor":"c_88120","changes":[{"vol":"…","path":"…","state":"on_flickr","flickr_id":"…"}]}`. Start with `since=0` to get only a fresh cursor (no history).
- It waits up to 30 seconds for something to change before answering (long poll). Changes cover files FlickrSync knows and files this app requested. **Each app has at most one waiting call (v1.6):** a new one ends the older one with an empty answer.
- If a cursor is too old (over 7 days or 100,000 changes), the response is `{"reset":true,"cursor":"…"}`: look the files up again.

### 12.8 When FlickrSync isn't running

The app can still show "on Flickr" by itself:
- read the library snapshot (4.4) and the upload history (4.2)
- run the shared matching rules from `flickrcommon.match` (a non-Flickr app wouldn't need this)

Disable upload buttons and say "Start FlickrSync to upload". There's no file-based way to request uploads.

### 12.9 Rules for apps using the API

- Request uploads only for files the user selected, never automatically or in the background.
- Show FlickrSync's answer (accepted, rejected and why) to the user.
- Never send the token anywhere else, log it, or store it outside the app's own local folder.
- Honour 429 and `Retry-After`.

## 13. If FlickrSync isn't running yet

If your app is built first, there's no snapshot or ledger yet. Read the library from Flickr yourself (`flickr.people.getPhotos`, paged by upload date), and **still write `deleted.jsonl`** from day one. FlickrSync reads the whole history on its first run.

## Change list

- **v1.0 (21 Nov 2026):** first version.
- **v1.1 (21 Nov 2026):** "kept by the user" rule for `upload_again` items (1.8, 4.3); optional `dashboard_url` and `dashboard_item_url` in `app.json`; notes for the Organizer's plan (section 9); shared code and contract tests (section 10). All additive, so `v` stays 1.
- **v1.2 (21 Nov 2026):** the local photo app: rules 10–11 (never modify originals; people data stays local), local exchange (section 11: `moved.jsonl`, `deleted-local.jsonl`, `fingerprints.db`, `status.json`), people tags removed from uploads, drive file lists readable by other apps, taking turns on drives, files in use, folders. All additive.
- **v1.3 (21 Nov 2026):** local API (section 12): pairing with user approval, `check` and `upload` permissions, status, file lookup (including files FlickrSync has never seen), upload requests, cancel, change feed. The local app is named generically (`LocalPhotoApp`) until its name is decided. All additive.
- **v1.3 (21 Nov 2026, later):** the app folders renamed from `FlickrApps/` and `FlickrApps-local/` to `CedarwoodApps/` (Google Drive) and `CedarwoodApps-local/` (each computer), a general name for all of your apps. Nothing had been built yet, so nothing needs migrating.
- **v1.3 (21 Nov 2026, later):** shared code split into `cedarwoodcommon` (general) and `flickrcommon` (Flickr-specific) (section 10). No file formats changed.
- **v1.4 (21 Nov 2026):** two gaps found while building, fixed before any app wrote these files. `forget_computer` decision lines name the hidden computer in a new `forget` field, because `computer` is always the writer (4.3). Pairing polls can also answer `denied` and `expired` (12.2). `v` stays 1.
- **v1.5 (21 Nov 2026):** a lookup can answer `skipped` with the reason `possible_match` and the candidates in `flickr_ids`, for users who chose to skip uncertain matches instead of reviewing them (12.4). Additive, so `v` stays 1.
- **v1.6 (23 Nov 2026):** efficiency changes found in a whole-project review (decision #77). Guidance and limits only; no file format changes, so `v` and `meta.format_minor` stay as they are. The ledger's `done`, `fail` and `match` lines may be written up to about 10 seconds late (4.2). The library snapshot (4.4) and each drive file list (11.7) are written at most once a week instead of once a day. FlickrSync skips unchanged app files (6). Retention guidance for `moved` and `deleted-local` (11.3, 11.4). Local API: at most 200 unknown files checked per call, a 30-second cache that uploads never use, lookups at low priority, one waiting change-feed call per app (12.4, 12.7).
- **v1.6 (24 Nov 2026, clarification):** 11.6 now says people-tag removal also applies to PNG and TIFF uploads (the XMP is replaced in place at the same size), which FlickrSync does since decision #84, and that IPTC keywords naming a person found in the XMP are blanked at the same size (decision #89). No file format or API changed, so `v`, `user_version` and `meta.format_minor` stay as they are.
- **v1.7 (30 Nov 2026):** `photos.secret` (the photo's ordinary secret) so a preview image can be shown, for the Review tab (decision #108). Additive: `meta.format_minor` becomes 6, `v` and `user_version` stay 1. A reader that doesn't know the column ignores it; a snapshot written before v1.7 simply has no `secret` column.
- **v1.8 (7 Dec 2026):** `restore_computer` decision lines undo `forget_computer` (4.3; decisions #152, #153). Additive: `meta.format_minor` becomes 7, `v` and `user_version` stay 1. A reader that doesn't know the value ignores it and keeps that computer hidden. FlickrSync reads the decisions files once more from the start after updating, so it sees lines an older copy passed over.
