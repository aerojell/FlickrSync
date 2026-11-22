"""Safety and structure checks over the whole code base (CLAUDE.md safety rules 1, 2, 5, 12).

* No Flickr method outside the allowlist appears in FlickrSync, and none at all
  in the shared packages; the replace endpoint appears nowhere.
* Dependencies go one way: apps -> flickrcommon -> cedarwoodcommon, standard
  library only, with Pillow imported only on first use.
* The code runs on Python 3.10.

The checks themselves are tested in test_codescan.py.
"""
import subprocess
import sys
import unittest

import support
import codescan


class SafetyScanTest(unittest.TestCase):
    def test_no_flickr_methods_outside_the_allowlist(self):
        self.assertEqual(codescan.scan_method_names(), [])

    def test_the_scan_covers_the_packages(self):
        scanned = [rel for rel, _ in codescan.python_files(codescan.SHARED_PACKAGES + codescan.APP_PACKAGES)]
        for must in ["cedarwoodcommon/files.py", "flickrcommon/flickrclient.py", "flickrcommon/match.py",
                     "flickrsync/__init__.py"]:
            self.assertIn(must, scanned)


class DependencyTest(unittest.TestCase):
    def test_import_direction(self):
        self.assertEqual(codescan.scan_imports(), [])

    def test_importing_a_package_loads_nothing_above_it(self):
        code = (
            "import sys, importlib, pkgutil\n"
            "for pkg, banned in [('cedarwoodcommon', ('flickrcommon', 'flickrsync', 'PIL')),"
            " ('flickrcommon', ('flickrsync', 'PIL'))]:\n"
            "    p = importlib.import_module(pkg)\n"
            "    for m in pkgutil.iter_modules(p.__path__):\n"
            "        importlib.import_module(pkg + '.' + m.name)\n"
            "    loaded = [n for n in sys.modules if n.split('.')[0] in banned]\n"
            "    assert not loaded, (pkg, loaded)\n"
        )
        out = subprocess.run([sys.executable, "-c", code], cwd=support.REPO, capture_output=True, text=True,
                             timeout=60)
        self.assertEqual(out.returncode, 0, out.stderr)


class CompatibilityTest(unittest.TestCase):
    def test_python_310(self):
        self.assertEqual(codescan.scan_compat(), [])


if __name__ == "__main__":
    unittest.main()
