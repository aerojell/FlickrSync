# Plan: subagents review the limits while we do other work

**Status:** approved on 30 Dec 2026. All four subagents have finished; their verdicts are in `LIMITS.md`. No limit has been changed.

**Goal:** finish measuring (step 2 of `docs/LIMITS.md`) and recommend *keep / raise / lower / model* for each limit, size budgets first. No limit changes until you approve it.

**Four background subagents in all, one group each**
1. **Size budgets, storage, backups, memory:** starts from the real library of 332,697 against the modelled 200,000.
2. **Uploading and job timing:** pace, retries, claims, API budget and intervals, measured against the log.
3. **Matching and pictures:** thresholds, checked against your real match notes and Review decisions.
4. **Local API, dashboard, other apps, setup and video:** mostly modelled, as no real app has called the API.

**Data they use**
- Copies of `state.db`, `catalog.db` and the log in this session's scratchpad. I already made these, read only, before you stopped me.
- The code on `main`; video limits are read from `video-support` with `git show`.
- The shared Drive folder: file names and sizes only, so nothing is downloaded.

**Rules for each subagent**
- No repo edits, branch switches, commits or deletions.
- No Flickr calls, downloads, app starts or test runs, so the trial isn't disturbed.
- Reports hold totals and timings only: no photo names, places or account details.
- Too costly to measure: say what it would cost and what a lower value would miss.

**While they run:** we carry on with trial step 22 onwards. The session has to stay open.

**When they finish**
- I check the key numbers myself, then add verdicts to `docs/LIMITS.md` on `main`, uncommitted.
- You get one list of the proposed *raise* and *lower* changes, each with a recommendation.
- Approved changes are planned separately (plan section, decision, then code on a branch).

**Order:** subagent 1 (size budgets) runs alone first. The other three start only after you've seen its result and what it cost, and say go.

**Briefs and results**
- Each brief is complete on its own: files to read, its group of limits, the rules above and what "done" means.
- Each writes only its own findings file in `C:\Users\acapi\Documents\personal\Cedarwood\Testing\20261230`, adding a short line after each group it measures.
- Only Claude edits `docs/LIMITS.md`. Results are claims until the numbers behind each *raise* or *lower* are rechecked.

**Safety and running**
- "Read only" is an instruction, not a lock: `git status` is checked when each one finishes.
- Read any approval prompt as carefully as one from the main session.
- Keep the session open and the computer awake and plugged in.
- Subagent 4 uses a cheaper model (Haiku); the others use the session's model.
- A short note when each one finishes; no timed updates. Ask any time, or type `/tasks`.

**Cost:** each subagent starts cold, so this uses noticeably more tokens than doing it inline, from the same usage allowance.
