# Releasing a version: your steps

Follow these as written. If a step has to change, this file is changed first and you are told what changed.

**Written 27 Dec 2026 (yes from you, decision #289).** The 1.0.0 steps are kept in `docs/archive/RELEASE-STEPS-1.0.0.md`.

**This release (fill in here only):**
- `VERSION` = …
- `PREVIOUS` = …
- `BRANCH` = `release-<VERSION>`
- `DATE` = YYYYMMDD
- `SECOND` = the code folder on your other computer

When copying a step, I replace `<…>` with these values and change nothing else.

**Shell:** PowerShell. Steps marked **(me)** I do myself. Results go in `docs/releases/<VERSION>.md` on the release branch. Your real app's code folder stays on `main`.

**Rule for every step:** at each **STOP**, do what it says, then wait for my reply before the next step.

## A. Checks

**1. (me)** Read `docs/STATUS.md`, `git status -sb`, `git fetch` and `gh run list --limit 3`. Then `git -C "C:\Users\acapi\Documents\personal\Cedarwood\FlickrSync" worktree list`. If a folder there already has `<BRANCH>`, it is the release folder: `DATE` is the date in its path, and nothing is added. If none has it, make the release folder:

```
git -C "C:\Users\acapi\Documents\personal\Cedarwood\FlickrSync" worktree add "C:\Users\acapi\Documents\personal\Cedarwood\Testing\<DATE>\release" <BRANCH>
```

**2. (me)** Write the scope in one line. List every known issue (`KNOWN-ISSUES.md`, its detail file, `KNOWN-LIMITS.md`, *Open bugs* in `STATUS.md`) as **fix**, **defer** or **known limit**.
**STOP:** say "yes", or paste the lines to change.

**3. (me)** For each promised change, show what writes it, what reads it, what calls it and which test covers it. A missing one goes back to step 2.
**STOP:** say "yes".

**4. (me)** Check the trial steps file. List each step not passed, with my recommendation.
**STOP:** for each, say "run", or "skip" and why. A "run" step is finished before step 5.
**Plug in:** needed for step 5 if the database format changed.

**5. (me)** Compare `v<PREVIOUS>` with `<BRANCH>` for database format numbers and tables, and for new files or stored keys. Say what `<PREVIOUS>` would do with each.
- **Unchanged:** record the commands and their output as the proof.
- **Changed:** **Plug in.** Write upgrade steps into the results file for your yes, then run them: install `v<PREVIOUS>` in `Testing\<DATE>`, upload to the test account, quit, switch that copy to `<BRANCH>`, start it on the same data. Pass: a backup is made, the counts match, nothing uploads again.

**STOP:** say "yes".

**6. (me)** For everything new that waits, counts or pauses, say what a restart and a database restore do to it.
**STOP:** say "yes".

## B. Release

**7. (me)** Merge `main` into the release branch. In conflicts, both sides' text is kept.

```
git -C "C:\Users\acapi\Documents\personal\Cedarwood\Testing\<DATE>\release" merge main
```

**STOP:** say "commit".

**8. (me)** Set the version in `VERSION` and `README.md`. Write `docs/RELEASE-NOTES-<VERSION>.md`, including how to update. Write `docs/DECISIONS.md`, `docs/STATUS.md` and the known issues as they will read after the release. Check for private data, then show you the diff and notes.
**STOP:** say "commit".

**9. (me)** In the release folder, run `py -3.14 tools/run_tests.py`, then `py -3.14 tools/run_tests.py --slow`. Have any code changed since the last review reviewed. A failure or finding stops the release; after a fix, repeat this step.

**10.** Push the release branch (it becomes public).
**STOP:** say "push branch".

```
git -C "C:\Users\acapi\Documents\personal\Cedarwood\Testing\<DATE>\release" push -u origin <BRANCH>
```

I wait for the GitHub run. It must pass.

**11.** Quit your real FlickrSync (**Settings → Quit FlickrSync**).
**STOP:** say "closed".

**12. (me)**

```
git -C "C:\Users\acapi\Documents\personal\Cedarwood\FlickrSync" merge --ff-only <BRANCH>
```

If this is refused, `main` has moved: go back to step 7.

**13.** Double-click `C:\Users\acapi\Documents\personal\Cedarwood\FlickrSync\Start FlickrSync.cmd`.
**STOP:** say "started". I read the version and the cards. If they're wrong, nothing is pushed; I give you the command to put local `main` back.

**14.** Push `main`. People can update from this moment.
**STOP:** say "push main".

```
git -C "C:\Users\acapi\Documents\personal\Cedarwood\FlickrSync" push origin main
```

I wait for the run. If it fails, go to D.

**15.** Tag.
**STOP:** say "tag it".

```
git -C "C:\Users\acapi\Documents\personal\Cedarwood\FlickrSync" tag -a v<VERSION> -m "FlickrSync <VERSION>"
```

```
git -C "C:\Users\acapi\Documents\personal\Cedarwood\FlickrSync" push origin v<VERSION>
```

**16.** Publish.
**STOP:** say "publish it".

```
gh release create v<VERSION> --verify-tag --title "FlickrSync <VERSION>" --notes-file docs/RELEASE-NOTES-<VERSION>.md
```

**17. (me)** Check the tag's GitHub run and the release page. The release isn't done until both are right.

## C. After

**18.** On the other computer, quit FlickrSync, then run this:

```
git -C "<SECOND>" pull
```

Then double-click `<SECOND>\Start FlickrSync.cmd`.
**STOP:** say "updated". I check its version on this computer's Computers card.

**19. (me)** For each open branch, merge `main` into it and run its tests. Show you the result.
**STOP:** say "commit".

**20. (me)** List the finished branches and the release folder, and give you the commands to remove them.
**STOP:** say "done" or "keep".

## D. Going back (after `main` is pushed)

No force push, and a pushed tag is never moved. Uploads already made stay on Flickr.

**21.** Quit FlickrSync on every computer that updated. Don't just pause: an older version may not keep the pause.
**STOP:** say "closed".

**22. (me)** Say whether a small fix forward or going back is safer. If the database was upgraded, say which backup each computer would restore.
**STOP:** say "fix" or "go back".

**23. (me)** On a new branch from `main`, either fix the fault, or restore the `<PREVIOUS>` code in a new commit. Either way it gets the next version number, never an old one. Run steps 8 to 18 for it.

**24. (me)** Add "Don't use this version" to the bad release's notes.
**STOP:** say "publish it".

**25. (me)** After going back, record the removing commit on the fix branch as already merged (as in #271), so the work isn't lost at the next merge.
