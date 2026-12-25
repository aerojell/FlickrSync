# Protect main on GitHub: your steps

Follow these as written. If a step has to change, this file is changed first and you are told what changed.

**Where:** your web browser, signed in to GitHub. No shell commands for you. Steps marked **(me)** I do myself.

**Rule for every STOP:** do what it says, then wait for my reply. Paste the text on screen, not a summary.

1. Open `https://github.com/aerojell/FlickrSync`.

2. Click **Settings**.

3. In the left sidebar, under **Code, planning, and automation**, click **Rulesets**. If a second **Rulesets** appears under it, click that too.

4. Click **New ruleset**.

5. Click **New branch ruleset**.
   **STOP:** paste the text of the page that opens.

6. In **Ruleset name**, type `Protect main`.

7. Click the enforcement dropdown (it shows **Disabled**).

8. Click **Active**.

9. Leave **Bypass list** empty. Don't click **Add bypass**.

10. Under **Target branches**, click **Add a target**.

11. Click **Include default branch**.
    **STOP:** paste the text of the **Target branches** section.

12. In the list of rules, make sure **Restrict deletions** is ticked.

13. Make sure **Block force pushes** is ticked.

14. Make sure every other box is unticked, including **Require a pull request before merging** and **Require status checks to pass**.
    **STOP:** paste the text from **Ruleset name** to the bottom of the page, and list the ticked boxes by name, since ticks don't copy.

15. Click **Create**.
    **STOP:** paste the message or page text that appears.

16. **(me)** Read the rules back with `gh api` and check the name, Active, the empty bypass list, the target and exactly those two rules. No test force push or deletion.
