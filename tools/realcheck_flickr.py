r"""The Flickr half of ``realcheck.py``: did people data really stay off a TEST account? (decision #207)

``samples`` writes small photos holding made-up people data. A second copy of FlickrSync, with its own data folder and
connected to the test account, uploads them. ``flickr`` then reads back what arrived. This module uploads nothing: it
asks Flickr who is logged in, reads the photo list (both through the app's allowlisted client) and downloads originals
from Flickr's image servers. It writes only the report.
"""
from __future__ import annotations

import argparse
import hashlib
import os
import re
import struct
import sys
import time
import zlib
from pathlib import Path

from cedarwoodcommon import files
from flickrsync import catalog, config, flickr, scanner, strip

NAME = "Zzyzx Realcheck"  # the made-up person in the samples
KEEP = "keepme-realcheck"  # an ordinary keyword that must survive
#: Left in a downloaded original, any of these is people data, whoever the person is.
MARKERS = (b"mwg-rs:Regions", b"MP:RegionInfo", b"MPReg:PersonDisplayName", b"PersonInImage>", b"apple-fi:Faces",
           b"People|")
MAX_PAGES = 4  # 2,000 items: more than that is not a test account
MAX_ORIGINAL = 64 << 20
RDF = "http://www.w3.org/1999/02/22-rdf-syntax-ns#"


# ----------------------------------------------------------------------------------------------------- samples


def _xmp(kind: str) -> bytes:
    keywords = "".join(f"<rdf:li>{k}</rdf:li>" for k in (f"People|{NAME}", NAME, f"{KEEP}-{kind}"))
    return (
        '<?xpacket begin="﻿" id="W5M0MpCehiHzreSzNTczkc9d"?>\n'
        f'<x:xmpmeta xmlns:x="adobe:ns:meta/"><rdf:RDF xmlns:rdf="{RDF}"><rdf:Description rdf:about="" '
        'xmlns:dc="http://purl.org/dc/elements/1.1/" '
        'xmlns:mwg-rs="http://www.metadataworkinggroup.com/schemas/regions/" '
        'xmlns:stArea="http://ns.adobe.com/xmp/sType/Area#" '
        'xmlns:Iptc4xmpExt="http://iptc.org/std/Iptc4xmpExt/2008-02-29/" '
        'xmlns:MP="http://ns.microsoft.com/photo/1.2/" '
        'xmlns:MPRI="http://ns.microsoft.com/photo/1.2/t/RegionInfo#" '
        'xmlns:MPReg="http://ns.microsoft.com/photo/1.2/t/Region#">'
        f'<dc:subject><rdf:Bag>{keywords}</rdf:Bag></dc:subject>'
        '<mwg-rs:Regions rdf:parseType="Resource"><mwg-rs:RegionList><rdf:Bag><rdf:li rdf:parseType="Resource">'
        f'<mwg-rs:Name>{NAME}</mwg-rs:Name><mwg-rs:Type>Face</mwg-rs:Type>'
        '<mwg-rs:Area stArea:x="0.5" stArea:y="0.5" stArea:w="0.4" stArea:h="0.4" stArea:unit="normalized"/>'
        '</rdf:li></rdf:Bag></mwg-rs:RegionList></mwg-rs:Regions>'
        '<MP:RegionInfo rdf:parseType="Resource"><MPRI:Regions><rdf:Bag><rdf:li rdf:parseType="Resource">'
        f'<MPReg:PersonDisplayName>{NAME}</MPReg:PersonDisplayName><MPReg:Rectangle>0.3, 0.3, 0.4, 0.4'
        '</MPReg:Rectangle></rdf:li></rdf:Bag></MPRI:Regions></MP:RegionInfo>'
        f'<Iptc4xmpExt:PersonInImage><rdf:Bag><rdf:li>{NAME}</rdf:li></rdf:Bag></Iptc4xmpExt:PersonInImage>'
        '</rdf:Description></rdf:RDF></x:xmpmeta>\n<?xpacket end="w"?>').encode("utf-8")


def _iptc(kind: str) -> bytes:
    """Old-style IPTC keywords: a person branch, the person's plain name and an ordinary word."""
    return b"".join(b"\x1c\x02\x19" + struct.pack(">H", len(k)) + k
                    for k in (f"People|{NAME}".encode(), NAME.encode(), f"{KEEP}-{kind}".encode()))


def _segment(marker: int, data: bytes) -> bytes:
    return b"\xff" + bytes([marker]) + struct.pack(">H", len(data) + 2) + data


def _jpeg(width: int, height: int, level: int) -> bytes:
    """A real, plain grey baseline JPEG (``level`` -100 to 100, darker to lighter) with the people data."""
    category = abs(level).bit_length()
    amplitude = level if level >= 0 else level + (1 << category) - 1
    blocks = ((width + 7) // 8) * ((height + 7) // 8)
    # Huffman codes: DC "0" = no change, "10" = the level; AC "0" = end of block.
    bits = "10" + format(amplitude, f"0{category}b") + "0" + "00" * (blocks - 1)
    bits += "1" * (-len(bits) % 8)
    scan = bytes(int(bits[i:i + 8], 2) for i in range(0, len(bits), 8)).replace(b"\xff", b"\xff\x00")
    text = b"2020:01:02 03:04:05\x00"
    exif = (b"II*\x00" + struct.pack("<I", 8) + struct.pack("<HHHII", 1, 0x8769, 4, 1, 26) + b"\x00" * 4
            + struct.pack("<HHHII", 1, 0x9003, 2, len(text), 44) + b"\x00" * 4 + text)
    iim = _iptc("jpeg")
    resource = b"8BIM" + struct.pack(">H", 0x0404) + b"\x00\x00" + struct.pack(">I", len(iim)) + iim
    resource += b"\x00" * (len(iim) & 1)
    dc_table = b"\x00" + bytes([1, 1] + [0] * 14) + bytes([0, category])
    ac_table = b"\x10" + bytes([1] + [0] * 15) + b"\x00"
    return (b"\xff\xd8"
            + _segment(0xE1, b"Exif\x00\x00" + exif)
            + _segment(0xE1, strip.XMP_ID + _xmp("jpeg"))
            + _segment(0xED, b"Photoshop 3.0\x00" + resource)
            + _segment(0xDB, b"\x00" + b"\x08" * 64)
            + _segment(0xC0, struct.pack(">BHHB", 8, height, width, 1) + b"\x01\x11\x00")
            + _segment(0xC4, dc_table) + _segment(0xC4, ac_table)
            + _segment(0xDA, b"\x01\x01\x00\x00\x3f\x00")
            + scan + b"\xff\xd9")


def _png(width: int, height: int, level: int) -> bytes:
    def chunk(kind: bytes, data: bytes) -> bytes:
        return struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data) & 0xFFFFFFFF)
    rows = (b"\x00" + bytes([level]) * width) * height
    return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", width, height, 8, 0, 0, 0, 0))
            + chunk(b"iTXt", b"XML:com.adobe.xmp\x00\x00\x00\x00\x00" + _xmp("png"))
            + chunk(b"IDAT", zlib.compress(rows)) + chunk(b"IEND", b""))


def _tiff(width: int, height: int, level: int) -> bytes:
    pixels = bytes([level]) * (width * height)
    xmp, iim = _xmp("tiff"), _iptc("tiff")
    iim += b"\x00" * (-len(iim) % 4)
    entries = 11
    data_at = 8 + 2 + entries * 12 + 4
    xmp_at, iim_at = data_at + len(pixels), data_at + len(pixels) + len(xmp)
    table = [(256, 3, 1, width), (257, 3, 1, height), (258, 3, 1, 8), (259, 3, 1, 1), (262, 3, 1, 1),
             (273, 4, 1, data_at), (277, 3, 1, 1), (278, 3, 1, height), (279, 4, 1, len(pixels)),
             (700, 1, len(xmp), xmp_at), (33723, 4, len(iim) // 4, iim_at)]
    return (b"II*\x00" + struct.pack("<I", 8) + struct.pack("<H", entries)
            + b"".join(struct.pack("<HHII", *row) for row in table) + b"\x00" * 4 + pixels + xmp + iim)


def cmd_samples(args: argparse.Namespace) -> int:
    folder = Path(args.folder)
    if folder.exists() and (not folder.is_dir() or any(folder.iterdir())):
        sys.exit(f"{folder} is not an empty folder; give a new one")
    folder.mkdir(parents=True, exist_ok=True)
    # A fresh size each time: files that have been uploaded once would be skipped by the next run.
    extra = int(time.time()) % 97 * 8
    for name, data in (("people-jpeg.jpg", _jpeg(320 + extra, 240, 60)), ("people-png.png", _png(264 + extra, 200, 90)),
                       ("people-tiff.tif", _tiff(232 + extra, 184, 160))):
        (folder / name).write_bytes(data)
        print(f"wrote {folder / name}")
    print(f"Each names the made-up person {NAME!r} and keeps one ordinary keyword, {KEEP}-<type>.\n"
          "You can also copy in a few harmless photos you tagged with a made-up name (pass it to 'flickr' with --name), "
          "and a short video.")
    return 0


# ------------------------------------------------------------------------------------------------------ flickr


def _test_data_folder(given) -> Path:
    text = given or os.environ.get(config.DATA_ENV)
    if not text:
        sys.exit(f"give --data <the test copy's data folder> (or set {config.DATA_ENV})")
    folder = Path(text).expanduser().resolve()
    usual = config.data_dir(env={k: v for k, v in os.environ.items() if k != config.DATA_ENV}).resolve()
    if config.is_within(folder, usual) or config.is_within(usual, folder):
        sys.exit(f"{folder} is where your real FlickrSync keeps its data. Use the test copy's data folder.")
    return folder


def _computer_name(data: Path) -> str:
    obj, _ = files.read_json(data / config.SETTINGS_FILE)
    local = (obj or {}).get(config.LOCAL)
    return (local or {}).get("computer_name") or config.default_computer_name()


def _letters(text: str) -> str:
    """As Flickr stores a tag: lower case, no spaces or punctuation."""
    return re.sub(r"[\W_]+", "", text.casefold())


def _holds(data: bytes, names) -> list:
    """What of the people data is in these bytes."""
    low = data.lower()
    found = [n for n in names if any(n.encode(enc).lower() in low for enc in ("utf-8", "utf-16-le", "utf-16-be"))]
    return found + [m.decode() for m in MARKERS if m.lower() in low]


def _library(client) -> list:
    """Every item in the account, with its tags. One API call a page."""
    items, page, pages = [], 1, 1
    while page <= pages:
        reply = client.call(flickr.GET_PHOTOS, {"user_id": "me", "per_page": flickr.PAGE_SIZE, "page": page,
                                                "extras": flickr.EXTRAS + ",tags"}).get("photos") or {}
        pages = int(reply.get("pages") or 1)
        if pages > MAX_PAGES:
            sys.exit("This account holds more than 2,000 items. That is not a test account; nothing was checked.")
        for raw in reply.get("photo") or []:
            item = flickr.parse_item(raw)
            if item:
                item["tags"] = str(raw.get("tags") or "")
                item["sha1"], item["by"] = catalog.parse_machine_tags(item["machine_tags"])
                items.append(item)
        page += 1
    return items


def _download(client, url: str) -> bytes:
    if not client._image_url_ok(url):
        raise flickr.fc.FlickrClientError("the original's address is not on Flickr's image servers")
    reply = client.pool.request("GET", url, {"User-Agent": "FlickrSync-realcheck"}, max_bytes=MAX_ORIGINAL)
    if reply.status != 200:
        raise flickr.fc.FlickrClientError(f"HTTP {reply.status} fetching the original")
    return reply.body


def _check_file(r, client, path: Path, item: dict, names, computer: str) -> bool:
    """Report one uploaded file. False if people data reached Flickr or the original isn't what was sent."""
    ok = True

    def verdict(passed: bool, text: str) -> None:
        nonlocal ok
        ok = ok and passed
        r.line(f"  {'ok  ' if passed else 'FAIL'} {text}")

    local = path.read_bytes()
    r.line(f"  local file holds people data: {', '.join(_holds(local, names)) or 'NONE (this file proves nothing)'}")
    r.line(f"  Flickr: id {item['id']}, media {item['media']}, taken {item['taken']!r}, tags {item['tags']!r}")
    in_tags = [n for n in names if _letters(n) in _letters(item["tags"])]
    verdict(not in_tags, "no person in its Flickr tags" if not in_tags else f"Flickr tags name {', '.join(in_tags)}")
    r.line(f"       machine tags as returned: {item['machine_tags']!r}")
    r.line(f"       computer name {'kept' if item['by'] == computer else 'CHANGED (a finding)'}: "
           f"sent {computer!r}, read back {item['by']!r}")
    if item["media"] == "video":
        r.line("       a video: it is sent unchanged and its original isn't checked here")
        return ok
    if not item["url_o"]:
        verdict(False, "Flickr gave no address for the original, so it wasn't checked")
        return ok
    got = _download(client, item["url_o"])
    left = _holds(got, names)
    verdict(not left, "no people data in the original on Flickr" if not left else
            f"the original on Flickr holds {', '.join(left)}")
    if path.suffix.lower() in (".heic", ".heif"):
        r.line("       HEIC: sent as a converted JPEG, so the bytes aren't compared")
    else:
        with strip.open_for_upload(path, True) as up:
            sent = b"".join(iter(lambda: up.read(1 << 16), b""))
        if got[:2] != sent[:2]:
            r.line("       Flickr keeps this one in another format (a finding), so the bytes aren't compared")
            return ok
        verdict(got == sent, f"the original is byte for byte what was sent ({len(sent)} bytes)" if got == sent else
                f"the original differs from what was sent: sent {len(sent)} bytes, got {len(got)}")
        kept = KEEP.encode() in sent
        if kept:
            verdict(KEEP.encode() in got, "the ordinary keyword survived")
    size = client.head_size(item["url_o"])
    r.line(f"       size check (HEAD) says {size}, downloaded {len(got)}: {'equal' if size == len(got) else 'DIFFERENT'}")
    return ok


def check(args: argparse.Namespace, r, client=None, sleep=time.sleep, clock=time.time) -> int:
    data = _test_data_folder(args.data)
    folder = Path(args.folder)
    if not folder.is_dir():
        sys.exit(f"{folder} is not a folder")
    try:
        login = config.load_login(data)
    except config.ConfigError as exc:
        sys.exit(str(exc))
    if login is None or not login.connected:
        sys.exit(f"{data} isn't connected to Flickr; connect the test account in that copy's Setup first")
    client = client or flickr.new_client(login)
    uid, user = flickr.test_login(client)
    if uid != args.account:
        sys.exit(f"The test copy is logged in as {uid} ({user}), not {args.account}; nothing was checked.")

    paths = sorted(p for p in folder.rglob("*") if p.is_file()
                   and p.suffix.lower() in scanner.PHOTO_EXTENSIONS | scanner.VIDEO_EXTENSIONS)
    if not paths:
        sys.exit(f"{folder} holds no photos or videos")
    hashes = {p: hashlib.sha1(p.read_bytes()).digest() for p in paths}
    names = [NAME] + list(args.name or [])
    computer = _computer_name(data)

    started = clock()
    seen_at = {}
    while True:
        items = _library(client)
        have = {i["sha1"] for i in items}
        for p, h in hashes.items():
            if h in have:
                seen_at.setdefault(p, clock())
        if len(seen_at) == len(paths) or clock() - started >= args.wait:
            break
        print(f"{len(seen_at)} of {len(paths)} are listed; looking again in 15 s")
        sleep(15)

    r.line(f"account {uid}, computer name {computer!r}, {len(items)} items on the account")
    passed = failed = missing = 0
    for p, h in hashes.items():
        r.head(p.name)
        found = [i for i in items if i["sha1"] == h]
        if not found:
            missing += 1
            r.line("  NOT ON FLICKR (not uploaded yet, or you deleted it and it has left the list)")
            continue
        if len(found) > 1:
            r.line(f"  {len(found)} items carry this file's fingerprint (checking each)")
        if args.wait and found[0]["uploaded"]:
            r.line(f"  listed by {seen_at[p] - found[0]['uploaded']:.0f} s after Flickr's upload time "
                   "(at most: it is only looked at every 15 s)")
        try:
            good = all([_check_file(r, client, p, item, names, computer) for item in found])
        except (flickr.fc.FlickrClientError, strip.StripError, OSError) as exc:
            r.line(f"  FAIL could not be checked: {exc}")
            good = False
        passed, failed = passed + good, failed + (not good)
    r.head("Result")
    r.line(f"{passed} passed, {failed} FAILED, {missing} not on Flickr, of {len(paths)} files")
    r.line("PASS" if passed and not failed and not missing else
           "NOT PASSED" if failed else "INCOMPLETE")
    return 1 if failed or not passed or missing else 0


def add_commands(sub, report_class) -> None:
    s = sub.add_parser("samples", help="write test photos holding made-up people data")
    s.add_argument("--folder", required=True)
    s.set_defaults(fn=cmd_samples)

    def run(args: argparse.Namespace) -> int:
        r = report_class("flickr")
        try:
            code = check(args, r)
        except flickr.fc.FlickrClientError as exc:
            sys.exit(f"Flickr: {exc}")
        r.save()
        return code

    f = sub.add_parser("flickr", help="check what reached the test account")
    f.add_argument("--folder", required=True, help="the folder that was uploaded")
    f.add_argument("--account", required=True, help="the test account's ID, as Setup step 5 shows it")
    f.add_argument("--data", help="the test copy's data folder (default: FLICKRSYNC_DATA)")
    f.add_argument("--name", action="append", help="another made-up name to look for (can repeat)")
    f.add_argument("--wait", type=int, default=0, metavar="SECONDS", help="keep looking this long for new uploads")
    f.set_defaults(fn=run)
