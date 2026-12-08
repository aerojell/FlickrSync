"""Turn the output of `tools/run_tests.py` (or `python -m unittest`) into GitHub Actions annotations.

Usage: python tools/ci_annotate.py test-output.txt

Prints one `::error` line per failed or errored test (with the last line of its
traceback) and a `::notice` with the totals, so the failures show on the run's page
and in the Actions API without downloading logs. Standard library only.
"""
import re
import sys

MAX = 40


def esc(text):
    return text.replace("%", "%25").replace("\r", "%0D").replace("\n", "%0A")


def main(path):
    with open(path, encoding="utf-8", errors="replace") as f:
        lines = f.read().splitlines()
    blocks, cur = [], None
    for line in lines:
        m = re.match(r"^(ERROR|FAIL): (.+)$", line)
        if m:
            cur = [m.group(1), m.group(2), []]
            blocks.append(cur)
        elif line.startswith("=" * 20) or line.startswith("Ran "):
            cur = None
        elif cur is not None and line.strip() and not line.startswith("-" * 20):
            cur[2].append(line.strip())
    for kind, name, body in blocks[:MAX]:
        last = body[-1] if body else ""
        print("::error title=%s %s::%s" % (kind, esc(name), esc(last[:300])))
    if len(blocks) > MAX:
        print("::warning::%d more failures not shown" % (len(blocks) - MAX))
    totals = [l for l in lines if l.startswith("Ran ") or l.startswith("FAILED") or l == "OK" or l.startswith("OK (")]
    print("::notice title=unittest::%s" % esc(" | ".join(totals)))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1]))
