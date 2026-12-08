"""tools/run_tests.py: it runs every test file that ``discover`` would, and a failure is never lost."""
import os
import sys
import tempfile
import unittest
from pathlib import Path

import support

sys.path.insert(0, str(support.REPO / "tools"))
import run_tests  # noqa: E402


def _tests_in(suite):
    for item in suite:
        yield from _tests_in(item) if isinstance(item, unittest.TestSuite) else (item,)


class Runner(unittest.TestCase):
    def test_it_finds_every_file_discover_finds(self):
        found = unittest.TestLoader().discover(str(run_tests.TESTS))
        wanted = {type(t).__module__ for t in _tests_in(found)}
        self.assertEqual(wanted - set(run_tests.modules()), set())

    def run_these(self, **files):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        folder = Path(tmp.name)
        for name, body in files.items():
            (folder / f"{name}.py").write_text("import os, unittest\n" + body, encoding="utf-8")
        said = []
        code = run_tests.run(run_tests.modules(folder), 2, dict(os.environ), tests=folder, report=said.append)
        return code, "\n".join(said)

    CASE = "class T(unittest.TestCase):\n    def test_it(self):\n        "

    def test_passing_files_give_the_totals(self):
        code, said = self.run_these(test_a=self.CASE + "pass\n", test_b=self.CASE + "self.skipTest('no')\n")
        self.assertEqual(code, 0)
        self.assertIn("Ran 2 tests", said)
        self.assertIn("OK (skipped=1)", said)

    def test_a_failure_an_import_error_and_a_dead_process_all_fail_the_run(self):
        code, said = self.run_these(test_fails=self.CASE + "self.fail('boom')\n", test_broken="import not_there\n",
                                    test_dies=self.CASE + "os._exit(0)\n", test_fine=self.CASE + "pass\n")
        self.assertEqual(code, 1)
        for text in ("FAIL: test_it", "boom", "not_there", "ERROR: test_dies",
                     "FAILED (failures=1, errors=2)", "Failed: test_broken, test_dies, test_fails"):
            self.assertIn(text, said)


if __name__ == "__main__":
    unittest.main()
