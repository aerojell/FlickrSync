# Picture check: your steps

Follow these as written. If a step has to change, this file is changed first and you are told what changed.

**Why:** #228 compares pictures to decide whether a same-named photo is already on Flickr. It has been measured on JPG only and not yet tried in the real app.

**Where you are:** sections A, B and C are done (17 and 18 Dec; #233). Results: scores 0.3, 15.1, 55.1 and 57.1 were right and nothing uploaded. Section A of `docs/steps/EXTERNAL-DRIVE.md` is next.

**Stop for any of these:** a result that differs from what's written, anything uploaded from your real app, or you are unsure. Send me what the screen says.

## A. Score HEIC, TIFF and PNG (test account)

1. Make `C:\Users\acapi\Documents\personal\Cedarwood\Testing\20261216\pictures`. Copy into it about 10 of your own photos (people are fine): at least 4 HEIC (one or more in portrait), 2 TIFF, 2 PNG and 2 JPG. Include 2 or 3 near-identical shots taken seconds apart, and 1 or 2 plain or dark scenes. Don't use 16-bit, transparent or over-60-megapixel files.
2. In PowerShell, in the FlickrSync folder, start the test copy and leave this window open:
   ```
   $env:FLICKRSYNC_DATA='C:\Users\acapi\Documents\personal\Cedarwood\Testing\20261214\test-data'; py -3.14 run.py
   ```
   Its dashboard should open. If it doesn't, open the address the window prints.
3. In **Setup**, check that the account is the **test** account and Google Drive is on `H:`. Note the account ID shown in step 5. Leave Start at login off and don't press its Fix button.
4. On **Folders**, remove any folder listed. Add the `pictures` folder as **Upload once**. If the status bar says **Paused**, press **Resume uploads**. Wait until every file shows as uploaded.
5. In a second PowerShell window, in the FlickrSync folder, run this with the ID from step 3:
   ```
   py -3.14 tools/realcheck.py pictures --data C:\Users\acapi\Documents\personal\Cedarwood\Testing\20261214\test-data --account <ID> --folder C:\Users\acapi\Documents\personal\Cedarwood\Testing\20261216\pictures
   ```
   You should see one `own copy` score under 12 for each file, and a last line with `0 FAILED, 0 can't be compared, 0 not checked`. If a file says **NOT ON FLICKR**, wait five minutes and run it once more.
6. Send me the whole output. Then press Ctrl+C in the first window.

## Result of the first run (17 Dec)

- HEIC (6 files), PNG (2) and most JPG: each file scored 0.2 to 1.0 against its own copy; the nearest other photo scored 28 or more. These look safe at the limit of 12.
- **Differed 1 (fixed in A2):** the 2 TIFF files "can't be compared (the app would send it to Review)". The usual cause is a 16-bit file or a transparency (alpha) channel from the export. TIFF is still unscored.
- **Differed 2:** 4 near-identical JPG shots taken seconds apart scored 5.8 to 6.3 against each other, below 12. The app compares pictures only for a same-name match, so this may not matter; it has not been checked. The limit stays at 12 until it is.

## A2. Score the TIFFs again (passed 17 Dec: both TIFFs own copy 0.2; `16 passed, 0 FAILED, 0 can't be compared, 0 not checked`), then I look at the near-identical shots

**Done on 17 Dec (by me, at your request):** the 2 TIFFs had a transparency (alpha) channel, fully opaque. I converted them to 8-bit RGB with no transparency (same pixels) and put them in `pictures`; the old RGBA files are in `Testing\20261216\tiff-refused`.

**Your part (what is left)**

6a. Start the test copy as in step 2 if it is not running (the real app can stay running; don't press anything in its tab). Check the account is the test account and Google Drive is on `H:`, as in step 3.
6b. On **Folders**, press **Rescan for new files** on `pictures`. If `pictures` is not listed, add it as **Upload once**. If the status bar says **Paused**, press **Resume uploads**. Wait until the 2 TIFFs show as uploaded. **If a TIFF shows in Review instead, stop and send me what its card says.**
6c. In a second PowerShell window, run the command in step 5 again, with the account ID from step 3. Expect `0 can't be compared` and an `own copy` score under 12 for each TIFF. Send me the whole output, then press Ctrl+C in the first window.

**My part: done 17 Dec (nothing for you to do).** The near-identical shots scoring 5.8 to 6.3 do not matter for the limit of 12: the picture comparison only runs for a photo matched by file name and pixel size whose date is more than 48 hours from yours, so shots taken seconds apart are never compared, and a score under 12 only sends a file to Review, never skips it. The limit stays at 12; the risk side is a same-picture score of 12 or more, and the highest own-copy score so far is 1.0. Nothing changes without your yes and a `DECISIONS.md` entry.

Section B is next.

## B. Try it in the real app

**Rule for this section:** at each **STOP**, paste what is asked, then wait for my reply before the next step. Don't summarise a result; paste the text.

7. In your real app, open **Settings → Restart**. When it is back, press **Pause uploads**. A restart or reboot ends the pause, so press it again if that happens.
   **STOP:** paste the text the status bar shows. It should say **Paused**.
8. Tell me you are at step 8. I reply with the PowerShell commands that make the `trial` folder in `C:\Users\acapi\Documents\personal\Cedarwood\Testing\20261216` and copy (not move) three files into it, with a Flickr link for each. The photo paths and links are not kept in this public file. The three files are:
   - **First:** a photo that is on Flickr (not uploaded by FlickrSync), copied unchanged.
   - **Second:** another such photo. After copying, on the copy in `trial` only, in File Explorer open **Properties → Details** and move **Date taken** back one month.
   - **Third:** a photo that is not on Flickr by name or date, renamed to the file name of a different Flickr photo of the same pixel size, taken more than 2 days from it.
   If `trial` already holds the three files, I list it myself (read only) and tell you which file is which; you paste nothing. Otherwise I give you the copy commands and then list the folder myself.
9. With the computer plugged in, on **Folders**, add `trial` as **Upload once**. Wait until the counts stop changing for one minute.
   **STOP:** paste all the text of the `trial` row on **Folders**, every number and word.
10. Open **Review**. Don't choose anything.
    **STOP:** paste the text of every card in Review. (If Review is empty, say so.)
11. Tell me you are at step 11. I read the last 20 `picture item=` and ` match ` lines of `%APPDATA%\FlickrSync\flickrsync.log` myself (read only) and report them; you paste nothing.
12. On **Folders**, **Remove** the `trial` folder.
    **STOP:** paste all the text of the **Folders** tab.
13. Only now press **Resume uploads**. Resuming with `trial` still there could upload the third file.
    **STOP:** paste the text the status bar shows.

Section B was done on 18 Dec: the 0.3 and 15.1 scores were right and nothing uploaded. The renamed file also matched two Flickr photos by date and size, so the case "different picture, no other match, treated as new" was not reached. Section C covers it.

## C. Try the "treated as new" case (real app, uploads paused)

The file: a copy of `pictures\IMG_8170.JPG` (4032×3024), named `IMG_8003.jpg` and dated 15 March 2020, 12:00. I checked the catalog read only: Flickr has two 4032×3024 photos titled `IMG_8003` (Sep 2016 and Jul 2026), and the nearest photo to that date is 48 minutes away. Expected: both candidates score above 12, the file is treated as new and held because uploads are paused, and it does not appear in Review.

14. Press **Pause uploads** in your real app.
    **STOP:** paste the text the status bar shows. It should say **Paused: You paused uploads**.
15. In PowerShell run these two commands one at a time, in this order, each in its own run. First:
    ```
    New-Item -ItemType Directory -Force "C:\Users\acapi\Documents\personal\Cedarwood\Testing\20261216\trial2" | Out-Null
    ```
    Then, when that has finished with no error:
    ```
    Copy-Item "C:\Users\acapi\Documents\personal\Cedarwood\Testing\20261216\pictures\IMG_8170.JPG" "C:\Users\acapi\Documents\personal\Cedarwood\Testing\20261216\trial2\IMG_8003.jpg"
    ```
    Then set the copy's Date taken to 15 March 2020, 12:00 (File Explorer's Properties changes only the date, not the time, so use this one command; it rewrites the date text in place, same size, copy only):
    ```
    $p="C:\Users\acapi\Documents\personal\Cedarwood\Testing\20261216\trial2\IMG_8003.jpg"; $e=[Text.Encoding]::GetEncoding(28591); $s=$e.GetString([IO.File]::ReadAllBytes($p)).Replace("2026:08:04 15:35:43","2020:03:15 12:00:00").Replace("2026-08-04T15:35:43","2020-03-15T12:00:00"); [IO.File]::WriteAllBytes($p,$e.GetBytes($s))
    ```
    **STOP:** paste all the text in the PowerShell window after the last command (nothing new if it ran without an error). I check the folder myself and tell you what I see. Then wait 3 minutes before step 16: the app skips any file changed in the last 2 minutes, and an **Upload once** folder then finishes with 0 files. If that happens, press **Rescan for new files** on its row.
16. With the computer plugged in, on **Folders**, add `trial2` as **Upload once**. Wait until the counts stop changing for one minute.
    **STOP:** paste all the text of the `trial2` row, every number and word.
17. I read the `picture item=` and ` match ` lines of `%APPDATA%\FlickrSync\flickrsync.log` myself (read only) and report them; you paste nothing.
18. Open **Review**. Don't choose anything.
    **STOP:** paste all the text of the **Review** tab.
19. On **Folders**, **Remove** the `trial2` folder.
    **STOP:** paste all the text of the **Folders** tab.
20. Only now press **Resume uploads**. Resuming with `trial2` still there could upload the file.
    **STOP:** paste the text the status bar shows.

**After step 20:** I record the results. If all parts pass, section A of `docs/steps/EXTERNAL-DRIVE.md` comes next.
