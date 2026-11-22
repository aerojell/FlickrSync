"""The static checks in codescan.py catch what they're meant to catch."""
import unittest

import support  # noqa: F401
import codescan as S

ALLOWED = S.FLICKRSYNC_METHODS


def methods(src, allowed=frozenset(), rel="flickrcommon/x.py"):
    return S.method_name_problems(rel, src, allowed)


class MethodNameScanTest(unittest.TestCase):
    def test_catches_every_form(self):
        bad = [
            'M = "flickr.photos.delete"',
            'M = "flickr.photos." + "delete"',
            'M = "flickr." "photos.setMeta"',  # implicit concatenation
            'verb = "delete"\nM = f"flickr.photos.{verb}"',
            'M = "photos.delete"',  # prefix added elsewhere
            'M = "photosets.addPhoto"',
            'M = "photos.comments.addComment"',
            'x = 1  # call flickr.photos.setTags here',  # comments count too
            '"""Docs mention flickr.photosets.create."""',
            'URL = "https://up.flickr.com/services/replace/"',
            'URL = "https://up.flickr.com/services/upload/"',  # only the shared client may
        ]
        for src in bad:
            with self.subTest(src):
                self.assertNotEqual(methods(src), [])
                self.assertNotEqual(methods(src, ALLOWED, "flickrsync/flickr.py"), [])

    def test_allowlist_applies_to_flickrsync_only(self):
        src = 'ALLOWED = {"flickr.test.login", "flickr.people.getPhotos"}'
        self.assertEqual(methods(src, ALLOWED, "flickrsync/flickr.py"), [])
        self.assertNotEqual(methods(src), [])  # the shared packages may name none
        self.assertNotEqual(methods('M = "flickr.people.getInfo"', ALLOWED, "flickrsync/flickr.py"), [])

    def test_ordinary_text_is_fine(self):
        ok = [
            'URL = "https://api.flickr.com/services/rest"',
            'URL = "https://www.flickr.com/services/oauth/"',
            'p = "photos.db"\nq = "tags.json"\nstats.records += 1',
            'name = "people.txt"',
            'r = re.compile(r"^flickr(\\.[A-Za-z]+){2,}$")',
        ]
        for src in ok:
            with self.subTest(src):
                self.assertEqual(methods(src), [])
        self.assertEqual(methods('U = "https://up.flickr.com/services/upload/"', rel=S._UPLOAD_HOME), [])


class ImportScanTest(unittest.TestCase):
    def test_direction(self):
        self.assertEqual(S.import_problems("x.py", "import os, json\nfrom . import files\n", "cedarwoodcommon"), [])
        self.assertEqual(S.import_problems("x.py", "from cedarwoodcommon import files", "flickrcommon"), [])
        for src, pkg in [("import flickrcommon", "cedarwoodcommon"), ("from flickrsync import db", "flickrcommon"),
                         ("from flickrcommon.match import x", "cedarwoodcommon"), ("import requests", "flickrcommon"),
                         ("import organizer", "flickrsync"),
                         ("import importlib\nm = importlib.import_module('flickrcommon.exchange')", "cedarwoodcommon"),
                         ("m = __import__('flickrsync')", "flickrcommon")]:
            with self.subTest(src):
                self.assertNotEqual(S.import_problems("x.py", src, pkg), [])

    def test_pillow_only_on_first_use(self):
        lazy = "def convert():\n    from PIL import Image\n    import pillow_heif\n"
        self.assertEqual(S.import_problems("x.py", lazy, "flickrsync"), [])
        for src in ["from PIL import Image", "try:\n    import pillow_heif\nexcept ImportError:\n    pass"]:
            self.assertNotEqual(S.import_problems("x.py", src, "flickrsync"), [])
        self.assertNotEqual(S.import_problems("x.py", lazy, "flickrcommon"), [])  # shared code: never


class CompatScanTest(unittest.TestCase):
    def test_newer_features_are_caught(self):
        bad = [
            "import tomllib",
            "from datetime import UTC",
            "import datetime\nx = datetime.UTC",
            "import datetime as dt\nx = dt.UTC",
            "from typing import Self",
            "import itertools\nitertools.batched([], 2)",
            "from enum import StrEnum",
            "raise ExceptionGroup('x', [])",
            "type Point = tuple[int, int]",  # 3.12 syntax
            "def f[T](x: T) -> T:\n    return x",  # 3.12 syntax
        ]
        for src in bad:
            with self.subTest(src):
                self.assertNotEqual(S.compat_problems("x.py", src), [])

    def test_310_code_is_fine(self):
        ok = "from __future__ import annotations\nimport datetime\nx = datetime.timezone.utc\n" \
             "match x:\n    case _:\n        pass\ndef f(a: int | None) -> list[str]:\n    return []\n"
        self.assertEqual(S.compat_problems("x.py", ok), [])


if __name__ == "__main__":
    unittest.main()
