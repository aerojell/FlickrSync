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
- **A written spec,** **v1.10 is in the kit as `docs/FOR-OTHER-APPS.md`** (and `spec/v1/` in the code) (exact fields for every shared file, examples, reading rules) and FlickrSync copies it to `FlickrSync/shared/FOR-OTHER-APPS.md`. It covers file formats, a **format version** (the snapshot's SQLite `user_version`, a `v` field in each JSON line), and the rules. Formats only change in ways old readers can ignore (new fields, new tables); anything else bumps the major version, and FlickrSync keeps writing the old format alongside for 3 months.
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
- **File lookup:** up to 1,000 files per call. (Built so far, 9e-1: only files FlickrSync already knows, anything else is `not_checked`; the check of unknown files is 9e-2b, below.) The answer is one of on Flickr (with link), uploading, queued, in Review, skipped (why), deleted on Flickr, or not on Flickr.
  - Files FlickrSync knows are answered from its records.
  - Files it has never seen (a random JPG in Downloads) are checked right then: headers only, hashing only if needed. Nothing is queued. The checks are limited to about 50 files a second and to **200 per call** (the rest come back `not_checked` to ask again; 1,000 at 50 a second would hold a call for 20 seconds).
  - **Never on the network (decision #182).** A check is read-only: it reads the file's size, time and headers and the library records already in `state.db` (`flickrcommon.match` on the catalog and `head_sizes`), and never writes a row, queues a file, calls Flickr or makes a `HEAD` request for a candidate's size. A file those records can't settle is `unknown` / `possible_match` with the candidates; it is not in Review. The matcher and the lookup share one decision function, so the rules are not written twice. A capped, cached `HEAD` is an idea in `docs/NEXT-VERSION.md`.
  - **Cost:** the `LookupCache` is asked first (a hit costs nothing, and so does a file FlickrSync already knows); only the misses go to `split_unknown` and the 50-a-second limiter.
- **Upload requests** (built in 9e-2a, decision #180): up to 5,000 files per call, at most 50,000 waiting per app.
  - Accepted files go through all the normal steps: duplicates, claims, Review, privacy and tags, the API budget.
  - **Where they live:** each accepted file is an ordinary `files` row, waiting to be checked, in a hidden folder of a new kind (`MODE.REQUESTED`), one per drive and rooted at the drive (or an existing folder that already is the drive's root). Nothing ever scans it, shares it with other computers (known drives, the drive file list), counts it as a folder you added, or lets a local-app move or delete touch it. A watched folder can be added inside it later. The file's size and time are read from the file itself (`os.stat`), never from the app. A file FlickrSync already knows is answered from its record (`on_flickr`, `uploading`, `queued`, `in_review`, `skipped`, `deleted_on_flickr`), and nothing is added for it.
  - Two small tables say which request a file came from (see *Storage*). A request id is `r_<number>`. Only one request is taken at a time (a second gets 429). A call that accepts nothing keeps no record (its `request_id` is `null`). The hidden folder counts as offline while its drive isn't there and some of its files are waiting (the drive is not asked when nothing waits, so it can sleep). Adding the drive's root as a watched folder turns the hidden folder into it and keeps its files.
  - They're uploaded once, without watching their folders, and listed on the Folders tab under **Requested by other apps** (shown once something has been requested): one row per request with the app, time, note, the folder the files share, the count, progress and **Cancel the rest**. Cancel (the app's `DELETE`, or the button) takes off files that are waiting to be checked, queued or waiting for a claim, and only those in the hidden folder: a file in a folder you watch stays.
  - Files deleted on Flickr are refused unless the app says you confirmed: each is read once, the choice is recorded and shared like **Upload again**, and it goes back in the queue (at most 10 per call). A file FlickrSync has no record of that turns out to be deleted is accepted, then ends as `deleted_on_flickr`, and the app asks you and sends it again. Requests survive restarts. Revoking an app cancels what it asked for and hasn't started, and forgets its requests.
- **Change feed** (9e-2b, decision #182): a long-polling "what changed since cursor" call, so badges update as uploads finish. One waiting call per app (a new one ends the older, which answers `{"cursor": <the one it sent>, "changes": []}`), woken by an event, not by sleeping and polling, for at most 30 seconds.
  - **In memory only:** a ring of at most 100,000 `(number, file)` entries (one per file; a new change replaces that file's old one) held for at most 7 days, a few MB. Nothing is written to `state.db`. A cursor carries a start-up marker, so one from an earlier run always answers `reset` and a repeated number can never return the wrong changes. A restart therefore resets every app, which looks its files up again. Keeping the feed in `state.db` is an idea in `docs/NEXT-VERSION.md`.
  - **What it reports:** one hook where the engine records a file's new state; the feed then answers with the file's *current* state, as `files/lookup` would. It covers files FlickrSync knows and files that app requested, never another app's. At most 1,000 changes per call, with `"more": true` when others wait.
- **Never in the way of uploads (decision #77):** lookups run at low priority, at most 2 at a time, and answer 429 under load. Reads on a removable drive follow the drive-turns rule and don't wake a sleeping drive for unknown files. A **lookup cache** for files FlickrSync doesn't track holds at most 5,000 results for 30 seconds, is bypassed when size or modified time differ, and is never used by upload requests. These limits are in spec v1.6; the server itself is step 9.
- **Security:** the app name in a pairing request is the app's own word, so another program on this computer could fill the 5 waiting slots or reuse a name; the dashboard card shows the name and you decide. Localhost only, Host check, the custom header and JSON content type (which keep web pages out), a bearer token on every call, rate limits (HTTP 429), and at most 5 pending pairings.
- **When FlickrSync isn't running,** apps read the snapshot and upload history and use `flickrcommon.match` for badges. Upload buttons are disabled ("Start FlickrSync to upload").
- **Spec copy** (9e-2b): `otherapps.publish_spec` writes the whole spec (sections 11 to 13 joined in) to `FlickrSync/shared/FOR-OTHER-APPS.md`, atomically and only when it differs, at start-up. It is this computer's own file, and it is the spec, not data from `CedarwoodApps-local/`.
- **Storage:** paired apps (hash of token, permissions) and requests are small tables in `state.db`; the change feed is memory only. Requested files join the file index like an upload-once folder. Pending pairing requests live only in memory, so after a restart an app's poll gets `expired` and it pairs again (spec 12.2).



