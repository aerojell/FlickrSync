"""tools/check_secrets.py on a throwaway repository (decision #230). Made-up values are joined at run time, so this
file passes the check itself."""
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

SCRIPT = Path(__file__).resolve().parents[1] / "tools" / "check_secrets.py"
NOREPLY = "1+someone@users.noreply.github.com"
PRIVATE = "someone" + "@" + "gmail.com"


@unittest.skipUnless(shutil.which("git"), "git isn't installed")
class CheckSecrets(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(self.tmp.cleanup)
        self.repo = Path(self.tmp.name)
        self.env = {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}
        self.env.update(GIT_CONFIG_GLOBAL=os.devnull, GIT_CONFIG_NOSYSTEM="1")
        self.git("init", "-q")
        self.git("config", "user.name", "Someone")
        self.git("config", "user.email", NOREPLY)

    def git(self, *args):
        subprocess.run(["git", *args], cwd=self.repo, env=self.env, check=True, capture_output=True)

    def run_check(self, name, text):
        path = self.repo / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
        self.git("add", "-f", "--", name)
        return subprocess.run([sys.executable, str(SCRIPT)], cwd=self.repo, env=self.env,
                              capture_output=True, text=True)

    def test_ordinary_change_passes(self):
        done = self.run_check("a.py", f"x = 1  # {NOREPLY}, a@example.com\napi_key = load()\n")
        self.assertEqual((0, ""), (done.returncode, done.stderr))

    def test_secret_shapes_are_stopped_and_never_printed(self):
        values = {
            "a private key": "-----BEGIN RSA " + "PRIVATE KEY-----",
            "a GitHub token": "gh" + "p_" + "A1b2" * 9,
            "a Flickr token": "72157" + "720000000000-" + "0123456789abcdef",
            "a key or password written out": "API_KEY = " + '"' + "0123456789abcdef" * 2 + '"',
            "an email address": PRIVATE,
        }
        for what, value in values.items():
            with self.subTest(what):
                done = self.run_check("a.py", f"first\n{value}\n")
                self.assertEqual(1, done.returncode)
                self.assertIn(f"a.py:2: {what}", done.stderr)
                self.assertNotIn(value, done.stderr)

    def test_marked_line_passes(self):
        done = self.run_check("a.py", f"{PRIVATE}  # secret-ok\n")
        self.assertEqual(0, done.returncode, done.stderr)

    def test_data_files_are_stopped(self):
        for name in ("login.json", "data/state.db", "a.log", ".env", "p/IMG_1.HEIC"):
            with self.subTest(name):
                done = self.run_check(name, "x\n")
                self.assertEqual(1, done.returncode)
                self.assertIn(f"{name}: a data, key or photo file", done.stderr)
                self.git("rm", "-q", "--cached", "--", name)

    def test_private_author_email_is_stopped(self):
        self.git("config", "user.email", PRIVATE)
        done = self.run_check("a.txt", "x\n")
        self.assertEqual(1, done.returncode)
        self.assertIn("noreply", done.stderr)
        self.assertNotIn(PRIVATE, done.stderr)


if __name__ == "__main__":
    unittest.main()
