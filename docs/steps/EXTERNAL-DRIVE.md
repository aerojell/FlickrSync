# External drive trial: your steps

Follow these as written. If a step has to change, this file is changed first and you are told what changed.

**Where you are (18 Dec 2026):** agreed; nothing run yet. Next is section A.

**Words used:** *PC 1* is your first computer (ID `b9bba3`), *PC 2* the second (ID `0dd4a7`). `X:` is whatever letter the drive has.

**Rule for every section:** at each **STOP**, paste what is asked, then wait for my reply before the next step. Don't summarise a result; paste the text.

**Stop for any of these:** a count that differs from what's written, a file uploaded twice, a public photo, a person's name or a computer name in a tag, or anything under Problems that doesn't clear. Choose **Pause uploads** and paste the counts, file names and all the text the screen shows.

## A. Get ready

1. On **PC 1**, in PowerShell, in the FlickrSync folder, run this:
   ```
   git pull
   ```
   **STOP:** paste the whole output.
2. On **PC 1**, open **Settings → Restart** (or start `Start FlickrSync.cmd`).
   **STOP:** paste the text the status bar shows.
3. On **PC 2**, in PowerShell, in the FlickrSync folder, run this:
   ```
   git pull
   ```
   **STOP:** paste the whole output.
4. On **PC 2**, open **Settings → Restart** (or start `Start FlickrSync.cmd`).
   **STOP:** paste the text the status bar shows.
5. Plug both computers into power. On battery, files aren't checked.
6. On the drive, make the folder `X:\FlickrSyncDriveTest`. Copy into it 30 photos that are **not** on Flickr and 3 that **are**. Include a few HEIC and one video.
   **STOP:** paste the file names of the 3 that are already on Flickr, and the file names of the HEIC files and the video.
7. On PC 2, press **Pause uploads** and leave it paused until section D.
   **STOP:** paste the text the status bar shows on PC 2. It should say **Paused**.

## B. PC 1: add the folder

1. Press **Pause uploads**. A restart or reboot ends the pause: press it again if that happens.
   **STOP:** paste the text the status bar shows. It should say **Paused**.
2. On the **Folders** tab, remove any folder you don't want uploaded (your files aren't touched).
3. Plug in the drive. Press **Browse…**, pick `X:\FlickrSyncDriveTest`, choose **Upload once**, type the tag `drivetest`, press **Add folder**.
4. Wait until the folder's counts stop changing for one minute. It should show 33 files, 3 already on Flickr (some may be in Review instead), 0 uploaded. It should **not** say *This computer only* beside the tags.
   **STOP:** paste all the text of the `FlickrSyncDriveTest` row on **Folders**, every number and word.
5. On the **Review** tab, decide anything there, using **Open on Flickr**.
   **STOP:** paste all the text on the **Review** tab (or say it is empty by pasting what it shows).

## C. PC 1: unplug, then upload

1. Still paused, use Windows **Safely remove hardware** and unplug the drive. Wait one minute. The folder should show **Offline** and *Drive not connected · 30 files waiting*.
   **STOP:** paste all the text of the `FlickrSyncDriveTest` row on **Folders**.
2. Plug the drive into the same port. Wait one minute. It should no longer say **Offline**, and the counts should be as before.
   **STOP:** paste all the text of the `FlickrSyncDriveTest` row on **Folders**.
3. Press **Resume uploads**. The status bar first says it is waiting so computers don't upload twice (about 10 minutes).
   **STOP:** paste the text the status bar shows.
4. When a few files have uploaded, try **Safely remove hardware** again. If Windows says the drive is in use, leave it in (don't pull the cable). If it lets you, unplug, wait a minute, and plug it back in: uploading should carry on.
   **STOP:** paste what Windows said (the message text), and the `FlickrSyncDriveTest` row on **Folders** after that.
5. Wait for **Completed**. Uploaded plus already on Flickr should be 33.
   **STOP:** paste all the text of the `FlickrSyncDriveTest` row on **Folders**.
6. On Flickr, open three new uploads (one HEIC, the video, one other).
   **STOP:** for each of the three, paste the file's privacy setting and the full list of its tags and its title, as Flickr shows them. Expected: private, tags `drivetest` and `flickrsync:by=b9bba3`, no names.

## D. PC 2: the same drive

1. Unplug the drive from PC 1 and plug it into PC 2.
2. On PC 2, on the **Folders** tab, look at **Known drives from your other computers**. It should show `FlickrSyncDriveTest`, marked **Connected**, as completed on PC 1. This can take a few minutes while Google Drive syncs.
   **STOP:** paste all the text of the **Known drives from your other computers** card. If it isn't there after 15 minutes, paste what the **Folders** tab shows and stop.
3. Still paused, press **Add as upload once**. Wait for the counts to stop changing for one minute. It should show **Completed**, 0 waiting, and nothing newly uploaded.
   **STOP:** paste all the text of the `FlickrSyncDriveTest` row on **Folders**.
4. Press **Resume uploads**. Wait five minutes. Nothing should upload.
   **STOP:** paste the text of the `FlickrSyncDriveTest` row on **Folders** and the status bar.
5. Copy 2 more photos that aren't on Flickr into the folder. Wait 3 minutes, then press **Rescan for new files**. Exactly 2 should upload, after the claim wait.
   **STOP:** paste the file names of the 2 photos, then (after the uploads) all the text of the `FlickrSyncDriveTest` row on **Folders**.
6. On Flickr, open the 2 new uploads.
   **STOP:** for each, paste the privacy setting, the full list of tags and the title. Expected: private, tags `drivetest` and `flickrsync:by=0dd4a7`, no names.

## E. Back to PC 1

1. Move the drive back to PC 1. On the **Folders** tab press **Rescan for new files**. Nothing should upload: the 2 new files show as already uploaded or already on Flickr.
   **STOP:** paste all the text of the `FlickrSyncDriveTest` row on **Folders**.

## F. The real folder (only after A to E pass)

1. Press **Pause uploads** on PC 1.
   **STOP:** paste the text the status bar shows. It should say **Paused**.
2. Add the real folder on the drive as **Upload once**.
3. Wait for the counts to stop changing (a large folder can take hours).
   **STOP:** paste all the text of the folder's row on **Folders**. Don't press **Resume uploads** until I reply.
