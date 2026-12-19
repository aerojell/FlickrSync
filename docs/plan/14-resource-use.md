## Resource use

- Runs at below-normal process priority.
- Four background threads that sleep when idle: drive watcher, catalog sync, shared-folder sync (heartbeat, ledgers, claims), uploader (up to four uploads at once). Backups run as a scheduled job on the catalog-sync thread, copying the database in small steps. **A job stuck in a call to the system** (a drive that does not answer) would hold up every job after it in its thread; a **watchdog** on a thread of its own (once a minute, decision #243, so a stuck job anywhere cannot stop it) writes to the log, once, a job that has run for 5 minutes with the last calls of its thread, and a folder that has waited 2 minutes for its first scan with the jobs running then. It changes no work. A first scan, a rescan or a full scan is logged at its start and end; one a few seconds long on a watched folder is not.
- See *Efficiency* for scanning, network and dashboard savings.
- The time estimate is recalculated every 5 minutes from a few small queries.
- Optional upload speed cap.
- Small pauses while scanning very large drives.

### Engine scheduling (`engine.py`, step 5d)

`engine.py` only decides *when* the existing modules' methods run. It never calls Flickr or touches photo files itself.

| Thread | Runs | Sleeps until |
|---|---|---|
| **Drive watcher** | Quick and full rescans on the *This computer* intervals; drive plug and unplug (`drives.py`); `LocalApps.release()` when hashing pauses. A scan stops between subfolders when asked. | A scan is due or a drive changes |
| **Catalog sync** | Catalog refresh (at most every 5 minutes), the weekly re-read, snapshots, `RemoteApps.poll` and `LocalApps.poll` every 15 minutes (once the library has been read). Backups join this thread in step 6. | The next job is due |
| **Shared-folder sync** | Heartbeat (on change at most once a minute, otherwise every 4 minutes), `Decisions.poll`, `PeerLedger.poll`, claim clean-up, shared settings, the API budget, and the Known drives list (every 15 seconds; the system is asked about drives only while there is something to offer, and each answer is kept for 10 minutes) | The next job is due |
| **Matcher and uploader** | The matcher once the catalog is ready; hashing of files in Review (low priority, so decisions can find them); `recover_interrupted` at start-up and every few minutes while any file is *Uploading*; up to 4 upload workers (the limit comes from `Parallelism`) looping on `claim_next`, `settle` and `upload_next` | The queue is empty or a pause condition holds |

- **One loop per thread:** run the jobs that are due, then sleep until the next due time or until woken by an event (a drive change, a new setting, stop). There is no general scheduler class.
- **Pause conditions** are answered by one function, `pause_reason()`: login rejected, account full, shared folder unreachable, cloned computer ID, setup unfinished, recovery running, or the user's own pause. While it returns a reason, the upload workers take no new file; an upload already running finishes. The dashboard banner (step 9) shows the reason.
- **Errors:** a job that raises is logged as an Activity event and retried with back-off; it never ends its thread. Three failures in a row show a Problem.
- **Start and stop:** `start()` and `stop()`. Stopping lets running uploads finish, closes each thread's database connection and releases the lock. Each thread has its own connection (`db.py`).
- **Bounded hand-over:** threads pass work through bounded queues, never lists of callbacks.
- **Testable time:** the clock is injected and `tick()` runs the due jobs once, so tests are deterministic and the simulation can drive several engines.
- **Heavy jobs wait for power (decision #77).** One gate, `heavy_ok()`, holds the full rescan, the weekly re-read, snapshot building, `hash_review` and HEIC conversion while the computer is on battery. It's the same rule backups already follow, including the exception: a job that is badly overdue (backups: the last good one over 6 hours old) runs anyway. Uploads themselves aren't held. Power state: Windows `GetSystemPowerStatus`, macOS `pmset -g batt`, Linux `/sys/class/power_supply`; a computer with no battery, or whose state can't be read, counts as on power.
- **After sleep or a long gap.** If more than 2 minutes pass between ticks (sleep, hibernation, a clock change), due times are recomputed and the jobs that became due run one at a time, a few seconds apart, not all at once. Claims expire by wall-clock time, and the call counter and upload-speed windows already cope with a gap.
- **Logging.** The standard `logging` module, INFO by default, in the 5 × 5 MB rotating file; `--debug` or `FLICKRSYNC_DEBUG=1` adds detail. There is no Settings option for it. Decision #227 adds three things, all as `key=value` pairs so they can be read by a program later: (1) **a line for each picture comparison** (item ID, HTTP status, bytes, score; **never the address**, which holds the original's secret); (2) **a line for each file that goes to Review, is skipped as a possible match or is ruled out by picture or size** (name, rule, candidate, the sizes, dates and dimensions compared, where each size came from), with the same facts in `match_notes` (*Database design and footprint*); clear matches are written at DEBUG only; (3) **a header at each start**: FlickrSync version, Python version, system, computer ID, the matching-rule number, the `state.db` format and the settings that change matching. Never in the header or a line: tokens, secrets, the names list, folder paths.
- **Memory watch (5e, decision #78).** With a `MemoryWatch` the `memory` job (shared-folder thread, every minute) asks for a restart as described in *Memory*. Upload workers are counted while inside the upload step, so "idle" means none is.
- **Not in the engine:** the process re-launch after `restart_ready` (step 8/9), the server (step 9), backups (step 6), the Setup flow (step 8).

