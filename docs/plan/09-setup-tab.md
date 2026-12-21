## Setup tab

**Version 1 is Windows only:** macOS and Linux are for a later version (decision #191).

A dashboard tab that walks through first-run setup on each computer. Every step is checked by the app itself, and each shows Done / Needs action / In progress / Optional / Not run yet.

**When checks run.** Only when needed: while the Setup tab is open, when you click a check button, and when something fails (an upload error, a missing folder). Nothing in Setup runs in the background. Once setup is complete, a quick **health check** runs at start-up and once a day: Python version, HEIC support importable (without loading it), the `FlickrSync` folder present and writable. A failure reopens the relevant step.

The header shows "Setup not finished". **Scan now** stays enabled, since scanning and matching run before uploads start (decision #203). The tab itself doesn't show the *Setup isn't finished* banner: its steps say which. Uploads then wait for **Start upload now** (step 12, decision #143).

**Two paths.** At the top of the tab you choose **First computer** or **Adding another computer**.
- After step 4, FlickrSync double-checks: if other computers' heartbeats are already in the shared folder, it switches to *Adding another computer* and says so. If none are, a user who chose *Adding another computer* stays on it (Drive may not have brought the files over yet) and the test warns; otherwise it is *First computer* (decision #137).
- Both paths use the same step order. Google Drive comes early so the app knows which situation it's in.

| # | Step | First computer | Adding another computer | Required |
|---|---|---|---|---|
| 1 | Python | Shows the version and location found; Python 3.14+ is required. Includes install instructions for reference (see *Getting Python*). A second line, **Folder picker**, shows whether the Browse buttons' folder window is available (`tkinter` imports and, on Linux, a screen is set). If not, it says folders can't be chosen yet and gives the fix, `sudo apt install python3-tk` on Ubuntu/Debian, with a copy button and **Check again**; on Linux with no screen it says that instead, with no fix to run (the Folders tab's note does the same, decision #129). It never stops anything already running | Same | Yes for Python; the folder picker is needed only to add or change a folder (Ubuntu/Debian) |
| 2 | HEIC support | "Install for me" (below) | Same | No: HEIC files wait under Problems without it |
| 3 | Video support | **Download ffmpeg** (below): one pinned build, about 170 MB, once per computer | Same | Yes: uploads wait without it (decision #267) |
| 4 | Google Drive folders | Install Google Drive for desktop and sign in. **Choose a location** in Google Drive; **Create folders** makes `FlickrSync` and its subfolders there. Set `FlickrSync/shared` to available offline and tick the box saying so. Then **Test access**; the cross-computer check is skipped | Sign in with the **same Google account**, **choose the same location** (the existing `FlickrSync` folder is found and reused), set `shared` to available offline and tick the box, **Test access**, including the cross-computer echo (below) | Yes |
| 5 | Flickr API key | **Create** the app: link to Flickr's *Create an App* → non-commercial key, named FlickrSync; paste the key and secret | **Copy** the key and secret from Flickr's "your apps" page. Warns if the key doesn't match the other computers' | Yes |
| 6 | Connect Flickr account | `flickr.test.login` succeeds with upload-only access | Same | Yes |
| 7 | Name this computer | Set the name | Set it; must be unique among the heartbeats | Yes |
| 8 | Flickr library | **Read the whole library** from Flickr (~15 minutes, ~450 API calls), with progress. You can carry on with later steps meanwhile | By itself: the newest library list in the shared folder, or a full read from Flickr if there is none. On a rebuilt computer, also "Restore this computer from a backup" | Yes |
| 9 | Choose folders | Add folders on the Folders tab (Watch or Upload once) | Review the **known drives from your other computers**, then add any others | Yes: at least one folder |
| 10 | Start at login | Per-system switch (see *Running in the background*) | Same | No |
| 11 | Final check | The dry run below. A note says there is nothing to prepare for your next computer | The dry run below | No (recommended) |
| 12 | Start uploading | **Start upload now** (below) | Same | Yes, once |

**Step 12: Start uploading** (button **Start upload now**; decision #143).
- The button is disabled until every other required step passes, and the step says to finish them first. Step 11 stays optional.
- **Until it is pressed nothing is uploaded,** including upload requests from other apps. Scanning and duplicate matching run as usual, so Review and Skipped can be checked first. When only the press is left, the status bar says *Ready: press Start upload now on Setup*.
- **Pressed once per computer.** The time is saved on this computer, so restarts, updates and start at login don't ask again. A required step that fails later pauses uploads, which resume by themselves once it passes. A computer set up from a new-computer package needs its own press.
- **A computer that has already uploaded something counts as started,** so an update doesn't stop it.
- Once started, the step shows Done with the date and time (no date for a computer counted as started) and no button. The POST takes no input and is refused while a required step fails.
- *Before uploads can start* has a line for it, and progress counts 12 steps.

**What you need** (a panel beside the steps on both paths):
- **Install yourself:**
  - Python 3.14 or newer
  - Google Drive for desktop
  - A web browser
  - On Ubuntu/Debian only, the `python3-venv` package, and `python3-tk`, which gives the **Browse** buttons (Folders tab, Google Drive location) their folder window. There is no path text box anywhere, so without it no folder can be added or changed until it is installed; uploads from folders already added keep running. Windows and macOS need nothing extra (the usual Python installers include it)
- **Installed by Setup:** Video support (one pinned ffmpeg build, step 3) and HEIC support (`pillow`, `pillow-heif`). The HEIC library is bundled with `pillow-heif` on Windows, macOS and Linux (x86-64 and ARM64), so nothing else is needed for it.
- **Accounts:** the same Flickr account and the same Google account on every computer.
- **Changing the account (step 6, decision #214):** once connected it has **Disconnect** (asks first) and says when another computer is on a different account. A refused account shows red numbered steps when other computers settle which one it is, or amber with two choices (keep, or forget the library list) when only the list is in the way. Flickr approves whichever account the browser is signed in to, so the card says to sign out on flickr.com first.
- **Git:** required to install and update with `git clone` / `git pull`. Downloading the repository as a zip instead needs no Git.
- **Not needed:** ffmpeg, ExifTool, compilers, separate HEIC libraries.

**Getting Python** (shown by the start-up file when Python is missing, and in step 1 for reference):
- **Windows:** in PowerShell, `winget install Python.Python.3.14`. Or download the installer from python.org and tick **"Add python.exe to PATH"**.
- **macOS:** the installer from python.org, or `brew install python` with Homebrew.
- **Linux:** usually already installed. On Ubuntu/Debian, `sudo apt install python3 python3-venv python3-tk` (`python3-tk` is only for the Browse buttons, but they are the only way to choose a folder).
- The Setup tab itself needs Python to open, so the **start-up file** is what helps on a computer without it:
  - `Start FlickrSync.cmd` on Windows, `Start FlickrSync.command` on macOS, `start-flickrsync.sh` on Linux.
  - It checks for Python 3.14+ before starting anything. **If FlickrSync's own environment exists, it uses that Python directly** and skips searching for a system Python, so normal starts (including at login) are quick.
  - If Python is missing or too old, it prints the steps above and waits. On Windows it offers to run the winget command, but only after you type **y**.
  - Once Python is there, it starts FlickrSync and opens the dashboard.

**Step 3: Video support** (button **Download ffmpeg**; decision #267, `23-video-support.md`).
- **What it does, in order:** downloads the one pinned build (address, size and SHA-256 are in `flickrsync/ffmpegsetup.py`, nowhere else) into a temporary name in `<data>/ffmpeg/`; checks its size and SHA-256 (a mismatch deletes it and says so; nothing from it is run); unpacks **only `bin/ffmpeg.exe`** and the licence text (`LICENSE.txt`); removes the zip; runs `ffmpeg -version` once and checks the build is the pinned one. The step is Done when that passes.
- **The button takes no input.** It cannot download anything else, and the data folder is the only place written. No Google Drive.
- **Progress** is a bar with MB so far; a failure (offline, blocked, address gone, wrong checksum, disk full, `ffmpeg.exe` won't run) says which, with the button to try again.
- **At every start** the app checks the file is there and its size is the pinned one (not its checksum, which would read 134 MB each time); if not, the step reopens and uploads wait with the reason on the dashboard. Scanning and matching carry on.
- **On the second computer** the step is its own: each computer downloads its own copy, and nothing about it is shared.

**Step 2: "Install for me".**
- **FlickrSync's own Python environment.** HEIC support is installed into a private environment (a venv) inside FlickrSync's data folder, never system-wide.
  - This works the same on every system. It's also needed on recent Ubuntu/Debian, where pip refuses installs outside a virtual environment (even `--user`).
  - Nothing else on the computer is affected.
- **The button does exactly two fixed things:**
  1. Create the environment if it doesn't exist: `<python> -m venv <data folder>/venv`.
  2. Install the two packages into it: `<venv python> -m pip install --no-cache-dir pillow pillow-heif`.

  It streams the output into the page and re-checks when it finishes.
- **No input is accepted.** The button sends no package names or arguments, and the server ignores anything in the request body. It's a POST, so the dashboard's localhost-only and custom-header protections apply.
- **Starting from the environment.** Once the environment exists, the start-up files and the start-at-login entry run FlickrSync with the environment's Python, and so does **Restart** once the packages are in it and load (decision #159; otherwise it keeps the Python running now). The app itself still needs only the standard library.
- **Manual fallback:** `py run.py --install-heic` (`python3 run.py --install-heic` on macOS/Linux) does the same two steps from a terminal.
- **Check again** re-runs the import check.
- **If it fails** (no network, `python3-venv` missing on Ubuntu/Debian), the output is shown with the fix and the manual command.

**Step 4: Google Drive test** (button **Test access**; results are kept with a timestamp). The step asks for one **Google Drive location**. On the first computer, **Create folders** makes `FlickrSync` with `shared`, `backups`, `export` and `drive-index` inside it; on other computers the existing `FlickrSync` folder is found there.
- **Buttons,** in the order used: **Browse…**, the chosen path, **Create folders** (first computer only), **Test access** (decision #136).
- **Location rules** (decision #132): without **Create folders**, a `FlickrSync` folder must already be there, so a later computer never makes a second one; choosing the `FlickrSync` folder itself uses its parent.
- **From a terminal** (decisions #130, #174), while FlickrSync is closed: `python3 run.py --drive-location PATH [--create]`. The same rules; without `--create` the `FlickrSync` folder must be there, and `--create` is refused on *Adding another computer* (decision #175). The tick box and **Test access** stay on this tab.
- **A location holding FlickrSync's own data folder is refused,** here and on Settings (decision #174).
- **The offline box can be ticked as soon as a folder is chosen:** ticking saves the location first, by the same rules as **Test access**.
- **A result belongs to one location and path:** changing either, or the tick box, drops it. After a test, other computers' heartbeats settle the path.
- **A refusal shows in the card of the step whose button was pressed** (decision #133), on every step.
- **Linux:** its own instructions and tick box wording (*The shared folder is kept on this computer*).
- **Changing a saved location is confirmed first,** as on Settings. The folder list says `shared` *should be* available offline until that is confirmed. A shared folder that appears after start-up is used from the next **Test access**, and a write error says why (decision #137).

1. **Google Drive for desktop is running and signed in.** Detected from its running process and the mounted drive (on Windows a drive labelled `Google Drive…`, or the account's address followed by ` - Google Drive`, cut at 32 characters, that holds a `My Drive` folder; two signed-in accounts give two places to choose from; the label holds the address, so it is shown only on this computer's Setup page and never stored or shared. On macOS the CloudStorage/Google Drive folder).
2. **FlickrSync folder found** (or created) at the chosen location, with its subfolders. A missing subfolder is created.
3. **Offline settings** (decision #99; titled so by #135). `shared` must be available offline, and `backups`, `export` and `drive-index` online-only. **macOS:** the file-provider status is checked; `shared` online-only blocks, an online-only folder set to offline is a warning. **Windows and Linux:** nothing can be read, so this check fails until the user ticks *I set shared to Available offline* (remembered with the time and the Google Drive location in `setup.json`; a different location asks again), and it then passes with a reminder to set the other three to Online only. The box is required, so step 4 can't be marked done without it.
4. **Can write and remove a file.** Writes one small test file with a random token in each folder, reads it back, then deletes it. These are the only files the test creates. The card says so: *The test writes one small file in each folder and deletes it afterwards. Your other files are never touched.*
5. **Other computers found:** heartbeats of other computers, with their age. None is a warning on *Adding another computer*.
6. **Seen by another computer** (*Adding another computer* only). This proves sync really works. The test token is also written into this computer's heartbeat. Every other running FlickrSync records in its own heartbeat which tokens it has seen, and when that echo comes back here the check passes.
   - **Judged** (decision #166): it waits up to 10 minutes. Then it fails only if another computer is running (heartbeat under 10 minutes old) and hasn't seen this one; with none running it warns. It is judged as of the last time the other computers were read, so a computer that slept or lost Drive keeps waiting. A pass or a warning is final; after a failure only the answer (which still passes it) or a new test changes it (decision #169). Forgotten computers don't count. Closing FlickrSync during the wait means pressing **Test access** again, and so does any new press (uploads wait while it does).
   - **Leaves no trace.** A token is written only while this computer is in Setup and expires after an hour, and echoes are dropped with it, so heartbeats never collect old tokens. Other computers look for tokens only while some heartbeat says it's in Setup.
7. **Same Flickr account.** The other heartbeats report the same Flickr account ID. If any of them is on another account the check fails and uploads pause with a message naming the computer (decision #154). A computer that was forgotten, or not seen for 30 days, isn't compared; the same rule applies when connecting (decision #151).

**Switching accounts** (**Forget library list**, decision #141): any running library read stops, the list is dropped, **Start upload now** has to be pressed again, and an interrupted upload becomes a Problem (decision #151). While a file is still being sent it is refused: "An upload is still being sent. Wait for it to finish, then try again." (decision #155).

**Step 8 on another computer** (decisions #166, #167).
- **Nothing to choose first.** Once the account is connected, FlickrSync takes the newest library list in the shared folder, or reads Flickr if there is none. When done, the step says how many items and where they came from.
- **No package import here** (decision #167): the list is almost always in the shared folder already. A new-computer package is imported with `run.py --import` (*Regular sharing between computers*).
- **Nothing to pick over:** a line says *Settings and Review decisions come from your other computers and stay the same on all of them.*
- **Restore this computer from a backup:** see *Backups and recovery*.

**Step 11: Final check** (button **Run final check**; uploads nothing):
- Safety allowlist self-test (the same check the build test runs)
- Flickr login and API budget status
- The Flickr image server is reachable: one HEAD request on a catalog item
- Shared folder: re-runs checks 1–5 of the Google Drive test
- Free memory for HEIC conversion (at least 200 MB available)
- A dry-run match: picks a few local files, runs the full matching and claim logic without writing claims or uploading, and shows what would happen to each. Five files at most, with a line above them saying so (decision #158): **A sample of 5 of 1,240 files waiting.** See the Folders, Review and Skipped tabs for the rest. With five or fewer waiting: **All 3 files waiting.** (or **The only file waiting.**); with none: **A sample of 5 files already handled.** and the same pointer
- **First computer only:** a note says that when you add your next computer there is nothing to prepare: it takes your library list from the shared folder by itself.

