"""The bytes sent are the bytes that were fingerprinted (decision #277): same size and time, other content."""
import hashlib
import io
import os
import time
import unittest
from unittest import mock

import support  # noqa: F401
from flickrcommon import flickrclient as fc
from flickrsync import heic, scanner, strip
from flickrsync import uploader as U
from test_flickrclient import ClientTestBase
from test_heic import HAVE as HAVE_HEIC, make_heic
from test_matcher import NOW, OLD, photo
from test_metadata import jpeg, tiff, video
from test_strip import KEEP, REGIONS, make_png, xmp
from test_uploader import RE, ST, WAIT, FakeClient, UploaderBase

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


    def test_emptied_just_before_it_is_opened(self):
        p = self.ready("a.jpg", photo())
        real = strip.open_for_upload

        def emptied(*a, **k):
            p.write_bytes(b"")
            return real(*a, **k)
        with mock.patch.object(strip, "open_for_upload", emptied):
            self.assertEqual(self.up.upload_next(NOW + WAIT).kind, "changed")
        self.assertEqual(self.client.calls, [])

    def test_a_header_that_reads_differently_a_second_time(self):
        """The rewritten header comes from its own read; the fingerprint only covers a later one."""
        for name, data, plan in (("a.jpg", tagged(b"1" * 99), "_plan"),
                                 ("b.png", make_png(self.tmp / "x.png").read_bytes(), "_plan_png")):
            with self.subTest(name):
                p = self.tmp / name
                p.write_bytes(data)
                real, seen = getattr(strip, plan), []

                def flips(f, *a):
                    seen.append(1)
                    return real(f, *a) if len(seen) > 1 else (b"other", 9)
                sha1 = hashlib.sha1(data).digest()
                with mock.patch.object(strip, plan, flips), self.assertRaises(strip.ContentChanged):
                    strip.open_for_upload(p, True, (), sha1)
                strip.open_for_upload(p, True, (), sha1).close()


class Copies(SentBase):
    """A file skipped as a copy is looked at again when the other one is not sent after all (decision #279)."""

    def pair(self):
        data = photo(scan=b"1" * 99)
        a = self.add("a.jpg", data=data)
        self.add("b.jpg", data=data)
        self.run_to_ready()
        self.assertEqual((self.status("a.jpg"), self.state("b.jpg")), (ST.CLAIMED, (ST.SKIPPED, RE.LOCAL_COPY)))
        return a, data

    def state(self, name):
        return self.row(name)[:2]

    def test_the_other_ones_content_changed(self):
        a, data = self.pair()
        self.swap(a, photo(scan=b"2" * 99, taken="2019:01:01 10:00:00"))
        self.assertEqual(self.up.upload_next(NOW + WAIT).kind, "changed")
        self.assertEqual(self.state("b.jpg"), (ST.PENDING, None))
        self.again(NOW + 2 * WAIT)
        self.up.upload_next(NOW + 3 * WAIT)
        self.assertEqual({hashlib.sha1(c["data"]).digest() for c in self.client.calls},
                         {hashlib.sha1(data).digest(), hashlib.sha1(a.read_bytes()).digest()})

    def test_the_other_one_is_deleted_before_it_is_sent(self):
        a, _ = self.pair()
        a.unlink()
        self.scan()
        self.assertEqual(self.state("b.jpg"), (ST.PENDING, None))

    def test_the_other_one_is_edited_before_it_is_sent(self):
        a, _ = self.pair()
        a.write_bytes(photo(scan=b"3" * 500))
        os.utime(a, (OLD, OLD))
        self.scan()
        self.assertEqual(self.state("b.jpg"), (ST.PENDING, None))

    def test_deleted_as_it_is_opened(self):
        a, _ = self.pair()
        with mock.patch.object(strip, "open_for_upload", side_effect=FileNotFoundError()):
            self.assertEqual(self.up.upload_next(NOW + WAIT).kind, "vanished")
        self.assertEqual(self.state("b.jpg"), (ST.PENDING, None))

    def test_a_copy_of_an_uploaded_file_stays_skipped(self):
        a, _ = self.pair()
        self.assertEqual(self.up.upload_next(NOW + WAIT).kind, "uploaded")
        a.unlink()
        self.scan()
        self.assertEqual(self.state("b.jpg"), (ST.SKIPPED, RE.LOCAL_COPY))

    def test_a_copy_of_a_file_flickr_never_confirmed_is_for_the_user_to_decide(self):
        a, _ = self.pair()
        self.up._problem(self.up._row(1), NOW, "never confirmed", reason=RE.INTERRUPTED)
        self.assertEqual(self.state("b.jpg"), (ST.SKIPPED, RE.LOCAL_COPY))
        a.unlink()
        self.scan()
        self.assertEqual(self.state("b.jpg"), (ST.PROBLEM, RE.INTERRUPTED))
        fid, detail = self.con.execute("SELECT file_id, detail FROM events ORDER BY id DESC").fetchone()
        self.assertEqual(fid, self.con.execute("SELECT id FROM files WHERE name = 'b.jpg'").fetchone()[0])
        self.assertIn("never confirmed", detail)
        self.m.check_pending(NOW)
        self.up.claim_next(NOW)
        self.assertEqual((self.state("b.jpg"), self.client.calls), ((ST.PROBLEM, RE.INTERRUPTED), []))
        self.assertTrue(self.up.resolve_interrupted(fid, False, NOW))  # "Upload again"
        self.assertEqual(self.again(NOW + 2 * WAIT).kind, "uploaded")

    def edit(self, path, scan):
        path.write_bytes(photo(scan=scan))
        os.utime(path, (OLD, OLD))
        self.scan()

    def test_a_copy_stays_skipped_however_often_an_uploaded_file_changes(self):
        for then in ("edited", "deleted"):
            with self.subTest(then):
                self.setUp()
                a, _ = self.pair()
                self.add("c.jpg")  # an empty folder would count as an unplugged drive
                self.assertEqual(self.up.upload_next(NOW + WAIT).kind, "uploaded")
                self.edit(a, b"3" * 500)
                self.m.check_pending(NOW + 2 * WAIT)  # the new version waits to be sent
                self.assertEqual(self.status("a.jpg"), ST.QUEUED)
                if then == "edited":
                    self.edit(a, b"4" * 700)
                else:
                    a.unlink()
                    self.scan()
                self.assertEqual(self.state("b.jpg"), (ST.SKIPPED, RE.LOCAL_COPY))

    def test_a_copy_stays_skipped_when_the_other_one_was_found_on_flickr(self):
        a, _ = self.pair()
        self.up._problem(self.up._row(1), NOW, "never confirmed", reason=RE.INTERRUPTED)
        self.assertTrue(self.up.resolve_interrupted(1, True, NOW))  # "It's on Flickr"
        self.edit(a, b"3" * 500)
        self.m.check_pending(NOW)
        self.edit(a, b"4" * 700)
        self.assertEqual(self.state("b.jpg"), (ST.SKIPPED, RE.LOCAL_COPY))

    def test_the_other_one_goes_while_it_waits_to_be_checked_again(self):
        for then in ("edited", "deleted"):
            with self.subTest(then):
                self.setUp()
                a, _ = self.pair()
                self.add("c.jpg")
                self.up._problem(self.up._row(1), NOW, "refused")
                self.con.execute("UPDATE files SET status = ?, reason = NULL WHERE id = 1", (ST.PENDING,))  # Retry
                if then == "edited":
                    self.edit(a, b"3" * 500)
                else:
                    a.unlink()
                    self.scan()
                self.assertEqual(self.state("b.jpg"), (ST.PENDING, None))

    def link(self, name):
        return self.con.execute("SELECT dup_id FROM files WHERE name = ?", (name,)).fetchone()[0]

    def test_a_copy_of_a_copy_of_an_uploaded_file_stays_skipped(self):
        a, data = self.pair()
        self.add("c.jpg", data=data)
        self.run_to_ready()
        self.con.execute("UPDATE files SET dup_id = (SELECT id FROM files WHERE name = 'b.jpg') WHERE name = 'c.jpg'")
        self.assertEqual(self.up.upload_next(NOW + WAIT).kind, "uploaded")
        self.edit(a, b"3" * 500)
        self.edit(self.root / "b.jpg", b"4" * 700)
        self.assertEqual(self.state("c.jpg"), (ST.SKIPPED, RE.LOCAL_COPY))

    def test_the_link_goes_for_every_way_of_being_on_flickr(self):
        for reason in (RE.ON_FLICKR, RE.BY_OTHER, RE.DELETED, RE.MARKED_SAME):
            with self.subTest(reason):
                self.setUp()
                a, _ = self.pair()
                self.add("c.jpg")  # an empty folder would count as an unplugged drive
                self.con.execute("UPDATE files SET status = ?, reason = ? WHERE name = 'a.jpg'", (ST.SKIPPED, reason))
                self.assertIsNotNone(self.link("b.jpg"))
                a.unlink()
                self.scan()
                self.assertEqual((self.state("b.jpg"), self.link("b.jpg")), ((ST.SKIPPED, RE.LOCAL_COPY), None))

    def test_a_copy_that_goes_too_keeps_its_place_in_the_skip_log(self):
        self.pair()
        self.add("c.jpg")  # an empty folder would count as an unplugged drive
        for name in ("a.jpg", "b.jpg"):
            (self.root / name).unlink()
        self.scan()
        self.assertEqual(self.con.execute("SELECT path, reason FROM skip_archive").fetchall(),
                         [("b.jpg", RE.LOCAL_COPY)])

    def test_the_look_for_copies_uses_an_index(self):
        self.pair()
        self.add("c.jpg")
        self.scan()
        seen = []
        self.con.set_trace_callback(seen.append)
        self.up._start_over(self.up._row(1), NOW, 1, 1)  # releases the copy
        released = {s for s in seen if s.startswith("UPDATE files") and "dup_id IN" in s}  # the triggers list them again
        self.assertEqual(len(released), 1)  # nothing on Flickr, so no links are looked for
        self.con.execute("UPDATE files SET status = ? WHERE id = 1", (ST.UPLOADED,))
        seen.clear()
        scanner.retire(self.con, "f.id = ?", (1,), NOW)
        unlinked = {s for s in seen if s.startswith("UPDATE files") and "dup_id IN" in s}
        self.con.set_trace_callback(None)
        self.assertEqual(len(unlinked), 1)
        for update in released | unlinked:
            plan = " ".join(r[3] for r in self.con.execute("EXPLAIN QUERY PLAN " + update))
            self.assertIn("files_skipped", plan)
            self.assertNotIn("SCAN files", plan)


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
        self.assertEqual(self.ledger_lines()[-1]["e"], "fail")
        # Retry, once the file is left alone: the fingerprint known to be wrong isn't used again
        self.assertIsNone(self.sha1("a.jpg"))
        self.con.execute("UPDATE files SET status = ?", (ST.PENDING,))  # what "Retry" does
        self.assertEqual(self.again(t).kind, "uploaded")
        self.assertIn(tag(p.read_bytes()), self.client.calls[0]["params"]["tags"])

    def test_another_problem_clears_the_count(self):
        p = self.ready("a.jpg", photo(scan=b"1" * 99))
        self.swap(p, photo(scan=b"2" * 99))
        self.up.upload_next(NOW + WAIT)
        self.assertEqual(len(self.up._mismatch), 1)
        self.up._problem(self.up._row(next(iter(self.up._mismatch))), NOW, "Flickr refused it")
        self.assertEqual(self.up._mismatch, {})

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
        end = time.monotonic() + 10
        while not self.srv.requests and time.monotonic() < end:  # until the server has seen the connection close
            time.sleep(0.01)
        self.assertEqual(len(self.srv.requests), 1)
        r = self.srv.requests[0]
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
