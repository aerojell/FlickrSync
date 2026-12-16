r"""The Flickr half of ``realcheck.py``: did people data really stay off a TEST account? (decision #207)

``samples`` writes small photos holding made-up people data. A second copy of FlickrSync, with its own data folder and
connected to the test account, uploads them. ``flickr`` then reads back what arrived. This module uploads nothing: it
asks Flickr who is logged in, reads the photo list (both through the app's allowlisted client) and downloads originals
from Flickr's image servers. It writes only the report.

``pictures`` scores local photos against their copies on the test account, the way a name-only match is compared
(decision #228). It only reads.

``original`` compares one original the user downloaded by hand with the photo it came from (decision #215). It makes no
request at all, so it also serves a real account.
"""
from __future__ import annotations

import argparse
import hashlib
import http.client
import http.server
import os
import re
import struct
import sys
import threading
import unicodedata
import time
import zlib
from pathlib import Path

from cedarwoodcommon import files
from flickrsync import catalog, config, flickr, matcher, people, pictures, scanner, strip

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


def _computer_id(data: Path) -> str:
    obj, _ = files.read_json(data / config.IDENTITY_FILE)
    cid = (obj or {}).get("computer_id")
    if not config.valid_id(cid):
        sys.exit(f"{data} has no computer ID; start FlickrSync with that data folder once")
    return cid


def _letters(text: str) -> str:
    """As Flickr stores a tag: lower case, no spaces or punctuation."""
    return re.sub(r"[\W_]+", "", text.casefold())


def _holds(data: bytes, names) -> list:
    """What of the people data is in these bytes."""
    low = data.lower()
    found = [n for n in names if any(unicodedata.normalize(form, n).encode(enc).lower() in low
                                     for form in ("NFC", "NFD") for enc in ("utf-8", "utf-16-le", "utf-16-be"))]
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


def _pause(seconds: float) -> None:
    time.sleep(seconds)


def _download(client, url: str) -> bytes:
    """GET an original. On 429 ("too many requests") wait as long as Flickr says (60 s if it doesn't, at most 5
    minutes) and ask again, up to three more times."""
    if not client._image_url_ok(url):
        raise flickr.fc.FlickrClientError("the original's address is not on Flickr's image servers")
    for attempt in range(4):
        reply = client.pool.request("GET", url, {"User-Agent": "FlickrSync-realcheck"}, max_bytes=MAX_ORIGINAL)
        if reply.status == 429 and attempt < 3:
            try:
                wait = min(max(int(reply.headers.get("retry-after", "")), 1), 300)
            except (ValueError, AttributeError):
                wait = 60
            print(f"Flickr's image server says too many requests; waiting {wait} s")
            _pause(wait)
            continue
        if reply.status != 200:
            raise flickr.fc.FlickrClientError(f"HTTP {reply.status} fetching the original")
        return reply.body
    raise AssertionError("unreachable")


def _original(client, item: dict, originals):
    """(the original's bytes, where they came from). Flickr gives some accounts no ``url_o``; then the address is built
    from the item's server, ID, original secret and format. Failing that, a copy the user downloaded by hand."""
    if originals:
        for p in sorted(Path(originals).glob(f"*{item['id']}*")):
            return p.read_bytes(), f"the file you downloaded ({p.name})"
    url = item["url_o"]
    how = "Flickr's original address"
    if not url and item["server"] and item["osecret"] and item["format"]:
        url = f"https://live.staticflickr.com/{item['server']}/{item['id']}_{item['osecret']}_o.{item['format']}"
        how = "an address built from the original's secret"
    if not url:
        raise flickr.fc.FlickrClientError("Flickr gave no address or secret for the original")
    return _download(client, url), how


def _check_file(r, client, path: Path, item: dict, names, computer: str, originals=None) -> bool:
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
    state = "kept" if item["by"] == computer else "CHANGED (a finding)"
    r.line(f"       computer ID {state}: sent {computer!r}, read back {item['by']!r}")
    if item["media"] == "video":
        r.line("       a video: it is sent unchanged and its original isn't checked here")
        return ok
    try:
        got, how = _original(client, item, originals)
    except flickr.fc.FlickrClientError as exc:
        verdict(False, f"the original couldn't be fetched ({exc}); download it by hand from Flickr into a folder "
                       "and run again with --originals <folder>")
        return ok
    r.line(f"       original read from {how}: {len(got)} bytes")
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
    computer = _computer_id(data)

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

    r.line(f"account {uid}, computer ID {computer!r}, {len(items)} items on the account")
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
            good = all([_check_file(r, client, p, item, names, computer, args.originals) for item in found])
        except (flickr.fc.FlickrClientError, strip.StripError, OSError) as exc:
            r.line(f"  FAIL could not be checked: {exc}")
            good = False
        passed, failed = passed + good, failed + (not good)
    r.head("Result")
    r.line(f"{passed} passed, {failed} FAILED, {missing} not on Flickr, of {len(paths)} files")
    r.line("PASS" if passed and not failed and not missing else
           "NOT PASSED" if failed else "INCOMPLETE")
    return 1 if failed or not passed or missing else 0


# -------------------------------------------------------------------------------------------------------- wire

CONTENT_TYPES = {".jpg": "image/jpeg", ".jpeg": "image/jpeg", ".png": "image/png", ".tif": "image/tiff",
                 ".tiff": "image/tiff"}


def parse_multipart(content_type: str, body: bytes) -> dict:
    """The fields of an upload request, by name (the file is ``photo``)."""
    boundary = content_type.split("boundary=", 1)[1].strip().encode()
    fields = {}
    for chunk in body.split(b"--" + boundary):
        if not chunk.startswith(b"\r\n"):
            continue
        head, _, data = chunk[2:].partition(b"\r\n\r\n")
        name = re.search(rb'name="([^"]*)"', head)
        if name:
            fields[name.group(1).decode()] = data[:-2] if data.endswith(b"\r\n") else data
    return fields


class CaptureServer:
    """A web server on this computer that stands in for every Flickr address and keeps what it is sent."""

    def __init__(self):
        self.received = []
        outer = self

        class Handler(http.server.BaseHTTPRequestHandler):
            def do_POST(self):
                body = self.rfile.read(int(self.headers["Content-Length"]))
                outer.received.append(parse_multipart(self.headers["Content-Type"], body))
                reply = b'<?xml version="1.0"?><rsp stat="ok"><photoid>%d</photoid></rsp>' % (1000 + len(outer.received))
                self.send_response(200)
                self.send_header("Content-Length", str(len(reply)))
                self.end_headers()
                self.wfile.write(reply)

            def log_message(self, *args):
                pass

        self.httpd = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.port = self.httpd.server_address[1]
        threading.Thread(target=self.httpd.serve_forever, daemon=True).start()

    def client(self):
        """The app's own client (its allowlist, its upload code) with every address on this computer."""
        base = f"http://127.0.0.1:{self.port}"
        endpoints = flickr.fc.Endpoints(rest=base + "/rest", upload=base + "/upload/", oauth=base + "/oauth/",
                                        image_scheme="http", image_hosts=("127.0.0.1",))
        return flickr.fc.FlickrClient("key", "secret", allowed=flickr.ALLOWED, token="token", token_secret="token-secret",
                                      endpoints=endpoints, user_agent="FlickrSync")

    def close(self) -> None:
        self.httpd.shutdown()
        self.httpd.server_close()


def wire_check(r, paths, names, computer: str = "a1b2c3", remove=()) -> int:
    """Send each file through the app's upload code to a server on this computer and look at the bytes that arrive.
    The ``remove`` names are looked for too, and shown only by number."""
    server = CaptureServer()
    mine = list(remove)  # real names: searched for, never written in the report
    names = list(dict.fromkeys(list(names) + mine))
    remove = {people.normalize(n) for n in mine}
    client = server.client()
    passed = failed = skipped = 0
    try:
        for path in paths:
            r.head(_hide(path.name, mine))
            if path.suffix.lower() not in CONTENT_TYPES:
                skipped += 1
                r.line("  not checked: only JPEG, PNG and TIFF files are stripped (a video is sent as it is; a HEIC is "
                       "converted first)")
                continue
            before = hashlib.sha1(path.read_bytes()).digest()
            local = path.read_bytes()
            ok = True

            def verdict(good: bool, text: str) -> None:
                nonlocal ok
                ok = ok and good
                r.line(f"  {'ok  ' if good else 'FAIL'} {text}")

            r.line(f"  local file holds people data: {_hide(', '.join(_holds(local, names)), mine) or 'NONE (this file proves nothing)'}")
            seen = len(server.received)
            with strip.open_for_upload(path, True, remove) as stream:
                flickr.upload(client, stream, stream.size, path.name,
                              flickr.upload_params(privacy="private", tags=[], sha1_hex=before.hex(), computer_id=computer),
                              content_type=CONTENT_TYPES[path.suffix.lower()])
            got = server.received[seen]
            sent, tags = got["photo"], got["tags"].decode("utf-8")
            left = _holds(sent, names)
            verdict(not left, f"no people data in the {len(sent)} bytes sent" if not left else
                    f"the bytes sent hold {_hide(', '.join(left), mine)}")
            in_tags = [n for n in names if _letters(n) in _letters(tags)]
            verdict(not in_tags, "none in the tags sent" if not in_tags else
                    f"the tags sent name {_hide(', '.join(in_tags), mine)}")
            with strip.open_for_upload(path, True, remove) as stream:
                want = b"".join(iter(lambda: stream.read(1 << 16), b""))
            verdict(sent == want, "the bytes sent are exactly what the stripper produces" if sent == want else
                    f"the bytes sent differ from the stripper's output ({len(sent)} against {len(want)})")
            if KEEP.encode() in local:
                verdict(KEEP.encode() in sent, "the ordinary keyword is still in the file")
            verdict(hashlib.sha1(path.read_bytes()).digest() == before, "the original file is unchanged")
            passed, failed = passed + ok, failed + (not ok)
    finally:
        server.close()
    r.head("Result")
    r.line(f"{passed} passed, {failed} FAILED, {skipped} not checked, of {len(paths)} files")
    r.line("(nothing was sent to Flickr: every address was on this computer)")
    r.line("PASS" if passed and not failed else "NOT PASSED")
    return 1 if failed or not passed else 0


# ---------------------------------------------------------------------------------------------------- original


def _hide(text: str, names) -> str:
    """``text`` with each name replaced by its number, so a report can be pasted elsewhere."""
    for i, name in enumerate(names, 1):
        text = re.sub(re.escape(name), f"name {i}", text, flags=re.IGNORECASE)
    return text


def original_check(r, downloaded: Path, source: Path, names, remove=()) -> int:
    """Is a downloaded original free of people data? ``source`` is the photo on this computer it was uploaded from."""
    ok = True
    names = list(dict.fromkeys(list(names) + list(remove)))  # a listed name is looked for, and hidden, like any other

    def verdict(good: bool, text: str) -> None:
        nonlocal ok
        ok = ok and good
        r.line(f"  {'ok  ' if good else 'FAIL'} {text}")

    got, local = downloaded.read_bytes(), source.read_bytes()
    with strip.open_for_upload(source, True, {people.normalize(n) for n in remove}) as up:
        sent = b"".join(iter(lambda: up.read(1 << 16), b""))
    suffix = source.suffix.lower()
    tiff = suffix in (".tif", ".tiff")  # Flickr itself turns a TIFF into a JPEG
    converted = tiff or suffix not in CONTENT_TYPES  # HEIC: what was sent is a converted JPEG
    held = _holds(local, names)
    proves = bool(held) if converted else sent != local or bool(held)

    r.head(_hide(source.name, names))
    r.line(f"  local file holds people data: {_hide(', '.join(held), names) or ('yes' if proves else 'NONE')}")
    r.line(f"  downloaded file: {len(got)} bytes")
    left = _holds(got, names)
    verdict(not left, "no people data found in the downloaded file" if not left else
            f"the downloaded file holds {_hide(', '.join(left), names)}")
    if converted:
        why = "TIFF: Flickr keeps it as a JPEG" if tiff else "HEIC: sent as a converted JPEG"
        r.line(f"       {why}, so the bytes aren't compared (only the names you gave are looked for)")
    else:
        verdict(got == sent, f"byte for byte what FlickrSync sends for this photo ({len(sent)} bytes)" if got == sent else
                f"differs from what FlickrSync sends: {len(sent)} bytes against {len(got)} (check it is the same photo, "
                "unchanged since the upload, and downloaded as Original)")

    r.head("Result")
    if not ok:
        r.line("NOT PASSED")
    elif not proves:
        r.line("PROVES NOTHING: the local photo holds no people data. Use one with a tagged face or person.")
    else:
        r.line("PASS")
    return 0 if ok and proves else 1


def cmd_original(args: argparse.Namespace, report_class) -> int:
    downloaded, source = Path(args.file), Path(args.source)
    for path in (downloaded, source):
        if not path.is_file():
            sys.exit(f"{path} is not a file")
    kinds = set(CONTENT_TYPES) | {".heic", ".heif"}
    if source.suffix.lower() not in kinds:
        sys.exit("--source must be a JPEG, PNG, TIFF or HEIC photo (a video is sent as it is)")
    r = report_class("original")
    try:
        code = original_check(r, downloaded, source, [NAME] + list(args.name or []), args.remove or [])
    except (strip.StripError, OSError) as exc:
        sys.exit(f"could not be checked: {exc}")
    r.save()
    return code


def pictures_check(args: argparse.Namespace, r, client=None) -> int:
    """Each photo against its own copy on Flickr (should look the same) and against the other photos' copies."""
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
    paths = sorted(p for p in folder.rglob("*") if p.is_file() and p.suffix.lower() in scanner.PHOTO_EXTENSIONS)
    if not paths:
        sys.exit(f"{folder} holds no photos")
    by_hash = {i["sha1"]: i for i in _library(client) if i["sha1"]}
    copies, missing = {}, 0
    for p in paths:
        item = by_hash.get(hashlib.sha1(p.read_bytes()).digest())
        url = item and matcher.original_url(item["server"], item["osecret"], item["id"], item["format"])
        if not url:
            missing += 1
            r.line(f"{p.name}: NOT ON FLICKR, or no address for it")
            continue
        try:
            copies[p] = _download(client, url)
        except (flickr.fc.FlickrClientError, OSError, http.client.HTTPException) as exc:
            missing += 1
            r.line(f"{p.name}: its copy couldn't be fetched ({exc})")
    same, other, not_compared = [], [], 0
    for p in copies:
        score = pictures.comparer(p)
        own = score(copies[p]) if score else None
        if own is None:
            not_compared += 1
            r.line(f"{p.name}: can't be compared (the app would send it to Review)")
            continue
        rest = [s for q, data_ in copies.items() if q != p for s in [score(data_)] if s is not None]
        same.append(own)
        other += rest
        r.line(f"{p.name}: own copy {own:.1f}" + (f", nearest other {min(rest):.1f}" if rest else "")
               + ("" if own < pictures.DIFFERENT_AT else "  FAIL: would be uploaded again"))
    failed = sum(1 for s in same if s >= pictures.DIFFERENT_AT)
    if same:
        r.line(f"own copies: highest {max(same):.1f}; the app calls {pictures.DIFFERENT_AT} or more different")
    if other:
        r.line(f"other photos: lowest {min(other):.1f}")
    r.line(f"{len(same) - failed} passed, {failed} FAILED, {not_compared} can't be compared, {missing} not checked")
    r.save()
    return 1 if failed or not same else 0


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

    def wire(args: argparse.Namespace) -> int:
        folder = Path(args.folder)
        if not folder.is_dir():
            sys.exit(f"{folder} is not a folder")
        paths = sorted(p for p in folder.rglob("*") if p.is_file())
        if not paths:
            sys.exit(f"{folder} holds no files")
        r = report_class("wire")
        code = wire_check(r, paths, [NAME] + list(args.name or []), remove=args.remove or [])
        r.save()
        return code

    w = sub.add_parser("wire", help="check the bytes FlickrSync sends, with no Flickr account (nothing leaves this computer)")
    w.add_argument("--folder", required=True)
    w.add_argument("--name", action="append", help="another made-up name to look for (can repeat)")
    w.add_argument("--remove", action="append", help="a name on your Names to remove list (can repeat)")
    w.set_defaults(fn=wire)

    f = sub.add_parser("flickr", help="check what reached the test account")
    f.add_argument("--folder", required=True, help="the folder that was uploaded")
    f.add_argument("--account", required=True, help="the test account's ID, as Setup step 5 shows it")
    f.add_argument("--data", help="the test copy's data folder (default: FLICKRSYNC_DATA)")
    f.add_argument("--name", action="append", help="another made-up name to look for (can repeat)")
    f.add_argument("--originals", help="a folder of originals downloaded by hand (file names holding the Flickr ID)")
    f.add_argument("--wait", type=int, default=0, metavar="SECONDS", help="keep looking this long for new uploads")
    f.set_defaults(fn=run)

    def compare(args: argparse.Namespace) -> int:
        try:
            return pictures_check(args, report_class("pictures"))
        except flickr.fc.FlickrClientError as exc:
            sys.exit(f"Flickr: {exc}")

    c = sub.add_parser("pictures", help="score photos against their copies on the test account")
    c.add_argument("--folder", required=True, help="photos already uploaded to the test account")
    c.add_argument("--account", required=True, help="the test account's ID, as Setup step 5 shows it")
    c.add_argument("--data", help="the test copy's data folder (default: FLICKRSYNC_DATA)")
    c.set_defaults(fn=compare)

    o = sub.add_parser("original", help="check an original you downloaded from Flickr (no Flickr, no login)")
    o.add_argument("--file", required=True, help="the file downloaded from Flickr")
    o.add_argument("--source", required=True, help="the photo on this computer it was uploaded from")
    o.add_argument("--remove", action="append", help="a name on your Names to remove list (can repeat)")
    o.add_argument("--name", action="append", help="a person in the photo (repeat for more); hidden in the report")
    o.set_defaults(fn=lambda args: cmd_original(args, report_class))
