## Skip log

Every photo or video that is not uploaded gets a permanent entry. Entries are never pruned, unlike the activity log.

| Reason | Detail recorded |
|---|---|
| Already on Flickr | Flickr ID and link, and how it was matched (exact / strong / file size / HEIC / video) |
| Uploaded by another computer | That computer's name, Flickr ID and link |
| Claimed by another computer | That computer's name (it is expected to upload the file; looked at again until it has, decision #160) |
| Duplicate of a local file | Path of the copy that was uploaded or matched; left out once that file changes or goes (decision #283) |
| Marked "same" in Review | Flickr ID chosen, and which computer decided |
| Unsupported format | Extension (RAW such as .CR2/.NEF/.ARW/.DNG/.RAF/.ORF/.RW2, and other formats Flickr doesn't accept) |
| Too large | Size vs Flickr's limit (200 MB photo / 1 GB video) |
| Empty file | (none) |
| Photos or videos turned off in Settings | Which type. Turning it back on returns the waiting files (those over a size limit stay *Too large*); files already uploading carry on |
| Deleted on Flickr | Which app deleted it and when, or "missing at the weekly re-read"; **Upload again** puts it back in the queue |
| Possible match on Flickr | Only with **Uncertain matches: skip**. The candidate Flickr IDs and why it was uncertain (burst, edited copy, several candidates); **Upload anyway** puts it back in the queue |

- For files still on disk, the entry is the file's own row in the file index: status, reason code, match method or other detail (as codes or IDs), Flickr ID (if any), and time. When a skipped file disappears from disk, its entry moves to the small `skip_archive` table (folder, relative path, size and the same codes), so the log stays permanent. The readable wording is built when shown or exported.
- One entry per file. If the reason changes later (e.g. a file is edited and re-checked), the entry is updated.
- If a skipped file is later uploaded (e.g. "Upload anyway"), its entry is removed.
- **Upload again** and **Upload anyway** are refused, with the reason, for a file that is gone or has changed, whose type is turned off, or that is over the size limit. If the file turns out to be on Flickr already, nothing is sent and the entry changes to say so (decision #195).
- Other files (documents, sidecars like `.AAE`/`.XMP`, system files) are not logged; they aren't photos or videos.
- Files Flickr rejects during upload are **Problems**, not skips. They have their own list with Retry.

**On the dashboard:** a **Skipped** tab with counts per reason, a reason filter, a path search, and a **Download CSV** button that exports the full log. The table has one **File** column (the name, with its folder and subfolder under it, so a long path never squeezes the other columns), then Reason, Detail, On Flickr and When (kept on one line). **Previous / Next** and "Page n of m" appear only when the log has more than one page. **Upload again** and **Upload anyway** are small buttons beside **View**, one file at a time with no question, only on files still on disk; the row leaves the log and a line says the file is waiting. **Upload again** is recorded as `upload_again` (*Your other photo apps*). Detail is in plain words and built only from what is stored (the other copy's path, the extension, the size against the limit, who deleted it and when, why a match is uncertain); an entry whose file has gone may have less. When reads Today or Yesterday for those days. The count is below the table. Cells that start like a spreadsheet formula (`=`, `+`, `-`, `@`) are prefixed with `'`. A download that stops with an error, or runs over 10 minutes, ends with an "EXPORT INCOMPLETE" line.

