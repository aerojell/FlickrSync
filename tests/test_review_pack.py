"""tools/review_pack.py: the reviewer gets the whole changed function, the callers elsewhere and the right depth."""
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

import support

sys.path.insert(0, str(support.REPO / "tools"))
import review_pack  # noqa: E402


@unittest.skipUnless(shutil.which("git"), "git is not installed")
class Pack(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(tmp.cleanup)
        self.repo = Path(tmp.name)
        self.git("init", "-q")
        body = "".join(f"        x{i} = {i}\n" for i in range(30))
        self.write("flickrsync/uploader.py", "class A:\n    def send(self):\n        first = 1\n" + body +
                   "        return 'old'\n\n    def other(self):\n        a = 1\n        b = 2\n        c = 3\n        return 'untouched'\n")
        self.write("flickrsync/caller.py", "def go(a):\n    return a.send()\n")
        self.git("add", "-A")
        self.git("commit", "-q", "-m", "start")

    def git(self, *args):
        subprocess.run(["git", "-C", str(self.repo), "-c", "user.name=t", "-c", "user.email=t@example.invalid",
                        "-c", "commit.gpgsign=false", "-c", "core.autocrlf=false", *args], check=True,
                       capture_output=True)

    def write(self, name, text):
        path = self.repo / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8", newline="\n")

    def test_the_whole_function_its_callers_and_new_files_are_in_it(self):
        path = self.repo / "flickrsync/uploader.py"
        self.write("flickrsync/uploader.py", path.read_text(encoding="utf-8").replace("'old'", "'new'"))
        self.write("flickrsync/ui/fresh.js", "function fresh() {}\n")
        text, summary = review_pack.build("HEAD", self.repo)
        self.assertIn("first = 1", text)  # 30 lines above the change: only whole-function context reaches it
        self.assertNotIn("'untouched'", text)
        self.assertIn("`send`: flickrsync/caller.py:2", text)
        self.assertIn("+function fresh() {}", text)
        self.assertIn("Depth: full. Reviewers: 1.", summary)

    def test_a_screen_change_is_light_and_a_large_one_gets_two_reviewers(self):
        self.write("flickrsync/ui/big.js", "// line\n" * review_pack.LARGE)
        self.assertIn("Depth: light. Reviewers: 2.", review_pack.build("HEAD", self.repo)[1])

    def test_nothing_changed_says_so(self):
        with self.assertRaises(SystemExit):
            review_pack.build("HEAD", self.repo)


if __name__ == "__main__":
    unittest.main()
