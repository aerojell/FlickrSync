---
description: Start or continue the next build step
argument-hint: "[step, e.g. 9d-4; leave empty for the next one in STATUS.md]"
disable-model-invocation: true
---
Read CLAUDE.md and docs/STATUS.md, then open only the docs/plan/ sections the step needs (docs/PLAN.md is the index; never read the whole plan). Step requested: $ARGUMENTS

Before proposing:
- Run `git status`. If it isn't clean, stop and tell me.
- Check the step isn't already built (the code, every branch) or decided (docs/DECISIONS.md and docs/archive/).

Then summarise where the project stands in a few lines and propose how you'll do the step. If it changes a rule, list what relied on the old answer: stored results, states treated as final, anything read only once. Wait for my go before writing code.

After my go:
1. Work on one branch for this item, made from `main` (#275). Work already started stays on its branch.
2. Write the code and tests, and run the tests (.claude/rules/code.md, Testing).
3. Prove each new test can fail: break the code it guards, one edit at a time, see it fail, and undo that edit by editing it back (`git restore` is blocked). Then run the tests again.
4. Update the docs as CLAUDE.md says.
5. Build the review pack and run the code-reviewer agent (.claude/agents/code-reviewer.md says how). If part of this item is already committed, compare with the commit it started from. Show me the findings and wait before fixing any; after fixes, repeat 2 and 3 for what changed.
6. Show me the diff, and ask before committing.

A step with no code change skips 3 and 5.
