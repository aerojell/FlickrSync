"""cedarwoodcommon.metadata: header-only readers, tested on files built here byte by byte."""
import struct
import tempfile
import unittest
from pathlib import Path

import support
from cedarwoodcommon import files as F
from cedarwoodcommon import metadata as M

TAKEN = "2019:06:02 14:03:11"
TAKEN_S = F.taken_to_seconds("2019-06-02 14:03:11")


# --------------------------------------------------------------------------- builders


def tiff(end="<", orientation=None, original=TAKEN, digitized=None, size=None):
    """A TIFF structure: IFD0 (size, orientation, Exif pointer) and an Exif IFD with dates."""
    def entry(tag, typ, count, value):
        return struct.pack(end + "HHI", tag, typ, count) + value

    def short(v):
        return struct.pack(end + "H", v) + b"\x00\x00"

    exif_tags = [(0x9003, original), (0x9004, digitized)]
    exif_tags = [(t, v) for t, v in exif_tags if v is not None]
    ifd0_entries = []
    if size:
        ifd0_entries += [(0x0100, 3, 1, short(size[0])), (0x0101, 4, 1, struct.pack(end + "I", size[1]))]
    if orientation:
        ifd0_entries.append((0x0112, 3, 1, short(orientation)))
    ifd0_count = len(ifd0_entries) + 1
    ifd0_at = 8
    exif_at = ifd0_at + 2 + 12 * ifd0_count + 4
    data_at = exif_at + 2 + 12 * len(exif_tags) + 4
    exif_entries, blobs = [], b""
    for tag, text in exif_tags:
        raw = text.encode() + b"\x00"
        exif_entries.append(entry(tag, 2, len(raw), struct.pack(end + "I", data_at + len(blobs))))
        blobs += raw
    ifd0_entries.append((0x8769, 4, 1, struct.pack(end + "I", exif_at)))
    out = (b"II" if end == "<" else b"MM") + struct.pack(end + "HI", 42, ifd0_at)
    out += struct.pack(end + "H", ifd0_count) + b"".join(entry(*e) for e in ifd0_entries) + b"\x00" * 4
    out += struct.pack(end + "H", len(exif_entries)) + b"".join(exif_entries) + b"\x00" * 4
    return out + blobs


def jpeg(width=4032, height=3024, exif=None, extra_segments=(), scan=b"\x00" * 64):
    out = b"\xff\xd8"
    out += b"\xff\xe0" + struct.pack(">H", 16) + b"JFIF\x00\x01\x01\x00\x00\x01\x00\x01\x00\x00"
    if exif is not None:
        body = b"Exif\x00\x00" + exif
        out += b"\xff\xe1" + struct.pack(">H", len(body) + 2) + body
    for marker, body in extra_segments:
        out += bytes([0xFF, marker]) + struct.pack(">H", len(body) + 2) + body
    out += b"\xff\xc0" + struct.pack(">HBHHB", 17, 8, height, width, 3) + b"\x01\x22\x00\x02\x11\x01\x03\x11\x01"
    out += b"\xff\xda" + struct.pack(">H", 12) + b"\x03\x01\x00\x02\x11\x03\x11\x00\x3f\x00" + scan + b"\xff\xd9"
    return out


def box(typ: bytes, payload: bytes) -> bytes:
    return struct.pack(">I", 8 + len(payload)) + typ + payload


def full(typ: bytes, version: int, flags: int, payload: bytes) -> bytes:
    return box(typ, bytes([version]) + flags.to_bytes(3, "big") + payload)


def heic(width=4032, height=3024, rotation=None, exif=None, brand=b"heic"):
    exif_payload = struct.pack(">I", 6) + b"Exif\x00\x00" + exif if exif is not None else b""
    ftyp = box(b"ftyp", brand + b"\x00\x00\x00\x00" + b"mif1" + b"heic")
    props = [full(b"ispe", 0, 0, struct.pack(">II", width, height))]
    if rotation is not None:
        props.append(box(b"irot", bytes([rotation])))
    ipco = box(b"ipco", b"".join(props))
    assoc = bytes([len(props)]) + bytes(0x80 | (i + 1) for i in range(len(props)))
    ipma = full(b"ipma", 0, 0, struct.pack(">I", 1) + struct.pack(">H", 1) + assoc)
    infes = [full(b"infe", 2, 0, struct.pack(">HH", 1, 0) + b"hvc1" + b"\x00")]
    if exif is not None:
        infes.append(full(b"infe", 2, 0, struct.pack(">HH", 2, 0) + b"Exif" + b"\x00"))
    iinf = full(b"iinf", 0, 0, struct.pack(">H", len(infes)) + b"".join(infes))
    pitm = full(b"pitm", 0, 0, struct.pack(">H", 1))
    hdlr = full(b"hdlr", 0, 0, b"\x00" * 4 + b"pict" + b"\x00" * 13)

    def build(exif_offset):
        items = [(1, 0, 10)]
        if exif is not None:
            items.append((2, exif_offset, len(exif_payload)))
        body = bytes([0x44, 0x00]) + struct.pack(">H", len(items))  # 4-byte offsets and lengths, no base offset
        for item, off, length in items:
            body += struct.pack(">HHH", item, 0, 1) + struct.pack(">II", off, length)
        iloc = full(b"iloc", 0, 0, body)
        meta = full(b"meta", 0, 0, hdlr + pitm + iloc + iinf + box(b"iprp", ipco + ipma))
        return ftyp + meta

    head = build(0)
    mdat_at = len(head) + 8
    head = build(mdat_at + 10)  # same length, now with the real offset
    return head + box(b"mdat", b"\x00" * 10 + exif_payload)


def video(brand=b"isom", width=1920, height=1080, created=None, version=0, rotate90=False, moov_last=False, audio_first=True):
    def tkhd(w, h):
        a, b, c, d = (0, 0x10000, -0x10000, 0) if rotate90 else (0x10000, 0, 0, 0x10000)
        matrix = struct.pack(">9i", a, b, 0, c, d, 0, 0, 0, 0x40000000)
        times = struct.pack(">QQIIQ", 0, 0, 1, 0, 0) if version == 1 else struct.pack(">IIIII", 0, 0, 1, 0, 0)
        return full(b"tkhd", version, 3, times + b"\x00" * 16 + matrix + struct.pack(">II", w << 16, h << 16))

    def trak(handler, w, h):
        return box(b"trak", tkhd(w, h) + box(b"mdia", full(b"hdlr", 0, 0, b"\x00" * 4 + handler + b"\x00" * 13)))

    secs = 0 if created is None else created + 2082844800
    if version == 1:
        mvhd = full(b"mvhd", 1, 0, struct.pack(">QQIQ", secs, secs, 1000, 0) + b"\x00" * 80)
    else:
        mvhd = full(b"mvhd", 0, 0, struct.pack(">IIII", secs, secs, 1000, 0) + b"\x00" * 80)
    traks = (trak(b"soun", 0, 0) if audio_first else b"") + trak(b"vide", width, height)
    moov = box(b"moov", mvhd + traks)
    ftyp = box(b"ftyp", brand + b"\x00\x00\x02\x00" + brand)
    mdat = box(b"mdat", b"\x00" * 256)
    return ftyp + (mdat + moov if moov_last else moov + mdat)


class Files(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self._tmp.name)

    def tearDown(self):
        self._tmp.cleanup()

    def read(self, data: bytes, name="f.bin", **kw):
        p = self.dir / name
        p.write_bytes(data)
        return M.read_media(p, **kw)


# --------------------------------------------------------------------------- tests


class SniffTest(unittest.TestCase):
    def test_types(self):
        cases = [
            (jpeg(), ("photo", "jpg")),
            (b"\x89PNG\r\n\x1a\n" + b"\x00" * 24, ("photo", "png")),
            (b"GIF89a" + b"\x00" * 10, ("photo", "gif")),
            (b"MM\x00*" + b"\x00" * 10, ("photo", "tiff")),
            (heic()[:64], ("photo", "heic")),
            (heic(brand=b"mif1")[:64], ("photo", "heic")),
            (video(brand=b"qt  ")[:64], ("video", "mov")),
            (video(brand=b"mp42")[:64], ("video", "mp4")),
            (box(b"wide", b"") + b"\x00" * 8, ("video", "mov")),
        ]
        for head, expected in cases:
            self.assertEqual(M.sniff(head[:64]), expected)
        for other in [b"%PDF-1.7", b"PK\x03\x04", box(b"ftyp", b"avif\x00\x00\x00\x00mif1avif"),
                      box(b"ftyp", b"M4A \x00\x00\x00\x00"), b""]:
            self.assertIsNone(M.sniff(other))


class JpegTest(Files):
    def test_size_and_date(self):
        info = self.read(jpeg(exif=tiff()))
        self.assertEqual((info.kind, info.format, info.width, info.height, info.taken), ("photo", "jpg", 4032, 3024, TAKEN_S))
        self.assertTrue(info.has_exif)

    def test_big_endian_orientation_and_display_size(self):
        info = self.read(jpeg(exif=tiff(end=">", orientation=6)))
        self.assertEqual(info.orientation, 6)
        self.assertEqual(info.display_size, (3024, 4032))

    def test_digitized_used_when_original_missing_or_blank(self):
        self.assertEqual(self.read(jpeg(exif=tiff(original=None, digitized=TAKEN))).taken, TAKEN_S)
        self.assertEqual(self.read(jpeg(exif=tiff(original="0000:00:00 00:00:00", digitized=TAKEN))).taken, TAKEN_S)
        self.assertIsNone(self.read(jpeg(exif=tiff(original="    :  :     :  :  "))).taken)

    def test_no_exif(self):
        info = self.read(jpeg())
        self.assertEqual((info.width, info.taken, info.has_exif), (4032, None, False))

    def test_other_segments_skipped_and_scan_never_read(self):
        icc = [(0xE2, b"ICC_PROFILE\x00" + b"\x01" * 60000)] * 3
        info = self.read(jpeg(exif=tiff(), extra_segments=icc, scan=b"\x00" * (8 << 20)), budget=64 << 10)
        self.assertEqual((info.width, info.taken), (4032, TAKEN_S))

    def test_truncated_and_corrupt(self):
        whole = jpeg(exif=tiff())
        for cut in (3, 5, 30, len(whole) // 2):
            self.assertEqual(self.read(whole[:cut]).format, "jpg")
        broken_exif = jpeg(exif=b"II*\x00\xff\xff\xff\x7f" + b"\x00" * 20)
        info = self.read(broken_exif)
        self.assertEqual((info.width, info.taken), (4032, None))
        huge_ifd = jpeg(exif=b"II*\x00\x08\x00\x00\x00\xff\xff")
        self.assertEqual(self.read(huge_ifd).width, 4032)


class OtherPhotoTest(Files):
    def test_png(self):
        data = b"\x89PNG\r\n\x1a\n" + struct.pack(">I", 13) + b"IHDR" + struct.pack(">IIBBBBB", 800, 600, 8, 6, 0, 0, 0)
        info = self.read(data)
        self.assertEqual((info.format, info.width, info.height, info.taken), ("png", 800, 600, None))

    def test_gif(self):
        info = self.read(b"GIF89a" + struct.pack("<HH", 320, 240) + b"\x00" * 20)
        self.assertEqual((info.format, info.width, info.height), ("gif", 320, 240))

    def test_tiff(self):
        info = self.read(tiff(end=">", orientation=8, size=(6000, 4000)))
        self.assertEqual((info.format, info.width, info.height, info.orientation, info.taken), ("tiff", 6000, 4000, 8, TAKEN_S))


class HeicTest(Files):
    def test_size_and_date(self):
        info = self.read(heic(exif=tiff(orientation=6)))
        self.assertEqual((info.kind, info.format, info.width, info.height, info.taken), ("photo", "heic", 4032, 3024, TAKEN_S))
        self.assertEqual(info.orientation, 1)  # irot decides, not the EXIF orientation

    def test_rotation(self):
        info = self.read(heic(rotation=3))
        self.assertEqual(info.display_size, (3024, 4032))
        self.assertEqual(self.read(heic(rotation=2)).display_size, (4032, 3024))

    def test_without_exif(self):
        info = self.read(heic())
        self.assertEqual((info.width, info.taken), (4032, None))

    def test_truncated(self):
        whole = heic(exif=tiff())
        for cut in (40, 100, len(whole) - 20):
            info = self.read(whole[:cut])
            self.assertEqual(info.format, "heic")


class VideoTest(Files):
    CREATED = 1688400000

    def test_mp4(self):
        info = self.read(video(created=self.CREATED))
        self.assertEqual((info.kind, info.format, info.width, info.height, info.taken), ("video", "mp4", 1920, 1080, self.CREATED))

    def test_mov_with_moov_at_end_and_64_bit_times(self):
        info = self.read(video(brand=b"qt  ", created=self.CREATED, version=1, moov_last=True))
        self.assertEqual((info.format, info.width, info.taken), ("mov", 1920, self.CREATED))

    def test_rotated_phone_video(self):
        info = self.read(video(rotate90=True, created=self.CREATED))
        self.assertEqual(info.display_size, (1080, 1920))

    def test_unset_creation_time(self):
        self.assertIsNone(self.read(video(created=None)).taken)

    def test_large_mdat_not_read(self):
        data = video(created=self.CREATED, moov_last=True)
        ftyp_len = struct.unpack(">I", data[:4])[0]
        big = data[:ftyp_len] + box(b"mdat", b"\x00" * (6 << 20)) + data[ftyp_len + 264:]
        info = self.read(big, budget=16 << 10)
        self.assertEqual((info.width, info.taken), (1920, self.CREATED))

    def test_garbage_boxes(self):
        data = box(b"ftyp", b"isom\x00\x00\x00\x00isom") + struct.pack(">I", 3) + b"moov" + b"\x00" * 40
        self.assertEqual(self.read(data).width, None)


class NotMediaTest(Files):
    def test_unsupported_and_empty(self):
        self.assertIsNone(self.read(b"%PDF-1.7 ..."))
        self.assertIsNone(self.read(b""))

    def test_missing_file_raises(self):
        with self.assertRaises(OSError):
            M.read_media(self.dir / "missing.jpg")


class ExifDateTest(unittest.TestCase):
    def test_forms(self):
        self.assertEqual(M.exif_date(b"2019:06:02 14:03:11\x00"), TAKEN_S)
        self.assertEqual(M.exif_date(b"2019-06-02 14:03:11"), TAKEN_S)
        self.assertEqual(M.exif_date(b"2019:06:02 14:03:11+02:00"), TAKEN_S)
        for bad in [b"", b"0000:00:00 00:00:00", b"2019:13:45 99:00:00", b"garbage"]:
            self.assertIsNone(M.exif_date(bad))


if __name__ == "__main__":
    unittest.main()
