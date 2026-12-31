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
| Verified (photo) | A size **another photo app recorded** for the original equals the local size (not for a name-only match with a different date, see 7). Flickr's image server is never asked for a size (see 7) | Skip |
| HEIC | Date taken + dimensions with exactly one candidate (HEIC counts as JPG, because Flickr's copy of an iPhone upload is a converted JPEG) | Skip |
| Video | Filename + a date at most 26 h apart and a whole number of quarter-hours (give or take 2 s; time zones) + compatible dimensions, with exactly one candidate (built, decision #267) | Skip. Several candidates: a first-frame comparison, see `23-video-support.md` (not built yet) |
| Deleted on Flickr | Matches a **tombstone**: an item that was on Flickr and has since been deleted (see *Your other photo apps*), by the same rules as above | Skip, never re-uploaded unless you choose **Upload again** |
| Uncertain | Similar candidates but no confirmation (bursts, edited copies, several candidates), including uncertain tombstone matches. Name-only matches with a different date follow 7 | Review tab, or skipped as **Possible match on Flickr** with the *skip* setting |
| None | No candidate | Upload (after the claim step below) |

A lookup takes at most 250 items of each kind of hit (fingerprint, name, date). If it had more and none of those looked at is similar, the file is **Uncertain**, never *None* (decision #295). The Review card then says *Too many photos on Flickr share this name or date to check them all.* (*videos* for a video), the Skipped detail *Too many on Flickr share its name or date to check them all*, and **Same** for all leaves the file for you.

**4. Local copies.** The same content in two folders or drives is caught by SHA-1 before upload. A HEIC and its exported JPG twin match each other through date + dimensions, including a twin that has already uploaded but isn't in the library list yet. If the file it was skipped for is edited, deleted or found to have other content before it is sent, the copy is checked again; if that file was sent and never confirmed, the copy becomes a Problem for the user to decide (decision #279).

**Match aliases.** When a re-read or refresh finds that an item's date taken or title changed on Flickr (for example, an organizer app fixed a date), the catalog keeps the **first values it saw** as aliases, and matching tries both. Fixing a date or title on Flickr therefore never makes FlickrSync think the local file is new. **Aliases survive deletion:** a tombstone is also found by its item's earlier dates and titles, so a photo that was edited and then deleted is still "Deleted on Flickr", not uploaded again.

**5. New uploads** carry two hidden tags, applied only to new items: `flickrsync:sha1=<fingerprint>` and `flickrsync:by=<computer ID>` (the random six-character ID, never the computer's name; decision #225. Uploads made before it carry the name, and both checks that read the tag accept either). A file from an **Upload once** folder that has **tags** (set on the Folders tab, decision #112) also carries those tags; there is no general tag setting.

**6. Remembered matches (decision #211).** A match by the strong, HEIC, video or size rule never gave the file a fingerprint, so a moved or copied file had to be matched again, and the other computer had to do the same work.
- **What happens:** once a file has been matched certain and the first scan has finished (nothing waits to be checked and every folder has been scanned), a low-priority background job (`match-hash`, `Uploader.hash_matches`) reads it once, takes the SHA-1 of its bytes (the same fingerprint an upload gets) and keeps it on its `files` row (`sha1`, an existing column). It then writes one `match` line to this computer's ledger with the fingerprint, the Flickr ID and the rule used. The line format is the one in `docs/FOR-OTHER-APPS.md`; nothing in the format changes.
- **Effect:** the same bytes in another folder or drive, or under another name, are skipped as an exact match, and other computers skip them as *Another computer* with no picture to compare.
- **Limits:** one file at a time, paused while uploads or scans need the disk, and stopped by Pause. Files over 200 MB, and files on an external drive that is not to be read now, are not hashed and keep matching by the rules. A second copy of the same bytes writes no second line. Only skipped files with no fingerprint yet are taken, so one already hashed for another reason (for example in Review) writes none. A changed file loses its fingerprint and its match, as today. The job remembers where it stopped and starts again from the first row after the last one, so rows skipped every time can't starve the rest; it writes its queued lines at the end of each run. A match by the *size* rule is passed on like the others: it is the certainty that already skips the file here, and it can only save an upload on another computer.
- **Size:** no new table, column or file. A line is about 250 bytes, so a first run over ~150k matched files adds up to ~37 MB of text (measured: 256 bytes a line) to the ledger months (compressed after 3 months, see *Storage*), written in batches over days. `test_shared` measures it.
- **Safety:** reads local files and writes only FlickrSync's own ledger. No Flickr call, no tag, no change to any file. It can only turn an upload into a skip (rule 11 is untouched).

**7. Name-only matches with a different date (decisions #220, #228 and #229).** Camera file names repeat over the years (`IMG_0042`) and many photos share a pixel size, so those two alone say little.
- **Which candidates:** a photo matched only by file name and pixel size, where your file and the candidate both have a known date taken and every known date of the candidate (aliases included) is more than **48 hours** from yours. Videos and candidates with the same date taken don't change.
- **A date is unknown** if it is missing, is not exact on Flickr, or is within **14 hours** of the candidate's own upload time (Flickr fills in the upload time when a photo has no date; 14 hours covers any time zone). Unknown keeps the candidate in Review.
- **The pictures decide.** Flickr's image server gives no true original size, signed in or not (`KNOWN-ISSUES.md`), but the small copy it gives is the same picture. FlickrSync downloads it and compares it with the local file: both turned upright, made grey and 128 x 128, then the mean difference (0 to 255), the smallest over the four quarter turns.
  - **12 or more:** a different picture. The candidate is **ruled out**, and the file uploads if nothing else matches.
  - **Under 12** (looks the same, or in between): **Review**. A picture is never skipped on looks alone.
  - **Can't be compared** (no Pillow, either picture can't be opened, is transparent, has more than 8 bits a channel or is over 60 million pixels, no original address, not found, not connected, or the local API's lookup): **Review**.
  - **A download that fails** (network, HTTP 429) makes the file wait, at the first check and just before the upload (the claim is let go and the file tried again after 30 minutes; 3 failures in one pass stop claiming for 5 minutes). Three failures in a row, or one HTTP 429, stop all downloads for 5 minutes (longer if Flickr says so); a picture that fails with a server error 5 times counts as one that can't be compared. A checking pass that has downloaded ends after 60 seconds and a claim pass after 30, and claims are stamped when written.
  - **Measured 16 Dec (JPG only):** 25 same-picture pairs scored 0.2 to 1.0; 82 different shots close in time scored 16 or more. HEIC, TIFF, PNG and edited copies are not measured yet (`realcheck.py pictures` on the test account measures them).
- **A size another app recorded** is true, and is used first: different rules the candidate out, equal keeps it in Review, and nothing is downloaded.
- **At most 100 comparisons** per file (the largest group of one name and pixel size seen in a real library was 59), one at a time, candidates closest in date first. A candidate beyond them stays in **Review**. A download is at most 20 MB, is held only in memory and is never saved. The last 2,000 scores are kept in memory, so the check at the claim and just before the upload usually doesn't download again; nothing new is stored.
- **Deleted items and videos don't follow this rule.** There is no picture to compare. A deleted item with an equal recorded size is **Deleted on Flickr**, otherwise Review, as before.
- **Once, after the update:** remembered sizes from the image server are thrown away, and files waiting in Review or to be uploaded are checked again. Files already skipped or uploaded stay as they are. A file on an unplugged drive is checked when the drive is back.
- **The accepted risk:** a photo already on Flickr under a date more than 48 hours from your file's, and **visibly changed** since (cropped, heavily edited), scores as different and is uploaded a second time. FlickrSync can't remove it.

**8. What Review says about each candidate.** A line per candidate: **Same:** and **Different:** (file name, date taken, pixel size, and file size only when a size is recorded), then, where it applies, *IMG_8930 has no date taken* (the file's own name) or *Flickr's date is just its upload time*. The card's top sentence is a count: *3 photos on Flickr could be this one.* The row for the local file is headed by its file name without the extension, as Flickr shows titles, not **Your file**. The card's own heading keeps the extension.

**9. Why a file was decided (decision #227).** For a file that goes to Review, is skipped by the size rule or as a possible match, or is uploaded although a similar item was ruled out (by picture or recorded size), the matcher writes a `match_notes` row and a log line: the rule, the nearest candidate, the candidate's dimensions, date and size, where the size came from and how many candidates were ruled out. Each picture comparison logs its own line (item, HTTP status, bytes, score). Written wherever `_decide` returns, including the check just before an upload. Tests: a fake image server's small copy of the same and of a different picture is scored and logged; no address or secret reaches the log; the row exists for each of the three cases and for none of the clear matches; a row goes with its file and the oldest go at 50,000.
