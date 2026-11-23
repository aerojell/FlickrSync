"""People-tag removal from the uploaded copy of a JPEG (flickrsync/strip.py)."""
import hashlib
import os
import struct
import tempfile
import unittest
from pathlib import Path

import support  # noqa: F401  (makes the repository importable)

from cedarwoodcommon import metadata
from flickrsync import strip

RDF = "http://www.w3.org/1999/02/22-rdf-syntax-ns#"


def xmp(inner: str, extra_ns: str = "") -> bytes:
    return ('<?xpacket begin="﻿" id="W5M0MpCehiHzreSzNTczkc9d"?>\n'
            '<x:xmpmeta xmlns:x="adobe:ns:meta/"><rdf:RDF xmlns:rdf="%s">'
            '<rdf:Description rdf:about="" xmlns:dc="http://purl.org/dc/elements/1.1/" '
            'xmlns:mwg-rs="http://www.metadataworkinggroup.com/schemas/regions/" '
            'xmlns:stArea="http://ns.adobe.com/xmp/sType/Area#" '
            'xmlns:lr="http://ns.adobe.com/lightroom/1.0/" '
            'xmlns:Iptc4xmpExt="http://iptc.org/std/Iptc4xmpExt/2008-02-29/" '
            'xmlns:MP="http://ns.microsoft.com/photo/1.2/" '
            'xmlns:MPRI="http://ns.microsoft.com/photo/1.2/t/RegionInfo#" '
            'xmlns:MPReg="http://ns.microsoft.com/photo/1.2/t/Region#" '
            'xmlns:xmp="http://ns.adobe.com/xap/1.0/" %s>%s</rdf:Description>'
            '</rdf:RDF></x:xmpmeta>\n<?xpacket end="w"?>' % (RDF, extra_ns, inner)).encode("utf-8")


REGIONS = ('<mwg-rs:Regions rdf:parseType="Resource"><mwg-rs:RegionList><rdf:Bag><rdf:li '
           'rdf:parseType="Resource"><mwg-rs:Name>Alice Example</mwg-rs:Name><mwg-rs:Type>Face</mwg-rs:Type>'
           '</rdf:li></rdf:Bag></mwg-rs:RegionList></mwg-rs:Regions>')
KEEP = '<xmp:Rating>4</xmp:Rating><xmp:CreatorTool>TestCam</xmp:CreatorTool>'


def seg(marker: int, data: bytes) -> bytes:
    return b"\xff" + bytes([marker]) + struct.pack(">H", len(data) + 2) + data


def exif_segment(date="2024:05:06 07:08:09") -> bytes:
    text = date.encode() + b"\x00"
    ifd1 = struct.pack("<H", 1) + struct.pack("<HHII", 0x8769, 4, 1, 26) + struct.pack("<I", 0)
    exif_ifd = struct.pack("<H", 1) + struct.pack("<HHII", 0x9003, 2, len(text), 44) + struct.pack("<I", 0)
    tiff = b"II*\x00" + struct.pack("<I", 8) + ifd1 + exif_ifd
    tiff += b"\x00" * (44 - len(tiff)) + text
    return seg(0xE1, b"Exif\x00\x00" + tiff)


def make_jpeg(path, segments=(), scan=b"\x12\x34\x56" * 5000):
    sof = seg(0xC0, struct.pack(">BHHB", 8, 48, 64, 1) + b"\x01\x11\x00")
    sos = seg(0xDA, b"\x01\x01\x00\x00\x3f\x00")
    Path(path).write_bytes(b"\xff\xd8" + b"".join(segments) + sof + sos + scan + b"\xff\xd9")
    return path


def read_all(up) -> bytes:
    out = b""
    while True:
        chunk = up.read(7000)
        if not chunk:
            return out
        out += chunk


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self.tmp.name)

    def tearDown(self):
        self.tmp.cleanup()

    def jpeg(self, segments, name="a.jpg", **kw):
        return make_jpeg(self.dir / name, segments, **kw)


class CleanXmp(unittest.TestCase):
    def test_regions_person_and_microsoft_fields_removed_and_rest_kept(self):
        inner = (KEEP + REGIONS +
                 '<Iptc4xmpExt:PersonInImage><rdf:Bag><rdf:li>Bob</rdf:li></rdf:Bag></Iptc4xmpExt:PersonInImage>'
                 '<MP:RegionInfo rdf:parseType="Resource"><MPRI:Regions><rdf:Bag><rdf:li rdf:parseType="Resource">'
                 '<MPReg:PersonDisplayName>Carol</MPReg:PersonDisplayName></rdf:li></rdf:Bag></MPRI:Regions>'
                 '</MP:RegionInfo>')
        out = strip.clean_xmp(xmp(inner)).decode("utf-8")
        for gone in ("Alice", "Bob", "Carol", "Regions", "PersonInImage", "RegionInfo"):
            self.assertNotIn(gone, out)
        self.assertIn("TestCam", out)
        self.assertIn("<xmp:Rating>4</xmp:Rating>", out)

    def test_people_keyword_branches_and_their_plain_copies_removed(self):
        inner = ('<lr:hierarchicalSubject><rdf:Bag><rdf:li>People|Dana</rdf:li><rdf:li>Places|Paris</rdf:li>'
                 '</rdf:Bag></lr:hierarchicalSubject>'
                 '<dc:subject><rdf:Bag><rdf:li>Dana</rdf:li><rdf:li>Paris</rdf:li><rdf:li>People</rdf:li></rdf:Bag>'
                 '</dc:subject>')
        out = strip.clean_xmp(xmp(inner)).decode("utf-8")
        self.assertNotIn("Dana", out)
        self.assertNotIn(">People", out)
        self.assertIn("Places|Paris", out)
        self.assertIn(">Paris<", out)

    def test_a_region_name_also_leaves_the_keywords(self):
        inner = REGIONS + '<dc:subject><rdf:Bag><rdf:li>Alice Example</rdf:li><rdf:li>beach</rdf:li></rdf:Bag></dc:subject>'
        out = strip.clean_xmp(xmp(inner)).decode("utf-8")
        self.assertNotIn("Alice", out)
        self.assertIn("beach", out)

    def test_people_in_attribute_form_removed(self):
        out = strip.clean_xmp(xmp(KEEP, extra_ns='MP:RegionInfoX="1" mwg-rs:Foo="bar"')).decode("utf-8")
        self.assertNotIn("mwg-rs:Foo", out)
        self.assertNotIn("bar", out)
        self.assertIn("TestCam", out)

    def test_no_people_data_returns_the_same_bytes(self):
        data = xmp(KEEP)
        self.assertIs(strip.clean_xmp(data), data)

    def test_unsafe_xmp_is_refused(self):
        for bad in (b"not xml at all", xmp(KEEP)[:80],
                    b'<?xml version="1.0"?><!DOCTYPE x [<!ENTITY a "bbbb">]><x>&a;</x>',
                    b'<!doctype x><x/>'):
            with self.assertRaises(strip.XmpUnsafe):
                strip.clean_xmp(bad)

    def test_output_is_valid_xml_in_an_xpacket(self):
        out = strip.clean_xmp(xmp(KEEP + REGIONS))
        self.assertTrue(out.startswith(b"<?xpacket begin="))
        self.assertTrue(out.endswith(b'<?xpacket end="w"?>'))
        import xml.etree.ElementTree as ET
        ET.fromstring(out)


class OpenForUpload(Base):
    def test_header_is_cleaned_and_image_data_streams_unchanged(self):
        scan = os.urandom(300000)
        path = self.jpeg([exif_segment(), seg(0xE1, strip.XMP_ID + xmp(KEEP + REGIONS))], scan=scan)
        before = path.read_bytes()
        with strip.open_for_upload(path) as up:
            self.assertTrue(up.changed)
            data = read_all(up)
        self.assertEqual(len(data), up.size)
        self.assertNotIn(b"Alice", data)
        self.assertNotIn(b"Regions", data)
        self.assertTrue(data.endswith(scan + b"\xff\xd9"))
        self.assertEqual(path.read_bytes(), before)  # original untouched

    def test_result_is_still_a_readable_jpeg_with_exif_kept(self):
        path = self.jpeg([exif_segment("2023:01:02 03:04:05"), seg(0xE1, strip.XMP_ID + xmp(KEEP + REGIONS))])
        with strip.open_for_upload(path) as up:
            (self.dir / "out.jpg").write_bytes(read_all(up))
        info = metadata.read_media(self.dir / "out.jpg")
        self.assertEqual((info.width, info.height), (64, 48))
        self.assertIsNotNone(info.taken)
        orig = metadata.read_media(path)
        self.assertEqual(info.taken, orig.taken)

    def test_reads_in_any_chunk_size_give_the_same_bytes(self):
        path = self.jpeg([seg(0xE1, strip.XMP_ID + xmp(KEEP + REGIONS))])
        with strip.open_for_upload(path) as up:
            whole = up.read()
        for n in (1, 3, 1000):
            with strip.open_for_upload(path) as up:
                got = b""
                while True:
                    c = up.read(n)
                    if not c:
                        break
                    got += c
            self.assertEqual(got, whole)

    def test_unchanged_when_there_is_nothing_to_remove(self):
        path = self.jpeg([exif_segment(), seg(0xE1, strip.XMP_ID + xmp(KEEP))])
        with strip.open_for_upload(path) as up:
            self.assertFalse(up.changed)
            self.assertEqual(read_all(up), path.read_bytes())
            self.assertEqual(up.size, path.stat().st_size)

    def test_unchanged_when_the_setting_is_off(self):
        path = self.jpeg([seg(0xE1, strip.XMP_ID + xmp(KEEP + REGIONS))])
        with strip.open_for_upload(path, remove_people=False) as up:
            self.assertFalse(up.changed)
            self.assertEqual(read_all(up), path.read_bytes())

    def test_other_file_types_are_sent_as_they_are(self):
        for name, data in (("a.png", b"\x89PNG\r\n\x1a\n" + b"Regions" * 50), ("a.mp4", b"\x00\x00\x00\x18ftypmp42" + b"x" * 40),
                           ("a.txt", b"")):
            p = self.dir / name
            p.write_bytes(data)
            with strip.open_for_upload(p) as up:
                self.assertFalse(up.changed)
                self.assertEqual(read_all(up), data)

    def test_the_type_comes_from_the_bytes_not_the_name(self):
        path = self.jpeg([seg(0xE1, strip.XMP_ID + xmp(KEEP + REGIONS))], name="photo.dat")
        with strip.open_for_upload(path) as up:
            self.assertTrue(up.changed)

    def test_unparseable_xmp_block_is_dropped_but_exif_kept(self):
        path = self.jpeg([exif_segment(), seg(0xE1, strip.XMP_ID + b"<broken Alice Regions"), seg(0xE2, b"ICC_PROFILE\x00abc")])
        with strip.open_for_upload(path) as up:
            self.assertTrue(up.changed)
            data = read_all(up)
        self.assertNotIn(b"Alice", data)
        self.assertNotIn(strip.XMP_ID, data)
        self.assertIn(b"Exif\x00\x00", data)
        self.assertIn(b"ICC_PROFILE", data)

    def test_extended_xmp_is_always_dropped(self):
        path = self.jpeg([seg(0xE1, strip.XMP_EXT_ID + b"0" * 32 + b"Alice")])
        with strip.open_for_upload(path) as up:
            self.assertTrue(up.changed)
            self.assertNotIn(b"Alice", read_all(up))

    def test_damaged_header_raises_and_closes_the_file(self):
        good = self.jpeg([seg(0xE1, strip.XMP_ID + xmp(KEEP + REGIONS))])
        cut = self.dir / "cut.jpg"
        cut.write_bytes(good.read_bytes()[:200])
        with self.assertRaises(strip.StripError):
            strip.open_for_upload(cut)
        cut.unlink()  # not locked: the file was closed (matters on Windows)
        bad = self.dir / "bad.jpg"
        bad.write_bytes(b"\xff\xd8" + b"\x00" * 50)
        with self.assertRaises(strip.StripError):
            strip.open_for_upload(bad)
        bad = self.dir / "short.jpg"
        bad.write_bytes(b"\xff\xd8\xff\xe1\x00\x01")
        with self.assertRaises(strip.StripError):
            strip.open_for_upload(bad)

    def test_a_huge_header_is_refused(self):
        segs = [seg(0xE2, b"x" * 65000)] * 140
        path = self.jpeg(segs)
        with self.assertRaises(strip.StripError):
            strip.open_for_upload(path)

    def test_fill_bytes_and_restart_markers_in_the_header_are_handled(self):
        path = self.dir / "fill.jpg"
        sof = seg(0xC0, struct.pack(">BHHB", 8, 48, 64, 1) + b"\x01\x11\x00")
        sos = seg(0xDA, b"\x01\x01\x00\x00\x3f\x00")
        path.write_bytes(b"\xff\xd8\xff\xff" + seg(0xE1, strip.XMP_ID + xmp(KEEP + REGIONS)) + sof + sos + b"data\xff\xd9")
        with strip.open_for_upload(path) as up:
            data = read_all(up)
        self.assertNotIn(b"Alice", data)
        self.assertTrue(data.endswith(b"data\xff\xd9"))

    def test_fingerprint_of_the_original_is_not_affected(self):
        path = self.jpeg([seg(0xE1, strip.XMP_ID + xmp(KEEP + REGIONS))])
        sha = hashlib.sha1(path.read_bytes()).hexdigest()
        with strip.open_for_upload(path) as up:
            read_all(up)
        self.assertEqual(hashlib.sha1(path.read_bytes()).hexdigest(), sha)

    def test_only_the_header_is_read_into_memory(self):
        path = self.jpeg([seg(0xE1, strip.XMP_ID + xmp(KEEP + REGIONS))], scan=b"\x00" * 6_000_000)
        import tracemalloc
        tracemalloc.start()
        with strip.open_for_upload(path) as up:
            while up.read(65536):
                pass
        _, peak = tracemalloc.get_traced_memory()
        tracemalloc.stop()
        self.assertLess(peak, 1_000_000)


if __name__ == "__main__":
    unittest.main()
