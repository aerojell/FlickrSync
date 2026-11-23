"""Removes people tags from the copy of a JPEG that is uploaded.

Face regions and person names live in the XMP block of a JPEG header
(``mwg-rs:Regions``, ``MP:RegionInfo``, ``Iptc4xmpExt:PersonInImage``,
``apple-fi:Faces`` and ``People|...`` keyword branches). This module reads
only the header segments (everything before the image data), cleans the XMP
in memory and gives back a file-like object that sends the cleaned header and
then streams the rest of the file unchanged from disk. The original file is
opened read-only and never changed.

Rules:
- Only JPEG files (by their first bytes) are touched; anything else is sent as it is.
- If the XMP can't be parsed safely (bad XML, a DOCTYPE or entity, an unusual
  encoding, too big once rewritten), the whole XMP block is dropped. EXIF and
  every other segment are kept.
- Extended XMP segments can't be cleaned across pieces, so they're always dropped.
- If the XMP holds no people data, its bytes are left exactly as they were.
- If the header itself can't be read (cut short or not a segment), it raises
  ``StripError``: with no way to tell whether people data is in it, the file
  isn't sent.
- Not covered: IPTC keywords in a Photoshop (APP13) segment, and data stored
  after the end of the image.
"""

from __future__ import annotations

import os
import struct
import xml.etree.ElementTree as ET
from typing import IO, Optional, Set, Tuple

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


class XmpUnsafe(Exception):
    """An XMP block can't be cleaned safely; the caller drops it."""


def _ns(tag: str) -> str:
    return tag[1:tag.index("}")] if tag.startswith("{") else ""


def _is_people(tag: str) -> bool:
    return _ns(tag) in _REMOVE_NS or tag in _REMOVE_TAGS


def _is_branch(text: str) -> bool:
    t = text.strip().casefold()
    return t == "people" or t.startswith(_PEOPLE_BRANCH)


def _leaf_names(text: str) -> Set[str]:
    """The names under a ``People|A|B`` branch."""
    parts = [p.strip() for p in text.replace("/", "|").replace(">", "|").split("|")]
    return {p.casefold() for p in parts[1:] if p}


def _collect(elem, names: Set[str]) -> None:
    """Person names found in the tree, so a plain keyword copy of them can go too."""
    for e in elem.iter():
        if e.tag in (_REGION_NAME, _REGION_NAME_MP) and e.text and e.text.strip():
            names.add(e.text.strip().casefold())
        if e.tag in _KEYWORD_TAGS:
            for li in e.iter("{%s}li" % _NS_RDF):
                if li.text and _is_branch(li.text):
                    names |= _leaf_names(li.text)
        for key in e.attrib:
            if key in (_REGION_NAME, _REGION_NAME_MP) and e.attrib[key].strip():
                names.add(e.attrib[key].strip().casefold())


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
                    if li.tag == "{%s}li" % _NS_RDF and li.text and (
                            _is_branch(li.text) or li.text.strip().casefold() in names):
                        holder.remove(li)
                        removed += 1
            removed += _scrub(child, names)
        else:
            removed += _scrub(child, names)
    return removed


def clean_xmp(packet: bytes) -> bytes:
    """Return the XMP packet without people data (the same bytes if there was none).

    Raises ``XmpUnsafe`` when it can't be parsed safely.
    """
    low = packet[:65536].lower()
    if b"<!doctype" in low or b"<!entity" in low or b"<!doctype" in packet.lower():
        raise XmpUnsafe("DOCTYPE or entity in XMP")
    try:
        root = ET.fromstring(packet)
    except (ET.ParseError, ValueError, LookupError) as exc:
        raise XmpUnsafe(str(exc)) from None
    names: Set[str] = set()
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


def _segment(marker: int, data: bytes) -> bytes:
    return b"\xff" + bytes([marker]) + struct.pack(">H", len(data) + 2) + data


def _plan(f: IO[bytes]) -> Optional[Tuple[bytes, int]]:
    """Read the header; return (new header, offset of the image data) or None if nothing changes."""
    f.seek(0)
    if f.read(2) != b"\xff\xd8":
        return None
    out = [b"\xff\xd8"]
    held = 2
    changed = False
    pos = 2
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
                cleaned = clean_xmp(packet)
            except XmpUnsafe:
                changed = True
                continue
            if cleaned is not packet:
                data = XMP_ID + cleaned
                changed = True
        seg = _segment(marker, data)
        held += len(seg)
        if held > MAX_HEADER:
            raise StripError("the JPEG header is too large")
        out.append(seg)
    if not changed:
        return None
    return b"".join(out), pos


class UploadFile:
    """What gets uploaded: a cleaned header followed by the file from ``offset``, or the plain file.

    ``size`` is the exact number of bytes ``read`` will give. ``changed`` says
    whether people data was removed. Use it as a context manager or call ``close``.
    """

    def __init__(self, f: IO[bytes], size: int, head: bytes = b"", changed: bool = False):
        self._f = f
        self.size = size
        self.changed = changed
        self._head = head
        self._at = 0

    def read(self, n: int = -1) -> bytes:
        if n is None or n < 0:
            n = self.size
        out = b""
        if self._at < len(self._head):
            out = self._head[self._at:self._at + n]
            self._at += len(out)
            n -= len(out)
        if n > 0:
            out += self._f.read(n)
        return out

    def close(self) -> None:
        self._f.close()

    def __enter__(self) -> "UploadFile":
        return self

    def __exit__(self, *exc) -> None:
        self.close()


def open_for_upload(path: "os.PathLike[str] | str", remove_people: bool = True) -> UploadFile:
    """Open a file for uploading, with people tags removed from a JPEG when asked.

    The file is only read. Raises ``StripError`` for a JPEG whose header can't be read.
    """
    f = open(os.fspath(path), "rb")
    try:
        total = os.fstat(f.fileno()).st_size
        plan = _plan(f) if remove_people else None
        if plan is None:
            f.seek(0)
            return UploadFile(f, total)
        head, offset = plan
        f.seek(offset)
        return UploadFile(f, len(head) + total - offset, head, True)
    except BaseException:
        f.close()
        raise
