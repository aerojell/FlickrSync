"""The "never" hook (decision #280): sample input only. No command here is ever run."""
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
HOOK = REPO / "tools" / "hook_never.py"
sys.path.insert(0, str(REPO / "tools"))
import hook_never  # noqa: E402

BLOCKED_BASH = [
    # deleting
    "rm a.txt", "rm -rf build", "rm --help", "/usr/bin/rm x", r"\rm x", '"rm" x', "rmdir d", "unlink x", "shred -u x",
    "del x", "erase x", "rd d", "cd /tmp && rm x", "ls; rm x", "ls\nrm x", "ls || rm x", "(rm x)",
    "if true; then rm x; fi", "for f in *; do rm \"$f\"; done", "echo $(rm x)", "echo \"$(rm x)\"", "echo `rm x`",
    "X=1 rm x", "sudo rm x", "env A=1 rm x", "timeout 5 rm x", "nohup rm x &", "ls | xargs rm", "xargs -0 -n 1 rm",
    "find . -name '*.pyc' -delete", "find . -exec rm {} \\;", "bash -c 'rm x'", "sh -lc \"ls && rm x\"", "eval 'rm x'",
    "cmd /c del x", "cmd //c \"del x\"", "powershell -Command \"Remove-Item x\"", "pwsh -c 'ri x'",
    "bash <<'EOF'\nrm x\nEOF", "git rm a.txt", "git rm --cached a", "git -C sub rm a",
    "git clean -fd", "git worktree remove ../w", "robocopy a b /MIR", "rimraf dist",
    "python -c \"import shutil; shutil.rmtree('x')\"", "py -3.14 -c 'import os; os.remove(\"x\")'",
    "python - <<'EOF'\nfrom pathlib import Path\nPath('x').unlink()\nEOF", "cat <<EOF\n$(rm x)\nEOF",
    "rm x > out.txt", "2>/dev/null rm x", "bash <<< 'rm x'",
    # the remote
    "git push --force", "git push -f", "git push origin main --force", "git push --force-with-lease",
    "git push --force-with-lease=main:abc origin main", "git push -uf origin x", "git push origin +main",
    "git push origin +HEAD:main", "git push --mirror", "git push origin --delete x", "git push -d origin x",
    "git push origin :old", "git push --prune origin", "git -C . push -f", "git.exe push --force",
    "gh repo delete a/b", "gh release delete v1", "gh pr merge 3 --delete-branch", "gh api -X DELETE repos/a/b",
    # lost work
    "git reset --hard", "git reset --hard HEAD~1", "git reset --merge", "git restore a.py", "git restore .",
    "git restore --staged --worktree a", "git checkout .", "git checkout -- a.py", "git checkout -f main",
    "git checkout notes.txt", "git checkout HEAD notes.txt", "git checkout -B main", "git checkout -p",
    "git switch -f main", "git switch --discard-changes main", "git switch -C x", "git branch -D x",
    "git branch -f x HEAD", "git branch --delete --force x", "git stash drop", "git stash clear",
    "git reflog expire --all", "git filter-branch -f", "git update-ref -d refs/heads/x",
    # the commit check
    "git commit --no-verify -m x", "git commit -m x --no-verify", "git commit -n -m x", "git commit -anm x",
    "git commit --no-veri -m x", "git push --no-verify", "git merge --no-verify x", "git config core.hooksPath /tmp",
    "git config --unset core.hooksPath", "git config --local core.hookspath nowhere",
    "git -c core.hooksPath=/dev/null commit -m x", "git config --remove-section core",
    "GIT_CONFIG_KEY_0=core.hooksPath GIT_CONFIG_VALUE_0=x git commit -m x",
    # found by the review of 24 Dec
    "cd docs && git checkout STATUS.md", "pushd docs; git checkout STATUS.md", "cd $DIR && git checkout engine.py",
    "cd docs && git -C . checkout STATUS.md", "git -C docs checkout STATUS.md",
    "gh pr merge 3 -sd", "gh pr close 3 -d", "((n=1<<4))\nrm x", "cat <<EOF\n$((1<<4))\nEOF\nrm x",
    "powershell -Command - <<'EOF'\nRemove-Item x\nEOF", "python -Ic \"import shutil; shutil.rmtree('x')\"",
    "git --config-env core.hooksPath=VAR commit -m x",
    "env GIT_CONFIG_KEY_0=core.hooksPath GIT_CONFIG_VALUE_0=x git commit -m x",
    "m=$'don\\'t'; git push origin --delete x", "case x in a) rm y;; esac", "case x in\n a|b) ls ;;\n *) rm y\nesac",
    "[[ -f x ]] && rm x", "mv .githooks/pre-commit x", "chmod -x .githooks/pre-commit", "git mv .githooks/pre-commit x",
    "cd .githooks && mv pre-commit x",
    # rules that had no test
    "export GIT_CONFIG_KEY_0=core.hooksPath", "git reflog delete HEAD@{1}", "git filter-repo --force",
    "git push --force-if-includes", "git branch -M x", "git branch -C a b", "git switch --force-create x",
    "gh release delete-asset v1 a.zip", "robocopy a b /PURGE", "robocopy a b /MOV", "robocopy a b /MOVE",
    "find . -execdir rm {} +",
]

UNREADABLE_BASH = [
    "rm 'x", "echo 'x; git branch -D y", "echo 'x; git push origin :old", "echo 'x; find . -delete",
    "git reflog expire 'x", "powershell -EncodedCommand AAAA",
]

ALLOWED_BASH = [
    "ls -la", "git status", "git diff --stat", "git add -A", "git commit -m 'x'", "git push", "git push origin main",
    "git push -u origin x", "git push -n", "git push --follow-tags", "git pull", "git fetch --prune",
    "git switch main", "git switch -c new main", "git checkout main", "git checkout -b docs", "git checkout -b x main",
    "git reset", "git reset HEAD a.py", "git reset --soft HEAD~1", "git restore --staged a.py", "git branch -a",
    "git branch -d merged", "git stash", "git stash pop", "git stash list", "git clean -n", "git clean -nfd",
    "git commit --amend --no-edit", "git rebase main", "git config core.hooksPath .githooks",
    "git config --get core.hooksPath", "git config core.hooksPath", "git config user.name x", "git worktree add ../w",
    "python tools/run_tests.py", "py -3.14 tools/run_tests.py --slow", "python -c 'print(1)'", "command -v rm",
    "gh run list --limit 3", "gh release view v1", "robocopy a b /E", "find . -name '*.py'", "echo done > rm",
    # only mentions
    "git commit -m 'never use rm -rf or git push --force'", 'git commit -m "block --no-verify; rm x"',
    "git commit -m \"$(cat <<'EOF'\nStop rm -rf and git reset --hard\n\nrm x (don't)\nEOF\n)\"",
    "grep -rn \"rm -rf\" docs", "rg 'Remove-Item|git push -f' .", "echo 'rm x'", "echo rm x", "ls # rm x", "cat <<< 'rm x'",
    "gh pr create -d --fill", "gh pr list -d", "case $x in rm|del) echo;; esac", "[[ $x =~ (rm|del) ]]",
    "cd docs && git checkout main", "git checkout release-1.0.1", "echo $((1<<4))", "mv a b", "cat .githooks/pre-commit",
    "cat <<'EOF' > notes.md\nrm -rf /\ngit push -f\nEOF", "git log --grep='reset --hard'", "man rm",
    "echo \"it's fine\"", "echo 'unbalanced \" quote'",
]

BLOCKED_PS = [
    "Remove-Item x", "remove-item -Recurse -Force C:\\x", "rm x", "del x", "erase x", "rd x", "ri x", "rmdir x",
    "Microsoft.PowerShell.Management\\Remove-Item x", "Get-ChildItem | Remove-Item", "ls; rm x", "ls\nrm x",
    "if (Test-Path x) { Remove-Item x }", "gci | ForEach-Object { del $_ }", "$r = Remove-Item x", "$r=rm x",
    "& 'rm' x", "& \"C:\\Program Files\\Git\\usr\\bin\\rm.exe\" x", "Write-Host \"$(rm x)\"", "iex 'rm x'",
    "Invoke-Expression \"Remove-Item x\"", "cmd /c del x", "bash -c 'rm x'", "Start-Process rm -ArgumentList x",
    "[System.IO.File]::Delete('x')", "[IO.Directory]::Delete($p, $true)", "(Get-Item x).Delete()",
    "Clear-RecycleBin -Force", "Remove-Item Env:FOO", "git rm a", "git push -f", "git push origin +main",
    "git reset --hard", "git restore a", "git stash drop 'stash@{0}'", "git commit --no-verify -m x",
    "git config core.hooksPath x", "$env:GIT_CONFIG_KEY_0='core.hooksPath'", "git push `\n --force",
    "git push origin $(git branch --show-current) --force", "git push origin (git branch --show-current) --force",
    "git commit -m (Get-Content msg.txt) --no-verify",
    "Start-Process git -ArgumentList @('push','--force')", "Start-Process git -ArgumentList 'push','--force'",
    "Start-Process git -ArgumentList \"push --force\"", "Start-Process -FilePath git -ArgumentList 'reset --hard'",
    "$x = (Remove-Item y)", "Set-Location docs; git checkout STATUS.md", "Move-Item .githooks\\pre-commit x",
    "Rename-Item .githooks/pre-commit x",
]

ALLOWED_PS = [
    "Get-ChildItem", "git status", "git push", "python tools/run_tests.py", "git config core.hooksPath .githooks",
    "git commit -m 'no rm -rf, no Remove-Item'", "git commit -m @'\nRemove-Item x\ngit push -f\n'@",
    'git commit -m @"\nIt\'s about del and --no-verify\n"@', "Write-Output 'Remove-Item x'", "\"rm x\" | Set-Content n",
    "Select-String -Pattern 'rm -rf' docs\\*.md", "Get-Date # rm x", "<# rm x #> Get-Date", "@{ del = 1; rm = 2 }",
    "$env:FOO = $null", "Get-Content a.txt 2>$null",
    "git log -1 (git rev-parse HEAD)", "Start-Process notepad -ArgumentList 'a.txt'",
    "Start-Process \"C:\\Program Files\\App\\app.exe\"",
]


class Base(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        folder = tempfile.TemporaryDirectory()
        cls.addClassCleanup(folder.cleanup)
        cls.cwd = folder.name
        Path(cls.cwd, "notes.txt").write_text("x", encoding="utf-8")


class Rules(Base):
    def _each(self, tool, commands, blocked):
        for command in commands:
            with self.subTest(tool=tool, command=command):
                reason = hook_never.check(tool, command, self.cwd)
                if blocked:  # a rule, not just "can't read"
                    self.assertIn(reason, (hook_never.DELETE, hook_never.FORCE, hook_never.LOSE, hook_never.CHECK))
                else:
                    self.assertIsNone(reason)

    def test_bash_blocked(self):
        self._each("Bash", BLOCKED_BASH, True)

    def test_bash_allowed(self):
        self._each("Bash", ALLOWED_BASH, False)

    def test_powershell_blocked(self):
        self._each("PowerShell", BLOCKED_PS, True)

    def test_powershell_allowed(self):
        self._each("PowerShell", ALLOWED_PS, False)

    def test_unreadable_with_a_blocked_word(self):
        for command in UNREADABLE_BASH:
            with self.subTest(command=command):
                self.assertEqual(hook_never.check("Bash", command, self.cwd), hook_never.HIDDEN)
        self.assertEqual(hook_never.check("PowerShell", "Remove-Item 'x", self.cwd), hook_never.HIDDEN)

    def test_unreadable_without_one_passes(self):
        self.assertIsNone(hook_never.check("Bash", "echo 'x", self.cwd))

    def test_shells_nested_too_deep(self):
        command = "ls"
        for _ in range(12):
            command = "eval " + json.dumps(command)
        self.assertEqual(hook_never.check("Bash", command, self.cwd), hook_never.HIDDEN)

    def test_git_bash_and_dash_c_folders(self):
        Path(self.cwd, "sub").mkdir(exist_ok=True)
        Path(self.cwd, "sub", "inner.py").write_text("x", encoding="utf-8")
        full = Path(self.cwd, "sub").as_posix()
        if os.name == "nt":
            full = "/" + full[0].lower() + full[2:]
        self.assertEqual(hook_never.check("Bash", "git -C %s checkout inner.py" % full, str(REPO)), hook_never.LOSE)

    def test_monitor_is_read_as_bash(self):
        self._each("Monitor", ["rm x"], True)
        self._each("Monitor", ["tail -f a.log"], False)


class Protocol(Base):
    """The script as Claude Code calls it: JSON on stdin, exit 2 and stderr to block."""

    def run_hook(self, stdin):
        return subprocess.run([sys.executable, str(HOOK)], input=stdin.encode("utf-8"), capture_output=True,
                              timeout=30)

    def event(self, command, tool="Bash"):
        return json.dumps({"tool_name": tool, "tool_input": {"command": command}, "cwd": self.cwd})

    def test_blocked_says_why_and_hands_over(self):
        r = self.run_hook(self.event("rm -rf 'caf\u00e9'"))
        text = r.stderr.decode("utf-8")
        self.assertEqual(r.returncode, 2)
        self.assertIn("delet", text.lower())
        self.assertIn("run themselves", text)
        self.assertIn("rm -rf 'caf\u00e9'", text)
        self.assertIn("another way", text)

    def test_allowed_is_silent(self):
        r = self.run_hook(self.event("git status"))
        self.assertEqual((r.returncode, r.stdout, r.stderr), (0, b"", b""))

    def test_no_command_is_allowed(self):
        r = self.run_hook(json.dumps({"tool_name": "Monitor", "tool_input": {"ws": {}}}))
        self.assertEqual(r.returncode, 0)

    def test_bad_input_blocks(self):
        for stdin in ("not json", "[]", json.dumps({"tool_name": "Bash", "tool_input": {"command": 5}})):
            with self.subTest(stdin=stdin):
                self.assertEqual(self.run_hook(stdin).returncode, 2)


class Settings(unittest.TestCase):
    def setUp(self):
        self.settings = json.loads((REPO / ".claude" / "settings.json").read_text(encoding="utf-8"))

    def test_hook_is_registered_and_blocks_on_failure(self):
        (entry,) = self.settings["hooks"]["PreToolUse"]
        self.assertEqual(set(entry["matcher"].split("|")), {"Bash", "PowerShell", "Monitor"})
        (hook,) = entry["hooks"]
        self.assertEqual(hook["command"], "py")
        self.assertEqual(hook["args"], ["-3.14", "${CLAUDE_PROJECT_DIR}/tools/hook_never.py"])
        self.assertEqual(hook["onFailure"], "block")

    def test_document_check_hook_is_kept(self):
        (entry,) = self.settings["hooks"]["PostToolUse"]
        self.assertEqual(entry["matcher"], "Edit|Write")
        self.assertIn("hook_check_docs.py", entry["hooks"][0]["command"])

    def test_deny_and_ask_rules(self):
        git = ["git rm *", "git reset --hard*", "git push --force*", "git push -f*", "git push * --force*",
               "git push * -f", "git commit --no-verify*", "git commit * --no-verify"]
        deny = {"Bash(%s)" % r for r in git + ["rm *", "rmdir *"]}
        deny |= {"PowerShell(%s)" % r for r in git + ["Remove-Item *"]}
        ask = {"Edit(/%s)" % p for p in (".claude/settings.json", ".claude/settings.local.json", "tools/hook_never.py",
                                         "tools/check_secrets.py", ".githooks/**")}
        self.assertEqual(set(self.settings["permissions"]["deny"]), deny)
        self.assertEqual(set(self.settings["permissions"]["ask"]), ask)


if __name__ == "__main__":
    unittest.main()
