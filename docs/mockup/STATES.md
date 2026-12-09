# Notes on what the boards don't show

The screens themselves are listed in `MOCKUP.md`.

**Built dashboard compared with the mockup (decision #116).** The built Overview does not draw the mockup's *Now uploading* card, the estimate card's stat tiles and per-day strip, or the progress bars on the Computers rows: they need data the app does not produce yet, and are planned later as a feature. Settings keeps stacked fields (the mockup puts three across) and has no "Connected as" initials block or file-tree box for the Google Drive folder. Every choice in Settings is a pull-down menu, as in the mockup.

**Built (decisions #151 to #154):** **Your other computers**, **Forgotten computers** and the Flickr step wording (5c, 5f, 5g, 5h, 7c, 7e, 7f). Not drawn on the boards: the whole section is hidden with no other computers; the account column can also say *A different account* (seen in the last 30 days) or *Not connected yet*; and with the shared folder unreachable the buttons are off and a line says why. When only some computers are on the approved account, the step 5 refusal starts *Not all your computers are on this account.*

**Setup step 10's results (decision #158):** both Setup boards show what follows the check results after a run: a line saying the dry run is a sample (**A sample of 5 of 1,240 files waiting.** See the Folders, Review and Skipped tabs for the rest.), then the five files and what would happen to each. With five or fewer waiting the line reads **All 3 files waiting.** (**The only file waiting.** for one); with none waiting, **A sample of 5 files already handled.**

**Folder picker with no screen (Linux, decision #129):** the *Linux with no screen* board (decision #174) shows the terminal command in place of Browse, with no Check again button. Not drawn: once a location is saved, step 3 reads **To change it, close FlickrSync and run:** without `--create`; on another computer step 3's command has no `--create` and instruction 2 reads **Run the command below with the folder you picked on your first computer.**; Settings with no location reads **To choose it…**.

**Setup step 3 on Linux (decision #130):** its own instructions (a sync tool the user provides), the box reads "The shared folder is kept on this computer", and the folder list says "kept on this computer". The boards show the Windows wording only.

**Setup step 7 states not drawn (decision #167):** the board shows the usual case, the list taken from the shared folder. With no list there, the card shows the library read and its progress bar as on the first-computer board, then **214,382 items listed, read from Flickr.** After `run.py --import` it says **from LAPTOP's new-computer package**. With no name known it says **another computer's** list; a list made before this was remembered says only how many items.

**Setup step 7, restore states not drawn (decision #173):** with no other computer's copy, or after **Start upload now**, there is no box. A computer with no heartbeat shows only its newest backup. While the copy downloads the blue button reads **Getting the backup…**; a refusal is the card's error notice, and one found at the restart is an error notice at the top of the box (**The restore tried on <date> didn't work: <why>. Nothing was changed.**). The folders sentence is left out when none were added, and reads **The folder added here is replaced by…** for one. After the restart the box is gone and the card says **Restored on <date>: this computer carries on as OLD-DESKTOP.**

**Setup step 3 states not drawn (decision #137):** a **Change the Google Drive location?** notice (**Change location** / **Back**) when a different folder is chosen over a saved one, and "should be available offline" in the folder list until the box is ticked.
