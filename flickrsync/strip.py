"""Removes people tags from the copy of a JPEG, PNG or TIFF that is uploaded.

Face regions and person names live in the XMP block of a JPEG header
(``mwg-rs:Regions``, ``MP:RegionInfo``, ``Iptc4xmpExt:PersonInImage``,
``apple-fi:Faces`` and ``People|...`` keyword branches). This module reads
only the header segments (everything before the image data), cleans the XMP
in memory and gives back a file-like object that sends the cleaned header and
then streams the rest of the file unchanged from disk. The original file is
opened read-only and never changed.

PNG and TIFF files keep their exact size: the XMP packet (a PNG ``XML:com.adobe.xmp``
text chunk, or TIFF tag 700) is replaced in place by the cleaned packet padded with
spaces to the same length, and the PNG chunk's checksum is recomputed. An XMP packet that
can't be cleaned safely is replaced by an empty one; a compressed PNG XMP chunk is
turned into a harmless private chunk with its data zeroed.

Rules:
- Only JPEG, PNG and TIFF files (by their first bytes) are touched; anything else is sent as it is.
- If the XMP can't be parsed safely (bad XML, a DOCTYPE or entity, an unusual
  encoding, too big once rewritten), the whole XMP block is dropped. EXIF and
  every other segment are kept.
- Extended XMP segments can't be cleaned across pieces, so they're always dropped.
- If the XMP holds no people data, its bytes are left exactly as they were.
- If the header itself can't be read (cut short or not a segment), it raises
  ``StripError``: with no way to tell whether people data is in it, the file
  isn't sent.
- A PNG or TIFF whose structure can't be read, or whose XMP is over 8 MB, raises
  ``StripError`` for the same reason.
- IPTC keywords (the old IIM ``2:25`` records in a JPEG's Photoshop APP13 segment, or in a TIFF's
  IPTC tag 33723 or Photoshop tag 34377) are blanked with spaces, in place and at the same size, if
  they are a ``People|...`` branch or match a person name found in the file's XMP. Other keywords stay.
  A damaged IPTC block raises ``StripError``.
- The EXIF ``XPKeywords`` copy of the tags (Windows) loses the same tags, in place and at the same size, in a
  JPEG, a TIFF and a PNG's ``eXIf`` chunk.
- ``names`` are the user's **Names to remove** (decision #217): a tag, or a branch's last part, matching one of
  them goes wherever a person's name from the XMP would. Capitals, spaces and punctuation are ignored.
- Not covered: a person named only in a tag that isn't on that list and has no XMP people data to say so, a PNG's ``Raw profile type iptc`` text, an XMP block that
  had to be dropped (its names are unknown), and data stored after the end of the image.
"""

from __future__ import annotations

import hashlib
import io
import os
import struct
import xml.etree.ElementTree as ET
import zlib
from typing import IO, Iterable, List, Optional, Set, Tuple

from flickrsync.people import normalize

XMP_ID = b"http://ns.adobe.com/xap/1.0/\x00"
XMP_EXT_ID = b"http://ns.adobe.com/xmp/extension/\x00"
MAX_HEADER = 8 * 1024 * 1024  # header bytes held in memory at most
MAX_SEGMENT = 65533  # the most a JPEG segment can hold after its 2 length bytes

_NS_RDF = "http://www.w3.org/1999/02/22-rdf-syntax-ns#"
# Every property in these namespaces is people data.
_REMOVE_NS = frozenset({
    "http://www.metadataworkinggroup.com/schemas/regions/",  # mwg-rs
    "http://ns.microsoft.com/photo/1.2/",  # MP
    "http://ns.microsoft.com/photo/1.2/t/RegionInfo#",  # MPRI
    "http://ns.microsoft.com/photo/1.2/t/Region#",  # MPReg
    "http://ns.apple.com/faceinfo/1.0/",  # apple-fi
})
# People properties inside namespaces that hold other things too.
_IPTC_EXT = "http://iptc.org/std/Iptc4xmpExt/2008-02-29/"
_REMOVE_TAGS = frozenset({
    "{%s}PersonInImage" % _IPTC_EXT,
    "{%s}PersonInImageWDetails" % _IPTC_EXT,
})
_REGION_NAME = "{http://www.metadataworkinggroup.com/schemas/regions/}Name"
_REGION_NAME_MP = "{http://ns.microsoft.com/photo/1.2/t/Region#}PersonDisplayName"
# Keyword lists that may carry a "People|..." branch or a person's name.
_KEYWORD_TAGS = frozenset({
    "{http://purl.org/dc/elements/1.1/}subject",
    "{http://ns.adobe.com/lightroom/1.0/}hierarchicalSubject",
    "{http://www.digikam.org/ns/1.0/}TagsList",
    "{http://ns.microsoft.com/photo/1.2/}LastKeywordXMP",
    "{http://ns.microsoft.com/photo/1.0/}LastKeywordXMP",  # what Windows really writes
    "{http://ns.microsoft.com/photo/1.0/}LastKeywordIPTC",
    "{http://www.metadataworkinggroup.com/schemas/keywords/}Keywords",
})
_PEOPLE_BRANCH = ("people|", "people/", "people>")
_PREFIXES = {
    "x": "adobe:ns:meta/",
    "rdf": _NS_RDF,
    "dc": "http://purl.org/dc/elements/1.1/",
    "xmp": "http://ns.adobe.com/xap/1.0/",
    "xmpMM": "http://ns.adobe.com/xap/1.0/mm/",
    "xmpRights": "http://ns.adobe.com/xap/1.0/rights/",
    "xmpNote": "http://ns.adobe.com/xmp/note/",
    "photoshop": "http://ns.adobe.com/photoshop/1.0/",
    "tiff": "http://ns.adobe.com/tiff/1.0/",
    "exif": "http://ns.adobe.com/exif/1.0/",
    "aux": "http://ns.adobe.com/exif/1.0/aux/",
    "crs": "http://ns.adobe.com/camera-raw-settings/1.0/",
    "lr": "http://ns.adobe.com/lightroom/1.0/",
    "MicrosoftPhoto": "http://ns.microsoft.com/photo/1.0/",
    "stEvt": "http://ns.adobe.com/xap/1.0/sType/ResourceEvent#",
    "stRef": "http://ns.adobe.com/xap/1.0/sType/ResourceRef#",
    "Iptc4xmpCore": "http://iptc.org/std/Iptc4xmpCore/1.0/xmlns/",
    "Iptc4xmpExt": _IPTC_EXT,
    "digiKam": "http://www.digikam.org/ns/1.0/",
    "mwg-kw": "http://www.metadataworkinggroup.com/schemas/keywords/",
    "xml": "http://www.w3.org/XML/1998/namespace",
}
for _p, _u in _PREFIXES.items():
    if _p != "xml":
        ET.register_namespace(_p, _u)


class StripError(Exception):
    """The JPEG's header can't be read, so people tags can't be removed safely."""


class ContentChanged(Exception):
    """The file's bytes are not the ones that were fingerprinted (decision #277). Deliberately not an
    ``OSError``, which the client would report as a network failure."""


class XmpUnsafe(Exception):
    """An XMP block can't be cleaned safely; the caller drops it."""


def _ns(tag: str) -> str:
    return tag[1:tag.index("}")] if tag.startswith("{") else ""


def _is_people(tag: str) -> bool:
    return _ns(tag) in _REMOVE_NS or tag in _REMOVE_TAGS


def _is_branch(text: str) -> bool:
    t = text.strip().casefold()
    return t == "people" or t.startswith(_PEOPLE_BRANCH)


def _person_tag(text: str, names: Set[str]) -> bool:
    """Is this tag a person: a ``People|...`` branch, or (the whole tag or its last part) one of ``names``?"""
    if _is_branch(text):
        return True
    last = text.replace("/", "|").replace(">", "|").split("|")[-1]
    return any(n and n in names for n in (normalize(text), normalize(last)))


def _leaf_names(text: str) -> Set[str]:
    """The names under a ``People|A|B`` branch."""
    parts = [p.strip() for p in text.replace("/", "|").replace(">", "|").split("|")]
    return {normalize(p) for p in parts[1:] if normalize(p)}


_KW_VALUE = "{http://www.metadataworkinggroup.com/schemas/keywords/}Keyword"


def _kw_value(li) -> str:
    """The word of an MWG keyword entry, which is a structure and not plain text ("" if ``li`` is not one)."""
    for e in [li] + [c for c in li if c.tag == "{%s}Description" % _NS_RDF]:
        value = e.get(_KW_VALUE) or e.findtext(_KW_VALUE)
        if value and value.strip():
            return value
    return ""


def _collect(elem, names: Set[str]) -> None:
    """Person names found in the tree, so a plain keyword copy of them can go too."""
    for e in elem.iter():
        if e.tag in (_REGION_NAME, _REGION_NAME_MP) and e.text and e.text.strip():
            names.add(normalize(e.text))
        if e.tag in _REMOVE_TAGS:
            names.update(normalize(li.text) for li in e.iter("{%s}li" % _NS_RDF) if li.text)
        if e.tag in _KEYWORD_TAGS:
            for li in e.iter("{%s}li" % _NS_RDF):
                if li.text and _is_branch(li.text):
                    names |= _leaf_names(li.text)
                if _is_branch(_kw_value(li)):  # everyone under an MWG "People" entry
                    below = (normalize(_kw_value(c)) for c in li.iter("{%s}li" % _NS_RDF) if c is not li)
                    names.update(n for n in below if n)
        for key in e.attrib:
            if key in (_REGION_NAME, _REGION_NAME_MP) and e.attrib[key].strip():
                names.add(normalize(e.attrib[key]))


def _scrub(elem, names: Set[str]) -> int:
    removed = 0
    for key in list(elem.attrib):
        if _is_people(key):
            del elem.attrib[key]
            removed += 1
    for child in list(elem):
        if _is_people(child.tag):
            elem.remove(child)
            removed += 1
        elif child.tag in _KEYWORD_TAGS:
            for holder in child.iter():
                for li in list(holder):
                    if li.tag == "{%s}li" % _NS_RDF and _person_tag((li.text or "").strip() or _kw_value(li), names):
                        holder.remove(li)
                        removed += 1
            removed += _scrub(child, names)
        else:
            removed += _scrub(child, names)
    return removed


def clean_xmp(packet: bytes, found: Optional[Set[str]] = None) -> bytes:
    """Return the XMP packet without people data (the same bytes if there was none).

    ``found``, if given, holds names to remove already known and gets the packet's person names (as
    ``people.normalize`` writes them), whether or not anything was removed. Raises ``XmpUnsafe`` when it can't be parsed safely.
    """
    low = packet[:65536].lower()
    if b"<!doctype" in low or b"<!entity" in low or b"<!doctype" in packet.lower():
        raise XmpUnsafe("DOCTYPE or entity in XMP")
    try:
        root = ET.fromstring(packet)
    except (ET.ParseError, ValueError, LookupError) as exc:
        raise XmpUnsafe(str(exc)) from None
    names: Set[str] = found if found is not None else set()
    _collect(root, names)
    if _scrub(root, names) == 0:
        return packet
    body = ET.tostring(root, encoding="utf-8")
    if body.startswith(b"<?xml"):
        body = body[body.index(b"?>") + 2:].lstrip()
    out = (b'<?xpacket begin="\xef\xbb\xbf" id="W5M0MpCehiHzreSzNTczkc9d"?>\n' + body +
           b'\n<?xpacket end="w"?>')
    if len(XMP_ID) + len(out) > MAX_SEGMENT - 2:
        raise XmpUnsafe("rewritten XMP too big")
    return out


def xmp_names(packet: bytes) -> Set[str]:
    """The person names in an XMP packet that isn't going to be sent itself (a HEIC's)."""
    names: Set[str] = set()
    if packet:
        try:
            clean_xmp(packet.rstrip(b"\x00"), names)
        except XmpUnsafe:
            pass
    return names


# ------------------------------------------------ EXIF XPKeywords (the Windows copy of the tags)

_EXIF_ID = b"Exif\x00\x00"
_XP_KEYWORDS = 0x9C9E


def _xp_value(raw: bytes, names: Set[str]) -> Optional[bytes]:
    """``XPKeywords`` (UTF-16, ``;`` between tags) without the people, at the same length; None if none."""
    text = raw.decode("utf-16-le", "surrogatepass" if len(raw) % 2 == 0 else "replace").split("\x00")[0]
    tags = text.split(";")
    kept = [t for t in tags if not _person_tag(t, names)]
    if len(kept) == len(tags):
        return None
    new = (";".join(kept) + "\x00").encode("utf-16-le", "surrogatepass") if kept else b""
    return new[:len(raw)].ljust(len(raw), b"\x00")


def _mentions(data: bytes, names: Set[str]) -> bool:
    """Is a name, or a ``People|...`` branch, written in these bytes as UTF-16 (at either alignment)?"""
    for skip in (0, 1):
        text = data[skip:].decode("utf-16-le", "replace")
        folded = text.casefold()
        if any(b in folded for b in _PEOPLE_BRANCH) or any(n in normalize(text) for n in names if n):
            return True
    return False


def _exif_spans(tiff: bytes, names: Set[str]) -> List[Tuple[int, bytes]]:
    """(offset in ``tiff``, new bytes) for the people in IFD0's ``XPKeywords``. A block that can't be read is left
    alone unless a name is written in it, and then the file isn't sent."""
    try:
        e = {b"II": "<", b"MM": ">"}[tiff[:2]]
        if struct.unpack(e + "H", tiff[2:4])[0] != 42:
            raise ValueError("not a TIFF block")
        ifd = struct.unpack(e + "I", tiff[4:8])[0]
        for i in range(struct.unpack(e + "H", tiff[ifd:ifd + 2])[0]):
            at = ifd + 2 + i * 12
            tag, typ, count = struct.unpack(e + "HHI", tiff[at:at + 8])
            if tag != _XP_KEYWORDS or typ not in (1, 2, 7):
                continue
            where = at + 8 if count <= 4 else struct.unpack(e + "I", tiff[at + 8:at + 12])[0]
            if where + count > len(tiff):
                raise ValueError("cut short")
            new = _xp_value(tiff[where:where + count], names)
            return [] if new is None else [(where, new)]
        return []
    except (KeyError, ValueError, struct.error):
        if _mentions(tiff, names):
            raise StripError("the EXIF block is damaged and holds a name to remove") from None
        return []


def _patch(data: bytes, spans: List[Tuple[int, bytes]], base: int = 0) -> bytes:
    out = bytearray(data)
    for off, new in spans:
        out[base + off:base + off + len(new)] = new
    return bytes(out)


# ------------------------------------------------ IPTC keywords (old-style IIM, in Photoshop resources)

_PS_ID = b"Photoshop 3.0\x00"
_RES_IPTC = 0x0404  # the Photoshop image resource that holds the IIM records
MAX_IIM = MAX_HEADER
Span = Tuple[int, int]  # (offset, length) of text to blank


def _person_keyword(raw: bytes, names: Set[str]) -> bool:
    try:
        text = raw.decode("utf-8")
    except UnicodeDecodeError:
        text = raw.decode("cp1252", "replace")
    text = text.strip(" \x00")
    return bool(text) and _person_tag(text, names)


def _iim_spans(iim: bytes, base: int, names: Set[str]) -> List[Span]:
    """Where the keywords (record 2, dataset 25) that are people sit in ``iim``, as offsets from ``base``."""
    spans: List[Span] = []
    pos, n = 0, len(iim)
    while pos < n:
        if iim[pos] != 0x1C:
            if not iim[pos:].strip(b"\x00"):
                break  # padding at the end
            raise StripError("the IPTC block is damaged")
        if pos + 5 > n:
            raise StripError("the IPTC block is cut short")
        rec, ds = iim[pos + 1], iim[pos + 2]
        length = struct.unpack(">H", iim[pos + 3:pos + 5])[0]
        pos += 5
        if length & 0x8000:  # the length itself is longer than 2 bytes
            k = length & 0x7FFF
            if k > 4 or pos + k > n:
                raise StripError("the IPTC block is damaged")
            length = int.from_bytes(iim[pos:pos + k], "big")
            pos += k
        if pos + length > n:
            raise StripError("the IPTC block is cut short")
        if rec == 2 and ds == 25 and _person_keyword(iim[pos:pos + length], names):
            spans.append((base + pos, length))
        pos += length
    return spans


def _resource_spans(f: IO[bytes], start: int, length: int, names: Set[str], base: int = 0) -> List[Span]:
    """Walk the 8BIM resources in ``f[start:start+length]``; the people keywords in the IPTC one.

    Only the IPTC resource is read; the others (thumbnails, layers) are stepped over. Offsets are
    ``base`` plus the position in ``f``.
    """
    spans: List[Span] = []
    pos, end = start, start + length
    while pos + 12 <= end:
        f.seek(pos)
        head = f.read(7)
        if len(head) < 7 or head[:4] != b"8BIM":
            break  # not (or no longer) a resource list: trailing bytes
        rid, name_len = struct.unpack(">HB", head[4:7])
        at = pos + 7 + name_len + ((1 + name_len) & 1)
        f.seek(at)
        raw = f.read(4)
        if len(raw) < 4:
            raise StripError("the Photoshop block is cut short")
        size = struct.unpack(">I", raw)[0]
        at += 4
        if at + size > end:
            raise StripError("the Photoshop block is cut short")
        if rid == _RES_IPTC:
            if size > MAX_IIM:
                raise StripError("the IPTC block is too large")
            f.seek(at)
            spans += _iim_spans(f.read(size), base + at, names)
        pos = at + size + (size & 1)
    return spans


def _blank(data: bytes, spans: List[Span]) -> bytes:
    out = bytearray(data)
    for off, ln in spans:
        out[off:off + ln] = b" " * ln
    return bytes(out)


def _segment(marker: int, data: bytes) -> bytes:
    return b"\xff" + bytes([marker]) + struct.pack(">H", len(data) + 2) + data


def _plan(f: IO[bytes], extra: Set[str]) -> Optional[Tuple[bytes, int]]:
    """Read the header; return (new header, offset of the image data) or None if nothing changes."""
    f.seek(0)
    if f.read(2) != b"\xff\xd8":
        return None
    out = [b"\xff\xd8"]
    held = 2
    changed = False
    pos = 2
    names: Set[str] = set(extra)
    photoshop: List[Tuple[int, int, bytes]] = []  # (place in out, marker, data): done once the names are known
    exif: List[Tuple[int, int, bytes]] = []  # the same, for EXIF
    while True:
        f.seek(pos)
        b = f.read(2)
        if len(b) < 2 or b[0] != 0xFF:
            raise StripError("the JPEG header is cut short or damaged")
        marker = b[1]
        if marker == 0xFF:  # fill byte before a marker
            pos += 1
            continue
        if marker in (0xD9, 0xDA):  # end of image, or start of image data
            break
        if marker == 0x01 or 0xD0 <= marker <= 0xD8:  # markers without a length
            out.append(b)
            pos += 2
            continue
        raw = f.read(2)
        if len(raw) < 2:
            raise StripError("the JPEG header is cut short")
        length = struct.unpack(">H", raw)[0]
        if length < 2:
            raise StripError("a JPEG segment has an impossible length")
        data = f.read(length - 2)
        if len(data) < length - 2:
            raise StripError("the JPEG header is cut short")
        pos += 2 + length
        if marker == 0xE1 and data.startswith(XMP_EXT_ID):
            changed = True
            continue
        if marker == 0xE1 and data.startswith(XMP_ID):
            packet = data[len(XMP_ID):]
            try:
                cleaned = clean_xmp(packet, names)
            except XmpUnsafe:
                changed = True
                continue
            if cleaned is not packet:
                data = XMP_ID + cleaned
                changed = True
        if marker == 0xED and data.startswith(_PS_ID):
            photoshop.append((len(out), marker, data))
        if marker == 0xE1 and data.startswith(_EXIF_ID):
            exif.append((len(out), marker, data))
        seg = _segment(marker, data)
        held += len(seg)
        if held > MAX_HEADER:
            raise StripError("the JPEG header is too large")
        out.append(seg)
    for place, marker, data in photoshop:
        spans = _resource_spans(io.BytesIO(data), len(_PS_ID), len(data) - len(_PS_ID), names)
        if spans:
            out[place] = _segment(marker, _blank(data, spans))
            changed = True
    for place, marker, data in exif:
        patches = _exif_spans(data[len(_EXIF_ID):], names)
        if patches:
            out[place] = _segment(marker, _patch(data, patches, len(_EXIF_ID)))
            changed = True
    if not changed:
        return None
    return b"".join(out), pos


# ---------------------------------------------------------------- PNG and TIFF (same-size patches)

PNG_SIG = b"\x89PNG\r\n\x1a\n"
_PNG_XMP_KEYWORD = b"XML:com.adobe.xmp"
_PNG_NEUTRAL = b"prVt"  # a private, ancillary, safe-to-copy chunk type that every decoder ignores
_TIFF_MAGIC = (b"II*\x00", b"MM\x00*", b"II+\x00", b"MM\x00+")
_XMP_END = b'<?xpacket end="w"?>'
_BLANK_XMP = (b'<?xpacket begin="\xef\xbb\xbf" id="W5M0MpCehiHzreSzNTczkc9d"?>\n'
              b'<x:xmpmeta xmlns:x="adobe:ns:meta/"/>\n' + _XMP_END)
MAX_IFD_BYTES = 16 * 1024 * 1024
MAX_IFDS = 256

Patch = Tuple[int, bytes]  # (offset in the file, the bytes that replace the same number of bytes)


def _fit(packet: bytes, length: int) -> bytes:
    """``packet`` padded with spaces (before its end marker) to exactly ``length`` bytes."""
    if len(packet) > length:
        packet = _BLANK_XMP
    if len(packet) > length:
        return b" " * length
    pad = b" " * (length - len(packet))
    if packet.endswith(_XMP_END):
        return packet[:-len(_XMP_END)] + pad + _XMP_END
    return packet + pad


def _clean_fixed(packet: bytes, names: Optional[Set[str]] = None) -> Optional[bytes]:
    """None if the packet has no people data, else a replacement of exactly the same length."""
    try:
        cleaned = clean_xmp(packet, names)
    except XmpUnsafe:
        cleaned = _BLANK_XMP
    if cleaned is packet:
        return None
    return _fit(cleaned, len(packet))


def _png_chunk_patch(f: IO[bytes], pos: int, length: int, ctype: bytes, names: Set[str]) -> Optional[Patch]:
    if length > MAX_HEADER:
        raise StripError("the PNG's XMP is too large")
    f.seek(pos + 8)
    data = f.read(length)
    if len(data) < length:
        raise StripError("the PNG is cut short")
    k = data.find(b"\x00")
    new_type, new_data = ctype, None
    if ctype == b"tEXt" and k >= 0:
        fixed = _clean_fixed(data[k + 1:], names)
        new_data = None if fixed is None else data[:k + 1] + fixed
    elif ctype == b"iTXt" and k >= 0 and k + 2 < len(data):
        i1 = data.find(b"\x00", k + 3)  # end of the language tag
        i2 = data.find(b"\x00", i1 + 1) if i1 >= 0 else -1  # end of the translated keyword
        if i2 < 0:
            new_type, new_data = _PNG_NEUTRAL, b"\x00" * length
        elif data[k + 1] == 0:
            fixed = _clean_fixed(data[i2 + 1:], names)
            new_data = None if fixed is None else data[:i2 + 1] + fixed
        else:  # compressed: can't be cleaned in place, so it becomes an empty uncompressed packet
            new_data = data[:k + 1] + b"\x00" + data[k + 2:i2 + 1] + _fit(_BLANK_XMP, length - i2 - 1)
    else:  # zTXt (always compressed) or a chunk that doesn't parse
        new_type, new_data = _PNG_NEUTRAL, b"\x00" * length
    if new_data is None:
        return None
    body = new_type + new_data
    return pos + 4, body + struct.pack(">I", zlib.crc32(body) & 0xFFFFFFFF)


def _plan_png(f: IO[bytes], total: int, extra: Set[str]) -> List[Patch]:
    patches: List[Patch] = []
    names: Set[str] = set(extra)
    exif: List[Tuple[int, int]] = []  # (chunk position, length): done once the XMP's names are known
    pos = len(PNG_SIG)
    while pos < total:
        f.seek(pos)
        head = f.read(8)
        if len(head) < 8:
            raise StripError("the PNG is cut short or damaged")
        length, ctype = struct.unpack(">I4s", head)
        end = pos + 12 + length
        if end > total:
            raise StripError("the PNG is cut short or damaged")
        if ctype in (b"iTXt", b"tEXt", b"zTXt"):
            first = f.read(min(length, 64))
            if first.split(b"\x00", 1)[0] == _PNG_XMP_KEYWORD and b"\x00" in first:
                patch = _png_chunk_patch(f, pos, length, ctype, names)
                if patch is not None:
                    patches.append(patch)
        if ctype == b"eXIf":
            if length > MAX_HEADER:
                raise StripError("the PNG's EXIF is too large")
            exif.append((pos, length))
        if ctype == b"IEND":
            break
        pos = end
    for pos, length in exif:
        f.seek(pos + 8)
        data = f.read(length)
        skip = len(_EXIF_ID) if data.startswith(_EXIF_ID) else 0  # some programs keep JPEG's prefix in a PNG
        spans = _exif_spans(data[skip:], names)
        if spans:
            body = b"eXIf" + _patch(data, spans, skip)
            patches.append((pos + 4, body + struct.pack(">I", zlib.crc32(body) & 0xFFFFFFFF)))
    return patches


def _plan_tiff(f: IO[bytes], total: int, extra: Set[str]) -> List[Patch]:
    f.seek(0)
    head = f.read(16)
    e = "<" if head[:2] == b"II" else ">"
    big = head[2:4] in (b"+\x00", b"\x00+")
    if len(head) < (16 if big else 8):
        raise StripError("the TIFF header is cut short")
    off_fmt = e + ("Q" if big else "I")
    off = struct.unpack(off_fmt, head[8:16] if big else head[4:8])[0]
    count_size, entry_size = (8, 20) if big else (2, 12)
    inline = 8 if big else 4
    patches: List[Patch] = []
    seen: Set[int] = set()
    held = 0
    names: Set[str] = set(extra)
    xp: List[Tuple[int, int]] = []  # (offset, bytes) of XPKeywords values
    iptc: List[Tuple[int, int, int]] = []  # (tag, offset, bytes): looked at once the names are known
    while off and off not in seen and len(seen) < MAX_IFDS:
        seen.add(off)
        if off + count_size > total:
            raise StripError("the TIFF is cut short or damaged")
        f.seek(off)
        n = struct.unpack(e + ("Q" if big else "H"), f.read(count_size))[0]
        size = n * entry_size
        if size > MAX_IFD_BYTES or off + count_size + size + inline > total:
            raise StripError("the TIFF is cut short or damaged")
        table = f.read(size)
        nxt = struct.unpack(off_fmt, f.read(inline))[0]
        for i in range(n):
            entry = table[i * entry_size:(i + 1) * entry_size]
            tag, typ = struct.unpack(e + "HH", entry[:4])
            if tag in (33723, 34377) and typ in (1, 4, 7):  # IPTC records; Photoshop resources
                count = struct.unpack(off_fmt, entry[4:4 + inline])[0] * (4 if typ == 4 else 1)
                voff = struct.unpack(off_fmt, entry[4 + inline:4 + 2 * inline])[0]
                if count > inline:
                    if voff + count > total:
                        raise StripError("the TIFF is cut short or damaged")
                    iptc.append((tag, voff, count))
                continue
            if tag == _XP_KEYWORDS and typ in (1, 2, 7):
                count = struct.unpack(off_fmt, entry[4:4 + inline])[0]
                voff = (off + count_size + i * entry_size + 4 + inline if count <= inline
                        else struct.unpack(off_fmt, entry[4 + inline:4 + 2 * inline])[0])
                if count > MAX_HEADER or voff + count > total:
                    raise StripError("the TIFF is cut short or damaged")
                xp.append((voff, count))
                continue
            if tag != 700 or typ not in (1, 2, 6, 7):  # XMP is stored as bytes
                continue
            count = struct.unpack(off_fmt, entry[4:4 + inline])[0]
            if count <= inline:
                continue  # stored inside the entry: too small to hold anything
            voff = struct.unpack(off_fmt, entry[4 + inline:4 + 2 * inline])[0]
            if voff + count > total:
                raise StripError("the TIFF is cut short or damaged")
            held += count
            if count > MAX_HEADER or held > MAX_HEADER:
                raise StripError("the TIFF's XMP is too large")
            f.seek(voff)
            fixed = _clean_fixed(f.read(count), names)
            if fixed is not None:
                patches.append((voff, fixed))
        off = nxt
    for tag, voff, count in iptc:
        if tag == 34377:
            spans = _resource_spans(f, voff, count, names)
        else:
            if count > MAX_IIM:
                raise StripError("the IPTC block is too large")
            f.seek(voff)
            spans = _iim_spans(f.read(count), voff, names)
        for at, ln in spans:
            patches.append((at, b" " * ln))
    for voff, count in xp:
        f.seek(voff)
        new = _xp_value(f.read(count), names)
        if new is not None:
            patches.append((voff, new))
    return sorted(set(patches))


class UploadFile:
    """What gets uploaded: a cleaned header followed by the file from ``offset``, or the plain file.

    ``size`` is the exact number of bytes ``read`` will give. ``changed`` says
    whether people data was removed. Use it as a context manager or call ``close``.

    With ``sha1``, the original's bytes are fingerprinted as they are read (``hasher`` already holds those
    before the current position). If they don't match, ``read`` raises :class:`ContentChanged` instead of
    giving the last piece, so the receiver never gets a complete file.
    """

    def __init__(self, f: IO[bytes], size: int, head: bytes = b"", changed: bool = False,
                 patches: Optional[List[Patch]] = None, sha1: Optional[bytes] = None, hasher=None):
        self._f = f
        self._sha1 = sha1
        self._hasher = hasher if hasher is not None else hashlib.sha1()
        self._given = 0
        self.size = size
        self.changed = changed
        self._head = head
        self._at = 0
        self._patches = patches or []

    def _patched(self, start: int, data: bytes) -> bytes:
        """``data`` read from file offset ``start`` with the same-size patches laid over it."""
        out = bytearray(data)
        for off, new in self._patches:
            lo, hi = max(off, start), min(off + len(new), start + len(data))
            if lo < hi:
                out[lo - start:hi - start] = new[lo - off:hi - off]
        return bytes(out)

    def read(self, n: int = -1) -> bytes:
        if n is None or n < 0:
            n = self.size
        out = b""
        if self._at < len(self._head):
            out = self._head[self._at:self._at + n]
            self._at += len(out)
            n -= len(out)
        if n > 0:
            start = self._f.tell()
            chunk = self._f.read(n)
            if self._sha1 is not None:
                self._hasher.update(chunk)
            out += self._patched(start, chunk) if self._patches and chunk else chunk
        self._given += len(out)
        if self._sha1 is not None and self._given >= self.size and self._hasher.digest() != self._sha1:
            raise ContentChanged("the file's content is not what was fingerprinted")
        return out

    def close(self) -> None:
        self._f.close()

    def __enter__(self) -> "UploadFile":
        return self

    def __exit__(self, *exc) -> None:
        self.close()


def strip_jpeg(data: bytes, names: Iterable[str] = ()) -> bytes:
    """A JPEG held in memory (a converted HEIC) without people data."""
    f = io.BytesIO(data)
    plan = _plan(f, set(names))
    return data if plan is None else plan[0] + data[plan[1]:]


def open_for_upload(path: "os.PathLike[str] | str", remove_people: bool = True,
                    names: Iterable[str] = (), sha1: Optional[bytes] = None) -> UploadFile:
    """Open a file for uploading, with people tags removed from a JPEG, PNG or TIFF when asked.

    ``names`` are the user's names to remove, already normalized. The file is only read. Raises ``StripError`` for a file of those types whose structure can't be read.
    With ``sha1`` (the original's fingerprint), the last piece is only given if the bytes read match it. Raises
    ``ContentChanged`` at once for a file that is empty now, or whose header reads differently a second time.
    """
    def twice(plan):
        """What to change is worked out from its own read of the file, which the fingerprint doesn't cover."""
        first = plan()
        if sha1 is not None and plan() != first:
            raise ContentChanged("the file changed while its header was read")
        return first

    f = open(os.fspath(path), "rb")
    try:
        total = os.fstat(f.fileno()).st_size
        if sha1 is not None and total == 0:  # nothing would be read, so nothing would be checked
            raise ContentChanged("the file is empty now")
        magic = f.read(8) if remove_people else b""
        if magic[:4] in _TIFF_MAGIC or magic == PNG_SIG:
            patches = twice(lambda: (_plan_png if magic == PNG_SIG else _plan_tiff)(f, total, set(names)))
            f.seek(0)
            return UploadFile(f, total, changed=bool(patches), patches=patches, sha1=sha1)
        plan = twice(lambda: _plan(f, set(names))) if remove_people else None
        if plan is None:
            f.seek(0)
            return UploadFile(f, total, sha1=sha1)
        head, offset = plan
        hasher = hashlib.sha1()
        if sha1 is not None:  # the original's header isn't sent as it is, but it is part of the fingerprint
            f.seek(0)
            left = offset
            while left > 0:
                piece = f.read(min(left, 1 << 20))
                if not piece:
                    break
                hasher.update(piece)
                left -= len(piece)
        f.seek(offset)
        return UploadFile(f, len(head) + total - offset, head, True, sha1=sha1, hasher=hasher)
    except BaseException:
        f.close()
        raise
