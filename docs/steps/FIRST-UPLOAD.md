# First real upload: your steps

Follow these as written. If a step has to change, this file is changed first and you are told what changed.

**Folders used:** `C:\FlickrSyncTest-first` (25 files, including the three `people-` samples) and `C:\FlickrSyncTest-first-duplicates` (6 files already on Flickr).

**Where you are (14 Dec 2026):** A to E are done: 24 test files uploaded from the first computer and checked, 6 from the second.

## A. Before the new Review rule (done)

1. **Settings → Quit FlickrSync**, or run `Stop FlickrSync.cmd`.
2. If you start it before then, don't press **Start upload now** and don't decide anything on the Review tab. Decisions are remembered by the file's contents and would hide what the new rule does.

## B. Check the new rule

1. Plug in the computer. On battery, files aren't checked.
2. Start `Start FlickrSync.cmd`. Don't press **Start upload now**.
3. **Folders** tab: remove both test folders (your files aren't touched), then add each again as **Upload once**.
4. Wait until no file is waiting to be checked. Your Flickr library isn't read again from the start.
5. Compare with this:

| Folder | Already on Flickr | In Review | Waiting |
|---|---|---|---|
| duplicates (6) | 5 | 1 (the `0a51…` photo) | 0 |
| first (25) | 1 (the `0f89…` photo) | 2 (`IMG_7489`, `IMG_8930`) | 22 |

If anything differs, stop and send the counts and file names.

## C. Upload

1. **Review** tab: use **Open on Flickr**, then decide each file: **Same file, skip** or **Not a duplicate, upload it**. Don't use the bulk buttons.
2. **Folders** tab: only the two test folders are listed. **Start upload now** uploads everything waiting in every folder.
3. **Setup:** press **Start upload now**.

## D. Check the result

1. On Flickr, each new item is private, with no names in its tags or title. On the three samples there is no "Zzyzx Realcheck" and no `People` tag (a `keepme-realcheck` tag is expected).
2. Download as **Original**: `IMG_8291.JPG`, one HEIC (ideally with someone tagged) and the three samples. For each, in PowerShell from the FlickrSync folder:

   ```
   py -3.14 tools/realcheck.py original --file "<downloaded file>" --source "C:\FlickrSyncTest-first\<photo>" --remove "First Last"
   ```

   Use one `--remove` for each name on your list. Each must say **PASS**. **PROVES NOTHING** means that photo had no people data.
3. If anything fails, choose **Pause uploads** and send the report. FlickrSync can't delete from Flickr, so a bad upload is removed by hand there.
4. When you're done, delete the three samples by hand on Flickr.

## E. Second computer (after D passes)

1. In the FlickrSync folder, run `git pull` (the changes must be committed and pushed first), then start or restart FlickrSync.
2. **Setup** step 5: **Disconnect**, then connect your real account with the same API key and secret. Follow any on-screen steps about the old library list.
3. **Settings → Names to remove** shows your list.
4. Only then: on the **Folders** tab, remove any folder you don't want uploaded yet (your files aren't touched), add a small test folder, and press **Start upload now**. It uploads everything waiting in every folder. If anything looks wrong, choose **Pause uploads** and send me the folder list and counts.

## The `wire` check (before an upload, nothing leaves the computer)

```
py -3.14 tools/realcheck.py wire --folder C:\FlickrSyncTest-first --remove "First Last"
```

It must end in **PASS**. It doesn't check HEIC files or videos.
