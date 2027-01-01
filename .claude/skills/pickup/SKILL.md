---
description: Bring a new session to where the last one stopped (reads STATUS.md, the last log line, the lessons, git and CI; changes nothing)
argument-hint: "[optional: a topic to focus on]"
disable-model-invocation: true
---
Bring this session to the state the last one ended in. Read and report only: change no file, write no code, commit nothing and start no step. Keep it cheap: search first, read only the part you need (`offset` and `limit`), and send long command output to a file and read the tail.

1. **Where the project stands.** Read `docs/STATUS.md` in full (it is one page). CLAUDE.md is already loaded.
2. **What the last session did.** Read the last line of `docs/session-log.md` (search for the date, or read the end of the file). Then read `docs/lessons.md` in full (one page) and keep to it in this session. Older lessons are in `docs/archive/`; search there only for the topic at hand.
3. **The real state of the repository.** Run `git status -sb`, `git log --oneline -5` and `gh run list --limit 3` (if `gh` fails, say so and go on). Compare with STATUS.md: uncommitted files, commits not pushed, and whether the run for the last push passed, failed or is still running. Say if STATUS.md no longer matches what you find. Also run `git branch --no-merged main` and name any branch that holds work STATUS.md doesn't mention. Before saying what the app is doing, read its real state (log, database, the running app with GET requests; all read only).
4. **What STATUS.md points to.** Open only what its *Pick up here* and *Waiting on you* name:
   - **A file in `docs/steps/`:** tell me which step I am on and copy the steps word for word, as CLAUDE.md says ("Steps I carry out myself"), with each STOP that asks me to paste a result. Check them against the code and other docs and list any difference (command, flag, button name, shell) with its file. Do not fix it.
   - **A decision (`#N`):** find it in `docs/DECISIONS.md` (search, then read that entry only).
   - **A plan section:** open that file in `docs/plan/` only, never the whole plan.
5. **The checks listed under *Next* ("Check these first").** List each one with what has not been run or seen. Run only the ones that need no one but you (for example `gh run list`) and report the result.
6. **Report in about 15 lines:**
   - where we left off, in plain words;
   - what is committed, uncommitted and not pushed, and the state of the last GitHub run;
   - the checks to do first;
   - what is waiting on me (real decisions, each with a recommended default);
   - the lessons that bear on the next action (at most 3, one line each), and any cause that appears twice in `docs/lessons.md` and is not a rule yet;
   - the next action you propose, and why, after checking it isn't already built (every branch) or decided.

   If a server change was made last time, remind me to restart FlickrSync (**Settings → Restart**) before testing it.
7. **Stop** and wait for my go. Don't start work from the report on your own.

Focus requested (may be empty): $ARGUMENTS
