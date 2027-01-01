"""flickrsync.uploader: fingerprint, check, claim, settle and upload one file at a time."""
import hashlib
import json
import os
import threading
import time
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

import support  # noqa: F401
from cedarwoodcommon import files
from flickrcommon import exchange
from flickrcommon import flickrclient as fc
from flickrsync import heic, strip
from flickrsync import db as D
from flickrsync import parallel, setuptab, shared, stats
from flickrsync import matcher as M
from flickrsync import uploader as U
from flickrsync import views
from flickrsync.services import RealServices
from test_heic import HAVE as HAVE_HEIC, make_heic
from test_matcher import NOW, OLD, Base as MatcherBase, photo
from test_strip import REGIONS, KEEP, xmp

ST, RE = D.STATUS, D.REASON
ME, OTHER = "aaaaaa", "bbbbbb"
WAIT = 600


class FakeClient:
    """Records what would be uploaded; ``script`` holds results or exceptions to give in turn."""

    def __init__(self):
        self.script = []
        self.calls = []
        self.next_id = 1000
        self.report_sent = False  #: tell the uploader the last byte went out before the script step runs

    def upload(self, fileobj, size, filename, params, *, content_type="", on_progress=None):
        data = b""
        while len(data) < size:
            chunk = fileobj.read(min(65536, size - len(data)))
            if not chunk:
                break
            data += chunk
        self.calls.append(dict(data=data, size=size, filename=filename, params=dict(params), ctype=content_type))
        if self.report_sent and on_progress is not None:
            on_progress(size)
        if self.script:
            step = self.script.pop(0)
            if isinstance(step, BaseException):
                raise step
        self.next_id += 1
        return self.next_id


class FailingLedger(exchange.LedgerWriter):
    fail = False

    def append(self, lines):
        if self.fail:
            raise OSError("shared folder unreachable")
        super().append(lines)


class UploaderBase(MatcherBase):
    def setUp(self):
        super().setUp()
        self.shared = self.tmp / "shared"
        self.shared.mkdir()
        self.client = FakeClient()
        self.claims = shared.Claims(self.shared, ME, self.db)
        self.ledger = FailingLedger(self.shared, ME)
        self.settings = {"privacy": "private", "strip_people": True,
                         "claim_wait_min": WAIT // 60, "upload_order": "oldest"}
        self.pause = None
        self.budget = 0
        self.up = U.Uploader(self.db, self.m, self.client, self.claims, self.ledger, ME, "Desk",
                             self.settings.__getitem__, pause_reason=lambda: self.pause,
                             budget_wait=lambda now: self.budget)
        self.day = 0

    def add(self, name, taken=None, scan=None, data=None):
        """A new photo file, scanned and checked, so it is waiting to upload."""
        self.day += 1
        taken = taken or f"2018:03:{self.day:02d} 10:00:00"
        data = data if data is not None else photo(taken=taken, scan=scan or name.encode() * 20)
        p = self.make(name, data)
        self.scan()
        self.m.check_pending(NOW)
        return p

    def status(self, name):
        return self.row(name)[0]

    def ledger_lines(self, computer=ME, flush=True):
        if flush and computer == ME:
            self.up.flush_ledger()  # done and fail lines are batched; look at them as they'll be once written
        out = []
        for path in files.list_files(exchange.ledger_folder(self.shared, computer), (".jsonl",)):
            out += [rec for rec, _ in files.iter_jsonl(path)]
        return out

    def run_to_ready(self, start=NOW):
        r = self.up.claim_next(start)
        s = self.up.settle(start + WAIT)
        return r, s


class DownloadFailsBeforeSending(UploaderBase):
    """A file isn't sent while the picture of a namesake that has just appeared can't be downloaded (decision #220)."""

    def namesake(self):
        self.flickr(1, title="a", taken="2016-03-01 10:00:00", uploaded=1_460_000_000)
        self.pics[M.original_url("srv", "sec", 1, "jpg")] = OSError("HTTP 429")

    def test_at_the_claim_it_stays_waiting(self):
        self.add("a.jpg")
        self.namesake()
        r = self.up.claim_next(NOW)
        self.assertEqual((r.claimed, r.deferred, self.status("a.jpg")), (0, 1, ST.QUEUED))

    def test_at_the_upload_it_is_put_off(self):
        self.add("a.jpg")
        self.run_to_ready()
        self.namesake()
        self.assertEqual(self.up.upload_next(NOW + WAIT).kind, "deferred")
        self.assertEqual((self.client.calls, self.status("a.jpg"), self.up.ready_count()), ([], ST.QUEUED, 0))
        self.pics = dict.fromkeys(self.pics, 40.0)  # answered: the namesake is another photo
        later = NOW + WAIT + U.PICTURE_WAIT_S
        self.up.claim_next(later)
        self.up.settle(later + WAIT)
        self.assertEqual(self.up.upload_next(later + WAIT).kind, "uploaded")

    def test_a_server_that_keeps_failing_is_not_asked_for_every_file(self):
        names = [f"{n}.jpg" for n in "abcdefgh"]
        for name in names:
            self.add(name)
        for i, name in enumerate(names, 1):
            self.flickr(i, title=name[0], taken="2016-03-01 10:00:00", uploaded=1_460_000_000)
            self.pics[M.original_url("srv", "sec", i, "jpg")] = OSError("HTTP 429")
        self.fetched.clear()
        self.up.claim_next(NOW)
        self.up.claim_next(NOW + 10)  # held: nothing is asked
        self.assertEqual(len(self.fetched), U.PICTURE_FAILS_PER_PASS)
        self.up.claim_next(NOW + U.DEFERRED_S)  # the next ones, not the same three
        self.assertEqual(len(set(self.fetched)), 2 * U.PICTURE_FAILS_PER_PASS)


class SlowClaimPass(UploaderBase):
    def test_claims_are_stamped_when_written_and_the_pass_ends(self):
        self.add("a.jpg")
        self.add("b.jpg")
        t = [0.0]
        self.up._clock = lambda: t[0]
        real = self.m.recheck

        def slow(*args):
            t[0] += WAIT + 5
            return real(*args)

        with mock.patch.object(self.m, "recheck", slow):
            self.assertEqual(self.up.claim_next(NOW).claimed, 1)
        self.assertEqual(self.db.con.execute("SELECT since FROM own_claims").fetchone()[0], NOW + WAIT + 5)
        self.assertEqual(self.up.settle(NOW + WAIT).won, 0)  # the wait runs from when the claim was written


class WaitingStatus(UploaderBase):
    """The status bar says why nothing is uploading during the claim wait (decision #222)."""

    def pill(self, now):
        services = SimpleNamespace(client=self.client, drive_folder=self.shared, catalog=self.cat, uploader=self.up,
                                   clock=lambda: now, db=self.db, jobs=SimpleNamespace(offline=self.offline), stale_name=None,
                                   budget_wait=lambda _now: self.wait_s,
                                   engine=SimpleNamespace(pause_reason=lambda: self.pause, busy_workers=lambda: 0,
                                                          held_on_battery=lambda name: self.battery and name == "check"))
        return views.status(services)["text"]

    def setUp(self):
        super().setUp()
        self.offline, self.wait_s, self.battery, self.pause = set(), 0, False, None
        self.db.con.execute("UPDATE folders SET scan_t = ?", (NOW,))

    def mark(self, name, status, **cols):
        """Put a file straight into one state."""
        sets = "".join(f", {c} = ?" for c in cols)
        self.db.con.execute(f"UPDATE files SET status = ?{sets} WHERE name = ?", (status, *cols.values(), name))
        return self.db.con.execute("SELECT f.id, d.folder_id FROM files f JOIN dirs d ON d.id = f.dir_id WHERE name = ?",
                                   (name,)).fetchone()

    def some(self, n, status):
        out = [f"{i}.jpg" for i in range(n)]
        for name in out:  # adding a file also checks the ones before it
            self.add(name)
        for name in out:
            self.mark(name, status)
        return out

    def test_files_still_being_checked_are_counted(self):
        self.some(3, ST.PENDING)
        self.mark("0.jpg", ST.UPLOADED)
        self.assertEqual(self.pill(NOW), "Running \u00b7 checking files: 1 of 3")
        self.battery = True
        self.assertEqual(self.pill(NOW), "Running \u00b7 checking waits for mains power: 1 of 3 done")

    def test_ready_is_said_only_once_every_file_is_checked(self):
        self.pause = setuptab.READY_TO_START
        self.some(2, ST.PENDING)
        self.assertEqual(self.pill(NOW), "Not started \u00b7 checking files: 0 of 2")
        self.battery = True
        self.assertEqual(self.pill(NOW), "Not started \u00b7 checking waits for mains power: 0 of 2 done")
        for name in ("0.jpg", "1.jpg"):
            self.mark(name, ST.QUEUED)
        self.assertEqual(self.pill(NOW), setuptab.READY_TO_START)

    def test_a_file_just_decided_in_review_is_being_prepared(self):
        self.some(2, ST.CLAIMED)  # no claim is written yet
        self.assertEqual(self.pill(NOW), "Running \u00b7 preparing 2 files")

    def test_used_up_calls_are_said_only_when_something_is_left_to_upload(self):
        self.wait_s = 60
        self.assertEqual(self.pill(NOW), "Running \u00b7 up to date")
        self.some(1, ST.QUEUED)
        self.assertEqual(self.pill(NOW), "Running \u00b7 waiting for this hour\u2019s Flickr calls")

    def test_files_waiting_for_another_try(self):
        self.some(3, ST.QUEUED)
        ids = [self.mark(f"{i}.jpg", ST.QUEUED)[0] for i in range(3)]
        self.up._retry_in(ids[0], NOW, after=700)
        self.up._wait_for_picture(ids[1], NOW)
        self.assertEqual(self.pill(NOW), "Running \u00b7 preparing 3 files")  # one can go on
        self.up._retry_in(ids[2], NOW, after=900)
        self.assertEqual(self.pill(NOW), "Running \u00b7 trying 3 files again in 12 min")
        self.assertEqual(self.pill(NOW + 701), "Running \u00b7 preparing 3 files")

    def test_an_unreadable_file_is_not_called_being_checked(self):
        self.some(1, ST.PENDING)
        self.m.unread.failed(self.mark("0.jpg", ST.PENDING)[0], NOW)
        self.assertRegex(self.pill(NOW), r"^Running \u00b7 trying 1 file again in \d+ min$")

    def test_an_unplugged_drive_review_problems_and_nothing_left(self):
        self.some(3, ST.PENDING)
        folder = self.mark("0.jpg", ST.PENDING)[1]
        self.offline = {folder}
        self.assertEqual(self.pill(NOW), "Running \u00b7 3 files wait for an unplugged drive")
        self.offline = set()
        for i, said in ((ST.REVIEW, "3 files wait for you in Review"), (ST.PROBLEM, "3 files couldn\u2019t be uploaded"),
                        (ST.UPLOADED, "up to date")):
            for name in ("0.jpg", "1.jpg", "2.jpg"):
                self.mark(name, i)
            self.assertEqual(self.pill(NOW), "Running \u00b7 " + said)
        self.mark("0.jpg", ST.REVIEW)
        self.assertEqual(self.pill(NOW), "Running \u00b7 1 file waits for you in Review")

    def test_a_new_folder_not_read_yet_is_not_up_to_date(self):
        self.db.con.execute("INSERT INTO folders (path, mode, added_t) VALUES ('/new', 0, 1)")
        self.assertEqual(self.pill(NOW), "Running \u00b7 looking for files in a new folder")

    def test_ready_waits_for_a_new_folder_but_not_for_an_unplugged_drive(self):
        self.pause = setuptab.READY_TO_START
        self.db.con.execute("INSERT INTO folders (path, mode, added_t) VALUES ('/new', 0, 1)")
        self.assertEqual(self.pill(NOW), "Not started \u00b7 looking for files in a new folder")
        self.db.con.execute("UPDATE folders SET scan_t = ?", (NOW,))
        self.some(2, ST.PENDING)
        self.offline = {self.mark("0.jpg", ST.PENDING)[1]}
        self.assertEqual(self.pill(NOW), setuptab.READY_TO_START)

    def test_uploads_stopped_by_flickr_are_paused(self):
        self.some(2, ST.QUEUED)
        for block, said in ((U.BLOCK_FULL, "your Flickr upload limit is reached"),
                            (U.BLOCK_LOGIN, "Flickr rejected the login. Connect again on Setup"),
                            (U.BLOCK_SECURE, "Flickr requires a secure connection")):
            self.up.block = block
            self.assertEqual(self.pill(NOW), "Paused: " + said)
        self.pause = "paused by you"  # the user's own pause is said first
        self.assertEqual(self.pill(NOW), "Paused: paused by you")
        self.pause = self.up.block = None
        self.assertEqual(self.pill(NOW), "Running \u00b7 preparing 2 files")

    def test_the_hourly_try_after_a_full_account_is_told_step_by_step(self):
        for name in ("a.jpg", "b.jpg"):
            self.add(name)
        self.up.claim_next(NOW)
        t = NOW + WAIT
        self.up.settle(t)
        self.client.script = [fc.FlickrError(6, "limit")]
        self.up.upload_next(t)
        self.up.keep_claims(t)
        self.up.try_again(t)
        self.assertEqual(self.pill(t), "Paused: your Flickr upload limit is reached")
        t += U.FULL_RETRY_S
        self.up.try_again(t)
        self.assertEqual(self.pill(t), "Running \u00b7 preparing 2 files")
        self.up.claim_next(t)
        self.assertEqual(self.pill(t), f"Running \u00b7 waiting {WAIT // 60} min so computers don't upload twice")

    def test_an_upload_with_no_answer_is_looked_for_on_flickr(self):
        self.some(2, ST.UPLOADED)
        fid = self.mark("0.jpg", ST.UPLOADING)[0]
        self.assertEqual(self.pill(NOW), "Running \u00b7 checking whether 1 file arrived on Flickr")
        self.mark("1.jpg", ST.QUEUED)
        self.assertEqual(self.pill(NOW), "Running \u00b7 preparing 1 file")  # other work goes on
        self.mark("1.jpg", ST.UPLOADED)
        self.up._inflight.add(fid)  # a worker still has it
        self.assertEqual(self.pill(NOW), "Running \u00b7 preparing 1 file")

    def test_pictures_that_do_not_load_are_said_when_checking_gets_nowhere(self):
        said = "Flickr\u2019s pictures aren\u2019t loading: next try in 5 min"
        self.some(2, ST.PENDING)
        self.m._hold_until = NOW + M.HOLD_S
        self.assertEqual(self.pill(NOW), "Running \u00b7 checking files: 0 of 2")  # other files are still checked
        with mock.patch.object(self.m, "_decide", return_value=None):  # every file needs a picture
            self.m.check_pending(NOW)
        self.assertEqual(self.pill(NOW), "Running \u00b7 " + said)
        self.pause = setuptab.READY_TO_START
        self.assertEqual(self.pill(NOW), "Not started \u00b7 " + said)
        with mock.patch.object(self.m, "_check_one", side_effect=lambda row, now, res, stop: (
                setattr(res, "deferred", 1), setattr(res, "unreadable", 2), res.unavailable_folders.add(row[5]))):
            self.m.check_pending(NOW)
        self.assertTrue(self.m._stuck)  # files that can't be read either don't hide it
        self.assertEqual(self.pill(NOW + M.HOLD_S), "Not started \u00b7 checking files: 0 of 2")
        self.m.check_pending(NOW)
        self.assertFalse(self.m._stuck)

    def test_pictures_that_do_not_load_are_said_when_claiming_is_held(self):
        self.some(2, ST.QUEUED)
        self.up._claim_hold = NOW + 200
        self.assertEqual(self.pill(NOW), "Running \u00b7 Flickr\u2019s pictures aren\u2019t loading: next try in 4 min")
        self.assertEqual(self.pill(NOW + 200), "Running \u00b7 preparing 2 files")

    def test_a_big_unplugged_drive_costs_nothing_while_a_file_waits_for_another_try(self):
        self.some(1, ST.QUEUED)
        fid, folder = self.mark("0.jpg", ST.QUEUED)
        self.up._retry_in(fid, NOW, after=700)
        con = self.db.con
        con.execute("INSERT INTO folders (path, mode, added_t, scan_t) VALUES ('/away', 0, 1, 1)")
        away = con.execute("SELECT max(id) FROM folders").fetchone()[0]
        con.execute("INSERT INTO dirs (folder_id, path) VALUES (?, '')", (away,))
        where = con.execute("SELECT max(id) FROM dirs").fetchone()[0]
        con.executemany("INSERT INTO files (dir_id, name, size, mtime, status, status_t) VALUES (?, ?, 1, 1, ?, 1)",
                        [(where, f"{i}.jpg", ST.PENDING) for i in range(5000)])
        self.offline = {away}
        steps = [0]

        def count():
            steps[0] += 1

        con.set_progress_handler(count, 1000)
        self.addCleanup(con.set_progress_handler, None, 0)
        self.assertEqual(self.pill(NOW), "Running \u00b7 trying 1 file again in 12 min")
        self.assertLess(steps[0], 5)  # thousands of steps per row read would show here

    def test_it_counts_down_and_ends_when_a_file_is_ready(self):
        self.add("a.jpg")
        self.assertEqual(self.pill(NOW), "Running · preparing 1 file")
        self.up.claim_next(NOW)
        self.assertEqual(self.pill(NOW), f"Running · waiting {WAIT // 60} min so computers don't upload twice")
        self.assertEqual(self.pill(NOW + WAIT - 61), "Running · waiting 2 min so computers don't upload twice")
        self.assertEqual(self.pill(NOW + WAIT), "Running · preparing 1 file")
        self.up.settle(NOW + WAIT)
        self.assertEqual(self.pill(NOW), "Running · preparing 1 file")


class NotConnected(unittest.TestCase):
    def test_no_picture_can_be_downloaded(self):
        self.assertEqual(RealServices._fetch_picture(SimpleNamespace(client=None), "u"), (None, None))


class FullRun(UploaderBase):
    def test_one_file_goes_through_every_step(self):
        p = self.add("a.jpg")
        self.db.con.execute("UPDATE folders SET tags = ?", ('["holiday", "family trip"]',))  # the folder's own tags
        data = p.read_bytes()
        r = self.up.claim_next(NOW)
        self.assertEqual((r.claimed, r.skipped), (1, 0))
        self.assertEqual(self.status("a.jpg"), ST.CLAIMED)
        sha = hashlib.sha1(data).hexdigest()
        claim_lines = [rec for f in files.list_files(self.claims.folder(ME), (".jsonl",)) for rec, _ in files.iter_jsonl(f)]
        self.assertEqual([c["key"] for c in claim_lines], [sha])

        self.assertEqual(self.up.settle(NOW + WAIT - 1).won, 0)  # the claim hasn't settled yet
        self.assertEqual(self.up.upload_next(NOW + WAIT - 1).kind, "idle")
        self.assertEqual(self.up.settle(NOW + WAIT).won, 1)

        res = self.up.upload_next(NOW + WAIT)
        self.assertEqual(res.kind, "uploaded")
        row = self.row("a.jpg")
        self.assertEqual((row[0], row[3]), (ST.UPLOADED, res.flickr_id))
        call = self.client.calls[0]
        self.assertEqual(call["data"], data)
        self.assertEqual(call["filename"], "a.jpg")
        self.assertEqual(call["ctype"], "image/jpeg")
        tags = call["params"]["tags"]
        self.assertIn('holiday "family trip"', tags)  # the folder's tags, before the hidden ones
        self.assertIn(f"flickrsync:sha1={sha}", tags)
        self.assertIn(f"flickrsync:by={ME}", tags)
        self.assertNotIn("Desk", tags)  # the computer's name never goes to Flickr (#225)
        self.assertEqual(call["params"]["is_public"], 0)
        lines = self.ledger_lines()
        self.assertEqual([x["e"] for x in lines], ["start", "done"])
        self.assertEqual(lines[1]["id"], str(res.flickr_id))
        self.assertEqual(lines[1]["sha1"], sha)
        self.assertEqual(lines[0]["path"], "a.jpg")
        self.assertEqual(p.read_bytes(), data)  # the original is untouched
        self.assertEqual(self.up.upload_next(NOW + WAIT).kind, "idle")

    def test_upload_order_setting(self):
        self.add("old.jpg", taken="2010:01:01 00:00:00")
        self.add("new.jpg", taken="2020:01:01 00:00:00")
        self.settings["upload_order"] = "newest"
        self.run_to_ready()
        self.assertEqual(self.up.upload_next(NOW + WAIT).file_id, self.row("new.jpg")[10])

    def test_claims_are_limited_ahead(self):
        for i in range(5):
            self.add(f"f{i}.jpg")
        old = U.CLAIM_AHEAD
        U.CLAIM_AHEAD = 3
        self.addCleanup(setattr, U, "CLAIM_AHEAD", old)
        self.assertEqual(self.up.claim_next(NOW).claimed, 3)
        self.assertEqual(self.up.claim_next(NOW).claimed, 0)


class BeforeClaiming(UploaderBase):
    def test_on_flickr_by_fingerprint_found_after_the_first_check(self):
        p = self.add("a.jpg")
        sha = hashlib.sha1(p.read_bytes()).hexdigest()
        self.flickr(77, taken="2001-01-01 00:00:00", machine_tags=f"flickrsync:sha1={sha}")
        r = self.up.claim_next(NOW)
        self.assertEqual((r.claimed, r.skipped), (0, 1))
        row = self.row("a.jpg")
        self.assertEqual((row[0], row[1], row[3]), (ST.SKIPPED, RE.ON_FLICKR, 77))
        self.assertIsNotNone(row[4])  # the details read earlier are kept

    def test_uploaded_by_another_computer(self):
        self.add("a.jpg")
        self.peer = (RE.BY_OTHER, OTHER, 5)
        r = self.up.claim_next(NOW)
        self.assertEqual(r.skipped, 1)
        self.assertEqual(self.status("a.jpg"), ST.SKIPPED)

    def test_the_same_content_twice_is_uploaded_once(self):
        data = photo(taken="2018:03:01 10:00:00", scan=b"same")
        self.add("a.jpg", data=data)
        self.add("b.jpg", data=photo(taken="2018:03:02 10:00:00", scan=b"same2"))
        # make b identical to a, as if copied: the same bytes under another name
        (self.root / "b.jpg").write_bytes(data)
        os.utime(self.root / "b.jpg", (OLD, OLD))
        self.scan()
        self.m.check_pending(NOW)
        r = self.up.claim_next(NOW)
        self.assertEqual((r.claimed, r.skipped), (1, 1))
        skipped = [n for n in ("a.jpg", "b.jpg") if self.status(n) == ST.SKIPPED]
        self.assertEqual(len(skipped), 1)
        self.assertEqual(self.row(skipped[0])[1], RE.LOCAL_COPY)

    def test_changed_file_goes_back_to_be_checked(self):
        p = self.add("a.jpg")
        p.write_bytes(p.read_bytes() + b"more")
        os.utime(p, (OLD, OLD))
        r = self.up.claim_next(NOW)
        self.assertEqual((r.changed, r.claimed), (1, 0))
        self.assertEqual(self.status("a.jpg"), ST.PENDING)

    def test_vanished_file_leaves_quietly(self):
        p = self.add("a.jpg")
        p.unlink()
        r = self.up.claim_next(NOW)
        self.assertEqual(r.vanished, 1)
        self.assertIsNone(self.row("a.jpg"))
        self.assertEqual(self.con.execute("SELECT count(*) FROM events").fetchone()[0], 0)

    def test_an_unplugged_drive_changes_nothing(self):
        self.add("a.jpg")
        os.rename(self.root, self.tmp / "away")
        r = self.up.claim_next(NOW)
        self.assertEqual((r.deferred, r.claimed, r.vanished), (1, 0, 0))
        self.assertEqual(self.status("a.jpg"), ST.QUEUED)

    def test_claim_that_cant_be_written_leaves_files_waiting(self):
        self.add("a.jpg")

        def boom(keys, now, since=None):
            raise OSError("no folder")
        self.claims.claim = boom
        r = self.up.claim_next(NOW)
        self.assertEqual((r.claimed, bool(r.error)), (0, True))
        self.assertEqual(self.status("a.jpg"), ST.QUEUED)


class Unreadable(UploaderBase):
    """A file that can't be read before it is claimed holds up only itself (decision #162)."""

    def break_reading(self, *names):
        real = U.sha1_of

        def sha1_of(path, stop=None):
            if os.path.basename(path) in names:
                raise PermissionError(13, "Permission denied")
            return real(path, stop)
        return mock.patch.object(U, "sha1_of", sha1_of)

    def fail_until_given_up(self, start=NOW):
        """Look often enough for every wait to pass; returns when the last look was."""
        t = start
        for _ in range(M.UNREAD_TRIES):
            self.up.claim_next(t)
            t += U.RETRY_LAST_S
        return t - U.RETRY_LAST_S

    def test_the_files_after_it_are_still_claimed(self):
        self.add("bad.jpg")
        self.add("good.jpg")
        with self.break_reading("bad.jpg"):
            r = self.up.claim_next(NOW)
        self.assertEqual((r.deferred, r.claimed), (1, 1))
        self.assertEqual((self.status("bad.jpg"), self.status("good.jpg")), (ST.QUEUED, ST.CLAIMED))

    def test_it_waits_longer_each_time_and_gives_up_on_the_sixth(self):
        self.add("bad.jpg")
        t = NOW
        with self.break_reading("bad.jpg"):
            self.assertEqual(self.up.claim_next(t).deferred, 1)
            for wait in (60, 120, 240, 480, 960):
                self.assertEqual(self.status("bad.jpg"), ST.QUEUED)
                self.assertEqual(self.up.claim_next(t + wait - 1).deferred, 0)
                t += wait
                self.assertEqual(self.up.claim_next(t).deferred, 1)
        self.assertEqual(self.status("bad.jpg"), ST.PROBLEM)

    def test_a_problem_after_six_tries_with_no_history_line_and_retry_works(self):
        self.add("bad.jpg")
        with self.break_reading("bad.jpg"):
            self.fail_until_given_up()
        self.assertEqual(self.status("bad.jpg"), ST.PROBLEM)
        detail = self.con.execute("SELECT detail FROM events").fetchone()[0]
        self.assertEqual(detail, "bad.jpg: This file can't be read: Permission denied")
        self.assertEqual(self.ledger_lines(), [])
        app = SimpleNamespace(db=self.db, clock=lambda: NOW, engine=SimpleNamespace(wake=lambda name: None))
        self.assertEqual(RealServices.retry_problems(app), 1)  # the dashboard's Retry
        self.m.check_pending(NOW)
        self.assertEqual(self.up.claim_next(NOW).claimed, 1)

    def test_a_file_with_a_fingerprint_gets_its_history_line(self):
        p = self.add("bad.jpg")
        self.con.execute("UPDATE files SET sha1 = ?", (hashlib.sha1(p.read_bytes()).digest(),))
        real = os.stat

        def stat(path, *args, **kwargs):
            if str(path) == str(p):
                raise PermissionError(13, "Permission denied")
            return real(path, *args, **kwargs)
        with mock.patch.object(U.os, "stat", stat):
            self.fail_until_given_up()
        self.assertEqual([x["e"] for x in self.ledger_lines()], ["fail"])

    def test_a_changed_file_starts_with_a_clean_count(self):
        p = self.add("a.jpg")
        with self.break_reading("a.jpg"):
            self.up.claim_next(NOW)
        p.write_bytes(p.read_bytes() + b"more")
        os.utime(p, (OLD, OLD))
        self.assertEqual(self.up.claim_next(NOW + U.RETRY_FIRST_S).changed, 1)
        self.assertEqual(len(self.m.unread), 0)

    def test_with_no_room_to_count_a_file_its_folder_waits(self):
        self.add("a.jpg")
        self.add("b.jpg")
        self.m.unread.failed(901, NOW)
        with mock.patch.object(M, "UNREAD_MAX", 1), self.break_reading("a.jpg"):
            r = self.up.claim_next(NOW)
        self.assertEqual((r.deferred, r.claimed, len(self.m.unread)), (1, 0, 1))

    def test_a_read_that_works_forgets_the_failures(self):
        self.add("a.jpg")
        with self.break_reading("a.jpg"):
            self.up.claim_next(NOW)
        self.assertEqual(self.up.claim_next(NOW + U.RETRY_FIRST_S).claimed, 1)
        self.assertEqual(len(self.m.unread), 0)

    def test_a_folder_that_keeps_failing_is_left_for_this_look(self):
        names = [f"bad{i}.jpg" for i in range(U.UNREAD_PER_FOLDER + 2)]
        for n in names:
            self.add(n)
        self.add("good.jpg")
        with self.break_reading(*names):
            first = self.up.claim_next(NOW)
            second = self.up.claim_next(NOW + 1)
        self.assertEqual((first.deferred, first.claimed), (U.UNREAD_PER_FOLDER, 0))
        self.assertEqual((second.deferred, second.claimed), (2, 1))

    def test_a_drive_that_goes_while_reading_counts_against_no_file(self):
        self.add("a.jpg")

        def unplug(path, stop=None):
            os.rename(self.root, self.tmp / "away")
            raise OSError(5, "I/O error")
        with mock.patch.object(U, "sha1_of", unplug):
            r = self.up.claim_next(NOW)
        self.assertEqual((r.deferred, self.status("a.jpg"), len(self.m.unread)), (1, ST.QUEUED, 0))

    def test_a_file_whose_size_and_time_cant_be_read_is_treated_the_same(self):
        bad = str(self.add("bad.jpg"))
        self.add("good.jpg")
        real = os.stat

        def stat(path, *args, **kwargs):
            if str(path) == bad:
                raise PermissionError(13, "Permission denied")
            return real(path, *args, **kwargs)
        with mock.patch.object(U.os, "stat", stat):
            r = self.up.claim_next(NOW)
            self.assertEqual((r.deferred, r.claimed), (1, 1))
            self.fail_until_given_up(NOW + U.RETRY_FIRST_S)
        self.assertEqual(self.status("bad.jpg"), ST.PROBLEM)


class Settling(UploaderBase):
    def test_another_computers_earlier_claim_wins(self):
        p = self.add("a.jpg")
        sha = hashlib.sha1(p.read_bytes()).hexdigest()
        self.up.claim_next(NOW)
        shared.Claims(self.shared, OTHER).claim([sha], NOW - 30)  # made first, arrived after ours was written
        s = self.up.settle(NOW + WAIT)
        self.assertEqual((s.won, s.lost), (0, 1))
        row = self.row("a.jpg")
        self.assertEqual((row[0], row[1]), (ST.SKIPPED, RE.CLAIMED_BY_OTHER))
        self.assertEqual(self.con.execute("SELECT peer FROM files WHERE name='a.jpg'").fetchone()[0], OTHER)

    def test_our_earlier_claim_wins(self):
        p = self.add("a.jpg")
        sha = hashlib.sha1(p.read_bytes()).hexdigest()
        self.up.claim_next(NOW)
        shared.Claims(self.shared, OTHER).claim([sha], NOW + 30)
        self.assertEqual(self.up.settle(NOW + WAIT).won, 1)

    def claim_lines(self):
        return [rec for f in files.list_files(self.claims.folder(ME), (".jsonl",)) for rec, _ in files.iter_jsonl(f)]

    def test_a_claim_is_written_again_every_two_hours_and_keeps_its_place(self):
        self.add("a.jpg")
        self.up.claim_next(NOW)
        self.up.settle(NOW + WAIT)
        s = self.up.settle(NOW + U.RENEW_S)
        self.assertEqual((s.renewed, self.up.ready_count()), (1, 1))  # still ready: nothing to wait for again
        self.assertEqual([(x["since"], x["t"]) for x in self.claim_lines()], [(NOW, NOW), (NOW, NOW + U.RENEW_S)])

    def test_a_claim_not_written_for_four_hours_starts_over(self):
        self.add("a.jpg")
        self.up.claim_next(NOW)
        self.up.settle(NOW + WAIT)
        woke = NOW + U.REMAKE_S
        self.assertEqual(self.up.upload_next(woke).kind, "deferred")  # taken before anything noticed the sleep
        self.assertEqual(self.client.calls, [])
        s = self.up.settle(woke)
        self.assertEqual((s.renewed, s.won, self.up.ready_count()), (1, 0, 0))
        self.assertEqual(self.claim_lines()[-1]["since"], woke)
        self.assertEqual(self.up.settle(woke + WAIT).won, 1)

    def test_the_ready_list_is_bounded(self):
        for i in range(6):
            self.add(f"f{i}.jpg")
        old = U.READY_MAX
        U.READY_MAX = 4
        self.addCleanup(setattr, U, "READY_MAX", old)
        self.up.claim_next(NOW)
        self.assertEqual(self.up.settle(NOW + WAIT).won, 4)
        self.assertEqual(self.up.settle(NOW + WAIT).won, 0)


class Uploading(UploaderBase):
    def ready(self, name="a.jpg", **kw):
        p = self.add(name, **kw)
        self.run_to_ready()
        return p

    def test_paused_conditions_stop_everything(self):
        self.ready()
        self.pause = "Setup isn't finished"
        res = self.up.upload_next(NOW + WAIT)
        self.assertEqual((res.kind, res.message), ("paused", "Setup isn't finished"))
        self.assertEqual(self.client.calls, [])
        self.assertEqual(self.ledger_lines(), [])
        self.pause = None
        self.assertEqual(self.up.upload_next(NOW + WAIT).kind, "uploaded")

    def test_no_api_allowance_waits_without_failing(self):
        self.ready()
        self.budget = 90
        res = self.up.upload_next(NOW + WAIT)
        self.assertEqual((res.kind, res.wait_s), ("waiting", 90))
        self.assertEqual(self.status("a.jpg"), ST.CLAIMED)
        self.assertEqual(self.ledger_lines(), [])
        self.budget = 0
        self.assertEqual(self.up.upload_next(NOW + WAIT + 90).kind, "uploaded")

    def test_nothing_is_uploaded_when_the_history_cant_be_written(self):
        self.ready()
        self.ledger.fail = True
        res = self.up.upload_next(NOW + WAIT)
        self.assertEqual(res.kind, "paused")
        self.assertEqual(self.client.calls, [])
        self.assertEqual(self.status("a.jpg"), ST.CLAIMED)
        self.ledger.fail = False
        self.assertEqual(self.up.upload_next(NOW + WAIT).kind, "uploaded")

    def test_a_done_line_that_cant_be_written_is_kept_and_retried(self):
        self.ready()

        class Flaky(FakeClient):
            def upload(s, *a, **kw):
                r = FakeClient.upload(s, *a, **kw)
                self.ledger.fail = True
                return r
        self.up.client = Flaky()
        self.assertEqual(self.up.upload_next(NOW + WAIT).kind, "uploaded")
        self.assertEqual(self.status("a.jpg"), ST.UPLOADED)
        self.assertEqual([x["e"] for x in self.ledger_lines()], ["start"])
        self.ledger.fail = False
        self.assertEqual(self.up.flush_ledger(), 0)
        self.assertEqual([x["e"] for x in self.ledger_lines()], ["start", "done"])

    def test_file_changed_after_the_claim_is_checked_again(self):
        p = self.ready()
        p.write_bytes(p.read_bytes() + b"x")
        os.utime(p, (OLD, OLD))
        res = self.up.upload_next(NOW + WAIT)
        self.assertEqual(res.kind, "changed")
        self.assertEqual(self.client.calls, [])
        self.assertEqual(self.status("a.jpg"), ST.PENDING)

    def test_file_deleted_after_the_claim_leaves_quietly(self):
        p = self.ready()
        p.unlink()
        self.assertEqual(self.up.upload_next(NOW + WAIT).kind, "vanished")
        self.assertEqual(self.con.execute("SELECT count(*) FROM events").fetchone()[0], 0)

    def test_found_on_flickr_just_before_uploading(self):
        p = self.ready()
        sha = hashlib.sha1(p.read_bytes()).hexdigest()
        self.flickr(5, taken="2001-01-01 00:00:00", machine_tags=f"flickrsync:sha1={sha}")
        self.assertEqual(self.up.upload_next(NOW + WAIT).kind, "skipped")
        self.assertEqual(self.client.calls, [])
        self.assertEqual(self.row("a.jpg")[1], RE.ON_FLICKR)

    def test_people_tags_are_removed_from_the_uploaded_copy_only(self):
        seg = (0xE1, strip.XMP_ID + xmp(KEEP + REGIONS))
        data = photo(taken="2018:03:01 10:00:00")
        from test_metadata import jpeg, tiff
        data = jpeg(4032, 3024, exif=tiff(original="2018:03:01 10:00:00"), extra_segments=[seg], scan=b"q" * 90)
        p = self.ready(data=data)
        self.assertEqual(self.up.upload_next(NOW + WAIT).kind, "uploaded")
        sent = self.client.calls[0]
        self.assertNotIn(b"Alice", sent["data"])
        self.assertIn(b"TestCam", sent["data"])
        self.assertEqual(p.read_bytes(), data)
        # the fingerprint tag still names the original's SHA-1
        self.assertIn(f"flickrsync:sha1={hashlib.sha1(data).hexdigest()}", sent["params"]["tags"])
        self.assertEqual(sent["size"], len(sent["data"]))

    def test_people_tags_kept_when_the_setting_is_off(self):
        from test_metadata import jpeg, tiff
        seg = (0xE1, strip.XMP_ID + xmp(KEEP + REGIONS))
        data = jpeg(4032, 3024, exif=tiff(original="2018:03:01 10:00:00"), extra_segments=[seg], scan=b"q" * 90)
        self.settings["strip_people"] = False
        self.ready(data=data)
        self.up.upload_next(NOW + WAIT)
        self.assertEqual(self.client.calls[0]["data"], data)

    def test_strip_error_is_a_problem_and_nothing_is_sent(self):
        from test_metadata import jpeg, tiff
        data = jpeg(4032, 3024, exif=tiff(original="2018:03:01 10:00:00"), scan=b"q" * 90)
        p = self.ready(data=data)
        orig = strip.open_for_upload

        def bad(*a, **k):
            raise strip.StripError("header cut short")
        strip.open_for_upload = bad
        self.addCleanup(setattr, strip, "open_for_upload", orig)
        res = self.up.upload_next(NOW + WAIT)
        self.assertEqual(res.kind, "problem")
        self.assertEqual(self.status("a.jpg"), ST.PROBLEM)
        self.assertEqual(self.client.calls, [])
        self.assertEqual(p.read_bytes(), data)

    @unittest.skipUnless(HAVE_HEIC, "pillow and pillow-heif aren't installed")
    def test_heic_is_converted_in_memory_and_noted_in_the_history(self):
        path = self.root / "IMG_1.HEIC"
        make_heic(str(path), date="2018:03:05 10:00:00")
        os.utime(path, (OLD, OLD))
        self.scan()
        self.m.check_pending(NOW)
        self.run_to_ready()
        self.assertEqual(self.up.upload_next(NOW + WAIT).kind, "uploaded")
        call = self.client.calls[0]
        self.assertEqual((call["filename"], call["ctype"]), ("IMG_1.jpg", "image/jpeg"))
        self.assertEqual(call["params"]["title"], "IMG_1")
        self.assertTrue(call["data"].startswith(b"\xff\xd8"))
        lines = self.ledger_lines()
        self.assertEqual([x.get("conv") for x in lines], ["heic-jpeg", "heic-jpeg"])
        self.assertEqual(lines[1]["sha1"], hashlib.sha1(path.read_bytes()).hexdigest())
        self.assertEqual(os.listdir(self.tmp / "data").count("IMG_1.jpg"), 0)  # no temporary copy

    @unittest.skipUnless(HAVE_HEIC, "pillow and pillow-heif aren't installed")
    def test_heic_without_support_is_a_problem(self):
        path = self.root / "IMG_1.HEIC"
        make_heic(str(path), date="2018:03:05 10:00:00")
        os.utime(path, (OLD, OLD))
        self.scan()
        self.m.check_pending(NOW)
        self.run_to_ready()
        orig = heic.convert_to_jpeg

        def missing(*a, **k):
            raise heic.HeicUnavailable()
        heic.convert_to_jpeg = missing
        self.addCleanup(setattr, heic, "convert_to_jpeg", orig)
        res = self.up.upload_next(NOW + WAIT)
        self.assertEqual((res.kind, self.status("IMG_1.HEIC")), ("problem", ST.PROBLEM))
        self.assertIn("HEIC support", res.message)


class Failures(UploaderBase):
    def ready(self):
        p = self.add("a.jpg")
        self.run_to_ready()
        return p

    def test_network_error_retries_later_with_backoff(self):
        self.ready()
        self.client.script = [fc.TransientError("timed out"), fc.TransientError("again")]
        t = NOW + WAIT
        r1 = self.up.upload_next(t)
        self.assertEqual((r1.kind, r1.wait_s), ("retry", U.RETRY_FIRST_S))
        self.assertEqual(self.status("a.jpg"), ST.CLAIMED)
        self.assertEqual(self.up.upload_next(t + 10).kind, "idle")  # still waiting out the back-off
        r2 = self.up.upload_next(t + U.RETRY_FIRST_S)
        self.assertEqual((r2.kind, r2.wait_s), ("retry", 2 * U.RETRY_FIRST_S))
        r3 = self.up.upload_next(t + U.RETRY_FIRST_S + 2 * U.RETRY_FIRST_S)
        self.assertEqual(r3.kind, "uploaded")
        events = [x["e"] for x in self.ledger_lines()]
        self.assertEqual(events, ["start", "fail", "start", "fail", "start", "done"])

    def test_429_waits_as_told(self):
        self.ready()
        self.client.script = [fc.RateLimited(900)]
        res = self.up.upload_next(NOW + WAIT)
        self.assertEqual((res.kind, res.throttled, res.wait_s), ("retry", True, 900))
        self.assertEqual(self.up.upload_next(NOW + WAIT + 899).kind, "idle")
        self.assertEqual(self.up.upload_next(NOW + WAIT + 900).kind, "uploaded")

    def test_a_rejected_file_becomes_a_problem_with_flickrs_message(self):
        p = self.ready()
        self.client.script = [fc.FlickrError(5, "Filetype was not recognised")]
        res = self.up.upload_next(NOW + WAIT)
        self.assertEqual(res.kind, "problem")
        self.assertEqual(self.status("a.jpg"), ST.PROBLEM)
        ev = self.con.execute("SELECT level, code, detail, file_id FROM events").fetchone()
        self.assertEqual((ev[0], ev[1]), (D.LEVEL.ERROR, D.EVENT.UPLOAD_PROBLEM))
        self.assertIn("Filetype was not recognised", ev[2])
        last = self.ledger_lines()[-1]
        self.assertEqual((last["e"], last["err"]), ("fail", "Filetype was not recognised"))
        self.assertEqual(p.exists(), True)

    def test_login_rejected_pauses_until_cleared(self):
        self.ready()
        self.client.script = [fc.FlickrError(98, "Login failed")]
        res = self.up.upload_next(NOW + WAIT)
        self.assertEqual(res.kind, "paused")
        self.assertEqual(self.status("a.jpg"), ST.CLAIMED)
        self.assertEqual(self.up.upload_next(NOW + WAIT + 5).kind, "paused")
        self.assertEqual(len(self.client.calls), 1)
        self.up.ask_again()
        self.up.try_again(NOW + WAIT + 10)
        self.assertEqual(self.up.upload_next(NOW + WAIT + 10).kind, "uploaded")

    def test_every_documented_upload_code_is_handled_by_its_meaning(self):
        """Flickr's upload error codes (upload.api.html): what each one does to the file and to the queue."""
        pauses = {6: "limit", 95: "secure", 96: "login", 97: "login", 98: "login", 99: "login", 100: "login"}
        retries = {0, 3, 14, 105, 106, fc.UNKNOWN_CODE}
        problems = {2, 4, 5, 7, 8, 9, 10, 11, 12, 13, 15, 116}  # a refusal of this file; the queue goes on
        for code in sorted(pauses):
            with self.subTest(code=code, expect="paused"):
                self.assertEqual(self.outcome(code), "paused")
        for code in sorted(retries):
            with self.subTest(code=code, expect="retry"):
                self.assertEqual(self.outcome(code), "retry")
        for code in sorted(problems):
            with self.subTest(code=code, expect="problem"):
                self.assertEqual(self.outcome(code), "problem")

    def outcome(self, code):
        """What one upload does when Flickr answers with this error code (a fresh set-up each time)."""
        self.tearDown()
        self.setUp()
        self.ready()
        self.client.script = [fc.FlickrError(code, "message")]
        return self.up.upload_next(NOW + WAIT).kind

    def test_the_pause_messages_say_what_is_wrong(self):
        self.ready()
        self.client.script = [fc.FlickrError(95, "SSL is required")]
        self.assertIn("secure", self.up.upload_next(NOW + WAIT).message)
        self.up.ask_again()
        self.up.try_again(NOW + WAIT + 5)
        self.client.script = [fc.FlickrError(100, "Invalid API Key")]
        self.assertIn("login", self.up.upload_next(NOW + WAIT + 5).message)

    def test_a_duplicate_or_too_large_file_is_never_a_login_problem(self):
        self.ready()
        self.client.script = [fc.FlickrError(9, "Duplicate photo/video detected")]
        res = self.up.upload_next(NOW + WAIT)
        self.assertEqual(res.kind, "problem")
        self.assertIsNone(self.up.block)  # the other files can still go

    def test_a_temporary_failure_is_tried_a_few_times_and_then_is_a_problem(self):
        self.ready()
        t = NOW + WAIT
        kinds = []
        for _ in range(U.MAX_CODE_TRIES + 2):
            self.up.settle(t)  # as the app does, so the claim stays written
            self.up.settle(t + WAIT)
            t += WAIT
            self.client.script = [fc.FlickrError(3, "General upload failure")]
            res = self.up.upload_next(t)
            kinds.append(res.kind)
            if res.kind != "retry":
                break
            t += 4000  # past any back-off
        self.assertEqual(kinds, ["retry"] * (U.MAX_CODE_TRIES - 1) + ["problem"])
        self.assertEqual(self.status("a.jpg"), ST.PROBLEM)

    def test_account_full_pauses(self):
        self.ready()
        self.client.script = [fc.FlickrError(6, "limit")]
        res = self.up.upload_next(NOW + WAIT)
        self.assertEqual(res.kind, "paused")
        self.assertIn("limit", res.message)
        self.assertEqual(self.status("a.jpg"), ST.CLAIMED)

    def full(self):
        """Flickr says the account is full for the first of four files; ``c.jpg`` is the smallest."""
        for name, n in (("a.jpg", 300), ("b.jpg", 200), ("c.jpg", 100), ("d.jpg", 400)):
            self.add(name, scan=name.encode() * n)
        self.run_to_ready()
        t = NOW + WAIT
        self.client.script = [fc.FlickrError(6, "limit")]
        self.assertEqual(self.up.upload_next(t).kind, "paused")
        self.up.keep_claims(t)
        self.up.try_again(t)
        self.assertEqual({self.status(f"{x}.jpg") for x in "abcd"}, {ST.QUEUED})
        return t

    def test_a_full_account_is_tried_again_with_one_small_file_an_hour(self):
        t = self.full()
        self.up.try_again(t + U.FULL_RETRY_S - 1)
        self.assertIsNotNone(self.up.block)
        for _ in range(2):  # still full, twice
            t += U.FULL_RETRY_S
            self.up.try_again(t)
            self.assertIsNone(self.up.block)
            self.assertEqual(self.up.claim_next(t).claimed, 4)
            self.up.settle(t + WAIT)
            self.client.script = [fc.FlickrError(6, "limit")]
            self.assertEqual(self.up.upload_next(t + WAIT).kind, "paused")
            t += WAIT
            self.up.keep_claims(t)
            self.up.try_again(t)
        self.assertEqual([c["size"] for c in self.client.calls],
                         [(self.root / name).stat().st_size for name in ("a.jpg", "c.jpg", "c.jpg")])  # the smallest
        t += U.FULL_RETRY_S  # now there is room
        self.up.try_again(t)
        self.up.claim_next(t)
        self.up.settle(t + WAIT)
        self.assertEqual(self.up.upload_next(t + WAIT).kind, "uploaded")
        self.assertEqual(self.status("c.jpg"), ST.UPLOADED)
        self.assertFalse(self.up._trial)
        for _ in range(3):
            self.assertEqual(self.up.upload_next(t + WAIT).kind, "uploaded")  # the rest go on as usual

    def test_while_trying_again_only_one_file_is_sent_at_a_time(self):
        for name in ("a.jpg", "b.jpg", "c.jpg"):
            self.add(name)
        self.run_to_ready()
        t = NOW + WAIT
        self.up.block = "full"
        self.up.ask_again()
        self.up.try_again(t)
        self.assertIsNotNone(self.up._take_ready(t)[0])
        self.assertEqual(self.up._take_ready(t), (None, True))
        self.up._active.clear()
        self.assertEqual(self.up.upload_next(t).kind, "uploaded")
        self.assertIsNotNone(self.up._take_ready(t)[0])

    def test_a_trial_claims_only_a_few_and_a_bad_file_does_not_end_it(self):
        t = self.full() + U.FULL_RETRY_S
        self.up.try_again(t)
        with mock.patch.object(U, "TRIAL_AHEAD", 2):
            self.assertEqual(self.up.claim_next(t).claimed, 2)
            self.assertEqual(self.up.claim_next(t).claimed, 0)
        self.assertEqual([self.status(f"{x}.jpg") for x in "abcd"], [ST.QUEUED, ST.CLAIMED, ST.CLAIMED, ST.QUEUED])
        self.up.settle(t + WAIT)
        self.client.script = [fc.FlickrError(5, "Filetype was not recognised")]
        self.assertEqual(self.up.upload_next(t + WAIT).kind, "problem")
        self.assertTrue(self.up._trial)
        self.assertEqual(self.up.upload_next(t + WAIT).kind, "uploaded")  # no second claim wait
        self.assertFalse(self.up._trial)

    def test_a_trial_passes_over_files_that_are_gone_with_one_look_at_the_queue(self):
        t = self.full() + U.FULL_RETRY_S
        for name in ("b.jpg", "c.jpg"):
            os.remove(self.root / name)
        self.up.try_again(t)
        looks = []
        real = self.up._rows

        def rows(*args, **kw):
            if kw.get("smallest"):
                looks.append(1)
            return real(*args, **kw)

        with mock.patch.object(self.up, "_rows", rows), mock.patch.object(U, "TRIAL_AHEAD", 2):
            self.assertEqual(self.up.claim_next(t).claimed, 2)
        self.assertEqual([self.status("a.jpg"), self.status("d.jpg"), len(looks)], [ST.CLAIMED, ST.CLAIMED, 1])

    def test_a_trial_with_nothing_to_claim_does_not_look_every_time(self):
        t = self.full() + U.FULL_RETRY_S
        self.up.try_again(t)
        away = self.root.with_name("away")
        self.root.rename(away)  # its drive is unplugged
        r = self.up.claim_next(t)
        self.assertEqual((r.claimed, r.deferred), (0, 1))  # the drive is asked once, not for every file
        with mock.patch.object(self.up, "_rows") as rows:
            self.up.claim_next(t + U.TRIAL_LOOK_S - 1)
            rows.assert_not_called()
        away.rename(self.root)
        self.assertEqual(self.up.claim_next(t + U.TRIAL_LOOK_S).claimed, 4)

    def test_the_next_look_of_a_trial_does_not_wait_for_a_clock_that_was_set_back(self):
        self.up._trial, self.up._trial_look = True, NOW + 60
        self.add("a.jpg")
        self.m.check_pending(NOW)
        self.up.claim_next(NOW)
        self.assertEqual(self.status("a.jpg"), ST.QUEUED)
        self.up.claim_next(NOW - 3600)
        self.assertEqual(self.status("a.jpg"), ST.CLAIMED)

    def test_no_file_is_taken_once_flickr_has_stopped_the_uploads(self):
        self.ready()
        self.up.block = "full"  # another worker heard it after this one looked
        self.assertEqual(self.up._take_ready(NOW + WAIT), (None, True))
        self.up.block = None
        self.assertIsNotNone(self.up._take_ready(NOW + WAIT)[0])

    def test_an_upload_from_before_the_trial_does_not_decide_it(self):
        for name in ("a.jpg", "b.jpg", "c.jpg"):
            self.add(name)
        self.run_to_ready()
        t = NOW + WAIT
        for answer, kind in ((None, "uploaded"), (fc.FlickrError(6, "limit"), "paused")):
            def during(*args, **kw):  # the user resumes while this file is on its way
                self.up.block = "full"
                self.up.ask_again()
                self.up.try_again(t)
                if answer is not None:
                    raise answer
                return 77

            with mock.patch.object(self.client, "upload", during):
                self.assertEqual(self.up.upload_next(t).kind, kind)
            self.assertEqual((self.up.block, self.up._trial, self.up._before), (None, True, set()))
        self.assertEqual([self.status(n) for n in ("a.jpg", "b.jpg", "c.jpg")].count(ST.QUEUED), 1)  # not sent again first
        self.assertEqual(len(self.up._ready), 1)
        self.assertEqual(self.up.upload_next(t).kind, "uploaded")
        self.assertFalse(self.up._trial)

    def test_a_rejected_login_is_not_tried_again_by_itself(self):
        self.ready()
        self.client.script = [fc.FlickrError(98, "Invalid auth token")]
        self.assertEqual(self.up.upload_next(NOW + WAIT).kind, "paused")
        self.up.try_again(NOW + WAIT)
        self.up.try_again(NOW + 90 * 86400)
        self.assertIsNotNone(self.up.block)
        self.up.ask_again()  # Resume uploads
        self.up.try_again(NOW + 90 * 86400)
        self.assertIsNone(self.up.block)

    def test_server_errors_retry_and_client_errors_are_problems(self):
        self.ready()
        self.client.script = [fc.HttpError(503, "busy")]
        self.assertEqual(self.up.upload_next(NOW + WAIT).kind, "retry")
        self.client.script = [fc.HttpError(413, "too big")]
        self.assertEqual(self.up.upload_next(NOW + WAIT + 100).kind, "problem")

    def test_an_error_after_the_last_byte_is_not_retried_but_left_for_recovery(self):
        self.ready()
        self.client.report_sent = True
        self.client.script = [fc.TransientError("read timed out")]
        t = NOW + WAIT
        res = self.up.upload_next(t)
        self.assertEqual(res.kind, "uncertain")
        self.assertEqual(self.status("a.jpg"), ST.UPLOADING)
        self.assertEqual([x["e"] for x in self.ledger_lines()], ["start"])  # no "fail": others keep waiting
        self.assertEqual(self.up.upload_next(t + 3600).kind, "idle")
        self.assertEqual(len(self.client.calls), 1)  # never sent again
        self.assertEqual(len(self.up.interrupted()), 1)
        # crash recovery settles it: once the wait has passed and the library doesn't have it
        self.up.recover_interrupted(t, lambda: True)
        r = self.up.recover_interrupted(t + U.RECOVER_WAIT_S, lambda: True)
        self.assertEqual(r.requeued, 1)
        self.assertEqual(self.status("a.jpg"), ST.QUEUED)

    def test_a_lost_answer_is_logged_without_names_paths_or_messages(self):
        self.ready()
        self.client.report_sent = True
        for idle_s, said in ((None, "new connection"), (738.2, "connection reused, idle 738 s")):
            cause = ConnectionAbortedError("secret words")
            cause.idle_s = idle_s
            error = fc.TransientError("secret words")
            error.__cause__ = cause
            row = self.up._row(self.db.con.execute("SELECT id FROM files").fetchone()[0])
            with self.assertLogs("flickrsync.uploader", "WARNING") as logged:
                self.up._after_error(row, NOW, error, True, 0.4)
            self.assertEqual(logged.output, [
                f"WARNING:flickrsync.uploader:upload got no answer: file {row.id}, {row.size} bytes, try 1, "
                f"ConnectionAbortedError, 0.4 s after start, {said}"])

    def test_a_server_error_after_the_last_byte_is_also_uncertain(self):
        self.ready()
        self.client.report_sent = True
        self.client.script = [fc.HttpError(503, "busy")]
        self.assertEqual(self.up.upload_next(NOW + WAIT).kind, "uncertain")
        self.assertEqual(self.status("a.jpg"), ST.UPLOADING)

    def test_an_answer_from_flickr_is_still_a_definite_failure_after_the_last_byte(self):
        self.ready()
        self.client.report_sent = True
        self.client.script = [fc.FlickrError(105, "Service currently unavailable")]
        self.assertEqual(self.up.upload_next(NOW + WAIT).kind, "retry")
        self.assertEqual(self.status("a.jpg"), ST.CLAIMED)

    def test_a_file_a_worker_has_taken_is_not_settled_into_the_ready_list_again(self):
        self.ready()
        t = NOW + WAIT
        row, _ = self.up._take_ready(t)  # a worker has it: still CLAIMED while it is checked
        self.assertEqual(self.status("a.jpg"), ST.CLAIMED)
        self.assertEqual(self.up.ready_count(), 0)
        self.assertEqual(self.up.settle(t).won, 0)
        self.assertEqual(self.up.ready_count(), 0)

    def test_a_file_put_back_while_its_worker_is_finishing_is_not_taken_by_another(self):
        self.ready()
        t = NOW + WAIT
        row, _ = self.up._take_ready(t)
        self.up._put_back(row.id)  # e.g. waiting for the API allowance; the first worker is still active
        again, _ = self.up._take_ready(t)
        self.assertIsNone(again)
        self.assertEqual(self.up.ready_count(), 1)  # not lost
        self.up._active.pop(row.id)
        self.assertEqual(self.up._take_ready(t)[0].id, row.id)

    def test_retry_timers_are_bounded(self):
        old = U.RETRY_MAX
        U.RETRY_MAX = 3
        self.addCleanup(setattr, U, "RETRY_MAX", old)
        for i in range(10):
            self.up._retry_in(i, NOW)
        self.assertEqual(len(self.up._retry), 3)

    def test_ledger_backlog_is_bounded(self):
        old = U.LEDGER_BACKLOG
        U.LEDGER_BACKLOG = 2
        self.addCleanup(setattr, U, "LEDGER_BACKLOG", old)
        self.ledger.fail = True
        self.add("a.jpg")
        row = self.up._row(self.row("a.jpg")[10])
        for _ in range(5):
            self.up._write_ledger(self.up._line("fail", row, NOW, err="x"))
        self.assertEqual(len(self.up._backlog), 2)

    def test_a_full_ledger_queue_loses_a_fail_line_before_a_done_line(self):
        old = U.LEDGER_BACKLOG
        U.LEDGER_BACKLOG = 3
        self.addCleanup(setattr, U, "LEDGER_BACKLOG", old)
        self.ledger.fail = True
        self.add("a.jpg")
        row = self.up._row(self.row("a.jpg")[10])
        self.up._write_ledger(self.up._line("done", row, NOW, id=1))
        self.up._write_ledger(self.up._line("fail", row, NOW + 1, err="x"))
        self.up._write_ledger(self.up._line("done", row, NOW + 2, id=2))
        self.up._write_ledger(self.up._line("done", row, NOW + 3, id=3))  # full: the fail line goes
        self.assertEqual([x.e for x in self.up._backlog], ["done", "done", "done"])
        self.up._write_ledger(self.up._line("done", row, NOW + 4, id=4))  # no fail left: the oldest goes
        self.assertEqual([x.id for x in self.up._backlog], [2, 3, 4])

    def test_a_slow_ledger_write_doesnt_hold_the_uploader_lock(self):
        import threading
        self.add("a.jpg")
        row = self.up._row(self.row("a.jpg")[10])
        inside, release = threading.Event(), threading.Event()
        real = self.ledger.append

        def slow(lines):
            inside.set()
            release.wait(5)
            return real(lines)
        self.ledger.append = slow
        import dataclasses
        line = dataclasses.replace(self.up._line("done", row, NOW, id=7), sha1=b"\x01" * 20)
        self.up._backlog.append(line)
        t = threading.Thread(target=self.up.flush_ledger)
        t.start()
        self.assertTrue(inside.wait(5))
        got = []
        probe = threading.Thread(target=lambda: got.append(self.up.ready_count()))
        probe.start()
        probe.join(2)
        self.assertFalse(probe.is_alive(), "ready_count waited for the shared-folder write")
        release.set()
        t.join(5)
        self.assertEqual(self.up._backlog, [])
        self.assertEqual(len([x for x in self.ledger_lines() if x["e"] == "done"]), 1)


class Recovery(UploaderBase):
    """A crash in the middle of an upload leaves the file *Uploading* and a "start" line with no "done"."""

    def crash(self, name="a.jpg", **kw):
        p = self.add(name, **kw)
        self.run_to_ready()
        row = self.up._row(self.row(name)[10])
        t = NOW + WAIT
        self.up._set(row.id, t, ST.UPLOADING)
        self.ledger.append([self.up._line("start", row, t)])
        self.sha = hashlib.sha1(p.read_bytes()).hexdigest()
        self.restart()
        return row

    def restart(self):
        self.up = U.Uploader(self.db, self.m, self.client, self.claims, self.ledger, ME, "Desk",
                             self.settings.__getitem__, pause_reason=lambda: self.pause)
        self.refreshed = []
        self.refresh_ok = True

    def recover(self, now, **kw):
        def refresh():
            self.refreshed.append(now)
            return self.refresh_ok
        return self.up.recover_interrupted(now, refresh, **kw)

    def test_nothing_interrupted_means_no_refresh(self):
        self.add("a.jpg")
        self.restart()
        r = self.recover(NOW + 5000)
        self.assertEqual((r.refreshed, self.refreshed), (False, []))

    def test_our_own_history_says_it_finished(self):
        row = self.crash()
        self.ledger.append([self.up._line("done", row, NOW + WAIT + 3, id=555)])
        r = self.recover(NOW + WAIT + 60)
        self.assertEqual((r.from_ledger, self.refreshed), (1, []))
        self.assertEqual((self.row("a.jpg")[0], self.row("a.jpg")[3]), (ST.UPLOADED, 555))
        self.assertEqual([x["e"] for x in self.ledger_lines()], ["start", "done"])  # nothing written twice

    def test_it_arrived_on_flickr_and_the_missing_done_line_is_written(self):
        self.crash()
        self.flickr(77, taken="2001-01-01 00:00:00", machine_tags=f"flickrsync:sha1={self.sha} flickrsync:by=Desk")
        r = self.recover(NOW + WAIT + 60)
        self.assertEqual((r.found, len(self.refreshed)), (1, 1))
        self.assertEqual((self.row("a.jpg")[0], self.row("a.jpg")[3]), (ST.UPLOADED, 77))
        lines = self.ledger_lines()
        self.assertEqual([x["e"] for x in lines], ["start", "done"])
        self.assertEqual(lines[1]["id"], "77")
        self.assertEqual(self.client.calls, [])

    def test_it_arrived_tagged_with_this_computers_id(self):
        self.crash()
        self.flickr(77, taken="2001-01-01 00:00:00", machine_tags=f"flickrsync:sha1={self.sha} flickrsync:by={ME}")
        self.recover(NOW + WAIT + 60)
        self.assertEqual((self.row("a.jpg")[0], self.row("a.jpg")[3]), (ST.UPLOADED, 77))

    def test_the_item_is_another_computers_upload(self):
        self.crash()
        self.flickr(78, taken="2001-01-01 00:00:00", machine_tags=f"flickrsync:sha1={self.sha} flickrsync:by=Laptop")
        self.recover(NOW + WAIT + 60)
        row = self.row("a.jpg")
        self.assertEqual((row[0], row[1], row[3]), (ST.SKIPPED, RE.ON_FLICKR, 78))
        self.assertEqual([x["e"] for x in self.ledger_lines()], ["start"])

    def test_too_soon_it_stays_uploading_and_is_never_uploaded_again(self):
        self.crash()
        r = self.recover(NOW + WAIT + 60)
        self.assertEqual((r.waiting, r.requeued), (1, 0))
        self.assertEqual(self.status("a.jpg"), ST.UPLOADING)
        self.up.settle(NOW + 10 * WAIT)
        self.assertEqual(self.up.upload_next(NOW + 10 * WAIT).kind, "idle")
        self.assertEqual(self.client.calls, [])

    def test_not_on_flickr_after_the_wait_it_goes_back_to_the_queue(self):
        self.crash()
        found = NOW + WAIT + 60
        self.recover(found)
        later = found + U.RECOVER_WAIT_S
        r = self.recover(later)
        self.assertEqual(r.requeued, 1)
        self.assertEqual(self.status("a.jpg"), ST.QUEUED)
        self.assertEqual([x["e"] for x in self.ledger_lines()], ["start", "fail"])
        self.assertEqual(self.ledger_lines()[1]["err"], "interrupted")
        self.assertEqual(self.up.claim_next(later).claimed, 1)  # and it goes through the normal steps again
        self.up.settle(later + WAIT)
        self.assertEqual(self.up.upload_next(later + WAIT).kind, "uploaded")

    def test_the_wait_counts_from_when_the_interruption_was_found_not_from_the_start(self):
        self.crash()
        found = NOW + WAIT + 5 * U.RECOVER_WAIT_S  # e.g. it stopped near the end of a very long upload
        r = self.recover(found)
        self.assertEqual((r.waiting, r.requeued), (1, 0))
        self.assertEqual(self.recover(found + U.RECOVER_WAIT_S - 1).requeued, 0)
        self.assertEqual(self.recover(found + U.RECOVER_WAIT_S).requeued, 1)
        self.assertEqual(self.up._lost, {})

    def test_the_wait_counts_across_a_restart(self):
        """Decision #244: the first look is kept on disk, so a computer that restarts every few minutes still settles."""
        self.crash()
        found = NOW + WAIT
        self.assertEqual(self.recover(found).requeued, 0)
        self.restart()  # the program is closed and started again: nothing is remembered in memory
        fid = self.row("a.jpg")[10]
        self.assertEqual(self.up._lost, {fid: (found, self.up._status_t(fid))})
        self.assertEqual(self.recover(found + U.RECOVER_WAIT_S - 1).requeued, 0)  # not before the 30 minutes
        self.restart()
        self.assertEqual(self.recover(found + U.RECOVER_WAIT_S).requeued, 1)  # counted from the first look
        self.restart()
        self.assertEqual(self.up._lost, {})  # nothing left over once it is settled

    def test_a_note_for_a_file_that_is_no_longer_uploading_is_dropped(self):
        self.db.set_state(U.LOST_KEY, '{"999": 5}')
        self.restart()
        self.crash()
        self.recover(NOW + WAIT)
        self.assertNotIn(999, self.up._lost)
        self.assertNotIn("999", self.db.get_state(U.LOST_KEY))

    def test_a_note_of_an_earlier_upload_of_the_same_id_is_not_used(self):
        """A restored or rebuilt database can reuse an id: the look counts only for the same upload (its status time)."""
        row = self.crash()
        self.db.set_state(U.LOST_KEY, json.dumps({str(row.id): [NOW - 99 * U.RECOVER_WAIT_S, 1]}))
        self.restart()
        r = self.recover(NOW + WAIT)
        self.assertEqual((r.waiting, r.requeued), (1, 0))  # a fresh wait, not requeued at once

    def test_the_note_is_dropped_before_the_file_uploads_again(self):
        p = self.add("a.jpg")
        self.run_to_ready()
        fid = self.row("a.jpg")[10]
        self.up._lost[fid] = (1, 1)
        with self.up._lock:
            self.up._save_lost()
        self.assertIn(str(fid), self.db.get_state(U.LOST_KEY))
        self.up.upload_next(NOW + WAIT)
        self.assertNotIn(str(fid), self.db.get_state(U.LOST_KEY) or "")

    def test_nothing_is_written_when_nothing_changed(self):
        self.crash()
        self.recover(NOW + WAIT)
        with mock.patch.object(self.db, "set_state") as write:
            self.recover(NOW + WAIT + 10)
        write.assert_not_called()

    def test_a_damaged_note_is_ignored(self):
        self.db.set_state(U.LOST_KEY, "not json")
        self.restart()
        self.assertEqual(self.up._lost, {})

    def test_when_the_library_cant_be_read_it_never_guesses(self):
        self.crash()
        self.refresh_ok = False
        r = self.recover(NOW + WAIT + U.RECOVER_WAIT_S + 1)
        self.assertEqual((r.waiting, r.requeued, r.problems), (1, 0, 0))
        self.assertEqual(self.status("a.jpg"), ST.UPLOADING)
        r = self.recover(NOW + WAIT + U.RECOVER_GIVE_UP_S)
        self.assertEqual(r.problems, 1)
        self.assertEqual(self.status("a.jpg"), ST.PROBLEM)
        ev = self.con.execute("SELECT detail FROM events").fetchone()[0]
        self.assertIn("couldn't be confirmed", ev)

    def test_a_refresh_that_raises_counts_as_not_read(self):
        self.crash()

        def boom():
            raise RuntimeError("network")
        r = self.up.recover_interrupted(NOW + WAIT + U.RECOVER_WAIT_S, boom)
        self.assertEqual((r.refreshed, r.waiting, r.requeued), (False, 1, 0))

    def test_the_user_settles_a_problem(self):
        self.crash()
        self.refresh_ok = False
        self.recover(NOW + WAIT + U.RECOVER_GIVE_UP_S)
        fid = self.row("a.jpg")[10]
        self.assertTrue(self.up.resolve_interrupted(fid, True, NOW + 99999))
        self.assertEqual((self.status("a.jpg"), self.row("a.jpg")[1]), (ST.SKIPPED, RE.ON_FLICKR))
        self.assertFalse(self.up.resolve_interrupted(fid, False, NOW + 99999))  # no longer a problem

    def test_upload_again_after_a_problem(self):
        self.crash()
        self.refresh_ok = False
        self.recover(NOW + WAIT + U.RECOVER_GIVE_UP_S)
        self.assertTrue(self.up.resolve_interrupted(self.row("a.jpg")[10], False, NOW + 99999))
        self.assertEqual(self.status("a.jpg"), ST.QUEUED)

    def test_an_upload_running_now_is_not_treated_as_interrupted(self):
        self.add("a.jpg")
        self.run_to_ready()
        seen = []
        up = self.up

        class Spy(FakeClient):
            def upload(s, *a, **kw):
                seen.append(up.interrupted())
                return FakeClient.upload(s, *a, **kw)
        up.client = Spy()
        self.assertEqual(up.upload_next(NOW + WAIT).kind, "uploaded")
        self.assertEqual(seen, [[]])


class SlowClient(FakeClient):
    """Takes a moment per upload and notes how many ran at the same time."""

    def __init__(self, delay=0.05):
        super().__init__()
        self.delay = delay
        self.lock = threading.Lock()
        self.running = 0
        self.most = 0

    def upload(self, fileobj, size, filename, params, **kw):
        with self.lock:
            self.running += 1
            self.most = max(self.most, self.running)
        try:
            time.sleep(self.delay)
            with self.lock:
                return FakeClient.upload(self, fileobj, size, filename, params, **kw)
        finally:
            with self.lock:
                self.running -= 1


class Concurrency(UploaderBase):
    def build(self, setting, *, removable=False, files_n=6, limiter=None, cap=0, delay=0.05):
        self.client = SlowClient(delay)
        self.setting_value = setting
        self.par = parallel.Parallelism(lambda: self.setting_value, lambda: cap)
        self.up = U.Uploader(self.db, self.m, self.client, self.claims, self.ledger, ME, "Desk",
                             self.settings.__getitem__, parallel=self.par, limiter=limiter, cap_kbs=lambda: cap,
                             is_removable=lambda root: removable)
        for i in range(files_n):
            self.add(f"f{i}.jpg")
        self.run_to_ready()

    def drain(self, threads=4):
        results = []
        lock = threading.Lock()

        def worker():
            misses = 0
            while misses < 400:
                r = self.up.upload_next(NOW + WAIT)
                if r.kind in ("idle", "limited"):
                    if r.kind == "idle" and self.up.ready_count() == 0 and self.up.active_count() == 0:
                        return
                    misses += 1
                    time.sleep(0.005)
                    continue
                with lock:
                    results.append(r)
        ts = [threading.Thread(target=worker) for _ in range(threads)]
        for t in ts:
            t.start()
        for t in ts:
            t.join(30)
        return results

    def test_never_more_at_once_than_the_setting(self):
        self.build(2, delay=0.2)
        results = self.drain()
        self.assertEqual([r.kind for r in results].count("uploaded"), 6)
        self.assertEqual(self.client.most, 2)
        self.assertEqual(self.con.execute("SELECT count(*) FROM files WHERE status = ?", (ST.UPLOADED,)).fetchone()[0], 6)
        self.assertEqual(len({c["filename"] for c in self.client.calls}), 6)  # each file once

    def test_four_at_once(self):
        self.build(4, files_n=4, delay=0.5)  # long enough for all four to be running together
        self.drain()
        self.assertEqual(self.client.most, 4)

    def test_one_at_a_time(self):
        self.build(1)
        self.drain()
        self.assertEqual(self.client.most, 1)

    def test_large_files_run_alone(self):
        old = parallel.LARGE_BYTES
        parallel.LARGE_BYTES = 10
        self.addCleanup(setattr, parallel, "LARGE_BYTES", old)
        self.build(4)
        self.drain()
        self.assertEqual(self.client.most, 1)

    def test_at_most_two_from_a_removable_drive(self):
        self.build(4, removable=True, delay=0.2)
        self.drain()
        self.assertEqual(self.client.most, 2)

    def test_files_are_reported_limited_when_the_number_at_once_is_reached(self):
        self.build(1)
        self.up._active[999999] = parallel.Job(size=1)  # one upload already running
        self.assertEqual(self.up.upload_next(NOW + WAIT).kind, "limited")
        del self.up._active[999999]
        self.assertEqual(self.up.upload_next(NOW + WAIT).kind, "uploaded")

    def test_a_failed_upload_sends_the_automatic_level_to_one(self):
        self.build("auto", files_n=2)
        self.assertEqual(self.par.limit(NOW), 2)
        self.client.script = [fc.RateLimited(60)]
        self.up.upload_next(NOW + WAIT)
        self.assertEqual(self.par.limit(NOW + WAIT), 1)

    def test_the_speed_cap_paces_the_bytes_and_is_recorded(self):
        waits = []
        t = [0.0]

        def sleep(s):
            waits.append(s)
            t[0] += s
        limiter = parallel.SpeedLimiter(lambda: 1, clock=lambda: t[0], sleep=sleep)  # 1 KB/s
        self.build(1, files_n=1, limiter=limiter, cap=1)
        size = (self.root / "f0.jpg").stat().st_size
        self.assertEqual(self.up.upload_next(NOW + WAIT).kind, "uploaded")
        self.assertGreater(sum(waits), size / 1024 - 1.5)
        self.assertEqual(self.con.execute("SELECT cap_kbs FROM upload_stats WHERE outcome = 0").fetchone()[0], 1)


class LevelNow(UploaderBase):
    def test_the_level_is_told_only_while_something_uploads(self):
        par = parallel.Parallelism(lambda: "auto")
        up = U.Uploader(self.db, self.m, self.client, self.claims, self.ledger, ME, "Desk",
                        self.settings.__getitem__, parallel=par)
        self.assertIsNone(up.level_now(NOW))
        up._active[1] = parallel.Job(size=1000)
        self.assertEqual(up.level_now(NOW), (2, None))
        up._active[2] = parallel.Job(size=parallel.LARGE_BYTES + 1)
        self.assertEqual(up.level_now(NOW), (1, None))


class Statistics(UploaderBase):
    def rows(self):
        return self.con.execute(
            "SELECT outcome, kind, size, hash_ms, check_ms, upload_ms, wait_ms, cap_kbs FROM upload_stats ORDER BY rowid"
        ).fetchall()

    def test_an_upload_gets_one_row_with_its_times(self):
        p = self.add("a.jpg")
        self.run_to_ready()
        self.up.upload_next(NOW + WAIT)
        (row,) = self.rows()
        self.assertEqual((row[0], row[1], row[2]), (stats.UPLOADED, D.KIND.photo, p.stat().st_size))
        self.assertIsNotNone(row[3])  # hashing
        self.assertIsNotNone(row[4])  # checking
        self.assertGreaterEqual(row[3], 0)

    def test_a_file_found_on_flickr_when_checked_gets_a_row(self):
        self.make("x.jpg", photo(taken="2018:03:01 10:00:00"))
        self.flickr(5, taken="2018-03-01 10:00:00", title="x")
        self.scan()
        self.m.check_pending(NOW)
        (row,) = self.rows()
        self.assertEqual(row[0], stats.ON_FLICKR)
        self.assertIsNotNone(row[4])

    def test_found_on_flickr_at_claim_time_gets_a_row(self):
        p = self.add("a.jpg")
        sha = hashlib.sha1(p.read_bytes()).hexdigest()
        self.flickr(9, taken="2001-01-01 00:00:00", machine_tags=f"flickrsync:sha1={sha}")
        self.up.claim_next(NOW)
        (row,) = self.rows()
        self.assertEqual(row[0], stats.ON_FLICKR)
        self.assertIsNotNone(row[3])

    def test_a_local_copy_gets_an_other_skip_row(self):
        data = photo(taken="2018:03:01 10:00:00", scan=b"same")
        self.add("a.jpg", data=data)
        self.add("b.jpg", data=photo(taken="2018:03:02 10:00:00", scan=b"other"))
        (self.root / "b.jpg").write_bytes(data)
        os.utime(self.root / "b.jpg", (OLD, OLD))
        self.scan()
        self.m.check_pending(NOW)
        self.up.claim_next(NOW)
        self.assertEqual([r[0] for r in self.rows()], [stats.OTHER_SKIP])

    def test_errors_are_recorded(self):
        self.add("a.jpg")
        self.run_to_ready()
        self.client.script = [fc.FlickrError(5, "bad file")]
        self.up.upload_next(NOW + WAIT)
        self.assertEqual([r[0] for r in self.rows()], [stats.ERROR])

    def test_vanished_files_leave_no_row(self):
        p = self.add("a.jpg")
        self.run_to_ready()
        p.unlink()
        self.up.upload_next(NOW + WAIT)
        self.assertEqual(self.rows(), [])

    def test_outcome_codes(self):
        self.assertEqual(stats.outcome_for(ST.UPLOADED, None), stats.UPLOADED)
        self.assertEqual(stats.outcome_for(ST.SKIPPED, RE.BY_OTHER), stats.ON_FLICKR)
        self.assertEqual(stats.outcome_for(ST.SKIPPED, RE.LOCAL_COPY), stats.OTHER_SKIP)
        self.assertEqual(stats.outcome_for(ST.PROBLEM, None), stats.ERROR)
        self.assertIsNone(stats.outcome_for(ST.REVIEW, None))
        self.assertIsNone(stats.outcome_for(ST.QUEUED, None))


if __name__ == "__main__":
    unittest.main()


class RememberedMatches(UploaderBase):
    """Decision #211: a file matched by content-free rules is fingerprinted afterwards and gets a ``match`` line."""

    def matched(self, name="IMG_0001.jpg", fid=77, data=None, **kw):
        self.flickr(fid, **kw)
        p = self.make(name, data if data is not None else photo())
        self.scan()
        self.m.check_pending(NOW)
        return p

    def sha1(self, name):
        return self.con.execute("SELECT sha1 FROM files WHERE name = ?", (name,)).fetchone()[0]

    def match_lines(self):
        return [x for x in self.ledger_lines() if x["e"] == "match"]

    def test_a_matched_file_gets_its_fingerprint_and_one_match_line(self):
        p = self.matched()
        self.assertEqual(self.status("IMG_0001.jpg"), ST.SKIPPED)
        self.assertIsNone(self.sha1("IMG_0001.jpg"))
        self.assertEqual(self.up.hash_matches(NOW), 1)
        sha = hashlib.sha1(p.read_bytes())
        self.assertEqual(self.sha1("IMG_0001.jpg"), sha.digest())
        lines = self.match_lines()
        self.assertEqual(len(lines), 1)
        self.assertEqual((lines[0]["sha1"], lines[0]["id"], lines[0]["how"], lines[0]["path"]),
                         (sha.hexdigest(), "77", "strong", "IMG_0001.jpg"))
        self.assertEqual(self.client.calls, [])  # nothing went to Flickr
        self.assertEqual(self.up.hash_matches(NOW), 0)  # once only
        self.assertEqual(len(self.match_lines()), 1)

    def test_the_line_reads_back_as_a_valid_ledger_line(self):
        self.matched()
        self.up.hash_matches(NOW)
        self.assertIsNotNone(exchange.parse_ledger(self.match_lines()[0]))

    def test_nothing_happens_before_the_first_scan_has_finished(self):
        self.matched()
        self.con.execute("UPDATE folders SET scan_t = NULL")
        self.assertEqual(self.up.hash_matches(NOW), 0)
        self.assertIsNone(self.sha1("IMG_0001.jpg"))
        self.con.execute("UPDATE folders SET scan_t = ?", (NOW,))
        self.make("new.jpg", photo(taken="2018:04:01 10:00:00", scan=b"n" * 64))
        self.scan()  # a new file is waiting to be checked
        self.assertEqual(self.up.hash_matches(NOW), 0)
        self.m.check_pending(NOW)
        self.assertEqual(self.up.hash_matches(NOW), 1)

    def test_a_file_over_the_limit_is_left_alone(self):
        self.matched()
        old = U.MATCH_HASH_MAX
        U.MATCH_HASH_MAX = 10
        self.addCleanup(setattr, U, "MATCH_HASH_MAX", old)
        self.assertEqual(self.up.hash_matches(NOW), 0)
        self.assertEqual(self.match_lines(), [])

    def test_a_file_that_changed_since_the_scan_is_not_fingerprinted(self):
        p = self.matched()
        p.write_bytes(p.read_bytes() + b"x")
        self.assertEqual(self.up.hash_matches(NOW), 0)
        self.assertIsNone(self.sha1("IMG_0001.jpg"))
        self.assertEqual(self.match_lines(), [])

    def test_files_not_matched_by_those_rules_are_left_alone(self):
        self.add("up.jpg")  # waiting to upload, not matched
        self.assertEqual(self.up.hash_matches(NOW), 0)
        self.con.execute("UPDATE files SET status = ?, reason = ?, how = ?, flickr_id = 5",
                         (ST.SKIPPED, RE.ON_FLICKR, D.HOW.exact))
        self.assertEqual(self.up.hash_matches(NOW), 0)  # exact matches already have their fingerprint on Flickr
        self.con.execute("UPDATE files SET how = ?, reason = ?", (D.HOW.strong, RE.MARKED_SAME))
        self.assertEqual(self.up.hash_matches(NOW), 0)  # a Review choice is already recorded in the decisions
        self.assertEqual(self.match_lines(), [])

    def test_a_second_copy_of_the_same_bytes_writes_no_second_line(self):
        data = photo()
        self.flickr(77)
        self.make("a/IMG_0001.jpg", data)
        self.make("b/IMG_0001.jpg", data)
        self.scan()
        self.m.check_pending(NOW)
        self.assertEqual(self.up.hash_matches(NOW), 2)
        self.assertEqual(self.sha1("IMG_0001.jpg") is not None, True)
        self.assertEqual(len(self.match_lines()), 1)

    def test_it_waits_while_the_ledger_cannot_be_written(self):
        self.matched()
        self.up._backlog.extend([object()] * (U.LEDGER_BACKLOG // 2))
        self.assertEqual(self.up.hash_matches(NOW), 0)
        self.assertIsNone(self.sha1("IMG_0001.jpg"))

    def test_it_stops_when_asked_and_skips_drives_that_may_not_be_read(self):
        self.matched()
        self.assertEqual(self.up.hash_matches(NOW, stop=lambda: True), 0)
        self.assertEqual(self.up.hash_matches(NOW, allowed=lambda root: False), 0)
        self.assertIsNone(self.sha1("IMG_0001.jpg"))
        self.assertEqual(self.up.hash_matches(NOW), 1)

    def test_rows_that_are_skipped_every_time_cannot_starve_the_rest(self):
        """More unreadable rows than one run looks at, ahead of a good one: later runs carry on past them."""
        for i in range(12):
            self.matched(f"BAD_{i:02d}.jpg", fid=100 + i, data=photo() + bytes([i]), title=f"BAD_{i:02d}")
        self.matched("GOOD.jpg", fid=200, data=photo() + b"good", title="GOOD")

        def hasher(path, stop=None):
            if "BAD_" in str(path):
                raise OSError("unreadable")
            return hashlib.sha1(Path(path).read_bytes()).digest()

        got = [self.up.hash_matches(NOW, limit=1, hasher=hasher) for _ in range(3)]
        self.assertEqual(sum(got), 1)
        self.assertIsNotNone(self.sha1("GOOD.jpg"))
        self.assertEqual([x["id"] for x in self.match_lines()], ["200"])

    def test_the_line_is_on_disk_when_the_run_ends(self):
        self.matched()
        self.up.hash_matches(NOW)
        self.assertEqual(len(self.match_lines()), 1)  # no flush_ledger() here

    def test_the_original_file_is_never_changed(self):
        p = self.matched()
        before = (p.read_bytes(), os.stat(p).st_mtime)
        self.up.hash_matches(NOW)
        self.assertEqual((p.read_bytes(), os.stat(p).st_mtime), before)

    def test_another_computer_finds_it_by_fingerprint_with_no_download(self):
        """The point of the feature: the other computer reads the line and knows the bytes are on Flickr."""
        p = self.matched()
        self.up.hash_matches(NOW)
        self.up.flush_ledger()
        other = D.Database(self.tmp / "data2")
        self.addCleanup(other.close)
        pl = shared.PeerLedger(other, self.shared, OTHER)
        pl.poll(NOW)
        self.assertEqual(pl.lookup(hashlib.sha1(p.read_bytes()).digest()), (D.PEER.MATCH, 77, ME))
