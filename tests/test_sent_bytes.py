"""The bytes sent are the bytes that were fingerprinted (decision #277): same size and time, other content."""
import hashlib
import io
import os
import unittest
from unittest import mock

import support  # noqa: F401
from flickrcommon import flickrclient as fc
from flickrsync import heic, strip
from flickrsync import uploader as U
from test_flickrclient import ClientTestBase
from test_heic import HAVE as HAVE_HEIC, make_heic
from test_matcher import NOW, OLD, photo
from test_metadata import jpeg, tiff, video
from test_strip import KEEP, REGIONS, make_png, xmp
from test_uploader import ST, WAIT, FakeClient, UploaderBase

BIG = 200_000  # several 64 KB pieces


def tag(data):
    return f"flickrsync:sha1={hashlib.sha1(data).hexdigest()}"


def tagged(scan):
    """A JPEG with people tags, so its header is rewritten for the upload."""
    return jpeg(exif=tiff(original="2018:03:01 10:00:00"),
                extra_segments=[(0xE1, strip.XMP_ID + xmp(KEEP + REGIONS))], scan=scan)


class SentBase(UploaderBase):
    def swap(self, path, data):
        """Other content under the same size and modified time."""
        self.assertEqual(len(data), path.stat().st_size)
        self.assertNotEqual(data, path.read_bytes())
        path.write_bytes(data)
        os.utime(path, (OLD, OLD))

    def ready(self, name, data):
        p = self.add(name, data=data)
        self.assertEqual(self.run_to_ready()[1].won, 1)
        return p

    def again(self, start):
        """Checked, claimed and tried once more."""
        self.m.check_pending(start)
        self.up.keep_claims(start)
        self.up.claim_next(start)
        self.up.settle(start + WAIT)
        return self.up.upload_next(start + WAIT)

    def sha1(self, name):
        return self.con.execute("SELECT sha1 FROM files WHERE name = ?", (name,)).fetchone()[0]


class PartClient(FakeClient):
    """Keeps what had been handed over when the stream refused to go on."""
    got = b""
    size = 0
    after_first = None

    def upload(self, fileobj, size, filename, params, **kw):
        self.got, self.size = b"", size
        while len(self.got) < size:
            self.got += fileobj.read(min(65536, size - len(self.got)))
            if self.after_first is not None:
                self.after_first, change = None, self.after_first
                change()
        return super().upload(io.BytesIO(self.got), size, filename, params, **kw)


class OtherContent(SentBase):
    def setUp(self):
        super().setUp()
        self.client = self.up.client = PartClient()

    def check(self, name, old, new):
        p = self.ready(name, old)
        self.swap(p, new)
        res = self.up.upload_next(NOW + WAIT)
        self.assertEqual((res.kind, self.client.calls, self.status(name)), ("changed", [], ST.PENDING))
        self.assertLess(len(self.client.got), self.client.size)  # cut short: the last piece never went
        self.assertIsNone(self.sha1(name))
        self.assertIn("isn't what was fingerprinted", self.con.execute("SELECT detail FROM events ORDER BY id DESC").fetchone()[0])
        self.assertEqual([x["e"] for x in self.ledger_lines()], ["start", "fail"])
        self.assertEqual(self.again(NOW + 2 * WAIT).kind, "uploaded")
        self.assertIn(tag(new), self.client.calls[0]["params"]["tags"])
        self.assertNotIn(tag(old), self.client.calls[0]["params"]["tags"])
        self.assertEqual(self.up._mismatch, {})
        return self.client.calls[0]["data"]

    def test_a_plain_photo(self):
        self.assertEqual(self.check("a.jpg", photo(scan=b"1" * BIG), photo(scan=b"2" * BIG)), photo(scan=b"2" * BIG))

    def test_a_small_photo_sends_nothing_at_all(self):
        self.check("a.jpg", photo(scan=b"1" * 500), photo(scan=b"2" * 500))

    def test_a_photo_whose_people_tags_are_removed(self):
        sent = self.check("a.jpg", tagged(b"1" * BIG), tagged(b"2" * BIG))
        self.assertNotIn(b"Alice", sent)

    def test_only_the_part_that_is_not_sent_differs(self):
        """The original's header is rewritten for the upload, but a change in it still counts."""
        old = tagged(b"1" * BIG)
        self.assertIn(b"Alice", old)
        self.check("a.jpg", old, old.replace(b"Alice", b"Alina"))

    def test_a_png(self):
        old = make_png(self.tmp / "x.png").read_bytes()
        self.check("a.png", old, old.replace(b"TestCam", b"TestCbm"))

    def test_a_video(self):
        old = video(created=1_500_000_000) + b"1" * BIG
        self.check("a.mp4", old, old[:-BIG] + b"2" * BIG)

    def test_changed_while_it_is_sent(self):
        old, new = photo(scan=b"1" * BIG), photo(scan=b"2" * BIG)
        p = self.ready("a.jpg", old)
        self.client.after_first = lambda: self.swap(p, new)
        self.assertEqual(self.up.upload_next(NOW + WAIT).kind, "changed")
        self.assertEqual(self.client.calls, [])

    def test_unchanged_files_still_upload(self):
        for name, data in (("a.jpg", photo(scan=b"1" * BIG)), ("b.jpg", tagged(b"1" * BIG)),
                           ("c.mp4", video(created=1_500_000_000)),
                           ("d.png", make_png(self.tmp / "x.png").read_bytes())):
            with self.subTest(name):
                self.add(name, data=data)
                self.assertEqual(self.again(NOW).kind, "uploaded")
                self.assertIn(tag(data), self.client.calls[-1]["params"]["tags"])

    def test_a_file_being_rewritten_is_not_blamed_for_its_structure(self):
        p = self.ready("a.jpg", photo(scan=b"1" * 500))
        self.swap(p, photo(scan=b"2" * 500))
        with mock.patch.object(strip, "open_for_upload", side_effect=strip.StripError("header cut short")):
            self.assertEqual(self.up.upload_next(NOW + WAIT).kind, "changed")

    @unittest.skipUnless(HAVE_HEIC, "pillow and pillow-heif aren't installed")
    def test_a_heic_is_checked_before_it_is_converted(self):
        src = self.tmp / "x.heic"
        make_heic(src)
        old = src.read_bytes()
        p = self.ready("a.heic", old)
        self.swap(p, old[:-1] + bytes([old[-1] ^ 1]))
        with mock.patch.object(heic, "convert_to_jpeg") as convert:
            self.assertEqual(self.up.upload_next(NOW + WAIT).kind, "changed")
        convert.assert_not_called()
        self.swap(p, old)
        self.assertEqual(self.again(NOW + 2 * WAIT).kind, "uploaded")


class OtherDetails(SentBase):
    def test_changed_between_the_check_and_the_claim(self):
        """The fingerprint is the new content's, but the duplicate check used the old date."""
        p = self.add("a.jpg", data=photo(taken="2018:03:01 10:00:00"))
        self.swap(p, photo(taken="2019:03:01 10:00:00"))
        self.run_to_ready()
        self.assertEqual(self.sha1("a.jpg"), hashlib.sha1(p.read_bytes()).digest())
        self.assertEqual(self.up.upload_next(NOW + WAIT).kind, "changed")
        self.assertEqual((self.client.calls, self.ledger_lines()), ([], []))
        self.assertEqual(self.again(NOW + 2 * WAIT).kind, "uploaded")

    def test_another_type_under_the_same_name(self):
        p = self.add("a.jpg", data=photo())
        png = make_png(self.tmp / "x.png").read_bytes()
        self.swap(p, png + b"\0" * (len(photo()) - len(png)))
        self.run_to_ready()
        self.assertEqual(self.up.upload_next(NOW + WAIT).kind, "changed")
        self.assertEqual(self.again(NOW + 2 * WAIT).kind, "uploaded")
        self.assertEqual(self.client.calls[0]["ctype"], "image/png")


class Repeated(SentBase):
    def test_the_third_in_a_row_is_a_problem(self):
        p = self.ready("a.jpg", photo(scan=b"0" * 99))
        kinds, t = [], NOW + WAIT
        for n in range(1, U.MISMATCH_TRIES + 1):
            real = strip.open_for_upload

            def late(*a, **k):
                self.swap(p, photo(scan=str(n).encode() * 99))
                return real(*a, **k)
            with mock.patch.object(strip, "open_for_upload", late):
                kinds.append((self.up.upload_next(t) if n == 1 else self.again(t)).kind)
            t += 2 * WAIT
        self.assertEqual(kinds, ["changed", "changed", "problem"])
        self.assertEqual((self.status("a.jpg"), self.client.calls), (ST.PROBLEM, []))
        self.assertIn(U.MISMATCHED, self.con.execute("SELECT detail FROM events ORDER BY id DESC").fetchone()[0])
        self.assertEqual(self.up._mismatch, {})  # Retry starts a new count

    def test_a_new_size_or_time_starts_a_new_count(self):
        p = self.ready("a.jpg", photo(scan=b"1" * 99))
        self.swap(p, photo(scan=b"2" * 99))
        self.up.upload_next(NOW + WAIT)
        fid, (tries, size, mtime) = next(iter(self.up._mismatch.items()))
        row = self.up._row(fid)
        self.assertEqual((tries, size, mtime), (1, row.size, row.mtime))
        row.mtime += 1
        self.up._content_changed(row, NOW, started=False)
        self.assertEqual(self.up._mismatch[fid][0], 1)

    def test_only_so_many_are_remembered(self):
        self.ready("a.jpg", photo())
        row = self.up._row(1)
        with mock.patch.object(U, "MISMATCH_MAX", 3):
            self.up._mismatch = {n: (1, 1, 1) for n in range(100, 103)}
            self.up._content_changed(row, NOW, started=False)
        self.assertEqual(list(self.up._mismatch), [101, 102, 1])

    def test_another_apps_wrong_fingerprint_is_used_only_once(self):
        asked = []
        self.up._fingerprint = lambda row: asked.append(row.id) or b"\x01" * 20
        data = photo()
        self.ready("a.jpg", data)
        self.assertEqual(self.up.upload_next(NOW + WAIT).kind, "changed")
        self.assertEqual((len(asked), self.client.calls), (1, []))
        self.assertEqual(self.again(NOW + 2 * WAIT).kind, "uploaded")
        self.assertEqual(len(asked), 1)
        self.assertIn(tag(data), self.client.calls[0]["params"]["tags"])


class OnTheWire(ClientTestBase):
    """With the real client and a real connection: a file that doesn't match never arrives complete."""

    def send(self, sha1, data):
        path = support_tmp(self) / "a.jpg"
        path.write_bytes(data)
        client = self.client(allowed=[fc.UPLOAD])
        with strip.open_for_upload(path, False, (), sha1) as up:
            return client.upload(up, up.size, "a.jpg", {"title": "a"})

    def test_a_mismatch_cuts_the_request_short(self):
        data = photo(scan=b"1" * BIG)
        with self.assertRaises(strip.ContentChanged):
            self.send(b"\x01" * 20, data)
        self.srv.shutdown()
        self.srv.server_close()
        for r in self.srv.requests:  # the server may or may not have noticed yet
            self.assertLess(len(r["body"]), int(r["headers"]["Content-Length"]))
            self.assertNotIn(data[-60_000:], r["body"])

    def test_a_match_arrives_whole(self):
        data = photo(scan=b"1" * BIG)
        self.srv.reply(200, b'<rsp stat="ok"><photoid>42</photoid></rsp>')
        self.assertEqual(self.send(hashlib.sha1(data).digest(), data), 42)
        self.assertIn(data, self.srv.requests[0]["body"])


def support_tmp(case):
    import tempfile
    from pathlib import Path
    tmp = tempfile.TemporaryDirectory()
    case.addCleanup(tmp.cleanup)
    return Path(tmp.name)


if __name__ == "__main__":
    unittest.main()
