"""People-tag removal from the uploaded copy of a JPEG (flickrsync/strip.py)."""
import hashlib
import os
import struct
import tempfile
import unittest
import zlib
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
        make_png(self.dir / "a.png")  # a PNG with no XMP at all
        for name, data in (("a.png", (self.dir / "a.png").read_bytes()), ("a.mp4", b"\x00\x00\x00\x18ftypmp42" + b"x" * 40),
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


# ------------------------------------------------------------------ PNG and TIFF

def png_chunk(ctype: bytes, data: bytes) -> bytes:
    return struct.pack(">I", len(data)) + ctype + data + struct.pack(">I", zlib.crc32(ctype + data) & 0xFFFFFFFF)


def itxt(text: bytes, compressed=False) -> bytes:
    body = zlib.compress(text) if compressed else text
    return b"XML:com.adobe.xmp\x00" + bytes([1 if compressed else 0, 0]) + b"\x00\x00" + body


def make_png(path, xmp_chunk=None, after_idat=False):
    ihdr = png_chunk(b"IHDR", struct.pack(">IIBBBBB", 4, 4, 8, 0, 0, 0, 0))
    idat = png_chunk(b"IDAT", zlib.compress(b"\x00" * 20))
    text = png_chunk(b"tEXt", b"Software\x00TestCam")
    parts = ([strip.PNG_SIG, ihdr, text] + ([] if after_idat else [xmp_chunk or b""]) + [idat] +
             ([xmp_chunk or b""] if after_idat else []) + [png_chunk(b"IEND", b"")])
    Path(path).write_bytes(b"".join(parts))
    return path


def png_chunks(data: bytes):
    pos, out = len(strip.PNG_SIG), []
    while pos < len(data):
        n = struct.unpack(">I", data[pos:pos + 4])[0]
        ctype, body = data[pos + 4:pos + 8], data[pos + 8:pos + 8 + n]
        crc = struct.unpack(">I", data[pos + 8 + n:pos + 12 + n])[0]
        out.append((ctype, body, crc == zlib.crc32(ctype + body) & 0xFFFFFFFF))
        pos += 12 + n
    return out


def make_tiff(path, packet: bytes, endian="<", big=False, pad=40):
    """One IFD with an image width and the XMP tag (700), the packet stored after the IFD."""
    e = endian
    if big:
        head = (b"II" if e == "<" else b"MM") + struct.pack(e + "HHHQ", 43, 8, 0, 16)
        ifd_len = 8 + 2 * 20 + 8
        data_off = 16 + ifd_len + pad
        entries = [struct.pack(e + "HHQQ", 256, 4, 1, 4), struct.pack(e + "HHQQ", 700, 7, len(packet), data_off)]
        ifd = struct.pack(e + "Q", len(entries)) + b"".join(entries) + struct.pack(e + "Q", 0)
    else:
        head = (b"II" if e == "<" else b"MM") + struct.pack(e + "HI", 42, 8)
        ifd_len = 2 + 2 * 12 + 4
        data_off = 8 + ifd_len + pad
        entries = [struct.pack(e + "HHII", 256, 4, 1, 4), struct.pack(e + "HHII", 700, 7, len(packet), data_off)]
        ifd = struct.pack(e + "H", len(entries)) + b"".join(entries) + struct.pack(e + "I", 0)
    Path(path).write_bytes(head + ifd + b"\xaa" * pad + packet + b"\xbb" * 50)
    return Path(path), data_off


class PngTiff(Base):
    PEOPLE = xmp(KEEP + REGIONS)

    def upload(self, path, chunk=7000, **kw):
        out = b""
        with strip.open_for_upload(path, **kw) as up:
            while True:
                piece = up.read(chunk)
                if not piece:
                    break
                out += piece
            return out, up.size, up.changed

    def test_png_itxt_people_removed_in_place_with_the_same_size_and_valid_checksums(self):
        path = make_png(self.dir / "a.png", png_chunk(b"iTXt", itxt(self.PEOPLE)))
        original = path.read_bytes()
        out, size, changed = self.upload(path)
        self.assertTrue(changed)
        self.assertEqual((len(out), size), (len(original), len(original)))
        self.assertNotIn(b"Alice", out)
        self.assertIn(b"TestCam", out)
        before, after = png_chunks(original), png_chunks(out)
        self.assertTrue(all(ok for _, _, ok in after))
        self.assertEqual([(t, len(b)) for t, b, _ in before], [(t, len(b)) for t, b, _ in after])
        self.assertEqual([x for x in before if x[0] != b"iTXt"], [x for x in after if x[0] != b"iTXt"])
        self.assertEqual(path.read_bytes(), original)  # the file itself is never touched
        cleaned = [b for t, b, _ in after if t == b"iTXt"][0]
        self.assertIn(b"<xmp:Rating>4</xmp:Rating>", cleaned)
        self.assertEqual(self.upload(path, chunk=5)[0], out)  # tiny reads cross the patch borders

    def test_png_xmp_after_the_image_data_is_cleaned_too(self):
        path = make_png(self.dir / "b.png", png_chunk(b"iTXt", itxt(self.PEOPLE)), after_idat=True)
        out, _, changed = self.upload(path)
        self.assertTrue(changed)
        self.assertNotIn(b"Alice", out)

    def test_png_without_people_is_sent_as_it_is(self):
        path = make_png(self.dir / "c.png", png_chunk(b"iTXt", itxt(xmp(KEEP))))
        out, _, changed = self.upload(path)
        self.assertFalse(changed)
        self.assertEqual(out, path.read_bytes())

    def test_png_with_a_compressed_xmp_chunk_gets_an_empty_uncompressed_one(self):
        path = make_png(self.dir / "d.png", png_chunk(b"iTXt", itxt(self.PEOPLE, compressed=True)))
        out, size, changed = self.upload(path)
        self.assertTrue(changed)
        self.assertEqual(size, len(path.read_bytes()))
        chunk = [b for t, b, ok in png_chunks(out) if t == b"iTXt"][0]
        self.assertEqual(chunk[len(b"XML:com.adobe.xmp\x00"):][:2], b"\x00\x00")  # no longer compressed
        self.assertNotIn(b"Alice", chunk)
        self.assertTrue(all(ok for _, _, ok in png_chunks(out)))

    def test_png_ztxt_xmp_becomes_a_harmless_private_chunk(self):
        data = b"XML:com.adobe.xmp\x00\x00" + zlib.compress(self.PEOPLE)
        path = make_png(self.dir / "e.png", png_chunk(b"zTXt", data))
        out, size, changed = self.upload(path)
        self.assertTrue(changed)
        self.assertEqual(size, len(path.read_bytes()))
        kinds = {t: b for t, b, ok in png_chunks(out)}
        self.assertNotIn(b"zTXt", kinds)
        self.assertEqual(set(kinds[b"prVt"]), {0})
        self.assertTrue(all(ok for _, _, ok in png_chunks(out)))

    def test_png_that_is_cut_short_raises(self):
        path = make_png(self.dir / "f.png", png_chunk(b"iTXt", itxt(self.PEOPLE)))
        path.write_bytes(path.read_bytes()[:60])
        with self.assertRaises(strip.StripError):
            strip.open_for_upload(path)

    def test_png_is_untouched_when_people_removal_is_off(self):
        path = make_png(self.dir / "g.png", png_chunk(b"iTXt", itxt(self.PEOPLE)))
        out, _, changed = self.upload(path, remove_people=False)
        self.assertFalse(changed)
        self.assertEqual(out, path.read_bytes())

    def test_tiff_xmp_cleaned_in_place_in_every_flavour(self):
        for endian in ("<", ">"):
            for big in (False, True):
                with self.subTest(endian=endian, big=big):
                    path, off = make_tiff(self.dir / f"t{endian == '<'}{big}.tif", self.PEOPLE, endian, big)
                    original = path.read_bytes()
                    out, size, changed = self.upload(path, chunk=9)
                    self.assertTrue(changed)
                    self.assertEqual((len(out), size), (len(original), len(original)))
                    self.assertNotIn(b"Alice", out)
                    self.assertIn(b"TestCam", out)
                    self.assertEqual(out[:off], original[:off])  # nothing before the XMP changed
                    self.assertEqual(out[off + len(self.PEOPLE):], original[off + len(self.PEOPLE):])
                    self.assertEqual(path.read_bytes(), original)

    def test_tiff_with_unparseable_xmp_gets_an_empty_packet_of_the_same_size(self):
        path, _ = make_tiff(self.dir / "u.tif", b"<not xml " + b"Alice" * 20)
        out, size, changed = self.upload(path)
        self.assertTrue(changed)
        self.assertEqual(size, len(path.read_bytes()))
        self.assertNotIn(b"Alice", out)

    def test_tiff_without_people_is_sent_as_it_is(self):
        path, _ = make_tiff(self.dir / "v.tif", xmp(KEEP))
        out, _, changed = self.upload(path)
        self.assertFalse(changed)
        self.assertEqual(out, path.read_bytes())

    def test_a_damaged_tiff_raises(self):
        path, _ = make_tiff(self.dir / "w.tif", self.PEOPLE)
        path.write_bytes(path.read_bytes()[:20])
        with self.assertRaises(strip.StripError):
            strip.open_for_upload(path)


# ------------------------------------------------------------------ IPTC keywords


def iim(*records) -> bytes:
    """IIM records: (record, dataset, bytes) tuples."""
    return b"".join(b"\x1c" + bytes([r, d]) + struct.pack(">H", len(t)) + t for r, d, t in records)


def kw(text: str, encoding="utf-8"):
    return (2, 25, text.encode(encoding))


def resources(iim_bytes: bytes) -> bytes:
    """Photoshop image resources: an unrelated one, then the IPTC one (0x0404)."""
    def res(rid, data, name=b""):
        pn = bytes([len(name)]) + name
        pn += b"\x00" * (len(pn) & 1)
        return b"8BIM" + struct.pack(">H", rid) + pn + struct.pack(">I", len(data)) + data + b"\x00" * (len(data) & 1)
    return res(0x03ED, b"\x00" * 7, b"ab") + res(0x0404, iim_bytes)


def app13(iim_bytes: bytes) -> bytes:
    return seg(0xED, strip._PS_ID + resources(iim_bytes))


def make_tiff_iptc(path, packet, tag, blob, endian="<"):
    """A classic TIFF: width, an optional XMP tag (700) and one IPTC (33723) or Photoshop (34377) tag."""
    e = endian
    items = ([(700, packet)] if packet is not None else []) + [(tag, blob)]
    count = 1 + len(items)
    off = 8 + 2 + count * 12 + 4
    entries, body = [struct.pack(e + "HHII", 256, 4, 1, 4)], b""
    for t, data in items:
        entries.append(struct.pack(e + "HHII", t, 7, len(data), off + len(body)))
        body += data
    ifd = struct.pack(e + "H", count) + b"".join(entries) + struct.pack(e + "I", 0)
    head = (b"II" if e == "<" else b"MM") + struct.pack(e + "HI", 42, 8)
    Path(path).write_bytes(head + ifd + body)
    return Path(path)


class IptcKeywords(Base):
    PEOPLE = xmp(KEEP + REGIONS)  # the person is "Alice Example"
    RECORDS = (kw("Alice Example"), kw("Beach"), kw("People|Bob"), kw("alice example"),
               (2, 120, b"Alice Example at the beach"))

    def jpeg_with(self, iim_bytes, xmp_first=True, name="k.jpg", packet=None):
        x = seg(0xE1, strip.XMP_ID + (self.PEOPLE if packet is None else packet))
        return self.jpeg([x, app13(iim_bytes)] if xmp_first else [app13(iim_bytes), x], name=name)

    def sent(self, path):
        with strip.open_for_upload(path) as up:
            return read_all(up), up.size, up.changed

    def test_person_keywords_are_blanked_whichever_comes_first_and_others_kept(self):
        for first in (True, False):
            with self.subTest(xmp_first=first):
                path = self.jpeg_with(iim(*self.RECORDS), first, name=f"a{first}.jpg")
                out, size, changed = self.sent(path)
                self.assertTrue(changed)
                self.assertEqual(size, len(out))
                self.assertNotIn(b"Bob", out)
                self.assertNotIn(b"Alice Example\x1c", out)  # no keyword copy is left
                self.assertEqual(out.count(b"Alice Example"), 1)  # only the caption's
                self.assertIn(b"Beach", out)
                self.assertIn(b"Alice Example at the beach", out)  # a caption is not a keyword

    def test_the_blanked_record_keeps_its_length(self):
        out, _, _ = self.sent(self.jpeg_with(iim(*self.RECORDS)))
        j = out.index(b"\x1c\x02\x19")
        self.assertEqual(out[j:j + 18], b"\x1c\x02\x19\x00\x0d" + b" " * 13)

    def test_a_name_that_xmp_doesnt_call_a_person_is_kept(self):
        path = self.jpeg_with(iim(kw("Alice Example"), kw("Beach")), packet=xmp(KEEP))
        out, _, changed = self.sent(path)
        self.assertFalse(changed)
        self.assertEqual(out, path.read_bytes())

    def test_a_people_branch_keyword_goes_even_without_xmp(self):
        path = self.jpeg([app13(iim(kw("People|Bob"), kw("Beach")))], name="p.jpg")
        out, _, changed = self.sent(path)
        self.assertTrue(changed)
        self.assertNotIn(b"Bob", out)
        self.assertIn(b"Beach", out)

    def test_latin1_and_utf8_spellings_of_a_name_both_match(self):
        packet = xmp(KEEP + REGIONS.replace("Alice Example", "Zoë Muller"))
        records = iim(kw("Zoë MULLER", "latin-1"), kw("Zoë Muller", "utf-8"), kw("Beach"))
        out, _, changed = self.sent(self.jpeg_with(records, packet=packet))
        self.assertTrue(changed)
        tail = out[out.index(b"8BIM"):]
        self.assertNotIn("Zoë".encode("latin-1"), tail)
        self.assertNotIn("Zoë".encode("utf-8"), tail)
        self.assertIn(b"Beach", tail)

    def test_long_form_lengths_and_trailing_padding_are_walked(self):
        long_record = b"\x1c\x02\x19" + struct.pack(">H", 0x8002) + struct.pack(">H", 5) + b"Alice"
        packet = xmp(KEEP + REGIONS.replace("Alice Example", "Alice"))
        out, _, changed = self.sent(self.jpeg_with(iim(kw("Beach")) + long_record + b"\x00\x00", packet=packet))
        self.assertTrue(changed)
        tail = out[out.index(b"8BIM"):]
        self.assertIn(b"Beach", tail)
        self.assertNotIn(b"Alice", tail)

    def test_a_damaged_iptc_block_raises(self):
        for bad in (b"\x1c\x02\x19\x00\x50ab", b"junk" + iim(kw("x")), b"\x1c\x02"):
            with self.subTest(bad=bad):
                with self.assertRaises(strip.StripError):
                    strip.open_for_upload(self.jpeg_with(bad))

    def test_a_cut_short_photoshop_resource_raises(self):
        data = strip._PS_ID + resources(iim(kw("Beach")))[:-10]
        with self.assertRaises(strip.StripError):
            strip.open_for_upload(self.jpeg([seg(0xED, data)], name="c.jpg"))

    def test_other_app13_segments_and_a_block_without_iptc_are_left_alone(self):
        path = self.jpeg([seg(0xED, b"Adobe_CM\x00\x01"), seg(0xED, strip._PS_ID)], name="o.jpg")
        out, _, changed = self.sent(path)
        self.assertFalse(changed)
        self.assertEqual(out, path.read_bytes())

    def test_tiff_iptc_tag_and_photoshop_tag_are_blanked_in_place(self):
        for tag, blob in ((33723, iim(*self.RECORDS)), (34377, resources(iim(*self.RECORDS)))):
            for endian in ("<", ">"):
                with self.subTest(tag=tag, endian=endian):
                    path = make_tiff_iptc(self.dir / f"i{tag}{endian == '<'}.tif", self.PEOPLE, tag, blob, endian)
                    original = path.read_bytes()
                    out, size, changed = self.sent(path)
                    self.assertTrue(changed)
                    self.assertEqual((len(out), size), (len(original), len(original)))
                    self.assertNotIn(b"Bob", out)
                    self.assertEqual(out.count(b"Alice Example"), 1)  # only the caption's
                    self.assertIn(b"Beach", out)
                    self.assertEqual(path.read_bytes(), original)

    def test_tiff_without_people_names_keeps_ordinary_keywords(self):
        path = make_tiff_iptc(self.dir / "n.tif", xmp(KEEP), 33723, iim(kw("Alice Example"), kw("Beach")))
        out, _, changed = self.sent(path)
        self.assertFalse(changed)
        self.assertEqual(out, path.read_bytes())

    def test_a_cut_short_tiff_iptc_block_raises(self):
        path = make_tiff_iptc(self.dir / "d.tif", self.PEOPLE, 33723, iim(kw("Beach"))[:-2])
        with self.assertRaises(strip.StripError):
            strip.open_for_upload(path)

    def test_the_setting_off_leaves_iptc_alone(self):
        path = self.jpeg_with(iim(*self.RECORDS))
        with strip.open_for_upload(path, False) as up:
            self.assertEqual(read_all(up), path.read_bytes())


if __name__ == "__main__":
    unittest.main()
