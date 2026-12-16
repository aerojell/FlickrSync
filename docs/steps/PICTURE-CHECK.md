# Picture check: your steps

Follow these as written. If a step has to change, this file is changed first and you are told what changed.

**Why:** #228 compares pictures to decide whether a same-named photo is already on Flickr. It has been measured on JPG only and not yet tried in the real app.

**Where you are:** nothing run yet. Next is step 1.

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

## B. Try it in the real app

7. In your real app, open **Settings → Restart**. When it is back, press **Pause uploads**. The status bar should say **Paused**. A restart or reboot ends the pause, so press it again if that happens.
8. Make `C:\Users\acapi\Documents\personal\Cedarwood\Testing\20261216\trial`. Use photos that are on Flickr but that FlickrSync did **not** upload, and put only **copies** in it:
   - **First:** a copy of one photo, unchanged.
   - **Second:** a copy of another photo. In File Explorer, **Properties → Details**, move its **Date taken** back one month.
   - **Third:** pick a third photo on Flickr and note its file name. Copy a *different* shot with the same pixel size, taken more than 2 days from it, and give the copy that file name.
9. With the computer plugged in, on **Folders**, add `trial` as **Upload once**. Wait until the counts stop changing. You should see 3 files, 0 uploaded, 1 already on Flickr (the first) and 1 in Review (the second). The third waits to be uploaded.
10. Open **Review**. The second photo's card should have no note about file size. **Don't choose anything.**
11. In PowerShell run:
    ```
    Select-String -Path "$env:APPDATA\FlickrSync\flickrsync.log" -Pattern "picture item=", " match " | Select-Object -Last 20
    ```
    You should see a `picture item=` line with a score **under 12** (the second) and one with **12 or more** (the third). Send me the output.
12. On **Folders**, **Remove** the `trial` folder. Check it is gone, and only then press **Resume uploads**. Resuming with it still there would upload the third photo.

**After step 12:** I record the results. If both parts pass, section A of `docs/steps/EXTERNAL-DRIVE.md` comes next.
