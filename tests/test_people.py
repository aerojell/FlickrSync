"""The "Names to remove" list and the EXIF copy of the tags (decision #217): flickrsync/people.py and what uses it."""
import io
import struct
import tempfile
import unittest
import zlib
from pathlib import Path
from unittest import mock

import support  # noqa: F401  (makes the repository importable)

from test_services import NOW
from test_settingstab import SettingsData
from test_strip import KEEP, REGIONS, make_jpeg, read_all, seg, xmp
from test_uploader import WAIT, UploaderBase

from flickrsync import config, heic, people, settingstab, strip, uploader as U

SECRET = "0123456789abcdef"
NAME = "Maria Santos"
ALICE = "Alice Example"  # the face in REGIONS


def xp_tiff(tags: str, endian="<") -> bytes:
    """A TIFF block with one IFD holding XPKeywords."""
    e = endian
    value = (tags + "\x00").encode("utf-16-le")
    head = (b"II" if e == "<" else b"MM") + struct.pack(e + "HI", 42, 8)
    ifd = struct.pack(e + "H", 1) + struct.pack(e + "HHII", 0x9C9E, 1, len(value), 26) + struct.pack(e + "I", 0)
    return head + ifd + value


def xp_segment(tags: str, endian="<") -> bytes:
    return seg(0xE1, b"Exif\x00\x00" + xp_tiff(tags, endian))


def subjects(*words) -> str:
    return "<dc:subject><rdf:Bag>%s</rdf:Bag></dc:subject>" % "".join(f"<rdf:li>{w}</rdf:li>" for w in words)


def utf16(text: str) -> bytes:
    return text.encode("utf-16-le")


class Locked(unittest.TestCase):
    def test_the_list_opens_only_with_the_same_secret_and_holds_no_readable_name(self):
        blob = people.seal([NAME, "Juan"], SECRET)
        self.assertEqual(people.open_sealed(blob, SECRET), [NAME, "Juan"])
        self.assertNotIn("Maria", blob)
        with self.assertRaises(people.Unreadable):
            people.open_sealed(blob, "fedcba9876543210")

    def test_a_changed_or_unknown_value_is_refused(self):
        blob = people.seal([NAME], SECRET)
        changed = blob[:40] + ("A" if blob[40] != "A" else "B") + blob[41:]
        for bad in (changed, "n2:abcd", "n1:not base64!", "n1:" + "A" * 8):
            with self.subTest(bad=bad[:12]), self.assertRaises(people.Unreadable):
                people.open_sealed(bad, SECRET)

    def test_the_size_does_not_show_how_many_names_and_the_setting_accepts_it(self):
        sizes = {len(people.seal(n, SECRET)) for n in ([], [NAME], [f"Person {i}" for i in range(100)])}
        self.assertEqual(len(sizes), 1)
        self.assertLessEqual(sizes.pop(), people.MAX_SEALED)
        check = config.SPEC_BY_KEY["remove_names"].check
        self.assertTrue(check(people.seal([NAME], SECRET)) and check(""))
        self.assertFalse(check(NAME))  # readable text is never accepted

    def test_the_list_is_tidied_and_limited(self):
        self.assertEqual(people.clean_list([" Maria Santos ", "maria-santos", ""]), [NAME])
        for bad in ("Maria", ["!!!"], ["x" * 65], [str(i) for i in range(101)], [1]):
            with self.subTest(bad=str(bad)[:20]), self.assertRaises(ValueError):
                people.clean_list(bad)


class Stripping(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.tmp = Path(self._tmp.name)
        self.names = {people.normalize(NAME)}

    def sent(self, path, names=()):
        with strip.open_for_upload(path, True, names) as up:
            out = read_all(up)
            self.assertEqual(len(out), up.size)
            return out

    def test_a_listed_name_goes_from_both_copies_of_a_tag_and_other_tags_stay(self):
        path = make_jpeg(self.tmp / "a.jpg", [xp_segment("maria santos;zoo"),
                                              seg(0xE1, strip.XMP_ID + xmp(subjects("maria santos", "zoo", "Santos")))])
        out = self.sent(path, self.names)
        self.assertNotIn(utf16("maria santos"), out)
        self.assertNotIn(b"maria santos", out)
        self.assertIn(utf16("zoo\x00"), out)
        self.assertIn(b">zoo<", out)
        self.assertIn(b">Santos<", out)  # part of a name is not the name

    def test_the_keyword_copies_windows_keeps_are_cleaned_too(self):
        inner = "".join(f'<M:{tag} xmlns:M="http://ns.microsoft.com/photo/1.0/"><rdf:Bag><rdf:li>Maria Santos</rdf:li>'
                        f'<rdf:li>zoo</rdf:li></rdf:Bag></M:{tag}>' for tag in ("LastKeywordXMP", "LastKeywordIPTC"))
        path = make_jpeg(self.tmp / "w.jpg", [seg(0xE1, strip.XMP_ID + xmp(inner))])
        out = self.sent(path, self.names)
        self.assertNotIn(b"Maria", out)
        self.assertEqual(out.count(b">zoo<"), 2)

    def test_without_the_list_a_plain_tag_stays(self):
        path = make_jpeg(self.tmp / "a.jpg", [xp_segment("Maria Santos;zoo")])
        self.assertEqual(self.sent(path), path.read_bytes())

    def test_a_person_the_xmp_names_goes_from_the_exif_copy_too(self):
        for endian in "<>":
            with self.subTest(endian=endian):
                path = make_jpeg(self.tmp / f"b{ord(endian)}.jpg",
                                 [xp_segment(ALICE + ";zoo", endian), seg(0xE1, strip.XMP_ID + xmp(KEEP + REGIONS))])
                out = self.sent(path)
                self.assertNotIn(utf16(ALICE), out)
                self.assertIn(utf16("zoo"), out)

    def test_a_tiff_and_a_png_exif_chunk_keep_their_size(self):
        tif = self.tmp / "c.tif"
        tif.write_bytes(xp_tiff("zoo;Maria Santos"))
        out = self.sent(tif, self.names)
        self.assertEqual(len(out), tif.stat().st_size)
        self.assertNotIn(utf16("Maria"), out)
        self.assertIn(utf16("zoo"), out)

        block = xp_tiff("People|Bob;zoo")
        chunk = struct.pack(">I", len(block)) + b"eXIf" + block + struct.pack(">I", zlib.crc32(b"eXIf" + block))
        end = struct.pack(">I", 0) + b"IEND" + struct.pack(">I", zlib.crc32(b"IEND"))
        png = self.tmp / "d.png"
        png.write_bytes(strip.PNG_SIG + chunk + end)
        out = self.sent(png)
        self.assertNotIn(utf16("Bob"), out)
        at = out.index(b"eXIf")
        self.assertEqual(struct.unpack(">I", out[at + 4 + len(block):at + 8 + len(block)])[0],
                         zlib.crc32(out[at:at + 4 + len(block)]))

    def test_a_converted_heic_in_memory_is_cleaned(self):
        data = make_jpeg(self.tmp / "e.jpg", [xp_segment("Maria Santos")]).read_bytes()
        self.assertNotIn(utf16("Maria"), strip.strip_jpeg(data, self.names))
        self.assertEqual(strip.strip_jpeg(data), data)

    def test_a_damaged_exif_block_is_not_sent_only_if_a_name_is_in_it(self):
        broken = b"Exif\x00\x00XXXX" + utf16("Maria Santos")
        path = make_jpeg(self.tmp / "f.jpg", [seg(0xE1, broken)])
        with self.assertRaises(strip.StripError):
            strip.open_for_upload(path, True, self.names)
        self.assertEqual(self.sent(path, {"somebodyelse"}), path.read_bytes())


class MoreForms(unittest.TestCase):
    """Shapes the first version of the list missed."""
    setUp, sent = Stripping.setUp, Stripping.sent

    def test_an_accent_stored_either_way_is_the_same_name(self):
        listed, stored = "Pe\u00f1a", "Pen\u0303a"
        self.assertEqual(people.normalize(listed), people.normalize(stored))
        path = make_jpeg(self.tmp / "n.jpg", [xp_segment(stored + ";zoo")])
        out = self.sent(path, {people.normalize(listed)})
        self.assertNotIn(utf16("Pen"), out)
        self.assertIn(utf16("zoo"), out)

    def test_mwg_keyword_structures_lose_listed_names_and_the_people_branch(self):
        entry = '<rdf:li rdf:parseType="Resource"><mwg-kw:Keyword>%s</mwg-kw:Keyword>%s</rdf:li>'
        under = "<mwg-kw:Children><rdf:Bag>%s</rdf:Bag></mwg-kw:Children>" % (entry % ("Juan Cruz", ""))
        inner = ('<mwg-kw:Keywords xmlns:mwg-kw="http://www.metadataworkinggroup.com/schemas/keywords/" '
                 'rdf:parseType="Resource"><mwg-kw:Hierarchy><rdf:Bag>' + entry % ("People", under)
                 + entry % (NAME, "") + '<rdf:li mwg-kw:Keyword="maria santos"/>' + entry % ("zoo", "")
                 + "</rdf:Bag></mwg-kw:Hierarchy></mwg-kw:Keywords>" + subjects("Juan Cruz", "zoo"))
        path = make_jpeg(self.tmp / "k.jpg", [seg(0xE1, strip.XMP_ID + xmp(inner))])
        out = self.sent(path, self.names)
        for gone in (b"Maria", b"maria", b"Juan", b"People"):
            self.assertNotIn(gone, out)
        self.assertEqual(out.count(b">zoo<"), 2)

    def test_a_listed_name_goes_from_iptc_keywords(self):
        words = b"".join(b"\x1c\x02\x19" + struct.pack(">H", len(w)) + w for w in (b"Maria Santos", b"zoo"))
        block = b"8BIM" + struct.pack(">H", 0x0404) + b"\x00\x00" + struct.pack(">I", len(words)) + words
        path = make_jpeg(self.tmp / "i.jpg", [seg(0xED, b"Photoshop 3.0\x00" + block + b"\x00" * (len(words) % 2))])
        out = self.sent(path, self.names)
        self.assertNotIn(b"Maria", out)
        self.assertIn(b"zoo", out)

    def test_a_damaged_exif_block_holding_a_people_branch_is_not_sent(self):
        path = make_jpeg(self.tmp / "p.jpg", [seg(0xE1, b"Exif\x00\x00XXXX" + utf16("People|Bob"))])
        with self.assertRaises(strip.StripError):
            strip.open_for_upload(path, True)

    def test_a_png_exif_chunk_with_the_jpeg_prefix_is_cleaned(self):
        block = b"Exif\x00\x00" + xp_tiff("People|Bob;zoo")
        chunk = struct.pack(">I", len(block)) + b"eXIf" + block + struct.pack(">I", zlib.crc32(b"eXIf" + block))
        png = self.tmp / "q.png"
        png.write_bytes(strip.PNG_SIG + chunk + struct.pack(">I", 0) + b"IEND" + struct.pack(">I", zlib.crc32(b"IEND")))
        out = self.sent(png)
        self.assertNotIn(utf16("Bob"), out)
        self.assertIn(utf16("zoo"), out)


class Uploading(UploaderBase):
    def ready(self, data):
        self.add("a.jpg", data=data)
        self.run_to_ready()

    def photo(self):
        from test_metadata import jpeg, tiff
        tags = (0xE1, strip.XMP_ID + xmp(subjects("Maria Santos", "zoo")))
        return jpeg(4032, 3024, exif=tiff(original="2018:03:01 10:00:00"), extra_segments=[tags], scan=b"q" * 90)

    def use(self, names):
        self.up._people_names = names

    def test_listed_names_are_left_out_of_what_is_sent(self):
        self.use(lambda: frozenset({people.normalize(NAME)}))
        self.ready(self.photo())
        self.assertEqual(self.up.upload_next(NOW + WAIT).kind, "uploaded")
        self.assertNotIn(b"Maria", self.client.calls[0]["data"])
        self.assertIn(b"zoo", self.client.calls[0]["data"])

    def test_nothing_is_sent_while_the_list_cannot_be_read(self):
        self.ready(self.photo())

        def unreadable():
            raise people.Unreadable("wrong key")
        self.use(unreadable)
        res = self.up.upload_next(NOW + WAIT)
        self.assertEqual((res.kind, res.message), ("paused", U.NAMES_UNREADABLE))
        self.assertEqual(self.client.calls, [])
        self.settings["strip_people"] = False  # with removal off the list isn't needed
        self.assertEqual(self.up.upload_next(NOW + WAIT).kind, "uploaded")

    def test_a_heic_loses_the_names_its_own_xmp_gives(self):
        jpg = make_jpeg(self.tmp / "conv.jpg", [xp_segment(ALICE + ";zoo")]).read_bytes()
        conv = heic.Converted(io.BytesIO(jpg), len(jpg), "a.jpg", 64, 48, xmp(KEEP + REGIONS))
        self.ready(self.photo())
        self.db.con.execute("UPDATE files SET fmt = ?", (U.FORMAT.heic,))
        with mock.patch.object(heic, "convert_to_jpeg", return_value=conv), \
                mock.patch.object(self.up, "_same_details", return_value=True):  # it is a JPEG called a HEIC
            self.assertEqual(self.up.upload_next(NOW + WAIT).kind, "uploaded")
        self.assertNotIn(utf16(ALICE), self.client.calls[0]["data"])
        self.assertIn(utf16("zoo"), self.client.calls[0]["data"])


class Saving(SettingsData):
    def save(self, names):
        return settingstab.save(self.svc, {"remove_names": names}, NOW)

    def test_the_list_is_stored_and_shared_only_in_locked_form(self):
        self.assertEqual(self.save([NAME])["changed"], ["remove_names"])
        self.assertEqual(settingstab.page(self.svc, NOW)["names"]["list"], [NAME])
        self.assertEqual(self.svc.people_names(), {people.normalize(NAME)})
        self.svc.jobs.shared_settings(NOW)
        written = [p for root in (self.data, self.svc.shared) for p in root.rglob("*.json")
                   if "remove_names" in p.read_text(encoding="utf-8")]
        self.assertTrue(any(p.parent.name == "settings" for p in written), written)
        for p in written:
            self.assertNotIn("Maria", p.read_text(encoding="utf-8"), p)

    def test_saving_the_same_list_changes_nothing(self):
        self.save([NAME])
        self.assertEqual(self.save([NAME])["changed"], [])

    def test_a_list_from_another_api_secret_pauses_uploads_until_replaced(self):
        self.svc.settings.set("remove_names", people.seal([NAME], "another secret"), NOW)
        self.svc._refresh_pauses()
        self.assertTrue(settingstab.page(self.svc, NOW)["names"]["unreadable"])
        self.assertEqual(self.svc._names_reason(), U.NAMES_UNREADABLE)
        self.assertEqual(self.save([])["changed"], ["remove_names"])  # "Start a new list"
        self.assertIsNone(self.svc._names_reason())
        self.assertFalse(settingstab.page(self.svc, NOW)["names"]["unreadable"])

    def test_adding_a_name_cannot_replace_a_list_this_computer_cannot_read(self):
        other = people.seal([NAME], "another secret")
        self.svc.settings.set("remove_names", other, NOW)
        with self.assertRaises(settingstab.SettingsError):
            self.save(["Juan Cruz"])
        self.assertEqual(self.svc.settings.get("remove_names"), other)

    def test_a_list_adopted_from_another_computer_is_saved_and_pauses_uploads(self):
        def adopt(settings):
            settings.set("remove_names", people.seal([NAME], "another secret"), NOW)
            return ["remove_names"]
        # the engine runs this job too: it would rewrite settings.json while the test reads it (PermissionError on Windows)
        self.assertTrue(self.svc.engine.stop(5))
        with mock.patch.object(self.svc.settings_sync, "adopt", side_effect=adopt):
            self.svc.jobs.shared_settings(NOW)
        self.assertEqual(self.svc.engine.pause_reason() is not None, True)
        self.assertEqual(self.svc._pause_state["names"], U.NAMES_UNREADABLE)
        self.assertIn("remove_names", (self.data / config.SETTINGS_FILE).read_text(encoding="utf-8"))

    def test_a_bad_name_saves_nothing(self):
        with self.assertRaises(settingstab.SettingsError):
            settingstab.save(self.svc, {"remove_names": ["!!"], "privacy": "public"}, NOW)
        self.assertEqual(self.svc.settings.get("privacy"), "private")

    def test_without_an_api_key_there_is_nothing_to_lock_it_with(self):
        self.svc.login = None
        self.assertTrue(settingstab.page(self.svc, NOW)["names"]["locked"])
        with self.assertRaises(settingstab.SettingsError):
            self.save([NAME])


if __name__ == "__main__":
    unittest.main()
