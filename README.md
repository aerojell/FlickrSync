# FlickrSync

FlickrSync is a quiet background app that uploads the photos and videos from your local folders and external drives to one Flickr account. It skips anything already on Flickr, can run on several computers at once without duplicating uploads, and shows what it is doing in a dashboard in your browser.

> **Status: work in progress.** The app is partly built and not ready for general use. The screenshots below are the dashboard **design mockup** with sample data, not the finished app. This README will be updated when the app is complete.

## Safety first

FlickrSync is built so it cannot harm your library:

- **Nothing already on Flickr is ever changed.** No edits, tags, titles, moves, deletes, replacements or album changes. The code may call only three Flickr endpoints (check login, list photos, upload), and a test fails the build if any other appears.
- **Upload permission only.** It asks Flickr for `write` access, never `delete`.
- **Your local files are read-only.** FlickrSync writes only to its own data folder.
- **Unsure matches are never uploaded on their own.** Possible duplicates wait in a Review tab for your decision.
- **Your people data stays home.** Face regions and person names are stripped from uploaded copies, in memory only.

## Features

**Uploading**
- Watches folders and external drives and uploads new photos and videos automatically.
- "Upload once" folders for archives and old backups: uploaded one time, then left alone, with optional tags for those uploads.
- Skips what is already on Flickr using a local index of your library, so duplicate checks need no per-file API calls.
- Converts HEIC photos to JPEG on upload (optional `pillow` + `pillow-heif`, installed only into FlickrSync's own folder).
- Up to 4 parallel uploads that back off automatically on errors, speed limits and Flickr's API allowance.
- Handles external drives that come and go: files wait while the drive is unplugged and upload when it returns.

**Duplicate protection**
- Possible duplicates go to a **Review** tab where you choose to upload or skip, with previews.
- A **Skipped** list explains every file that was not uploaded and why.

**Several computers**
- Computers coordinate through a shared Google Drive folder, share one API budget (under 2,500 calls an hour) and never upload the same file twice.
- Known drives and upload-once folder tags are shared between your computers.
- A guided **Setup** flow for the first computer and for adding another.

**Dashboard (local browser page)**
- Overview with live progress, speed, estimated finish time, recent uploads and problems.
- Folders, Review, Skipped, Backups, Settings and Setup tabs.
- Light and dark themes. Served on your own computer only (127.0.0.1).

**Backups and recovery**
- Automatic backups of FlickrSync's own data, with restore at next start.
- Databases migrate forward only, with a backup before every migration.

**Light on your computer**
- Below-normal priority, flat memory use (about 150 MB), compact databases, header-only metadata reads and streaming uploads. Photos are never copied.

**Works with your other photo apps**
- A documented data-exchange format and a local API let companion apps (such as a Flickr organizer) tell FlickrSync what to skip. Other apps can only reduce uploads; they can never trigger one.

## Screenshots

Design mockup with sample data.

### Overview
![Overview](docs/screenshots/overview.png)

### Folders
![Folders](docs/screenshots/folders.png)

### Review
![Review](docs/screenshots/review.png)

### Skipped
![Skipped](docs/screenshots/skipped.png)

### Backups
![Backups](docs/screenshots/backups.png)

### Settings
![Settings](docs/screenshots/settings.png)

### Setup (first computer)
![Setup](docs/screenshots/setup.png)

## Requirements

- Python 3.10 or newer (standard library only)
- Windows is the main target; macOS and Linux are also supported
- A Flickr account and an API key (creating a key needs a paid Flickr Pro account; the account you upload to can be a different one)
- Google Drive for desktop (on Linux, which has no Google client, a sync tool you choose)

## Installing

Not ready yet. When released, you will install with `git clone` (or a zip) and update with `git pull` and a restart. The start-up files are `Start FlickrSync.cmd` (Windows), `Start FlickrSync.command` (macOS) and `start-flickrsync.sh` (Linux). To restart or quit, use the buttons on the Settings tab; `Stop FlickrSync.cmd` (Windows) ends a running FlickrSync from outside.

## Project documents

| File | Purpose |
|---|---|
| `CLAUDE.md` | Instructions for Claude: how to work on this project, the safety rules, the technical constraints |
| `docs/STATUS.md` | Where things stand and the next step |
| `docs/PLAN.md` | Index of the full specification (source of truth); the sections are in `docs/plan/` |
| `docs/DECISIONS.md` | Recent decisions, with their reason and rejected alternatives (older ones are in `docs/archive/`) |
| `docs/KNOWN-ISSUES.md`, `docs/REAL-SERVICE-CHECKS.md` | Open gaps and limits; what is still to verify on the real services |
| `docs/archive/` | History: old decisions, old status text, every revision request |
| `docs/FOR-OTHER-APPS.md` | Data-exchange spec and local API for the companion apps |
| `docs/mockup/` | Dashboard design: nine screens plus `MOCKUP.md` |
| `docs/DESIGN.md` | The design system the dashboard follows (colours, type, spacing, components) |
| `docs/screenshots/` | Images used in this README |

## Tests

```
python -m unittest discover -s tests
```

Tests never call the real Flickr API.
