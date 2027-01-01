# Uploads sent again after a database restore (#296)

Moved out of `KNOWN-ISSUES-DETAIL.md`, which is full. A is a file, B its skipped local copy.

- **The restore case, reproduced 1 Jan 2027** (made-up files, tests only; A was uploaded after the backup). An ordinary restore is safe: the history is read before the folders are scanned. A file was sent twice when Flickr's library list didn't hold it, in three cases; with the photo in the list, none of them sent it twice:
  - Google Drive not reachable at the start, and A edited since: the scan sees the edit before the history is read, and releases B.
  - The drive has another letter than in the backup, and A edited since: the history line isn't matched to A (`recovery.py`, `_FIND` compares the folder's path).
  - Google Drive not back until the folders are scanned: recovery ends without reading the history (`Recovery.finish` with no shared folder), so every upload since the backup waits to be sent again, also with nothing edited.
