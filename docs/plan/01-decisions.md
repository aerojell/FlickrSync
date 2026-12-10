## Decisions

**Version 1 supports Windows only (decision #191).** Everything in this plan about macOS and Linux is for a later version. That code stays in the repository, unsupported and with no new work; what is untested or broken there is listed in `docs/NEXT-VERSION.md`.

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
| New-computer package | A **one-time** package, created on the Settings tab only when adding a computer and imported with `run.py --import` when the new computer can't use the shared folder's list. It's **deleted from Google Drive right after a successful import**, or after 7 days if unused. It's never used for ongoing sharing
| API key on new computers | Both the key and the secret are always copied from Flickr's "your apps" page. After saving, FlickrSync shows only the key's **last four characters** (to check which key it is), never the whole key or the secret, and never stores them in Google Drive, the shared folder or new-computer packages |
| Setup | A Setup tab with two paths, **First computer** and **Adding another computer**, walks through every first-run step, checks each one itself, and blocks uploads until the required ones (1, 3 to 8) pass; the header names the missing steps, and a computer pauses again if one stops passing (decision #142). Step 10 is recommended, not required. The Flickr API key is entered and changed only there |
| Start at login | Windows, macOS and Linux (desktop session), plus a systemd user service option for Linux computers with no desktop |
| Time estimate | Upload speed from the last 7 days (recent days weighted more) and running time from the last 14 days (all days equal), or all history if shorter, from the local database; shown on Overview |
| Backups | Database and settings backed up every 4 hours (adjustable) plus on shutdown, before updates and before imports; verified after each backup; a weekly copy without the Flickr login goes to the shared Google Drive folder. A damaged database is restored automatically at start-up without re-uploading anything |
| Database footprint | Two compact SQLite files: `state.db` (what only this computer knows) and `catalog.db` (the rebuildable Flickr library list). Numeric IDs and codes, relative paths, binary fingerprints, partial indexes, a skip log derived from the file index, automatic space reclaim. About 57 MB per computer at today's scale, enforced by size-budget tests |
| Efficiency | Quick rescans, sleeping external drives, catalog refresh every 5 minutes instead of per upload, reused and compressed connections, parallel size checks, adaptive parallel photo uploads (automatic, up to 4), change-driven heartbeats, one shared library snapshot, lean dashboard polling (see *Efficiency*) |
| Dependencies | **Install yourself:** Python 3.10+, Google Drive for desktop (on Linux, where Google has no client, a sync tool you choose; decision #130), a web browser (Ubuntu/Debian also `python3-venv`, and `python3-tk` for the Browse buttons, which are the only way to choose a folder), and Git if you install with `git clone` (a zip download needs no Git). **Installed by Setup:** `pillow` + `pillow-heif`, into FlickrSync's own Python environment in its data folder. Without them, HEIC files are listed under Problems. Nothing else is needed |

