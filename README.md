# FlickrSync: project handoff kit

Everything needed to pick this project up again with Claude: the specification, the reasons behind every decision, the current status, and the dashboard design. No application code exists yet. The user manual is a separate private doc: https://claude.ai/artifact/EbbmNzDArivLriVREy6Xij

## What's inside

| File | Purpose |
|---|---|
| `CLAUDE.md` | Instructions for Claude: how to work on this project, the safety rules, the technical constraints. Claude Code reads it automatically. |
| `docs/STATUS.md` | Where things stand and the next step |
| `docs/PLAN.md` | The full specification (source of truth) |
| `docs/DECISIONS.md` | Every decision, with its reason and rejected alternatives |
| `docs/REVISIONS.md` | Every request from the original prompt onward, and what changed as a result |
| `docs/RESUME_PROMPTS.md` | Ready-to-paste prompts: continue building, fix a bug, add a feature, review safety |
| `docs/FOR-OTHER-APPS.md` | v1.6 spec for sharing data with your other photo apps (FlickrOrganizer and the local photo app), including the local API; give it to Claude when building those apps |
| `docs/mockup/` | Dashboard design: nine screens plus `MOCKUP.md` |
| `.gitignore` | Keeps secrets, databases, logs and Python build files out of git |

## How to use it

**Claude Code** (recommended once there's code):
1. Unzip this into the root of your project folder or git repo, so `CLAUDE.md` sits at the top.
2. Start Claude Code in that folder.
3. Paste a prompt from `docs/RESUME_PROMPTS.md`.

**Claude app, in a Project:**
1. Add `CLAUDE.md` and the files in `docs/` to the Project's knowledge.
2. Start a chat in that Project and paste a prompt from `docs/RESUME_PROMPTS.md`.

**Claude app, in a plain chat:**
1. Attach the zip (or the files).
2. Say: "Read CLAUDE.md first, then follow the prompt below", then paste one from `docs/RESUME_PROMPTS.md`.

## Keeping it current

Each time a feature is added or changed, ask Claude to update `PLAN.md`, `DECISIONS.md`, `STATUS.md` and `REVISIONS.md`. `CLAUDE.md` asks for this too, so the kit stays a reliable starting point. Once there's code, keep these files in the repo next to it.
