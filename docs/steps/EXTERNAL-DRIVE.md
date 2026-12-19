# External drive trial: your steps

Follow these as written. If a step has to change, this file is changed first and you are told what changed.

**Where you are (19 Dec 2026):** A to D done; C.2's failure is fixed and passed on the real drive (#242, #249). Section E and C.4 wait until after 1.0.0 (#248). Next is section F. Changed 18 Dec (yes from you): the E pause, Quick lines, drive letters, D.3 wording, and I read what I can. Changed 19 Dec (yes from you): this line, and F step 2 names the drive letter and the buttons.

**Words used:** *PC 1* is your first computer (ID `b9bba3`), *PC 2* the second (ID `0dd4a7`). The drive is `J:` on PC 1 and `E:` on PC 2. If Windows gives it another letter, use that letter.

**Rule for every section:** at each **STOP**, do what it says, then wait for my reply before the next step. Don't summarise a result; paste the text.

**What I read myself:** on PC 1 I read the status bar, the **Folders** rows and **Review** from the running app, so those STOPs only ask you to say "done". On PC 2 I can't, so each PC 2 STOP gives you one command in PowerShell that saves PC 2's state in the shared folder, and you say "saved". You paste text only for what only you see (Windows messages, Flickr pages, file names, PC 2's `git pull`).

**Stop for any of these:** a count that differs from what's written, a file uploaded twice, a public photo, a person's name or a computer name in a tag, or anything under Problems that doesn't clear. Choose **Pause uploads** and paste the counts, file names and all the text the screen shows.

## A. Get ready

1. On **PC 1**, in PowerShell, in the FlickrSync folder, run this:
   ```
   git pull
   ```
   **STOP:** say "done". I read the result.
2. On **PC 1**, open **Settings → Restart** (or start `Start FlickrSync.cmd`).
   **STOP:** say "done". I read the status bar.
3. On **PC 2**, in PowerShell, in the FlickrSync folder, run this:
   ```
   git pull
   ```
   **STOP:** paste the whole output.
4. On **PC 2**, open **Settings → Restart** (or start `Start FlickrSync.cmd`). Then in PowerShell run this:
   ```
   curl.exe -s --create-dirs -o "G:\My Drive\Cedarwood\Testing\pc2-state.json" http://localhost:8765/api/state
   ```
   **STOP:** say "saved". I read PC 2's status bar from the file.
5. Plug both computers into power. On battery, files aren't checked.
6. On the drive, make the folder `J:\FlickrSyncDriveTest`. Copy into it 30 photos that are **not** on Flickr and 3 that **are**. Include a few HEIC and one video.
   **STOP:** paste the file names of the 3 that are already on Flickr, and the file names of the HEIC files and the video.
7. On PC 2, press **Pause uploads** and leave it paused until section D. Then in PowerShell run this:
   ```
   curl.exe -s --create-dirs -o "G:\My Drive\Cedarwood\Testing\pc2-state.json" http://localhost:8765/api/state
   ```
   **STOP:** say "saved". I read from the file that PC 2 says **Paused**.

## B. PC 1: add the folder

1. Press **Pause uploads**. A restart or reboot ends the pause: press it again if that happens.
   **STOP:** say "done". I read the status bar; it should say **Paused**.
2. On the **Folders** tab, remove any folder you don't want uploaded (your files aren't touched).
3. Plug in the drive. Press **Browse…**, pick `J:\FlickrSyncDriveTest`, choose **Upload once**, type the tag `drivetest`, press **Add folder**.
4. Wait until the folder's counts stop changing for one minute. It should show 33 files, 3 already on Flickr (some may be in Review instead), 0 uploaded. It should **not** say *This computer only* beside the tags.
   **STOP:** say "done". I read the `FlickrSyncDriveTest` row on **Folders**.
5. On the **Review** tab, decide anything there, using **Open on Flickr**.
   **STOP:** say "done". I read the **Review** tab.

## C. PC 1: unplug, then upload

1. Still paused, use Windows **Safely remove hardware** and unplug the drive. Wait one minute. The folder should show **Offline** and *Drive not connected · 30 files waiting*.
   **STOP:** say "done". I read the `FlickrSyncDriveTest` row on **Folders**.
2. Plug the drive into the same port. Wait one minute. It should no longer say **Offline**, and the counts should be as before.
   **STOP:** say "done". I read the `FlickrSyncDriveTest` row on **Folders**.
   **Quick:** the next step starts a timer. After **Resume uploads** the status bar waits about 10 minutes so computers don't upload twice, then uploading takes only a few minutes. Step 4 must be tried during that upload, so stay at the computer from the end of the wait.
3. Press **Resume uploads**. The status bar first says it is waiting so computers don't upload twice (about 10 minutes).
   **STOP:** say "done". I read the status bar.
4. **(Parked until after version 1, with the item 7 trial: decision #248.)** When a few files have uploaded, try **Safely remove hardware** again. If Windows says the drive is in use, leave it in (don't pull the cable). If it lets you, unplug, wait a minute, and plug it back in: uploading should carry on.
   **STOP:** paste what Windows said (the message text). I read the `FlickrSyncDriveTest` row on **Folders** after that.
5. Wait for **Completed**. Uploaded plus already on Flickr should be 33.
   **STOP:** say "done". I read the `FlickrSyncDriveTest` row on **Folders**.
6. On Flickr, open three new uploads (one HEIC, the video, one other).
   **STOP:** for each of the three, paste the file's privacy setting and the full list of its tags and its title, as Flickr shows them. Expected: private, tags `drivetest` and `flickrsync:by=b9bba3`, no names.

## D. PC 2: the same drive

1. Unplug the drive from PC 1 and plug it into PC 2 (it is `E:` there).
2. On PC 2, on the **Folders** tab, look at **Known drives from your other computers**. It should show `FlickrSyncDriveTest`, marked **Connected**, as completed on PC 1. This can take a few minutes while Google Drive syncs. Then in PowerShell on PC 2 run this:
   ```
   curl.exe -s --create-dirs -o "G:\My Drive\Cedarwood\Testing\pc2-state.json" http://localhost:8765/api/state
   ```
   **STOP:** say "saved". I read the card from the file. If it isn't there after 15 minutes, paste what the **Folders** tab shows and stop.
3. Still paused, press the button on the `FlickrSyncDriveTest` line of that card (**Add as upload once**) and pick nothing: it needs no folder picker. Wait for the counts to stop changing for one minute. It should show **Completed**, 0 waiting, and nothing newly uploaded. Then in PowerShell on PC 2 run this:
   ```
   curl.exe -s --create-dirs -o "G:\My Drive\Cedarwood\Testing\pc2-state.json" http://localhost:8765/api/state
   ```
   **STOP:** say "saved". I read the `FlickrSyncDriveTest` row from the file.
   **Quick:** the next step starts a timer. After **Resume uploads** you wait five minutes and nothing should upload. There is nothing to do in that time except leave the app alone.
4. Press **Resume uploads**. Wait five minutes. Nothing should upload. Then in PowerShell on PC 2 run this:
   ```
   curl.exe -s --create-dirs -o "G:\My Drive\Cedarwood\Testing\pc2-state.json" http://localhost:8765/api/state
   ```
   **STOP:** say "saved". I read the row and the status bar from the file.
   **Quick:** the next step has two waits. Copy the 2 files, wait 3 minutes, press **Rescan for new files**, then wait for the claim wait (up to about 10 minutes) while the 2 files upload. Don't pause or restart in that time.
5. Copy 2 more photos that aren't on Flickr into the folder. Wait 3 minutes, then press **Rescan for new files**. Exactly 2 should upload, after the claim wait. When they have, in PowerShell on PC 2 run this:
   ```
   curl.exe -s --create-dirs -o "G:\My Drive\Cedarwood\Testing\pc2-state.json" http://localhost:8765/api/state
   ```
   **STOP:** paste the file names of the 2 photos, and say "saved". I read the `FlickrSyncDriveTest` row from the file.
6. On Flickr, open the 2 new uploads.
   **STOP:** for each, paste the privacy setting, the full list of tags and the title. Expected: private, tags `drivetest` and `flickrsync:by=0dd4a7`, no names.

## E. Back to PC 1 (deferred until after version 1, decision #248)

Version 1 is one computer and one folder (#239), so this section waits. Kept word for word for the later run.

1. On **PC 1**, press **Pause uploads** first, so nothing uploads before the rescan.
   **STOP:** say "done". I read the status bar; it should say **Paused**.
2. Move the drive back to PC 1 (it is `J:` there). Wait one minute.
3. On the **Folders** tab press **Rescan for new files**. Nothing should upload: the 2 new files show as already uploaded or already on Flickr.
   **STOP:** say "done". I read the `FlickrSyncDriveTest` row on **Folders**.
   **Quick:** the next step starts a timer. After **Resume uploads** you wait five minutes and nothing should upload. There is nothing to do in that time except leave the app alone.
4. Press **Resume uploads**. Wait five minutes. Nothing should upload.
   **STOP:** say "done". I read the `FlickrSyncDriveTest` row and the status bar.

## F. The real folder (only after A to D pass and `DRIVE-FIXES-TRIAL.md`)

1. Press **Pause uploads** on PC 1.
   **STOP:** say "done". I read the status bar; it should say **Paused**.
2. On **Folders**, press **Browse**, pick the real folder on the drive (`J:` on PC 1, or the letter Windows gives it now), choose **Upload once** under **How**, then press **Add folder**.
3. Wait for the counts to stop changing (a large folder can take hours).
   **STOP:** say "done". I read the folder's row on **Folders**. Don't press **Resume uploads** until I reply.

## G. The real folder: decide Review, then a small first batch

Added 19 Dec 2026 (yes from you). Videos can't be opened from Review: play them in File Explorer, in `K:\<your iPhone folder>\2026-10` (use the drive's current letter).

1. On **Review** (**Possible duplicates**), open https://www.flickr.com/photo.gne?id=<ID of IMG_9254 on Flickr> (`IMG_9254`) and compare it with `IMG_9254.JPG` (use **Open full size**). If it is the same photo, press **Same file, skip**. If not, press **Not a duplicate, upload it**.
   **STOP:** say which button you pressed. I read **Review** to check it.
2. Open https://www.flickr.com/photo.gne?id=<ID of IMG_9294 on Flickr> (`IMG_9294`). For each of `IMG_9307.MOV`, `IMG_9309.MOV` and `IMG_9310.MOV`, play the local file in File Explorer. Press **Same file, skip** only if it is that video. Otherwise press **Not a duplicate, upload it**.
   **STOP:** paste, for each of the three files, which button you pressed. I read **Review**; it should show 0 left.
3. **Quick:** this starts uploading. Press **Resume uploads** on PC 1 and say "resumed" straight away. I read the counts and tell you when to press **Pause uploads**, after about 5 files have uploaded.
   **STOP:** say "resumed".
4. Press **Pause uploads** when I say.
   **STOP:** say "paused". I read the status bar, the folder's row, and for each uploaded file its privacy and tags (private, the computer ID `b9bba3`, no person's name). I then give you a Flickr link for each uploaded file, with its file name beside it. Open them and paste what you see.
5. If all is right, press **Resume uploads** and let the rest run.
   **STOP:** when the folder's row says completed, say "done". I read the final counts.

6. Open each link and check four things for each video: it plays or shows as processing (not "couldn't process"), it is **private**, its tags include `flickrsync:by=b9bba3`, and no person's name appears in the title, description or tags.
   - `IMG_9241.MOV`: https://www.flickr.com/photo.gne?id=55716590317
   - `IMG_9242.MOV`: https://www.flickr.com/photo.gne?id=55717979565
   - `IMG_9243.MOV`: https://www.flickr.com/photo.gne?id=55716593862
   - `IMG_9244.MOV`: https://www.flickr.com/photo.gne?id=55717696093
   - `IMG_9245.MOV`: https://www.flickr.com/photo.gne?id=55717697173
   - `IMG_9246.MOV`: https://www.flickr.com/photo.gne?id=55717696648
   - `IMG_9307.MOV`: https://www.flickr.com/photo.gne?id=55717651073
   - `IMG_9309.MOV`: https://www.flickr.com/photo.gne?id=55717935880
   - `IMG_9310.MOV`: https://www.flickr.com/photo.gne?id=55717651193
   **STOP:** for each file, paste its privacy, its tags and what the title and description say. A video may still say "processing" for a few minutes, so wait and open it again.

**Stop for any of these** (as at the top of this file): a file uploaded twice, a public photo, a person's name or a computer name in a tag, or a problem that doesn't clear. Press **Pause uploads** and paste the counts and the screen text.
