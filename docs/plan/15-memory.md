## Memory

FlickrSync runs for weeks without restarting, so memory use must stay flat.

**Budget**
- **Normal:** under about **150 MB** while scanning, matching and uploading.
- **Short peaks:** HEIC conversion adds about 50 MB per image, one at a time (two only with at least 1 GB free memory). Parallel uploads stream from disk, so they add little.
- **Shown on the dashboard (decision #189):** the header of every screen shows the computer's name, the version, and current use: "DESKTOP-OFFICE · version 0.1.0 · Memory 96 MB · CPU 2%". Memory is this process's memory in whole MB (`memory.used_bytes`, remembered for 5 seconds). CPU is FlickrSync's own CPU time (`time.process_time`) as a whole percent of the whole computer, averaged between two measurements at least 5 seconds apart. Both are sent as their own small `resources` section, so the page redraws only its header when nothing else changed. Nothing is stored; the measurement is a few numbers in memory.

**Rules for the code**
- **Bounded collections.** The upload queue, claim batches, the dashboard's list of changes, the in-memory activity log (last 500 events) and any cache (e.g. Review thumbnails, at most 50) have fixed maximum sizes. No list or dict grows with the number of files or library items. The last 2,000 picture scores are kept (decision #229). Files waiting after a failed picture download are remembered in memory, at most 500, for 30 minutes each (decision #220).
- **Big data stays in SQLite.** The 200k-item Flickr catalog and the 150k-file index are queried as needed, never loaded into Python dictionaries. Scans and catalog reads work in pages (e.g. 1,000 rows or one directory at a time).
- **Streams, not whole files.** Uploads, and hashing read files in chunks. HEIC conversion holds one decoded image, and a picture comparison one downloaded copy (at most 20 MB) and two small grey pictures; both are released right after. **Open full size** in Review (decision #223) sends a JPEG, PNG or GIF in 64 KB pieces; a HEIC or TIFF is decoded one at a time (perhaps beside an upload's conversion), up to 60 million pixels (about 180 MB at the peak), and released right after.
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
- **Known drives:** the other computers' drive lists as last read (their files are compacted), at most 100 rows on the card, and at most 500 folders remembered as there or not.

