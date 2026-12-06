"""Claude Code hook: after an edit to a .md file, run the document check.

Reads the hook's JSON from stdin. Exit 0 when the edit is not a document or the check
passes; exit 2 with the problems on stderr, so Claude sees them, when the check fails.
Standard library only (no jq needed on Windows).
"""
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import check_docs  # noqa: E402


def main():
    try:
        event = json.load(sys.stdin)
        path = (event.get("tool_input") or {}).get("file_path") or ""
    except (ValueError, AttributeError):
        return 0
    if not path.lower().endswith(".md"):
        return 0
    problems = check_docs.run()
    if problems:
        sys.stderr.write("tools/check_docs.py found %d problem(s):\n%s\n" % (len(problems), "\n".join(problems)))
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
