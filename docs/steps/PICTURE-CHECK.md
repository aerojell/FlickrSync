# Picture check: your steps

Follow these as written. If a step has to change, this file is changed first and you are told what changed.

**Why:** #228 compares pictures to decide whether a same-named photo is already on Flickr. It has been measured on JPG only and not yet tried in the real app.

**Where you are:** section A is done (17 Dec: A2 passed, 16 files, 0 FAILED, 0 can't be compared). Section B was started on 18 Dec and stopped at step 12; the first pass (second file scored 0.3, third file 15.1) is in decision #232, and the steps were rewritten with a STOP after each one, so the run starts again at step 7.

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
   **STOP:** run this in PowerShell and paste the output:
   ```
   Get-ChildItem "C:\Users\acapi\Documents\personal\Cedarwood\Testing\20261216\trial" | Select-Object Name, Length
   ```
9. With the computer plugged in, on **Folders**, add `trial` as **Upload once**. Wait until the counts stop changing for one minute.
   **STOP:** paste all the text of the `trial` row on **Folders**, every number and word.
10. Open **Review**. Don't choose anything.
    **STOP:** paste the text of every card in Review. (If Review is empty, say so.)
11. In PowerShell run:
    ```
    Select-String -Path "$env:APPDATA\FlickrSync\flickrsync.log" -Pattern "picture item=", " match " | Select-Object -Last 20 | ForEach-Object { $_.Line }
    ```
    **STOP:** paste the output.
12. On **Folders**, **Remove** the `trial` folder.
    **STOP:** tell me whether `trial` is gone from the list.
13. Only now press **Resume uploads**. Resuming with `trial` still there could upload the third file.
    **STOP:** paste the text the status bar shows.

**After step 13:** I record the results. If all parts pass, section A of `docs/steps/EXTERNAL-DRIVE.md` comes next.
