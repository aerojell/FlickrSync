"""flickrsync.transfer: the one-time new-computer package and the one importer."""
import io
import os
import tarfile
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import support  # noqa: F401
import simnet
from simnet import NOW, NSID
from flickrsync import db as D
from flickrsync import transfer as TR

DAY = 86400
SHA = [bytes([i]) * 20 for i in range(1, 9)]


class Base(unittest.TestCase):
    def setUp(self):
        t = tempfile.TemporaryDirectory()
        self.addCleanup(t.cleanup)
        self.dir = Path(t.name).resolve()
        self.cloud = simnet.Cloud(self.dir / "cloud")
        self.all = []

    def computer(self, cid):
        c = simnet.Computer(self.dir, self.cloud, cid)
        self.addCleanup(c.close)
        self.all.append(c)
        return c

    def sync(self):
        simnet.sync_all(self.all)

    def established(self):
        """Three computers that have been working together; ``a`` is the one that makes the package."""
        a, b, c = self.computer("aaaaaa"), self.computer("bbbbbb"), self.computer("cccccc")
        for i in range(1, 9):
            a.put_photo(i)
        a.cat.tombstone(8, NOW, "reread")
        a.cat.add_alias(1, NOW, title="Old name")
        a.cat.set_meta("full_read_t", NOW - 100)
        a.cat.set_meta("watermark_t", 2000)
        a.ledger_line("start", SHA[0], NOW)
        a.ledger_line("done", SHA[0], NOW + 5, 1)
        b.ledger_line("start", SHA[1], NOW)
        b.ledger_line("done", SHA[1], NOW + 6, 2)
        c.ledger_line("start", SHA[2], NOW + 7)
        b.decisions.record(SHA[3], D.DECISION.SAME, 4, NOW + 10)
        c.decisions.record(SHA[4], D.DECISION.UPLOAD, None, NOW + 11)
        b.settings.set("privacy", "public", NOW + 20)
        b.settings.save()
        b.settings_sync.publish(b.settings)
        self.sync()
        return a, b, c

    def tables(self, c):
        return (c.ids(), c.ids("tombstones"), c.ids("aliases"), c.table("peer_ledger"), c.table("decisions"))


class RoundTripTest(Base):
    def test_a_new_computer_gets_everything_and_the_package_is_deleted(self):
        a, b, c = self.established()
        manifest = a.packages.create(a.cat, NSID, NOW + 100)
        self.assertEqual(manifest.snapshot, {"photos": 7, "tombstones": 1, "aliases": 1})
        a.push()
        self.sync()
        n = self.computer("dddddd")
        self.sync()
        (creator, path, _mt), = n.packages.found()
        self.assertEqual(creator, "aaaaaa")
        report = n.packages.import_package(n.importer, path, NSID, NOW + 200, settings=n.settings)
        self.assertTrue(report.verified)
        self.assertEqual((n.ids(), n.ids("tombstones"), n.ids("aliases")), ([1, 2, 3, 4, 5, 6, 7], [8], [1]))
        self.assertTrue(n.cat.ready)
        self.assertEqual((n.cat.watermark, n.cat.full_read_t), (2000, NOW - 100))
        # everyone else's upload history (the creator's own too) and every decision
        self.assertEqual({r[0] for r in n.table("peer_ledger")}, {SHA[0], SHA[1], SHA[2]})
        self.assertEqual({r[0] for r in n.table("decisions")}, {SHA[3], SHA[4]})
        self.assertFalse(path.exists())  # deleted from Google Drive after the verified import
        self.assertEqual(n.work.exists() and [p for p in n.work.iterdir() if p.name.startswith("package")], [])

    def test_the_creator_is_told_it_was_imported_then_deleted(self):
        a, b, c = self.established()
        self.assertEqual(a.packages.status(NOW).state, "none")
        a.packages.create(a.cat, NSID, NOW + 100)
        st = a.packages.status(NOW + 100)
        self.assertEqual((st.state, st.expires_t - st.created_t), ("ready", 7 * DAY))
        a.push()
        n = self.computer("dddddd")
        self.sync()
        n.packages.import_package(n.importer, n.packages.path("aaaaaa"), NSID, NOW + 300)
        self.sync()
        st = a.packages.status(NOW + 400)
        self.assertEqual((st.state, st.imported_by, st.imported_t), ("imported", "dddddd", NOW + 300))
        self.assertFalse(a.packages.path().exists())

    def test_importing_a_package_and_building_from_the_shared_folder_give_the_same_result(self):
        a, b, c = self.established()
        a.packages.create(a.cat, NSID, NOW + 100)
        a.push()
        p, s = self.computer("dddddd"), self.computer("eeeeee")
        self.sync()
        p.packages.import_package(p.importer, p.packages.path("aaaaaa"), NSID, NOW + 200, settings=p.settings)
        # the same data, taken from the real shared folder instead (a snapshot has to be there for it)
        a.snaps.write(NSID, NOW + 100)
        self.sync()
        report = s.importer.run(s.shared, NSID, NOW + 200, simnet.TR.ALL_PARTS, s.settings)
        self.assertEqual(report.snapshot.photos, 7)
        self.assertEqual(self.tables(p), self.tables(s))

    def test_later_polling_carries_on_where_the_import_stopped(self):
        a, b, c = self.established()
        a.packages.create(a.cat, NSID, NOW + 100)
        a.push()
        n = self.computer("dddddd")
        self.sync()
        n.packages.import_package(n.importer, n.packages.path("aaaaaa"), NSID, NOW + 200)
        b.ledger_line("start", SHA[5], NOW + 300)
        b.decisions.record(SHA[6], D.DECISION.SAME, 9, NOW + 301)
        self.sync()
        self.assertEqual(n.peers.poll(NOW + 400), 1)  # only the new line
        self.assertEqual(n.decisions.poll(NOW + 400), 1)
        self.assertEqual(n.peers.poll(NOW + 400), 0)
        self.assertEqual({r[0] for r in n.table("peer_ledger")}, {SHA[0], SHA[1], SHA[2], SHA[5]})


class BringOverTest(Base):
    def test_unticked_parts_are_left_out_but_library_and_history_never_are(self):
        a, b, c = self.established()
        a.packages.create(a.cat, NSID, NOW + 100)
        a.push()
        n = self.computer("dddddd")
        self.sync()
        n.packages.import_package(n.importer, n.packages.path("aaaaaa"), NSID, NOW + 200, parts=[], settings=n.settings)
        self.assertEqual(len(n.ids()), 7)
        self.assertEqual(len(n.table("peer_ledger")), 3)
        self.assertEqual(n.table("decisions"), [])
        self.assertEqual(n.settings.get("privacy"), "private")

    def test_settings_are_shown_before_they_are_applied(self):
        a, b, c = self.established()
        a.packages.create(a.cat, NSID, NOW + 100)
        a.push()
        n = self.computer("dddddd")
        self.sync()
        path = n.packages.path("aaaaaa")
        self.assertEqual(n.packages.preview_settings(path, n.importer, n.settings), [("privacy", "public", "bbbbbb")])
        self.assertEqual(n.settings.get("privacy"), "private")  # a preview changes nothing
        report = n.packages.import_package(n.importer, path, NSID, NOW + 200, parts=[TR.SETTINGS], settings=n.settings)
        self.assertEqual(report.settings_adopted, [("privacy", "bbbbbb")])
        self.assertEqual(n.settings.get("privacy"), "public")

    def test_nothing_secret_or_local_is_in_a_package(self):
        a, b, c = self.established()
        (a.data / "tokens.json").write_text('{"token": "SECRET-TOKEN-1", "key": "SECRET-KEY-2"}')
        a.db.con.execute("INSERT INTO state (key, value) VALUES ('flickr_secret', 'SECRET-3')")
        a.packages.create(a.cat, NSID, NOW + 100)
        raw = b""
        with tarfile.open(a.packages.path(), "r|gz") as tf:
            names = []
            for info in tf:
                names.append(info.name)
                raw += tf.extractfile(info).read()
        self.assertTrue(all(n == TR.MANIFEST or TR._valid_member(n) for n in names), names)
        self.assertEqual(names[0], TR.MANIFEST)
        for s in (b"SECRET-TOKEN-1", b"SECRET-KEY-2", b"SECRET-3"):
            self.assertNotIn(s, raw)
        self.assertFalse([n for n in names if n.startswith(("drive-index", "backups", "export"))])


class RulesTest(Base):
    def test_only_one_package_per_computer(self):
        a, b, c = self.established()
        a.packages.create(a.cat, NSID, NOW + 100)
        a.packages.create(a.cat, NSID, NOW + 200)
        self.assertEqual([p.name for p in a.packages.dir.iterdir()], ["aaaaaa.fsdb.gz"])
        with tarfile.open(a.packages.path(), "r|gz") as tf:
            self.assertEqual(TR.Manifest.parse(tf.extractfile(tf.next()).read()).created_t, NOW + 200)

    def test_an_unused_package_expires_after_7_days(self):
        a, b, c = self.established()
        a.packages.create(a.cat, NSID, NOW)
        t = int(a.packages.path().stat().st_mtime)
        self.assertFalse(a.packages.expire(t + 7 * DAY - 1))
        self.assertEqual(a.packages.status(t + 7 * DAY).state, "expired")
        self.assertTrue(a.packages.expire(t + 7 * DAY))
        self.assertFalse(a.packages.path().exists())

    def test_delete_package(self):
        a, b, c = self.established()
        self.assertFalse(a.packages.delete())
        a.packages.create(a.cat, NSID, NOW)
        self.assertTrue(a.packages.delete())

    def test_no_package_before_the_library_is_read(self):
        a = self.computer("aaaaaa")
        with self.assertRaises(TR.PackageError):
            a.packages.create(a.cat, NSID, NOW)

    def test_another_flickr_account_is_refused_and_nothing_changes(self):
        a, b, c = self.established()
        a.packages.create(a.cat, NSID, NOW + 100)
        a.push()
        n = self.computer("dddddd")
        self.sync()
        with self.assertRaises(TR.PackageError) as cm:
            n.packages.import_package(n.importer, n.packages.path("aaaaaa"), "99999999@N00", NOW + 200)
        self.assertIn("different Flickr account", str(cm.exception))
        self.assertTrue(n.packages.path("aaaaaa").exists())
        self.assertEqual((n.ids(), n.table("peer_ledger"), n.table("decisions")), ([], [], []))

    def test_a_computer_does_not_import_its_own_package(self):
        a, b, c = self.established()
        a.packages.create(a.cat, NSID, NOW + 100)
        with self.assertRaises(TR.PackageError):
            a.packages.import_package(a.importer, a.packages.path(), NSID, NOW + 200)
        self.assertTrue(a.packages.path().exists())

    def test_a_failed_import_keeps_the_package_and_a_retry_works(self):
        a, b, c = self.established()
        a.packages.create(a.cat, NSID, NOW + 100)
        a.push()
        n = self.computer("dddddd")
        self.sync()
        path = n.packages.path("aaaaaa")
        with mock.patch.object(TR.PeerLedger, "poll", side_effect=OSError("disk full")):
            with self.assertRaises(OSError):
                n.packages.import_package(n.importer, path, NSID, NOW + 200)
        self.assertTrue(path.exists())
        self.assertEqual(n.table("decisions"), [])
        report = n.packages.import_package(n.importer, path, NSID, NOW + 300)  # the library was already merged
        self.assertTrue(report.verified)
        self.assertFalse(path.exists())
        self.assertEqual(len(n.table("peer_ledger")), 3)

    def test_an_import_that_does_not_verify_keeps_the_package(self):
        a, b, c = self.established()
        a.packages.create(a.cat, NSID, NOW + 100)
        a.push()
        n = self.computer("dddddd")
        self.sync()
        path = n.packages.path("aaaaaa")
        with mock.patch.object(n.importer, "_counts", side_effect=[(0, 0), (3, 0)]):  # fewer than the package lists
            with self.assertRaises(TR.PackageError) as cm:
                n.packages.import_package(n.importer, path, NSID, NOW + 200)
        self.assertIn("kept", str(cm.exception))
        self.assertTrue(path.exists())
        self.assertEqual([p for p in a.shared.glob("decisions/*") if b"package_imported" in p.read_bytes()], [])


class DamagedPackageTest(Base):
    def setUp(self):
        super().setUp()
        self.a, self.b, self.c = self.established()
        self.n = self.computer("dddddd")
        self.path = self.n.packages.path("aaaaaa")

    def bad(self, data: bytes):
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.path.write_bytes(data)
        with self.assertRaises(TR.PackageError):
            self.n.packages.import_package(self.n.importer, self.path, NSID, NOW)
        self.assertTrue(self.path.exists())  # kept
        self.assertEqual(self.n.ids(), [])

    def tar(self, members, manifest=True):
        buf = io.BytesIO()
        with tarfile.open(fileobj=buf, mode="w:gz") as tf:
            if manifest:
                m = TR.Manifest("aaaaaa", NOW, NSID, 0, 0, {"photos": 0, "tombstones": 0, "aliases": 0},
                                {n: len(d) for n, d, *_ in members if TR._valid_member(n)})
                raw = simnet.TR.files.dumps_json(m.to_json())
                info = tarfile.TarInfo(TR.MANIFEST)
                info.size = len(raw)
                tf.addfile(info, io.BytesIO(raw))
            for name, data, *kind in members:
                info = tarfile.TarInfo(name)
                info.size = len(data)
                if kind:
                    info.type = kind[0]
                    info.linkname = "/etc/passwd"
                tf.addfile(info, io.BytesIO(data))
        return buf.getvalue()

    def test_garbage_and_truncated_files(self):
        self.bad(b"this is not a package")
        self.a.packages.create(self.a.cat, NSID, NOW + 100)
        good = self.a.packages.path().read_bytes()
        self.bad(good[: len(good) // 2])

    def test_a_member_outside_the_known_ones_is_refused(self):
        self.bad(self.tar([("../evil.txt", b"x")]))
        self.assertFalse((self.n.work.parent / "evil.txt").exists())
        self.bad(self.tar([("backups/state.db", b"x")]))
        self.bad(self.tar([("/abs/evil", b"x")]))

    def test_links_are_refused(self):
        self.bad(self.tar([("decisions/aaaaaa.jsonl", b"", tarfile.SYMTYPE)]))

    def test_no_manifest_first(self):
        self.bad(self.tar([("decisions/aaaaaa.jsonl", b"{}\n")], manifest=False))

    def test_a_package_from_a_newer_flickrsync_is_refused_with_a_clear_message(self):
        raw = TR.Manifest("aaaaaa", NOW, NSID, 0, 0, {"photos": 0, "tombstones": 0, "aliases": 0}, {}, 2).to_json()
        buf = io.BytesIO()
        with tarfile.open(fileobj=buf, mode="w:gz") as tf:
            data = simnet.TR.files.dumps_json(raw)
            info = tarfile.TarInfo(TR.MANIFEST)
            info.size = len(data)
            tf.addfile(info, io.BytesIO(data))
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.path.write_bytes(buf.getvalue())
        with self.assertRaises(TR.PackageError) as cm:
            self.n.packages.import_package(self.n.importer, self.path, NSID, NOW)
        self.assertTrue(cm.exception.newer)

    def test_a_package_missing_a_listed_file_is_incomplete(self):
        m = TR.Manifest("aaaaaa", NOW, NSID, 0, 0, {"photos": 0, "tombstones": 0, "aliases": 0},
                        {"decisions/aaaaaa.jsonl": 5})
        buf = io.BytesIO()
        with tarfile.open(fileobj=buf, mode="w:gz") as tf:
            data = simnet.TR.files.dumps_json(m.to_json())
            info = tarfile.TarInfo(TR.MANIFEST)
            info.size = len(data)
            tf.addfile(info, io.BytesIO(data))
        self.bad(buf.getvalue())


if __name__ == "__main__":
    unittest.main()
