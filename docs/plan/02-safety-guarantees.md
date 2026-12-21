## Safety guarantees (enforced in code)

1. **Allowlist.** The Flickr client can call only:
   - `flickr.test.login`
   - `flickr.people.getPhotos` (read-only)
   - the upload endpoint (creates new items)

   Everything else is refused before a request is sent, and there is no setting to change this.
2. **Permissions.** The app asks Flickr for **write** permission only, never **delete**. Write is the minimum Flickr allows for uploading.
3. **No replace.** There is no code for Flickr's replace endpoint, which overwrites an existing photo's file.
4. **Local files are read-only.** Photo and video files are opened read-only. The app writes only to:
   - its own data folder (databases, logs, backups)
   - its own files in the shared coordination folder and in its own subfolder of the backup folder
   - its start-at-login entry, when you turn that on
5. **Safety test.** A test fails the build if any Flickr method outside the allowlist appears anywhere in FlickrSync's code **or in the shared `flickrcommon` and `cedarwoodcommon` packages**. Neither contains any Flickr method names: each app passes its own allowlist to the shared client, which refuses everything else and has no default.
6. **API budget.** All computers together stay under 2,500 calls per hour (Flickr allows 3,600 per key), split dynamically (see *API budget sharing*). Every computer backs off immediately on HTTP 429.
7. **Installs are fixed.** The Setup tab has two buttons and neither takes input from the page (decision #268). "Install for me" can only create FlickrSync's own Python environment and install `pillow` and `pillow-heif` into it (below). "Download ffmpeg" can only download the one pinned ffmpeg build (address, size and SHA-256 are constants in `flickrsync/ffmpegsetup.py`; a mismatch deletes the file and nothing from it is run) into `<data>/ffmpeg/`; GitHub may redirect the address to its own file host, and the checksum decides. ffmpeg runs only with paths read from the database, never writes next to a photo or video, has a time limit and no network. Nothing else can be installed or run through either button, and nothing outside FlickrSync's data folder is changed.
8. **Other apps can only reduce uploads.** Files from other apps (`CedarwoodApps/` and `CedarwoodApps-local/`) are read-only input that can only stop a file being uploaded (tombstones, aliases, local deletions) or save work (moves, fingerprints that must still match size and time). They can never cause an upload, a Flickr call or a change to any file. FlickrSync never writes outside its own folders.
9. **Upload requests only from apps you paired.** The local API is the only way another app can cause an upload: only from an app you approved with the **upload** permission, only for files you picked in it, and only through FlickrSync's normal checks. No API call can delete, edit, change settings or reach Flickr in any other way.

