"""Step 9b: the dashboard's read-only data (views.py) and its routes (api.py), through real services and real HTTP."""
import csv
import http.client
import io
import json
import os
import time
import unittest

import support  # noqa: F401  (makes the repository importable)

from test_services import Base, NOW, NSID

from unittest import mock

from flickrsync import drivespace, setuptab, stats, views
from flickrsync.db import WHY, EVENT, HOW, LEVEL, MODE, REASON, STATUS


class Data(Base):
    """Services with a few folders and files in the database."""

    def setUp(self):
        super().setUp()
        self.svc = self.build()
        self.con = self.svc.db.con
        self.watched = self.folder("/w/photos", MODE.WATCHED, scan_t=NOW - 60)
        self.once = self.folder("/o/archive", MODE.ONCE, scan_t=NOW - 100)
        self.fresh = self.folder("/n/new", MODE.WATCHED, scan_t=None)

    def folder(self, path, mode, scan_t):
        cur = self.con.execute("INSERT INTO folders (path, vol, mode, added_t, scan_t) VALUES (?,?,?,?,?)",
                               (path, None, mode, NOW - 1000, scan_t))
        return cur.lastrowid

    def file(self, folder, name, status, *, reason=None, how=None, flickr_id=None, peer=None, t=NOW, sub=""):
        row = self.con.execute("SELECT id FROM dirs WHERE folder_id = ? AND path = ?", (folder, sub)).fetchone()
        dir_id = row[0] if row else self.con.execute("INSERT INTO dirs (folder_id, path) VALUES (?,?)",
                                                     (folder, sub)).lastrowid
        return self.con.execute(
            "INSERT INTO files (dir_id, name, size, mtime, status, status_t, reason, how, flickr_id, peer) "
            "VALUES (?,?,?,?,?,?,?,?,?,?)", (dir_id, name, 1000, 1, status, t, reason, how, flickr_id, peer)).lastrowid


class TestOverview(Data):
    def test_totals_come_from_the_counters(self):
        f = self.file
        f(self.watched, "a.jpg", STATUS.UPLOADED)
        f(self.watched, "b.jpg", STATUS.SKIPPED, reason=REASON.ON_FLICKR, how=HOW.exact)
        f(self.watched, "c.jpg", STATUS.SKIPPED, reason=REASON.BY_OTHER, peer="x")
        f(self.watched, "d.jpg", STATUS.SKIPPED, reason=REASON.EMPTY)
        f(self.once, "e.jpg", STATUS.REVIEW)
        f(self.once, "f.jpg", STATUS.QUEUED)
        f(self.once, "g.jpg", STATUS.PROBLEM)
        self.assertEqual(views.totals(self.svc),
                         dict(uploaded=1, on_flickr=2, skipped=1, review=1, waiting=1, problems=1))

    def test_status_follows_the_state_of_the_app(self):
        self.assertEqual(views.status(self.svc)["kind"], "reading")  # logged in, library not read
        self.svc.catalog.set_meta("full_read_t", NOW)
        self.assertTrue(self.svc.catalog.ready)
        self.assertEqual(views.status(self.svc)["text"], "Running · looking for files in a new folder")
        self.svc.set_user_pause(True)
        st = views.status(self.svc)
        self.assertEqual(st["kind"], "paused")
        self.assertIn("paused", st["text"])
        self.assertTrue(views.app_section(self.svc)["user_paused"])
        self.svc.set_user_pause(False)
        self.assertEqual(views.status(self.svc)["kind"], "running")

    def test_setup_not_finished_without_a_login(self):
        self.svc.close()
        self.login = False
        (self.data / "login.json").unlink()
        self.svc = self.build()
        self.assertEqual(views.status(self.svc), {"kind": "setup", "text": "Setup not finished"})

    def test_overview_is_json_and_stable_between_polls(self):
        a = views.overview_section(self.svc, NOW)
        b = views.overview_section(self.svc, NOW + 30)
        self.assertEqual(json.dumps(a, sort_keys=True), json.dumps(b, sort_keys=True))  # nothing but real changes
        self.assertEqual(a["computers"][0]["me"], True)
        self.assertEqual(a["folders_summary"]["watched"], 2)
        self.assertEqual(a["folders_summary"]["once"], 1)

    def test_folders_waiting_for_review_are_counted_not_named(self):
        self.assertEqual(views.overview_section(self.svc, NOW)["folders_summary"]["review"], dict(once=0, watched=0))
        self.file(self.once, "e.jpg", STATUS.REVIEW)
        fs = views.overview_section(self.svc, NOW)["folders_summary"]
        self.assertEqual(fs["review"], dict(once=1, watched=0))
        self.assertNotIn("review", [a["state"] for a in fs["attention"]])

    def test_a_folder_counts_for_review_whatever_its_state(self):
        self.file(self.watched, "a.jpg", STATUS.REVIEW)
        self.file(self.once, "b.jpg", STATUS.REVIEW)
        self.file(self.once, "c.jpg", STATUS.QUEUED)  # so it is uploading, and named as that too
        fs = views.overview_section(self.svc, NOW)["folders_summary"]
        self.assertEqual(fs["review"], dict(once=1, watched=1))
        self.assertIn("uploading", [a["state"] for a in fs["attention"]])

    def test_folders_past_the_sixth_are_counted(self):
        self.assertEqual(views.overview_section(self.svc, NOW)["folders_summary"]["more"], 0)
        for i in range(7):
            self.folder("/s/%d" % i, MODE.WATCHED, scan_t=None)
        fs = views.overview_section(self.svc, NOW)["folders_summary"]
        self.assertEqual(len(fs["attention"]), 6)
        self.assertEqual(fs["more"], 2)  # the seven, and the unscanned one from setUp

    def test_this_computers_card_carries_the_upload_level(self):
        self.assertIsNone(views.computers(self.svc, NOW)[0]["parallel_now"])  # nothing is uploading
        up = mock.Mock()
        up.level_now.return_value = (3, 1139.6)
        with mock.patch.object(self.svc, "uploader", up):
            self.assertEqual(views.computers(self.svc, NOW)[0]["parallel_now"], {"level": 3, "per_hour": 1140})

    def test_overview_once_the_library_has_been_read(self):
        self.svc.catalog.set_meta("full_read_t", NOW)
        self.svc.catalog.set_meta("changed_t", NOW - 5)
        lib = views.overview_section(self.svc, NOW)["library"]
        self.assertEqual((lib["ready"], lib["changed_t"], lib["full_read_t"]), (True, NOW - 5, NOW))

    def test_other_computers_come_from_their_heartbeats(self):
        from flickrcommon import exchange
        from flickrsync.shared import PeerInfo
        hb = exchange.Heartbeat("b" * 32, "Laptop", NOW - 30, "running", "9.9.9")
        self.svc.peer_info = [PeerInfo(hb=hb, calls_hour=12, allowance=900, finish_t=NOW + 3600)]
        rows = views.computers(self.svc, NOW)
        self.assertEqual([r["name"] for r in rows][1:], ["Laptop"])
        self.assertEqual((rows[1]["online"], rows[1]["calls_hour"], rows[1]["version"]), (True, 12, "9.9.9"))

    def test_lists(self):
        f = self.file(self.watched, "up.jpg", STATUS.UPLOADED, flickr_id=555, t=NOW - 5)
        bad = self.file(self.watched, "bad.jpg", STATUS.PROBLEM, t=NOW - 9)
        self.con.execute("INSERT INTO events (t, level, code, file_id, detail) VALUES (?,?,?,?,?)",
                         (NOW, LEVEL.ERROR, EVENT.UPLOAD_PROBLEM, bad, "Flickr said no"))
        self.con.execute("INSERT INTO events (t, level, code, file_id, detail) VALUES (?,?,?,?,?)",
                         (NOW - 1, LEVEL.INFO, EVENT.MOVED_BY_APP, None, "Organizer: x"))
        recent = views.recent_uploads(self.svc)
        self.assertEqual(recent[0]["url"], f"https://www.flickr.com/photos/{NSID}/555")
        probs = views.problem_list(self.svc)
        self.assertEqual(probs["files"][0]["message"], "Flickr said no")
        act = views.activity(self.svc)
        self.assertEqual(act[1]["level"], "error")  # newest first
        self.assertIn("Organizer: x", act[0]["text"])
        self.assertTrue(f)

    def test_recent_uploads_say_when_a_file_was_converted_or_is_a_live_photo_clip(self):
        f = self.file
        f(self.watched, "IMG_1.HEIC", STATUS.UPLOADED, t=NOW - 1)
        f(self.watched, "IMG_1.MOV", STATUS.UPLOADED, t=NOW - 2)  # a still of the same name is beside it
        f(self.watched, "img_2.jpeg", STATUS.PENDING)
        f(self.watched, "IMG_2.mov", STATUS.UPLOADED, t=NOW - 3)  # a still in another case, not yet uploaded
        f(self.watched, "holiday.mov", STATUS.UPLOADED, t=NOW - 4)  # a video on its own
        f(self.watched, "IMG_3.MOV", STATUS.UPLOADED, t=NOW - 5)  # the same name, but in another folder
        f(self.once, "IMG_3.jpg", STATUS.UPLOADED, t=NOW - 6)
        f(self.watched, "IMG_4.MOV", STATUS.UPLOADED, t=NOW - 7)  # a photo whose name only starts the same
        f(self.watched, "IMG_4_edit.jpg", STATUS.UPLOADED, t=NOW - 8)
        f(self.watched, "100%_a.mov", STATUS.UPLOADED, t=NOW - 9)  # characters that are special to a LIKE
        f(self.watched, "100x_a.jpg", STATUS.UPLOADED, t=NOW - 10)
        notes = {r["name"]: r["note"] for r in views.recent_uploads(self.svc)}
        self.assertEqual(notes["IMG_1.HEIC"], "converted to JPEG")
        self.assertEqual(notes["IMG_1.MOV"], "Live Photo clip")
        self.assertEqual(notes["IMG_2.mov"], "Live Photo clip")
        for name in ("holiday.mov", "IMG_3.MOV", "IMG_4.MOV", "100%_a.mov", "IMG_3.jpg", "IMG_4_edit.jpg"):
            self.assertEqual(notes[name], "", name)

    def test_lists_are_cached_for_fifteen_seconds(self):
        cache = views.ListsCache(ttl=15)
        first = cache.get(self.svc, 100)
        self.file(self.watched, "new.jpg", STATUS.UPLOADED, flickr_id=1)
        self.assertIs(cache.get(self.svc, 110), first)
        self.assertIsNot(cache.get(self.svc, 116), first)


class TestHeaderAndComputersCard(Data):
    """Decision #189: memory and CPU for the header, and the Computers card's synced time and Drive-space note."""

    def test_cpu_is_a_whole_percent_of_the_whole_computer_and_is_measured_every_five_seconds(self):
        t, cpu = [100.0], [10.0]
        load = views.ProcessLoad(clock=lambda: t[0], cpu=lambda: cpu[0], cores=4)
        self.assertIsNone(load.percent())  # nothing measured yet
        t[0], cpu[0] = 102.0, 12.0
        self.assertIsNone(load.percent())  # under 5 seconds: not measured
        t[0], cpu[0] = 110.0, 14.0  # 4 s of CPU in 10 s on 4 cores
        self.assertEqual(load.percent(), 10)
        t[0], cpu[0] = 112.0, 99.0
        self.assertEqual(load.percent(), 10)  # still the last figure
        t[0], cpu[0] = 120.0, 140.0  # more than the machine has: held at 100
        self.assertEqual(load.percent(), 100)

    def test_resources_section_gives_memory_in_whole_mb(self):
        with mock.patch("flickrsync.views.memory.used_bytes", return_value=96 * (1 << 20) + 1000):
            self.assertEqual(views.resources_section(self.svc)["memory_mb"], 96)
        with mock.patch("flickrsync.views.memory.used_bytes", return_value=None):
            self.assertIsNone(views.resources_section(self.svc)["memory_mb"])
        self.assertIn("cpu_pct", views.resources_section(self.svc))

    def test_an_uploading_folder_carries_its_time_left_and_the_overview_does_not(self):
        self.file(self.once, "a.jpg", STATUS.QUEUED)
        self.file(self.watched, "b.jpg", STATUS.QUEUED)
        self.svc.estimate = stats.Estimate(now=NOW, state=stats.READY, folder_s={self.once: 5400.4, self.watched: 60.0})
        left = {f["id"]: f["left_s"] for f in views.folders_section(self.svc)}
        self.assertEqual((left[self.once], left[self.watched]), (5400, None))  # only an uploading folder
        self.assertNotIn("folder_s", views.estimate_section(self.svc.estimate))

    def test_a_date_is_given_only_with_history_and_an_hour_of_uploading_left(self):
        def own(**kw):
            self.svc.estimate = stats.Estimate(now=NOW, left_n=14, wall_s=9e4, finish_t=NOW + 90000, **kw)
            row = views.computers(self.svc, NOW)[0]
            return row["finish_t"], row["upload_s"], row["left_n"]
        self.assertEqual(own(state=stats.READY, active_s=stats.SHORT_S), (NOW + 90000, None, None))
        self.assertEqual(own(state=stats.READY, active_s=300.4), (None, 300, None))
        self.assertEqual(own(state=stats.ESTIMATING, active_s=300.4), (None, None, 14))
        self.assertEqual(own(state=stats.NOTHING_LEFT), (None, None, None))

    def test_a_folders_time_left_agrees_with_a_short_estimate(self):
        self.file(self.once, "a.jpg", STATUS.QUEUED)
        self.svc.estimate = stats.Estimate(now=NOW, state=stats.READY, active_s=300.0, duty=0.01, folder_s={self.once: 30000.0})
        self.assertEqual({f["id"]: f["left_s"] for f in views.folders_section(self.svc)}[self.once], 300)

    def test_the_estimates_review_count_is_the_live_total(self):
        self.svc.estimate = stats.Estimate(now=NOW, review_n=3)  # from before the last decision
        self.assertEqual(views.overview_section(self.svc, NOW)["estimate"]["review_n"], 0)

    def test_waiting_for_start_is_marked_so_no_banner_repeats_it(self):
        for reason, want in ((setuptab.READY_TO_START, True), ("paused", False)):
            with mock.patch.object(self.svc.engine, "pause_reason", return_value=reason):
                self.assertIs(views.app_section(self.svc)["start_waits"], want)

    def test_synced_time_is_the_last_shared_folder_read_and_only_when_there_was_one(self):
        self.svc.peers_fresh, self.svc.peers_read_t = False, 0
        self.assertIsNone(views.overview_section(self.svc, NOW)["shared"]["synced_t"])
        self.svc.peers_fresh, self.svc.peers_read_t = True, NOW - 30
        self.assertEqual(views.overview_section(self.svc, NOW)["shared"]["synced_t"], NOW - 30)

    def test_the_drive_space_note_appears_only_when_space_is_not_ok(self):
        card = {"level": drivespace.OK, "account": {"free": 50 << 30}}
        with mock.patch.object(self.svc.drive_space, "card", return_value=card):
            self.assertIsNone(views.drive_space_note(self.svc, NOW))
        card = {"level": drivespace.LOW, "account": {"free": 4 << 30}}
        with mock.patch.object(self.svc.drive_space, "card", return_value=card):
            self.assertEqual(views.drive_space_note(self.svc, NOW), {"level": "low", "free": 4 << 30})
            self.assertEqual(views.all_sections(self.svc, NOW)["lists"]["space"], {"level": "low", "free": 4 << 30})


class TestFolders(Data):
    def test_states_and_counts(self):
        self.file(self.once, "a.jpg", STATUS.UPLOADED)
        self.file(self.once, "b.jpg", STATUS.QUEUED)
        by = {f["path"]: f for f in views.folders_section(self.svc)}
        self.assertEqual(by["/w/photos"]["state"], "online")
        self.assertEqual(by["/n/new"]["state"], "scanning")
        once = by["/o/archive"]
        self.assertEqual((once["state"], once["files"], once["uploaded"], once["waiting"], once["percent"]),
                         ("uploading", 2, 1, 1, 50))

    def test_offline_review_and_completed(self):
        self.file(self.once, "a.jpg", STATUS.REVIEW)
        self.file(self.watched, "w.jpg", STATUS.UPLOADED)
        self.svc.jobs.offline.add(self.watched)
        by = {f["path"]: f for f in views.folders_section(self.svc)}
        self.assertEqual(by["/o/archive"]["state"], "review")
        self.assertEqual(by["/w/photos"]["state"], "offline")
        self.con.execute("UPDATE files SET status = ? WHERE name = 'a.jpg'", (STATUS.UPLOADED,))
        self.assertEqual({f["path"]: f for f in views.folders_section(self.svc)}["/o/archive"]["state"], "completed")

    def test_completed_is_recorded_once(self):
        self.file(self.once, "a.jpg", STATUS.QUEUED)
        self.svc.jobs.mark_completed(NOW)
        self.assertIsNone(self.con.execute("SELECT completed_t FROM folders WHERE id = ?", (self.once,)).fetchone()[0])
        self.con.execute("UPDATE files SET status = ?", (STATUS.UPLOADED,))
        self.svc.jobs.mark_completed(NOW + 5)
        self.svc.jobs.mark_completed(NOW + 99)
        self.assertEqual(self.con.execute("SELECT completed_t FROM folders WHERE id = ?", (self.once,)).fetchone()[0],
                         NOW + 5)
        # a watched folder, and a folder never scanned, are never "completed"
        self.assertIsNone(self.con.execute("SELECT completed_t FROM folders WHERE id = ?", (self.watched,)).fetchone()[0])


class TestSkipped(Data):
    def setUp(self):
        super().setUp()
        for i in range(120):
            self.file(self.watched, f"p{i:03}.jpg", STATUS.SKIPPED, reason=REASON.ON_FLICKR, how=HOW.exact,
                      flickr_id=1000 + i, t=NOW - i, sub="2023/Hawaii" if i % 2 else "")
        self.file(self.once, "x.mov", STATUS.SKIPPED, reason=REASON.TOO_LARGE, t=NOW + 5)
        self.con.execute("INSERT INTO skip_archive (folder_id, path, size, reason, how, flickr_id, peer, t) "
                         "VALUES (?,?,?,?,?,?,?,?)", (self.once, "gone/old.jpg", 5, REASON.EMPTY, None, None, None, NOW - 500))

    def test_paging_counts_and_order(self):
        p1 = views.skipped_page(self.svc)
        self.assertEqual((p1["total"], p1["all"], len(p1["rows"])), (122, 122, views.PAGE_SIZE))
        self.assertEqual(p1["rows"][0]["name"], "x.mov")  # newest first
        p3 = views.skipped_page(self.svc, page=3)
        self.assertEqual(len(p3["rows"]), 122 - 2 * views.PAGE_SIZE)
        self.assertEqual([r["reason"] for r in p1["reasons"]][:3], [REASON.ON_FLICKR, REASON.TOO_LARGE, REASON.EMPTY])

    def test_filters_and_search(self):
        r = views.skipped_page(self.svc, reason=REASON.TOO_LARGE)
        self.assertEqual((r["total"], [x["name"] for x in r["rows"]]), (1, ["x.mov"]))
        self.assertEqual(views.skipped_page(self.svc, folder=self.once)["total"], 2)  # a live entry and an archived one
        s = views.skipped_page(self.svc, search="p10")
        self.assertEqual(s["total"], 10)
        self.assertEqual(views.skipped_page(self.svc, search="hawaii")["total"], 60)  # the sub-folder is searched too
        self.assertEqual(views.skipped_page(self.svc, search="100%")["total"], 0)  # LIKE wildcards are plain text

    def test_the_archive_is_part_of_the_log(self):
        row = next(x for x in views.skipped_page(self.svc, reason=REASON.EMPTY)["rows"])
        self.assertEqual((row["name"], row["sub"], row["folder"]), ("old.jpg", "gone", "/o/archive"))

    def test_a_sub_folder_uses_this_computers_separators(self):
        self.file(self.once, "deep.jpg", STATUS.SKIPPED, reason=REASON.TOO_LARGE, sub="2022/Iceland")
        [row] = views.skipped_page(self.svc, search="deep")["rows"]
        self.assertEqual(row["sub"], os.path.join("2022", "Iceland"))

    def test_paging_is_capped(self):
        page = views.MAX_OFFSET // views.PAGE_SIZE + 1
        r = views.skipped_page(self.svc, page=page)
        self.assertTrue(r["capped"])
        self.assertEqual(r["rows"], [])

    def test_detail_and_link(self):
        row = [x for x in views.skipped_page(self.svc, reason=REASON.ON_FLICKR)["rows"] if x["name"] == "p001.jpg"][0]
        self.assertEqual(row["detail"], "Same file FlickrSync uploaded")
        self.assertEqual(row["url"], f"https://www.flickr.com/photos/{NSID}/1001")

    def one(self, name):
        [row] = views.skipped_page(self.svc, search=name)["rows"]
        return row

    def test_every_reason_says_something_in_plain_words(self):
        original = self.file(self.once, "orig.jpg", STATUS.UPLOADED, sub="2022")
        copy = self.file(self.once, "copy.jpg", STATUS.SKIPPED, reason=REASON.LOCAL_COPY)
        self.con.execute("UPDATE files SET dup_id = ? WHERE id = ?", (original, copy))
        self.file(self.once, "r.cr2", STATUS.SKIPPED, reason=REASON.UNSUPPORTED)
        self.file(self.once, "broken.jpg", STATUS.SKIPPED, reason=REASON.UNSUPPORTED)
        big = self.file(self.once, "big.mp4", STATUS.SKIPPED, reason=REASON.TOO_LARGE)
        self.con.execute("UPDATE files SET size = ? WHERE id = ?", ((1024 << 20) + 1, big))
        self.file(self.once, "nil.jpg", STATUS.SKIPPED, reason=REASON.EMPTY)
        self.file(self.once, "off.mov", STATUS.SKIPPED, reason=REASON.TYPE_OFF)
        self.file(self.once, "theirs.jpg", STATUS.SKIPPED, reason=REASON.BY_OTHER, peer="who")
        self.file(self.once, "same.jpg", STATUS.SKIPPED, reason=REASON.MARKED_SAME, flickr_id=7)
        for item, source in ((8, "app:Flickr Organizer"), (9, "reread")):
            self.con.execute("INSERT INTO cat.tombstones (id, deleted_t, source) VALUES (?,?,?)", (item, NOW, source))
            self.file(self.once, f"del{item}.jpg", STATUS.SKIPPED, reason=REASON.DELETED, flickr_id=item)
        maybe = self.file(self.once, "maybe.jpg", STATUS.SKIPPED, reason=REASON.POSSIBLE_MATCH)
        self.con.execute("INSERT INTO review (file_id, t, why, cands) VALUES (?,?,?,?)", (maybe, NOW, WHY.SEVERAL, b""))

        self.assertEqual(self.one("copy.jpg")["detail"], "Same as " + os.path.join("/o/archive", "2022", "orig.jpg"))
        self.assertEqual(self.one("r.cr2")["detail"], "RAW (.CR2): Flickr does not accept RAW files")
        self.assertIn("contents", self.one("broken.jpg")["detail"])
        self.assertEqual(self.one("big.mp4")["detail"], "1.1 GB, over the 1 GB video limit")
        self.assertEqual(self.one("nil.jpg")["detail"], "0 bytes")
        self.assertEqual(self.one("off.mov")["detail"], "Videos are turned off in Settings")
        self.assertEqual(self.one("theirs.jpg")["detail"], "Another computer uploaded it")
        self.assertEqual(self.one("same.jpg")["detail"], "You chose a Flickr photo")
        self.assertRegex(self.one("del8.jpg")["detail"], r"^Deleted by Flickr Organizer on [A-Z][a-z]{2} \d")
        self.assertRegex(self.one("del9.jpg")["detail"], r"^Found missing from Flickr on ")
        self.assertEqual(self.one("maybe.jpg")["detail"], "Several photos on Flickr look like it")
        self.con.execute("UPDATE review SET why = ? WHERE file_id = ?", (WHY.TOO_MANY, maybe))
        self.assertEqual(self.one("maybe.jpg")["detail"], "Too many on Flickr share its name or date to check them all")

    def test_only_deleted_and_possible_match_files_on_disk_offer_an_upload(self):
        self.file(self.once, "del.jpg", STATUS.SKIPPED, reason=REASON.DELETED)
        self.file(self.once, "maybe.jpg", STATUS.SKIPPED, reason=REASON.POSSIBLE_MATCH)
        self.con.execute("INSERT INTO skip_archive (folder_id, path, size, reason, t) VALUES (?,?,?,?,?)",
                         (self.once, "unplugged.jpg", 5, REASON.DELETED, NOW))
        self.assertEqual(self.one("del.jpg")["action"], "again")
        self.assertEqual(self.one("maybe.jpg")["action"], "anyway")
        self.assertIsNone(self.one("unplugged.jpg")["action"])  # its file has gone: nothing to send
        self.assertIsNone(self.one("p001.jpg")["action"])
        self.assertIsNone(self.one("x.mov")["action"])

    def test_csv_is_complete_and_in_pieces(self):
        old = views.CSV_CHUNK
        views.CSV_CHUNK = 50
        self.addCleanup(setattr, views, "CSV_CHUNK", old)
        chunks = list(views.skipped_csv(self.svc))
        self.assertGreater(len(chunks), 3)
        text = b"".join(chunks).decode("utf-8-sig")
        rows = list(csv.reader(io.StringIO(text)))
        self.assertEqual(rows[0][:4], ["File", "Folder", "Subfolder", "Reason"])
        self.assertEqual(len(rows) - 1, 122)
        self.assertEqual(len({r[0] + r[2] for r in rows[1:]}), 122)  # no row twice, none missing
        only = list(csv.reader(io.StringIO(b"".join(views.skipped_csv(self.svc, reason=REASON.TOO_LARGE)).decode("utf-8-sig"))))
        self.assertEqual(len(only), 2)


class TestActions(Data):
    def test_pause_and_resume(self):
        self.assertIsNone(self.svc.engine.pause_reason())
        self.svc.set_user_pause(True)
        self.assertIn("paused", self.svc.engine.pause_reason())
        self.svc.set_user_pause(False)
        self.assertIsNone(self.svc.engine.pause_reason())

    def test_retry_only_moves_problems_back_to_be_checked(self):
        a = self.file(self.watched, "a.jpg", STATUS.PROBLEM)
        b = self.file(self.watched, "b.jpg", STATUS.PROBLEM)
        c = self.file(self.watched, "c.jpg", STATUS.UPLOADED)
        self.assertEqual(self.svc.retry_problems(a), 1)
        st = lambda i: self.con.execute("SELECT status FROM files WHERE id = ?", (i,)).fetchone()[0]  # noqa: E731
        self.assertEqual((st(a), st(b), st(c)), (STATUS.PENDING, STATUS.PROBLEM, STATUS.UPLOADED))
        self.assertEqual(self.svc.retry_problems(), 1)
        self.assertEqual(st(b), STATUS.PENDING)

    def test_retry_leaves_an_interrupted_upload_for_the_user_to_decide(self):
        a = self.file(self.watched, "a.jpg", STATUS.PROBLEM, reason=REASON.INTERRUPTED)
        b = self.file(self.watched, "b.jpg", STATUS.PROBLEM)
        self.assertEqual(self.svc.retry_problems(), 1)
        st = lambda i: self.con.execute("SELECT status FROM files WHERE id = ?", (i,)).fetchone()[0]  # noqa: E731
        self.assertEqual((st(a), st(b)), (STATUS.PROBLEM, STATUS.PENDING))
        self.assertEqual(self.svc.retry_problems(a), 0)  # not even when asked for by ID
        self.assertEqual(st(a), STATUS.PROBLEM)

    def test_csv_cells_that_look_like_formulas_are_made_text(self):
        for name in ("=HYPERLINK(1).jpg", "@SUM.jpg", "+1.jpg", "-1.jpg", "ok.jpg"):
            self.file(self.watched, name, STATUS.SKIPPED, reason=REASON.TOO_LARGE)
        text = b"".join(views.skipped_csv(self.svc)).decode("utf-8-sig")
        names = {r[0] for r in csv.reader(io.StringIO(text))}
        self.assertTrue({"'=HYPERLINK(1).jpg", "'@SUM.jpg", "'+1.jpg", "'-1.jpg", "ok.jpg"} <= names)
        self.assertEqual(views.csv_safe(None), "")

    def test_a_rescan_that_finds_new_files_reopens_the_folder_but_keeps_the_first_completion_date(self):
        folder = self.tmp / "pics"
        folder.mkdir()
        fid = self.svc.add_folder(str(folder), MODE.ONCE)
        self.svc.jobs.scan(NOW)
        state = lambda: next(f for f in views.folders_section(self.svc) if f["id"] == fid)  # noqa: E731
        self.assertEqual((state()["state"], state()["completed_t"]), ("completed", NOW))
        (folder / "new.jpg").write_bytes(b"\xff\xd8\xff\xd9")
        self.svc.full_rescan_folder(fid)
        self.svc.jobs.scan(NOW + 5)
        self.assertEqual((state()["state"], state()["completed_t"]), ("uploading", NOW))  # the page shows the date only when completed

    def test_a_rescan_request_survives_an_offline_drive(self):
        folder = self.tmp / "pics"
        folder.mkdir()
        fid = self.svc.add_folder(str(folder), MODE.ONCE)
        self.svc.jobs.scan(NOW)
        folder.rename(self.tmp / "away")  # the drive is not there
        self.svc.rescan_folder(fid)
        self.svc.jobs.scan(NOW + 1)
        self.assertIn(fid, self.svc.jobs.rescan_requests)  # still wanted
        (self.tmp / "away").rename(folder)
        (folder / "new.jpg").write_bytes(b"\xff\xd8\xff\xd9")
        self.svc.jobs.scan(NOW + 1 + 24 * 3600)  # the drive is back and the retry interval has passed
        self.assertNotIn(fid, self.svc.jobs.rescan_requests)
        self.assertEqual(self.con.execute("SELECT count(*) FROM files").fetchone()[0], 1)

    def test_add_remove_and_rescan(self):
        folder = self.tmp / "pics"
        folder.mkdir()
        fid = self.svc.add_folder(str(folder), MODE.ONCE)
        self.assertTrue(self.svc.rescan_folder(fid))
        self.assertIn(fid, self.svc.jobs.rescan_requests)
        self.assertFalse(self.svc.rescan_folder(self.watched))  # only upload-once folders are rescanned
        self.assertFalse(self.svc.rescan_folder(99999))
        self.svc.remove_folder(fid)
        self.assertIsNone(self.con.execute("SELECT 1 FROM folders WHERE id = ?", (fid,)).fetchone())

    def test_a_rescan_request_is_done_by_the_scan_job(self):
        folder = self.tmp / "pics"
        folder.mkdir()
        fid = self.svc.add_folder(str(folder), MODE.ONCE)
        self.svc.jobs.scan(NOW)  # the first scan
        (folder / "new.jpg").write_bytes(b"\xff\xd8\xff\xd9")
        self.svc.jobs.scan(NOW + 1)  # an upload-once folder isn't scanned again by itself
        self.assertEqual(self.con.execute("SELECT count(*) FROM files").fetchone()[0], 0)
        self.svc.full_rescan_folder(fid)  # Full rescan lists every subfolder
        self.svc.jobs.scan(NOW + 2)
        self.assertEqual(self.con.execute("SELECT count(*) FROM files").fetchone()[0], 1)
        row = self.con.execute("SELECT rescan_t, rescan_new FROM folders WHERE id = ?", (fid,)).fetchone()
        self.assertEqual(row, (NOW + 2, 1))

    def test_a_quick_rescan_lists_only_the_subfolders_whose_time_changed(self):
        folder = self.tmp / "pics"
        sub = folder / "sub"
        sub.mkdir(parents=True)
        fid = self.svc.add_folder(str(folder), MODE.ONCE)
        self.svc.jobs.scan(NOW)
        stored = self.con.execute("SELECT mtime FROM dirs WHERE path = 'sub'").fetchone()[0]
        (sub / "new.jpg").write_bytes(b"\xff\xd8\xff\xd9")
        os.utime(sub, (stored, stored))  # as if the folder's time had not changed
        self.svc.rescan_folder(fid)
        self.svc.jobs.scan(NOW + 2)
        self.assertEqual(self.con.execute("SELECT count(*) FROM files").fetchone()[0], 0)  # not listed again
        self.svc.full_rescan_folder(fid)
        self.svc.jobs.scan(NOW + 4)
        self.assertEqual(self.con.execute("SELECT count(*) FROM files").fetchone()[0], 1)  # Full rescan finds it
        self.assertEqual(self.svc.jobs.full_requests, set())

    def test_a_quick_rescan_finds_a_file_in_a_subfolder_whose_time_changed(self):
        folder = self.tmp / "pics"
        sub = folder / "sub"
        sub.mkdir(parents=True)
        fid = self.svc.add_folder(str(folder), MODE.ONCE)
        self.svc.jobs.scan(NOW)
        (sub / "new.jpg").write_bytes(b"\xff\xd8\xff\xd9")
        os.utime(sub, (1, 1))  # a time that differs from the stored one: the folder changed
        self.svc.rescan_folder(fid)
        self.svc.jobs.scan(NOW + 2)
        self.assertEqual(self.con.execute("SELECT count(*) FROM files").fetchone()[0], 1)
        self.assertEqual(self.con.execute("SELECT rescan_new FROM folders WHERE id = ?", (fid,)).fetchone()[0], 1)


class TestHTTP(Data):
    def setUp(self):
        super().setUp()
        self.svc.close()
        self.svc = self.build(serve=True, dashboard_ports=[0])
        self.svc.start()
        self.port = self.svc.dashboard.port

    def call(self, method, path, body=None):
        c = http.client.HTTPConnection("127.0.0.1", self.port, timeout=10)
        try:
            h = {"Host": f"127.0.0.1:{self.port}"}
            data = None
            if method == "POST":
                h.update({"X-FlickrSync-Dashboard": "1", "Content-Type": "application/json"})
                data = json.dumps(body or {})
            c.request(method, path, body=data, headers=h)
            r = c.getresponse()
            return r.status, dict(r.getheaders()), r.read()
        finally:
            c.close()

    def test_state_has_every_section_and_nothing_twice(self):
        status, _h, raw = self.call("GET", "/api/state")
        d = json.loads(raw)
        self.assertEqual(set(d["sections"]), {"app", "resources", "overview", "folders", "requests", "drives", "lists"})
        quiet = 0
        for _ in range(60):  # the engine's first jobs change a few figures; then an idle app sends nothing
            _s, _h, raw2 = self.call("GET", f"/api/state?since={d['version']}&epoch={d['epoch']}")
            d2 = json.loads(raw2)
            d["version"] = d2["version"]
            quiet = quiet + 1 if not d2["sections"] else 0
            if quiet >= 3:
                break
            time.sleep(0.1)
        self.assertGreaterEqual(quiet, 3)

    def test_skipped_and_csv_over_http(self):
        self.file(self.watched, "a.jpg", STATUS.SKIPPED, reason=REASON.EMPTY)
        status, _h, raw = self.call("GET", "/api/skipped?reason=8")
        self.assertEqual((status, json.loads(raw)["total"]), (200, 1))
        status, headers, raw = self.call("GET", "/api/skipped.csv")
        self.assertEqual(status, 200)
        self.assertIn("attachment", headers["Content-Disposition"])
        self.assertIn(b"a.jpg", raw)
        self.assertEqual(self.call("GET", "/api/skipped?reason=junk&page=zzz")[0], 200)

    def test_routes_validate_their_input(self):
        for path, body in (("/api/pause", {}), ("/api/pause", {"on": "yes"}), ("/api/retry", {"id": "x"}),
                           ("/api/retry", {"id": -1}), ("/api/folders/add", {}), ("/api/folders/add", {"path": "x", "mode": "bad"}),
                           ("/api/folders/remove", {}), ("/api/folders/rescan", {"id": True})):
            self.assertEqual(self.call("POST", path, body)[0], 400, (path, body))
        status, _h, raw = self.call("POST", "/api/folders/add", {"path": str(self.tmp / "nope"), "mode": "once"})
        self.assertEqual(status, 400)
        self.assertIn("isn't a folder", json.loads(raw)["error"])

    def test_folder_round_trip_over_http(self):
        folder = self.tmp / "pics2"
        folder.mkdir()
        status, _h, raw = self.call("POST", "/api/folders/add", {"path": str(folder), "mode": "watched"})
        self.assertEqual(status, 200)
        fid = json.loads(raw)["id"]
        self.assertEqual(self.call("POST", "/api/folders/add", {"path": str(folder), "mode": "once"})[0], 400)  # a repeat
        self.assertEqual(self.call("POST", "/api/folders/remove", {"id": fid})[0], 200)
        self.assertTrue(os.path.isdir(folder))  # nothing on disk is touched

    def test_browse_gives_a_path_and_adds_nothing(self):
        from flickrsync import pickfolder
        folder = self.tmp / "picked"
        folder.mkdir()
        self.svc.picker = pickfolder.Picker(runner=lambda: (0, str(folder)), check=lambda: True)
        count = lambda: self.svc.db.con.execute("SELECT COUNT(*) FROM folders").fetchone()[0]
        before = count()
        status, _h, raw = self.call("POST", "/api/folders/browse", {"path": "ignored", "mode": "once"})
        self.assertEqual((status, json.loads(raw)), (200, {"path": os.path.normpath(str(folder))}))
        self.assertEqual(count(), before)  # it only selects
        self.svc.picker = pickfolder.Picker(runner=lambda: (0, ""), check=lambda: True)
        self.assertEqual(json.loads(self.call("POST", "/api/folders/browse")[2]), {"cancelled": True})

    def test_browse_when_the_window_cannot_be_shown_and_check_again(self):
        from flickrsync import pickfolder
        state = {"ok": False}
        self.svc.picker = pickfolder.Picker(runner=lambda: (0, str(self.tmp)), check=lambda: state["ok"])
        self.assertFalse(views.app_section(self.svc)["picker"])
        self.assertEqual(self.call("POST", "/api/folders/browse")[0], 503)
        state["ok"] = True  # python3-tk was installed
        self.assertFalse(views.app_section(self.svc)["picker"])  # kept until asked again
        status, _h, raw = self.call("POST", "/api/folders/picker-check")
        self.assertEqual((status, json.loads(raw)), (200, {"available": True}))
        self.assertTrue(views.app_section(self.svc)["picker"])
        self.assertEqual(self.call("POST", "/api/folders/browse")[0], 200)

    def test_browse_that_nobody_answered(self):
        import subprocess
        from flickrsync import pickfolder

        def slow():
            raise subprocess.TimeoutExpired("x", 1)

        self.svc.picker = pickfolder.Picker(runner=slow, check=lambda: True)
        status, _h, raw = self.call("POST", "/api/folders/browse")
        self.assertEqual(status, 408)
        self.assertIn("timed out", json.loads(raw)["error"])

    def test_adding_without_a_path_says_to_use_browse(self):
        status, _h, raw = self.call("POST", "/api/folders/add", {"mode": "once"})
        self.assertEqual(status, 400)
        self.assertIn("Browse", json.loads(raw)["error"])

    def test_browse_that_fails(self):
        from flickrsync import pickfolder
        self.svc.picker = pickfolder.Picker(runner=lambda: (1, ""), check=lambda: True)
        self.assertEqual(self.call("POST", "/api/folders/browse")[0], 500)

    def test_pause_over_http(self):
        self.assertEqual(self.call("POST", "/api/pause", {"on": True})[0], 200)
        self.assertTrue(views.app_section(self.svc)["user_paused"])
        self.assertEqual(self.call("POST", "/api/pause", {"on": False})[0], 200)
        self.assertFalse(views.app_section(self.svc)["user_paused"])

    def test_no_route_can_reach_flickr_or_change_settings(self):
        names = " ".join(sorted(self.svc.dashboard.gets) + sorted(self.svc.dashboard.posts))
        # the only routes that touch settings: the Backups schedule (9c-2) and the Settings tab (9c-3: its page, Save,
        # and the actions that need no Save, and the pairing card of the local API (9e-1: it answers or revokes
        # another app's request on this computer and changes nothing else). Nothing else may.
        self.assertEqual(sorted(n for n in names.split() if "settings" in n),
                         ["/api/backups/settings", "/api/settings", "/api/settings/disconnect", "/api/settings/fix-startup",
                          "/api/settings/forget-computer", "/api/settings/make-package", "/api/settings/pairing",
                          "/api/settings/pairing/answer", "/api/settings/pairing/revoke", "/api/settings/remove-package",
                          "/api/settings/restore-computer", "/api/settings/save"])
        for n in names.split():
            if n.startswith("/api/settings"):
                names = names.replace(n, "")
        names = names.replace("/api/backups/settings", "")
        for bad in ("delete", "settings", "replace", "flickr", "token", "login"):
            self.assertNotIn(bad, names)


if __name__ == "__main__":
    unittest.main()
