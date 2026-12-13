"""HEIC conversion (flickrsync/heic.py). The conversion tests need pillow and pillow-heif
and are skipped where they aren't installed; the lazy-import and error tests always run."""
import io
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

import support  # noqa: F401  (makes the repository importable)
from support import REPO

from flickrsync import heic

HAVE = heic.available()


def make_heic(path, size=(64, 48), orientation=6, date="2024:05:06 07:08:09", icc=True):
    from PIL import Image
    import pillow_heif
    pillow_heif.register_heif_opener()
    img = Image.new("RGB", size, (200, 30, 30))
    exif = Image.Exif()
    exif[0x0112] = orientation
    exif[0x9003] = date  # DateTimeOriginal is in the Exif sub-IFD
    ifd = exif.get_ifd(0x8769)
    ifd[0x9003] = date
    kw = {"exif": exif.tobytes()}
    img.save(path, format="HEIF", quality=80, **kw)


class LazyImport(unittest.TestCase):
    def test_nothing_loaded_by_import_or_available(self):
        code = ("import sys\n"
                "from flickrsync import heic\n"
                "heic.available()\n"
                "assert 'PIL' not in sys.modules and 'pillow_heif' not in sys.modules\n")
        r = subprocess.run([sys.executable, "-c", code], cwd=str(REPO),
                           env={**os.environ, "PYTHONPATH": str(REPO)}, capture_output=True, text=True)
        self.assertEqual(r.returncode, 0, r.stderr)


@unittest.skipUnless(HAVE, "pillow and pillow-heif aren't installed")
class Convert(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.dir = Path(self.tmp.name)

    def test_converts_in_memory_keeps_date_and_resets_orientation(self):
        from PIL import Image
        src = self.dir / "IMG_0001.HEIC"
        make_heic(src)
        before = src.read_bytes()
        got = heic.convert_to_jpeg(src)
        self.assertEqual(got.filename, "IMG_0001.jpg")
        self.assertEqual(got.data.tell(), 0)
        raw = got.data.read()
        self.assertEqual(len(raw), got.size)
        self.assertEqual(raw[:3], b"\xff\xd8\xff")
        with Image.open(io.BytesIO(raw)) as j:
            self.assertEqual(j.format, "JPEG")
            self.assertEqual(j.size, (got.width, got.height))
            ex = j.getexif()
            self.assertEqual(ex.get(0x0112), 1)
            self.assertEqual(ex.get_ifd(0x8769).get(0x9003), "2024:05:06 07:08:09")
        self.assertEqual(src.read_bytes(), before, "the original must not change")
        self.assertEqual(sorted(p.name for p in self.dir.iterdir()), ["IMG_0001.HEIC"],
                         "no temporary file may be written")

    def test_the_heic_xmp_is_handed_on_for_the_names_in_it(self):
        from PIL import Image
        import pillow_heif
        pillow_heif.register_heif_opener()
        packet = b'<x:xmpmeta xmlns:x="adobe:ns:meta/"/>'
        src = self.dir / "x.heic"
        Image.new("RGB", (32, 32), (1, 2, 3)).save(src, format="HEIF", xmp=packet)
        self.assertIn(packet, heic.convert_to_jpeg(src).xmp)

    def test_no_exif_is_fine(self):
        from PIL import Image
        import pillow_heif
        pillow_heif.register_heif_opener()
        src = self.dir / "plain.heic"
        Image.new("RGB", (32, 32), (1, 2, 3)).save(src, format="HEIF")
        got = heic.convert_to_jpeg(src)
        self.assertGreater(got.size, 100)

    def test_thumbnail_is_small_jpeg(self):
        from PIL import Image
        src = self.dir / "t.heic"
        make_heic(src, size=(640, 480))
        data = heic.thumbnail_jpeg(src, 100)
        with Image.open(io.BytesIO(data)) as j:
            self.assertEqual(max(j.size), 100)

    def test_damaged_file_is_an_error_not_a_crash(self):
        src = self.dir / "bad.heic"
        src.write_bytes(b"\x00\x00\x00\x18ftypheic" + b"garbage" * 20)
        with self.assertRaises(heic.HeicError):
            heic.convert_to_jpeg(src)
        with self.assertRaises(heic.HeicError):
            heic.thumbnail_jpeg(src)

    def test_missing_file_is_an_error(self):
        with self.assertRaises(heic.HeicError):
            heic.convert_to_jpeg(self.dir / "nope.heic")

    def test_oversize_refused_before_decoding(self):
        src = self.dir / "big.heic"
        make_heic(src, size=(200, 100))
        old = heic.MAX_PIXELS
        heic.MAX_PIXELS = 1000
        self.addCleanup(setattr, heic, "MAX_PIXELS", old)
        with self.assertRaises(heic.HeicError):
            heic.convert_to_jpeg(src)


class Unavailable(unittest.TestCase):
    def test_missing_library_gives_unavailable(self):
        code = ("import sys\n"
                "sys.modules['pillow_heif'] = None\n"
                "from flickrsync import heic\n"
                "try:\n"
                "    heic.convert_to_jpeg('x.heic')\n"
                "except heic.HeicUnavailable:\n"
                "    print('ok')\n")
        r = subprocess.run([sys.executable, "-c", code], cwd=str(REPO),
                           env={**os.environ, "PYTHONPATH": str(REPO)}, capture_output=True, text=True)
        self.assertEqual(r.stdout.strip(), "ok", r.stderr)


if __name__ == "__main__":
    unittest.main()
