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
| Verified (photo) | A candidate's original file size on the image server (HEAD request, read-only, not an API call) equals the local size (not for a name-only match with a different date, see 7) | Skip |
| HEIC | Date taken + dimensions with exactly one candidate (HEIC counts as JPG, because Flickr's copy of an iPhone upload is a converted JPEG) | Skip |
| Video | Filename + date within ±26 h (handles time zones) + compatible dimensions, with exactly one candidate | Skip |
| Deleted on Flickr | Matches a **tombstone**: an item that was on Flickr and has since been deleted (see *Your other photo apps*), by the same rules as above | Skip, never re-uploaded unless you choose **Upload again** |
| Uncertain | Similar candidates but no confirmation (bursts, edited copies, several candidates), including uncertain tombstone matches. Name-only matches with a different date follow 7 | Review tab, or skipped as **Possible match on Flickr** with the *skip* setting |
| None | No candidate | Upload (after the claim step below) |

**4. Local copies.** The same content in two folders or drives is caught by SHA-1 before upload. A HEIC and its exported JPG twin match each other through date + dimensions, including a twin that has already uploaded but isn't in the library list yet.

**Match aliases.** When a re-read or refresh finds that an item's date taken or title changed on Flickr (for example, an organizer app fixed a date), the catalog keeps the **first values it saw** as aliases, and matching tries both. Fixing a date or title on Flickr therefore never makes FlickrSync think the local file is new. **Aliases survive deletion:** a tombstone is also found by its item's earlier dates and titles, so a photo that was edited and then deleted is still "Deleted on Flickr", not uploaded again.

**5. New uploads** carry two hidden tags, applied only to new items: `flickrsync:sha1=<fingerprint>` and `flickrsync:by=<computer ID>` (the random six-character ID, never the computer's name; decision #225. Uploads made before it carry the name, and both checks that read the tag accept either). A file from an **Upload once** folder that has **tags** (set on the Folders tab, decision #112) also carries those tags; there is no general tag setting.

**6. Remembered matches (decision #211).** A match by the strong, HEIC, video or size rule never gave the file a fingerprint, so a moved or copied file had to be matched again, and the other computer had to do the same work.
- **What happens:** once a file has been matched certain and the first scan has finished (nothing waits to be checked and every folder has been scanned), a low-priority background job (`match-hash`, `Uploader.hash_matches`) reads it once, takes the SHA-1 of its bytes (the same fingerprint an upload gets) and keeps it on its `files` row (`sha1`, an existing column). It then writes one `match` line to this computer's ledger with the fingerprint, the Flickr ID and the rule used. The line format is the one in `docs/FOR-OTHER-APPS.md`; nothing in the format changes.
- **Effect:** the same bytes in another folder or drive, or under another name, are skipped as an exact match, and other computers skip them as *Another computer* with no size lookup.
- **Limits:** one file at a time, paused while uploads or scans need the disk, and stopped by Pause. Files over 200 MB, and files on an external drive that is not to be read now, are not hashed and keep matching by the rules. A second copy of the same bytes writes no second line. Only skipped files with no fingerprint yet are taken, so one already hashed for another reason (for example in Review) writes none. A changed file loses its fingerprint and its match, as today. The job remembers where it stopped and starts again from the first row after the last one, so rows skipped every time can't starve the rest; it writes its queued lines at the end of each run. A match by the *size* rule is passed on like the others: it is the certainty that already skips the file here, and it can only save an upload on another computer.
- **Size:** no new table, column or file. A line is about 250 bytes, so a first run over ~150k matched files adds up to ~37 MB of text (measured: 256 bytes a line) to the ledger months (compressed after 3 months, see *Storage*), written in batches over days. `test_shared` measures it.
- **Safety:** reads local files and writes only FlickrSync's own ledger. No Flickr call, no tag, no change to any file. It can only turn an upload into a skip (rule 11 is untouched).

**7. Name-only matches with a different date (decision #220).** Camera file names repeat over the years (`IMG_0042`) and many photos share a pixel size, so those two alone say little.
- **Which candidates:** a photo matched only by file name and pixel size, where your file and the candidate both have a known date taken and every known date of the candidate (aliases included) is more than **48 hours** from yours. Videos and candidates with the same date taken don't change.
- **A date is unknown** if it is missing, is not exact on Flickr, or is within **14 hours** of the candidate's own upload time (Flickr fills in the upload time when a photo has no date; 14 hours covers any time zone). Unknown keeps the candidate in Review.
- **File size decides:** equal to yours → **Review** (never skipped on size alone). Different, or Flickr answers with no size → the candidate is **ruled out**, and the file uploads if nothing else matches. A size check that fails (network, HTTP 429) makes the file wait, at the first check and just before the upload (the claim is let go and the file tried again after 30 minutes; 3 failures in one pass stop claiming for 5 minutes). A size that could not be asked (not connected, no original address, original not found) or was not asked (the local API's lookup) stays uncertain.
- **At most 6 size checks** per file, candidates with the same date first, then name-only ones closest in date. A name-only candidate beyond them is ruled out by its date alone.
- **Deleted items don't follow this rule.** They are matched as before (equal size: **Deleted on Flickr**; otherwise Review), because the library list keeps no upload time for them, so a made-up date can't be told from a real one.
- **Once, after the update:** files waiting in Review are checked again. Files already skipped stay skipped. A file on an unplugged drive leaves Review until the drive is back and it has been checked.
- **The accepted risk:** a photo that is on Flickr under a date more than 48 hours from your file's, with a different or unreported size, is uploaded a second time. FlickrSync can't remove it.

**8. What Review says about each candidate.** A line per candidate: **Same:** and **Different:** (file name, date taken, pixel size, file size), then, where it applies, *File size couldn't be compared*, *IMG_8930 has no date taken* (the file's own name) or *Flickr's date is just its upload time*. The card's top sentence is a count: *3 photos on Flickr could be this one.* The row for the local file is headed by its file name without the extension, as Flickr shows titles, not **Your file**. The card's own heading keeps the extension.

**9. Why a file was decided (decision #227).** For a file that goes to Review, is skipped by the size rule or as a possible match, or is uploaded although a similar item was ruled out, the matcher writes a `match_notes` row and a log line: the rule, the nearest candidate, the candidate's dimensions, date and size, where the size came from (remembered, looked up, Flickr gave none, unknown) and how many candidates the size ruled out. The size lookup logs its own line (status, size, content type). Written wherever `_decide` returns, including the check just before an upload. Tests: a fake image server that returns a small copy is logged as such; no address or secret reaches the log; the row exists for each of the three cases and for none of the clear matches; a row goes with its file and the oldest go at 50,000.
