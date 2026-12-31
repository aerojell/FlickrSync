# Protect release tags and turn on Dependabot alerts: your steps

Follow these as written. If a step has to change, this file is changed first and you are told what changed.

**Where:** your web browser, signed in to GitHub. No shell commands for you. Steps marked **(me)** I do myself. Screenshots go in the chat only, never into the repository.

**Rule for every STOP:** do what it says, then wait for my reply.

## A. Tag ruleset

1. Open `https://github.com/aerojell/FlickrSync`.

2. Click **Settings**.

3. In the left sidebar, under **Code, planning, and automation**, click **Rulesets**. If a second **Rulesets** appears under it, click that too.

4. Click **New ruleset**.

5. Click **New tag ruleset**.

6. In **Ruleset name**, type `Protect release tags`.

7. Click the enforcement dropdown (it shows **Disabled**) and click **Active**.

8. Leave **Bypass list** empty. Don't click **Add bypass**.

9. Under **Target tags**, click **Add target**.

10. Click **Include by pattern**, type `v*`, and click the button that adds it.
    **STOP:** paste the text of the **Target tags** section. If the labels differ, paste what you see instead.

11. In the list of rules, tick **Restrict updates**. Make sure **Restrict deletions** and **Block force pushes** are ticked. Make sure every other box is unticked, above all **Restrict creations**.
    **STOP:** attach a screenshot from **Ruleset name** to the bottom of the page.

12. Click **Create**.
    **STOP:** say "done", or paste any error.

## B. Dependabot alerts

13. In the left sidebar, under **Security and quality**, click **Advanced Security**.

14. Look at **Dependency graph** and the **Dependabot** entries. Change nothing yet.
    **STOP:** attach a screenshot of those entries.

15. Turn on the switch next to **Dependabot alerts**. If it asks for the dependency graph too, accept, or turn on the switch next to **Dependency graph** first.

16. Leave **Dependabot security updates** and **Dependabot version updates** off.
    **STOP:** attach a screenshot of the same entries.

## C. Check

17. **(me)** Read both settings back with `gh api`: the ruleset's name, Active, empty bypass list, target `v*` and exactly those three rules; alerts on and security updates off. No test move or deletion of a tag.

18. **(me)** Read the alerts and the package list, and go through each alert with you.
