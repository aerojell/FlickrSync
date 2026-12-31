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

- **Fonts are bundled** (Inter, Space Grotesk, JetBrains Mono, in `flickrsync/fonts/`) and served by the app. Never default to system fonts, link a font host, or remove a bundled file; a new font file gets its licence text beside it (`docs/DESIGN.md` Type).
- **To look at the dashboard with data in every state,** run `python docs/mockup/drafts/run_busy_demo.py` (fake data, never the real folder). Check a UI change there, in light and dark, before saying it is done.
