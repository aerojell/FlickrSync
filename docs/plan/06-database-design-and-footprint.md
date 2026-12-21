## Database design and footprint

Each computer keeps two SQLite files in its data folder:

| File | Holds | Size at today's scale | Backed up |
|---|---|---|---|
| `state.db` | What only this computer knows: folders, file index, Review decisions, stored skip entries, upload statistics, activity, events, state | ~32 MB | Every 4 hours (the backup schedule) |
| `catalog.db` | The Flickr library list. It can always be rebuilt from a shared snapshot or from Flickr | ~25 MB | Once a day, and it doubles as the shared snapshot |

- **`state.db` also holds `peer_ledger`** and **`decisions`** (added in formats 2 and 3, by forward migrations; format 4 adds the small `files_uploaded` index by date taken, for the HEIC/JPG twin check; format 5, decision #77, adds `peer_claims` and `head_sizes` (no longer written, decision #228); format 6, decision #112, adds three small columns to `folders` for an upload-once folder's tags: `tags`, `tags_t` and `tags_news`, empty for most rows, so no measurable growth and the size-budget tests are unchanged; format 7, decision #160, adds `own_claims` and rebuilds `peer_claims`, see *Claims*; the files claimed by another computer are found with the skip index): the other computers' upload history, searchable by fingerprint without holding it in memory (see *Storage*).
- **`match_notes` (format 9, decision #227): the evidence behind a risky decision.** One row per file, only where a mistake would be costly: a file **uploaded although a similar Flickr item was ruled out**, a file **skipped by the size rule or as a possible match**, and a file **in Review**. Clear exact, strong, HEIC and video matches get no row (the rule and the Flickr ID are already on the `files` row). Columns: `file_id` (primary key), `t`, `rule` (a match code, or 0 for none), `cand` (the nearest Flickr item ID), the item's `width`, `height`, `taken` and `size` as the catalog knew them, `ssrc` (where the size came from: none, or recorded; older rows may say looked up, Flickr gave none or unknown), `ruled` (candidates ruled out by picture or recorded size) and `ncands`. The local side is not repeated: it is on the `files` row. **Size:** about 60 to 100 bytes a row, at most **50,000 rows** (under 6 MB), so `state.db` stays under its 45 MB limit and the size-budget test fills the table. **Clean-up:** a row is replaced when the file is checked again, dropped with its `files` row, and the oldest by `t` go first above the limit. It is local only: never put in the Drive folders or a package, and no new Flickr call.
- **Total about 57 MB.** The single compact database planned earlier was about 70 MB, and a naive schema about 170 MB. A compressed `state.db` backup is about 12 MB.
- The app opens `state.db` and `ATTACH`es `catalog.db`, so queries can join across both.
- **`catalog.db` remembers where its list first came from** (`source` in `meta`: Flickr, the shared folder or a package, with that computer's ID) for Setup step 8. One value under 20 bytes, written once, dropped with the list by **Forget library list**, and never put in a snapshot.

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

**Video support adds no column or table (decision #267).** The preview address of a video's Flickr copy (`url_q`) is fetched on demand, one `flickr.people.getPhotos` call per comparison, held in memory and never saved; the catalog's `server` of `0` for videos stays as it is. The ffmpeg file and the playable copy are listed in *Storage*.

**Checking it**
- **Size-budget tests:** the test suite builds synthetic databases at today's scale (200k catalog items; 150k files in 20k subfolders, most of them skipped; 40k `skip_archive` rows for files since gone, so 190k skip entries in all; 14 days of statistics). They fail if `state.db` goes over **45 MB** or `catalog.db` over **35 MB**, or if a query used by the dashboard does a full table scan where an index is expected.
- **Visible size:** the Backups tab shows the database size, the size of each table and the free space. `run.py --footprint` prints the same, with the rest of the footprint (see *Storage*), using the `dbstat` virtual table where available, or page counts otherwise.

