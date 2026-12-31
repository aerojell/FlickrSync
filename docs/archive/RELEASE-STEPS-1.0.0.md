# Release 1.0.0: your steps

Follow these as written. If a step has to change, this file is changed first and you are told what changed.

**Written 19 Dec 2026 (yes from you, decisions #252 and #253).** Do these only after the external drive trial (`EXTERNAL-DRIVE.md`) has finished.

**Shell:** PowerShell, in the code folder. Steps marked **(me)** I do myself.

**Left out of version 1 (decision #253):** Drive's old versions, start at login after a sign-out, and the screen checks that were step 3 of the first draft (#228 **Open full size** on HEIC and TIFF, the by-hand checks and the by-eye screens). They are in `docs/NEXT-VERSION.md`, *Checks left out of version 1*.

**Rule for every step:** at each **STOP**, do what it says, then wait for my reply before the next step. Don't summarise a result; paste the text.

1. **(me)** Read `docs/STATUS.md`, `git status -sb` and `gh run list --limit 3`. Everything must be committed, pushed and passing.
   **STOP:** say "trial done" once the drive trial is finished and you've decided what to clean up.

2. Do the Drive space check on the real Drive (`G:`) from `docs/REAL-SERVICE-CHECKS.md`.
   **STOP:** paste what it showed, as that file asks.

3. **(me)** Run the slow tests: `py -3.14 tools/run_tests.py --slow`. I send the output to a file and read the end. Any failure stops the release.

4. **(me)** Change the version to 1.0.0 in `VERSION`, `README.md` line 5 (remove "work in progress" and "isn't released yet") and `docs/TASKS-NO-PHOTOS.md`. Run `py -3.14 tools/run_tests.py`. Show you `git diff`.
   **STOP:** say "yes" if the diff is right.

5. **(me)** Write `docs/DECISIONS.md` and `docs/STATUS.md` as they will read after the release.
   **STOP:** say "commit".

6. In Settings, press **Restart**. Look at the Settings page and the bottom of any page.
   **STOP:** paste the version line (it should say 1.0.0) and the footer text.

7. **(me)** Write the release notes in `docs/RELEASE-NOTES-1.0.0.md`: what FlickrSync does, the safety rules, what it won't do (from the README and `KNOWN-ISSUES.md`), and the checks left out of version 1. I check the text for keys, account IDs, names and photo details, since the repository is public, and show it to you.
   **STOP:** say "yes" if the notes are right.

8. **(me)** Commit the notes and push `main`, so the tag will include them. Needs your "commit".
   **STOP:** say "commit".

9. Make the tag. This is outward-facing, so I ask first: `git tag -a v1.0.0 -m "FlickrSync 1.0.0"`, then `git push origin v1.0.0`.
   **STOP:** say "tag it".

10. **(me)** Create the GitHub Release from the tag with the same text as the notes file. This is outward-facing, so I ask first: `gh release create v1.0.0 --title "FlickrSync 1.0.0" --notes-file docs/RELEASE-NOTES-1.0.0.md`.
   **STOP:** say "publish it".

11. **(me)** Check the GitHub run for the tag's commit. If it fails, I say so and don't claim the release is done.
