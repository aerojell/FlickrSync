# Lessons

At most 3 bullets per session, added by `/wrapup`, only when something slowed us down or worked well. Keep the file under 6 KB: merge or drop old bullets.

- **Worked well:** pushing a throwaway branch to run the tests on all three systems before merging found a real Python 3.10 bug (`tarfile` `compresslevel`) and 10 tests that only passed on Windows. Do this before relying on any cross-platform claim.
- **Worked well:** `tools/ci_annotate.py` turns failed tests into GitHub annotations, which can be read without signing in. Without it, a failing run is a black box, because the logs need a login.
- **Slowed us down:** editing files with a Python heredoc when the text holds backslashes (`\n`, line continuations, Windows paths) failed in two sessions, and once an edit half-applied. Use the Edit tool for text with backslashes, and check `git diff` after a scripted edit.
- **Worked well:** splitting a module with a script that moves whole blocks, then lists every old line missing from the new files. It shows at a glance that nothing was lost. Try it for the `dashboard.html` split.
- **Watch for:** when moving code, a `mock.patch` on a re-exported name no longer reaches the callers in the new module, and the test can still pass. Patch the module that looks the name up.
