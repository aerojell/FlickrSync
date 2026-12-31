# Keeping a public repository safe

The repository is public (decision #230). This also works as a checklist for another project.

## What runs by itself

- **Pre-commit check:** `.githooks/pre-commit` (`tools/check_secrets.py`) stops recognised key shapes, data and photo files, and email addresses. Turn it on once per clone: `git config core.hooksPath .githooks`. It finds known shapes only, not real names or places.
- **Before every commit:** the rule in `CLAUDE.md`, and `/wrapup` at the end of a session.

## GitHub settings (once)

**For each repository**
1. **Settings → Advanced Security** (under *Security and quality*).
2. Next to **Secret Protection**, click **Enable**.
3. Next to **Push protection**, click **Enable**. Check it: it can stay off after step 2.
4. Open the repository's secret scanning alerts and deal with each one. A real key: revoke it first. A made-up test value: **Close as → Used in tests**.

5. **Settings → Rules → Rulesets:** a branch ruleset on the default branch, **Active**, with an empty bypass list and only **Restrict deletions** and **Block force pushes** (decision #281). Click-by-click: `docs/steps/PROTECT-MAIN.md`.
6. **Settings → Rules → Rulesets:** a tag ruleset on `v*`, **Active**, with an empty bypass list and only **Restrict updates**, **Restrict deletions** and **Block force pushes** (decision #291). Leave **Restrict creations** off, or a release can't be tagged.
7. **Settings → Advanced Security:** turn on **Dependency graph** and **Dependabot alerts**. Leave security updates and version updates off (decision #291). Click-by-click for 6 and 7: `docs/steps/PROTECT-TAGS.md`.

**What Dependabot can't see here:** `pillow` and `pillow-heif` (no manifest or lock file; installed by name) and ffmpeg (a pinned download, on `video-support`). Look for their security notices by hand, for example before a release.

**For your account**
1. **Settings → Emails:** tick **Keep my email addresses private** and **Block command line pushes that expose my email**.
2. In each clone, set the commit email to the `users.noreply.github.com` address shown on that page: `git config user.email <address>`.
3. **Settings → Password and authentication:** turn on two-factor sign-in and keep the recovery codes outside the repository.

## Habits

- Never paste keys or login files into a chat, issue or commit.
- Check screenshots for real names, photos and folder paths before adding them.
- If a key is ever pushed, **revoke it**. Deleting the file leaves it in the history.
- Changing the commit email affects new commits only.
- With no licence file, others may read the code but have no permission to reuse it. Add one if you want them to.
