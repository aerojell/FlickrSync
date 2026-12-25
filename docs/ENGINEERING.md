# FlickrSync: engineering rules

Imported by `CLAUDE.md`, and just as binding.

## Install, update, versions

- Users install with `git clone` (or a zip) and update with `git pull` + restart (PLAN.md -> *Installing and updating*). Never assume an installer.
- **Code and data stay apart.** Nothing the app writes goes into the code folder.
- **Database migrations only move forward.** A backup is made before each one, and an older version must refuse a newer database and offer that backup.
- **Versions:** bump the single repository version for every release. Format changes follow the spec's *Versions* rules. A computer that sees a newer *major* format pauses uploads.

## Technical constraints

- **Python 3.14+, standard library only.** The one optional dependency is `pillow` + `pillow-heif` (HEIC to JPEG), installed only into FlickrSync's own venv in its data folder, imported only when first needed. The one outside program is **ffmpeg**, required for video (decision #267): one pinned LGPL build that Setup downloads into `<data>/ffmpeg/`; never imported, only run, and never in the code folder. The start-up files check for Python 3.14+ first.
- **Windows for version 1;** macOS and Linux are for a later version (decision #191). Their code stays: don't remove it, and don't spend work on it. Still use `pathlib` and `os.path`; never hard-code path separators. Writes are atomic (temporary name, then rename).
- **Fonts are bundled** (Inter, Space Grotesk, JetBrains Mono, in `flickrsync/fonts/`) and served by the app. Never default to system fonts, link a font host, or remove a bundled file; a new font file gets its licence text beside it (`docs/DESIGN.md` Type).
- **Dashboard security:** bind to 127.0.0.1 only, check the Host header, require a custom header on every POST.
- **Footprint, memory and efficiency:** follow PLAN.md -> *Database design and footprint*, *Storage*, *Memory*, *Resource use* and *Efficiency*. Any new table, column, file, queue or cache needs a size, a limit and a clean-up rule there before it is built. The size-budget, footprint and soak tests must keep passing.
- **Code layout:** PLAN.md -> *Files*.

## Testing

- Run the quick tests with `python tools/run_tests.py` (they include the document check; `python -m unittest discover -s tests` runs the same tests one at a time). Use Python 3.14 (`py -3.14` where `python` is older). A name runs just those files: `python tools/run_tests.py uploader`. Add new tests alongside the code you change.
- Run the slow soak and footprint tests too, with `python tools/run_tests.py --slow`, before a release and after changes to the engine, storage or sharing.
- **Tests never call the real Flickr API or download ffmpeg.** Use the fake Flickr client and the fake download. Multi-computer behaviour is tested with simulated computers sharing a temp folder.
- The safety allowlist test and the database size-budget tests must always pass.
- **Check that a test can fail.** Also assert the case where the code does act, patch the module that looks a name up (not one that re-exports it), check that a promised function has a caller, and stop the real engine in a test that sets what it reads.
- **Check the GitHub run of the last push at the start of the next session,** without waiting for it after the push (decision #177). Results differ by system (file order, no screen, folders the running app also makes), so before relying on a cross-platform claim, run it there, on a throwaway branch if need be (the user deletes it afterwards; Claude can't, #280).
- **To look at the dashboard with data in every state,** run `python docs/mockup/drafts/run_busy_demo.py` (fake data, never the real folder). Check a UI change there, in light and dark, before saying it is done.

## Before any commit: nothing private goes to GitHub

The repository is public (decision #230). Before every commit, check changed and new files for keys and tokens, data files (logs, databases, login files, reports, photos) and personal details (email addresses, account IDs, real names, photo names or places, screenshots of real data). Never print a secret. Say what you found, or that you found nothing; ask about personal details. `.githooks/pre-commit` (`tools/check_secrets.py`) blocks known shapes; never skip it with `--no-verify`. Once per clone: `git config core.hooksPath .githooks`.
