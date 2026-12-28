---
description: Fix a bug, with a test that would have caught it
argument-hint: "[what happened, expected result, OS, computer, log or steps]"
disable-model-invocation: true
---
Read CLAUDE.md and docs/STATUS.md. Bug report: $ARGUMENTS

Before proposing a fix:
- Run `git status`. If it isn't clean, stop and tell me.
- Check it isn't already fixed (the code, every branch) or decided (docs/KNOWN-ISSUES.md, docs/DECISIONS.md, docs/archive/).
- Before saying what the app is doing, read its real state (log, database, the running app with GET requests; all read only). The docs can be out of date.
- Make one branch for this bug from `main` (#275). A bug only in unreleased code is fixed on a branch from that code's branch.
- Reproduce it in a test that fails, or from the real log or database (read only). If you can't, say so and don't guess.

Then explain the cause and your fix, and check it breaks no rule in CLAUDE.md's safety list. If it changes a rule, list what relied on the old answer: stored results, states treated as final, anything read only once. Wait for my go.

After my go:
1. Fix it, with a test that would have caught it, and run all tests.
2. Prove each new test can fail: break the code it guards, one edit at a time, see it fail, and undo that edit by editing it back (`git restore` is blocked). Then run the tests again.
3. Update the docs as CLAUDE.md says.
4. Build the review pack and run the code-reviewer agent (.claude/agents/code-reviewer.md says how). If part of this fix is already committed, compare with the commit it started from. Show me the findings and wait before fixing any; after fixes, repeat 1 and 2 for what changed.
5. Show me the diff, and ask before committing.

The log file is in the data folder: `%APPDATA%\FlickrSync\flickrsync.log` on Windows, `~/Library/Application Support/FlickrSync/flickrsync.log` on macOS, or `~/.config/flickrsync/flickrsync.log` on Linux.
