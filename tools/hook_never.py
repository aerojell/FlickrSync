"""Claude Code hook: stop the commands Claude must never run (decision #280).

PreToolUse for Bash, PowerShell and Monitor. Reads the hook's JSON from stdin. Exit 0 lets the command through;
exit 2 with the reason on stderr blocks it. It reads command positions, not the whole text, so a commit message
that only mentions a command passes. It is a guard against mistakes, not a security boundary: it can't see inside
a script or program, or a command built from variables. Standard library only.
"""
import json
import os
import re
import sys

DELETE = "deleting files or folders"
FORCE = "force push or deleting something on the remote"
LOSE = "discarding work or rewriting history"
CHECK = "skipping or changing the commit check"
HIDDEN = "a command this guard can't read"

DELETE_NAMES = {"rm", "rmdir", "del", "erase", "rd", "ri", "remove-item", "unlink", "shred", "rimraf",
                "clear-recyclebin"}
#: Commands that would move the commit check away or stop it running.
MOVE_NAMES = {"mv", "move", "move-item", "mi", "ren", "rni", "rename", "rename-item", "chmod"}
CD_NAMES = {"cd", "chdir", "pushd", "set-location", "sl", "push-location"}
SHELLS = {"bash", "sh", "zsh", "dash"}
KEYWORDS = {"if", "then", "else", "elif", "do", "while", "until", "!", "{", "}", "coproc"}
#: Programs that run the command after them: name -> options that take a value.
WRAPPERS = {"sudo": {"-u", "-g"}, "env": {"-u", "-C"}, "nohup": set(), "nice": {"-n"}, "time": set(),
            "timeout": {"-s", "-k"}, "stdbuf": set(), "command": set(), "builtin": set(), "exec": set(),
            "busybox": set(), "xargs": {"-I", "-n", "-d", "-P", "-L", "-E", "-s", "-a"}}
PY_DELETE = re.compile(r"rmtree|os\.remove|os\.unlink|os\.rmdir|removedirs|\.unlink\(|\.rmdir\(")
NET_DELETE = re.compile(r"(::|\.)\s*Delete\s*\(", re.IGNORECASE)
#: Only for a command that can't be parsed.
TRIGGER = re.compile(
    r"\b(rm|rmdir|del|erase|rd|ri|remove-item|unlink|shred)\b|--force|--delete|\s-delete\b|\s-f\b|--hard|--no-verify|"
    r"hookspath|rmtree|\.delete\(|\brobocopy\b|"
    r"\bgit\b[^\n]*\b(push|reset|clean|restore|checkout|switch|stash|branch|reflog|filter-branch|filter-repo|"
    r"update-ref)\b", re.IGNORECASE)


class Blocked(Exception):
    pass


class Unreadable(Exception):
    pass


class Command:
    def __init__(self):
        self.words = []  # (text, was it quoted)
        self.stdin = []  # heredoc and here-string bodies
        self.called = False  # PowerShell: after & or .


class Folders:
    """Every folder a later command might run in; None stands for one that can't be worked out."""

    def __init__(self, cwd):
        self.dirs = [cwd]
        self.in_githooks = False


def resolve(base, path):
    """``path`` seen from the folder ``base``, or None when that isn't a folder this can find."""
    if os.name == "nt" and re.match(r"^/[A-Za-z](/|$)", path):  # Git Bash: /c/Users is C:/Users
        path = path[1] + ":/" + path[3:]
    path = os.path.expanduser(path)
    if "$" in path or "%" in path or "()" in path or path == "-" or (base is None and not os.path.isabs(path)):
        return None
    full = os.path.join(base or "", path)
    return full if os.path.isdir(full) else None


class Parser:
    """Splits a script into simple commands. Text inside quotes stays data; substitutions are parsed too."""

    def __init__(self, text, powershell):
        self.text, self.ps = text.replace("\r\n", "\n"), powershell
        self.i = 0
        self.commands = []
        self.code = []  # everything outside quotes and comments, for .NET delete calls
        self.esc = "`" if powershell else "\\"

    def peek(self, offset=0):
        j = self.i + offset
        return self.text[j] if j < len(self.text) else ""

    def until(self, end):
        j = self.text.find(end, self.i)
        if j < 0:
            raise Unreadable("missing " + end)
        found, self.i = self.text[self.i:j], j + len(end)
        return found

    def parse(self, closing=""):
        cmd, word, quoted, skip_next, heredocs, depth = Command(), None, False, False, [], 0
        cases = 0  # bash ``case`` blocks we are inside, whose patterns are not commands

        def end_word():
            nonlocal word, quoted, skip_next
            if word is not None:
                if skip_next:
                    if skip_next == "stdin":
                        cmd.stdin.append(word)
                    skip_next = False
                else:
                    cmd.words.append((word, quoted))
            word, quoted = None, False

        def end_command(called=False):
            nonlocal cmd, skip_next
            end_word()
            skip_next = False
            if cmd.words or cmd.stdin:
                self.commands.append(cmd)
                cmd = Command()
            cmd.called = called

        def add(s, is_quoted=False):
            nonlocal word, quoted
            word = (word or "") + s
            quoted = quoted or is_quoted

        def case_opened():
            nonlocal cmd, cases
            texts = [w for w, _ in cmd.words]
            while texts and texts[0] in KEYWORDS:
                texts = texts[1:]
            if not self.ps and len(texts) == 3 and texts[0] == "case" and texts[2] == "in":
                cmd, cases = Command(), cases + 1
                skip_pattern()

        def skip_pattern():
            nonlocal cases
            self.i = re.compile(r"(?:\s|#[^\n]*\n)*").match(self.text, self.i).end()
            if self.text.startswith("esac", self.i):
                cases -= 1
            else:
                self.substitutions(self.until(")"))

        while self.i < len(self.text):
            c, n = self.peek(), self.peek(1)
            if closing and c == closing and depth == 0:
                self.i += 1
                end_command()
                return
            if c == self.esc:
                self.i += 2
                if n != "\n":
                    add(n, True)
            elif self.ps and c == "@" and n in "'\"" and self.peek(2) == "\n":
                self.i += 3
                body = self.until("\n" + n + "@")
                if n == '"':
                    self.substitutions(body)
                add(body, True)
            elif c == "'":
                self.i += 1
                body = self.until("'")
                while self.ps and self.peek() == "'":
                    self.i += 1
                    body += "'" + self.until("'")
                add(body, True)
            elif c == '"':
                self.i += 1
                add(self.double_quoted(), True)
            elif c == "$" and n == "'" and not self.ps:  # $'...', where \' doesn't end the string
                m = re.compile(r"\$'((?:[^'\\]|\\.)*)'", re.DOTALL).match(self.text, self.i)
                if not m:
                    raise Unreadable("missing '")
                self.i = m.end()
                add(m.group(1), True)
            elif c == "$" and n == "(" and not self.ps:
                self.i += 2
                self.parse(")")
                add("$()")
            elif c == "`" and not self.ps:
                self.i += 1
                self.nested(self.until("`"))
                add("$()")
            elif c == "$" and n == "{":
                self.i += 2
                add("${" + self.until("}") + "}")
            elif self.ps and c == "<" and n == "#":
                self.until("#>")
            elif self.ps and c == "(" and (cmd.words or word is not None):
                # an argument in brackets: its commands are read, and the outer command goes on after it
                self.i += 1
                self.code.append("(")
                first = len(self.commands)
                self.parse(")")
                self.code.append(")")
                if word == "@":  # an array, such as -ArgumentList @('push','--force')
                    word = " ".join(w for inner in self.commands[first:] for w, _ in inner.words)
                else:
                    add("()")
            elif c == "#" and word is None:
                j = self.text.find("\n", self.i)
                self.i = len(self.text) if j < 0 else j
            elif (not self.ps and c == "[" and n == "[" and word is None and self.peek(2) in (" ", "\t")
                  and all(w in KEYWORDS for w, _ in cmd.words)):
                self.i += 2
                self.substitutions(self.until("]]"))
            elif c == "<" and n == "<" and not self.ps:
                end_word()
                if self.peek(2) == "<":
                    self.i += 3
                    skip_next = "stdin"
                else:
                    heredocs += self.heredoc_start(cmd)
            elif c in "<>" or (c == "&" and n == ">"):
                if word is not None and (word.isdigit() or word == "*"):
                    word = None
                end_word()
                while self.peek() and self.peek() in "<>&|":
                    self.i += 1
                skip_next = True
            elif c in " \t":
                self.i += 1
                end_word()
                self.code.append(c)
                case_opened()
            elif c == "\n":
                self.i += 1
                end_word()
                for owner, mark, raw in heredocs:
                    body = self.heredoc_body(mark)
                    owner.stdin.append(body)
                    if not raw:
                        self.substitutions(body)
                heredocs = []
                case_opened()
                end_command()
            elif cases and c == ";" and n in (";", "&"):
                self.i += 3 if self.text.startswith(";;&", self.i) else 2
                end_command()
                skip_pattern()
            elif c in ";|&(){}" and not (c in "{}" and not self.ps):
                self.i += 1
                self.code.append(c)
                depth += 1 if c == "(" else -1 if c == ")" and depth else 0
                end_command(called=self.ps and c == "&" and n != "&")
            else:
                self.i += 1
                if self.ps and c == "." and word is None and n in " \t" and not cmd.words:
                    cmd.called = True
                    continue
                self.code.append(c)
                add(c)
        if closing:
            raise Unreadable("missing " + closing)
        end_command()

    def double_quoted(self):
        out = []
        while self.i < len(self.text):
            c, n = self.peek(), self.peek(1)
            if c == '"':
                self.i += 1
                if self.ps and n == '"':
                    out.append('"')
                    self.i += 1
                    continue
                return "".join(out)
            if c == self.esc:
                out.append(n if self.ps or n in '"\\$`' else c + n)
                self.i += 2
            elif c == "$" and n == "(":
                self.i += 2
                self.parse(")")
                out.append("$()")
            elif c == "`" and not self.ps:
                self.i += 1
                self.nested(self.until("`"))
            else:
                out.append(c)
                self.i += 1
        raise Unreadable('missing "')

    def heredoc_start(self, owner):
        # the delimiter needs a letter, so the shift in $((1<<4)) is not taken for a heredoc
        m = re.compile(r"<<-?[ \t]*(\\?)(['\"]?)([\w.-]*[A-Za-z_][\w.-]*)\2").match(self.text, self.i)
        if not m:
            self.i += 2
            return []
        self.i = m.end()
        return [(owner, m.group(3), bool(m.group(1) or m.group(2)))]

    def heredoc_body(self, mark):
        lines = []
        while self.i < len(self.text):
            j = self.text.find("\n", self.i)
            j = len(self.text) if j < 0 else j
            line, self.i = self.text[self.i:j], j + 1
            if line.strip() == mark:
                return "\n".join(lines)
            lines.append(line)
        raise Unreadable("the heredoc never ends")

    def nested(self, text):
        sub = Parser(text, self.ps)
        sub.parse()
        self.commands += sub.commands
        self.code += sub.code

    def substitutions(self, body):
        """The ``$( )`` parts of a string or heredoc that the shell fills in."""
        for m in re.finditer(r"(?<![\\`])\$\(", body):
            sub = Parser(body, self.ps)
            sub.i = m.end()
            sub.parse(")")
            self.commands += sub.commands


def scan(text, powershell, folders, depth=0):
    """Raise Blocked if any command in ``text`` is one Claude must never run."""
    if depth > 8:
        raise Blocked(HIDDEN)
    parser = Parser(text, powershell)
    parser.parse()
    if powershell and NET_DELETE.search("".join(parser.code)):
        raise Blocked(DELETE)
    for command in parser.commands:
        check_command(command, powershell, folders, depth)


def program(word):
    name = re.split(r"[\\/]", word)[-1].lower()
    return re.sub(r"\.(exe|cmd|bat)$", "", name)


def sets_hooks_path(words):
    return any(w.startswith("GIT_CONFIG") and "core.hookspath" in w.lower() for w in words)


def check_command(command, ps, folders, depth):
    words = list(command.words)
    while words:
        text, quoted = words[0]
        if ps:
            joined = re.match(r"^\$[\w:]+[+-]?=(.*)$", text, re.DOTALL)
            if text.lower().startswith("$env:git_config") and any("core.hookspath" in w.lower() for w, _ in words):
                raise Blocked(CHECK)
            if joined and joined.group(1):
                words[0] = (joined.group(1), quoted)
            elif text.startswith("$") and len(words) > 1 and words[1][0] in ("=", "+="):
                words = words[2:]
            elif len(words) > 1 and words[1][0] == "=":
                return  # a hashtable key
            elif quoted and not command.called:
                return  # a string, not a call
            else:
                break
        else:
            if re.match(r"^[A-Za-z_]\w*\+?=", text):
                if sets_hooks_path([text]):
                    raise Blocked(CHECK)
                words = words[1:]
            elif text in KEYWORDS:
                words = words[1:]
            else:
                break
    if not words:
        return
    name, args = program(words[0][0]), [w for w, _ in words[1:]]
    lower = [a.lower() for a in args]

    def again(script, powershell):
        scan(script, powershell, folders, depth + 1)

    def run_rest(rest):
        inner = Command()
        inner.words, inner.stdin, inner.called = [(a, False) for a in rest], command.stdin, True
        check_command(inner, ps, folders, depth + 1)

    if name in ("export", "declare", "set") and sets_hooks_path(args):
        raise Blocked(CHECK)
    if name in DELETE_NAMES:
        raise Blocked(DELETE)
    if name in MOVE_NAMES and (folders.in_githooks or any(".githooks" in a for a in lower)):
        raise Blocked(CHECK)
    if name in CD_NAMES:
        targets = [a for a in args if a == "-" or not a.startswith("-")]
        if targets:
            folders.dirs += [resolve(d, targets[-1]) for d in list(folders.dirs)]
            folders.in_githooks = folders.in_githooks or ".githooks" in targets[-1].lower()
    elif name in WRAPPERS:
        if name == "command" and args and args[0] in ("-v", "-V"):
            return
        k = 0
        while k < len(args) and (args[k].startswith("-") or re.match(r"^[A-Za-z_]\w*=", args[k])
                                 or (name == "timeout" and re.match(r"^\d+(\.\d+)?[smhd]?$", args[k]))):
            k += 2 if args[k] in WRAPPERS[name] else 1
        if sets_hooks_path(args[:k]):
            raise Blocked(CHECK)
        run_rest(args[k:])
    elif name == "git":
        check_git(args, folders)
    elif name == "gh":
        check_gh(lower)
    elif name == "find":
        if "-delete" in args:
            raise Blocked(DELETE)
        for k, a in enumerate(args):
            if a in ("-exec", "-execdir", "-ok", "-okdir"):
                run_rest(args[k + 1:])
    elif name == "robocopy":
        if {"/mir", "/purge", "/mov", "/move"} & set(lower):
            raise Blocked(DELETE)
    elif name in SHELLS:
        for k, a in enumerate(args):
            if re.match(r"^-[a-z]*c$", a) and k + 1 < len(args):
                again(args[k + 1], False)
                break
        for body in command.stdin:
            again(body, False)
    elif name in ("powershell", "pwsh"):
        check_powershell_program(args, command.stdin, again)
    elif name == "cmd":
        for k, a in enumerate(lower):
            if a.lstrip("/") in ("c", "k") and a.startswith("/"):
                again(" ".join(args[k + 1:]), True)
                break
    elif name == "eval":
        again(" ".join(args), False)
    elif name in ("iex", "invoke-expression"):
        again(" ".join(a for a in args if a.lower() != "-command"), True)
    elif name in ("start-process", "start", "saps"):
        started = start_process(args)
        if started:
            run_rest(started)
    elif re.match(r"^(py|python[\d.]*)$", name):
        code = [args[k + 1] for k, a in enumerate(args[:-1]) if re.match(r"^-[A-Za-z]*c$", a)]
        if any(PY_DELETE.search(c) for c in code + command.stdin):
            raise Blocked(DELETE)


def start_process(args):
    """The command Start-Process runs: the program, then its argument list split into words."""
    file, rest, k = None, [], 0
    while k < len(args):
        a = args[k].lower()
        if a == "-filepath" and k + 1 < len(args):
            file, k = args[k + 1], k + 2
            continue
        if a in ("-workingdirectory", "-verb", "-windowstyle", "-credential") or a.startswith("-redirect"):
            k += 2
            continue
        if a not in ("-argumentlist", "-args", "-wait", "-nonewwindow", "-passthru"):
            if file is None:
                file = args[k]
            else:
                rest += [p for p in re.split(r"[,\s]+", args[k]) if p]
        k += 1
    return [file] + rest if file else []


def check_gh(lower):
    removes = lower[1:2] in (["delete"], ["delete-asset"]) or "--delete-branch" in lower
    if lower[:1] == ["api"]:
        removes = removes or any(a in ("delete", "-xdelete", "--method=delete") for a in lower)
    if lower[:2] in (["pr", "merge"], ["pr", "close"]):  # elsewhere -d means other things, such as --draft
        removes = removes or has_short(lower[2:], "d")
    if removes:
        raise Blocked(FORCE)


def check_powershell_program(args, stdin, again):
    k = 0
    while k < len(args):
        a = args[k].lower()
        if a.startswith(("-", "/")):
            flag = a[1:]
            if flag and ("encodedcommand".startswith(flag) or flag == "ec"):
                raise Blocked(HIDDEN)
            if flag and "command".startswith(flag):
                if args[k + 1:] in ([], ["-"]):
                    break  # the script comes on standard input
                again(" ".join(args[k + 1:]), True)
                return
            if flag and "file".startswith(flag):
                if args[k + 1:] == ["-"]:
                    break
                return
            if flag in ("executionpolicy", "ep", "ex", "windowstyle", "w", "workingdirectory", "wd", "version"):
                k += 1
            k += 1
        else:
            again(" ".join(args[k:]), True)
            return
    for body in stdin:
        again(body, True)


def long_option(arg, *names):
    """Git accepts a long option cut short: ``--no-veri`` is ``--no-verify``."""
    head = arg.split("=", 1)[0]
    return len(head) >= 5 and head.startswith("--") and any(n.startswith(head) for n in names)


def has_short(args, letter):
    return any(re.match(r"^-[A-Za-z]*%s" % letter, a) for a in args)


def check_git(args, folders):
    k, dirs = 0, folders.dirs
    while k < len(args) and args[k].startswith("-"):
        option = args[k]
        value = args[k + 1] if k + 1 < len(args) else ""
        if option in ("-c", "--config-env") and value.lower().startswith("core.hookspath"):
            raise Blocked(CHECK)
        if option.lower().startswith("--config-env=core.hookspath"):
            raise Blocked(CHECK)
        if option == "-C" and value:
            dirs = [resolve(d, value) for d in dirs]
        k += 2 if option in ("-C", "-c", "--config-env", "--git-dir", "--work-tree", "--namespace") else 1
    if k >= len(args):
        return
    sub, rest = args[k], args[k + 1:]
    options = rest[:rest.index("--")] if "--" in rest else rest

    def has(*names):
        return any(long_option(a, *names) for a in options)

    if sub in ("push", "merge", "pull", "rebase", "am", "cherry-pick", "revert", "commit") and has("--no-verify"):
        raise Blocked(CHECK)
    if sub == "commit":
        check_commit_short(options)
    elif sub == "config":
        check_config(rest)
    elif sub == "rm":
        raise Blocked(DELETE)
    elif sub == "mv":
        if folders.in_githooks or any(".githooks" in a.lower() for a in rest):
            raise Blocked(CHECK)
    elif sub == "clean":
        if not (has_short(options, "n") or "--dry-run" in options):
            raise Blocked(DELETE)
    elif sub == "worktree":
        if rest[:1] == ["remove"]:
            raise Blocked(DELETE)
    elif sub == "push":
        if (has("--force", "--force-with-lease", "--force-if-includes", "--mirror", "--delete", "--prune")
                or has_short(options, "f") or has_short(options, "d")
                or any(a.startswith(("+", ":")) and len(a) > 1 for a in rest)):
            raise Blocked(FORCE)
    elif sub == "reset":
        if has("--hard", "--merge"):
            raise Blocked(LOSE)
    elif sub == "restore":
        staged = "--staged" in options or has_short(options, "S")
        if not staged or "--worktree" in options or has_short(options, "W"):
            raise Blocked(LOSE)
    elif sub == "checkout":
        check_checkout(rest, options, dirs)
    elif sub == "switch":
        if has("--force", "--discard-changes", "--force-create") or has_short(options, "f") or has_short(options, "C"):
            raise Blocked(LOSE)
    elif sub == "branch":
        if has("--force") or any(has_short(options, x) for x in "DMCf"):
            raise Blocked(LOSE)
    elif sub == "stash":
        if rest[:1] in (["drop"], ["clear"]):
            raise Blocked(LOSE)
    elif sub == "reflog":
        if rest[:1] in (["expire"], ["delete"]):
            raise Blocked(LOSE)
    elif sub in ("filter-branch", "filter-repo"):
        raise Blocked(LOSE)
    elif sub == "update-ref":
        if "-d" in options or "--delete" in options:
            raise Blocked(LOSE)


def check_commit_short(options):
    """``-n`` is ``--no-verify``, also inside ``-anm``; a message or file name after ``-m`` is not an option."""
    skip = False
    for a in options:
        if skip:
            skip = False
        elif a in ("--message", "--file"):
            skip = True
        elif re.match(r"^-[A-Za-z]", a):
            for j, letter in enumerate(a[1:], 1):
                if letter == "n":
                    raise Blocked(CHECK)
                if letter in "mFCct":
                    skip = j == len(a) - 1
                    break
                if letter in "Su":
                    break


def check_config(rest):
    low = [a.lower() for a in rest]
    if any(a in ("--remove-section", "--rename-section", "remove-section", "rename-section") for a in low):
        if "core" in low:
            raise Blocked(CHECK)
    if "core.hookspath" not in low:
        return
    after = rest[low.index("core.hookspath") + 1:]
    if any(a in ("--unset", "--unset-all", "unset") for a in low):
        raise Blocked(CHECK)
    if any(a in ("--get", "--get-all", "get") for a in low) or not after:
        return
    if after != [".githooks"]:
        raise Blocked(CHECK)


def check_checkout(rest, options, dirs):
    """A checkout of a path throws away its changes. A name that is a file or folder here counts as a path."""
    if any(has_short(options, x) for x in "fBp") or any(long_option(a, "--force", "--patch") for a in options):
        raise Blocked(LOSE)
    if any(a.startswith("--pathspec-from-file") for a in options) or ("--" in rest and rest[-1] != "--"):
        raise Blocked(LOSE)
    names, skip = [], False
    for a in options:
        if skip:
            skip = False
        elif a in ("-b", "--orphan"):
            skip = True
        elif not a.startswith("-"):
            names.append(a)

    def is_path(name):
        if name in (".", ":/") or "*" in name:
            return True
        if any(d is not None and os.path.exists(os.path.join(d, name)) for d in dirs):
            return True
        # in a folder we couldn't work out, a name with a file ending is taken for a file
        return None in dirs and re.search(r"\.[A-Za-z]\w{0,4}$", name) is not None

    if any(is_path(n) for n in names):
        raise Blocked(LOSE)


def check(tool, command, cwd):
    """The reason to block ``command``, or None to let it through."""
    powershell = tool == "PowerShell"
    try:
        scan(command, powershell, Folders(cwd))
    except Blocked as b:
        return str(b)
    except Unreadable:
        return HIDDEN if TRIGGER.search(command) else None
    return None


def message(reason, command):
    advice = ""
    if reason == DELETE:
        advice = " Write it for PowerShell, one command per code block, each path in full, no wildcards."
    return ("Blocked by tools/hook_never.py: %s is something the user never wants Claude to do (CLAUDE.md, "
            "Blocked commands).\nDo not get it done another way (another tool, a script, a wrapper or a subagent). "
            "Tell the user what needs doing and why, and give them the command to run themselves.%s\n"
            "The blocked command was:\n%s\n" % (reason, advice, command))


def main():
    try:
        event = json.loads(sys.stdin.buffer.read().decode("utf-8"))
        command = event["tool_input"].get("command")
        if command is None:
            return 0
        if not isinstance(command, str):
            raise TypeError("the command is not text")
        reason = check(event.get("tool_name"), command, event.get("cwd") or os.getcwd())
        if reason is None:
            return 0
        text = message(reason, command)
    except Exception as e:  # anything unexpected blocks: a guard that fails open guards nothing
        text = ("Blocked: the guard tools/hook_never.py failed (%s: %s), so nothing is run. Tell the user; don't "
                "try another way.\n" % (type(e).__name__, e))
    sys.stderr.buffer.write(text.encode("utf-8", "replace"))
    return 2


if __name__ == "__main__":
    sys.exit(main())
