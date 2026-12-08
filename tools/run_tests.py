"""Run the tests several files at a time: the same tests as `python -m unittest discover -s tests`, sooner.

Usage: python tools/run_tests.py [--slow] [-j N] [name ...]

Each test file runs in its own process. ``--slow`` sets FLICKRSYNC_SLOW_TESTS=1. A name runs only the files whose
name contains it (``uploader``). A file's output is shown only if it fails. Standard library only.
"""
import argparse
import json
import os
import subprocess
import sys
import tempfile
import time
import unittest
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
TESTS = REPO / "tests"
MAX_JOBS = 8

#: Started first, longest first, so the run doesn't end waiting for one of them. Only the order depends on this.
FIRST = ("test_footprint", "test_soak", "test_claims", "test_setuptab")


def modules(tests=TESTS):
    """Every test module ``discover`` would find: ``test*.py`` here and in the packages below."""
    found = [p.stem for p in sorted(tests.glob("test*.py"))]
    for package in sorted(p.parent for p in tests.glob("*/__init__.py")):
        found += [f"{package.name}.{name}" for name in modules(package)]
    return found


def worker(module, out, tests):
    """One module in this process; the counts go to ``out``."""
    sys.path[0:1] = [str(tests), str(REPO)]
    suite = unittest.defaultTestLoader.loadTestsFromName(module)
    r = unittest.TextTestRunner(verbosity=1).run(suite)
    counts = {"run": r.testsRun, "failures": len(r.failures) + len(r.unexpectedSuccesses),
              "errors": len(r.errors), "skipped": len(r.skipped)}
    Path(out).write_text(json.dumps(counts), encoding="utf-8")
    return 0 if r.wasSuccessful() else 1


def run_module(module, folder, env, tests=TESTS):
    """``(module, counts, passed, output, seconds)``. A process that dies without counting is one error."""
    out = Path(folder) / f"{module}.json"
    started = time.monotonic()
    done = subprocess.run([sys.executable, str(Path(__file__).resolve()), "--worker", module, str(out), str(tests)],
                          cwd=REPO, env=env, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                          stderr=subprocess.STDOUT, text=True, errors="replace")
    seconds = time.monotonic() - started
    output = done.stdout
    try:
        counts = json.loads(out.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        counts = {"run": 0, "failures": 0, "errors": 1, "skipped": 0}
        output += f"\nERROR: {module} (the process ended with code {done.returncode} before finishing)\n"
        return module, counts, False, output, seconds
    return module, counts, done.returncode == 0, output, seconds


def run(names, jobs, env, tests=TESTS, report=print):
    """Run these modules and return the exit code."""
    started = time.monotonic()
    totals = {"run": 0, "failures": 0, "errors": 0, "skipped": 0}
    failed = []

    def take(result):
        module, counts, passed, output, seconds = result
        for key in totals:
            totals[key] += counts[key]
        report(f"{'ok  ' if passed else 'FAIL'} {module}  {counts['run']} tests, {seconds:.0f} s")
        if not passed:
            failed.append(module)
            report(output)

    order = sorted(names, key=lambda m: FIRST.index(m) if m in FIRST else len(FIRST))
    with tempfile.TemporaryDirectory() as folder:
        with ThreadPoolExecutor(max_workers=jobs) as pool:
            for future in as_completed([pool.submit(run_module, m, folder, env, tests) for m in order]):
                take(future.result())
    report("-" * 70)
    report(f"Ran {totals['run']} tests in {time.monotonic() - started:.3f}s")
    notes = ", ".join(f"{k}={totals[k]}" for k in ("failures", "errors", "skipped") if totals[k])
    verdict = "FAILED" if failed else "OK"
    report(f"{verdict} ({notes})" if notes else verdict)
    if failed:
        report("Failed: " + ", ".join(sorted(failed)))
    return 1 if failed else 0


def main(argv):
    if argv[:1] == ["--worker"]:
        return worker(argv[1], argv[2], argv[3])
    parser = argparse.ArgumentParser(description="Run the tests several files at a time.")
    parser.add_argument("names", nargs="*", help="only the test files whose name contains one of these")
    parser.add_argument("--slow", action="store_true", help="include the slow soak and footprint tests")
    parser.add_argument("-j", "--jobs", type=int, default=min(MAX_JOBS, os.cpu_count() or 1))
    args = parser.parse_args(argv)
    chosen = [m for m in modules() if not args.names or any(n in m for n in args.names)]
    if not chosen:
        parser.error("no test file has that name")
    env = dict(os.environ)
    if args.slow:
        env["FLICKRSYNC_SLOW_TESTS"] = "1"
    sys.stdout.reconfigure(errors="replace")
    return run(chosen, max(1, args.jobs), env, report=lambda text: print(text, flush=True))


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
