# FlickrSync data exchange: specification v1.11

**Status:** v1.11, 14 Dec 2026 (see *Versions* for what changed since v1.0). FlickrSync reads and writes these files as specified, and contract tests check its files against the schemas and samples here. The local API in section 12 is specified and being built in parts: pairing, status, lookup of known files, upload requests and cancel exist; the change feed and checking unknown files are specified here (v1.10) and are being built. FlickrOrganizer and the local photo app are not built yet, so no other app has been checked against this spec. Both FlickrSync and any app that reads or publishes these files must follow it exactly. Change it only by the rules in *Versions*.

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
  by        TEXT,                  -- the flickrsync:by= tag: a computer ID (a name before v1.11); NULL if none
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

**Sections 11 to 13** (the local exchange and the local API) are in `FOR-OTHER-APPS-LOCAL.md`. The copy FlickrSync puts in the shared folder holds both.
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
- **v1.9 (9 Dec 2026):** upload requests (12.5, 12.6; decision #180). Additive, so `v` stays 1: new rejected reasons `in_review` and `skipped` (with `why`), the state reason `cancelled`, the answers to `DELETE`, `size` and `mtime` optional in a request, the 409 `too_many_waiting`, and the limit of 50 confirmed-deleted files per call.
- **v1.10 (9 Dec 2026):** the change feed and the check of unknown files (12.4, 12.7; decision #182). Additive, so `v` stays 1: `unknown` with reason `possible_match`, a check never makes a network request, at most 1,000 changes per call with `more`, and a cursor also ends when FlickrSync restarts (the feed is kept in memory) or after a very large batch of changes. A lookup never hashes a file, so an unfingerprinted renamed copy can be `not_on_flickr`.
- **v1.11 (14 Dec 2026, clarification):** `flickrsync:by=` and `photos.by` hold the uploading computer's ID, not its name, so no name goes to Flickr (decision #225). Look the name up in `shared/computers/<computer-id>.json`. Items uploaded earlier still carry the name, unless the user edited the tag. `v`, `user_version` and `meta.format_minor` are unchanged.
