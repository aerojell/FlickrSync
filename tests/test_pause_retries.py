"""Decisions #273 and #274: the user's pause survives a restart, and one file is not retried for ever."""
import os
import unittest
import zipfile
from unittest import mock

import support  # noqa: F401  (makes the repository importable)

from flickrsync import api, footprint
from flickrsync import services as S
from flickrsync import uploader as U
from test_services import Base
from test_uploader import ME, NOW, RE, ST, WAIT, UploaderBase


class PauseSurvivesARestart(Base):
    def restart(self):
        self.cleanup_services()
        return self.build()

    def test_a_restart_keeps_the_pause(self):
        self.build().set_user_pause(True)
        again = self.restart()
        self.assertTrue(again.user_paused)
        self.assertEqual(again.engine.pause_reason(), "You paused uploads.")

    def test_only_resume_ends_it_and_it_stays_ended(self):
        self.build().set_user_pause(True)
        again = self.restart()
        self.assertTrue((self.data / "pause.json").exists())
        again.set_user_pause(False)
        self.assertFalse((self.data / "pause.json").exists())
        third = self.restart()
        self.assertFalse(third.user_paused)
        self.assertNotEqual(third.engine.pause_reason(), "You paused uploads.")

    def test_a_pause_file_that_cannot_be_read_still_pauses(self):
        (self.data / "pause.json").write_bytes(b"\x00 not json")
        self.assertTrue(self.build().user_paused)

    def test_a_backup_does_not_carry_the_pause(self):
        svc = self.build()
        svc.set_user_pause(True)
        self.assertEqual(svc.backups.backup(NOW, "manual").status, "backed_up")
        zips = list((self.data / "backups").rglob("*.zip"))
        self.assertTrue(zips and (self.data / "pause.json").exists())
        for zipped in zips:
            self.assertNotIn("pause.json", zipfile.ZipFile(zipped).namelist())

    def test_a_pause_that_cannot_be_saved_says_so(self):
        svc = self.build()
        with mock.patch.object(S.files, "atomic_write_json", side_effect=OSError(28, "No space left")):
            with self.assertRaises(OSError):
                svc.set_user_pause(True)
        self.assertTrue(svc.user_paused)

    def test_a_resume_that_cannot_remove_the_file_stays_paused(self):
        svc = self.build()
        svc.set_user_pause(True)
        with mock.patch.object(type(self.data), "unlink", side_effect=OSError(13, "Access is denied")):
            with self.assertRaises(OSError):
                svc.set_user_pause(False)
        self.assertTrue(svc.user_paused)
        self.assertEqual(svc.engine.pause_reason(), "You paused uploads.")
        self.assertTrue(self.restart().user_paused)

    def test_the_dashboard_says_what_went_wrong(self):
        svc = self.build()
        dash = mock.Mock()
        api.register(dash, svc)
        pause = next(c.args[1] for c in dash.post.call_args_list if c.args[0] == "/api/pause")
        with mock.patch.object(svc, "set_user_pause", side_effect=OSError(28, "No space left")):
            for on, words in ((True, "a restart will resume them"), (False, "still paused")):
                status, reply = pause({"on": on})
                self.assertEqual(status, 500)
                self.assertIn(words, reply["error"])
                self.assertIn("No space left", reply["error"])

    def test_the_storage_table_knows_the_file(self):
        self.assertTrue(any(rx.search("pause.json") for _row, rx in footprint._ROWS))


class Retries(UploaderBase):
    def restart(self):
        """A new uploader on the same data, as after a restart: only what was saved is left."""
        self.up = U.Uploader(self.db, self.m, self.client, self.claims, self.ledger, ME, "Desk",
                             self.settings.__getitem__, pause_reason=lambda: self.pause,
                             budget_wait=lambda now: self.budget)

    def claims_held(self):
        return self.db.con.execute("SELECT count(*) FROM own_claims").fetchone()[0]

    def message(self):
        return self.db.con.execute("SELECT detail FROM events ORDER BY id DESC LIMIT 1").fetchone()[0]


class NormalFile(Retries):
    def test_it_uploads_and_leaves_no_count(self):
        self.add("a.jpg")
        self.run_to_ready()
        self.assertEqual(self.up.upload_next(NOW + WAIT).kind, "uploaded")
        self.assertEqual((self.status("a.jpg"), len(self.client.calls)), (ST.UPLOADED, 1))
        self.assertIsNone(self.db.get_state("retry_unreadable"))
        self.assertIsNone(self.db.get_state("retry_lost"))


class UnreadableSizeAndTime(Retries):
    def setUp(self):
        super().setUp()
        self.add("a.jpg")
        self.run_to_ready()
        self.now = NOW + WAIT

    def tries(self, n, error=PermissionError(13, "Access is denied")):
        real = os.stat

        def stat(path, *args, **kw):
            if str(path).endswith("a.jpg"):
                raise error
            return real(path, *args, **kw)

        kinds = []
        for _ in range(n):
            with mock.patch.object(U.os, "stat", stat):
                kinds.append(self.up.upload_next(self.now).kind)
            self.now += U.DEFERRED_S
            self.up.keep_claims(self.now)
        return kinds

    def test_the_twelfth_try_makes_it_a_problem_and_lets_the_claim_go(self):
        self.assertEqual(self.tries(11), ["deferred"] * 11)
        self.assertEqual((self.status("a.jpg"), self.claims_held()), (ST.CLAIMED, 1))
        self.assertEqual(self.tries(1), ["problem"])
        self.assertEqual((self.status("a.jpg"), self.claims_held(), self.client.calls), (ST.PROBLEM, 0, []))
        self.assertIn("size and date can't be read: Access is denied", self.message())

    def test_the_count_survives_a_restart(self):
        self.tries(6)
        self.restart()
        self.up.settle(self.now)
        self.assertEqual(self.tries(6)[-1], "problem")

    def test_a_good_read_starts_the_count_again(self):
        self.tries(11)
        self.assertNotEqual(self.db.get_state("retry_unreadable", "{}"), "{}")
        self.assertEqual(self.up.upload_next(self.now).kind, "uploaded")
        self.assertEqual(self.db.get_state("retry_unreadable", "{}"), "{}")

    def test_retry_brings_it_back_with_a_fresh_count(self):
        self.assertEqual(self.tries(12)[-1], "problem")
        self.db.con.execute("UPDATE files SET status = ?, reason = NULL", (ST.PENDING,))  # what "Retry all" does
        self.m.check_pending(self.now)
        self.up.claim_next(self.now)
        self.now += WAIT
        self.up.settle(self.now)
        self.assertEqual(self.tries(11), ["deferred"] * 11)

    def test_a_good_read_while_claiming_starts_the_count_again(self):
        self.tries(11)
        self.db.con.execute("UPDATE files SET status = ?", (ST.QUEUED,))  # back to waiting, as when its drive goes
        self.up.keep_claims(self.now)
        self.assertNotEqual(self.db.get_state("retry_unreadable"), "{}")
        self.up.claim_next(self.now)
        self.assertEqual(self.db.get_state("retry_unreadable"), "{}")

    def test_a_drive_that_is_gone_is_not_counted(self):
        real = os.stat

        def stat(path, *args, **kw):
            if str(path).endswith("a.jpg"):
                raise OSError(21, "The device is not ready")
            return real(path, *args, **kw)

        with mock.patch.object(U.os.path, "isdir", return_value=False), mock.patch.object(U.os, "stat", stat):
            for _ in range(20):  # no claim round in between, which would set the file aside first
                self.assertEqual(self.up.upload_next(self.now).kind, "deferred")
                self.now += U.DEFERRED_S
        self.assertIsNone(self.db.get_state("retry_unreadable"))


class LostAnswers(Retries):
    def setUp(self):
        super().setUp()
        self.add("a.jpg")
        self.client.report_sent = True
        self.now = NOW

    def send_and_lose(self):
        """Claim, send, lose the answer, then both looks at the library, 30 minutes apart."""
        self.client.script.append(ConnectionResetError("closed without response"))
        self.up.claim_next(self.now)
        self.now += WAIT
        self.up.settle(self.now)
        self.assertEqual(self.up.upload_next(self.now).kind, "uncertain")
        self.up.recover_interrupted(self.now, lambda: True)
        self.now += U.RECOVER_WAIT_S
        return self.up.recover_interrupted(self.now, lambda: True)

    def state(self):
        return self.status("a.jpg"), self.row("a.jpg")[1]

    def test_the_sixth_lost_answer_stops_it(self):
        for _ in range(5):
            self.assertEqual(self.send_and_lose().requeued, 1)
        r = self.send_and_lose()
        self.assertEqual((r.requeued, r.problems), (0, 1))
        self.assertEqual(self.state(), (ST.PROBLEM, RE.INTERRUPTED))
        self.up.keep_claims(self.now)
        self.assertEqual(self.claims_held(), 0)
        self.up.claim_next(self.now)
        self.assertEqual((self.status("a.jpg"), len(self.client.calls)), (ST.PROBLEM, 6))
        self.assertIn("6 times and never confirmed", self.message())
        self.assertEqual(sum(1 for l in self.ledger_lines() if l["e"] == "fail"), 5)  # none for the last

    def test_the_count_survives_a_restart(self):
        for _ in range(5):
            self.send_and_lose()
            self.restart()
        self.assertEqual(self.send_and_lose().problems, 1)

    def test_a_copy_added_after_it_stopped_is_not_sent(self):
        for _ in range(6):
            self.send_and_lose()
        copy = self.make("copy.jpg", (self.root / "a.jpg").read_bytes())
        self.assertTrue(copy)
        self.scan()
        self.m.check_pending(self.now)
        self.up.claim_next(self.now)
        self.assertEqual((self.status("copy.jpg"), self.row("copy.jpg")[1]), (ST.SKIPPED, RE.LOCAL_COPY))

    def test_an_ordinary_problem_forgets_the_count(self):
        for _ in range(5):
            self.send_and_lose()
        self.up._problem(self.up._row(self.fid()), self.now, "Flickr refused it")
        self.assertEqual(self.db.get_state("retry_lost"), "{}")

    def test_a_crash_between_counting_and_the_change_counts_nothing(self):
        self.client.script.append(ConnectionResetError("closed without response"))
        self.up.claim_next(self.now)
        self.now += WAIT
        self.up.settle(self.now)
        self.up.upload_next(self.now)
        self.up.recover_interrupted(self.now, lambda: True)
        self.now += U.RECOVER_WAIT_S
        with mock.patch.object(self.up, "_set", side_effect=RuntimeError("killed")):
            with self.assertRaises(RuntimeError):
                self.up.recover_interrupted(self.now, lambda: True)
        self.assertIsNone(self.db.get_state("retry_lost"))

    def fid(self):
        return self.db.con.execute("SELECT id FROM files WHERE name = 'a.jpg'").fetchone()[0]

    def test_upload_again_sends_once_more(self):
        for _ in range(6):
            self.send_and_lose()
        fid = self.db.con.execute("SELECT id FROM files WHERE name = 'a.jpg'").fetchone()[0]
        self.assertTrue(self.up.resolve_interrupted(fid, False, self.now))
        self.assertEqual(self.send_and_lose().problems, 1)
        self.assertEqual(len(self.client.calls), 7)

    def test_its_on_flickr_forgets_the_count(self):
        for _ in range(6):
            self.send_and_lose()
        fid = self.db.con.execute("SELECT id FROM files WHERE name = 'a.jpg'").fetchone()[0]
        self.up.resolve_interrupted(fid, True, self.now)
        self.assertEqual((self.status("a.jpg"), self.db.get_state("retry_lost")), (ST.SKIPPED, "{}"))

    def test_a_normal_upload_after_lost_answers_goes_through_and_forgets_the_count(self):
        for _ in range(5):
            self.send_and_lose()
        self.up.claim_next(self.now)
        self.now += WAIT
        self.up.settle(self.now)
        self.assertEqual(self.up.upload_next(self.now).kind, "uploaded")
        self.assertEqual((self.status("a.jpg"), self.db.get_state("retry_lost")), (ST.UPLOADED, "{}"))


if __name__ == "__main__":
    unittest.main()
