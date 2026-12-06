---
description: Review the code against the safety rules
argument-hint: "[optional: files or area to focus on]"
disable-model-invocation: true
---
Read CLAUDE.md's safety rules. Review the code for anything that could modify existing Flickr items, delete or change local photo files, write the database into the Google Drive folder, exceed the API budget, or run commands from dashboard input. Focus (if any): $ARGUMENTS

Report findings ranked by severity, with file and line. Do not change anything.
