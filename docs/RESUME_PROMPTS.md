# Prompts for picking this up again

The prompts are now Claude Code slash commands, kept in `.claude/skills/<name>/SKILL.md` (one copy only). Type the command in a new Claude Code session; the text after it is passed in.

| Command | Use it to |
|---|---|
| `/pickup [topic]` | Start of a session: read STATUS, the last log line, git and CI, and report where we left off (changes nothing) |
| `/start-step [step]` | Start or continue the next build step |
| `/fix-bug <what happened, expected, OS, computer, log>` | Fix a bug, with a test that would have caught it |
| `/add-feature <description>` | Plan a new feature before any code |
| `/change-design <screen and change>` | Change the dashboard design in the mockup first |
| `/safety-review [focus]` | Review the code against the safety rules |
| `/busy-demo [screen or change]` | Look at the dashboard with data in every state |

The review agent, `code-reviewer` (`.claude/agents/code-reviewer.md`), is read-only. Ask for it by name; it works from a pack made with `python tools/review_pack.py`.
