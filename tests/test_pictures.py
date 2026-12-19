"""flickrsync.pictures: the score for "is this the same picture?" (decision #228)."""
import io
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import support  # noqa: F401
from flickrsync import heic, pictures


@unittest.skipUnless(heic.available(), "pillow and pillow-heif aren't installed")
class ScoreTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.tmp = Path(tmp.name)

    def picture(self, shift=0, size=(1600, 1200)):
        """Coloured blocks, unlike themselves when turned; ``shift`` makes another shot."""
        from PIL import Image, ImageDraw
        img = Image.new("RGB", size, (200, 200, 200))
        d = ImageDraw.Draw(img)
        w, h = size
        d.rectangle([0, 0, w // 2, h // 3], fill=(20, 40, 160))
        d.rectangle([w // 3 + shift, h // 2, w - 1, h - 1], fill=(30, 30, 30))
        d.ellipse([w // 8 + shift * 2, h // 3, w // 3 + shift * 2, h // 2 + h // 4], fill=(240, 220, 0))
        return img

    def save(self, img, name, **kw):
        path = self.tmp / name
        img.save(path, **kw)
        return path

    def copy(self, img, side=1024):
        small = img.copy()
        small.thumbnail((side, side))
        out = io.BytesIO()
        small.convert("RGB").save(out, "JPEG", quality=80)
        return out.getvalue()

    def test_a_small_copy_of_the_same_picture_scores_low(self):
        img = self.picture()
        for name in ("a.jpg", "a.png", "a.tif", "a.heic"):
            with self.subTest(name=name):
                if name.endswith(".heic"):
                    heic._load()
                score = pictures.comparer(self.save(img, name))(self.copy(img))
                self.assertLess(score, 3)

    def test_comparing_writes_no_file_anywhere(self):
        # Flickr's API terms: don't store Flickr users' photos beyond a reasonable time (decision #251). The small copy
        # from Flickr exists only as bytes in memory; no file appears in the folder or in the temp folder.
        img = self.picture()
        local = self.save(img, "a.jpg")
        data = self.copy(img)
        scratch = self.tmp / "scratch"; scratch.mkdir()  # a private temp folder, so other programs' files can't confuse the check
        self.addCleanup(setattr, tempfile, "tempdir", tempfile.tempdir)
        tempfile.tempdir = str(scratch)
        watched = [self.tmp, scratch]
        before = [sorted(p.name for p in d.iterdir()) for d in watched]
        score = pictures.comparer(local)(data)
        self.assertLess(score, 3)  # it really compared
        self.assertEqual([sorted(p.name for p in d.iterdir()) for d in watched], before)

    def test_a_different_picture_scores_high(self):
        score = pictures.comparer(self.save(self.picture(), "a.jpg"))(self.copy(self.picture(shift=500)))
        self.assertGreaterEqual(score, pictures.DIFFERENT_AT)

    def test_a_turned_copy_and_an_exif_rotation_are_the_same(self):
        from PIL import Image
        img = self.picture()
        mine = pictures.comparer(self.save(img, "a.jpg"))
        self.assertLess(mine(self.copy(img.transpose(Image.Transpose.ROTATE_90))), 3)
        exif = Image.Exif()
        exif[0x0112] = 6  # turn a quarter clockwise to view
        turned = self.save(img.transpose(Image.Transpose.ROTATE_90), "b.jpg", exif=exif.tobytes())
        self.assertLess(pictures.comparer(turned)(self.copy(img)), 3)

    def test_what_cannot_be_compared_fairly_gives_no_score(self):
        from PIL import Image
        good = self.save(self.picture(), "a.jpg")
        self.assertIsNone(pictures.comparer(good)(b"not a picture"))
        self.assertIsNone(pictures.comparer(good)(self.copy(self.picture())[:300]))
        clear = self.save(Image.new("RGBA", (100, 100), (0, 0, 0, 0)), "clear.png")
        deep = self.save(Image.new("I;16", (100, 100), 40_000), "deep.png")
        (self.tmp / "bad.jpg").write_bytes(b"no")
        for path in (clear, deep, self.tmp / "bad.jpg", self.tmp / "missing.jpg"):
            self.assertIsNone(pictures.comparer(path), path.name)
        with mock.patch.object(heic, "FULL_MAX_PIXELS", 100):
            self.assertIsNone(pictures.comparer(self.save(self.picture(), "big.png")))


class WithoutPillowTest(unittest.TestCase):
    def test_nothing_is_compared(self):
        with mock.patch.object(heic, "available", lambda: False):
            self.assertIsNone(pictures.comparer("a.jpg"))


if __name__ == "__main__":
    unittest.main()
