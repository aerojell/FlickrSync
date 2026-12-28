---
paths:
  - "flickrsync/dashboard.html"
  - "flickrsync/ui/**"
  - "flickrsync/fonts/**"
  - "docs/mockup/**"
  - "docs/DESIGN.md"
  - "docs/plan/18-dashboard.md"
---

# FlickrSync: screen rules

As binding as `CLAUDE.md`.

- **The user reviews the UI closely** and often asks for small changes (a button, a text box, wording). Show the mockup (open the published canvas) when asked and after changes. Change the mockup and its docs first; build the screen only after "go". Apply a UI change everywhere it applies (for example every path box) and say which screens changed. If a change leaves a case with no way forward (for example no folder picker on Linux), raise it with a recommended default.
- A UI change goes into the mockup (and its **Style guide**, if it is a new colour or component) and `DESIGN.md` first, then the app. Never add a one-off colour, font size, radius or shadow to `flickrsync/dashboard.html` or `flickrsync/ui/`; if something doesn't fit a listed component, raise it as a design question.
- **Fonts are bundled** (Inter, Space Grotesk, JetBrains Mono, in `flickrsync/fonts/`) and served by the app. Never default to system fonts, link a font host, or remove a bundled file; a new font file gets its licence text beside it (`docs/DESIGN.md` Type).
- **To look at the dashboard with data in every state,** run `python docs/mockup/drafts/run_busy_demo.py` (fake data, never the real folder). Check a UI change there, in light and dark, before saying it is done.
