"""Video support: the fixed "Download ffmpeg" (safety rule 7, decisions #267 and #268). No network, no real ffmpeg."""
from __future__ import annotations

import hashlib
import http.client
import io
import threading
import tempfile
import unittest
import zipfile
from pathlib import Path
from unittest import mock

from flickrsync import config, ffmpegsetup as fs

EXE = b"fake ffmpeg program " * 50
LICENCE = b"fake licence text"
TOP = "ffmpeg-test-win64-lgpl/"


def make_zip(extra: dict | None = None) -> bytes:
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        z.writestr(TOP + "bin/ffmpeg.exe", EXE)
        z.writestr(TOP + "LICENSE.txt", LICENCE)
        z.writestr(TOP + "bin/ffprobe.exe", b"not kept")
        for k, v in (extra or {}).items():
            z.writestr(k, v)
    return buf.getvalue()


class Source(io.BytesIO):
    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.data = Path(self.tmp.name) / "data"
        self.data.mkdir()
        self.zip = make_zip()
        self.opened = []
        self.pin(self.zip)

    def pin(self, blob: bytes):
        for name, value in (("ZIP_SIZE", len(blob)), ("ZIP_SHA256", hashlib.sha256(blob).hexdigest()),
                            ("ZIP_TOP", TOP), ("VERSION_TEXT", "ffmpeg version test"),
                            ("KEEP", (("bin/ffmpeg.exe", "ffmpeg.exe", len(EXE)), ("LICENSE.txt", "LICENSE.txt", len(LICENCE))))):
            p = mock.patch.object(fs, name, value)
            p.start()
            self.addCleanup(p.stop)

    def opener(self, blob=None, error=None):
        def open_(url):
            self.opened.append(url)
            if error:
                raise error
            return Source(self.zip if blob is None else blob)
        return open_

    def installer(self, blob=None, error=None, version="ffmpeg version test 1.0", runs=None):
        def version_runner(argv):
            if runs is not None:
                runs.append(list(argv))
            return version
        return fs.FfmpegInstaller(self.data, opener=self.opener(blob, error), version_runner=version_runner)

    def left(self):
        d = fs.ffmpeg_dir(self.data)
        return sorted(p.name for p in d.iterdir()) if d.exists() else []


class Download(Base):
    def test_a_good_download_keeps_only_the_exe_and_the_licence(self):
        runs = []
        res = self.installer(runs=runs).run()
        self.assertTrue(res.ok, res)
        self.assertEqual(self.left(), ["LICENSE.txt", "ffmpeg.exe"])
        self.assertEqual(fs.ffmpeg_exe(self.data).read_bytes(), EXE)
        # it is run in the staging folder, before it reaches its final place
        self.assertEqual(runs, [[str(fs.ffmpeg_dir(self.data) / fs.STAGE / "ffmpeg.exe"), "-version"]])
        self.assertEqual(self.opened, [fs.URL])

    def test_the_pinned_address_is_https_on_github_and_is_the_only_one_opened(self):
        self.assertTrue(fs.URL.startswith("https://github.com/BtbN/FFmpeg-Builds/releases/download/"))
        self.installer().run()
        self.assertEqual(set(self.opened), {fs.URL})

    def test_a_wrong_checksum_deletes_the_file_and_runs_nothing(self):
        bad = bytearray(self.zip)
        bad[-30] ^= 0xFF  # same size, different bytes
        runs = []
        res = self.installer(blob=bytes(bad), runs=runs).run()
        self.assertFalse(res.ok)
        self.assertEqual(res.step, "check")
        self.assertEqual(self.left(), [])
        self.assertEqual(runs, [])

    def test_a_longer_file_is_cut_off_across_several_chunks(self):
        with mock.patch.object(fs, "CHUNK", 64):
            res = self.installer(blob=self.zip + b"x" * 5000).run()
            seen = self.installer(blob=self.zip + b"x" * 5000)
            seen.run()
        self.assertEqual((res.ok, res.step), (False, "check"))
        self.assertLessEqual(seen.status()["bytes"], len(self.zip))
        self.assertEqual(self.left(), [])

    def test_a_shorter_or_longer_file_is_refused(self):
        for blob in (self.zip[:-10], self.zip + b"x" * 50):
            with self.subTest(len=len(blob)):
                res = self.installer(blob=blob).run()
                self.assertFalse(res.ok)
                self.assertEqual(res.step, "check")
                self.assertEqual(self.left(), [])

    def test_offline_says_so_and_leaves_nothing(self):
        res = self.installer(error=OSError("no route")).run()
        self.assertFalse(res.ok)
        self.assertEqual(res.step, "download")
        self.assertEqual(self.left(), [])

    def test_a_zip_with_a_wrong_sized_exe_is_not_unpacked(self):
        z = io.BytesIO()
        with zipfile.ZipFile(z, "w") as zf:
            zf.writestr(TOP + "bin/ffmpeg.exe", EXE + b"extra")
            zf.writestr(TOP + "LICENSE.txt", LICENCE)
        self.pin(z.getvalue())
        res = self.installer(blob=z.getvalue()).run()
        self.assertFalse(res.ok)
        self.assertEqual(res.step, "unpack")
        self.assertEqual(self.left(), [])

    def test_a_zip_missing_the_exe_fails_cleanly(self):
        z = io.BytesIO()
        with zipfile.ZipFile(z, "w") as zf:
            zf.writestr(TOP + "LICENSE.txt", LICENCE)
        self.pin(z.getvalue())
        res = self.installer(blob=z.getvalue()).run()
        self.assertEqual((res.ok, res.step), (False, "unpack"))
        self.assertEqual(self.left(), [])

    def test_an_exe_that_will_not_run_or_is_another_build_is_reported(self):
        def boom(argv):
            raise OSError("blocked")
        res = fs.FfmpegInstaller(self.data, opener=self.opener(), version_runner=boom).run()
        self.assertEqual((res.ok, res.step), (False, "run"))
        res = self.installer(version="ffmpeg version something else").run()
        self.assertEqual((res.ok, res.step), (False, "run"))

    def test_a_full_disk_while_unpacking_is_reported_and_leaves_nothing(self):
        real_open = open

        class Full:
            def __init__(self, f):
                self.f = f

            def __enter__(self):
                return self

            def __exit__(self, *a):
                self.f.close()

            def write(self, b):
                raise OSError(28, "No space left on device")

        def fake_open(path, mode="r", *a, **k):
            f = real_open(path, mode, *a, **k)
            return Full(f) if "wb" in mode and str(path).endswith("ffmpeg.exe") else f

        with mock.patch("builtins.open", fake_open):
            res = self.installer().run()
        self.assertEqual((res.ok, res.step), (False, "disk"))
        self.assertEqual(self.left(), [])

    def test_too_little_free_space_is_refused_before_downloading(self):
        with mock.patch.object(fs.shutil, "disk_usage", return_value=mock.Mock(free=1000)):
            res = self.installer().run()
        self.assertEqual((res.ok, res.step), (False, "disk"))
        self.assertEqual(self.opened, [])

    def test_a_dropped_connection_mid_download_is_a_result_not_a_dead_thread(self):
        class Drops(Source):
            def read(self, n=-1):
                raise http.client.IncompleteRead(b"x")
        inst = fs.FfmpegInstaller(self.data, opener=lambda url: Drops(), version_runner=lambda a: "x")
        res = inst.run()
        self.assertEqual((res.ok, res.step), (False, "download"))
        self.assertEqual(self.left(), [])

    def test_any_other_surprise_still_gives_a_result(self):
        inst = fs.FfmpegInstaller(self.data, opener=lambda url: 1 / 0, version_runner=lambda a: "x")
        res = inst.run()
        self.assertFalse(res.ok)
        self.assertIs(inst.result, res)

    def test_a_failed_run_check_leaves_no_usable_ffmpeg(self):
        self.installer(version="ffmpeg version something else").run()
        self.assertFalse(fs.ffmpeg_ready(self.data))
        self.assertEqual(self.left(), [])

    def test_a_failed_second_run_leaves_the_first_good_copy_alone(self):
        self.installer().run()
        self.installer(version="ffmpeg version something else").run()
        self.assertTrue(fs.ffmpeg_ready(self.data))
        self.assertEqual(self.left(), ["LICENSE.txt", "ffmpeg.exe"])

    def test_an_exe_in_use_gives_its_own_message(self):
        with mock.patch.object(fs.os, "replace", side_effect=PermissionError(13, "in use")):
            res = self.installer().run()
        self.assertEqual((res.ok, res.step), (False, "unpack"))
        self.assertEqual(self.left(), [])

    def test_extra_zip_entries_and_odd_names_are_never_extracted(self):
        z = io.BytesIO()
        with zipfile.ZipFile(z, "w") as zf:
            zf.writestr(TOP + "bin/ffmpeg.exe", EXE)
            zf.writestr(TOP + "LICENSE.txt", LICENCE)
            zf.writestr("../escape.txt", b"no")
            zf.writestr(TOP + "bin/ffprobe.exe", b"no")
        self.pin(z.getvalue())
        res = self.installer(blob=z.getvalue()).run()
        self.assertTrue(res.ok, res)
        self.assertEqual(self.left(), ["LICENSE.txt", "ffmpeg.exe"])
        self.assertEqual(sorted(p.name for p in self.data.iterdir()), ["ffmpeg"])

    def test_a_data_folder_inside_the_code_folder_is_refused(self):
        inside = config.CODE_DIR / "tmp-ffmpeg-test-never-created"
        res = fs.FfmpegInstaller(inside, opener=self.opener()).run()
        self.assertFalse(res.ok)
        self.assertEqual(self.opened, [])
        self.assertFalse(inside.exists())


class Ready(Base):
    def test_ready_needs_the_pinned_size(self):
        self.assertFalse(fs.ffmpeg_ready(self.data))
        self.installer().run()
        self.assertTrue(fs.ffmpeg_ready(self.data))
        fs.ffmpeg_exe(self.data).write_bytes(b"short")
        self.assertFalse(fs.ffmpeg_ready(self.data))


class Thread(Base):
    def test_a_second_start_or_run_is_refused_while_one_is_running(self):
        gate = threading.Event()

        def slow(url):
            gate.wait(10)
            return Source(self.zip)
        inst = fs.FfmpegInstaller(self.data, opener=slow, version_runner=lambda a: "ffmpeg version test 1.0")
        self.assertTrue(inst.start())
        self.assertFalse(inst.start())
        self.assertFalse(inst.run().ok)  # refused, and it does not disturb the running one
        self.assertTrue(inst.running)
        gate.set()
        inst._thread.join(10)
        self.assertTrue(inst.status()["ok"])

    def test_start_takes_nothing(self):
        inst = self.installer()
        self.assertTrue(inst.start())
        inst._thread.join(10)
        self.assertEqual(inst.status()["ok"], True)
        st = inst.status()
        self.assertEqual((st["bytes"], st["size"]), (len(self.zip), len(self.zip)))
        with self.assertRaises(TypeError):
            inst.start({"url": "https://evil.example/x.zip"})  # type: ignore[call-arg]

    def test_the_real_pin_is_consistent(self):
        mock.patch.stopall()
        self.assertEqual(fs.ZIP_SIZE, 171_076_505)
        self.assertRegex(fs.ZIP_SHA256, r"^[0-9a-f]{64}$")
        self.assertTrue(fs.ZIP_TOP.startswith("ffmpeg-n8.1.3") and fs.ZIP_TOP.endswith("/"))
        self.assertIn(fs.ZIP_NAME, fs.URL)
        self.assertEqual([k[1] for k in fs.KEEP], ["ffmpeg.exe", "LICENSE.txt"])


if __name__ == "__main__":
    unittest.main()
