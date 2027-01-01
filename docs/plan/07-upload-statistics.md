## Upload statistics and time estimate

**Stored in the local SQLite database** (compact layout per *Database design and footprint*). A database makes rolling 7- and 14-day windows, per-day totals and weighting simple queries, and it survives restarts.
- `upload_stats`: one row per processed file. It records:
  - Time, file kind, size and outcome (uploaded / already on Flickr / other skip / error)
  - Seconds spent hashing, checking, uploading and waiting for Flickr to finish processing
  - The upload speed cap in force at the time
- `activity_hours`: one row per hour with seconds spent:
  - running and uploading
  - running with nothing to do
  - paused (by you, setup, problem)
  - waiting for API allowance
  - waiting for the shared folder
  - not running (computer asleep or off, worked out from gaps between ticks)
- Raw `upload_stats` rows are kept for 14 days, then rolled into one row per day per kind (kept for a year). `activity_hours` is kept for 90 days. The estimate uses the last 7 days of `upload_stats` and the last 14 days of `activity_hours`.
- **How `activity_hours` is filled** (`stats.ActivityClock`, decision #82). The engine reports what the app is doing about every 30 seconds (running, idle, paused, waiting for allowance, waiting for the shared folder). The seconds since the previous report are booked to the previous state, split at hour boundaries. A gap of over 2 minutes (asleep, off, app closed, including across a restart) is booked as *not running*. Held in memory and written every 5 minutes and at shutdown, so a crash loses at most 5 minutes.

**History used.** Two windows, because the two things being measured change differently:
- **Upload speed** (time per file, per kind): the last **7 days**, with newer data counting more (half-life of 2 days), so a network change or new speed cap shows up quickly.
- **Running time** (how often the computer is on and able to upload): the last **14 days**, all days counted equally. That covers two full weeks, so a weekly routine (a laptop closed at weekends, a desktop used only on workdays) is averaged fairly instead of swinging the estimate after a weekend.
- With less history than a window, all history so far is used, and the card says how much (e.g. "Based on 5 days 18 hours of history"). Going beyond 14 days was rejected: old habits would keep skewing the estimate after they stopped being true.

**What's left.** Only files on drives that are plugged in now and still waiting, from both watched and upload-once folders:
- **Left to check:** count and total size of pending files.
- **Expected to upload:** files not yet checked × the share of recently checked new files that actually needed uploading (the rest turned out to be already on Flickr or skipped), plus files that were already checked and are waiting, which all upload. Photos and videos are counted separately, because their sizes and match rates differ. A kind with under 20 recent rows uses the overall share; with no rows at all the share is 1.
- *Left to check* counts files that are waiting to be checked, waiting to upload, settling a claim or uploading. Files claimed by another computer (skipped as such), Problems and files in Review are excluded; Review is listed separately.

**How long it takes.**
1. **Upload time per file** is modelled per kind (photo / video) as *fixed overhead + size ÷ speed*. Both numbers are fitted from the 7-day `upload_stats` rows (weighted least squares; a kind with under 3 uploads uses both kinds together; a degenerate fit falls back to total time ÷ total bytes), so many small photos and a few big videos are both estimated well. If the speed cap is lowered, the cap is used instead of the measured speed (the time can't be shorter than expected bytes ÷ the cap).
   - **Parallel uploads.** Per-file times add up to more than the clock time when up to 4 uploads run at once, so the sum is divided by the *concurrency* seen in the last 7 days: total per-file seconds ÷ seconds running (between 1 and 4).
   - **Checking time.** A file not yet checked also costs its recent average hashing and checking time.
2. **API limit.** The time can't be shorter than expected uploads × ~2 calls ÷ this computer's typical hourly allowance. Whichever of the two is longer wins.
3. **Running time.** From the last 14 days of `activity_hours`, unweighted: *running ÷ (running + paused + waiting for the shared folder + not running)*. Idle time (nothing to do, waiting for a drive or for Review) and time waiting for API allowance don't count against it (the allowance is already in step 2). Paused and off time do. Wall-clock estimate = active time needed ÷ running time.
4. **Range.** The estimate is repeated with the slower and faster quarter of recent hours (25th/75th percentile of hourly throughput) to give a likely range.

**When there isn't enough data.**
- **Fewer than 20 uploads, or under 1 hour uploading:** the files left and what is needed ("2 files left. A finish time shows after 20 uploads in a week and an hour of uploading."). No rough figure and no date (decision #302; before that a rough figure was shown, marked rough).
- **Under an hour of uploading left** (`SHORT_S`, decision #302): the uploading time ("About 5 min of uploading, while this computer is on"), not a date, on the estimate card, this computer's card and its upload-once folders. On a computer that is mostly off, a date would be days away for a few files.
- **Nothing left on plugged-in drives:** "Nothing left to upload". If files are waiting on unplugged drives, it says how long those would take once connected.

**Shown on the dashboard.**
- **Overview → "Estimated time to finish on this computer" card:**
  - The headline estimate ("About 1 day 8 hours"), a finish time ("Sat Nov 21, 11 PM") and a likely range
  - Progress: uploads done against expected uploads
  - Four facts: left to check, expected to upload (with the already-on-Flickr rate), upload speed (MB/s and files/hour), and running time %
  - **Uploaded per day:** the last 5 days on which something was uploaded, oldest first, each labelled with weekday, month and date (e.g. "Thu, Nov 19") so gaps are visible. Read from the per-day totals, which are kept for a year, so it works even after long gaps and never scans raw statistics. Days with no uploads are left out, even if they fall in between. Notes such as "paused 6 h", "started 2 PM" or "so far" for today. With fewer than 5 upload days, only those are shown. (This display is separate from the estimate, which still uses the last 7 calendar days.)
  - **Not included:** each unplugged drive with its own estimate once connected, and files waiting in Review
- **Overview → Computers card/table:** each computer's estimated finish, taken from its heartbeat ("est. finish Sat 11 PM", "nothing left to upload").
- The estimate is recalculated every 5 minutes and whenever a folder comes online or goes offline.

