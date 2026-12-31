"""Put one change into one file for the code reviewer, who can't run git (decision #168).

    python tools/review_pack.py                 what isn't committed yet
    python tools/review_pack.py HEAD~2          everything since that commit, uncommitted work included
    python tools/review_pack.py A..B            only what changed between two commits

It writes the code and test diff (with the whole of each changed Python function), the changed plan text and decisions, and
where else the changed names are used. It says how deep the review should be and whether two reviewers are worth it.
The file goes to the temporary folder, never into the code folder; its path is printed.
"""
from __future__ import annotations

import argparse
import re
import subprocess
import sys
import tempfile
from pathlib import Path
from typing import Dict, List, Sequence, Tuple

REPO = Path(__file__).resolve().parents[1]
CODE = ("flickrsync", "flickrcommon", "cedarwoodcommon", "tools", "tests", "run.py", ".github")
DOCS = ("docs/plan", "docs/DECISIONS.md", "docs/DESIGN.md", "docs/FOR-OTHER-APPS.md",
        "docs/FOR-OTHER-APPS-LOCAL.md", "docs/STEPS-RULES.md", ".claude/rules", "CLAUDE.md")
#: code that decides what gets uploaded, what leaves this computer or who may ask: a change here gets a full review
RISKY = ("flickrcommon/", "cedarwoodcommon/", "flickrsync/api.py", "flickrsync/catalog.py", "flickrsync/db.py",
         "flickrsync/engine.py", "flickrsync/flickr.py", "flickrsync/heic", "flickrsync/jobs.py",
         "flickrsync/matcher.py", "flickrsync/otherapps.py", "flickrsync/parallel.py", "flickrsync/recovery.py",
         "flickrsync/server.py", "flickrsync/services.py", "flickrsync/shared.py", "flickrsync/snapshots.py",
         "flickrsync/strip.py", "flickrsync/transfer.py", "flickrsync/uploader.py", "flickrsync/budget.py")
LARGE = 500  #: changed code and test lines from which two reviewers are worth their cost
MAX_USES = 8  #: places listed for one changed name
MAX_NAMES = 40


def git(*args: str, repo: Path = REPO) -> str:
    done = subprocess.run(["git", "-C", str(repo), *args], capture_output=True)
    if done.returncode not in (0, 1):  # 1: "git grep" found nothing
        raise SystemExit(done.stderr.decode("utf-8", errors="replace").strip() or "git failed")
    return done.stdout.decode("utf-8", errors="replace")


def depth(paths: Sequence[str]) -> str:
    return "full" if any(p.startswith(RISKY) for p in paths) else "light"


def untracked(base: str, paths: Sequence[str], repo: Path = REPO) -> List[str]:
    """New files git doesn't track yet; they belong to no range of commits."""
    if ".." in base:
        return []
    return git("ls-files", "--others", "--exclude-standard", "--", *paths, repo=repo).splitlines()


def changed(base: str, folders: Sequence[str], repo: Path = REPO) -> Dict[str, int]:
    """``{path: changed lines}``, new files that git doesn't track yet included."""
    out: Dict[str, int] = {}
    for line in git("diff", "--numstat", "--no-renames", base, "--", *folders, repo=repo).splitlines():
        added, removed, path = line.split("\t", 2)
        out[path] = sum(int(n) for n in (added, removed) if n.isdigit())
    for path in untracked(base, folders, repo):
        out[path] = len((repo / path).read_bytes().splitlines())
    return out


def names(diff: str) -> List[str]:
    """Functions and classes that a changed line defines or sits in."""
    found: List[str] = []
    inside = None
    for line in diff.splitlines():
        if line.startswith(("diff --git", "@@")):
            inside = None
        m = re.match(r"^[ +-]\s*(?:async\s+)?(?:def|class|function)\s+([A-Za-z_]\w*)", line)
        if m:
            inside = m.group(1)
        if line[:1] in "+-" and not line.startswith(("+++", "---")) and inside:
            if not inside.startswith(("test_", "__")) and inside not in found:
                found.append(inside)
    return found[:MAX_NAMES]


def uses(name: str, skip: Sequence[str], repo: Path = REPO) -> List[str]:
    """``file:line`` of uses of ``name`` in files the change did not touch."""
    hits = git("grep", "-n", "-w", "-e", name, "--", "flickrsync", "flickrcommon", "cedarwoodcommon", "tools",
               repo=repo).splitlines()
    return [":".join(h.split(":", 2)[:2]) for h in hits if h.split(":", 1)[0] not in skip]


def diff_of(base: str, paths: Sequence[str], context: Sequence[str], repo: Path = REPO) -> str:
    if not paths:
        return ""
    with tempfile.TemporaryDirectory() as tmp:  # without this git guesses where a Python function starts, badly
        attributes = Path(tmp) / "attributes"
        attributes.write_text("*.py diff=python\n", encoding="utf-8")
        text = git("-c", f"core.attributesfile={attributes.as_posix()}", "diff", "--no-renames", *context, base, "--",
                   *paths, repo=repo)
    for path in untracked(base, paths, repo):
        body = (repo / path).read_text(encoding="utf-8", errors="replace")
        text += f"diff --git a/{path} b/{path}\nnew file\n" + "".join("+" + ln + "\n" for ln in body.splitlines())
    return text


def build(base: str, repo: Path = REPO) -> Tuple[str, str]:
    """The pack and its one-line summary."""
    code = changed(base, CODE, repo)
    docs = changed(base, DOCS, repo)
    if not code and not docs:
        raise SystemExit("Nothing changed since " + base)
    lines = sum(code.values())
    summary = (f"Depth: {depth(list(code))}. Reviewers: {2 if lines >= LARGE else 1}. "
               f"{len(code)} code and test files, {lines} changed lines.")
    # whole functions for Python only: in the dashboard's scripts one "function" is a whole tab
    code_diff = (diff_of(base, [p for p in code if p.endswith(".py")], ["--function-context"], repo)
                 + diff_of(base, [p for p in code if not p.endswith(".py")], ["--unified=8"], repo))
    docs_diff = diff_of(base, list(docs), ["--unified=2"], repo)
    # old decisions moved to the archive would swamp the pack: of that file, only what is new
    docs_diff = re.sub(r"(?s)(diff --git a/docs/DECISIONS\.md.*?)(?=\ndiff --git |\Z)",
                       lambda m: "\n".join(ln for ln in m.group(1).split("\n")
                                           if not ln.startswith("-") or ln.startswith("---")), docs_diff)
    parts = [f"# Review pack (since {base})", summary,
             "## Changed files", "\n".join(f"- {p} ({n})" for p, n in {**code, **docs}.items()),
             "## Code and tests (each changed Python function in full)", "~~~~diff\n" + code_diff + "~~~~",
             "## Plan and decisions", "~~~~diff\n" + docs_diff + "~~~~"]
    elsewhere = []
    for name in names(code_diff):
        hits = uses(name, list(code), repo)
        if hits:
            more = f" and {len(hits) - MAX_USES} more" if len(hits) > MAX_USES else ""
            elsewhere.append(f"- `{name}`: {', '.join(hits[:MAX_USES])}{more}")
    parts += ["## Changed names used in files that did not change",
              "\n".join(elsewhere) or "None found."]
    return "\n\n".join(parts) + "\n", summary


def main(argv: Sequence[str] = ()) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("base", nargs="?", default="HEAD", help="compare with this commit (default: HEAD)")
    ap.add_argument("--out", help="where to write the pack (default: the temporary folder)")
    args = ap.parse_args(list(argv) or sys.argv[1:])
    text, summary = build(args.base)
    out = Path(args.out) if args.out else Path(tempfile.gettempdir()) / "flickrsync-review-pack.md"
    if REPO in out.resolve().parents:
        raise SystemExit("The pack is not written into the code folder.")
    out.write_text(text, encoding="utf-8", newline="\n")
    print(summary)
    print(f"{out} ({len(text) // 1024} KB)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
