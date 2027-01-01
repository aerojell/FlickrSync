"""Check the project documents. Run: python tools/check_docs.py

Fails (exit 1) on:
  1. a "PLAN.md -> Section" reference that matches no heading or bold lead-in in docs/plan/;
  2. a decision number that appears twice (live and archived decision files together);
  3. a document over its size limit (CLAUDE.md counts the files it imports with @
     and the rules in .claude/rules/ that have no paths);
  4. a commit hash in a document (docs/archive/ is history and is not checked for hashes).

Standard library only. Also run by tests/test_docs.py with the quick tests.
"""
import os
import re
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

# Size limits in bytes. Archive files have no limit.
LIMITS = {
    "CLAUDE.md": 16_500,  # with everything it imports: all of it loads in every session (#304)
    "docs/STATUS.md": 8_000,
    "docs/PLAN.md": 5_000,
    "docs/DECISIONS.md": 90_000,
    "docs/FOR-OTHER-APPS.md": 50_000,
    "docs/FOR-OTHER-APPS-LOCAL.md": 30_000,
    ".claude/rules/code.md": 4_000,
    ".claude/rules/ui.md": 2_000,
    "docs/STEPS-RULES.md": 4_000,
    "docs/DESIGN.md": 15_000,
    "docs/mockup/MOCKUP.md": 12_000,
    "docs/mockup/STATES.md": 8_000,
    "docs/KNOWN-ISSUES.md": 6_000,
    "docs/KNOWN-ISSUES-DETAIL.md": 20_000,
    "docs/REAL-SERVICE-CHECKS.md": 6_000,
    "docs/session-log.md": 20_000,
    "docs/lessons.md": 6_000,
    "docs/LIMITS.md": 60_000,
}
PLAN_FILE_LIMIT = 25_000  # each file in docs/plan/

HASH_ALLOWED = {"a1b2c3d", "3f786850e387550fdab836ed7e6dc881de23001b"}  # examples: a version display, a sample SHA-1 fingerprint
HASH_RE = re.compile(r"(?<![0-9A-Za-z_])[0-9a-f]{7,40}(?![0-9A-Za-z_])")
REF_STAR_RE = re.compile(r"PLAN\.md[`')]*(?:'s)?\s*(?:→|->|\()?\s*\*([^*\n]+)\*")
REF_PLAIN_RE = re.compile(r"PLAN\.md`?\s*(?:→|->)\s*([A-Z][^*`.;,:)\n]*)")
CRLF, LF = chr(13) + chr(10), chr(10)
IMPORT_RE = re.compile(r"(?<!\S)@([^\s`]+)")
IMPORT_DEPTH = 4  # how far Claude Code follows imports
SKIP_DIRS ={".git", "__pycache__", ".venv", "venv", "node_modules"}


def read(rel):
    with open(os.path.join(ROOT, rel), encoding="utf-8", newline="") as f:
        return f.read()


def walk(exts):
    for base, dirs, files in os.walk(ROOT):
        dirs[:] = [d for d in dirs if d not in SKIP_DIRS]
        for name in files:
            if name.endswith(exts):
                yield os.path.relpath(os.path.join(base, name), ROOT).replace(os.sep, "/")


def norm(text):
    text = re.sub(r"\([^)]*\)?", "", text)  # drop parentheses
    text = re.sub(r"[*`]", "", text)
    return re.sub(r"\s+", " ", text).strip(" .:;,").lower()


def plan_titles():
    titles = set()
    d = os.path.join(ROOT, "docs", "plan")
    for name in sorted(os.listdir(d)) if os.path.isdir(d) else []:
        if not name.endswith(".md"):
            continue
        for line in read("docs/plan/" + name).splitlines():
            if line.startswith("#"):
                titles.add(norm(line.lstrip("#")))
            for m in re.finditer(r"\*\*([^*]{3,}?)\*\*", line):
                titles.add(norm(m.group(1)))
    titles.discard("")
    return titles


def resolves(ref, titles):
    r = norm(ref)
    if len(r) < 3:
        return True
    return any(r == t or (len(t) >= 4 and r.startswith(t)) or (len(r) >= 6 and t.startswith(r)) for t in titles)


def check_references(problems):
    titles = plan_titles()
    if not titles:
        problems.append("docs/plan/ has no sections")
        return
    for rel in list(walk((".md", ".py"))):
        if rel.startswith("docs/archive/") or rel.startswith("docs/mockup/drafts/") or rel == "tools/check_docs.py":
            continue
        text = read(rel)
        if "PLAN.md" not in text:
            continue
        for lineno, line in enumerate(text.splitlines(), 1):
            refs = [m.group(1) for m in REF_STAR_RE.finditer(line)]
            refs += [m.group(1) for m in REF_PLAIN_RE.finditer(line)]
            for ref in refs:
                if not resolves(ref, titles):
                    problems.append("%s:%d: reference 'PLAN.md -> %s' matches no section in docs/plan/" % (rel, lineno, ref.strip()))


def check_decisions(problems):
    seen = {}
    for rel in ("docs/DECISIONS.md", "docs/archive/DECISIONS-1-99.md", "docs/archive/DECISIONS-100-111.md",
                "docs/archive/DECISIONS-112-125.md", "docs/archive/DECISIONS-126-137.md",
                "docs/archive/DECISIONS-138-177.md", "docs/archive/DECISIONS-178-184.md",
                "docs/archive/DECISIONS-185-216.md", "docs/archive/DECISIONS-217-236.md"):
        if not os.path.exists(os.path.join(ROOT, rel)):
            continue
        for lineno, line in enumerate(read(rel).splitlines(), 1):
            m = re.match(r"\*\*(\d+)\.\s", line)
            if m:
                n = int(m.group(1))
                if n in seen:
                    problems.append("%s:%d: decision #%d is also at %s" % (rel, lineno, n, seen[n]))
                else:
                    seen[n] = "%s:%d" % (rel, lineno)


def imports(rel, problems):
    """The files `rel` imports with @, directly or through each other. Code spans and blocks don't import."""
    found, level = [], [rel]
    for _ in range(IMPORT_DEPTH):
        following = []
        for source in level:
            text = re.sub(r"(?ms)^```.*?^```", "", read(source))
            text = re.sub(r"`[^`\n]*`", "", text)
            for name in IMPORT_RE.findall(text):
                name = name.split("#")[0]  # a fragment isn't part of the file name
                target = os.path.normpath(os.path.join(os.path.dirname(source), name)).replace(os.sep, "/")
                if not os.path.isfile(os.path.join(ROOT, target)):
                    if name.endswith(".md"):
                        problems.append("%s imports %s, which is missing" % (source, name))
                elif target != rel and target not in found:
                    found.append(target)
                    following.append(target)
        level = following
    return found


def unscoped_rules():
    """Rule files with no paths: in their frontmatter. Claude Code loads these in every session."""
    found = []
    for base, _, files in os.walk(os.path.join(ROOT, ".claude", "rules")):
        for name in files:
            rel = os.path.relpath(os.path.join(base, name), ROOT).replace(os.sep, "/")
            if name.endswith(".md"):
                front = re.match(r"---\r?\n(.*?)\r?\n---", read(rel), re.S)
                if not (front and re.search(r"(?m)^paths:", front.group(1))):
                    found.append(rel)
    return sorted(found)


def size_of(rel):
    return len(read(rel).replace(CRLF, LF).encode("utf-8"))  # same size with LF or CRLF checkouts


def check_sizes(problems):
    limits = dict(LIMITS)
    d = os.path.join(ROOT, "docs", "plan")
    for name in sorted(os.listdir(d)) if os.path.isdir(d) else []:
        if name.endswith(".md"):
            limits["docs/plan/" + name] = PLAN_FILE_LIMIT
    for rel, limit in limits.items():
        path = os.path.join(ROOT, rel)
        if not os.path.exists(path):
            problems.append("%s is missing" % rel)
            continue
        size, name = size_of(rel), rel
        if rel == "CLAUDE.md":
            extra = imports(rel, problems)
            extra += [rule for rule in unscoped_rules() if rule not in extra]
            size += sum(size_of(other) for other in extra)
            if extra:
                name = "%s with %s" % (rel, ", ".join(extra))
        if size > limit:
            problems.append("%s is %d bytes, over its limit of %d" % (name, size, limit))


def check_hashes(problems):
    for rel in walk((".md",)):
        if rel.startswith("docs/archive/") or rel.startswith("docs/mockup/drafts/"):
            continue
        for lineno, line in enumerate(read(rel).splitlines(), 1):
            for m in HASH_RE.finditer(line):
                word = m.group(0)
                if word in HASH_ALLOWED or not re.search(r"\d", word) or not re.search(r"[a-f]", word):
                    continue
                problems.append("%s:%d: looks like a commit hash: %s" % (rel, lineno, word))


def run():
    problems = []
    check_references(problems)
    check_decisions(problems)
    check_sizes(problems)
    check_hashes(problems)
    return problems


def main():
    problems = run()
    for p in problems:
        print(p)
    print("check_docs: %d problem(s)" % len(problems))
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
