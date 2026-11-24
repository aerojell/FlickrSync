"""Safe file writing and reading for files shared between computers and apps.

Implements the ground rules of spec/v1/FOR-OTHER-APPS.md (sections 1 and 3):

* ``.json`` files and other whole files are replaced in one step: written to a
  temporary name in the same folder, flushed to disk, then renamed over the old
  file (:func:`atomic_writer`, :func:`atomic_write_json`).
* ``.jsonl`` files only ever get new lines at the end (:func:`append_jsonl`).
* Readers ignore a last line without ``\\n`` (it may still be syncing), invalid
  lines, unknown fields, lines from a newer major version, and files whose names
  mark them as conflict copies or temporary files (:func:`is_ignored_name`).
* Readers keep only a byte position per file and read new bytes next time
  (:func:`iter_jsonl`, :class:`JsonlCursor`). Month files may later be gzipped;
  the position carries over because it counts uncompressed bytes.

Also holds the spec's common encodings (date taken, fingerprints).

Nothing here knows about Flickr. Standard library only; Python 3.10+.
"""
from __future__ import annotations

import contextlib
import datetime as _dt
import gzip
import json
import os
import re
import secrets
import shutil
import sys
import time
import zlib
from dataclasses import dataclass
from pathlib import Path
from typing import IO, Any, Iterable, Iterator, Mapping, Optional, Tuple, Union

PathLike = Union[str, "os.PathLike[str]"]

#: Longest JSON line a reader accepts. Longer lines are skipped as invalid.
MAX_LINE_BYTES = 1 << 20
#: Largest ``.json`` file :func:`read_json` will load.
MAX_JSON_FILE_BYTES = 4 << 20
#: Copy buffer for streaming (gzip, gunzip).
_CHUNK = 1 << 16

_IS_WINDOWS = sys.platform == "win32"
_REPLACE_ATTEMPTS = 8


# --------------------------------------------------------------------------- names


def is_ignored_name(name: str) -> bool:
    """True for names readers must skip (spec 3): conflict copies and temporary files."""
    return "[Conflict]" in name or "(1)" in name or ".tmp" in name or name.startswith("~")


def logical_name(name: str) -> str:
    """The name without a trailing ``.gz``: ``2026-07.jsonl.gz`` -> ``2026-07.jsonl``."""
    return name[:-3] if name.endswith(".gz") else name


def list_files(directory: PathLike, suffixes: Tuple[str, ...] = (".jsonl", ".jsonl.gz")) -> list:
    """Readable files in ``directory`` with one of ``suffixes``, sorted by name.

    Skips ignored names. If a file exists both plain and gzipped (an owner was
    interrupted while compressing it), only the plain one is returned; their
    contents are identical. A missing directory gives an empty list.
    """
    try:
        entries = [e for e in os.scandir(directory) if e.is_file()]
    except (FileNotFoundError, NotADirectoryError):
        return []
    by_logical: dict = {}
    for e in entries:
        if is_ignored_name(e.name) or not e.name.endswith(suffixes):
            continue
        key = logical_name(e.name)
        current = by_logical.get(key)
        if current is None or current.endswith(".gz"):
            by_logical[key] = e.name
    return [Path(directory) / by_logical[k] for k in sorted(by_logical)]


# --------------------------------------------------------------------------- writing


def dumps_json(obj: Any) -> bytes:
    """Compact UTF-8 JSON on one line, as the spec requires."""
    return json.dumps(obj, ensure_ascii=False, separators=(",", ":"), allow_nan=False).encode("utf-8")


def _temp_path(path: Path) -> Path:
    # Starts with "~" and contains ".tmp", so every reader skips it.
    return path.with_name(f"~{path.name}.{secrets.token_hex(4)}.tmp")


def _replace(src: Path, dst: Path) -> None:
    """``os.replace`` with retries: on Windows the target may be briefly open
    (an antivirus scan, Google Drive syncing it, another app reading it)."""
    for attempt in range(_REPLACE_ATTEMPTS):
        try:
            os.replace(src, dst)
            return
        except PermissionError:
            if attempt == _REPLACE_ATTEMPTS - 1:
                raise
            time.sleep(0.05 * (2 ** attempt))


def _fsync_dir(directory: Path) -> None:
    if _IS_WINDOWS:
        return  # Windows can't open directories for fsync; the rename is durable enough there.
    with contextlib.suppress(OSError):
        fd = os.open(directory, os.O_RDONLY)
        try:
            os.fsync(fd)
        finally:
            os.close(fd)


@contextlib.contextmanager
def atomic_writer(path: PathLike) -> Iterator[IO[bytes]]:
    """Open a binary file that replaces ``path`` in one step when the block ends.

    On an exception the temporary file is removed and ``path`` is unchanged.
    The parent folder is created if needed.
    """
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = _temp_path(path)
    f = open(tmp, "xb")
    try:
        yield f
        f.flush()
        os.fsync(f.fileno())
        f.close()
        _replace(tmp, path)
        _fsync_dir(path.parent)
    except BaseException:
        f.close()
        with contextlib.suppress(OSError):
            os.unlink(tmp)
        raise


def atomic_write_bytes(path: PathLike, data: bytes) -> None:
    with atomic_writer(path) as f:
        f.write(data)


def atomic_write_json(path: PathLike, obj: Mapping[str, Any]) -> None:
    """Replace ``path`` with ``obj`` as one line of JSON plus ``\\n``."""
    atomic_write_bytes(path, dumps_json(obj) + b"\n")


def write_json_if_changed(path: PathLike, obj: Mapping[str, Any]) -> bool:
    """Like :func:`atomic_write_json`, but skips the write when the file already
    holds exactly these bytes. Returns True if it wrote. Used so that Google
    Drive isn't asked to sync a file that didn't change."""
    data = dumps_json(obj) + b"\n"
    try:
        with open(path, "rb") as f:
            if f.read(len(data) + 1) == data:
                return False
    except FileNotFoundError:
        pass
    atomic_write_bytes(path, data)
    return True


def append_jsonl(path: PathLike, records: Union[Mapping[str, Any], Iterable[Mapping[str, Any]]]) -> None:
    """Append one record or several to a JSON Lines file this process owns.

    Every record must carry an integer ``v`` (spec 3). If the file's last line
    was cut short (a crash mid-write), a ``\\n`` is written first so the broken
    fragment becomes one invalid line that readers skip, instead of corrupting
    the new record.
    """
    if isinstance(records, Mapping):
        records = [records]
    parts = []
    for r in records:
        v = r.get("v")
        if not isinstance(v, int) or isinstance(v, bool):
            raise ValueError("every JSON line needs an integer 'v'")
        parts.append(dumps_json(r) + b"\n")
    if not parts:
        return
    data = b"".join(parts)
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "a+b") as f:
        f.seek(0, os.SEEK_END)
        size = f.tell()
        if size:
            f.seek(size - 1)
            if f.read(1) != b"\n":
                data = b"\n" + data
            f.seek(0, os.SEEK_END)
        f.write(data)
        f.flush()
        os.fsync(f.fileno())


def gzip_file(path: PathLike, remove_original: bool = True) -> Path:
    """Compress ``path`` to ``path.gz`` (streaming, written in one step), then
    remove the original. Used for month files older than 3 months. The ``.gz``
    holds byte-identical content, so readers' positions stay valid."""
    path = Path(path)
    dest = path.with_name(path.name + ".gz")
    with open(path, "rb") as src, atomic_writer(dest) as raw:
        # mtime=0 and no filename: the same input always gives the same bytes.
        with gzip.GzipFile(filename="", fileobj=raw, mode="wb", mtime=0) as gz:
            shutil.copyfileobj(src, gz, _CHUNK)
    if remove_original:
        os.unlink(path)
    return dest


def gunzip_file(src: PathLike, dest: PathLike) -> None:
    """Decompress ``src`` into ``dest`` (streaming, written in one step)."""
    with gzip.open(src, "rb") as gz, atomic_writer(dest) as out:
        shutil.copyfileobj(gz, out, _CHUNK)


# --------------------------------------------------------------------------- reading


@dataclass
class ReadStats:
    """What a reader skipped, for the dashboard's "bad input" counts."""

    records: int = 0
    invalid: int = 0  #: lines that aren't a JSON object with an integer ``v``
    newer: int = 0  #: lines with a major version newer than the reader knows
    reset: bool = False  #: the file was shorter than the saved position, so reading restarted at 0
    damaged: bool = False  #: a gzip file ended early or is corrupt; reading stopped
    unreadable: bool = False  #: another program held the file open; nothing was read

    def add(self, other: "ReadStats") -> None:
        self.records += other.records
        self.invalid += other.invalid
        self.newer += other.newer
        self.reset = self.reset or other.reset
        self.damaged = self.damaged or other.damaged
        self.unreadable = self.unreadable or other.unreadable


def _parse_record(line: bytes, first: bool) -> Optional[dict]:
    if first and line.startswith(b"\xef\xbb\xbf"):
        line = line[3:]  # tolerate a BOM although the spec forbids one
    try:
        obj = json.loads(line.decode("utf-8"))
    except (UnicodeDecodeError, ValueError):
        return None
    if not isinstance(obj, dict):
        return None
    v = obj.get("v")
    if not isinstance(v, int) or isinstance(v, bool) or v < 1:
        return None
    return obj


def iter_jsonl(
    path: PathLike,
    offset: int = 0,
    *,
    max_v: int = 1,
    stats: Optional[ReadStats] = None,
    max_line: int = MAX_LINE_BYTES,
) -> Iterator[Tuple[dict, int]]:
    """Yield ``(record, end_offset)`` for each complete, valid line after ``offset``.

    ``end_offset`` is the position just after that record's line: save it once
    the record is handled, and pass it back next time. A last line without
    ``\\n`` is left unread so it's picked up once it's complete. Invalid lines
    and lines whose ``v`` is above ``max_v`` are skipped and counted in
    ``stats``. Offsets count uncompressed bytes, so they stay valid when a
    plain month file is replaced by its ``.gz``. A missing file yields nothing.
    Memory use is bounded by ``max_line``.
    """
    if stats is None:
        stats = ReadStats()
    path = Path(path)
    is_gz = path.name.endswith(".gz")
    try:
        f = gzip.open(path, "rb") if is_gz else open(path, "rb")
    except FileNotFoundError:
        return
    except PermissionError:
        stats.unreadable = True  # held open by another program; try again later
        return
    with f:
        try:
            if not is_gz and os.fstat(f.fileno()).st_size < offset:
                stats.reset = True
                offset = 0
            if offset:
                f.seek(offset)
            pos = offset
            while True:
                line = f.readline(max_line + 1)
                if not line:
                    return
                if not line.endswith(b"\n"):
                    if len(line) <= max_line:
                        return  # partial last line: may still be syncing
                    # An overlong line: skip to its end, or stop if it has none yet.
                    skipped = len(line)
                    while True:
                        chunk = f.readline(_CHUNK)
                        if not chunk:
                            return
                        skipped += len(chunk)
                        if chunk.endswith(b"\n"):
                            break
                    pos += skipped
                    stats.invalid += 1
                    continue
                record = _parse_record(line, pos == 0)
                pos += len(line)
                if record is None:
                    stats.invalid += 1
                    continue
                if record["v"] > max_v:
                    stats.newer += 1
                    continue
                stats.records += 1
                yield record, pos
        except (EOFError, zlib.error, gzip.BadGzipFile):
            stats.damaged = True
            return


HEAD_BYTES = 64


def head_crc(path: PathLike) -> Optional[int]:
    """CRC-32 of the first 64 bytes of a JSON Lines file (of the uncompressed bytes for ``.gz``), or ``None``
    if it can't be read. A reader keeps it with its position: if a file is replaced by different content,
    the checksum changes and the file is read again from the start. A plain month file that is gzipped
    later has the same uncompressed bytes, so its position stays valid."""
    path = Path(path)
    try:
        with (gzip.open(path, "rb") if path.name.endswith(".gz") else open(path, "rb")) as f:
            return zlib.crc32(f.read(HEAD_BYTES))
    except (OSError, EOFError, zlib.error):
        return None


@dataclass
class StreamPos:
    """Where a reader is in one JSON Lines file, and what the file looked like then.

    ``offset`` is as for :func:`iter_jsonl`. ``size`` and ``mtime_ns`` say what the file was when it was
    last read to the end: if both are still the same the file isn't opened at all. ``crc`` is
    :func:`head_crc`: if it changes, the file was replaced and is read again from the start. A plain
    number (an older saved position) means "an offset, nothing known about the file".
    """

    offset: int = 0
    size: int = -1
    mtime_ns: int = -1
    crc: Optional[int] = None

    def as_json(self) -> list:
        return [self.offset, self.size, self.mtime_ns, self.crc]

    @classmethod
    def from_json(cls, value: Any) -> Optional["StreamPos"]:
        def whole(v: Any) -> bool:
            return isinstance(v, int) and not isinstance(v, bool) and v >= -1
        if whole(value) and value >= 0:
            return cls(value)
        if isinstance(value, list) and len(value) == 4 and all(whole(v) for v in value[:3]) and value[0] >= 0                 and (value[3] is None or whole(value[3])):
            return cls(*value)
        return None


class StreamRead:
    """One look at a JSON Lines file that is followed incrementally (the files other apps publish).

    ``unchanged`` is true when its size and modified time are what they were when it was last read to
    the end, so it needn't be opened. Otherwise :meth:`lines` yields the new lines (from the start if
    the first 64 bytes changed), and :meth:`position` gives what to save: pass the end of the last line
    handled, and ``complete=False`` if reading stopped early, so the file is looked at again next time.
    """

    def __init__(self, path: PathLike, pos: Optional[StreamPos] = None):
        self.path = Path(path)
        self.pos = pos or StreamPos()
        self.offset = self.pos.offset
        self.crc: Optional[int] = None
        try:
            st = os.stat(self.path)
            self._sig: Optional[Tuple[int, int]] = (st.st_size, st.st_mtime_ns)
        except OSError:
            self._sig = None
        self.unchanged = self._sig is not None and (self.pos.size, self.pos.mtime_ns) == self._sig

    def lines(self, stats: Optional[ReadStats] = None) -> Iterator[Tuple[dict, int]]:
        stats = stats if stats is not None else ReadStats()
        self.crc = head_crc(self.path)
        if self.pos.crc is not None and self.crc is not None and self.crc != self.pos.crc:
            self.offset = 0  # replaced by different content
            stats.reset = True
        yield from iter_jsonl(self.path, self.offset, stats=stats)

    def position(self, end: Optional[int] = None, complete: bool = True) -> StreamPos:
        end = self.offset if end is None else end
        size, mtime = self._sig if (complete and self._sig is not None) else (-1, -1)
        return StreamPos(end, size, mtime, self.crc if self.crc is not None else self.pos.crc)


class JsonlCursor:
    """Remembers how far one JSON Lines file has been read.

    ``offset`` covers every record handed out so far. Store it (for example in
    the app's database) and pass it back to the constructor after a restart.
    """

    def __init__(self, offset: int = 0, max_v: int = 1):
        self.offset = offset
        self.max_v = max_v
        self.stats = ReadStats()

    def read(self, path: PathLike, limit: Optional[int] = None) -> Iterator[dict]:
        """Yield new records, at most ``limit`` of them."""
        count = 0
        for record, end in iter_jsonl(path, self.offset, max_v=self.max_v, stats=self.stats):
            self.offset = end
            yield record
            count += 1
            if limit is not None and count >= limit:
                return

    def read_all(self, path: PathLike, limit: Optional[int] = None) -> list:
        return list(self.read(path, limit))


#: Results of :func:`read_json`.
JSON_OK, JSON_MISSING, JSON_INVALID, JSON_NEWER = "ok", "missing", "invalid", "newer"
JSON_UNREADABLE = "unreadable"


def read_json(path: PathLike, max_v: int = 1) -> Tuple[Optional[dict], str]:
    """Read a ``.json`` file written in one step.

    Returns ``(obj, JSON_OK)``, or ``(None, status)`` when the file is missing,
    isn't a JSON object with an integer ``v``, is larger than
    :data:`MAX_JSON_FILE_BYTES`, has a ``v`` above ``max_v``, or is locked by
    another program right now (``JSON_UNREADABLE``: try again later).
    """
    try:
        with open(path, "rb") as f:
            data = f.read(MAX_JSON_FILE_BYTES + 1)
    except FileNotFoundError:
        return None, JSON_MISSING
    except IsADirectoryError:
        return None, JSON_INVALID
    except PermissionError:
        # Windows reports a folder this way, and also a file another program
        # (Google Drive, antivirus) holds open for a moment: try again later.
        return None, JSON_INVALID if os.path.isdir(path) else JSON_UNREADABLE
    if len(data) > MAX_JSON_FILE_BYTES:
        return None, JSON_INVALID
    obj = _parse_record(data, True)
    if obj is None:
        return None, JSON_INVALID
    if obj["v"] > max_v:
        return None, JSON_NEWER
    return obj, JSON_OK


# --------------------------------------------------------------------------- common encodings (spec 3)

_TAKEN_RE = re.compile(r"^(\d{4})-(\d{2})-(\d{2}) (\d{2}):(\d{2}):(\d{2})$")
_EPOCH = _dt.datetime(1970, 1, 1)
_SHA1_HEX_RE = re.compile(r"^[0-9a-f]{40}$")


def taken_to_seconds(text: str) -> int:
    """``"YYYY-MM-DD HH:MM:SS"`` (local wall-clock, no time zone) -> seconds since
    1970-01-01 00:00:00 on the same clock. Negative before 1970. Raises
    ValueError for anything else."""
    m = _TAKEN_RE.match(text)
    if not m:
        raise ValueError(f"not a date taken: {text!r}")
    d = _dt.datetime(*(int(g) for g in m.groups()))
    delta = d - _EPOCH
    return delta.days * 86400 + delta.seconds


def seconds_to_taken(seconds: int) -> str:
    """Inverse of :func:`taken_to_seconds`."""
    return (_EPOCH + _dt.timedelta(seconds=seconds)).strftime("%Y-%m-%d %H:%M:%S")


def sha1_to_hex(digest: bytes) -> str:
    if len(digest) != 20:
        raise ValueError("a SHA-1 digest is 20 bytes")
    return digest.hex()


def hex_to_sha1(text: str) -> bytes:
    if not _SHA1_HEX_RE.match(text):
        raise ValueError("a fingerprint is 40 lowercase hex characters")
    return bytes.fromhex(text)


def utc_month(t: int) -> str:
    """``"YYYY-MM"`` of a UTC Unix time, for monthly file names."""
    return _dt.datetime.fromtimestamp(t, _dt.timezone.utc).strftime("%Y-%m")
