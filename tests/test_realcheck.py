"""The people-data check against a test Flickr account (tools/realcheck_flickr.py), with a fake Flickr."""
import argparse
import hashlib
import io
import os
import sys
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest import mock

import support  # noqa: F401  (makes the repository importable)

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "tools"))

import realcheck  # noqa: E402
import realcheck_flickr as rf  # noqa: E402
from cedarwoodcommon import files  # noqa: E402
from flickrsync import config, flickr, strip  # noqa: E402

URL = "https://live.staticflickr.com/1/{}_o"
COMPUTER = "Test PC (A-1)"


def stripped(path: Path) -> bytes:
    with strip.open_for_upload(path, True) as up:
        return b"".join(iter(lambda: up.read(4096), b""))


class FakeClient:
    """Holds what "arrived" for each file, and answers like the real client."""

    def __init__(self, user="1@N00"):
        self.user, self.photos, self.originals, self.calls = user, [], {}, []
        self.pool = self

    def add(self, path: Path, original: bytes, by: str = f'flickrsync:by="{COMPUTER}"', tags: str = "keepmerealcheck"):
        fid = len(self.photos) + 1
        sha1 = hashlib.sha1(path.read_bytes()).hexdigest()
        self.originals[URL.format(fid)] = original
        self.photos.append({"id": str(fid), "media": "photo", "url_o": URL.format(fid), "tags": tags,
                            "dateupload": "1000", "machine_tags": f"flickrsync:sha1={sha1} {by}"})

    def call(self, method, params=None, **kw):
        self.calls.append(method)
        if method == flickr.TEST_LOGIN:
            return {"user": {"id": self.user, "username": {"_content": "tester"}}}
        assert method == flickr.GET_PHOTOS, method
        return {"photos": {"pages": 1, "total": len(self.photos), "photo": self.photos}}

    def _image_url_ok(self, url):
        return url.startswith("https://live.staticflickr.com/")

    def request(self, method, url, headers, **kw):
        return argparse.Namespace(status=200, body=self.originals[url])

    def head_size(self, url):
        return len(self.originals[url])


class RealcheckFlickrTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        base = Path(self.tmp.name)
        self.photos, self.data = base / "photos", base / "data"
        self.data.mkdir()
        config.save_login(self.data, config.Login("k", "s", "t", "ts", "1@N00", "tester"))
        files.atomic_write_json(self.data / config.SETTINGS_FILE,
                                {"v": 1, config.LOCAL: {"computer_name": COMPUTER}})
        with redirect_stdout(io.StringIO()):
            rf.cmd_samples(argparse.Namespace(folder=str(self.photos)))
        self.paths = sorted(self.photos.iterdir())

    def run_check(self, client, account="1@N00", data=None):
        args = argparse.Namespace(folder=str(self.photos), account=account, data=str(data or self.data), name=None,
                                  wait=0)
        with redirect_stdout(io.StringIO()):
            report = realcheck.Report("flickr")
            code = rf.check(args, report, client=client)
        return code, report.buf.getvalue()

    def test_samples_hold_people_data_that_stripping_removes(self):
        self.assertEqual([p.suffix for p in self.paths], [".jpg", ".png", ".tif"])
        for p in self.paths:
            found = rf._holds(p.read_bytes(), [rf.NAME])
            self.assertIn(rf.NAME, found)
            self.assertIn("mwg-rs:Regions", found)
            self.assertEqual(rf._holds(stripped(p), [rf.NAME]), [], p.name)
            self.assertIn(rf.KEEP.encode(), stripped(p))

    def test_samples_refuse_a_folder_with_files(self):
        with self.assertRaises(SystemExit):
            rf.cmd_samples(argparse.Namespace(folder=str(self.photos)))

    def test_passes_when_the_stripped_copies_arrived(self):
        client = FakeClient()
        for p in self.paths:
            client.add(p, stripped(p))
        code, report = self.run_check(client)
        self.assertEqual(code, 0, report)
        self.assertIn("3 passed, 0 FAILED, 0 not on Flickr", report)
        self.assertIn("computer name kept", report)
        self.assertNotIn("staticflickr", report)  # an original's address is as good as the photo

    def test_fails_when_an_unstripped_original_arrived(self):
        client = FakeClient()
        client.add(self.paths[0], self.paths[0].read_bytes())
        for p in self.paths[1:]:
            client.add(p, stripped(p))
        code, report = self.run_check(client)
        self.assertEqual(code, 1)
        self.assertIn("2 passed, 1 FAILED", report)
        self.assertIn(f"the original on Flickr holds {rf.NAME}", report)

    def test_fails_when_a_flickr_tag_names_the_person(self):
        client = FakeClient()
        client.add(self.paths[0], stripped(self.paths[0]), tags="zzyzxrealcheck")
        code, report = self.run_check(client)
        self.assertEqual(code, 1)
        self.assertIn("FAIL Flickr tags name", report)

    def test_a_cut_computer_name_and_a_converted_tiff_are_findings(self):
        client = FakeClient()
        tiff = self.paths[2]
        client.add(tiff, b"\xff\xd8 a jpeg Flickr made", by="flickrsync:by=Test")
        code, report = self.run_check(client)
        self.assertIn("computer name CHANGED", report)
        self.assertIn("another format", report)
        self.assertIn("1 passed, 0 FAILED, 2 not on Flickr", report)
        self.assertEqual(code, 1)  # files not on Flickr: incomplete, never a pass
        self.assertIn("INCOMPLETE", report)

    def test_wrong_account_checks_nothing(self):
        client = FakeClient(user="9@N99")
        with self.assertRaises(SystemExit) as caught:
            self.run_check(client)
        self.assertIn("9@N99", str(caught.exception))
        self.assertEqual(client.calls, [flickr.TEST_LOGIN])

    def test_refuses_the_real_data_folder(self):
        client = FakeClient()
        usual = config.data_dir(env={k: v for k, v in os.environ.items() if k != config.DATA_ENV})
        for folder in (usual, usual / "inside"):
            with self.assertRaises(SystemExit) as caught:
                self.run_check(client, data=folder)
            self.assertIn("real FlickrSync", str(caught.exception))
        self.assertEqual(client.calls, [])

    def test_refuses_a_big_library(self):
        client = FakeClient()
        client.call = mock.Mock(side_effect=[{"user": {"id": "1@N00"}}, {"photos": {"pages": 50, "photo": []}}])
        with self.assertRaises(SystemExit) as caught:
            self.run_check(client)
        self.assertIn("not a test account", str(caught.exception))


if __name__ == "__main__":
    unittest.main()
