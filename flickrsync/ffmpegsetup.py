"""Video support (PLAN.md -> *Video support (ffmpeg)*, *Setup tab* step 3): the fixed "Download ffmpeg".

The only thing downloaded is the one pinned build below, and the only things written are in ``<data folder>/ffmpeg/``
(safety rule 7, decision #268). The download takes no input: the address, size and SHA-256 are constants in this file
and nowhere else. A file whose size or SHA-256 differs is deleted and nothing from it is run or unpacked. Only
``bin/ffmpeg.exe`` and ``LICENSE.txt`` are kept; the zip is removed. At the end ``ffmpeg -version`` is run once.

Standard library only; Python 3.14+.
"""
from __future__ import annotations

import hashlib
import http.client
import os
import shutil
import subprocess
import threading
import urllib.request
import zipfile
import zlib
from collections import deque
from dataclasses import dataclass, field
from pathlib import Path
from typing import BinaryIO, Callable, Deque, List, Optional

from flickrsync import config

# The pin (decision #267). BtbN FFmpeg-Builds, a month-end release, the LGPL Windows build.
RELEASE = "autobuild-2026-11-30-12-45"
ZIP_NAME = "ffmpeg-n8.1.3-1018-g945159fc5b-win64-lgpl-8.1.zip"
URL = f"https://github.com/BtbN/FFmpeg-Builds/releases/download/{RELEASE}/{ZIP_NAME}"
ZIP_SIZE = 171_076_505
ZIP_SHA256 = "a38f0e8a61686838186ac51e7b81afe3e23a5950b5e9346b38114689da8e02bc"
ZIP_TOP = ZIP_NAME[:-len(".zip")] + "/"
#: What is kept from the zip: (path in the zip, file name kept, exact size).
KEEP = (("bin/ffmpeg.exe", "ffmpeg.exe", 134_102_528), ("LICENSE.txt", "LICENSE.txt", 7_651))
STAGE = "new"  #: staging folder inside <data>/ffmpeg/; emptied after every run
VERSION_TEXT = "ffmpeg version n8.1.3-1018-g945159fc5b-20261130"
CHUNK = 1 << 20
SPARE_BYTES = 20 << 20  #: free space wanted beyond the zip and the unpacked exe
NETWORK_ERRORS = (OSError, http.client.HTTPException)
TIMEOUT_SECONDS = 60
VERSION_TIMEOUT_SECONDS = 20


def ffmpeg_dir(data_dir: Path) -> Path:
    return Path(data_dir) / "ffmpeg"


def ffmpeg_exe(data_dir: Path) -> Path:
    return ffmpeg_dir(data_dir) / KEEP[0][1]


def ffmpeg_ready(data_dir: Path) -> bool:
    """The start-up check: the file is there and is the pinned size (its checksum isn't re-read: 134 MB)."""
    try:
        return ffmpeg_exe(data_dir).stat().st_size == KEEP[0][2]
    except OSError:
        return False


Opener = Callable[[str], BinaryIO]
VersionRunner = Callable[[List[str]], str]


def open_url(url: str) -> BinaryIO:
    """Open ``url`` for reading. Only ever called with :data:`URL`."""
    req = urllib.request.Request(url, headers={"User-Agent": "FlickrSync"})
    return urllib.request.urlopen(req, timeout=TIMEOUT_SECONDS)  # noqa: S310 (fixed https address)


def run_version(argv: List[str]) -> str:
    """Run the fixed ``ffmpeg -version`` with no shell and no input; return its first output line."""
    flags = getattr(subprocess, "CREATE_NO_WINDOW", 0) if os.name == "nt" else 0
    out = subprocess.run(argv, capture_output=True, text=True, encoding="utf-8", errors="replace",
                         stdin=subprocess.DEVNULL, timeout=VERSION_TIMEOUT_SECONDS, creationflags=flags, check=False)
    if out.returncode != 0:
        raise OSError(f"exit code {out.returncode}")
    return (out.stdout.splitlines() or [""])[0]


@dataclass
class DownloadResult:
    ok: bool
    step: str = ""  #: which part failed: ``download``, ``check``, ``unpack``, ``disk`` or ``run``
    hint: str = ""
    output: List[str] = field(default_factory=list)


class FfmpegInstaller:
    """"Download ffmpeg": download the pinned zip, check it, keep two files, check that ffmpeg runs.

    ``start`` runs it on a thread (the dashboard polls ``status``); ``run`` is the same thing in the caller's thread.
    It takes no input of any kind.
    """

    OUTPUT_LINES = 50

    def __init__(self, data_dir: Path, *, opener: Opener = open_url, version_runner: VersionRunner = run_version):
        self.data = Path(data_dir)
        self._opener = opener
        self._version_runner = version_runner
        self._lock = threading.Lock()
        self._lines: Deque[str] = deque(maxlen=self.OUTPUT_LINES)
        self._thread: Optional[threading.Thread] = None
        self._busy = threading.Lock()  # one download at a time, however it was started
        self._emitted = 0
        self._done_bytes = 0
        self.result: Optional[DownloadResult] = None

    @property
    def running(self) -> bool:
        return self._thread is not None and self._thread.is_alive()

    def start(self) -> bool:
        with self._lock:
            if self.running:
                return False
            self._lines.clear()
            self._emitted = 0
            self._done_bytes = 0
            self.result = None
            self._thread = threading.Thread(target=self.run, name="ffmpeg-download", daemon=True)
            self._thread.start()
            return True

    def status(self, since: int = 0) -> dict:
        """What the page shows: whether it runs, the megabytes so far, the lines from ``since`` on, the result."""
        with self._lock:
            lines = list(self._lines)
            total = self._emitted
            res = self.result
            got = self._done_bytes
        return {"running": self.running, "bytes": got, "size": ZIP_SIZE,
                "lines": lines[max(0, since - (total - len(lines))):], "total": total,
                "ok": None if res is None else res.ok,
                "step": None if res is None else res.step, "hint": None if res is None else res.hint}

    def _emit(self, line: str) -> None:
        with self._lock:
            self._lines.append(line[:500])
            self._emitted += 1

    def run(self) -> DownloadResult:
        if not self._busy.acquire(blocking=False):
            return DownloadResult(False, "download", "A download is already running.")
        try:
            with self._lock:
                self._done_bytes = 0
            try:
                result = self._run()
            except Exception as exc:  # never leave the page waiting for a result that will not come
                result = DownloadResult(False, "download", f"The download stopped unexpectedly ({exc!r}). Try again.")
            self._clean_temporary()
            with self._lock:
                self.result = result
                result.output = list(self._lines)
            return result
        finally:
            self._busy.release()

    def _clean_temporary(self) -> None:
        """Remove what this module itself left half-made: the zip, and the staging folder."""
        target = ffmpeg_dir(self.data)
        _remove(target / (ZIP_NAME + ".part"))
        stage = target / STAGE
        for _, name, _ in KEEP:
            _remove(stage / name)
        try:
            stage.rmdir()
        except OSError:
            pass

    def _run(self) -> DownloadResult:
        target = ffmpeg_dir(self.data)
        try:
            target.resolve().relative_to(config.CODE_DIR.resolve())
        except ValueError:
            pass
        else:
            return DownloadResult(False, "disk", "The data folder is inside the code folder; it was refused.")
        part = target / (ZIP_NAME + ".part")
        stage = target / STAGE
        try:
            target.mkdir(parents=True, exist_ok=True)
            need = ZIP_SIZE + KEEP[0][2] + SPARE_BYTES
            if shutil.disk_usage(target).free < need:
                return DownloadResult(False, "disk", f"Not enough free space in the data folder (about "
                                                      f"{need >> 20} MB are needed while it downloads and unpacks).")
            self._emit("Downloading ffmpeg (about 170 MB)…")
            err = self._download(part)
            if err:
                return err
            self._emit("Checking the file…")
            err = self._check(part)
            if err:
                return err
            self._emit("Unpacking ffmpeg.exe and its licence…")
            err = self._unpack(part, stage)
            if err:
                return err
        except OSError as exc:
            return DownloadResult(False, "disk", f"The data folder could not be written ({exc.strerror or exc}). "
                                                  "Check the free space and try again.")
        _remove(part)
        self._emit("Checking that ffmpeg runs…")
        try:
            first = self._version_runner([str(stage / KEEP[0][1]), "-version"])
        except (OSError, subprocess.SubprocessError) as exc:
            return DownloadResult(False, "run", f"ffmpeg.exe downloaded but would not run ({exc}). "
                                                 "Security software may be blocking it; try again.")
        if not first.startswith(VERSION_TEXT):
            return DownloadResult(False, "run", "ffmpeg.exe ran but is not the pinned build. It was not used.")
        try:  # only a build that ran and is the pinned one reaches its final place; the licence goes first
            for _, name, _ in reversed(KEEP):
                os.replace(stage / name, target / name)
        except PermissionError:
            return DownloadResult(False, "unpack", "The existing ffmpeg.exe could not be replaced (is it in use?). "
                                                    "Close FlickrSync's video player and try again.")
        except OSError as exc:
            return DownloadResult(False, "disk", f"The data folder could not be written ({exc.strerror or exc}).")
        self._emit("Done. Video support is ready.")
        return DownloadResult(True)

    def _download(self, part: Path) -> Optional[DownloadResult]:
        """Network errors become a result; a failure to write the file raises OSError (reported as the disk)."""
        failed = DownloadResult(False, "download", "The download failed (no internet, blocked, or the address is "
                                                    "gone). Check the connection and try again.")
        got = 0
        try:
            src_cm = self._opener(URL)
        except NETWORK_ERRORS:
            return failed
        with src_cm as src, open(part, "wb") as dst:
            while True:
                try:
                    block = src.read(CHUNK)
                except NETWORK_ERRORS:
                    return failed
                if not block:
                    break
                got += len(block)
                if got > ZIP_SIZE:  # longer than the pin: stop at once, the check below refuses it
                    break
                dst.write(block)
                with self._lock:
                    self._done_bytes = got
        return None

    def _check(self, part: Path) -> Optional[DownloadResult]:
        size = part.stat().st_size
        h = hashlib.sha256()
        with open(part, "rb") as f:
            for block in iter(lambda: f.read(CHUNK), b""):
                h.update(block)
        if size != ZIP_SIZE or h.hexdigest() != ZIP_SHA256:
            return DownloadResult(False, "check", "The downloaded file is not the expected one (its size or checksum "
                                                   "differs). It was deleted and nothing from it was used.")
        return None

    def _unpack(self, part: Path, stage: Path) -> Optional[DownloadResult]:
        """Write the two kept files into the staging folder; nothing reaches its final place before it has run."""
        stage.mkdir(exist_ok=True)
        try:
            with zipfile.ZipFile(part) as z:
                for inner, name, size in KEEP:
                    info = z.getinfo(ZIP_TOP + inner)
                    if info.file_size != size:
                        raise zipfile.BadZipFile(f"{inner} has an unexpected size")
                    written = 0
                    with z.open(info) as src, open(stage / name, "wb") as dst:
                        for block in iter(lambda: src.read(CHUNK), b""):
                            written += len(block)
                            if written > size:
                                break
                            dst.write(block)
                    if written != size:
                        raise zipfile.BadZipFile(f"{inner} was not the expected size")
        except (zipfile.BadZipFile, KeyError, zlib.error, NotImplementedError) as exc:
            return DownloadResult(False, "unpack", f"The file could not be unpacked ({exc}). It was deleted; try again.")
        return None


def _remove(path: Path) -> None:
    """Remove a temporary file this module made itself (the zip or a half-written copy of its own)."""
    try:
        path.unlink()
    except OSError:
        pass
