# 1.0.1 trial: your steps

Follow these as written. If a step has to change, this file is changed first and you are told what changed.

**Why:** the kept pause (#273), the sent-bytes check (#277) and the copy fixes (#279, #283) hadn't been seen in a running app.

**Not covered (tests only):** the retry limits (#274, which needs about an hour or a lost answer) and a copy of a file waiting after **Retry**.

**Uses:** your **test** Flickr account, the test Google Drive on `H:`, and `C:\Users\acapi\Documents\personal\Cedarwood\Testing\20261224`. Keep the computer plugged in.

**Where you are (28 Dec 2026):** steps 1 to 21 passed (21 on its second run, after the #293 fix). Steps 22 and 23 are to be run again with newer photos in `real2`: most of the first ones were already on the test account. The claim wait is set to 5 minutes.

**Stop for any of these:** a result that differs from what's written, anything uploaded from your real app, or you are unsure. Paste what the screen says.

## A. Set up the test copy (passed)

**1.** In PowerShell, run these one at a time. The first copies the release code into the test folder:

```
git clone --branch release-1.0.1 "C:\Users\acapi\Documents\personal\Cedarwood\FlickrSync" "C:\Users\acapi\Documents\personal\Cedarwood\Testing\20261224\app"
```

The second puts your real app's folder back on the released code:

```
git -C "C:\Users\acapi\Documents\personal\Cedarwood\FlickrSync" switch main
```

**STOP:** say "done".

**2.** I make one test photo in `Testing\20261224\first`. **STOP:** say "at step 2", and wait for my "ready".

**3.** In PowerShell, start the test copy and leave this window open:

```
$env:FLICKRSYNC_DATA='C:\Users\acapi\Documents\personal\Cedarwood\Testing\20261224\test-data'; py -3.14 "C:\Users\acapi\Documents\personal\Cedarwood\Testing\20261224\app\run.py"
```

The dashboard should open. If it doesn't, open the address the window prints.

**4.** In **Setup**, choose **First computer** and work down the cards:
- **HEIC support:** if both packages show ✓ installed, do nothing. Otherwise press **Install for me**.
- **Google Drive:** choose `H:\My Drive\FlickrSync-TEST`, press **Create folders**, tick the offline box if shown, then press **Test access**.
- **Flickr:** enter your test account's key and secret, press **Save key**, sign the browser in to the **test** account, then press **Connect to Flickr**.
- **Name:** enter `trial` and press **Save name**.
- **Folders:** add `C:\Users\acapi\Documents\personal\Cedarwood\Testing\20261224\first` as **Upload once**.
- **Start at login:** leave it off and don't press its button.
- Press **Start upload now**.

**STOP:** say "done".

**5.** In **Settings**, set **Claim wait before upload (minutes)** to `5` and press **Save settings**. Wait until the photo in `first` shows as uploaded (about 10 minutes at most).
**STOP:** say "done".

## B. The pause is kept (passed)

**6.** Press **Pause uploads**, then **Settings → Restart FlickrSync**.
**STOP:** when the page is back, say "done". Pass: still paused, and the button says **Resume uploads**.

**7.** **Settings → Quit FlickrSync → Quit FlickrSync**. Then run the command in step 3 again.
**STOP:** say "done". Pass: the same as step 6.

## C. Changed content is not sent (passed)

**8.** I make `Testing\20261224\swap\s1.jpg`. **STOP:** say "at step 8", and wait for my "ready".

**Quick:** in step 9 you have 5 minutes from adding the folder to press **Pause uploads**.

**9.** Press **Resume uploads**. On **Folders**, add `C:\Users\acapi\Documents\personal\Cedarwood\Testing\20261224\swap` as **Upload once**. Wait 1 minute, then press **Pause uploads**.
**STOP:** say "paused". I check the test database, then change the photo's content while keeping its size and time. Wait for my "changed".

**10.** Press **Resume uploads** and wait 7 minutes.
**STOP:** say "done". I read the **Activity** card. Pass: a line `s1.jpg: its content isn't what was fingerprinted; checking it again`.

**11.** Wait 6 more minutes. I check that it uploaded once, with the new content's fingerprint, and give you its Flickr link.
**STOP:** say "waited". After my link, paste the photo's tags from Flickr, and say how many copies of it your photostream shows.

## D. Copies

**12.** I make `Testing\20261224\copies`, holding two identical files, `c1.jpg` and `c2.jpg`. **STOP:** say "at step 12", and wait for my "ready".

**Quick:** in step 13 you have 5 minutes from adding the folder to press **Pause uploads**.

**13.** Add `C:\Users\acapi\Documents\personal\Cedarwood\Testing\20261224\copies` as **Upload once**. Wait 1 minute, then press **Pause uploads**.
**STOP:** say "paused". I change the file that isn't skipped. Wait for my "changed".

**14.** On the `copies` row, press **Full rescan** and wait 1 minute.
**STOP:** say "done". Pass: no file is skipped, and 2 are waiting.

**15.** Press **Resume uploads** and wait 12 minutes.
**STOP:** say "done". Pass: 2 uploaded.

**16.** I make `Testing\20261224\copies2`, holding identical `d1.jpg` and `d2.jpg`. **STOP:** say "at step 16", and wait for my "ready".

**17.** In PowerShell, start the test copy with the command in step 3 (`copies2` is already added).
**STOP:** say "started". I keep the time (12 minutes), then check it myself. Pass: 1 uploaded, 1 skipped. If the answer is lost again, stop.

**18.** Press **Pause uploads** (top of the page). **STOP:** say "paused". I change the uploaded file. Wait for my "changed".

**19.** Wait for my "now" (2 minutes after my "changed"), then on the **Folders** tab press **Full rescan** on the `copies2` row.
**STOP:** say "pressed". After 2 minutes I check it, change the same file again and tell you "changed".

**20.** Wait for my "now" (2 minutes after my "changed"), then on the **Folders** tab press **Full rescan** on the `copies2` row again.
**STOP:** say "pressed". After 1 minute I check it. Pass: the copy is still skipped as **Duplicate of a local file**, and its detail no longer names the other file.

**21.** In PowerShell, start the test copy with the command in step 3. If it shows **Paused**, press **Resume uploads**.
**STOP:** say "started". I keep the time and tell you when the changed file has uploaded.

## E. Real photos

**22.** In File Explorer, make the folder `C:\Users\acapi\Documents\personal\Cedarwood\Testing\20261224\real2` and copy into it 6 of your own photos **taken since 18 December**: 2 HEIC, 2 JPG and 2 PNG (new screenshots will do). Copy, don't move.
**STOP:** say "copied". I check the types and that none is on the test account, add a made-up face tag to one JPG, and wait 2 minutes before telling you to go on.

**23.** Wait for my "now", then open the **Folders** tab. Press **Browse…** and pick `C:\Users\acapi\Documents\personal\Cedarwood\Testing\20261224\real2`. Under **How**, choose **Upload once**, then press **Add folder**.
**STOP:** say "pressed". I keep the time (12 minutes), then check it myself. Pass: 6 uploaded, no new "isn't what was fingerprinted" line and no "upload got no answer" line.

## F. Finish

**24.** **Settings → Quit FlickrSync → Quit FlickrSync**, then close the PowerShell window.
**STOP:** say "quit". I check that your real app's folder is still on `main`.

The test folder and test photos on Flickr can stay. If you want them gone, ask me for the commands.
