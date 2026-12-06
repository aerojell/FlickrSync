# Prompts for picking this up again

Copy one of these into a new Claude session after loading the kit (see `README.md`). Fill in anything in [brackets].

## Start or continue the build

> Read CLAUDE.md and docs/STATUS.md, then open only the docs/plan/ sections the next step needs (docs/PLAN.md is the index). Summarise where the project stands in a few lines, then propose how you'll do the next build step from STATUS.md. Wait for my go before writing code. After each step, run the tests, update STATUS.md, and stop for my review.

## Fix a bug

> Read CLAUDE.md and docs/STATUS.md. Bug: [what happened], expected: [what should happen], on [Windows/macOS/Linux], computer [name]. Attached: [log file / screenshot / steps]. First explain the likely cause and your fix, and check it doesn't break any rule in CLAUDE.md's safety list. Wait for my go, then fix it, add a test that would have caught it, run all tests, and update STATUS.md.

The log file is in the data folder: `%APPDATA%\FlickrSync\flickrsync.log` on Windows, `~/Library/Application Support/FlickrSync/flickrsync.log` on macOS, or `~/.config/flickrsync/flickrsync.log` on Linux.

## Add a feature

> Read CLAUDE.md and docs/STATUS.md, then open the docs/plan/ sections the feature touches (docs/PLAN.md is the index) and search docs/DECISIONS.md for related decisions. New feature: [describe]. Plan first: ask me about any real decisions (with a recommended default), then propose the changes to the plan section and the dashboard mockup. Don't write code until I approve. When it's built, update the plan section, DECISIONS.md and STATUS.md.

## Change the dashboard design

> Read docs/DESIGN.md and docs/mockup/MOCKUP.md. Recreate the dashboard mockup on a design canvas from the .dc.html files in docs/mockup/, then change [screen] to [describe]. The change goes in the mockup (and its Style guide screen if it is a new colour or component) and in DESIGN.md first; build it in the app only after I approve. Keep the plan's Dashboard section (docs/plan/18-dashboard.md) in step.

## Review the code for safety

> Read CLAUDE.md's safety rules. Review the code for anything that could modify existing Flickr items, delete or change local photo files, write the database into the Google Drive folder, exceed the API budget, or run commands from dashboard input. Report findings ranked by severity, with file and line.

## Look at the dashboard with data in every state

> Run `python docs/mockup/drafts/run_busy_demo.py` and tell me the address it prints (it builds fake data in a temporary folder and never touches my real data). Then check [screen or change] in it, in light and dark, against docs/DESIGN.md, and report before changing anything.
