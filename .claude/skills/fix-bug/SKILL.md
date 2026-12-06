---
description: Fix a bug, with a test that would have caught it
argument-hint: "[what happened, expected result, OS, computer, log or steps]"
disable-model-invocation: true
---
Read CLAUDE.md and docs/STATUS.md. Bug report: $ARGUMENTS

First explain the likely cause and your fix, and check it doesn't break any rule in CLAUDE.md's safety list. Wait for my go, then fix it, add a test that would have caught it, run all tests, and update the docs as CLAUDE.md says.

The log file is in the data folder: `%APPDATA%\FlickrSync\flickrsync.log` on Windows, `~/Library/Application Support/FlickrSync/flickrsync.log` on macOS, or `~/.config/flickrsync/flickrsync.log` on Linux.
