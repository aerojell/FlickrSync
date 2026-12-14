# External drive trial: your steps

Follow these as written. If a step has to change, this file is changed first and you are told what changed.

**Where you are (14 Dec 2026):** agreed; nothing run yet. Next is section A.

**Words used:** *PC 1* is your first computer (ID `b9bba3`), *PC 2* the second (ID `0dd4a7`). `X:` is whatever letter the drive has.

**Stop for any of these:** a count that differs from what's written, a file uploaded twice, a public photo, a person's name or a computer name in a tag, or anything under Problems that doesn't clear. Choose **Pause uploads** and send the counts, file names and what the screen says.

## A. Get ready

1. On **both** computers, in PowerShell from the FlickrSync folder: `git pull`. Then **Settings → Restart**, or start `Start FlickrSync.cmd`.
2. Plug both computers into power. On battery, files aren't checked.
3. On the drive, make `X:\FlickrSyncDriveTest`. Copy into it 30 photos that are **not** on Flickr and 3 that **are**. Include a few HEIC and one video. Write down which 3 are already there.
4. On PC 2, press **Pause uploads** and leave it paused until section D.

## B. PC 1: add the folder

1. Press **Pause uploads**. The status bar says **Paused**. (A restart or reboot ends the pause: press it again.)
2. **Folders** tab: remove any folder you don't want uploaded (your files aren't touched).
3. Plug in the drive. **Browse…**, pick `X:\FlickrSyncDriveTest`, choose **Upload once**, type the tag `drivetest`, press **Add folder**.
4. Wait until the folder's counts stop changing. It should show 33 files, 3 already on Flickr (some may be in Review instead), 0 uploaded. It should **not** say *This computer only* beside the tags.
5. **Review** tab: decide anything there, using **Open on Flickr**.

## C. PC 1: unplug, then upload

1. Still paused, use Windows **Safely remove hardware** and unplug the drive. Within a minute the folder shows **Offline** and *Drive not connected · 30 files waiting*.
2. Plug it into the same port. Within a minute it is no longer **Offline**, and the counts are as before.
3. Press **Resume uploads**. The status bar first says it is waiting so computers don't upload twice (about 10 minutes).
4. When a few files have uploaded, try **Safely remove hardware** again. If Windows says the drive is in use, leave it in (don't pull the cable) and write that down. If it lets you, unplug, wait a minute, and plug it back in: uploading carries on.
5. Wait for **Completed**. Uploaded plus already on Flickr should be 33.
6. On Flickr, look at three new uploads (one HEIC, the video): private, tags `drivetest` and `flickrsync:by=b9bba3`, no names.

## D. PC 2: the same drive

1. Unplug the drive from PC 1 and plug it into PC 2.
2. **Folders** tab: **Known drives from your other computers** shows `FlickrSyncDriveTest`, marked **Connected**, as completed on PC 1. This can take a few minutes while Google Drive syncs. If it isn't there after 15 minutes, stop and send a screenshot.
3. Still paused, press **Add as upload once**. Wait for the counts to stop changing. It should show **Completed**, 0 waiting, and nothing newly uploaded.
4. Press **Resume uploads**. Nothing uploads.
5. Copy 2 more photos that aren't on Flickr into the folder, wait 3 minutes, then press **Rescan for new files**. Exactly 2 upload, after the claim wait.
6. On Flickr, those 2 are private, with `drivetest` and `flickrsync:by=0dd4a7`.

## E. Back to PC 1

1. Move the drive back to PC 1. Press **Rescan for new files**. Nothing uploads: the 2 new files show as already uploaded or already on Flickr.

## F. The real folder (only after A to E pass)

1. Press **Pause uploads** on PC 1.
2. Add the real folder on the drive as **Upload once**.
3. Wait for the counts to stop changing (a large folder can take hours). Send them to me before you press **Resume uploads**.
