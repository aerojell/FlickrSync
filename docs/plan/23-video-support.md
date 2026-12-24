## Video support (ffmpeg)

**Status: approved on 20 Dec 2026 ("go with the build"; decisions #262, #267); being built.** Built so far: the date rule (section 3). Safety rule 7 (`CLAUDE.md`, `02-safety-guarantees.md` and its test) changes in the same commit as the download, not before.

**What it is for.** Videos are matched by file name, date within 26 hours and compatible dimensions, with exactly one candidate. There is no picture to compare, so a look-alike video goes to Review and has to be played by hand. This section adds a decoder (ffmpeg) for two things: comparing a frame, and playing a local video in Review.

### 1. What was measured (20 Dec 2026, the real library, read only)

- **The 34 uploaded videos:** 25 are HEVC (every `.MOV`), 9 are H.264. Browsers on Windows play HEVC only with Microsoft's HEVC extension, so most of the user's videos need conversion to play.
- **Dates:** the file's creation time equals the stored date taken. Flickr's date taken is the same moment in local time: exactly 4 hours earlier for every `.MOV` (one by 4 hours and 1 second), and equal for the `.MP4` files. Among 516 other videos within 26 hours, 6 (about 1 %) also fit a whole-quarter-hour difference of up to 2 seconds. Today's rule leaves about 21 candidates for an iPhone video on a busy day.
- **Duration** is in the file (0.21 s to 199 s) but Flickr gives none, and `flickr.photos.getInfo` is not allowed (safety rule 1). It can't be compared.
- **Flickr's preview of a video** (`url_q`, 150 px square) is **the video's first frame.** It comes from `flickr.people.getPhotos` with the extra `url_q` (allowed; 1 call per item, narrowed by upload time). The catalog's `server` of `0` for videos is not usable for the address; the extra returns the real one.
- **Frame comparison, 3 previews against 5 videos** (centre square, 16 by 16 grey, mean difference): the same video scored 1.4, 9.3 and 11.7; the 12 different pairs scored 47.6 or more. The look-alike group `IMG_9241` to `IMG_9246` was not compared against each other (no previews fetched), so the limit is not sized (CLAUDE.md, *Size a limit from real data*).

### 2. Required ffmpeg (the user chose *required*, 20 Dec 2026)

- **Setup gets a step, "Video support",** that must pass before uploads start, like the other required steps. Each computer downloads its own copy once. The Setup step list, its numbers and the mockup change together.
- **At start-up** the app checks that ffmpeg is there and runs. If not, uploads wait and the dashboard says why, with a button to download again.
- **A failed download** (offline, blocked, a changed link) leaves uploads paused until it works. This is the cost of *required*.
- **The download (decision #267):** one pinned build from one named place; its checksum is in the code and is checked before the file is used; an **LGPL** build, not GPL; the licence text beside it, as fonts have. Windows only for version 1 (decision #191). A new version is a code change in a release, never an automatic download. It goes in FlickrSync's own data folder, never the code folder and never Google Drive.
  - **The pin:** BtbN FFmpeg-Builds, release `autobuild-2026-11-30-12-45` (a month-end build; BtbN keeps those for about two years and removes the daily ones after about two weeks), file `ffmpeg-n8.1.3-1018-g945159fc5b-win64-lgpl-8.1.zip`, 171,076,505 bytes, SHA-256 `a38f0e8a61686838186ac51e7b81afe3e23a5950b5e9346b38114689da8e02bc` (the digest GitHub publishes for that file; the build step downloads it once and checks it matches before the pin goes into code). If that release is ever removed, the step fails until a release changes the pin; the cost is accepted (user's choice).
  - **What is kept:** `ffmpeg.exe` only (about 134 MB) and `LICENSE.txt`, in `<data>/ffmpeg/`; the zip is removed once checked (*Storage*).
  - **Playable copies need no GPL encoder.** This build has no libx264 (that is what LGPL means), but it has `libopenh264`, so the copy is H.264 made with `libopenh264`. Seen by reading the build's own configuration text, not by running it; the build step checks it by running it once (the user allows that run).
- **Safety rule 7 changes when this is built** (and only then; confirmed by the user 20 Dec, decision #268). Two fixed buttons, neither takes input: *"Install for me" can only create FlickrSync's venv in its data folder and install `pillow` and `pillow-heif` into it. "Download ffmpeg" can only download the one pinned ffmpeg build (one fixed address and size, SHA-256 checked before use; a mismatch deletes the file and nothing from it is run) into `<data>/ffmpeg/`. ffmpeg is run only with paths read from the database, never writes next to a photo or video, has a time limit and no network. Nothing else is installed or run, and no download comes from anywhere else.* (GitHub may redirect the one address to its own file host; the SHA-256 check decides whether the file is used.) **Build details (review, 20 Dec):** needs about 325 MB free and refuses to start without it; unpacks into `<data>/ffmpeg/new/` and runs `ffmpeg -version` there, and only a build that ran and is the pinned one is moved into place (a failed run leaves an earlier good copy alone); the zip and staging files are removed after every run, and left-overs from a killed process are overwritten or removed by the next run. `CLAUDE.md`, `02-safety-guarantees.md` and its test (`tests/test_setuptab.py`, plus a new one for the download button) change in the same commit as the download.
- **ffmpeg only reads originals.** It is never given a path from outside the database, never writes next to a photo or video (rule 4), and runs with a time limit and no network.

### 3. The matching rule

- **Date:** for a video, Flickr's date taken must differ from the file's by a whole multiple of 15 minutes, within 2 seconds, and by no more than 26 hours (time zones, daylight saving). This replaces "within 26 hours" alone.
- **Keep** the name and compatible-dimensions tests and "exactly one candidate".
- **A video that still has several candidates** is compared by its first frame against each candidate's preview (fetched with `url_q`, held in memory, never saved; same rules as the photo comparison: at most 100 comparisons, 20 MB, one at a time, paced). Exactly one candidate under the limit, and every other candidate clearly above it, counts as a match and is skipped. Anything else stays in Review, ranked by score.
- **The limit** (and the gap to "clearly above") is set from the whole library, not from 3 samples: the first build step measures all 34 videos and every same-day candidate pair, and the recommended value covers every same-video score found with a buffer (CLAUDE.md rule).
- **Rule 8 holds:** an uncertain video match is never uploaded on its own; it goes to Review or is skipped under the *skip* setting.
- **No new column or table** (decision #267): the preview address is fetched on demand and held in memory (`06-database-design-and-footprint.md`).

### 4. The video viewer (Review)

- **A play control** on each Review card whose local file is a video, using the browser's own `<video>` element. The dashboard's security rules stay: 127.0.0.1 only, Host check, custom header.
- **The server** streams the file read only, with range requests so seeking works. It takes a **file ID, never a path**, and only for a file that is in Review.
- **A video the browser can't play** (HEVC without the Windows extension) is converted by ffmpeg (`libopenh264`) to an H.264 copy in `<data>/tmp/video-view/`: one copy at a time (a new one replaces it), at most **1 GB** (the limit is checked against the biggest video in the user's folders by the measuring step), removed when the player closes, after 1 hour, and at start-up. If the conversion fails, the card says so and offers **Open in File Explorer**.
- **The Flickr side:** the preview image (`url_q`) and a link to the item on Flickr, as for photos.
- **Drawn in the mockup (20 Dec 2026, not approved yet):** Setup step 3 *Video support* (later steps renumbered, 12 in all) on both Setup screens: not installed on *First computer*, a failed download on *Adding another computer*; three video cards on Review: playing, making a playable copy, and a copy that failed.
- **The video player (a new component, for `DESIGN.md` once approved):** Review only. The browser's own `<video>` with its own controls, inside the local file's row, below its text: at most 480 wide and 480 high, keeping the video's shape, radius 8, `--soft` behind it while it loads, a 12 `--mute2` note under it, and a **Restart** button (the existing secondary button, decisions #263, #264) in a row of two buttons, **Play** and **Restart**, at the bottom of the player window (decisions #263, #264, #265). Before it is opened the window shows the first frame, with the same two buttons. **Close player** stays at the top right of the row, so the position never changes: greyed out (the existing disabled look) before the player is opened, and **Cancel** while a copy is being made. Restart opens the player if needed, jumps to 0:00 and plays, without converting again, so it also works on a temporary HEVC copy. The two buttons are not shown while a copy is being made or after a failure. The first frame is a plain picture, with no play mark on it. There is no retry button: a conversion that stopped with an error stops the same way again (ffmpeg reads the same file), and the error already offers **Open in File Explorer**. While a copy is being made it is replaced by a Progress bar and a note; if it can't be played, by an error Notice. No new colour. `DESIGN.md` is at its size limit, so adding it needs a split first.
- **Mockup first:** the Review card and the Setup step in `docs/mockup/`, built from existing components in `DESIGN.md` (no one-off colours, sizes or shadows), then `DESIGN.md` if a new component is needed, then the app.

### 5. Tests

- A fake ffmpeg (no download, no decoding) for the Setup step, the download and checksum (a wrong checksum refuses the file), the frame code and the conversion.
- The date rule with the measured offsets (4 h, 4 h and 1 s, 0), a whole-offset near miss, and a non-multiple.
- A test that a path can't be sent to the viewer, that it can't write, and that a video not in Review is refused.
- A test that uploads wait when ffmpeg is missing, and that they start when it is there.
- The safety allowlist test and the size-budget tests keep passing; the allowlist is unchanged (`flickr.people.getPhotos` only gets one more extra).

### 6. Order of work

1. Measure all 34 videos and every same-day pair (read only, needs ffmpeg run once); size the limit. *(Waiting for ffmpeg: a first run was refused by the permission check on 20 Dec.)*
2. Mockup (Setup step and Review card): done and committed.
3. Plan edits to `03`, `06`, `09`, `16`, `18` and `21`: done 20 Dec (decision #267). Rule 7 in `CLAUDE.md` and `02`: with the download.
4. Build and review, in this order: **the date rule (done, tested)**; the download and Setup step (with rule 7); the frame comparison; the viewer.
5. Check on the real library with the K: drive connected.

### 7. Before release (code review of 23 Dec 2026; the code is on `video-support`, #271)

- **Photos must upload without ffmpeg** (`tests/test_e2e.py`); step 3 as a required step pauses everything. Say what happens off Windows, where there is no download.
- **Wrong card for errors:** `ui/setup.js` still passes the old numbers for **Save key**, connect, **Finish connecting** and **Run final check**; take the number from the step.
- **Old step numbers** in messages (`setupflickr.py`, `drivecheck.py`, `__main__.py`, `ui/settings.js`), `plan/09` (also lists ffmpeg under *Not needed*), `plan/21`, `mockup/STATES.md`, `tools/realcheck_flickr.py`, and, with the user's yes, two steps files.
- **While downloading:** step 3 doesn't show as running; a failure shows *Needs action*, not the mockup's **Download failed**; the page redraws every second (the caret can jump in the secret box) and other progress stops refreshing.
- **Tests:** `Facts.ffmpeg` defaults to `ready` (make it `missing`); add a started computer pausing and resuming.
- **Already so before:** nothing calls `health_check`.
