## Efficiency

Summary of the savings built into the design. Each item is described in full in its own section.

| Area | What's done | Saves |
|---|---|---|
| Database | Split into `state.db` + `catalog.db`; skip log read from the file index (*Database design and footprint*) | ~57 MB instead of ~70 MB; backups ~12 MB |
| Drive space | Backups in a separate online-only folder; one shared snapshot; daily claims files cleaned up; change-driven heartbeats (*Multiple computers*) | ~275 MB of local disk per extra computer; most Drive sync churn |
| Disk reads | Quick rescans of changed folders, full rescans every 6 h; external drives left to sleep; upload-once folders never rescanned in the background; a fingerprint from the local photo app is reused (*Folders and drives*, *Uploading*) | ~95% of rescan reads. (Each upload reads its file twice, once to fingerprint and once to send; the earlier "half the reads" claim was wrong, decision #77) |
| Disk writes | HEIC converted in memory (*Uploading*) | One temporary file per HEIC |
| API calls | Catalog refresh every 5 minutes instead of per upload; one computer does the weekly full re-read (*Multiple computers*) | About half of all API calls, so roughly twice the uploads within the budget |
| Network | Reused connections (HTTP keep-alive) for API calls and picture comparisons (not uploads, decision #293); gzip-compressed API responses; picture comparisons one at a time | ~100–300 ms per request; catalog reads ~100 MB → ~16 MB; a first run several times faster |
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
- **Picture comparisons during matching:** one at a time, at most 6 per file, at most 10 downloads a second in total, backing off on errors. A copy is about 170 KB and is held only in memory.

