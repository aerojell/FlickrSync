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
from flickrsync import heic, config, flickr, strip  # noqa: E402
from test_matcher import NOW  # noqa: E402
from test_uploader import WAIT, UploaderBase  # noqa: E402

URL = "https://live.staticflickr.com/1/{}_o"
COMPUTER = "a1b2c3"


def stripped(path: Path) -> bytes:
    with strip.open_for_upload(path, True) as up:
        return b"".join(iter(lambda: up.read(4096), b""))


class FakeClient:
    """Holds what "arrived" for each file, and answers like the real client."""

    def __init__(self, user="1@N00"):
        self.user, self.photos, self.originals, self.calls = user, [], {}, []
        self.pool = self

    def add(self, path: Path, original: bytes, by: str = f'flickrsync:by="{COMPUTER}"', tags: str = "keepmerealcheck",
            free: bool = False, secret: bool = True):
        """``free``: Flickr gives no ``url_o`` (a free account); ``secret``: it still gives the original's secret."""
        fid = len(self.photos) + 1
        sha1 = hashlib.sha1(path.read_bytes()).hexdigest()
        photo = {"id": str(fid), "media": "photo", "tags": tags, "dateupload": "1000", "server": "7",
                 "machine_tags": f"flickrsync:sha1={sha1} {by}"}
        if free:
            if secret:
                photo.update(originalsecret="abc", originalformat="jpg")
            built = f"https://live.staticflickr.com/7/{fid}_abc_o.jpg"
            self.originals[built] = original
        else:
            photo["url_o"] = URL.format(fid)
            self.originals[URL.format(fid)] = original
        self.photos.append(photo)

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
                                {"v": 1, config.LOCAL: {"name": "Test PC"}})
        config.save_identity(self.data, config.Identity(COMPUTER, "machine", 0))
        with redirect_stdout(io.StringIO()):
            rf.cmd_samples(argparse.Namespace(folder=str(self.photos)))
        self.paths = sorted(self.photos.iterdir())

    def run_check(self, client, account="1@N00", data=None, originals=None):
        args = argparse.Namespace(folder=str(self.photos), account=account, data=str(data or self.data), name=None,
                                  wait=0, originals=originals)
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
        self.assertIn("computer ID kept", report)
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

    def test_a_changed_computer_id_and_a_converted_tiff_are_findings(self):
        client = FakeClient()
        tiff = self.paths[2]
        client.add(tiff, b"\xff\xd8 a jpeg Flickr made", by="flickrsync:by=Test")
        code, report = self.run_check(client)
        self.assertIn("computer ID CHANGED", report)
        self.assertIn("another format", report)
        self.assertIn("1 passed, 0 FAILED, 2 not on Flickr", report)
        self.assertEqual(code, 1)  # files not on Flickr: incomplete, never a pass
        self.assertIn("INCOMPLETE", report)

    def test_free_account_original_is_fetched_by_its_secret(self):
        client = FakeClient()
        for p in self.paths:
            client.add(p, stripped(p), free=True, by=f"flickrsync:by={COMPUTER}")
        code, report = self.run_check(client)
        self.assertEqual(code, 0, report)
        self.assertIn("an address built from the original's secret", report)
        self.assertNotIn("CHANGED", report)

    def test_free_account_unstripped_original_still_fails(self):
        client = FakeClient()
        client.add(self.paths[0], self.paths[0].read_bytes(), free=True)
        code, report = self.run_check(client)
        self.assertEqual(code, 1)
        self.assertIn("the original on Flickr holds", report)

    def test_no_address_and_no_secret_asks_for_a_hand_download_then_uses_it(self):
        client = FakeClient()
        client.add(self.paths[0], b"", free=True, secret=False)
        code, report = self.run_check(client)
        self.assertEqual(code, 1)
        self.assertIn("--originals", report)
        mine = Path(self.tmp.name) / "mine"
        mine.mkdir()
        (mine / "people-jpeg_1_o.jpg").write_bytes(stripped(self.paths[0]))
        code, report = self.run_check(client, originals=mine)
        self.assertIn("1 passed, 0 FAILED", report)
        self.assertIn("the file you downloaded", report)
        (mine / "people-jpeg_1_o.jpg").write_bytes(self.paths[0].read_bytes())  # a hand copy that still has the data
        code, report = self.run_check(client, originals=mine)
        self.assertIn("0 passed, 1 FAILED", report)

    def test_a_429_from_the_image_server_is_waited_out_then_gives_up_with_a_hint(self):
        client = FakeClient()
        client.add(self.paths[0], stripped(self.paths[0]))
        real = client.request
        busy = [429, 429]  # two "too many requests", then the file

        def request(method, url, headers, **kw):
            if busy:
                return argparse.Namespace(status=busy.pop(), headers={"retry-after": "7"}, body=b"")
            return real(method, url, headers, **kw)
        client.request = request
        waits = []
        with mock.patch.object(rf, "_pause", waits.append):
            code, report = self.run_check(client)
        self.assertEqual(waits, [7, 7])
        self.assertIn("1 passed, 0 FAILED", report)
        client.request = lambda *a, **k: argparse.Namespace(status=429, headers={}, body=b"")
        waits.clear()
        with mock.patch.object(rf, "_pause", waits.append):
            code, report = self.run_check(client)
        self.assertEqual(waits, [60, 60, 60])
        self.assertIn("HTTP 429", report)
        self.assertIn("--originals", report)
        self.assertEqual(code, 1)

    def test_wrong_account_checks_nothing(self):
        client = FakeClient(user="9@N99")
        with self.assertRaises(SystemExit) as caught:
            self.run_check(client)
        self.assertIn("9@N99", str(caught.exception))
        self.assertEqual(client.calls, [flickr.TEST_LOGIN])

    def test_refuses_the_real_data_folder(self):
        client = FakeClient()
        # The "real" folder is a made-up one that exists, so the test gives the same answer on a computer with no
        # real FlickrSync (the check compares folders that exist, so it needs one).
        usual = self.data.parent / "real-flickrsync"
        usual.mkdir()
        with mock.patch.object(config, "data_dir", return_value=usual):
            for folder in (usual, usual / "inside"):
                with self.assertRaises(SystemExit) as caught:
                    self.run_check(client, data=folder)
                self.assertIn("real FlickrSync", str(caught.exception))
            self.assertEqual(client.calls, [])
            # a different folder is not refused as the real one: the check runs
            self.run_check(client)
            self.assertIn(flickr.TEST_LOGIN, client.calls)

    def test_refuses_a_big_library(self):
        client = FakeClient()
        client.call = mock.Mock(side_effect=[{"user": {"id": "1@N00"}}, {"photos": {"pages": 50, "photo": []}}])
        with self.assertRaises(SystemExit) as caught:
            self.run_check(client)
        self.assertIn("not a test account", str(caught.exception))


class WireCheckTest(unittest.TestCase):
    """What FlickrSync's upload code puts on the wire, caught by a server on this computer."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.photos = Path(self.tmp.name) / "photos"
        with redirect_stdout(io.StringIO()):
            rf.cmd_samples(argparse.Namespace(folder=str(self.photos)))
        self.paths = sorted(self.photos.iterdir())

    def run_wire(self):
        report = realcheck.Report("wire")
        with redirect_stdout(io.StringIO()):
            code = rf.wire_check(report, self.paths, [rf.NAME])
        return code, report.buf.getvalue()

    def test_the_bytes_sent_hold_no_people_data(self):
        code, report = self.run_wire()
        self.assertEqual(code, 0, report)
        self.assertIn("3 passed, 0 FAILED", report)

    def test_it_fails_when_the_stripper_is_bypassed(self):
        real = strip.open_for_upload
        with mock.patch.object(strip, "open_for_upload", lambda path, remove_people=True, names=(): real(path, False)):
            code, report = self.run_wire()
        self.assertEqual(code, 1)
        self.assertIn(f"the bytes sent hold {rf.NAME}", report)

    def test_a_listed_name_still_in_the_bytes_sent_fails_and_is_hidden(self):
        report = realcheck.Report("wire")
        real = strip.open_for_upload
        with mock.patch.object(strip, "open_for_upload", lambda path, remove_people=True, names=(): real(path, False)):
            with redirect_stdout(io.StringIO()):
                code = rf.wire_check(report, self.paths, [], remove=[rf.NAME])
        text = report.buf.getvalue()
        self.assertEqual(code, 1, text)
        self.assertIn("the bytes sent hold name 1", text)
        self.assertNotIn(rf.NAME, text)

    def test_a_video_is_not_counted_as_checked(self):
        video = self.photos / "clip.mp4"
        video.write_bytes(b"\x00\x00\x00\x18ftypmp42" + b"x" * 40)
        self.paths = [video]
        code, report = self.run_wire()
        self.assertEqual(code, 1)  # nothing was checked, so it is never a pass
        self.assertIn("0 passed, 0 FAILED, 1 not checked", report)

    def test_the_server_only_ever_sees_this_computer(self):
        server = rf.CaptureServer()
        self.addCleanup(server.close)
        ep = server.client().endpoints
        for url in (ep.rest, ep.upload, ep.oauth):
            self.assertTrue(url.startswith("http://127.0.0.1:"), url)


@unittest.skipUnless(heic.available(), "pillow and pillow-heif aren't installed")
class PicturesCheckTest(unittest.TestCase):
    """``pictures``: each photo against its copy on the test account (decision #228)."""

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        base = Path(tmp.name)
        self.photos, self.data = base / "photos", base / "data"
        self.data.mkdir()
        self.photos.mkdir()
        config.save_login(self.data, config.Login("k", "s", "t", "ts", "1@N00", "tester"))
        from PIL import Image, ImageDraw
        self.paths = []
        for n, box in enumerate(([0, 0, 200, 100], [150, 150, 399, 299])):
            img = Image.new("RGB", (400, 300), "white")
            ImageDraw.Draw(img).rectangle(box, fill="black")
            self.paths.append(self.photos / f"{n}.jpg")
            img.save(self.paths[-1])

    def run_check(self, client):
        args = argparse.Namespace(folder=str(self.photos), account="1@N00", data=str(self.data))
        report = realcheck.Report("pictures")
        with redirect_stdout(io.StringIO()), mock.patch.object(report, "save"):
            code = rf.pictures_check(args, report, client=client)
        return code, report.buf.getvalue()

    def test_own_copies_pass(self):
        client = FakeClient()
        for p in self.paths:
            client.add(p, p.read_bytes(), free=True)
        code, report = self.run_check(client)
        self.assertEqual(code, 0, report)
        self.assertIn("2 passed, 0 FAILED, 0 can't be compared, 0 not checked", report)
        self.assertNotIn("staticflickr", report)

    def test_a_copy_that_looks_different_fails(self):
        client = FakeClient()
        client.add(self.paths[0], self.paths[1].read_bytes(), free=True)
        code, report = self.run_check(client)
        self.assertEqual(code, 1, report)
        self.assertIn("1 FAILED", report)
        self.assertIn("1 not checked", report)


class OriginalCheckTest(unittest.TestCase):
    """``original``: a hand-downloaded file against the photo it came from (decision #215)."""

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.tmp = Path(tmp.name)
        with redirect_stdout(io.StringIO()):
            rf.cmd_samples(argparse.Namespace(folder=str(self.tmp / "photos")))
        self.source = self.tmp / "photos" / "people-jpeg.jpg"

    def run_check(self, got: bytes, source: Path = None, names=(rf.NAME,)):
        downloaded = self.tmp / "12345_abc_o.jpg"
        downloaded.write_bytes(got)
        r = realcheck.Report("original")
        with redirect_stdout(io.StringIO()):
            code = rf.original_check(r, downloaded, source or self.source, list(names))
        return code, r.buf.getvalue()

    def test_the_stripped_copy_passes_and_the_report_hides_the_name(self):
        code, text = self.run_check(stripped(self.source))
        self.assertEqual(code, 0, text)
        self.assertIn("PASS", text)
        self.assertNotIn(rf.NAME, text)
        self.assertIn("name 1", text)

    def test_the_unstripped_photo_fails(self):
        code, text = self.run_check(self.source.read_bytes())
        self.assertEqual(code, 1)
        self.assertIn("NOT PASSED", text)
        self.assertNotIn(rf.NAME, text)

    def test_a_changed_download_fails(self):
        code, text = self.run_check(stripped(self.source) + b"x")
        self.assertEqual(code, 1)
        self.assertIn("differs", text)

    def test_a_photo_without_people_proves_nothing(self):
        plain = self.tmp / "plain.jpg"
        plain.write_bytes(stripped(self.source))
        code, text = self.run_check(plain.read_bytes(), source=plain)
        self.assertEqual(code, 1)
        self.assertIn("PROVES NOTHING", text)

    def test_a_listed_name_left_in_the_download_fails_and_is_hidden(self):
        got = stripped(self.source) + "Pen\u0303a".encode("utf-8")
        downloaded = self.tmp / "12345_abc_o.jpg"
        downloaded.write_bytes(got)
        r = realcheck.Report("original")
        with redirect_stdout(io.StringIO()):
            rf.original_check(r, downloaded, self.source, [rf.NAME], remove=["Pe\u00f1a"])
        text = r.buf.getvalue()
        self.assertIn("the downloaded file holds name 2", text)
        self.assertNotIn("Pe\u00f1a", text)

    def test_a_tiff_is_not_compared_byte_for_byte(self):  # Flickr hands back a JPEG
        source = self.tmp / "photos" / "people-tiff.tif"
        code, text = self.run_check(b"\xff\xd8 a jpeg without people", source=source)
        self.assertEqual(code, 0, text)
        self.assertIn("TIFF: Flickr keeps it as a JPEG", text)
        code, text = self.run_check(b"\xff\xd8 " + rf.NAME.encode(), source=source)
        self.assertEqual(code, 1, text)

    def test_the_command_needs_both_files(self):
        args = argparse.Namespace(file=str(self.tmp / "none.jpg"), source=str(self.source), name=None)
        with self.assertRaises(SystemExit):
            rf.cmd_original(args, realcheck.Report)


class RealUploaderOverHttp(UploaderBase):
    """The real Uploader and the real client, sending the samples over HTTP to a server on this computer."""

    def sent(self, strip_people):
        self.settings["strip_people"] = strip_people
        server = rf.CaptureServer()
        self.addCleanup(server.close)
        self.up.client = server.client()
        for name, data in (("people-jpeg.jpg", rf._jpeg(320, 240, 60)), ("people-png.png", rf._png(264, 200, 90)),
                           ("people-tiff.tif", rf._tiff(232, 184, 160))):
            self.add(name, data=data)
            self.run_to_ready()
            self.assertEqual(self.up.upload_next(NOW + WAIT).kind, "uploaded", name)
        return [got["photo"] for got in server.received]

    def test_nothing_identifying_is_sent(self):
        photos = self.sent(True)
        self.assertEqual(len(photos), 3)
        for photo in photos:
            self.assertEqual(rf._holds(photo, [rf.NAME]), [])
            self.assertIn(rf.KEEP.encode(), photo)

    def test_with_stripping_off_the_same_files_do_carry_it(self):
        for photo in self.sent(False):
            self.assertIn(rf.NAME, rf._holds(photo, [rf.NAME]))


if __name__ == "__main__":
    unittest.main()
