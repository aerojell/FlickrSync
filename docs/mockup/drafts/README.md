# Dashboard restyle draft (30 Nov 2026, decision #115)

**Applied on 1 Dec 2026 (decision #116): the approved tabs are now in `flickrsync/dashboard.html`. This folder is kept for reference only; the app's file is the one to change.**

`dashboard-restyle.html` is a copy of `flickrsync/dashboard.html` with every tab except Setup restyled to the mockup's look (shell, Overview, Folders, Review, Skipped, Backups, Settings), following `docs/DESIGN.md`. **It is a draft for your approval, not the app.** The app's `flickrsync/dashboard.html` is changed only after you approve a tab.

- Differences from the app's file: the stylesheet is replaced (design tokens first); the header and tab bar markup; the helpers `icon()` and `pageHead()`; `mountOverview` and its cards; the Skipped, Review, Backups and Settings tab layouts; and one bug fix: the Skipped reason chips needed `...d.reasons.map(...)` (without the spread they showed "[object HTMLButtonElement]").
- To look at it: put it in a copy of the repo as `flickrsync/dashboard.html` and run the demo app (`docs/STATUS.md` says how). Do not run it inside this repo's `flickrsync/` folder.
- `screenshot-tabs.js` is the small Chrome DevTools script used for the screenshots: start headless Chrome with `--remote-debugging-port=9333`, then `TAB=Review node screenshot-tabs.js out.png` (`DARK=1` for dark, `MAXH=1500` to crop).
- The screenshots page is private: https://claude.ai/artifact/TPKzQQ3U2XssmbtSZvLmSW

- `run_busy_demo.py`: the easy way to look at the busy demo. `python docs/mockup/drafts/run_busy_demo.py` builds the demo data the first time, starts FlickrSync on it and opens the dashboard (Ctrl+C stops it; `--reset` rebuilds it).
- `seed_busy.py`: builds a throwaway "busy" data folder (folders in every state, Review, skipped, problems, activity) to look at every dashboard state. Usage: `python seed_busy.py <empty folder>`, then `FLICKRSYNC_DATA=<empty folder>/data python run.py --no-browser`. It never touches the real data folder.
- `render-mockup.js`: turns the `.dc.html` mockup files into plain HTML so they can be screenshotted without the canvas: `node render-mockup.js <mockup folder> <out folder> Main Folders Review Skipped Backups Settings Setup`, then take a full-page screenshot at 1440 wide (this is how `docs/screenshots/` is made; the README images are cropped to 1560 to 2160 px tall).
- `Start busy demo.cmd` (in the FlickrSync folder): double-click it, or run it from a terminal, to start the demo in one step (`--reset` rebuilds the data). It picks a Python that has Pillow, which building the demo data needs.
