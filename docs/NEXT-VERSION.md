# Next version: ideas and parked items

Things that are **not** in the current build order (`docs/plan/22-build-order.md`) but may be worth doing later. Nothing here is agreed. An item moves into the plan only after the user approves it, and then it gets a `DECISIONS.md` entry. Delete an item when it is built or rejected.

Each item: what, why, cost or catch, and where it came from.

## Dashboard

- **"Last asked" time on each paired app** (Settings › Your other photo apps). Shows when the app last called the local API, or "Waiting for changes now" while its change feed is open. Helps spot an app that has gone quiet, or a token still in use that you meant to revoke.
  - Catch: a UI change, so mockup first. Memory only (resets on restart) needs no storage. Saving it in `state.db` needs a write limit in the plan, for example at most one write a minute per app.
  - Suggested timing: a small step once a real app is paired. Raised in the 9e-2b proposal, 9 Dec 2026.
- **Deferred design work** from decision #116: the *Now uploading* card, the estimate card's stat tiles and per-day strip, and progress bars on the Computers rows.

## Local API

- **Follow a requested file that a local app later moves or deletes** (today it becomes a Problem). Open question in `STATUS.md`; decision #180.
- **Show a pairing request outside Settings** (open question from decision #178).

Bugs are in `docs/KNOWN-ISSUES.md`, and checks you still owe are in `docs/STATUS.md` (*Waiting on you*). They are not repeated here.
