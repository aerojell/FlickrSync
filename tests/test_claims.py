"""The claim rules (decision #160), with the app's own code on two simulated computers.

The cases are those of ``tools/claims_model.py``. Each computer holds the same files, has its own copy of the shared
folder, and sees another's upload in its library list ten minutes later. A file must be sent exactly once.
"""
import dataclasses
import hashlib
import os
import random
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

import support  # noqa: F401
import simnet
from flickrcommon import flickrclient as fc
from flickrsync import db as D
from flickrsync import jobs
from flickrsync import matcher as M
from flickrsync import review
from flickrsync import scanner
from flickrsync import shared as SH
from flickrsync import uploader as U
from test_matcher import OLD, photo

ST, RE = D.STATUS, D.REASON
NOW = simnet.NOW
STEP = 20 * 60
HOUR = 3600
DAY = 24 * HOUR
LIBRARY_LAG = 10 * 60
SLOW = os.environ.get("FLICKRSYNC_SLOW_TESTS") == "1"


class Died(BaseException):
    """The computer stopped for good in the middle of an upload."""


class Client:
    def __init__(self, world, node):
        self.world, self.node = world, node
        self.during = None  #: called once, while the next upload is being sent
        self.error = None  #: raised before anything arrives, for as long as it is set
        self.lose_answer = False  #: the next upload arrives, but the answer doesn't

    def upload(self, fileobj, size, filename, params, *, content_type="", on_progress=None):
        while fileobj.read(65536):
            pass
        if self.error is not None:
            raise self.error
        if self.during is not None:
            during, self.during = self.during, None
            during()
        sha1 = params["tags"].split("flickrsync:sha1=")[1].split()[0]
        item = self.world.arrived(sha1, self.node)
        if on_progress is not None:
            on_progress(size)
        if self.lose_answer:
            self.lose_answer = False
            raise OSError("the connection dropped")
        return item


class Node:
    def __init__(self, world, base, cid, name, files):
        self.world = world
        self.c = simnet.Computer(base, world.cloud, cid, name)
        self.c.shared.mkdir(parents=True)
        self.c.cat.set_meta("full_read_t", NOW)
        self.photos = base / cid / "photos"
        self.photos.mkdir()
        for filename, data in files.items():
            p = self.photos / filename
            p.write_bytes(data)
            os.utime(p, (OLD, OLD))
        self.folder = scanner.add_folder(self.c.db, str(self.photos), D.MODE.WATCHED, NOW)
        scanner.scan_folder(self.c.db, self.folder, full=True, now=NOW)
        self.m = M.Matcher(self.c.db, self.c.cat, peer_check=self.c.peers.check, decision_check=self.c.decisions.dated)
        self.client = Client(world, self)
        self.pause = None
        self.asleep_until = 0
        self.gone = False
        self.listed = 0  # how much of the library has reached this computer's list
        self.up = U.Uploader(self.c.db, self.m, self.client, self.c.claims, self.c.ledger, cid, self.c.name,
                             {"privacy": "private", "strip_people": False, "claim_wait_min": 10,
                              "upload_order": "oldest"}.__getitem__, pause_reason=lambda: self.pause)

    def awake(self, now):
        return not self.gone and now >= self.asleep_until

    def sync(self):
        self.c.push()
        self.c.pull(self.world.rng, 1.0, 0.0)

    def read_library(self, now):
        while self.listed < len(self.world.items) and self.world.items[self.listed][1] <= now - LIBRARY_LAG:
            sha1, t, name, item = self.world.items[self.listed]
            self.c.put_photo(item, now, uploaded=t, machine_tags=f"flickrsync:sha1={sha1} flickrsync:by={name}")
            self.listed += 1

    def step(self, now, upload=True):
        """What the app's jobs and one upload worker do."""
        self.read_library(now)
        self.c.peers.poll(now)
        self.c.decisions.poll(now)
        self.c.claims.fold_in()
        self.c.claims.prune(now)
        self.m.check_pending(now)
        self.c.decisions.apply_to_files(self.m, now)
        if self.pause or self.up.block:
            self.up.keep_claims(now)
        else:
            self.up.review_deferred(now)
            self.up.claim_next(now)
            self.up.settle(now)
        self.up.recover_interrupted(now, lambda: True)
        if upload:
            for _ in range(10):
                if self.up.upload_next(now).kind not in ("uploaded", "skipped", "uncertain"):
                    break
        self.up.flush_ledger()

    def status(self, filename):
        return self.c.db.con.execute("SELECT status, reason FROM files WHERE name = ?", (filename,)).fetchone()


class World:
    def __init__(self, test, files=1, seed=0):
        tmp = tempfile.TemporaryDirectory()
        test.addCleanup(tmp.cleanup)
        base = Path(tmp.name)
        self.rng = random.Random(seed)
        self.cloud = simnet.Cloud(base / "cloud")
        self.items = []  # (sha1 hex, time, computer name, Flickr ID)
        self.now = NOW
        self.sender = None
        data = {f"f{i}.jpg": photo(taken=f"2018:03:{i + 1:02d} 10:00:00", scan=bytes([i]) * 64) for i in range(files)}
        self.a = Node(self, base, "aaaaaa", "DESKTOP", data)
        self.b = Node(self, base, "bbbbbb", "LAPTOP", data)
        self.nodes = (self.a, self.b)
        for n in self.nodes:
            test.addCleanup(n.c.close)

    def arrived(self, sha1, node):
        self.items.append((sha1, self.now, node.c.name, 1000 + len(self.items)))
        return self.items[-1][3]

    def step(self):
        for n in self.nodes:
            if n.awake(self.now):
                n.sync()
                busy = n is self.sender
                n.step(self.now, upload=not busy)
                n.sync()

    def run(self, until):
        while self.now < NOW + until:
            self.step()
            self.now += STEP

    def sent(self):
        out = {}
        for sha1, *_ in self.items:
            out[sha1] = out.get(sha1, 0) + 1
        return sorted(out.values())


class Cases(unittest.TestCase):
    def test_both_start_together(self):
        w = World(self, files=3)
        w.run(2 * HOUR)
        self.assertEqual(w.sent(), [1, 1, 1])
        self.assertEqual({w.b.status(f"f{i}.jpg") for i in range(3)}, {(ST.SKIPPED, RE.BY_OTHER)})
        self.assertEqual(w.a.c.db.con.execute("SELECT count(*) FROM own_claims").fetchone()[0], 0)

    def test_the_winner_never_comes_back_after_claiming(self):
        w = World(self)
        w.step()
        w.a.gone = True
        w.now += STEP
        w.run(5 * HOUR)
        self.assertEqual(w.sent(), [])
        self.assertEqual(w.b.status("f0.jpg"), (ST.SKIPPED, RE.CLAIMED_BY_OTHER))  # only left to it for now
        w.run(8 * HOUR)
        self.assertEqual((w.sent(), w.b.status("f0.jpg")[0]), ([1], ST.UPLOADED))

    def test_a_paused_computer_releases_its_claim_at_once(self):
        w = World(self)
        w.step()
        w.a.pause = "paused by you"
        w.now += STEP
        w.run(2 * HOUR)
        self.assertEqual((w.sent(), w.b.status("f0.jpg")[0]), ([1], ST.UPLOADED))

    def test_two_paused_computers_do_not_renew_past_each_other(self):
        w = World(self)
        w.b.asleep_until = NOW + HOUR
        w.step()
        w.a.pause = "paused by you"
        w.now += STEP
        w.run(HOUR + STEP)
        w.b.pause = "paused by you"
        w.run(6 * HOUR)
        w.a.pause = w.b.pause = None
        w.run(9 * HOUR)
        self.assertEqual(w.sent(), [1])

    def test_the_winner_stops_for_good_in_the_middle_of_an_upload(self):
        w = World(self)

        def die():
            w.a.sync()
            w.a.gone = True
            raise Died()

        w.a.client.during = die
        with self.assertRaises(Died):
            w.run(HOUR)
        w.now += STEP
        w.run(23 * HOUR)
        self.assertEqual(w.sent(), [])  # a started upload holds the file for 24 hours
        w.run(26 * HOUR)
        self.assertEqual((w.sent(), w.b.status("f0.jpg")[0]), ([1], ST.UPLOADED))

    def test_sleeping_through_a_claim(self):
        for first_back, second_back in ((7 * HOUR, 6 * HOUR), (2 * DAY, 0)):
            w = World(self)
            w.step()
            w.a.asleep_until = NOW + first_back
            w.b.asleep_until = NOW + second_back
            w.now += STEP
            w.run(first_back + 3 * HOUR)
            self.assertEqual(w.sent(), [1], (first_back, second_back))

    def test_retrying_for_hours(self):
        w = World(self)
        w.a.client.error = w.b.client.error = OSError("no network")
        w.run(20 * HOUR)
        w.a.client.error = w.b.client.error = None
        w.run(23 * HOUR)
        self.assertEqual(w.sent(), [1])

    def test_a_computer_that_keeps_failing_to_send_lets_another_take_the_file(self):
        w = World(self)
        w.a.client.error = OSError("no route to the upload address")
        w.b.asleep_until = NOW + HOUR
        w.run(8 * HOUR)
        self.assertEqual((w.sent(), w.b.status("f0.jpg")[0]), ([1], ST.UPLOADED))
        self.assertNotEqual(w.a.status("f0.jpg")[0], ST.PROBLEM)

    def test_a_file_that_cant_be_read_becomes_a_problem_and_another_computer_takes_it(self):
        w = World(self)
        w.step()  # claimed, with its fingerprint known
        w.now += STEP
        real = U.sha1_of

        def sha1_of(path, stop=None):
            if path.startswith(str(w.a.photos)):
                raise PermissionError(13, "Permission denied")
            return real(path, stop)

        w.a.client.error = PermissionError(13, "Permission denied")
        w.b.asleep_until = NOW + HOUR
        with mock.patch.object(U, "sha1_of", sha1_of):
            w.run(8 * HOUR)
        self.assertEqual((w.sent(), w.a.status("f0.jpg")[0]), ([1], ST.PROBLEM))
        said = w.a.c.db.con.execute("SELECT detail FROM events ORDER BY id DESC LIMIT 1").fetchone()[0]
        self.assertIn("can't be read: Permission denied", said)

    def test_a_computer_whose_login_is_rejected_gives_the_file_up(self):
        w = World(self)
        w.a.client.error = fc.FlickrError(98, "Invalid auth token")
        w.run(3 * HOUR)
        self.assertEqual((w.sent(), w.b.status("f0.jpg")[0]), ([1], ST.UPLOADED))

    def test_a_computer_whose_drive_is_unplugged_gives_the_file_up(self):
        w = World(self)
        w.step()
        w.a.photos.rename(w.a.photos.with_name("unplugged"))
        w.now += STEP
        w.run(3 * HOUR)
        self.assertEqual((w.sent(), w.b.status("f0.jpg")[0]), ([1], ST.UPLOADED))

    def test_an_upload_that_takes_30_hours(self):
        w = World(self)

        def thirty_hours():
            w.sender = w.a
            w.run(w.now - NOW + 30 * HOUR)
            w.sender = None

        w.a.client.during = thirty_hours
        w.run(HOUR)
        w.run(36 * HOUR)
        self.assertEqual(w.sent(), [1])

    def test_a_lost_answer(self):
        w = World(self)
        w.a.client.lose_answer = True
        w.run(4 * HOUR)
        self.assertEqual((w.sent(), w.a.status("f0.jpg")[0]), ([1], ST.UPLOADED))
        self.assertEqual(w.b.status("f0.jpg"), (ST.SKIPPED, RE.BY_OTHER))

    def sha1(self, node):
        return hashlib.sha1((node.photos / "f0.jpg").read_bytes()).digest()

    def in_review(self, node):
        node.c.db.con.execute("UPDATE files SET status = ?, sha1 = ?", (ST.REVIEW, self.sha1(node)))

    def choose_upload(self, w):
        w.a.c.decisions.record(self.sha1(w.a), D.DECISION.UPLOAD, None, w.now)

    def test_upload_anyway_with_the_other_computer_back_a_day_later(self):
        w = World(self)
        for n in w.nodes:
            n.m.check_pending(NOW)
            self.in_review(n)
        w.b.asleep_until = NOW + DAY
        self.choose_upload(w)
        w.run(DAY + 3 * HOUR)
        self.assertEqual(w.sent(), [1])
        self.assertEqual(w.b.status("f0.jpg")[0], ST.SKIPPED)

    def test_upload_anyway_on_a_file_already_sent_sends_it_once_more(self):
        w = World(self)
        w.run(2 * HOUR)
        for n in w.nodes:
            self.in_review(n)
        self.choose_upload(w)
        w.run(8 * HOUR)
        self.assertEqual(w.sent(), [2])

    def test_an_interrupted_upload_again_is_not_proved_by_the_older_item(self):
        w = World(self)
        w.run(2 * HOUR)
        self.in_review(w.a)
        self.choose_upload(w)
        w.a.c.db.con.execute("UPDATE files SET status = ?, status_t = ?", (ST.UPLOADING, w.now))
        w.run(5 * HOUR)
        self.assertEqual(w.sent(), [2])


    def test_a_second_upload_holds_the_file_before_the_library_list_has_it(self):
        w = World(self)
        w.run(2 * HOUR)
        sha1 = self.sha1(w.a)
        w.b.c.peers.poll(w.now)  # it knows of the first upload
        w.a.c.decisions.record(sha1, D.DECISION.UPLOAD, None, w.now - 60)
        w.a.sync()
        w.b.sync()
        w.b.c.decisions.poll(w.now)
        w.a.c.ledger.append([w.a.up._line("start", w.a.up._row(1), w.now)])
        w.a.sync()
        w.b.sync()
        w.b.c.peers.poll(w.now)
        local = type("L", (), {"sha1": sha1})()
        self.assertEqual(w.b.c.peers.check(local, w.now, w.now - 60)[0], RE.CLAIMED_BY_OTHER)

    # ---- the Skipped tab's buttons (decision #195)

    def press(self, w, node, jobs=None):
        """**Upload anyway** / **Upload again** on this computer's Skipped tab."""
        services = SimpleNamespace(
            db=node.c.db, matcher=node.m, decisions=node.c.decisions, peer_ledger=node.c.peers, jobs=jobs, peer_info=[SimpleNamespace(id="aaaaaa", hb=SimpleNamespace(name="DESKTOP"))],
            settings={"max_photo_mb": 200, "max_video_mb": 1024, "upload_photos": True, "upload_videos": True},
            engine=SimpleNamespace(wake=lambda name: None), clock=lambda: w.now)
        return review.upload_skipped(services, node.c.db.con.execute("SELECT id FROM files").fetchone()[0])

    def skipped(self, node, reason=RE.POSSIBLE_MATCH, flickr_id=None):
        node.c.db.con.execute("UPDATE files SET status = ?, reason = ?, flickr_id = ?, sha1 = NULL, peer = NULL",
                              (ST.SKIPPED, reason, flickr_id))

    def test_the_button_does_not_send_what_another_computer_already_sent(self):
        w = World(self)
        for n in w.nodes:
            self.skipped(n)
        self.assertEqual(self.press(w, w.a), (200, {"ok": True}))
        w.run(2 * HOUR)
        self.assertEqual((w.sent(), w.b.status("f0.jpg")[0]), ([1], ST.SKIPPED))  # no fingerprint: not told
        status, body = self.press(w, w.b)
        self.assertEqual((status, w.b.status("f0.jpg")), (200, (ST.SKIPPED, RE.BY_OTHER)))
        self.assertIn("DESKTOP", body["message"])
        w.run(8 * HOUR)
        self.assertEqual(w.sent(), [1])

    def test_a_second_press_keeps_the_first_choices_time(self):
        w = World(self)
        for n in w.nodes:
            self.skipped(n)
        self.press(w, w.a)
        first = w.a.c.decisions.dated(self.sha1(w.a))
        w.a.sync()
        w.now += STEP
        w.b.sync()
        self.assertEqual(self.press(w, w.b)[0], 200)  # not sent yet: it is queued
        self.assertEqual(w.b.c.decisions.dated(self.sha1(w.b)), first)
        w.run(8 * HOUR)
        self.assertEqual(w.sent(), [1])

    def test_the_button_waits_while_another_computer_is_sending(self):
        w = World(self)
        self.skipped(w.b)
        w.a.c.ledger.append([w.a.up._line("start", dataclasses.replace(w.a.up._row(1), sha1=self.sha1(w.a)), w.now)])
        w.a.sync()
        w.b.sync()
        status, body = self.press(w, w.b)
        self.assertEqual((status, w.b.status("f0.jpg")[0]), (409, ST.SKIPPED))
        self.assertIn("DESKTOP is uploading", body["error"])
        self.assertIsNone(w.b.c.decisions.dated(self.sha1(w.b)))

    def test_upload_again_after_every_deletion(self):
        w = World(self)
        w.run(2 * HOUR)
        for times in (2, 3):
            item = w.items[-1][3]
            for n in w.nodes:
                n.read_library(w.now)
                self.assertTrue(n.c.cat.tombstone(item, w.now, "reread"))
                self.skipped(n, RE.DELETED, item)
            w.now += STEP
            self.assertEqual(self.press(w, w.a), (200, {"ok": True}))
            w.run(w.now - NOW + 2 * HOUR)
            self.assertEqual(w.sent(), [times])

    def test_another_computers_same_choice_is_kept(self):
        w = World(self)
        w.items.append(("0" * 40, NOW - DAY, "DESKTOP", 555))
        for n in w.nodes:
            n.read_library(NOW)
            self.skipped(n)
        w.a.c.decisions.record(self.sha1(w.a), D.DECISION.SAME, 555, w.now)
        w.a.sync()
        w.b.sync()
        status, body = self.press(w, w.b)
        self.assertEqual((status, w.b.status("f0.jpg")), (200, (ST.SKIPPED, RE.MARKED_SAME)))
        self.assertEqual(body["flickr_id"], 555)
        self.assertEqual(w.b.c.decisions.dated(self.sha1(w.b))[0], D.DECISION.SAME)

    def sent_but_not_listed(self):
        """A has sent the file; B has A's history but not yet the library list."""
        w = World(self)
        for n in w.nodes:
            self.skipped(n)
        self.press(w, w.a)
        w.b.asleep_until = NOW + 2 * HOUR
        w.run(2 * HOUR)
        w.b.sync()
        self.assertEqual(w.sent(), [1])
        return w

    def test_an_upload_not_yet_listed_keeps_the_button(self):
        w = self.sent_but_not_listed()
        status, body = self.press(w, w.b)
        self.assertEqual((status, w.b.status("f0.jpg")), (200, (ST.SKIPPED, RE.POSSIBLE_MATCH)))
        self.assertIn("hasn't seen it", body["message"])
        w.run(8 * HOUR)
        self.assertEqual(w.sent(), [1])

    def test_an_upload_gone_before_it_was_ever_listed_can_be_sent_again(self):
        w = self.sent_but_not_listed()
        w.now += 3 * DAY
        w.b.listed = len(w.items)  # deleted on Flickr before this computer's list ever had it
        w.b.c.cat.set_meta("full_read_t", w.now)
        self.assertEqual(self.press(w, w.b), (200, {"ok": True}))
        w.run(w.now - NOW + 2 * HOUR)
        self.assertEqual(w.sent(), [2])

    def test_nothing_is_decided_when_the_shared_folder_cant_be_read(self):
        w = World(self)
        self.skipped(w.b)
        w.a.c.ledger.append([w.a.up._line("start", dataclasses.replace(w.a.up._row(1), sha1=self.sha1(w.a)), w.now)])
        w.a.sync()
        w.b.sync()
        with mock.patch("cedarwoodcommon.files.open", side_effect=PermissionError(13, "held"), create=True):
            self.assertEqual(self.press(w, w.b)[0], 503)
        shared = w.b.c.decisions.shared
        shared.rename(shared.with_name("unmounted"))
        self.assertEqual(self.press(w, w.b)[0], 503)
        self.assertFalse(shared.exists())
        self.assertEqual(w.b.status("f0.jpg")[0], ST.SKIPPED)

    def test_a_long_backlog_is_read_to_the_end(self):
        w = World(self)
        self.skipped(w.b)
        row = w.a.up._row(1)
        w.a.c.ledger.append([w.a.up._line("start", dataclasses.replace(row, sha1=bytes([i]) * 20), w.now)
                             for i in range(3)] + [w.a.up._line("start", dataclasses.replace(row, sha1=self.sha1(w.a)), w.now)])
        w.a.sync()
        w.b.sync()
        with mock.patch.object(review, "READ_BATCH", 2):
            self.assertEqual(self.press(w, w.b)[0], 409)  # the last line says it is being sent

    def test_the_jobs_hear_of_new_choices_only_once_the_file_is_settled(self):
        w = World(self)
        for n in w.nodes:
            self.skipped(n)
        self.press(w, w.a)
        w.a.sync()
        w.b.sync()
        seen = []
        jobs_double = SimpleNamespace(decisions_changed=lambda: seen.append(w.b.status("f0.jpg")[0]))
        self.assertEqual(self.press(w, w.b, jobs_double)[0], 200)
        self.assertEqual(seen, [ST.QUEUED])

    def test_an_upload_once_folder_is_not_completed_while_a_file_is_left_to_another_computer(self):
        w = World(self)
        db = w.b.c.db
        db.con.execute("UPDATE folders SET mode = ?, scan_t = ?", (D.MODE.ONCE, NOW))
        db.con.execute("UPDATE files SET status = ?, reason = ?", (ST.SKIPPED, RE.CLAIMED_BY_OTHER))
        jobs.Jobs.mark_completed(type("J", (), {"db": db})(), NOW)
        self.assertIsNone(db.con.execute("SELECT completed_t FROM folders").fetchone()[0])
        db.con.execute("UPDATE files SET reason = ?", (RE.BY_OTHER,))
        jobs.Jobs.mark_completed(type("J", (), {"db": db})(), NOW)
        self.assertEqual(db.con.execute("SELECT completed_t FROM folders").fetchone()[0], NOW)

    def test_a_file_claimed_before_the_update_is_claimed_again(self):
        w = World(self)
        w.step()
        w.a.c.db.con.execute("DELETE FROM own_claims")
        self.assertEqual(w.a.up.keep_claims(w.now).renewed, 1)
        w.run(2 * HOUR)
        self.assertEqual(w.sent(), [1])


class Random(unittest.TestCase):
    """Sleeps, pauses, unplugged drives, failures and lost answers at random; then two quiet days."""

    def one(self, seed):
        w = World(self, files=3, seed=seed)
        rng = random.Random(seed + 1)
        events = sorted(((rng.randrange(0, 2 * DAY), rng.randrange(2),
                          rng.choice(("sleep", "pause", "unplug", "fail", "lose")),
                          rng.choice((STEP, 5 * HOUR, 7 * HOUR, DAY))) for _ in range(rng.randrange(2, 9))),
                        key=lambda e: e[0])
        ends = []
        for at, who, what, length in events + [(4 * DAY, 0, "end", 0)]:
            while w.now < NOW + at:
                for until, undo in [e for e in ends if e[0] <= w.now]:
                    undo()
                    ends.remove((until, undo))
                w.step()
                w.now += STEP
            n = w.nodes[who]
            away = n.photos.with_name("unplugged")
            if what == "sleep":
                n.asleep_until = max(n.asleep_until, w.now + length)
            elif what == "pause":
                n.pause = "paused by you"
                ends.append((w.now + length, lambda n=n: setattr(n, "pause", None)))
            elif what == "unplug" and n.photos.is_dir():
                n.photos.rename(away)
                ends.append((w.now + length, lambda n=n, away=away: away.rename(n.photos)))
            elif what == "fail":
                n.client.error = OSError("no network")
                ends.append((w.now + length, lambda n=n: setattr(n.client, "error", None)))
            elif what == "lose":
                n.client.lose_answer = True
        self.assertEqual(w.sent(), [1, 1, 1], f"seed {seed}: {events}")

    def test_every_file_is_sent_exactly_once(self):
        for seed in range(40 if SLOW else 4):
            with self.subTest(seed=seed):
                self.one(seed)


class StaleSync(unittest.TestCase):
    """A Google Drive that has stopped syncing, seen from the library list (decision #161)."""

    def setUp(self):
        self.w = World(self)
        self.a = self.w.a

    def peer(self, seen, name="My Laptop", cid="bbbbbb"):
        hb = type("H", (), {"name": name, "last_seen_t": seen})()
        return type("P", (), {"id": cid, "hb": hb})()

    def listed(self, t, by="mylaptop", sha1="11" * 20, item=7):
        self.a.c.put_photo(item, NOW, uploaded=t, machine_tags=f"flickrsync:sha1={sha1} flickrsync:by={by}")

    def test_an_upload_tagged_with_the_computers_id(self):
        self.listed(NOW - HOUR, by="bbbbbb")
        self.assertEqual(self.stale([self.peer(NOW - 2 * HOUR)]), "My Laptop")
        self.assertIsNone(self.stale([self.peer(NOW - 2 * HOUR, cid="cccccc")]))

    def stale(self, peers, forgotten=frozenset()):
        return SH.stale_computer(peers, "aaaaaa", "DESKTOP", forgotten, SH.unheard_uploads(self.a.c.db, NOW))

    def test_an_upload_well_after_the_last_heartbeat_with_no_history_of_it(self):
        self.listed(NOW - HOUR)
        self.assertEqual(self.stale([self.peer(NOW - 2 * HOUR)]), "My Laptop")
        self.assertIsNone(self.stale([self.peer(NOW - HOUR - SH.STALE_MARGIN_S)]))  # within the margin
        self.assertIsNone(self.stale([self.peer(NOW - 2 * HOUR)], {"bbbbbb"}))  # forgotten
        self.assertIsNone(self.stale([self.peer(NOW - 2 * HOUR, name="OTHER")]))

    def test_its_history_arriving_clears_it(self):
        self.listed(NOW - HOUR)
        self.w.b.c.ledger_line("start", bytes.fromhex("11" * 20), NOW - HOUR)
        self.w.b.sync()
        self.a.sync()
        self.a.c.peers.poll(NOW)
        self.assertIsNone(self.stale([self.peer(NOW - 2 * HOUR)]))

    def test_only_the_last_24_hours_and_never_our_own(self):
        self.listed(NOW - 25 * HOUR)
        self.listed(NOW - HOUR, by="desktop", sha1="22" * 20, item=8)
        self.assertIsNone(self.stale([self.peer(NOW - 3 * DAY), self.peer(NOW - 3 * DAY, "DESKTOP", "cccccc")]))


if __name__ == "__main__":
    unittest.main()
