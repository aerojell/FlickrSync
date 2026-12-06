## Duplicate detection

**1. Catalog.** The app reads the list of everything on the account through `flickr.people.getPhotos`, 500 items per page, with these extras: date taken, upload date, original dimensions, original format, media, machine tags, original URL.
- It pages in upload-date windows so very large accounts are read completely.
- After the first read, it fetches only new items. A full re-read runs weekly so deletions on Flickr are noticed.
- No matching happens until the first read finishes, or until a snapshot from the shared folder is loaded.

**2. Local fingerprint.** The app reads file headers only, using plain Python:
- JPEG/TIFF EXIF date taken and dimensions
- PNG/GIF dimensions
- HEIC dimensions and EXIF date (from the ISO-BMFF boxes)
- MP4/MOV creation time and dimensions

**3. Matching rules.**

| Result | Rule | Action |
|---|---|---|
| Exact | SHA-1 matches the hidden `flickrsync:sha1=` tag on an item this app uploaded (from any computer) | Skip |
| Another computer | Any other computer's ledger shows this fingerprint uploaded or claimed | Skip (or wait, if only claimed) |
| Strong (photo) | Date taken to the second + dimensions (either orientation) + format + filename, with exactly one candidate | Skip |
| Verified (photo) | A candidate's original file size on the image server (HEAD request, read-only, not an API call) equals the local size | Skip |
| HEIC | Date taken + dimensions with exactly one candidate (HEIC counts as JPG, because Flickr's copy of an iPhone upload is a converted JPEG) | Skip |
| Video | Filename + date within ±26 h (handles time zones) + compatible dimensions, with exactly one candidate | Skip |
| Deleted on Flickr | Matches a **tombstone**: an item that was on Flickr and has since been deleted (see *Your other photo apps*), by the same rules as above | Skip, never re-uploaded unless you choose **Upload again** |
| Uncertain | Similar candidates but no confirmation (bursts, edited copies, several candidates), including uncertain tombstone matches | Review tab, or skipped as **Possible match on Flickr** with the *skip* setting |
| None | No candidate | Upload (after the claim step below) |

**4. Local copies.** The same content in two folders or drives is caught by SHA-1 before upload. A HEIC and its exported JPG twin match each other through date + dimensions, including a twin that has already uploaded but isn't in the library list yet.

**Match aliases.** When a re-read or refresh finds that an item's date taken or title changed on Flickr (for example, an organizer app fixed a date), the catalog keeps the **first values it saw** as aliases, and matching tries both. Fixing a date or title on Flickr therefore never makes FlickrSync think the local file is new. **Aliases survive deletion:** a tombstone is also found by its item's earlier dates and titles, so a photo that was edited and then deleted is still "Deleted on Flickr", not uploaded again.

**5. New uploads** carry two hidden tags, applied only to new items: `flickrsync:sha1=<fingerprint>` and `flickrsync:by=<computer name>`. A file from an **Upload once** folder that has **tags** (set on the Folders tab, decision #112) also carries those tags; there is no general tag setting.

