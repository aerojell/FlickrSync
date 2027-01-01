## Installing and updating

**Version 1 is Windows only:** macOS and Linux are for a later version (decision #191).

**Install (once per computer).**
1. `git clone <your repository address> Cedarwood`, e.g. into `Documents`. Without git, a zip of the repository unpacked to the same place works too.
2. Double-click the start-up file. It checks for Python 3.14+, uses FlickrSync's own Python environment if Setup step 2 has created one (the start-up file never creates it), starts FlickrSync and opens the dashboard.

The one folder holds every app and the shared packages (`cedarwoodcommon`, `flickrcommon`, `flickrsync`, `organizer`, `localphotoapp`), so they're always at matching versions.

**Code and data are kept apart.** The code lives in the cloned folder. Settings, databases, backups and logs live in the per-user data folder (`%APPDATA%\FlickrSync`, `~/Library/Application Support/FlickrSync`, `~/.config/flickrsync`). Updating or deleting the code folder never touches the data.

**Released code only:** `main` is what users update from, so its code is always a released version; unreleased work is on a branch (decision #271).

**Update.**
1. Pause uploads (or close FlickrSync).
2. `git pull` in the folder (or unpack a newer zip over it).
3. Run the start-up file again.
- **Database changes on update:** if a new version changes the database layout, FlickrSync makes a backup first (already in *Backups and recovery*), then migrates. Migrations only move forward. The tests upgrade a sample of every old format (`tests/old_databases/`, decision #301).
- **Going back:** `git checkout <version>` and restart. If the newer version had already migrated the databases, the older version refuses to open them and offers the pre-update backup (**Backups › Restore…**) instead of guessing.
- **The start-up-at-login entry** points at the start-up file in the cloned folder, so it keeps working after `git pull`. Moving the folder makes the entry *out of date*; Settings detects that and offers **Fix**, which rewrites it (see *Running in the background*).

**Versions across computers.**
- **Version number:** a single version for the whole repository (e.g. `1.3.0`). Shown in Settings ("Version 1.3.0") and for each computer on the Computers card. Each heartbeat already carries it. The number is read from the `VERSION` file only; the git commit is not shown (decision #252); **FlickrSync never checks for updates over the network.**
- **Different versions:** a banner says which computer is behind ("LAPTOP runs 1.2.0; this computer runs 1.3.0. Update LAPTOP"). Computers on different versions keep working together as long as they share the same major format version.
- **Format guard:** if a computer sees shared files with a newer **major** format version than it understands (spec *Versions*), it pauses its uploads and says to update, instead of misreading them. Newer minor versions are fine; unknown fields are ignored.
- **The local API** reports its version in `/api/v1/status`, so your other apps can tell you to update FlickrSync too.

**Not now.**
- `pipx install`: little gain over git for a private repository on a few computers.
- A standalone app (PyInstaller) or real installers (MSI, .pkg, .deb): separate builds per system, plus paid code-signing to avoid Windows SmartScreen and macOS Gatekeeper warnings, and antivirus false alarms. Worth it only to share FlickrSync with people who don't have Python. The code/data split means it could be added later without changing the design.

