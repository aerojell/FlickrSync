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
| `unknown` | Not in FlickrSync's records and `check_unknown` was false, or the file can't be read, or a check can't settle it | `reason`: `not_checked`, `not_found`, `unreadable`, `possible_match` (v1.10: `flickr_ids` lists the candidates) |

- For files FlickrSync already knows (in a watched or upload-once folder, or requested before), the answer comes from its records straight away.
- With `check_unknown: true`, FlickrSync checks other files right then. It reads only their headers and matches them against the library (v1.10: it never hashes a file's contents; it uses a fingerprint another app has already worked out for the same size and modified time, if there is one). Nothing is queued, and nothing is written or sent to Flickr (v1.10: a check never makes a network request, so the library's own records decide it). A file the records can't settle, because deciding would need a request to Flickr, is `unknown` with reason `possible_match` and the candidates in `flickr_ids`: it is not in Review, and uploading it still runs the full check (12.5). Because it never hashes, a renamed copy of a file that is on Flickr can be answered `not_on_flickr` unless another app has its fingerprint; uploading still finds it. A file on a removable drive that FlickrSync isn't using at the moment (asleep, or none of the user's folders on it) is `not_checked`; a drive that isn't connected is `not_found`. These checks are limited to about 50 files a second so they don't slow uploads.
- **At most 200 unknown files are checked per call (v1.6).** The rest of the call is still answered, as `unknown` with reason `not_checked`; ask for those again in a later call. Files FlickrSync already knows are always answered in full, up to the 1,000 per call.
- **Short-lived answers (v1.6).** For files it doesn't track, FlickrSync may answer from a cache of at most 5,000 recent results, each kept at most 30 seconds. A change in the `size` or `mtime` you send bypasses it, and **upload requests (12.5) never use it**. Apps that need a fresh answer use the change feed (12.7).
- **Lookups never slow uploads (v1.6).** FlickrSync runs them at low priority with at most 2 at a time, and reads from a removable drive follow the drive-turns rule (11.8). Under load it answers 429 `slow_down`.
- If `size` or `mtime` differ from FlickrSync's record, it treats the file as changed and checks it again.

### 12.5 `POST /api/v1/uploads` (`upload`)

Request uploads of up to 5,000 files per call, only files **the user chose** in the app.

```json
{"files":[{"vol":"9C2E-11F0","path":"Users/you/Downloads/IMG_1234.JPG"}],"note":"Selected in Local photo app","even_if_deleted":false}
```

Each file needs `vol` and `path`. FlickrSync reads the file's real size and modified time itself, so `size` and `mtime` may be left out (they are ignored if sent). `note` is optional (up to 200 characters, shown to the user).

Response (`request_id` is `null` when nothing was accepted; no request is kept then):

```json
{"request_id":"r_4471","accepted":[0],"rejected":[{"i":1,"reason":"on_flickr","flickr_id":"40112233445"}]}
```

- **Rejected reasons:** `on_flickr`, `uploading`, `queued` (already on its way), `in_review` (a possible match waiting for the user in FlickrSync's Review), `skipped` (FlickrSync skipped it, with `why` as the `reason` in 12.4's table), `unsupported_format`, `too_large`, `empty`, `not_found` (no such file, or its drive isn't connected), `deleted_on_flickr`.
  - A file deleted on Flickr is accepted only with `"even_if_deleted": true`. Set it only after asking the user. FlickrSync records it like **Upload again**. It reads each such file once to do so, so at most 10 are taken in one call; the rest come back `deleted_on_flickr` (ask again for them).
  - A file FlickrSync has no record of may turn out later to be deleted on Flickr: it is accepted, then ends as `deleted_on_flickr` (12.6). Ask the user, then send it again with `even_if_deleted`.
- **Accepted files** go through all of FlickrSync's normal steps: duplicate checks, claims with other computers, Review for uncertain matches, the user's privacy and tag settings, the API budget. A request can still end as "already on Flickr" or "in Review" rather than uploaded.
- **They're uploaded once.** Requested files outside FlickrSync's folders don't make it watch their folder. They appear on FlickrSync's Folders tab under **Requested by other apps**, per app, where the user can cancel them.
- Requests survive restarts. Files on a drive that's unplugged wait for it, as usual.
- **Limits:** at most 50,000 requested files waiting per app (more: 409 `too_many_waiting`). Uploads requested while uploads are paused are accepted and wait; while setup isn't finished, the call returns 409 `not_ready`. Only one request is taken at a time; another at the same moment gets 429.

### 12.6 `GET /api/v1/uploads/{request_id}` and `DELETE /api/v1/uploads/{request_id}` (`upload`)

- `GET` returns `{"request_id":"r_4471","files":[{"i":0,"state":"on_flickr","flickr_id":"…","url":"…"}]}`, using the states in 12.4. `on_flickr` here means uploaded or matched.
- A file taken off by a cancel is `{"state":"unknown","reason":"cancelled"}`; one FlickrSync no longer lists is `unknown` / `not_found`.
- `DELETE` cancels the files in that request that haven't started uploading (waiting to be checked, queued or waiting for a claim) and answers `{"request_id":"r_4471","cancelled":13}`. A file that is uploading, done, skipped, in Review or a Problem is left as it is, and so is a file in a folder the user watches. An app can only see and cancel its own requests (another's id is 404 `not_found`). The user can also cancel a request on FlickrSync's Folders tab. Revoking an app cancels its waiting files.

### 12.7 `GET /api/v1/changes?since=<cursor>` (`check`)

Lets an app keep its "on Flickr" badges current without polling every file.

- Response: `{"cursor":"c_88120","changes":[{"vol":"…","path":"…","state":"on_flickr","flickr_id":"…"}]}`. Start with `since=0` to get only a fresh cursor (no history).
- It waits up to 30 seconds for something to change before answering (long poll). Changes cover files FlickrSync knows and files this app requested. A change reaches you about 0.2 seconds after it happens, and one for a file on a drive that isn't connected now is not sent (look the file up when the drive is back). **Each app has at most one waiting call (v1.6):** a new one ends the older one with an empty answer.
- **At most 1,000 changes per call (v1.10).** When more are waiting the answer has `"more":true`: call again at once with the new `cursor`.
- If a cursor is too old (over 7 days or 100,000 changes), or **FlickrSync has restarted since it was given (v1.10: the feed is kept in memory)**, or changes were lost (a very large batch), the response is `{"reset":true,"cursor":"…"}`: look the files up again. Treat a cursor as an opaque string.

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

