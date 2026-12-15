# Size check: gathering evidence from the other computer

Follow these as written. If a step has to change, this file is changed first and you are told what changed.

**Why:** on 14 Dec 2026 a Review match showed a Flickr copy much smaller than the local photo. The one we checked here was a 2019 upload and a fault in the size check (`KNOWN-ISSUES.md`, first entry). The file you saw on the other computer was a different one; these steps collect what is needed to see whether it is the same fault.

**Where you are (15 Dec 2026):** done. Sections A to C were run on 15 Dec; the result is in `STATUS.md` and `KNOWN-ISSUES.md`.

**Words used:** *PC 1* is this computer (ID `b9bba3`), *PC 2* the other one (ID `0dd4a7`). Nothing here changes any photo or anything on Flickr.

**Stop for any of these:** a file that isn't where it says, a folder that won't copy, or anything you are unsure about. Send me what the screen says.

## A. On PC 2: find the file and copy the data

1. Open FlickrSync's **Review** tab. If the flagged file is still there, write down its **file name**, its **folder**, and the **file size and Flickr size** the card shows. If it is not there (it was decided), write down what you remember of its name.
2. Stop FlickrSync: double-click `Stop FlickrSync.cmd` in the FlickrSync folder. You should see *FlickrSync stopped.* Press a key to close the window.
3. In PowerShell, make the folder and copy the files (nothing is changed or deleted):
   ```
   New-Item -ItemType Directory -Force C:\FlickrSyncOther
   Copy-Item "$env:APPDATA\FlickrSync\state.db*" C:\FlickrSyncOther
   Copy-Item "$env:APPDATA\FlickrSync\flickrsync.log" C:\FlickrSyncOther
   Get-ChildItem C:\FlickrSyncOther
   ```
   You should see `state.db` and `flickrsync.log`, and also `state.db-wal` and `state.db-shm` if PC 2 had them. If `state.db` is missing, stop and send me the error.
4. Start FlickrSync again with `Start FlickrSync.cmd`.

## B. Bring the files to PC 1

1. Move the folder `C:\FlickrSyncOther` to PC 1 by any way you like (a USB stick works). Don't use the Google Drive `FlickrSync` folder.
2. Put it at `C:\FlickrSyncOther` on PC 1.
3. Send me the file name from step A1 and tell me the folder is there. I will open the files read-only and will not change them.

## C. Optional: the Download check on Flickr

1. On Flickr, signed in, open the flagged photo and choose the download arrow, then **Original**.
2. Save it into `C:\FlickrSyncTest-first-flickr` on PC 1 and tell me its name.

## What I'll look at (nothing for you to do)

- `state.db`: the Review row, the match, the sizes the app looked up.
- `flickrsync.log`: the size lookups and their answers.
- `G:\My Drive\Cedarwood\FlickrSync\shared\decisions\0dd4a7.jsonl` and `ledger\0dd4a7\2026-12.jsonl`, which are already on PC 1.
