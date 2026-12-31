"""The document check (tools/check_docs.py) runs with the quick tests."""
import importlib.util
import os
import tempfile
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

    def test_imported_files_count_towards_claude_md(self):
        mod = _load()
        with tempfile.TemporaryDirectory() as root:
            def write(rel, text):
                path = os.path.join(root, rel)
                os.makedirs(os.path.dirname(path), exist_ok=True)
                with open(path, "w", encoding="utf-8", newline="\n") as f:
                    f.write(text)

            write("CLAUDE.md", "@docs/a.md\nnot `see @docs/c.md`\n```\n@docs/c.md\n```\nmail a@docs/c.md\n")
            write("docs/a.md", "@b.md#part\n" + "x" * 100)  # relative to the file that imports it
            write("docs/b.md", "y" * 100)
            write("docs/c.md", "z" * 1000)
            mod.ROOT = root
            self.assertEqual(mod.imports("CLAUDE.md", []), ["docs/a.md", "docs/b.md"])

            own = mod.size_of("CLAUDE.md")
            total = own + mod.size_of("docs/a.md") + mod.size_of("docs/b.md")
            mod.LIMITS = {"CLAUDE.md": total}
            problems = []
            mod.check_sizes(problems)
            self.assertEqual(problems, [])
            mod.LIMITS = {"CLAUDE.md": total - 1}
            mod.check_sizes(problems)
            self.assertEqual(problems, ["CLAUDE.md with docs/a.md, docs/b.md is %d bytes, over its limit of %d"
                                        % (total, total - 1)])

            write(".claude/rules/scoped.md", '---\npaths:\n  - "x/**"\n---\n' + "s" * 50)
            mod.LIMITS = {"CLAUDE.md": total}
            problems = []
            mod.check_sizes(problems)
            self.assertEqual(problems, [])  # a rule with paths loads only when needed
            write(".claude/rules/sub/always.md", "r" * 50)
            mod.check_sizes(problems)
            self.assertEqual(problems, ["CLAUDE.md with docs/a.md, docs/b.md, .claude/rules/sub/always.md "
                                        "is %d bytes, over its limit of %d" % (total + 50, total)])

            write("CLAUDE.md", "@docs/gone.md\n")
            problems = []
            mod.imports("CLAUDE.md", problems)
            self.assertEqual(problems, ["CLAUDE.md imports docs/gone.md, which is missing"])


if __name__ == "__main__":
    unittest.main()
