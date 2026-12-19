# Tasks that need no photos

Listed 16 Dec 2026, for working away from the external drive. Statuses are updated as we go: **Not started**, **In progress**, **Waiting on you**, **Done**.

| # | Task | What you do | Status |
|---|---|---|---|
| 1 | Prepare the version 1.0 release, starting with the README | Approve an outline, then review the text | In progress: README done |
| 2 | Fix the top banner saying **Ready** while files are still unchecked, with nothing saying checking waits for power (`NEXT-VERSION.md`) | Approve the wording and mockup | Not started |
| 3 | Check screens by eye with the demo's fake data (the *By eye* list in `STATUS.md`) | Open `Start busy demo.cmd` and say what looks wrong | Not started |
| 4 | Settle the open API questions (#178, #180) | Say "keep", or ask about them | Done: kept (#255) |

## Task 1: the parts of the release

From *Build order* in `docs/plan/22-build-order.md`. The release itself still waits for the real-service checks and the trial on your two computers, which need photos.

| Part | Status |
|---|---|
| README | Done |
| Flickr notice in the dashboard (the API terms ask for it prominently in the app; mockup first) | Not started |
| Version 1.0.0 (`VERSION` says 1.0.0) | Done |
| Migrations | Not started |
| Slow tests (`python tools/run_tests.py --slow`) | Not started |
| Tag | Not started, waits for the trial |

## Task 1: README outline

Written for someone installing it for the first time. The version stayed 0.1.0, with the "work in progress" note, until the trial passed; it is now 1.0.0. Outline approved and written.

1. What it is
2. Safety, corrected for the shared Names to remove list
3. Requirements
4. Install
5. Adding a second computer
6. Update and go back
7. What it won't do, and what to watch for
8. Features, shortened
9. Screenshots (the mockup images, labelled as such)
10. For developers: project documents and tests
11. **How this was built:** with Claude, with you making the decisions and testing it
12. **Flickr notice:** not endorsed or certified by SmugMug (check the wording in Flickr's API terms first)
