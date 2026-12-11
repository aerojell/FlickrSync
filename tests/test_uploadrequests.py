"""Step 9e-2a: upload requests from paired apps (flickrsync/uploadrequests.py), through real services and real HTTP."""
import os
import unittest
from unittest import mock

import support  # noqa: F401

from test_localapi_flickrsync import ApiBase, CLIENT, VOL
from test_services import NOW

from cedarwoodcommon.volumes import VolumeInfo
from flickrsync import scanner, uploadrequests as U
from flickrsync.db import DECISION, MODE, REASON, STATUS


def decisions_double(real, record):
    """Shared decisions with nothing in them, which hand what is recorded to ``record``."""
    return mock.Mock(record=record, shared=real.shared, unreadable=False, poll=lambda *a, **k: 0, dated=lambda *a: None)


class Requests(ApiBase):
    def setUp(self):
        super().setUp()
        self.drive = self.tmp / "drive"
        (self.drive / "Downloads").mkdir(parents=True)
        self.mount = str(self.drive)
        self.svc.volume_for = lambda root: VolumeInfo(VOL, "Test", "NTFS", False, self.mount)
        patch = mock.patch("cedarwoodcommon.volumes.mount_roots", lambda: [self.mount])
        patch.start()
        self.addCleanup(patch.stop)
        self.token_ = self.token()
        self.con = self.svc.db.con

    def make(self, rel, size=2000, mtime=NOW - 5000):
        path = self.drive.joinpath(*rel.split("/"))
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(b"x" * size)
        os.utime(path, (mtime, mtime))
        return {"vol": VOL, "path": rel}

    def post(self, files, token=None, **extra):
        return self.raw("POST", "/api/v1/uploads", {"files": files, **extra}, token=token or self.token_)

    def folder_rows(self):
        return self.con.execute(
            "SELECT o.mode, o.path, d.path, f.name, f.status FROM files f JOIN dirs d ON d.id = f.dir_id "
            "JOIN folders o ON o.id = d.folder_id WHERE o.mode = ?", (MODE.REQUESTED,)).fetchall()


class TestAccepting(Requests):
    def test_files_are_accepted_into_one_hidden_folder_and_wait_to_be_checked(self):
        files = [self.make("Downloads/a.jpg"), self.make("Downloads/sub/b.mp4"), self.make("Downloads/sub/c.png")]
        status, _h, body = self.post(files, note="Selected in Local photo app")
        self.assertEqual(status, 200)
        self.assertEqual((body["accepted"], body["rejected"]), ([0, 1, 2], []))
        self.assertRegex(body["request_id"], r"^r_\d+$")
        rows = sorted(self.folder_rows(), key=lambda r: r[3])
        self.assertEqual([(r[0], r[1], r[2], r[3], r[4]) for r in rows],
                         [(MODE.REQUESTED, self.mount, "Downloads", "a.jpg", STATUS.PENDING),
                          (MODE.REQUESTED, self.mount, "Downloads/sub", "b.mp4", STATUS.PENDING),
                          (MODE.REQUESTED, self.mount, "Downloads/sub", "c.png", STATUS.PENDING)])
        self.assertEqual(self.con.execute("SELECT count(*) FROM folders WHERE mode = ?", (MODE.REQUESTED,)).fetchone()[0], 1)
        self.assertEqual(self.con.execute("SELECT note, n FROM api_requests").fetchone(), ("Selected in Local photo app", 3))

    def test_the_real_size_and_time_are_used_not_the_apps(self):
        f = self.make("Downloads/a.jpg", size=1234, mtime=NOW - 9000)
        f.update(size=1, mtime=1)
        self.post([f])
        self.assertEqual(self.con.execute("SELECT size, mtime FROM files").fetchone(), (1234, NOW - 9000))

    def test_what_cannot_be_uploaded_is_refused_with_its_reason(self):
        ok = self.make("Downloads/a.jpg")
        files = [ok, {"vol": VOL, "path": "Downloads/missing.jpg"}, self.make("Downloads/notes.txt"),
                 self.make("Downloads/empty.jpg", size=0), self.make("Downloads/raw.cr2"),
                 {"vol": "NOT-HERE", "path": "Downloads/a.jpg"}]
        status, _h, body = self.post(files)
        self.assertEqual(status, 200)
        self.assertEqual(body["accepted"], [0])
        self.assertEqual({r["i"]: r["reason"] for r in body["rejected"]},
                         {1: "not_found", 2: "unsupported_format", 3: "empty", 4: "unsupported_format", 5: "not_found"})
        self.assertEqual(len(self.folder_rows()), 1)

    def test_too_large_is_refused(self):
        self.svc.settings.set("max_photo_mb", 1, NOW)
        f = self.make("Downloads/big.jpg", size=(1 << 20) + 1)
        self.assertEqual(self.post([f])[2]["rejected"], [{"i": 0, "reason": "too_large"}])

    def test_files_FlickrSync_already_knows_are_told_what_they_are(self):
        names = {}
        for name, status, cols in [("up.jpg", STATUS.UPLOADED, {"flickr_id": 77}), ("now.jpg", STATUS.UPLOADING, {}),
                                   ("wait.jpg", STATUS.QUEUED, {}), ("rev.jpg", STATUS.REVIEW, {}),
                                   ("copy.jpg", STATUS.SKIPPED, {"reason": REASON.LOCAL_COPY}),
                                   ("big.jpg", STATUS.SKIPPED, {"reason": REASON.TOO_LARGE})]:
            ref = self.make(f"Downloads/{name}")
            st = os.stat(self.drive / "Downloads" / name)
            self.folder = self.con.execute("SELECT id FROM folders WHERE vol = ? AND mode = ?", (VOL, MODE.WATCHED)).fetchone()[0]
            self.con.execute("UPDATE folders SET path = ? WHERE id = ?", (self.mount, self.folder))
            names[name] = (ref, self.file(name, status, size=st.st_size, mtime=int(st.st_mtime), sub="Downloads", **cols))
        status, _h, body = self.post([v[0] for v in names.values()])
        self.assertEqual(body["accepted"], [])
        got = {r["i"]: r for r in body["rejected"]}
        self.assertEqual(got[0], {"i": 0, "reason": "on_flickr", "flickr_id": "77"})
        self.assertEqual([got[i]["reason"] for i in (1, 2, 3, 4, 5)], ["uploading", "queued", "in_review", "skipped", "too_large"])
        self.assertEqual(got[4]["why"], "copy_of_local_file")
        self.assertEqual(len(self.folder_rows()), 0)  # nothing was added

    def test_a_file_deleted_on_flickr_needs_the_apps_word_that_the_user_confirmed(self):
        ref = self.make("Downloads/gone.jpg")
        st = os.stat(self.drive / "Downloads" / "gone.jpg")
        self.con.execute("UPDATE folders SET path = ? WHERE id = ?", (self.mount, self.folder))
        fid = self.file("gone.jpg", STATUS.SKIPPED, size=st.st_size, mtime=int(st.st_mtime), sub="Downloads",
                        reason=REASON.DELETED, flickr_id=5)
        status, _h, body = self.post([ref])
        self.assertEqual(body["rejected"], [{"i": 0, "reason": "deleted_on_flickr", "flickr_id": "5"}])
        self.assertEqual(self.con.execute("SELECT status FROM files WHERE id = ?", (fid,)).fetchone()[0], STATUS.SKIPPED)
        recorded, real = [], self.svc.decisions
        self.svc.decisions = decisions_double(real, lambda *a: recorded.append(a))
        status, _h, body = self.post([ref], even_if_deleted=True)
        self.assertEqual((body["accepted"], body["rejected"]), ([0], []))
        self.assertEqual(self.con.execute("SELECT status FROM files WHERE id = ?", (fid,)).fetchone()[0], STATUS.QUEUED)
        self.assertEqual([(a[1], a[2]) for a in recorded], [(DECISION.UPLOAD_AGAIN, 5)])  # shared like "Upload again"

    def test_a_confirmed_file_that_is_on_flickr_already_is_not_accepted(self):
        ref = self.make("Downloads/gone.jpg")
        st = os.stat(self.drive / "Downloads" / "gone.jpg")
        self.con.execute("UPDATE folders SET path = ? WHERE id = ?", (self.mount, self.folder))
        self.file("gone.jpg", STATUS.SKIPPED, size=st.st_size, mtime=int(st.st_mtime), sub="Downloads",
                  reason=REASON.DELETED, flickr_id=5)
        answer = (200, {"ok": True, "message": "already there", "flickr_id": 9})
        with mock.patch("flickrsync.review.upload_skipped", return_value=answer):
            body = self.post([ref], even_if_deleted=True)[2]
        self.assertEqual(body["accepted"], [])
        self.assertEqual(body["rejected"], [{"i": 0, "reason": "on_flickr", "flickr_id": "9"}])

    def test_a_confirmation_that_cannot_be_shared_or_read_changes_nothing(self):
        ref = self.make("Downloads/gone.jpg")
        st = os.stat(self.drive / "Downloads" / "gone.jpg")
        self.con.execute("UPDATE folders SET path = ? WHERE id = ?", (self.mount, self.folder))
        fid = self.file("gone.jpg", STATUS.SKIPPED, size=st.st_size, mtime=int(st.st_mtime), sub="Downloads", reason=REASON.DELETED)

        def boom(*a):
            raise OSError("shared folder gone")
        real = self.svc.decisions
        self.svc.decisions = decisions_double(real, boom)
        self.assertEqual(self.post([ref], even_if_deleted=True)[2]["rejected"][0]["reason"], "deleted_on_flickr")
        recorded = []
        self.svc.decisions = decisions_double(real, lambda *a: recorded.append(a))
        with mock.patch("flickrsync.review._fingerprint", lambda *a: None):  # the file can't be read just now
            self.assertEqual(self.post([ref], even_if_deleted=True)[2]["rejected"][0]["reason"], "deleted_on_flickr")
        self.con.execute("UPDATE files SET status = ?, reason = NULL WHERE id = ?", (STATUS.QUEUED, fid))
        self.assertEqual(self.post([ref], even_if_deleted=True)[2]["rejected"][0]["reason"], "queued")
        self.assertEqual(recorded, [])  # nothing was shared in any of these
        self.assertEqual(self.con.execute("SELECT status FROM files WHERE id = ?", (fid,)).fetchone()[0], STATUS.QUEUED)

    def test_only_a_limited_number_of_deleted_files_is_confirmed_in_one_call(self):
        with mock.patch.object(U, "MAX_CONFIRMED_PER_CALL", 0):
            ref = self.make("Downloads/gone.jpg")
            st = os.stat(self.drive / "Downloads" / "gone.jpg")
            self.con.execute("UPDATE folders SET path = ? WHERE id = ?", (self.mount, self.folder))
            self.file("gone.jpg", STATUS.SKIPPED, size=st.st_size, mtime=int(st.st_mtime), sub="Downloads", reason=REASON.DELETED)
            self.assertEqual(self.post([ref], even_if_deleted=True)[2]["rejected"][0]["reason"], "deleted_on_flickr")

    def test_asking_again_for_a_changed_file_reads_it_again(self):
        ref = self.make("Downloads/a.jpg", size=100)
        self.post([ref])
        self.con.execute("UPDATE files SET status = ?", (STATUS.UPLOADED,))
        self.make("Downloads/a.jpg", size=200, mtime=NOW - 100)
        status, _h, body = self.post([ref])
        self.assertEqual(body["accepted"], [0])
        self.assertEqual(self.con.execute("SELECT count(*), size, status FROM files").fetchone(), (1, 200, STATUS.PENDING))

    def test_bad_requests(self):
        for body in ({}, {"files": []}, {"files": "x"}, {"files": [{"vol": VOL}]},
                     {"files": [{"vol": VOL, "path": "../x.jpg"}]}, {"files": [{"vol": VOL, "path": "a.jpg"}], "note": 5},
                     {"files": [{"vol": VOL, "path": "a.jpg"}], "even_if_deleted": "yes"}):
            self.assertEqual(self.raw("POST", "/api/v1/uploads", body, token=self.token_)[0], 400, body)
        with mock.patch.object(U, "MAX_FILES_PER_CALL", 2):
            self.assertEqual(self.post([self.make(f"Downloads/{i}.jpg") for i in range(3)])[0], 413)
        self.assertEqual(self.folder_rows(), [])

    def test_a_check_only_app_cannot_request(self):
        token = self.token(wants=("check",), app="OtherApp")
        status, _h, body = self.raw("POST", "/api/v1/uploads", {"files": [self.make("Downloads/a.jpg")]}, token=token, app="OtherApp")
        self.assertEqual((status, body["error"]), (403, "not_allowed"))
        self.assertEqual(self.folder_rows(), [])
        self.assertEqual(self.raw("POST", "/api/v1/uploads", {"files": []})[0], 401)

    def test_one_app_can_have_only_so_many_waiting(self):
        with mock.patch.object(U, "MAX_WAITING_PER_APP", 2):
            self.assertEqual(self.post([self.make("Downloads/1.jpg"), self.make("Downloads/2.jpg")])[0], 200)
            status, _h, body = self.post([self.make("Downloads/3.jpg")])
            self.assertEqual((status, body["error"]), (409, "too_many_waiting"))
        self.assertEqual(len(self.folder_rows()), 2)

    def test_requests_while_uploads_are_paused_wait(self):
        self.svc.user_paused = True
        self.assertEqual(self.post([self.make("Downloads/a.jpg")])[2]["accepted"], [0])

    def test_setup_not_finished_is_409(self):
        with mock.patch("flickrsync.views.status", lambda s: {"kind": "setup"}):
            status, _h, body = self.post([self.make("Downloads/a.jpg")])
        self.assertEqual((status, body["error"]), (409, "not_ready"))
        self.assertEqual(self.folder_rows(), [])


class TestThePlaceItLives(Requests):
    def test_nothing_lists_the_drive(self):
        """The hidden folder is rooted at the drive, so a scan of it would index everything on the drive."""
        self.post([self.make("Downloads/a.jpg")])
        self.make("Downloads/other.jpg")  # old enough to be indexed by a scan
        self.make("Watched/w.jpg")
        jobs = self.svc.jobs
        jobs.stopping = lambda: False  # the test's engine is stopped, which would end every scan before it began
        watched = scanner.add_folder(self.svc.db, str(self.drive / "Watched"), MODE.WATCHED, NOW)
        jobs.scan(NOW)
        jobs.scan_full(NOW + 7 * 3600)
        self.assertEqual(self.con.execute("SELECT count(*) FROM files f JOIN dirs d ON d.id = f.dir_id WHERE d.folder_id = ?",
                                          (watched,)).fetchone()[0], 1)  # the scan did run: it found the watched folder's file
        self.assertEqual([r[3] for r in self.folder_rows()], ["a.jpg"])  # and left the rest of the drive alone

    def test_a_watched_folder_can_be_added_inside_it(self):
        self.post([self.make("Downloads/a.jpg")])
        fid = scanner.add_folder(self.svc.db, str(self.drive / "Downloads"), MODE.WATCHED, NOW)
        self.assertTrue(fid)

    def test_it_is_not_listed_as_a_folder_nor_shared_nor_counted(self):
        from flickrsync import views
        self.post([self.make("Downloads/a.jpg")])
        self.assertEqual([f["id"] for f in views.folders_section(self.svc)], [self.folder])
        self.assertEqual(self.svc.jobs.db.con.execute(
            "SELECT count(*) FROM folders WHERE vol IS NOT NULL AND mode != ?", (MODE.REQUESTED,)).fetchone()[0], 1)

    def test_a_full_rescan_after_a_restore_leaves_it_alone(self):
        from flickrsync import recovery
        self.post([self.make("Downloads/a.jpg")])
        self.con.execute("DELETE FROM folders WHERE mode = ?", (MODE.WATCHED,))  # the folder of the test's own set-up
        recovery.request_full_rescan(self.svc.db)
        self.assertEqual(self.con.execute("SELECT scan_t IS NULL FROM folders WHERE mode = ?", (MODE.REQUESTED,)).fetchone()[0], 0)
        self.assertFalse(recovery.rescan_pending(self.svc.db))
        self.con.execute("UPDATE folders SET scan_t = NULL WHERE mode = ?", (MODE.REQUESTED,))  # even if it were unset
        self.assertFalse(recovery.rescan_pending(self.svc.db))

    def test_a_folder_that_is_already_the_drive_root_is_used(self):
        self.con.execute("UPDATE folders SET path = ? WHERE id = ?", (self.mount, self.folder))
        self.post([self.make("Downloads/a.jpg")])
        self.assertEqual(self.folder_rows(), [])
        self.assertEqual(self.con.execute("SELECT count(*) FROM files WHERE dir_id IN "
                                          "(SELECT id FROM dirs WHERE folder_id = ?)", (self.folder,)).fetchone()[0], 1)


class TestFoldersAndDrives(Requests):
    def test_the_drive_root_can_be_added_after_a_request_and_keeps_the_files(self):
        self.post([self.make("Downloads/a.jpg")])
        fid = scanner.add_folder(self.svc.db, self.mount, MODE.WATCHED, NOW)
        self.assertEqual(self.con.execute("SELECT mode, scan_t FROM folders WHERE id = ?", (fid,)).fetchone(), (MODE.WATCHED, None))
        self.assertEqual(self.con.execute("SELECT count(*) FROM folders WHERE path = ?", (self.mount,)).fetchone()[0], 1)
        self.assertEqual(self.con.execute("SELECT count(*) FROM files f JOIN dirs d ON d.id = f.dir_id WHERE d.folder_id = ?",
                                          (fid,)).fetchone()[0], 1)
        self.assertEqual(self.folder_rows(), [])  # it is no longer the hidden kind

    def test_a_drive_that_takes_over_a_letter_takes_over_its_hidden_row(self):
        self.post([self.make("Downloads/a.jpg")])
        self.svc.volume_for = lambda root: VolumeInfo("NEW-VOL", "Other", "NTFS", False, self.mount)
        status, _h, body = self.post([self.make("Downloads/b.jpg")])
        self.assertEqual((status, body["accepted"]), (200, []))  # the new drive's id isn't the one the app named
        self.assertEqual(self.con.execute("SELECT count(*) FROM folders WHERE mode = ?", (MODE.REQUESTED,)).fetchone()[0], 1)
        status, _h, body = self.raw("POST", "/api/v1/uploads", {"files": [{"vol": "NEW-VOL", "path": "Downloads/b.jpg"}]},
                                    token=self.token_)
        self.assertEqual((status, body["accepted"]), (200, [0]))
        self.assertEqual(self.con.execute("SELECT vol FROM folders WHERE mode = ?", (MODE.REQUESTED,)).fetchall(), [("NEW-VOL",)])

    def test_a_file_that_leaves_the_index_is_let_go_by_its_request_and_its_number_is_not_reused_for_it(self):
        rid = self.post([self.make("Downloads/a.jpg")])[2]["request_id"]
        fid = self.con.execute("SELECT id FROM files").fetchone()[0]
        scanner.retire(self.con, "f.id = ?", (fid,), NOW)
        self.assertIsNone(self.con.execute("SELECT file_id FROM api_request_files").fetchone()[0])
        other = self.file("other.jpg", STATUS.UPLOADED, flickr_id=99)  # may take the freed number
        self.assertNotEqual(self.raw("GET", "/api/v1/uploads/" + rid, token=self.token_)[2]["files"][0].get("flickr_id"), "99")
        self.assertIsNotNone(other)
        row = self.svc.local_api.requests.section()[0]
        self.assertEqual((row["gone"], row["uploaded"]), (1, 0))

    def test_the_hidden_folders_drive_is_offline_while_its_files_wait_and_it_is_not_there(self):
        self.post([self.make("Downloads/a.jpg")])
        hid = self.con.execute("SELECT id FROM folders WHERE mode = ?", (MODE.REQUESTED,)).fetchone()[0]
        jobs = self.svc.jobs
        jobs.stopping = lambda: False
        with mock.patch("flickrsync.jobs.os.path.isdir", lambda p: False):
            jobs.scan(NOW)
        self.assertIn(hid, jobs.offline)
        jobs.scan(NOW)
        self.assertNotIn(hid, jobs.offline)
        self.con.execute("UPDATE files SET status = ?", (STATUS.UPLOADED,))  # nothing waits: the drive isn't asked
        with mock.patch("flickrsync.jobs.os.path.isdir", lambda p: self.fail("a drive with nothing to do was asked")):
            jobs.scan(NOW)

    def test_the_other_places_that_list_folders_leave_it_out(self):
        from flickrsync import drives
        self.post([self.make("Downloads/a.jpg"), self.make("Downloads/b.jpg")])
        hid = self.con.execute("SELECT id FROM folders WHERE mode = ?", (MODE.REQUESTED,)).fetchone()[0]
        indexes = drives.DriveIndexes(self.svc.drive_folder, self.svc.me, self.svc.work)
        self.assertEqual(indexes.signature(self.svc.db, VOL), "0:0:0")  # its files aren't in the drive's file list
        self.file("w.jpg", STATUS.UPLOADED, size=7, mtime=3)
        self.assertEqual(indexes.signature(self.svc.db, VOL), "1:7:3")  # a watched folder's file is (the test can fail)
        self.assertNotIn(hid, [p[0] for p in self.svc.local_apps._places()])  # nor do other apps' moves reach it
        self.svc.is_removable = lambda path: True
        self.assertFalse(self.svc._app_allowed(str(self.drive / "Downloads")))  # it doesn't make the drive "ours"
        self.con.execute("UPDATE folders SET path = ? WHERE id = ?", (str(self.drive / "Downloads"), self.folder))
        self.assertTrue(self.svc._app_allowed(str(self.drive / "Downloads")))  # a folder the user added does

    def test_a_changed_file_in_a_watched_folder_is_left_to_that_folder(self):
        ref = self.make("Downloads/a.jpg", size=100)
        self.con.execute("UPDATE folders SET path = ? WHERE id = ?", (self.mount, self.folder))
        self.file("a.jpg", STATUS.UPLOADED, size=50, mtime=1, sub="Downloads")  # the record is of an older version
        status, _h, body = self.post([ref])
        self.assertEqual((body["accepted"], body["rejected"]), ([], [{"i": 0, "reason": "queued"}]))
        self.assertEqual(self.folder_rows(), [])


class TestPathsAndGate(Requests):
    def test_a_path_piece_that_leads_off_the_drive_is_refused_on_windows(self):
        with mock.patch.object(U.sys, "platform", "win32"):
            for bad in ("C:/Users/x.jpg", "Downloads/a.jpg:stream", "Downloads/a?.jpg", "Downloads/a|b.jpg"):
                self.assertFalse(U._valid_path(bad), bad)
            self.assertTrue(U._valid_path("Downloads/a b (1).jpg"))
        with mock.patch.object(U.sys, "platform", "linux"):
            self.assertTrue(U._valid_path("Downloads/a:b.jpg"))  # legal there

    def test_a_path_that_resolves_off_the_drive_is_not_found(self):
        outside = self.tmp / "outside.jpg"
        outside.write_bytes(b"x" * 10)
        with mock.patch("os.path.commonpath", side_effect=ValueError):  # what Windows says for another drive
            self.assertEqual(self.post([self.make("Downloads/a.jpg")])[2]["rejected"], [{"i": 0, "reason": "not_found"}])

    def test_a_second_request_at_the_same_moment_is_told_to_slow_down(self):
        with self.svc.local_api.accepting:
            status, _h, body = self.post([self.make("Downloads/a.jpg")])
        self.assertEqual((status, body["error"]), (429, "slow_down"))
        self.assertEqual(self.folder_rows(), [])

    def test_delete_exists_only_for_the_apps_api(self):
        self.assertEqual(self.raw("DELETE", "/api/pause", token=self.token_)[0], 405)

    def test_the_dashboards_cancel_route(self):
        rid = int(self.post([self.make("Downloads/a.jpg")])[2]["request_id"][2:])
        route = self.svc.dashboard.posts["/api/requests/cancel"]
        self.assertEqual(route({})[0], 400)
        self.assertEqual(route({"id": rid}), (200, {"ok": True, "cancelled": 1}))
        self.assertEqual(self.folder_rows(), [])


class TestStateAndCancel(Requests):
    def request(self, *names):
        status, _h, body = self.post([self.make(f"Downloads/{n}") for n in names])
        self.assertEqual(status, 200)
        return body["request_id"]

    def test_the_states_of_a_request(self):
        rid = self.request("a.jpg", "b.jpg", "c.jpg")
        self.con.execute("UPDATE files SET status = ?, flickr_id = 9 WHERE name = 'a.jpg'", (STATUS.UPLOADED,))
        self.con.execute("UPDATE files SET status = ? WHERE name = 'b.jpg'", (STATUS.UPLOADING,))
        status, _h, body = self.raw("GET", "/api/v1/uploads/" + rid, token=self.token_)
        self.assertEqual(status, 200)
        self.assertEqual(body["request_id"], rid)
        states = [(f["i"], f["state"]) for f in body["files"]]
        self.assertEqual(states, [(0, "on_flickr"), (1, "uploading"), (2, "queued")])
        self.assertEqual(body["files"][0]["flickr_id"], "9")

    def test_an_app_sees_and_cancels_only_its_own(self):
        rid = self.request("a.jpg")
        other = self.token(app="OtherApp")
        for method in ("GET", "DELETE"):
            status, _h, body = self.raw(method, "/api/v1/uploads/" + rid, token=other, app="OtherApp")
            self.assertEqual((status, body["error"]), (404, "not_found"), method)
        self.assertEqual(self.raw("GET", "/api/v1/uploads/r_999", token=self.token_)[0], 404)
        self.assertEqual(self.raw("GET", "/api/v1/uploads/nonsense", token=self.token_)[0], 404)
        self.assertEqual(len(self.folder_rows()), 1)

    def test_cancel_takes_off_what_has_not_started(self):
        rid = self.request("a.jpg", "b.jpg", "c.jpg", "d.jpg")
        self.con.execute("UPDATE files SET status = ? WHERE name = 'a.jpg'", (STATUS.UPLOADING,))
        self.con.execute("UPDATE files SET status = ? WHERE name = 'b.jpg'", (STATUS.UPLOADED,))
        self.con.execute("UPDATE files SET status = ? WHERE name = 'c.jpg'", (STATUS.QUEUED,))
        status, _h, body = self.raw("DELETE", "/api/v1/uploads/" + rid, token=self.token_)
        self.assertEqual((status, body["cancelled"]), (200, 2))  # c (queued) and d (waiting to be checked)
        self.assertEqual(sorted(r[3] for r in self.folder_rows()), ["a.jpg", "b.jpg"])
        _s, _h, body = self.raw("GET", "/api/v1/uploads/" + rid, token=self.token_)
        self.assertEqual([(f["i"], f["state"], f.get("reason")) for f in body["files"]],
                         [(0, "uploading", None), (1, "on_flickr", None), (2, "unknown", "cancelled"), (3, "unknown", "cancelled")])
        self.assertEqual(self.raw("DELETE", "/api/v1/uploads/" + rid, token=self.token_)[2]["cancelled"], 0)

    def test_cancel_never_touches_a_file_in_a_folder_the_user_watches(self):
        self.con.execute("UPDATE folders SET path = ? WHERE id = ?", (self.mount, self.folder))
        rid = self.request("a.jpg")  # goes into the watched folder, which is the drive's root
        self.assertEqual(self.raw("DELETE", "/api/v1/uploads/" + rid, token=self.token_)[2]["cancelled"], 0)
        self.assertEqual(self.con.execute("SELECT count(*) FROM files").fetchone()[0], 1)

    def test_the_dashboard_can_cancel_any_request(self):
        rid = self.request("a.jpg", "b.jpg")
        r = self.svc.local_api.requests
        self.assertEqual(r.cancel_request(int(rid[2:])), 2)
        self.assertEqual(self.folder_rows(), [])

    def test_revoking_an_app_cancels_its_waiting_files_and_forgets_its_requests(self):
        self.request("a.jpg", "b.jpg")
        self.con.execute("UPDATE files SET status = ? WHERE name = 'a.jpg'", (STATUS.UPLOADED,))
        self.assertTrue(self.svc.local_api.revoke(CLIENT))
        self.assertEqual([r[3] for r in self.folder_rows()], ["a.jpg"])
        self.assertEqual(self.con.execute("SELECT count(*) FROM api_requests").fetchone()[0], 0)
        self.assertEqual(self.con.execute("SELECT count(*) FROM api_request_files").fetchone()[0], 0)

    def test_the_folders_tab_rows(self):
        rid = self.request("a.jpg", "b.jpg", "c.jpg", "d.jpg")
        self.con.execute("UPDATE files SET status = ?, flickr_id = 1 WHERE name = 'a.jpg'", (STATUS.UPLOADED,))
        self.con.execute("UPDATE files SET status = ?, reason = ? WHERE name = 'b.jpg'", (STATUS.SKIPPED, REASON.ON_FLICKR))
        self.con.execute("UPDATE files SET status = ? WHERE name = 'c.jpg'", (STATUS.REVIEW,))
        got = self.svc.local_api.requests.section()
        self.assertEqual(len(got), 1)
        row = got[0]
        self.assertEqual((row["id"], row["app"], row["files"], row["uploaded"], row["on_flickr"], row["review"], row["waiting"]),
                         (int(rid[2:]), "Local photo app", 4, 1, 1, 1, 1))
        self.assertEqual(row["where"], os.path.join(self.mount, "Downloads"))
        from flickrsync import views
        self.assertEqual(views.all_sections(self.svc)["requests"][0]["id"], row["id"])

    def test_a_request_with_nothing_accepted_is_not_listed(self):
        status, _h, body = self.post([{"vol": VOL, "path": "Downloads/none.jpg"}])
        self.assertEqual((body["request_id"], body["accepted"]), (None, []))
        self.assertEqual(self.svc.local_api.requests.section(), [])
        self.assertEqual(self.con.execute("SELECT count(*) FROM api_requests").fetchone()[0], 0)  # nothing is kept


class TestHousekeeping(Requests):
    def test_finished_requests_are_forgotten_after_a_week_and_files_after_a_year(self):
        rid = int(self.post([self.make("Downloads/a.jpg"), self.make("Downloads/b.jpg")])[2]["request_id"][2:])
        r = self.svc.local_api.requests
        self.con.execute("UPDATE files SET status = ?, status_t = ? WHERE name = 'a.jpg'", (STATUS.UPLOADED, NOW))
        r.purge(NOW + 30 * 86400)
        self.assertEqual(self.con.execute("SELECT count(*) FROM api_requests").fetchone()[0], 1)  # b.jpg still waits
        self.con.execute("UPDATE files SET status = ?, status_t = ? WHERE name = 'b.jpg'", (STATUS.SKIPPED, NOW))
        self.con.execute("UPDATE files SET reason = ? WHERE name = 'b.jpg'", (REASON.EMPTY,))
        r.purge(NOW + 6 * 86400)
        self.assertEqual(self.con.execute("SELECT count(*) FROM api_requests").fetchone()[0], 1)  # not yet a week
        r.purge(NOW + 8 * 86400 + 5000)
        self.assertEqual(self.con.execute("SELECT count(*) FROM api_requests").fetchone()[0], 0)
        self.assertEqual(len(self.folder_rows()), 2)
        r.purge(NOW + 366 * 86400)
        self.assertEqual(self.folder_rows(), [])
        self.assertEqual(self.con.execute("SELECT count(*) FROM dirs WHERE folder_id IN (SELECT id FROM folders WHERE mode = ?)",
                                          (MODE.REQUESTED,)).fetchone()[0], 0)
        self.assertEqual(rid, 1)


class TestPurgeRules(Requests):
    def test_a_file_with_a_problem_does_not_keep_its_request_for_ever(self):
        self.post([self.make("Downloads/a.jpg")])
        self.con.execute("UPDATE files SET status = ?", (STATUS.PROBLEM,))
        self.svc.local_api.requests.purge(NOW + 8 * 86400 + 5000)
        self.assertEqual(self.con.execute("SELECT count(*) FROM api_requests").fetchone()[0], 0)

    def test_any_request_is_forgotten_after_ninety_days(self):
        self.post([self.make("Downloads/a.jpg")])  # still waiting, say its drive never came back
        self.svc.local_api.requests.purge(NOW + 30 * 86400)
        self.assertEqual(self.con.execute("SELECT count(*) FROM api_requests").fetchone()[0], 1)
        self.svc.local_api.requests.purge(NOW + 91 * 86400)
        self.assertEqual(self.con.execute("SELECT count(*) FROM api_requests").fetchone()[0], 0)


if __name__ == "__main__":
    unittest.main()
