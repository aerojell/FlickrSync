# FlickrSync

FlickrSync is a background app for Windows that uploads the photos and videos in your folders and external drives to one Flickr account. It skips what is already on Flickr, can run on several computers at once without uploading anything twice, and shows what it is doing in a dashboard in your browser.

> **Version 1.0.1.** The app has been tried on real photos on two Windows computers. Version 1 is for Windows only.

## Safety first

FlickrSync is built so it can't harm your library:

- **Nothing already on Flickr is changed.** No edits, tags, titles, moves, deletes, replacements or album changes. It makes only three kinds of Flickr API call (check the login, list your photos, upload), and a test fails if the code names any other.
- **Upload permission only.** It asks Flickr for `write` access, never `delete`.
- **Your photo and video files are only read.** FlickrSync writes to its own data folder, its own folder in Google Drive and, if you choose, a start-at-login entry.
- **Unsure matches are never uploaded on their own.** They wait in the Review tab for you, or are skipped if you choose that setting.
- **People data is stripped by default.** Face areas and person names stored inside a photo are removed from the copy sent to Flickr. Your own **Names to remove** list is the one thing about people that goes through Google Drive, locked with your Flickr API secret (which never goes there). Your original files are never changed. See the limits [below](#what-it-wont-do).

## Requirements

- Windows. macOS and Linux are planned for a later version and aren't supported yet.
- Python 3.14 or newer. Nothing else is needed, except `pillow` and `pillow-heif` for HEIC photos and for comparing pictures, which Setup can install for you.
- Google Drive for desktop, signed in.
- A Flickr account, and a Flickr API key. Creating a key needs a paid Flickr Pro account; the account you upload to can be a different one.

## Install

1. Get the code, for example into `Documents`: `git clone https://github.com/aerojell/FlickrSync.git`. Without git, download the zip from GitHub and unpack it.
2. Double-click `Start FlickrSync.cmd`. It checks for Python and opens the dashboard.
3. Follow the **Setup** tab and choose **First computer**. It checks each step itself: Python, HEIC support, the Google Drive folders, your Flickr API key and account, a name for the computer, reading your Flickr library (about 15 minutes for a large one) and the folders to upload from.
4. Press **Start upload now**. Nothing is uploaded before you do.

Your settings and databases are kept in `%APPDATA%\FlickrSync`, apart from the code.

Use the Settings tab to restart or quit. `Stop FlickrSync.cmd` ends a running FlickrSync from outside.

## Adding a second computer

1. Update the computers you already have, so they run the same version.
2. Sign in to Google Drive with the **same Google account**.
3. Install as above, and in Setup choose **Adding another computer**.
4. Choose the same Google Drive location and copy your Flickr API key and secret.

The computers share what they have uploaded through Google Drive, so the same file isn't uploaded twice.

## Update and go back

**Update:**

1. Press **Pause uploads**, or quit FlickrSync.
2. Run `git pull` in the code folder (or unpack a newer zip over it).
3. Run `Start FlickrSync.cmd` again.

If a new version changes the database, FlickrSync backs it up first.

If you go back from 1.0.1 to 1.0.0, press **Pause uploads** as soon as it starts: 1.0.0 doesn't keep the pause, and it checks the files waiting in Review again with a rule that could upload a duplicate.

**Go back:** check out the earlier version with `git checkout` and start it. If the newer version had changed the database, the older one won't open it and offers the backup made before the change.

## What it won't do

- **Names can still reach Flickr** in a file name (Flickr shows it as the title), a title or caption, or a video.
- **A photo's location goes to Flickr** with it, as the camera stored it. FlickrSync doesn't remove it.
- **It isn't a sync in both directions.** It doesn't download your library, and deleting a file on your computer changes nothing on Flickr.
- **It makes no albums.**
- **Start at login after a Windows sign-out isn't tested yet.** If FlickrSync isn't running after you sign back in, start it with `Start FlickrSync.cmd`.
- **Telling look-alike photos apart is still being tested.** A photo already on Flickr that you have since cropped or heavily edited, and whose date differs by more than two days, can be uploaded again.

More in [known issues](docs/KNOWN-ISSUES.md) and [known limits](docs/KNOWN-LIMITS.md).

## Features

- **Watch** folders that keep getting new photos, or **Upload once** for archives, with optional tags.
- Skips what is already on Flickr, and lists every skipped file with the reason.
- Possible duplicates wait in **Review**, where you compare and decide.
- Converts HEIC photos to JPEG as it uploads them.
- External drives can come and go; their files wait until the drive is back.
- Several computers share one limit on Flickr calls, under 2,500 an hour.
- Automatic backups of its own data, with restore.
- Light and dark themes. The dashboard is served only to your own computer.
- A local API that lets companion photo apps ask for uploads or tell FlickrSync what to skip.

## Screenshots

These are the design mockup with sample data, so the app may differ in places.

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

## How this was built

This is my first AI project. I built FlickrSync with [Claude](https://claude.com/claude-code): I said what I wanted, made the decisions, reviewed the screens and tried it on the real services, and Claude wrote the plan, the code and the tests with me. The [decision log](docs/DECISIONS.md) records why things are the way they are.

## For developers

| File | Purpose |
|---|---|
| `docs/STATUS.md` | Where things stand and the next step |
| `docs/PLAN.md` | Index of the specification; the sections are in `docs/plan/` |
| `docs/DECISIONS.md` | Decisions, with reasons and rejected alternatives (older ones in `docs/archive/`) |
| `docs/DESIGN.md`, `docs/mockup/` | The design system and the dashboard mockup |
| `docs/FOR-OTHER-APPS.md` | Data-exchange format and local API for companion apps |
| `CLAUDE.md` | How Claude works on this project, and the safety rules |

Run the tests with `python tools/run_tests.py`. They never call the real Flickr API. In a new clone, turn on the check that keeps private data out of commits: `git config core.hooksPath .githooks`.

## Flickr

This product uses the Flickr API but is not endorsed or certified by SmugMug, Inc.

## License

FlickrSync's own code is under the [MIT License](LICENSE). The bundled fonts (Inter, Space Grotesk, JetBrains Mono) keep their own license, the SIL Open Font License; the texts are in `flickrsync/fonts`. `pillow` and `pillow-heif`, which Setup can install, aren't part of this repository and have their own licenses. The license doesn't cover Flickr's API: you use your own API key, under Flickr's terms.
