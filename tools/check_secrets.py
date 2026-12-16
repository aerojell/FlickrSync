"""Stops a commit that would put secrets, data files or a private email address on GitHub (decision #230).

Run by ``.githooks/pre-commit``; turn it on once per clone with ``git config core.hooksPath .githooks``.
It reads only what is staged, never prints a matched value, and finds known shapes only: it is a safety net, not proof.
A made-up value in a test can be let through with ``secret-ok`` on its line. Standard library only.
"""
from __future__ import annotations

import fnmatch
import re
import subprocess
import sys
from typing import List

ALLOW = "secret-ok"
DATA_NAMES = (".env", ".env.*", "login.json", "identity.json", "secrets*.json", "oauth*.json", "*.pem", "*.key",
              "*.db", "*.db-wal", "*.db-shm", "*.fsdb", "*.fsdb.gz", "*.log", "realcheck-*.txt",
              "*.jpg", "*.jpeg", "*.heic", "*.heif", "*.tif", "*.tiff", "*.mp4", "*.mov")
SHAPES = (
    ("a private key", re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY-----")),
    ("a GitHub token", re.compile(r"\b(gh[pousr]_[A-Za-z0-9]{30,}|github_pat_[A-Za-z0-9_]{40,})")),
    ("a Flickr token", re.compile(r"\b72157\d{8,}-[0-9a-f]{16}\b")),
    ("a key or password written out", re.compile(
        r"(?i)(api_?key|secret|token|password)[\"']?\s*[:=]\s*[\"'][A-Za-z0-9+/_\-]{16,}[\"']")),
)
EMAIL = re.compile(r"[A-Za-z0-9._%+\-]+@[A-Za-z0-9\-]+(?:\.[A-Za-z0-9\-]+)*\.[A-Za-z]{2,}")
FINE_EMAIL = re.compile(r"(?i)(@users\.noreply\.github\.com|@anthropic\.com|@example\.(com|org|net))$")


def private_emails(text: str) -> List[str]:
    return [m for m in EMAIL.findall(text) if not FINE_EMAIL.search(m)]


def git(*args: str) -> str:
    done = subprocess.run(["git", "-c", "core.quotepath=off", *args], capture_output=True, check=True)
    return done.stdout.decode("utf-8", "replace")


def check() -> List[str]:
    """What is wrong with the commit about to be made, one line each."""
    problems = []
    author = git("var", "GIT_AUTHOR_IDENT")
    if private_emails(author.partition("<")[2].partition(">")[0]):
        problems.append("the commit author's email isn't a noreply address (git config user.email)")
    names = git("diff", "--cached", "--name-only", "-z", "--no-renames", "--diff-filter=AM").split("\0")
    for path in filter(None, names):
        base = path.rsplit("/", 1)[-1].lower()
        if any(fnmatch.fnmatchcase(base, pattern) for pattern in DATA_NAMES):
            problems.append(f"{path}: a data, key or photo file")
    path, line = "", 0
    diff = git("diff", "--cached", "-U0", "--no-color", "--no-renames", "--no-ext-diff", "--diff-filter=AM",
               "--src-prefix=a/", "--dst-prefix=b/")
    header = True
    for text in diff.split("\n"):
        if text.startswith("diff --git "):
            header = True
        elif header and text.startswith("+++ "):
            path = text[6:]
        elif text.startswith("@@"):
            header = False
            line = int(re.search(r"\+(\d+)", text).group(1))
        elif not header and text.startswith("+"):
            added = text[1:]
            if ALLOW not in added:
                found = [what for what, shape in SHAPES if shape.search(added)]
                if private_emails(added):
                    found.append("an email address")
                problems += [f"{path}:{line}: {what}" for what in found]
            line += 1
    return problems


def main() -> int:
    problems = check()
    if not problems:
        return 0
    print("Commit stopped (tools/check_secrets.py):", file=sys.stderr)
    for problem in problems:
        print("  " + problem, file=sys.stderr)
    print("Remove it and stage again. A made-up value: add 'secret-ok' to its line.", file=sys.stderr)
    return 1


if __name__ == "__main__":
    sys.exit(main())
