"""Header-only metadata for photos and videos: kind, format, dimensions, date taken.

Reads only file headers, in plain Python:

* JPEG: SOF frame size; EXIF orientation and DateTimeOriginal (else DateTimeDigitized)
* TIFF: IFD0 size, orientation and EXIF dates
* PNG / GIF: size
* HEIC (ISO-BMFF): the primary item's ``ispe`` size and ``irot`` rotation, and the
  EXIF item's dates
* MP4 / MOV: ``mvhd`` creation time and the video track's ``tkhd`` size and rotation

The type is recognised from the file's first bytes, not its extension.

**Dates taken** are "local wall-clock seconds" (:func:`files.taken_to_seconds`),
because EXIF dates carry no time zone. Video creation times are stored in UTC;
they are returned on the same scale without conversion, and the matching rules
allow +-26 hours for videos.

**Bounded:** every read goes through a reader with a byte budget (a few MB at
most, usually a few KB), and parsing problems give partial results rather than
exceptions. Only an unreadable file raises (``OSError``).

Nothing here knows about Flickr. Standard library only.
"""
from __future__ import annotations

import re
import struct
from dataclasses import dataclass
from pathlib import Path
from typing import BinaryIO, Callable, Dict, Iterator, Optional, Tuple

from . import files

#: Most bytes read from one file. Real headers need far less.
READ_BUDGET = 4 << 20
_MAX_BOXES = 4096
_MAX_IFD_ENTRIES = 1000
_SECONDS_1904_TO_1970 = 2082844800

_HEIC_BRANDS = {b"heic", b"heix", b"heim", b"heis", b"hevc", b"hevx"}
_HEIF_GENERIC = {b"mif1", b"msf1"}
_MP4_BRANDS = {b"isom", b"iso2", b"iso4", b"iso5", b"iso6", b"mp41", b"mp42", b"avc1", b"M4V ", b"M4VH", b"M4VP",
               b"3gp4", b"3gp5", b"3gp6", b"3g2a", b"MSNV", b"dash", b"XAVC"}
_QT_BOXES = {b"moov", b"mdat", b"wide", b"free", b"skip", b"pnot"}
_SOF_MARKERS = {0xC0, 0xC1, 0xC2, 0xC3, 0xC5, 0xC6, 0xC7, 0xC9, 0xCA, 0xCB, 0xCD, 0xCE, 0xCF}


@dataclass
class MediaInfo:
    kind: str  #: 'photo' or 'video'
    format: str  #: 'jpg', 'png', 'gif', 'tiff', 'heic', 'mp4' or 'mov'
    width: Optional[int] = None  #: as stored, before orientation
    height: Optional[int] = None
    taken: Optional[int] = None  #: wall-clock seconds, see the module notes
    orientation: int = 1  #: EXIF-style; 5-8 mean the picture is shown turned by 90 degrees
    has_exif: bool = False

    @property
    def display_size(self) -> Tuple[Optional[int], Optional[int]]:
        """Width and height as the picture is shown."""
        if self.orientation in (5, 6, 7, 8):
            return self.height, self.width
        return self.width, self.height


class _Stop(Exception):
    """The byte budget ran out, or the file ended: keep what was found."""


class _Reader:
    def __init__(self, f: BinaryIO, size: int, budget: int):
        self.f, self.size, self.left = f, size, budget

    def get(self, offset: int, n: int) -> bytes:
        if offset < 0 or n < 0 or offset >= self.size:
            raise _Stop
        n = min(n, self.size - offset)
        if n > self.left:
            raise _Stop
        self.left -= n
        self.f.seek(offset)
        data = self.f.read(n)
        if len(data) < n:
            raise _Stop
        return data


class _Mem:
    """Same interface over bytes already read."""

    def __init__(self, data: bytes):
        self.data, self.size = data, len(data)

    def get(self, offset: int, n: int) -> bytes:
        if offset < 0 or n < 0 or offset + n > self.size:
            raise _Stop
        return self.data[offset:offset + n]


# --------------------------------------------------------------------------- entry points


def sniff(head: bytes) -> Optional[Tuple[str, str]]:
    """``(kind, format)`` from a file's first 32 bytes, or None if it isn't a supported type."""
    if head[:3] == b"\xff\xd8\xff":
        return "photo", "jpg"
    if head[:8] == b"\x89PNG\r\n\x1a\n":
        return "photo", "png"
    if head[:6] in (b"GIF87a", b"GIF89a"):
        return "photo", "gif"
    if head[:4] in (b"II*\x00", b"MM\x00*"):
        return "photo", "tiff"
    box = head[4:8]
    if box == b"ftyp":
        size = struct.unpack(">I", head[:4])[0]
        brands = [head[8:12]] + [head[i:i + 4] for i in range(16, min(size, len(head)) - 3, 4)]
        if brands[0] in _HEIC_BRANDS or (brands[0] in _HEIF_GENERIC and _HEIC_BRANDS & set(brands[1:])):
            return "photo", "heic"
        if brands[0] == b"qt  ":
            return "video", "mov"
        if brands[0] in _MP4_BRANDS:
            return "video", "mp4"
        return None
    if box in _QT_BOXES:
        return "video", "mov"
    return None


def read_media(path, budget: int = READ_BUDGET) -> Optional[MediaInfo]:
    """Metadata for the photo or video at ``path``, or None if it isn't a supported type.
    Raises ``OSError`` only if the file can't be opened or read at all."""
    with open(path, "rb") as f:
        f.seek(0, 2)
        size = f.tell()
        f.seek(0)
        head = f.read(64)
        found = sniff(head)
        if found is None:
            return None
        info = MediaInfo(*found)
        reader = _Reader(f, size, budget)
        parser = _PARSERS[info.format]
        try:
            parser(reader, info)
        except (_Stop, struct.error, ValueError, IndexError, OverflowError):
            pass
        return info


# --------------------------------------------------------------------------- EXIF / TIFF

_TYPE_SIZES = {1: 1, 2: 1, 3: 2, 4: 4, 5: 8, 7: 1, 9: 4, 10: 8}


def exif_date(raw: bytes) -> Optional[int]:
    """EXIF ``"YYYY:MM:DD HH:MM:SS"`` -> wall-clock seconds; None for blank or impossible dates."""
    text = raw.split(b"\x00", 1)[0].decode("ascii", "replace").strip()
    m = re.match(r"^(\d{4})[:-](\d{2})[:-](\d{2})[ T](\d{2}):(\d{2}):(\d{2})", text)
    if not m or m.group(1) == "0000":
        return None
    try:
        return files.taken_to_seconds("{}-{}-{} {}:{}:{}".format(*m.groups()))
    except ValueError:
        return None


def _ifd(r, base: int, offset: int, end: str) -> Dict[int, Tuple[int, int, bytes]]:
    """One IFD: {tag: (type, count, raw value or the 4-byte offset field)}."""
    count = struct.unpack(end + "H", r.get(base + offset, 2))[0]
    if count > _MAX_IFD_ENTRIES:
        raise _Stop
    data = r.get(base + offset + 2, 12 * count)
    out = {}
    for i in range(count):
        tag, typ, n = struct.unpack(end + "HHI", data[i * 12:i * 12 + 8])
        out[tag] = (typ, n, data[i * 12 + 8:i * 12 + 12])
    return out


def _value(r, base: int, entry, end: str, limit: int = 64):
    typ, n, field = entry
    size = _TYPE_SIZES.get(typ, 1) * n
    raw = field[:size] if size <= 4 else r.get(base + struct.unpack(end + "I", field)[0], min(size, limit))
    if typ == 3:
        return struct.unpack(end + "H", raw[:2])[0]
    if typ in (4, 9):
        return struct.unpack(end + "I", raw[:4])[0]
    return raw


def parse_tiff(r, base: int, info: MediaInfo, sizes: bool = False) -> None:
    """Read orientation and dates (and, for TIFF files, the size) from a TIFF
    structure starting at ``base`` in reader ``r``."""
    order = r.get(base, 8)
    end = {b"II": "<", b"MM": ">"}.get(order[:2])
    if end is None or struct.unpack(end + "H", order[2:4])[0] != 42:
        return
    info.has_exif = True
    ifd0 = _ifd(r, base, struct.unpack(end + "I", order[4:8])[0], end)
    if 0x0112 in ifd0:
        o = _value(r, base, ifd0[0x0112], end)
        if isinstance(o, int) and 1 <= o <= 8:
            info.orientation = o
    if sizes:
        if 0x0100 in ifd0:
            info.width = _value(r, base, ifd0[0x0100], end)
        if 0x0101 in ifd0:
            info.height = _value(r, base, ifd0[0x0101], end)
    if 0x8769 in ifd0:
        exif = _ifd(r, base, _value(r, base, ifd0[0x8769], end), end)
        for tag in (0x9003, 0x9004):  # DateTimeOriginal, then DateTimeDigitized
            if tag in exif:
                taken = exif_date(_value(r, base, exif[tag], end))
                if taken is not None:
                    info.taken = taken
                    break


# --------------------------------------------------------------------------- formats


def _jpeg(r: _Reader, info: MediaInfo) -> None:
    pos = 2
    while True:
        b = r.get(pos, 2)
        if b[0] != 0xFF:
            return
        marker = b[1]
        if marker == 0xFF:  # fill byte
            pos += 1
            continue
        if marker in (0x01,) or 0xD0 <= marker <= 0xD7:
            pos += 2
            continue
        if marker in (0xD9, 0xDA):  # end of image, start of scan: no more headers
            return
        length = struct.unpack(">H", r.get(pos + 2, 2))[0]
        if length < 2:
            return
        body = pos + 4
        if marker == 0xE1 and not info.has_exif and length >= 14 and r.get(body, 6) == b"Exif\x00\x00":
            seg = _Mem(r.get(body + 6, length - 8))
            try:
                parse_tiff(seg, 0, info)
            except (_Stop, struct.error, ValueError, IndexError):
                pass
        elif marker in _SOF_MARKERS and length >= 7:
            sof = r.get(body, 5)
            info.height, info.width = struct.unpack(">HH", sof[1:5])
        pos = body + length - 2


def _png(r: _Reader, info: MediaInfo) -> None:
    ihdr = r.get(8, 16)
    if ihdr[4:8] == b"IHDR":
        info.width, info.height = struct.unpack(">II", ihdr[8:16])


def _gif(r: _Reader, info: MediaInfo) -> None:
    info.width, info.height = struct.unpack("<HH", r.get(6, 4))


def _tiff(r: _Reader, info: MediaInfo) -> None:
    parse_tiff(r, 0, info, sizes=True)


def _boxes(r, start: int, end: int) -> Iterator[Tuple[bytes, int, int]]:
    """ISO-BMFF boxes between ``start`` and ``end``: ``(type, content start, box end)``."""
    pos, seen = start, 0
    while pos + 8 <= end:
        seen += 1
        if seen > _MAX_BOXES:
            raise _Stop
        head = r.get(pos, 8)
        size, typ = struct.unpack(">I", head[:4])[0], head[4:8]
        hlen = 8
        if size == 1:
            size = struct.unpack(">Q", r.get(pos + 8, 8))[0]
            hlen = 16
        elif size == 0:
            size = end - pos
        if size < hlen or pos + size > end:
            return
        yield typ, pos + hlen, pos + size
        pos += size


def _find(r, start: int, end: int, typ: bytes) -> Optional[Tuple[int, int]]:
    for t, s, e in _boxes(r, start, end):
        if t == typ:
            return s, e
    return None


def _uint(data: bytes, offset: int, size: int) -> int:
    if size == 0:
        return 0
    return int.from_bytes(data[offset:offset + size], "big")


def _heic(r: _Reader, info: MediaInfo) -> None:
    meta = _find(r, 0, r.size, b"meta")
    if meta is None:
        return
    start, end = meta
    if end - start > 1 << 20:
        return
    m = _Mem(r.get(start, end - start))
    children = {t: (s, e) for t, s, e in _boxes(m, 4, m.size)}  # meta is a full box

    primary = None
    if b"pitm" in children:
        s, _ = children[b"pitm"]
        version = m.get(s, 1)[0]
        primary = _uint(m.get(s + 4, 4), 0, 2 if version == 0 else 4)

    exif_item = None
    if b"iinf" in children:
        s, e = children[b"iinf"]
        skip = 6 if m.get(s, 1)[0] == 0 else 8
        for t, cs, ce in _boxes(m, s + skip, e):
            if t != b"infe":
                continue
            version = m.get(cs, 1)[0]
            if version < 2:
                continue
            idlen = 2 if version == 2 else 4
            item_id = _uint(m.get(cs + 4, idlen), 0, idlen)
            if m.get(cs + 4 + idlen + 2, 4) == b"Exif":
                exif_item = item_id

    if b"iprp" in children:
        s, e = children[b"iprp"]
        props, assoc = [], {}
        for t, cs, ce in _boxes(m, s, e):
            if t == b"ipco":
                props = [(pt, ps, pe) for pt, ps, pe in _boxes(m, cs, ce)]
            elif t == b"ipma":
                assoc = _ipma(m, cs, ce)
        for index in assoc.get(primary, []):
            if not 1 <= index <= len(props):
                continue
            pt, ps, pe = props[index - 1]
            if pt == b"ispe":
                info.width, info.height = struct.unpack(">II", m.get(ps + 4, 8))
            elif pt == b"irot":
                angle = m.get(ps, 1)[0] & 3  # anticlockwise, in steps of 90 degrees
                info.orientation = {0: 1, 1: 8, 2: 3, 3: 6}[angle]

    if exif_item is not None and b"iloc" in children:
        s, e = children[b"iloc"]
        extent = _iloc(m, s, e).get(exif_item)
        if extent:
            offset, length = extent
            data = r.get(offset, min(length, 256 << 10))
            tiff_at = 4 + struct.unpack(">I", data[:4])[0]
            orientation = info.orientation  # irot, not EXIF orientation, decides how HEIC is shown
            parse_tiff(_Mem(data), tiff_at, info)
            info.orientation = orientation


def _ipma(m: _Mem, s: int, e: int) -> Dict[int, list]:
    head = m.get(s, 8)
    version, flags = head[0], _uint(head, 1, 3)
    count = struct.unpack(">I", head[4:8])[0]
    pos, out = s + 8, {}
    for _ in range(min(count, _MAX_BOXES)):
        idlen = 2 if version < 1 else 4
        item = _uint(m.get(pos, idlen), 0, idlen)
        n = m.get(pos + idlen, 1)[0]
        pos += idlen + 1
        alen = 2 if flags & 1 else 1
        raw = m.get(pos, n * alen)
        pos += n * alen
        out[item] = [(_uint(raw, i * alen, alen) & (0x7FFF if alen == 2 else 0x7F)) for i in range(n)]
    return out


def _iloc(m: _Mem, s: int, e: int) -> Dict[int, Tuple[int, int]]:
    """Item ID -> (file offset, length) of its first extent, for items stored in the file."""
    head = m.get(s, 8)
    version = head[0]
    offset_size, length_size = head[4] >> 4, head[4] & 15
    base_size, index_size = head[5] >> 4, (head[5] & 15 if version in (1, 2) else 0)
    pos = s + 6
    if version < 2:
        count = struct.unpack(">H", m.get(pos, 2))[0]
        pos += 2
    else:
        count = struct.unpack(">I", m.get(pos, 4))[0]
        pos += 4
    out = {}
    for _ in range(min(count, _MAX_BOXES)):
        idlen = 4 if version == 2 else 2
        item = _uint(m.get(pos, idlen), 0, idlen)
        pos += idlen
        method = 0
        if version in (1, 2):
            method = struct.unpack(">H", m.get(pos, 2))[0] & 15
            pos += 2
        pos += 2  # data_reference_index
        base = _uint(m.get(pos, base_size), 0, base_size) if base_size else 0
        pos += base_size
        extents = struct.unpack(">H", m.get(pos, 2))[0]
        pos += 2
        first = None
        for _ in range(extents):
            pos += index_size
            off = _uint(m.get(pos, offset_size), 0, offset_size) if offset_size else 0
            pos += offset_size
            length = _uint(m.get(pos, length_size), 0, length_size) if length_size else 0
            pos += length_size
            if first is None:
                first = (base + off, length)
        if method == 0 and first:
            out[item] = first
    return out


def _video(r: _Reader, info: MediaInfo) -> None:
    moov = _find(r, 0, r.size, b"moov")
    if moov is None:
        return
    start, end = moov
    for t, s, e in _boxes(r, start, end):
        if t == b"mvhd":
            head = r.get(s, 12)
            created = struct.unpack(">Q", head[4:12])[0] if head[0] == 1 else struct.unpack(">I", head[4:8])[0]
            if created > _SECONDS_1904_TO_1970:
                info.taken = created - _SECONDS_1904_TO_1970
        elif t == b"trak" and info.width is None:
            _trak(r, s, e, info)


def _trak(r: _Reader, s: int, e: int, info: MediaInfo) -> None:
    tkhd = _find(r, s, e, b"tkhd")
    mdia = _find(r, s, e, b"mdia")
    if not tkhd or not mdia:
        return
    hdlr = _find(r, mdia[0], mdia[1], b"hdlr")
    if not hdlr or r.get(hdlr[0] + 8, 4) != b"vide":
        return
    ts = tkhd[0]
    version = r.get(ts, 1)[0]
    at = ts + (88 if version == 1 else 76) - 36
    matrix_and_size = r.get(at, 44)
    a, b = struct.unpack(">ii", matrix_and_size[0:8])
    w, h = struct.unpack(">II", matrix_and_size[36:44])
    if w >> 16 and h >> 16:
        info.width, info.height = w >> 16, h >> 16
        if a == 0 and b != 0:  # turned by 90 or 270 degrees
            info.orientation = 6 if b > 0 else 8


_PARSERS: Dict[str, Callable[[_Reader, MediaInfo], None]] = {
    "jpg": _jpeg, "png": _png, "gif": _gif, "tiff": _tiff, "heic": _heic, "mp4": _video, "mov": _video,
}
