"""A change of Drive location, key or login while a file is on its way (decision #155). Flickr is faked."""
import unittest
from unittest import mock

import support  # noqa: F401  (makes the repository importable)

from test_jobs import JobsBase
from test_uploader import FakeClient

from cedarwoodcommon import files
from flickrcommon import exchange
from flickrcommon import flickrclient as fc
from flickrsync import db as D
from flickrsync import settingstab, setupflickr
from flickrsync import shared as shared_mod
from flickrsync import uploader as uploader_mod

ST = D.STATUS


class Sending(FakeClient):
    """Runs ``during`` while the file is being sent."""
    during = None

    def upload(self, *args, **kw):
        hook, self.during = self.during, None
        if hook is not None:
            hook()
        return super().upload(*args, **kw)


class Rewire(JobsBase):
    def setUp(self):
        super().setUp()
        self.client = Sending()
        self.svc = self.build(client_factory=lambda login, **kw: self.client)
        self.add_folder()
        self.make("a.jpg")
        self.tick("watcher")
        self.svc.catalog.set_meta("full_read_t", self.now)
        self.svc.matcher.check_pending(self.now)
        self.assertEqual(self.svc.uploader.claim_next(self.now).claimed, 1)
        self.now += int(self.settings.get("claim_wait_min")) * 60
        self.assertEqual(self.svc.uploader.settle(self.now).won, 1)

    def send(self):
        return self.svc.upload_step(self.now)

    def ledger_events(self):
        self.svc.flush()
        out = []
        for path in files.list_files(exchange.ledger_folder(self.svc.shared, self.svc.me), (".jsonl",)):
            out += [rec["e"] for rec, _ in files.iter_jsonl(path)]
        return out

    def while_checking(self, hook):
        """Run ``hook`` once the worker has taken the file, before anything is sent."""
        real = self.svc.matcher.recheck

        def recheck(*args):
            with mock.patch.object(self.svc.matcher, "recheck", real):
                hook()
            return real(*args)

        patch = mock.patch.object(self.svc.matcher, "recheck", recheck)
        patch.start()
        self.addCleanup(patch.stop)

    def test_a_long_upload_is_not_taken_for_an_interrupted_one(self):
        seen = []

        def hook():
            self.svc.rewire()
            res = self.svc.uploader.recover_interrupted(self.now + 31 * 60, lambda: True)
            seen.append((res.requeued, self.status("a.jpg")))

        self.client.during = hook
        self.assertEqual(self.send().kind, "uploaded")
        self.assertEqual(seen, [(0, ST.UPLOADING)])
        self.assertEqual(self.status("a.jpg"), ST.UPLOADED)
        self.assertEqual(self.ledger_events(), ["start", "done"])

    def test_a_file_a_worker_has_taken_is_not_made_ready_again(self):
        ready = []

        def hook():
            self.svc.rewire()
            self.svc.uploader.settle(self.now)
            ready.append(self.svc.uploader.ready_count())

        self.while_checking(hook)
        self.assertEqual(self.send().kind, "uploaded")
        self.assertEqual(ready, [0])

    def test_the_shared_folder_going_away_and_back_keeps_the_upload_and_its_history(self):
        shared = self.svc.shared
        away = shared.with_name("shared-away")

        def hook():
            shared.rename(away)
            self.svc.rewire()
            self.assertIsNone(self.svc.uploader)
            away.rename(shared)
            self.svc.rewire()
            self.assertEqual(self.svc.uploader.interrupted(), [])

        self.client.during = hook
        self.assertEqual(self.send().kind, "uploaded")
        self.assertEqual(self.ledger_events(), ["start", "done"])

    def test_disconnecting_just_before_sending_puts_the_file_back(self):
        self.while_checking(lambda: settingstab.disconnect(self.svc))
        self.assertEqual(self.send().kind, "paused")
        self.assertEqual(self.client.calls, [])
        self.assertEqual(self.status("a.jpg"), ST.CLAIMED)

    def test_a_rewire_still_clears_a_block_and_settles_the_claims_again(self):
        self.svc.uploader.block = "Flickr rejected the login"
        self.svc.rewire()
        self.assertIsNone(self.svc.uploader.block)
        self.assertEqual(self.svc.uploader.ready_count(), 0)
        self.assertEqual(self.svc.uploader.settle(self.now).won, 1)

    def test_uploads_go_on_after_the_account_was_full(self):
        for resume, at_once in ((True, True), (True, False), (False, False)):  # Resume uploads, or an hour later by itself
            with self.subTest(resume=resume, at_once=at_once):
                self.client.script = [fc.FlickrError(6, "User exceeded upload limit")]
                self.assertEqual(self.send().kind, "paused")
                if not at_once:
                    self.svc.jobs.claim(self.now)
                    self.assertEqual(self.status("a.jpg"), ST.QUEUED)
                if resume:
                    self.svc.set_user_pause(True)
                    if not at_once:
                        self.svc.jobs.claim(self.now)
                    self.assertIsNotNone(self.svc.uploader.block)
                    self.svc.set_user_pause(False)
                else:
                    self.now += uploader_mod.FULL_RETRY_S
                self.svc.jobs.claim(self.now)  # puts every claimed file back first, then lifts the block
                self.assertEqual((self.svc.uploader.block, self.status("a.jpg")), (None, ST.QUEUED))
                self.svc.jobs.claim(self.now)
                self.assertEqual(self.status("a.jpg"), ST.CLAIMED)
                self.now += int(self.settings.get("claim_wait_min")) * 60
                self.svc.jobs.claim(self.now)
                self.assertEqual(self.svc.uploader.ready_count(), 1)
        self.assertEqual(self.send().kind, "uploaded")

    def test_the_old_logins_refusal_does_not_block_the_new_one(self):
        def hook():
            self.client = Sending()  # the next rewire's client
            self.svc.rewire()

        old = self.client
        old.script = [fc.FlickrError(98, "Invalid auth token")]
        old.during = hook
        self.assertEqual(self.send().kind, "paused")
        self.assertIsNone(self.svc.uploader.block)
        self.assertEqual(self.status("a.jpg"), ST.CLAIMED)

    def test_a_file_put_back_after_a_rewire_is_settled_again(self):
        def failed():
            self.svc.rewire()
            raise OSError("the connection dropped")

        self.client.during = failed
        self.assertEqual(self.send().kind, "retry")
        self.assertEqual(self.svc.uploader.ready_count(), 0)
        later = self.now + int(self.settings.get("claim_wait_min")) * 60
        self.assertEqual(self.svc.uploader.settle(later).won, 1)

    def test_history_waits_for_a_missing_shared_folder_and_is_written_when_it_returns(self):
        shared = self.svc.shared
        away = shared.with_name("shared-away")

        def hook():
            shared.rename(away)
            self.svc.rewire()

        self.client.during = hook
        self.assertEqual(self.send().kind, "uploaded")
        self.svc.flush()
        self.assertFalse(shared.exists())  # not made again, empty
        away.rename(shared)
        self.svc.flush()  # no rewire has happened since it came back
        self.svc.rewire()
        self.assertEqual(self.ledger_events(), ["start", "done"])

    def test_another_drive_location_gets_the_history_of_the_upload_under_way(self):
        other = self.tmp / "other-drive"
        (other / "FlickrSync" / "shared").mkdir(parents=True)

        def hook():
            self.settings.set("drive_location", str(other), self.now)
            self.svc.rewire()

        self.client.during = hook
        self.assertEqual(self.send().kind, "uploaded")
        self.assertEqual(self.svc.shared, other / "FlickrSync" / "shared")
        self.assertEqual(self.ledger_events(), ["start", "done"])

    def move_drive(self):
        """Point FlickrSync at another Google Drive location; returns its shared folder."""
        other = self.tmp / "other-drive"
        (other / "FlickrSync" / "shared").mkdir(parents=True, exist_ok=True)
        self.settings.set("drive_location", str(other), self.now)
        self.svc.rewire()
        return other / "FlickrSync" / "shared"

    def claimed_in(self, folder):
        out = []
        for path in files.list_files(folder / "claims" / self.svc.me, (".jsonl",)):
            out += [rec["key"] for rec, _ in files.iter_jsonl(path)]
        return out

    def key(self):
        return self.database.con.execute("SELECT sha1 FROM files").fetchone()[0].hex()

    def test_a_claimed_file_is_claimed_in_the_new_folder_and_waits_again(self):
        new = self.move_drive()
        self.assertEqual(self.claimed_in(new), [self.key()])
        self.assertEqual(self.svc.uploader.settle(self.now).won, 0)
        wait = int(self.settings.get("claim_wait_min")) * 60
        self.assertEqual(self.svc.uploader.settle(self.now + wait).won, 1)
        self.svc.rewire()  # the same folder again: nothing more is written
        self.assertEqual(self.claimed_in(new), [self.key()])

    def test_another_computers_earlier_claim_in_the_new_folder_wins(self):
        other = self.tmp / "other-drive" / "FlickrSync" / "shared"
        other.mkdir(parents=True)
        ours = self.database.con.execute("SELECT status_t FROM files").fetchone()[0]
        shared_mod.Claims(other, "bbbbbb").claim([self.key()], ours - 60)
        self.move_drive()
        wait = int(self.settings.get("claim_wait_min")) * 60
        self.assertEqual(self.svc.uploader.settle(self.now + wait).lost, 1)
        self.assertEqual(self.status("a.jpg"), ST.SKIPPED)

    def test_a_file_being_sent_is_recorded_as_started_in_the_new_folder(self):
        seen = []

        def hook():
            self.move_drive()
            seen.append(self.ledger_events())

        self.client.during = hook
        self.assertEqual(self.send().kind, "uploaded")
        self.assertEqual(seen, [["start"]])

    def another_claims_later(self, folder):
        """Another computer claims the file a minute after we did."""
        ours = self.database.con.execute("SELECT status_t FROM files").fetchone()[0]
        shared_mod.Claims(folder, "bbbbbb").claim([self.key()], ours + 60)

    def settled_after_the_wait(self):
        res = self.svc.uploader.settle(self.now + int(self.settings.get("claim_wait_min")) * 60)
        return res.won, res.lost

    def test_moving_away_and_back_keeps_our_place_in_the_queue(self):
        first = self.svc.shared
        self.another_claims_later(first)  # it saw ours and gave way, so we must not give way too
        self.move_drive()
        self.settings.set("drive_location", str(self.gdrive), self.now)
        self.svc.rewire()
        self.assertEqual(self.settled_after_the_wait(), (1, 0))

    def test_the_first_start_after_updating_writes_no_claims(self):
        self.another_claims_later(self.svc.shared)
        before = self.claimed_in(self.svc.shared)
        self.database.set_state(uploader_mod.CLAIMS_FOLDER_KEY, "")  # an older version recorded nothing
        self.svc.rewire()
        self.assertEqual(self.claimed_in(self.svc.shared), before)
        self.assertEqual(self.svc.uploader.settle(self.now).won, 1)

    def test_a_settle_under_way_when_the_folder_changes_makes_nothing_ready(self):
        self.svc.rewire()  # claimed, nothing ready
        real = self.svc.uploader._own

        def own(sha1):
            got = real(sha1)
            self.move_drive()
            return got

        with mock.patch.object(self.svc.uploader, "_own", own):
            self.svc.uploader.settle(self.now)
        self.assertEqual(self.svc.uploader.ready_count(), 0)

    def test_a_claim_never_makes_a_missing_shared_folder_again(self):
        shared = self.svc.shared
        shared.rename(shared.with_name("shared-away"))
        res = self.svc.uploader.settle(self.now + uploader_mod.RENEW_S)  # a claim due to be renewed
        self.assertIsNotNone(res.error)
        self.assertFalse(shared.exists())

    def test_forget_library_list_waits_for_the_upload(self):
        refused = []

        def hook():
            settingstab.disconnect(self.svc)
            self.svc.setup_list_in_way = True
            with self.assertRaises(setupflickr.FlickrSetupError) as got:
                setupflickr.forget_library(self.svc)
            refused.append(str(got.exception))

        self.client.during = hook
        self.assertEqual(self.send().kind, "uploaded")
        self.assertEqual(refused, [setupflickr.STILL_SENDING])
        self.assertTrue(self.svc.catalog.ready)
        setupflickr.forget_library(self.svc)  # finished: now it goes ahead
        self.assertFalse(self.svc.catalog.ready)


if __name__ == "__main__":
    unittest.main()
