## Running in the background

**Version 1 is Windows only:** macOS and Linux are for a later version (decision #191).

Turned on from Setup step 10 (the **Turn on** button), from the Startup switch on Settings, or with the command below. Each entry runs the interpreter directly, `<python> <code folder>/run.py --from-login`, with no window: FlickrSync's own Python environment when HEIC support is installed, otherwise the system Python (`pythonw` on Windows). `run.py` lowers its own priority on every system (step 8c). `--uninstall-autostart` removes the entry.

- **It takes effect at the next sign-in or log-in.** Turning it on never starts anything: FlickrSync is already running, so no second copy opens. Turning it off leaves the running app alone. The one exception is a Linux command-line install with no desktop, which starts the service now only if FlickrSync isn't already running (decision #90).
- **Every file we write carries a marker line** with the code folder and interpreter it was made for (`FlickrSync autostart v1 code=… python=…`). A file at our path without the marker is someone else's: it is never overwritten or removed, and Settings says another file is in the way.
- **Out of date.** The entry is *out of date* when the marker's code folder no longer exists, or its interpreter is missing or is no longer the one FlickrSync would use now (for example after HEIC support is installed). Settings and Setup then show **Out of date** with a **Fix** button, which rewrites our own file; nothing else changes.
- **On, from next sign-in.** The status reads "On · from your next sign-in" until FlickrSync has started once from the entry (`--from-login`, recorded in the data folder), then plain "On".
- **Only fixed commands run:** none on Windows or macOS (removing the file is enough; a job already loaded keeps running, so turning it off never stops the app), and on Linux with systemd only `systemctl --user daemon-reload`, `enable` (with `--now` only when asked and FlickrSync isn't running) and `disable` (never `--now`). A failed command is reported plainly; the file stays right and takes effect at the next login.

| System | Command | What it installs | Notes |
|---|---|---|---|
| Windows | `py run.py --install-autostart` | `FlickrSync.vbs` in `%APPDATA%\Microsoft\Windows\Start Menu\Programs\Startup`, starting `pythonw` (no console) at below-normal priority | Also visible and switchable in Task Manager › Startup apps. Log: `%APPDATA%\FlickrSync\flickrsync.log` |
| macOS | `python3 run.py --install-autostart` | LaunchAgent `~/Library/LaunchAgents/com.flickrsync.agent.plist` with `RunAtLoad`, `ProcessType=Background`, low-priority I/O; loaded with `launchctl` | macOS asks once whether Python may access external drives and Pictures; Setup explains where to allow it in Privacy & Security if missed. Log: `~/Library/Application Support/FlickrSync/flickrsync.log` |
| Linux (desktop) | `python3 run.py --install-autostart` | `~/.config/autostart/flickrsync.desktop`, started with `nice 10` | Starts with the desktop session, so USB drives auto-mounted under `/media/<you>` are visible. Log: `~/.config/flickrsync/flickrsync.log` |
| Linux (no desktop) | `python3 run.py --install-autostart --systemd` | systemd **user** service `~/.config/systemd/user/flickrsync.service` (`Nice=10`, `IOSchedulingClass=idle`, `Restart=on-failure`), enabled with `systemctl --user enable` (and started now only when FlickrSync isn't running) | For a home server or headless machine. Setup suggests `loginctl enable-linger` so it runs without anyone logged in. Drives must be mounted by the system (e.g. `/etc/fstab`), since no desktop auto-mounts them |

The Setup tab detects the system it's running on and shows only the **Turn on** button for that one (with a line saying it takes effect at the next sign-in, and no command to copy). It shows the commands, with **Copy command**, only for the other two systems. Settings shows the same wording.

