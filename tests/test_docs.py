"""The document check (tools/check_docs.py) runs with the quick tests."""
import importlib.util
import os
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def _load():
    spec = importlib.util.spec_from_file_location("check_docs", os.path.join(ROOT, "tools", "check_docs.py"))
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class DocsTest(unittest.TestCase):
    def test_documents_are_consistent(self):
        problems = _load().run()
        self.assertEqual(problems, [], "\n" + "\n".join(problems))

    def test_checker_catches_bad_input(self):
        mod = _load()
        titles = mod.plan_titles()
        self.assertTrue(mod.resolves("Storage", titles))
        self.assertFalse(mod.resolves("No such section anywhere", titles))
        self.assertTrue(mod.HASH_RE.search("see commit a4c7ab4"))


if __name__ == "__main__":
    unittest.main()
