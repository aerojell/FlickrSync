"""Step 9e-2b: the local API's check of files FlickrSync has never seen, and the change feed, through real services and
real HTTP (flickrsync/localapi.py, flickrsync/changefeed.py, the matcher's read-only ``classify``)."""
import os
import threading
import time
import unittest
from unittest import mock

import support  # noqa: F401

from test_localapi_flickrsync import ApiBase, CLIENT, VOL
from test_metadata import jpeg, tiff
from test_services import NOW

from cedarwoodcommon import localapi as common
from cedarwoodcommon.volumes import VolumeInfo
from flickrsync import changefeed, db as dbmod, localapi, otherapps, scanner, server, services
from flickrsync.db import MODE, REASON, STATUS

SHOT = "2019:06:02 14:03:11"
SHOT_FLICKR = "2019-06-02 14:03:11"


def photo(taken=SHOT, scan=b"\x00" * 64):
    return jpeg(4032, 3024, exif=tiff(original=taken) if taken else None, scan=scan)


class Unknown(ApiBase):
    """A drive on disk, and a token."""

    def setUp(self):
        super().setUp()
        self.drive = self.tmp / "drive"
        (self.drive / "Downloads").mkdir(parents=True)
        self.mount = str(self.drive)
        self.removable = False
        self.svc.db.con.execute("UPDATE folders SET path = ? WHERE id = ?", (str(self.drive / "photos"), self.folder))
        self.svc.volume_for = lambda root: VolumeInfo(VOL, "Test", "NTFS", self.removable, self.mount)
        patch = mock.patch("cedarwoodcommon.volumes.mount_roots", lambda: [self.mount])
        patch.start()
        self.addCleanup(patch.stop)
        self.token_ = self.token()
        self.api = self.svc.local_api
        self.t = [float(NOW)]
        self.api.clock = lambda: self.t[0]

    def make(self, rel, data, mtime=NOW - 5000):
        path = self.drive.joinpath(*rel.split("/"))
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data)
        os.utime(path, (mtime, mtime))
        return {"vol": VOL, "path": rel, "size": len(data), "mtime": mtime}

    def flickr(self, fid, **kw):
        d = {"id": fid, "uploaded": 5, "taken": SHOT_FLICKR, "width": 4032, "height": 3024, "format": "jpg",
             "title": "IMG_0001", "server": "srv", "osecret": "sec"}
        d.update(kw)
        self.svc.catalog.upsert(d, NOW)

    def lookup(self, files, check=True):
        status, _h, body = self.raw("POST", "/api/v1/files/lookup", {"files": files, "check_unknown": check}, token=self.token_)
        self.assertEqual(status, 200, body)
        return body["results"]

    def counts(self):
        con = self.svc.db.con
        return (con.execute("SELECT count(*), sum(status), sum(status_t) FROM files").fetchone(),
                con.execute("SELECT count(*) FROM head_sizes").fetchone(),
                con.execute("SELECT count(*) FROM review").fetchone())


class TestUnknownFiles(Unknown):
    def test_a_file_on_flickr_a_new_one_and_a_possible_match(self):
        self.flickr(501)  # same date, size of picture and name: certain
        on = self.make("Downloads/IMG_0001.jpg", photo())
        new = self.make("Downloads/new.jpg", photo(taken="2021:01:01 10:00:00", scan=b"n"))
        self.flickr(502, taken="2019-06-02 14:03:11", title="other name")
        maybe = self.make("Downloads/maybe.jpg", photo(scan=b"m"))
        got = self.lookup([on, new, maybe])
        self.assertEqual(got[0]["state"], "on_flickr")
        self.assertEqual(got[0]["flickr_id"], "501")
        self.assertTrue(got[0]["url"].endswith("/501"))
        self.assertEqual(got[1], {"i": 1, "state": "not_on_flickr"})
        # no size is remembered for the candidates, and a lookup never asks Flickr for one
        self.assertEqual((got[2]["state"], got[2]["reason"]), ("unknown", "possible_match"))
        self.assertEqual(sorted(got[2]["flickr_ids"]), ["501", "502"])

    def test_without_check_unknown_nothing_is_read(self):
        f = self.make("Downloads/a.jpg", photo())
        with mock.patch("cedarwoodcommon.metadata.read_media", side_effect=AssertionError("read")):
            self.assertEqual(self.lookup([f], check=False)[0], {"i": 0, "state": "unknown", "reason": "not_checked"})

    def test_a_check_changes_nothing_and_asks_flickr_for_nothing(self):
        self.flickr(501)
        self.flickr(502, title="x")
        files = [self.make("Downloads/a.jpg", photo()), self.make("Downloads/b.jpg", photo(scan=b"b"))]
        asked = []
        before = self.counts()
        with mock.patch.object(self.svc.client, "head_size", lambda url: asked.append(url)):
            got = self.lookup(files)
        self.assertEqual([r["reason"] for r in got], ["possible_match"] * 2)  # a size was needed to settle them
        self.assertEqual(asked, [])  # and none was asked for
        self.assertEqual(self.counts(), before)
        self.assertEqual(self.svc.db.con.execute("SELECT count(*) FROM folders WHERE mode = ?", (MODE.REQUESTED,)).fetchone()[0], 0)

    def test_a_remembered_size_settles_a_match(self):
        self.flickr(502, title="other name")
        f = self.make("Downloads/a.jpg", photo())
        self.assertEqual(self.lookup([f])[0]["reason"], "possible_match")
        self.svc.db.con.execute("INSERT INTO head_sizes (id, size, t) VALUES (502, ?, ?)", (f["size"], NOW))
        self.t[0] += common.LOOKUP_CACHE_TTL + 1  # the first answer was cached
        got = self.lookup([f])[0]
        self.assertEqual((got["state"], got["flickr_id"]), ("on_flickr", "502"))

    def test_files_that_are_not_photos_or_cannot_be_used(self):
        empty = self.make("Downloads/empty.jpg", b"")
        text = self.make("Downloads/notes.txt", b"hello")
        broken = self.make("Downloads/broken.jpg", b"not a picture")
        gone = {"vol": VOL, "path": "Downloads/gone.jpg", "size": 5, "mtime": 5}
        other = {"vol": "NO-SUCH-DRIVE", "path": "a.jpg", "size": 5, "mtime": 5}
        got = self.lookup([empty, text, broken, gone, other])
        self.assertEqual([(r["state"], r.get("reason")) for r in got],
                         [("skipped", "empty"), ("skipped", "unsupported_format"), ("skipped", "unsupported_format"),
                          ("unknown", "not_found"), ("unknown", "not_found")])

    def test_a_known_file_is_answered_from_its_record_and_costs_nothing(self):
        self.svc.db.con.execute("UPDATE folders SET path = ? WHERE id = ?", (self.mount, self.folder))
        f = self.make("a.jpg", photo())
        self.file("a.jpg", STATUS.UPLOADED, size=f["size"], mtime=f["mtime"], flickr_id=7)
        self.api.unknown_checks = common.RateLimiter(0.001, 1)
        self.api.unknown_checks.allow("all", self.t[0], 1)  # the budget is used up
        self.assertEqual(self.lookup([f])[0]["state"], "on_flickr")

    def test_a_path_that_leads_off_the_drive_is_never_read(self):
        # the HTTP layer refuses such a path first (400); the check itself must hold if it ever got here
        (self.tmp / "outside.jpg").write_bytes(photo())
        with mock.patch("cedarwoodcommon.metadata.read_media") as read:
            got = self.api._check_file(None, self.mount, scanner.Limits(), VOL, "../outside.jpg", 1, 1)
        self.assertEqual(got, {"state": "unknown", "reason": "not_found"})
        self.assertFalse(read.called)
        for bad in ("../x.jpg", "a/../../x.jpg", "C:/x.jpg", "/abs.jpg", "a\\b.jpg"):
            status, _h, body = self.raw("POST", "/api/v1/files/lookup", {"files": [{"vol": VOL, "path": bad, "size": 1, "mtime": 1}],
                                                                      "check_unknown": True}, token=self.token_)
            self.assertEqual(status, 400, bad)

    def test_other_answers_for_a_file_that_is_there(self):
        too_big = self.make("Downloads/big.jpg", photo())
        with mock.patch.object(self.api.requests, "_limits", lambda: scanner.Limits(photo=10)):
            self.assertEqual(self.lookup([too_big])[0], {"i": 0, "state": "skipped", "reason": "too_large"})
        bad = self.make("Downloads/bad.jpg", photo(scan=b"b"))
        with mock.patch("cedarwoodcommon.metadata.read_media", side_effect=PermissionError(13, "denied")):
            self.assertEqual(self.lookup([bad])[0], {"i": 0, "state": "unknown", "reason": "unreadable"})
        self.assertEqual(len(self.api.cache), 1)  # a file that couldn't be read is not cached; the large one was

    def test_the_skip_setting_still_says_possible_match(self):
        self.flickr(502, title="other name")
        self.svc.settings.set("uncertain", "skip", NOW)
        got = self.lookup([self.make("Downloads/a.jpg", photo())])[0]
        self.assertEqual((got["state"], got["reason"], got["flickr_ids"]), ("unknown", "possible_match", ["502"]))

    def test_a_fingerprint_another_app_knows_is_used_and_the_contents_are_never_hashed(self):
        f = self.make("Downloads/renamed.jpg", photo(taken="2021:01:01 10:00:00", scan=b"z"))
        seen = []
        self.svc.local_apps.fingerprint = lambda vol, path, size, mtime: seen.append((vol, path, size, mtime)) or b"s" * 20
        self.svc.matcher._peer_check = lambda local, now, after=None: (REASON.BY_OTHER, "other-computer", 33) if local.sha1 == b"s" * 20 else None
        got = self.lookup([f])[0]
        self.assertEqual((got["state"], got["flickr_id"]), ("on_flickr", "33"))
        self.assertEqual(seen, [(VOL, "Downloads/renamed.jpg", f["size"], f["mtime"])])  # the real size and time
        with mock.patch("hashlib.sha1", side_effect=AssertionError("hashed")):
            self.t[0] += 31
            self.lookup([f])

    def test_a_big_call_is_answered(self):
        got = self.lookup([{"vol": VOL, "path": f"Downloads/f{i}.jpg", "size": 1, "mtime": 1} for i in range(1000)])
        self.assertEqual(len(got), 1000)
        self.assertEqual([r["i"] for r in got], list(range(1000)))
        self.assertEqual(sum(r["reason"] == "not_checked" for r in got), 800)


class TestLimits(Unknown):
    def many(self, n):
        return [{"vol": VOL, "path": f"Downloads/f{i}.jpg", "size": 1, "mtime": 1} for i in range(n)]

    def test_at_most_200_unknown_files_are_checked_per_call(self):
        self.api.unknown_checks = common.RateLimiter(10_000, 10_000, max_keys=1)  # the rate is not what limits this
        got = self.lookup(self.many(250))
        self.assertEqual(sum(r["reason"] == "not_found" for r in got), 200)
        self.assertEqual(sum(r["reason"] == "not_checked" for r in got), 50)
        self.assertTrue(all(r["reason"] == "not_checked" for r in got[200:]))  # the later ones, in order

    def test_about_50_files_a_second_for_everyone(self):
        self.api.unknown_checks = common.RateLimiter(2, 3, max_keys=1)
        got = self.lookup(self.many(5))
        self.assertEqual([r["reason"] for r in got], ["not_found"] * 3 + ["not_checked"] * 2)
        self.t[0] += 1.0  # a second later two more may be checked
        got = self.lookup(self.many(5))
        self.assertEqual([r["reason"] for r in got], ["not_found"] * 2 + ["not_checked"] * 3)

    def test_the_cache_answers_without_using_the_budget_and_a_changed_file_bypasses_it(self):
        f = self.make("Downloads/a.jpg", photo())
        self.assertEqual(self.lookup([f])[0]["state"], "not_on_flickr")
        self.api.unknown_checks = common.RateLimiter(0.001, 1)
        self.api.unknown_checks.allow("all", self.t[0], 1)  # nothing may be checked now
        self.assertEqual(self.lookup([f])[0]["state"], "not_on_flickr")  # a hit
        changed = dict(f, mtime=f["mtime"] + 1)
        self.assertEqual(self.lookup([changed])[0]["reason"], "not_checked")  # a different key: asked afresh
        self.t[0] += common.LOOKUP_CACHE_TTL + 1
        self.assertEqual(self.lookup([f])[0]["reason"], "not_checked")  # expired

    def test_a_call_stops_reading_after_its_time_and_asks_again_later(self):
        with mock.patch.object(localapi, "CHECK_BUDGET_S", 0):
            got = self.lookup(self.many(5))
        self.assertEqual([r["reason"] for r in got], ["not_checked"] * 5)

    def test_the_cache_holds_5000_and_only_files_that_are_there(self):
        self.assertEqual((common.LOOKUP_CACHE_MAX, common.LOOKUP_CACHE_TTL), (5000, 30.0))
        self.lookup(self.many(3))  # not_found is never cached
        self.assertEqual(len(self.api.cache), 0)
        self.lookup([self.make("Downloads/a.jpg", photo())])
        self.assertEqual(len(self.api.cache), 1)

    def test_an_upload_request_never_reads_the_cache_and_sees_fresh_data(self):
        f = self.make("Downloads/a.jpg", photo())
        self.assertEqual(self.lookup([f])[0]["state"], "not_on_flickr")  # now cached
        # meanwhile the file is uploaded (a record appears for it)
        self.svc.db.con.execute("UPDATE folders SET path = ? WHERE id = ?", (self.mount, self.folder))
        self.file("a.jpg", STATUS.UPLOADED, size=f["size"], mtime=f["mtime"], flickr_id=9, sub="Downloads")
        with mock.patch.object(self.api.cache, "get", side_effect=AssertionError("the cache was read")), \
                mock.patch.object(self.api.cache, "put", side_effect=AssertionError("the cache was written")):
            status, _h, body = self.raw("POST", "/api/v1/uploads", {"files": [{"vol": VOL, "path": "Downloads/a.jpg"}]}, token=self.token_)
        self.assertEqual(status, 200, body)
        self.assertEqual(body["rejected"], [{"i": 0, "reason": "on_flickr", "flickr_id": "9"}])

    def test_two_lookups_at_once_and_the_gate_still_holds(self):
        gate = self.api.lookups
        with gate:
            with gate:
                status, _h, body = self.raw("POST", "/api/v1/files/lookup", {"files": [], "check_unknown": True}, token=self.token_)
                self.assertEqual((status, body["error"]), (429, "slow_down"))


class TestDrives(Unknown):
    """The drive-sleep rule: a removable drive is read only while one of our folders on it is there now."""

    def test_a_removable_drive_with_none_of_our_folders_is_not_woken(self):
        self.removable = True
        self.svc.db.con.execute("UPDATE folders SET path = ? WHERE id = ?", ("/elsewhere/photos", self.folder))
        f = self.make("Downloads/a.jpg", photo())
        with mock.patch("cedarwoodcommon.metadata.read_media") as read, mock.patch("os.stat", wraps=os.stat) as stat:
            got = self.lookup([f])
        self.assertEqual(got[0], {"i": 0, "state": "unknown", "reason": "not_checked"})
        self.assertFalse(read.called)
        self.assertFalse([c for c in stat.call_args_list if "a.jpg" in str(c)])  # the drive was not even asked

    def test_a_folder_of_ours_on_the_drive_lets_a_file_elsewhere_on_it_be_checked(self):
        # the watched folder is drive/photos and the file is in drive/Downloads: neither is the drive's root
        self.removable = True
        f = self.make("Downloads/a.jpg", photo())
        self.assertEqual(self.lookup([f])[0]["state"], "not_on_flickr")

    def test_a_folder_that_is_the_drive_root_counts_too(self):
        self.removable = True
        self.svc.db.con.execute("UPDATE folders SET path = ? WHERE id = ?", (self.mount, self.folder))
        self.assertEqual(self.lookup([self.make("Downloads/a.jpg", photo())])[0]["state"], "not_on_flickr")

    def test_a_removable_drive_whose_folder_is_offline_is_not_woken(self):
        self.removable = True
        f = self.make("Downloads/a.jpg", photo())
        self.svc.jobs = mock.Mock(offline={self.folder})
        self.assertEqual(self.lookup([f])[0]["reason"], "not_checked")

    def test_a_file_that_is_not_read_costs_nothing_of_the_budget(self):
        self.removable = True
        self.svc.db.con.execute("UPDATE folders SET path = ? WHERE id = ?", ("/elsewhere/photos", self.folder))
        files = [self.make(f"Downloads/{n}.jpg", photo(scan=bytes([n]))) for n in range(5)]
        self.api.unknown_checks = common.RateLimiter(0.001, 3, max_keys=1)
        self.lookup(files + [{"vol": "NOT-HERE", "path": "a.jpg", "size": 1, "mtime": 1}])
        self.assertEqual(self.api.unknown_checks.allow("all", self.t[0]), 0)  # all 3 are still there
        self.assertEqual(self.api.unknown_checks.allow("all", self.t[0]), 0)


class TestSpecCopy(ApiBase):
    def spec(self):
        return self.svc.shared / "FOR-OTHER-APPS.md"

    def test_start_up_puts_the_whole_spec_in_the_shared_folder(self):
        want = otherapps.spec_text(services.SPEC_SOURCE)
        self.assertEqual(self.spec().read_bytes(), want)
        self.assertIn(b"12.7", want)  # the API sections are joined in
        self.assertNotIn(b"**Sections 11 to 13**", want)

    def test_it_is_written_again_when_it_is_gone_or_has_no_version_and_not_when_it_is_the_same(self):
        self.spec().write_bytes(b"old, and without a version")
        self.svc._publish_spec()
        self.assertEqual(self.spec().read_bytes(), otherapps.spec_text(services.SPEC_SOURCE))
        with mock.patch("cedarwoodcommon.files.atomic_write_bytes") as write:
            self.svc._publish_spec()
        self.assertFalse(write.called)
        self.spec().unlink()
        self.svc.rewire()  # a new Google Drive location is the same call
        self.assertTrue(self.spec().exists())

    def test_the_newest_version_wins_and_an_older_computer_leaves_it_alone(self):
        mine = otherapps.spec_text(services.SPEC_SOURCE)
        major, minor = otherapps.spec_version(mine)
        newer = mine.replace(f"specification v{major}.{minor}".encode(), f"specification v{major}.{minor + 1}".encode(), 1)
        older = mine.replace(f"specification v{major}.{minor}".encode(), f"specification v{major}.{minor - 1}".encode(), 1)
        self.spec().write_bytes(newer)
        self.assertFalse(otherapps.publish_spec(self.svc.shared, services.SPEC_SOURCE))
        self.assertEqual(self.spec().read_bytes(), newer)  # this computer is the older one
        self.spec().write_bytes(older)
        self.assertTrue(otherapps.publish_spec(self.svc.shared, services.SPEC_SOURCE))
        self.assertEqual(self.spec().read_bytes(), mine)  # this one is newer, so it writes
        other_text = mine + b"\nedited without a new version\n"
        self.spec().write_bytes(other_text)
        self.assertFalse(otherapps.publish_spec(self.svc.shared, services.SPEC_SOURCE))  # the same version: never again
        self.assertEqual(self.spec().read_bytes(), other_text)

    def test_versions_are_read_as_numbers_not_text(self):
        self.assertEqual(otherapps.spec_version(b"# FlickrSync data exchange: specification v1.10\n"), (1, 10))
        self.assertGreater(otherapps.spec_version(b"specification v1.10"), otherapps.spec_version(b"specification v1.9"))
        self.assertIsNone(otherapps.spec_version(b"nothing"))

    def test_a_failure_never_stops_flickrsync(self):
        with mock.patch.object(otherapps, "publish_spec", side_effect=PermissionError(13, "denied")):
            self.svc._publish_spec()

    def test_no_shared_folder_writes_nothing(self):
        self.svc.shared = None
        with mock.patch.object(otherapps, "publish_spec") as publish:
            self.svc._publish_spec()
        self.assertFalse(publish.called)

    def test_the_copy_in_the_code_is_the_one_in_the_docs(self):
        root = services.SPEC_SOURCE.parent.parent.parent / "docs"
        for name in ("FOR-OTHER-APPS.md", "FOR-OTHER-APPS-LOCAL.md"):
            self.assertEqual((services.SPEC_SOURCE.parent / name).read_bytes(), (root / name).read_bytes(), name)


# ------------------------------------------------------------------------------------------------ the change feed


class Feed(Unknown):
    def setUp(self):
        super().setUp()
        self.api.clock = time.time  # a waiting call really waits
        p = mock.patch.object(changefeed, "WAIT_S", 0.5)
        p.start()
        self.addCleanup(p.stop)
        p = mock.patch.object(changefeed, "HOLD_S", 0.02)
        p.start()
        self.addCleanup(p.stop)

    def changes(self, since, token=None, app=CLIENT):
        return self.raw("GET", f"/api/v1/changes?since={since}", token=token or self.token_, app=app)

    def start(self):
        status, _h, body = self.changes(0)
        self.assertEqual((status, body["changes"]), (200, []))
        return body["cursor"]

    def settle(self):
        time.sleep(changefeed.HOLD_S * 4)  # every change so far is shown (a burst otherwise comes in two answers)

    def waiting(self, app=CLIENT):
        for _ in range(500):
            if app in self.api.feed._waiters._current:
                return
            time.sleep(0.01)
        self.fail("the call never began to wait")

    def in_thread(self, since, **kw):
        out = {}
        t = threading.Thread(target=lambda: out.update(r=self.changes(since, **kw)))
        t.start()
        self.addCleanup(t.join, 5)
        return t, out


class TestChangeFeed(Feed):
    def test_nothing_is_recorded_until_an_app_asks(self):
        self.assertIsNone(self.svc.db.on_file_change)
        self.file("a.jpg", STATUS.QUEUED)
        self.assertEqual(self.api.feed.number, 0)
        self.start()
        self.assertIsNotNone(self.svc.db.on_file_change)

    def test_since_zero_gives_a_cursor_and_no_history(self):
        self.start()
        self.file("old.jpg", STATUS.QUEUED)
        status, _h, body = self.changes(0)
        self.assertEqual((status, body["changes"]), (200, []))
        self.assertRegex(body["cursor"], r"^c_[0-9a-f]+_\d+$")

    def test_a_change_already_waiting_is_answered_at_once_with_the_state_now(self):
        cursor = self.start()
        self.file("a.jpg", STATUS.UPLOADED, flickr_id=9)
        began = time.monotonic()
        with mock.patch.object(changefeed, "WAIT_S", 3):
            status, _h, body = self.changes(cursor)
        self.assertLess(time.monotonic() - began, 1.5)  # it did not wait for the 3 seconds
        self.assertEqual(status, 200)
        self.assertEqual([(c["vol"], c["path"], c["state"], c["flickr_id"]) for c in body["changes"]],
                         [(VOL, "photos/a.jpg", "on_flickr", "9")])
        self.assertNotIn("more", body)
        self.assertEqual(self.changes(body["cursor"])[2]["changes"], [])  # and nothing more after it

    def test_a_waiting_call_is_woken_by_a_change(self):
        cursor = self.start()
        with mock.patch.object(changefeed, "WAIT_S", 20):
            t, out = self.in_thread(cursor)
            self.waiting()
            began = time.monotonic()
            self.file("a.jpg", STATUS.UPLOADED, flickr_id=9)
            t.join(5)
        self.assertLess(time.monotonic() - began, 3)
        self.assertEqual([c["path"] for c in out["r"][2]["changes"]], ["photos/a.jpg"])

    def test_a_call_that_hears_nothing_answers_with_the_cursor_it_sent(self):
        cursor = self.start()
        status, _h, body = self.changes(cursor)
        self.assertEqual((status, body), (200, {"cursor": cursor, "changes": []}))

    def test_a_newer_call_ends_the_older_one_with_an_empty_answer(self):
        cursor = self.start()
        with mock.patch.object(changefeed, "WAIT_S", 20):
            first, out = self.in_thread(cursor)
            self.waiting()
            began = time.monotonic()
            second, out2 = self.in_thread(cursor)
            first.join(5)
            self.assertLess(time.monotonic() - began, 3)
            self.assertEqual(out["r"][:1] + (out["r"][2],), (200, {"cursor": cursor, "changes": []}))
            self.file("a.jpg", STATUS.QUEUED)  # the second is still waiting, and hears it
            second.join(5)
        self.assertEqual(len(out2["r"][2]["changes"]), 1)

    def test_a_change_inside_a_transaction_is_told_only_after_the_commit(self):
        self.start()
        number = self.api.feed.number
        db = self.svc.db
        with db.transaction() as con:
            con.execute("INSERT INTO dirs (folder_id, path) VALUES (?, ?)", (self.folder, "t"))
            did = con.execute("SELECT id FROM dirs WHERE path = 't'").fetchone()[0]
            con.execute("INSERT INTO files (dir_id, name, size, mtime, status, status_t) VALUES (?, 'x.jpg', 1, 1, ?, ?)",
                        (did, STATUS.QUEUED, NOW))
            self.assertEqual(self.api.feed.number, number)  # not yet
        self.assertEqual(self.api.feed.number, number + 1)

    def test_a_rolled_back_change_is_never_told(self):
        self.start()
        number = self.api.feed.number
        with self.assertRaises(RuntimeError):
            with self.svc.db.transaction() as con:
                con.execute("INSERT INTO dirs (folder_id, path) VALUES (?, ?)", (self.folder, "t"))
                did = con.execute("SELECT id FROM dirs WHERE path = 't'").fetchone()[0]
                con.execute("INSERT INTO files (dir_id, name, size, mtime, status, status_t) VALUES (?, 'x.jpg', 1, 1, ?, ?)",
                            (did, STATUS.QUEUED, NOW))
                raise RuntimeError("undo")
        self.assertEqual(self.api.feed.number, number)

    def test_a_file_that_changes_often_is_one_entry(self):
        cursor = self.start()
        fid = self.file("a.jpg", STATUS.QUEUED)
        for status in (STATUS.UPLOADING, STATUS.UPLOADED):
            self.svc.db.con.execute("UPDATE files SET status = ? WHERE id = ?", (status, fid))
        self.assertEqual(len(self.api.feed), 1)
        self.assertEqual([c["state"] for c in self.changes(cursor)[2]["changes"]], ["on_flickr"])

    def test_a_change_to_a_column_the_apps_never_see_is_not_a_change(self):
        fid = self.file("a.jpg", STATUS.QUEUED)
        self.start()
        number = self.api.feed.number
        self.svc.db.con.execute("UPDATE files SET sha1 = ?, width = 5 WHERE id = ?", (b"x" * 20, fid))
        self.assertEqual(self.api.feed.number, number)

    def test_more_than_a_page_says_more_and_continues(self):
        cursor = self.start()
        with mock.patch.object(changefeed, "PAGE", 2):
            for n in range(5):
                self.file(f"f{n}.jpg", STATUS.QUEUED)
            self.settle()
            seen = []
            for _ in range(3):
                status, _h, body = self.changes(cursor)
                seen += [c["path"] for c in body["changes"]]
                cursor = body["cursor"]
                if "more" not in body:
                    break
        self.assertEqual(seen, [f"photos/f{n}.jpg" for n in range(5)])
        self.assertEqual(len(seen), 5)

    def test_files_of_other_apps_requests_are_left_out(self):
        other = self.token(app="OtherApp")
        cursor = self.start()
        theirs = self.changes(0, token=other, app="OtherApp")[2]["cursor"]
        mine = self.make("Downloads/mine.jpg", photo())
        status, _h, body = self.raw("POST", "/api/v1/uploads", {"files": [{"vol": VOL, "path": mine["path"]}]}, token=self.token_)
        self.assertEqual((status, len(body["accepted"])), (200, 1))
        self.file("watched.jpg", STATUS.QUEUED)
        self.settle()
        self.assertEqual(sorted(c["path"] for c in self.changes(cursor)[2]["changes"]),
                         ["Downloads/mine.jpg", "photos/watched.jpg"])
        self.assertEqual([c["path"] for c in self.changes(theirs, token=other, app="OtherApp")[2]["changes"]],
                         ["photos/watched.jpg"])  # a file another app requested is not theirs to see


class TestHoldAndLoss(Feed):
    def bulk(self, n, sub="bulk"):
        with self.svc.db.transaction() as con:
            did = con.execute("INSERT INTO dirs (folder_id, path) VALUES (?, ?)", (self.folder, sub)).lastrowid
            for i in range(n):
                con.execute("INSERT INTO files (dir_id, name, size, mtime, status, status_t) VALUES (?, ?, 1, 1, ?, ?)",
                            (did, f"b{i}.jpg", STATUS.QUEUED, NOW))

    def test_a_change_is_shown_only_after_it_has_been_held_back(self):
        feed = changefeed.ChangeFeed(lambda *hooks: None)
        with mock.patch.object(changefeed, "HOLD_S", 0.4):
            feed.note(7)
            self.assertEqual(feed.since(0), ([], False, 0))  # noted, but its write may still be committing
            ticket = feed.begin("app")
            began = time.monotonic()
            self.assertEqual(feed.wait(ticket, 0, 5), "changed")
            self.assertGreaterEqual(time.monotonic() - began, 0.3)  # the wait lasted until it was shown
            self.assertEqual(feed.since(0)[0], [7])

    def test_a_reader_never_sees_a_change_before_its_state_is_there(self):
        cursor = self.start()
        with mock.patch.object(changefeed, "HOLD_S", 0.5), mock.patch.object(changefeed, "WAIT_S", 3):
            self.file("a.jpg", STATUS.QUEUED)
            began = time.monotonic()
            status, _h, body = self.changes(cursor)
        self.assertGreaterEqual(time.monotonic() - began, 0.4)
        self.assertEqual([c["state"] for c in body["changes"]], ["queued"])

    def test_a_transaction_too_big_to_follow_resets_every_cursor(self):
        cursor = self.start()
        with mock.patch.object(dbmod, "PENDING_MAX", 3):
            self.bulk(5)
        status, _h, body = self.changes(cursor)
        self.assertEqual((status, body.get("reset")), (200, True))
        fresh = body["cursor"]
        self.file("later.jpg", STATUS.QUEUED)
        self.settle()
        self.assertEqual([c["path"] for c in self.changes(fresh)[2]["changes"]], ["photos/later.jpg"])

    def test_a_waiting_call_is_told_to_reset_when_changes_were_lost(self):
        cursor = self.start()
        with mock.patch.object(changefeed, "WAIT_S", 20):
            t, out = self.in_thread(cursor)
            self.waiting()
            with mock.patch.object(dbmod, "PENDING_MAX", 3):
                self.bulk(5)
            t.join(5)
        self.assertEqual(out["r"][2].get("reset"), True)

    def test_a_transaction_that_fits_is_not_a_loss(self):
        cursor = self.start()
        self.bulk(3)
        self.settle()
        status, _h, body = self.changes(cursor)
        self.assertEqual((status, body.get("reset"), len(body["changes"])), (200, None, 3))

    def test_changes_another_app_cannot_see_do_not_end_a_wait_early(self):
        other = self.token(app="OtherApp")
        cursor = self.start()
        with mock.patch.object(changefeed, "WAIT_S", 20):
            t, out = self.in_thread(cursor)
            self.waiting()
            theirs = self.make("Downloads/theirs.jpg", photo())
            status, _h, body = self.raw("POST", "/api/v1/uploads", {"files": [{"vol": VOL, "path": theirs["path"]}]}, token=other, app="OtherApp")
            self.assertEqual((status, len(body["accepted"])), (200, 1))
            self.settle()
            self.assertTrue(t.is_alive())  # it heard a change it may not see, and kept waiting
            self.file("mine.jpg", STATUS.QUEUED)
            t.join(5)
        self.assertEqual([c["path"] for c in out["r"][2]["changes"]], ["photos/mine.jpg"])


class TestCursors(Feed):
    def test_a_cursor_from_an_earlier_run_and_a_made_up_one_reset(self):
        cursor = self.start()
        for since in ("c_ffffffff_0", "c_ffffffff_5", "c_" + self.api.feed.run + "_999", "banana", "c_a_b_c"):
            status, _h, body = self.changes(since)
            self.assertEqual((status, body), (200, {"reset": True, "cursor": self.api.feed.cursor()}), since)
        self.assertEqual(self.changes(cursor)[0], 200)

    def test_a_cursor_that_fell_off_the_end_resets(self):
        cursor = self.start()
        self.api.feed.max_entries = 3
        for n in range(6):
            self.file(f"f{n}.jpg", STATUS.QUEUED)
        status, _h, body = self.changes(cursor)
        self.assertEqual((status, body.get("reset")), (200, True))
        # a cursor handed out after the loss is good
        self.assertNotIn("reset", self.changes(body["cursor"])[2])

    def test_entries_older_than_seven_days_are_dropped(self):
        cursor = self.start()
        self.file("a.jpg", STATUS.QUEUED)
        self.api.feed.max_age = 0.0
        time.sleep(0.01)
        self.assertEqual(self.changes(cursor)[2].get("reset"), True)

    def test_a_cursor_names_the_run_and_two_runs_differ(self):
        a = changefeed.ChangeFeed(lambda hook: None)
        b = changefeed.ChangeFeed(lambda hook: None)
        self.assertNotEqual(a.run, b.run)
        a.note(1)
        self.assertIsNone(b.check(a.cursor()))
        self.assertEqual(a.check(a.cursor()), 1)

    def test_the_ring_is_capped(self):
        feed = changefeed.ChangeFeed(lambda hook: None, max_entries=100)
        for n in range(1000):
            feed.note(n)
        self.assertEqual(len(feed), 100)
        self.assertEqual(changefeed.MAX_ENTRIES, 100_000)
        self.assertEqual(changefeed.MAX_AGE_S, 7 * 86400)


class TestRules(Feed):
    def test_it_needs_a_token_the_check_permission_and_a_cursor(self):
        self.assertEqual(self.raw("GET", "/api/v1/changes?since=0")[0], 401)
        only_upload = self.token(app="Uploader", wants=("upload",))
        self.assertEqual(self.raw("GET", "/api/v1/changes?since=0", token=only_upload, app="Uploader")[0], 403)
        status, _h, body = self.raw("GET", "/api/v1/changes", token=self.token_)
        self.assertEqual((status, body["error"]), (400, "bad_request"))
        self.assertEqual(self.raw("POST", "/api/v1/changes?since=0", {}, token=self.token_)[0], 405)

    def test_only_three_calls_wait_at_once(self):
        cursor = self.start()
        gate = self.api.waiting
        with gate, gate, gate:
            status, h, body = self.changes(cursor)
        self.assertEqual((status, body["error"]), (429, "slow_down"))
        self.assertIn("Retry-After", h)

    def test_stopping_ends_a_waiting_call(self):
        cursor = self.start()
        with mock.patch.object(changefeed, "WAIT_S", 20):
            t, out = self.in_thread(cursor)
            self.waiting()
            began = time.monotonic()
            self.api.close()
            t.join(5)
        self.assertLess(time.monotonic() - began, 3)
        self.assertEqual(out["r"][2]["changes"], [])

    def test_the_server_has_room_left_for_the_dashboard(self):
        self.assertLessEqual(localapi.MAX_WAITING_CALLS, server.MAX_CONNECTIONS // 2)


if __name__ == "__main__":
    unittest.main()
