# Size check: confirm the cause in the real app

> **Replaced (16 Dec 2026):** all steps were run, and #228 removed the size check, so don't follow these again. For the picture comparison, see `PICTURE-CHECK.md`.

Follow these as written. If a step has to change, this file is changed first and you are told what changed.

**Why:** on 15 Dec the size check was shown to read Flickr's 1024 px copy, not the original. Decision logging (#227) now writes one `size lookup` line per check. These steps run it on real files and read the lines. Nothing here changes any photo or anything on Flickr.

**Where you are:** all six steps done on 16 Dec (the waiting status, #222, is left for the external drive uploads). Before any conclusion or next step, check that every command asked for was run and its output received.

**Stop for any of these:** the app won't open after step 2, a step shows something different from what it says, or you are unsure. Send me what the screen says.

1. **Check the code is current.** In PowerShell, in the FlickrSync folder, run `git status -sb` and `git log --oneline -1`. You should see `## main...origin/main` and a last commit named *Add steps to confirm the size-check cause in the real app; update STATUS* (or a later one). If not, stop and send me the output.
2. **Restart the app.** In the dashboard open **Settings → Restart**. The first start moves `state.db` to format 9 and makes a backup first. Wait for the dashboard to come back. You should see the Overview screen with no error banner. If it doesn't open, stop and send me the error. The backup is your way back.
3. **Make it check files.** First click **Pause uploads** at the top of the dashboard. Copy into `C:\Users\acapi\Documents\personal\Cedarwood\Testing\20261216\sizecheck` 3 to 5 photos that are already on Flickr but that FlickrSync didn't upload. On **Folders**, add that folder as **Upload once**. Make sure the computer is plugged in (checking can wait for power without saying so), then wait until the files are checked. Keep uploads paused and don't restart the app. After step 5, **Remove** the folder before you click **Resume uploads**.
4. **Read the log.** In PowerShell run:
   ```
   Select-String -Path "$env:APPDATA\FlickrSync\flickrsync.log" -Pattern "size lookup" | Select-Object -Last 20
   ```
   You should see lines like `size lookup item=… status=… size=… type=…`. **Only if the first command shows no lines**, also run `Select-String -Path "$env:APPDATA\FlickrSync\flickrsync.log" -Pattern "start" | Select-Object -Last 5` and send me both outputs.
5. **Send me the lines.** Paste the output of step 4. I compare each `size=` with the local file's real size. If `size=` is far below the local size, the cause is confirmed. `size=none` also counts: the check got no size to compare.
6. **Look at the screens that need a restart.** Check the waiting status (#222) and **Open full size** (#223) on one real file each. Tell me what you see.

**After step 5:** I propose the size-check fix (plan first, no code until you say go). Then comes section A of `docs/steps/EXTERNAL-DRIVE.md`.
