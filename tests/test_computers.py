"""Forget computer and Undo, the pause for a different Flickr account, and the new Setup wording (decisions #151 to
#153). Flickr is faked."""
import json
import unittest
from unittest import mock

import support  # noqa: F401  (makes the repository importable)

from test_services import NOW
from test_setupflickr import KEY, NSID, SECRET, Fake, Setup

from cedarwoodcommon import files as F
from flickrcommon import exchange
from flickrcommon import flickrclient as fc
from flickrsync import services as S
from flickrsync import settingstab, setupflickr, setuptab, shared, views

OTHER = "22222222@N00"


def peer(computer, nsid, seen=NOW, name=None, key_fp=None):
    return shared.PeerInfo(exchange.Heartbeat(computer, name or computer.upper(), seen, "idle", "1.0", nsid),
                           key_fp=key_fp)


class WhoIsAtOdds(unittest.TestCase):
    def odd(self, peers, nsid=NSID, forgotten=frozenset()):
        return [p.id for p in shared.different_accounts(peers, "aaaaaa", nsid, NOW, forgotten)]

    def test_any_computer_in_use_on_another_account_even_if_others_match(self):
        one = [peer("bbbbbb", OTHER)]
        self.assertEqual(self.odd(one), ["bbbbbb"])
        self.assertEqual(self.odd(one + [peer("cccccc", NSID)]), ["bbbbbb"])
        self.assertEqual(self.odd(one, forgotten={"bbbbbb"}), [])
        self.assertEqual(self.odd(one, nsid=None), [])
        self.assertEqual(self.odd([peer("bbbbbb", OTHER, NOW - shared.INACTIVE_S)]), [])

    def test_the_most_recently_seen_one_comes_first(self):
        peers = [peer("bbbbbb", OTHER, NOW - 500), peer("cccccc", OTHER, NOW - 5)]
        self.assertEqual(self.odd(peers), ["cccccc", "bbbbbb"])

    def test_a_forgotten_computer_is_not_compared_by_name_or_key(self):
        beats = shared.Heartbeats(".", "aaaaaa", "m", "1.0")
        old = peer("bbbbbb", NSID, name="Desk", key_fp="old")
        with mock.patch.object(shared.files, "list_files", return_value=[mock.Mock(stem="bbbbbb")]), \
                mock.patch.object(shared.files, "read_json", return_value=({}, "ok")), \
                mock.patch.object(shared, "parse_peer", return_value=old):
            found = beats.read(NOW, "new", "Desk")[1]
            self.assertEqual((found.key_mismatch, found.duplicate_names), (["bbbbbb"], ["aaaaaa", "bbbbbb"]))
            peers, found = beats.read(NOW, "new", "Desk", {"bbbbbb"})
            self.assertEqual((found.key_mismatch, found.duplicate_names, len(peers)), ([], [], 1))


class WithLaptop(Setup):
    """Connected, with LAPTOP in the shared folder on another account."""

    def setUp(self):
        super().setUp()
        self.connect()
        # a real heartbeat file, because the running engine reads the shared folder too
        shared.Heartbeats(self.svc.shared, "bbbbbb", "m2", "1.0").write(
            NOW, "LAPTOP", "idle", None, 0, False, 0, OTHER)
        self.svc.peer_info, self.svc.peers_fresh = self.svc.heartbeats.read(NOW)[0], True
        self.svc._refresh_pauses()

    def press(self, what, computer="bbbbbb"):
        return self.call("POST", f"/api/settings/{what}-computer", {"id": computer})

    def listed(self):
        return settingstab.page(self.svc, NOW)["computers"]

    def lines(self):
        path = exchange.decisions_file(self.svc.shared, self.svc.me)
        return [exchange.parse_decision(r).e for r in F.JsonlCursor().read_all(path)]


class Computers(WithLaptop):
    def test_forget_hides_it_everywhere_here_and_undo_brings_it_back(self):
        self.assertEqual([c["account"] for c in self.listed()["others"]], ["different"])
        self.assertEqual(self.press("forget")[0], 200)
        d = self.listed()
        self.assertEqual((d["others"], [c["name"] for c in d["forgotten"]]), ([], ["LAPTOP"]))
        self.assertEqual(d["forgotten"][0]["by"], self.svc.computer_name)
        self.assertEqual([c["id"] for c in views.computers(self.svc, NOW)], [self.svc.me])
        self.assertEqual(self.press("restore")[0], 200)
        self.assertEqual((len(self.listed()["others"]), self.listed()["forgotten"]), (1, []))
        self.assertEqual(self.lines(), ["forget_computer", "restore_computer"])

    def test_uploads_pause_for_a_different_account_until_it_is_forgotten(self):
        why = S.OTHER_ACCOUNT.format(name="LAPTOP", nsid=OTHER)
        self.assertEqual(self.svc._pause_state["account"], why)
        self.press("forget")
        self.assertIsNone(self.svc._pause_state["account"])
        self.press("restore")
        self.assertEqual(self.svc._pause_state["account"], why)

    def test_the_account_is_told_instead_of_setup_isnt_finished(self):
        engine = self.svc.engine
        engine._pauses.clear()
        engine.set_pause("setup", "Setup isn't finished")
        engine.set_pause("account", "another account")
        self.assertEqual(engine.pause_reason(), "another account")

    def test_it_holds_while_the_shared_folder_is_away_and_the_buttons_say_why(self):
        self.press("forget")
        self.svc.decisions = self.svc.shared = None
        self.assertEqual([c["id"] for c in views.computers(self.svc, NOW)], [self.svc.me])
        status, body = self.press("restore")
        self.assertEqual(status, 409)
        self.assertIn("can't be reached", body["error"])

    def test_only_a_listed_computer_can_be_forgotten_or_brought_back(self):
        for what, computer in (("forget", "zzzzzz"), ("forget", self.svc.me), ("restore", "bbbbbb"), ("forget", 5)):
            self.assertEqual(self.press(what, computer)[0], 409, (what, computer))


class TheStoredDriveTest(WithLaptop):
    def store(self):
        self.svc.setup.drive_test = {"t": NOW, "ok": False, "state": "fail", "path": "first",
                                     "location": self.svc.settings.get("drive_location"),
                                     "checks": [{"key": "account", "title": "Same Flickr account", "state": "fail"}]}

    def test_its_account_check_follows_the_computers_without_a_new_test(self):
        self.store()
        self.assertEqual(setuptab._last_test(self.svc)["state"], "fail")
        self.press("forget")
        self.assertEqual(setuptab._last_test(self.svc)["state"], "ok")
        self.press("restore")
        self.assertEqual(setuptab._last_test(self.svc)["state"], "fail")

    def test_one_differing_computer_fails_it_though_another_matches(self):
        shared.Heartbeats(self.svc.shared, "cccccc", "m3", "1.0").write(NOW, "SAME", "idle", None, 0, False, 0, NSID)
        self.svc.peer_info = self.svc.heartbeats.read(NOW)[0]
        self.store()
        test = setuptab._last_test(self.svc)
        self.assertEqual((test["state"], test["checks"][0]["state"]), ("fail", "fail"))
        self.svc._refresh_pauses()
        self.assertIn("LAPTOP", self.svc._pause_state["account"])


class TwoComputers(unittest.TestCase):
    def setUp(self):
        import tempfile
        from pathlib import Path
        from flickrsync.db import Database
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        root = Path(tmp.name)
        self.shared = root / "shared"
        self.shared.mkdir()
        self.db_a, self.db_b = Database(root / "a"), Database(root / "b")
        self.addCleanup(self.db_a.close)
        self.addCleanup(self.db_b.close)
        self.a = shared.Decisions(self.db_a, self.shared, "aaaaaa")
        self.b = shared.Decisions(self.db_b, self.shared, "bbbbbb")

    def test_the_newest_line_wins_even_from_a_slow_clock(self):
        self.a.forget("cccccc", NOW + 3600)  # this computer's clock is ahead
        self.b.poll(NOW)
        self.assertTrue(self.b.restore("cccccc", NOW))
        self.a.poll(NOW)
        self.assertEqual((self.a.forgotten(), self.b.forgotten()), (set(), set()))
        self.assertFalse(self.b.restore("cccccc", NOW))  # nothing to undo: no second line

    def test_lines_an_older_version_passed_over_are_read_again_once(self):
        self.a.forget("cccccc", NOW)
        self.a.restore("cccccc", NOW + 1)
        size = exchange.decisions_file(self.shared, "aaaaaa").stat().st_size
        # what an older version left: it applied the first line and skipped the second
        self.db_b.set_state(shared.DECISION_POSITIONS_KEY, json.dumps({"aaaaaa.jsonl": size}))
        self.db_b.set_state(shared.FORGOTTEN_KEY, '["cccccc"]')
        self.assertEqual(self.b.forgotten(), {"cccccc"})
        self.assertEqual(self.b.poll(NOW), 2)
        self.assertEqual(self.b.forgotten(), set())
        self.assertEqual(self.b.poll(NOW), 0)

    def test_this_computers_own_choices_come_back_to_a_restored_database(self):
        self.a.forget("cccccc", NOW)
        self.db_a.set_state(shared.FORGOTTEN_KEY, "{}")  # as an older backup would have it
        self.a.poll(NOW)
        self.assertEqual(self.a.forgotten(), {"cccccc"})

    def test_the_list_is_limited(self):
        with mock.patch.object(shared, "MAX_FORGOTTEN", 2):
            for n, computer in enumerate(("cccccc", "dddddd", "eeeeee")):
                self.a.forget(computer, NOW + n)
        self.assertEqual(self.a.forgotten(), {"dddddd", "eeeeee"})


class Wording(Setup):
    def test_the_refusal_names_the_other_computer(self):
        with mock.patch.object(setuptab, "_peers", return_value=[peer("bbbbbb", OTHER, NOW - 60, "LAPTOP")]):
            body = self.connect()[1]
        self.assertEqual(body["mismatch"]["computer"], {"name": "LAPTOP", "nsid": OTHER, "seen_t": NOW - 60})

    def test_connecting_is_refused_when_only_some_computers_match(self):
        peers = [peer("bbbbbb", OTHER, name="LAPTOP"), peer("cccccc", NSID)]
        with mock.patch.object(setuptab, "_peers", return_value=peers):
            status, body = self.connect()
        self.assertEqual((status, body["error"]), (400, "Not all your computers are on this account. Nothing was saved."))
        self.assertEqual((body["mismatch"]["others"], body["mismatch"]["peers"]), ([OTHER], True))

    def test_a_connection_lost_after_the_code_was_accepted_needs_a_new_code(self):
        self.post("key", {"key": KEY, "secret": SECRET})
        self.post("connect")
        with mock.patch.object(Fake, "call", side_effect=fc.TransientError("down")):
            status, body = self.post("connect/finish", {"code": "123456"})
        self.assertEqual((status, body["error"]), (400, setupflickr.LOST_AFTER_CODE))
        self.assertIsNone(self.page()["approve_url"])

    def test_why_the_library_read_failed(self):
        for exc, why in ((fc.TransientError("x"), "connection"), (fc.RateLimited(60), "connection"),
                         (fc.HttpError(502), "connection"), (OSError(), "connection"), (fc.HttpError(401), "login"),
                         (fc.FlickrError(98, "Invalid auth token"), "login"), (fc.FlickrError(1, "x"), "other"),
                         (fc.FlickrError(100, "Invalid API Key"), "other"), (ValueError(), "other")):
            self.assertEqual(setupflickr.read_failure(exc), why, repr(exc))
        self.connect()
        with mock.patch.object(self.svc.catalog, "read_all", side_effect=fc.FlickrError(98, "no")):
            with self.assertRaises(fc.FlickrError):
                self.svc.jobs.library_first(NOW)
        self.svc.engine.job("library-first").failures = 1
        self.assertEqual(setupflickr.library(self.svc, NOW), {"state": "failed", "why": "login"})


if __name__ == "__main__":
    unittest.main()
